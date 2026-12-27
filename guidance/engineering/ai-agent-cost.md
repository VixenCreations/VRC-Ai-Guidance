# What an AI coding agent costs, measured

> Part of VRC-Ai-Guidance. Measured from Claude Code session logs on real VRChat and Unity projects, 2026-07 to 2026-12, with `tools/cost_calibrate.py` and `tools/examples/cache_rewrite_gaps.py`. The method, and the mistakes we made measuring, are in "How we measured". The prices are Anthropic's list prices for the models named. Other providers price and cache differently: take the levers, re-measure the numbers.

## Where the money goes

On Claude Opus 5.5 ($4 input and $20 output per million tokens, cache reads at 0.05 times input), over 34,347 real turns measured on 2026-12-25:

| Share of spend | Opus 5.5 | Opus 5 |
|---|---|---|
| Re-reading the context already in the conversation | about 54% | about 71% |
| Writing new context into the cache | about 26% (30% from 2026-12-05) | about 17% |
| Output | about 19% | about 12% |
| Cost of one turn, all in | about $0.151 at a 415k-token average context | about $0.243 |

**The context is the cost.** Every token in the conversation is paid for again on every later turn. A large file read early is carried for the rest of the session: the worst single read in the corpus, 33,159 tokens, was carried for 453 turns and cost $7.51.

## The levers, in order

1. **Never touch the same file twice.** 2,529 repeat reads and 368 re-opens of a just-edited file wasted $305, 7% of all spend; 918 of them happened inside one turn.
2. **Edit, do not rewrite.** An edit call cost $0.027 against $0.181 for a full-file write on Opus 5.5 turns (6.8 times; 5.3 times over the whole corpus).
3. **Read narrowly and watch the tail.** The largest 5% of reads carried 29.8% of all read tokens. A typical shell result is about 400 tokens; the 13,000-token one is the problem. A result over 30,000 characters is saved to a file and read again, so it is paid twice.
4. **Use the shell that works.** 13.1% of PowerShell calls failed against 1.1% of Bash on Opus 5.5 (12.4% and 1.5% over all models). A retry costs a turn.
5. **Keep generated scripts small.** Running a script is cheap; writing a large one is not.

## The cache

- **Adding a token costs its cache write at once, then its carry.** On Opus 5.5 a one-hour cache write costs 2 times input against a 0.05 times read, so one token's write equals 40 turns of carry (20 on Opus 5). Nothing added late is free.
- **The cache lives on the provider's servers for one hour after its last use.** After that, the next turn rewrites the whole context at the write price. A model switch mid-session does the same.
- **Claude Code writes mostly one-hour entries.** A five-minute entry costs 1.25 times input. Five-minute writes were 10% of written tokens before 2026-09-06, between 0 and 9% in each period since, and none from 2026-12-15 to 12-25.
- From 2026-12-05 to 12-25, 79 full-context rewrites took 14% of spend ($166). 52 came after 1 to 24 hours idle ($130), and 16 after a usage-limit stop, which nothing can prevent. A small ping every 30 minutes through the planned breaks would have cost about $27 instead of $130.

**Full-context rewrites by the idle gap before them,** 2026-12-05 to 12-25 (`tools/examples/cache_rewrite_gaps.py --since 2026-12-05 --until 2026-12-26`):

| Idle gap | Rewrites | Write cost | After a usage-limit stop | Pings every 30 minutes instead |
|---|---|---|---|---|
| 5 to 60 minutes | 4 | $6 | 0 | $0 |
| 1 to 3 hours | 34 | $78 | 7 | $7 |
| 3 to 8 hours | 13 | $35 | 6 | $8 |
| 8 to 24 hours | 5 | $17 | 0 | $12 |
| over 24 hours | 7 | $18 | 3 | $98 |
| under 5 minutes (compaction, fork, resume) | 16 | $11 | 0 | does not apply |

## Cutting cache writes

Cache writes rose to 29 to 31% of spend after 2026-12-05, more than output. In order of what they saved or would have saved:

1. **Keep the session warm through a planned break of 1 to 24 hours.** A turn that only reads the cache costs 0.05 times input and resets the hour. At 330k tokens of context on Opus 5.5 a ping costs about $0.07 and a rewrite about $2.60. The method is in `skills/keep-warm/SKILL.md`. It does not pay after a usage-limit stop (no request runs), past 24 hours (48 pings cost more than one rewrite), for a short session, or for one that will not be resumed.
2. **Do not switch model or speed mode in the middle of a session.** Caches are kept per model, so a switch rewrites the whole context: at 342k tokens on Opus 5.5, $2.73 at once.
3. **Keep the always-on prefix small and stable.** The median first turn of a session was 95k tokens: system prompt, tool schemas, skill and MCP listings, rules files and memory index. Every session writes it once and re-reads it on every turn; on 2026-09-06 it was 27% of all cache reads.
   - **Check what your agent loads automatically.** For 16 days one agent loaded every file in a folder named `rules/` into every session, 197,703 bytes, until the folder was renamed.
   - **Split long rules** into a short always-on core and files read on demand. Install only the skills and MCP servers a project uses.
