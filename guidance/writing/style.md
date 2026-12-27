# Writing style and user-facing copy

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

---

## End-user-facing copy: friendly, brief, human (all projects)

**Where this applies:** anything a user actually reads. Inspector tooltips and helpboxes, every in-app help page, `CHANGELOG.md`, documentation pages and website copy, product/store pages, READMEs, and any pull-request description or docs going to a third party.

**Answer two questions and stop: what does this do (briefly), and how do I use it.** Cut everything else. Rationale, implementation detail, internals and edge cases belong in internal notes, not in front of a user.

**Tone: friendly and human.** Write to the person, not at them. Contractions are fine. Warmth is fine. Plain words beat precise-but-cold ones. Give them the one thing they need in order to decide or act, and trust them with it.

**Why (evidence, 2026-07-16):** AudioLink PR #371's maintainer, on docs I wrote: *"super verbose and contain tons of information that is arguably irrelevant... It looks to me like the direct output of an LLM. I don't personally have anything against the use of LLMs for coding assistance, but I find that even the frontier models are pretty useless at generating technical prose that is of any use to humans."* His prescription is now the standard: *"heavily cut down the information to state only what is relevant for an end-user. I.E. 'what does this feature do?' (very briefly), and 'how do I use it?'"* He said the same of the tooltips: *"I think these tooltips can be simplified quite a bit."*

**Self-check for the tells:** every detail given equal weight; completeness chosen over usefulness; hedging; restating the obvious; naming internals the reader cannot act on; three sentences doing one sentence's work; numbers quoted to a precision nobody needs. **The test: would a human have written this sentence, or is it here merely because it is true?** True is not a reason to include it.

**Internal docs are the deliberate exception** - internal notes, plans, memory - where exhaustive *is* correct. Do not let that voice leak outward.

---

## Internal technical docs: ASD-STE100 Simplified Technical English (all projects)

**Write all INTERNAL technical documentation in ASD-STE100 Simplified Technical English (STE).** This covers internal notes, internal plans, and internal engineering notes. It does NOT cover user-facing copy, which keeps the "friendly and human" rule above: `HOW_TO_USE.md`, `SHADERSETUP.md`, `CHANGELOG.md`, `shaderdocs.html`, tooltips and helpboxes, website copy, and any pull request or docs that go to a third party. When both rules could apply, the reader decides: an internal reader gets STE, an end user gets the friendly/human voice.

**Apply the STE writing rules thoroughly:**
- **Short sentences.** Use a maximum of 20 words for an instruction sentence and 25 words for a descriptive sentence.
- **One instruction per sentence.** Put each action in its own sentence.
- **Active voice.** Name the thing that does the action.
- **Simple verb tenses** (present, past, future). Do not use the perfect or progressive tenses when a simple tense works.
- **No gerunds** (an `-ing` word used as a noun or in a phrase), except inside an established technical name.
- **One word, one meaning.** Use the same term for the same thing every time. Do not use a word as more than one part of speech.
- **Use articles and structure words** (the, a, an). Do not write telegraphic text.
- **Prefer positive statements** to negative ones.
- **Use short, common, concrete words.** Replace long or vague words. Keep the real technical names (property names, macros, shader terms, API names, `m_*` headers, file paths); STE permits technical names and technical verbs.

**"Strictly adhere" means apply these rules thoroughly, not certified compliance.** Certified ASD-STE100 needs the licensed approved-word dictionary and a conformance checker, which this workflow does not have. Write to the STE rules as fully as the toolchain allows.

**Do not lose information.** STE changes the structure and the voice. It does not shorten the record. Keep every technical fact, number, file reference, and reason. Internal technical docs stay exhaustive; STE makes them exhaustive and readable.

**Rule files themselves are exempt.** Instruction files like the ones in this pack are meta-rules, not technical documentation. Do not rewrite them in STE.

---

## No obvious filler: never restate a constant (all projects, all output)

**Do not write sentences that tell the reader something they already know.** The tell: if deleting the line loses the reader nothing, it should never have been written.

