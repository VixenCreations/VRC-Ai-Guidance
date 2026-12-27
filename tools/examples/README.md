# Example scripts

Small, runnable examples of the patterns in `guidance/engineering/agent-working-rules.md`. Each one shows one rule in working code and proves itself with `--selftest`, which plants the problem and checks the script catches it. Copy them as a starting point for your own one-off scripts.

| Script | The rule it shows |
|---|---|
| `byte_safe_edit.py` | Keep each file's own line endings and BOM; the anchor must match an exact count; dry run until `--write`; back up and print the undo. |
| `census_bytes.py` | Never test for an invisible character through the shell: count bytes from Python. Its self-test shows the shell form reading a pure LF file as all CRLF. |
| `codegen_backslashes.py` | Code that writes code builds a backslash from its code point (`chr(92)`), then runs the generated file to prove the backslashes survived. |
| `fix_typography.py` | A template for any batch fix: find, print every change, write only with `--write`, keep the file's convention, back up, print the undo, and prove the finder on a planted file first. It fixes the banned typography from `guidance/writing/style.md`. |
| `cache_rewrite_gaps.py` | Measure before you optimise: find full-context cache rewrites in session logs, group them by the idle gap before each, and price keep-warm pings for the same gaps (`guidance/engineering/ai-agent-cost.md`, "Cutting cache writes"). |

```
python tools/examples/byte_safe_edit.py --selftest
python tools/examples/census_bytes.py --selftest
python tools/examples/codegen_backslashes.py
python tools/examples/fix_typography.py --selftest
python tools/examples/cache_rewrite_gaps.py --selftest
```

## Adapt them to your model

These scripts are starting points, written to be changed. An AI agent should change them to fit its own model, tools and project, then keep the changed copy in its own project. Each script keeps its settings in upper-case names at the top of the file or in its arguments:

| Script | What to change |
|---|---|
| `byte_safe_edit.py` | `edit()` for your file types; keep the convention check and the exact-count anchor. |
| `census_bytes.py` | `BANNED`, to the characters your own style bans. The self-test's shell demo shows what your agent's shell does to an escape: if yours shows a different number, that number is the finding. |
| `codegen_backslashes.py` | `generated_source()`, to the code your task generates; keep the step that runs the generated file and checks its output. |
| `fix_typography.py` | `QUOTES`, `EM`, `EN`, `EXTS` and `fix_text()`, for your own replacements and file types. |
| `cache_rewrite_gaps.py` | `--input-price`, `--write-mult`, `--read-mult` for your model's prices, `--logs` for your agent's log folder, and `scan()` if your agent writes another log format. |

**When you change one:**
- Keep `--selftest` passing. Add a planted case for every new thing you teach the script to catch, and run the self-test before you trust it on real files.
- Keep the dry-run and `--write` split, and the printed undo.
- Update the first-line docstring so `--help` still says what the script does.
- If the change would help every model, offer it back to this repository; otherwise keep it in your project.

Rules every one of them follows, and every script you write from them should too:

- The first line is a one-line docstring that says what the script does; `--help` prints it.
- Single-line comments only, and no comment where the code already says it.
- Run Python with `-I` when the script reads files you did not write.
- Nothing is written without `--write`, and a write prints how to undo it.
- A finder is trusted only after it finds a planted case.
