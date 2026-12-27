# Tool lessons: usage, limits and traps per tool

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

**Location:** `tools/`. Plain Python 3, no packages.
Every tool takes `--help`.

**A script outside this tool set may not, and then `--help` runs it.** Six of one project's packaging scripts
read `sys.argv` by hand, and one wrote its staging file when it was passed `--help`.
Grep a script for `argparse` before passing it `--help`.

**Evidence:** built 2026-09-14 from an archive of 327 scratch scripts
(25 sessions, 4 projects). 143 of them re-implemented a byte census, 73 appended changelog bullets, 136 parsed a
shader Properties block, 52 re-wrote a bracket walker. Each tool below was harvested from the best
version of its archived scripts and tested against real project files
plus planted canaries (a mixed-ending file, an em-dash insert, a zero-match anchor, a
dynamic_branch keyword tested with `#if defined`). All of them fired.

**Shared behaviour.**
- Edits are dry runs that print a unified diff until `--write`. `--backup DIR` copies first.
- Every write keeps the file's own line endings and BOM, then re-censuses it and fails loudly if the
 convention, BOM, control characters or banned characters changed.
- Inserted text containing an em-dash, en-dash or curly quote is refused.
- Exit code 1 means a problem was found, so a tool can gate a script.
- **Pass Windows paths as `<path>`, never `/f/...`, when the argument holds a glob.** Git Bash does not
 convert a `/f/` path that contains `*`, so Python sees a path that does not exist. The tools print
 `no match:` for it rather than silently checking nothing.
- **Quote each path as its own argument.** A list held in one unquoted shell variable splits at the space in
 a folder name with a space, and the tool prints `no match:` for every half.

---

## census.py: line endings, BOM, control and banned characters

```
python tools/census.py <path> --ext.shader,.cginc --problems
python tools/census.py FILE --fix --write # mixed file back to its dominant convention
python tools/census.py FILE --fix --like BACKUP --all --write # restore the convention a backup had
```
- Replaces every `grep $'\r'` check (the false pass described in `guidance/engineering/practice.md`) and the hand-rolled census in 143 archived scripts.
- A repair is refused unless the content hash with endings collapsed and the BOM trimmed is unchanged.

## anchored_edit.py: one edit across many files, all or nothing

```
python tools/anchored_edit.py spec.json # dry run with diff
python tools/anchored_edit.py spec.json --write --backup <path>
python tools/anchored_edit.py --files <path> --op insert_after --anchor-file a.txt --text-file b.txt
```
Spec (write it with the Write tool; long anchors and text can live in files next to it):
```json
{"backup": "optional backup root",
 "edits": [
 {"name": "tooltip", "files": [<path>],
 "op": "insert_after", "anchor": "_Rim_Str (\"Strength", "text": "...", "count": 1, "unless": "marker"},
 {"files": [<path>], "op": "append", "text_file": "record.md"}
 ]}
```
- Ops: `replace`, `insert_before`, `insert_after`, `delete`, `regex` (anchor is the pattern), `append`, `prepend`.
- Every anchor must match exactly `count` times (default 1), or `"all": true` for one or more. Any failure writes nothing.
- `unless` skips a file already carrying a marker, so a spec is safe to re-run. `optional` skips a file where the anchor is absent.
- Anchors and text use `\n`; the tool converts to each file's convention.
- Replaces the `add_*`, `apply_*`, `fix_*`, `update_*`, `patch_*` and `append_devinfo*` families (about 70 archived scripts) and the rule-file edit scripts.
- `--root DIR` resolves relative targets against DIR, and `--inline` makes every `--patch` anchor part-of-line (2026-12-25, in "Added 2026-12-25" below). Without `--root`, a patch's relative paths resolve beside the patch file, which is the scratchpad.

## source_lint.py: what a compiler cannot tell you

