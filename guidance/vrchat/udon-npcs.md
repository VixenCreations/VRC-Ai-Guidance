# Udon NPCs: senses, touch, faces and voice

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

**Evidence:** an in-house NPC system of nine UdonSharp scripts, read end to end on 2026-09-14. The project is defunct; the code was NOT fixed. Networking for
the same NPC is rule 9 of `procedural-generation.md`. The halt rule ("A halted UdonBehaviour never runs
again") is in `shader-and-editor-traps.md` and explains why every null and bounds slip below is fatal.

---

**1. Size a player buffer from the live count, and clamp every loop to the buffer.**
- `NpcSenses` fills an 80-slot buffer and loops to `VRCPlayerApi.GetPlayerCount` with no clamp. If the count ever passes the buffer, the index throws and the
 behaviour halts for the session.
- `NpcTouchManager` clamps to a 20-slot buffer, so it
 cannot halt, but the 21st player and beyond can never touch the NPC.
- Allocate `new VRCPlayerApi[VRCPlayerApi.GetPlayerCount]` when the count changes, and loop to
 `Mathf.Min(count, buffer.Length)`.

**2. Decide where a touch is detected, because every client detects it separately.**
- `CheckHands` measures the nearest player's hand bones against each sensor on every client. Remote bone positions arrive late and smoothed, so one client sees
 the boop and another does not.
- Detect on the toucher's own client from the local player's hands and send a network event if every
 player must see the reaction, or accept the reaction as a local-only cosmetic.
- Only the nearest player is ever checked, so a second player touching the NPC while someone
 else stands closer does nothing.
- `GetBonePosition` returning `Vector3.zero` falls back to player position + 1 m for BOTH hands,
 so a player on a non-humanoid avatar has both "hands" at chest height, and any sensor within 0.2 m of
 that point fires every cooldown while they stand there.
- Before hand-rolling this, check VRChat's Contacts first: a contact receiver on the NPC detects avatar hands natively.

**3. A scene handle must edit the value the runtime reads.** `NpcBodyColliderGizmo` gives
`SphereCollider` and `CapsuleCollider` radius and height handles,
but the touch check reads `NpcBodyCollider.triggerRadius`, a
separate field with its own gizmo. Dragging the handle changes
nothing about touch.
- The same handles ignore `lossyScale` and `capsule.direction`, so on a scaled armature bone or an X/Z
 capsule the drawn shape is not the collider.

**4. An API nobody calls is a feature that does not exist.** `NpcGestureController` exposes
`OnPlayerInRange`, `OnHandRaised` and `OnPlayerLost` to move the mood.
Nothing in the folder calls any of them, so the mood never leaves Idle and only touch reactions change
the face. Grep for callers before describing a behaviour.

**5. Smooth per second, not per frame.**
- `Lerp(a, b, dt * speed)` and `Slerp(a, b, dt * k)` converge at different speeds at 30 and 90 fps, and
 become an instant snap once the frame rate falls to `speed` fps or lower, where `dt * speed` reaches 1. `NpcGestureController.cs:124-130` and every bone in
 `NpcBodyPhysics.cs:136-154` do this.
- `Lerp(a, b, 0.25f)` per frame is worse: it has no time term at all.
- The same folder already has the right form: `1f - Mathf.Exp(-k * Time.deltaTime)`. Use it everywhere.

**6. Null-check every inspector reference an Update path dereferences.** `NpcVisemeDriver` reads
`faceRenderer.sharedMesh` in `Start` and `audioManager.voiceSource` every `LateUpdate`
with no check. One empty slot halts it before the first frame. `NpcGestureController` guards its
renderer; copy that.

**7. Spectrum bands move with the output sample rate.** The viseme driver sums fixed bin ranges
0-40, 40-120 and 120-256 of a 512-bin spectrum. A bin is
`AudioSettings.outputSampleRate / 2 / 512` Hz wide, so the same bins cover different frequencies at
44.1 kHz and 48 kHz. Derive the bin edges from the rate.

**8. Local timers and local randomness diverge per player.** The voice picks a random clip every 5 s and blinks and scan offsets use `Random`. Each player hears a different line at a different moment. Fine for blinks,
wrong for speech that players talk about; sync the clip index and start time for anything shared.

**9. What the folder got right, worth keeping.**
- Scans throttled and staggered with a random start offset, and `sqrMagnitude`
 inside the loop.
- `NavMeshAgent` waits for `isOnNavMesh` before the first destination, and
 `NavMesh.SamplePosition` snaps a random point onto the mesh before `SetDestination`.
- Blendshape indices resolved once by name in `Start`, with a `>= 0` guard on every write.
