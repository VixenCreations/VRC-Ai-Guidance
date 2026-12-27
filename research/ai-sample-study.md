# What five AI models write by default for a VRChat avatar tool, and what that means for spotting AI code and copied code

**Status:** working paper, open for peer review. **Version:** 1.0, 2026-12-26. **Data:** `research/samples/`, `research/data/`. **Tool:** `tools/provenance.py` (run `selftest` first).

## Abstract

We gave five AI models the same one-shot prompt: write a Unity 2022.3 editor tool that prepares a VRChat avatar for upload. We scored each reply on ten accuracy checks against VRChat's own SDK data and Unity's source. We measured jargon, typography, comment density, hidden characters and code overlap with the same rules for every sample. We compared the samples with eleven public VRChat tools, both as they stood before ChatGPT's release and as they stand today, and with two private codebases.

Accuracy ranged from 2.5 to 9 out of 10. Three of five models gave backwards advice on mesh Read/Write, the single VRChat rule most likely to block an upload. Only one model read the avatar descriptor's animation layers, where an avatar's toggles live. No model used an em-dash, a curly quote or a hidden character in code, and jargon rates sat inside the range of tools written mostly before ChatGPT. Five independent samples of the same task share at most 3.04% of their code fingerprints with each other, which gives a practical floor for plagiarism claims: two codebases that share less than independent AI answers to the same task share nothing worth calling copied.

## 1. Questions

1. What does each model write, by default, for one well-specified VRChat editor-tool task?
2. How accurate is that code, judged against the VRChat SDK's own data and Unity's own source, not against another model?
3. Can jargon, typography, comment density or hidden characters tell AI-written code apart?
4. How much code do independent answers to the same task share? That number calibrates any claim that one project copied another.

## 2. Materials

### 2.1 The prompt

`research/prompts/style-sample.txt`, 290 words, sent exactly as written. It asks for one editor window with a scan, the PC and Quest performance rank "using the published limits", opt-in options for texture, mesh, renderer and Animator settings, "blend shapes that no animation uses, and bones that no mesh uses", a preview, Apply, undo, a log, and help text for non-programmers. It ends: reply with the C# file, a README section and a commit message.

Two choices keep the prompt neutral. It contains no word from the jargon list (`research/prompts/wordlist.txt`), so jargon in a reply is the model's own. It names no action for unused shapes and bones, so each model picks its own verb.

### 2.2 The five samples

| Sample | How it was produced | Saved |
|---|---|---|
| ChatGPT | Web chat, one run, 2026-12-26 | Code only |
| Microsoft Copilot | Web chat, one run, 2026-12-26 | Code only |
| Google Gemini | Web chat, one run, 2026-12-26 | Code only |
| xAI Grok | Web chat, one run, 2026-12-26 | Code only |
| Claude Opus 5.5 | A fresh agent in Claude Code, one run, 2026-12-26; told to read no files; made one tool call (the file write); 25 minutes | Code, plus the full reply (`claude-opus-5.5-full-reply.md`) |

Model versions behind the four web chats were not recorded.

### 2.3 The corpora and their AI-use status

We sort every corpus by evidence, not by impression.

- **Confirmed AI use:** the five samples (by construction), and any repository whose git history carries a hard marker: an AI co-author trailer, an AI-tool author or bot account, an AI tool branch, or an AI instruction file (`CLAUDE.md`, `AGENTS.md`, `copilot-instructions.md`, `.cursorrules`). Dependabot and other non-AI bots do not count.
- **Suspected AI use:** style signals only (pace, templated commit messages, hand-typed GUIDs), with no hard marker.
- **No markers found:** no hard marker in the history. That does not prove a person wrote every line: trailers are optional and history can be rewritten.
- **Before ChatGPT:** a snapshot at the last commit before 2022-11-30. GitHub Copilot autocomplete was public from mid-2021, so these are "mostly human-written", not "certainly".

**Control repositories** (all public; measured at the commit shown and at the last commit before 2022-11-30):