```
python tools/source_lint.py <path> <path> --include-dir <path>
python tools/source_lint.py EDITED --baseline UNTOUCHED_COPY_OR_BACKUP_DIR
python tools/source_lint.py FILE.cginc --if-stack 822
```
- String-aware bracket walk (C# verbatim, interpolated and raw strings, JS templates), unclosed `#if`,
 `//ifex` against `//endex`, multi-line comment blocks (the single-line-comments rule), mixed endings,
 control and banned characters. Shaders add per-program-block balance, keywords both skipped and
 compiled, unresolved `Assets/` includes and duplicate properties.
- **Use `--baseline` on third-party or `#if`-chain files.** `LightVolumes.cginc` reports three unclosed
 braces by design (`shader-and-editor-traps.md`, "A bracket count is not a correctness check"); `--baseline` reports only what got worse.
- `--if-stack LINE` lists the `#if` stack open at an insertion anchor (`shader-and-editor-traps.md` probe volumes rule 4).
- Replaces `verify_cs_balance`, `validate_locked_shader`, `verify_structure`, `check_structure`, `validate_shaders`, `validate_patcher_window`, `balance`.

## shader_props.py: controls, tooltips, dead properties, keywords, names in docs

```
python tools/shader_props.py list <path> --filter rim
python tools/shader_props.py tooltips <path> --list
python tools/shader_props.py dead <path> --include-dir <path> --source <path>
python tools/shader_props.py keywords <path>
python tools/shader_props.py names <path> --shaders <path> --source <path>
python tools/shader_props.py labels <path>
```
- Walks Thry-style `m_`, `m_start_`/`m_end_`, `s_start_`/`s_end_` sections. Kinds: control, hidden, widget
 (helpbox, buttons, `footer_`, `shader_`), editor (`Instancing`, `DSGI`, `LightmapFlags` and the other
 special names that live on the material, `shader-and-editor-traps.md` "Not every toggle lives in its float").
- `dead` searches the whole shader outside Properties (render state like `ZWrite [_OutlineZWrite]` counts), the include dirs, and optional C# sources.
- `keywords` flags a keyword declared both `dynamic_branch` and `shader_feature`/`multi_compile`, and an
 `#if defined(K)` or `#ifdef K` on a dynamic_branch keyword (always false). "Declared space" is the
 product of non-dynamic sets in the block, before built-in shortcuts and stripping, so it is not a variant count.
- `names` resolves every `**bold**` or `<strong>` name against labels, section names and enum options; `A > B` paths are checked part by part. This is the "verify control names before posting" check.
- Replaces the `audit_tooltips*` family, `section_walk`, `audit_switchboard_labels`, `verify_docs`, `debug_keyword_sets`.
- `speeds` (2026-10-01) checks the "every speed has a phase partner" rule: each `X_Ph` sits on the line after `X`, is `[HideInInspector]`, defaults to 0, matches Float or Vector, shares `X`'s `//ifex`, and is read by code (needs `--include-dir`). It also lists unpaired candidates: a speed-sounding name, or a property read on a `_Time` line (marked `T`). Candidates are leads, not failures: `_FurFlowMap` is a texture. `--ranges` prints every paired speed with its type, range and default, which is the survey for slider sensitivity. First run: 0 partner problems in all six shaders; `_Bio_Hue`, `_Cyber_Hover_Bob` and `_Drip3D_TexSpin` flagged as possibly time-driven with no partner.
 `python tools/shader_props.py speeds <path> --include-dir <path> --ranges`
- `blind` (2026-12-24) lists what a Thry-style locker can never bake, so the locked program keeps it as a live uniform and keeps every branch on it. It follows the shader's `#include` lines by file name through `--include-dir`, expands `//KSOEvaluateMacro` macros the way the locker does (first call per line, arguments cut at the first `)`), then applies the locker's two rules: a line is only looked at when a token split on space, tab, ` [ ] + - * /., ; = !` equals the name, and an occurrence is only replaced when both neighbours are in `ValidSeparators` (no `?`, `:`, `%`, `~`). It reports occurrences either rule misses, token-pasting macros without `//KSOEvaluateMacro`, names declared but read only through pasting, macro calls the argument cut breaks, and uniforms read in code that have no property in that shader (they stay 0 and keep their code). The last list ignores `#if`, so it is an upper bound; measure the real cost with fxc on a locked copy. First run on the six shaders: no glued or separator misses, 106 decal and other names read only through `_Decal##idx##` pasting, and 151 to 484 unpropertied reads per shader (fxc on locked copies: those cost 0, `#if` removes them). After the decal fix the only pasting macros left are `VF_MC_SAMPLE` (texel sizes) and `VF_NULL_ENTRY` (a function name). The section keyword matters for any fxc proof of a gated feature: decals need `VF_DECALENABLED` as well as `VF_DECAL0`, or the code never compiles and "identical" proves nothing. Fixture: a glued `_X>0.5`, `{_X,..}`, `c?_X:1`, a pasted macro with and without the marker.
 `python tools/shader_props.py blind <path> --include-dir <path> --verbose`
 Replaces `speed_audit`, `speed_map` and the 2026-10-01 `speed_survey`.

## unity_logs.py: Editor.log runs, errors, Compiled dumps

```
python tools/unity_logs.py variants # last run of every shader, by CPU
python tools/unity_logs.py variants --shader "Toon" --match --all-runs
python tools/unity_logs.py errors --project <path> --filter shader
python tools/unity_logs.py dump <path> --buffer UnityFog --keyword-rx "FOG_(LINEAR|EXP2?)"
```
- `variants` segments the append-only log into runs per shader (a run restarts when its first pass and
 stage repeat), never sums across runs, flags a 0-variant cache hit, and compares distinct
 `ShaderCacheRemote uploaded key` lines against compiled variants (`shader-and-editor-traps.md` rules 1, 3 and 8).
 Limit: two unnamed passes with the same stage can split a run early; check the log lines it prints.
- `errors` (2026-10-30) skips stack-frame lines, so `x378 ErrorDialogBoundary` no longer reads as 378 VRCFury errors, and reports each `Debug.LogWarning`/`LogError` as `[LogWarning Caller:Method] <line above the frames>`, so a warning with no trigger word (our Animated lock report) still shows, and a warning that has one shows once, not twice. It knows all three frame forms (Mono JIT `0x...`, exception `at... in`, and Script Only `Type:Method (args)`), and a warning cut off by the end of a truncated log still counts. Fixed the same day: `errors` and `condense` shared the names `NOISE` and `FRAME`, so `errors` ran on `condense`'s patterns; they are now `ERR_NOISE` and `ERR_FRAME`. It strips NULs first: Editor.log can carry a NUL hole of 100+ MB when it is truncated while Unity writes (157 MB on 2026-10-30), which made one pass take 15 s instead of 2.
- `dump` reads Unity's own per-pass summary, the worst fragment variant (math and temp registers) and constant buffers. `--buffer` is the "prove code survived from the constant buffers" check.
- Replaces `variant_log_parse`, `scan_unity_logs`, `alu_census`, `dump_pass_report`, `fog_cbuffer_check`.
- Added 2026-10-01, from 8 scratch scripts across 4 sessions:
 ```
 python tools/unity_logs.py markers --hits --marker "Phase=MotionPhase" # one pass over a 900k-line log
 python tools/unity_logs.py condense --out condensed.log # drops native frames and diag noise, keeps line numbers
 python tools/unity_logs.py leaks --play-line 412000 --top 10 # leak-detector stacks by call chain, edit vs play
 python tools/unity_logs.py memory # Loaded Objects growth across unload blocks
 ```
 `markers` carries the standing list (include missing, Stack empty, X4580, shader errors and warnings, null exceptions); add an open engine check's string with `--marker LABEL=TEXT`. Check the frames before blaming us: on 2026-10-01 all 31 `ArgumentNullException`s came from the VRChat SDK's `VRCPackageSettings`. Replaces `log_condense`, `log_markers`, `log_group`, `log_alloc_sigs`, `unity_leak_stacks`, `unity_mem_scan`.

## ifex_sim.py: the lock-time //ifex strip, simulated (2026-10-01)

```
python tools/ifex_sim.py strip <path> --defaults <path> --set _Glit_Space=1 --out stripped.cginc
python tools/ifex_sim.py balance <path> --trials 200
python tools/ifex_sim.py decl-use <path> <path>
```
- `strip` applies the locker's rule (a true `//ifex` condition removes its block, nested blocks go with it, `isNotAnimated` reads true, an unknown name makes its clause false) and compares bracket problems before and after. The source is never written; `--out` writes a copy with its line endings and BOM.
- `strip` also makes each `//VF_LOCK ` line live (prefix removed) when it sits outside a stripped block, as the in-house locker does since 2026-10-23, and prints how many it made live. It does not paste property values into code; that is the locker's other half.
- `decl-use` flags a declaration under `//ifex isNotAnimated(X)` that code reads outside it. For a toggle the locker pastes as a value (the LIGHT DATA add-pass toggles), that hit is by design.
- `balance` proves every `m_`/`s_` start and end still pairs up after the strip, over defaults, all toggles off, all on and N random sets. Problems already in the unstripped block (the AudioLink cyber group interleave) are reported once as a note and not counted. The original script's defaults regex skipped every `Range(...)` property, so range toggles never had their default; fixed here.
- `decl-use` lists identifiers declared at file scope only inside `//ifex` blocks that code uses outside a matching gate: the "Couldn't open include" and undeclared-identifier class of lock failure. It does not see `#ifdef` keyword gates, so check each hit's surrounding `#ifdef`. `#define` aliases are also reported and are usually fine.
- Replaces `strip_cginc_variant`, `verify_strip_balance`, `strip_balance_cyber`, `ifex_decl_use`, `worldpost_identity`'s strip step.

## tree_diff.py: authoring tree vs deployed copy (2026-10-01)

```
python tools/tree_diff.py <path> <path> --ext.cs,.cginc,.shader,.md
```
- Compares by content with line endings and BOM collapsed, so a re-saved CRLF copy is "identical". Prints which side is newer, files never deployed, and with `--extra` deployed files with no source (`.meta` never counts).
- **Read-only, and the direction is one way:** a "DEPLOYED NEWER" row is a question to ask, never a reason to copy back into `Work/`. `.mat` presets always show as deployed-newer because Unity reserialises them on import.
- Replaces `work_vs_deployed`, `wg_sync_state`.

## video_frames.py: read a screen recording (2026-10-01)

```
python tools/video_frames.py info REC.mp4
python tools/video_frames.py sheet REC.mp4 --out DIR --fps 2 --crop 355,250,420,345 --crop 1000,150,850,590
python tools/video_frames.py tile REC.mp4 --out tile.jpg --start 1.5 --frames 16 --crop 1150,300,300,200
python tools/video_frames.py track REC.mp4 --box 1190,290,120,100 --start 7 --duration 5.5 --fps 2
python tools/video_frames.py stills <path> --out sheet.jpg --cols 3 --width 480 # still images (2026-12-25)
```
The user sends Windows Snipping Tool recordings; they land in
`%LOCALAPPDATA%\Packages\Microsoft.ScreenSketch_8wekyb3d8bbwe\TempState\Recordings\`. There is no ffmpeg on
PATH; the tool uses the one bundled with `imageio_ffmpeg` (installed for the default `python`, 3.14), with
PIL for sheets and tracking. The Read tool shows each sheet as an image (~1k tokens).

**The method, in order, and the three traps it was built from (glitter Scroll clip, 2026-10-01):**
1. `info` first: duration, native size, frame rate.
2. `sheet` at 1 to 2 fps with one crop on the inspector values and one on the subject, to learn what changes when. **Boxes are native video pixels.** A coordinate read off a downscaled sheet must be scaled back up; the first attempt cropped from a 1280-wide view of a 1920 video and got the wrong region. The tool refuses a box outside the frame.
3. **A 1 to 10 fps sample is an overview, never a motion test.** At 10 fps the glitter looked like it re-rolled every frame; `tile` at the full 30 fps showed the flakes sliding about 14 px a frame, each glinting for 2 to 4 frames. Judge motion only from consecutive full-rate frames.
4. **Measure, do not eyeball:** `track` gives a centroid per frame and a net px/s. Keep everything of the same colour out of the box; the green move gizmo pulled the first track 40 px off.
5. Ask the user what they see as wrong before building a theory. The clip showed four plausible defects; the user's answer ("too sensitive") was none of the three the frames first suggested.

```
```
- An out-of-band fxc compile, for two jobs only:
 prove that an edit leaves the D3D11 bytecode byte-identical (`--compare`, exit 1 on any difference), and tell an
 fxc error from a crash in Unity's OpenGL or Vulkan translation (fxc compiles clean, Unity crashes). It cannot
 reproduce a translation crash.
- `--pass` takes a `Name` or `@LINE` for an unnamed pass; `--lightmode` picks between two passes with one name.
 `--map PREFIX=DIR` serves `#include "PREFIX/..."` from DIR, copied with the BOM stripped (fxc throws X3000 on a BOM).
- It uses Unity's real `CGIncludes`, adds the two headers Unity puts in front of a CGPROGRAM, declares
 `uniform bool K;` for each `dynamic_branch` keyword, compiles at `/O3 /Gec`, and defines the API, the target,
 the LightMode pass define and its default keyword, and the stage.
- Per stage it prints instruction slots, textures, samplers and the flags a translation cares about:
 `gsinstances`, `outputtopology`, `oMask`, `coverage_in`, `sampleinfo`, `icb`.
- Run `--selftest` first in a session: a valid shader must pass and a broken one must fail.
- `--opt` sets the fxc optimisation level (default `O3`, the level Unity uses). Try it before blaming the
 optimiser: the 2026-09-19 stereo X4580 was the same from O0 to O3.
- To test a LOCKED material, point it at the copy under `OptimizedShaders/<material>-<guid>/` and `--map` that
 folder's `Assets/...` path to itself. A lock folds constants, so it can fail where the source compiles.
- `--no-default-kw` (2026-10-23) stops it adding the light mode's own keyword (POINT for ForwardAdd, DIRECTIONAL for
 ForwardBase), so `--kw` can name `SPOT,SHADOWS_DEPTH` or a cookie variant. Without it those variants fail on both
 sides with "redefinition of _LightTexture0" and the compare says "not compared".
