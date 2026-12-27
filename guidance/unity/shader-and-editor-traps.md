# Unity and VRChat: shader and editor traps

> Part of VRC-Ai-Guidance. A digest of official VRChat and Unity documentation and of lessons from real projects. Official pages change: check the linked page before you rely on a number.

Writing a shader, its lighting maths or its compile cost: read `shader-lighting-and-optimization.md` first. This file holds the traps.

---

## Changing a shader someone already wrote: five ways to be wrong

**1. Search for the TECHNIQUE, not the name a plan used.** Twice in one session a feature was
reported missing because the grep used a plan's wording. `GeometricSpecularAA` returned zero because
the function is `GeometricSpecAA`. `ParallaxOcclusion` and `POM` returned zero because the technique
is called `ParallaxRaymarching`. Both were present, complete and shipping. **A zero count proves the
string is absent, never that the capability is.** Grep for what the code would DO: a loop over steps,
a derivative, a named constant from the paper.

**2. A geometry shader's output struct has a hard budget, and it is small.** D3D11 caps
`maxvertexcount` times total output scalar components at 1024. A shader emitting 48 vertices gets 21
components, and a `float4` position plus four `float3` varyings is already 19 of them. Adding one
interpolator produced `error X8000... equals 1104`. **Count the components before adding a varying
to any geometry shader output.**

**Most things a fragment wants do not need an interpolator.** A screen space shadow is the example:
Unity carries `ComputeScreenPos` through one only because a vertex shader has nowhere else to put it.
In a fragment, `SV_POSITION` IS the pixel position, so `pos.xy * (_ScreenParams.zw - 1.0)` is the
same coordinate for free.

**3. Cloning a pass carries its `skip_variants`, and a skip that is right in the source can be fatal
in the clone.** A `ForwardBase` pass correctly skips `SHADOWS_DEPTH` because it never uses it. Clone
that pass into a `ShadowCaster` and the skip comes with it, so `multi_compile_shadowcaster` has no
variant left to render a directional or spot shadow map with. **It compiles clean and silently never
draws.** Re-derive every keyword pragma in a cloned pass rather than inheriting it.

**4. A bracket count is not a correctness check in shader files.** Tooltip strings carry braces and
parentheses, so an untouched avatar shader reports 60 and 24, and Light Volumes reports 8 by
design from `#if` chains that write four `{` where one compiles. **Baseline against the untouched
file, never against zero.** The same caution applies to a naive count over C# with interpolated
strings; use a string-aware walk.

**5. An HLSL `?:` evaluates both operands, so it cannot guard an array index.** `(i == last) ? x :
arr[i + 1]` still reads `arr[last + 1]` when fxc unrolls the loop to its last index, and fails with
`error X3504: literal loop terminated early due to out of bounds array access`, often followed by a
misleading `infinite loop detected`. **Use `if (i == last)... else...`**, the form upstream
AudioLink's `drawTopArea` uses. __

**6. Some ordinary words are HLSL keywords, so they cannot name a variable.** `line`, `point`,
`triangle`, `lineadj` and `triangleadj` are geometry shader primitive types; `sample`, `linear`,
`precise`, `shared`, `vector` and `matrix` are reserved too. `float line =...` fails with `syntax error:
unexpected token 'line'` in every pass, not only geometry passes, so one local breaks the whole shader.
**Grep new locals for these before handing a shader over.** __

## NaN in a shader: where it comes from in real worlds

**What PPv2's Stop NaN Propagation does and does not cover** (checked in the 3.4.0 source, 2026-09-22):
- It defaults to on, so a world that flares has turned it off. Never rely on it.
- It catches NaN only. `IsNan` in `StdLib.hlsl` is `(x < 0 || x > 0 || x == 0) ? false : true`, which passes Inf.
- It only runs on a floating point (HDR) camera target. An integer target cannot hold a NaN, so
 `PostProcessLayer.cs:551` skips the pass there. The flare needs an HDR camera plus bloom.

**The inputs that actually go to zero or negative.** Audit against these, not against the maths in the abstract:
- **No realtime light.** A world lit only by Baked lights gives the ForwardBase pass `_WorldSpaceLightPos0.xyz` = 0
 and `_LightColor0` = 0. `normalize(_WorldSpaceLightPos0.xyz)` is NaN. Poiyomi guards it with
 `any(_WorldSpaceLightPos0.xyz)`. A zero direction is safe to keep, because every direct term is multiplied by 0.
- **A surface seen head-on.** The tangent-space view `xy` is 0, so a parallax `normalize(viewTS.xy)` is NaN. An
 `NdotV` built as `abs(dot) + 1e-5` exceeds 1, so `pow(1.0 - NdotV, k)` gets a negative base.
- **The exact centre of anything radial.** fxc compiles `atan2` to `1 / max(|x|,|y|) * min(|x|,|y|)`, so
 `atan2(0,0)` is `Inf * 0` = NaN. Proven from the compiled instructions.
- **Geometry.** A zero-area triangle makes `normalize(cross(e1, e2))` NaN. A vertex on the pivot makes
 `normalize(v.vertex.xyz)` NaN.
- **A slider at its minimum.** `pow(0, 0)` is NaN on fxc (`exp2(0 * log2(0))`), and so is a divide by a range that
 includes 0. Check every exponent and denominator property's range.

- **`tanh` of a large argument.** DXBC has no `tanh`, so fxc expands it from `exp`. In float32 the form
 `(e^2x - 1) / (e^2x + 1)` is Inf / Inf past x = 44.37 and `sinh / cosh` past 88.73. A soft limit
 `l * tanh(x / l)` fed a ratio over a small floor (a sharpen `(c - a) / max(a, 1e-3)` on a lit point over
 black) reaches thousands. Clamp the argument to +/-15: `tanh(15)` is exactly 1.0 in every form, so the
 clamp is bit-identical wherever the old result was finite. _(Camera Pro, 2026-09-30.)_ Measured on the GPU: exact to x = 80, junk 0.0 from 80 to 88.72, NaN above. The
 same run proved `atan2(0,0)` NaN on the GPU, and float32 OkLab gives a = b = 0 exactly on some exact greys, so
 any OkLab hue taken with `atan2` needs the `(abs(x) + abs(y) > 0) ? atan2(y, x) : 0` guard.
- **Someone else's shader, read through a GrabPass or a camera buffer.** Any effect that reads the frame
 inherits every NaN and Inf in view, and a GATHER spreads it: one bad tap makes a DOF sum, a fringe line
 or a mip average NaN, so one pixel becomes a disc or a block. Scrub each tap (not the sum) before it is
 weighted, and scrub before writing any target that gets mips. _(Camera Pro, 2026-09-30.)_

**Fixes that change nothing for valid input:** a normalize of `v * rsqrt(max(dot(v, v), 1e-12))`; a ternary
fallback (`dot(v,v) > eps ? normalize(v) : fallback`), because `movc` selects and the NaN in the other branch
does not leak; `saturate` on a base that must be in [0, 1]; `abs` on the base of an even power.

**D3D11 hides some NaN and OpenGL does not.** `saturate(NaN)` is 0 and `min`/`max` return the operand that is not
NaN, so a NaN inside one of them is masked on PC. Do not count on it for an OpenGL editor.