**The canonical offender, do not emit it:** *"Built-in Render Pipeline / VRChat only, as always."* The product has always been Built-In RP / VRChat, the docs say so once already, and "as always" is an admission that it is not news. Stating it again in every release intro is pure noise.

**Kill on sight:**
- **Constants restated per item:** the render pipeline, the platform, the engine, that a shader is a shader. State an unchanging fact **once**, in the one place a reader looks for it (a Requirements section), never per entry, per release, or per feature.
- **Throat-clearing:** "as always", "as usual", "of course", "needless to say", "it is worth noting that", "importantly", "as mentioned above".
- **Sentences that only restate the heading** they sit under, or the value that is visibly next to them.
- **Reassurance nobody asked for:** "this is groundwork for future improvements", "no functionality was lost" (unless something plausibly *was*).

**The test: does the reader do anything differently because this sentence exists?** If not, cut it. Length is not the problem; **worthlessness** is. One dense useful sentence beats three padded ones.

**This applies to every output**, not just docs: chat replies, changelogs, commit messages, PR text, code comments, memory. It is the same failure the end-user-facing rule describes, but it is called out separately because it kept surviving that rule.

---

## Never ship a capability claim you have not read in the code (all projects)

**Before writing or editing any sentence that says what a tool does, open the code and confirm it.** Docs, website copy, changelogs, store pages, Discord posts, comparison tables. If you cannot point at the file and line implementing the claim, the claim does not ship.

**Why (evidence, 2026-08-15):** an audit of an editor toolbox found eight published claims with no implementing code: `Arial.ttf` detection, a TXL `DigestValidator` scanner, "starvation-level polling", a `_Matcap` write, a "66k+ vertex" threshold that was really 10,000, a graceful-degradation branch that was compiled out and unreachable, an optimizer advertised as running "automatically before upload" with no build hook of any kind, and a hub window that read its own manifest while claiming to report the installed SDK. Public criticism of AI-assisted tools names this exact failure: *"they say it does X, I look into the code on GitHub, and it has no function for X at all."*

- **Name the mechanism the code actually uses.** `EditorUtility.CollectDependencies` is not "SerializedObject streams".
- **Read thresholds and defaults out of the source**, never from memory.
- **When a feature is rewritten, re-read the copy describing the old one.** QEM decimation replaced hash welding and the site kept describing the welder for months.
- **Third-party comparisons carry the same burden and rot on someone else's release schedule.** Check the rival's own source in the library before claiming what it cannot do, re-check when their version moves, and never claim their differentiator as your own.

---

## UI copy: labels, tooltips and helpboxes (all projects)

Builds on the two rules above, but UI has its own failure mode: **bad labels cost screen width**, and the user ends up dragging the window wider to read anything.

**The container is the context. Never restate it.** A control inside a section headed "LIGHT VOLUMES V3" must not begin "Light Volumes...". **Sub-headers count too:** inside a sub-header literally titled "Vertex Fracture", the control is `Amount`, not `Vertex Fracture Amount`. A toggle whose section already names the feature is just `Enable`. _(Real case 2026-07-16: worst label 48 chars -> 16; labels over 26 chars 55 -> 11, from this one rule.)_

**Keep the feature's NAME; cut how it was built.** The test: **is this the name of the thing, or a description of our implementation?**
- **KEEP the domain's real vocabulary, even when technical:** Anisotropy, Transmission, Multi-Scatter, ColorChord, Chronotensity. It is what the user searches for and what every other tool calls it. **Inventing a friendlier word strands everyone who knows the term - that is worse than the jargon.**
- **CUT implementation detail:** "fragments" (users see *pixels*), samplers, Cull Front, backface extrusion, displacement stage, dielectric Fresnel, DMX buffers, "Bakery L1", grazing angles, world Y.