- fxc is sensitive to code that does nothing: an unused uniform declaration, or a `* 1.0` the locker pasted, can change
 instruction choice and order (dp2 against add plus mul, reordered sums). A "DIFFERENT" is a question, not a verdict:
 `--out DIR`, then diff `a_<stage>.asm` against `b_<stage>.asm` with the `//` lines removed.

```
```
- `layers`: weight 0 on a non-base layer, Write Defaults on and off mixed in one layer (`shader-and-editor-traps.md` WriteDefaults footgun), states with no motion, and state machines referenced by nothing.
- `params`: the "five places must stay in sync" rule, as far as YAML shows it. Menu controls using an undeclared parameter, SubMenu with no menu, more than 8 controls, synced bits against 256, type mismatches and animator-only parameters as notes. Modular Avatar's own copy is not read.
- `curves` and `swaps` take a controller or a standalone `.anim`; clips stored as separate files need `--assets`.
- **Fixtures:** keep a full FX controller, standalone clips with material float and swap curves, a VRCExpressionParameters asset and a menu. Test changes here first.
- Replaces `fx_controller_property_trace`, `fx_material_swaps`, `renderer_material_slots`, `dbt_child_lookup`.
- `mat` (2026-10-01): one material's name, shader guid, `OriginalShader` tag, queue and keywords; `--shader` lists values that differ from that shader's Properties defaults, `--grep` prints matching properties, `--diff` compares two materials (values and keywords), `--tags` prints Animated and preset tags.
 **The file lags the inspector:** Unity writes material edits to disk only when the project is saved, so a scene marked unsaved can show values the `.mat` does not have yet. The tool prints the file's save time; ask the user to save before trusting the file. Replaces `mat_vs_defaults` and `preset_tags`. A VRCFury play-mode copy embedded in another asset is not a `.mat` and still needs its own read.

