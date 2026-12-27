"""Grade one Claude Code session transcript, or summarise the N newest (--last), against the always-on efficiency rules (batching, repeat reads, Edit versus Write, PowerShell use, oversized results, unread-edit refusals, write-then-run turns), list the calls that touched a file, the user's own messages, or failed calls grouped by error."""

import argparse
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

ROOT = os.path.expanduser("~/.claude/projects")
CPT = 2.35
OCPT = 2.0
IMAGE = 874
READERS = {"Read", "Grep", "Glob", "NotebookRead"}
WRITERS = {"Edit", "Write", "NotebookEdit"}
BS = chr(92)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)[A-Za-z_]+\1")


def halved_shell(cmd):
    if BS + BS in cmd:
        return True
    m = HEREDOC.search(cmd)
    return bool(m and not m.group(1) and BS in cmd[m.end():])
SHELLS = {"Bash", "PowerShell"}
RO_SHELL = re.compile(r"^\s*(?:cd\s[^&;]*&&\s*)?(cat|head|tail|sed\s+-n|grep|rg|ls|find|wc|git\s+(?:status|log|diff))\b")
CAT_PATH = re.compile(r"(?:cat|head|tail|sed[^|]*?)\s+['\"]?([A-Za-z]:[\\/][^'\"|;&\n]+|/[^'\"|;&\n]+|[\w./\\-]+\.[A-Za-z0-9]{1,5})")


def newest(project):
    files = glob.glob(os.path.join(ROOT, "*", "*.jsonl"))
    if project:
        files = [f for f in files if project.lower() in os.path.basename(os.path.dirname(f)).lower()]
    return max(files, key=vixio.transcript_time) if files else None


def load(path, shared=None):
    prior = shared if shared is not None else set()
    seen_msg, seen_call = set(), set()
    turn = -1
    reset = False
    calls = {}
    records = []
    out_tokens = 0
    for e in entries(path):
        if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
            reset = True
            continue
        msg = e.get("message") or {}
        if e.get("type") == "assistant":
            mid = msg.get("id") or e.get("requestId")
            if mid in prior:
                continue
            if mid not in seen_msg:
                seen_msg.add(mid)
                turn += 1
                out_tokens += (msg.get("usage") or {}).get("output_tokens", 0)
            for b in msg.get("content") or []:
                if not isinstance(b, dict) or b.get("type") != "tool_use" or b.get("id") in seen_call:
                    continue
                seen_call.add(b.get("id"))
                name = b.get("name") or "?"
                inp = b.get("input") or {}
                cmd = str(inp.get("command") or "")
                paths = [os.path.normcase(str(inp[k]).replace("\\", "/")) for k in ("file_path", "notebook_path") if inp.get(k)]
                kind = "read" if name in READERS else ("write" if name in WRITERS else "other")
                if name in SHELLS and re.search(r"\b(cat|head|tail|sed\s+-n|Get-Content)\b", cmd):
                    kind = "read"
                    paths += [os.path.normcase(p.replace("\\", "/")) for p in CAT_PATH.findall(cmd)]
                paths = list(dict.fromkeys(paths))
                rec = {"name": name, "turn": turn, "paths": paths, "kind": kind, "cmd": cmd, "range": " ".join(cmd.split()) if name in SHELLS else (inp.get("offset"), inp.get("limit")),
                       "in": len(json.dumps(inp)) / OCPT, "res": 0.0, "res_chars": 0, "err": False, "err_text": ""}
                calls[b.get("id")] = rec
                records.append(rec)
                if reset:
                    rec["reset"] = True
                    reset = False
        elif e.get("type") == "user":
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict) or b.get("type") != "tool_result":
                    continue
                r = calls.get(b.get("tool_use_id"))
                if r is None:
                    continue
                body = b.get("content")
                chars = 0
                toks = 0.0
                if isinstance(body, str):
                    chars = len(body)
                    toks = chars / CPT
                    text = body
                else:
                    text = ""
                    for p in body or []:
                        if isinstance(p, dict):
                            if p.get("type") == "image":
                                toks += IMAGE
                            else:
                                t = p.get("text", "")
                                chars += len(t)
                                toks += len(t) / CPT
                                text += t
                r["res"] += toks
                r["res_chars"] += chars
                if "<persisted-output>" in text[:200]:
                    r["spill"] = True
                if b.get("is_error"):
                    r["err"] = True
                    r["err_text"] = text[:300]
    if shared is not None:
        shared.update(seen_msg)
    return turn + 1, records, out_tokens


