# World lighting tools and shaders

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

**Evidence:** an in-house VRChat world toolkit, read on 2026-09-14 and checked against
`Source Code\VRCLightVolumes` (lv-3) and `Source Code\com.vrchat.worlds` 3.10.5. The project is defunct;
nothing was fixed. The general Light Volumes integration traps are already in `shader-and-editor-traps.md`
("Integrating a third-party lighting API"); these are the tooling-side ones.

---

## Converting lights and probes

**1. Bind to a third-party component by reference, never by guessing its name.**
- `VRCWorldLightVolumesPrep` looks for any `Component` whose name contains "LightVolume", preferring a
 namespace containing "red.sim". The real namespace is
 `VRCLightVolumes` (every component in `Source Code\VRCLightVolumes\Packages\red.sim.lightvolumes\Scripts\`),
 so the preference never matches and it takes whichever of eight `*LightVolume*` components the AppDomain
 lists first: `LightVolumeManager`, `LightVolumeTVGI`, `LightVolumeAudioLink` and so on.
- It then sets `size`, `boundsSize`, `center`, `color`, `intensity`, `range` and `spotAngle` by
 reflection with case-sensitive lookups. The real fields are `Color`,
 `Intensity`, `Range` and `Angle`, and there is no size or center field. Every set silently
 does nothing.
- Both target classes are now editor-only migration stubs ("retained only so the project migrator can read
 existing scenes... before removing this component", `LightVolume.cs:1-8`). Anything the tool adds is
 removed by the migrator.
- **Do it instead:** reference the package assembly behind an asmdef `versionDefines` gate, use the real
 types, and fail loudly when the type or field is missing.

**2. A batch light edit is a data change: dry run, Undo, and leave it off by default.**
`NormalizeLightForProfile` runs on every Point, Spot and Area light in the scene, even when no Light
Volume type was found. It forces intensity to exactly 1.0 or 1.5, removes shadows, cookies
and bounce, sets the culling mask to Everything, clamps range and spot angle, and changes the bake type. It records no Undo, only `SetDirty`. This is the global "Confirm before a large or
consequential overwrite" rule, broken.

**3. A marker component must be a real script file.** The "already processed" marker is a private
`MonoBehaviour` nested inside a static editor class. Unity binds a component to a script by its
file, so a nested class has nothing to bind to and comes back as a Missing Script after a reload, after
which every run duplicates the volumes. The marker is keyed by hierarchy path, so renaming a
light also duplicates it. Put the marker in its own runtime file, or store source GUIDs on the root.

**4. Do not apply an offset twice.** The volume is placed at `probe.transform.TransformPoint(probe.center)` and then also given `probe.center` as its own center, which would offset it twice if
the field existed. The rotation is copied from the probe, but the Unity manual describes a
reflection probe box as axis-aligned in world space, so a rotated probe and its volume would disagree
(manual, not checked in source).

## Forcing GI modes

**5. GI mode is a per-object decision.** `GIUtilities` "FORCE GI: Lightmaps" sets Contribute GI,
Receive GI = Lightmaps and Light Probe Usage = Off on every `MeshRenderer`, inactive ones included. Moving props, pickups and doors lose probe lighting.
- **It also breaks the procedural generator.** Its templates are inactive scene objects, which the bake
 skips, and `CoreGenerator` instantiates them at runtime (`procedural-generation.md` rule 13). A clone
 of a template this tool touched has no lightmap and probes off, so it renders with direct light only.
- The flag check tests `ContributeGI` twice; the log header promises a separate
 "Lightmap Static" that does not exist in 2022.

**6. Write tool logs outside `Assets/`.** The same tool writes a timestamped `.log` into
`Assets/<Toolbox>/Tool Logs` and calls `AssetDatabase.Refresh` every run,
so each run imports another asset into the project. Use `Logs/` or `Library/` at the project root.

## Runtime helpers

**7. A MonoBehaviour cannot feed a world shader at runtime.** `LightMatrixBinder` pushes
`_LightMatrix`, `_LightPos`, `_LightDir` and `_LightRange` into the shaft material every `LateUpdate`, and `ForceDepthTexture` turns on
`DepthTextureMode.Depth`. Both are plain MonoBehaviours, so
neither runs in the client (VRChat strips any component that is not on its allowed list). In game the hybrid
shaft keeps the identity matrix its material was created with.
- The depth helper also targets the scene camera, and the worlds SDK itself warns that the reference
 camera "is disabled at runtime" (`VRCSdkControlPanelWorldBuilder.cs` upload check). Do not design a
 world effect around a depth texture a script was meant to switch on.
- In the editor the binder writes the shared material asset every frame, and its directional-light
 projection is a fixed +/-50 m box centred on the light object's position, which means
 nothing for a directional light.

## Shaders

How a shader should shade each light route, and what it costs: `shader-lighting-and-optimization.md`.

**8. An unconditional third-party include makes every material pink without the package.** All six
Light Volumes shaders `#include "Packages/red.sim.lightvolumes/Shaders/LightVolumes.cginc"` outside any
guard (for example `Shaders/LV-Realistic.shader:98`), so turning `_USE_LV` off does not help a world
without the package. One avatar shader vendors its copy with renamed guards; do the same or gate the include on a define the tool sets.

**9. Pin the third-party version the shader was written against, and re-check on every update.**
- `LV-Realistic.shader` calls `LV_LightVolumeSH`, which no longer exists in the lv-3
 `LightVolumes.cginc`.
- It calls `LV_PointLightVolumeSH(worldPos, occlusion, L0, L1r, L1g, L1b)`, but the current
 signature is `(worldPos, worldNormal, pointLightShading, inout L0,...)`.
- `shader_feature_local _USE_LV` means the error only appears in a variant a material actually enables,
 so the shader looks fine until someone ticks the box.

**10. Every multi_compile must be read by the shader.** Both raymarched shaft shaders declare
`#pragma multi_compile _ CAMERA_DEPTH_TEXTURE` and never test the keyword, which doubles their variants for
nothing. They also declare `multi_compile_fwdbase`, while the pass reads only `_WorldSpaceLightPos0` and no shadow or lightmap macro.

**11. An additive pass drawn `ZTest Always` shows through walls.** The glass shader's scattering pass is
`ZTest Always`, `Blend One One`, and clips only against `_CameraDepthTexture` in the fragment. See "Render state a pass does not write"
in `shader-and-editor-traps.md`: without the depth texture it is visible through everything.

**12. Worth keeping:** the parallax loop samples with `tex2Dgrad` using derivatives taken before the loop, and the shaft raymarch uses `tex2Dlod` inside `[loop]`. Both avoid gradient instructions inside a dynamic loop.