## session_audit.py

```
python tools/session_audit.py # newest transcript
python tools/session_audit.py --project MyProject --list
```
- `session_audit`: grades one transcript against the always-on rules (batching, solo Edit and Write, write-then-run next turn, repeat reads, PowerShell, unread-file refusals, results over 30,000 characters, Bash calls with a double backslash or an unquoted heredoc with a backslash (since 2026-12-05; before, any heredoc with a backslash or apostrophe), result tail, error rate). Corpus-wide cost stays with `Cost Measurements/ClaudeCostAuditMk2.py`.
- `session_audit --touched TEXT` (2026-10-01) lists every tool call whose input names a file or string, oldest first, with line, time and sizes; `--reads` adds Read, Grep and Glob. It is the first step when a resume or a lost edit needs reconstructing (`compute_edit_log` did this by hand for `BakePathTrace.compute`).
 `python tools/session_audit.py --project MyProject --touched "BakePathTrace.compute"`

## tooltips.py (2026-09-19)

Adds a tooltip to shader properties that have none, merging into the Thry options a control already
carries. `vixio.py` is the shared I/O library every tool imports, not a tool.

Fixed 2026-11-06: the dry run now prints the diff (`--diff-lines`, default 60; before, it printed counts only), and
the tool reads and writes through `vixio.Doc`. A mixed file is written in its dominant ending with a note, as
`anchored_edit.py` does; before, it silently became all LF, backup included. `--backup` is now a byte copy under a
timestamped folder with the full path. A file that is not UTF-8 is skipped.

