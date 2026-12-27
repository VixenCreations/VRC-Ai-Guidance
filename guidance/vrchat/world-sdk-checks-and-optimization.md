# VRChat world SDK: every check, and what each optimization costs

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

Read this before you build, review, optimize or write a tool for a VRChat world: Build Panel alerts, upload stripping, build hooks, size and runtime limits, lighting, shadows, occlusion culling, reflection probes, LOD, post-processing, audio, textures and world UI.

Gathered 2026-12-26 from the world SDK source (`com.vrchat.worlds` and `com.vrchat.base` 3.10.6: `VRCSdkControlPanelWorldBuilder.cs`, `VRCSdkControlPanelBuilder.cs`, `WorldValidation.cs`, `VRCWorldPostBuildValidator.cs`), the `unity-vrc-world-sdk-3` agent skill's alert catalog (verified against 3.10.7), Silent's SCSS wiki world-building guides (https://gitlab.com/s-ilent/SCSS.wiki, last commit 2024-04-17, written in the Unity 2018 and 2019 era: re-check anything version-specific), and the docs digests `platform-osc-and-ranks.md` and `avatar-and-world-creation.md`. **Which source wins:** the SDK source for what is checked, VRChat's docs for limits, the wiki for why a choice costs what it does.

## Seven layers of checks

Only the first four can stop a build. **None of them counts draw calls, realtime lights, overdraw, mirrors or Udon cost:** a world can show "Everything looks good" and still run badly.

| Layer | Where | What it does |
|---|---|---|
| 1. Build Panel alerts | `VRCSdkControlPanelWorldBuilder.cs` (35 alert calls in 3.10.6) and `VRCSdkControlPanelBuilder.cs` | About 42 alerts: 15 red errors block the build; 22 yellow warnings and 5 white notices do not. Any alert with a fix callback shows an Auto Fix button, whatever its text says. |
| 2. Layers and collision matrix | Build Panel | Red until VRChat's layers and collision matrix are set up ("You must address Layers and Collision Matrix issues before you can build"). |
| 3. Build hooks | `VRCWorldPostBuildValidator.cs` | Fails the build unless the built scene holds exactly one `PipelineManager`; runs at `callbackOrder => int.MaxValue - 8`. A hook stops a build only by throwing `BuildFailedException` (`shader-and-editor-traps.md`). |
| 4. Publishing | Build Panel | An AI Usage selection and the copyright agreement are required before Build & Publish (`rules-terms-and-brand.md`). |
| 5. Component whitelist | `WorldValidation.cs` | 230 common plus 85 SDK3 component type names are allowed; every other component is removed (`RemoveIllegalComponents`) with no alert. A Timeline whose Control track spawns a prefab loses its whole `PlayableDirector` (`shader-and-editor-traps.md`). |
| 6. Mobile shader whitelist | `WorldValidation.ShaderWhiteList` | On Android and iOS builds, a shader outside the 13 `VRChat/Mobile/...` entries gets "World uses unsupported shader": a warning, not a block. |
| 7. Client limits | the VRChat client | 1024 active PhysBones plus colliders, and 1024 active contacts; past that, new ones do nothing (`avatar-and-world-creation.md`). Udon network and download limits. Android worlds: 100 MB compressed, hard cap; PC worlds over 200 MB may be pulled from Public (`platform-osc-and-ranks.md`). |

### Red errors: the build stops
- The SDK did not load or has no valid builder; no scene descriptor; SDK V3 disabled; several SDK pipelines present.
- More than one scene descriptor. Zero or several `PipelineManager` components: there must be exactly one, on the descriptor's object.
- SDK2 event handlers, or SDK2 and SDK3 components in one scene.
- `VRCObjectSync` on the same object as a manually synced `UdonBehaviour`, or as a `VRCObjectPool`.
- No valid spawn point in the descriptor's list.
- Layers or collision matrix not set up.
- Android: the default texture format is not ASTC ("to reduce VRAM usage"). iOS as a target where it is not supported.

### Yellow warnings: the build continues
- Udon public variables that point at Unity's built-in primitive meshes ("this won't work"): use a project copy of the mesh.
- A `PostProcessVolume` under the reference camera, which is disabled at runtime; TAA on the reference camera's Post-process Layer, which is not supported.
- Gravity not straight down, pointing up, or zero.
- Fog shader stripping set to Custom with a fog mode kept: use Automatic unless the world changes fog mode at runtime.
- Deprecated audio: Auto Spatialize Audio Sources, ONSP sources, and an `AudioSource` with no `VRC_SpatialAudioSource` (a 3D source needs one; a 2D source needs a disabled one).
- PhysBones with no parent; PhysBones plus colliders, or contacts, above the client's active cap.
- Substance materials: bake them to regular materials.
- A bundle over the size limit, compressed or uncompressed, for the current platform. It reads the last build's file, so it can be stale.
- A texture whose importer Max Size is above 8192 (Auto Fix sets 8192).
- A spawn more than 1000 units from the origin on any axis, or below the descriptor's respawn height.
- A Unity version other than the one VRChat recommends.
- Automatic lightmap generation on, which "may stall the Unity build": bake on purpose before upload.

### White notices
- "Everything looks good" means no alert. It says nothing about performance.
- Unity `Text` or `TextMesh` with no TextMeshPro in the scene: use TextMeshPro.
- uGUI graphics on Unity's built-in UI shader: Auto Fix moves them to VRChat's super-sampled UI shader, which reads better in VR.
- Billboard particles that roll with the camera: Auto Fix disables roll, which breaks immersion in VR.
- Textures with Box mipmap filtering, which blurs them at a distance: switch to Kaiser.

## What each optimization costs

The wiki counts cost in draw-call passes: a pass draws everything it touches again.

### Lights and shadows
- The skybox's ambient light and one directional light with no shadows add no pass. Every lit shader draws one directional light anyway.
- **Directional shadows** render 4 cascade splits in VRChat, each holding up to everything in the light's view, plus a depth pass of everything visible. Shadows ignore occlusion culling.
- **A point light** adds 1 pass to everything in its range; with shadows it renders a cubemap, so up to 6 more renders of what it touches. **A spot light** adds 1 pass, and 1 more with shadows. Area lights are bake-only.
- Only 8 realtime lights get full per-pixel passes, chosen by Importance. The rest become vertex lights: at most 4 per object, coarse, and usually not shown on lightmapped objects.
- **Bake every light that does not move.** A baked light adds no pass: its light goes into lightmaps and light probes. Lightmaps for a large world take about 50 to 60 MB of the download.
- **Light probes are extremely cheap:** tens of thousands cost almost nothing at runtime. Every dynamic object, every avatar included, is lit from them, so their placement decides how players look.
- Mixed lighting: Baked Indirect keeps a realtime main light over baked bounce light and costs a lot; Shadowmask bakes static shadows for a light that stays realtime.

### Occlusion culling
- It hides renderers only. Scripts, animators, particles and audio keep running behind a wall, so disable whole zones the player cannot reach yet.
- It ignores distance: a far object in view still draws.
- Only static opaque Mesh Renderers and Terrain can occlude. Make only big, solid, hole-free objects occluders: never trees, glass or fences.
- Make small static objects occludees, not occluders. Never make the sky, a large ground plane or anything always in view an occludee: the false positives cost more than they save.
- Dynamic objects can be hidden (Dynamic Occlusion on the renderer) but cannot hide anything, and only large occluders hide them. In a crowded instance, hiding other players is one of the biggest savings.
- Fake occluders: plain cubes inside walls, tagged EditorOnly, count in the bake and never ship. Make them a little smaller than the walls they sit in.
- Bake settings: Smallest Hole 0.05 to 0.5 m; Smallest Occluder 2 to 6 m, a little more than a player. Occlusion Areas limit the bake to the playable space; an Occlusion Portal lets a door turn culling on and off.
- It works on top of static batching.

### Reflection probes and batching
- A probe is a cubemap: a 512 probe is six 512 by 512 faces, about 2 MB of download and memory. Raise the size only where it shows.
- **Static batching never merges objects that use different probes.** Give a merged area one probe or a shared Anchor Override, or merge the meshes by hand.
- Set Environment Reflections to a baked custom probe of your own scene, not the skybox.
- Box Projection fits a probe to a room. Its bounds stretch to fit large renderers, so keep large meshes out of small high-priority probes.
- Bake a probe at a high resolution and lower the texture's Max Size to get an anti-aliased result.

### LOD
- LOD swaps renderers by screen size and never stops scripts or animation. Use it on small repeated props, and on a large object only if players can get far enough away.
- VRChat's default settings double the distance at which LODs change (wiki, 2024).

### Post-processing
- Post Processing Stack v2 is free and is the only stack that works. Colour grading adds no cost.
- Ambient occlusion in VRChat's forward renderer is applied over everything after shading, costs a lot in VR and differs between the eyes. Depth of field costs a lot and disorients in VR. Leave both off, or off by default.
- TAA on the reference camera is not supported (Build Panel warning).

### Audio
- An Audio Source priority above 128 outranks players' voices. Use 160 for background sounds and 180 for small ones (wiki).
- Every 3D source needs a `VRC_SpatialAudioSource`; every 2D source needs a disabled one (Build Panel).
- Import audio uncompressed and let Unity compress it once: Unity re-encodes every import, so an imported OGG is compressed twice.

### Textures and world UI
- Cap textures at 8192 and use ASTC on Android. Crunch shrinks the download, not VRAM (`platform-osc-and-ranks.md`).
- Kaiser mipmap filtering keeps distant textures sharp.
- For the Standard shader, pack metallic and smoothness into one texture, and occlusion with the detail mask.
- World UI is uGUI with TextMeshPro and the super-sampled UI shader. UI Toolkit has no world-space rendering in Unity 2022 (`guidance/unity/editor-ui-imgui-and-ui-toolkit.md`).

## World building, from VRChat's docs

Read 2026-12-26: every page under `creators.vrchat.com/worlds/`, `/platforms/`, `/sdk/` and `/common-components/` (199 pages). The Udon limits already in `avatar-and-world-creation.md` are not repeated here. Page names are under `https://creators.vrchat.com/`.

### Before you publish (`worlds/submitting-a-world-to-be-made-public`, `worlds/creating-your-first-world`)
- Uploading needs the New User trust rank; a Visitor can build and test locally only.
- One world per user every seven days to Community Labs. A Public world keeps its status through updates. VRChat never approves worlds through Discord messages or email.
- **Aim for at least 45 FPS for one VR user at the spawn.**
- Keep worlds under 200 MB or VRChat may take them off Public until they shrink.
- Shaders must support single-pass stereo. **Test lighting with Standard or a PBR shader, never with toon shaders only:** toon shaders do not show lighting properly.
- More than one mirror in a room costs badly; put the one mirror on a toggle. Do not overuse realtime lights; bake.
- A world counts as an Avatar World only if its title holds "avatar", "avatars", "avi" or "avis"; never use those words in a world that is not about avatars. Very Poor avatars on pedestals can get any world removed from Public or Labs.
- Export FBX from Blender; do not use `.blend` files directly.
- A Spawn Radius above zero stops players arriving through a portal from spawning inside each other.

### Android and iOS (`platforms/android/*`)
- VRChat states that most of its players are on Android. An Android upload also serves Quest. iOS loads the Android version when no iOS version exists (experimental; best with Standard Lite), but an iOS upload is recommended.
- **World shaders are not restricted on Android; avatar shaders are.** Prefer the VRChat Mobile shaders anyway: `VRChat/Mobile/Lightmapped` (diffuse with lightmaps, no realtime lighting) and Supersampled UI are world-only.
- Enable GPU Instancing on mobile materials.
- Keep textures at 1k or less, atlas them, and use vertex and flat colours. Crunch shrinks the download, not memory: the content must fit the limits without it. Read the real sizes in the Editor log ("statistics") after a build.
- Avoid transparency completely: alpha fill rate is the biggest cost on mobile GPUs.
- Bake occlusion culling. Do not merge meshes so far that a building can no longer be culled from the ground it stands on.
- Disabled or restricted on Android worlds: post-processing (disabled), audio sources (restricted), cloth (disabled).
- Share collision between the PC and Android projects: box colliders or a low-poly collider under one parent object, copied between projects.
- Touch screens: cut text, localize it, avoid interactions that need VR controllers, and detect mobile players to adapt.

### Layers, mirrors and items (`worlds/layers`, `worlds/components/vrc_mirrorreflection`, `worlds/items`)
- Objects on VRChat's reserved layers are moved to Default on upload.
- Put colliders that must not take stickers on layer 8, Interactive; stickers can also be turned off for the whole world on the website.
- Limit every physics query's layer mask, and pass every hit through `Utilities.IsValid`: protected objects and items come back as invalid.
- Interaction through user layers is blocked by default; the Interact Passthrough mask opens it.
- **Mirrors** never render the Water layer, render at the headset's resolution up to 2048 by 2048 per eye, and cost the most of any component. Reflect as few layers as possible, or offer high and low quality mirrors.
- Add the Item layer (formerly reserved3) to a mirror's Reflect Layers, or players' items do not show in it.
- **Udon cannot reference items.** An item reads as null, and an UdonBehaviour that processes one throws and disables itself.

### Components (`worlds/components/*`)
- A pickup is not synced unless it has VRC Object Sync. Proximity is in meters.
- Use Immobilize For Vehicle on stations that move. On avatars, entry and exit points must be within 2 m, and at most 6 stations work.
- UI: VRC Ui Shape on the Canvas itself, Canvas scale about 0.01, the Canvas not on the UI layer, a correctly sized box collider, and an EventSystem. A U# method called by `SendCustomEvent` must be public. Focus View on touch screens works from 0.6 to 2 m out to 3 to 6 m, by canvas size.
- Spatial audio: world sources get a 10 dB boost by default (range 0 to 24 dB) and Far defaults to 40 m. Its values are read once at start; animating them does nothing. Avoid 2D audio. Normalize source files to -6 to -12 dB, with no sharp peaks.
- A placement zone only blocks new placement; it does not remove stickers already there.

### Udon loading, networking and graphics (`worlds/udon/*`)
- Image loading: at most 2048 by 2048 pixels, no URL redirects, 1000 queued downloads, 32 MB input and output buffers. Dispose an image you replace, or memory grows. VRChat forces anisotropic filtering to between 9 and 16.
- String loading: at most 100 MB per string and 1000 queued downloads.
- Sync: Continuous only for small frequent updates; Manual for data that must stay exact; events only for one-off actions late joiners need not see. Do not network rigidbodies unless you must, keep synced floats to the precision you need, and avoid frequent ownership changes.
- A method called by a custom network event must be public and must not start with an underscore.
- `VRCGraphics.Blit` needs `ZTest Always` in the shader on Quest. A global shader property set from Udon must start with `_Udon`, or be `_AudioTexture`.
- `VRCCameraSettings`: occlusion culling is on by default (it needs baked data); `DepthTextureMode` forces a camera depth texture without a shadowed realtime light; `LayerCullDistances` takes 32 entries; `PhotoCamera` is null in ClientSim.
- Debug views: only the world creator sees view 6 (Net Objects), the Audio Sources page and world overlays, unless world debugging permissions are granted. The log viewer shows UdonBehaviour crashes.

## Locked and stripped shaders in worlds

Baked light needs three things, and Unity Standard, VRChat's Standard Lite and Silent's shaders have all three:
- **A Meta pass** (`"LightMode" = "Meta"`): Unity's lightmappers read a material's albedo and emission from it and from nothing else (Unity manual, "Lightmapping and shaders").
- **Lightmap variants in the ForwardBase pass:** `LIGHTMAP_ON`, `DIRLIGHTMAP_COMBINED`, `SHADOWS_SHADOWMASK`, `LIGHTMAP_SHADOW_MIXING` and `DYNAMICLIGHTMAP_ON`, normally from `#pragma multi_compile_fwdbase`.
- **For emission, Global Illumination set to Baked on the material:** `globalIlluminationFlags` (`m_LightmapFlags` in the `.mat`) 2 is Baked; 0 (None) and 1 (Realtime) bake no glow, whatever the shader does.

When baked light or emissive bounce light goes missing with a locked or stripped shader, check these, in this order:

1. **Avatar shaders on world geometry never bake.** Poiyomi's avatar shaders (`Poiyomi Toon.shader`, 10.0) have no Meta pass and no Fallback. They also carry `#pragma skip_variants... LIGHTMAP_ON DYNAMICLIGHTMAP_ON LIGHTMAP_SHADOW_MIXING SHADOWS_SHADOWMASK DIRLIGHTMAP_COMBINED` behind `#if !defined(POI_WORLD)` in all five passes. On static world geometry they never sample a lightmap and bake no emission, locked or not. Use the World variants (`Poiyomi Toon World`, `Poiyomi Pro World`): they define `POI_WORLD`, keep every lightmap variant and have a Meta pass.
2. **Locking adds shadow stripping to avatar shaders.** In Poiyomi's pass templates, `#define POI_KEEP_SHADOWS_SCREEN` sits inside `//ifex 0==0`, so the lock always removes it. A locked non-World shader with its shadow features off then gets `skip_variants SHADOWS_SCREEN` in the base pass, and `SHADOWS_DEPTH SHADOWS_SCREEN SHADOWS_CUBE SHADOWS_SOFT` in the add pass, so it receives no realtime shadows. World shaders keep them.
3. **The locker can delete whole passes.** Thry's ShaderOptimizer hard-removes the ForwardAdd and ShadowCaster passes when the material's `_LightModes` mask asks for it, so that lights "get turned into vertex lights". In a world, no ForwardAdd means realtime and mixed point and spot lights stop lighting the object; no ShadowCaster means it casts no realtime shadow. Poiyomi World drops its ShadowCaster when the render queue is above 3000 (`//ifex RenderQueue>3000`).
4. **Locking freezes every bake value.** Each property the Meta pass reads becomes a constant at lock time. In our World Surface, `o.Emission * (1.0 + _Emis_Exp) * _GI_Emission` became `* (1.0 + 0.0) * 0.0` on a material whose Emitted Light was 0, so it baked no glow. A material locked with Emitted Light 2 bakes at four times its on-screen brightness. Change a bake value, lock again, then bake.
5. **The GI flag lives on the material, not the shader.** A shader shows Unity's Global Illumination popup only if it declares a `LightmapFlags` property: Thry-family editors, Poiyomi World and our world shaders do; Poiyomi's avatar shaders do not. Thry's locker never touches the flag, and the `LightmapFlags` property's own value is unused.
6. **Unity flags a material's emission black from `_EmissionColor` alone.** `MaterialEditor.FixupEmissiveFlag` (and the copy in every Thry-family editor) adds `EmissiveIsBlack` when Baked is set and `_EmissionColor` is black. A material that glows only from a later emission slot (Poiyomi's `_EmissionColor1` and up, our `_EmissionColor2` and up) is then treated as black and its glow does not bake. Confirmed by a bake on 2026-12-26: with only layer 2 glowing, the light probes read its colour at flags 2 and read 0 at flags 6 (Baked plus EmissiveIsBlack). Our editor re-added the flag at every repaint while another code path removed it, so the value flipped 6, 2, 6. The fix (our editor 2.13.3) never adds the flag at all: decals, matcaps, eyes and a dozen other effects also write emission into the Meta pass, so no test of one colour, or of the layers alone, is safe.
7. **Strips that are intended:** with Shading off, Poiyomi World's lightmap code is removed (the material is unlit); with Light Volumes and LTCGI off, those paths go. Our World Surface's `OUTLINE_INNER` pass compiles `nolightmap noshadow`, so an outline shell gets no baked light and no shadows.
8. **Bakery's mode is frozen too.** Poiyomi World makes Bakery Mode (None, SH, RNM, MonoSH) a `shader_feature_local`, so a locked material keeps the mode it had at lock time; Bakery binds `_RNM0` to `_RNM2` per renderer through a MaterialPropertyBlock. Match the material's Bakery Mode to the bake's directional mode, then lock.

9. **A shader tag can name a property the lock baked out.** Our locked shaders kept `"LTCGI"="_UseLTCGI"` after the lock baked `_UseLTCGI` into a constant, so LTCGI's editor asked for the missing property and logged errors for every material with LTCGI off. It is editor-only, but it reaches every project that has LTCGI installed. When a lock bakes a property out, rewrite every tag that names it: drop the tag for 0, and set it to `ALWAYS` for 1, the value LTCGI's check accepts. Found 2026-12-27; the fix in our locker is open.

## What no check catches
- ClientSim cannot fail a sync or simulate latency: test networking with two real clients (`shader-and-editor-traps.md`).
- A halted UdonBehaviour never runs again: guard every input of a script that other scripts call.
- Draw calls, realtime light count, overdraw from transparency, mirror cost and Udon `Update` cost. Measure them in the client and with Unity's Frame Debugger and Profiler.
