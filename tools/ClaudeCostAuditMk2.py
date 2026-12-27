"""Attribute Claude Code session cost from ~/.claude/projects/*/*.jsonl transcripts.

Reports where the money went: cache-read of accumulated context, cache-write,
and output. Ranks tool calls by carry cost, which is the tokens a call added to
the context multiplied by the number of turns that re-read it.

Rates come from the `model` field on each turn, so a mixed-model set of sessions
prices correctly. Cache writes price by their real TTL, read from
`usage.cache_creation`: a 1-hour write costs 2x input, a 5-minute write 1.25x.
Carry stops at a context reset, because a /clear or an auto-compaction ends the
re-reading that carry cost measures.

Usage:
    python ClaudeCostAuditMk2.py --recent 6
    python ClaudeCostAuditMk2.py --project MyProject --recent 4
    python ClaudeCostAuditMk2.py path/to/session.jsonl [...]
"""

import argparse
import collections
import glob
import json
import os
import csv
from datetime import datetime

PROJECTS = os.path.expanduser("~/.claude/projects")
CHARS_PER_TOKEN = 2.35
OUTPUT_CHARS_PER_TOKEN = 2.0
IMAGE_TOKENS = 874

MODEL_RATES = {
    "claude-fable-5-1": (10.0, 50.0, 0.025),
    "claude-fable-5": (10.0, 50.0, 0.1),
    "claude-opus-5-5": (4.0, 20.0, 0.05),
    "claude-opus-5": (5.0, 25.0, 0.1),
    "claude-opus-4-8": (5.0, 25.0, 0.1),
    "claude-opus-4-7": (5.0, 25.0, 0.1),
    "claude-opus-4-6": (5.0, 25.0, 0.1),
    "claude-sonnet-5-5": (2.0, 10.0, 0.1),
    "claude-sonnet-5": (2.0, 10.0, 0.1),
    "claude-sonnet-4-6": (3.0, 15.0, 0.1),
    "claude-haiku-5-5": (0.10, 0.50, 0.1),
    "claude-haiku-4-5": (1.0, 5.0, 0.1),
}
FALLBACK_MODEL = "claude-opus-5"
WRITE_MULT_5M = 1.25
WRITE_MULT_1H = 2.0
FAST_TAG = "@fast"
FAST_MULT = {"claude-opus-5-5": 2.0, "claude-opus-5": 2.0}
RESET_FLOOR = 50000
RESET_RATIO = 0.75


UNPRICED = set()


def rates(model):
    base, fast = (model[:-len(FAST_TAG)], True) if model.endswith(FAST_TAG) else (model, False)
    if base not in MODEL_RATES and base != "<synthetic>" and model not in UNPRICED:
        UNPRICED.add(model)
        print(f"[!] no rate for {base}; priced as {FALLBACK_MODEL}. Add it to MODEL_RATES.")
    mult = 1.0
    if fast:
        mult = FAST_MULT.get(base)
        if mult is None:
            if model not in UNPRICED:
                UNPRICED.add(model)
                print(f"[!] no fast-mode rate for {base}; priced at its standard rate. Add it to FAST_MULT.")
            mult = 1.0
    rate_in, rate_out, read_mult = MODEL_RATES.get(base) or MODEL_RATES[FALLBACK_MODEL]
    rate_in, rate_out = rate_in * mult, rate_out * mult
    return {
        "read": rate_in * read_mult / 1e6,
        "write_5m": rate_in * WRITE_MULT_5M / 1e6,
        "write_1h": rate_in * WRITE_MULT_1H / 1e6,
        "input": rate_in / 1e6,
        "output": rate_out / 1e6,
    }


def blended_read_rate(by_model):
    tokens = sum(counter["cache_read"] for counter in by_model.values())
    if not tokens:
        return rates(FALLBACK_MODEL)["read"]
    spend = sum(rates(name)["read"] * counter["cache_read"]
                for name, counter in by_model.items())
    return spend / tokens


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except ValueError:
                continue