## vrc_sdk.py: VRChat SDK versions and API checks (2026-10-28; `library` added 2026-10-31)

```
python tools/vrc_sdk.py versions # newest, newest stable, cached, your project, your library
python tools/vrc_sdk.py scan writeToMaterials shaderTargetRenderers # which cached versions carry each name
python tools/vrc_sdk.py diff 3.10.6-beta.3 3.10.6-beta.4 --show VRCContacts.cginc AvatarDynamicsSetup.cs
python tools/vrc_sdk.py fields ContactReceiver ReceiverType --version 3.10.6-beta.4 --dll VRC.Dynamics.dll
python tools/vrc_sdk.py fields VRCHeadChop Parameter --version 3.10.6 --package com.vrchat.avatars
python tools/vrc_sdk.py library 3.10.6 # dry run: zip SHA-256 vs listing and sidecar, library vs zip
python tools/vrc_sdk.py library 3.10.6 --write # extract, verify every file, park old copy as <pkg>-<old>, swap
```
- `library` is the only command that writes. It refuses a zip whose SHA-256 does not match a listing, an
 unsafe member path, or an existing `<pkg>-<old>` or staging folder. Since 2026-11-05 it checks `vrc-official.json`
 first, then every other listing in the VCC `Repos` folder (newest first), so any VPM package with a cached zip works:
 `library 1.15.0-beta.4 --packages nadena.dev.ndmf` refreshed the NDMF and Modular Avatar library copies. After `--write`, keep or archive the parked copy, and regenerate any map of that library. The library copies are not git repos, so a repo update
 never refreshes them. Written for the second library refresh (2026-10-28 by hand, 2026-10-31). Avatar types need
 `--package com.vrchat.avatars`; `fields` defaults to base.
- Reads the VCC cache, `%LOCALAPPDATA%\VRChatCreatorCompanion\Repos`: one `vrc-get-<package>-<version>.zip` per version
 ever downloaded, and `vrc-official.json`, the listing VCC refreshes when it opens. The listing is what "is there a new
 SDK" means; the cache only holds versions someone installed.
- `fields` parses the DLL's.NET metadata tables in Python (no PowerShell, no dependency resolution). `S` marks a public
 instance field that is not static, const or `[NonSerialized]`, which is what `SerializedObject.FindProperty` can find;
 a private `[SerializeField]` field is not marked. Tested 2026-10-28: 70 of 70 `ContactReceiver` fields matched
 `System.Reflection.Metadata`, and 3.10.5 correctly shows none of the touch fields.
- `--project` and `--library` change the two installed-copy columns. Written for the second "check the SDK" request
 (2026-10-24, 2026-10-28); the first used the archived `sdk_field_probe.py`, which `scan` replaces.

## unity_mcp.py: MCP for Unity over HTTP (2026-10-31)

Written twice by hand (2026-10-17 `unity_mcp_call.py`, 2026-10-31), so promoted. Use it when the session's `unityMCP`
server shows "failed" (it failed at session start because Unity was not open yet). The in-session reconnect tool
refuses it ("not a connector"), and only a `/mcp` reconnect by the user can bring the native tools back.

```
python tools/unity_mcp.py list
python tools/unity_mcp.py execute_code --code-file body.cs --timeout 300
python tools/unity_mcp.py manage_editor --args '{"action":"play"}'
python tools/unity_mcp.py refresh_unity --args '{"compile":"request","mode":"force","scope":"all","wait_for_ready":true}' --timeout 300
```

