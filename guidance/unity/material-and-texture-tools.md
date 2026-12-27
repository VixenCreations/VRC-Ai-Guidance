# Editor tools that batch-edit materials, keywords and textures

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

**Evidence:** an in-house VRChat world toolkit, read on 2026-09-14 and checked
against `Source Code\UnityCsReference` (2022.3.76f1) and `Source Code\com.vrchat.base`. Defunct project;
nothing was fixed. Related global rules: "Texture VRAM: format before resolution" and "Editor tools and
serialized state" in `shader-and-editor-traps.md`, "Numbers a tool reports" in `guidance/engineering/practice.md`.

---

## Keywords

**1. One keyword, one spelling, taken from the shader.** The shaders declare `[Toggle(_USE_PARALLAX)]`
and `shader_feature_local _USE_PARALLAX`. The presets
enable `_USE_PARALLAX_ON`, `_USE_SHEEN_ON` and `_USE_EMISSION_ON`, and the material creator enables `_VRCLIGHTVOLUMES_ON` and sets `_VRCLightVolumes`, neither of which any shader declares. None of those calls does
anything. Read the name out of the `Properties` block, or call the drawer (rule 2).

**2. Re-derive keywords from the properties in both directions.** (World Tools' own utility; not the
Thry `FixKeywords` in `shader-and-editor-traps.md` "Editor tools and serialized state" #2.) `KeywordUtility.FixKeywords` only
ever removes: a keyword the shader does not declare, or one whose toggle float is off. A material with the float on and the keyword missing stays
broken. `MaterialEditor.ApplyMaterialPropertyDrawers(material)` (`UnityCsReference`
`Editor/Mono/Inspector/MaterialEditor.cs:2426`) re-applies every `[Toggle]` and `[KeywordEnum]` from the
current values.
- `Off(prop)` treats a MISSING property as off, so renaming a toggle float silently strips its
 feature from every material.

**3. Per-project state never goes in `EditorPrefs` unkeyed.** `EditorPrefs` is per user, shared by every
Unity project on the machine. `ShaderKeywordPostprocessor` gates itself on two `EditorPrefs`
timestamps; the required one is written once
and never bumped, so after the first sweep it never runs again, in this project or any other. Key by
project (`Application.dataPath`, `PlayerSettings.productGUID`) or store it under `ProjectSettings/`.
- The same postprocessor loads every material in the project once PER imported shader.
 Collect the shaders first, then scan once.

**4. Never select assets by a substring of the shader name.** `shader.name.Contains("Brand")` also matches every other package with that word in its name and any locked copy named `Hidden/Locked/...Brand...`. Match an exact shader asset or GUID.
- Scope: this is about choosing assets to CHANGE. Reading `Editor.log`, where a name is all there is, is different: bucket by name there, and expect renamed build copies.

**5. A build hook that edits source assets makes every build a data change.**
`BuildKeywordCleaner` rewrites keywords on every matching material in `OnPreprocessBuild` and never saves, so each build leaves dirty assets behind.
Validate and report in a build hook; fix from a menu the user runs.

## Swapping shaders and making presets

**6. `AssetDatabase.FindAssets(filter)` with no folders searches every asset, packages included.** It sets
`SearchArea.AllAssets` (`UnityCsReference` `Editor/Mono/AssetDatabase/AssetDatabaseSearching.cs:21-31`).
`MaterialFixer`'s FORCE option therefore reassigns one shader to every material Unity can find,
TMP fonts, skyboxes and SDK materials included. Always pass
`searchInFolders`, and dry-run first.

**7. `Shader.Find` by string rots the day a shader is renamed.** The preset and fixer tools look for
"Brand/LightVolumes PBR (Realistic)" and "Brand/LightVolumes Glass (Styled Realistic)". The glass shader is named "Brand/LightVolumes Glass (HyperReal)", so every glass preset fails. The PBR presets find
"(Realistic)", but `_UseParallax`, `_PBRParams`, `_SheenParams` and the rest live only in "(HyperReal)", so they write values nothing reads. Reference the `Shader`
asset by GUID, and verify each `SetFloat` name with `HasProperty`.

**8. Create folders through the AssetDatabase, and never overwrite a fixed path.**
`VolumetricMaterialUtility` and `MaterialPresets` create folders with `System.IO` and write
to a fixed file name each run, so a second raycaster shaft replaces the first one's material. Use `AssetDatabase.CreateFolder` and
`AssetDatabase.GenerateUniqueAssetPath`. The speech UI prefab generator likewise overwrites
`Assets/NPC_UI.prefab` on every run.

## Quest conversion

**9. Map to the shaders the SDK actually allows.** VRChat's world mobile allowlist is eleven
`VRChat/Mobile/...` shaders.
`QuestShaderReplacer` maps to `Mobile/Standard`, `Mobile/Standard (Transparent)` and `VRC/Mobile/Standard`, none of which is on it, and treats any name containing "Mobile" or
"Unlit" as already safe. `Shader.Find` returns null, so the tool logs a warning and changes
almost nothing.
- Its fallback key is the empty string, which `Contains` matches for every shader.
- It builds `new Material(mat)` per slot, never saves it, and assigns it in place, so each
 renderer gets its own material embedded in the scene, batching breaks, and the PC look is gone with no
 Undo. Create one material asset per source material, in a separate Quest scene or override.

## Texture importer passes

**10. `SingleChannel` import keeps one channel.** The optimizer classifies `_orm`, `_rma`, `_mra` and
`_packed` textures as masks and imports every mask as `TextureImporterType.SingleChannel`, which throws away the packed channels.
Only true single-channel data may use it.

**11. Never infer a texture's role from a filename substring.**
- `name.Contains("ao")` is tested before albedo, so "chaos_pillar_albedo" becomes an AO map.
- "spec" matches "spectrum" and "metal" matches "metal_paint_albedo".
- Read the role from the material slot that uses the texture, and ask when two slots disagree.

**12. An importer setting is project-wide, whatever scene you scanned.** The pass collects textures from
the active scene but edits their importers, so every other scene and avatar using
the same texture changes too. It also sets `maxTextureSize` to exactly the target, which
RAISES the cap on textures an artist had set lower.

**13. A pass that reports "compliant" must be able to leave a file alone.** `ApplyPlatformOverrides` sets
`changed = true` unconditionally, so every texture reimports on every run and "Already
Compliant" is always 0.

**14. Recognise every lightmap type.** Only `TextureImporterType.Lightmap` is detected.
Directional lightmaps and shadowmasks are separate types, `DirectionalLightmap = 12` and `Shadowmask = 11`
(`UnityCsReference` `Editor/Mono/AssetPipeline/TextureImporterEnums.cs:308-309`), so they go through the
colour path with Repeat wrap. The pass also crunches lightmaps on PC; see the global rule
on crunch.

**15. Reflecting for a property that moved is a silent no-op.** `TrySetResizeAlgorithm` looks for
`resizeAlgorithm` on `TextureImporter`, but it lives on `TextureImporterPlatformSettings`
(`UnityCsReference` `Editor/Mono/AssetPipeline/TextureImporterTypes.bindings.cs:653`). Use the typed API.

## ShaderGUI and drawers

**16. A shader attribute resolves only to a `MaterialPropertyDrawer`.** Unity searches
`TypeCache.GetTypesDerivedFrom<MaterialPropertyDrawer>` for `Foo`, `FooDrawer`, `MaterialFooDrawer` or
the Decorator forms (`UnityCsReference` `Editor/Mono/Inspector/MaterialPropertyDrawer.cs:136-148`).
`[VectorLabel(...)]` in `LV-Realistic.shader:34-65` names `VectorLabelDrawer`, which is a C#
`PropertyDrawer`, so the attribute does nothing.
- That drawer also writes `property.vector4Value` back on every repaint with no change check. Wrap edits in `BeginChangeCheck` and respect `showMixedValue`.

**17. Route a ShaderGUI by the shader that declares it.** `LVRealisticEditor` picks a layout from
substrings of the shader name, but only the PBR "HyperReal" and
Glass shaders declare it as `CustomEditor`. The whole volumetric layout is unreachable. Give each
shader its own `ShaderGUI` class.

**18. A performance readout must be arithmetic someone can check.** `UI.PerformanceHeatmap` adds the
`_LVParams.x` cost INSIDE the loop over its 14-entry cost map, so any material
with Light Volumes strength above 0.01 always reads "Perf: Hot". It also scores `_Metallic` and
`_Smoothness` above 0.5 as enabled features. Invented weights shown as performance are worse than no
readout.

**18b. A ShaderGUI must not write the material on every GUI event.** One avatar shader's `OnGUI` synced keywords on every
event: one pass switched an animated gate's keyword off, a second pass switched it back on and called
`EditorUtility.SetDirty`. The dirty mark repainted the inspector, which ran the sync again, and the keyword flip reset
every renderer's shader state, so play mode lost frames for as long as the material was selected. Work out the final state in one pass,
change a keyword or flag only when it differs, dirty only on a real change, and sync on `EventType.Layout` at most.

**19. Smaller notes.**
- `UI.ColorProp` draws with `EditorGUILayout.ColorField`, dropping the
 property's `[HDR]` picker. Use `me.ShaderProperty` or `me.ColorProperty`.
- The global settings window stores three sliders in `EditorPrefs` that nothing reads, and says so in its
 own help box. Do not ship a control before it is wired.
- The speech UI generator builds a world-space canvas with no events wired and sliders with no fill or
 handle child. World UI also needs `VRC_UIShape`
 (VRChat strips any component that is not on its allowed list).
