# Engineering practice

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

---

## Found a real gap? STOP and surface it (all projects)

**When work uncovers a real gap, raise it as its own item so it can be examined, decided on, and fixed. Do not bury it in a closing summary, and do not quietly fix it either.** A gap mentioned in the last paragraph of a long reply is a gap that gets lost.

**What counts as a real gap.** All three must hold:
1. **It is verified, not suspected.** Read in the code, seen in a log, or reproduced. A hunch is not a gap - go and check first, then raise it or drop it.
2. **It sits outside the current task**, so finishing the task will not fix it.
3. **Leaving it costs something concrete:** a user-visible failure, a published claim that is now false, a safety or security issue, work that silently does nothing, or a feature that ships half-wired.

**What to do, in order:**
- **Name it near the top of the reply**, under its own heading, not appended as an afterthought.
- **State the evidence** - the file and line, the log row, the measured number. "X looks wrong" is not a report.
- **Say what it costs and what the options are.** Include the cheap option and the correct option when they differ.
- **If the fix is a design or scope decision, use `AskUserQuestion` with concrete options.** Header space, a version bump, which of two behaviours is intended - those are the user's calls, not mine.
- **If the fix is unambiguous and inside the current task, fix it** and report it as fixed.
- **Persist it** so it survives the conversation: an issue, the project's internal notes, or its to-do file. A gap raised only in chat is a gap lost at the next `/compact`.

**Never do these:**
- Silently widen scope to fix it. The user decides what gets built.
- List it as a bullet among ten others so it reads as routine.
- Report it and then act as though it were resolved.
- Raise style preferences, hypothetical risks, or already-tracked TODOs as gaps. That trains the signal to be ignored, which is worse than not raising anything.

**The test: if the user found this themselves in three months, would they ask "why did you not tell me?"** If yes, it is a gap. Raise it now.

---

### Line endings, BOMs, and the grep false pass

Unity warns per file: *"There are inconsistent line endings... Some are Mac OS X (UNIX) and some are Windows"*. It only complains about **inconsistency WITHIN one file**, never about different files using different conventions.

**Conventions inside one repository are often not uniform, so "just normalise everything" is wrong.** Check each file's own convention first.

**Two ways I broke this on 2026-08-10, both silent:**

1. **An agent's file-edit tool can write LF.** Editing a CRLF file leaves lone LFs behind - 2 per insert in each of the four shaders. That is the exact warning above.
2. **PowerShell `Set-Content -Encoding UTF8` rewrites the WHOLE file to CRLF and STRIPS the BOM.** It turned `Common.cginc` from LF+BOM into CRLF+noBOM in one go. **No Unity warning fires**, because the result is internally consistent - it just shows as a whole-file diff and quietly violates the house "BOM/newline style preserved" rule.

**Why the BOM matters:** the fxc harnesses strip BOMs when staging cgincs because fxc throws `X3000` at line 1 on one. Unity itself is fine either way. So a stripped BOM will not fail a probe and will not fail an import - nothing catches it.

**How to check (byte-level, not `file`):** walk the bytes counting `0x0A` preceded by `0x0D` (CRLF) vs not (lone LF); BOM is `EF BB BF`. `Mixed = CRLF>0 && LoneLF>0`.

**How to fix without touching content:** normalise to the file's OWN original convention, and verify by hashing the text with line endings collapsed and the BOM trimmed before and after - it must be identical. Recover the original convention from dated backups, which is how the `Common` BOM loss was proven rather than guessed.

**Do this after any batch of edits**, before regenerating any generated index of the repo.

**A third way, 2026-09-03, and it is worse because it faked a PASS:**

3. **`grep -c $'\r$'` through an agent's shell tool does not test for a carriage return.** The `$'\r'`
 escape does not survive quoting, so the pattern degrades to `$`, which matches EVERY line. The
 companion `grep -cv $'\r$'` then returns 0. Together they read exactly like "every line is CRLF,
 none are LF" for a file that is pure LF.

 That check was run on four shaders and seven docs and passed all of them. Every one was wrong.
 Acting on it, a session wrote hardcoded CRLF into files that were LF and left eleven of them
 mixed: four shaders, five changelogs and two docs.

 **Use a byte census, run from Python.** Never `grep` for a
 carriage return through an agent's shell tool.