def grade(value, ok, warn, higher=False):
    if higher:
        return "PASS" if value >= ok else ("FAIR" if value >= warn else "FAIL")
    return "PASS" if value <= ok else ("FAIR" if value <= warn else "FAIL")


TAGS = re.compile(r"<(system-reminder|local-command-stdout|local-command-stderr|local-command-caveat|command-message|ide_opened_file|ide_selection)>.*?</\1>", re.S)
SKIP_START = ("This session is being continued", "[Request interrupted", "Caveat:")
SKIP_ANY = ("<task-notification>", "<side-sessions-event>", "<ci-monitor-event>", "<bash-notification>")
PATHISH = re.compile(r"[A-Za-z]:[\\/][^ '\"]+|/[a-z]/[^ '\"]+")


def entries(path):
    seen = set()
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            uid = e.get("uuid")
            if uid and uid in seen:
                continue
            seen.add(uid)
            yield e


def text_of(body):
    if isinstance(body, list):
        return " ".join(str(b.get("text", "")) for b in body if isinstance(b, dict))
    return str(body or "")


def user_turns(paths, since, width):
    rows = []
    for path in paths:
        sid = os.path.basename(path)[:8]
        for e in entries(path):
            if e.get("type") != "user" or e.get("isMeta") or e.get("isCompactSummary") or e.get("isSidechain"):
                continue
            c = (e.get("message") or {}).get("content")
            if isinstance(c, list):
                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
            if not isinstance(c, str):
                continue
            cmd = re.search(r"<command-name>(.*?)</command-name>", c, re.S)
            if cmd:
                args = re.search(r"<command-args>(.*?)</command-args>", c, re.S)
                c = cmd.group(1) + " " + (args.group(1) if args else "")
            c = TAGS.sub("", c).strip()
            ts = e.get("timestamp") or ""
            if not c or c.startswith(SKIP_START) or any(s in c for s in SKIP_ANY) or ts[:10] < since:
                continue
            rows.append((ts, sid, " ".join(c.split())))
    rows.sort()
    for ts, sid, t in rows:
        print("%s %s | %s" % (ts[:16].replace("T", " "), sid, t[:width] + (" ..." if len(t) > width else "")))
    print("%d message(s) in %d transcript(s)" % (len(rows), len(paths)))
    return 0


def errors(paths, since, width, minimum):
    groups, example = collections.Counter(), {}
    total = errs = 0
    for path in paths:
        sid = os.path.basename(path)[:8]
        calls = {}
        for e in entries(path):
            ts = e.get("timestamp") or ""
            c = (e.get("message") or {}).get("content")
            if not isinstance(c, list):
                continue
            for x in c:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_use" and x.get("id") not in calls:
                    calls[x.get("id")] = (x.get("name") or "?", " ".join(json.dumps(x.get("input") or {}).split()))
                    total += ts[:10] >= since
                elif x.get("type") == "tool_result" and x.get("is_error") and ts[:10] >= since:
                    errs += 1
                    name, inp = calls.get(x.get("tool_use_id"), ("?", ""))
                    body = " ".join(text_of(x.get("content")).split())
                    k = (name, re.sub(r"\d+", "N", PATHISH.sub("<path>", body))[:90])
                    groups[k] += 1
                    example.setdefault(k, "%s %s %s" % (ts[:10], sid, inp[:width]))
    print("%d tool call(s), %d error(s) (%.1f%%) in %d transcript(s)" % (total, errs, 100.0 * errs / max(total, 1), len(paths)))
    for (name, key), n in groups.most_common():
        if n < minimum:
            break
        print("%5d %-14s %s" % (n, name[:14], key))
        print("        e.g. %s" % example[(name, key)])
    return 0


