# The research behind this guide

> Part of VRC-Ai-Guidance. Every rule and number in this repository comes from one of the bodies of work below. Each one lists its method, size, date and data, so anyone can check it or repeat it.

## At a glance

| Research | Method | Size | Dates | Where |
|---|---|---|---|---|
| What AI models write for a VRChat avatar tool | One prompt, five models, fresh chats with memory off; scored against the VRChat SDK's own rank data; style and overlap measured against control repositories | 5 samples, 11 controls, 2 private codebases | 2026-12-26 | `ai-sample-study.md` |
| What an AI coding agent costs | Every API turn's usage in Claude Code logs, priced at each model's list price | 258 session logs, 56,681 turns | 2026-07-07 to 2026-12-25 | `../guidance/engineering/ai-agent-cost.md` |
| Whether working rules change what an agent does | The same logs, split at the date each rule changed | Calls per turn 1.10 before, about 1.45 after | 2026-09-06 to 2026-12-25 | `../guidance/engineering/agent-working-rules.md` |
| Cache rewrites and how to avoid them | Each full-context rewrite grouped by the idle gap before it; the cost of keep-warm pings computed for the same gaps | 79 rewrites, $166 | 2026-12-05 to 2026-12-25 | `../guidance/engineering/ai-agent-cost.md`, `../skills/keep-warm/` |
| VRChat's official documentation | Official pages read and digested, with a link and a date for every claim | docs.vrchat.com (41 guide pages, 249 release notes), creators.vrchat.com (255 pages), every official rule page, the VRChat API specification | 2026-12-24 and 25 | `../guidance/vrchat/` |
| What the SDK and Unity source show | VRChat SDK and Unity C# source read where the docs, skills and models were silent or wrong | VRChat SDK 3.10.5 and later; Unity 2022.3 and 6000.0 reference source | 2026-09 to 2026-12 | `../guidance/unity/shader-and-editor-traps.md` |
| How a VRChat material receives light, and how to shade it the same on every route | Ten numerical experiments in Python and NumPy: line-for-line ports of the shader code against brute-force integrals on a 200,000-point Fibonacci lattice; engine behaviour from Unity's manual, C# source and open-source GPU lightmapper; 19 references, 4 of them SIGGRAPH work. Published as "One Light, Every Route" (https://vixencreations.github.io/VixenToolBox/research.html) | 25 tables, 4 figures, 27 scripts in a public kit; all 26 with a log reproduced on a second setup | 2026-08-31 to 2026-10-09 | `../guidance/unity/shader-lighting-and-optimization.md` |
| What a shader costs, and how to measure it | Unity's `Compiled-*.shader` dumps and per-relock `Editor.log` blocks from avatar and world shader work; six measuring traps that each produced a published wrong number; an fxc compile bisect of a compute shader; Unity 2022.3.22f1's built-in shader includes read for the engine features | 1 compute shader bisected (0.7 s, then a 600 s timeout, then 1.7 s); 1 world pass cut from 2,048 to 256 variants | 2026-06 to 2026-12-27 | `../guidance/unity/shader-lighting-and-optimization.md` |
| What one-off agent scripts taught | Archived agent scratch scripts compiled into tested tools; each tool's traps recorded | Over 300 scripts into 20 tools and one shared module | 2026-09-14 to 2026-12-25 | `../tools/`, `../tools/LESSONS.md` |
| Checking code nobody on your side wrote | Fingerprint overlap in exact and renamed modes, API call sequences and sentence overlap, over full git history, against controls and a same-task AI baseline | One package review, decompiled DLLs, 133 rewritten commits traced | 2026-12-26 | `../guidance/review/provenance.md`, `../tools/provenance.py` |
| Every check in the world SDK | Each Build Panel alert extracted from the SDK source with its trigger condition; whitelists counted; compared with an agent skill's 3.10.7 catalog | About 42 alerts, 315 whitelisted component types, 13 mobile shaders, 7 check layers | 2026-12-26 | `../guidance/vrchat/world-sdk-checks-and-optimization.md` |
| VRChat's world-building docs | Every page under creators.vrchat.com `/worlds/`, `/platforms/`, `/sdk/` and `/common-components/` fetched as text; every limit, number and rule line extracted, then digested with its page | 199 pages, 1,737 fact lines | 2026-12-26 | `../guidance/vrchat/world-sdk-checks-and-optimization.md` |
| Why locked shaders lose baked light | Poiyomi's avatar and World shaders and pass templates, Thry's ShaderOptimizer, Unity's `MaterialEditor` source, and two locked materials from a real project compared with their unlocked source | 3 things baked light needs, 8 failure causes | 2026-12-26 | `../guidance/vrchat/world-sdk-checks-and-optimization.md` |
| What world optimizations cost | Light, shadow, probe, occlusion, LOD, post-processing and audio costs from Silent's SCSS wiki, checked against the SDK and VRChat's docs | 6 wiki pages | 2026-12-26 | `../guidance/vrchat/world-sdk-checks-and-optimization.md` |
| Editor UI speed and memory | Unity's 2022.3 manual and C# reference source, four incidents in our own editor tools, and a benchmark run in Unity 2022.3.22f1: five UI modes at 100, 1,000 and 5,000 rows, plus a static-event leak test | 6 memory problems, 4 incidents, 13 measured runs | 2026-08 to 2026-12-26 | `../guidance/unity/editor-ui-imgui-and-ui-toolkit.md` |
| Building a world and a game inside it with an agent | A showcase world built from editor code over MCP for Unity in two days, uploaded, and tested by the creator in VRChat; every failure written down with its cause and fix | 62 lessons, including the video player's setup and its event map; 1 upload report with 8 failures | 2026-12-26 to 2026-12-27 | `../guidance/vrchat/world-building-lessons.md` |
| Driving Unity from an agent | Daily use of MCP for Unity and agent skills on avatar and shader projects | Three skill sets, one editor bridge | 2026-10 to 2026-12 | `../guidance/unity/mcp-for-unity.md`, `../guidance/unity/agent-skills.md` |