**A NaN is a bug, never a setting.** Fix the source, and keep an always-on output scrub as the net:
`any((asuint(col) & 0x7F800000u) == 0x7F800000u)` flags NaN and Inf with integer operations that fxc cannot
optimise away. (`guidance/engineering/practice.md`, "Bugs are fixed, never toggled".)

## Velocity on an avatar: only a MotionVectors pass sees the previous frame

- **A forward pass has no previous-frame data.** In 2022.3.22f1 `UnityShaderVariables.cginc`,
 `UnityPerDraw` holds only `unity_ObjectToWorld`, `unity_WorldToObject`, `unity_LODFade`,
 `unity_WorldTransformParams` and `unity_RenderingLayer`, and no file in `CGIncludes` declares a
 previous matrix.
- **A `LightMode = MotionVectors` pass declares `_PreviousM`, `_PreviousVP`, `_NonJitteredVP` and
 `unity_MotionVectorsParams` itself**, and Unity fills them when it draws that pass. Do not rely on them in any other pass.
- **Movement lag, inertia and overshoot on an avatar therefore go to a PhysBone chain, not the
 shader.** A forward pass can still do gravity alignment, surface-tangent flow, a world-Y floor
 clamp and time-driven motion, all from the current pose.

## Reading a shader control before you trust it: four more ways to be wrong

**1. The DEFAULT is part of the behaviour, and a bad one hides a bad formula.** `_Shad_Hard`
shipped at 1.0, and at 1.0 its `smoothstep` returned 1.000 at every `dot(N, L)` from 0.02 to
1.0. Lambert's falloff was therefore absent from every material out of the box, which in turn
made the two controls either side of it look broken. **Compute the curve at the shipped default,
not at zero**, and tabulate it across the range before you describe what a control does.

**2. Reshaping the diffuse cosine is art direction. Reshaping the specular multiply is a bug.**
Unity's `BRDF1_Unity_PBS` in `UnityStandardBRDF.cginc` uses one value everywhere the cosine
appears: `nl = saturate(dot(N, L))` feeds `DisneyDiffuse`, feeds `SmithJointGGXVisibilityTerm`,
and multiplies the specular as `specularTerm = max(0, specularTerm * nl)`. A shader that
art-directs that value must do it on the diffuse lobe ONLY, or a hardened terminator spreads the
highlight across the whole lit side and a softened one puts a highlight on back faces. The tell
is a visibility term built from the true value sitting next to an outer multiply that is not.

**3. A keyword can be scoped to ONE STAGE, and an #ifdef on it elsewhere silently compiles the
block out of every variant.** A pass declaring `multi_compile_fwdbase novertexlight` and then
`multi_compile_domain _ VERTEXLIGHT_ON` has that keyword in the domain stage and nowhere else,
so guarding fragment code on it is the same as deleting it. **Check which stage a keyword's
pragma scopes to before guarding on it**, and prefer reading the uniform directly when an unused
slot is harmlessly zero, rather than paying a fragment variant to get the keyword back.

**4. A control with no light to read is not a control that does nothing wrong.** A rim that
followed `light.dir` degenerated to a constant in any room lit only by point lights, because
point lights reach the base pass folded into the ambient with their direction discarded, and
reach the additive pass where the rim is never computed. **When a term needs a direction, build
it from every source that can supply one** (the scene light, the probe SH dominant direction,
`unity_4Light*`, a Light Volume dominant) weighted by the luminance arriving from each, and
return the normal when there is none so the feature is a no-op rather than arbitrary.

**Verify a remapping numerically over its whole range before shipping it.** The four properties
worth asserting for any terminator, wrap or falloff curve: monotonic at every setting, exactly
the original at the off value, exactly the endpoint where the input is at its maximum, and zero
outside the domain. Two candidate curves were rejected this way, one for a dark ring caused by
a rejoin and one for plateauing the lit hemisphere.

## Probe volumes, shadow caster offsets and Thry lockers: settle them from the Unity source

**1. A Light Probe Proxy Volume is read in exactly one place, so every other probe read ignores it.**
- `UNITY_LIGHT_PROBE_PROXY_VOLUME` is a graphics tier define that `UnityShaderVariables.cginc` turns
 into 0 or 1. It is not a keyword and adds no variants. The `#ifdef... #undef` block a surface
 shader writes for `nolppv` saves one 3D sampler and three texture reads, nothing more.
- Only `ShadeSHPerPixel`, reached through `UnityGI_Base`, reads the volume. `ShadeSH9`,
 `SHEvalLinearL0L1` and any direct `unity_SHAr` read do not. **Every hand-written pass that lights
 itself (outline, fur shell, geometry effect) has to read the volume itself.**
- VRC Light Volumes falls back to `unity_SHAr` (`LV_SampleLightProbe`) when a world has no volumes,
 between volumes and at volume edges, so a vendored copy overrides a proxy volume unless patched.
- Inside a `[branch]`, sample the volume with `SampleLevel` at mip 0 so the read needs no gradient.

**2. A ShadowCaster vertex offset must copy `UnityClipSpaceShadowCasterPos`, gate included.**
- The ShadowCaster pass also draws the camera depth texture, and screen space directional shadows
 rebuild positions from it. **Moving vertices in that draw moves the shadow in screen space.**
- Unity offsets only when `unity_LightShadowBias.z != 0`, moves the vertex INTO the mesh, and scales
 by the sine of the angle to the light. An outward, ungated, flat push reads as a shadow floating off
 the mesh, which is exactly how an avatar shader's bug was reported.
- Gate any extra offset on `unity_LightShadowBias.x != 0 || unity_LightShadowBias.z != 0`. That both
 are zero for the depth draw is inferred from Unity applying them unconditionally; the C++ side is
 not in the library.

**3. Never give a Thry-derived locker a function-like macro with nested or comma-bearing arguments.**
- `ShaderOptimizer.ReplaceShaderValues` expands function-like macros as TEXT: the arguments end at the
 first `)` and split at every `,`. `#define PICK(a, b)` called with `f(x, y)` compiles unlocked and
 breaks every material on lock. **Use an inline function.** fxc inlines it, and a property the lock
 bakes to a constant still folds the dead argument away.
- Its constant replacement does check token boundaries, so `_X` beside `_XMode` is safe.

**4. An insertion anchored on a neighbouring function inherits that function's `#if` guard.**
A shared helper placed "just above `HexHash`" landed inside `#if defined(WORLD_VARIANT)`, so the
two world shaders compiled and all four avatar shaders failed with `undeclared identifier`. **Before
inserting a definition, list the open `#if` / `#ifdef` stack at the anchor** (a 15-line Python walk
does it), and re-run the walk over every new definition afterwards. A brace count cannot see this.

**5. An inline sampler's filtering comes from its NAME, and a plain `linear` one blurs with distance.**
A `SamplerState sampler_linear_repeat` ignores texture import settings and the Forced On quality
anisotropic setting: it is bilinear, with no blend between mips and no aniso (manual page
SL-SamplerStates lists Trilinear separately and requires an `AnisoX` part for aniso). One avatar shader read
every map but the base texture through one, so normal and PBR detail vanished as the camera backed
away while the base colour stayed sharp. **When maps lose detail with distance but the albedo does not,
check the sampler names first.** Poiyomi and lilToon read their maps through `sampler_MainTex`.
Lower case works (`my_linear_aniso2_repeat_sampler`, 76 uses in the library).