def parse(path):
    seen = set()
    turn = -1
    by_model = collections.defaultdict(collections.Counter)
    events = []
    tools = {}
    tool_labels = {}
    context = []
    seen_lines = set()

    for entry in read_lines(path):
        uid = entry.get("uuid")
        if uid:
            if uid in seen_lines:
                continue
            seen_lines.add(uid)
        message = entry.get("message") or {}
        kind = entry.get("type")

        if kind == "assistant":
            mid = message.get("id") or entry.get("requestId")
            if mid not in seen:
                seen.add(mid)
                turn += 1
                use = message.get("usage") or {}
                model = message.get("model") or FALLBACK_MODEL
                if use.get("speed") == "fast":
                    model += FAST_TAG
                usage = by_model[model]
                read = use.get("cache_read_input_tokens", 0)
                write = use.get("cache_creation_input_tokens", 0)
                fresh = use.get("input_tokens", 0)
                usage["cache_read"] += read
                usage["cache_write"] += write
                usage["output"] += use.get("output_tokens", 0)
                usage["input"] += fresh
                usage["turns"] += 1
                split = use.get("cache_creation") or {}
                write_5m = split.get("ephemeral_5m_input_tokens", 0)
                write_1h = split.get("ephemeral_1h_input_tokens", 0)
                if not (write_5m or write_1h):
                    write_5m = write
                usage["write_5m"] += write_5m
                usage["write_1h"] += write_1h
                total = read + write + fresh
                context.append(total if use else None)
                if use and not usage["prefix"]:
                    usage["prefix"] = total

            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_use":
                    tid = block.get("id")
                    tname = block.get("name")
                    inp = block.get("input") or {}
                    tools[tid] = tname
                    payload = json.dumps(inp)
                    
                    label = (
                        inp.get("file_path")
                        or inp.get("path")
                        or inp.get("file")
                        or inp.get("command")
                        or inp.get("action")
                        or ""
                    )
                    label_str = str(label)
                    tool_labels[tid] = label_str
                    
                    # Store full untruncated label
                    events.append((turn, "input", tname, len(payload) / OUTPUT_CHARS_PER_TOKEN, label_str))
                elif btype == "thinking":
                    events.append((turn, "thinking", "(thinking)", len(block.get("thinking", "")) / OUTPUT_CHARS_PER_TOKEN, ""))
                elif btype == "text":
                    events.append((turn, "text", "(assistant text)", len(block.get("text", "")) / OUTPUT_CHARS_PER_TOKEN, ""))
                    
        elif kind == "user":
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    body = block.get("content")
                    tid = block.get("tool_use_id")
                    name = tools.get(tid, "?")
                    label_str = tool_labels.get(tid, "")
                    
                    if isinstance(body, str):
                        events.append((turn, "result", name, len(body) / CHARS_PER_TOKEN, label_str))
                    else:
                        for part in body or []:
                            if not isinstance(part, dict):
                                continue
                            if part.get("type") == "image":
                                events.append((turn, "image", name, IMAGE_TOKENS, label_str))
                            else:
                                events.append((
                                    turn, "result", name,
                                    len(part.get("text", "")) / CHARS_PER_TOKEN,
                                    label_str
                                ))
                                
    return by_model, turn + 1, events, find_resets(context)


def find_resets(context):
    """Return the turn indices where the context was cleared or compacted.

    The carry model assumes a token stays in the context until the session ends.
    A /clear or an auto-compaction breaks that assumption, so carry must stop
    there. Turns with no usage object are synthetic entries. They read no
    context, so they must not count as a drop.
    """
    marks = []
    previous = None
    for index, value in enumerate(context):
        if not value:
            continue
        if previous and previous > RESET_FLOOR and value < previous * RESET_RATIO:
            marks.append(index)
        previous = value
    return marks


def carry_turns(at, count, resets):
    """Turns that re-read a token added at turn `at`, stopping at the next reset."""
    horizon = next((mark for mark in resets if mark > at), count)
    return max(horizon - at - 1, 0)


def last_activity(path):
    with open(path, "rb") as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - 262144))
        tail = fh.read()
    at = tail.rfind(b'"timestamp":"')
    end = tail.find(b'"', at + 13) if at >= 0 else -1
    if end > at >= 0:
        return tail[at + 13:end].decode("ascii", "replace")
    return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%dT%H:%M:%S")


