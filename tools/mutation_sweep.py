"""Mutation sweep: apply one planted source change at a time, run the test command, restore the file byte for byte, and list the changes no test caught; lists and checks anchors until --run, and keeps a restore journal so an interrupted sweep can be undone."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio
import anchored_edit

MARK = "@@@ "
COMPILE_RX = r"could not compile|error\[E\d+\]|error CS\d+|SyntaxError|IndentationError|error: aborting"


def parse_spec(path):
    base = os.path.dirname(os.path.abspath(path))
    lines = vixio.Doc(path).text.split("\n")
    cfg = {"root": base, "cwd": None, "run": None, "timeout": 600, "compile": COMPILE_RX}
    muts, problems, cur, part = [], [], None, None

    def close():
        if cur is None:
            return
        for key in ("old", "new"):
            body = cur.get(key)
            if body is not None:
                while body and not body[-1].strip():
                    body.pop()
                cur[key] = "\n".join(body)
        if cur.get("new") is None:
            problems.append("%s: mutate needs a '@@@ to' block (it may be empty)" % cur["where"])
        elif not cur["old"]:
            problems.append("%s: mutate has no text to change" % cur["where"])
        else:
            muts.append(cur)

    for n, line in enumerate(lines, 1):
        if not line.startswith(MARK):
            if cur is None:
                if line.strip() and not line.lstrip().startswith("#"):
                    problems.append("spec line %d: text outside a mutate block" % n)
                continue
            cur[part].append(line)
            continue
        head, _, rest = line[len(MARK):].strip().partition(" ")
        rest = rest.strip()
        if head == "to":
            if cur is None or cur.get("new") is not None:
                problems.append("spec line %d: '@@@ to' only follows a mutate block, once" % n)
                continue
            cur["new"], part = [], "new"
            continue
        close()
        cur = part = None
        if head in ("run", "cwd", "root", "timeout", "compile-error"):
            if not rest:
                problems.append("spec line %d: %s needs a value" % (n, head))
            elif head == "timeout":
                cfg["timeout"] = float(rest)
            elif head == "compile-error":
                cfg["compile"] = rest
            elif head == "run":
                cfg["run"] = rest
            else:
                cfg[head] = rest if os.path.isabs(rest) else os.path.join(base, rest)
            continue
        if head == "end":
            continue
        if head != "mutate":
            problems.append("spec line %d: unknown marker %r; use run, cwd, root, timeout, compile-error, mutate, to or end" % (n, head))
            continue
        label = ""
        if " -- " in " " + rest:
            rest, _, label = (" " + rest).partition(" -- ")
            rest = rest.strip()
        words = rest.split(" ")
        m = {"where": "spec line %d" % n, "count": 1, "all": False, "lines": False, "label": label.strip(), "old": []}
        while words and (words[0] in ("all", "lines") or re.fullmatch(r"count=\d+", words[0])):
            w = words.pop(0)
            if w.startswith("count="):
                m["count"] = int(w[6:])
            else:
                m[w] = True
        m["file"] = " ".join(words).strip()
        if not m["file"]:
            problems.append("spec line %d: mutate names no file" % n)
            continue
        cur, part = m, "old"
    close()
    if not cfg["run"]:
        problems.append("the spec has no '@@@ run COMMAND'")
    for m in muts:
        m["path"] = m["file"] if os.path.isabs(m["file"]) else os.path.join(cfg["root"], m["file"])
        if not os.path.isfile(m["path"]):
            problems.append("%s: no such file %s" % (m["where"], m["path"]))
    cfg["cwd"] = cfg["cwd"] or cfg["root"]
    return cfg, muts, problems


def mutated(m, text):
    edit = {"op": "delete" if m["lines"] and m["new"] == "" else "replace", "anchor": m["old"], "text": m["new"],
            "count": m["count"], "all": m["all"], "lines": m["lines"]}
    return anchored_edit.apply_edit(text, edit, m["where"])[0]


def line_of(text, needle):
    i = text.find(needle)
    return text.count("\n", 0, i) + 1 if i >= 0 else 0


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def journal_path(spec):
    return os.path.join(os.path.dirname(os.path.abspath(spec)), ".mutation_sweep_journal.json")


def restore_journal(jpath):
    j = json.load(open(jpath, encoding="utf-8"))
    bad = 0
    for path, info in j.items():
        raw = open(info["copy"], "rb").read()
        if sha(raw) != info["sha"]:
            print("  journal copy of %s is damaged; not restored" % path)
            bad += 1
            continue
        open(path, "wb").write(raw)
        ok = sha(open(path, "rb").read()) == info["sha"]
        print("  restored %s %s" % (path, "ok" if ok else "FAILED"))
        bad += not ok
        if ok:
            os.remove(info["copy"])
    if not bad:
        os.remove(jpath)
    return bad


def run_cmd(cfg):
    t0 = time.time()
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    p = subprocess.Popen(cfg["run"], cwd=cfg["cwd"], shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=flags, start_new_session=os.name != "nt")
    try:
        out, _ = p.communicate(timeout=cfg["timeout"])
        return p.returncode, out.decode("utf-8", "replace"), time.time() - t0
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, 9)
        out, _ = p.communicate()
        return None, out.decode("utf-8", "replace"), time.time() - t0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", help="plain-text spec: '@@@ run COMMAND', optional '@@@ cwd/root/timeout/compile-error', then '@@@ mutate [count=N|all] [lines] FILE [-- label]', the text, '@@@ to', the new text")
    ap.add_argument("--run", action="store_true", help="run the sweep; without it the tool lists each mutation, checks its anchor and prints its diff")
    ap.add_argument("--only", help="comma list of mutation numbers to run, e.g. 3,7,12")
    ap.add_argument("--no-baseline", action="store_true", help="skip the unmutated test run (it must pass by default)")
    ap.add_argument("--recheck", action="store_true", help="run the tests once more on the restored tree at the end")
    ap.add_argument("--restore", action="store_true", help="put back the files an interrupted sweep left mutated, from its journal")
    ap.add_argument("--diff-lines", type=int, default=12)
    a = ap.parse_args()

    jpath = journal_path(a.spec)
    if a.restore:
        if not os.path.exists(jpath):
            print("no journal at %s; nothing to restore" % jpath)
            return 0
        return 1 if restore_journal(jpath) else 0
    if os.path.exists(jpath):
        print("A previous sweep was interrupted and may have left these files mutated:")
        for p in json.load(open(jpath, encoding="utf-8")):
            print("  " + p)
        print("run again with --restore first")
        return 1
    if not os.path.isfile(a.spec):
        print("no such spec file: %s" % a.spec)
        return 1
    cfg, muts, problems = parse_spec(a.spec)
    if problems:
        print("SPEC PROBLEMS, nothing run:")
        for p in problems:
            print("  - " + p)
        return 1
    only = {int(x) for x in a.only.split(",")} if a.only else None
    docs, plan = {}, []
    for i, m in enumerate(muts, 1):
        if only and i not in only:
            continue
        d = docs.setdefault(m["path"], vixio.Doc(m["path"]))
        name = "#%d %s:%d%s" % (i, os.path.relpath(m["path"], cfg["root"]), line_of(d.text, m["old"]), (" " + m["label"]) if m["label"] else "")
        try:
            new_text = mutated(m, d.text)
        except ValueError as e:
            print("%-60s SKIP %s" % (name[:60], str(e).split(": ", 1)[-1]))
            continue
        plan.append((i, m, name, new_text))
        if not a.run:
            print(name)
            print(vixio.udiff(d.text, new_text, os.path.basename(m["path"]), 0, a.diff_lines))
    print("%d mutation(s) ready, %d skipped; command: %s (in %s)" % (len(plan), (len(only) if only else len(muts)) - len(plan), cfg["run"], cfg["cwd"]))
    if not a.run:
        print("LIST ONLY, pass --run to sweep")
        return 0
    if not plan:
        return 1

    if not a.no_baseline:
        code, out, secs = run_cmd(cfg)
        if code != 0:
            print("BASELINE FAILS (%s, %.0f s): fix the unmutated tests first. Last output:" % ("timeout" if code is None else "exit %d" % code, secs))
            print("\n".join(out.strip().split("\n")[-15:]))
            return 1
        print("baseline passes (%.0f s)" % secs)

    originals = {p: open(p, "rb").read() for p in docs}
    jdir = os.path.join(os.path.dirname(jpath), ".mutation_sweep_copies")
    os.makedirs(jdir, exist_ok=True)
    tally, survivors, broken = {}, [], []
    try:
        for i, m, name, new_text in plan:
            path = m["path"]
            orig = originals[path]
            copy = os.path.join(jdir, "%d_%s" % (i, os.path.basename(path)))
            open(copy, "wb").write(orig)
            json.dump({path: {"copy": copy, "sha": sha(orig)}}, open(jpath, "w", encoding="utf-8"))
            try:
                open(path, "wb").write(docs[path].encode(new_text))
                code, out, secs = run_cmd(cfg)
            finally:
                open(path, "wb").write(orig)
                if sha(open(path, "rb").read()) != sha(orig):
                    broken.append(path)
                    raise SystemExit("RESTORE FAILED for %s; the journal %s still holds the original" % (path, jpath))
                os.remove(jpath)
                os.remove(copy)
            if code is None:
                verdict = "TIMEOUT"
            elif code == 0:
                verdict = "SURVIVED"
            elif re.search(cfg["compile"], out):
                verdict = "COMPILE-ERROR"
            else:
                verdict = "killed"
            tally[verdict] = tally.get(verdict, 0) + 1
            print("%-13s %-60s %5.0f s" % (verdict, name[:60], secs), flush=True)
            if verdict in ("SURVIVED", "COMPILE-ERROR"):
                survivors.append((verdict, name, m["old"].strip().split("\n")[0][:90]))
    finally:
        try:
            os.rmdir(jdir)
        except OSError:
            pass

    same = all(sha(open(p, "rb").read()) == sha(raw) for p, raw in originals.items())
    print("\n" + ", ".join("%d %s" % (n, v) for v, n in sorted(tally.items())))
    print("every mutated file is byte-identical to its original: %s" % ("yes" if same else "NO"))
    for verdict, name, first in survivors:
        print("  %s %s  %s" % (verdict, name, first))
    if a.recheck:
        code, out, secs = run_cmd(cfg)
        print("recheck on the restored tree: %s (%.0f s)" % ("passes" if code == 0 else "FAILS", secs))
        same = same and code == 0
    return 1 if survivors or not same else 0


if __name__ == "__main__":
    sys.exit(main())
