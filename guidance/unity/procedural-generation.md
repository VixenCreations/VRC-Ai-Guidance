# Procedural generation: networking and placement

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

**The working example** is an in-house VRChat world toolkit, read end to end on 2026-09-14: two runtime generators, an NPC wanderer and editor builders. The code was not fixed; it is a reference, and the defects are the lesson.

**The UdonSharp basics still apply:** `Object.Instantiate` results are
local-only, late joiners receive Manual-sync state automatically, Manual sync carries 280,496 bytes
per serialization, and `System.Random` exists from SDK 3.7.1. The ClientSim and halted-behaviour traps
are in `shader-and-editor-traps.md` ("VRChat worlds SDK: three traps"). None of that is repeated here.

**Related files from the same toolkit:** `udon-npcs.md` (the NPC system),
`world-lighting-tools.md` (Light Volumes, GI and volumetric shaders) and `material-and-texture-tools.md`
(keywords, shader swaps, presets, Quest conversion, texture importers, ShaderGUI).

---

## Networking

**1. Decide first whether to sync the RESULT or the SEED.**
- **Result**: the master generates and writes each piece
 into fixed synced arrays: module index, position, euler, scale, 32 bytes a piece. Every client builds
 from the arrays. It survives any difference in random draws, code paths or settings. The cost is
 that a fixed array serializes every slot, so `NET_MAX = 256` sends 8,192 bytes of payload whether the
 world has 10 pieces or 256.
- **Seed**: 4 bytes, but every client must
 make the identical sequence of draws. One `Random.value < chance` that short-circuits differently, or
 one setting that differs, desyncs every draw after it.
- **Never seed the global generator.** `Random.InitState(worldSeed)` reseeds
 the single static `UnityEngine.Random` for every script on that client, so all later "random" values
 in the world match on every client. Use a private `new System.Random(seed)`.

**2. Everything a player can see must be in the synced data.** `CoreGenerator` picks room materials on
the master only (`AssignRoomMaterials`, called at `CoreGenerator.cs:109` and `:316`) into local arrays. Clients call `ApplyRoomMaterials` with those arrays empty, so only the master sees
the randomized materials. Sync a material index per piece, or derive it from a synced seed.

**3. A packed id needs ranges that cannot collide.** `CoreGenerator` sends one int per piece: modules as
`0..n`, furniture as `-1000 - i`, fillers as `-2000 - i`. Furniture type
1000 decodes as filler 0. Size each range from its real maximum, or sync the kind as its own field.

**4. Build from either path, exactly once.** The non-owner tries one frame after `Start` and again in
`OnDeserialization`, both behind one `built` flag. Keep this shape:
the data can arrive before or after `Start`.

**5. Handle the owner leaving before the first send.** Generation starts only from the first master's
`Start`, and the file has no `OnOwnershipTransferred`. If that master
leaves before its serialization lands, the new owner already took the client path and nothing is ever
generated. In `OnOwnershipTransferred`, generate when the local player owns it and the count is still 0.

**6. `SetOwner` on a spawned piece does nothing useful.** `BuildFromNetworkData` calls it on every
instantiated copy. Each client owns its own local copies, so a synced
component inside a generated prefab never syncs. Pre-place or pool anything that must be networked.

**7. Do not resend on every join.** `OnPlayerJoined` calls `RequestSerialization`, which sends the whole 8 KB payload to everyone each time a player
arrives, for state late joiners already receive.

**8. A failed send needs a retry, not a log line.** `OnPostSerialization` only logs failure, and ClientSim always reports success, so test it with two clients.

**9. Unsynced randomness on a shared object diverges per player.** `NpcNavigator` picks each
destination with `Random.insideUnitCircle` and nothing in
`NPC-System/` is synced, so every player watches the NPC walk somewhere different. Sync the destination,
or derive it from a synced seed plus server time.

---

## Runtime placement

**10. Test for overlap on the FINAL transform.** `CoreGenerator` calls `LayoutOccupied` and only then `ApplyChaosExtensions`, which moves the piece up to 0.45 of the spacing toward a
wall and adds random offsets. A piece that passed the check can land on another.

**11. Size the clearance per piece, not once for the world.** `LayoutOccupied` uses one radius,
0.35 x `baseSpacing` = 3.5 m, in XZ only, for rooms and props alike. A room's interior is
+/-4 m around a centre that the room itself already blocks to 3.5 m. Simulating `PlaceFurniture`'s own
loop (uniform anchors, 150 attempts) over 200,000 empty rooms gave a mean of 4.85 props and a maximum
of 7, so `maxFurniturePerRoom = 12` is never reached, and chaos pieces
placed first leave even less room.
The check ignores Y, so a stacked layer is blocked by whatever is under it.

**12. Bound a pair of writes before the pair.** `ExpandRoom` writes a hallway and increments the count,
then writes the room without re-checking. With `maxPieces` at 256 or more,
the room write is skipped at the array end while the count still increments, and
`AssignRoomMaterials(count - 1)` indexes 256, which halts the behaviour. The 256 is also hardcoded in
five arrays separate from `NET_MAX`. Derive every
size from one constant.

**13. Spawn inactive, place, then enable, and check the template really is inactive.**
`BuildFromNetworkData` instantiates, detaches, sets the transform, then calls `SetActive(true)`. That only works for templates whose own `activeSelf` is false.
`HideTemplateChildren` deactivates the module root's direct children only.
Furniture templates are grandchildren and filler templates are never hidden, so their clones are active
the moment `Instantiate` returns, at the template's position, and the filler templates stay visible
in the world.