def resolve(args):
    if args.paths:
        return args.paths
    pattern = os.path.join(PROJECTS, "*", "*.jsonl")
    if args.project:
        pattern = os.path.join(PROJECTS, f"*{args.project}*", "*.jsonl")
    found = sorted(glob.glob(pattern), key=last_activity, reverse=True)
    return found[: args.recent]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--recent", type=int, default=6)
    parser.add_argument("--project", default=None)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--out-md", default="claude_cost_report.md", help="Export path for Markdown report")
    parser.add_argument("--out-csv", default="claude_cost_data.csv", help="Export path for CSV data")
    args = parser.parse_args()

    paths = resolve(args)
    if not paths:
        parser.error("no transcripts matched")

    totals = collections.defaultdict(collections.Counter)
    turns = 0
    carry = collections.Counter()
    added = collections.Counter()
    all_events = []
    reset_count = 0
    prefix_total = 0.0

    # Markdown Buffer Setup
    md_lines = [
        "# Claude Session Cost Audit Report",
        f"*Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        "",
        "## Session Summaries",
        ""
    ]

    for path in paths:
        by_model, count, events, resets = parse(path)
        for name, counter in by_model.items():
            totals[name] += counter
        turns += count
        reset_count += len(resets)
        read_tokens = sum(counter["cache_read"] for counter in by_model.values())
        out_tokens = sum(counter["output"] for counter in by_model.values())
        avg = read_tokens / max(count, 1)
        models = "+".join(sorted(by_model))

        # Terminal Output
        print(f"{path}")
        print(f"  -> turns={count:4d} out={out_tokens:8,d} cache_r={read_tokens:12,d} avgctx={avg:9,.0f} resets={len(resets)}")

        # Markdown Output
        md_lines.append(f"**Path:** `{path}`")
        md_lines.append(f"- **Turns:** {count}  |  **Output Tokens:** {out_tokens:,}  |  **Model:** {models}")
        md_lines.append(f"- **Cache Read:** {read_tokens:,}  |  **Avg Context/Turn:** {avg:,.0f}  |  **Context Resets:** {len(resets)}")
        prefix = max((counter["prefix"] for counter in by_model.values()), default=0)
        prefix_cost = prefix * count * blended_read_rate(by_model)
        prefix_total += prefix_cost
        md_lines.append(f"- **Cold-start Prefix:** {prefix:,} tokens (system prompt, tool schemas, "
                        f"skill and MCP listings, CLAUDE.md, MEMORY.md), re-read {count} times = "
                        f"${prefix_cost:,.2f}")
        md_lines.append("")

        for at, kind, name, tokens, label in events:
            remaining = carry_turns(at, count, resets)
            carry[(kind, name)] += tokens * remaining
            added[(kind, name)] += tokens

            all_events.append((tokens * remaining, tokens, remaining, kind, name, label, path))

    cost_read = cost_write = cost_out = cost_fresh = 0.0
    for name, counter in totals.items():
        rate = rates(name)
        cost_read += counter["cache_read"] * rate["read"]
        cost_write += counter["write_5m"] * rate["write_5m"]
        cost_write += counter["write_1h"] * rate["write_1h"]
        cost_out += counter["output"] * rate["output"]
        cost_fresh += counter["input"] * rate["input"]
    grand = cost_read + cost_write + cost_out + cost_fresh

    read_rate = blended_read_rate(totals)
    total_read_tokens = sum(counter["cache_read"] for counter in totals.values())
    total_out_tokens = sum(counter["output"] for counter in totals.values())
    attributed = sum(carry.values()) * read_rate

    per_turn_read = total_read_tokens / max(turns, 1) * read_rate
    model_line = ", ".join(
        f"{name} x{counter['turns']}" for name, counter in sorted(totals.items()))

    # Print Summary
    summary_text = (
        f"\n{turns} API turns across {len(paths)} sessions ({model_line})\n"
        f"cache_read ${cost_read:,.0f} ({(cost_read/grand*100) if grand else 0:.0f}%) | "
        f"cache_write ${cost_write:,.0f} ({(cost_write/grand*100) if grand else 0:.0f}%) | "
        f"output ${cost_out:,.0f} ({(cost_out/grand*100) if grand else 0:.0f}%) | TOTAL ${grand:,.0f}\n"
        f"average context per turn: {total_read_tokens/max(turns,1):,.0f} tokens "
        f"(~${per_turn_read:.2f} per turn to exist, ~${grand/max(turns,1):.2f} all in)\n"
        f"carry attributed to the table below: ${attributed:,.0f} of ${cost_read:,.0f} cache read "
        f"({(attributed/cost_read*100) if cost_read else 0:.0f}%); the rest is the always-on prefix "
        f"and user turns\n"
        f"cold-start prefix: ${prefix_total:,.0f} "
        f"({(prefix_total/cost_read*100) if cost_read else 0:.0f}% of cache read)"
    )
    print(summary_text)

    # Markdown Summary
    md_lines.extend([
        "## Total Cost Summary",
        f"- **API Turns:** {turns} across {len(paths)} sessions",
        f"- **Models:** {model_line}",
        f"- **Cache Read:** ${cost_read:,.2f} ({(cost_read/grand*100) if grand else 0:.0f}%)",
        f"- **Cache Write:** ${cost_write:,.2f} ({(cost_write/grand*100) if grand else 0:.0f}%)"
        f"  |  5m {sum(c['write_5m'] for c in totals.values()):,} tok, 1h {sum(c['write_1h'] for c in totals.values()):,} tok",
        f"- **Output:** ${cost_out:,.2f} ({(cost_out/grand*100) if grand else 0:.0f}%)",
        f"- **Uncached Input:** ${cost_fresh:,.2f}",
        f"- **Total Estimated Cost:** **${grand:,.2f}**",
        f"- **Average Context:** {total_read_tokens/max(turns,1):,.0f} tokens per turn "
        f"(~${per_turn_read:.2f} per turn to exist, ~${grand/max(turns,1):.2f} all in)",
        f"- **Context Resets:** {reset_count} (carry stops at each one)",
        f"- **Cold-start Prefix Total:** ${prefix_total:,.2f} "
        f"({(prefix_total/cost_read*100) if cost_read else 0:.0f}% of cache read). This is the "
        f"floor every session pays before any work. Trim it by loading fewer skills and MCP "
        f"servers, and by keeping CLAUDE.md and MEMORY.md lean.",
        f"- **Carry Attributed:** ${attributed:,.2f} of ${cost_read:,.2f} cache read "
        f"({(attributed/cost_read*100) if cost_read else 0:.0f}%). The remainder is the always-on "
        f"prefix (system prompt, tool schemas, CLAUDE.md, MEMORY.md) and user turns, which the "
        f"per-tool table cannot attribute.",
        "",
        "## Cost by Tool / Action",
        "| Kind / Tool | Tokens Added | Carry Tokens | Carry Cost ($) |",
        "|---|---|---|---|"
    ])

    print(f"\n{'kind / tool':38s} {'added':>10s} {'carry_tok':>13s} {'carry $':>9s}")
    for key, value in carry.most_common(args.top):
        tool_name = (key[0] + ' ' + str(key[1]))[:38]
        carry_cost = value * read_rate
        print(f"{tool_name:38s} {added[key]:10,.0f} {value:13,.0f} {carry_cost:9,.2f}")
        md_lines.append(f"| {key[0]} {key[1]} | {added[key]:,.0f} | {value:,.0f} | ${carry_cost:,.2f} |")

    print("\nworst single additions by carry cost")
    md_lines.extend([
        "",
        "## Worst Single Additions by Carry Cost",
        "| Carry Cost ($) | Tokens | Remaining Turns | Kind | Tool | Target File / Command | Session JSONL Path |",
        "|---|---|---|---|---|---|---|"
    ])

    for cost, tokens, remaining, kind, name, label, src in sorted(all_events, reverse=True)[: args.top]:
        item_cost = cost * read_rate
        # Keep terminal display truncated so output columns don't break
        print(f"  ${item_cost:7,.2f} {tokens:8,.0f}tok x{remaining:4d} turns  {kind:8s} {str(name)[:24]:24s} {label[:45]}")
        print(f"      Path: {src}")
        
        # Full untruncated target file/command in Markdown table
        target_display = f"`{label}`" if label else "*N/A*"
        md_lines.append(f"| ${item_cost:,.2f} | {tokens:,.0f} | {remaining} | {kind} | {name} | {target_display} | `{src}` |")

    # Write Markdown file
    with open(args.out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    print(f"\n[+] Generated Markdown report at: {args.out_md}")

    # Write CSV file
    with open(args.out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Session_JSONL_Path", "Kind", "Tool_Name", "Tokens_Added", 
            "Remaining_Turns", "Carry_Tokens", "Carry_Cost_USD", "Target_File_Or_Command"
        ])
        
        for cost, tokens, remaining, kind, name, label, src in sorted(all_events, reverse=True):
            writer.writerow([
                src, kind, name, round(tokens), remaining, 
                round(cost), round(cost * read_rate, 6), label
            ])
            
    print(f"[+] Generated full CSV dataset at: {args.out_csv}")


if __name__ == "__main__":
    main()