**6. Reading a variant count: the x4 after built-in stripping is VR stereo, and VRChat keeps it.**
`Editor.log` prints each stage as full space, settings filtering, built-in stripping, scriptable
stripping, compiled. In a VRChat project the full-to-built-in step is x4: none, `STEREO_INSTANCING_ON`,
`UNITY_SINGLE_PASS_STEREO`, both. VRChat's own `StripDuplicatedStereo.cs` removes only "both" on
Windows, so a quarter vanishing at the scriptable step is theirs, not yours. **Never strip either stereo
keyword.** Two more traps from the same session:
- **A stripper that matches shader names must also match locked copies** (`Hidden/Locked/<name>/<guid>`),
 or it silently does nothing to the shaders an upload builds. A scriptable step that removes exactly
 the stereo quarter and nothing else is the tell.
- **A ShaderVariantCollection strips nothing in the Built-in pipeline.** It only keeps variants in a
 build and prewarms them, a VRChat avatar cannot prewarm, and one tracked in the editor has no stereo
 variants, so using it as a strip list would break VR.

**7. A `dynamic_branch` keyword is a uniform. `#if defined(KEYWORD)` on it is always false.**
The manual (SL-MultipleProgramVariants-make-conditionals) says dynamic_branch creates a uniform integer
tested with `if (KEYWORD)`. One avatar shader's fog function tested `#if defined(FOG_LINEAR)` in passes that
declared fog as dynamic_branch, so no variant ever applied world fog, and it shipped. The variant
listing still names FOG_LINEAR on variants, which makes it look alive.
- **Prove whether code survived from the dump's constant buffers, not the keyword list.** Fog lives in
 `CBUFFER_START(UnityFog)`: a program that applies fog lists `Constant Buffer "UnityFog"`. Pick a control
 pass that the material actually uses; a disabled outline pass reads as "no fog" for the wrong reason.
- dynamic_branch arrived in 2022.1. `if (KEYWORD)` does not compile on an older editor (undeclared
 identifier), so gate it with `#if UNITY_VERSION >= 202210` (format 202030 is 2020.3.0).
- A lock bakes an opt-out toggle to a constant, and fxc drops the code after the early return. A dump of a
 material with Ignore Fog on is therefore the same as the defect dump. Test a fix with the feature left on.
- A Compile and show code dump applied no scriptable stripping in any stage, VRChat's included. Judge
 stripping from Editor.log blocks of a render or upload compile.

**8. The manual says `dynamic_branch` adds no variants. Unity 2022.3.22f1 still compiled every combination
of the built-in fog keywords.**
- Three pragmas, `dynamic_branch _ FOG_LINEAR`, `_ FOG_EXP` and `_ FOG_EXP2`, made the full variant space 8 times
 larger, and each program compiled 8 times to identical output: 88 compiled, 12 distinct cache keys, 2,340s CPU.
- **Count distinct `ShaderCacheRemote uploaded key` lines against `compiled N variants` in a block.** Far fewer
 keys than variants means the same program was compiled again and again, and a keyword is adding cost for nothing.
- Declare mutually exclusive keywords as ONE set on one line (4 states, not 8). When a toggle makes the feature dead,
 let the lock remove the pragma and its code together with `//ifex _Toggle==1`.
- A tool that copies and renames a shader during a build (VRCFury SPS makes `Hidden/Locked/SPSPatched/<hash>`)
 defeats every name test. Match the copy by what it keeps, such as its include paths.

**9. A forked Thry locker is invisible to VRCFury, so lock before VRCFury builds.**
- VRCFury locks a Thry material before cloning it by reflecting on `Thry.ThryEditor.ShaderOptimizer`, whose check needs
 `ThryShaderOptimizerLockButton`. A renamed lock attribute fails it, and VRCFury clones and edits the material unlocked,
 so a value nobody marked animated can still change.
- VRCFury reads a locked material only through `Hidden/Locked/` in the shader name and `<prop>Animated` tags. Lock at a
 callbackOrder below VRCFury (-10000), in play mode as well, so an untagged value is a literal VRCFury cannot move.
- **When the user makes a tag the authority, do not auto-mark from animations to be helpful.** A VRCFury toggle that sets
 an untagged property is meant to be blocked. Report it (component, property, material) instead of silently marking it.
- A VRCFury Toggle can set a material property from a string (`MaterialPropertyAction.propertyName`), not a clip. Any scan
 of what VRCFury drives has to walk its `[SerializeReference]` data by type name.

## Editor tools and serialized state: ten ways to be wrong

**1. Null is never a sentinel in a field Unity serializes.**
- Unity restores a null private array as a zero-length one across a script reload.
 `Director.SetWaveform` tested only null and threw IndexOutOfRange.
- Unity replaces a null serialized custom-class field with a fresh instance, so `_report == null`
 stopped meaning "no scan has run" and a report window drew an empty report.
- **Test `Length == 0` for arrays, and keep a separate `_hasX` bool for "has this run".**

**2. Unity cannot animate a shader keyword.** A clip binds a float (`material._UseX`), `dynamic_branch`
or not. Never reach for a keyword to fix an animated toggle.
- A Thry-family lock disables every keyword and stashes them in the `OriginalKeywords` tag, so
 `IsKeywordEnabled` on a locked material is always false. Read the stash. One editor toolbox's Conflict
 Finder reported 35 false desyncs from this.
- A `[Toggle(KEYWORD)]` with no pragma and no `#if` reading it is a dead keyword that `FixKeywords`
 writes onto every material. `[ToggleUI]` writes none.

**3. A keyword declared both `dynamic_branch` and `shader_feature` or `multi_compile` silently becomes
`dynamic_branch`** (manual page SL-MultipleProgramVariants-declare). No warning. Grep for a duplicate
declaration before blaming a pragma.

**4. Not every toggle lives in its float.** A custom drawer can keep the value on the material itself.
- The Thry-family editor dispatches `Instancing`, `DSGI` and `LightmapFlags` by name to drawers that read and write
 `Material.enableInstancing` and `globalIlluminationFlags`, never the float, and the shader marks
 them `[HideInInspector]`.
- A tool listing toggles from shader metadata (drawer attributes, property flags) misses them, and a
 tool writing the float changes nothing. **Check the editor's special-name dispatch before claiming
 "every toggle".**
- A lock does not bake a material flag, so it stays writable on a locked material.

**5. A second writer to cached state must invalidate the cache itself.** An event raised by one
inspector control does not fire for another tool writing the same flag, and an unsaved `.mat` does not
import, so an `AssetPostprocessor` sees nothing either. Find every invalidation hook before writing
state from a new place.

**6. A missing script cannot be removed while its object is still a prefab instance.** Unpack the
instance completely, then call `GameObjectUtility.RemoveMonoBehavioursWithMissingScript` recursively.

**7. Never add a progress bar without its `finally` in the same edit.** `ClearProgressBar` on the cancel
path only left Texture Check looking hung after every normal scan.

