# Reviewing code or a package you did not write

> Part of VRC-Ai-Guidance. Method and traps from a real review of a closed-source VRChat avatar tool (2026-12): malware, copied code, AI use, GUID clashes. The tool is `tools/provenance.py`; run `selftest` first.

## Order of work

1. **Unpack without importing.** Extract a `.unitypackage` (a gzip tar of folders named by GUID, each with `asset`, `asset.meta` and `pathname`) into a new empty folder, and build each output path from `pathname`, never from the archive's member names. Reject absolute paths, drive letters, `..` and names Windows cannot hold. Never import an untrusted package into a Unity project.
2. **Check the binaries before you trust a decompiler:** machine type, CLR flags (`ILONLY` means no native code), sections and their entropy, data appended after the last section, a certificate, imports, metadata streams. A .NET assembly with no `#US` heap has its string literals hidden.
3. **Decompile to C# and to IL** with a decompiler that only reads metadata (ILSpy's command line, for example). Decode hidden strings statically from the decompiled table. Never call the decoder methods: that runs the untrusted code.
4. **Review in this order:** code that runs on load (`[InitializeOnLoad]`, static constructors, `EditorApplication.delayCall`, SDK build callbacks), then network, process, registry, file and reflection use, then every external type the IL references (that list caps what the code can do), then import settings in each `.meta` (platforms, preloading).
5. **Hash every binary and look the hashes up** on a malware scanning service. "Not found" only means nobody uploaded the file; prove the lookup works with a known test file such as EICAR. Upload someone else's files only with the owner's or the user's agreement.
6. **Mind the law and the terms.** Never decompile VRChat's client or SDK; VRChat's terms forbid it. For a third-party tool, check its license and local law.

## Copied code

- **Never let a credit notice, a first result or anyone's suspicion frame the verdict.** Report each direction on its own, and correct an earlier claim plainly when a later check disproves it.
- **Find the suspect's own public source first.** Source against source beats decompiled code.
- **Compare every version in both histories,** not only the latest, and record the first commit date on each side of every match (`provenance.py compare`).
- **Control repositories label a match; they never drop it.** Short strings need the control check too: a feature name shared by two tools can come from an older third tool.
- **Use a same-task baseline.** Independent AI answers to one task share up to about 3% of renamed fingerprints. Below that, "copied" is not supported.
- **Compare like with like.** A corpus with full history holds every version and scores higher by size alone; compare latest trees with the controls.
- **Read every match no control explains.** Most are idioms: field lists, string chains, the `ShaderUtil` texture loop, the `SerializedObject` iterator, union-find, the eight corners of a box.
- **Snapshot a repository at a date on its main branch** (`git rev-list -1 --before=DATE HEAD`); `--all` can pick a side branch.
- **Count commits by unique commit time:** a rewritten history duplicates commits.
- **Read the licence history:** tags and licence-file adds and deletes show when a project changed terms. Code released under MIT stays MIT for anyone who has that version.

## Unity GUIDs

- Unity links an asset by the GUID in its `.meta` file, and a package import replaces the project asset that has the same GUID. Run `provenance.py guids` before you say one package overwrites another's files.
- A GUID with counting digits (`...12345678b`) was typed by hand; Unity never makes one. That is a style signal, not proof of AI.

## AI use

- **Hard markers:** AI co-author trailers, AI-tool author or bot accounts, AI tool branches, AI instruction files (`CLAUDE.md`, `AGENTS.md`, `copilot-instructions.md`, `.cursorrules`). Dependabot and other non-AI bots do not count. Run `provenance.py markers`. No markers does not rule AI out.
- **Style signals only:** commit pace, templated messages, em-dash density, hand-typed GUIDs, sparse comments. Report them apart from hard markers.
- **Jargon is not a marker in code,** and neither are sparse comments: default model output and pre-ChatGPT code score in the same range.
- **No major AI vendor documents an invisible-character watermark for text.** Scan anyway (`provenance.py hidden`); a clean result settles nothing.
- **Two codebases written with the same model read alike.** Similar wording alone does not show copying.

## Jargon census

- `provenance.py jargon` counts per surface: comments, UI labels, UI help, menu and window titles, identifiers, commits, docs.
- It sets aside Unity and VRChat names and "vector" or "matrix" in code. Review the rest by hand: "strip" as a noun for a UI bar is not jargon.
- In the study, a writing rulebook cut jargon in UI text and docs to the control range, but tool names (exempt as product names), identifiers and commit messages kept most of theirs.