**Related, same day, same root cause:** a Bash heredoc lost `CRLF = chr(13) + chr(10)`, so
`str.find(CRLF, i)` returned -1 and five inserted lines landed at byte index 1, splitting the word
`Shader` at the top of all four shader files. The global heredoc rule covers this. Author the script
with the Write tool and run it; do not pipe Python into a heredoc when the content or the paths
carry a double backslash (narrowed 2026-12-05, when an agent's shell tool halved `\\`; a re-probe on 2026-12-25 found no halving, but the rule stays because the behaviour changed once).

**A fourth way, 2026-09-12: Git Bash `sed` and `grep` drop the CR before each LF.**

- `sed -i` on a CRLF file rewrote the whole of `LightVolumes.cginc` as LF. The result is internally
 consistent, so Unity says nothing.
- `sed -n 1,2p file | cat -A` shows `$` with no `^M` on a CRLF file, and `grep -c "$(printf '\r')"`
 returns 0 on it. Both read like "this file is LF".
- `cat -A file` and `od -c` on the file itself do show `^M` and `\r`, and the Python byte census is
 always right. Checked side by side on `HOW_TO_USE.md` the same day.
- After any `sed -i`, re-run the byte census and restore the file's own convention.
- The same session's file-edit tool calls on the CRLF `HOW_TO_USE.md` kept it CRLF (287 CRLF, 0 lone LF).
 The "file-edit tool can write LF" line above may be version dependent, so census the file rather than trust
 either behaviour.

---

### Changing behaviour that alters existing customer data

Asked on 2026-08-21 how to land a fix that changes how every existing AudioLink material reacts, the user chose **opt-in with the old curve as the default** over a clean recalibration, and over an editor-side upgrader.

**Why:** materials are customer data and there is no version control here. A silent look change after an update is not recoverable by the customer, and an upgrader that approximates old values is not verifiable per material. A dropdown they can find is.

**How to apply:**
- Add a mode switch, default it to the existing behaviour, and make the new path **bit-identical-verifiable** against the old one. For the AudioLink curve I proved max difference 0.0 across 400 samples before claiming it. Do that proof, do not assert it.
- Every new control defaults to a no-op value, so an updated material renders identically until someone goes looking.
- **The exception the user accepted in the same session:** removing a hidden, uncontrollable coupling counts as a defect fix, not a breaking change. Five matcaps were secretly driven by emission layer 1's AudioLink slider with no band, no amount and no off switch. That was removed outright, with a `### Heads up` naming the exact setting (~0.25) that reproduces the old peak. Preserving it would have meant shipping a visible control that fought an invisible one.
- The test between the two: **could the user find and turn off the old behaviour?** If yes, preserve it behind a default. If no, it is a defect, so fix it and document the restore.

---

### Confirm before a large or consequential overwrite

When importing external data into `data/*.json`, the user wants the data applied, but on large or
consequential overwrites of the core dataset, surface the scope and ask before writing.

**Why:** Across the 2026-07-23/24 data imports, the honest reviewer's move each time was to (1) diff the
source against our data, (2) surface non-obvious findings the user did not know (e.g. old ceilings were a
floor x2 placeholder; 55 fish had XP disagreeing with their rarity in an inconsistent pattern), then (3)
ask a focused AskUserQuestion about scope (fill-only vs full-normalize, verified-only vs include
unverified, which source wins for a contested field). The user consistently answered and picked the
"(Recommended)" option, which confirmed the approach.

**How to apply:**
- Always write the transform as a dry-run script first (print the full before/after diff), then re-run with `--write`.
- Reject internally-impossible source rows rather than importing them (e.g. Snerx Herring had price floor 26 > ceiling 21; skip and flag, do not write).
- Skip rows the source itself flags UNVERIFIED unless told otherwise.
- After writing, verify: both trees byte-identical (`diff -q data/x cloudflare-site/data/x`), valid JSON, unique ids, no floor>ceil, report what remains at 0.
- Give the exact `git checkout --` undo command in the summary. No commits unless asked.

Related:,.

---

### Edit the canonical source, never the deployed copy

When a project keeps one authoring copy and a deployed copy that Unity compiles (a package checkout and its copy inside a test project, for example), make every fix in the authoring copy. Diagnose from the deployed path if that is where the error shows, but never edit both: two edited copies drift apart.

---

## Numbers a tool reports, and numbers you quote

**A batch action must never move the number its tool reports the wrong way.** Texture Check led with a
VRAM total and a VRChat rank, and its Fix All raised texture memory by over 100 MB: `NoMipmaps` and a
move to BC5 for normal maps both cost memory. Tag each fix Saves, Neutral or Costs, keep Costs out of
the batch, and write the cost on that fix's own button.

**A before/after belongs to one measurement method, or it is not a delta.** "1737 before, 1180 after,
586 stripped" joined an old dump, a simulation of new source, and a total that counted strips which
already existed. Measured one way it was 1713 to 1180. The wrong figure reached four changelogs and a
Discord post before anyone checked it.

**Read what a parameter means before tuning it.** `directorMaxBPM` is a tempo limit, not a throughput
dial. Setting it to 1000 as "tuning" made every transient trigger a beat. Leave response-shaping values
at their defaults unless the code says what they do.

**Canary a verification tool before trusting a green run.** Plant a deliberate failure (an undefined
symbol, a missing file) and confirm the tool reports it. an avatar shader package probe read ALL CLEAN for months because
its compiler died before printing any diagnostic, so zero errors were parsed. A tool that exits non-zero with
nothing parsed must fail loudly. The same goes for a "safe" command: read its code path before running it
against a folder the user ships from (`--emit-list` was archiving release artifacts).

**A compile proves it builds, never that what it spawns is usable.** The first engine run of the
Director rig found four defects no probe could: a dead `UdonBehaviour` dragged in by a prefab, readback
left off, a CS0414 warning, and eight world-only fields on show.

---

## Bugs are fixed, never toggled

**The case.** A fur shader material turned white in a scene with Post Processing bloom. The cause was NaN
pixels, and Stop NaN Propagation on the camera hid them. The user asked for a camera-tool-style control set,
and the first build made the NaN removal part of an opt-in switch, off by default, with the source still
unknown. The user's verdict: a NaN is a silent killer. It breaks the shader in other people's worlds and
scenes, where the wearer never sees the camera settings, and a switch the wearer must find and turn on
protects nobody.

**The root cause, found once the question changed from "how do we offer this" to "how do we fix this":**
a scene lit only by Baked lights has no realtime directional light, so Unity passes
`_WorldSpaceLightPos0.xyz` as zero, and `normalize(0)` is NaN. Seven effect and fur shell sites normalized it
unguarded. Poiyomi guards the same case with `any(_WorldSpaceLightPos0.xyz)`. Baked-only worlds are common in
VRChat, so every one of them would have shown it.

**What the rule means in practice.**
- A defect gets fixed in the default path, and the user is told the toggle request became a fix.
- A net that catches the defect class (here a NaN and Inf scrub on every colour pass) is always on, never
 a control, and it does not replace the fix at the source.
- A control is legitimate when it offers a look someone could want: a brightness limit that tames a world's
 bloom is a style choice, so it stays a switch. A debug view that shows where broken pixels are is a tool,
 so it lives in Debug Tools.
- The customer-data rule's "opt-in, old behaviour as default" protects looks people chose. Broken output
 is not a look anyone chose, so that default does not apply to it.
- **Before the first sale there is no customer data at all.** An unreleased product has nobody's look to
 protect, so a fix goes in the default path even when the old result is arguably a look. Camera Pro's
 Tones in Stops shipped as an opt-in switch on 2026-09-22 and was folded into the default on 2026-09-30
 for exactly this reason (its old curve also failed the "would anyone choose it" test).

---
