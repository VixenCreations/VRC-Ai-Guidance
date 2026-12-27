# Building a VRChat world and a game inside it from code: lessons

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

Lessons learned building a VRChat world scene from editor code (MCP for Unity `execute_code`) and testing it in ClientSim. Each one cost a real failure. The world: a showcase scene with a neon hall, two quiet rooms, a video player, AudioLink and an idle game, on SDK 3.10.x and Unity 2022.3.22f1. Everything here applies to any world.

## UdonSharp data and the backing UdonBehaviour

1. **A public field initializer is read once, when the component is created.** After that, the value saved in the scene wins, so editing the initializer in code never reaches an existing component. The idle game ran its first version's tables (4 upgrades) after the script had 6. **Code-owned data tables (names, costs, quips, lines) are `private`.** U# bakes a private initializer into the program at every compile. Only scene references and values a creator tunes stay public.
2. **Check that every public variable reached the backing UdonBehaviour, in Play mode, before you upload.** A ProTV adapter here was found with none of its variables, and the uploaded world had it wired to nothing; the cause was not confirmed. It was not UdonSharp skipping missing variables: `CopyProxyToUdon`, which UdonSharp also runs on every behaviour at scene build (`UdonSharpEditorManager.OnSceneBuild`, `[PostProcessScene]`, `ProxySerializationPolicy.All`), adds a variable the table lacks (`UdonVariableStorageInterface.SetVarInternal` falls back to `TryAddVariable`, SDK 3.10.6, checked 2026-12-27). It does remove a variable whose proxy value is a null `GameObject`, `Transform` or `UdonBehaviour` reference, so a reference still null when the copy runs is dropped. Compare `program.SymbolTable.GetExportedSymbols` with `udonBehaviour.publicVariables.VariableSymbols`, and read `GetProgramVariable` on the running behaviour (lesson 4). An earlier version of this lesson added missing variables by reflection; the source shows UdonSharp's own copy already does that.
3. **Remove table entries the program no longer exports.** `UdonBehaviour` applies every table entry whose symbol has a heap address (`symbolTable.HasAddressForSymbol`), and private fields have addresses too. A stale public entry left behind after a field went private overwrites the private initializer at startup.
4. **Verify in Play mode, not edit mode.** Read `GetProgramVariable` on the running behaviour. The edit-mode table looked right once while Play mode loaded without the entry.
5. **An upload predates every change made after it.** Before debugging an uploaded world, compare the `.vrcw` time in `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Worlds\` with the program assets and the change.

## Performance readings

6. **Take the reading from the player's own view:** `UnityEditor.UnityStats` (batches, setPassCalls, triangles, shadowCasters) plus a frustum count of renderers per hierarchy root (`GeometryUtility.TestPlanesAABB` on `Camera.main`). The root with the most renderers in view is the suspect. Case: from the bar, 1,285 of 1,422 renderers in view were the library 40 m away; 12,601 draw calls, 3.7 fps.
7. **In Play mode, static batching makes every batched renderer report the whole combined mesh.** Summing `sharedMesh` triangles per renderer gave 49.5 million for about 156,000 real. Count each `Combined Mesh` once.
8. **Unlocked in-house materials are an editor-only cost.** They compile with `#pragma skip_optimizations d3d11`, run the hull and domain stages and draw every optional pass. The locker strips all of that for upload, so Play mode frame rates in a scene full of unlocked materials do not predict the uploaded world. Lock, or judge by renderer and pass counts.
9. **Prop packs that make one renderer per item explode renderer counts.** CQ_Books `BookSet` prefabs are 6 to 12 renderers each (1,190 for four bookcases). Prefer single-mesh sets (`CQ_Books_5th_Set_A..E`, one renderer, 240 to 480 triangles). Give dense clusters a `LODGroup` that culls them at a small screen height.
10. **Rooms behind walls still draw unless occlusion culling is baked.** Doorways that line up across a hall leave a sight line straight through both rooms, so place doors offset as well.
11. **Tessellation is off by default in a VR world.** It is expensive in VR. Offer it as an opt-in graphics control (per player, local, not synced), and make sure the materials it drives keep it through the lock.

## Placing props and pickups by script

