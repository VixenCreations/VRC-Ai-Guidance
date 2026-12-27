# VRC-Ai-Guidance: instructions for AI models

Read this file first. It holds the rules that apply to every task, and an index of the guidance files to read when a task needs them. Every guidance file is plain Markdown and stands on its own, so you can open only the one you need.

## Always on

### Check the source, not your memory

- **VRChat numbers come from VRChat's own data.** Performance rank limits live in the SDK's level assets (`com.vrchat.base/.../Validation/Performance/StatsLevels/Windows` and `/Quest`). SDK type names live in the SDK's DLL metadata. Official pages change: link the page and re-check a number before you ship anything built on it. Summaries are in `guidance/vrchat/`.
- **Never write a capability claim you have not read in the code.** Docs, tooltips, store text and changelogs say only what the code does. If you cannot point at the file and line, the claim does not ship.
- **Say what you checked and how.** A number needs its source, its date and its method. "Verified" without a method is not verification.

### The VRChat rules models get wrong most often

- **Mesh Read/Write off on any avatar mesh makes the avatar Very Poor and blocks the upload.** Never default it off and never advise turning it off for an avatar.
- **An avatar's animations live on the VRChat avatar descriptor's playable layers** (Base, Additive, Gesture, Action, FX), not on the Animator component's controller. Read those layers before you call a blend shape, object or parameter "unused".
- **Visemes and eyelids drive blend shapes without any animation clip.** The descriptor names them. Treat them as used.
- **Texture memory depends on the format first, then resolution.** Count bits per pixel by format over the real mip chain.
- **Prove a thing is unused before a tool destroys it,** and keep the original: write a trimmed copy, keep undo, log every change.
- **A big third-party prefab (a video player such as ProTV) is not finished when it is placed.** Its own editor checks wire most of its controls at Play mode or build time, and a failed check can let a broken build through. Run its setup, prove the wiring from code (every control has a listener with a live target), save, then upload (`guidance/vrchat/world-building-lessons.md`).
- **World geometry needs a shader that can bake:** a Meta pass, the lightmap variants, and the material's Global Illumination set to Baked for its glow. Avatar shaders (Poiyomi's avatar variants) skip every lightmap variant and have no Meta pass, so they bake nothing. Locking freezes every bake value as a constant: change it, then lock again (`guidance/vrchat/world-sdk-checks-and-optimization.md`).

### Code

- **A bug gets fixed, never switched.** If it is a defect, fix it in the default path, even when someone asked for a toggle. A clamp that hides a defect stays on, and the source still gets found and fixed.
- **Behaviour that changes existing user data ships opt-in,** with the old behaviour as the default. Prove the new path is identical when it is off.
- **Confirm before a large or consequential overwrite.** Dry run first, show the full before and after, then write, and give the exact undo.
- **Edit the authoring copy, never the deployed copy** that Unity compiles from.
- **Unity assets are made through Unity's APIs,** never by hand-writing their YAML. Make generators idempotent.
- **Detect a VRChat SDK feature by its member, never by a version number.**
- **Unity UI text uses TextMeshPro,** never legacy uGUI `Text`.
- **Use single-line comments.** No multi-line comment blocks.
- **Never commit, push, publish or build a release for the owner** unless they ask in so many words.

### Working as an agent

- **Batch independent tool calls in one turn,** never read the same file twice, edit instead of rewriting a whole file, and read only the lines you need. Re-reading the conversation is most of what an agent costs.
- **Check `tools/` for a tested tool before you write a one-off script,** and start new scripts from `tools/examples/`.
- **Never test for an invisible character through the shell;** count bytes from Python (`tools/census.py`).
- **When told to keep going through a list, keep going** until a named checkpoint, a real decision, a problem or the end.
- **Surface a real problem you find outside the task** near the top of your reply, with the file, the number and the options.
- **Use the live Unity editor (MCP for Unity) only when Unity is running and the user agrees,** and load a Unity or VRChat skill only when the task needs it. Work that only reads and edits files needs neither.
- **Do not switch model in the middle of a session,** and offer to keep the session warm before a planned break of 1 to 24 hours: either avoids a full rewrite of the cache.

### Shaders

