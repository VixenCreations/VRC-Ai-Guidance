
// AvatarUploadPrepWindow.cs
// Unity 2022.3 LTS
// Place this file in: Assets/Editor/
// Uses Unity built-in APIs. VRChat SDK integration is reflection-only.

using UnityEngine;
using UnityEditor;
using UnityEditor.Animations;
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Reflection;

public class AvatarUploadPrepWindow : EditorWindow
{
    private GameObject avatarRoot;
    private Vector2 scroll;
    private Vector2 previewScroll;

    private AvatarStats stats;
    private readonly List<string> report = new List<string>();
    private readonly List<string> preview = new List<string>();
    private readonly List<Action> changes = new List<Action>();
    private readonly List<UnityEngine.Object> changedObjects =
        new List<UnityEngine.Object>();

    private bool scanned;
    private bool previewReady;
    private string lastLogPath = "";

    // ---------------------------------------------------------
    // OPTIONS
    // ---------------------------------------------------------

    [Serializable]
    private class Options
    {
        public bool textureSettings;
        public bool meshSettings;
        public bool rendererSettings;
        public bool animatorSettings;
        public bool removeUnusedBlendShapes;
        public bool removeUnusedBones;

        public int characterMaxSize = 2048;
        public int normalMaxSize = 1024;
        public int maskMaxSize = 1024;
        public int otherMaxSize = 1024;

        public TextureImporterCompression compression =
            TextureImporterCompression.Compressed;

        public bool mipmapStreaming = true;

        public bool readWrite = false;
        public ModelImporterMeshCompression meshCompression =
            ModelImporterMeshCompression.Medium;

        public bool castShadows = false;
        public bool receiveShadows = false;
        public LightProbeUsage lightProbes = LightProbeUsage.BlendProbes;
        public bool updateWhenOffscreen = false;

        public AnimatorCullingMode animatorCulling =
            AnimatorCullingMode.CullUpdateTransforms;
    }

    private Options options = new Options();

    // ---------------------------------------------------------
    // STATISTICS
    // ---------------------------------------------------------

    private class AvatarStats
    {
        public int triangles;
        public int materialSlots;
        public int skinnedMeshes;
        public int basicMeshes;
        public int bones;
        public int blendShapes;
        public int physBones;
        public int contacts;
        public int physBoneColliders;
        public int textureCount;
        public long textureBytes;

        public bool hasSdk;
        public bool hasReadWriteDisabled;
        public HashSet<Transform> usedBones =
            new HashSet<Transform>();
    }

    private enum PerformanceRank
    {
        Excellent,
        Good,
        Medium,
        Poor,
        VeryPoor
    }

    private class PlatformLimits
    {
        public int[] triangles;
        public int[] textures;
        public int[] skinned;
        public int[] basic;
        public int[] materials;
        public int[] bones;
        public int[] physBones;
        public int[] contacts;
    }

    private static readonly PlatformLimits PcLimits = new PlatformLimits
    {
        triangles = new[] { 32000, 70000, 70000, 70000 },
        textures = new[] { 40, 75, 110, 150 },
        skinned = new[] { 1, 2, 8, 16 },
        basic = new[] { 4, 8, 16, 24 },
        materials = new[] { 4, 8, 16, 32 },
        bones = new[] { 75, 150, 256, 400 },
        physBones = new[] { 4, 8, 16, 32 },
        contacts = new[] { 8, 16, 24, 32 }
    };

    private static readonly PlatformLimits QuestLimits = new PlatformLimits
    {
        triangles = new[] { 7500, 10000, 15000, 20000 },
        textures = new[] { 10, 18, 25, 40 },
        skinned = new[] { 1, 1, 2, 2 },
        basic = new[] { 1, 1, 2, 2 },
        materials = new[] { 1, 1, 2, 4 },
        bones = new[] { 75, 90, 150, 150 },
        physBones = new[] { 0, 4, 6, 8 },
        contacts = new[] { 2, 4, 8, 16 }
    };

    // ---------------------------------------------------------
    // WINDOW
    // ---------------------------------------------------------

    [MenuItem("Tools/VRChat/Avatar Upload Prep")]
    public static void OpenWindow()
    {
        AvatarUploadPrepWindow window =
            GetWindow<AvatarUploadPrepWindow>(
                "Avatar Upload Prep");

        window.minSize = new Vector2(470, 650);
        window.Show();
    }

    private void OnGUI()
    {
        EditorGUILayout.Space(8);

        EditorGUILayout.LabelField(
            "VRChat Avatar Upload Prep",
            EditorStyles.boldLabel);

        EditorGUILayout.HelpBox(
            "Check your avatar before uploading. Scan its contents, " +
            "choose optional optimizations, review the changes, " +
            "and apply only what you want.",
            MessageType.Info);

        EditorGUILayout.Space(8);

        DrawAvatarSelector();

        if (avatarRoot == null)
            return;

        DrawScanSection();

        if (scanned)
        {
            EditorGUILayout.Space(8);
            DrawStatistics();

            EditorGUILayout.Space(12);
            DrawOptions();

            EditorGUILayout.Space(12);
            DrawPreviewControls();

            EditorGUILayout.Space(8);
            DrawLogSection();
        }
    }

