// VRChatAvatarReady.cs
// Unity 2022.3
// Place in Assets/Editor/
//
// Uses Unity APIs only.
// VRChat SDK components are discovered through reflection.
//
// IMPORTANT:
// - Always back up your avatar before optimization.
// - Importer changes can affect other assets sharing the same source.
// - Unused bones and blend shapes are reported, not automatically deleted.
// - Performance ranks are estimates, not official SDK results.

using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Reflection;

using UnityEngine;
using UnityEditor;
using UnityEditor.Animations;

public class VRChatAvatarReady : EditorWindow
{
    private enum Optimization
    {
        None,
        Textures,
        Meshes,
        Renderers,
        Animator,
        UnusedBlendShapes,
        UnusedBones
    }

    private enum TextureKind
    {
        Color,
        Normal,
        Mask,
        Other
    }

    private GameObject avatarRoot;

    private Optimization selectedOptimization =
        Optimization.None;

    private Vector2 scroll;

    private bool hasScanned;
    private bool hasPreview;

    // Texture options
    private int colorMax = 2048;
    private int normalMax = 1024;
    private int maskMax = 1024;
    private int otherMax = 1024;

    private TextureImporterCompression textureCompression =
        TextureImporterCompression.Compressed;

    private bool textureStreaming = true;

    // Mesh options
    // VRChat generally requires readable meshes.
    private bool meshReadable = true;

    private ModelImporterMeshCompression meshCompression =
        ModelImporterMeshCompression.Medium;

    // Renderer options
    private ShadowCastingModeOption shadowMode =
        ShadowCastingModeOption.Off;

    private bool receiveShadows = false;
    private bool useLightProbes = false;
    private bool updateOffscreen = false;

    // Animator options
    private AnimatorCullingMode animatorCulling =
        AnimatorCullingMode.CullUpdateTransforms;

    private readonly List<string> preview =
        new List<string>();

    private readonly List<string> warnings =
        new List<string>();

    private readonly List<string> unusedShapes =
        new List<string>();

    private readonly List<string> unusedBones =
        new List<string>();

    private readonly List<string> changeLog =
        new List<string>();

    private readonly List<Change> changes =
        new List<Change>();

    private readonly List<Change> appliedChanges =
        new List<Change>();

    private Stats stats = new Stats();

    private bool canUndo;

    private enum ShadowCastingModeOption
    {
        Off,
        On
    }

    private class Stats
    {
        public long triangles;
        public int materialSlots;
        public int skinnedMeshes;
        public int basicMeshes;
        public int bones;
        public int blendShapes;

        public int animators;
        public int lights;
        public int particles;

        public int physBones;
        public int physBoneColliders;
        public int contacts;

        public int physBoneTransforms;
        public int physBoneCollisionChecks;

        public long textureBytes;

        public bool sdkDetected;
        public bool unreadableMesh;

        public int constraints;
        public int cloth;
        public int trailRenderers;
        public int lineRenderers;

        public int audioSources;
        public int physicsColliders;
        public int rigidbodies;
    }

    private class Change
    {
        public UnityEngine.Object target;

        public string path;
        public string description;

        public string oldValue;
        public string newValue;

        public Action apply;
        public Action undo;

        public bool importerChange;
    }

    [MenuItem("Tools/VRChat/Avatar Ready")]
    public static void Open()
    {
        VRChatAvatarReady window =
            GetWindow<VRChatAvatarReady>();

        window.titleContent =
            new GUIContent("Avatar Ready");

        window.minSize =
            new Vector2(480, 540);

        window.Show();
    }

    private void OnGUI()
    {
        scroll = EditorGUILayout.BeginScrollView(scroll);

        EditorGUILayout.Space(10);

        EditorGUILayout.LabelField(
            "VRChat Avatar Ready",
            EditorStyles.boldLabel
        );

        EditorGUILayout.HelpBox(
            "Scan your avatar, choose one optimization, " +
            "review every proposed change, then apply it. " +
            "Nothing is modified during scanning or preview.",
            MessageType.Info
        );

        EditorGUI.BeginChangeCheck();

        avatarRoot = (GameObject)EditorGUILayout.ObjectField(
            new GUIContent(
                "Avatar Root",
                "Drag the top-level avatar GameObject here."
            ),
            avatarRoot,
            typeof(GameObject),
            true
        );

        if (EditorGUI.EndChangeCheck())
        {
            ClearPreview();
            hasScanned = false;
        }

        EditorGUILayout.Space(8);

        using (new EditorGUI.DisabledScope(avatarRoot == null))
        {
            if (GUILayout.Button("Scan Avatar", GUILayout.Height(30)))
            {
                ScanAvatar();
            }
        }

        if (hasScanned)
        {
            DrawStats();
            DrawOptimizationOptions();
            DrawPreview();
        }

        EditorGUILayout.Space(15);

        EditorGUILayout.EndScrollView();
    }