**14. Keep your own list of what you spawned.** `ClearExistingGenerated` destroys the generator's
children, but every piece was detached with `SetParent(null)`, so it
finds nothing and a second build doubles the world.

**15. Rotate the door directions with the room.** `DungeonGenerator` turns each new room by
`dir * 90 + 180` degrees and later asks `HasDoor` with a WORLD direction, while
`DungeonRoom` stores doors in the prefab's local frame. Convert first:
`local = (world - yawSteps + 4) % 4`, where a room spawned toward `d` has `yawSteps = (d + 2) % 4`. Also
check that the new room has a door facing back. Its sockets (`GetSocket`) are never used; placement uses
`roomSpacing` alone, so the socket positions and the spacing must agree.

---

## Editor generators and placement tools

**16. Register every created object with Undo, and never delete by name.** `ModularRoomBuilder.cs`
has no `Undo` call in 846 lines, and `GenerateHallway` runs `GameObject.Find("Hallway_Modular")` then
`DestroyImmediate`, deleting the previous hallway, even one the user has since moved and
edited, with no way back. Register the root with `Undo.RegisterCreatedObjectUndo` after its children
exist, as `MansionBuilder` and both terrain tools do.

**17. Measure the whole hierarchy.** `RoofBuilderTool` reads only the selection's own renderer, so a root built from child meshes, which is what `MansionBuilder` produces,
falls back to a 1 m box at the pivot. Encapsulate `GetComponentsInChildren<Renderer>` bounds.

**18. Check generated geometry at one known input.** `RoofBuilderTool` puts the ridge at the wall top and slides both panels down their slopes from it, so the whole roof ends up below
the wall top. The ridge belongs at `top + halfWidth * tan(pitch)`. Two blocks of earlier positioning
maths above it are overwritten and do nothing.

**19. A raycast snap must skip the object's whole hierarchy and offset to its base.** `SnapToSurface`
rejects a hit only when `hit.transform == t`. An object
whose collider sits on a child hits itself, snaps its pivot to its own top, and climbs on every drag
event. Skip `hit.transform.IsChildOf(t)`, and add the pivot-to-bottom distance.
- Same trap in the terrain scatter: boulder centres go at surface + 0.5 to 2 m with radius 0.25 to 1 m, so boulders float up to 1.75 m or sink 0.5 m. Centre = surface +
 radius.

**20. Do the thing the log message claims.** `MansionBuilder` logs "Set to 'Static' for VRChat
Lightbaking!" and sets no flags. Call `GameObjectUtility.SetStaticEditorFlags`
on generated static geometry.

**21. Seed editor generators as well.** The room builder rolls styles and windows with unseeded
`Random.value`. The terrain tools sample `Mathf.PerlinNoise` with
no offset but scatter with unseeded `Random`, so the heights are identical every run while the scatter
never repeats: the opposite of what a designer wants. Take a seed field, and offset the noise by it.

**22. Names that one tool writes and another reads are an interface.** `DungeonRoom` detects a door from
a child name containing `Wall_<Dir>` and `Door`, a window from `Window_<Dir>`, and sockets from children
named exactly `North`/`East`/`South`/`West`. The room builder names window
blocks `Wall_<Dir>_Window_...`, so no window is ever detected. It names hallway door walls
`Wall_<Dir>_Left/Right/Top`, so no hallway door is detected. It gives sockets to hallways only. Share the names from one constants class, or mark openings with a
component instead of a name.

**23. Smaller notes from the same folder.**
- `renderer.material` in edit mode clones the material. Use `sharedMaterial`.
- One primitive per terrain cell is 1,600 GameObjects, each with its own collider, at the default
 40 x 40. Build one mesh per chunk.
- `LightMatrixBinder` and `ForceDepthTexture` in `Scripts/` are plain MonoBehaviours, so they
 never run in the VRChat client (VRChat worlds run only Udon behaviours), and the volumetric shaft stops following the
 light in game.
- Five editor tools exist twice, in `Editor/` and `Editor/Tools/`, differing only in their `MenuItem`
 path. The class names match, so both copies cannot live in one project.

**24. Kit and shape generators: one pivot convention, checked where the placer measures.**
- `VictorianPrefabFactory` saves a single-box piece with the scaled cube itself as the prefab root,
 offset so a corner sits at the origin, but
 a multi-part piece gets an empty root at the origin with offset children. `MansionBuilder`
 then sets each instance's root position, which erases the single-box
 offset. Floors and solid walls land centred on the tile point; window walls and stairs start at its
 corner. Give every piece an empty root with the pivot where the placer expects it.
- `FillerShapeGenerator` builds frames and arches from x = 0 to x = width, so their pivot is the left pillar, while clusters
 are centred. `CoreGenerator` places and overlap-tests fillers by pivot (rules 10-11), so
 these reach a full width to one side of the point it checked. The frame's bottom bar is centred on
 y = 0, half under the floor.
- The arch's "inner curve" blocks sit at `height + sin(t * pi) *...`, above the top beam at
 `height`, not beneath it.
- The factory's stairs default to 10 steps over a 5 m wall on a 4 m tile,
 a 0.5 m rise and 0.4 m run. Check rise and run against the player before shipping stairs. The bay
 window's 0.5 m offsets are hardcoded and do not scale with `tileWidth`.
- `ChaosPillarGenerator` and `ShapesGen` build in the active scene with no Undo and unseeded `Random`; rules 16 and 21 apply.
