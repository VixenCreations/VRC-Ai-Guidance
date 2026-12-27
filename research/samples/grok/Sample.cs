#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEngine;

/// <summary>
/// VRChat Avatar Upload Prep Tool for Unity 2022.3.
/// Scans stats, estimates performance ranks (PC + Quest), and applies optional optimizations with preview + undo + log.
/// Uses only built-in Unity APIs. VRChat SDK components (PhysBones, Contacts) are accessed via reflection so the script compiles without the SDK.
/// Place this file in an Editor folder.
/// </summary>
public class VRCAvatarPrepTool : EditorWindow
{
    private GameObject avatarRoot;

    // Scan results
    private int totalTriangles;
    private int skinnedMeshCount;
    private int basicMeshCount;
    private int materialSlotCount;
    private int boneCount;
    private int blendShapeCount;
    private long textureMemoryBytes;
    private int physBoneComponentCount;
    private int contactCount;
    private string pcRank = "Unknown";
    private string questRank = "Unknown";
    private bool hasScanned;

    // Options (user turns on one category at a time)
    private bool optTextures;
    private int maxSizeDiffuse = 2048;
    private int maxSizeNormal = 1024;
    private int maxSizeSpec = 1024;
    private int maxSizeEmission = 512;
    private TextureImporterCompression textureCompression = TextureImporterCompression.Compressed;
    private bool enableMipmapStreaming = true;

    private bool optMeshes;
    private bool enableReadWrite = false;
    private ModelImporterMeshCompression meshCompression = ModelImporterMeshCompression.Medium;

    private bool optRenderers;
    private ShadowCastingMode shadowMode = ShadowCastingMode.On;
    private bool receiveShadows = true;
    private LightProbeUsage lightProbeUsage = LightProbeUsage.BlendProbes;
    private bool updateWhenOffscreen = false;

    private bool optAnimator;
    private AnimatorCullingMode animatorCulling = AnimatorCullingMode.CullUpdateTransforms;

    private bool optCleanBlendShapes;
    private bool optCleanBones;

    private List<string> previewChanges = new List<string>();
    private Vector2 scrollPos;
    private string logPath;

    [MenuItem("Tools/VRChat/Avatar Upload Prep")]
    public static void OpenWindow()
    {
        GetWindow<VRCAvatarPrepTool>("VRC Avatar Prep");
    }

    private void OnEnable()
    {
        logPath = Path.Combine(Application.dataPath, "VRCAvatarPrep_Log.txt");
    }