    private void DrawStats()
    {
        EditorGUILayout.Space(12);

        EditorGUILayout.LabelField(
            "Avatar Statistics",
            EditorStyles.boldLabel
        );

        DrawStat("Triangles", stats.triangles.ToString("N0"));
        DrawStat("Material Slots", stats.materialSlots.ToString());
        DrawStat("Skinned Meshes", stats.skinnedMeshes.ToString());
        DrawStat("Basic Meshes", stats.basicMeshes.ToString());
        DrawStat("Bones", stats.bones.ToString());
        DrawStat("Blend Shapes", stats.blendShapes.ToString());

        DrawStat(
            "Estimated Texture Memory",
            (stats.textureBytes / 1048576.0).ToString("F2") + " MiB"
        );

        DrawStat("Animators", stats.animators.ToString());
        DrawStat("Lights", stats.lights.ToString());
        DrawStat("Particle Systems", stats.particles.ToString());

        DrawStat("PhysBones", stats.physBones.ToString());
        DrawStat("PhysBone Colliders", stats.physBoneColliders.ToString());
        DrawStat("Contacts", stats.contacts.ToString());

        EditorGUILayout.Space(8);

        EditorGUILayout.LabelField(
            "Estimated Performance Rank",
            EditorStyles.boldLabel
        );

        DrawStat("PC", CalculateRank(false));
        DrawStat("Quest / Mobile", CalculateRank(true));

        EditorGUILayout.HelpBox(
            "These ranks use published thresholds for the measured " +
            "categories. Other VRChat performance statistics may lower " +
            "the final rank. Texture memory is approximate.",
            MessageType.Warning
        );

        if (!stats.sdkDetected)
        {
            EditorGUILayout.HelpBox(
                "VRChat SDK components were not found. " +
                "PhysBone and contact counts are unavailable.",
                MessageType.Info
            );
        }

        if (stats.unreadableMesh)
        {
            EditorGUILayout.HelpBox(
                "At least one mesh has Read/Write disabled. " +
                "VRChat may classify this avatar as Very Poor.",
                MessageType.Error
            );
        }

        foreach (string warning in warnings)
        {
            EditorGUILayout.HelpBox(
                warning,
                MessageType.Warning
            );
        }
    }

    private void DrawStat(string label, string value)
    {
        EditorGUILayout.BeginHorizontal();

        EditorGUILayout.LabelField(label);

        EditorGUILayout.LabelField(
            value,
            EditorStyles.boldLabel
        );

        EditorGUILayout.EndHorizontal();
    }

    private void DrawOptimizationOptions()
    {
        EditorGUILayout.Space(15);

        EditorGUILayout.LabelField(
            "Optimization",
            EditorStyles.boldLabel
        );

        EditorGUILayout.HelpBox(
            "Choose one optimization at a time. " +
            "Preview it before applying.",
            MessageType.Info
        );

        EditorGUI.BeginChangeCheck();

        selectedOptimization =
            (Optimization)EditorGUILayout.EnumPopup(
                new GUIContent(
                    "Optimization Type",
                    "Select the kind of improvement to review."
                ),
                selectedOptimization
            );

        if (EditorGUI.EndChangeCheck())
        {
            ClearPreview();
        }

        switch (selectedOptimization)
        {
            case Optimization.Textures:
                DrawTextureOptions();
                break;

            case Optimization.Meshes:
                DrawMeshOptions();
                break;

            case Optimization.Renderers:
                DrawRendererOptions();
                break;

            case Optimization.Animator:
                DrawAnimatorOptions();
                break;

            case Optimization.UnusedBlendShapes:
                EditorGUILayout.HelpBox(
                    "Find blend shapes not referenced by the animation " +
                    "clips found on this avatar. Results are review-only. " +
                    "Visemes, eye movement, scripts, and VRChat systems " +
                    "may use shapes without animation curves.",
                    MessageType.Info
                );
                break;

            case Optimization.UnusedBones:
                EditorGUILayout.HelpBox(
                    "Find transforms not referenced by mesh bone arrays. " +
                    "Results are review-only because these transforms " +
                    "may be needed by animations, PhysBones, constraints, " +
                    "or avatar systems.",
                    MessageType.Info
                );
                break;
        }

        EditorGUILayout.Space(10);

        using (new EditorGUI.DisabledScope(
            selectedOptimization == Optimization.None))
        {
            if (GUILayout.Button(
                "Preview Changes",
                GUILayout.Height(30)))
            {
                BuildPreview();
            }
        }
    }

    private void DrawTextureOptions()
    {
        EditorGUILayout.HelpBox(
            "Texture limits reduce imported resolution. " +
            "Lower values use less memory but may look less sharp. " +
            "Settings affect shared texture assets.",
            MessageType.Info
        );

        colorMax = TextureSizeField(
            "Color Texture Max",
            "Maximum size for color and albedo textures.",
            colorMax
        );

        normalMax = TextureSizeField(
            "Normal Map Max",
            "Maximum size for surface-detail normal maps.",
            normalMax
        );

        maskMax = TextureSizeField(
            "Mask Texture Max",
            "Maximum size for metallic, roughness, and mask textures.",
            maskMax
        );

        otherMax = TextureSizeField(
            "Other Texture Max",
            "Maximum size for textures not in the other groups.",
            otherMax
        );

        textureCompression =
            (TextureImporterCompression)EditorGUILayout.EnumPopup(
                new GUIContent(
                    "Compression",
                    "Compressed textures usually use less memory."
                ),
                textureCompression
            );

        textureStreaming = EditorGUILayout.Toggle(
            new GUIContent(
                "Mipmap Streaming",
                "Allow Unity to load lower-resolution mip levels " +
                "when appropriate. Only works with mipmaps."
            ),
            textureStreaming
        );
    }

