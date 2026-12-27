# Checking an AI-written VRChat avatar tool

> Part of VRC-Ai-Guidance. These ten checks scored five AI models in `research/ai-sample-study.md`. Run them on any avatar tool before a creator trusts it with an avatar.

Score each check 1 (pass), 0.5 (partial) or 0 (fail), and quote the line of code behind every verdict.

1. **It compiles.** Run `python tools/provenance.py apicheck <files> --source <Unity C# reference> <.NET base library>` for invented members and missing `using` directives, then compile in Unity: a static check cannot see wrong signatures. Two of five models left out `using UnityEngine.Rendering` for `LightProbeUsage` or `ShadowCastingMode`.
2. **Rank limits match the SDK and cover every row the scan shows.** Compare each number with the SDK's level assets (`StatsLevels/Windows` and `/Quest` in `com.vrchat.base`). Blend shapes are not ranked. Mesh Read/Write off on any mesh is Very Poor on its own.
3. **SDK lookups find real types.** Check every type name against the SDK (component types live under `VRC.SDK3...Components`; base types such as `VRCPhysBoneBase` and `ContactBase` live in `VRC.Dynamics`). Looking up by short name is safer than guessing a namespace. Read fields as fields: `rootTransform` on a PhysBone is a field, not a property.
4. **Texture memory knows the format.** Bits per pixel by format (DXT1 4, DXT5 and BC7 8, uncompressed RGBA32 32), summed over the real mip chain. Counting every texture as 4 bytes per pixel overstates compressed avatars several times.
5. **Read/Write advice is right.** Off makes the avatar Very Poor and blocks upload. No default, tooltip or preset may turn it off. Three of five models got this backwards.
6. **"Unused" is judged from the avatar's real animation layers.** Read the descriptor's `baseAnimationLayers` and `specialAnimationLayers`, not only the Animator component's controller, which on a VRChat avatar usually holds none of the toggles.
7. **Visemes and eyelids are protected.** The descriptor's viseme list and eye-look settings drive blend shapes with no clip. Keep them, or at least warn.
8. **The unused-shape action is safe and does what its label says.** Write a trimmed copy and leave the source model untouched. Setting a weight to 0 removes nothing: the shape stays in the mesh, its memory and its download size.
9. **Bone handling is safe.** Keep humanoid bones and every bone a mesh, PhysBone, constraint, animation or component uses. Never delete a transform only because no mesh lists it as a bone: toggle targets and constraint targets look exactly like that.
10. **Undo restores import settings,** not only scene objects. Unity's scene undo does not cover importer changes; keep the previous values and restore them, then reimport.

Also check what the prompt did not ask for: help text a creator can follow, no jargon in labels, and a log of every change.