## What holds across all of it

1. **The weak spot is VRChat knowledge, not code.** Every model wrote C# that uses real APIs, and every model got every published rank limit right. Three of five still got mesh Read/Write backwards, the rule most likely to block an upload. The fix is platform facts with sources: `../guidance/vrchat/`.
2. **An agent pays for its context, not its work.** Re-reading the conversation was 54% of spend, repeat reads wasted 7%, and idle cache rewrites took 14%. The fix is how the agent works: `../guidance/engineering/agent-working-rules.md`.
3. **Docs, skills and model memory lag the SDK.** The VRChat skills missed three behaviours that the SDK source shows, and VRChat's own pages change without notice. The fix: read the source when a behaviour matters, and put a date on every digest.
4. **Style does not prove AI use.** Jargon, dashes and sparse comments were already in tools written before ChatGPT, and independent answers to one task shared up to 3% of their code. Only hard markers in git history count, and any copying claim needs a baseline.
5. **Measuring is easy to get wrong.** Our own measuring mistakes are listed: six in the cost guide ("How we measured") and the study's corrections in its section 8. Check a method on a planted case before you trust its number.

## Repeat it

```
python tools/provenance.py selftest                                   # the review method finds what it should, and nothing it should not
python tools/cost_calibrate.py                                        # cost shares, cost per tool call and batching, from your own logs
python tools/examples/cache_rewrite_gaps.py --since 2026-12-01        # your cache rewrites by idle gap
```

The study's own commands are in its section 7. To add a model to the study, send `prompts/style-sample.txt` in a fresh chat with memory and custom instructions off, and save the code as `samples/<model>/Sample.cs`.

## Outside work this builds on

The full list of repositories and manuals we check facts against, with what each one settles, is in `sources.md`.


- **MCP for Unity:** https://github.com/CoplayDev/unity-mcp. Wu and Barnett, "MCP-Unity: Protocol-Driven Framework for Interactive 3D Authoring", SA Technical Communications '25, https://doi.org/10.1145/3757376.3771417
- **Unity's agent skills:** https://github.com/Unity-Technologies/skills
- **Agent skills for VRChat UdonSharp:** https://github.com/niaka3dayo/agent-skills-vrc-udon
- **The skills CLI and directory:** https://skills.sh
- **Model Context Protocol:** https://modelcontextprotocol.io/introduction
- **The `AGENTS.md` convention:** https://agents.md
- **VRChat documentation:** https://docs.vrchat.com and https://creators.vrchat.com
- **Unity C# reference source:** https://github.com/Unity-Technologies/UnityCsReference
- **Silent's SCSS wiki (world lighting, probes, occlusion, post-processing):** https://gitlab.com/s-ilent/SCSS.wiki
- **The fingerprint method behind the overlap checks:** Schleimer, Wilkerson and Aiken, "Winnowing: Local Algorithms for Document Fingerprinting", SIGMOD 2003