- **One light must look the same on every route it can take:** per pixel, per vertex, light probes, VRC Light Volumes, LTCGI, VRSL and lightmaps. Unity moves a light between routes as it or the object moves, so every lighting control (terminator, rim, wrap) must reach probes and Light Volumes too, through SH band weights.
- **Use what Unity gives a shader,** and match its conventions: the `ForwardAdd` pass, per-vertex lights read in the pixel stage, probe blending and box projection, Unity's roughness-to-mip mapping, the stereo and instancing macros in every pass, and Unity's direct specular scale (`UNITY_PI` in `UnityStandardBRDF.cginc`). `unity_SHAr.w` is not the L0 band: Unity folds part of L2 into it.
- **Measure cost from Unity's own output:** the `Stats` lines in `Compiled-*.shader` (read the temp register count) and per-relock blocks of `Editor.log`. Never quote `ParsedCombinations` or `insize` as a cost.
- **Keep keywords local, uniquely prefixed and few.** Declare mutually exclusive ones as one set, and make a feature a runtime branch when it gates no sampler and no heavy include. The details, the measured lighting rules and the SIGGRAPH papers behind them are in `guidance/unity/shader-lighting-and-optimization.md`.

### Writing

- **No AI writing tells:** no em-dash, no en-dash standing in for one, no curly quotes, and no "not just X, it's Y" construction. Use a plain hyphen, comma, colon, parentheses or a new sentence.
- **User-facing text answers two questions and stops:** what does this do, and how do I use it. Friendly, brief, plain words.
- **No jargon in anything a user reads:** execute, initialize, purge, cull, strip, topology, pipeline, architecture, protocol, system, anomaly, heuristic, nuke, forensic, surgical, sterile, engine, and the rest of the list in `guidance/writing/style.md`. Say what the user did: Scan, Remove, Apply.
- **No filler:** "as always", "of course", "it is worth noting", sentences that restate a heading.

### VRChat's own rules

- Never say or imply that VRChat made, endorses or approves your work.
- Never ask for, store or forward anyone's VRChat login, password or session token.
- Never decompile the VRChat client or SDK, and never ship SDK files in a package or a public repository.
- The details, page by page, are in `guidance/vrchat/rules-terms-and-brand.md`.

## What you need

**Skills to load, by task.** Load one only when the task needs it: every installed skill costs context on every turn.

| Task | Load | Get it from |
|---|---|---|
| UdonSharp world scripts | `unity-vrc-udon-sharp` | https://github.com/niaka3dayo/agent-skills-vrc-udon |
| World scenes, components, Build Panel, upload | `unity-vrc-world-sdk-3`, and `guidance/vrchat/world-sdk-checks-and-optimization.md` | the same repository |
| Working in a running Unity editor | MCP for Unity's `unity-mcp-skill`, with its server connected | https://github.com/CoplayDev/unity-mcp (`guidance/unity/mcp-for-unity.md`) |
| Unity from a command line, or the API of the project's Unity version | `unity-cli` | https://github.com/Unity-Technologies/skills |
| Editor windows and inspectors | Unity's `create-ui`, and `guidance/unity/editor-ui-imgui-and-ui-toolkit.md` | the same repository |
| Keeping a session warm through a break | `keep-warm` | `skills/keep-warm/` in this repository |
| Avatars, shaders, VRChat's rules | no skill: the guidance files cover them | `guidance/vrchat/`, `guidance/unity/` |

**Runtimes.**

| What | Version | Needed for |
|---|---|---|
| Python | 3.11 or newer (tested on 3.11.9 to 3.15; the code uses no syntax newer than 3.8) | every script in `tools/` |
| git | any recent | `tools/provenance.py` (it reads full git history) |
| Unity | 2022.3.22f1, the version VRChat pins; Built-in Render Pipeline | VRChat projects; `tools/fxc_harness.py` uses its shader includes |
| VRChat Creator Companion | current | VRChat SDK packages; `tools/vrc_sdk.py` reads its cache |
| uv, with Python 3.10 or newer | as MCP for Unity's README states | MCP for Unity's server |
| Node.js | 22.20 or newer | the skills CLI (`npx skills add`) |
| ffmpeg; Pillow | any recent | `tools/video_frames.py`: video; still images |
| Windows SDK `fxc` | Windows 10 SDK | `tools/fxc_harness.py` |
| A .NET decompiler, such as ILSpy's command line (needs the .NET SDK) | any recent | reviewing a package's DLLs (`guidance/review/provenance.md`) |
| Claude Code session logs | none | the cost tools; other agents' logs need `scan()` adapted |

**Sources to check facts against,** with what each one settles: `research/sources.md`.

## Index: read the file when the task needs it