- It sends initialize, `notifications/initialized` and one `tools/call` per run, and reads JSON or SSE `data:` lines.
 For `execute_code` it prints `data.result` alone.
- Write the C# body to a file in the scratchpad and pass `--code-file`: no shell quoting.
- `execute_code` refuses any text that contains `EditorApplication.Exit`, so `ExitPlaymode` is blocked. Leave Play
 mode with `manage_editor --args '{"action":"stop"}'`.
- Calls return empty or time out while Unity compiles or builds an avatar. Retry in a loop with a short sleep, and
 wait for `Editor.log` to stop growing after a refresh.
- Exit codes (2026-11-06): 1 when Unity is not reachable (one line naming the URL, no traceback), on a JSON-RPC
 error, and when the tool reports `isError` or `success: false`; 0 otherwise. Before, a failed tool call returned 0,
 so `&&` chains carried on. `--url` points it at another endpoint.

---

## Added 2026-10-28: the third harvest

### cost_calibrate.py: the calibration pass (written by hand five times, 2026-09-03 to 09-22)
```
python tools/cost_calibrate.py --skip <live session id> --out-md "Cost Measurements/cost_calibration_<date>.md"
python tools/cost_calibrate.py --project MyProject --cuts 2026-10-01,2026-10-15
```
- Imports `Cost Measurements/ClaudeCostAuditMk2.py` for the rates, the reset finder and the carry rule, and first proves
 its own parse matches Mk2's (`--parity N`, default the 5 newest transcripts).
- Prints spend shares, cost per turn and context by period and by model; every turn re-priced at `--price-as`; batching,
 solo Edit and Write, repeat and same-range repeat reads; cost per call, result size and error rate per tool; result
 tails; the cold-start prefix; and the calibrations: output chars/token per model, result chars/token and image tokens
 from context deltas, the 5-minute and 1-hour write split, fast turns.
- Leave the live session out with `--skip`; a calibration session is mostly calibration traffic. Replaces
 audit_cost_model, tool_cost_*, rule_effect_audit, efficiency_and_writes, reprice_opus55.

### Extensions to existing tools
- `session_audit.py --user-turns` and `--errors` with `--all --project X --since D`, and `--touched X --results`
 (2 sessions; replaces user_turns, tool_errors, call_results). The grader's "Never touch a file twice" now counts
 only a re-read of the same range (same offset and limit, or the same shell command); paging a file is not a repeat.
 An image a script rewrites at the same path still counts.
- `ifex_sim.py lockdir SRC OUT [--defaults SHADER] [--set A=1] [--anim B] [--literal A,@set]` copies an include folder
 and locks it for an fxc comparison: `//ifex` strip, `//VF_LOCK` lines live, chosen properties pasted as literals with
 their declarations dropped. `--anim` makes `isNotAnimated` false for a name (4 sessions).
 --compare-map P=SNAP/Editor/cginc [--parallel 4]` prints one verdict per shader and pass: identical, DIFFERENT in
 which stages, FAIL with the first error, or no such pass (6 sessions).

---

## Added 2026-11-06: the fourth review

### unitypackage.py: read a package, or unpack one into a new folder (4 sessions)

```
python tools/unitypackage.py check <path> --marker "Hypno.cginc=vw_HypnoRipple(" --marker "LATEX_CHANGELOG.md=## [5.8.0]"
python tools/unitypackage.py check PKG --markers marks.json --emit-list none
python tools/unitypackage.py list PKG --filter changelog --sizes
python tools/unitypackage.py cat PKG Editor/bin/TOON_CHANGELOG.md
python -I tools/unitypackage.py extract <path> --out <path> --write
```
- Reads the tar.gz index and only the assets it needs. `list`, `check` and `cat` never write, so they are safe on
 the release folder.
- `extract` (added 2026-12-26) writes only into `--out`, which must not exist yet or be empty. It dry-runs until
 `--write`, lays files out by each entry's `pathname` with the `.meta` beside them (`--no-meta` leaves them out),
 writes raw bytes, and re-hashes every file it wrote. It never uses the tar member names, and it skips an entry
 whose path is absolute, has a drive, a `..`, `.` or empty part, a Windows-invalid character or reserved name, or
 repeats another entry's path (case ignored). Exit 1 on a skip, a failed write or a hash mismatch; prints the undo.
 A downloaded package is untrusted: run it with `python -I`, never from inside the output folder.
- `check` compares every entry path with `<package>.filelist.txt` beside it (`--emit-list auto`, the default; or a
 path; or `none`), and looks for each marker in the asset whose path ends with the given suffix at a `/` boundary.
 `NOT IN PACKAGE`, `NO`, a missing or an extra path each count as a problem; exit 1 on any.
- `--markers` takes JSON `{"path suffix": "text"}` or `{"path suffix": ["text",...]}` for a release's marker set.
- Replaces `release_probe.py`, `inspect_pkgs.py`, `check_release_packages.py`. Fits an avatar shader's release routine
 after the build: one `check` over every new package with the release markers.

### fbx.py: binary FBX without Blender (2 sessions, 7 scripts)

```
python tools/fbx.py meshes <path> --shapes
python tools/fbx.py meshes FOLDER --json meshes.json
python tools/fbx.py find <path> --tris 6626
python tools/fbx.py find FOLDER --shape blink --bones 157
python tools/fbx.py shapes FBX --mesh Body --sum BrowDown CheekPuff
python tools/fbx.py shapes FBX --match vrc.v_aa --exclude a,i,u --top 3
python tools/fbx.py shapes FBX --sim "blink~eyeBlinkLeft+eyeBlinkRight"
```
- FBX 7.x binary only (7400 and 7500+ headers); an ASCII or 6.x file is skipped with a reason. Arrays decode only
 when a command needs them, so `meshes` on a 4 MB avatar takes a fraction of a second.
- Blend shape order is the connection order, which is the order Unity shows. A shape is named by its channel; the
 shape geometry's own name also works.
- `find` prints meshes that pass every test given (`--tris`, `--bones` = skin clusters, `--shape`, `--mesh` text);
 exit 1 on no match. Use it to find the source FBX of a baked Unity mesh.
- `shapes --sum X` checks X = X`Left` + X`Right` vertex by vertex (`--sides` changes the suffixes); `--match`
 ranks other shapes on the same mesh by cosine of vertex deltas, with size ratio; `--sim` compares two
 combinations such as `A+B*0.5~C`. A shape name that starts with `-` cannot be passed to these flags.
- Replaces `fbx_shapes.py`, `fbx_mesh_shapes.py`, `fbx_shape_match.py`, `fbx_shape_sum.py` and the Blender-based
 `fbx_mesh_report.py` and `fbx_find_mesh.py`. Not covered: layers, UVs and normals, and the Unity mesh `.asset`
 comparison of `compare_fbx_unity.py`.

## Added 2026-11-21: the 11-21 review

### anchored_edit.py --patch: docs entries with no escaping (11 sessions, 44 scripts)

```
@@@ append notes/dev-notes.md
### tree_diff.py snapshot checks (2 sessions, 6 scripts)