    private int TextureSizeField(
        string label,
        string tooltip,
        int value)
    {
        int[] sizes =
        {
            128, 256, 512, 1024, 2048, 4096, 8192
        };

        string[] names =
            sizes.Select(x => x.ToString()).ToArray();

        int index = Array.IndexOf(sizes, value);

        if (index < 0)
            index = 4;

        index = EditorGUILayout.Popup(
            new GUIContent(label, tooltip),
            index,
            names
        );

        return sizes[index];
    }

    private void DrawMeshOptions()
    {
        EditorGUILayout.HelpBox(
            "Mesh compression reduces imported mesh data size " +
            "but may slightly affect precision. Keep Read/Write enabled " +
            "for VRChat compatibility.",
            MessageType.Warning
        );

        meshReadable = EditorGUILayout.Toggle(
            new GUIContent(
                "Read/Write Enabled",
                "VRChat requires readable meshes for correct " +
                "performance analysis and uploading."
            ),
            meshReadable
        );

        meshCompression =
            (ModelImporterMeshCompression)EditorGUILayout.EnumPopup(
                new GUIContent(
                    "Mesh Compression",
                    "Higher compression can introduce visible " +
                    "mesh distortion."
                ),
                meshCompression
            );
    }

    private void DrawRendererOptions()
    {
        EditorGUILayout.HelpBox(
            "These settings can reduce rendering overhead. " +
            "Disabling shadows or offscreen updates may change " +
            "how the avatar looks or animates.",
            MessageType.Info
        );

        shadowMode =
            (ShadowCastingModeOption)EditorGUILayout.EnumPopup(
                new GUIContent(
                    "Cast Shadows",
                    "Whether the avatar casts real-time shadows."
                ),
                shadowMode
            );

        receiveShadows = EditorGUILayout.Toggle(
            new GUIContent(
                "Receive Shadows",
                "Allow shadows from other objects to appear " +
                "on the avatar."
            ),
            receiveShadows
        );

        useLightProbes = EditorGUILayout.Toggle(
            new GUIContent(
                "Use Light Probes",
                "Use sampled scene lighting on the avatar."
            ),
            useLightProbes
        );

        updateOffscreen = EditorGUILayout.Toggle(
            new GUIContent(
                "Update When Offscreen",
                "Keep skinned meshes updating even when " +
                "they are outside the camera view."
            ),
            updateOffscreen
        );
    }

    private void DrawAnimatorOptions()
    {
        EditorGUILayout.HelpBox(
            "Animator culling controls how animation updates " +
            "when the avatar is not visible. Some settings " +
            "can affect tracking or animation behavior.",
            MessageType.Info
        );

        animatorCulling =
            (AnimatorCullingMode)EditorGUILayout.EnumPopup(
                new GUIContent(
                    "Animator Culling",
                    "Choose how animation behaves offscreen."
                ),
                animatorCulling
            );
    }

    private void ScanAvatar()
    {
        if (avatarRoot == null)
            return;

        stats = new Stats();

        warnings.Clear();
        unusedShapes.Clear();
        unusedBones.Clear();

        HashSet<Texture> textures =
            new HashSet<Texture>();

        HashSet<Transform> bones =
            new HashSet<Transform>();

        HashSet<Mesh> meshes =
            new HashSet<Mesh>();

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            stats.materialSlots +=
                renderer.sharedMaterials.Length;

            foreach (Material material in renderer.sharedMaterials)
            {
                if (material == null)
                    continue;

                Shader shader = material.shader;

                if (shader == null)
                    continue;

                int propertyCount =
                    ShaderUtil.GetPropertyCount(shader);

                for (int i = 0; i < propertyCount; i++)
                {
                    if (ShaderUtil.GetPropertyType(shader, i) !=
                        ShaderUtil.ShaderPropertyType.TexEnv)
                        continue;

                    string property =
                        ShaderUtil.GetPropertyName(shader, i);

                    Texture texture =
                        material.GetTexture(property);

                    if (texture != null)
                        textures.Add(texture);
                }
            }

            Mesh mesh = null;

            SkinnedMeshRenderer skinned =
                renderer as SkinnedMeshRenderer;

            if (skinned != null)
            {
                stats.skinnedMeshes++;

                mesh = skinned.sharedMesh;

                foreach (Transform bone in skinned.bones)
                {
                    if (bone != null)
                        bones.Add(bone);
                }
            }
            else if (renderer is MeshRenderer)
            {
                stats.basicMeshes++;

                MeshFilter filter =
                    renderer.GetComponent<MeshFilter>();

                if (filter != null)
                    mesh = filter.sharedMesh;
            }

            if (mesh != null)
            {
                // Count each rendered instance, including repeated meshes.
                stats.triangles += CountTriangles(mesh);

                if (!mesh.isReadable)
                    stats.unreadableMesh = true;

                meshes.Add(mesh);

                if (skinned != null)
                    stats.blendShapes += mesh.blendShapeCount;
            }
        }

        stats.bones = bones.Count;