def touched(path, key, reads, results=False, width=160):
    found = 0
    want, seen = set(), set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("uuid") in seen:
                continue
            seen.add(rec.get("uuid"))
            msg = rec.get("message") or {}
            if not isinstance(msg.get("content"), list):
                continue
            if msg.get("role") == "user" and want:
                for part in msg["content"]:
                    if isinstance(part, dict) and part.get("type") == "tool_result" and part.get("tool_use_id") in want:
                        want.discard(part.get("tool_use_id"))
                        print("%6s   -> %s%s" % ("", "ERROR " if part.get("is_error") else "", " ".join(text_of(part.get("content")).split())[:width]))
                continue
            if msg.get("role") != "assistant":
                continue
            for part in msg["content"]:
                if not isinstance(part, dict) or part.get("type") != "tool_use":
                    continue
                inp = part.get("input") or {}
                if key not in json.dumps(inp) or (part.get("name") in READERS and not reads):
                    continue
                if results:
                    want.add(part.get("id"))
                name = part.get("name")
                extra = ""
                if name == "Edit":
                    extra = "old %d chars, new %d" % (len(inp.get("old_string", "")), len(inp.get("new_string", "")))
                elif name == "Write":
                    extra = "%d chars" % len(inp.get("content", ""))
                elif name in SHELLS:
                    extra = " ".join(inp.get("command", "").split())[:width]
                found += 1
                print("%6d %s %-10s %s %s %s" % (n, (rec.get("timestamp") or "")[:19], name,
                      (inp.get("file_path") or "")[-60:], extra, (inp.get("description") or "")[:60]))
    print("%d call(s) in %s name %r%s" % (found, os.path.basename(path), key, "" if reads else " (reads skipped; --reads adds them)"))
    return 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("transcript", nargs="?", help="a .jsonl transcript; default the newest one")
    ap.add_argument("--project", help="substring of the project folder when picking the newest transcript")
    ap.add_argument("--list", action="store_true", help="print the offending calls, not only the counts")
    ap.add_argument("--touched", help="instead of grading, list every call whose input names this file or text, oldest first")
    ap.add_argument("--reads", action="store_true", help="with --touched, include Read, Grep and Glob calls")
    ap.add_argument("--results", action="store_true", help="with --touched, print the start of each call's result")
    ap.add_argument("--user-turns", action="store_true", help="instead of grading, print the user's own typed messages, oldest first")
    ap.add_argument("--errors", action="store_true", help="instead of grading, group failed tool calls by tool and error text, with one example each")
    ap.add_argument("--all", action="store_true", help="use every transcript in the --project folders (all projects without --project), not only the newest")
    ap.add_argument("--last", type=int, default=0, help="use the N most recently active transcripts (in the --project folders, or all projects); grading several prints totals, PASS/FAIR/FAIL counts per rule, a table per project and the worst sessions")
    ap.add_argument("--skip", action="append", default=[], help="session id prefix to leave out, e.g. the live session; repeatable")
    ap.add_argument("--since", default="", help="YYYY-MM-DD: with --user-turns or --errors, skip anything earlier")
    ap.add_argument("--width", type=int, default=160)
    ap.add_argument("--min", type=int, default=2, help="with --errors, the smallest group printed")
    a = ap.parse_args()
    if a.transcript:
        paths = [a.transcript]
    elif a.all or a.last:
        paths = sorted((f for f in glob.glob(os.path.join(ROOT, "*", "*.jsonl"))
                        if (not a.project or a.project.lower() in os.path.basename(os.path.dirname(f)).lower())
                        and not any(os.path.basename(f).startswith(s) for s in a.skip)), key=vixio.transcript_time)
        if a.last:
            paths = paths[-a.last:]
    else:
        paths = [p for p in [newest(a.project)] if p]
    if not paths:
        print("no transcript found")
        return 1
    if a.user_turns:
        return user_turns(paths, a.since, a.width)
    if a.errors:
        return errors(paths, a.since, a.width, a.min)
    if a.touched:
        for p in paths:
            touched(p, a.touched, a.reads, a.results, a.width)
        return 0
    if len(paths) > 1:
        return grade_many(paths, a.list, a.width)
    return grade_one(paths[0], a.list)


