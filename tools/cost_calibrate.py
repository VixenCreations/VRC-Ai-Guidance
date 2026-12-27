"""Re-measure and calibrate the cost model over every transcript: spend shares and cost per turn by period and model, cost per tool call, batching and repeat reads, result tails, the cold-start prefix, and the constants (chars per token for output and for results, image tokens, cache TTL split, fast turns)."""

import argparse
import collections
import datetime
import glob
import importlib.util
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MK2_PATH = os.path.join(HERE, "ClaudeCostAuditMk2.py")
sys.path.insert(0, HERE)
import vixio

_spec = importlib.util.spec_from_file_location("mk2", MK2_PATH)
mk2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk2)
CPT = mk2.CHARS_PER_TOKEN
OCPT = mk2.OUTPUT_CHARS_PER_TOKEN
IMG = mk2.IMAGE_TOKENS
CUTS = "2026-09-06,2026-09-14,2026-09-22,2026-10-01,2026-10-15,2026-10-28,2026-11-21,2026-12-05,2026-12-15,2026-12-25"
COPIES = collections.Counter()
TOOLS = ["Bash", "Edit", "Write", "Read", "PowerShell", "Grep"]


def model_key(t):
    return t["model"] + (mk2.FAST_TAG if t["speed"] == "fast" else "")


def parse(path, skip=None):
    turns, index, tools, events, call_res = [], {}, {}, [], {}
    seen_lines = set()
    foreign, foreign_msgs = set(), set()
    for entry in mk2.read_lines(path):
        uid = entry.get("uuid")
        if uid:
            if uid in seen_lines:
                continue
            seen_lines.add(uid)
        kind = entry.get("type")
        msg = entry.get("message") or {}
        if kind == "assistant":
            mid = msg.get("id") or entry.get("requestId")
            if skip is not None and mid in skip and mid not in index:
                foreign_msgs.add(mid)
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        foreign.add(block.get("id"))
                continue
            if mid not in index:
                use = msg.get("usage") or {}
                det = use.get("output_tokens_details")
                index[mid] = len(turns)
                turns.append({"mid": mid, "ts": entry.get("timestamp") or "", "model": msg.get("model") or mk2.FALLBACK_MODEL,
                              "use": use, "speed": use.get("speed") or "standard", "think": (det or {}).get("thinking_tokens", 0),
                              "has_det": det is not None, "calls": [], "chars": 0, "gap": collections.Counter()})
            ti = index[mid]
            t = turns[ti]
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                bt = block.get("type")
                if bt == "tool_use":
                    inp = block.get("input") or {}
                    payload = json.dumps(inp)
                    t["chars"] += len(payload)
                    t["calls"].append((block.get("name"), inp.get("file_path") or inp.get("notebook_path") or "", (inp.get("offset"), inp.get("limit"))))
                    tools[block.get("id")] = block.get("name")
                    call_res[block.get("id")] = [block.get("name"), 0, ti, False]
                    events.append((ti, "input", block.get("name"), len(payload) / OCPT))
                elif bt == "text":
                    t["chars"] += len(block.get("text", ""))
                    events.append((ti, "text", "(assistant text)", len(block.get("text", "")) / OCPT))
                elif bt == "thinking":
                    events.append((ti, "thinking", "(thinking)", len(block.get("thinking", "")) / OCPT))
        elif kind == "user" and turns:
            at = len(turns) - 1
            g = turns[at]["gap"]
            content = msg.get("content")
            if isinstance(content, str):
                g["text"] += len(content)
                continue
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_result":
                    tid = block.get("tool_use_id")
                    if tid in foreign:
                        continue
                    name = tools.get(tid, "?")
                    body = block.get("content")
                    parts = [{"type": "text", "text": body}] if isinstance(body, str) else (body or [])
                    if block.get("is_error") and tid in call_res:
                        call_res[tid][3] = True
                    for part in parts:
                        if not isinstance(part, dict):
                            continue
                        if part.get("type") == "image":
                            g["img"] += 1
                            events.append((at, "image", name, IMG))
                        else:
                            n = len(part.get("text", ""))
                            g["res"] += n
                            if tid in call_res:
                                call_res[tid][1] += n
                            events.append((at, "result", name, n / CPT))
                elif block.get("type") == "text":
                    g["text"] += len(block.get("text", ""))
                elif block.get("type") == "image":
                    g["img"] += 1
        elif kind == "attachment" and turns:
            turns[-1]["gap"]["attach"] += 1
    COPIES["turns"] += len(foreign_msgs)
    return turns, events, call_res