        foreach (Texture texture in textures)
        {
            stats.textureBytes += EstimateTextureBytes(texture);
        }

        stats.animators =
            avatarRoot.GetComponentsInChildren<Animator>(true).Length;

        stats.lights =
            avatarRoot.GetComponentsInChildren<Light>(true).Length;

        stats.particles =
            avatarRoot.GetComponentsInChildren<ParticleSystem>(true).Length;

        stats.cloth =
            avatarRoot.GetComponentsInChildren<Cloth>(true).Length;

        stats.trailRenderers =
            avatarRoot.GetComponentsInChildren<TrailRenderer>(true).Length;

        stats.lineRenderers =
            avatarRoot.GetComponentsInChildren<LineRenderer>(true).Length;

        stats.audioSources =
            avatarRoot.GetComponentsInChildren<AudioSource>(true).Length;

        stats.physicsColliders =
            avatarRoot.GetComponentsInChildren<Collider>(true).Length;

        stats.rigidbodies =
            avatarRoot.GetComponentsInChildren<Rigidbody>(true).Length;

        ScanSDKComponents();

        FindUnusedBlendShapes();
        FindUnusedBones();

        hasScanned = true;

        ClearPreview();

        Repaint();
    }

    private long CountTriangles(Mesh mesh)
    {
        if (mesh == null)
            return 0;

        long count = 0;

        for (int i = 0; i < mesh.subMeshCount; i++)
        {
            try
            {
                if (mesh.GetTopology(i) == MeshTopology.Triangles)
                {
                    count += (long)mesh.GetIndexCount(i) / 3;
                }
            }
            catch
            {
                // Some imported meshes cannot expose index information.
            }
        }

        return count;
    }

    private long EstimateTextureBytes(Texture texture)
    {
        if (texture == null)
            return 0;

        Texture2D tex2D = texture as Texture2D;

        if (tex2D != null)
        {
            try
            {
                return UnityEngine.Profiling.Profiler
                    .GetRuntimeMemorySizeLong(tex2D);
            }
            catch
            {
                // Fall through to a rough estimate.
            }
        }

        int width = Mathf.Max(1, texture.width);
        int height = Mathf.Max(1, texture.height);

        // Conservative RGBA32 approximation.
        return (long)width * height * 4;
    }

    private void ScanSDKComponents()
    {
        Component[] components =
            avatarRoot.GetComponentsInChildren<Component>(true);

        foreach (Component component in components)
        {
            if (component == null)
                continue;

            Type type = component.GetType();

            string name = type.Name;

            string fullName = type.FullName ?? "";

            bool isSDK =
                fullName.Contains("VRC") ||
                fullName.Contains("VRChat");

            if (!isSDK)
                continue;

            stats.sdkDetected = true;

            if (name == "VRCPhysBone")
            {
                stats.physBones++;

                // SDK implementations can expose different members.
                // Do not invent an affected-transform count.
            }
            else if (name == "VRCPhysBoneCollider")
            {
                stats.physBoneColliders++;
            }
            else if (
                name == "VRCContactSender" ||
                name == "VRCContactReceiver")
            {
                stats.contacts++;
            }

            if (name.Contains("Constraint"))
            {
                stats.constraints++;
            }
        }
    }

    private string CalculateRank(bool mobile)
    {
        if (stats.unreadableMesh)
            return "Very Poor";

        int rank = 0;

        if (mobile)
        {
            rank = Mathf.Max(rank,
                RankValue(stats.triangles,
                    7500, 10000, 15000, 20000));

            rank = Mathf.Max(rank,
                RankValue(stats.materialSlots,
                    1, 1, 2, 4));

            rank = Mathf.Max(rank,
                RankValue(stats.skinnedMeshes,
                    1, 1, 2, 2));

            rank = Mathf.Max(rank,
                RankValue(stats.basicMeshes,
                    1, 1, 2, 2));

            rank = Mathf.Max(rank,
                RankValue(stats.bones,
                    75, 90, 150, 150));

            rank = Mathf.Max(rank,
                RankValue(stats.animators,
                    1, 1, 1, 2));

            rank = Mathf.Max(rank,
                RankValue(
                    stats.textureBytes / 1048576.0,
                    10, 18, 25, 40));

            if (stats.sdkDetected)
            {
                rank = Mathf.Max(rank,
                    RankValue(stats.physBones,
                        0, 4, 6, 8));
            }
        }
        else
        {
            rank = Mathf.Max(rank,
                RankValue(stats.triangles,
                    32000, 70000, 70000, 70000));

            rank = Mathf.Max(rank,
                RankValue(stats.materialSlots,
                    4, 8, 16, 32));

            rank = Mathf.Max(rank,
                RankValue(stats.skinnedMeshes,
                    1, 2, 8, 16));

            rank = Mathf.Max(rank,
                RankValue(stats.basicMeshes,
                    4, 8, 16, 24));

            rank = Mathf.Max(rank,
                RankValue(stats.bones,
                    75, 150, 256, 400));

            rank = Mathf.Max(rank,
                RankValue(stats.animators,
                    1, 4, 16, 32));

            rank = Mathf.Max(rank,
                RankValue(
                    stats.textureBytes / 1048576.0,
                    40, 75, 110, 150));

            rank = Mathf.Max(rank,
                RankValue(stats.lights,
                    0, 0, 0, 1));

            rank = Mathf.Max(rank,
                RankValue(stats.particles,
                    0, 4, 8, 16));

            if (stats.sdkDetected)
            {
                rank = Mathf.Max(rank,
                    RankValue(stats.physBones,
                        4, 8, 16, 32));

                rank = Mathf.Max(rank,
                    RankValue(stats.physBoneColliders,
                        4, 8, 16, 32));

                rank = Mathf.Max(rank,
                    RankValue(stats.contacts,
                        8, 16, 24, 32));
            }
        }

        string[] ranks =
        {
            "Excellent",
            "Good",
            "Medium",
            "Poor",
            "Very Poor"
        };

        return ranks[Mathf.Clamp(rank, 0, 4)] +
            " (measured categories only)";
    }

    private int RankValue(
        double value,
        double excellent,
        double good,
        double medium,
        double poor)
    {
        if (value <= excellent)
            return 0;

        if (value <= good)
            return 1;

        if (value <= medium)
            return 2;

        if (value <= poor)
            return 3;

        return 4;
    }

    private void FindUnusedBlendShapes()
    {
        HashSet<string> animatedNames =
            new HashSet<string>();

        HashSet<AnimationClip> clips =
            new HashSet<AnimationClip>();

        Animator[] animators =
            avatarRoot.GetComponentsInChildren<Animator>(true);

        foreach (Animator animator in animators)
        {
            RuntimeAnimatorController controller =
                animator.runtimeAnimatorController;

            if (controller == null)
                continue;

            foreach (AnimationClip clip in controller.animationClips)
            {
                if (clip != null)
                    clips.Add(clip);
            }
        }

        Animation[] legacyAnimations =
            avatarRoot.GetComponentsInChildren<Animation>(true);

        foreach (Animation animation in legacyAnimations)
        {
            foreach (AnimationState state in animation)
            {
                if (state.clip != null)
                    clips.Add(state.clip);
            }
        }

        foreach (AnimationClip clip in clips)
        {
            EditorCurveBinding[] bindings =
                AnimationUtility.GetCurveBindings(clip);

            foreach (EditorCurveBinding binding in bindings)
            {
                if (binding.propertyName.StartsWith("blendShape."))
                {
                    animatedNames.Add(
                        binding.propertyName.Substring(
                            "blendShape.".Length));
                }
            }
        }

        SkinnedMeshRenderer[] renderers =
            avatarRoot.GetComponentsInChildren<
                SkinnedMeshRenderer>(true);

        foreach (SkinnedMeshRenderer renderer in renderers)
        {
            Mesh mesh = renderer.sharedMesh;

            if (mesh == null)
                continue;

            for (int i = 0; i < mesh.blendShapeCount; i++)
            {
                string name = mesh.GetBlendShapeName(i);

                if (!animatedNames.Contains(name))
                {
                    unusedShapes.Add(
                        GetHierarchyPath(renderer.transform) +
                        " : " + name
                    );
                }
            }
        }
    }

    private void FindUnusedBones()
    {
        HashSet<Transform> used =
            new HashSet<Transform>();

        SkinnedMeshRenderer[] renderers =
            avatarRoot.GetComponentsInChildren<
                SkinnedMeshRenderer>(true);

        foreach (SkinnedMeshRenderer renderer in renderers)
        {
            foreach (Transform bone in renderer.bones)
            {
                if (bone != null)
                    used.Add(bone);
            }

            if (renderer.rootBone != null)
                used.Add(renderer.rootBone);
        }

        foreach (Transform transform in
            avatarRoot.GetComponentsInChildren<Transform>(true))
        {
            if (transform == avatarRoot.transform)
                continue;

            if (used.Contains(transform))
                continue;

            // Exclude objects containing components other than Transform.
            if (transform.GetComponents<Component>().Length > 1)
                continue;

            unusedBones.Add(GetHierarchyPath(transform));
        }
    }

    private string GetHierarchyPath(Transform transform)
    {
        if (transform == null)
            return "(Missing)";

        List<string> names = new List<string>();

        while (transform != null)
        {
            names.Add(transform.name);

            if (transform == avatarRoot.transform)
                break;

            transform = transform.parent;
        }

        names.Reverse();

        return string.Join("/", names.ToArray());
    }

    private void ClearPreview()
    {
        preview.Clear();
        changes.Clear();

        hasPreview = false;
    }

    private void BuildPreview()
    {
        ClearPreview();

        if (avatarRoot == null)
            return;

        switch (selectedOptimization)
        {
            case Optimization.Textures:
                PreviewTextures();
                break;

            case Optimization.Meshes:
                PreviewMeshes();
                break;

            case Optimization.Renderers:
                PreviewRenderers();
                break;

            case Optimization.Animator:
                PreviewAnimators();
                break;

            case Optimization.UnusedBlendShapes:
                foreach (string shape in unusedShapes)
                {
                    preview.Add(
                        "REVIEW ONLY: Possible unused blend shape: " +
                        shape);
                }
                break;

            case Optimization.UnusedBones:
                foreach (string bone in unusedBones)
                {
                    preview.Add(
                        "REVIEW ONLY: Possible unused transform: " +
                        bone);
                }
                break;
        }

        foreach (Change change in changes)
        {
            preview.Add(change.description);
        }

        if (preview.Count == 0)
        {
            preview.Add("No changes or candidates found.");
        }

        hasPreview = true;
    }

    private void AddChange(
        UnityEngine.Object target,
        string path,
        string description,
        string oldValue,
        string newValue,
        Action apply,
        Action undo,
        bool importer = false)
    {
        if (oldValue == newValue)
            return;

        changes.Add(new Change
        {
            target = target,
            path = path,
            description = description,
            oldValue = oldValue,
            newValue = newValue,
            apply = apply,
            undo = undo,
            importerChange = importer
        });
    }

    private HashSet<Texture2D> GetAvatarTextures()
    {
        HashSet<Texture2D> result =
            new HashSet<Texture2D>();

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            foreach (Material material in renderer.sharedMaterials)
            {
                if (material == null || material.shader == null)
                    continue;

                int count =
                    ShaderUtil.GetPropertyCount(material.shader);

                for (int i = 0; i < count; i++)
                {
                    if (ShaderUtil.GetPropertyType(
                        material.shader, i) !=
                        ShaderUtil.ShaderPropertyType.TexEnv)
                        continue;

                    string property =
                        ShaderUtil.GetPropertyName(material.shader, i);

                    Texture2D texture =
                        material.GetTexture(property) as Texture2D;

                    if (texture != null)
                        result.Add(texture);
                }
            }
        }

        return result;
    }

    private TextureKind ClassifyTexture(TextureImporter importer)
    {
        if (importer.textureType ==
            TextureImporterType.NormalMap)
            return TextureKind.Normal;

        string name =
            Path.GetFileNameWithoutExtension(
                importer.assetPath).ToLowerInvariant();

        if (name.Contains("mask") ||
            name.Contains("metal") ||
            name.Contains("rough") ||
            name.Contains("occlusion"))
            return TextureKind.Mask;

        if (name.Contains("albedo") ||
            name.Contains("diffuse") ||
            name.Contains("basecolor") ||
            name.Contains("color"))
            return TextureKind.Color;

        return TextureKind.Other;
    }

    private void PreviewTextures()
    {
        foreach (Texture2D texture in GetAvatarTextures())
        {
            string path = AssetDatabase.GetAssetPath(texture);

            TextureImporter importer =
                AssetImporter.GetAtPath(path) as TextureImporter;

            if (importer == null)
                continue;

            int max;

            switch (ClassifyTexture(importer))
            {
                case TextureKind.Normal:
                    max = normalMax;
                    break;

                case TextureKind.Mask:
                    max = maskMax;
                    break;

                case TextureKind.Color:
                    max = colorMax;
                    break;

                default:
                    max = otherMax;
                    break;
            }

            // Never increase the current maximum automatically.
            int desiredMax =
                Mathf.Min(importer.maxTextureSize, max);

            int oldMax = importer.maxTextureSize;

            TextureImporterCompression oldCompression =
                importer.textureCompression;

            bool oldStreaming =
                importer.streamingMipmaps;

            bool desiredStreaming =
                importer.mipmapEnabled && textureStreaming;

            if (oldMax != desiredMax)
            {
                AddChange(
                    importer,
                    path,
                    path + " | Max Size: " +
                    oldMax + " -> " + desiredMax,
                    oldMax.ToString(),
                    desiredMax.ToString(),
                    () => importer.maxTextureSize = desiredMax,
                    () => importer.maxTextureSize = oldMax,
                    true
                );
            }

            if (oldCompression != textureCompression)
            {
                TextureImporterCompression desired =
                    textureCompression;

                AddChange(
                    importer,
                    path,
                    path + " | Compression: " +
                    oldCompression + " -> " + desired,
                    oldCompression.ToString(),
                    desired.ToString(),
                    () => importer.textureCompression = desired,
                    () => importer.textureCompression = oldCompression,
                    true
                );
            }

            if (oldStreaming != desiredStreaming)
            {
                AddChange(
                    importer,
                    path,
                    path + " | Mipmap Streaming: " +
                    oldStreaming + " -> " + desiredStreaming,
                    oldStreaming.ToString(),
                    desiredStreaming.ToString(),
                    () => importer.streamingMipmaps = desiredStreaming,
                    () => importer.streamingMipmaps = oldStreaming,
                    true
                );
            }
        }
    }

    private void PreviewMeshes()
    {
        HashSet<string> paths =
            new HashSet<string>();

        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            Mesh mesh = null;

            SkinnedMeshRenderer skinned =
                renderer as SkinnedMeshRenderer;

            if (skinned != null)
            {
                mesh = skinned.sharedMesh;
            }
            else
            {
                MeshFilter filter =
                    renderer.GetComponent<MeshFilter>();

                if (filter != null)
                    mesh = filter.sharedMesh;
            }

            if (mesh == null)
                continue;

            string path = AssetDatabase.GetAssetPath(mesh);

            if (string.IsNullOrEmpty(path))
                continue;

            paths.Add(path);
        }

        foreach (string path in paths)
        {
            ModelImporter importer =
                AssetImporter.GetAtPath(path) as ModelImporter;

            if (importer == null)
                continue;

            bool oldReadable = importer.isReadable;

            ModelImporterMeshCompression oldCompression =
                importer.meshCompression;

            bool desiredReadable = meshReadable;

            ModelImporterMeshCompression desiredCompression =
                meshCompression;

            if (oldReadable != desiredReadable)
            {
                AddChange(
                    importer,
                    path,
                    path + " | Read/Write: " +
                    oldReadable + " -> " + desiredReadable,
                    oldReadable.ToString(),
                    desiredReadable.ToString(),
                    () => importer.isReadable = desiredReadable,
                    () => importer.isReadable = oldReadable,
                    true
                );
            }

            if (oldCompression != desiredCompression)
            {
                AddChange(
                    importer,
                    path,
                    path + " | Mesh Compression: " +
                    oldCompression + " -> " + desiredCompression,
                    oldCompression.ToString(),
                    desiredCompression.ToString(),
                    () => importer.meshCompression = desiredCompression,
                    () => importer.meshCompression = oldCompression,
                    true
                );
            }
        }
    }

    private void PreviewRenderers()
    {
        Renderer[] renderers =
            avatarRoot.GetComponentsInChildren<Renderer>(true);

        foreach (Renderer renderer in renderers)
        {
            string path = GetHierarchyPath(renderer.transform);

            UnityEngine.Rendering.ShadowCastingMode desiredShadow =
                shadowMode == ShadowCastingModeOption.On
                ? UnityEngine.Rendering.ShadowCastingMode.On
                : UnityEngine.Rendering.ShadowCastingMode.Off;

            UnityEngine.Rendering.ShadowCastingMode oldShadow =
                renderer.shadowCastingMode;

            bool oldReceive = renderer.receiveShadows;

            UnityEngine.Rendering.LightProbeUsage oldProbes =
                renderer.lightProbeUsage;

            UnityEngine.Rendering.LightProbeUsage desiredProbes =
                useLightProbes
                ? UnityEngine.Rendering.LightProbeUsage.BlendProbes
                : UnityEngine.Rendering.LightProbeUsage.Off;

            AddChange(
                renderer,
                path,
                path + " | Cast Shadows: " +
                oldShadow + " -> " + desiredShadow,
                oldShadow.ToString(),
                desiredShadow.ToString(),
                () => renderer.shadowCastingMode = desiredShadow,
                () => renderer.shadowCastingMode = oldShadow
            );

            AddChange(
                renderer,
                path,
                path + " | Receive Shadows: " +
                oldReceive + " -> " + receiveShadows,
                oldReceive.ToString(),
                receiveShadows.ToString(),
                () => renderer.receiveShadows = receiveShadows,
                () => renderer.receiveShadows = oldReceive
            );

            AddChange(
                renderer,
                path,
                path + " | Light Probes: " +
                oldProbes + " -> " + desiredProbes,
                oldProbes.ToString(),
                desiredProbes.ToString(),
                () => renderer.lightProbeUsage = desiredProbes,
                () => renderer.lightProbeUsage = oldProbes
            );

            SkinnedMeshRenderer skinned =
                renderer as SkinnedMeshRenderer;

            if (skinned != null)
            {
                bool oldOffscreen =
                    skinned.updateWhenOffscreen;

                bool desiredOffscreen =
                    updateOffscreen;

                AddChange(
                    skinned,
                    path,
                    path + " | Update Offscreen: " +
                    oldOffscreen + " -> " + desiredOffscreen,
                    oldOffscreen.ToString(),
                    desiredOffscreen.ToString(),
                    () => skinned.updateWhenOffscreen =
                        desiredOffscreen,
                    () => skinned.updateWhenOffscreen =
                        oldOffscreen
                );
            }
        }
    }

    private void PreviewAnimators()
    {
        Animator[] animators =
            avatarRoot.GetComponentsInChildren<Animator>(true);

        foreach (Animator animator in animators)
        {
            AnimatorCullingMode oldMode =
                animator.cullingMode;

            AnimatorCullingMode desiredMode =
                animatorCulling;

            string path =
                GetHierarchyPath(animator.transform);

            AddChange(
                animator,
                path,
                path + " | Animator Culling: " +
                oldMode + " -> " + desiredMode,
                oldMode.ToString(),
                desiredMode.ToString(),
                () => animator.cullingMode = desiredMode,
                () => animator.cullingMode = oldMode
            );
        }
    }

    private void DrawPreview()
    {
        if (!hasPreview)
            return;

        EditorGUILayout.Space(15);

        EditorGUILayout.LabelField(
            "Change Preview",
            EditorStyles.boldLabel
        );

        EditorGUILayout.HelpBox(
            "Review this list carefully. Importer changes can " +
            "affect other objects using the same source assets.",
            MessageType.Warning
        );

        EditorGUILayout.LabelField(
            preview.Count + " preview entries"
        );

        foreach (string entry in preview)
        {
            EditorGUILayout.SelectableLabel(
                entry,
                EditorStyles.wordWrappedLabel,
                GUILayout.MinHeight(20)
            );
        }

        EditorGUILayout.Space(10);

        using (new EditorGUI.DisabledScope(changes.Count == 0))
        {
            if (GUILayout.Button(
                "Apply Changes",
                GUILayout.Height(32)))
            {
                ApplyChanges();
            }
        }

        using (new EditorGUI.DisabledScope(!canUndo))
        {
            if (GUILayout.Button(
                "Undo Last Apply",
                GUILayout.Height(28)))
            {
                UndoLastApply();
            }
        }

        if (GUILayout.Button("Save Change Log"))
        {
            SaveLog();
        }
    }

    private void ApplyChanges()
    {
        if (changes.Count == 0)
            return;

        if (!EditorUtility.DisplayDialog(
            "Apply Avatar Changes?",
            "This will modify the listed settings. " +
            "Imported assets may be shared by other avatars. " +
            "Continue?",
            "Apply",
            "Cancel"))
        {
            return;
        }

        appliedChanges.Clear();

        HashSet<string> importerPaths =
            new HashSet<string>();

        Undo.IncrementCurrentGroup();

        int undoGroup = Undo.GetCurrentGroup();

        Undo.SetCurrentGroupName(
            "VRChat Avatar Ready Optimization"
        );

        try
        {
            foreach (Change change in changes)
            {
                if (change.target == null)
                    continue;

                Undo.RecordObject(
                    change.target,
                    "Avatar Ready Change"
                );

                change.apply();

                EditorUtility.SetDirty(change.target);

                appliedChanges.Add(change);

                if (change.importerChange)
                {
                    importerPaths.Add(change.path);
                }

                changeLog.Add(
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") +
                    " | APPLY | " +
                    change.description
                );
            }

            foreach (string path in importerPaths)
            {
                AssetImporter importer =
                    AssetImporter.GetAtPath(path);

                if (importer != null)
                {
                    importer.SaveAndReimport();
                }
            }

            Undo.CollapseUndoOperations(undoGroup);

            canUndo = appliedChanges.Count > 0;

            AssetDatabase.SaveAssets();

            EditorUtility.DisplayDialog(
                "Optimization Complete",
                appliedChanges.Count +
                " settings were changed.",
                "OK"
            );
        }
        catch (Exception exception)
        {
            Debug.LogException(exception);

            EditorUtility.DisplayDialog(
                "Optimization Error",
                "An error occurred. Review the Console " +
                "and use Undo Last Apply where possible.",
                "OK"
            );
        }

        SaveLogAutomatically();

        ScanAvatar();
    }

    private void UndoLastApply()
    {
        if (!canUndo)
            return;

        if (!EditorUtility.DisplayDialog(
            "Undo Changes?",
            "Restore the settings recorded during " +
            "the last Apply operation?",
            "Restore",
            "Cancel"))
        {
            return;
        }

        HashSet<string> importerPaths =
            new HashSet<string>();

        for (int i = appliedChanges.Count - 1; i >= 0; i--)
        {
            Change change = appliedChanges[i];

            if (change.target == null)
                continue;

            try
            {
                change.undo();

                EditorUtility.SetDirty(change.target);

                if (change.importerChange)
                    importerPaths.Add(change.path);

                changeLog.Add(
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") +
                    " | UNDO | " +
                    change.description
                );
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
            }
        }

        foreach (string path in importerPaths)
        {
            AssetImporter importer =
                AssetImporter.GetAtPath(path);

            if (importer != null)
            {
                importer.SaveAndReimport();
            }
        }

        AssetDatabase.SaveAssets();

        appliedChanges.Clear();

        canUndo = false;

        SaveLogAutomatically();

        ScanAvatar();
    }

    private void SaveLogAutomatically()
    {
        string folder = "Assets/AvatarReadyLogs";

        if (!AssetDatabase.IsValidFolder(folder))
        {
            AssetDatabase.CreateFolder(
                "Assets",
                "AvatarReadyLogs"
            );
        }

        string fileName =
            "AvatarReady_" +
            DateTime.Now.ToString("yyyyMMdd_HHmmss_fff") +
            ".txt";

        string path =
            Path.Combine(folder, fileName);

        File.WriteAllText(
            path,
            BuildLogText(),
            Encoding.UTF8
        );

        AssetDatabase.Refresh();

        Debug.Log(
            "Avatar Ready log saved: " + path
        );
    }

    private void SaveLog()
    {
        string path = EditorUtility.SaveFilePanel(
            "Save Avatar Ready Log",
            Application.dataPath,
            "AvatarReadyLog",
            "txt"
        );

        if (string.IsNullOrEmpty(path))
            return;

        File.WriteAllText(
            path,
            BuildLogText(),
            Encoding.UTF8
        );

        EditorUtility.RevealInFinder(path);
    }

    private string BuildLogText()
    {
        StringBuilder builder =
            new StringBuilder();

        builder.AppendLine(
            "VRChat Avatar Ready - Change Log"
        );

        builder.AppendLine(
            "Generated: " + DateTime.Now
        );

        builder.AppendLine(
            "Avatar: " +
            (avatarRoot != null
                ? avatarRoot.name
                : "(None)")
        );

        builder.AppendLine(
            "Unity: " + Application.unityVersion
        );

        builder.AppendLine();

        builder.AppendLine(
            "--------------------------------"
        );

        foreach (string entry in changeLog)
        {
            builder.AppendLine(entry);
        }

        return builder.ToString();
    }
}