```
python tools/tree_diff.py SAVED LIVE --meta # contents (endings ignored) and.meta GUIDs
python tools/tree_diff.py SAVED LIVE --ext.shader --ignore-blank --show 5
python tools/tree_diff.py CAPTURE_A CAPTURE_B --sub "[0-9a-f]{32}=HASH" --show 6
```
- For a saved copy of locked shader folders against a relock, or any before/after pair of trees. `--meta`
 compares `.meta` files by their `guid:` line only (a new `timeCreated` is fine) and exits 1 on a changed GUID;
 `--ignore-blank` drops blank lines; `--sub` normalises a hash or a locked-folder prefix on both sides
 (repeatable); `--show N` prints the changed lines of each differing file.
- All off by default: plain `tree_diff.py SOURCE DEPLOYED` output is unchanged.
- Replaces `relock_compare.py` and the identity parts of `slot_identity.py` and `lockcap_textdiff.py`. Not covered:

### mutation_sweep.py: would the tests catch it? (1 session, 24 scripts)

```
@@@ root <path> Stuff/the OSC app/rust/crates/sc-devices/src
@@@ cwd <path> Stuff/the OSC app/rust
@@@ run cargo test -q -p sc-devices
@@@ timeout 600
@@@ mutate ws.rs -- one TLS chunk
for chunk in data.chunks(TLS_CHUNK) {
@@@ to
for chunk in [data] {
@@@ mutate lines link.rs -- close info dropped
 self.close_info = (code, reason);
@@@ to
```
```
python tools/mutation_sweep.py sweep.mutations # list: anchors and diffs, nothing runs
python tools/mutation_sweep.py sweep.mutations --run --recheck
python tools/mutation_sweep.py sweep.mutations --run --only 3,7
python tools/mutation_sweep.py sweep.mutations --restore # after a killed sweep
```
- Baseline first (the unmutated tests must pass), then one mutation at a time: write, run, restore the exact
 bytes, check the hash. Verdicts: `killed`, `SURVIVED`, `COMPILE-ERROR` (pattern set by `@@@ compile-error`),
 `TIMEOUT` (counts as caught; the whole process tree is killed, not just the shell). Exit 1 on any survivor or
 compile error.
- Substring match by default, since most mutations change part of a line; `lines` matches whole lines, and
 `lines` with an empty `to` deletes them. An anchor that matches more or fewer times than `count` is a SKIP.
- A journal beside the spec holds the original while a mutation is live. After a killed sweep the next run
 refuses until `--restore`.
- Any language: the command is one shell line. Built for the OSC app Rust ports, tested on Python.

