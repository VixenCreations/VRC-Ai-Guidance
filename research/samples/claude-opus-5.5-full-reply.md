**1. The C# file** (`Assets/Editor/AvatarUploadPrep.cs`)

```csharp
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Profiling;
using UnityEngine.Rendering;

namespace AvatarUploadTools
{
    static class Vrc
    {
        public const string Descriptor = "VRC.SDK3.Avatars.Components.VRCAvatarDescriptor";
        public const string PhysBone = "VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBone";
        public const string Collider = "VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBoneCollider";
        public const string Sender = "VRC.SDK3.Dynamics.Contact.Components.VRCContactSender";
        public const string Receiver = "VRC.SDK3.Dynamics.Contact.Components.VRCContactReceiver";

        static readonly Dictionary<string, Type> cache = new Dictionary<string, Type>();

        public static Type Find(string fullName)
        {
            if (cache.TryGetValue(fullName, out var found)) return found;
            Type type = null;
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                type = asm.GetType(fullName, false);
                if (type != null) break;
            }
            cache[fullName] = type;
            return type;
        }

        public static bool Installed => Find(Descriptor) != null;

        public static object Get(object target, string field)
        {
            if (target == null) return null;
            var f = target.GetType().GetField(field, BindingFlags.Public | BindingFlags.Instance);
            return f?.GetValue(target);
        }
    }

    public class AvatarUploadPrepWindow : EditorWindow
    {
        enum Rank { Excellent, Good, Medium, Poor, VeryPoor }

        class Stat
        {
            public string Label, Tip, Shown;
            public double Value;
            public float[] Pc, Quest;
        }

        class Change
        {
            public string Category, Text, ImporterPath;
            public Action Apply, Revert;
        }

        const string UndoName = "Avatar Upload Prep";
        static readonly string[] Platforms = { "Standalone", "Android" };
        static readonly int[] Sizes = { 256, 512, 1024, 2048, 4096 };
        static readonly GUIContent[] SizeLabels = Sizes.Select(s => new GUIContent(s.ToString())).ToArray();
        static readonly int[] CompValues =
        {
            (int)TextureImporterCompression.Uncompressed, (int)TextureImporterCompression.CompressedLQ,
            (int)TextureImporterCompression.Compressed, (int)TextureImporterCompression.CompressedHQ
        };
        static readonly GUIContent[] CompLabels =
        {
            new GUIContent("None (largest files)"), new GUIContent("Low quality (smallest)"),
            new GUIContent("Normal quality"), new GUIContent("High quality")
        };
        static readonly int[] ProbeValues = { (int)LightProbeUsage.Off, (int)LightProbeUsage.BlendProbes };
        static readonly GUIContent[] ProbeLabels = { new GUIContent("Off"), new GUIContent("Use light probes") };
        static readonly int[] CullValues =
        {
            (int)AnimatorCullingMode.AlwaysAnimate, (int)AnimatorCullingMode.CullUpdateTransforms,
            (int)AnimatorCullingMode.CullCompletely
        };
        static readonly GUIContent[] CullLabels =
        {
            new GUIContent("Keep animating"), new GUIContent("Pause bone movement"), new GUIContent("Stop completely")
        };

        [SerializeField] GameObject avatar;
        List<Stat> stats;
        List<Change> preview;
        List<Change> lastApplied;
        List<string> createdAssets = new List<string>();
        int lastGroup = -1;
        string lastLogPath;
        Vector2 scroll, previewScroll;

        bool doTextures, texSize = true, texCompression, texStreaming = true;
        int maxColor = 2048, maxNormal = 2048, maxMask = 1024;
        TextureImporterCompression compression = TextureImporterCompression.Compressed;

        bool doMeshes, meshRW = true, meshComp;
        bool readWrite;
        ModelImporterMeshCompression meshCompression = ModelImporterMeshCompression.Low;

        bool doRenderers, rShadows, rProbes = true, rOffscreen = true;
        ShadowCastingMode castShadows = ShadowCastingMode.On;
        bool receiveShadows = true;
        LightProbeUsage probes = LightProbeUsage.BlendProbes;
        bool updateOffscreen;

        bool doAnimator;
        AnimatorCullingMode culling = AnimatorCullingMode.AlwaysAnimate;

        bool doBlendShapes;
        string keepWords = "vrc.";

        bool doBones;

        [MenuItem("Tools/Avatar Upload Prep")]
        static void Open()
        {
            var w = GetWindow<AvatarUploadPrepWindow>("Avatar Upload Prep");
            w.minSize = new Vector2(460, 500);
        }

        void OnGUI()
        {
            scroll = EditorGUILayout.BeginScrollView(scroll);
            DrawBody();
            EditorGUILayout.EndScrollView();
        }

        void DrawBody()
        {
            Header("1. Pick your avatar");
            Help("Drag your avatar from the Hierarchy into the box. Use the top object, the one that holds the VRChat Avatar Descriptor.");
            EditorGUI.BeginChangeCheck();
            avatar = (GameObject)EditorGUILayout.ObjectField(
                new GUIContent("Avatar", "The top object of your avatar in the scene."), avatar, typeof(GameObject), true);
            if (EditorGUI.EndChangeCheck()) { stats = null; preview = null; }
            if (avatar == null) return;
            if (EditorUtility.IsPersistent(avatar))
            {
                EditorGUILayout.HelpBox("This is a file from the Project window. Drag the avatar from the Hierarchy instead.", MessageType.Warning);
                return;
            }
            if (!Vrc.Installed)
                EditorGUILayout.HelpBox("The VRChat Avatars SDK was not found. PhysBone and contact counts are skipped.", MessageType.Info);

            Header("2. Check your avatar");
            if (GUILayout.Button(new GUIContent("Scan", "Count what is on the avatar and show the rank VRChat would give it."), GUILayout.Height(24)))
                Scan();
            DrawStats();

            Header("3. Choose what to fix");
            Help("Each fix is off until you turn it on. Turn on one at a time if you want to see what each one does.");
            EditorGUI.BeginChangeCheck();
            DrawOptions();
            if (EditorGUI.EndChangeCheck()) preview = null;

            Header("4. Preview and apply");
            DrawPreview();

            Header("5. Undo and log");
            using (new EditorGUI.DisabledScope(lastApplied == null))
            {
                if (GUILayout.Button(new GUIContent("Undo last Apply", "Put back every setting the last Apply changed.")))
                    EditorApplication.delayCall += UndoLastApply;
            }
            Help(lastApplied == null
                ? "After you press Apply, this button puts everything back. It works until Unity reloads scripts or you close this window."
                : "Puts back the settings and objects from the last Apply.");
            if (!string.IsNullOrEmpty(lastLogPath))
            {
                Help("Log saved to: " + lastLogPath);
                if (GUILayout.Button(new GUIContent("Show log file", "Open the folder that holds the log."))) EditorUtility.RevealInFinder(lastLogPath);
            }
        }

        void DrawStats()
        {
            if (stats == null) { Help("Press Scan to see your avatar's numbers."); return; }
            Rank pc = Rank.Excellent, quest = Rank.Excellent;
            foreach (var s in stats)
            {
                if (s.Pc == null) continue;
                pc = (Rank)Math.Max((int)pc, (int)RankOf(s.Value, s.Pc));
                quest = (Rank)Math.Max((int)quest, (int)RankOf(s.Value, s.Quest));
            }
            EditorGUILayout.LabelField($"Performance rank:   PC {RankName(pc)}   |   Quest {RankName(quest)}", EditorStyles.boldLabel);
            using (new EditorGUILayout.HorizontalScope())
            {
                EditorGUILayout.LabelField("What", EditorStyles.miniBoldLabel, GUILayout.Width(170));
                EditorGUILayout.LabelField("Count", EditorStyles.miniBoldLabel, GUILayout.Width(110));
                EditorGUILayout.LabelField("PC", EditorStyles.miniBoldLabel, GUILayout.Width(80));
                EditorGUILayout.LabelField("Quest", EditorStyles.miniBoldLabel, GUILayout.Width(80));
            }
            foreach (var s in stats)
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    EditorGUILayout.LabelField(new GUIContent(s.Label, s.Tip), GUILayout.Width(170));
                    EditorGUILayout.LabelField(s.Shown, GUILayout.Width(110));
                    EditorGUILayout.LabelField(s.Pc == null ? "-" : RankName(RankOf(s.Value, s.Pc)), GUILayout.Width(80));
                    EditorGUILayout.LabelField(s.Quest == null ? "-" : RankName(RankOf(s.Value, s.Quest)), GUILayout.Width(80));
                }
            }
            Help("The overall rank is the worst rank of any line. Limits are the ones VRChat publishes for PC and Quest. Texture memory is an estimate based on the current build platform. On Quest, Very Poor avatars are hidden from other players and a fallback is shown instead.");
        }

        void DrawOptions()
        {
            doTextures = Section("Texture settings", "Change how your texture files are imported.",
                "Smaller and compressed textures download faster and use less memory. Texture files can be shared with other avatars, so the change applies everywhere the file is used.", doTextures);
            if (doTextures)
            {
                using (new EditorGUI.IndentLevelScope())
                {
                    texSize = Sub("Limit texture size", "Lower textures that are bigger than the size you pick. Smaller textures are never made bigger.", texSize);
                    if (texSize)
                    {
                        maxColor = EditorGUILayout.IntPopup(new GUIContent("Color textures", "Largest size for textures that hold colors, like skin or clothing."), maxColor, SizeLabels, Sizes);
                        maxNormal = EditorGUILayout.IntPopup(new GUIContent("Normal maps", "Largest size for normal maps, the purple textures that add surface detail."), maxNormal, SizeLabels, Sizes);
                        maxMask = EditorGUILayout.IntPopup(new GUIContent("Masks and other data", "Largest size for black and white or data textures, like masks and emission masks."), maxMask, SizeLabels, Sizes);
                    }
                    texCompression = Sub("Set compression", "Choose how much texture files are compressed.", texCompression);
                    if (texCompression)
                        compression = (TextureImporterCompression)EditorGUILayout.IntPopup(new GUIContent("Compression", "Normal quality suits most avatars. High quality looks cleaner and uses more memory."), (int)compression, CompLabels, CompValues);
                    texStreaming = Sub("Turn on mipmap streaming", "Lets VRChat load only the texture detail it needs. VRChat warns when this is off.", texStreaming);
                }
            }

            doMeshes = Section("Mesh settings", "Change how your model files are imported.",
                "These settings are stored on the model file (for example .fbx), so they apply everywhere that file is used.", doMeshes);
            if (doMeshes)
            {
                using (new EditorGUI.IndentLevelScope())
                {
                    meshRW = Sub("Set Read/Write", "Read/Write keeps an extra copy of the mesh in memory. Avatars rarely need it.", meshRW);
                    if (meshRW) readWrite = EditorGUILayout.Toggle(new GUIContent("Read/Write on", "Leave this off unless a tool on your avatar asks for it."), readWrite);
                    meshComp = Sub("Set mesh compression", "Makes the model smaller in the upload. Strong compression can move vertices a little.", meshComp);
                    if (meshComp) meshCompression = (ModelImporterMeshCompression)EditorGUILayout.EnumPopup(new GUIContent("Compression", "Low is safe for most avatars. Try a higher level only if the avatar still looks right."), meshCompression);
                }
            }

            doRenderers = Section("Renderer settings", "Change settings on each mesh object in the avatar.",
                "These are saved in your scene on the avatar itself.", doRenderers);
            if (doRenderers)
            {
                using (new EditorGUI.IndentLevelScope())
                {
                    rShadows = Sub("Set shadows", "Choose whether meshes cast and receive shadows.", rShadows);
                    if (rShadows)
                    {
                        castShadows = (ShadowCastingMode)EditorGUILayout.EnumPopup(new GUIContent("Cast shadows", "On lets the avatar throw a shadow in worlds that have shadows."), castShadows);
                        receiveShadows = EditorGUILayout.Toggle(new GUIContent("Receive shadows", "Lets shadows from the world fall on the avatar."), receiveShadows);
                    }
                    rProbes = Sub("Set light probes", "Light probes let the avatar pick up the lighting of the world around it.", rProbes);
                    if (rProbes) probes = (LightProbeUsage)EditorGUILayout.IntPopup(new GUIContent("Light probes", "Use light probes is the normal choice for avatars."), (int)probes, ProbeLabels, ProbeValues);
                    rOffscreen = Sub("Set update when offscreen", "Controls whether skinned meshes keep moving when no camera sees them.", rOffscreen);
                    if (rOffscreen) updateOffscreen = EditorGUILayout.Toggle(new GUIContent("Update when offscreen", "Leave off to save work. Turn on only if parts of the avatar vanish at the edge of the view."), updateOffscreen);
                }
            }

            doAnimator = Section("Animator offscreen setting", "Choose what the avatar's Animator does when no camera sees it.",
                "Keep animating is the safe choice: gestures and toggles stay correct when you look away.", doAnimator);
            if (doAnimator)
            {
                using (new EditorGUI.IndentLevelScope())
                    culling = (AnimatorCullingMode)EditorGUILayout.IntPopup(new GUIContent("When offscreen", "Pause or stop saves a little work but can freeze the avatar in a wrong pose."), (int)culling, CullLabels, CullValues);
            }

            doBlendShapes = Section("Remove unused blend shapes", "Remove shape keys that no animation, viseme or current setting uses.",
                "Makes a trimmed copy of each mesh in Assets/AvatarUploadPrep. Your model file is not changed. Shapes that are set above zero, used for lip sync, or animated anywhere on the avatar are kept.", doBlendShapes);
            if (doBlendShapes)
            {
                using (new EditorGUI.IndentLevelScope())
                    keepWords = EditorGUILayout.TextField(new GUIContent("Always keep names with", "Shapes whose names contain any of these words are kept. Separate words with commas, for example shapes a dance world uses."), keepWords);
            }

            doBones = Section("Remove unused bones", "Remove bones that no mesh is attached to.",
                "Keeps any bone that a mesh, PhysBone, constraint, animation or other component needs, and every humanoid bone. Needs a Humanoid rig.", doBones);
        }

        void DrawPreview()
        {
            if (GUILayout.Button(new GUIContent("Preview changes", "List every change the fixes above would make. Nothing is written yet."), GUILayout.Height(24)))
                BuildPreview();
            if (preview == null) { Help("Turn on the fixes you want, then press Preview changes."); return; }
            if (preview.Count == 0)
            {
                EditorGUILayout.HelpBox("Nothing to change. Your avatar already matches these settings.", MessageType.Info);
                return;
            }
            int real = preview.Count(c => c.Apply != null);
            EditorGUILayout.LabelField($"{real} change(s) ready", EditorStyles.boldLabel);
            previewScroll = EditorGUILayout.BeginScrollView(previewScroll, GUILayout.MaxHeight(260));
            foreach (var group in preview.GroupBy(c => c.Category))
            {
                EditorGUILayout.LabelField(group.Key, EditorStyles.miniBoldLabel);
                foreach (var c in group)
                    EditorGUILayout.LabelField((c.Apply == null ? "   Skipped: " : "   - ") + c.Text, EditorStyles.wordWrappedMiniLabel);
            }
            EditorGUILayout.EndScrollView();
            using (new EditorGUI.DisabledScope(real == 0))
            {
                if (GUILayout.Button(new GUIContent("Apply", "Write every change in the list above."), GUILayout.Height(28)))
                    EditorApplication.delayCall += ApplyChanges;
            }
            Help("Save your scene or make a backup first. If you change the avatar after previewing, press Preview changes again.");
        }

        void Scan()
        {
            if (avatar == null) return;
            stats = new List<Stat>();
            var smrs = avatar.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            var mrs = avatar.GetComponentsInChildren<MeshRenderer>(true);
            long tris = 0;
            int slots = 0;
            var bones = new HashSet<Transform>();
            var meshes = new HashSet<Mesh>();
            foreach (var s in smrs)
            {
                slots += s.sharedMaterials.Length;
                if (s.sharedMesh != null) { tris += Triangles(s.sharedMesh); meshes.Add(s.sharedMesh); }
                foreach (var b in s.bones) if (b != null) bones.Add(b);
            }
            foreach (var r in mrs)
            {
                slots += r.sharedMaterials.Length;
                var f = r.GetComponent<MeshFilter>();
                if (f != null && f.sharedMesh != null) tris += Triangles(f.sharedMesh);
            }
            long texBytes = 0;
            foreach (var t in AvatarTextures()) texBytes += TextureBytes(t);
            double texMB = texBytes / 1048576.0;

            AddStat("Triangles", "How many triangles all meshes have, hidden ones included.", tris, tris.ToString("N0"),
                new float[] { 32000, 70000, 70000, 70000 }, new float[] { 7500, 10000, 15000, 20000 });
            AddStat("Texture memory", "About how much memory the avatar's textures use once loaded.", texMB, texMB.ToString("0.0") + " MB",
                new float[] { 40, 75, 110, 150 }, new float[] { 10, 18, 25, 40 });
            AddStat("Skinned meshes", "Meshes that bend with bones, like the body and clothing.", smrs.Length, smrs.Length.ToString(),
                new float[] { 1, 2, 8, 16 }, new float[] { 1, 1, 2, 2 });
            AddStat("Basic meshes", "Meshes that do not bend, like rigid props.", mrs.Length, mrs.Length.ToString(),
                new float[] { 4, 8, 16, 24 }, new float[] { 1, 1, 2, 2 });
            AddStat("Material slots", "Every material slot on every mesh. Each one is drawn separately.", slots, slots.ToString(),
                new float[] { 4, 8, 16, 32 }, new float[] { 1, 1, 2, 4 });
            AddStat("Bones", "Bones that meshes are attached to.", bones.Count, bones.Count.ToString(),
                new float[] { 75, 150, 256, 400 }, new float[] { 75, 90, 150, 150 });
            int shapes = meshes.Sum(m => m.blendShapeCount);
            AddStat("Blend shapes", "Shape keys on all skinned meshes. Not ranked, but each one adds to file size.", shapes, shapes.ToString(), null, null);

            var pbType = Vrc.Find(Vrc.PhysBone);
            if (pbType == null)
            {
                AddStat("PhysBones", "Needs the VRChat Avatars SDK.", 0, "needs SDK", null, null);
                AddStat("Contacts", "Needs the VRChat Avatars SDK.", 0, "needs SDK", null, null);
                return;
            }
            var pbs = avatar.GetComponentsInChildren(pbType, true);
            int affected = pbs.Sum(PhysBoneTransforms);
            int colliders = CountComponents(Vrc.Collider);
            int contacts = CountComponents(Vrc.Sender) + CountComponents(Vrc.Receiver);
            AddStat("PhysBone components", "PhysBone components that make hair, tails and clothing move.", pbs.Length, pbs.Length.ToString(),
                new float[] { 4, 8, 16, 32 }, new float[] { 0, 4, 6, 8 });
            AddStat("PhysBone bones (about)", "Bones moved by PhysBones. This is an estimate.", affected, affected.ToString(),
                new float[] { 16, 64, 128, 256 }, new float[] { 0, 16, 32, 64 });
            AddStat("PhysBone colliders", "Colliders that PhysBones bump into.", colliders, colliders.ToString(),
                new float[] { 4, 8, 16, 32 }, new float[] { 0, 4, 8, 16 });
            AddStat("Contacts", "Contact senders and receivers, used for touch and interaction.", contacts, contacts.ToString(),
                new float[] { 8, 16, 24, 32 }, new float[] { 2, 4, 8, 16 });
        }

        void AddStat(string label, string tip, double value, string shown, float[] pc, float[] quest)
        {
            stats.Add(new Stat { Label = label, Tip = tip, Value = value, Shown = shown, Pc = pc, Quest = quest });
        }

        void BuildPreview()
        {
            if (avatar == null) return;
            preview = new List<Change>();
            if (doTextures) PlanTextures();
            if (doMeshes) PlanMeshes();
            if (doRenderers) PlanRenderers();
            if (doAnimator) PlanAnimators();
            if (doBlendShapes) PlanBlendShapes();
            if (doBones) PlanBones();
        }

        void PlanTextures()
        {
            foreach (var tex in AvatarTextures())
            {
                string path = AssetDatabase.GetAssetPath(tex);
                if (!(AssetImporter.GetAtPath(path) is TextureImporter imp)) continue;
                string kind;
                int max;
                if (imp.textureType == TextureImporterType.NormalMap) { kind = "normal map"; max = maxNormal; }
                else if (imp.textureType == TextureImporterType.Default && imp.sRGBTexture) { kind = "color"; max = maxColor; }
                else if (imp.textureType == TextureImporterType.Default || imp.textureType == TextureImporterType.SingleChannel) { kind = "mask"; max = maxMask; }
                else continue;

                var parts = new List<string>();
                int oldMax = imp.maxTextureSize;
                var oldComp = imp.textureCompression;
                bool oldStream = imp.streamingMipmaps;
                bool size = texSize && oldMax > max;
                if (size) parts.Add($"max size {oldMax} -> {max}");
                var platNames = new List<string>();
                var platOld = new List<int>();
                if (texSize)
                {
                    foreach (var p in Platforms)
                    {
                        var ps = imp.GetPlatformTextureSettings(p);
                        if (!ps.overridden || ps.maxTextureSize <= max) continue;
                        platNames.Add(p);
                        platOld.Add(ps.maxTextureSize);
                        parts.Add($"{p} max size {ps.maxTextureSize} -> {max}");
                    }
                }
                var comp = compression;
                bool setComp = texCompression && oldComp != comp;
                if (setComp) parts.Add($"compression {CompName(oldComp)} -> {CompName(comp)}");
                bool setStream = texStreaming && imp.mipmapEnabled && !oldStream;
                if (setStream) parts.Add("mipmap streaming on");
                if (parts.Count == 0) continue;

                preview.Add(new Change
                {
                    Category = "Textures",
                    ImporterPath = path,
                    Text = $"{Path.GetFileName(path)} ({kind}): {string.Join(", ", parts)}",
                    Apply = () =>
                    {
                        var t = (TextureImporter)AssetImporter.GetAtPath(path);
                        if (size) t.maxTextureSize = max;
                        if (setComp) t.textureCompression = comp;
                        if (setStream) t.streamingMipmaps = true;
                        foreach (var p in platNames) SetPlatformMax(t, p, max);
                    },
                    Revert = () =>
                    {
                        var t = (TextureImporter)AssetImporter.GetAtPath(path);
                        t.maxTextureSize = oldMax;
                        t.textureCompression = oldComp;
                        t.streamingMipmaps = oldStream;
                        for (int i = 0; i < platNames.Count; i++) SetPlatformMax(t, platNames[i], platOld[i]);
                    }
                });
            }
        }

        void PlanMeshes()
        {
            var paths = new HashSet<string>();
            foreach (var m in AvatarMeshes())
            {
                string p = AssetDatabase.GetAssetPath(m);
                if (!string.IsNullOrEmpty(p)) paths.Add(p);
            }
            foreach (var path in paths)
            {
                if (!(AssetImporter.GetAtPath(path) is ModelImporter imp)) continue;
                bool oldRW = imp.isReadable;
                var oldC = imp.meshCompression;
                bool rw = readWrite;
                var mc = meshCompression;
                bool setRW = meshRW && oldRW != rw;
                bool setMC = meshComp && oldC != mc;
                if (!setRW && !setMC) continue;
                var parts = new List<string>();
                if (setRW) parts.Add($"Read/Write {OnOff(oldRW)} -> {OnOff(rw)}");
                if (setMC) parts.Add($"mesh compression {oldC} -> {mc}");
                preview.Add(new Change
                {
                    Category = "Meshes",
                    ImporterPath = path,
                    Text = $"{Path.GetFileName(path)}: {string.Join(", ", parts)}",
                    Apply = () =>
                    {
                        var t = (ModelImporter)AssetImporter.GetAtPath(path);
                        if (setRW) t.isReadable = rw;
                        if (setMC) t.meshCompression = mc;
                    },
                    Revert = () =>
                    {
                        var t = (ModelImporter)AssetImporter.GetAtPath(path);
                        t.isReadable = oldRW;
                        t.meshCompression = oldC;
                    }
                });
            }
        }

        void PlanRenderers()
        {
            foreach (var r in avatar.GetComponentsInChildren<Renderer>(true))
            {
                var smr = r as SkinnedMeshRenderer;
                if (smr == null && !(r is MeshRenderer)) continue;
                var cast = castShadows;
                bool recv = receiveShadows;
                var probe = probes;
                bool off = updateOffscreen;
                bool a = rShadows && r.shadowCastingMode != cast;
                bool b = rShadows && r.receiveShadows != recv;
                bool c = rProbes && r.lightProbeUsage != probe;
                bool d = rOffscreen && smr != null && smr.updateWhenOffscreen != off;
                if (!(a || b || c || d)) continue;
                var parts = new List<string>();
                if (a) parts.Add($"cast shadows {r.shadowCastingMode} -> {cast}");
                if (b) parts.Add($"receive shadows {OnOff(r.receiveShadows)} -> {OnOff(recv)}");
                if (c) parts.Add($"light probes {r.lightProbeUsage} -> {probe}");
                if (d) parts.Add($"update when offscreen {OnOff(smr.updateWhenOffscreen)} -> {OnOff(off)}");
                preview.Add(new Change
                {
                    Category = "Renderers",
                    Text = $"{PathOf(r.transform)}: {string.Join(", ", parts)}",
                    Apply = () =>
                    {
                        Undo.RecordObject(r, UndoName);
                        if (a) r.shadowCastingMode = cast;
                        if (b) r.receiveShadows = recv;
                        if (c) r.lightProbeUsage = probe;
                        if (d) smr.updateWhenOffscreen = off;
                    }
                });
            }
        }

        void PlanAnimators()
        {
            var mode = culling;
            foreach (var an in avatar.GetComponentsInChildren<Animator>(true))
            {
                if (an.cullingMode == mode) continue;
                preview.Add(new Change
                {
                    Category = "Animator",
                    Text = $"{PathOf(an.transform)}: when offscreen {CullName(an.cullingMode)} -> {CullName(mode)}",
                    Apply = () => { Undo.RecordObject(an, UndoName); an.cullingMode = mode; }
                });
            }
        }

        void PlanBlendShapes()
        {
            ReadAnimations(out var animatedShapes, out _);
            var keep = keepWords.Split(',').Select(s => s.Trim()).Where(s => s.Length > 0).ToArray();
            var lipSync = new HashSet<string>();
            SkinnedMeshRenderer eyelids = null;
            var desc = Descriptor();
            if (desc != null)
            {
                if (Vrc.Get(desc, "VisemeBlendShapes") is string[] vis)
                    foreach (var v in vis) if (!string.IsNullOrEmpty(v)) lipSync.Add(v);
                eyelids = Vrc.Get(Vrc.Get(desc, "customEyeLookSettings"), "eyelidsSkinnedMesh") as SkinnedMeshRenderer;
            }

            var byMesh = new Dictionary<Mesh, List<SkinnedMeshRenderer>>();
            foreach (var s in avatar.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                if (s.sharedMesh == null || s.sharedMesh.blendShapeCount == 0) continue;
                if (!byMesh.TryGetValue(s.sharedMesh, out var list)) byMesh[s.sharedMesh] = list = new List<SkinnedMeshRenderer>();
                list.Add(s);
            }

            foreach (var kv in byMesh)
            {
                var mesh = kv.Key;
                var users = kv.Value;
                if (eyelids != null && users.Contains(eyelids))
                {
                    preview.Add(new Change { Category = "Blend shapes", Text = $"{mesh.name}: the avatar's eyelid settings point at its shapes by number, so it is left alone." });
                    continue;
                }
                var remove = new List<string>();
                for (int i = 0; i < mesh.blendShapeCount; i++)
                {
                    string n = mesh.GetBlendShapeName(i);
                    if (animatedShapes.Contains(n) || lipSync.Contains(n)) continue;
                    if (keep.Any(k => n.IndexOf(k, StringComparison.OrdinalIgnoreCase) >= 0)) continue;
                    if (users.Any(u => u.GetBlendShapeWeight(i) != 0f)) continue;
                    remove.Add(n);
                }
                if (remove.Count == 0) continue;
                var set = new HashSet<string>(remove);
                preview.Add(new Change
                {
                    Category = "Blend shapes",
                    Text = $"{mesh.name}: remove {remove.Count} of {mesh.blendShapeCount} shapes ({ShortList(remove)})",
                    Apply = () => TrimShapes(mesh, users, set)
                });
            }
        }

        void PlanBones()
        {
            var root = avatar.transform;
            var anim = avatar.GetComponent<Animator>();
            if (anim == null || !anim.isHuman || anim.GetBoneTransform(HumanBodyBones.Hips) == null)
            {
                preview.Add(new Change { Category = "Bones", Text = "The avatar needs a Humanoid rig so bones can be told apart from other objects." });
                return;
            }
            var hips = anim.GetBoneTransform(HumanBodyBones.Hips);
            var keep = new HashSet<Transform> { root, hips };
            for (int i = 0; i < (int)HumanBodyBones.LastBone; i++)
            {
                var b = anim.GetBoneTransform((HumanBodyBones)i);
                if (b != null) keep.Add(b);
            }
            foreach (var s in avatar.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                foreach (var b in s.bones) if (b != null) keep.Add(b);
                if (s.rootBone != null) keep.Add(s.rootBone);
            }
            foreach (var c in avatar.GetComponentsInChildren<Component>(true))
            {
                if (c == null || c is Transform) continue;
                keep.Add(c.transform);
                var it = new SerializedObject(c).GetIterator();
                while (it.Next(true))
                {
                    if (it.propertyType != SerializedPropertyType.ObjectReference) continue;
                    var o = it.objectReferenceValue;
                    if (o is GameObject g) keep.Add(g.transform);
                    else if (o is Component oc) keep.Add(oc.transform);
                }
            }
            var pbType = Vrc.Find(Vrc.PhysBone);
            if (pbType != null)
            {
                foreach (var pb in avatar.GetComponentsInChildren(pbType, true))
                {
                    var start = Vrc.Get(pb, "rootTransform") as Transform;
                    if (start == null) start = pb.transform;
                    foreach (var t in start.GetComponentsInChildren<Transform>(true)) keep.Add(t);
                }
            }
            ReadAnimations(out _, out var animatedPaths);

            var removable = new List<Transform>();
            MarkNeeded(hips, root, keep, animatedPaths, removable);
            foreach (var t in removable)
            {
                var target = t;
                int count = target.GetComponentsInChildren<Transform>(true).Length;
                preview.Add(new Change
                {
                    Category = "Bones",
                    Text = $"remove {PathOf(target)}" + (count > 1 ? $" and {count - 1} bone(s) under it" : ""),
                    Apply = () => { if (target != null) Undo.DestroyObjectImmediate(target.gameObject); }
                });
            }
        }

        bool MarkNeeded(Transform t, Transform root, HashSet<Transform> keep, HashSet<string> paths, List<Transform> removable)
        {
            bool needed = keep.Contains(t) || paths.Contains(AnimationUtility.CalculateTransformPath(t, root));
            var loose = new List<Transform>();
            foreach (Transform child in t)
            {
                if (MarkNeeded(child, root, keep, paths, removable)) needed = true;
                else loose.Add(child);
            }
            if (needed) removable.AddRange(loose);
            return needed;
        }

        void TrimShapes(Mesh source, List<SkinnedMeshRenderer> users, HashSet<string> remove)
        {
            var trimmed = Instantiate(source);
            trimmed.name = source.name + "_trimmed";
            trimmed.ClearBlendShapes();
            int vc = source.vertexCount;
            var dv = new Vector3[vc];
            var dn = new Vector3[vc];
            var dt = new Vector3[vc];
            for (int s = 0; s < source.blendShapeCount; s++)
            {
                string n = source.GetBlendShapeName(s);
                if (remove.Contains(n)) continue;
                for (int f = 0; f < source.GetBlendShapeFrameCount(s); f++)
                {
                    source.GetBlendShapeFrameVertices(s, f, dv, dn, dt);
                    trimmed.AddBlendShapeFrame(n, source.GetBlendShapeFrameWeight(s, f), dv, dn, dt);
                }
            }
            string folder = EnsureFolder("Assets/AvatarUploadPrep/" + SafeName(avatar.name));
            string path = AssetDatabase.GenerateUniqueAssetPath($"{folder}/{SafeName(source.name)}_trimmed.asset");
            AssetDatabase.CreateAsset(trimmed, path);
            var so = new SerializedObject(trimmed);
            var readable = so.FindProperty("m_IsReadable");
            if (readable != null) { readable.boolValue = source.isReadable; so.ApplyModifiedPropertiesWithoutUndo(); }
            createdAssets.Add(path);

            foreach (var u in users)
            {
                var weights = new Dictionary<string, float>();
                for (int i = 0; i < source.blendShapeCount; i++) weights[source.GetBlendShapeName(i)] = u.GetBlendShapeWeight(i);
                Undo.RecordObject(u, UndoName);
                u.sharedMesh = trimmed;
                for (int i = 0; i < trimmed.blendShapeCount; i++)
                    if (weights.TryGetValue(trimmed.GetBlendShapeName(i), out var w)) u.SetBlendShapeWeight(i, w);
            }
        }

        void ApplyChanges()
        {
            if (avatar == null || preview == null) return;
            int count = preview.Count(c => c.Apply != null);
            if (!EditorUtility.DisplayDialog("Apply changes", $"Write {count} change(s) to '{avatar.name}' and its files?", "Apply", "Cancel")) return;

            Scan();
            var log = new StringBuilder();
            log.AppendLine("Avatar Upload Prep log");
            log.AppendLine($"Avatar: {avatar.name}");
            log.AppendLine($"Applied: {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            log.AppendLine("Before:");
            log.Append(StatsSummary());
            log.AppendLine("Changes:");

            lastApplied = new List<Change>();
            createdAssets = new List<string>();
            Undo.IncrementCurrentGroup();
            Undo.SetCurrentGroupName(UndoName);
            lastGroup = Undo.GetCurrentGroup();

            foreach (var c in preview)
            {
                if (c.Apply == null) { log.AppendLine($"  [{c.Category}] skipped: {c.Text}"); continue; }
                if (c.ImporterPath == null) Run(c, log);
            }

            var reimport = new HashSet<string>();
            try
            {
                AssetDatabase.StartAssetEditing();
                foreach (var c in preview.Where(c => c.Apply != null && c.ImporterPath != null))
                    if (Run(c, log)) reimport.Add(c.ImporterPath);
                foreach (var p in reimport) AssetImporter.GetAtPath(p).SaveAndReimport();
            }
            finally
            {
                AssetDatabase.StopAssetEditing();
            }
            Undo.CollapseUndoOperations(lastGroup);
            AssetDatabase.SaveAssets();

            Scan();
            log.AppendLine("After:");
            log.Append(StatsSummary());
            lastLogPath = WriteLog(log.ToString());
            preview = null;
            Debug.Log($"Avatar Upload Prep: applied {lastApplied.Count} change(s) to {avatar.name}. Log: {lastLogPath}");
            Repaint();
        }

        bool Run(Change c, StringBuilder log)
        {
            try
            {
                c.Apply();
                lastApplied.Add(c);
                log.AppendLine($"  [{c.Category}] {c.Text}");
                return true;
            }
            catch (Exception e)
            {
                log.AppendLine($"  [{c.Category}] FAILED: {c.Text} ({e.Message})");
                Debug.LogWarning($"Avatar Upload Prep could not apply: {c.Text}\n{e}");
                return false;
            }
        }

        void UndoLastApply()
        {
            if (lastApplied == null) return;
            if (!EditorUtility.DisplayDialog("Undo last Apply",
                "This puts back every setting from the last Apply. Anything you changed in the scene after pressing Apply is undone too.", "Undo", "Cancel")) return;

            var log = new StringBuilder();
            log.AppendLine();
            log.AppendLine($"Undo: {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            if (lastGroup >= 0) Undo.RevertAllDownToGroup(lastGroup);
            log.AppendLine("  Scene changes put back (renderers, animators, meshes, bones).");

            var reimport = new HashSet<string>();
            try
            {
                AssetDatabase.StartAssetEditing();
                foreach (var c in lastApplied.Where(c => c.Revert != null))
                {
                    try
                    {
                        c.Revert();
                        reimport.Add(c.ImporterPath);
                        log.AppendLine($"  put back [{c.Category}] {c.Text}");
                    }
                    catch (Exception e)
                    {
                        log.AppendLine($"  FAILED to put back [{c.Category}] {c.Text} ({e.Message})");
                    }
                }
                foreach (var p in reimport) AssetImporter.GetAtPath(p).SaveAndReimport();
            }
            finally
            {
                AssetDatabase.StopAssetEditing();
            }
            foreach (var p in createdAssets)
            {
                AssetDatabase.DeleteAsset(p);
                log.AppendLine($"  deleted trimmed mesh {p}");
            }
            createdAssets.Clear();

            if (!string.IsNullOrEmpty(lastLogPath) && File.Exists(lastLogPath)) File.AppendAllText(lastLogPath, log.ToString());
            else lastLogPath = WriteLog(log.ToString());
            lastApplied = null;
            lastGroup = -1;
            Scan();
            Repaint();
        }

        string WriteLog(string text)
        {
            string dir = Path.Combine(Directory.GetParent(Application.dataPath).FullName, "AvatarPrepLogs");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, $"{SafeName(avatar != null ? avatar.name : "avatar")}_{DateTime.Now:yyyy-MM-dd_HH-mm-ss}.txt");
            File.WriteAllText(file, text);
            return file;
        }

        string StatsSummary()
        {
            var sb = new StringBuilder();
            if (stats == null) return sb.ToString();
            foreach (var s in stats)
            {
                sb.Append($"  {s.Label}: {s.Shown}");
                if (s.Pc != null) sb.Append($" (PC {RankName(RankOf(s.Value, s.Pc))}, Quest {RankName(RankOf(s.Value, s.Quest))})");
                sb.AppendLine();
            }
            return sb.ToString();
        }

        void ReadAnimations(out HashSet<string> shapeNames, out HashSet<string> paths)
        {
            shapeNames = new HashSet<string>();
            paths = new HashSet<string>();
            var controllers = new HashSet<RuntimeAnimatorController>();
            foreach (var a in avatar.GetComponentsInChildren<Animator>(true))
                if (a.runtimeAnimatorController != null) controllers.Add(a.runtimeAnimatorController);
            var desc = Descriptor();
            if (desc != null)
            {
                foreach (var field in new[] { "baseAnimationLayers", "specialAnimationLayers" })
                {
                    if (!(Vrc.Get(desc, field) is Array layers)) continue;
                    foreach (object layer in layers)
                        if (Vrc.Get(layer, "animatorController") is RuntimeAnimatorController rc && rc != null) controllers.Add(rc);
                }
            }
            foreach (var clip in controllers.SelectMany(c => c.animationClips).Where(c => c != null).Distinct())
            {
                foreach (var b in AnimationUtility.GetCurveBindings(clip))
                {
                    paths.Add(b.path);
                    if (b.propertyName.StartsWith("blendShape.")) shapeNames.Add(b.propertyName.Substring("blendShape.".Length));
                }
                foreach (var b in AnimationUtility.GetObjectReferenceCurveBindings(clip)) paths.Add(b.path);
            }
        }

        Component Descriptor()
        {
            var type = Vrc.Find(Vrc.Descriptor);
            return type == null || avatar == null ? null : avatar.GetComponent(type);
        }

        int CountComponents(string typeName)
        {
            var type = Vrc.Find(typeName);
            return type == null ? 0 : avatar.GetComponentsInChildren(type, true).Length;
        }

        static int PhysBoneTransforms(Component pb)
        {
            var start = Vrc.Get(pb, "rootTransform") as Transform;
            if (start == null) start = pb.transform;
            var ignore = new HashSet<Transform>();
            if (Vrc.Get(pb, "ignoreTransforms") is IEnumerable list)
                foreach (var o in list) if (o is Transform t && t != null) ignore.Add(t);
            return CountTree(start, ignore);
        }

        static int CountTree(Transform t, HashSet<Transform> ignore)
        {
            if (ignore.Contains(t)) return 0;
            int n = 1;
            foreach (Transform c in t) n += CountTree(c, ignore);
            return n;
        }

        IEnumerable<Texture> AvatarTextures()
        {
            var set = new HashSet<Texture>();
            foreach (var r in avatar.GetComponentsInChildren<Renderer>(true))
            {
                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null) continue;
                    foreach (var id in mat.GetTexturePropertyNameIDs())
                    {
                        var t = mat.GetTexture(id);
                        if (t != null) set.Add(t);
                    }
                }
            }
            return set;
        }

        IEnumerable<Mesh> AvatarMeshes()
        {
            var set = new HashSet<Mesh>();
            foreach (var s in avatar.GetComponentsInChildren<SkinnedMeshRenderer>(true)) if (s.sharedMesh != null) set.Add(s.sharedMesh);
            foreach (var f in avatar.GetComponentsInChildren<MeshFilter>(true)) if (f.sharedMesh != null) set.Add(f.sharedMesh);
            return set;
        }

        static long Triangles(Mesh m)
        {
            long t = 0;
            for (int i = 0; i < m.subMeshCount; i++)
                if (m.GetTopology(i) == MeshTopology.Triangles) t += m.GetIndexCount(i) / 3;
            return t;
        }

        static long TextureBytes(Texture tex)
        {
            if (tex is Texture2D t)
            {
                double bpp = BitsPerPixel(t.format), total = 0;
                int w = t.width, h = t.height;
                for (int i = 0; i < Mathf.Max(1, t.mipmapCount); i++)
                {
                    total += (double)w * h * bpp / 8.0;
                    w = Mathf.Max(1, w / 2);
                    h = Mathf.Max(1, h / 2);
                }
                return (long)total;
            }
            return Profiler.GetRuntimeMemorySizeLong(tex);
        }

        static float BitsPerPixel(TextureFormat f)
        {
            switch (f)
            {
                case TextureFormat.DXT1: case TextureFormat.DXT1Crunched: case TextureFormat.BC4:
                case TextureFormat.ETC_RGB4: case TextureFormat.ETC_RGB4Crunched: case TextureFormat.ETC2_RGB:
                case TextureFormat.ETC2_RGBA1: case TextureFormat.EAC_R:
                    return 4f;
                case TextureFormat.DXT5: case TextureFormat.DXT5Crunched: case TextureFormat.BC5:
                case TextureFormat.BC6H: case TextureFormat.BC7: case TextureFormat.ETC2_RGBA8:
                case TextureFormat.ETC2_RGBA8Crunched: case TextureFormat.EAC_RG: case TextureFormat.ASTC_4x4:
                case TextureFormat.Alpha8: case TextureFormat.R8:
                    return 8f;
                case TextureFormat.ASTC_5x5: return 5.12f;
                case TextureFormat.ASTC_6x6: return 3.56f;
                case TextureFormat.ASTC_8x8: return 2f;
                case TextureFormat.ASTC_10x10: return 1.28f;
                case TextureFormat.ASTC_12x12: return 0.89f;
                case TextureFormat.RGB565: case TextureFormat.RGBA4444: case TextureFormat.ARGB4444:
                case TextureFormat.R16: case TextureFormat.RG16: case TextureFormat.RHalf:
                    return 16f;
                case TextureFormat.RGB24: return 24f;
                case TextureFormat.RGBAHalf: case TextureFormat.RGFloat: return 64f;
                case TextureFormat.RGBAFloat: return 128f;
                default: return 32f;
            }
        }

        static void SetPlatformMax(TextureImporter t, string platform, int max)
        {
            var ps = t.GetPlatformTextureSettings(platform);
            ps.maxTextureSize = max;
            t.SetPlatformTextureSettings(ps);
        }

        static string EnsureFolder(string path)
        {
            var parts = path.Split('/');
            string current = parts[0];
            for (int i = 1; i < parts.Length; i++)
            {
                string next = current + "/" + parts[i];
                if (!AssetDatabase.IsValidFolder(next)) AssetDatabase.CreateFolder(current, parts[i]);
                current = next;
            }
            return current;
        }

        string PathOf(Transform t) => t == avatar.transform ? avatar.name : AnimationUtility.CalculateTransformPath(t, avatar.transform);

        static Rank RankOf(double value, float[] limits)
        {
            for (int i = 0; i < 4; i++) if (value <= limits[i]) return (Rank)i;
            return Rank.VeryPoor;
        }

        static string RankName(Rank r) => r == Rank.VeryPoor ? "Very Poor" : r.ToString();
        static string OnOff(bool b) => b ? "on" : "off";

        static string CompName(TextureImporterCompression c)
        {
            int i = Array.IndexOf(CompValues, (int)c);
            return i < 0 ? c.ToString() : CompLabels[i].text;
        }

        static string CullName(AnimatorCullingMode m)
        {
            int i = Array.IndexOf(CullValues, (int)m);
            return i < 0 ? m.ToString() : CullLabels[i].text;
        }

        static string ShortList(List<string> names)
        {
            const int shown = 6;
            string list = string.Join(", ", names.Take(shown));
            return names.Count > shown ? $"{list} and {names.Count - shown} more" : list;
        }

        static string SafeName(string s)
        {
            var bad = Path.GetInvalidFileNameChars();
            return new string(s.Select(ch => bad.Contains(ch) || ch == '/' ? '_' : ch).ToArray());
        }

        static void Header(string text)
        {
            EditorGUILayout.Space(8);
            EditorGUILayout.LabelField(text, EditorStyles.boldLabel);
        }

        static void Help(string text) => EditorGUILayout.LabelField(text, EditorStyles.wordWrappedMiniLabel);

        static bool Section(string title, string tip, string help, bool on)
        {
            EditorGUILayout.Space(4);
            on = EditorGUILayout.ToggleLeft(new GUIContent(title, tip), on, EditorStyles.boldLabel);
            Help(help);
            return on;
        }

        static bool Sub(string label, string tip, bool on) => EditorGUILayout.ToggleLeft(new GUIContent(label, tip), on);
    }
}
```