    private void OnGUI()
    {
        EditorGUILayout.HelpBox("Drop your avatar root here, scan it, pick one optimization at a time, preview the exact changes, then Apply. Everything is undoable for scene objects. Asset import changes are logged so you can revert them in the Inspector or by reimporting.", MessageType.Info);

        avatarRoot = (GameObject)EditorGUILayout.ObjectField(new GUIContent("Avatar Root", "The top GameObject of your avatar hierarchy. Drop the whole avatar here."), avatarRoot, typeof(GameObject), true);

        EditorGUILayout.Space();
        if (GUILayout.Button(new GUIContent("Scan Avatar", "Counts triangles, materials, bones, textures, and SDK components, then estimates the VRChat performance rank for PC and Quest.")))
        {
            ScanAvatar();
        }

        if (hasScanned)
        {
            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Scan Results", EditorStyles.boldLabel);
            EditorGUILayout.LabelField($"Triangles: {totalTriangles:N0}");
            EditorGUILayout.LabelField($"Skinned Meshes: {skinnedMeshCount}");
            EditorGUILayout.LabelField($"Basic Meshes: {basicMeshCount}");
            EditorGUILayout.LabelField($"Material Slots: {materialSlotCount}");
            EditorGUILayout.LabelField($"Bones (unique): {boneCount}");
            EditorGUILayout.LabelField($"Blend Shapes: {blendShapeCount}");
            EditorGUILayout.LabelField($"Est. Texture Memory: {textureMemoryBytes / (1024f * 1024f):F1} MB");
            EditorGUILayout.LabelField($"PhysBone Components: {physBoneComponentCount} (SDK detected: {physBoneComponentCount >= 0})");
            EditorGUILayout.LabelField($"Contacts: {contactCount}");

            EditorGUILayout.Space();
            EditorGUILayout.LabelField($"PC Rank: {pcRank}", EditorStyles.boldLabel);
            EditorGUILayout.LabelField($"Quest / Mobile Rank: {questRank}", EditorStyles.boldLabel);
            EditorGUILayout.HelpBox("Rank is the worst single metric. Over the Poor limit on any stat becomes Very Poor. Limits match the published VRChat table (PC: 32k/70k tris, 40/75/110/150 MB; Quest: 7.5k/10k/15k/20k tris, 10/18/25/40 MB, etc.).", MessageType.None);
        }

        EditorGUILayout.Space();
        EditorGUILayout.LabelField("Optimizations (turn on one category at a time)", EditorStyles.boldLabel);

        // Texture options
        optTextures = EditorGUILayout.Toggle(new GUIContent("Texture Import Settings", "Reduce max resolution, enable compression, and turn on mipmap streaming so the avatar uses less memory and loads faster."), optTextures);
        if (optTextures)
        {
            EditorGUI.indentLevel++;
            EditorGUILayout.HelpBox("Sets a maximum size for each texture type, applies the chosen compression, and enables mipmap streaming. Big 4K maps are the fastest way to blow past texture memory limits.", MessageType.None);
            maxSizeDiffuse = EditorGUILayout.IntPopup(new GUIContent("Max Size (Diffuse/Albedo)", "Color maps. 2048 is usually plenty."), maxSizeDiffuse, new[] { "512", "1024", "2048", "4096" }, new[] { 512, 1024, 2048, 4096 });
            maxSizeNormal = EditorGUILayout.IntPopup(new GUIContent("Max Size (Normal)", "Normal maps. 1024 is often enough."), maxSizeNormal, new[] { "512", "1024", "2048" }, new[] { 512, 1024, 2048 });
            maxSizeSpec = EditorGUILayout.IntPopup(new GUIContent("Max Size (Spec/Rough/Metal)", "Specular, roughness, metallic, or smoothness maps."), maxSizeSpec, new[] { "512", "1024", "2048" }, new[] { 512, 1024, 2048 });
            maxSizeEmission = EditorGUILayout.IntPopup(new GUIContent("Max Size (Emission)", "Glow maps. Keep these small."), maxSizeEmission, new[] { "256", "512", "1024" }, new[] { 256, 512, 1024 });
            textureCompression = (TextureImporterCompression)EditorGUILayout.EnumPopup(new GUIContent("Compression", "Compressed is recommended for VRChat."), textureCompression);
            enableMipmapStreaming = EditorGUILayout.Toggle(new GUIContent("Mipmap Streaming", "Loads lower-resolution mip levels when the texture is far away. Helps memory."), enableMipmapStreaming);
            EditorGUI.indentLevel--;
        }

        // Mesh options
        optMeshes = EditorGUILayout.Toggle(new GUIContent("Mesh Import Settings", "Turn off Read/Write (saves memory) and set mesh compression."), optMeshes);
        if (optMeshes)
        {
            EditorGUI.indentLevel++;
            EditorGUILayout.HelpBox("Read/Write must stay ON if any script or PhysBone needs the mesh data at runtime. Compression reduces file size with a small quality trade-off.", MessageType.None);
            enableReadWrite = EditorGUILayout.Toggle(new GUIContent("Enable Read/Write", "Leave OFF unless something explicitly needs it. VRChat treats disabled Read/Write as Very Poor on some platforms if required."), enableReadWrite);
            meshCompression = (ModelImporterMeshCompression)EditorGUILayout.EnumPopup(new GUIContent("Mesh Compression", "Medium is a safe default."), meshCompression);
            EditorGUI.indentLevel--;
        }

        // Renderer options
        optRenderers = EditorGUILayout.Toggle(new GUIContent("Renderer Settings", "Shadows, light probes, and whether skinned meshes keep updating when off-screen."), optRenderers);
        if (optRenderers)
        {
            EditorGUI.indentLevel++;
            EditorGUILayout.HelpBox("Turning off unnecessary shadows and off-screen updates saves performance. Most avatars do not need every mesh casting shadows.", MessageType.None);
            shadowMode = (ShadowCastingMode)EditorGUILayout.EnumPopup(new GUIContent("Shadow Casting", "On = cast shadows, Off = never, TwoSided = both sides."), shadowMode);
            receiveShadows = EditorGUILayout.Toggle(new GUIContent("Receive Shadows", "Whether this mesh is darkened by shadows from other objects."), receiveShadows);
            lightProbeUsage = (LightProbeUsage)EditorGUILayout.EnumPopup(new GUIContent("Light Probes", "BlendProbes is the normal choice for avatars."), lightProbeUsage);
            updateWhenOffscreen = EditorGUILayout.Toggle(new GUIContent("Update Skinned Mesh When Offscreen", "Leave OFF unless the mesh must keep animating while the camera can't see it. Costs performance."), updateWhenOffscreen);
            EditorGUI.indentLevel--;
        }

        // Animator options
        optAnimator = EditorGUILayout.Toggle(new GUIContent("Animator Offscreen Setting", "What the Animator does when the avatar is not visible."), optAnimator);
        if (optAnimator)
        {
            EditorGUI.indentLevel++;
            EditorGUILayout.HelpBox("Cull Update Transforms is the usual sweet spot: stops full animation evaluation when off-screen but still updates the skeleton enough for physics.", MessageType.None);
            animatorCulling = (AnimatorCullingMode)EditorGUILayout.EnumPopup(new GUIContent("Culling Mode", "AlwaysAnimate = never stop, CullUpdateTransforms = recommended, CullCompletely = stop everything."), animatorCulling);
            EditorGUI.indentLevel--;
        }

        // Clean options
        optCleanBlendShapes = EditorGUILayout.Toggle(new GUIContent("Clean Unused Blend Shapes", "Find blend shapes that no animation on this avatar ever drives and zero their weights (safe). Full mesh strip is listed but not destructive by default."), optCleanBlendShapes);
        if (optCleanBlendShapes)
            EditorGUILayout.HelpBox("Looks through every AnimationClip on the avatar's Animators. Blend shapes with no curve are marked unused. Apply zeros their weights so they cost nothing at runtime. Removing them from the mesh itself is advanced and not done automatically.", MessageType.None);

        optCleanBones = EditorGUILayout.Toggle(new GUIContent("Clean Unused Bones", "Find transforms that no skinned mesh uses and that have no components. Safe ones can be removed."), optCleanBones);
        if (optCleanBones)
            EditorGUILayout.HelpBox("Bones used by any SkinnedMeshRenderer or that have components (including PhysBones) are kept. Only empty leaf bones are candidates for removal.", MessageType.None);

        EditorGUILayout.Space();
        if (GUILayout.Button(new GUIContent("Preview Changes", "Lists every single change that will be made. Nothing is written until you press Apply.")))
        {
            GeneratePreview();
        }

        if (previewChanges.Count > 0)
        {
            EditorGUILayout.LabelField($"Preview ({previewChanges.Count} changes)", EditorStyles.boldLabel);
            scrollPos = EditorGUILayout.BeginScrollView(scrollPos, GUILayout.Height(200));
            foreach (var change in previewChanges)
                EditorGUILayout.LabelField("• " + change);
            EditorGUILayout.EndScrollView();

            EditorGUILayout.Space();
            if (GUILayout.Button(new GUIContent("Apply Changes", "Writes the previewed changes. Scene objects are recorded with Undo so Ctrl+Z works. Asset import settings are applied and logged.")))
            {
                ApplyChanges();
            }
            EditorGUILayout.HelpBox("Undo: scene object changes (renderers, animator, bone deletions, blend shape weights) support Ctrl+Z. Texture and mesh import settings are written to the assets; check the log file and reimport or reset the importer if you need to roll them back.", MessageType.Warning);
        }
    }