12. **Keep the source prefab's root rotation, and prove the orientation from the mesh.** The CQ_Books_5th sets carry a root rotation of (270, 180, 0) that stands the books up; setting an absolute yaw dropped it and stood every book on its spine with the page edges out (2026-12-27). To check, sum triangle area by world facing and see which texture region faces the viewer (the page-edge strip against the cover and spine tiles). A 180 degree turn cannot fix a lost root rotation.
12a. **Keep the source prefab's root rotation.** Overwriting it laid 26 bar props on their sides. Use `rotation = Euler(0, yaw, 0) * prefabRoot.rotation`, then seat by renderer bounds.
13. **A physics pickup needs a `Collider`, a `Rigidbody`, `VRCPickup` and `VRCObjectSync`, plus a solid surface under it.** A pickup on a table or ledge with no collider falls to the floor when physics starts. After placing, raycast down from each pickup's collider bottom with the pickup's own collider disabled. Some prefabs ship their own pickup and Rigidbody on an inner child; strip those, or the object ends up with two.
14. **Books and small props go on a real surface.** Build the shelf boards, then fill each shelf with a cursor along its length, seated on the board top.
15. **`GameObject.Find(name)` returns the first object with that name anywhere, including a child folder** (a room's own `Neon` folder), **and never returns an inactive object.** Find by path from a known root.

## Flicker and uneven shading

16. **Depth fighting depends on distance.** With near clip 0.01, far 200 and a 24-bit depth buffer, surfaces closer together than about 1 cm fight at 40 m (about 0.6 mm at 10 m). Never make a glow strip flush with the board it sits on, never lay a rug plane 1 cm over a floor seen from across the world, and keep facing panels clear of walls.
17. **To tell depth fighting from lighting flicker,** render several frames from the player camera, without moving it, a few seconds apart and diff them. If the shading holds still while the camera is held still, the flicker comes from the camera moving: depth fighting or specular aliasing.
18. **Changing a Baked light changes nothing until the next bake.** Raising room lights after the last bake left the rooms near black next to probe-lit props.
19. **Turn Light Volumes on for every material.** Props lit by Light Volumes next to walls lit only by a lightmap look uneven.
20. **Use real meshes, not fur on a flat plane.** A tessellated World Fur shell on a 200-triangle plane is costly and does not read as a rug. Use a rug model with its own material.

## Testing by hand in ClientSim

21. **The Game view only takes real input:** background clicks are refused, so full-screen control is needed.
22. **ClientSim counts a press only if it sees the button down in its own frame.** A plain click (down and up together) does nothing. Send `left_mouse_down`, then `left_mouse_up` as a separate call. That works for the Accept button and for world UI under the reticle.
23. **Mouse look reads raw deltas measured from the previous move target, not from the re-centred cursor.** About 0.13 degrees per pixel at default sensitivity. Track the last target yourself, and `mouse_move` to that same point before a press so the view does not turn.
24. **Desktop interaction uses the screen-centre reticle.** Aim with the mouse, then click.
24a. **Keep every move target inside the Game view.** A press at a point outside it (x 607 when the view starts at 610) registers its button-down in ClientSim, but the release lands in another editor panel, so a UI button, which fires on release, never fires. When a turn needs a large delta, split it into several moves that stay inside the view.
25. **Read the player's pose while driving:** `Networking.LocalPlayer.GetPosition` and the head `TrackingData`.

## Editor sessions over MCP

26. **`execute_code` returns null when a call saves the scene, runs `CompileSync` or reimports, but the work still happens.** Wait until the window title is idle, then read the result back.
27. **Never use `execute_code` `replay`.** Index 0 is the oldest entry, so it re-ran unrelated code.
28. **Material edits made in Play mode may not survive.** The user's tuning of two styles was lost. Diff the `.mat` on disk against the in-memory material (`EditorUtility.IsDirty`, then compare values) before assuming an edit was kept.
29. **A stuck Unity is usually AssetImportWorkers.** Find them by `-batchMode` / `AssetImportWorker` in the command line and stop them by PID. When the main editor itself is busy (one core flat out, log silent), there is no worker to stop: wait, or ask before ending the editor, since it holds unsaved scene changes.

29a. **Size the work to the machine.** The user's workstation is from 2020. After a long ClientSim session the editor held 18 GB with 3.1 GB of RAM free, and a batch on top froze it for 9 minutes. Keep each editor call small, skip project-wide scans, keep Play mode sessions short, and cut renderer counts before a heavy test.
29b. **Never call MCP `manage_scene save` right after a reload.** While the bridge is reconnecting it answers "session not available", and the server's recovery sequence (`get_editor_state`, `get_project_info`, then `refresh_unity` with `compile: request`) starts another compile and domain reload. Three save retries kept the editor reloading for 15 minutes (2026-12-27). Save with `execute_code` (`EditorSceneManager.SaveScene`), wait for an idle title, and read `Assets/UnityMCP/Log/mcp.log` to see what was actually sent.
29c. **Idle import workers hold memory.** Every script change or reimport spawns four to six `AssetImportWorker` processes that then sit idle at about 1.9 GB each. On a 32 GB machine with a 15 to 22 GB editor that leaves under 1 GB free. Check their CPU over a few seconds and stop the idle ones by PID (Unity respawns them when needed); a lower import worker count in the project's Asset Pipeline settings is the lasting fix, and that is the user's setting to change. On 2026-12-27 one compile left 13 idle workers at about 2 GB each and 0.2 GB free; stopping the idle ones freed 13 GB.
30. **A light bake can stall on system memory.** The Unity GPU bake stopped at 5% with VRChat open and the editor at 7 GB. Cancel it, close VRChat or lower the lightmap size (10 texels and 1024 maps finished in 55 s), then bake again.
 **Before any large bake, measure first (user rule, 2026-12-27):** free system RAM (`Win32_OperatingSystem.FreePhysicalMemory`), the editor's working set, and what else is running (VRChat, a second editor, import workers). Without clear headroom (the 55 s bake needed several GB free), close VRChat or lower lightmap size and resolution before starting, rather than start a bake that may stall halfway. Report the numbers before baking.

30b. **Glim needs Open Image Denoise 2.x through `OpenImageDenoise_DIR`.** Without the variable it loads a plain `OpenImageDenoise.dll`, gets the v1.4.2 copy the Unity 2022 editor already has loaded, and logs "GetProcAddress failed... Denoise Failed", then ships a noisy lightmap. Fix (Glim README, "Denoiser Setup"; loader in `Source Code\glim\src\oidn.rs:121`): extract the RenderKit/oidn Windows release (2.5.1 here, set 2026-12-27), set the user variable to that folder, restart Unity and Unity Hub, and check the log for "Open Image Denoise 2.0 loaded". On an RX 5700 XT it denoises on the CPU (the HIP path needs RX 6000 or newer). Drive a Glim bake from code the way its Bake button does: build `Bindings.GlimConfig` from the `GlimLightmapper` fields and call `Glim.Bake.Start`; turn `hardwareRayTracing` off on a card without ray tracing.

## Audio and video

31. **ProTV speakers with Gain 0 and a short Far range are inaudible beyond a few metres.** For room audio use Gain about 10 dB and Far about 45 m, with a volumetric radius for the 3D speakers.
32. **AudioLink needs its controller linked and a real source.** Route the lighting controller and AudioLink through a ProTV adapter, which follows ProTV's active speaker, instead of a fixed speaker.
## Complex video players (ProTV and others)

32a. **A big video player prefab is not finished when it is placed.** ProTV's `Simple (ProTV).prefab` wires only 10 of its 29 controls that carry events, and none of the Udon-bound ones but ReSync. Its own editor code finishes the setup: it wires each control's `OnClick` or `OnValueChanged` to the right UdonBehaviour's `SendCustomEvent`, assigns plugin references such as `MediaControls.tv`, and removes listeners whose target is gone. It runs when Play mode starts (`RuntimeInitializeOnLoadMethod`, AfterSceneLoad) and when an SDK build is requested (`IVRCSDKBuildRequestedCallback`, order -100, "changes will persist"). If it throws, it opens a dialog offering "Continue Uploading", and a build that continues ships the controls unwired. Placing the prefab by script runs none of this.
32b. **After placing a video player by script, run its own setup and then prove the wiring.** Enter Play mode once (or open its build-checks window), save, then check from code: every `Selectable` under the TV has at least one persistent listener with a non-null target, each listener calls `SendCustomEvent` on the controls' UdonBehaviour, and `MediaControls.tv` points at the TV. Then run a video player audit and apply its fixes.
32c. **The full event map for ProTV 3 MediaControls V2**, read from the hand-fixed TV; each one is a `SendCustomEvent("<name>")` on the MediaControls UdonBehaviour. A fresh copy placed with ProTV's own tool (user, 2026-12-27) has every one of these empty, so even ProTV's placement tool relies on its build checks to wire them:

| Control | Event |
|---|---|
| Seek slider | `ChangeSeek` |
| Current time | `ToggleCurrentRemainingTime` (ProTV 3 name; the old `_ToggleCurrentRemainingTime` is removed by its checks) |
| ReSync | `ReSync` (the only one the prefab ships wired) |
| Skip | `Skip` |
| Volume slider | `ChangeVolume` |
| Play / Pause / Stop | `Play` / `Pause` / `Stop` |
| Reload | `RefreshMedia` |
| Locked | `ToggleLock` |
| Video player dropdown | `UpdateTMPLabel` on its own TVDropdownFix UdonBehaviour, then `ChangeVideoPlayer` on MediaControls |
| Audio mode | `ToggleAudioMode` |
| Loop | `ToggleLoop` |
| Colour correction | `ToggleColorCorrection` |
| Seek offset slider | `ChangeSeekOffset` |
| Playback speed slider | `ChangePlaybackSpeed` |
| 3D mode dropdown | `Change3DMode` |
| 3D width | `Toggle3DWidth` |
| Send (URL) | `ChangeMedia` |

The prefab does ship the purely local wiring: the Main/Extra Options toggles (`SetActive`), ToggleInfo, and the Reset Seek Offset and Reset Playback Speed buttons. The URL fields (`VRCUrlInputField`) carry no event; MediaControls reads them when Send fires. The fixed TV also has BoxColliders on the controls canvas and its dropdown templates; the fresh one has none, and its `VRCUiShape`s add their own at runtime.
32d. **A video player audit is the checklist for video settings.** On this world it capped the AVPro "Best" player from 4320 to 1080 maximum resolution with low latency off (right for video on demand; keep low latency for live streams), set the custom render texture to 1920×1080 ARGB32, and checks for HDR, Realtime Seek (garbage every frame), missing VPManagers, AudioLink not listening to any TV speaker, an AudioLink adapter not linked to its TV, and more than one TV writing the global video texture.
32e. **Do not strip parts out of a video player prefab by script.** Here ProTV's AudioAdapter was removed and AudioLink was routed through a ProTV adapter of the project's own instead; that works, but only together with AudioLink's own `audioSource` pointing at a TV speaker, and every later check has to know about it. Change a third-party player through its own inspector or tools, then re-run its checks and your audit.
32f. **A tiny UdonBehaviour variable table on a package prefab is normal.** ProTV's TVManager holds 2 of 99 variables in edit mode; UdonSharp fills the rest from the C# proxy at scene build (`UdonSharpEditorManager.OnSceneBuild`, `[PostProcessScene]`). When controls fail, check the UI events and references, not the table size.
32h. **Compare against a fresh copy of the same prefab, and dry-run the player's own checks.** The user dropped a fresh `Simple (ProTV)` beside ours: it had 10 of 29 controls wired, its `MediaControls.tv` already set, no colliders (its 5 `VRCUiShape`s add theirs at runtime) and AVPro "Best" at 4320 with low latency on. So the TV reference and the colliders were never the fault; the missing event wiring was. `new ProTVBuildChecks.RunChecks(isDry: true, false)` changes nothing and fills `log.history`: it reported "Updating events to have the correct list" 21 times for the fresh copy and none for the fixed one. ProTV's checks would have wired the fresh prefab on their own, so on the first upload they did not complete for our TV; why is not confirmed. Do not rely on build-time hooks: wire, verify and save before uploading.
32i. **Two TVs sharing one screen material fail ProTV's checks.** With the fresh copy added, the dry run returned False with "Material... with property '_VideoTex' is being drawn to by other TVs": both used `ProTVSimple`. Each extra TV needs its own screen material or render texture, or it must leave the scene before upload. ProTV also warns when an `VRCAVProVideoSpeaker` has no player (here AudioLink's unused `AudioLinkInput`); that one is harmless when AudioLink's `audioSource` points at a TV speaker.
32j. **The MediaControls inspector fields are the setup, and losing them breaks more than the buttons.** Every control is a field on MediaControls (Media Inputs, Media Actions, Video Controls, Audio Controls, Behaviour Controls, Additional Visuals), and `ValidateMediaControlsSetupRequirements` wires each referenced control to its event; a field left at None (Sync Toggle, Url Switch) is skipped by design. Our TV had lost 36 of these values while the fresh copy kept them: every indicator `Image` and icon sprite (lock, loop, audio mode, colour space, 3D width, volume levels), their colours, and the text displays `currentTimeDisplayTMP`, `endTimeDisplayTMP`, `seekOffsetDisplayTMP` and `infoDisplayTMP`. With `infoDisplayTMP` at None the status line can never change from "No media loaded...", even while a video plays. The fix (user request, 2026-12-27): copy every serialized field of the fresh copy's MediaControls onto ours, remapping each reference to an object inside the fresh TV to the same sibling-index path in ours and copying asset references (sprites) as they are; 107 fields compared, 36 applied, 0 unmapped, 0 left. Afterwards ProTV's dry run passed with no update needed on our TV.
32k. **ProTV's dry run is not fully dry.** `RunChecks(isDry: true,...)` still calls `ATEditorUtility.RemoveSelectableActionEvent` for the legacy `_ToggleCurrentRemainingTime` listener (`ProTVBuildChecks.cs` around line 981, outside any `log.dry` guard), so a dry run can delete that listener. Save or snapshot the scene before running it, and re-read the controls afterwards.
32g. **A wired-looking control can still be dead.** Both the fixed TV and a fresh copy have 3 listeners with a null target (FlavorText, OffsetAmount and the Loading slider), so they ship in ProTV's prefab. ProTV's checks remove them at the next Play mode or build; any other player's leftovers need removing by hand, because a null-target listener does nothing and hides the missing one.