def period_of(day, cuts):
    label = "before " + cuts[0]
    for i, c in enumerate(cuts):
        if day >= c:
            label = c + (" to " + cuts[i + 1] if i + 1 < len(cuts) else " on")
    return label


def gap_minutes(a, b):
    try:
        return (datetime.datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 60
    except (ValueError, AttributeError):
        return -1


REWRITE_CAUSES = ("idle 60+ min", "idle 5-60 min", "model switch", "other (compact, fork, resume)")


def ctx_of(t):
    u = t["use"]
    return u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("input_tokens", 0) if u else None


def price(t, as_model=None):
    u = t["use"]
    split = u.get("cache_creation") or {}
    w5, w1 = split.get("ephemeral_5m_input_tokens", 0), split.get("ephemeral_1h_input_tokens", 0)
    if not (w5 or w1):
        w5 = u.get("cache_creation_input_tokens", 0)
    r = mk2.rates(as_model or model_key(t))
    return {"read": u.get("cache_read_input_tokens", 0) * r["read"], "write": w5 * r["write_5m"] + w1 * r["write_1h"],
            "output": u.get("output_tokens", 0) * r["output"], "input": u.get("input_tokens", 0) * r["input"]}, w5, w1


def tail_share(sizes, top=0.05):
    if not sizes:
        return 0.0
    s = sorted(sizes, reverse=True)
    k = max(1, int(len(s) * top))
    return 100.0 * sum(s[:k]) / max(sum(s), 1)


def order(label):
    return (0 if label.startswith("before") else 1, label)


def med(xs):
    return statistics.median(xs) if xs else 0


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def parity(paths):
    bad = 0
    for p in paths:
        by_model, count, ev, _ = mk2.parse(p)
        turns, events, _ = parse(p)
        mine, theirs = collections.Counter(), collections.Counter()
        for t in turns:
            u = t["use"]
            mine["read"] += u.get("cache_read_input_tokens", 0)
            mine["out"] += u.get("output_tokens", 0)
        for c in by_model.values():
            theirs["read"] += c["cache_read"]
            theirs["out"] += c["output"]
        for at, kind, name, tok in events:
            mine[kind] += round(tok)
        for at, kind, name, tok, label in ev:
            theirs[kind] += round(tok)
        if len(turns) != count or any(abs(mine[k] - theirs[k]) > 2 + 0.001 * theirs[k] for k in set(mine) | set(theirs)):
            bad += 1
            print("  parity FAIL %s: turns %d vs %d, %s vs %s" % (os.path.basename(p)[:8], len(turns), count, dict(mine), dict(theirs)))
    return bad


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", help="substring of the project folder; default every project")
    ap.add_argument("--cuts", default=CUTS, help="comma separated period start dates (default %(default)s)")
    ap.add_argument("--skip", action="append", default=[], help="session id prefix to leave out, e.g. the live calibration session; repeatable")
    ap.add_argument("--price-as", default="claude-opus-5-5", help="also price every turn at this model (default %(default)s)")
    ap.add_argument("--parity", type=int, default=5, help="check this many transcripts against ClaudeCostAuditMk2.parse first (0 skips)")
    ap.add_argument("--out-md", help="also write the report here")
    ap.add_argument("--last", type=int, default=0, help="only the N most recently active transcripts, counted after --skip")
    a = ap.parse_args()
    cuts = [c.strip() for c in a.cuts.split(",") if c.strip()]
    pattern = os.path.join(mk2.PROJECTS, "*%s*" % a.project if a.project else "*", "*.jsonl")
    paths = sorted(glob.glob(pattern), key=vixio.transcript_time)
    paths = [p for p in paths if not any(os.path.basename(p).startswith(s) for s in a.skip)]
    if a.last:
        paths = paths[-a.last:]
    subs = len(glob.glob(os.path.join(mk2.PROJECTS, "*", "*", "subagents", "*.jsonl")))
    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    if a.parity:
        sample = paths[-a.parity:]
        bad = parity(sample)
        out("Mk2 parity on the %d newest transcripts: %s" % (len(sample), "ok" if not bad else "%d FAILED" % bad))

    per = collections.defaultdict(collections.Counter)
    rw = collections.defaultdict(collections.Counter)
    mod = collections.defaultdict(collections.Counter)
    tool = collections.defaultdict(collections.Counter)
    res_sizes = collections.defaultdict(list)
    prefixes = collections.defaultdict(list)
    out_cal = collections.defaultdict(collections.Counter)
    out_ratio = collections.defaultdict(list)
    res_cal, res_cal_vis, img_cal = [], [], []
    res_w = collections.Counter()
    speeds, ttl = collections.Counter(), collections.Counter()
    synthetic = 0
    seen_mids = set()
    COPIES.clear()
    for path in paths:
        turns, events, call_res = parse(path, seen_mids)
        seen_mids.update(t["mid"] for t in turns)
        ctx = [ctx_of(t) for t in turns]
        resets = mk2.find_resets(ctx)
        reset_set = set(resets)
        count = len(turns)
        real = [t for t in turns if t["use"] and t["model"] != "<synthetic>"]
        synthetic += count - len(real)
        if not real:
            continue
        dominant = collections.Counter(model_key(t) for t in real).most_common(1)[0][0]
        first = next((t for t in real if ctx_of(t)), None)
        if first:
            prefixes[period_of(first["ts"][:10], cuts)].append(ctx_of(first))
        seen_read, seen_range = set(), {}
        prev_real = None
        for i, t in enumerate(turns):
            if i in reset_set:
                seen_read, seen_range = set(), {}
            day = t["ts"][:10]
            p = period_of(day, cuts) if day else None
            n = len(t["calls"])
            if p:
                s = per[p]
                s["turns"] += 1
                s["calls"] += n
                s["single"] += n == 1
            for name, fp, rng in t["calls"]:
                key = os.path.normcase(fp)
                if p and name in ("Edit", "Write"):
                    s[name] += 1
                    s[name + "_solo"] += n == 1
                if name in ("Edit", "Write") and fp:
                    seen_read.discard(key)
                    seen_range.pop(key, None)
                elif name == "Read" and fp:
                    if p:
                        s["Read"] += 1
                        s["repeat"] += key in seen_read
                        s["exact"] += rng in seen_range.get(key, ())
                    seen_read.add(key)
                    seen_range.setdefault(key, set()).add(rng)
            if not t["use"] or t["model"] == "<synthetic>":
                continue
            mk = model_key(t)
            cost, w5, w1 = price(t)
            alt, _, _ = price(t, a.price_as)
            if p and prev_real is not None and ctx[i] and ctx[i] > 40000 and t["use"].get("cache_creation_input_tokens", 0) > 0.5 * ctx[i]:
                gap = gap_minutes(prev_real["ts"], t["ts"])
                cause = REWRITE_CAUSES[2] if prev_real["model"] != t["model"] else REWRITE_CAUSES[0] if gap >= 60 else REWRITE_CAUSES[1] if gap >= 5 else REWRITE_CAUSES[3]
                rw[p]["n"] += 1
                rw[p][cause] += 1
                rw[p]["tokens"] += t["use"].get("cache_creation_input_tokens", 0)
                rw[p]["$"] += cost["write"]
                rw[p]["$" + cause] += cost["write"]
            prev_real = t
            u = t["use"]
            speeds[(t["model"], t["speed"])] += 1
            ttl["5m"] += w5
            ttl["1h"] += w1
            for bucket in ([per[p]] if p else []) + [mod[mk]]:
                bucket["cturns"] += 1
                bucket["ctx"] += ctx[i]
                bucket["out"] += u.get("output_tokens", 0)
                bucket["think"] += t["think"]
                bucket["chars"] += t["chars"]
                bucket["ncalls"] += n
                bucket["w5"] += w5
                bucket["w1"] += w1
                for k, v in cost.items():
                    bucket["$" + k] += v
                bucket["$alt"] += sum(alt.values())
            vis = u.get("output_tokens", 0) - t["think"]
            if t["has_det"] and vis > 0:
                out_cal[t["model"]]["chars"] += t["chars"]
                out_cal[t["model"]]["tokens"] += vis
                if vis >= 300:
                    out_ratio[t["model"]].append(t["chars"] / vis)
            if i + 1 < count and (i + 1) not in reset_set and ctx[i + 1] and turns[i + 1]["model"] != "<synthetic>":
                g = t["gap"]
                delta = ctx[i + 1] - ctx[i]
                o = u.get("output_tokens", 0)
                if g["img"] == 0 and g["res"] >= 8000 and g["text"] <= 1500 and not g["attach"] and delta > 0:
                    est = delta - o - g["text"] / CPT
                    est_vis = delta - (o - t["think"]) - g["text"] / CPT
                    if est > 0:
                        res_cal.append(g["res"] / est)
                        res_w["chars"] += g["res"]
                        res_w["tokens"] += est
                    if est_vis > 0:
                        res_cal_vis.append(g["res"] / est_vis)
                if g["img"] == 1 and g["res"] + g["text"] <= 4000 and not g["attach"]:
                    img_cal.append(delta - o - (g["res"] + g["text"]) / CPT)
        for at, kind, name, tokens in events:
            t = turns[at]
            mk = model_key(t) if t["use"] and t["model"] != "<synthetic>" else dominant
            left = mk2.carry_turns(at, count, resets)
            for scope, rk in (("own", mk), ("alt", a.price_as)):
                r = mk2.rates(rk)
                c = tokens * (r["write_1h"] + left * r["read"]) + (tokens * r["output"] if kind == "input" else 0)
                for grp in ("all", t["model"]):
                    tool[(grp, scope)][name] += c
                    if kind == "input" and scope == "own":
                        tool[(grp, "calls")][name] += 1
        for tid, (name, chars, ti, err) in call_res.items():
            for grp in ("all", turns[ti]["model"]):
                res_sizes[(grp, name)].append(chars / CPT)
                tool[(grp, "errors")][name] += err

    total_turns = sum(c["cturns"] for c in mod.values())
    out("")
    out("COST CALIBRATION over %d transcript(s) in %s, %d API turns priced (%d synthetic or usage-less left out, %d copied into a forked or resumed transcript counted once, %d subagent transcripts not read)" % (
        len(paths), a.project or "every project", total_turns, synthetic, COPIES["turns"], subs))
    out("rates: Anthropic list price of each turn's own model; 1-hour write %sx input, 5-minute %sx; fast mode %s" % (
        mk2.WRITE_MULT_1H, mk2.WRITE_MULT_5M, ", ".join("%s %sx" % kv for kv in mk2.FAST_MULT.items())))
    out("estimates: tool results %.2f chars/token; tool inputs, thinking and assistant text %.2f; an image %d tokens" % (CPT, OCPT, IMG))
    out("")
    out("== Spend by period (own rates; %s column re-prices every turn at %s)" % ("alt", a.price_as))
    out("%-24s %7s %10s %8s %6s %6s %6s %9s %9s %8s" % ("period", "turns", "spend", "$/turn", "read%", "write%", "out%", "avg ctx", "alt$/turn", "5m wr %"))
    for p in sorted(per, key=order):
        s = per[p]
        tot = s["$read"] + s["$write"] + s["$output"] + s["$input"]
        out("%-24s %7d %10s %8.3f %6.1f %6.1f %6.1f %9s %9.3f %8.1f" % (p, s["cturns"], "$%.0f" % tot, tot / max(s["cturns"], 1), pct(s["$read"], tot),
            pct(s["$write"], tot), pct(s["$output"], tot), format(s["ctx"] // max(s["cturns"], 1), ","), s["$alt"] / max(s["cturns"], 1), pct(s["w5"], s["w5"] + s["w1"])))
    out("")
    out("== Full-context cache rewrites by period (a turn whose cache write is over half of a 40,000+ token context), with the cause read from the gap since the previous turn")
    out("%-24s %6s %7s %9s %7s   %s" % ("period", "count", "% turns", "write $", "% spend", "  ".join("%s n/$" % c.split(" (")[0] for c in REWRITE_CAUSES)))
    for p in sorted(per, key=order):
        r, s = rw[p], per[p]
        tot = s["$read"] + s["$write"] + s["$output"] + s["$input"]
        out("%-24s %6d %7.2f %9s %7.1f   %s" % (p, r["n"], pct(r["n"], s["cturns"]), "$%.0f" % r["$"], pct(r["$"], tot),
            "  ".join("%d/$%.0f" % (r[c], r["$" + c]) for c in REWRITE_CAUSES)))
    out("")
    out("== By model (own rates)")
    out("%-22s %7s %10s %8s %6s %6s %6s %9s %8s %8s %8s %6s" % ("model", "turns", "spend", "$/turn", "read%", "write%", "out%", "avg ctx", "out/turn", "think/t", "chars/t", "calls"))
    for m in sorted(mod, key=lambda k: -mod[k]["cturns"]):
        s = mod[m]
        tot = s["$read"] + s["$write"] + s["$output"] + s["$input"]
        tt = max(s["cturns"], 1)
        out("%-22s %7d %10s %8.3f %6.1f %6.1f %6.1f %9s %8.0f %8.0f %8.0f %6.2f" % (m, s["cturns"], "$%.0f" % tot, tot / tt, pct(s["$read"], tot), pct(s["$write"], tot),
            pct(s["$output"], tot), format(s["ctx"] // tt, ","), s["out"] / tt, s["think"] / tt, s["chars"] / tt, s["ncalls"] / tt))
    out("")
    out("== Batching and repeat reads by period (all turns, as rule_effect_audit counted them)")
    out("%-24s %7s %10s %9s %11s %12s %6s %9s %8s" % ("period", "turns", "calls/turn", "1-call %", "Edit solo %", "Write solo %", "Reads", "repeat %", "exact %"))
    for p in sorted(per, key=order):
        s = per[p]
        out("%-24s %7d %10.3f %9.1f %11.1f %12.1f %6d %9.1f %8.1f" % (p, s["turns"], s["calls"] / max(s["turns"], 1), pct(s["single"], s["turns"]),
            pct(s["Edit_solo"], s["Edit"]), pct(s["Write_solo"], s["Write"]), s["Read"], pct(s["repeat"], s["Read"]), pct(s["exact"], s["Read"])))
    out("repeat: a Read of a path already read since the last context reset with no Edit or Write to it since; exact: the same path, offset and limit, so paging through a file does not count")
    out("")
    for grp in ["all"] + [m for m in ("claude-opus-5-5", "claude-opus-5") if (m, "calls") in tool]:
        calls = tool[(grp, "calls")]
        out("== Cost per tool call, %s turns (carry + cache write + output for the payload)" % ("all" if grp == "all" else grp))
        out("%-12s %7s %10s %10s %12s %10s %6s" % ("tool", "calls", "own $", "own $/call", "alt $/call", "result p50", "err %"))
        for name in TOOLS:
            if calls[name]:
                sizes = res_sizes[(grp, name)]
                out("%-12s %7d %10.2f %10.3f %12.3f %10.0f %6.1f" % (name, calls[name], tool[(grp, "own")][name], tool[(grp, "own")][name] / calls[name],
                    tool[(grp, "alt")][name] / calls[name], med(sizes), pct(tool[(grp, "errors")][name], len(sizes))))
        if calls["Edit"] and calls["Write"]:
            out("Write/Edit cost per call: %.2fx own, %.2fx at %s" % (
                (tool[(grp, "own")]["Write"] / calls["Write"]) / (tool[(grp, "own")]["Edit"] / calls["Edit"]),
                (tool[(grp, "alt")]["Write"] / calls["Write"]) / (tool[(grp, "alt")]["Edit"] / calls["Edit"]), a.price_as))
        rs = res_sizes[(grp, "Read")]
        bs = res_sizes[(grp, "Bash")]
        out("result tails: Read top 5%% carry %.1f%% of Read result tokens (max %d), Bash top 5%% %.1f%% (median %d), results over 30,000 chars: %d" % (
            tail_share(rs), max(rs or [0]), tail_share(bs), med(bs), sum(1 for k, v in res_sizes.items() if k[0] == grp for x in v if x * CPT > 30000)))
        out("thinking carry $%.0f, assistant text carry $%.0f" % (tool[(grp, "own")]["(thinking)"], tool[(grp, "own")]["(assistant text)"]))
        out("")
    out("== Cold-start prefix (first turn's context; a resumed session reports its restored context, so trust the median)")
    for p in sorted(prefixes, key=order):
        xs = prefixes[p]
        out("%-24s %4d session(s), median %s, min %s, max %s" % (p, len(xs), format(int(med(xs)), ","), format(min(xs), ","), format(max(xs), ",")))
    out("")
    out("== Calibrations")
    for m, c in sorted(out_cal.items(), key=lambda kv: -kv[1]["tokens"]):
        out("output chars/token %-20s %.3f  (%s chars over %s visible output tokens; per-turn median %.2f over %d turns of 300+ tokens)" % (
            m, c["chars"] / max(c["tokens"], 1), format(c["chars"], ","), format(c["tokens"], ","), med(out_ratio[m]), len(out_ratio[m])))
    if res_cal:
        q = statistics.quantiles(res_cal, n=4) if len(res_cal) > 3 else [0, med(res_cal), 0]
        out("result chars/token (context delta, gaps of 8,000+ result chars, no image or attachment): median %.2f, quartiles %.2f to %.2f, token-weighted %.2f, n=%d; median %.2f if thinking is not re-sent" % (
            med(res_cal), q[0], q[2], res_w["chars"] / max(res_w["tokens"], 1), len(res_cal), med(res_cal_vis)))
    if img_cal:
        out("image tokens (context delta, gaps with one image): median %.0f, max %.0f, n=%d" % (med(img_cal), max(img_cal), len(img_cal)))
    out("cache writes: 5-minute %s tokens, 1-hour %s tokens" % (format(ttl["5m"], ","), format(ttl["1h"], ",")))
    out("speed: " + ", ".join("%s %s x%d" % (m, sp, n) for (m, sp), n in sorted(speeds.items())))
    r = mk2.rates(a.price_as)
    out("at %s one token's 1-hour write equals %.0f turns of carry" % (a.price_as, r["write_1h"] / r["read"]))
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# Cost calibration\n\n```\n" + "\n".join(lines) + "\n```\n")
        print("wrote " + a.out_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