    private void ScanAvatar()
    {
        if (avatarRoot == null)
        {
            EditorUtility.DisplayDialog("No Avatar", "Drop an avatar root first.", "OK");
            return;
        }

        totalTriangles = 0;
        skinnedMeshCount = 0;
        basicMeshCount = 0;
        materialSlotCount = 0;
        blendShapeCount = 0;
        textureMemoryBytes = 0;
        var uniqueBones = new HashSet<Transform>();
        var uniqueTextures = new HashSet<Texture>();

        var renderers = avatarRoot.GetComponentsInChildren<Renderer>(true);
        foreach (var r in renderers)
        {
            if (r is SkinnedMeshRenderer smr)
            {
                skinnedMeshCount++;
                if (smr.sharedMesh != null)
                {
                    totalTriangles += CountTriangles(smr.sharedMesh);
                    blendShapeCount += smr.sharedMesh.blendShapeCount;
                    if (smr.bones != null)
                        foreach (var b in smr.bones)
                            if (b != null) uniqueBones.Add(b);
                }
            }
            else if (r is MeshRenderer)
            {
                basicMeshCount++;
                var mf = r.GetComponent<MeshFilter>();
                if (mf != null && mf.sharedMesh != null)
                    totalTriangles += CountTriangles(mf.sharedMesh);
            }

            if (r.sharedMaterials != null)
                materialSlotCount += r.sharedMaterials.Length;

            foreach (var mat in r.sharedMaterials)
            {
                if (mat == null) continue;
                foreach (var prop in mat.GetTexturePropertyNames())
                {
                    var tex = mat.GetTexture(prop);
                    if (tex != null) uniqueTextures.Add(tex);
                }
            }
        }

        boneCount = uniqueBones.Count;
        foreach (var tex in uniqueTextures)
            textureMemoryBytes += EstimateTextureMemory(tex);

        // Reflection for VRChat SDK components
        physBoneComponentCount = CountComponentsByName(avatarRoot, "VRCPhysBone");
        contactCount = CountComponentsByName(avatarRoot, "VRCContactSender") + CountComponentsByName(avatarRoot, "VRCContactReceiver");

        pcRank = CalculateRank(true);
        questRank = CalculateRank(false);
        hasScanned = true;
        previewChanges.Clear();
        Repaint();
    }