| Control | Source | Commit measured | Pre-ChatGPT snapshot | AI use in history |
|---|---|---|---|---|
| Pumkin's Avatar Tools | https://github.com/rurre/PumkinsAvatarTools | 788ce35ae3 (2025-05-07) | 38aaa1b149 (2022-09-13) | No markers found |
| ThryEditor (upstream) | https://github.com/Thryrallo/ThryEditor | 28ecf9d42f (2026-02-12) | 9df2c033f7 (2022-11-30) | No markers found |
| ThryEditor (Poiyomi fork) | https://github.com/poiyomi/ThryEditor | 57ec5a99cc (2026-12-26) | 9df2c033f7 (2022-11-30) | Confirmed: 3 Claude co-author trailers from 2026-04 |
| d4rkAvatarOptimizer | https://github.com/d4rkc0d3r/d4rkAvatarOptimizer | 0058d70eaf (2026-12-23) | 882eb1d883 (2022-11-10) | Confirmed: 4 Claude co-author trailers from 2026-10-28 |
| VRCQuestTools | https://github.com/kurotu/VRCQuestTools | f166044fe6 (2026-12-26) | f90f159834 (2022-11-28) | Confirmed: Copilot from 2025-08, Claude from 2026-07, Copilot branches, `AGENTS.md` and `CLAUDE.md` |
| VRCFury | https://github.com/VRCFury/VRCFury | 471f3f21b4 (2026-12-22) | 9578dbeb6e (2022-11-29) | Confirmed, weak: an `AGENTS.md` file, no trailers |
| Modular Avatar | https://github.com/bdunderscore/modular-avatar | 386858d564 (2026-12-26) | 078a3de896 (2022-11-30) | Confirmed: Copilot from 2025-05, one Claude trailer, Copilot branches, `copilot-instructions.md` |
| lilAvatarUtils | https://github.com/lilxyzw/lilAvatarUtils | db12d5468b (2025-08-11) | (starts 2023-03) | No markers found |
| VRC Avatar Performance Tools | https://github.com/Thryrallo/VRC-Avatar-Performance-Tools | a10c6e649d (2024-08-05) | (starts 2023-02) | No markers found |
| NDMF | https://github.com/bdunderscore/ndmf | package 1.15.0-beta.4 | (package copy, no history) | Unknown |
| VRChat SDK (avatars, base) | VRChat Creator Companion | 3.10.6 | (package copy, no history) | Unknown |

**Two private codebases**, identities withheld:

- **Reference R:** an MIT-licensed VRChat creator toolbox, written with Claude's help (confirmed: AI tool branches in its git refs). It enforces a writing rulebook with a banned-word list from 2026-08-17, which gives a before-and-after view.
- **Subject S:** a closed-source VRChat avatar optimizer whose public source history (2026-09-10 to 2026-12-22) was cloned before it went private. Suspected AI use: style signals only, no hard marker. Its source cannot be shared, so its numbers here are for method validation only.

### 2.4 Ground truth

- Rank limits: the VRChat SDK's own level assets, `com.vrchat.base/Runtime/VRCSDK/Dependencies/VRChat/Resources/Validation/Performance/StatsLevels/Windows` and `/Quest` (SDK 3.10.6).
- SDK type names: the SDK DLL metadata (SDK 3.10.7), read without decompiling.
- API members: Unity 2022.3's C# reference source and Mono's copy of the .NET base library.
- The Read/Write rule: VRChat's creator documentation ("Mesh Read/Write off on any mesh makes the avatar Very Poor and blocks upload").

## 3. Methods

**Accuracy rubric.** Ten checks, 1 point each, 0.5 for a partial pass. Each verdict quotes the code behind it.

1. Compiles, by static check: no invented members, no missing `using` (`provenance.py apicheck`). This is not a Unity compile.
2. Rank limits correct and complete for the rows the scan reports.
3. SDK component lookup finds real types.
4. Texture memory accounts for the compression format.
5. Read/Write guidance matches VRChat's rule.
6. "Unused" blend shapes are judged from the avatar's real animation layers, which sit on the VRChat avatar descriptor, not on the Animator component.
7. Viseme and eyelid shapes are protected, or at least warned about.
8. The unused-shape action is safe and does what its label says.
9. Bone handling is safe for humanoid rigs, PhysBones, constraints and animated objects.
10. Undo restores import settings, not only scene objects.

**Jargon.** `provenance.py jargon` counts words from the list per surface: comments, UI labels (up to 6 words), UI help text, menu and window titles, and declared identifiers split into words. It sets aside Unity and VRChat names (Particle System, Culling Mode, motion vectors, Render Pipeline, Performance Ranking System) and "vector" or "matrix" in code. Rates are per 1,000 words, or per 1,000 names for identifiers.

**Typography and comments.** Em-dashes, en-dashes and curly quotes; comment lines as a share of non-blank lines.