## After the first upload: what broke (2026-12-27)

The first full upload looked right in the editor and broke in VRChat in six ways. Check each one before an upload, not after it.

33. **White squares where icons should be, and a blank screen on the mascot.** A UI `Image` with no sprite, or a `RawImage` or material with no texture, draws plain white. **Confirmed cause here:** all 17 generated PNGs imported as texture type Default, so `AssetDatabase.LoadAssetAtPath<Sprite>` returned null and every `Image.sprite` stayed empty. A loader must set the importer to Sprite (Single, no mipmaps, Point filter for pixel art) and `SaveAndReimport` before it loads the sprite. Before upload, list every `Image` and check `sprite != null`.
34. **The video player's controls say "No media loaded" while a video plays.** **Confirmed cause (2026-12-27):** the controls' UI events were never wired. ProTV's prefab ships most of them empty, and ProTV's own editor checks wire them; see the video player section below. The user fixed it with a video player audit and by wiring the controls by hand. It was not the U# variable-table trap: UdonSharp copies every proxy into Udon at scene build. A second cause on the same TV: its MediaControls had lost 36 inspector values, `infoDisplayTMP` among them, so the status line could never change even with the events wired (32j).
35. **Pickups stay wherever players drop them.** `VRCObjectSync` keeps an object's last position. Add a return: every few seconds, for each pickup that the local player owns, that nobody holds, and that has been away from its start position for a while (45 s here), call `VRCObjectSync.Respawn`, which moves it back to its original spawn location (VRChat docs, VRC_ObjectSync).
36. **Status lines cycled too fast to read.** Hold every line on screen for a minimum time (6 s here) before the next line may replace it. Players in VR read more slowly than at a desk.
37. **One big event filled the view with particles.** Ascending fired a burst of the boop effect large enough to cover the player's whole view. Cap every burst (`Emit(Mathf.Min(count, 40))`), and test each event from the player's eye position, not from the scene camera.
38. **Features the user expected were missing.** Crafting, the kiosk's unlock menu and secrets that change the game were planned in conversation but not built when the user uploaded. Keep the game's feature list as a checklist in the project's TODO, and before the user uploads, tell them which items are built and tested, built but untested, and not built yet.