    private int CountTriangles(Mesh mesh)
    {
        if (mesh == null) return 0;
        int tris = 0;
        for (int i = 0; i < mesh.subMeshCount; i++)
            tris += mesh.GetTriangles(i).Length / 3;
        return tris;
    }

    private long EstimateTextureMemory(Texture tex)
    {
        if (tex == null) return 0;
        string path = AssetDatabase.GetAssetPath(tex);
        var importer = AssetImporter.GetAtPath(path) as TextureImporter;
        float bpp = 4f;
        if (importer != null && importer.textureCompression != TextureImporterCompression.Uncompressed)
            bpp = 1f; // rough average for BC/DXT
        long baseSize = (long)(tex.width * tex.height * bpp);
        bool hasMips = tex.mipmapCount > 1 || (importer != null && importer.mipmapEnabled);
        return hasMips ? (long)(baseSize * 1.333f) : baseSize;
    }

    private int CountComponentsByName(GameObject root, string typeName)
    {
        Type t = null;
        foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
        {
            t = asm.GetType(typeName) ?? asm.GetTypes().FirstOrDefault(tt => tt.Name == typeName);
            if (t != null) break;
        }
        if (t == null) return -1; // SDK not present
        return root.GetComponentsInChildren(t, true).Length;
    }

    private string CalculateRank(bool isPC)
    {
        // Limits: Excellent, Good, Medium, Poor. Beyond Poor = Very Poor.
        // PC
        int[] pcTris = { 32000, 70000, 70000, 70000 };
        int[] pcTex = { 40, 75, 110, 150 };
        int[] pcSkinned = { 1, 2, 8, 16 };
        int[] pcBasic = { 4, 8, 16, 24 };
        int[] pcMats = { 4, 8, 16, 32 };
        int[] pcBones = { 75, 150, 256, 400 };
        int[] pcPB = { 4, 8, 16, 32 };
        int[] pcContacts = { 8, 16, 24, 32 };

        // Quest/Mobile
        int[] qTris = { 7500, 10000, 15000, 20000 };
        int[] qTex = { 10, 18, 25, 40 };
        int[] qSkinned = { 1, 1, 2, 2 };
        int[] qBasic = { 1, 1, 2, 2 };
        int[] qMats = { 1, 1, 2, 4 };
        int[] qBones = { 75, 90, 150, 150 };
        int[] qPB = { 0, 4, 6, 8 };
        int[] qContacts = { 2, 4, 8, 16 };

        int worst = 0; // 0=Excellent ... 4=Very Poor

        void Check(int value, int[] limits)
        {
            int rank = 4;
            for (int i = 0; i < 4; i++)
                if (value <= limits[i]) { rank = i; break; }
            if (rank > worst) worst = rank;
        }

        var trisL = isPC ? pcTris : qTris;
        var texL = isPC ? pcTex : qTex;
        var skL = isPC ? pcSkinned : qSkinned;
        var baL = isPC ? pcBasic : qBasic;
        var maL = isPC ? pcMats : qMats;
        var boL = isPC ? pcBones : qBones;
        var pbL = isPC ? pcPB : qPB;
        var coL = isPC ? pcContacts : qContacts;

        Check(totalTriangles, trisL);
        Check((int)(textureMemoryBytes / (1024 * 1024)), texL);
        Check(skinnedMeshCount, skL);
        Check(basicMeshCount, baL);
        Check(materialSlotCount, maL);
        Check(boneCount, boL);
        if (physBoneComponentCount >= 0) Check(physBoneComponentCount, pbL);
        if (contactCount >= 0) Check(contactCount, coL);

        string[] names = { "Excellent", "Good", "Medium", "Poor", "Very Poor" };
        return names[worst];
    }

