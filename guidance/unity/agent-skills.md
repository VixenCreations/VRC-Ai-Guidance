# Agent skills for Unity and VRChat

> Part of VRC-Ai-Guidance. Checked against each skill repository on 2026-12-26. Skills update often: read the version a skill states before you trust it.

Read this before you install, load or write an agent skill for a Unity or VRChat project.

## What a skill is

A skill is a folder with a `SKILL.md` file and, optionally, reference files and scripts:

- The `SKILL.md` frontmatter holds a name and a description. The agent sees every installed skill's name and description on every turn.
- The agent loads a skill's body only when a task matches its description.
- The same format works across many agents through the [skills CLI](https://skills.sh): `npx skills add <owner>/<repo>`.

## The skill sets worth knowing

| Skill set | Covers | Install |
|---|---|---|
| [VRChat UdonSharp and World SDK](https://github.com/niaka3dayo/agent-skills-vrc-udon) | `unity-vrc-udon-sharp`: the C# subset UdonSharp compiles, sync and ownership, network events, persistence. `unity-vrc-world-sdk-3`: world components, layers, Android limits, the Build Panel, upload. Ships rules and validation hooks; states SDK 3.10.7. Its Build Panel alert catalog matched our own extraction from the 3.10.6 source (`../vrchat/world-sdk-checks-and-optimization.md`). | `npx skills add niaka3dayo/agent-skills-vrc-udon` (Node.js 22.20 or newer), or its Claude Code plugin |
| [Unity's official skills](https://github.com/Unity-Technologies/skills) | 39 skills for general Unity work; many drive the open editor through the [Unity CLI](https://docs.unity.com/en-us/unity-cli) | `npx skills add Unity-Technologies/skills`; for Claude Code and Codex, Unity's [agent plugin](https://github.com/Unity-Technologies/unity-agent-plugin) |
| [MCP for Unity](https://github.com/CoplayDev/unity-mcp) | `unity-mcp-skill`: how to drive the editor through MCP for Unity (`mcp-for-unity.md`) | Synced by the package |

None of these three covers VRChat avatars (the descriptor, expressions, PhysBones, performance ranks). That is what `../vrchat/` covers.

## Unity's skills in a VRChat project

VRChat pins Unity 2022.3 and the Built-in Render Pipeline ("Don't use HDRP or URP", `../vrchat/avatar-and-world-creation.md`). VRChat has its own networking, store, voice and package source. Avatars allow no custom scripts, and world scripts must be UdonSharp. Unity's skills assume a standalone game, so check the fit before you load one:

| Fit | Skills |
|---|---|
| **Fits** (editor work and assets) | `unity-cli` (editor control, API lookup for the project's Unity version), `create-ui` (use TextMeshPro), `optimize-text-mesh-pro`, `optimize-audio`, `route-audio-to-mixer-groups`, `fix-3d-physics-collisions`, `generate-editor-search-query`, `analyze-profiler-captures`, `sprite-editor`, `manage-sprite-atlas` |
| **Check first** | `light-scene` (against `world-lighting-tools.md` and VRChat's Android limits), `unity-package-management` (VRChat's SDK packages come from the Creator Companion, not the Unity registry), `shader-graph-create-custom-node` (Built-in target only), any skill that writes runtime C# (it must become UdonSharp, or an editor script) |
| **Does not fit** | `migrate-birp-to-urp`, `urp-postprocessing`, `validate-urp-render-graph-renderer-feature` (VRChat uses the Built-in pipeline); `build-multiplayer-game`, `build-live-game` (VRChat sync is Udon's); `implement-in-app-purchases`, `levelplay-unity-integration` (VRChat's Creator Economy has its own rules: `../vrchat/rules-terms-and-brand.md`); `setup-vivox-voice-chat` (VRChat has its own voice); `new-unity-project` (start from the Creator Companion); `create-xr` (VRChat provides the player rig) |

## Lessons from using them

1. **Load a skill only when the task needs it.** Installed skills cost context on every turn before any skill is used. In our logs the skill listing was re-sent 112 times at about 6,400 tokens each, 719,000 tokens in all. Remove skills a project never uses, and do not load Unity skills for work that only reads and edits source files.
2. **A skill is a snapshot of one SDK version.** The VRChat skills, verified against SDK 3.10.4 at the time, missed three behaviours that the 3.10.5 SDK source shows. A halted UdonBehaviour never runs again; ClientSim cannot fail a sync; a build hook stops a build only by throwing `BuildFailedException`. All three are now in `shader-and-editor-traps.md`. Compare the SDK version a skill states with your project's, and read the SDK source when a behaviour matters.
3. **Read a skill before you install it.** Its hooks and scripts run on your machine with your rights. Pin a version you have read: `npx skills add https://github.com/<owner>/<repo>/tree/<tag>`.
4. **Check where it installed.** In our setup, a global `npx skills add` put new skills into the agent's own skills folder as plain copies, while the older skills there were links to one shared folder. Nothing warned. List the folder after every install.
5. **Let skills and guidance split the work.** The UdonSharp skill holds the code rules; `../vrchat/` holds the platform facts and limits. Do not copy one into the other: two copies drift apart.

## Write your own

- **The description decides when the skill loads, and it is in context on every turn.** Keep it to what the skill does and the words a user would say when they need it.
- **Keep `SKILL.md` short.** Put detail in reference files the skill names, so it loads only when needed.
- **Say what it does not cover,** and name the skill that does.
- **An example in this repository:** `../../skills/keep-warm/SKILL.md`, which keeps an agent's prompt cache alive through a break (`../engineering/ai-agent-cost.md`, "Cutting cache writes").