**Only mention costs the user feels.**
- **KEEP:** build/lock time, framerate. These change what the user does.
- **CUT ENTIRELY:** our engineering budget - sampler/texture-slot count, VRAM accounting, "adds no cost", "shares one sampler". **Delete the sentence; do NOT translate it into friendlier words.** A user tuning gloss does not know what a texture slot is, so "it's free!" still answers a question nobody asked. Reaching for a nicer phrasing is the reflex to resist.

**Detail belongs in the helpbox, not the label.** The label is the name. Channel notation (`(RGB) Cutout (A)`, `(B&W)`, `(A = Strength)`) and value hints go in the helpbox. **But do not just delete a hint that was load-bearing - MOVE it**, and check the helpbox carrying it actually shows under the right conditions (a hint moved into a conditional helpbox can vanish for the users who needed it).

**SAFETY: changing a display label must NEVER change the underlying identifier.** Property/field/setting names are referenced by saved data, animation clips and user scripts. Rename the label, keep the name, and **verify the identifier set is unchanged afterwards** rather than assuming.

---

## Banned jargon in user-facing strings (all projects)

**Extends the UI copy rule above with a kill-list.** These words are ours, not the user's: they describe how the thing was built, or they are theatre. In any string a user can read - a button, panel header, dialog, progress bar, status line, finding title, inspector label, menu item, changelog entry, website copy - **do not use**:

`EXECUTE` / `EXECUTION` / `INITIALIZE` · `ERADICATE` / `PURGE` / `CULL` / `STRIP` (say **Remove** or **Delete**) · `TOPOLOGY` (say **setup**, or name the thing: bones, meshes, components) · `PIPELINE` (usually deletable; otherwise **process**) · `ARCHITECTURE` (say **the toolbox**, **the tool**, or cut the sentence) · `PROTOCOL` · `SYSTEM` / `SUBSYSTEM` / `SYSTEMS ONLINE` / `DEEP SYSTEM` · `ANOMALY` (say **problem**) · `HEURISTIC` · `VECTOR` and `MATRIX` (unless literally the maths) · `NUKE` · `STARVATION` · `FORENSIC` · `OMNI-` · `BIOMETRIC` · `SURGICAL` / `STERILE` / `VIOLENTLY` · `ENGINE` / `ENGINEERED` outside a product name.

**The test: would the user use this word describing what they just did?** "I scanned my avatar" - yes. "I executed a deep system scan" - no. Name the action and its object: **Scan Avatar**, **Downscale Selected Textures**, **Apply Selected Fixes**, **Remove Selected**.

**Three exemptions, and only three:**
- **Product and feature NAMES.** Universal Render Pipeline, Particle System, Input System. A name is not a description, and renaming one breaks menu paths, docs and muscle memory. Keep the name, rewrite the sentence under it.
- **The domain's real vocabulary**, even when technical: QEM Decimation, Performance Rank, PhysBone, blendshape, mipmap, Vector3. Inventing a friendlier word strands everyone who knows the term.
- **Identifiers**: class and method names, USS class names, element ids, `EditorPrefs` keys, asset paths, serialized field names. Never touch these to fix wording.

**Two mechanics that make the sweep actually work:**

- **Audit every string literal, not the ones a convenient pattern finds.** Grepping `text = "` misses `text = cond ? "A" : "B"`, `text = "A" + n`, `$"..."`, and anything assigned later. Enumerate every quoted literal per file, then filter those. _(This exact gap shipped `EXECUTE TARGETED DOWNSCALE` through a sweep that had already renamed every other button in the same file.)_
- **Before renaming a label, grep for code that branches on its text** (`.Contains("`, `== "`, a `switch` on a string). A label read by code is an identifier wearing a label's clothes; rename it and fix the branch in the same edit. _(Renaming `CULL COMPONENT` to `REMOVE` silently dropped those buttons out of `fixLabel.Contains("CULL")`, so destructive actions lost their red styling - invisible until someone looked.)_

**Finish the loop: a renamed label makes every doc that quotes it wrong.** Grep the website, the READMEs and the shipped docs for the old string in the same pass. Changelog history is the one thing you never rewrite.

---