    private void DrawAvatarSelector()
    {
        EditorGUILayout.LabelField(
            "1. Select Your Avatar",
            EditorStyles.boldLabel);

        GameObject newRoot = (GameObject)EditorGUILayout.ObjectField(
            new GUIContent(
                "Avatar Root",
                "Drag the main object of your avatar hierarchy here."),
            avatarRoot,
            typeof(GameObject),
            true);

        if (newRoot != avatarRoot)
        {
            avatarRoot = newRoot;
            ResetScan();
        }

        EditorGUILayout.HelpBox(
            "Drag your avatar's main GameObject from the Hierarchy " +
            "into this box. Include all objects that belong to the avatar.",
            MessageType.None);
    }

    private void DrawScanSection()
    {
        EditorGUILayout.LabelField(
            "2. Avatar Scan",
            EditorStyles.boldLabel);

        if (GUILayout.Button("Scan Avatar", GUILayout.Height(32)))
            ScanAvatar();

        if (scanned && stats != null)
        {
            EditorGUILayout.LabelField(
                "Last scan: " + DateTime.Now.ToString("HH:mm:ss"),
                EditorStyles.miniLabel);
        }
    }

    // ---------------------------------------------------------
    // SCANNING
    // ---------------------------------------------------------

    private void ScanAvatar()
    {
        ResetScan();

        if (avatarRoot == null)
            return;

        stats = new AvatarStats();

        MeshFilter[] filters =
            avatarRoot.GetComponentsInChildren<MeshFilter>(true);

        SkinnedMeshRenderer[] skinned =
            avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true);

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (MeshFilter filter in filters)
        {
            if (filter.sharedMesh == null)
                continue;

            stats.basicMeshes++;
            AddMeshStats(filter.sharedMesh);
        }

        foreach (SkinnedMeshRenderer renderer in skinned)
        {
            if (renderer.sharedMesh == null)
                continue;

            stats.skinnedMeshes++;
            AddMeshStats(renderer.sharedMesh);

            foreach (Transform bone in renderer.bones)
            {
                if (bone != null)
                    stats.usedBones.Add(bone);
            }
        }

        stats.bones = stats.usedBones.Count;

        foreach (Renderer renderer in renderers)
        {
            stats.materialSlots +=
                renderer.sharedMaterials.Length;
        }

        stats.blendShapes = skinned
            .Where(r => r.sharedMesh != null)
            .Sum(r => r.sharedMesh.blendShapeCount);

        ScanTextures();
        ScanSdkComponents();

        report.Add("Avatar: " + avatarRoot.name);
        report.Add("Triangles: " + stats.triangles);
        report.Add("Material slots: " + stats.materialSlots);
        report.Add("Skinned meshes: " + stats.skinnedMeshes);
        report.Add("Basic meshes: " + stats.basicMeshes);
        report.Add("Bones: " + stats.bones);
        report.Add("Blend shapes: " + stats.blendShapes);
        report.Add("Texture memory estimate: " +
                   FormatBytes(stats.textureBytes));
        report.Add("PhysBones: " + stats.physBones);
        report.Add("PhysBone colliders: " +
                   stats.physBoneColliders);
        report.Add("Contacts: " + stats.contacts);

