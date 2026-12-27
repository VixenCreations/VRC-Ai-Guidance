# Shaders that use all of Unity: lighting research and optimization

> Part of VRC-Ai-Guidance. A digest of Unity's own shader source, Unity's manual, and the Vixens Toolbox lighting research with the papers behind it. Unity versions change: check the include file or the manual page before you rely on a line number.

Read this before you write, review or speed up a shader for VRChat on Unity 2022.3 with the Built-in Render Pipeline. It has three parts:

1. **What the engine gives a shader:** each light route and engine feature, with the Unity include file and line that implements it.
2. **What our lighting research measured:** the rules that came out of ten numerical experiments, each with its number, its table and the paper it builds on.
3. **How to keep a shader fast:** compile cost, keywords, variants, registers, branches and loops, with the measurements that taught each rule.

Gathered 2026-12-27 from:

- **"One Light, Every Route"**, the Vixens Toolbox lighting research report (Vixenlicious, VixForge Interactive; 25 September 2026, updated 9 October 2026): https://vixencreations.github.io/VixenToolBox/research.html. Its research kit, with every script and every log: https://github.com/VixenCreations/VixenToolBox/tree/main/Website/research-kit.
- **Unity 2022.3.22f1's built-in shader includes**, `Editor/Data/CGIncludes` in the editor install. Line numbers below are from that version.
- **The Unity 2022.3 manual:** `shader-keywords.html`, `shader-branching.html`, `SL-MultipleProgramVariants-declare.html`.
- **Unity's Graphics repository** (`com.unity.render-pipelines.high-definition/Runtime/Lighting/SphericalHarmonics.cs`) for the spherical harmonic (SH) packing that the Built-in includes do not show.
- **Measurements from VixForge and VixenWear shader work**, 2026-06 to 2026-09, and one check run for this file on 2026-12-27.

**Which source wins:** Unity's include source for what the engine does; the paper for measured error; your own `Compiled-*.shader` dump and `Editor.log` for what your shader costs.

**Other files cover the rest.** NaN, motion vectors, render state, OpenGL editors and `dynamic_branch` traps: `shader-and-editor-traps.md`. Third-party lighting includes (Light Volumes, LTCGI) and light conversion tools: `world-lighting-tools.md`. What a world shader needs to bake, and why locked shaders lose baked light: `../vrchat/world-sdk-checks-and-optimization.md`. Batch material and keyword tools: `material-and-texture-tools.md`.

## The research behind this file