4. **Do not add large content late.** A 10,000-token dump costs $0.08 to write on Opus 5.5 the moment it lands, then its carry on every later turn.
5. **End a context once it has served its purpose.** A compaction or a new session stops the carry, but it also writes a new cache: 16 rewrites under 5 minutes, from compactions, forks and resumes, cost $11.

**Additions no tool call accounts for** (2026-09-06, 17,818 turns):
- 11,200 automatic insertions added 5.41 million tokens: queued user messages, snapshots of files changed outside the agent, the skill listing, reminders.
- Thinking blocks added 3.91 million more. Thinking carry over the whole corpus was $848.

## How we measured

1. **Data.** 258 Claude Code session logs (JSONL) from VRChat and Unity projects, 2026-07-07 to 2026-12-25: 56,681 priced API turns. Each assistant message carries a `usage` object: input, output, cache read, and cache write, split into five-minute and one-hour entries.
2. **Prices.** Each turn is priced at the list price of the model it ran on. A second column re-prices every turn at one model, which separates a model change from a change in how the agent works.
3. **Count each turn once.** Logs repeat lines, so each message id counts once. A forked or resumed session copies its parent's turns into a new log, and those copied turns count once (3,359 of them). Turns with no usage, and placeholder turns, are left out (230).
4. **Carry.** A token added at turn N is re-read on every later turn until a compaction or a clear. Its carry is tokens times remaining turns times the read price. Carry plus its write and output gives the cost of each tool call.
5. **Tokens per payload.** The logs give tokens per turn, not per tool result, so a payload's tokens are estimated from its characters at a measured ratio. The ratio is the growth in context between two turns divided by the characters added:
   - tool results 2.36 characters per token (median; quartiles 2.15 to 2.57; 1,382 cases);
   - model output 2.03;
   - an image 793 tokens (median; 434 cases).

   The common guess of 4 characters per token would halve every estimate.
6. **A full-context rewrite** is a turn whose cache write is over half of a context above 40,000 tokens. Its cause comes from the gap since the previous turn, and from whether a usage-limit message came first.
7. **Batching** is calls per turn, the share of one-call turns, and the share of edits and full writes sent alone.
8. **A repeat read** is a read of a path already read since the last context reset, with no edit since. An exact repeat also has the same offset and limit.
9. **Before and after.** Periods are split at the date a rule changed, and every period is reported, not only the best.

**Our own measuring mistakes, found and fixed, so you can avoid them:**
- The first dollar figures were 2.8 times too high: the script used an older model's prices for every turn.
- A six-session sample made two claims that the full set of logs did not support.
- A resumed session's copied turns were counted twice, which inflated the early batching gain.
- A model missing from the price table was priced as another model without a warning, 1.88 times too high. The table now warns.
- One call that read two ranges of one file was counted as a repeat of itself: 674 of 696 reported repeats. The true count was 22.
- Repeated log lines inflated the per-tool carry of five sessions. Dollar totals were never affected, because usage counts once per message id.

## Batching

Measured on 2026-09-06 over 17,818 turns: edits were sent alone in 76.2% of their 4,284 calls and full writes in 97.7%, while reads (60.3%) and searches (45.3%) were already batched better. 76% of full writes were scratch scripts, and 984 of them were written alone and run a turn later, about $250 of extra turns. After a "batch independent calls" rule: 1.10 calls per turn before, 1.53 from 2026-11-21, 1.46 from 2026-12-05; lone edits fell from 76% to 2 to 6% and lone writes from 98% to 9%. In 20 checked pairs of a script written and run in the same turn, none ran before its file existed.

## Rules of thumb for sizing

- Tool results ran about 2.35 characters per token and the model's own output about 2.0, so a 30 KB source file is about 13,000 tokens.
- An image costs about 870 tokens.
- Do not contort a workflow to save on images, searches, edit results, short shell commands or retries: they are cheap.

## Measure your own

```
python tools/cost_calibrate.py                     # spend shares, cost per turn and per tool call, by period and model
python tools/session_audit.py --last 20            # grade recent sessions against the batching and re-read rules
python tools/ClaudeCostAuditMk2.py --recent 4      # where one project's money went
python tools/examples/cache_rewrite_gaps.py --since 2026-12-01   # rewrites by idle gap, and what keep-warm pings would cost
```

`cache_rewrite_gaps.py` takes your model's prices as arguments (`--input-price`, `--write-mult`, `--read-mult`); the others keep theirs in a table.

These read Claude Code's own session logs (`~/.claude/projects`). Prices per model are in `tools/ClaudeCostAuditMk2.py`; update them when the provider's prices change. A forked or resumed session copies earlier turns into a new log: count each turn once, or the numbers inflate.