    private void GeneratePreview()
    {
        previewChanges.Clear();
        if (avatarRoot == null) return;

        if (optTextures)
        {
            var textures = CollectUniqueTextures();
            foreach (var tex in textures)
            {
                string path = AssetDatabase.GetAssetPath(tex);
                var imp = AssetImporter.GetAtPath(path) as TextureImporter;
                if (imp == null) continue;
                int targetSize = ClassifyMaxSize(tex.name);
                if (imp.maxTextureSize != targetSize)
                    previewChanges.Add($"Texture '{tex.name}': max size {imp.maxTextureSize} → {targetSize}");
                if (imp.textureCompression != textureCompression)
                    previewChanges.Add($"Texture '{tex.name}': compression → {textureCompression}");
                if (imp.streamingMipmaps != enableMipmapStreaming)
                    previewChanges.Add($"Texture '{tex.name}': mipmap streaming → {enableMipmapStreaming}");
            }
        }

        if (optMeshes)
        {
            var modelPaths = CollectModelPaths();
            foreach (var path in modelPaths)
            {
                var imp = AssetImporter.GetAtPath(path) as ModelImporter;
                if (imp == null) continue;
                if (imp.isReadable != enableReadWrite)
                    previewChanges.Add($"Mesh '{Path.GetFileName(path)}': Read/Write → {enableReadWrite}");
                if (imp.meshCompression != meshCompression)
                    previewChanges.Add($"Mesh '{Path.GetFileName(path)}': compression → {meshCompression}");
            }
        }

        if (optRenderers)
        {
            foreach (var r in avatarRoot.GetComponentsInChildren<Renderer>(true))
            {
                if (r.shadowCastingMode != shadowMode)
                    previewChanges.Add($"{r.name}: shadow casting → {shadowMode}");
                if (r.receiveShadows != receiveShadows)
                    previewChanges.Add($"{r.name}: receive shadows → {receiveShadows}");
                if (r.lightProbeUsage != lightProbeUsage)
                    previewChanges.Add($"{r.name}: light probes → {lightProbeUsage}");
                if (r is SkinnedMeshRenderer smr && smr.updateWhenOffscreen != updateWhenOffscreen)
                    previewChanges.Add($"{smr.name}: update when offscreen → {updateWhenOffscreen}");
            }
        }

        if (optAnimator)
        {
            foreach (var anim in avatarRoot.GetComponentsInChildren<Animator>(true))
                if (anim.cullingMode != animatorCulling)
                    previewChanges.Add($"{anim.name}: Animator culling → {animatorCulling}");
        }

        if (optCleanBlendShapes)
        {
            var unused = FindUnusedBlendShapes();
            foreach (var u in unused)
                previewChanges.Add($"Zero unused blend shape '{u.name}' on {u.renderer.name}");
        }

        if (optCleanBones)
        {
            var unused = FindUnusedBones();
            foreach (var b in unused)
                previewChanges.Add($"Remove unused bone '{b.name}' (no mesh weights, no components)");
        }

        if (previewChanges.Count == 0)
            previewChanges.Add("No changes needed for the selected options.");
        Repaint();
    }

