# Working rules for an AI agent

> Part of VRC-Ai-Guidance. Rules that made a coding agent cheaper, faster and safer on real VRChat and Unity projects, each with the measurement or the incident behind it. The numbers come from Claude Code session logs (`ai-agent-cost.md`); the rules carry over to any agent that calls tools.

## Spend less

1. **Batch independent tool calls in one turn.** If a call does not use the previous call's output, send them together: reads of different files, searches, edits to different files, a script and the command that runs it. Never batch a call that depends on another's result, or anything destructive. Measured: before this rule an agent sent 1.10 calls per turn, with edits alone in 76% of their turns; after it, 1.46 to 1.53 calls per turn and lone edits fell to 2 to 6%.
2. **Never read the same file twice.** Check whether it is already in context before opening it, and never re-open a file to confirm an edit landed: a successful edit result is the confirmation. Repeat reads and re-opens wasted 7% of all spend. Paging a large file with offsets is not a repeat.
3. **Prefer an edit to a full rewrite.** Replacing a few lines costs a fraction of resending the whole file: an edit call cost 6.8 times less than a full write on the same model.
4. **Read narrowly.** Search for the symbol, then read only the lines around it. The largest 5% of reads carried 30% of all read tokens. Cap long command output with `head` or a filter: a result too large for the context is saved to a file and paid for twice.
5. **Keep generated scripts small,** and write a script and its run in the same turn.
6. **Prefer the shell you know works.** In one environment, 13.1% of PowerShell calls failed against 1.1% of Bash calls. A failed call costs a whole turn.
7. **Never search recursively across a huge tree** (an engine install, every project at once). 7 of 15 measured shell timeouts were exactly that. Search a map or an index of the tree, or name the subfolder.
8. **Mind the cache.** A long pause, or a switch of model, rewrites the whole context at the cache-write price. See `ai-agent-cost.md`.

## Work through the job

9. **When the user says "keep going" through a list, work through it.** Stop only at a checkpoint they named, a real decision, a problem or the end. Asking "should I continue?" after every item cost one session nine round trips.
10. **When you find a real problem outside the task, surface it near the top of the reply,** with the file, the line or the number, what it costs, and the options. Do not bury it, and do not fix it silently. Not problems: hunches, style preferences, hypotheticals.
11. **Check for a tested tool before writing a one-off script.** `tools/README.md` lists them. When the same job comes up a second time, extend a tool instead of writing the script again.

## Change files safely

12. **Dry run first.** A transform prints its full before and after, and writes only with `--write`. Say the scope and anything surprising, then ask before a large or consequential overwrite, and give the exact undo command afterwards.
13. **Keep each file's own line endings and BOM.** Never normalise a repository to one convention. Verify by hashing the text with line endings collapsed and the BOM trimmed, before and after. Several common tools change line endings silently: see `practice.md`, "Line endings, BOMs, and the grep false pass".
14. **Never test for an invisible character through the shell.** `grep -c $'\r$'` passed through an agent's shell tool matches every line and reads as "all CRLF" for a pure LF file; that false pass was acted on across eleven files. Count bytes from Python instead (`tools/census.py`).
15. **Put content with backslashes in a file through the file tool, never through a shell command.** Quoting layers can eat or halve a backslash. Inside code that writes code, build the character from its code point (`chr(92)`). See `tools/examples/codegen_backslashes.py`.
16. **Edit the authoring copy, never the deployed copy** that the engine compiles from.
17. **A number a tool reports needs a planted check.** Before trusting a checker, plant one defect it must find and confirm it reports it. A probe once read ALL CLEAN for months because it could not see the defect class at all.

## Hand over honestly

18. **Report what you checked and what you could not.** A skipped step is said; a failed test is shown with its output.
19. **Never commit, push, publish or build a release** unless the owner asks for exactly that.
20. **Never credit yourself or AI in the owner's commits, docs or comments** unless they ask for that credit in that place.

## Which tool for which job

| Job | Tool |
|---|---|
| Line endings, BOM, control or banned characters; repair a mixed file | `tools/census.py` |
| The same anchored edit across many files, all or nothing | `tools/anchored_edit.py` |
| Brackets, `#if` and `//ifex` pairing, multi-line comments, compared with a baseline | `tools/source_lint.py` |
| Shader controls, tooltips, dead properties, keyword misuse | `tools/shader_props.py`, `tools/tooltips.py` |
| Simulate a lock-time `//ifex` strip | `tools/ifex_sim.py` |
| Unity Editor.log: variant runs, grouped errors, markers, leaks, memory | `tools/unity_logs.py` |
| Animator layers, Write Defaults, material curves and swaps, VRChat parameters and menus | `tools/unity_yaml.py` |
| A `.unitypackage` without Unity, or unpacked safely | `tools/unitypackage.py` |
| Binary FBX meshes, skin and blend shapes without Blender | `tools/fbx.py` |
| VRChat SDK versions, diffs, DLL name scans, type fields | `tools/vrc_sdk.py` |
| Authoring tree against its deployed copy | `tools/tree_diff.py` |
| Would the tests catch a planted change? | `tools/mutation_sweep.py` |
| Prove a shader edit leaves D3D11 bytecode identical | `tools/fxc_harness.py` |
| Read a screen recording or a folder of captures | `tools/video_frames.py` |
| Call a tool on the MCP for Unity server | `tools/unity_mcp.py` (setup and traps: `guidance/unity/mcp-for-unity.md`) |
| Find cache rewrites by idle gap and price keep-warm pings | `tools/examples/cache_rewrite_gaps.py` |
| Code you did not write: copied code, GUIDs, hidden characters, jargon, AI traces, invented APIs | `tools/provenance.py` |
| Measure an agent's spend from Claude Code session logs | `tools/cost_calibrate.py`, `tools/session_audit.py`, `tools/ClaudeCostAuditMk2.py` |

Every tool takes `--help`. Usage, limits and traps per tool are in `tools/LESSONS.md`.