**8. Udon exists in VRChat world projects only. An avatar project never has it.**
- Code shared with an avatar tool must guard every Udon symbol, calls included, the way AudioLink does
 with `#if UDONSHARP` / `#else MonoBehaviour` partial classes. An unguarded call to a guarded method
 was a real compile blocker.
- A prefab carrying an `UdonBehaviour` can never be spawned in an avatar project. Build the object in
 code instead.

**9. To bundle a copy of a package without colliding with its standalone install, gate the asmdef.**
- `versionDefines` with an empty `expression` adds the define whenever that package exists, and
 `defineConstraints` accepts `!` negation. `["HAS_DEP", "!STANDALONE_PKG"]` compiles only when the
 dependency is present and the standalone package is absent.
- Verified in UnityCsReference: `EditorCompilation.GetTargetAssemblyDefines`, `EditorBuildRules.cs:685`,
 `DefineConstraintsHelper.Not`.
- Hole: a dependency installed into `Assets/` rather than as a package sets no versionDefine.
- **Key a UdonSharp gate on `com.vrchat.worlds`, never `com.vrchat.udonsharp`.** The worlds SDK bundles
 UdonSharp and lists `com.vrchat.udonsharp` under `legacyPackages` (3.10.5), so a versionDefine on it
 never fires, and with that define in `defineConstraints` the whole assembly silently drops out.
 Avatar projects lack `com.vrchat.worlds`, so the worlds key still excludes them. One editor toolbox's
 AreaLit broadcaster never compiled in a modern world project because of this.
- **A custom asmdef holding UdonSharpBehaviours also needs a `UdonSharpAssemblyDefinition` asset** pointing
 at it. The check is `com.vrchat.worlds` `Integrations/UdonSharp/Editor/Compiler/CompilationContext.cs:289`.
 A world package ships `Runtime/<Package>.USharp.asset`.

**10. `PopupField<int>` cannot take a default value.** With `T = int`, the
`(string, List<T>, T defaultValue,...)` and `(string, List<T>, int defaultIndex,...)` constructors
(UnityCsReference `ModuleOverrides/com.unity.ui/Core/Controls/PopupField.cs:140` and `:165`) collide,
and C# picks the `int` one. The value becomes an index, and an out-of-range index silently gives 0.
One editor toolbox's Max Texture Size popup defaulted to 0 px instead of 1024. **Pass
`Mathf.Max(0, choices.IndexOf(value))`.** `DropdownField` and a `PopupField` of any other type are safe.

## Render state a pass does not write, and effects that read depth

**A pass inherits every render state its SubShader declares above the first pass.** One avatar shader's SubShader
head sets `Cull [_CullMode] ZWrite [_ZWrite] ZTest [_ZTest] Offset [...]`, and the ShadowCaster restated only
`ZWrite On ZTest LEqual`, so its Cull and Offset silently followed RENDERING. **Read the SubShader head before
concluding a pass's state is hard-coded**, and before adding a per-pass override.

**The camera depth texture is drawn by the ShadowCaster pass**, so its Cull, ZWrite and Offset decide what
depth-reading effects (soft particles, fluids, depth fog) treat as solid.

**An effect drawn `ZTest Always` that clips against `_CameraDepthTexture` in the fragment is only as occluded
as its depth fudge allows.** A negative "Depth Adjust" of -0.1 lets it show through anything within 10 cm.
When such a pass writes only alpha or stencil after the opaque queue, a real hardware `ZTest LEqual` fixes it
without touching the effect's own depth logic.

**`Offset` is in depth-buffer steps, not metres.** It cannot reliably cancel a fixed world-space distance.

## Integrating a third-party lighting API: six ways to be wrong

**1. Read the integration guide on the branch the vendored file came from.** A link to `main` gave the v2
guide (`ForShaderDevelopers.md`); the vendored dev.18 file came from `lv-3`, where the guide is
`ForDevelopers.md`. Check the vendored file's header for branch and version before comparing anything.

**2. A flag's name is not its meaning. Read the upstream tooltip.** `_UdonForceSceneLighting` sounds like
"Light Volumes off" and means "drop the avatar brightness limits". Gating the integration on it removed every
volume and projector light in any world that ticked it.

**3. Feed an upstream sum the same inputs upstream does.** `LightVolumeSHSpecular` takes SH specular from
volumes only, then adds each point light's own BRDF highlight. Folding point lights into the SH first and
adding the per-light highlight on top counted every point light twice. Compare each argument against the
reference call, not only the function name.

**4. When coloured light will not tint a dark glossy material, compare the Fresnel of every specular source.**
Upstream SH specular uses a flat f0 (0.04 for a dielectric), while the probe reflection went through a
Fresnel-weighted envBRDF. On black gloss nearly all visible colour is grazing reflection, so the untinted probe
won and the coloured volumes read at about 4%. **Dark gloss is the test material for any new specular term.**

**5. Anything that replaces Unity's ambient term must keep the vertex lights that ride inside it.** In
ForwardBase the four per-vertex lights (`VERTEXLIGHT_ON`, `Shade4PointLights`) are added to the same ambient
value as the probe SH. One avatar shader's Light Volumes replace mode lerped that whole value toward the volume, so at
full intensity every vertex-routed light vanished from the material in any world with volumes, and nothing
failed to compile. Take the vertex-light share out before the lerp and add it back after.

**6. A Unity config macro defined after the first Unity lighting include is dead.**
`UNITY_SAMPLE_FULL_SH_PER_PIXEL` is set under `#ifndef` in `UnityStandardConfig.cginc`, which `Lighting.cginc`
reaches through `UnityGlobalIllumination.cginc` and `UnityStandardUtils.cginc`. One avatar shader defined it in its core
include, which every pass includes after `Lighting.cginc`, so Unity's SH functions never saw it: L2 stayed per
vertex for months while the docs said per pixel, and a per-pixel L2 term added on top counted L2 twice. The
first fix put the define "before the includes" of one file; the order that matters is the whole program's.
Put the define before the first `#include` of every program, and branch on the macro's value
(`#if UNITY_SAMPLE_FULL_SH_PER_PIXEL`) instead of assuming it. **Before retracting a finding because "the
define covers it", read the include order of a real pass.** That retraction happened once (2026-09-23) and the
bug was real.

**7. A per-light loop may not take a derivative, and every function it calls needs one exit.**
A third-party light list (Light Volumes, clustered lights) is walked in a dynamic loop (`[fastopt]`, `while`
with `break`). Anything inside that samples with implicit derivatives (`Sample`, `tex2D`) or calls
`ddx`/`ddy`/`fwidth` makes fxc try to unroll the loop, and a light list cannot unroll: "unable to unroll loop,
loop does not appear to terminate in a timely manner". One avatar shader hit it on Toon through a ramp-texture read
in the terminator function (2026-09-25). Read textures in the loop with `SampleLevel`, through a twin of the
helper if the original must keep `Sample`. A helper with an early `return` inside `[branch]` also warns
"potentially uninitialized" once inlined into any loop. Grep the loop's whole call graph for both before the
first compile.

## OpenGL editors (Linux): what a D3D11 build never shows you

**1. The texture cap is 32 on OpenGL, not 64.** The message is "uses N texture parameters, more than the 32
supported by the current graphics device". It counts textures the compiled program references: a declared but
unread texture is free, a texture read inside a runtime `if` costs a slot.
- Give every optional slot a keyword that follows whether a texture is assigned. One avatar shader uses
 `[TextureKeyword(TEX_X)]`, which a Thry-derived `FixKeywords` sets on validate and before a lock.