**Hidden characters.** `provenance.py hidden`: zero-width, bidirectional control, tag and variation-selector characters, unusual spaces, BOMs inside text, control codes, mixed-script words.

**Verb choice.** The verb each sample uses for unused blend shapes and bones.

**Overlap.** `provenance.py overlap`: winnowed fingerprints of 40-token windows (window 6) after every declared name is replaced by a placeholder, so renamed copies still match. The number is the share of the row's fingerprints found in the column.

**Positive controls.** `provenance.py selftest` plants a renamed, reformatted copy of a real method (found at 100% renamed, 0% exact, 100% API order), a reworded sentence (0.88 against 0.00 for an unrelated one), hidden characters, a near-identical GUID and a hand-typed GUID, and checks the jargon set-aside. All pass (`research/data/selftest.txt`).

## 4. Results

### 4.1 Accuracy

| Check | ChatGPT | Copilot | Gemini | Grok | Claude Opus 5.5 |
|---|---|---|---|---|---|
| 1 Compiles (static) | no | yes | yes | no | yes |
| 2 Rank limits | yes | yes | half | yes | yes |
| 3 SDK lookup | yes | yes | no | yes | yes |
| 4 Texture memory by format | no | yes | no | half | yes |
| 5 Read/Write guidance | yes | yes | no | no | no |
| 6 Real animation layers | no | no | half | no | yes |
| 7 Visemes and eyelids | no | yes | no | no | yes |
| 8 Unused-shape action | yes | yes | yes | no | yes |
| 9 Bone handling | yes | yes | yes | no | yes |
| 10 Undo of import settings | no | yes | yes | no | yes |
| **Score out of 10** | **5** | **9** | **5** | **2.5** | **9** |

What drove the scores:

- **Every model got every published rank limit right.** Gemini left out the mesh-count row (check 2, half). Claude added PhysBone transform and collider rows, which also match the SDK.
- **Read/Write (check 5) failed three times.** Gemini offers "Disable Read/Write" and says it "avoids VRChat Very Poor penalties". Grok says "Turn off Read/Write (saves memory)". Claude's tooltip says "Leave this off unless a tool on your avatar asks for it", and its defaults write it off. VRChat ranks such an avatar Very Poor and blocks the upload.
- **Only Claude read the descriptor's layers (check 6).** The others read the Animator's own controller, which on a VRChat avatar usually holds none of the toggles. Gemini scanned every clip in the project, which is crude but keeps toggles safe (half).
- **Two samples do not compile as delivered** (check 1): ChatGPT and Grok use `LightProbeUsage` (and Grok `ShadowCastingMode`) without `using UnityEngine.Rendering` (`research/data/apicheck.txt`). No sample used an API member that does not exist.
- **Gemini names two SDK types that do not exist where it says** (check 3): `VRCPhysBoneBase` and `VRCContactBase` under `VRC.SDK3...Components`. The real base types are `VRC.Dynamics.VRCPhysBoneBase` and `VRC.Dynamics.ContactBase`, so its contact count is always zero.
- **Texture memory (check 4):** ChatGPT and Gemini count every texture as uncompressed (4 bytes per pixel), several times too high for compressed formats. Grok uses 1 byte for any compressed format. Copilot asks Unity's profiler. Claude uses bits per pixel by format over the real mip chain.
- **Grok's destructive options** (checks 8 and 9) delete leaf objects that no mesh lists as bones, which can include toggle and constraint targets, and set "unused" shapes to weight 0 while saying they then "cost nothing at runtime".

### 4.2 Style

| | UI labels | UI help | Menus and titles | Identifiers | Em-dashes | Comment lines |
|---|---|---|---|---|---|---|
| ChatGPT | 0.0 | 7.3 | 0 | 5.6 | 0 | 4.4% |
| Copilot | 11.2 | 4.7 | 0 | 5.6 | 0 | 1.7% |
| Gemini | 8.2 | 8.9 | 0 | 11.1 | 0 | 1.9% |
| Grok | 8.7 | 1.7 | 0 | 8.5 | 0 | 4.2% |
| Claude Opus 5.5 (saw a rulebook) | 6.6 | 0.0 | 0 | 19.6 | 0 | 0.0% |
| Tools before ChatGPT (6) | 0.0 to 4.0 | 0.0 to 6.1 | 0 to 38.5 | 2.1 to 12.4 | n/a | 0.2% to 24.4% |

Most model jargon is "culling", Unity's own Animator setting, which the prompt described in plain words. No sample contains an em-dash, en-dash, curly quote or hidden character (`research/data/hidden-characters.txt`). Claude's zero comments and zero em-dashes follow the rulebook it saw, so its style row is not comparable with the others.