| What | Count |
|---|---|
| Numerical experiments | 10: eight from 23 to 26 September 2026, two later (directional lightmaps, a compute shader compile) |
| Tables and figures | 25 tables, 4 figures |
| References | 19, of which 4 are SIGGRAPH work |
| Scripts | 27 in the research kit. All 26 that have a log from the first run reproduced it on a second setup (Python 3.14.7, NumPy 2.4.6) |
| Full run of the kit | About 16 minutes on a desktop CPU. It needs Python 3.8 or newer and NumPy, and no Unity, GPU or data files |
| First runs that were wrong | 5, kept beside the corrected runs |
| Defects found and fixed outright | 2 in the shaders (highlights a third of Unity's; normals pushed inside the surface), plus baked light units off by 2 to 25 times and a 600 second compiler timeout in the light baker |
| Base work | A Fibonacci lattice script from 31 August 2026 |

**The method is the part to copy.** The report followed four rules:

1. Measure before you build.
2. Take every claim about the engine from Unity's manual or source, never from memory.
3. Keep failed first runs beside the corrected ones, so the record shows how each result came about.
4. Ship a method that changes a creator's look behind a switch that compares it with the old look. Fix a defect outright.

Shader behaviour is checked with line-for-line Python ports of the shader code, run on test scenes. Integrals over the sphere use a 200,000-point Fibonacci lattice. References are dense midpoint grids. Where a result depends on noise, the reference runs twice with independent rotations, and the difference is the noise floor. Test scenes are analytic: skies with a sun, studio softboxes and a room with a window, with dynamic ranges up to 400 to 1. Errors are RMS over many scenes, as a share of the peak or the mean.

### The references, and what each one settled

| # | Work | Venue | What the research took from it |
|---|---|---|---|
| 1 | Unity Manual 2022.3: Forward rendering path; Light Probes technical information; Advanced Reflection Probe features; Lightmap Parameters; Light falloff | Unity manual | The routes a light takes; probes give no highlight; box projection is a graphics tier setting |
| 2 | UnityCsReference, `Runtime/Export/GI/Lightmapping.cs` (`LightmapperUtils`), 2022.3 | Unity C# source | The lightmapper applies intensity before the conversion to linear |
| 3 | Unity Graphics, `com.unity.render-pipelines.core/Runtime/PathTracing` (`LightFalloffLUT.cs`, `LightSampling.hlsl`, `PathTracingUtil.cs`) | Unity's open-source GPU lightmapper | The Legacy falloff curve; punctual lights times pi, area and emissive light as radiance |
| 4 | E. Heitz et al., Real-Time Polygonal-Light Shading with Linearly Transformed Cosines | ACM Transactions on Graphics 35(4), 2016 (the SIGGRAPH 2016 papers issue) | The clamped-cosine integral over a sphere cap; the vector form factor of an area light; LTCGI is built on it |
| 5 | S. Lagarde, C. de Rousiers, Moving Frostbite to Physically Based Rendering 3.0 | SIGGRAPH 2014 course notes | The closed form of the sphere-cap integral for sphere lights |
| 6 | B. Karis, Real Shading in Unreal Engine 4 | SIGGRAPH 2013 course notes | Roughness widened by light size; the representative point |
| 7 | B. Walter, S. R. Marschner, H. Li, K. E. Torrance, Microfacet Models for Refraction through Rough Surfaces | Eurographics Symposium on Rendering 2007 | The GGX distribution |
| 8 | R. Ramamoorthi, P. Hanrahan, An Efficient Representation for Irradiance Environment Maps | SIGGRAPH 2001 | SH irradiance; the Funk-Hecke scaling of each band |
| 9 | P.-P. Sloan, Stupid Spherical Harmonics (SH) Tricks | GDC 2008 | SH notation: 27 values for L2 |
| 10 | R. Guy, M. Agopian, Physically Based Rendering in Filament | Google | The anisotropic roughness convention; the bent reflection normal |
| 11 | M. Roberts, The Unreasonable Effectiveness of Quasirandom Sequences | Blog post, 2018 | The R2 and R_d sequences |
| 12 | R. Cranley, T. N. L. Patterson, Randomization of Number Theoretic Methods for Multiple Integration | SIAM Journal on Numerical Analysis 13(6), 1976 | A random offset per sample site keeps a lattice estimator unbiased |
| 13 | J. Jimenez, X. Wu, A. Pesce, A. Jarabo, Practical Realtime Strategies for Accurate Indirect Occlusion | Activision technical memo ATVI-TR-16-01, 2016 | In the list; no section of the report cites it |
| 14 | T. J. Sobotka, AgX view transform | As shipped in Blender | The camera's response curve |
| 15 | RED_SIM, VRC Light Volumes | VRChat community | L1 SH in 3D textures; point, spot and area lights |
| 16 | _pi_ (PiMaker), LTCGI | VRChat community | Polygon lights through linearly transformed cosines |
| 17 | AcChosen, VR Stage Lighting (VRSL) | VRChat community | The light wash |
| 18 | Poiyomi, Poiyomi Toon Shader | VRChat community | The rim width and blur ramp that VRChat toon shaders share |
| 19 | T. Hesterberg, Weighted Average Importance Sampling and Defensive Mixture Distributions | Technometrics 37(2), 1995 | The defensive mixture that removes the horizon noise in directional lightmaps |

**Read the primary work before you use a formula from it.** The formulas below are the report's. The report names the source of each, and its "The equations" blocks give the derivations.

## Part 1: What the engine gives a shader

Paths are relative to `Editor/Data/CGIncludes` in Unity 2022.3.22f1. A shader that skips one of these leaves a route of light dark, or a feature broken, in some world.

### The seven routes a light takes to an avatar

In the forward path, Unity shades the brightest lights per pixel, up to four point lights per vertex, and folds the rest into SH. **A light changes route as it or the object moves** (manual, Forward rendering path). A material that shades each route in a different way changes its look as the avatar walks. Part 2 gives the fix.

| Route | What arrives | What the shader must do |
|---|---|---|
| 1. Per-pixel lights | Full direction, shadows, cookies | `ForwardBase` for the main directional light, `ForwardAdd` with `Blend One One` for the others. Attenuation through `UNITY_LIGHT_ATTENUATION` (`AutoLight.cginc:169`). Give `ForwardAdd` every lighting feature the base pass has: rim, highlights, terminator controls |
| 2. Per-vertex lights | Up to four point lights under `VERTEXLIGHT_ON` | Unity's `Shade4PointLights` (`UnityCG.cginc:253`) runs per vertex: no normal map, no highlight. Read the same `unity_4LightPos*` data in the pixel stage and run the per-pixel light code on it |
| 3. SH lights and light probes | L2 SH, 27 values, diffuse only | `SHEvalLinearL0L1` (`UnityCG.cginc:328`), `SHEvalLinearL2` (341), `ShadeSH9` (359), `ShadeSHPerPixel` (`UnityStandardUtils.cginc:184`). Standard evaluates L2 per vertex and L0 and L1 per pixel, unless `UNITY_SAMPLE_FULL_SH_PER_PIXEL` is set (same file, 187 and 203). Unity gives no highlight from probes. Read the packing trap below before you weight a band |
| 4. VRC Light Volumes | L1 SH in 3D textures; point, spot and area lights projected to L1 per pixel | Guard the include (`world-lighting-tools.md`, item 8). Rebuild the missing L2 band, and shade each Light Volume light at its own size (Part 2) |
| 5. LTCGI | Polygon lights through linearly transformed cosines | Feed its result to the same rim and highlight code as the other routes. Turn its rim feed on by default |
| 6. VRSL light wash | Stage light colour and direction | Same as LTCGI |
| 7. Baked lightmaps (worlds) | `LIGHTMAP_ON`, `DIRLIGHTMAP_COMBINED`, shadow mask | `DecodeDirectionalLightmap` (`UnityCG.cginc:586`). A Meta pass for the bake: `UnityMetaFragment` (`UnityMetaPass.cginc:286`), which reads `unity_MetaFragmentControl` (line 12) |

**VRChat removes any component that is not on its allow list when a world loads.** Baked data cannot live in a custom component. Write it into Unity's own serialized slots: the lightmap colour texture, its directional companion and the shadow mask.

### Unity packs part of L2 into `unity_SHAr.w`

`SHEvalLinearL2` (`UnityCG.cginc:341`) has no constant term: it multiplies `unity_SHBr.z` by `z*z` alone. The constant half of the L2 zonal term is folded into `unity_SHAr.w`. Unity's Graphics repository shows the packing (`com.unity.render-pipelines.high-definition/Runtime/Lighting/SphericalHarmonics.cs:131` and 137): `.w = sh[0] - sh[6]` and `SHB.z = 3 * sh[6]`.

**So `unity_SHAr.w` is not the L0 band.** `ShadeSH9` adds the parts back together, and the fold is invisible. It matters when you scale bands separately, or when you divide by L0:

```hlsl
// a = (a0, a1, a2): the band weights of the material's own lighting kernel (Part 2)
half3 ShadeSHWeighted(half3 n, half3 a)
{
    half3 c6 = half3(unity_SHBr.z, unity_SHBg.z, unity_SHBb.z) / 3.0;
    half3 L0 = half3(unity_SHAr.w, unity_SHAg.w, unity_SHAb.w) + c6;
    half3 L1n = half3(dot(unity_SHAr.xyz, n), dot(unity_SHAg.xyz, n), dot(unity_SHAb.xyz, n));
    half3 L2n = SHEvalLinearL2(half4(n, 1.0)) - c6;
    return max(0.0, a.x * L0 + a.y * L1n + a.z * L2n);
}
```

At `a = (1, 1, 1)` this is the same sum as `ShadeSH9` in a linear colour space project.

**What the fold costs when you ignore it** (measured 2026-12-27, one directional light, 200 random directions, RMS against the shaped per-pixel look as a share of its peak): with the band weights applied to the folded `.w`, the error at Soften 0.5 is 0.070 against 0.030, and at Soften 1 it is 0.110 against 0.000. The worst case, a light from straight above, reaches 0.278. At the default settings all three weights are 1 and the two forms agree. **A shader that already weights the packed value can add one term:** `(a0 - a2) * half3(unity_SHBr.z, unity_SHBg.z, unity_SHBb.z) / 3.0`. In a float32 port it matched the clean-band formula to 2.8e-7, and at weights (1, 1, 1) the output stayed bit-identical (measured 2026-12-27). The term is for Unity's probe rows only: Light Volume L1 data has no packed L2, so leave it out there. The same trap applies to anything that divides by L0, such as the directional share `d` below and a non-linear L1 reconstruction, and to anything that reads `.w` as the average ambient level. Use `.w + SHB.z / 3` as L0 and `SHEvalLinearL2 - SHB.z / 3` as L2 there. In one shader set this put a non-linear L1 reconstruction exactly onto the values the research measured for it, brought probe highlights from 0.87 to 1.00 of their true strength, and removed an ambient level error of up to 62% (measured 2026-12-27).

### Engine features to hook into

- **Reflection probe blending and box projection.** `UNITY_SPECCUBE_BLENDING` (`UnityGlobalIllumination.cginc:163`) and `UNITY_SPECCUBE_BOX_PROJECTION` (line 153, through `BoxProjectedCubemapDirection`). Both come from the graphics tier settings: each keyword exists only where the tier turns it on. In the research, box projection was the largest single gain for reflections (Table 14). A shader can project a probe that carries box data when the tier keyword is off. This relies on Unity uploading the probe's box data in that case; where it does not, leave the probe unprojected.
- **Probe mip from roughness.** Use Unity's mapping, `perceptualRoughness * (1.7 - 0.7 * perceptualRoughness)` (`UnityImageBasedLighting.cginc:536`), times `UNITY_SPECCUBE_LOD_STEPS`, which is 6 (`UnityStandardConfig.cginc:9`). Then a probe reads the same blur on your material as on Standard.
- **Light Probe Proxy Volumes.** `UNITY_LIGHT_PROBE_PROXY_VOLUME` comes from the tier settings, and the `nolppv` pragma turns it off (`UnityShaderVariables.cginc:282`). Unity samples L0 and L1 from the volume with `SHEvalLinearL0L1_SampleProbeVolume` (`UnityCG.cginc:390`) and still takes L2 from the global constants.
- **Stereo and instancing.** `UNITY_VERTEX_OUTPUT_STEREO`, `UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO`, `UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX` and `UNITY_SETUP_INSTANCE_ID` (`UnityInstancing.cginc:153`, 156, 162, 212). Every pass that draws for the camera needs them. The `ShadowCaster` pass also draws the camera depth texture, so it needs them too. A desktop editor never shows a broken VR variant: compile one (Part 3).
- **Shadows and depth.** A `ShadowCaster` pass. Effects that read `_CameraDepthTexture` depend on it: `shader-and-editor-traps.md`, "Render state a pass does not write, and effects that read depth".
- **Unity's specular scale.** `specularTerm = V*D * UNITY_PI` (`UnityStandardBRDF.cginc:285`). Unity's light colour is irradiance over pi, and its diffuse term drops the 1/pi of Lambert. A shader that drops 1/pi from diffuse and keeps it in the specular distribution gives every realtime highlight a third of Standard's brightness. The research found this defect in all six of its own shaders.

## Part 2: Lighting rules from the research

Each rule names the report's section and table. The numbers are RMS error as a share of the peak unless the line says otherwise.

### Shade one light the same way on every route (section 5)

**The problem.** Soften and Hardness, the terminator controls, reached per-pixel lights only. A light that Unity moved to another route changed look by up to 0.29 RMS. A Light Volume light peaked 25% dimmer than the same light per pixel (Table 3).

**The fix: band weights.** Any lighting kernel that depends only on the angle to the light (a zonal kernel) scales each SH band by one number. This is the Funk-Hecke theorem, as Ramamoorthi and Hanrahan [8] use it. Divide your kernel's band values by those of the clamped cosine that Unity and Light Volumes store (pi, 2 pi / 3, pi / 4), and multiply the stored bands by the result. For the terminator kernel `K(c) = saturate((c + s) / (1 + s))^p`, with `s` = Soften and `p = lerp(1, 0.15, Hardness)`:

```
a0 = 2 (1 + s) / (p + 1)
a1 = 3 (1 + s) ((1 + s) / (p + 2) - s / (p + 1))
a2 = 4 (1 + s) (3 c2 - 1 / (p + 1))
c2 = (1 + s)^2 / (p + 3) - 2 s (1 + s) / (p + 2) + s^2 / (p + 1)
```

- At the default settings all three weights are 1, so nothing changes until a creator moves a control. The method is opt-in by its own maths.
- Probe error with the weights: 0.000 to 0.057, against 0.030 to 0.333 without them (Table 4).
- Apply the weights to the unfolded L0 (Part 1, packing trap).

**A non-linear L1 reconstruction adds contrast, never accuracy.** It was less accurate than plain linear SH in every case. On Unity's L2 probes it was six times less accurate than Unity's own path at the defaults, and its peak for one light was 31% too high (section 5). Ship it as a look and call it a look.

**Light Volumes carry L1 only. Rebuild L2 from L1.** For one light plus a uniform sky, the L2 band is exactly `0.625 |L1| P2(n . L1dir)` per colour channel. Several lights overshoot that, so scale by `sqrt(d)`:

```
L2(n) ~ 0.625 |L1| sqrt(d) P2(n . normalize(L1))
d     = min(|L1| / (2 L0), 1)
P2(x) = 0.5 (3 x^2 - 1)
```

One-light error falls from 0.115 to 0.046; six lights from 0.092 to 0.087 (Table 5).

**Per-vertex lights:** read them in the pixel stage and run the per-pixel light code. They gain normal maps and highlights, which Unity's per-vertex path never gives them.

### Rim light: a light lobe, fed by every light (section 4)

The rim "did basically nothing" with the third-party lighting systems. An audit found four causes. Check your rim for each:

1. **The Width control was linear in a Fresnel exponent.** At its default the rim rose above 0.1 only in the outer 0.72% of a silhouette, thinner than a pixel.
2. **The rim gathered light on a cosine lobe around the normal.** A light straight behind the silhouette, which is what a rim light is, sat 90 degrees away and gave nothing.
3. **The additive pass had no rim,** so realtime point and spot lights never made one.
4. **The LTCGI and VRSL rim feeds were off by default.**

The rebuilt rim:

```hlsl
// u: distance in from the silhouette as a share of the limb radius; w = Width / 10, b = Blur
float u = 1.0 - sqrt(saturate(1.0 - NdotV * NdotV));
float du = fwidth(u);
float t = saturate((u - w * (1.0 - b) + du) / (w * b + 2.0 * du));
float rim = 1.0 - t * t * (3.0 - 2.0 * t);
// the lobe direction always points behind the silhouette
float3 rimDir = Unity_SafeNormalize(N - V);
```

- The screen-space derivative `du` keeps the edge one pixel soft at any distance.
- `N - V` is zero where the surface faces the camera, and `normalize` of zero is NaN. Use `Unity_SafeNormalize` (`UnityStandardBRDF.cginc`), or guard the length.
- **Do not use `normalize(N + reflect(-V, N))`.** It turns toward the camera and drew a ring a quarter of the way in (0.16) for a light at the camera.
- The falloff for a light is the clamped cosine integrated over a sphere cap: the base integral of the LTC work [4], in the closed form for sphere lights [5]. Wrap sets the cap's angular radius, `sigma = (pi / 2) * Wrap` (Wrap 0 is Lambert, Wrap 1 is half Lambert). The cap gives probe and Light Volume light the same lobe through three band weights: `a0 = 2 / (1 + cos sigma)`, `a1 = 1`, `a2 = cos sigma`.
- Results: SH against the exact integral over 300 skies, mean 0.2%, worst 0.9% of peak (Table 1). A Light Volume light behind the avatar gave a rim of 0.005 before and 0.638 after, 2% in from the edge (Table 2).

### Highlights (sections 6 and 9)

- **Match Unity's specular scale** (Part 1). The research found highlights a third of Unity's, and of the Light Volumes and LTCGI highlights on the same material.
- **Normal strength above 1: scale the slope.** A lerp from the flat normal past 1 extrapolates the normal toward the surface. For a stored normal with height `n.z`, it goes inside the surface whenever `n.z < 1 - 1/k`. At strength 5 that was 18.4% of normals (Table 20). Scale the slope instead, which is the normal of a surface `k` times taller and never goes inside:

  ```hlsl
  // strength k: the normal of a surface k times taller
  n = normalize(half3(n.xy * k, n.z));
  ```

- **Give a light a size.** Unity's point and spot lights have no size, so the material must give it. A light of angular radius `r` widens the GGX lobe [7] as `alpha' = alpha + 0.5 * tan(r)` [6]. The widened distribution still integrates to 1, so it keeps energy with no extra normalization. A 5 degree light makes the highlight of black gloss latex ten times larger and puts all of it where the camera curve shows detail (Table 6).
- **A probe holds a highlight in its L1 band.** For one small light, `2 |L1|` recovers its strength to 0.9998 and its direction to within 0.24 degrees. With a sky, weight it by `d^0.5` (`d` as above, from the unfolded L0). That halves the false highlight a plain sky makes, from 22% to 10% of the sky's power, and finds the sun within about 10 degrees in the median case (section 6).
- **Know what the camera keeps.** The research ran shader values through the in-world camera's own curves. A highlight 10% brighter stops being visible above linear 7.2 in AgX (5.3 stops over mid grey), 4.2 in ACES and 1.5 in Khronos PBR Neutral. A world that renders without HDR clips at 1 before any camera sees it: a highlight of 8, darkened two stops in the camera, shows at 0.877 from an HDR world and at 0.561, flat grey, from a clipped one.

### Reflections (section 8)

- **Box projection is the largest single gain** (Table 14). Turn it on, or project in the shader (Part 1).
- **Probe leaks:** a probe captured mid-room shows a bright window to a corner that cannot see it. Scaling the probe by local over probe irradiance fights box projection in an open room (error 0.390 to 3.957 at roughness 0.2). A darken-only form keeps the box projection gain there and cuts the worst leaks in an alcove. It darkens some reflections that were right.
- **No useful reflection probe:** L2 probe data, convolved with the GGX lobe's own band weights, gives a reflection that follows the local light. From perceptual roughness 0.8 the error is 6 to 18% (Table 15). The weights relative to Unity's stored bands, fitted over perceptual roughness `r` from 0.5 to 1 with a worst error of 0.0034:

  ```
  1.5 k1 = 0.52552 r^2 - 1.39581 r + 1.86946
  4   k2 = 3.67256 r^2 - 8.81053 r + 6.14007
  ```

  At roughness 1 both reach 1, the irradiance weights.
- **Anisotropy:** use Filament's convention [10], `at = alpha (1 + k)` and `ab = alpha (1 - k)`. **The bent reflection normal is a look, not a match:** it raised error by up to 2.8 times. Eight probe lookups on the lobe's median ring, each at the smaller roughness and weighted by `N . l`, cut error by 28 to 46% at anisotropy 0.5 and above (Table 13). They are slightly worse at anisotropy 0, so switch them on above 0.3 only.
- **A prefiltered cubemap cannot stretch.** Even without anisotropy, one lookup missed the real lobe by 0.50 to 0.66 RMS in a high-contrast environment, because the reflection stretches at grazing views.

### Light Volume point, spot and area lights (section 9)

Light Volumes computes each of these lights per pixel, with its exact direction and size, and then packs them into L1 SH. Band weights on the packed SH change almost nothing, because they are 1 at the defaults. **Shade each light one at a time instead.**

- **The two families use different conventions.** A point light reaches the surface as `l0 (1 + kappa c)`: twice its irradiance facing the light, half of that at 90 degrees. An area light is stored the way a baked volume stores light, with a quarter of the irradiance in its first band. No single scale matches both.
- **Keep each light's energy and give it its true shape.** Keep the total light that Light Volumes gives it, averaged over every direction a surface can face. Take the shape from the exact integral over the light's real size. A sphere cap of angular radius `sigma` averages `1 / (2 (1 + cos sigma))` of its facing value over all normals. An area light becomes the cap with the same vector form factor [4], from its four corners.
- **Results** (Table 17): area lights 0.000 to 0.021 RMS against brute-force integration, against 0.146 to 0.203 for the packed form. Facing value 1.00 to 1.03 times the truth, against 0.50 to 0.69. Normals lit that face away from the panel: 0%, against up to 41.4%.
- **Highlights:** Light Volumes' own widened lobe is best for a small light (0.001 to 0.013 at 3.5 degrees). Blend it into a representative point [6] as the light grows, and never exceed the light's own radiance: mean 0.117 against 0.293 for panels (Table 19). A sphere light uses `alpha' = min(1, alpha + 0.5 * sin(sigma))` and `(alpha / alpha')^2` as its energy factor.
- **Cost:** with every Light Volume light in range counted, lights behind a surface included, a crowded spot can reach the world's overlap limit sooner than Light Volumes' own path.

### Baked light and lightmaps (sections 7, 8 and 10)

These rules apply to any baker, and to any world shader that decodes a lightmap.

- **A lightmap texel stores irradiance divided by pi.** Under this convention a baked and a realtime light with the same settings look alike. Unity's open-source lightmapper [3] multiplies punctual lights by pi and leaves area and emissive light as radiance.
- **Unity converts (colour times intensity) to linear,** unless the project turns on linear intensity, which Built-in projects leave off [2]. Converting the colour first and multiplying after agrees only at intensity 1: 0.16 of Unity's value at intensity 4, 4.9 times too bright at 0.25 (Table 11).
- **Unity bakes point, spot and area lights with its Legacy falloff:** `1 / (1 + 25 x^2)`, with `x` the distance over the range, faded linearly to zero as `x^2` goes from 0.64 to 1 [3] (Table 12). With the intensity error, a downlight at intensity 4 baked about 25 times too dim at 5 metres.
- **Four more details from the same source:** the bounce colour is colour times intensity times the Indirect Multiplier, converted as one value. The spot light's inner cone derives from its outer angle. Shadow size applies only to lights set to Soft Shadows. Rectangle and Disc area lights emit colour times intensity as radiance from the front face, cut off at their range.
- **Unity's directional decode divides by the directional texture's alpha.** Never use alpha 0 as a format flag: every other lightmapped material would come out about 10,000 times too bright.
- **Other shaders read the directional texture as Unity's encoding.** The research's MonoSH ratio encoding beat Unity's in five scenes of five (Table 22), but it fits only a scene lit entirely with your own shaders. Keep the decode a per-material option.
- **A lightmap is not a light meter.** Exposure fitted from lightmap values failed twice in the engine, because a lightmap misses the realtime direct light of Mixed lights and the sky. Fit exposure to the average of rendered views.
- **Sampling, for a baker or any shader that estimates an integral:**
  - A rotated Fibonacci lattice gave 2.5 times less error than random samples at 16 samples, and 13.3 times less at 1024. Both are unbiased (Table 7).
  - Jitter the sample position across the texel with an R4 sequence [11], with a per-texel rotation [12]. Shadow-edge error falls from 0.256 (texel centre only) to 0.007 at 256 samples (Table 9).
  - Aim a shadow ray at a point on the light's disc, so baked lights take the size from Baked Shadow Angle and Baked Shadow Radius.
  - Directional data from cosine-weighted rays divides by the cosine, so its noise has no upper bound at the horizon. Mix 40% uniform hemisphere samples into the ray distribution (a defensive mixture [19]): the tail goes away with no bias (Table 21).

## Part 3: Fast shaders and sane compile times

### Measure the right thing first

Each rule below exists because a convenient number answered a different question. Six of them produced a published wrong number.

1. **`Editor.log` is the only variant count,** in its `compiled N variants (Xs CPU)` lines. It appends for the whole Unity session. Split it into one block per relock (a new block starts when a pass or stage repeats), and compare block to block. One shader's lines summed over a session gave "2,022 variants, 6,466 s" for a relock that was 806 variants and 2,170 s.
2. **`ParsedCombinations-*.shader` lists the variants used in the scene,** not the compiled space. It said 326 for a material whose real count was 806.
3. **Check that the other shader compiled at all** before you form a ratio. An unedited shader is a cache hit: 0 variants, 0.0 s.
4. **`insize=` in the shader compiler log leaves out `#include` content.** It is no measure of code size across shaders with different include layouts.
5. **Group by shader name, never by file path.** Third-party shaders sit in folders named after the product they came with.
6. **A ratio between shaders with different features is not like for like.** Say so every time, or do not quote it.

