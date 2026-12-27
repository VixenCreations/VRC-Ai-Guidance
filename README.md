# VRC-Ai-Guidance

[![Downloads](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/VixenCreations/VRC-Ai-Guidance/traffic-stats/downloads.json)](https://github.com/VixenCreations/VRC-Ai-Guidance/tree/traffic-stats)
[![Views](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/VixenCreations/VRC-Ai-Guidance/traffic-stats/views.json)](https://github.com/VixenCreations/VRC-Ai-Guidance/tree/traffic-stats)
[![Stars](https://img.shields.io/github/stars/VixenCreations/VRC-Ai-Guidance)](https://github.com/VixenCreations/VRC-Ai-Guidance/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/VixenCreations/VRC-Ai-Guidance)](https://github.com/VixenCreations/VRC-Ai-Guidance/commits/main)
[![License](https://img.shields.io/github/license/VixenCreations/VRC-Ai-Guidance)](LICENSE)

A guide for any AI model to learn from, to improve the overall quality of its research, code, models and shaders for VRChat and Unity.

It is the working rulebook of a VRChat creator, opened up for every AI model: how VRChat really behaves, where Unity's traps are, how to write for people, how an AI agent should work to stay cheap and safe, and how to check code nobody on your side wrote. It comes with tested Python tools, example scripts, measured AI costs, and a small study of what five AI models write by default for the same VRChat task, with every sample and every measurement, so anyone can check the claims.

**Author and contact:** https://vixenlicious.carrd.co/

## What is in it

```
AGENTS.md                         always-on rules and the index; read this first
CLAUDE.md, GEMINI.md              short pointers to AGENTS.md for tools that read these names
.github/copilot-instructions.md   the same pointer for GitHub Copilot
.github/FUNDING.yml               the Sponsor button: Patreon, Ko-fi, Gumroad, Jinxxy
.github/workflows/, scripts/      a daily job that keeps download, view and star counts on the traffic-stats branch, and one that adds the pack's ZIP to each release
custom-instructions.txt           a short version for the settings box on chat sites
guidance/
  vrchat/                         platform facts, OSC, ranks, avatar and world creation, every world SDK check and optimization cost, building worlds and in-world games from code, web API, VRChat's own rules, Udon NPCs
  unity/                          MCP for Unity, agent skills, editor UI (IMGUI and UI Toolkit), shader lighting and optimization from our lighting research, shader and editor traps, material and texture tools, world lighting, procedural generation
  writing/                        user-facing copy, internal docs, the banned-word list
  engineering/                    agent working rules, measured AI costs and how to cut them, line endings, overwrites, opt-in changes, bugs versus toggles
  review/                         checking AI-written avatar tools; checking code or packages you did not write
tools/                            tested Python tools, one shared module, and LESSONS.md
  examples/                       small scripts that show the working rules in code, each with a self-test, made to be adapted
skills/
  keep-warm/                      an example agent skill that keeps the prompt cache alive through a break
research/
  README.md                       every body of research behind this guide, with method, size and dates
  sources.md                      the Unity, VRChat and MCP repositories we check facts against, with links
  ai-sample-study.md              five models, one prompt, scored against VRChat's own data
  prompts/ samples/ data/         the exact prompts, every reply unchanged, every measurement
```

## Use it with your AI

**Coding agents that read the repository** find their file automatically:

| Tool | Reads |
|---|---|
| Claude Code | `CLAUDE.md` |
| Gemini CLI | `GEMINI.md` |
| GitHub Copilot | `.github/copilot-instructions.md` |
| Agents that follow the `AGENTS.md` convention | `AGENTS.md` |

All of them lead to `AGENTS.md`, which holds the rules and says which guidance file covers which job.

**Chat sites** (ChatGPT, Copilot, Gemini, Grok, Claude): paste `custom-instructions.txt` into the site's custom instructions or personalization settings. Then attach `AGENTS.md` and the one guidance file your task needs, or add them to a project or knowledge space if the site has one.

**Your own project:** copy `AGENTS.md`, the pointer files, `guidance/` and `tools/` into the project root. Each release also has the whole pack as one ZIP, under Assets on the [Releases page](https://github.com/VixenCreations/VRC-Ai-Guidance/releases).

Load only what a task needs. Reading every file for a small question wastes the model's context, which is also what it costs: see below.

## The rules in one screen

- Check VRChat numbers against the SDK's own data and the official pages, and say where every number came from.
- Mesh Read/Write off on an avatar makes it Very Poor and blocks the upload. An avatar's animations live on the descriptor's playable layers, not the Animator.
- Never claim a feature you have not read in the code. A bug gets fixed, never hidden behind a toggle. Changes to existing user data are opt-in.
- Dry run and show the diff before any large overwrite. Keep each file's own line endings and BOM.
- No em-dashes, curly quotes or jargon in anything a user reads. Say what the user did: Scan, Remove, Apply.
- Batch independent tool calls, never read the same file twice, edit instead of rewriting, and read narrowly.

The full set, with the reason behind each rule, starts in `AGENTS.md`.

## Tools

Python 3.11 or newer (tested on 3.11.9 to 3.15), standard library only except where `tools/README.md` says otherwise. Every tool takes `--help`; tools that change files are dry runs until `--write`.

```
python tools/provenance.py selftest
python tools/census.py guidance --ext .md
python tools/unitypackage.py list Some.unitypackage
python tools/vrc_sdk.py versions
```

The index of all tools, with what each needs, is in `tools/README.md`. The traps each one taught us are in `tools/LESSONS.md`. Five example scripts in `tools/examples/` show the working rules in code. They are written to be changed: an agent adapts them to its own model, prices and log format (`tools/examples/README.md`, "Adapt them to your model").

## What you need

`AGENTS.md`, "What you need", lists the skill to load for each kind of task (UdonSharp, world scenes and upload, a running editor, the Unity command line, editor UI, keep-warm) and every runtime with its version: Python 3.11 or newer, git, Unity 2022.3.22f1, the VRChat Creator Companion, uv for MCP for Unity, Node.js 22.20 or newer for the skills CLI, and the optional ffmpeg, Pillow, Windows SDK fxc and a .NET decompiler. The repositories we check facts against, with links and what each settles, are in `research/sources.md`.

## Unity editor access and agent skills

- **MCP for Unity** lets an agent work inside a running Unity editor: the console, scenes, tests, screenshots, and assets made through Unity's own APIs. Use it only when Unity is running and the user agrees, and not for work that only reads and edits files. Setup, working rules and the traps we hit: `guidance/unity/mcp-for-unity.md`.
- **Agent skills** for Unity and VRChat: VRChat's UdonSharp and World SDK skills, Unity's official skills, and MCP for Unity's skill. Which fit a VRChat project, which do not, and what they miss: `guidance/unity/agent-skills.md`.
- **Load a skill or MCP server only when a task needs it.** Every one installed costs context on every turn.

## What an AI agent costs

Measured from Claude Code session logs on real VRChat and Unity projects (`guidance/engineering/ai-agent-cost.md`):

- **Re-reading the conversation is most of the bill:** about 54% of spend on Claude Opus 5.5, with cache writes about 26% and output about 19%. A turn cost about $0.15 at a 415k-token average context.
- **Repeat reads wasted 7% of all spend.** An edit cost 6.8 times less than rewriting the whole file. The largest 5% of reads carried 30% of read tokens.
- **Batching works:** calls per turn rose from 1.10 to about 1.5 after one rule, and lone edits fell from 76% to under 6%.
- **An idle hour costs a full context rewrite:** 79 of them took 14% of spend in three weeks.
- **Cache writes can be cut:** keep the session warm through a planned break (`skills/keep-warm/`), never switch model mid-session, and keep the always-on rules small. Pings through the breaks would have cost about $27 instead of $130.

The method, and the measuring mistakes we found and fixed, are in the cost guide's "How we measured". Measure your own with `tools/cost_calibrate.py`, `tools/session_audit.py` and `tools/examples/cache_rewrite_gaps.py`.

## The research

`research/README.md` lists every body of research behind this guide, with its method, size and dates: the model study, the cost measurements, the VRChat documentation digests, what the SDK source shows, the tool lessons, the review method, the lighting research and shader cost measurements behind the shader guidance, and our use of MCP for Unity and agent skills.

## How much went into it

These numbers come from the Claude Code session logs of the projects this guide was distilled from, from the first logged session on 2026-07-07 to 2026-12-27. Work outside those sessions has no log and is not counted: testing in VRChat, building in Unity by hand, and everything before July.

| | VRChat and Unity work | Other projects | All |
|---|---|---|---|
| Sessions | 235 | 28 | 263 |
| Active session hours | 442 | 63 | 505 |
| Tokens | 21.6 billion | 2.2 billion | 23.8 billion |
| Cost at list price | about $10,400 | about $1,000 | about $11,400 |

- **VRChat and Unity work** is the shaders and their tools, a streaming tool, a camera, and the agent toolkit in `tools/`. **Other projects** are a bot, a web app and small scripts. The cost study (`guidance/engineering/ai-agent-cost.md`) uses both, because how an agent spends tokens does not depend on the project.
- **Active hours** add up the time between log entries and count any gap over 30 minutes as time away. With a 15-minute cut-off the total is 428 hours; with 60 minutes it is 644. Sessions sometimes ran side by side, so the hours with at least one session open come to 476, over 124 days.
- **Tokens are mostly the model re-reading the conversation:** 23.4 billion cache reads, 312 million new input tokens (cache writes included) and 83 million output tokens, over 60,464 model turns (159 of them from helper agents). A turn that a resumed or forked log copies is counted once.

### Timeline

| Month | Sessions | Active hours | New input / output tokens (millions) | Cache reads (millions) | What happened |
|---|---|---|---|---|---|
| 2026-07, from the 7th | 31 | 57 | 32 / 6.8 | 1,313 | First logged sessions. The avatar shaders rewritten pass by pass without Unity's surface shaders, done on the 16th: about 250 times faster to import |
| 2026-08 | 53 | 84 | 54 / 10.8 | 3,044 | A colour grading shader rebuilt, with its maths checked in Python (14th). The Fibonacci lattice script that the lighting research grew from (31st) |
| 2026-09 | 48 | 102 | 53 / 16.9 | 5,208 | Working rules for agents split out and measured (6th). Agent scripts start to become tested tools (14th). Eight lighting experiments (23rd to 26th). The lighting report published, and its fixes shipped and confirmed in the editor and in VRChat (25th) |
| 2026-10 | 47 | 67 | 44 / 13.4 | 4,001 | The lighting report updated (9th). Daily work in a running Unity editor through MCP for Unity and agent skills |
| 2026-11 | 47 | 106 | 60 / 17.9 | 4,869 | The in-house light baker retired (19th). Unity 6 source added to the reference library (22nd) |
| 2026-12, to the 27th | 37 | 89 | 68 / 17.1 | 4,990 | The cache rewrite study (5th to 25th). VRChat's documentation digested (24th and 25th). The five-model study, every world SDK check, a package review and the editor UI benchmark (26th). A showcase world built and uploaded with an agent (26th and 27th). The shader guide, and a lighting fix it turned up (27th) |

How we counted: each log's turns are priced at the model's list price and counted once, with the same reader as `tools/cost_calibrate.py`. It matches the cost guide's 56,681 turns to 2026-12-25 within 0.7%, the gap being the turns logged later that day. Helper agent logs add their tokens but no hours, because they run inside a session.

## What the study found

Five models answered one prompt for a VRChat avatar tool (`research/ai-sample-study.md`):

- **Scores ranged from 2.5 to 9 out of 10:** Copilot and Claude Opus 5.5 scored 9, ChatGPT and Gemini 5, Grok 2.5.
- **Three of five got mesh Read/Write backwards,** the rule most likely to block an upload. Only one read the avatar descriptor's animation layers.
- **Every model got every published rank limit right,** and none invented an API. The weak spot is VRChat domain knowledge.
- **Jargon, em-dashes and sparse comments are not AI markers in code.** Default model output sits inside the range of tools written before ChatGPT.
- **Independent answers to the same task share up to about 3% of their code.** That is a floor for any claim that one project copied another.

## Check our work

Run `python tools/provenance.py selftest`, then the commands in section 7 of the study. To add a model, send `research/prompts/style-sample.txt` in a fresh chat with memory and custom instructions off, and save the code as `research/samples/<model>/Sample.cs`.

Found a rule that is wrong or out of date? Open an issue with the rule, the official source and its date. Corrections to the study go in its section 8, where our own mistakes are already listed.

## Not affiliated

This project is not affiliated with, endorsed by or approved by VRChat Inc., Unity Technologies, Anthropic, OpenAI, Microsoft, Google or xAI. The VRChat summaries paraphrase official pages and link them; where a summary and an official page disagree, the official page wins. Names and trademarks belong to their owners. The model replies in `research/samples/` are kept unchanged for review.

## License

MIT, see `LICENSE`.