**2. README section**

## Avatar Upload Prep

A Unity editor window that checks your VRChat avatar against the PC and Quest performance ranks and fixes common settings before you upload.

### Install

Put `AvatarUploadPrep.cs` in any folder named `Editor`, for example `Assets/Editor/`. It works in Unity 2022.3. The VRChat Avatars SDK is optional: with it installed, the scan also counts PhysBones, PhysBone colliders and contacts.

### How to use it

1. Open **Tools > Avatar Upload Prep**.
2. Drag your avatar from the Hierarchy into the **Avatar** box.
3. Press **Scan**. You see triangles, texture memory, meshes, material slots, bones, blend shapes and, with the SDK, PhysBones and contacts, plus the rank each one gets on PC and Quest.
4. Turn on the fixes you want. Each one is off until you turn it on, and every option has a tooltip and a short note under it.
5. Press **Preview changes**. Every change is listed. Nothing is written yet.
6. Press **Apply** to write the changes. The window scans again so you can see the new rank.
7. Changed your mind? Press **Undo last Apply**.

### Good to know

- Save your scene or make a backup before you press Apply.
- Texture and mesh settings are stored on the files, so they also change for any other avatar that uses the same file.
- Removing blend shapes makes a trimmed copy of the mesh in `Assets/AvatarUploadPrep/<avatar name>/`. Your original model file is not touched.
- Removing bones needs a Humanoid rig. Bones that a mesh, PhysBone, constraint, animation or other component uses are always kept.
- Each Apply writes a log to the `AvatarPrepLogs` folder next to your `Assets` folder, with the numbers before and after and every change. Press **Show log file** to find it.
- **Undo last Apply** works until Unity reloads scripts or you close the window. After that, scene changes can still be undone with **Edit > Undo**, and the log lists the old values for file settings.
- Ranks use the limits VRChat publishes. Texture memory is an estimate based on the current build platform, so switch to Android to see Quest numbers more closely.

**3. Commit message**

```
Add Avatar Upload Prep editor window to scan VRChat avatars and apply previewed fixes
```