**For cost per pixel, read Unity's own dump.** The shader inspector's compile-and-show-code writes a summary above each `Pass {` (for example `d3d11: 2922 avg math (2908..2932), 26 avg texture`) and a `// Stats: N math, N temp registers, N textures, N branches` line above each program. That is real variants, real includes and real defines. `tools/unity_logs.py` reads both.

**Read the temp register count, not only the math count.** A dynamic branch skips math when a feature is off. The GPU still allocates registers for the worst path through the program (manual, `shader-branching.html`), and that costs occupancy on every pixel. One measured avatar shader sat at 51 temp registers with 69 of its 70 feature toggles off.

**For a shipped product, the number that matters is the end user's relock,** not the developer's build.

### Keywords and variants

- **Unity's limits are not the ones you hit.** Unity 2022.3 allows 65,534 local keywords per shader and 4,294,967,294 global keywords (manual, `shader-keywords.html`). The limit you hit is the shader compiler's preprocess timeout. About 11 `shader_feature` keywords (2^11 variants) on a big surface shader gave `Preprocess ... Compiler timed out (0x80000008)`, then a false `Parse error ... unexpected $end ... at line 1`.
- **Declare keywords `shader_feature_local`, with a prefix unique to your shader** (ours is `VixForge_`). A world loads Light Volumes, LTCGI, VRSL and avatar shaders next to yours. In our worlds, a local keyword whose name another shader declared global behaved as global, joined the world's shared keyword set and multiplied against Unity's lightmap and shadow variants. Do not prefix Unity's own keywords (`LIGHTMAP_ON`, `DIRLIGHTMAP_COMBINED`, `UNITY_PASS_*`). Do not rename a third-party runtime contract: its uniforms and public functions (`_Udon*`, `_UdonLightVolume*`, `_LTCGI_*`, `AudioLinkData`, `LTCGI_Contribution`).
- **Declare mutually exclusive keywords as one set.** One `#pragma shader_feature_local _ A B C` line gives N+1 variants. Separate lines give 2^N.
- **Turn a keyword into a runtime branch when it gates no sampler and no heavy include,** and a uniform already switches the feature. Keep a keyword when it gates a sampler declaration (D3D11 allows 16 samplers per program) or a heavy include such as LTCGI or Light Volumes. One world main pass went from 2,048 to 256 variants this way.
- **`dynamic_branch` keywords are uniforms.** `#if defined()` on one is always false, and Unity 2022.3.22f1 still compiled every combination in one measured shader: `shader-and-editor-traps.md`, items 7 and 8 of "Probe volumes, shadow caster offsets and Thry lockers". A keyword declared both `dynamic_branch` and `shader_feature` becomes `dynamic_branch` (manual, `SL-MultipleProgramVariants-declare.html`).
- **Every `multi_compile` must be read by the shader.** One the code never tests doubles the variants for nothing (`world-lighting-tools.md`, item 10). Remove Unity's built-in variants that your passes never read with `#pragma skip_variants`.
- **Locking is the production path:** a Thry-style lock bakes one variant per material. On a locked material the lever is the animated property set. A toggle marked animated stays a runtime uniform, so its feature keeps its code, textures and constants. One material kept 26 textures and a 5,936 byte constant buffer from twelve animated toggles. Keep the unlocked shader importable with the rules above.

