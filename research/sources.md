# Sources we check facts against

> Part of VRC-Ai-Guidance. We keep a local copy of every repository and manual below and search it before any web search. Each row says what we use it to check. Dates are the last commit in our copy, read on 2026-12-26.

## How we use them

1. **Search the local copy first.** Keep a map of each copy (one line per file and symbol, so one search returns the file and line), open the file it names, and search the web only when the copies have no answer.
2. **Know which source wins.** Source code wins on how something behaves. The manual wins on what Unity promises and supports. VRChat's own pages win on VRChat limits and rules. The SDK source wins on what VRChat's tools check.
3. **Write down the version you checked,** and check again when it changes.

## Unity

| Source | Link | What we check with it |
|---|---|---|
| Unity C# reference source, 2022.3 | https://github.com/Unity-Technologies/UnityCsReference (branch 2022.3; our copy 2026-05-06) | How the editor and engine C# behave: IMGUI layout passes, when an `IMGUIContainer` frees its state, UI Toolkit scheduling, how the package importer matches GUIDs |
| Unity C# reference source, 6000.0 | https://github.com/Unity-Technologies/UnityCsReference (6000.0 branch; our copy 2026-02-04, for 6000.0.67f1) | The same for Unity 6, and every `#if UNITY_6000_0_OR_NEWER` branch |
| Unity Manual and Scripting Reference 2022.3 | https://docs.unity3d.com/2022.3/Documentation/Manual/ (offline copy, 2022.3.22f1) | What Unity recommends and documents: which UI system, what each way of hiding a UI Toolkit element costs, occlusion, lighting, importers |
| Unity Manual and Scripting Reference 6000.0 | https://docs.unity3d.com/6000.0/Documentation/Manual/ (offline copy, 6000.0.67f1) | The same for Unity 6 |
| uGUI | https://github.com/Unity-Technologies/uGUI (our copy 2026-12-19) | Runtime UI behaviour: the UI system VRChat worlds use |
| UI Toolkit manual code examples | https://github.com/Unity-Technologies/ui-toolkit-manual-code-examples (2026-12-17) | Working UI Toolkit patterns for editor windows |
| UnityDataTools | https://github.com/Unity-Technologies/UnityDataTools (2026-12-14) | What a built AssetBundle or serialized file holds, for download size work |
| Graphics | https://github.com/Unity-Technologies/Graphics (2026-11-25) | Shader library functions and Shader Graph behaviour |
| Unity's Mono | https://github.com/Unity-Technologies/mono (2026-12-18) | .NET behaviour inside Unity: garbage collection, reflection, the class library |
| Netcode for GameObjects | https://github.com/Unity-Technologies/com.unity.netcode.gameobjects (2026-12-14) | Unity's own networking, for comparison only: VRChat worlds sync through Udon |
| Unity's agent skills | https://github.com/Unity-Technologies/skills (2026-12-18) | Which of Unity's skills fit a VRChat project (`../guidance/unity/agent-skills.md`) |

## VRChat

| Source | Link | What we check with it |
|---|---|---|
| VRChat SDK packages (`com.vrchat.base`, `com.vrchat.avatars`, `com.vrchat.worlds`) | From the VRChat Creator Companion, https://vcc.docs.vrchat.com/ (our copies 3.10.6) | Every Build Panel check, the upload whitelists, performance rank limits (the SDK's own StatsLevels assets), build hooks (`../guidance/vrchat/world-sdk-checks-and-optimization.md`) |
| VRChat documentation | https://creators.vrchat.com and https://docs.vrchat.com | Limits, components and rules, digested with dates in `../guidance/vrchat/` |
| VRChat API specification | https://github.com/vrchatapi/specification | Web API endpoints and auth (`../guidance/vrchat/web-api-and-files.md`) |
| Agent skills for VRChat UdonSharp and the World SDK | https://github.com/niaka3dayo/agent-skills-vrc-udon (2026-12-12; states SDK 3.10.7) | UdonSharp's code rules, and the world Build Panel alert catalog, which matched our own extraction from the 3.10.6 source |

## Driving the editor

| Source | Link | What we check with it |
|---|---|---|
| MCP for Unity | https://github.com/CoplayDev/unity-mcp (2026-12-26) | The live editor: console after a compile, scenes, tests, screenshots. We connect it to the agent as an HTTP MCP server named `unityMCP`, at `http://127.0.0.1:8080/mcp` (`../guidance/unity/mcp-for-unity.md`) |

## Shaders, lighting and world building

| Source | Link | What we check with it |
|---|---|---|
| One Light, Every Route (Vixens Toolbox lighting research), and its research kit | https://vixencreations.github.io/VixenToolBox/research.html and https://github.com/VixenCreations/VixenToolBox/tree/main/Website/research-kit (2026-10-09) | Measured lighting error per route, band weights, rim, highlights, reflections, Light Volume lights, lightmap units and sampling; its 19 references (`../guidance/unity/shader-lighting-and-optimization.md`) |
| Unity 2022.3.22f1 built-in shader includes | `Editor/Data/CGIncludes` in the editor install | What each light route, macro and Standard shader convention really does (`../guidance/unity/shader-lighting-and-optimization.md`, Part 1) |
| Unity Graphics | https://github.com/Unity-Technologies/Graphics | SH packing to shader constants (`SphericalHarmonics.cs`); Unity's open-source GPU lightmapper (`com.unity.render-pipelines.core/Runtime/PathTracing`) |
| Filament | https://github.com/google/filament (2026-12-23) | Physically based shading maths |
| FidelityFX FSR2, and its Unity URP port | https://github.com/GPUOpen-Effects/FidelityFX-FSR2 and https://github.com/GPUOpen-Effects/FidelityFX-FSR2-Unity-URP (2023) | Upscaling and sampling reference code |
| Graphlit | https://github.com/z3y/Graphlit (2026-11-22) | A shader graph built for VRChat |
| Silent's SCSS wiki | https://gitlab.com/s-ilent/SCSS.wiki (2024-04-17; written in the Unity 2018 and 2019 era) | What lights, shadows, probes, occlusion, LOD, post-processing and audio cost in a world (`../guidance/vrchat/world-sdk-checks-and-optimization.md`) |