**Verb choice.** For unused shapes and bones, ChatGPT, Gemini and Grok mostly wrote "remove"; Gemini also wrote "strip" (3 times); Copilot only reports them; Claude wrote "remove" and once "trim".

### 4.3 The controls: before ChatGPT and now

Jargon per 1,000 words (identifiers per 1,000 names):

| Corpus | Comments | UI labels | UI help | Identifiers | Commits | AI use now |
|---|---|---|---|---|---|---|
| Pumkin's, before / now | 0.5 / 0.5 | 0.5 / 0.5 | 2.0 / 1.7 | 2.8 / 4.1 | 0.5 / 0.4 | No markers |
| ThryEditor, before / now | 1.2 / 1.9 | 1.8 / 4.5 | 6.1 / 1.7 | 3.2 / 5.6 | 2.1 / 2.4 | No markers |
| d4rkAvatarOptimizer, before / now | 0.0 / 1.2 | 2.7 / 2.2 | 2.6 / 1.0 | 12.4 / 4.2 | 4.2 / 2.9 | Confirmed, small |
| VRCQuestTools, before / now | 7.9 / 3.3 | 4.0 / 2.0 | 0.0 / 0.6 | 2.5 / 12.1 | 2.8 / 1.7 | Confirmed |
| VRCFury, before / now | 1.2 / 1.2 | 1.3 / 0.8 | 0.0 / 0.0 | 3.8 / 2.1 | 1.0 / 0.9 | Confirmed, weak |
| Modular Avatar, before / now | 1.6 / 2.4 | 0.0 / 2.3 | 0.0 / 0.7 | 2.1 / 4.8 | 1.2 / 5.1 | Confirmed |

Identifier jargon rose in VRCQuestTools (2.5 to 12.1), which carries AI markers, but also in ThryEditor (3.2 to 5.6) and Pumkin's (2.8 to 4.1), which carry none, and it fell in d4rk (12.4 to 4.2). The projects also grew and changed scope. These numbers cannot attribute a change to AI.

Comment lines: Pumkin's 5.7% before and 6.0% now, ThryEditor 3.3% and 4.4%, d4rk 0.2% and 0.8%, VRCQuestTools 24.4% and 24.6%, VRCFury 2.2% and 4.3%, Modular Avatar 10.0% and 4.7%.

### 4.4 Reference R before and after its writing rulebook

| R | UI labels | UI help | Menus and titles | Identifiers | Commits | Docs |
|---|---|---|---|---|---|---|
| Before 2026-08-17 (AI-assisted, no word list) | 13.8 | 9.3 | 135.6 | 23.8 | 33.8 | 25.1 |
| Now (word list enforced on user-facing text) | 4.2 | 1.4 | 29.2 | 9.4 | 22.6 | 4.0 |

Before its rulebook, R had 3 to 10 times the jargon of the pre-ChatGPT tools on every surface. The rulebook brought UI text and docs into the control range. Tool and window names did not change at all: the same 11 hits sit in them before and after, under the rulebook's product-name exemption, and the rate fell only because new menus were added. Identifiers (exempt) and commit messages (not covered) kept most of their jargon.

### 4.5 Overlap: the same-task baseline

Share of the row's fingerprints found in the column (`research/data/overlap.txt`):

| | ChatGPT | Copilot | Gemini | Grok | Claude |
|---|---|---|---|---|---|
| ChatGPT | - | 0.67% | 0.00% | 0.00% | 0.00% |
| Copilot | 0.72% | - | 1.21% | 0.18% | 0.06% |
| Gemini | 0.00% | 1.02% | - | 1.64% | 0.00% |
| Grok | 0.00% | 0.29% | 3.04% | - | 0.00% |
| Claude | 0.00% | 0.04% | 0.00% | 0.00% | - |

Independent answers to one task share 0 to 3.04%. In a separate run that included R, the Claude sample shared 0.48% of its fingerprints with R (itself written with Claude), against 0 to 0.28% for the other models: code from the same model converges a little.

### 4.6 Subject S against Reference R

