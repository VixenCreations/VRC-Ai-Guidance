using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace VrcAvatarPrep
{
    public sealed class VrcAvatarPrepWindow : EditorWindow
    {
        private enum PerformanceRank
        {
            Excellent = 0,
            Good = 1,
            Medium = 2,
            Poor = 3,
            VeryPoor = 4
        }

        private enum TextureCategory
        {
            Albedo,
            Normal,
            Mask,
            Emission,
            Other
        }

        private enum ChangeKind
        {
            TextureImport,
            MeshImport,
            RendererSettings,
            AnimatorCulling,
            UnusedBlendShapes,
            UnusedBones
        }

        [Serializable]
        private sealed class TextureSnapshotEntry
        {
            public string assetPath;
            public int maxTextureSize;
            public TextureImporterCompression compression;
            public bool streamingMipmaps;
            public bool androidOverrideEnabled;
            public int androidMaxTextureSize;
            public TextureImporterFormat androidFormat;
        }

        [Serializable]
        private sealed class MeshImportSnapshotEntry
        {
            public string assetPath;
            public bool isReadable;
            public ModelImporterMeshCompression meshCompression;
            public string backupMeshAssetPath;
        }

        [Serializable]
        private sealed class UndoSessionSnapshot
        {
            public string createdUtc;
            public string avatarName;
            public List<TextureSnapshotEntry> textures = new List<TextureSnapshotEntry>();
            public List<MeshImportSnapshotEntry> meshes = new List<MeshImportSnapshotEntry>();
        }

        private sealed class PlannedChange
        {
            public ChangeKind kind;
            public string targetLabel;
            public string summary;
            public UnityEngine.Object assetOrComponent;
            public Action applyAction;
        }

        private sealed class AvatarScanReport
        {
            public bool sdkDetected;
            public bool hasAvatarDescriptor;
            public int triangles;
            public int materialSlots;
            public int skinnedMeshCount;
            public int basicMeshCount;
            public int boneCount;
            public int blendShapeCount;
            public float estimatedTextureMemoryMB;
            public int physBoneCount;
            public int physBoneAffectedTransforms;
            public int physBoneColliderCount;
            public int contactCount;
            public int animatorCount;
            public PerformanceRank pcRank;
            public string pcBottleneck;
            public PerformanceRank questRank;
            public string questBottleneck;
            public readonly List<SkinnedMeshRenderer> skinnedMeshes = new List<SkinnedMeshRenderer>();
            public readonly List<MeshRenderer> basicMeshes = new List<MeshRenderer>();
            public readonly List<Animator> animators = new List<Animator>();
            public readonly HashSet<Transform> usedBones = new HashSet<Transform>();
            public readonly List<Transform> unusedBones = new List<Transform>();
            public readonly Dictionary<SkinnedMeshRenderer, List<int>> unusedBlendShapesByMesh = new Dictionary<SkinnedMeshRenderer, List<int>>();
            public readonly HashSet<string> textureAssetPaths = new HashSet<string>();
            public readonly HashSet<string> modelAssetPaths = new HashSet<string>();
        }

        private const string SnapshotDir = "Library/VrcAvatarPrepSnapshots";
        private const string DefaultLogDir = "Assets/VrcAvatarPrepLogs";

        private GameObject avatarRoot;
        private Vector2 scrollPos;
        private Vector2 previewScrollPos;

        // Independent feature toggles
        private bool enableTextureSettings;
        private bool enableMeshSettings;
        private bool enableRendererSettings;
        private bool enableAnimatorCulling;
        private bool enableRemoveUnusedBlendShapes;
        private bool enableDisableUnusedBones;

        // Texture settings
        private int albedoMaxSize = 2048;
        private int normalMaxSize = 1024;
        private int maskMaxSize = 1024;
        private int emissionMaxSize = 1024;
        private int otherMaxSize = 1024;
        private TextureImporterCompression textureCompression = TextureImporterCompression.NormalQuality;
        private bool enableMipmapStreaming = true;
        private bool syncAndroidOverrideForQuest = true;
        private int questMaxSizeCap = 1024;

        // Mesh settings
        private bool disableMeshReadWrite = true;
        private ModelImporterMeshCompression meshCompression = ModelImporterMeshCompression.Medium;
        private bool backupMeshesBeforeStripping = true;

        // Renderer settings
        private ShadowCastingMode shadowCastingMode = ShadowCastingMode.On;
        private bool receiveShadows = true;
        private LightProbeUsage lightProbeUsage = LightProbeUsage.BlendProbes;
        private bool updateWhenOffscreen = false;

        // Animator settings
        private AnimatorCullingMode animatorCullingMode = AnimatorCullingMode.CullUpdateTransforms;

        // Unused bone handling
        private bool includeInactiveBonesInUnusedCheck = true;

        // Log settings
        private string logDirectory = DefaultLogDir;
        private string lastLogPath = string.Empty;
        private string lastUndoSnapshotPath = string.Empty;
        private string statusMessage = "Drop an avatar root object and click Scan.";

        private AvatarScanReport currentReport;
        private readonly List<PlannedChange> plannedChanges = new List<PlannedChange>();
        private readonly List<string> lastAppliedLogLines = new List<string>();

        [MenuItem("Tools/VRChat/Avatar Prep Tool")]
        public static void OpenWindow()
        {
            var window = GetWindow<VrcAvatarPrepWindow>("VRC Avatar Prep");
            window.minSize = new Vector2(540f, 640f);
        }

        private void OnGUI()
        {
            scrollPos = EditorGUILayout.BeginScrollView(scrollPos);

            DrawHeader();
            DrawAvatarDropField();

            if (currentReport != null)
            {
                DrawScanSummary(currentReport);
            }

            EditorGUILayout.Space(8f);
            DrawOptionsSection();

            EditorGUILayout.Space(8f);
            DrawPreviewSection();

            EditorGUILayout.Space(8f);
            DrawActionsSection();

            if (!string.IsNullOrEmpty(statusMessage))
            {
                EditorGUILayout.Space(6f);
                EditorGUILayout.HelpBox(statusMessage, MessageType.Info);
            }

            EditorGUILayout.EndScrollView();
        }

        private void DrawHeader()
        {
            EditorGUILayout.LabelField("VRChat Avatar Prep Tool", EditorStyles.boldLabel);
            EditorGUILayout.HelpBox(
                "Check your avatar's stats, turn on only the cleanup options you want, preview every edit, and save a log before uploading.",
                MessageType.None);
        }

        private void DrawAvatarDropField()
        {
            EditorGUI.BeginChangeCheck();
            avatarRoot = (GameObject)EditorGUILayout.ObjectField(
                new GUIContent("Avatar Root", "Drag your avatar's top-level GameObject from the Hierarchy here."),
                avatarRoot,
                typeof(GameObject),
                true);

            EditorGUILayout.BeginHorizontal();
            if (GUILayout.Button("Scan Avatar", GUILayout.Height(26f)))
            {
                RunScanAndPreview();
            }
            if (GUILayout.Button("Clear", GUILayout.Width(80f), GUILayout.Height(26f)))
            {
                avatarRoot = null;
                currentReport = null;
                plannedChanges.Clear();
                statusMessage = "Cleared.";
            }
            EditorGUILayout.EndHorizontal();

            if (EditorGUI.EndChangeCheck() && avatarRoot != null)
            {
                RunScanAndPreview();
            }
        }

        private void DrawScanSummary(AvatarScanReport report)
        {
            EditorGUILayout.Space(6f);
            EditorGUILayout.LabelField("Scan Report", EditorStyles.boldLabel);

            string sdkNote = report.sdkDetected
                ? (report.hasAvatarDescriptor ? "VRChat SDK detected (Avatar Descriptor found)" : "VRChat SDK detected (no Descriptor on root)")
                : "VRChat SDK not detected (PhysBone/Contact counts shown as 0)";
            EditorGUILayout.HelpBox(sdkNote, MessageType.None);

            EditorGUILayout.BeginHorizontal();
            DrawRankBox("PC Rank", report.pcRank, report.pcBottleneck);
            DrawRankBox("Quest / Mobile Rank", report.questRank, report.questBottleneck);
            EditorGUILayout.EndHorizontal();

            EditorGUILayout.Space(4f);
            EditorGUILayout.BeginVertical(EditorStyles.helpBox);
            EditorGUILayout.LabelField($"Triangles: {report.triangles:N0}");
            EditorGUILayout.LabelField($"Material Slots: {report.materialSlots:N0}");
            EditorGUILayout.LabelField($"Skinned Meshes: {report.skinnedMeshCount:N0}   |   Basic Meshes: {report.basicMeshCount:N0}");
            EditorGUILayout.LabelField($"Bones (used): {report.boneCount:N0}   |   Unused Bones Found: {report.unusedBones.Count:N0}");
            EditorGUILayout.LabelField($"Blend Shapes: {report.blendShapeCount:N0}   |   Est. Texture Memory: {report.estimatedTextureMemoryMB:F1} MB");
            EditorGUILayout.LabelField(
                $"PhysBones: {report.physBoneCount:N0} (Affected: {report.physBoneAffectedTransforms:N0}, Colliders: {report.physBoneColliderCount:N0})   |   Contacts: {report.contactCount:N0}");
            EditorGUILayout.EndVertical();
        }

        private static void DrawRankBox(string title, PerformanceRank rank, string bottleneck)
        {
            EditorGUILayout.BeginVertical(EditorStyles.helpBox);
            EditorGUILayout.LabelField(title, EditorStyles.miniBoldLabel);
            GUIStyle rankStyle = new GUIStyle(EditorStyles.boldLabel);
            rankStyle.normal.textColor = GetRankColor(rank);
            EditorGUILayout.LabelField(FormatRank(rank), rankStyle);
            EditorGUILayout.LabelField($"Limiting factor: {bottleneck}", EditorStyles.wordWrappedMiniLabel);
            EditorGUILayout.EndVertical();
        }

        private static Color GetRankColor(PerformanceRank rank)
        {
            switch (rank)
            {
                case PerformanceRank.Excellent: return new Color(0.15f, 0.65f, 0.30f);
                case PerformanceRank.Good: return new Color(0.20f, 0.55f, 0.85f);
                case PerformanceRank.Medium: return new Color(0.85f, 0.65f, 0.10f);
                case PerformanceRank.Poor: return new Color(0.90f, 0.40f, 0.10f);
                default: return new Color(0.85f, 0.18f, 0.18f);
            }
        }

        private static string FormatRank(PerformanceRank rank)
        {
            return rank == PerformanceRank.VeryPoor ? "Very Poor" : rank.ToString();
        }

        private void DrawOptionsSection()
        {
            EditorGUILayout.LabelField("Cleanup Options (Toggle One at a Time)", EditorStyles.boldLabel);

            bool changed = false;

            // 1. Textures
            changed |= DrawToggleHeader(ref enableTextureSettings, "Texture Import Settings",
                "Resize textures by role, apply compression, and optionally enable mipmap streaming so VRAM drops without re-authoring art.");
            if (enableTextureSettings)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Lowers video-memory use by capping texture dimensions and compressing imported images.", MessageType.None);
                albedoMaxSize = DrawMaxSizePopup("Albedo / Color Max Size", "Max pixel size for diffuse/color maps.", albedoMaxSize);
                normalMaxSize = DrawMaxSizePopup("Normal Map Max Size", "Max pixel size for bump/normal maps.", normalMaxSize);
                maskMaxSize = DrawMaxSizePopup("Mask / Metallic Max Size", "Max pixel size for packed roughness/metallic/detail maps.", maskMaxSize);
                emissionMaxSize = DrawMaxSizePopup("Emission Max Size", "Max pixel size for glowing/emissive maps.", emissionMaxSize);
                otherMaxSize = DrawMaxSizePopup("Other Texture Max Size", "Max pixel size for any other textures.", otherMaxSize);
                textureCompression = (TextureImporterCompression)EditorGUILayout.EnumPopup(
                    new GUIContent("Compression", "Balances file/VRAM size against color banding."),
                    textureCompression);
                enableMipmapStreaming = EditorGUILayout.Toggle(
                    new GUIContent("Mipmap Streaming", "Lets Unity stream only needed mip levels to save GPU memory."),
                    enableMipmapStreaming);
                syncAndroidOverrideForQuest = EditorGUILayout.Toggle(
                    new GUIContent("Cap Quest / Android Override", "Applies an Android platform override capped at the size below."),
                    syncAndroidOverrideForQuest);
                if (syncAndroidOverrideForQuest)
                {
                    questMaxSizeCap = DrawMaxSizePopup("Quest Max Size Cap", "Maximum texture size for Android/Quest builds.", questMaxSizeCap);
                }
                EditorGUI.indentLevel--;
            }

            // 2. Meshes
            changed |= DrawToggleHeader(ref enableMeshSettings, "Mesh Import Settings",
                "Turns off CPU Read/Write copies on imported models (required for VRChat Good/Medium ranks) and sets mesh compression.");
            if (enableMeshSettings)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Disabling Read/Write removes duplicate CPU-side mesh memory and avoids VRChat Very Poor penalties.", MessageType.None);
                disableMeshReadWrite = EditorGUILayout.Toggle(
                    new GUIContent("Disable Read/Write", "Unchecks Read/Write Enabled on imported model files."),
                    disableMeshReadWrite);
                meshCompression = (ModelImporterMeshCompression)EditorGUILayout.EnumPopup(
                    new GUIContent("Mesh Compression", "Compresses vertex data inside the model import settings."),
                    meshCompression);
                EditorGUI.indentLevel--;
            }

            // 3. Renderers
            changed |= DrawToggleHeader(ref enableRendererSettings, "Renderer Settings",
                "Controls shadow casting, light probe sampling, and offscreen updates on mesh renderers.");
            if (enableRendererSettings)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Adjusts per-mesh rendering costs across Skinned Mesh and Mesh Renderers.", MessageType.None);
                shadowCastingMode = (ShadowCastingMode)EditorGUILayout.EnumPopup(
                    new GUIContent("Cast Shadows", "Controls whether this renderer casts shadows into the world."),
                    shadowCastingMode);
                receiveShadows = EditorGUILayout.Toggle(
                    new GUIContent("Receive Shadows", "Allows shadows from other objects to fall on this mesh."),
                    receiveShadows);
                lightProbeUsage = (LightProbeUsage)EditorGUILayout.EnumPopup(
                    new GUIContent("Light Probes", "Controls how lighting probes tint the avatar."),
                    lightProbeUsage);
                updateWhenOffscreen = EditorGUILayout.Toggle(
                    new GUIContent("Update When Offscreen", "Keep OFF unless animations break when your avatar leaves the camera."),
                    updateWhenOffscreen);
                EditorGUI.indentLevel--;
            }

            // 4. Animator culling
            changed |= DrawToggleHeader(ref enableAnimatorCulling, "Animator Offscreen Behavior",
                "Sets what the avatar's Animator does when no camera sees it.");
            if (enableAnimatorCulling)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Cull Update Transforms pauses animation work when offscreen while keeping rig state safer than full culling.", MessageType.None);
                animatorCullingMode = (AnimatorCullingMode)EditorGUILayout.EnumPopup(
                    new GUIContent("Culling Mode", "Choose how Unity pauses Animator updates offscreen."),
                    animatorCullingMode);
                EditorGUI.indentLevel--;
            }

            // 5. Unused blend shapes
            changed |= DrawToggleHeader(ref enableRemoveUnusedBlendShapes, "Remove Unused Blend Shapes",
                "Strips shape keys that no AnimationClip on the avatar references. A backup mesh asset is saved first if enabled.");
            if (enableRemoveUnusedBlendShapes)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Only removes blend shapes not referenced by any AnimationClip found in the project/avatar. Always test facial toggles after.", MessageType.Warning);
                backupMeshesBeforeStripping = EditorGUILayout.Toggle(
                    new GUIContent("Backup Mesh Assets", "Saves a copy of modified meshes under Library before stripping shapes."),
                    backupMeshesBeforeStripping);
                EditorGUI.indentLevel--;
            }

            // 6. Unused bones
            changed |= DrawToggleHeader(ref enableDisableUnusedBones, "Disable Unused Bones",
                "Deactivates bone GameObjects that no mesh uses in its bone weights. Safer than deleting bones.");
            if (enableDisableUnusedBones)
            {
                EditorGUI.indentLevel++;
                EditorGUILayout.HelpBox("Disables unreferenced bone transforms in the Hierarchy so you can re-enable them anytime.", MessageType.None);
                includeInactiveBonesInUnusedCheck = EditorGUILayout.Toggle(
                    new GUIContent("Check Inactive Objects", "Includes currently inactive child objects when scanning for unused bones."),
                    includeInactiveBonesInUnusedCheck);
                EditorGUI.indentLevel--;
            }

            EditorGUILayout.Space(4f);
            logDirectory = EditorGUILayout.TextField(
                new GUIContent("Log Folder", "Where text logs of applied changes are saved."),
                logDirectory);

            if (changed && avatarRoot != null)
            {
                RebuildPreviewOnly();
            }
        }

        private static bool DrawToggleHeader(ref bool value, string label, string tooltip)
        {
            bool next = EditorGUILayout.ToggleLeft(new GUIContent(label, tooltip), value, EditorStyles.boldLabel);
            if (next != value)
            {
                value = next;
                return true;
            }
            return false;
        }

        private static int DrawMaxSizePopup(string label, string tooltip, int current)
        {
            int[] sizes = { 256, 512, 1024, 2048, 4096 };
            string[] labels = { "256", "512", "1024", "2048", "4096" };
            int idx = Array.IndexOf(sizes, current);
            if (idx < 0) idx = 2;
            int nextIdx = EditorGUILayout.Popup(new GUIContent(label, tooltip), idx, labels);
            return sizes[nextIdx];
        }

        private void DrawPreviewSection()
        {
            EditorGUILayout.LabelField($"Preview ({plannedChanges.Count} planned changes)", EditorStyles.boldLabel);
            EditorGUILayout.HelpBox("Nothing is modified until you click Apply Changes.", MessageType.None);

            previewScrollPos = EditorGUILayout.BeginScrollView(previewScrollPos, EditorStyles.helpBox, GUILayout.Height(160f));
            if (plannedChanges.Count == 0)
            {
                EditorGUILayout.LabelField("No changes queued.", EditorStyles.miniLabel);
            }
            else
            {
                for (int i = 0; i < plannedChanges.Count; i++)
                {
                    PlannedChange c = plannedChanges[i];
                    EditorGUILayout.LabelField($"{i + 1}. [{c.kind}] {c.targetLabel}: {c.summary}", EditorStyles.wordWrappedMiniLabel);
                }
            }
            EditorGUILayout.EndScrollView();
        }

        private void DrawActionsSection()
        {
            EditorGUILayout.BeginHorizontal();

            GUI.enabled = avatarRoot != null && plannedChanges.Count > 0;
            if (GUILayout.Button("Apply Changes", GUILayout.Height(32f)))
            {
                ApplyPlannedChanges();
            }
            GUI.enabled = true;

            GUI.enabled = !string.IsNullOrEmpty(lastUndoSnapshotPath) && File.Exists(lastUndoSnapshotPath);
            if (GUILayout.Button("Undo Last Apply", GUILayout.Height(32f)))
            {
                UndoLastApply();
            }
            GUI.enabled = true;

            EditorGUILayout.EndHorizontal();

            if (!string.IsNullOrEmpty(lastLogPath))
            {
                EditorGUILayout.LabelField($"Last log: {lastLogPath}", EditorStyles.miniLabel);
            }
        }

        private void RunScanAndPreview()
        {
            if (avatarRoot == null)
            {
                currentReport = null;
                plannedChanges.Clear();
                return;
            }

            currentReport = ScanAvatar(avatarRoot);
            RebuildPreviewOnly();
            statusMessage = $"Scanned '{avatarRoot.name}'. Found {plannedChanges.Count} potential edits for active options.";
        }

        private void RebuildPreviewOnly()
        {
            plannedChanges.Clear();
            if (avatarRoot == null || currentReport == null) return;

            if (enableTextureSettings)
            {
                BuildTextureChanges(currentReport);
            }

            if (enableMeshSettings)
            {
                BuildMeshChanges(currentReport);
            }

            if (enableRendererSettings)
            {
                BuildRendererChanges(currentReport);
            }

            if (enableAnimatorCulling)
            {
                BuildAnimatorChanges(currentReport);
            }

            if (enableRemoveUnusedBlendShapes)
            {
                BuildUnusedBlendShapeChanges(currentReport);
            }

            if (enableDisableUnusedBones)
            {
                BuildUnusedBoneChanges(currentReport);
            }
        }

        private AvatarScanReport ScanAvatar(GameObject root)
        {
            var report = new AvatarScanReport();

            // Reflection check for VRChat Avatars SDK
            Type descriptorType = FindTypeInLoadedAssemblies("VRC.SDK3.Avatars.Components.VRCAvatarDescriptor");
            Type physBoneType = FindTypeInLoadedAssemblies("VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBone");
            Type physBoneBaseType = FindTypeInLoadedAssemblies("VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBoneBase");
            Type contactBaseType = FindTypeInLoadedAssemblies("VRC.SDK3.Dynamics.Contact.Components.VRCContactBase");

            report.sdkDetected = descriptorType != null || physBoneType != null || contactBaseType != null;
            if (descriptorType != null)
            {
                report.hasAvatarDescriptor = root.GetComponent(descriptorType) != null;
            }

            var smrs = root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            var mrs = root.GetComponentsInChildren<MeshRenderer>(true);
            var anims = root.GetComponentsInChildren<Animator>(true);

            report.skinnedMeshes.AddRange(smrs);
            report.basicMeshes.AddRange(mrs);
            report.animators.AddRange(anims);

            report.skinnedMeshCount = smrs.Length;
            report.basicMeshCount = mrs.Length;
            report.animatorCount = anims.Length;

            foreach (var smr in smrs)
            {
                if (smr.sharedMesh != null)
                {
                    report.triangles += smr.sharedMesh.triangles.Length / 3;
                    report.blendShapeCount += smr.sharedMesh.blendShapeCount;

                    string meshPath = AssetDatabase.GetAssetPath(smr.sharedMesh);
                    if (!string.IsNullOrEmpty(meshPath) && AssetImporter.GetAtPath(meshPath) is ModelImporter)
                    {
                        report.modelAssetPaths.Add(meshPath);
                    }
                }
                report.materialSlots += smr.sharedMaterials != null ? smr.sharedMaterials.Length : 0;

                if (smr.bones != null)
                {
                    foreach (var b in smr.bones)
                    {
                        if (b != null) report.usedBones.Add(b);
                    }
                }
                CollectTexturesFromMaterials(smr.sharedMaterials, report.textureAssetPaths);
            }

            foreach (var mr in mrs)
            {
                var mf = mr.GetComponent<MeshFilter>();
                if (mf != null && mf.sharedMesh != null)
                {
                    report.triangles += mf.sharedMesh.triangles.Length / 3;
                    string meshPath = AssetDatabase.GetAssetPath(mf.sharedMesh);
                    if (!string.IsNullOrEmpty(meshPath) && AssetImporter.GetAtPath(meshPath) is ModelImporter)
                    {
                        report.modelAssetPaths.Add(meshPath);
                    }
                }
                report.materialSlots += mr.sharedMaterials != null ? mr.sharedMaterials.Length : 0;
                CollectTexturesFromMaterials(mr.sharedMaterials, report.textureAssetPaths);
            }

            report.boneCount = report.usedBones.Count;

            // Detect unused bones under Animator avatar root or avatar root
            Transform rigRoot = FindRigRoot(root, anims);
            if (rigRoot != null)
            {
                var allTransforms = rigRoot.GetComponentsInChildren<Transform>(includeInactiveBonesInUnusedCheck);
                foreach (var t in allTransforms)
                {
                    if (t == root.transform || t == rigRoot) continue;
                    if (!report.usedBones.Contains(t) && t.GetComponent<Renderer>() == null && t.GetComponent<Camera>() == null)
                    {
                        // Only treat as a candidate bone if it has no avatar descriptor or other major component
                        if (descriptorType == null || t.GetComponent(descriptorType) == null)
                        {
                            report.unusedBones.Add(t);
                        }
                    }
                }
            }

            // Detect unused blend shapes using AnimationClips referencing blendShape.*
            HashSet<string> animatedBlendShapes = CollectAnimatedBlendShapeNames(root);
            foreach (var smr in smrs)
            {
                if (smr.sharedMesh == null) continue;
                int count = smr.sharedMesh.blendShapeCount;
                var unusedIndices = new List<int>();
                for (int i = 0; i < count; i++)
                {
                    string shapeName = smr.sharedMesh.GetBlendShapeName(i);
                    if (!animatedBlendShapes.Contains(shapeName))
                    {
                        unusedIndices.Add(i);
                    }
                }
                if (unusedIndices.Count > 0)
                {
                    report.unusedBlendShapesByMesh[smr] = unusedIndices;
                }
            }

            // Texture memory estimate
            long totalBytes = 0;
            foreach (string texPath in report.textureAssetPaths)
            {
                var tex = AssetDatabase.LoadAssetAtPath<Texture>(texPath);
                if (tex != null)
                {
                    totalBytes += EstimateTextureBytes(tex);
                }
            }
            report.estimatedTextureMemoryMB = totalBytes / (1024f * 1024f);

            // SDK reflection counts
            if (physBoneBaseType != null || physBoneType != null)
            {
                Type targetPb = physBoneBaseType ?? physBoneType;
                var components = root.GetComponentsInChildren(targetPb, true);
                report.physBoneCount = components.Length;
                foreach (var comp in components)
                {
                    if (comp == null) continue;
                    var rootTransformProp = comp.GetType().GetProperty("rootTransform") ?? comp.GetType().GetProperty("RootTransform");
                    Transform pbRoot = rootTransformProp != null ? rootTransformProp.GetValue(comp) as Transform : ((Component)comp).transform;
                    if (pbRoot != null)
                    {
                        report.physBoneAffectedTransforms += pbRoot.GetComponentsInChildren<Transform>(true).Length;
                    }
                }
            }

            Type colliderType = FindTypeInLoadedAssemblies("VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBoneColliderBase")
                ?? FindTypeInLoadedAssemblies("VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBoneCollider");
            if (colliderType != null)
            {
                report.physBoneColliderCount = root.GetComponentsInChildren(colliderType, true).Length;
            }

            if (contactBaseType != null)
            {
                report.contactCount = root.GetComponentsInChildren(contactBaseType, true).Length;
            }

            ComputePerformanceRanks(report);
            return report;
        }

        private static void ComputePerformanceRanks(AvatarScanReport report)
        {
            // Published VRChat PC limits (Oct 2026): Excellent, Good, Medium, Poor; above Poor -> VeryPoor
            EvaluateMetric("Triangles", report.triangles, 32000, 70000, 70000, 70000, out var pcTris, out var pcTrisLim);
            EvaluateMetric("Texture Memory", report.estimatedTextureMemoryMB, 40f, 75f, 110f, 150f, out var pcTex, out var pcTexLim);
            EvaluateMetric("Skinned Meshes", report.skinnedMeshCount, 1, 2, 8, 16, out var pcSmr, out var pcSmrLim);
            EvaluateMetric("Material Slots", report.materialSlots, 4, 8, 16, 32, out var pcMat, out var pcMatLim);
            EvaluateMetric("Bones", report.boneCount, 75, 150, 256, 400, out var pcBone, out var pcBoneLim);
            EvaluateMetric("PhysBones", report.physBoneCount, 4, 8, 16, 32, out var pcPb, out var pcPbLim);
            EvaluateMetric("Contacts", report.contactCount, 8, 16, 24, 32, out var pcCon, out var pcConLim);

            var pcMetrics = new[]
            {
                (pcTris, pcTrisLim), (pcTex, pcTexLim), (pcSmr, pcSmrLim),
                (pcMat, pcMatLim), (pcBone, pcBoneLim), (pcPb, pcPbLim), (pcCon, pcConLim)
            };
            var worstPc = pcMetrics.OrderByDescending(m => m.Item1).First();
            report.pcRank = worstPc.Item1;
            report.pcBottleneck = worstPc.Item2;

            // Published VRChat Mobile/Quest limits (Oct 2026)
            EvaluateMetric("Triangles", report.triangles, 7500, 10000, 15000, 20000, out var qTris, out var qTrisLim);
            EvaluateMetric("Texture Memory", report.estimatedTextureMemoryMB, 10f, 18f, 25f, 40f, out var qTex, out var qTexLim);
            EvaluateMetric("Skinned Meshes", report.skinnedMeshCount, 1, 1, 2, 2, out var qSmr, out var qSmrLim);
            EvaluateMetric("Material Slots", report.materialSlots, 1, 1, 2, 4, out var qMat, out var qMatLim);
            EvaluateMetric("Bones", report.boneCount, 75, 90, 150, 150, out var qBone, out var qBoneLim);
            EvaluateMetric("PhysBones", report.physBoneCount, 0, 4, 6, 8, out var qPb, out var qPbLim);
            EvaluateMetric("Contacts", report.contactCount, 2, 4, 8, 16, out var qCon, out var qConLim);

            var qMetrics = new[]
            {
                (qTris, qTrisLim), (qTex, qTexLim), (qSmr, qSmrLim),
                (qMat, qMatLim), (qBone, qBoneLim), (qPb, qPbLim), (qCon, qConLim)
            };
            var worstQ = qMetrics.OrderByDescending(m => m.Item1).First();
            report.questRank = worstQ.Item1;
            report.questBottleneck = worstQ.Item2;
        }

        private static void EvaluateMetric(string name, float value, float exc, float good, float med, float poor, out PerformanceRank rank, out string label)
        {
            label = name;
            if (value <= exc) rank = PerformanceRank.Excellent;
            else if (value <= good) rank = PerformanceRank.Good;
            else if (value <= med) rank = PerformanceRank.Medium;
            else if (value <= poor) rank = PerformanceRank.Poor;
            else rank = PerformanceRank.VeryPoor;
        }

        private void BuildTextureChanges(AvatarScanReport report)
        {
            foreach (string path in report.textureAssetPaths)
            {
                var importer = AssetImporter.GetAtPath(path) as TextureImporter;
                if (importer == null) continue;

                TextureCategory cat = ClassifyTexture(path, importer);
                int targetMax = GetMaxSizeForCategory(cat);

                bool needsChange = importer.maxTextureSize != targetMax
                    || importer.textureCompression != textureCompression
                    || importer.streamingMipmaps != enableMipmapStreaming;

                if (syncAndroidOverrideForQuest)
                {
                    var androidSettings = importer.GetPlatformTextureSettings("Android");
                    int targetAndroidSize = Math.Min(targetMax, questMaxSizeCap);
                    if (!androidSettings.overridden || androidSettings.maxTextureSize != targetAndroidSize)
                    {
                        needsChange = true;
                    }
                }

                if (needsChange)
                {
                    string capturedPath = path;
                    int capturedMax = targetMax;
                    plannedChanges.Add(new PlannedChange
                    {
                        kind = ChangeKind.TextureImport,
                        targetLabel = Path.GetFileName(capturedPath),
                        summary = $"[{cat}] MaxSize={capturedMax}, Compression={textureCompression}, MipStreaming={enableMipmapStreaming}",
                        assetOrComponent = importer,
                        applyAction = () =>
                        {
                            var imp = AssetImporter.GetAtPath(capturedPath) as TextureImporter;
                            if (imp == null) return;
                            imp.maxTextureSize = capturedMax;
                            imp.textureCompression = textureCompression;
                            imp.streamingMipmaps = enableMipmapStreaming;

                            if (syncAndroidOverrideForQuest)
                            {
                                var android = imp.GetPlatformTextureSettings("Android");
                                android.overridden = true;
                                android.maxTextureSize = Math.Min(capturedMax, questMaxSizeCap);
                                imp.SetPlatformTextureSettings(android);
                            }
                            imp.SaveAndReimport();
                        }
                    });
                }
            }
        }

        private void BuildMeshChanges(AvatarScanReport report)
        {
            foreach (string path in report.modelAssetPaths)
            {
                var importer = AssetImporter.GetAtPath(path) as ModelImporter;
                if (importer == null) continue;

                bool needsReadWriteFix = disableMeshReadWrite && importer.isReadable;
                bool needsCompressionFix = importer.meshCompression != meshCompression;

                if (needsReadWriteFix || needsCompressionFix)
                {
                    string capturedPath = path;
                    plannedChanges.Add(new PlannedChange
                    {
                        kind = ChangeKind.MeshImport,
                        targetLabel = Path.GetFileName(capturedPath),
                        summary = $"ReadWrite={(disableMeshReadWrite ? "Off" : "Keep")}, Compression={meshCompression}",
                        assetOrComponent = importer,
                        applyAction = () =>
                        {
                            var imp = AssetImporter.GetAtPath(capturedPath) as ModelImporter;
                            if (imp == null) return;
                            if (disableMeshReadWrite) imp.isReadable = false;
                            imp.meshCompression = meshCompression;
                            imp.SaveAndReimport();
                        }
                    });
                }
            }
        }

        private void BuildRendererChanges(AvatarScanReport report)
        {
            foreach (var smr in report.skinnedMeshes)
            {
                if (smr == null) continue;
                bool diff = smr.shadowCastingMode != shadowCastingMode
                    || smr.receiveShadows != receiveShadows
                    || smr.lightProbeUsage != lightProbeUsage
                    || smr.updateWhenOffscreen != updateWhenOffscreen;

                if (diff)
                {
                    var target = smr;
                    plannedChanges.Add(new PlannedChange
                    {
                        kind = ChangeKind.RendererSettings,
                        targetLabel = target.name,
                        summary = $"Shadows={shadowCastingMode}, RecvShadows={receiveShadows}, Probes={lightProbeUsage}, Offscreen={updateWhenOffscreen}",
                        assetOrComponent = target,
                        applyAction = () =>
                        {
                            Undo.RecordObject(target, "VRC Avatar Prep - SkinnedMeshRenderer");
                            target.shadowCastingMode = shadowCastingMode;
                            target.receiveShadows = receiveShadows;
                            target.lightProbeUsage = lightProbeUsage;
                            target.updateWhenOffscreen = updateWhenOffscreen;
                            EditorUtility.SetDirty(target);
                        }
                    });
                }
            }

            foreach (var mr in report.basicMeshes)
            {
                if (mr == null) continue;
                bool diff = mr.shadowCastingMode != shadowCastingMode
                    || mr.receiveShadows != receiveShadows
                    || mr.lightProbeUsage != lightProbeUsage;

                if (diff)
                {
                    var target = mr;
                    plannedChanges.Add(new PlannedChange
                    {
                        kind = ChangeKind.RendererSettings,
                        targetLabel = target.name,
                        summary = $"Shadows={shadowCastingMode}, RecvShadows={receiveShadows}, Probes={lightProbeUsage}",
                        assetOrComponent = target,
                        applyAction = () =>
                        {
                            Undo.RecordObject(target, "VRC Avatar Prep - MeshRenderer");
                            target.shadowCastingMode = shadowCastingMode;
                            target.receiveShadows = receiveShadows;
                            target.lightProbeUsage = lightProbeUsage;
                            EditorUtility.SetDirty(target);
                        }
                    });
                }
            }
        }

        private void BuildAnimatorChanges(AvatarScanReport report)
        {
            foreach (var anim in report.animators)
            {
                if (anim == null || anim.cullingMode == animatorCullingMode) continue;
                var target = anim;
                plannedChanges.Add(new PlannedChange
                {
                    kind = ChangeKind.AnimatorCulling,
                    targetLabel = target.name,
                    summary = $"CullingMode -> {animatorCullingMode}",
                    assetOrComponent = target,
                    applyAction = () =>
                    {
                        Undo.RecordObject(target, "VRC Avatar Prep - Animator Culling");
                        target.cullingMode = animatorCullingMode;
                        EditorUtility.SetDirty(target);
                    }
                });
            }
        }

        private void BuildUnusedBlendShapeChanges(AvatarScanReport report)
        {
            foreach (var kvp in report.unusedBlendShapesByMesh)
            {
                var smr = kvp.Key;
                var indices = kvp.Value;
                if (smr == null || smr.sharedMesh == null || indices.Count == 0) continue;

                Mesh mesh = smr.sharedMesh;
                string names = string.Join(", ", indices.Take(5).Select(i => mesh.GetBlendShapeName(i)));
                if (indices.Count > 5) names += ", ...";

                plannedChanges.Add(new PlannedChange
                {
                    kind = ChangeKind.UnusedBlendShapes,
                    targetLabel = mesh.name,
                    summary = $"Strip {indices.Count} unused blend shape(s): {names}",
                    assetOrComponent = mesh,
                    applyAction = () => StripUnusedBlendShapesOnMesh(smr, indices)
                });
            }
        }

        private void BuildUnusedBoneChanges(AvatarScanReport report)
        {
            foreach (var bone in report.unusedBones)
            {
                if (bone == null || !bone.gameObject.activeSelf) continue;
                Transform target = bone;
                plannedChanges.Add(new PlannedChange
                {
                    kind = ChangeKind.UnusedBones,
                    targetLabel = target.name,
                    summary = "Set GameObject inactive (unused by mesh bone weights)",
                    assetOrComponent = target.gameObject,
                    applyAction = () =>
                    {
                        Undo.RecordObject(target.gameObject, "VRC Avatar Prep - Disable Unused Bone");
                        target.gameObject.SetActive(false);
                        EditorUtility.SetDirty(target.gameObject);
                    }
                });
            }
        }

        private void StripUnusedBlendShapesOnMesh(SkinnedMeshRenderer smr, List<int> unusedIndices)
        {
            Mesh src = smr.sharedMesh;
            if (src == null) return;

            var unusedSet = new HashSet<int>(unusedIndices);
            int oldCount = src.blendShapeCount;
            int newCount = oldCount - unusedSet.Count;
            if (newCount < 0) return;

            Mesh clone = UnityEngine.Object.Instantiate(src);
            clone.name = src.name + "_Stripped";
            clone.ClearBlendShapes();

            int vertCount = src.vertexCount;
            Vector3[] deltaV = new Vector3[vertCount];
            Vector3[] deltaN = new Vector3[vertCount];
            Vector3[] deltaT = new Vector3[vertCount];

            for (int s = 0; s < oldCount; s++)
            {
                if (unusedSet.Contains(s)) continue;
                string shapeName = src.GetBlendShapeName(s);
                int frameCount = src.GetBlendShapeFrameCount(s);
                for (int f = 0; f < frameCount; f++)
                {
                    float weight = src.GetBlendShapeFrameWeight(s, f);
                    src.GetBlendShapeFrameVertices(s, f, deltaV, deltaN, deltaT);
                    clone.AddBlendShapeFrame(shapeName, weight, deltaV, deltaN, deltaT);
                }
            }

            string origPath = AssetDatabase.GetAssetPath(src);
            string targetPath;
            if (!string.IsNullOrEmpty(origPath) && origPath.EndsWith(".asset", StringComparison.OrdinalIgnoreCase))
            {
                targetPath = origPath;
                EditorUtility.CopySerialized(clone, src);
                EditorUtility.SetDirty(src);
            }
            else
            {
                string folder = string.IsNullOrEmpty(origPath) ? "Assets" : Path.GetDirectoryName(origPath).Replace('\\', '/');
                if (!AssetDatabase.IsValidFolder(folder)) folder = "Assets";
                targetPath = AssetDatabase.GenerateUniqueAssetPath($"{folder}/{src.name}_Clean.asset");
                AssetDatabase.CreateAsset(clone, targetPath);
                Mesh saved = AssetDatabase.LoadAssetAtPath<Mesh>(targetPath);
                Undo.RecordObject(smr, "VRC Avatar Prep - Assign Stripped Mesh");
                smr.sharedMesh = saved;
                EditorUtility.SetDirty(smr);
            }
        }

        private void ApplyPlannedChanges()
        {
            if (plannedChanges.Count == 0) return;

            var snapshot = CaptureSnapshotBeforeApply();
            lastAppliedLogLines.Clear();
            lastAppliedLogLines.Add($"VRChat Avatar Prep Log - {DateTime.UtcNow:yyyy-MM-dd HH:mm:ss} UTC");
            lastAppliedLogLines.Add($"Avatar: {(avatarRoot != null ? avatarRoot.name : "(none)")}");
            lastAppliedLogLines.Add($"Total planned changes: {plannedChanges.Count}");
            lastAppliedLogLines.Add(new string('-', 60));

            int appliedCount = 0;
            try
            {
                AssetDatabase.StartAssetEditing();
                for (int i = 0; i < plannedChanges.Count; i++)
                {
                    PlannedChange change = plannedChanges[i];
                    EditorUtility.DisplayProgressBar("VRChat Avatar Prep", change.targetLabel, (float)i / plannedChanges.Count);
                    change.applyAction?.Invoke();
                    appliedCount++;
                    lastAppliedLogLines.Add($"[OK] {change.kind} | {change.targetLabel} | {change.summary}");
                }
            }
            finally
            {
                AssetDatabase.StopAssetEditing();
                EditorUtility.ClearProgressBar();
                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();
            }

            lastUndoSnapshotPath = SaveSnapshotToDisk(snapshot);
            lastLogPath = SaveLogToDisk(lastAppliedLogLines);

            RunScanAndPreview();
            statusMessage = $"Applied {appliedCount} changes. Log saved to '{lastLogPath}'.";
        }

        private UndoSessionSnapshot CaptureSnapshotBeforeApply()
        {
            var snap = new UndoSessionSnapshot
            {
                createdUtc = DateTime.UtcNow.ToString("o"),
                avatarName = avatarRoot != null ? avatarRoot.name : string.Empty
            };

            if (currentReport == null) return snap;

            foreach (string path in currentReport.textureAssetPaths)
            {
                var imp = AssetImporter.GetAtPath(path) as TextureImporter;
                if (imp == null) continue;
                var android = imp.GetPlatformTextureSettings("Android");
                snap.textures.Add(new TextureSnapshotEntry
                {
                    assetPath = path,
                    maxTextureSize = imp.maxTextureSize,
                    compression = imp.textureCompression,
                    streamingMipmaps = imp.streamingMipmaps,
                    androidOverrideEnabled = android.overridden,
                    androidMaxTextureSize = android.maxTextureSize,
                    androidFormat = android.format
                });
            }

            if (backupMeshesBeforeStripping)
            {
                Directory.CreateDirectory(SnapshotDir);
            }

            foreach (var kvp in currentReport.unusedBlendShapesByMesh)
            {
                Mesh m = kvp.Key != null ? kvp.Key.sharedMesh : null;
                if (m == null) continue;
                string path = AssetDatabase.GetAssetPath(m);
                if (string.IsNullOrEmpty(path)) continue;

                string backupPath = string.Empty;
                if (backupMeshesBeforeStripping)
                {
                    string safeName = $"{Guid.NewGuid():N}_{m.name}.asset";
                    backupPath = Path.Combine(SnapshotDir, safeName).Replace('\\', '/');
                    Mesh copy = UnityEngine.Object.Instantiate(m);
                    AssetDatabase.CreateAsset(copy, backupPath);
                }

                snap.meshes.Add(new MeshImportSnapshotEntry
                {
                    assetPath = path,
                    isReadable = AssetImporter.GetAtPath(path) is ModelImporter mi && mi.isReadable,
                    meshCompression = AssetImporter.GetAtPath(path) is ModelImporter mi2 ? mi2.meshCompression : ModelImporterMeshCompression.Off,
                    backupMeshAssetPath = backupPath
                });
            }

            return snap;
        }

        private void UndoLastApply()
        {
            if (string.IsNullOrEmpty(lastUndoSnapshotPath) || !File.Exists(lastUndoSnapshotPath))
            {
                statusMessage = "No undo snapshot found.";
                return;
            }

            string json = File.ReadAllText(lastUndoSnapshotPath);
            var snap = JsonUtility.FromJson<UndoSessionSnapshot>(json);
            if (snap == null)
            {
                statusMessage = "Could not read undo snapshot.";
                return;
            }

            Undo.PerformUndo();

            foreach (var t in snap.textures)
            {
                var imp = AssetImporter.GetAtPath(t.assetPath) as TextureImporter;
                if (imp == null) continue;
                imp.maxTextureSize = t.maxTextureSize;
                imp.textureCompression = t.compression;
                imp.streamingMipmaps = t.streamingMipmaps;
                var android = imp.GetPlatformTextureSettings("Android");
                android.overridden = t.androidOverrideEnabled;
                android.maxTextureSize = t.androidMaxTextureSize;
                imp.SetPlatformTextureSettings(android);
                imp.SaveAndReimport();
            }

            foreach (var m in snap.meshes)
            {
                if (!string.IsNullOrEmpty(m.backupMeshAssetPath))
                {
                    var backupMesh = AssetDatabase.LoadAssetAtPath<Mesh>(m.backupMeshAssetPath);
                    var currentMesh = AssetDatabase.LoadAssetAtPath<Mesh>(m.assetPath);
                    if (backupMesh != null && currentMesh != null && m.assetPath.EndsWith(".asset", StringComparison.OrdinalIgnoreCase))
                    {
                        EditorUtility.CopySerialized(backupMesh, currentMesh);
                        EditorUtility.SetDirty(currentMesh);
                    }
                }
            }

            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            RunScanAndPreview();
            statusMessage = "Restored snapshot and performed Unity Undo.";
        }

        private static string SaveSnapshotToDisk(UndoSessionSnapshot snapshot)
        {
            Directory.CreateDirectory(SnapshotDir);
            string filePath = Path.Combine(SnapshotDir, $"snapshot_{DateTime.UtcNow:yyyyMMdd_HHmmss}.json").Replace('\\', '/');
            File.WriteAllText(filePath, JsonUtility.ToJson(snapshot, true));
            return filePath;
        }

        private string SaveLogToDisk(List<string> lines)
        {
            string dir = string.IsNullOrWhiteSpace(logDirectory) ? DefaultLogDir : logDirectory.Trim();
            Directory.CreateDirectory(dir);
            string filePath = Path.Combine(dir, $"vrc_avatar_prep_{DateTime.Now:yyyyMMdd_HHmmss}.txt").Replace('\\', '/');
            File.WriteAllLines(filePath, lines, Encoding.UTF8);
            AssetDatabase.Refresh();
            return filePath;
        }

        private static TextureCategory ClassifyTexture(string assetPath, TextureImporter importer)
        {
            if (importer.textureType == TextureImporterType.NormalMap) return TextureCategory.Normal;
            string lower = assetPath.ToLowerInvariant();
            if (lower.Contains("_mask") || lower.Contains("metallic") || lower.Contains("orm") || lower.Contains("rma"))
                return TextureCategory.Mask;
            if (lower.Contains("emiss") || lower.Contains("glow") || lower.Contains("emission"))
                return TextureCategory.Emission;
            if (lower.Contains("albedo") || lower.Contains("diffuse") || lower.Contains("basecolor") || lower.Contains("color"))
                return TextureCategory.Albedo;
            return TextureCategory.Other;
        }

        private int GetMaxSizeForCategory(TextureCategory category)
        {
            switch (category)
            {
                case TextureCategory.Albedo: return albedoMaxSize;
                case TextureCategory.Normal: return normalMaxSize;
                case TextureCategory.Mask: return maskMaxSize;
                case TextureCategory.Emission: return emissionMaxSize;
                default: return otherMaxSize;
            }
        }

        private static void CollectTexturesFromMaterials(Material[] materials, HashSet<string> paths)
        {
            if (materials == null) return;
            foreach (var mat in materials)
            {
                if (mat == null || mat.shader == null) continue;
                int propCount = ShaderUtil.GetPropertyCount(mat.shader);
                for (int i = 0; i < propCount; i++)
                {
                    if (ShaderUtil.GetPropertyType(mat.shader, i) == ShaderUtil.ShaderPropertyType.TexEnv)
                    {
                        string propName = ShaderUtil.GetPropertyName(mat.shader, i);
                        Texture tex = mat.GetTexture(propName);
                        if (tex != null)
                        {
                            string p = AssetDatabase.GetAssetPath(tex);
                            if (!string.IsNullOrEmpty(p)) paths.Add(p);
                        }
                    }
                }
            }
        }

        private static HashSet<string> CollectAnimatedBlendShapeNames(GameObject root)
        {
            var result = new HashSet<string>(StringComparer.Ordinal);
            string[] clipGuids = AssetDatabase.FindAssets("t:AnimationClip");
            foreach (string guid in clipGuids)
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                var clip = AssetDatabase.LoadAssetAtPath<AnimationClip>(path);
                if (clip == null) continue;
                foreach (var binding in AnimationUtility.GetCurveBindings(clip))
                {
                    if (binding.propertyName.StartsWith("blendShape.", StringComparison.Ordinal))
                    {
                        result.Add(binding.propertyName.Substring("blendShape.".Length));
                    }
                }
            }
            return result;
        }

        private static Transform FindRigRoot(GameObject root, Animator[] animators)
        {
            foreach (var anim in animators)
            {
                if (anim != null && anim.avatar != null && anim.isHuman)
                {
                    Transform hips = anim.GetBoneTransform(HumanBodyBones.Hips);
                    if (hips != null && hips.parent != null) return hips.parent;
                }
            }
            return root.transform;
        }

        private static long EstimateTextureBytes(Texture tex)
        {
            if (tex is Texture2D t2d)
            {
                int mipCount = Mathf.Max(1, t2d.mipmapCount);
                long baseBytes = (long)t2d.width * t2d.height * 4;
                return (long)(baseBytes * (mipCount > 1 ? 1.33f : 1f));
            }
            return (long)tex.width * tex.height * 4;
        }

        private static Type FindTypeInLoadedAssemblies(string fullName)
        {
            foreach (Assembly asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                try
                {
                    Type t = asm.GetType(fullName, false);
                    if (t != null) return t;
                }
                catch
                {
                    // Ignore dynamic or restricted assemblies
                }
            }
            return null;
        }
    }
}