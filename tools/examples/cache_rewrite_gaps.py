"""Find full-context cache rewrites in Claude Code session logs, group them by the idle gap before each one, and show what a keep-warm ping every N minutes would have cost instead; prices are arguments, so any model can be priced."""
import argparse
import glob
import json
import os
import sys
import tempfile
from datetime import datetime

BUCKETS = [(5, 60, "5-60 min"), (60, 180, "1-3 h"), (180, 480, "3-8 h"), (480, 1440, "8-24 h"), (1440, float("inf"), "over 24 h")]
LIMIT_WORDS = ("hit your", "limit")
MIN_CONTEXT = 40000


def is_limit_message(content):
    if not isinstance(content, list):
        return False
    return any(isinstance(b, dict) and all(w in b.get("text", "") for w in LIMIT_WORDS) for b in content)


def scan(paths, since, spacing, price_in, write_mult, read_mult, until="9999"):
    seen, rows = set(), []
    for path in paths:
        prev, after_limit = None, False
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("type") != "assistant":
                    continue
                m = e.get("message") or {}
                if is_limit_message(m.get("content")):
                    after_limit = True
                    continue
                u, mid, ts = m.get("usage") or {}, m.get("id"), e.get("timestamp", "")
                if not u or not ts or m.get("model") == "<synthetic>" or mid in seen:
                    continue
                seen.add(mid)
                t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                write = u.get("cache_creation_input_tokens", 0)
                ctx = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + write
                if prev and since <= ts < until and ctx > MIN_CONTEXT and write > ctx / 2:
                    gap = (t - prev).total_seconds() / 60
                    cost = write * price_in * write_mult / 1e6
                    pings = int(gap // spacing) * ctx * price_in * read_mult / 1e6
                    rows.append((gap, cost, pings, after_limit, ctx))
                prev, after_limit = t, False
    return rows


def report(rows, since):
    print("full-context rewrites since %s: %d, write cost $%.2f" % (since, len(rows), sum(r[1] for r in rows)))
    print("%-11s %5s %9s %12s %12s %16s" % ("idle gap", "count", "write $", "after limit", "avg context", "pings instead $"))
    for lo, hi, label in BUCKETS:
        sel = [r for r in rows if lo <= r[0] < hi]
        if sel:
            avg = "{:,}".format(sum(r[4] for r in sel) // len(sel))
            print("%-11s %5d %9.2f %12d %12s %16.2f" % (label, len(sel), sum(r[1] for r in sel), sum(1 for r in sel if r[3]), avg, sum(r[2] for r in sel)))
    short = [r for r in rows if r[0] < 5]
    if short:
        print("%-11s %5d %9.2f   compactions, forks, resumes and model switches" % ("under 5 min", len(short), sum(r[1] for r in short)))
    print("a rewrite after a usage-limit stop cannot be prevented: no request runs until the reset, pings included")


def turn(mid, ts, read, write):
    return {"type": "assistant", "timestamp": ts, "message": {"id": mid, "model": "test", "usage": {"input_tokens": 0, "cache_read_input_tokens": read, "cache_creation_input_tokens": write}}}


def selftest():
    limit = {"type": "assistant", "timestamp": "2026-01-01T19:00:00Z", "message": {"content": [{"type": "text", "text": "You've hit your 5-hour limit"}]}}
    events = [
        turn("a", "2026-01-01T10:00:00Z", 99000, 1000),
        turn("b", "2026-01-01T12:00:00Z", 0, 100000),
        turn("b", "2026-01-01T12:00:00Z", 0, 100000),
        limit,
        turn("c", "2026-01-01T20:00:00Z", 0, 100000),
        turn("d", "2026-01-01T20:02:00Z", 100000, 500),
    ]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "session.jsonl")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("not json\n")
            for e in events:
                fh.write(json.dumps(e) + "\n")
        rows = scan([path], "2026-01-01", 30, 4.0, 2.0, 0.05)
    checks = [
        ("two rewrites; the repeated log line and the small turn are not counted", len(rows) == 2),
        ("first gap is 120 minutes, not after a limit stop", abs(rows[0][0] - 120) < 1e-6 and not rows[0][3]),
        ("write cost is 100k tokens x $4 x 2 = $0.80", abs(rows[0][1] - 0.80) < 1e-9),
        ("four 30-minute pings at 100k x $4 x 0.05 = $0.08", abs(rows[0][2] - 0.08) < 1e-9),
        ("second rewrite follows the usage-limit message", rows[1][3] and abs(rows[1][0] - 480) < 1e-6),
    ] if len(rows) == 2 else [("two rewrites found", False)]
    for name, ok in checks:
        print("%s  %s" % ("ok  " if ok else "FAIL", name))
    if all(ok for _, ok in checks):
        print("self-test passed")
        return 0
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--since", default="2000-01-01", help="ISO date; count rewrites from this date on")
    ap.add_argument("--until", default="9999", help="ISO date or time; count rewrites before this, to repeat a published window")
    ap.add_argument("--spacing", type=float, default=30, help="minutes between keep-warm pings (default 30)")
    ap.add_argument("--logs", default=os.path.join(os.path.expanduser("~"), ".claude", "projects"), help="folder of session logs, read as <folder>/*/*.jsonl (default: Claude Code's)")
    ap.add_argument("--input-price", type=float, default=4.0, help="input price in dollars per million tokens (default 4.0, Claude Opus 5.5 list price)")
    ap.add_argument("--write-mult", type=float, default=2.0, help="cache write price as a multiple of input (default 2.0, a one-hour write)")
    ap.add_argument("--read-mult", type=float, default=0.05, help="cache read price as a multiple of input (default 0.05)")
    ap.add_argument("--selftest", action="store_true", help="plant a known log and check every number")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    paths = glob.glob(os.path.join(a.logs, "*", "*.jsonl"))
    if not paths:
        print("no session logs under %s; pass --logs" % a.logs)
        return 1
    report(scan(paths, a.since, a.spacing, a.input_price, a.write_mult, a.read_mult, a.until), a.since)
    return 0


if __name__ == "__main__":
    sys.exit(main())