def measure(path, shared=None):
    n, records, out_tokens = load(path, shared)
    by_turn = collections.defaultdict(list)
    for r in records:
        by_turn[r["turn"]].append(r)
    hist = collections.Counter(len(v) for v in by_turn.values())
    tool_turns = max(len(by_turn), 1)

    last, ranges = {}, {}
    repeats = []
    verify_reads = []
    for r in records:
        if r.get("reset"):
            last.clear()
            ranges.clear()
        for p in r["paths"]:
            if p in last:
                if last[p][0] == "read" and r["kind"] == "read" and r["range"] in ranges.get(p, ()):
                    repeats.append((r["turn"], p))
                if last[p][0] == "write" and r["kind"] == "read" and r["turn"] - last[p][1] <= 1:
                    verify_reads.append((r["turn"], p))
            if r["kind"] == "write":
                ranges.pop(p, None)
            elif r["kind"] == "read":
                ranges.setdefault(p, set()).add(r["range"])
            last[p] = (r["kind"], r["turn"])

    by = collections.defaultdict(collections.Counter)
    for r in records:
        by[r["name"]]["calls"] += 1
        by[r["name"]]["err"] += r["err"]
    solo_edit = sum(1 for v in by_turn.values() if len(v) == 1 and v[0]["name"] == "Edit")
    solo_write = sum(1 for v in by_turn.values() if len(v) == 1 and v[0]["name"] == "Write")
    refusals = [r for r in records if r["err"] and "has not been read" in r["err_text"]]
    overflow = [r for r in records if r.get("spill") or (r["name"] not in READERS and r["res_chars"] > 30000)]
    big_reads = [r for r in records if r["name"] in READERS and r["res_chars"] > 30000]
    heredoc = [r for r in records if r["name"] == "Bash" and halved_shell(r["cmd"])]
    write_run = []
    writes = [(r["turn"], os.path.basename(r["paths"][0])) for r in records if r["name"] == "Write" and r["paths"]]
    for t, base in writes:
        nxt = by_turn.get(t + 1, [])
        if base.endswith((".py", ".ps1", ".sh")) and nxt and all(x["name"] in SHELLS for x in nxt) and any(base in x["cmd"] for x in nxt) and not any(base in x["cmd"] for x in by_turn.get(t, []) if x["name"] in SHELLS):
            write_run.append((t, base))
    shell_res = sorted(r["res"] for r in records if r["name"] in SHELLS) or [0]
    total = len(records)
    errs = sum(r["err"] for r in records)

    rows = [
        ("Batch tool calls", "%.2f calls per tool turn" % (total / tool_turns), grade(total / tool_turns, 1.3, 1.15, True)),
        ("Batch: single-call turns", "%d%% single-call turns" % (hist[1] * 100 // tool_turns), grade(hist[1] * 100 / tool_turns, 60, 80)),
        ("Batch Edit and Write", "%d solo Edit turns, %d solo Write turns" % (solo_edit, solo_write), grade(solo_edit + solo_write, 5, 15)),
        ("Write a script and run it together", "%d scripts run the turn after their Write" % len(write_run), grade(len(write_run), 0, 3)),
        ("Never touch a file twice", "%d same-range re-reads, %d re-read right after an edit" % (len(repeats), len(verify_reads)), grade(len(repeats) + len(verify_reads), 2, 8)),
        ("Prefer Edit over Write", "%d Edit, %d Write" % (by["Edit"]["calls"], by["Write"]["calls"]), grade(by["Edit"]["calls"] / max(by["Write"]["calls"], 1), 1.0, 0.6, True)),
        ("Default to Bash", "%d PowerShell calls, %d errored" % (by["PowerShell"]["calls"], by["PowerShell"]["err"]), grade(by["PowerShell"]["calls"], 0, 3)),
        ("Read outside root before editing", "%d unread-file refusals" % len(refusals), grade(len(refusals), 0, 1)),
        ("Cap large results", "%d results spilled to a file" % len(overflow), grade(len(overflow), 0, 1)),
        ("Read narrowly", "%d reads over 30,000 chars" % len(big_reads), grade(len(big_reads), 2, 6)),
        ("No double backslash in Bash", "%d Bash calls with a double backslash or an unquoted heredoc with a backslash" % len(heredoc), grade(len(heredoc), 0, 1)),
        ("Watch the result tail", "shell median %d tok, max %d" % (shell_res[len(shell_res) // 2], shell_res[-1]), grade(shell_res[len(shell_res) // 2], 600, 1200)),
        ("Low error rate", "%d of %d calls errored" % (errs, total), grade(errs / max(total, 1), 0.03, 0.08)),
    ]
    return {
        "path": path, "turns": n, "calls": total, "out": out_tokens, "rows": rows, "errs": errs,
        "tool_turns": len(by_turn), "hist1": hist[1], "solo_edit": solo_edit, "solo_write": solo_write,
        "edit": by["Edit"]["calls"], "write": by["Write"]["calls"], "ps": by["PowerShell"]["calls"], "ps_err": by["PowerShell"]["err"],
        "repeats": repeats, "verify_reads": verify_reads, "write_run": write_run, "refusals": refusals,
        "overflow": overflow, "big_reads": big_reads, "heredoc": heredoc, "shell":[r["res"] for r in records if r["name"] in SHELLS],
    }


def grade_one(path, show_list):
    m = measure(path)
    print("SESSION AUDIT  %s" % path)
    print("turns %d, tool calls %d, output %s tokens\n" % (m["turns"], m["calls"], format(m["out"], ",")))
    print("%-36s %-48s %s" % ("rule", "measured", "grade"))
    print("-" * 92)
    for rule, measured, g in m["rows"]:
        print("%-36s %-48s %s" % (rule, measured, g))
    if show_list:
        for label, key in (("repeat read", "repeats"), ("re-read right after an edit", "verify_reads"), ("write then run next turn", "write_run")):
            for t, p in m[key][:15]:
                print("  %-26s turn %-4d %s" % (label, t, p))
        for r in m["refusals"] + m["overflow"]:
            print("  %-26s turn %-4d %s %s" % ("refusal" if r in m["refusals"] else "overflow", r["turn"], r["name"], (r["paths"] or [r["cmd"][:60]])[0]))
    return 0


def project_of(path):
    return re.sub(r"^[A-Za-z]--(Projects-Code-Stuff-|Users-[^-]+-)?", "", os.path.basename(os.path.dirname(path)))


def grade_many(paths, show_list=False, width=160):
    ms = []
    shared = set()
    for p in paths:
        try:
            m = measure(p, shared)
        except (OSError, ValueError) as ex:
            print("skipped %s: %s" % (os.path.basename(p), ex))
            continue
        if m["calls"]:
            ms.append(m)
    if not ms:
        print("no tool calls in the chosen transcripts")
        return 1

    def s(key, group=None):
        return sum(len(m[key]) if isinstance(m[key], list) else m[key] for m in (group or ms))

    tt = max(s("tool_turns"), 1)
    days = sorted(vixio.transcript_time(m["path"])[:10] for m in ms)
    shell = sorted(x for m in ms for x in m["shell"]) or [0]
    print("GRADE over %d transcripts, last active %s to %s (UTC, from the last entry)" % (len(ms), days[0], days[-1]))
    print("turns %d, tool calls %d, output %s tokens\n" % (s("turns"), s("calls"), format(s("out"), ",")))
    for label, value in (
        ("calls per tool turn", "%.2f" % (s("calls") / tt)),
        ("single-call tool turns", "%d%%" % (s("hist1") * 100 // tt)),
        ("solo Edit turns / solo Write turns", "%d / %d" % (s("solo_edit"), s("solo_write"))),
        ("scripts run the turn after their Write", "%d" % s("write_run")),
        ("same-range re-reads / re-reads right after an edit", "%d / %d" % (s("repeats"), s("verify_reads"))),
        ("Edit calls / Write calls", "%d / %d" % (s("edit"), s("write"))),
        ("PowerShell calls / errored", "%d / %d" % (s("ps"), s("ps_err"))),
        ("unread-file refusals", "%d" % s("refusals")),
        ("results spilled to a file (paid twice)", "%d" % s("overflow")),
        ("reads over 30,000 chars", "%d" % s("big_reads")),
        ("Bash calls with a double backslash", "%d" % s("heredoc")),
        ("shell result tokens: median / 95th pct / max", "%d / %d / %d" % (shell[len(shell) // 2], shell[int(len(shell) * 0.95)], shell[-1])),
        ("errored calls", "%d of %d (%.1f%%)" % (s("errs"), s("calls"), 100.0 * s("errs") / max(s("calls"), 1))),
    ):
        print("%-46s %s" % (label, value))

    print("\n%-36s %5s %5s %5s" % ("rule, graded per session", "PASS", "FAIR", "FAIL"))
    print("-" * 56)
    for i, row in enumerate(ms[0]["rows"]):
        c = collections.Counter(m["rows"][i][2] for m in ms)
        print("%-36s %5d %5d %5d" % (row[0], c["PASS"], c["FAIR"], c["FAIL"]))

    groups = collections.defaultdict(list)
    for m in ms:
        groups[project_of(m["path"])].append(m)
    print("\n%-30s %4s %6s %7s %6s %7s %5s %4s %4s" % ("project", "sess", "turns", "calls/t", "err%", "reread", "refus", "ovfl", "PS"))
    for name, g in sorted(groups.items(), key=lambda kv: -s("turns", kv[1])):
        print("%-30s %4d %6d %7.2f %5.1f%% %7d %5d %4d %4d" % (
            name[:30], len(g), s("turns", g), s("calls", g) / max(s("tool_turns", g), 1), 100.0 * s("errs", g) / max(s("calls", g), 1),
            s("repeats", g) + s("verify_reads", g), s("refusals", g), s("overflow", g), s("ps", g)))

    print("\nsessions with the most FAIL grades:")
    for m in sorted(ms, key=lambda m: (-sum(r[2] == "FAIL" for r in m["rows"]), -m["turns"]))[:10]:
        fails = [r[0] for r in m["rows"] if r[2] == "FAIL"]
        if fails:
            print("  %s %-24s %5d turns  %s" % (os.path.basename(m["path"])[:8], project_of(m["path"])[:24], m["turns"], "; ".join(fails)))
    if show_list:
        for label, key in (("results spilled to a file", "overflow"), ("reads over 30,000 chars", "big_reads"), ("unread-file refusals", "refusals")):
            items = [(m, r) for m in ms for r in m[key]]
            print("\n%s (%d), largest first:" % (label, len(items)))
            for m, r in sorted(items, key=lambda x: -x[1]["res_chars"])[:40]:
                what = (r["paths"] or [" ".join(r["cmd"].split())])[0]
                print("  %s %-16s %-10s %7d  %s" % (os.path.basename(m["path"])[:8], project_of(m["path"])[:16], r["name"][:10], r["res_chars"], what[:max(width - 50, 40)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