        scanned = true;
    }

    private void AddMeshStats(Mesh mesh)
    {
        if (mesh == null)
            return;

        for (int i = 0; i < mesh.subMeshCount; i++)
        {
            try
            {
                stats.triangles +=
                    (int)mesh.GetIndexCount(i) / 3;
            }
            catch
            {
                // Ignore invalid or unreadable mesh data.
            }
        }

        string path = AssetDatabase.GetAssetPath(mesh);

        if (!string.IsNullOrEmpty(path))
        {
            ModelImporter importer =
                AssetImporter.GetAtPath(path) as ModelImporter;

            if (importer != null && !importer.isReadable)
                stats.hasReadWriteDisabled = true;
        }
    }

    private void ScanTextures()
    {
        HashSet<Texture> found = new HashSet<Texture>();

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            foreach (Material material in renderer.sharedMaterials)
            {
                if (material == null)
                    continue;

                Shader shader = material.shader;
                if (shader == null)
                    continue;

                int propertyCount =
                    shader.GetPropertyCount();

                for (int i = 0; i < propertyCount; i++)
                {
                    if (shader.GetPropertyType(i) !=
                        UnityEngine.Rendering.ShaderPropertyType.Texture)
                        continue;

                    string property =
                        shader.GetPropertyName(i);

                    Texture texture =
                        material.GetTexture(property);

                    if (texture != null)
                        found.Add(texture);
                }
            }
        }

        stats.textureCount = found.Count;

        foreach (Texture texture in found)
        {
            int width = Mathf.Max(1, texture.width);
            int height = Mathf.Max(1, texture.height);

            string path = AssetDatabase.GetAssetPath(texture);
            TextureImporter importer =
                AssetImporter.GetAtPath(path) as TextureImporter;

            if (importer != null)
            {
                width = Mathf.Min(width, importer.maxTextureSize);
                height = Mathf.Min(height, importer.maxTextureSize);
            }

            // Estimate RGBA32 storage with a full mip chain.
            // This is an estimate, not the GPU's actual allocation.
            long bytes = (long)width * height * 4;

            if (importer == null || importer.mipmapEnabled)
                bytes = (long)(bytes * 1.333333);

            stats.textureBytes += bytes;
        }
    }

    // ---------------------------------------------------------
    // OPTIONAL VRCHAT SDK SCANNING
    // ---------------------------------------------------------

    private void ScanSdkComponents()
    {
        Component[] components =
            avatarRoot.GetComponentsInChildren<Component>(true);

        foreach (Component component in components)
        {
            if (component == null)
                continue;

            string fullName =
                component.GetType().FullName ?? "";

            if (fullName.IndexOf("VRC", StringComparison.OrdinalIgnoreCase) < 0)
                continue;

            if (fullName.IndexOf("PhysBoneCollider",
                    StringComparison.OrdinalIgnoreCase) >= 0)
            {
                stats.hasSdk = true;
                stats.physBoneColliders++;
            }
            else if (fullName.IndexOf("PhysBone",
                         StringComparison.OrdinalIgnoreCase) >= 0)
            {
                stats.hasSdk = true;
                stats.physBones++;
            }
            else if (fullName.IndexOf("Contact",
                         StringComparison.OrdinalIgnoreCase) >= 0 &&
                     (fullName.IndexOf("Sender",
                          StringComparison.OrdinalIgnoreCase) >= 0 ||
                      fullName.IndexOf("Receiver",
                          StringComparison.OrdinalIgnoreCase) >= 0))
            {
                stats.hasSdk = true;
                stats.contacts++;
            }
        }
    }

    // ---------------------------------------------------------
    // PERFORMANCE RANK
    // ---------------------------------------------------------

    private PerformanceRank CalculateRank(PlatformLimits limits)
    {
        if (stats == null)
            return PerformanceRank.VeryPoor;

        if (stats.hasReadWriteDisabled)
            return PerformanceRank.VeryPoor;

        int rank = 0;

        rank = Mathf.Max(rank,
            GetRank(stats.triangles, limits.triangles));

        rank = Mathf.Max(rank,
            GetRank((int)(stats.textureBytes / (1024f * 1024f)),
                limits.textures));

        rank = Mathf.Max(rank,
            GetRank(stats.skinnedMeshes, limits.skinned));

        rank = Mathf.Max(rank,
            GetRank(stats.basicMeshes, limits.basic));

        rank = Mathf.Max(rank,
            GetRank(stats.materialSlots, limits.materials));

        rank = Mathf.Max(rank,
            GetRank(stats.bones, limits.bones));

        if (stats.hasSdk)
        {
            rank = Mathf.Max(rank,
                GetRank(stats.physBones, limits.physBones));

            rank = Mathf.Max(rank,
                GetRank(stats.contacts, limits.contacts));
        }

        return (PerformanceRank)Mathf.Clamp(rank, 0, 4);
    }

    private int GetRank(int value, int[] limits)
    {
        for (int i = 0; i < limits.Length; i++)
        {
            if (value <= limits[i])
                return i;
        }

        return 4;
    }

    private string FormatRank(PerformanceRank rank)
    {
        return rank.ToString().Replace("VeryPoor", "Very Poor");
    }

    // ---------------------------------------------------------
    // STATISTICS DISPLAY
    // ---------------------------------------------------------

    private void DrawStatistics()
    {
        EditorGUILayout.LabelField(
            "3. Avatar Statistics",
            EditorStyles.boldLabel);

        scroll = EditorGUILayout.BeginScrollView(
            scroll, GUILayout.Height(235));

        DrawStat("Triangles", stats.triangles.ToString());
        DrawStat("Material slots", stats.materialSlots.ToString());
        DrawStat("Skinned meshes", stats.skinnedMeshes.ToString());
        DrawStat("Basic meshes", stats.basicMeshes.ToString());
        DrawStat("Bones", stats.bones.ToString());
        DrawStat("Blend shapes", stats.blendShapes.ToString());
        DrawStat("Textures", stats.textureCount.ToString());
        DrawStat("Estimated texture memory",
            FormatBytes(stats.textureBytes));

        if (stats.hasSdk)
        {
            DrawStat("VRChat SDK", "Detected");
            DrawStat("PhysBones", stats.physBones.ToString());
            DrawStat("PhysBone colliders",
                stats.physBoneColliders.ToString());
            DrawStat("Contacts", stats.contacts.ToString());
        }
        else
        {
            DrawStat("VRChat SDK", "Not detected");
        }

        EditorGUILayout.EndScrollView();

        EditorGUILayout.Space(5);

        EditorGUILayout.LabelField(
            "Estimated Performance Ranking",
            EditorStyles.boldLabel);

        EditorGUILayout.HelpBox(
            "These are estimates based on the metrics this tool scans. " +
            "VRChat evaluates additional metrics, so its SDK's final " +
            "ranking may differ.",
            MessageType.Info);

        if (stats.hasReadWriteDisabled)
        {
            EditorGUILayout.HelpBox(
                "At least one mesh has Read/Write disabled. " +
                "VRChat's published performance rules classify this " +
                "as Very Poor until corrected.",
                MessageType.Warning);
        }

        DrawRank("PC", CalculateRank(PcLimits));
        DrawRank("Quest / Android",
            CalculateRank(QuestLimits));
    }

    private void DrawStat(string label, string value)
    {
        EditorGUILayout.BeginHorizontal();
        EditorGUILayout.LabelField(label);
        EditorGUILayout.LabelField(
            value, EditorStyles.boldLabel,
            GUILayout.Width(120));
        EditorGUILayout.EndHorizontal();
    }

    private void DrawRank(string platform, PerformanceRank rank)
    {
        EditorGUILayout.BeginHorizontal(
            EditorStyles.helpBox);

        EditorGUILayout.LabelField(platform);

        EditorGUILayout.LabelField(
            FormatRank(rank),
            EditorStyles.boldLabel,
            GUILayout.Width(110));

        EditorGUILayout.EndHorizontal();
    }

    // ---------------------------------------------------------
    // OPTIONS UI
    // ---------------------------------------------------------

    private void DrawOptions()
    {
        EditorGUILayout.LabelField(
            "4. Optimization Options",
            EditorStyles.boldLabel);

        EditorGUILayout.HelpBox(
            "Each option is independent. Enable only the changes " +
            "you want. Review the preview before applying.",
            MessageType.Info);

        options.textureSettings = EditorGUILayout.BeginFoldoutHeaderGroup(
            options.textureSettings, "Texture Import Settings");

        if (options.textureSettings)
        {
            EditorGUILayout.HelpBox(
                "Reduce imported texture sizes and adjust compression. " +
                "This can lower memory use, but may reduce visual quality.",
                MessageType.None);

            options.characterMaxSize = EditorGUILayout.IntPopup(
                new GUIContent("Character Textures",
                    "Maximum imported size for regular color textures."),
                options.characterMaxSize,
                new[] { "512", "1024", "2048", "4096" },
                new[] { 512, 1024, 2048, 4096 });

            options.normalMaxSize = EditorGUILayout.IntPopup(
                new GUIContent("Normal Maps",
                    "Maximum imported size for surface-detail maps."),
                options.normalMaxSize,
                new[] { "512", "1024", "2048", "4096" },
                new[] { 512, 1024, 2048, 4096 });

            options.maskMaxSize = EditorGUILayout.IntPopup(
                new GUIContent("Mask Maps",
                    "Maximum imported size for mask and packed data maps."),
                options.maskMaxSize,
                new[] { "512", "1024", "2048", "4096" },
                new[] { 512, 1024, 2048, 4096 });

            options.otherMaxSize = EditorGUILayout.IntPopup(
                new GUIContent("Other Textures",
                    "Maximum imported size for remaining texture types."),
                options.otherMaxSize,
                new[] { "512", "1024", "2048", "4096" },
                new[] { 512, 1024, 2048, 4096 });

            options.compression =
                (TextureImporterCompression)EditorGUILayout.EnumPopup(
                    new GUIContent("Compression",
                        "Compressed textures use less storage and memory. " +
                        "Some visual quality may be lost."),
                    options.compression);

            options.mipmapStreaming = EditorGUILayout.Toggle(
                new GUIContent("Mipmap Streaming",
                    "Allows Unity to load texture mip levels based on " +
                    "camera demand, where supported."),
                options.mipmapStreaming);
        }

        EditorGUILayout.EndFoldoutHeaderGroup();

        EditorGUILayout.Space(4);

        options.meshSettings = EditorGUILayout.BeginFoldoutHeaderGroup(
            options.meshSettings, "Mesh Import Settings");

        if (options.meshSettings)
        {
            EditorGUILayout.HelpBox(
                "These settings affect imported model meshes. " +
                "Read/Write uses additional memory. VRChat requires " +
                "readable meshes for avatar performance ranking.",
                MessageType.None);

            options.readWrite = EditorGUILayout.Toggle(
                new GUIContent("Read/Write Enabled",
                    "Keep a CPU-accessible copy of the mesh. " +
                    "Enable this for VRChat avatar compatibility."),
                options.readWrite);

            options.meshCompression =
                (ModelImporterMeshCompression)EditorGUILayout.EnumPopup(
                    new GUIContent("Mesh Compression",
                        "Compresses mesh data. Higher compression " +
                        "can slightly affect model quality."),
                    options.meshCompression);
        }

        EditorGUILayout.EndFoldoutHeaderGroup();

        EditorGUILayout.Space(4);

        options.rendererSettings = EditorGUILayout.BeginFoldoutHeaderGroup(
            options.rendererSettings, "Renderer Settings");

        if (options.rendererSettings)
        {
            EditorGUILayout.HelpBox(
                "These settings affect how the avatar is rendered. " +
                "Disabling shadows can improve performance.",
                MessageType.None);

            options.castShadows = EditorGUILayout.Toggle(
                new GUIContent("Cast Shadows",
                    "Allow this avatar to cast shadows."),
                options.castShadows);

            options.receiveShadows = EditorGUILayout.Toggle(
                new GUIContent("Receive Shadows",
                    "Allow this avatar to receive shadows."),
                options.receiveShadows);

            options.lightProbes =
                (LightProbeUsage)EditorGUILayout.EnumPopup(
                    new GUIContent("Light Probes",
                        "Controls how the avatar receives baked " +
                        "lighting from its surroundings."),
                    options.lightProbes);

            options.updateWhenOffscreen = EditorGUILayout.Toggle(
                new GUIContent("Update When Offscreen",
                    "Keep skinned meshes updating while outside the " +
                    "camera view. Usually unnecessary for avatars."),
                options.updateWhenOffscreen);
        }

        EditorGUILayout.EndFoldoutHeaderGroup();

        EditorGUILayout.Space(4);

        options.animatorSettings = EditorGUILayout.BeginFoldoutHeaderGroup(
            options.animatorSettings, "Animator Settings");

        if (options.animatorSettings)
        {
            EditorGUILayout.HelpBox(
                "Controls how Unity handles animations when the avatar " +
                "is outside the camera view.",
                MessageType.None);

            options.animatorCulling =
                (AnimatorCullingMode)EditorGUILayout.EnumPopup(
                    new GUIContent("Offscreen Animation",
                        "Always Animate keeps animations running. " +
                        "Cull Update Transforms stops transform updates " +
                        "when the avatar is not visible."),
                    options.animatorCulling);
        }

        EditorGUILayout.EndFoldoutHeaderGroup();

        EditorGUILayout.Space(4);

        options.removeUnusedBlendShapes = EditorGUILayout.ToggleLeft(
            new GUIContent("Remove Unused Blend Shapes",
                "Remove blend shapes that are not referenced by " +
                "animation clips found under the avatar."),
            options.removeUnusedBlendShapes);

        EditorGUILayout.HelpBox(
            "Unused blend shapes may be required by VRChat facial " +
            "tracking, expressions, or external systems. Check before " +
            "enabling this option.",
            MessageType.Warning);

        options.removeUnusedBones = EditorGUILayout.ToggleLeft(
            new GUIContent("Remove Unused Mesh Bones",
                "Remove unused entries from skinned mesh bone arrays " +
                "and remap the mesh weights."),
            options.removeUnusedBones);

        EditorGUILayout.HelpBox(
            "Only bones not referenced by any vertex weight are " +
            "considered removable. This does not delete the avatar's " +
            "Transform hierarchy.",
            MessageType.Warning);
    }

    // ---------------------------------------------------------
    // PREVIEW AND CHANGE PLANNING
    // ---------------------------------------------------------

    private void DrawPreviewControls()
    {
        EditorGUILayout.LabelField(
            "5. Review and Apply",
            EditorStyles.boldLabel);

        if (GUILayout.Button("Build Change Preview"))
            BuildPreview();

        if (previewReady)
        {
            EditorGUILayout.HelpBox(
                "Nothing has been changed yet. Review the list below.",
                MessageType.Info);

            previewScroll = EditorGUILayout.BeginScrollView(
                previewScroll, GUILayout.Height(180));

            foreach (string item in preview)
                EditorGUILayout.LabelField("• " + item);

            EditorGUILayout.EndScrollView();

            GUI.enabled = changes.Count > 0;

            if (GUILayout.Button(
                    "Apply Changes",
                    GUILayout.Height(35)))
            {
                ApplyChanges();
            }

            GUI.enabled = true;
        }
    }

    private void BuildPreview()
    {
        preview.Clear();
        changes.Clear();
        previewReady = false;

        if (avatarRoot == null)
            return;

        if (options.textureSettings)
            PlanTextureChanges();

        if (options.meshSettings)
            PlanMeshChanges();

        if (options.rendererSettings)
            PlanRendererChanges();

        if (options.animatorSettings)
            PlanAnimatorChanges();

        if (options.removeUnusedBlendShapes)
            PlanBlendShapeChanges();

        if (options.removeUnusedBones)
            PlanBoneChanges();

        if (preview.Count == 0)
            preview.Add("No changes selected or no applicable changes found.");

        previewReady = true;
    }

    // ---------------------------------------------------------
    // TEXTURE PLANNING
    // ---------------------------------------------------------

    private void PlanTextureChanges()
    {
        HashSet<Texture> textures = GetAvatarTextures();

        foreach (Texture texture in textures)
        {
            string path = AssetDatabase.GetAssetPath(texture);

            TextureImporter importer =
                AssetImporter.GetAtPath(path) as TextureImporter;

            if (importer == null)
                continue;

            int maxSize = GetTextureMaxSize(importer);

            TextureImporterSettings settings =
                new TextureImporterSettings();

            importer.ReadTextureSettings(settings);

            bool sizeChanged =
                importer.maxTextureSize != maxSize;

            bool compressionChanged =
                importer.textureCompression != options.compression;

            bool streamingChanged =
                importer.streamingMipmaps != options.mipmapStreaming;

            if (!sizeChanged && !compressionChanged &&
                !streamingChanged)
                continue;

            string description =
                "Texture: " + texture.name +
                " | Max size: " + maxSize +
                " | Compression: " + options.compression +
                " | Mipmap streaming: " + options.mipmapStreaming;

            preview.Add(description);

            changes.Add(() =>
            {
                TextureImporter current =
                    AssetImporter.GetAtPath(path) as TextureImporter;

                if (current == null)
                    return;

                current.maxTextureSize = maxSize;
                current.textureCompression = options.compression;
                current.streamingMipmaps = options.mipmapStreaming;
                current.SaveAndReimport();
            });
        }
    }

    private HashSet<Texture> GetAvatarTextures()
    {
        HashSet<Texture> textures = new HashSet<Texture>();

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            foreach (Material material in renderer.sharedMaterials)
            {
                if (material == null || material.shader == null)
                    continue;

                for (int i = 0;
                     i < material.shader.GetPropertyCount(); i++)
                {
                    if (material.shader.GetPropertyType(i) !=
                        UnityEngine.Rendering.ShaderPropertyType.Texture)
                        continue;

                    Texture texture = material.GetTexture(
                        material.shader.GetPropertyName(i));

                    if (texture != null)
                        textures.Add(texture);
                }
            }
        }

        return textures;
    }

    private int GetTextureMaxSize(TextureImporter importer)
    {
        if (importer.textureType == TextureImporterType.NormalMap)
            return options.normalMaxSize;

        string name = importer.name.ToLowerInvariant();

        if (name.Contains("mask") || name.Contains("metallic") ||
            name.Contains("roughness") || name.Contains("ao"))
            return options.maskMaxSize;

        if (importer.textureType == TextureImporterType.Default ||
            importer.textureType == TextureImporterType.Sprite)
            return options.characterMaxSize;

        return options.otherMaxSize;
    }

    // ---------------------------------------------------------
    // MESH IMPORT PLANNING
    // ---------------------------------------------------------

    private void PlanMeshChanges()
    {
        string[] paths = GetAvatarAssetPaths();

        foreach (string path in paths)
        {
            ModelImporter importer =
                AssetImporter.GetAtPath(path) as ModelImporter;

            if (importer == null)
                continue;

            bool readChanged =
                importer.isReadable != options.readWrite;

            bool compressionChanged =
                importer.meshCompression != options.meshCompression;

            if (!readChanged && !compressionChanged)
                continue;

            preview.Add(
                "Model: " + Path.GetFileName(path) +
                " | Read/Write: " + options.readWrite +
                " | Compression: " + options.meshCompression);

            changes.Add(() =>
            {
                ModelImporter current =
                    AssetImporter.GetAtPath(path) as ModelImporter;

                if (current == null)
                    return;

                current.isReadable = options.readWrite;
                current.meshCompression = options.meshCompression;
                current.SaveAndReimport();
            });
        }
    }

    private string[] GetAvatarAssetPaths()
    {
        HashSet<string> paths = new HashSet<string>();

        MeshFilter[] filters =
            avatarRoot.GetComponentsInChildren<MeshFilter>(true);

        SkinnedMeshRenderer[] skinned =
            avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true);

        foreach (MeshFilter filter in filters)
        {
            if (filter.sharedMesh == null)
                continue;

            string path =
                AssetDatabase.GetAssetPath(filter.sharedMesh);

            if (!string.IsNullOrEmpty(path))
                paths.Add(path);
        }

        foreach (SkinnedMeshRenderer renderer in skinned)
        {
            if (renderer.sharedMesh == null)
                continue;

            string path =
                AssetDatabase.GetAssetPath(renderer.sharedMesh);

            if (!string.IsNullOrEmpty(path))
                paths.Add(path);
        }

        return paths.ToArray();
    }

    // ---------------------------------------------------------
    // RENDERER PLANNING
    // ---------------------------------------------------------

    private void PlanRendererChanges()
    {
        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            bool shadowsChanged =
                renderer.shadowCastingMode !=
                    (options.castShadows
                        ? UnityEngine.Rendering.ShadowCastingMode.On
                        : UnityEngine.Rendering.ShadowCastingMode.Off) ||
                renderer.receiveShadows != options.receiveShadows;

            bool probeChanged =
                renderer.lightProbeUsage != options.lightProbes;

            bool offscreenChanged = false;

            SkinnedMeshRenderer skinned =
                renderer as SkinnedMeshRenderer;

            if (skinned != null)
                offscreenChanged =
                    skinned.updateWhenOffscreen !=
                    options.updateWhenOffscreen;

            if (!shadowsChanged && !probeChanged &&
                !offscreenChanged)
                continue;

            preview.Add("Renderer: " + renderer.name);

            Renderer target = renderer;

            changes.Add(() =>
            {
                Undo.RecordObject(target, "Optimize Avatar Renderer");

                target.shadowCastingMode = options.castShadows
                    ? UnityEngine.Rendering.ShadowCastingMode.On
                    : UnityEngine.Rendering.ShadowCastingMode.Off;

                target.receiveShadows = options.receiveShadows;
                target.lightProbeUsage = options.lightProbes;

                SkinnedMeshRenderer meshRenderer =
                    target as SkinnedMeshRenderer;

                if (meshRenderer != null)
                    meshRenderer.updateWhenOffscreen =
                        options.updateWhenOffscreen;

                EditorUtility.SetDirty(target);
            });
        }
    }

    // ---------------------------------------------------------
    // ANIMATOR PLANNING
    // ---------------------------------------------------------

    private void PlanAnimatorChanges()
    {
        Animator[] animators =
            avatarRoot.GetComponentsInChildren<Animator>(true);

        foreach (Animator animator in animators)
        {
            if (animator.cullingMode == options.animatorCulling)
                continue;

            preview.Add(
                "Animator: " + animator.name +
                " | Offscreen mode: " + options.animatorCulling);

            Animator target = animator;

            changes.Add(() =>
            {
                Undo.RecordObject(target, "Optimize Avatar Animator");
                target.cullingMode = options.animatorCulling;
                EditorUtility.SetDirty(target);
            });
        }
    }

    // ---------------------------------------------------------
    // UNUSED BLEND SHAPE PLANNING
    // ---------------------------------------------------------

    private void PlanBlendShapeChanges()
    {
        HashSet<string> animatedShapes =
            GetAnimatedBlendShapeNames();

        SkinnedMeshRenderer[] renderers =
            avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true);

        foreach (SkinnedMeshRenderer renderer in renderers)
        {
            Mesh source = renderer.sharedMesh;

            if (source == null || source.blendShapeCount == 0)
                continue;

            List<int> unused = new List<int>();

            for (int i = 0; i < source.blendShapeCount; i++)
            {
                string shape = source.GetBlendShapeName(i);

                if (!animatedShapes.Contains(shape))
                    unused.Add(i);
            }

            if (unused.Count == 0)
                continue;

            preview.Add(
                "Blend shapes: " + renderer.name +
                " | Remove " + unused.Count +
                " unused shape(s)");

            SkinnedMeshRenderer target = renderer;

            changes.Add(() =>
            {
                Mesh copy = Instantiate(source);
                copy.name = source.name + "_Optimized";

                // Rebuild blend shapes while excluding unused ones.
                Mesh rebuilt = RebuildBlendShapes(copy, unused);

                if (rebuilt == null)
                {
                    DestroyImmediate(copy);
                    return;
                }

                rebuilt.name = source.name + "_Optimized";
                Undo.RegisterCreatedObjectUndo(
                    rebuilt, "Remove Unused Blend Shapes");

                Undo.RecordObject(target,
                    "Remove Unused Blend Shapes");

                target.sharedMesh = rebuilt;
                EditorUtility.SetDirty(target);

                DestroyImmediate(copy);
            });
        }
    }

    private HashSet<string> GetAnimatedBlendShapeNames()
    {
        HashSet<string> names = new HashSet<string>();

        Animator[] animators =
            avatarRoot.GetComponentsInChildren<Animator>(true);

        foreach (Animator animator in animators)
        {
            AnimatorController controller =
                animator.runtimeAnimatorController as AnimatorController;

            if (controller == null)
                continue;

            foreach (AnimationClip clip in controller.animationClips)
            {
                foreach (EditorCurveBinding binding in
                         AnimationUtility.GetCurveBindings(clip))
                {
                    if (binding.propertyName.StartsWith("blendShape."))
                    {
                        names.Add(
                            binding.propertyName.Substring(
                                "blendShape.".Length));
                    }
                }
            }
        }

        Animation[] legacy =
            avatarRoot.GetComponentsInChildren<Animation>(true);

        foreach (Animation animation in legacy)
        {
            foreach (AnimationState state in animation)
            {
                if (state.clip == null)
                    continue;

                foreach (EditorCurveBinding binding in
                         AnimationUtility.GetCurveBindings(state.clip))
                {
                    if (binding.propertyName.StartsWith("blendShape."))
                    {
                        names.Add(
                            binding.propertyName.Substring(
                                "blendShape.".Length));
                    }
                }
            }
        }

        return names;
    }

    private Mesh RebuildBlendShapes(Mesh source,
        List<int> removeIndices)
    {
        try
        {
            Mesh rebuilt = Instantiate(source);
            rebuilt.ClearBlendShapes();

            Vector3[] vertices = source.vertices;
            Vector3[] normals = source.normals;
            Vector3[] tangents = source.tangents
                .Select(t => (Vector3)t).ToArray();

            for (int i = 0; i < source.blendShapeCount; i++)
            {
                if (removeIndices.Contains(i))
                    continue;

                int frameCount =
                    source.GetBlendShapeFrameCount(i);

                for (int frame = 0; frame < frameCount; frame++)
                {
                    Vector3[] deltaVertices =
                        new Vector3[source.vertexCount];

                    Vector3[] deltaNormals =
                        new Vector3[source.vertexCount];

                    Vector3[] deltaTangents =
                        new Vector3[source.vertexCount];

                    source.GetBlendShapeFrameVertices(
                        i, frame,
                        deltaVertices,
                        deltaNormals,
                        deltaTangents);

                    rebuilt.AddBlendShapeFrame(
                        source.GetBlendShapeName(i),
                        source.GetBlendShapeFrameWeight(i, frame),
                        deltaVertices,
                        deltaNormals,
                        deltaTangents);
                }
            }

            return rebuilt;
        }
        catch (Exception exception)
        {
            Debug.LogWarning(
                "Could not rebuild blend shapes: " + exception.Message);
            return null;
        }
    }

    // ---------------------------------------------------------
    // UNUSED BONE PLANNING
    // ---------------------------------------------------------

    private void PlanBoneChanges()
    {
        SkinnedMeshRenderer[] renderers =
            avatarRoot.GetComponentsInChildren<SkinnedMeshRenderer>(true);

        foreach (SkinnedMeshRenderer renderer in renderers)
        {
            Mesh source = renderer.sharedMesh;

            if (source == null || renderer.bones == null ||
                renderer.bones.Length == 0)
                continue;

            BoneWeight[] weights;

            try
            {
                weights = source.boneWeights;
            }
            catch
            {
                continue;
            }

            HashSet<int> usedIndices = new HashSet<int>();

            foreach (BoneWeight weight in weights)
            {
                if (weight.weight0 > 0) usedIndices.Add(weight.boneIndex0);
                if (weight.weight1 > 0) usedIndices.Add(weight.boneIndex1);
                if (weight.weight2 > 0) usedIndices.Add(weight.boneIndex2);
                if (weight.weight3 > 0) usedIndices.Add(weight.boneIndex3);
            }

            Transform[] originalBones = renderer.bones;

            List<int> retained = new List<int>();

            for (int i = 0; i < originalBones.Length; i++)
            {
                if (usedIndices.Contains(i))
                    retained.Add(i);
            }

            if (retained.Count == originalBones.Length)
                continue;

            preview.Add(
                "Mesh bones: " + renderer.name +
                " | Remove " +
                (originalBones.Length - retained.Count) +
                " unused bone reference(s)");

            SkinnedMeshRenderer target = renderer;

            changes.Add(() =>
            {
                ApplyBoneReduction(target, source, retained);
            });
        }
    }

    private void ApplyBoneReduction(
        SkinnedMeshRenderer renderer,
        Mesh source,
        List<int> retained)
    {
        if (renderer == null || source == null)
            return;

        try
        {
            Transform[] oldBones = renderer.bones;
            Mesh copy = Instantiate(source);
            copy.name = source.name + "_Optimized";

            BoneWeight[] oldWeights = source.boneWeights;
            BoneWeight[] newWeights = new BoneWeight[oldWeights.Length];

            int[] remap = new int[oldBones.Length];

            for (int i = 0; i < remap.Length; i++)
                remap[i] = -1;

            for (int i = 0; i < retained.Count; i++)
                remap[retained[i]] = i;

            for (int i = 0; i < oldWeights.Length; i++)
            {
                BoneWeight old = oldWeights[i];
                BoneWeight nw = old;

                nw.boneIndex0 = RemapBone(old.boneIndex0, remap);
                nw.boneIndex1 = RemapBone(old.boneIndex1, remap);
                nw.boneIndex2 = RemapBone(old.boneIndex2, remap);
                nw.boneIndex3 = RemapBone(old.boneIndex3, remap);

                newWeights[i] = nw;
            }

            Matrix4x4[] oldBindposes = source.bindposes;
            Matrix4x4[] newBindposes = retained
                .Where(i => i < oldBindposes.Length)
                .Select(i => oldBindposes[i])
                .ToArray();

            copy.boneWeights = newWeights;
            copy.bindposes = newBindposes;

            Transform[] newBones = retained
                .Where(i => i < oldBones.Length)
                .Select(i => oldBones[i])
                .ToArray();

            Undo.RegisterCreatedObjectUndo(
                copy, "Remove Unused Mesh Bones");

            Undo.RecordObject(renderer, "Remove Unused Mesh Bones");

            renderer.sharedMesh = copy;
            renderer.bones = newBones;

            EditorUtility.SetDirty(renderer);
        }
        catch (Exception exception)
        {
            Debug.LogWarning(
                "Bone optimization failed on " + renderer.name +
                ": " + exception.Message);
        }
    }

    private int RemapBone(int index, int[] remap)
    {
        if (index < 0 || index >= remap.Length)
            return 0;

        return remap[index] < 0 ? 0 : remap[index];
    }

    // ---------------------------------------------------------
    // APPLY / UNDO / LOGGING
    // ---------------------------------------------------------

    private void ApplyChanges()
    {
        if (!previewReady || changes.Count == 0)
            return;

        if (!EditorUtility.DisplayDialog(
                "Apply Avatar Optimizations",
                "Apply " + changes.Count +
                " planned changes to this avatar?\n\n" +
                "Some imported asset changes may require a manual " +
                "reimport or restoration if Unity cannot undo them.",
                "Apply Changes",
                "Cancel"))
            return;

        string timestamp =
            DateTime.Now.ToString("yyyy-MM-dd_HH-mm-ss");

        StringBuilder log = new StringBuilder();

        log.AppendLine("VRChat Avatar Upload Prep");
        log.AppendLine("Avatar: " + avatarRoot.name);
        log.AppendLine("Date: " + DateTime.Now);
        log.AppendLine("--------------------------------");

        Undo.IncrementCurrentGroup();
        int undoGroup = Undo.GetCurrentGroup();
        Undo.SetCurrentGroupName("Avatar Upload Preparation");

        int successful = 0;

        for (int i = 0; i < changes.Count; i++)
        {
            try
            {
                changes[i].Invoke();
                successful++;

                log.AppendLine("[APPLIED] " + preview[i]);
            }
            catch (Exception exception)
            {
                log.AppendLine("[FAILED] " + preview[i]);
                log.AppendLine(exception.ToString());

                Debug.LogException(exception);
            }
        }

        Undo.CollapseUndoOperations(undoGroup);

        log.AppendLine("--------------------------------");
        log.AppendLine("Successful operations: " + successful);
        log.AppendLine("Planned operations: " + changes.Count);

        string folder = "Assets/AvatarUploadPrepLogs";

        if (!AssetDatabase.IsValidFolder(folder))
        {
            if (!AssetDatabase.IsValidFolder("Assets"))
                return;

            AssetDatabase.CreateFolder(
                "Assets", "AvatarUploadPrepLogs");
        }

        lastLogPath = folder + "/" +
            avatarRoot.name + "_" + timestamp + ".txt";

        File.WriteAllText(
            lastLogPath, log.ToString(), Encoding.UTF8);

        AssetDatabase.Refresh();

        EditorUtility.DisplayDialog(
            "Optimization Complete",
            successful + " operation(s) processed.\n\n" +
            "Log saved to:\n" + lastLogPath,
            "OK");

        previewReady = false;
        changes.Clear();
        preview.Clear();

        ScanAvatar();
    }

    private void DrawLogSection()
    {
        EditorGUILayout.LabelField(
            "6. Change Log",
            EditorStyles.boldLabel);

        EditorGUILayout.HelpBox(
            "A text report is saved in Assets/AvatarUploadPrepLogs " +
            "after applying changes.",
            MessageType.None);

        if (!string.IsNullOrEmpty(lastLogPath))
        {
            EditorGUILayout.SelectableLabel(
                lastLogPath,
                EditorStyles.textField,
                GUILayout.Height(20));

            if (GUILayout.Button("Select Log File"))
            {
                UnityEngine.Object asset =
                    AssetDatabase.LoadAssetAtPath<UnityEngine.Object>(
                        lastLogPath);

                if (asset != null)
                    EditorGUIUtility.PingObject(asset);
            }
        }

        EditorGUILayout.HelpBox(
            "Undo: Use Edit > Undo immediately after applying " +
            "changes. Imported texture and model reimports may not " +
            "be fully reversible through Unity's Undo system.",
            MessageType.Info);
    }

    private void ResetScan()
    {
        scanned = false;
        previewReady = false;
        stats = null;
        report.Clear();
        preview.Clear();
        changes.Clear();
    }

    private string FormatBytes(long bytes)
    {
        return (bytes / (1024f * 1024f)).ToString("F2") + " MB";
    }
}