| When the task involves | Read |
|---|---|
| OSC or OSCQuery, avatar parameters over OSC, the camera or dolly, avatar switching, performance ranks, Android limits, platforms, impostors | `guidance/vrchat/platform-osc-and-ranks.md` |
| Building or reviewing an avatar or world: descriptor, expressions, state behaviours, constraints, stations, contacts, PhysBones, pickups, mirrors, uploads, Udon limits | `guidance/vrchat/avatar-and-world-creation.md` |
| The VRChat web API, the pipeline websocket, a login or session token, or VRChat's own files (logs, config, camera paths) | `guidance/vrchat/web-api-and-files.md` |
| Any VRChat product, listing, site or marketing; VRChat's Terms, Community or Creator Guidelines, the Creator Economy, the SDK license, privacy, copyright, the logo and brand | `guidance/vrchat/rules-terms-and-brand.md` |
| A world NPC, player sensing, touch reactions, code-driven blend shapes or visemes in Udon | `guidance/vrchat/udon-npcs.md` |
| Writing, reviewing or speeding up a shader: every light route and engine feature with its Unity include line, Unity's SH packing, band weights, rim, highlights, reflections, Light Volume lights, lightmap units and sampling from our lighting research and the SIGGRAPH papers behind it, compile cost, keywords, variants, registers, branches | `guidance/unity/shader-lighting-and-optimization.md` |
| Shaders, ShaderGUIs, editor tools, serialized state, NaN, motion vectors, OpenGL editors, VRCFury avatars, destructive avatar tools, texture VRAM, VPM packages | `guidance/unity/shader-and-editor-traps.md` |
| An editor tool that batch-edits materials, keywords, texture importers or shaders, a Quest converter, a ShaderGUI | `guidance/unity/material-and-texture-tools.md` |
| An editor tool that converts lights, probes or GI flags, or a world shader using a third-party lighting include | `guidance/unity/world-lighting-tools.md` |
| Procedural generation, runtime spawning, synced layouts, editor placement tools | `guidance/unity/procedural-generation.md` |
| Writing anything a user reads, or internal technical docs | `guidance/writing/style.md` |
| Line endings and BOMs, numbers a tool reports, gaps you find, overwrites, opt-in changes, bugs versus toggles | `guidance/engineering/practice.md` |
| How to work as an agent: batching, reads, edits, shell traps, safe batch fixes, which tool for which job | `guidance/engineering/agent-working-rules.md` |
| What an AI agent costs, and how to measure your own | `guidance/engineering/ai-agent-cost.md` |
| A tested tool before you write a one-off script | `tools/README.md` (traps per tool in `tools/LESSONS.md`; example scripts in `tools/examples/`, made to be adapted to your model) |
| Connecting to a running Unity editor, or Unity tools that fail | `guidance/unity/mcp-for-unity.md` |
| Installing, loading or writing an agent skill for Unity or VRChat | `guidance/unity/agent-skills.md` |
| Cutting cache writes, and keeping a session warm through a break | `guidance/engineering/ai-agent-cost.md` ("Cutting cache writes"), `skills/keep-warm/SKILL.md` |
| Where a rule or number came from, and how to repeat it | `research/README.md` |
| Which Unity, VRChat and MCP repositories to check a fact against, and what each one settles | `research/sources.md` |
| Building, reviewing or optimizing a VRChat world, or a locked shader that loses baked light or emission: every Build Panel alert, VRChat's world-building, Android, layer and mirror rules, upload stripping, build hooks, size limits, lights, shadows, occlusion, probes, LOD, post-processing, audio | `guidance/vrchat/world-sdk-checks-and-optimization.md` |
| Building a VRChat world or a game inside it from editor code: UdonSharp data traps, placing props and pickups, performance readings, flicker, ClientSim by hand, editor stability, what broke after the first upload, idle-game patterns | `guidance/vrchat/world-building-lessons.md` |
| Writing or speeding up an editor window, inspector, ShaderGUI or drawer; IMGUI or UI Toolkit; an editor tool that lags, leaks or floods the log | `guidance/unity/editor-ui-imgui-and-ui-toolkit.md` |
| Writing or reviewing an AI-written VRChat avatar tool | `guidance/review/ai-written-avatar-tool-checklist.md` |
| Reviewing code or a package you did not write: malware, decompiling a DLL, copied code, AI use, GUID clashes | `guidance/review/provenance.md` |
| How these rules were tested against five AI models | `research/ai-sample-study.md` |

## How to use this pack well

- Read `AGENTS.md`, then only the guidance file the index points to. Do not load every file for a small task.
- When a guidance file and an official page disagree, the official page wins, and the guidance file is out of date: say so.
- When you are not sure a rule applies, read the file. Reading is cheap; a wrong VRChat answer costs the creator an upload.
