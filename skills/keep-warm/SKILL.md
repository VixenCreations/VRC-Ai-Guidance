---
name: keep-warm
description: >-
  Keep this session's prompt cache alive through a break, so coming back does not re-write the whole context at twice the input price. Use when the user says they are stepping away and will come back to this same session ("brb", "back in 2 hours", "keep this warm", "going to bed, pick up in the morning"), types /keep-warm with or without a duration, or asks to stop it ("stop keep-warm", "/keep-warm stop"). Not for a usage-limit stop, where no request can run until the reset.
---

# Keep warm

The prompt cache lives on the provider's servers, not in the local transcript. A cached prefix stays for 1 hour after its last use. After that, the next turn sends the whole history again and the servers write it to the cache again, at 2 times the input price. The local log cannot stand in: only the model servers can build the cache.

A turn that only reads the cache costs 0.05 times input and resets the hour. So a short ping every 30 minutes keeps a paused session warm for a small part of the cost of one rewrite.

**Measured 2026-12-05 to 12-25 on Claude Code logs** (`tools/examples/cache_rewrite_gaps.py`): 79 full-context rewrites cost $166, 14% of spend. 52 came after 1 to 24 hours idle and cost $130. Pings every 30 minutes through those gaps would have cost about $27. At 330k tokens of context on Claude Opus 5.5 a rewrite is about $2.60 and a ping about $0.07.

This skill is written for Claude Code's scheduled tasks (`CronCreate`, `CronList`, `CronDelete`). On another agent, use its own scheduler, keep the same timing, and re-measure the prices for your model.

## When it does not pay

- **After a usage-limit stop:** no request runs until the reset, pings included. 16 of the 79 rewrites were these. Say so instead of scheduling.
- **A break over 24 hours:** 48 pings cost more than the one rewrite. Let the cache expire.
- **A short session** (well under 100k tokens of context): the rewrite costs under $0.80. Say that, and schedule only if the user still wants it.
- **A session that will not be resumed:** every ping is lost. Ask if that is unclear.

## Start

Duration from the user's words, default 3 hours, at most 24.

1. `CronCreate`, recurring, cron `17,47 * * * *`, prompt exactly:
   `keep-warm ping. Reply with the single word ok. No tools, no other text.`
   The two minutes give 30-minute spacing, so every ping lands well inside the hour even with the scheduler's own offset.
2. `CronCreate`, not recurring, pinned to the end time in local time (minute, hour, day of month, month), prompt:
   `keep-warm ended: call CronDelete with id <the id from step 1>, then reply with: keep-warm stopped.`
3. Tell the user, in two or three lines: when it ends (the end time the tool reports), the cost per hour (two pings, each about the current context in tokens times the cache read price), and that pings fire only while the session is idle and end when the session closes.

## On each ping

Reply `ok` and nothing else. No tools, no summary, no plan update. Every word of a reply is output now and carry on every later turn.

## Stop

On `/keep-warm stop`, or when the user says they are back and want it off: `CronList`, then `CronDelete` each keep-warm job (the ping and the end job). Confirm in one line.

If the user comes back and starts working without stopping it, leave the jobs: they end on their own, and a ping in a short idle gap costs a few cents.