## Building a game inside a world

Patterns from an idle game that each player plays alone inside a social world (UdonSharp, SDK 3.10.x):

39. **A one-player game keeps one-player state.** `[UdonBehaviourSyncMode(BehaviourSyncMode.None)]`: each player runs their own copy and nothing is networked. A shared effect that everyone must see (a wall gag, a crafted item) is a separate behaviour with its own sync.
40. **Save progress with PlayerData, under versioned keys.** Every key carries a version prefix (`game2_sparks`), so a new save layout never reads the old layout's values. Restore everything in `OnPlayerRestored`, and ignore input until a `dataReady` flag is set, or an early press overwrites the save.
41. **Pay for time away from a saved UTC time.** Save `DateTime.UtcNow.Ticks`; on restore, pay only above a floor (60 s), cap the time (8 hours) and pay a fraction (25 %) of the live rate.
42. **Tick once a second, not every frame.** A `SendCustomEventDelayedSeconds(nameof(_Tick), 1f)` loop runs the economy; `Update` stays for animation.
43. **Store unlocks as bit masks.** 28 secrets fit in one `int` saved to PlayerData: one bit each, the count read from the mask.
44. **Take ownership before you move a networked object.** The crafting station takes ownership of itself and of the result (`Networking.SetOwner`), then moves the result with `FlagDiscontinuity` (a teleport with no smoothing) or `Respawn`.
45. **Tone is a design input.** Agree the game's voice with the user, and keep it in the project memory next to the feature list, so a later session writes new lines in the same voice.
