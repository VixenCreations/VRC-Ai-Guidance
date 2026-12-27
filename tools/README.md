# Tools

Tested Python tools for the jobs AI agents kept re-solving on VRChat and Unity projects. They were harvested from more than 300 one-off scripts, each kept in the best version found and tested against real project files plus planted defects. Python 3.11 or newer (tested on 3.11.9 to 3.15; the code uses no syntax newer than 3.8), standard library only unless a row says otherwise. `provenance.py` also needs git; the full list of runtimes is in `AGENTS.md`, "What you need". Every tool takes `--help`.

## Start here

```
python tools/provenance.py selftest
python tools/examples/fix_typography.py --selftest
python tools/census.py guidance --ext .md
```

**How they behave:** a tool that changes files is a dry run until `--write`, keeps each file's own line endings and BOM, and prints its undo. A tool that only reads says so in its `--help`. Exit code 1 means it found a problem. Usage, limits and the traps each tool taught us: `LESSONS.md`. When to reach for which: `guidance/engineering/agent-working-rules.md`.

**On Windows,** pass glob paths with forward slashes and a drive letter, not Git Bash `/c/` paths: Git Bash does not convert a path that contains `*`.

## Text and source files

| Tool | What it does |
|---|---|
| `census.py` | Line endings, BOM, control and banned characters per file; repair a mixed file back to its own dominant convention, verified by hash. |
| `anchored_edit.py` | The same anchored edit or append across many files, all or nothing: every anchor must match its exact count. Plain-text `--patch` for notes and docs. |
| `source_lint.py` | What a compiler cannot tell you in C#, shader, cginc and JS files: string-aware bracket balance, `#if` and `//ifex` pairing, multi-line comments; `--baseline` reports only what got worse. |
| `tree_diff.py` | An authoring tree against its deployed copy, or a snapshot against the live folder, ignoring line endings and BOM. |
| `mutation_sweep.py` | Plant one source change at a time, run your tests, restore the exact bytes, and list what no test caught. Any language. |

## Unity and VRChat

| Tool | What it does |
|---|---|
| `shader_props.py` | A shader's controls by inspector section, missing tooltips, dead properties, keyword misuse, speed and range checks, what a material lock can never bake. |
| `tooltips.py` | Add tooltips to shader properties that have none, merging into existing Thry options. |
| `ifex_sim.py` | Simulate the lock-time `//ifex` strip of Thry-style lockers, check that groups pair up, and find gated identifiers used outside their gate. |
| `unity_logs.py` | Editor.log variant runs, grouped errors, marker counts, leak stacks, memory growth, a condensed copy; per-pass cost from Compiled shader dumps. |
| `unity_yaml.py` | Read-only tracing through Unity YAML: animator layers and Write Defaults, material curves and swaps, VRChat parameters and menus, renderer slots. |
| `unitypackage.py` | Read a `.unitypackage` without Unity (entries, markers, one asset) or unpack it safely into a new folder. |
| `fbx.py` | Binary FBX 7.x in pure Python: meshes, triangles, skins and blend shapes in Unity's order; find a mesh across folders; compare blend shapes. |
| `vrc_sdk.py` | VRChat SDK versions from the Creator Companion cache, diffs between versions, DLL name scans, a type's fields read from metadata. Pass `--project` to show your project's installed version. |
| `fxc_harness.py` | Compile one shader pass per stage with fxc and Unity's CGIncludes: prove an edit leaves D3D11 bytecode identical, or split an fxc error from an OpenGL translation crash. Needs the Windows SDK's fxc and a Unity editor install. |
| `unity_mcp.py` | Call one tool on the MCP for Unity HTTP server. Needs that server running in the Unity editor. |

## Review and research

| Tool | What it does |
|---|---|
| `provenance.py` | Code you did not write: copied code across full git history against control repositories, overlap between samples, shared or near GUIDs, hidden Unicode, jargon per surface, AI traces in git, invented APIs and missing usings. Read-only; has its own self-test. |
| `video_frames.py` | Read a screen recording as images: contact sheets, full-rate tiles, blob tracking; labelled sheets of still images. Needs ffmpeg for video and Pillow for images. |

## AI cost

| Tool | What it does |
|---|---|
| `cost_calibrate.py` | Spend shares, cost per turn and per tool call, batching and full-context cache rewrites, by period and model. |
| `session_audit.py` | Grade one session, or the last N, against the working rules: batching, repeat reads, edits against full writes, failed calls; list every call that touched a file. |
| `ClaudeCostAuditMk2.py` | The cost model the two above use, with per-model prices: where one project's money went. Update its price table when prices change. |

These three read Claude Code's own session logs (`~/.claude/projects`). The measured results are in `guidance/engineering/ai-agent-cost.md`. `examples/cache_rewrite_gaps.py` finds cache rewrites by idle gap, with your model's prices as arguments.

## Shared code and examples

- `vixio.py` is the shared byte-safe text I/O module the tools import: census, convention-preserving load and save, banned characters, code stripping, bracket walking. It is a library, not a tool.
- `examples/` holds five small scripts that show the working rules in code, each with a self-test. Start one-off scripts from them, and adapt them to your own model: `examples/README.md` says what to change in each.