### Fixes from real calls
- `vrc_sdk.py scan|diff|library`: names or versions after `--packages` were swallowed by it ("the following
 arguments are required: names"). Any value after `--packages` that is not a lower-case dotted package id now
 goes back to the names or versions, so the order no longer matters.
- `session_audit.py --touched` printed only the first 90 characters of a shell command and ignored `--width`.
 It now honours `--width`; pass `--width 1500` when counting tool use.

---

## Added 2026-12-05: the 12-05 review

Graded the last 100 sessions by last activity (2026-10-02 to 2026-12-06). No new tool was due; the audit tools
themselves miscounted, so the fixes went there.

### Transcript order and copied turns (every transcript tool)
- `vixio.transcript_time(path)` returns the last `"timestamp"` in a transcript (it reads only the last 256 KB and
 falls back to the mtime). 181 of 233 transcripts carry one shared mtime, 2026-11-26 21:02, so "newest" and
 "last N" by mtime picked the wrong sessions. `session_audit`, `cost_calibrate` and `ClaudeCostAuditMk2.py` sort by
 it now.
- A forked or resumed transcript copies its parent's entries with the same message ids. Both tools now count an
 assistant message once per run: 2,442 of 49,250 turns (4.9%) were copies.

### session_audit.py: many sessions, one report
```
python tools/session_audit.py --last 100 --skip 5d51df39
python tools/session_audit.py --last 100 --list # spills, big reads, refusals, largest first
```
- `--last N` grades the N most recent transcripts; `--skip PREFIX` (repeatable) leaves one out, usually the session
 running the audit. With `--all` or `--last` the output is a summary: totals, PASS / FAIR / FAIL per rule, a
 per-project table and the worst sessions.
- "Cap large results" counts only results the harness saved to a file (the `<persisted-output>` marker). A Read
 over 30,000 characters is not saved to a file; it has its own row now, "Read narrowly".
- A `compact_boundary` entry resets the repeat-read state, so a read after a compaction is not a repeat.

### cost_calibrate.py
```
python tools/cost_calibrate.py --skip 5d51df39 --last 100
```
- `--last N`, applied after `--skip`. The default cuts now include 2026-11-21 and 2026-12-05.
- New section "Full-context cache rewrites by period": a turn whose cache write is over half of a 40,000+ token
 context, with its cause read from the gap since the previous real turn (idle 60+ min, idle 5-60 min, model
 switch, other). Synthetic turns are skipped when finding that previous turn; before that fix, a synthetic turn's
 model read as a model switch, and 8 rewrites from 11-21 to 12-05 were filed as switches.

## Added 2026-12-25: the 12-25 review

Graded the 119 most recent sessions (last active 2026-10-04 to 2026-12-25) and read the 294 scripts archived since
2026-12-05. About 5,000 tool runs since 12-05 (`census` 1,471, `source_lint` 429, `anchored_edit` 351,
other three raised by the command the tool ran.

### video_frames.py stills: contact sheets of still images (4 sessions, 5 scripts)
```
python tools/video_frames.py stills <path> --out sheet.jpg --cols 3 --width 480
python tools/video_frames.py stills <path> --out hub.jpg --flip --flipped-dir <path> --match Hub
```
- Files, folders and globs; `--match` and `--skip` filter by name; `--flip` turns raw Unity grabs upright and
 `--flipped-dir` keeps the upright PNGs. Each cell is labelled with the name and native size.
- Images shrink to the cell and never grow without `--grow`; each row is as tall as its tallest image. Past
 `--per-sheet` (24) the sheets are `NAME_00`, `NAME_01`. Needs Pillow, not ffmpeg. Exit 1 when an input matched nothing.
- Replaces `sheet`, `sheet2`, `pose_sheet`, `hub_sheet` and `hub_contact_sheet`.

### anchored_edit.py --root and --inline (1 wrapper, 17 note scripts)
```
python tools/anchored_edit.py --patch "$S/notes.patch" --root <path> --inline
```
- A patch's relative paths resolved beside the patch file, the scratchpad, so they missed; `papply.py` (be6a1c84)
 rewrote every path and added `inline` to every block. `--root DIR` resolves relative targets against DIR (patch
 paths, spec `files`, `--files`). `--inline` (patch only) lets every anchor match part of a line.
- Note scripts kept doing one append plus part-of-line replaces in internal notes and memory files: exactly this. Files outside the repository need absolute paths in the patch.

### Fixes from real calls (later the same day)
- **`session_audit.py` repeat reads:** a Bash call that reads one file at two ranges listed the path twice and was
 counted as a repeat of itself. 674 of the 696 "same-range re-reads" in the 32 sessions since 12-05 were this; the
 true count is 22. "Re-read right after an edit" now counts only a read in the same or the next turn as the write
 (86 of 455 since 10-05; the other 343 came 4 or more turns later, which is ordinary work). "Never touch a file
 twice" went from 15 FAIL to 0 in those 32 sessions.
- **`cost_calibrate.py`** default periods now end with 2026-12-15 and 2026-12-25.
- **`session_audit.py` "No double backslash in Bash"** still grades the rule, which stays; the mechanism behind it
 changed (re-probed 2026-12-25).
