# Editor UI: IMGUI and UI Toolkit, speed and memory

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

Read this before you write, review or speed up an editor window, inspector, ShaderGUI, property drawer or a window that hosts other tools, or when an editor tool lags, leaks memory or floods the log.

Gathered 2026-12-26 from the Unity 2022.3 manual (pages `UI-system-compare`, `UIE-best-practices-for-managing-elements`, `UIE-performance-consideration-runtime`, `gui-Basics`), the 2022.3 C# reference source, and incidents in the project's own editor tools from 2026-08 to 2026-10. Speed and memory were then measured side by side in Unity 2022.3.22f1 on 2026-12-26 ("Measured" below).

## Which system to use

| Use | Unity's 2022 recommendation |
|---|---|
| Editor windows and inspectors | UI Toolkit; IMGUI is the alternative |
| Runtime screen UI | uGUI; UI Toolkit is the alternative for screen overlays |
| World-space or VR UI, or UI with custom shaders and materials | uGUI only: UI Toolkit has no world-space rendering and no custom materials in 2022 |

- VRChat world UI is uGUI with TextMeshPro. Avatars have no runtime UI.
- A `ShaderGUI` and a `MaterialPropertyDrawer` draw with IMGUI in 2022, so every shader inspector is IMGUI, whatever hosts it.

## How each one spends time

### IMGUI: all of it, on every event
- `OnGUI` runs once per event, not once per frame: a Layout pass and a Repaint pass for every redraw, plus one call for each mouse move, key and scroll event the window gets.
- Every `GUILayout` and `EditorGUILayout` call is laid out again from scratch on each Layout event: `GUILayoutUtility` allocates a new `GUILayoutGroup` tree every time. Cost grows with every control the code walks, on screen or not.
- **Draw only what is on screen:** skip rows outside the scroll view and reserve their height with one `GUILayoutUtility.GetRect`.
- **Never do this in `OnGUI`, a drawer's `OnGUI` or `GetPropertyHeight`:** asset database calls such as `AssetImporter.GetAtPath`, writing a material or keyword, `SetDirty`, or `Repaint`. A write repaints, the repaint runs the write again, and the window spins at full rate. Build expensive lists when a menu opens, not when it draws.
- Cache every `GUIStyle` and `GUIContent`: a new `GUIStyle` allocates native memory that only its finalizer frees.
- Repaint when something changes. `EditorApplication.update += Repaint` redraws the window on every editor tick for as long as it stays subscribed.

### UI Toolkit: build once, pay for what exists
- Retained mode: you build the tree once, and Unity lays out and redraws only what changed.
- **Cost follows the number of elements that exist, not the number on screen.** Hidden elements still cost style evaluation, and some still cost layout. Keep the count low; for long lists use `ListView` or `TreeView`, which pool and recycle rows as the user scrolls.
- Creating elements and `RemoveFromHierarchy` are slow; removing frees the most memory and all CPU and GPU cost. Each way of hiding trades memory for toggle speed (manual):

| Hide with | Per frame while hidden | Toggle cost | Memory |
|---|---|---|---|
| `display: none` | No GPU; skipped draw commands cost a little CPU, proportional to their number | May re-lay out other elements | Kept |
| `visibility: hidden` | Styles and layout still update; only stencil masks draw | Draw commands rebuilt and meshes re-tessellated when shown | Kept |
| `opacity: 0` | Everything still draws: full GPU cost and overdraw | One-time vertex change the first time | Kept |
| Translate off screen (with the DynamicTransform usage hint) | Styles, layout and draw calls run; GPU shades the vertices | Cheap to bring back | Kept |
| `RemoveFromHierarchy` | None | Slow to rebuild and re-add | Freed |

- Pool recurring elements, and reset each one fully before reuse. Never pool an element that has callbacks registered or private state: it cannot be cleaned up (manual).
- Runtime UI: usage hints and the dynamic atlas cut draw calls and geometry rebuilds (manual).

### Mixing them
- An `IMGUIContainer` runs IMGUI inside a UI Toolkit tree, so you pay for both. Each container owns native GUI state (`ObjectGUIState`).

## Measured (Unity 2022.3.22f1, 2026-12-26)

The test: a 480 by 720 editor window of rows, each a label, a float field and a toggle, repainted with the editor's own synchronous repaint. Each figure is the median of 20 to 30 repaints. Garbage is the Mono heap's growth, kept only when no collection ran during the sample; the counter moves in blocks of about 4 KB, so "none" means less than that. One editor on one machine, with another agent working in the same editor at the time: trust the ratios more than the exact milliseconds.