- Look for helpers that pin a vendored texture in every variant. `AudioLinkIsAvailable` calls
 `_AudioTexture.GetDimensions` on D3D11, so AudioLink was bound even with AudioLink off.

**2. A gated read's fallback must not be a literal.** With a literal, the compiler proves what the texture read hid.
- A geometry shader that skips a triangle when its mask is 0 compiled, with a literal black mask, to one that never
 emits. D3D11 accepts that. OpenGL refuses to link it: "Linking geometry stage: At least one shader must specify an
 output layout primitive".
- A parallax loop that breaks at once on a literal height of 1 warns "loop only executes for 0 iteration(s)".
- Fix: add a uniform nothing sets, ``, kept out of every Properties block so a
 locker cannot bake it. Keep a real constant only where folding is the point, such as a feature gate like
 `AL_Active` that must remove the code.

**3. OpenGL's translation step crashes on constructs D3D11 compiles.** Unity compiles HLSL with fxc, then
translates the bytecode to GLSL. An avatar shader's fur shell (tessellation, an `[instance(4)]` geometry shader, and a
fragment `inout uint coverage : SV_Coverage` with `GetRenderTargetSampleCount`) crashed UnityShaderCompiler with
0xC0000005 on every glcore compile ("Internal error communicating with the shader compiler process... 0x80000004"),
while fxc compiled all five stages. The pre-change shader crashed the same way, so it was never an OpenGL-safe pass.
- Fix: under `SHADER_API_GLCORE`, one geometry invocation and no coverage mask. Which of the two broke the
 translation was not isolated. Tessellation alone translates fine.
- Poiyomi Lil Fur, which works on glcore, uses one geometry invocation, 26 vertices and `AlphaToMask`.
- Guard an OpenGL-only simplification with `SHADER_API_GLCORE`, and prove the D3D11 bytecode byte-identical before
 and after. Vulkan is out of scope for VRChat: `EnvConfig.allowedGraphicsAPIs` gives Windows only Direct3D11 and
 has Android's Vulkan commented out (`com.vrchat.base` `EnvConfig.cs:46-53`), so guard `SHADER_API_GLCORE` only.

**4. Diagnose in this order.**
- `Logs/shadercompiler-UnityShaderCompiler.exe*.log` holds each request with `uKW=` and `platform=`. The exit code
 is glued to `start=`: 3221225477 is 0xC0000005.
- The "Last 50 lines from the compiler log" dumps in Editor.log replay OLDER compiles from that process. Never pin a
 line from one on the current code without checking it came after the reimport.
- A/B in engine: deploy the pre-change shader for one run. That is what proved the fur crash was old.
- fxc harness (user call, the exception to "Never pre-compile out of band"): it splits an fxc failure from a
 translation crash, and it proves D3D11 bytecode identity. It cannot reproduce a translation crash. The recipe
 that works: the real `Editor/Data/CGIncludes`; prepend `#include "HLSLSupport.cginc"` and
 `#include "UnityShaderVariables.cginc"`; map an `Assets/...` include root to a copy of the cgincs with the BOM
 stripped (fxc throws X3000 on a BOM); declare `uniform bool K;` for every `dynamic_branch` keyword; `/O3 /Gec`;
 define the API (`SHADER_API_GLCORE` or `SHADER_API_D3D11`), `SHADER_TARGET=50`, the pass define and the stage
 define; call fxc from Python `subprocess` with an argument list so no shell rewrites `/T`. All of this is the
- A Compile and show code dump taken in an OpenGL editor held D3D11 programs only. Pick the platform in its
 dropdown to see GLSL.

**5. Asset import workers do not inherit `-force-glcore`.** They start on D3D11. A package that keys behaviour on
`SystemInfo.graphicsDeviceType` in `[InitializeOnLoad]` flips back and forth: lilToon logs "Switch OpenGLCore to
Direct3D11" in `Logs/AssetImportWorker*.log` and leaves its full texture set compiled in an OpenGL editor. That
noise is not yours; a real Linux editor has no D3D11 to fall back to.

## VRChat worlds SDK: three traps the source shows, and the skills miss

**1. A halted UdonBehaviour never runs again, and re-enabling it does not help.** Any VM error or
`UdonVMException` sets `_hasError = true` and `enabled = false`.
Nothing in the file sets `_hasError` back to false, and `RunProgram` returns at once while it is true, so every event on that instance, `Update` included, stops for the rest of the session.
- **The recursion cap counts the whole synchronous chain, not one script.** `UdonManager` throws
 "Stack overflow detected" when nested `RunProgram` depth reaches 1000, which halts whichever behaviour is running. An unbounded `SendCustomEvent` ping-pong between
 two behaviours hits it.
- **A script other scripts call is a single point of failure.** Guard its inputs (null, array bounds) up
 front. There is no recovery once it halts.

**2. ClientSim cannot fail a sync, so it cannot test one.** `ClientSimUdonEncodeDecode` copies each synced
variable into a `DataDictionary`, with no byte encoding and no size check. `OnPostSerialization` always
receives `SerializationResult(true, data.Count * 4)`, success with an invented 4 bytes per variable, and
`OnDeserialization` receives `DeserializationResult(0, 0, true)`, so `sendTime` and `receiveTime` are 0.
- An oversized payload, a failed-serialization retry path, byte-count bandwidth logic and latency maths
 from `sendTime` all pass in ClientSim. Test them in a real VRChat instance with two clients.

**3. A scene build hook stops a world build only by throwing `BuildFailedException`.** VRChat's own
comment in `Editor/VRCSDK/SDK3/VRCWorldPostBuildValidator.cs`: any other exception will not stop the
Unity build, so a hook that throws anything else ships the half-processed scene.
- That validator runs at `callbackOrder => int.MaxValue - 8` and fails the build unless the built scene
 holds exactly one `PipelineManager`. A scene processor is checked by it only if its order is lower, and
 it must never add or remove a `PipelineManager`.
- To refuse a build before it starts, return false from `IVRCSDKBuildRequestedCallback.OnBuildRequested`.
 UdonSharp does this at order -1 while scripts are still compiling, unless its force-compile setting is
 on.

## World and avatar projects: which Unity packages exist, and which components survive upload