    private HashSet<Texture> CollectUniqueTextures()
    {
        var set = new HashSet<Texture>();
        foreach (var r in avatarRoot.GetComponentsInChildren<Renderer>(true))
            foreach (var mat in r.sharedMaterials)
                if (mat != null)
                    foreach (var prop in mat.GetTexturePropertyNames())
                    {
                        var t = mat.GetTexture(prop);
                        if (t != null) set.Add(t);
                    }
        return set;
    }

    private int ClassifyMaxSize(string name)
    {
        name = name.ToLowerInvariant();
        if (name.Contains("normal") || name.Contains("nrm") || name.Contains("bump")) return maxSizeNormal;
        if (name.Contains("spec") || name.Contains("rough") || name.Contains("metal") || name.Contains("smooth")) return maxSizeSpec;
        if (name.Contains("emiss") || name.Contains("glow") || name.Contains("emit")) return maxSizeEmission;
        return maxSizeDiffuse;
    }

    private HashSet<string> CollectModelPaths()
    {
        var set = new HashSet<string>();
        foreach (var r in avatarRoot.GetComponentsInChildren<Renderer>(true))
        {
            Mesh m = null;
            if (r is SkinnedMeshRenderer smr) m = smr.sharedMesh;
            else if (r is MeshRenderer) m = r.GetComponent<MeshFilter>()?.sharedMesh;
            if (m != null)
            {
                string p = AssetDatabase.GetAssetPath(m);
                if (!string.IsNullOrEmpty(p) && (p.EndsWith(".fbx") || p.EndsWith(".obj") || p.EndsWith(".blend")))
                    set.Add(p);
            }
        }
        return set;
    }