### Branches and loops

- **Take gradients before a dynamic loop.** Sample with `tex2Dgrad` and derivatives from outside the loop, or `tex2Dlod` inside a `[loop]` (`world-lighting-tools.md`, item 12).
- **Evaluate a chosen light outside the branch that chose it.** A compute shader's trace kernel went from 0.7 s to the 600 s compiler limit (X3511, X3531, both about loop unrolling) after a rebuild. A bisect with fxc, one change per copy, found the cause: a light evaluated inside the branch that selected it. With the evaluation made unconditional, the kernel compiled in 1.5 s. A single exit with the conditional evaluation kept did not help. Marking every loop and branch on top of the bad layout turned the timeout into an immediate error. The shipped layout evaluates unconditionally and marks every loop: 1.7 s and 2.4 s (Table 23).
- **Stereo can break a locked geometry shader.** In stereo, `UnityShaderVariables.cginc` turns `unity_CameraProjection`, `unity_MatrixVP` and `_WorldSpaceCameraPos` into arrays indexed by `unity_StereoEyeIndex`. A locked fur geometry shader then failed fxc with X4580 in `UNITY_SINGLE_PASS_STEREO` and `STEREO_INSTANCING_ON`. For a screen-size estimate, read eye 0 with a constant index under `USING_STEREO_MATRICES` (`unity_StereoCameraProjection[0]._m11`), and keep the plain name outside stereo. Compile-and-show-code leaves a failed variant out with no error: read the Console, and test the locked copy, not the source.
- **Prove a refactor changes no bytecode.** `tools/fxc_harness.py` compares D3D11 bytecode of a pass before and after an edit, and tells an fxc error from an OpenGL translation crash. Unity's own compile is the check that counts for shipping; the harness answers only "did this edit change the output".