_From `Source Code\VRChat World Deps` (a world project's resolved packages, refreshed 2026-09-22) and
`Source Code\VRChat Avatar Deps`, against SDK 3.10.5. The `com.unity.modules.*` folders are
`package.json` stubs with no source._

**Who pulls what.** `com.vrchat.base` (both project types) needs Burst 1.8.7+, Collections 2.1.4,
Mathematics 1.2.6, Newtonsoft 3.2.1, Timeline 1.7.6, XR Management 4.3.3+, Oculus 4.0.0+, uGUI and
**PPv2 3.2.2+ (both dumps resolve 3.4.0)**. `com.vrchat.worlds` adds **Cinemachine 2.9.7, TextMeshPro 3.0.6,
Input System 1.2.0+ (1.7.0 resolved) and AI Navigation 1.1.5**. `com.vrchat.avatars` adds nothing.
- **Code that runs in avatar projects must not reference Cinemachine, AI Navigation or Input System.**
 They only exist in world projects.
- **TextMeshPro is not guaranteed in an avatar project.** No avatar SDK package asks for it; the avatar dump
 holds 2.1.6 only because that project resolved it. A world project always has 3.0.6.
- One avatar shader's shipped code (checked 2026-09-22) references none of the optional packages. A world package
 references TextMeshPro, which is safe in the world projects it targets.

**Package components on the world whitelist** (`com.vrchat.base`
`Runtime/VRCSDK/Dependencies/VRChat/Scripts/Validation/WorldValidation.cs`): PPv2 `PostProcessLayer`,
`PostProcessVolume` and `PostProcessDebug`; 34 Cinemachine types (Brain, VirtualCamera, FreeLook, DollyCart,
paths, extensions); TMP `TextMeshPro`, `TextMeshProUGUI`, `TMP_Dropdown`, `TMP_InputField` and their
sub-mesh helpers; AI Navigation `NavMeshSurface`, `NavMeshLink`, `NavMeshModifier` and
`NavMeshModifierVolume`; the built-in `NavMeshAgent`, `NavMeshObstacle`, `OffMeshLink` and `PlayableDirector`.
- **Nothing from Input System, XR, Adaptive Performance or Timeline's own namespace is on it.** Timeline's
 `SignalReceiver` is removed in the client, so Signal tracks do nothing in a world.
- **A `PlayableDirector` is destroyed whole** if any Control track clip spawns a prefab
 (`ControlPlayableAsset.prefabGameObject`), or if its graph is invalid. A Timeline with audio tracks and no target gets an `AudioSource` added so client volume applies.
- A `TMP_Dropdown`'s template is scanned as its own root, so components hidden in the template are checked too.

## Unity/VRChat UI text → TMP only, never uGUI Text (all projects)

When creating UI text in Unity / VRChat worlds, always use TextMeshPro (TMP). Do not create legacy uGUI `Text` components; VRChat projects should use TMP only.

---

## Reading a VRCFury avatar: ten ways to be wrong (VRChat projects)

**1. Read the built avatar, not the scene.** The VRCFury build (Play mode takes the upload path) rewrites the avatar:
- A Full Controller renames its non-global parameters to `VF###_<name>`. Global parameters and contact receiver
 parameters keep their names. Match a parameter by suffix.
- An Armature Link moves the linked object into a new `[VFnnn] <name>` container under the bone and **renames the
 linked object itself to `Original Object`**. Animations follow `Original Object`; the container keeps the old name and
 nothing animates it. A check by the old name reported four working menu toggles as dead.

**2. The VRCFury "Optimization report" in `Editor.log` is a free lint.** Two-state toggle layers become one Direct
blend tree ("OPTIMIZED"). `Not Optimizing (State conditions do not use same parameter)` flags a toggle whose
transitions test different parameters: a copy-paste bug (`Neck Left Touched` left On when `NeckRightTouched` was
false and flickered every frame).

**3. A copy-paste bug also survives inside an optimized layer.** The optimizer keeps whatever parameter the
transitions name: a Breast zone toggle driven by `BellyTouchZone` was "OPTIMIZED". For every toggle layer, check
that both transitions test the parameter the layer is named for.

**4. A contact follows its `rootTransform`, not its GameObject.** An Armature Link on the GameObject does not move it.
A `rootTransform` on a mesh object (not a bone) does not follow the hips, and its radius and offset scale with that
object's lossy scale (a Body at scale 2.54 turned a 0.04 radius into 0.10 m). To re-root a contact without moving it,
store its world centre and radius, clear `rootTransform` (VRChat then uses the contact's own transform), and set
`position = own.InverseTransformPoint(centre)` and `radius = worldRadius / own.lossyScale.x`.

**5. A state-machine ladder on a float needs an exit both ways from every On state.** Run the transitions on a ramp up
threshold on the way down is boundary noise, not a defect.

**6. Depth is not speed.** SPS depth bands named Slow/Normal/Fast play by depth. For speed, inject VRCFury's
`SpsVelocityMeters` into the Full Controller, or read the SDK receiver's `_ProximitySpeed`.
The recipe that worked (Realistic Fem Addon, 2026-10-31): Full Controller Inject Parameters per socket
(`__sps_velocity_meters` and `__sps_depth_meters`, source object = the socket's GameObject); gate each socket by its
depth (engaged at 0.05 m or less), because VRCFury's latched velocity keeps its last value after a plug leaves; take
the absolute value with a 1D blend tree that maps anything above 2 m/s to 0 (the latch gives a one-frame spike of
thousands of m/s when a plug appears inside the socket); and list the speed in the Full Controller's Smoothed
Parameters (frame-time smoothing, every read in its layers then uses the smoothed copy). Keep the start and stop of
the sound on depth.

**7. Do not sync what every client computes.** A Bool that a driver sets from contact-driven input needs no sync bits:
each client runs the same contacts and the same driver.

**8. Confirm a source reading with a build.** `AnimatorHolderService` looked like it kept a preview Animator on a child
object without a VRCFury component; the build removed it.

**9. Orphaned AnimatorStates bloat a controller.** `NovaFem.controller` was 2.4 MB with 1,044 unreachable states and 192

the hierarchy, every serialized component field, renderers and the descriptor. The Play Kit's `Watch(objects, params,
sets, frames, csv)` sets parameters through Gesture Manager and logs objects and parameters every frame.
`PlugStroke(socket, length, phases,...)` strokes a stand-in SPS plug (three contact senders tagged
`TPS_Pen_Penetrating`, `TPS_Pen_Width`, `TPS_Pen_Root`) along a socket's axis at set frequencies, so the real VRCFury
socket math runs in Play mode with no second avatar. Model a ladder by its driver names AND check which clip each
state plays: a stroke test found two sound clips crossed that the model could not see.

---

## VRCFury toggles: how they are built and what they cost (VRChat projects)

**1. Count a toggle's cost in bindings after the build, not in actions.** The built size is the binding count of the
clip its renamed parameter (`VF###_<menu path>`) drives. An Object Toggle is 1 binding, a material swap 1 per slot, a
blendshape 1 per renderer that has it, a bone Scale 3 per bone (a 32-bone slider is 96 per clip and 192 in all).

**2. "All meshes" means every Renderer on the avatar.** An `affectAllMeshes` Material Property action binds every
renderer, hidden ones, particle renderers and fullscreen quads included (54 bindings per property on this avatar),
whether or not its material has the property (`_UseOutline`: 3 users of 54). Every renderer then carries a
MaterialPropertyBlock. Name the renderers when a feature lives on a few materials; keep "all meshes" for a property
nearly every material has.

**3. Toggles that animate the same property cost one FX layer each.** VRCFury cannot fold them into its Direct blend
tree ("Shares animations with other layer"); six debug modes on one property became six layers. Drive one property from
one radial or Int instead. Outfit swaps of the same slots have the same cost, and there it is usually worth it.

**4. VRChat's performance stats count what is hidden.** Inactive renderers, lights that are off and materials that a
toggle only swaps in all count toward polygons, bounds, lights and texture memory. Attribute a bad rating by removing
the suspect in Play mode only and calling `CalculatePerformanceStats` again.

**5. A huge renderer anywhere sets the avatar bounds.** A fullscreen-quad pass scaled to its reach (Camera Pro, 25 m)
takes the bounds from Medium to Very Poor on every avatar that carries it, even while hidden.

**6. Lights are counted even when off.** A depth-provider directional light (to force the depth texture) counts as one;
one per avatar is enough. A VRCFury socket with legacy lights (`useLights`, "Add DPS/TPS lights") adds two each.

**7. Sync budget.** A Bool toggle costs 1 bit and a slider 8. At 239 of 256 bits, each new slider is a decision.

**8. Measure texture memory with `UnityEditor.TextureUtil.GetStorageMemorySizeLong`** (internal, by reflection): it
matches VRChat's figure within 2% (246.9 against 251.8 MB; the difference is swap-in materials). A 2048 x 2048 BC7, BC5
or DXT5 map with mips is 5.33 MB.

**9. Every `<prop>Animated` tag a toggle needs keeps that feature's code in the locked shader, and every player pays
for it when the avatar loads.** Measured 2026-12-24 and 2026-12-25 on a commercial avatar in a test project: affect-all-meshes lighting toggles kept 3,825 of 8,072 instructions on the eyes material. Clearing the
tags the user did not need took it to 4,539 with identical renders, and after the upload other players loaded the
avatar with no hard freeze (user confirmed, 2026-12-25). Before keeping a toggle that drives a locked material:
- **A toggle whose value equals the rest value on every material it reaches does nothing but cost code.** Unified
 Lighting set `_UnifiedLight` to 1 on 61 slots that were all at 1 already.
- **"All meshes" also reaches parts nobody tunes** (eyes, lens, visor, piercings), and each one keeps the code.
- **A VRCFury action targets a renderer, not a material slot.** Eyes, blush, lens and visor sat on the Body renderer
 with the body material, so only their tags could take them out of a toggle. The toggle then reports blocked on them
 at upload, which is correct.
- **Materials are shared between avatars.** Clearing a tag on one changes every avatar that uses it; list them first.

---

## Destructive avatar tools: prove a thing is unused before destroying it (VRChat projects)

**"No components and no children" does not mean unused.** Any pass that deletes, merges or collapses part of an avatar must first build a reference set and skip everything in it:

- **Every animation clip reachable from the avatar:** each `Animator.runtimeAnimatorController`, plus `VRCAvatarDescriptor.baseAnimationLayers` and `specialAnimationLayers`, plus any clip, controller or blend tree a VRCFury or Modular Avatar component carries. Read both `AnimationUtility.GetCurveBindings` and `GetObjectReferenceCurveBindings`.
- **Resolve each `binding.path` against every root it could mean, not only the avatar root.** A sub-Animator's clips are relative to that Animator. A VRCFury Full Controller's are relative to its own object (or `rootObjOverride`), falling back to the avatar root. An MA Merge Animator or Merge Blend Tree is relative to its own object by default, or to `relativePathRoot` / `RelativePathRoot`. Resolving against all of them over-protects, which is the safe direction.
- **Every `GameObject`/`Component` reference a VRCFury or Modular Avatar component holds**, found by walking it with `SerializedObject.Next(true)` (not `NextVisible`, which skips hidden fields). MA stores most targets as `AvatarObjectReference`: a `referencePath` string from the avatar root (`$$$AVATAR_ROOT$$$` means the root) plus a cached `targetObject`. Resolve the string; the cache can be stale. Detect MA by namespace `nadena.dev.modular_avatar`, VRCFury by "VRCFury" in the class name (true of every component through 1.1460).
- **Renderer `probeAnchor` and `SkinnedMeshRenderer.rootBone`.** Empty Anchor Override objects are the commonest victim.
- **A "remove disabled components" pass must skip any component whose `m_Enabled` a reachable clip animates** (binding type assignable from the component's type, path resolved as above), and skip `VRC.SDKBase.IEditorOnly` components: they never reach the upload, so deleting them saves nothing, and their enabled flag belongs to the tool that reads them. MA (via NDMF's `INDMFEditorOnly`) and VRCFury (via `IVrcfEditorOnly`) both implement it on SDK 3.10+.
- **Constraint sources** (`IConstraint.GetSource(i).sourceTransform`), not merely the transform carrying the constraint.
- **Contact senders as well as receivers**, plus PhysBone and collider roots.

**Keep that reference set separate from the "protected" set used for mesh bones.** Merging them silently disables leaf-bone collapse, because every mesh bone is protected.

**Destructive task lists start unticked.** A pre-selected purge sits one stray click away from running.

---

## Texture VRAM: format before resolution (VRChat projects)

**Reach for the compression format before shrinking anything.** Downscaling always costs visible detail; the format lever usually costs none. Recommend it first in any optimizer UI.

- Uncompressed RGBA is 32 bits per pixel, block compression is 8. Moving Uncompressed to `TextureImporterCompression.CompressedHQ` is the same 4x saving as halving the resolution, without the blur.
- **Let Unity choose the block format** (`CompressedHQ`) rather than forcing `TextureImporterFormat.BC7`. Colour maps want BC7, normal maps want BC5.
- **`Compressed` to `CompressedHQ` is free only for textures carrying alpha.** DXT5 and BC7 are both 8 bpp, so quality rises at no cost. An opaque texture sits on 4 bpp DXT1 and moving it to BC7 **doubles** its memory. Filter on `DoesSourceTextureHaveAlpha` and `alphaSource`.
- Crunch compression is download size, not VRAM. Never offer it as a memory fix.
- Report VRAM with `Profiler.GetRuntimeMemorySizeLong`, which is format-aware.

---

## VPM packages: ship `.meta`, keep Editor-only binaries out of `Runtime/` (VRChat projects)

- **Ship a `.meta` for every asset.** Without one each user's Unity mints its own GUID, and a plugin's importer settings never travel with the package.
- **Native plugins need a `PluginImporter` `.meta` pinned to the platforms they actually support** (`Any: enabled 0`, `Editor: enabled 1`, plus CPU and OS). A native x64 DLL left on "Any Platform" gets dragged into an Android build.
- **Editor-only dependencies belong under `Editor/`.** Magick.NET sat in `Runtime/` for months: 25 MB of native imaging code marked as runtime content on an avatar package.
- A `.meta` is the narrow exception to "never hand-write Unity YAML", but copy a shipped Unity-generated one as the template and confirm the importer inspector after first import.

---

## A VRChat SDK feature: detect the member, never the version (VRChat projects)

- **Test for the API itself.** Find the type in the loaded assemblies and check the field or method by reflection, cached until the next domain reload (a VCC SDK update causes one). A beta, a stable release and any version string then answer correctly.
- **Never read Thry's `VRCSDK` condition or `Runtime/VRCSDK/version.txt` for a version.** In the VPM SDK that file holds `2022.02.25.13.59` (seen on 3.10.6-beta.3).
- **The avatar features often live in `com.vrchat.base`, not `com.vrchat.avatars`.** The Material Contacts fields are in base's `VRC.Dynamics.dll`; the avatars DLLs never carry them.

---

## Unity assets: GENERATE via Unity's APIs, never hand-write the YAML __

**Never hand-author `.anim`, `.controller`, menu or parameter YAML for anything new. Write an idempotent `[MenuItem]` editor script that builds them through Unity's own APIs, and have the user run it.** Hand-written YAML is correct-by-luck; generated YAML is correct-by-construction for GUIDs, fileIDs, sub-asset parenting, `.meta` files and binding hashes.

**The hard blocker that forces this: animation clips carry cached CRC binding hashes, and Unity does NOT recompute them for a hand-written native `.anim`.** In `m_ClipBindingConstant.genericBindings`, the `path:` hash is plain zlib CRC32 of the hierarchy path, but the `attribute:` hash is **something else** (proven 2026-08-14: 0/6 against five candidate string transforms of `material._Prop`). **A wrong attribute hash is invisible: the clip imports clean, the animator shows it bound, and it silently animates nothing.** Do not guess it, and do not leave the binding constant empty hoping Unity rebuilds it.

Use `AnimationUtility.SetEditorCurve(clip, EditorCurveBinding.FloatCurve(path, typeof(MeshRenderer), "material._Prop"), curve)`. Colour and Vector properties need one curve per channel (`._Prop.r`/`.g`/`.b`, `._Prop.x`/`.y`/`.z`/`.w`).

**Make the generator idempotent and KEEP it.** Name-tag everything it creates with a short prefix, and have a re-run delete and rebuild rather than duplicate. **This does NOT contradict another project's "bulk-port scripts are ONE-SHOT, delete them" rule** - that rule targets a generator that *transforms one live source into another* and goes stale the moment either side is hand-edited. A generator that *is the authoring surface* (declarative table in, generated assets out, nothing hand-edited downstream) is the opposite case: it must be kept, because hand-editing its output is exactly what breaks things.

**Build every asset FULLY IN MEMORY before `CreateAsset`, and never mutate an asset while any further `CreateAsset` is still to come.** `AssetDatabase.CreateAsset` triggers an import, and that import **re-reads other assets from disk, silently discarding their unsaved in-memory edits**. So creating asset B throws away whatever you had pending on asset A. The same happens across an `AssetDatabase.StartAssetEditing` batch when it closes. `SetDirty` does not protect against either.

**The shape that actually works is TWO PHASES:**
1. Create every asset FILE that will be needed, populating nothing that cannot be populated before its own `CreateAsset`.
2. `AssetDatabase.SaveAssets`, then load and populate, with **no `CreateAsset` anywhere in this phase**, flushing between stages.

This is unavoidable for assets that reference each other (a root menu needs its submenus to exist before it can point at them), which is exactly the case that keeps breaking.

**Symptom to recognise instantly: only the LAST-created asset has contents and every earlier one is empty.** That is this bug and nothing else.

**Do not delete-and-recreate an asset to "refresh" it. Load it and clear its contents instead.** Delete plus create assigns a **new GUID every run**, so anything referencing it dangles, and it is what triggers the re-import that eats your edits.

_(Both learned the hard way 2026-08-14: the ExposurePlus menu generator wrote six `VRCExpressionsMenu` assets as `controls: []` on its second run. The clips in the same batch were fine, because each clip was fully populated before `CreateAsset` while the menus were created empty and filled afterwards. First run worked because there was nothing to delete yet, which is why the bug hid.)_

**NEVER overwrite a prefab asset while an instance of it is live in an open scene.** `PrefabUtility.SaveAsPrefabAsset` makes Unity reconcile every instance against the new asset. When that instance is **nested inside another prefab** - which is the normal state once a rig is placed on an avatar - the reconciliation reaches into the CONTAINING prefab and can strip its children and overrides. **This nearly destroyed the user's avatar on 2026-08-14 and was only recovered by repeated Ctrl+Z.** Gate the write: scan every open scene for instances, and default to cancelling. Searching by hand beats a single API call, because the rig may be an instance, an unpacked copy, or nested several prefabs deep.

**Build temporary hierarchies in an isolated preview scene, never the user's open scene.** `new GameObject(...)` and `GameObject.CreatePrimitive(...)` are born in the ACTIVE scene. Any exception between creation and cleanup leaves that litter in the user's scene permanently. Use `EditorSceneManager.NewPreviewScene`, `SceneManager.MoveGameObjectToScene` for each primitive, and close the preview scene in a `finally`.

**In a destructive-action dialog, make the safe choice the FIRST button.** `EditorUtility.DisplayDialog` returns true for the first button and closing the window returns false, so the safe path is then also what happens on Escape or a stray click.

**Verify the generated output; never trust the success message.** Better still, have the generator verify itself and `Debug.LogError` on any problem. The checks that actually catch silent failures:
- **Every generated menu has a non-zero control count, and every SubMenu control has a non-null `subMenu`.** An empty menu looks completely normal in the inspector and only shows up as a dead radial in game.
- **Layer `m_DefaultWeight` must be 1.** The `AddLayer` plus `controller.layers` get/modify/set copy dance is easy to get wrong, and weight 0 is a perfect silent no-op.
- Binding `path:` and `attribute:` resolve to the intended renderer. A property declared on a *different material* means a *different mesh path*; check which material declares it before writing the clip.
- State config matches the working pattern already in the file.
- Both halves of any duplicated declaration agree (see the parameter rule below).

---

## VRChat avatar parameters: FIVE places must stay in sync __

Adding one avatar parameter is never one edit. Miss a sync point and it half-works, which is harder to debug than a clean failure:

1. **The `VRCExpressionParameters` asset** - the VRCFury install path reads this.
2. **The Modular Avatar `ModularAvatarParameters` component on the prefab** - **MA declares its own separate copy** and does not read the expression parameters asset. Reach it via `SerializedObject`/`FindProperty` so the script still compiles without MA installed. Its `syncType`: `1` = Int, `2` = Float, `3` = Bool.
3. **The animator's `m_AnimatorParameters`** (`m_Type`: `1` = Float, `3` = Int, `4` = Bool; set `defaultBool` for bools, not just `defaultFloat`).
4. **A layer + state + clip** that actually drives something.
5. **The menu asset** (max **8** controls per menu).

Other settled facts:
- **`networkSynced: 0` parameters cost no sync bits.** Local-only controls are effectively free; do not ration them or contort a design to save them.
- **Radial puppet pattern:** one layer, one state, `m_Speed: 0`, `m_WriteDefaultValues: 1`, `m_TimeParameterActive: 1`, `m_TimeParameter: <param>`, and a clip ramping lo to hi over 16 frames at 60 fps. The 0..1 parameter maps to normalised clip time.
- **A discrete choice is an Int parameter plus Toggles, never a radial.** Landing exactly on option 3 with a thumbstick is miserable.
- **Material properties driven by an animator layer are rewritten every frame.** Setting values on the material alone is silently overwritten in play mode. A preset therefore needs *both*: a `VRCAvatarParameterDriver` for the animator-driven properties, and a clip for the material-only ones.
- **WriteDefaults footgun:** a WD-on state writes defaults for properties animated elsewhere in the controller. Give a preset's On and Off states an **identical property set**, and keep a preset layer to properties no other layer touches so the two can never fight.
- A non-destructive preset (drives only unclaimed properties, no driver on the Off path) leaves the user's own settings intact underneath. Prefer that over one that overwrites them.

---