    private List<(SkinnedMeshRenderer renderer, string name)> FindUnusedBlendShapes()
    {
        var result = new List<(SkinnedMeshRenderer, string)>();
        var usedNames = new HashSet<string>();
        foreach (var anim in avatarRoot.GetComponentsInChildren<Animator>(true))
        {
            if (anim.runtimeAnimatorController == null) continue;
            foreach (var clip in anim.runtimeAnimatorController.animationClips)
            {
                foreach (var binding in AnimationUtility.GetCurveBindings(clip))
                    if (binding.propertyName.StartsWith("blendShape."))
                        usedNames.Add(binding.propertyName.Substring("blendShape.".Length));
            }
        }

        foreach (var smr in avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true))
        {
            if (smr.sharedMesh == null) continue;
            for (int i = 0; i < smr.sharedMesh.blendShapeCount; i++)
            {
                string n = smr.sharedMesh.GetBlendShapeName(i);
                if (!usedNames.Contains(n))
                    result.Add((smr, n));
            }
        }
        return result;
    }

    private List<Transform> FindUnusedBones()
    {
        var used = new HashSet<Transform>();
        foreach (var smr in avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            if (smr.bones != null)
                foreach (var b in smr.bones)
                    if (b != null) used.Add(b);

        var result = new List<Transform>();
        foreach (var t in avatarRoot.GetComponentsInChildren<Transform>(true))
        {
            if (t == avatarRoot.transform) continue;
            if (used.Contains(t)) continue;
            if (t.GetComponents<Component>().Length > 1) continue; // has something besides Transform
            if (t.childCount > 0) continue;
            result.Add(t);
        }
        return result;
    }

    private void ApplyChanges()
    {
        if (avatarRoot == null || previewChanges.Count == 0) return;

        var log = new List<string> { $"=== Avatar Prep Apply {DateTime.Now} ===", $"Avatar: {avatarRoot.name}" };

        // Textures
        if (optTextures)
        {
            foreach (var tex in CollectUniqueTextures())
            {
                string path = AssetDatabase.GetAssetPath(tex);
                var imp = AssetImporter.GetAtPath(path) as TextureImporter;
                if (imp == null) continue;
                bool changed = false;
                int target = ClassifyMaxSize(tex.name);
                if (imp.maxTextureSize != target) { imp.maxTextureSize = target; changed = true; }
                if (imp.textureCompression != textureCompression) { imp.textureCompression = textureCompression; changed = true; }
                if (imp.streamingMipmaps != enableMipmapStreaming) { imp.streamingMipmaps = enableMipmapStreaming; changed = true; }
                if (changed)
                {
                    imp.SaveAndReimport();
                    log.Add($"Updated texture importer: {tex.name}");
                }
            }
        }

        // Meshes
        if (optMeshes)
        {
            foreach (var path in CollectModelPaths())
            {
                var imp = AssetImporter.GetAtPath(path) as ModelImporter;
                if (imp == null) continue;
                bool changed = false;
                if (imp.isReadable != enableReadWrite) { imp.isReadable = enableReadWrite; changed = true; }
                if (imp.meshCompression != meshCompression) { imp.meshCompression = meshCompression; changed = true; }
                if (changed)
                {
                    imp.SaveAndReimport();
                    log.Add($"Updated model importer: {Path.GetFileName(path)}");
                }
            }
        }

        // Renderers
        if (optRenderers)
        {
            var renderers = avatarRoot.GetComponentsInChildren<Renderer>(true);
            Undo.RecordObjects(renderers, "Avatar Prep Renderers");
            foreach (var r in renderers)
            {
                r.shadowCastingMode = shadowMode;
                r.receiveShadows = receiveShadows;
                r.lightProbeUsage = lightProbeUsage;
                if (r is SkinnedMeshRenderer smr)
                    smr.updateWhenOffscreen = updateWhenOffscreen;
            }
            log.Add("Updated renderer settings");
        }

        // Animator
        if (optAnimator)
        {
            var anims = avatarRoot.GetComponentsInChildren<Animator>(true);
            Undo.RecordObjects(anims, "Avatar Prep Animator");
            foreach (var a in anims)
                a.cullingMode = animatorCulling;
            log.Add("Updated Animator culling");
        }

        // Blend shapes (zero weights only)
        if (optCleanBlendShapes)
        {
            foreach (var u in FindUnusedBlendShapes())
            {
                Undo.RecordObject(u.renderer, "Zero BlendShape");
                int idx = u.renderer.sharedMesh.GetBlendShapeIndex(u.name);
                if (idx >= 0)
                    u.renderer.SetBlendShapeWeight(idx, 0f);
                log.Add($"Zeroed blend shape '{u.name}' on {u.renderer.name}");
            }
        }

        // Bones
        if (optCleanBones)
        {
            foreach (var b in FindUnusedBones())
            {
                Undo.DestroyObjectImmediate(b.gameObject);
                log.Add($"Removed unused bone '{b.name}'");
            }
        }

        File.AppendAllLines(logPath, log);
        AssetDatabase.SaveAssets();
        EditorUtility.DisplayDialog("Applied", $"Changes applied. Log appended to:\n{logPath}\n\nScene changes can be undone with Ctrl+Z.", "OK");
        GeneratePreview(); // refresh
    }
}
#endif