| Mode | Rows | Build and first repaint | Repaint | One value changed | Scrolling | Garbage per repaint | Managed memory while open |
|---|---|---|---|---|---|---|---|
| IMGUI, every row | 100 / 1,000 / 5,000 | 13 / 26 / 80 ms | 3.2 / 16.9 / 75.7 ms | the same | the same | 20 KB / 1 MB / 3.9 MB | 0.1 / 0.6 / 3 MB |
| IMGUI, only the visible rows | 100 / 1,000 / 5,000 | about 4 ms | 2.2 to 2.5 ms | the same | the same | none | under 0.1 MB |
| UI Toolkit ScrollView, every row | 100 / 1,000 / 5,000 | 88 ms / 0.44 s / 10.8 s | 0.5 / 0.8 / 3.1 ms | 0.8 / 4.0 / 24 ms | 0.7 / 0.6 / 3.6 ms | none | 1.1 / 26 / 176 MB |
| UI Toolkit ListView | 100 / 1,000 / 5,000 | 32 / 34 / 18 ms | about 0.5 ms | about 0.65 ms | about 2.3 ms | none | 1.1 / 1.7 / 2 MB |
| IMGUI inside an IMGUIContainer | 100 / 1,000 | 6 / 20 ms | 3.3 / 16.8 ms | the same | the same | as IMGUI | as IMGUI |

What the numbers say:
- **IMGUI's cost follows every row it walks.** From 100 to 5,000 rows a repaint went from 3.2 ms to 76 ms, about 13 redraws a second, with almost 4 MB of garbage on every repaint. Drawing only the visible rows held it at about 2.4 ms with no garbage, at every size.
- **UI Toolkit repaints cheaply, but pays at build time and in memory for every element that exists.** 5,000 rows in a ScrollView took 10.8 seconds to build and held 176 MB. A ListView kept build time, repaint time and memory flat at every size.
- **An IMGUIContainer costs the same as plain IMGUI.** Hosting IMGUI inside UI Toolkit saves nothing.
- **For short lists the choice is not about speed:** at 100 rows every mode repainted in under 4 ms.
- **A closed UI Toolkit window frees its memory over the next editor ticks,** not at once. Measure a leak after waiting, never in the same call that closed the window.

## Memory problems we know

1. **IMGUI container state is freed late.** `ObjectGUIState` frees its native state in `Dispose`, or in its finalizer when nobody calls `Dispose`. `IMGUIContainer.Dispose` calls it, but no code in the 2022.3 editor source disposes a container. A window that drops containers leaves the native state to the garbage collector, and Unity can then log "the GUIStateObj is deleted, but is accessed" thousands of times with no stack: 7,456 lines in one block right after a tool window opened (2026-10-09). Dispose every `IMGUIContainer` you create when you remove it, and log window opens so the trigger can be traced.
2. **A host keeps every tool alive.** A hub window that hosted tools kept each tool it had ever opened alive until the hub closed. Free a hosted tool when the user leaves it, on the next editor tick, never in the middle of a draw.
3. **Static events keep closed windows alive.** A window that subscribes to `EditorApplication.update`, `Selection.selectionChanged`, `Undo.undoRedoPerformed` or any other static event, and does not unsubscribe in `OnDisable`, stays in memory with its whole tree. This happens with both systems. Measured: of 10 windows opened and closed that never unsubscribed from `EditorApplication.update`, all 10 were still alive after a full garbage collection, holding 41 MB; with the unsubscribe in `OnDisable`, 9 of 10 were collected.
4. **UI Toolkit callbacks and schedules hold their captures.** A callback's closure keeps what it captures alive for as long as the element lives. A scheduled item pauses when its element leaves the panel and resumes when it returns, so it stops running after a window closes but keeps its captures until the element is collected.
5. **The garbage collector does not free Unity objects.** A `Texture2D`, `Material` or `RenderTexture` a tool creates lives until `DestroyImmediate`. Destroy previews and generated textures in `OnDisable`.
6. **Garbage on every event.** IMGUI layout groups, a new `GUIContent`, string formatting and LINQ in `OnGUI` allocate on every event. At mouse-move rates that becomes a GC spike.

## Finding the problem
- `unity_logs.py memory` reads Loaded Objects growth across unload blocks; `leaks` groups leak-detector stacks; `markers` counts a flood line such as GUIStateObj.
- Profile a slow window with Unity's Profiler in Edit Mode, with Deep Profile on. Use the Memory Profiler package to see what still holds a closed window.
- Change one thing, measure again, and report both numbers (`guidance/engineering/practice.md`, "Numbers a tool reports").