## Ship it

- **Put a method that changes a creator's look behind a switch, off by default.** The research shipped band weights, the rebuilt L2, per-vertex lights through the per-pixel code, the reflection changes and per-light Light Volume shading behind one switch, off by default (Table 24, state on 9 October 2026).
- **Fix a defect outright, in the default path.** Unity's specular scale and normal strength above 1 shipped as plain fixes. Would anyone choose the broken result on purpose? If not, it gets no switch.
- **Verify in three steps:** a line-for-line port against brute force (the research kit's method), then the Unity editor, then VRChat itself.
- **Write down what the method does not settle.** The report lists its open points (section 13). Three of them affect a shader:
  - Unity's spot light edge uses a lookup table that no readable source shows.
  - A panel closer than its own size keeps up to 0.35 RMS in its highlight. Linearly transformed cosines [4] would close that gap, but need a lookup texture.
  - A long, thin area light is treated as a round cap for diffuse light: 0.078 RMS on a 3 by 0.1 metre strip.

## Checklist for a new or reviewed shader

1. Every route in Part 1 reaches the same lighting code, `ForwardAdd` and the per-vertex lights included.
2. Every lighting control (terminator, rim, wrap) reaches probes and Light Volumes through band weights.
3. Band weights and any division by L0 use the unfolded L0.
4. Direct specular matches `UNITY_PI` in `UnityStandardBRDF.cginc:285`.
5. Normal strength scales the slope.
6. The rim direction is `N - V` with a safe normalize, and the rim band has a one-pixel soft edge.
7. Reflections use box projection and probe blending, and the probe mip uses Unity's roughness mapping.
8. Every pass has the stereo and instancing macros, and a VR variant compiles.
9. A world shader has a Meta pass and the lightmap variants (`../vrchat/world-sdk-checks-and-optimization.md`).
10. Keywords are local, uniquely prefixed and few; mutually exclusive ones form one set; every `multi_compile` is read.
11. Cost comes from `Stats` lines and `Editor.log` blocks, with temp registers read.
12. Any look change ships behind a switch, off by default. Any defect is fixed outright.

## Sources

| Source | Link or path | What we check with it |
|---|---|---|
| One Light, Every Route (Vixens Toolbox lighting research) | https://vixencreations.github.io/VixenToolBox/research.html | Every measured error, formula and table in Part 2 |
| Its research kit | https://github.com/VixenCreations/VixenToolBox/tree/main/Website/research-kit | The 27 scripts and their logs; `python run_all.py` repeats all of them |
| Unity 2022.3.22f1 built-in shader includes | `Editor/Data/CGIncludes` in the editor install | Every macro, function and line number in Part 1 |
| Unity Graphics repository | https://github.com/Unity-Technologies/Graphics | The SH packing (`SphericalHarmonics.cs`); the open-source lightmapper (`Runtime/PathTracing`) |
| Unity 2022.3 manual | https://docs.unity3d.com/2022.3/Documentation/Manual/shader-keywords.html, `shader-branching.html`, `SL-MultipleProgramVariants-declare.html` | Keyword limits, branch costs, keyword types |
| The 19 references | The table in "The research behind this file" | The maths each formula comes from |