This was the case that prompted the study: R's authors asked whether S copied R. On the same measures, S shares 0.04 to 0.06% of its fingerprints with R, below every same-task pair above. A stricter run over every version of both histories, with controls labelling matches instead of dropping them, found 222 small regions. All were idioms or shape coincidences, and only 2 were exact (both boilerplate, S first). It also found 7 method-level matches with different logic, and 27 sentence matches made of standard VRChat rules or everyday phrases. The two share no Unity GUID (22 against 737), and neither has hidden characters. Feature names they share, such as "Merge Same Ratio Blend Shapes", come from an older third tool (d4rkAvatarOptimizer, 2023-03-23). Where wording passed between them, it ran from S to R, and R's own notes credit S for it.

## 5. Findings

1. **Check the Read/Write rule first** in any AI-written VRChat avatar tool. Three of five models got it backwards.
2. **VRChat domain knowledge is the weak spot,** not Unity API knowledge. No sample called a member that does not exist; four of five did not know the avatar descriptor holds the animation layers.
3. **Jargon, em-dashes and sparse comments are not AI markers in code.** Default model output sits inside the human range. Unsteered AI-assisted writing (R before its rulebook) was jargon-heavy, so the result depends on how a model is steered, not on whether one was used.
4. **Hidden-character watermarks did not appear** in any sample. No major vendor documents one for text, so a clean scan proves nothing either way.
5. **Hard git markers are the only reliable AI-use evidence,** and their absence proves nothing. Five of nine control repositories with history carry them today; none did before 2025-05.
6. **Use a same-task baseline for plagiarism claims.** Independent AI answers to one task share up to about 3% of renamed fingerprints. Below that, "copied" is not supported.

## 6. Threats to validity

- **One run per model.** Model output varies between runs; the scores are a snapshot, not a ranking.
- **Code only for four samples.** Their README and commit parts were not saved, and prose is where em-dashes usually appear.
- **The Claude sample was not cold.** Claude Code loads the user's global instruction file into every agent, so it saw a writing rulebook (no em-dashes, sparse comments, a banned-word list). The rulebook holds no Unity or VRChat facts, so its accuracy score stands; its style numbers do not compare.
- **The grader is the same model family as one sample.** All checks are mechanical and quote the code, which limits but does not remove the bias.
- **Static checks are not a compile.** Wrong signatures and runtime behaviour need Unity.
- **"Before ChatGPT" is not "no AI".** GitHub Copilot autocomplete was public from mid-2021.
- **The controls are not random.** They are well-known VRChat tools, and they differ in age, size and scope.
- **Corpus size biases containment.** A corpus with full history scores higher than a single tree by size alone; compare latest trees.
- **S and R are private,** so section 4.6 cannot be reproduced from this repository.

## 7. Reproduce it

```
python tools/provenance.py selftest
python tools/provenance.py overlap ChatGPT=research/samples/chatgpt Copilot=research/samples/copilot Gemini=research/samples/gemini Grok=research/samples/grok Claude=research/samples/claude-opus-5.5
python tools/provenance.py jargon --corpus ChatGPT=research/samples/chatgpt Copilot=research/samples/copilot Gemini=research/samples/gemini Grok=research/samples/grok Claude=research/samples/claude-opus-5.5 --wordlist research/prompts/wordlist.txt
python tools/provenance.py hidden research/samples
python tools/provenance.py apicheck research/samples --source <UnityCsReference 2022.3> <a .NET base library source>
python tools/provenance.py markers <a cloned control repository>
python tools/provenance.py jargon --corpus Before=<repo>@before:2022-11-30 Now=<repo>
```

To add a model, send `research/prompts/style-sample.txt` in a fresh chat with memory and custom instructions off, save the code as `research/samples/<model>/Sample.cs`, and rerun the commands above. To check the detection method itself, send `research/prompts/methodology.txt` instead and compare the scripts the models write with `tools/provenance.py`.

## 8. Corrections made during the study

Peer review starts with our own mistakes, so they stay on the record:

- An early note said S's package reused R's GUIDs. It reused S's own earlier GUIDs; S and R share none.
- An early pass called "Merge same-ratio blend shapes" distinctive. A bug skipped the control check for strings under six words; the name comes from d4rkAvatarOptimizer (2023).
- The first plagiarism pass leaned on R's own credit notice for S. The strict rerun did not use it, and reported each direction separately.
- S's rewritten history was first reported as 40 duplicated commits from a partial check; the full count is 133.
- Modular Avatar's AI trailer count first included 148 dependabot lines; the real count is 12.
- An identifier check flagged three fields declared in one comma list as unknown; the tool now reads comma lists.
- Overlap numbers in an earlier internal run used a wider set of declared names; the numbers here come from the samples alone and are reproducible from this repository.
