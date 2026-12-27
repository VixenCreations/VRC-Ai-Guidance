"""Compile each stage of one Unity shader pass with fxc and Unity's real CGIncludes: split an fxc error from a platform translation crash, summarise the bytecode, and prove two versions compile to identical bytecode."""

import argparse
import collections
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

EMPTY_MACRO = re.compile(rb"(#[ \t]*define[ \t]+\w+)\(\)")

STAGES = [("vertex", "vs", "SHADER_STAGE_VERTEX"), ("hull", "hs", "SHADER_STAGE_HULL"),
          ("domain", "ds", "SHADER_STAGE_DOMAIN"), ("geometry", "gs", "SHADER_STAGE_GEOMETRY"),
          ("fragment", "ps", "SHADER_STAGE_FRAGMENT")]
LIGHTMODE = {"forwardbase": ("UNITY_PASS_FORWARDBASE", ["DIRECTIONAL"]),
             "forwardadd": ("UNITY_PASS_FORWARDADD", ["POINT"]),
             "shadowcaster": ("UNITY_PASS_SHADOWCASTER", ["SHADOWS_DEPTH"]),
             "meta": ("UNITY_PASS_META", []),
             "motionvectors": ("UNITY_PASS_MOTIONVECTORS", [])}
PLATFORM = ["SHADER_API_DESKTOP", "UNITY_ENABLE_REFLECTION_BUFFERS", "UNITY_PBS_USE_BRDF1",
            "UNITY_SPECCUBE_BOX_PROJECTION", "UNITY_SPECCUBE_BLENDING", "UNITY_LIGHT_PROBE_PROXY_VOLUME=1",
            "UNITY_LIGHTMAP_FULL_HDR", "UNITY_USE_DITHER_MASK_FOR_ALPHABLENDED_SHADOWS", "UNITY_ENABLE_DETAIL_NORMALMAP"]
API = {"d3d11": "SHADER_API_D3D11", "glcore": "SHADER_API_GLCORE", "vulkan": "SHADER_API_VULKAN"}
PASS_RE = re.compile(r"^\s*Pass\s*(\{.*)?$")
FLAGS = [("gsinstances", r"dcl_gsinstances"), ("outputtopology", r"dcl_outputtopology"),
         ("oMask", r"dcl_output oMask"), ("coverage_in", r"vCoverage"), ("sampleinfo", r"\bsampleinfo\b"),
         ("icb", r"dcl_immediateConstantBuffer")]


def find_fxc(given):
    if given:
        return given
    hits = sorted(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\fxc.exe"))
    return hits[-1] if hits else None


def find_cgincludes(given, version):
    if given:
        return given
    exact = rf"C:\Program Files\Unity\Hub\Editor\{version}\Editor\Data\CGIncludes"
    if os.path.isdir(exact):
        return exact
    hits = sorted(glob.glob(r"C:\Program Files\Unity\Hub\Editor\2022.3.*\Editor\Data\CGIncludes"))
    return hits[-1] if hits else None


def unity_version_number(version):
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
    if not m:
        return "202232"
    return f"{m.group(1)}{m.group(2)}{int(m.group(3)):d}"


def read_passes(lines):
    starts = [i for i, l in enumerate(lines) if PASS_RE.match(l)]
    out = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(lines)
        prog = next((i for i in range(s, e) if lines[i].strip() in ("CGPROGRAM", "HLSLPROGRAM")), None)
        if prog is None:
            continue
        end = next(i for i in range(prog, e) if lines[i].strip() in ("ENDCG", "ENDHLSL"))
        head = lines[s:prog]
        name = next((m.group(1) for l in head for m in [re.search(r'Name\s+"([^"]+)"', l)] if m), "")
        mode = next((m.group(1) for l in head for m in [re.search(r'"LightMode"\s*=\s*"([^"]+)"', l)] if m), "ForwardBase")
        out.append({"start": s, "prog": prog, "end": end, "name": name, "mode": mode,
                    "kind": lines[prog].strip()})
    return out


def select_pass(passes, spec, lightmode):
    if spec.startswith("@"):
        line = int(spec[1:]) - 1
        hits = [p for p in passes if p["start"] <= line <= p["end"]]
    else:
        hits = [p for p in passes if p["name"] == spec and (not lightmode or p["mode"].lower() == lightmode.lower())]
    return hits[0] if hits else None


def build_source(lines, p):
    include_kind = "CGINCLUDE" if p["kind"] == "CGPROGRAM" else "HLSLINCLUDE"
    inc, i = [], 0
    while i < p["start"]:
        if lines[i].strip() == include_kind:
            j = i + 1
            while lines[j].strip() not in ("ENDCG", "ENDHLSL"):
                inc.append(lines[j])
                j += 1
            i = j
        i += 1
    prog = lines[p["prog"] + 1:p["end"]]
    entries, target = {}, "5.0"
    dyn = []
    for l in inc + prog:
        m = re.match(r"^\s*#pragma\s+(vertex|hull|domain|geometry|fragment)\s+(\w+)", l)
        if m:
            entries[m.group(1)] = m.group(2)
        m = re.match(r"^\s*#pragma\s+target\s+([\d.]+)", l)
        if m:
            target = m.group(1)
        m = re.match(r"^\s*#pragma\s+dynamic_branch\w*\s+(.*)$", l)
        if m:
            dyn += [k for k in m.group(1).split("//")[0].split() if k != "_" and k not in dyn]
    pre = ['#include "HLSLSupport.cginc"', '#include "UnityShaderVariables.cginc"'] if p["kind"] == "CGPROGRAM" else []
    text = "\n".join(pre + [f"uniform bool {k};" for k in dyn] + inc + prog) + "\n"
    return text, entries, target, dyn


def stage_root(root, maps):
    if os.path.exists(root):
        shutil.rmtree(root)
    os.makedirs(root)
    for prefix, src in maps:
        dst = os.path.join(root, *prefix.replace("\\", "/").strip("/").split("/"))
        shutil.copytree(src, dst)
        for dp, _, fns in os.walk(dst):
            for fn in fns:
                path = os.path.join(dp, fn)
                raw = open(path, "rb").read()
                fixed = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
                fixed = EMPTY_MACRO.sub(rb"\1(vfx_empty_)", fixed)
                if fixed != raw:
                    open(path, "wb").write(fixed)


def summarise(asm_text):
    info = {}
    m = re.search(r"Approximately (\d+) instruction slots", asm_text)
    info["slots"] = int(m.group(1)) if m else None
    info["textures"] = len(re.findall(r"^\s*dcl_resource_texture\w*", asm_text, re.M))
    info["samplers"] = len(re.findall(r"^\s*dcl_sampler\b", asm_text, re.M))
    for key, rx in FLAGS:
        info[key] = len(re.findall(rx, asm_text))
    return info


def compile_pass(a, shader, maps, tag, fxc, cgi):
    lines = open(shader, encoding="utf-8-sig", errors="replace").read().split("\n")
    passes = read_passes(lines)
    p = select_pass(passes, a.pass_spec, a.lightmode)
    if p is None:
        names = ", ".join(f'{x["name"] or "-"}/{x["mode"]}@{x["start"] + 1}' for x in passes)
        print(f"{tag}: no pass matches {a.pass_spec}. Passes: {names}")
        return None
    text, entries, target, dyn = build_source(lines, p)
    root = os.path.join(a.out, tag + "_root")
    stage_root(root, maps)
    src = os.path.join(a.out, f"{tag}.hlsl")
    open(src, "w", encoding="utf-8").write(text)
    major, minor = (target.split(".") + ["0"])[:2]
    model = "5_0" if float(target) >= 4.5 else "4_0"
    pdef, pkw = LIGHTMODE.get(p["mode"].lower(), ("UNITY_PASS_FORWARDBASE", []))
    if a.no_default_kw:
        pkw = []
    defs = [API[a.api], f"SHADER_TARGET={int(major) * 10 + int(minor[:1] or 0)}",
            f"UNITY_VERSION={unity_version_number(a.unity_version)}", pdef] + PLATFORM + pkw
    defs += [k for k in (a.kw or "").split(",") if k]
    want = set(a.stages.split(",")) if a.stages else None
    print(f"{tag}: pass {p['name'] or '-'}/{p['mode']} at line {p['start'] + 1}, api {a.api}, target {target}, "
          f"stages {', '.join(entries)}{', dynamic_branch ' + ' '.join(dyn) if dyn else ''}")
    results = {}
    for stage, prefix, sdef in STAGES:
        if stage not in entries or (want and stage not in want):
            continue
        asm = os.path.join(a.out, f"{tag}_{stage}.asm")
        if os.path.exists(asm):
            os.remove(asm)
        cmd = [fxc, "/nologo", "/" + a.opt, "/Gec", "/T", f"{prefix}_{model}", "/E", entries[stage],
               "/I", root, "/I", cgi, "/Fc", asm]
        for d in defs + [sdef]:
            cmd += ["/D", d if "=" in d else d + "=1"]
        cmd.append(src)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
            rc = r.returncode & 0xFFFFFFFF
            out = (r.stdout + r.stderr).split("\n")
        except subprocess.TimeoutExpired:
            rc, out = None, ["timeout"]
        errors = [l.strip() for l in out if re.search(r"error X\d+|timeout", l)]
        warnings = [l.strip() for l in out if re.search(r"warning X\d+", l) and "X3568" not in l]
        asm_text = open(asm, encoding="utf-8", errors="replace").read() if rc == 0 and os.path.exists(asm) else ""
        info = summarise(asm_text) if asm_text else {}
        results[stage] = {"rc": rc, "errors": errors, "warnings": warnings, "asm": asm_text, "info": info}
        status = "ok" if rc == 0 else ("TIMEOUT" if rc is None else f"FAIL rc={hex(rc)}")
        detail = ""
        if info:
            flags = " ".join(f"{k}={info[k]}" for k, _ in FLAGS if info[k])
            detail = f"slots={info['slots']} textures={info['textures']} samplers={info['samplers']} {flags}".rstrip()
        print(f"  {stage:9} {status:10} {detail}")
        for l in errors[:a.max_lines]:
            print(f"      E {l[-240:]}")
        for l in warnings[:a.max_lines]:
            print(f"      W {l[-240:]}")
    return results


def parse_maps(items):
    maps = []
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"--map needs PREFIX=DIR, got {item}")
        prefix, path = item.split("=", 1)
        if not os.path.isdir(path):
            raise SystemExit(f"--map directory not found: {path}")
        maps.append((prefix, path))
    return maps


def selftest(fxc, cgi, out):
    good = os.path.join(out, "selftest_good.hlsl")
    bad = os.path.join(out, "selftest_bad.hlsl")
    head = '#include "HLSLSupport.cginc"\n#include "UnityShaderVariables.cginc"\n#include "UnityCG.cginc"\n'
    open(good, "w").write(head + "float4 vert(float4 v : POSITION) : SV_POSITION { return UnityObjectToClipPos(v); }\n")
    open(bad, "w").write(head + "float4 vert(float4 v : POSITION) : SV_POSITION { return undeclaredSymbol; }\n")
    base = [fxc, "/nologo", "/O3", "/Gec", "/T", "vs_5_0", "/E", "vert", "/I", cgi,
            "/D", "SHADER_API_D3D11=1", "/D", "SHADER_TARGET=50", "/D", "SHADER_STAGE_VERTEX=1"]
    g = subprocess.run(base + [good], capture_output=True, text=True)
    b = subprocess.run(base + [bad], capture_output=True, text=True)
    ok = g.returncode == 0 and b.returncode != 0
    print(f"selftest: valid shader rc={g.returncode}, broken shader rc={b.returncode}: {'PASS' if ok else 'FAIL'}")
    if not ok:
        for l in (g.stdout + g.stderr).split("\n")[:a_lines()]:
            print("  valid: " + l.strip()[-200:])
    return 0 if ok else 1


def a_lines():
    return 6


VERDICT = re.compile(r"^\s+(vertex|hull|domain|geometry|fragment)\s+(identical|DIFFERENT.*|only in \w|not compared.*)$", re.M)


def sweep(a):
    from concurrent.futures import ThreadPoolExecutor
    if not a.compare_dir and not a.compare_map:
        print("--sweep needs --compare-dir (old copies of the shaders) or --compare-map (old includes)")
        return 2
    jobs, fail = [], 0
    for sh in vixio.expand(a.sweep, [".shader"]):
        other = os.path.join(a.compare_dir, os.path.basename(sh)) if a.compare_dir else sh
        if not os.path.isfile(other):
            print("MISSING  %s has no copy in %s" % (os.path.basename(sh), a.compare_dir))
            fail += 1
            continue
        for spec in [s.strip() for s in a.passes.split(",") if s.strip()]:
            jobs.append((sh, other, spec))
    base = [sys.executable, os.path.abspath(__file__), "--api", a.api, "--opt", a.opt, "--unity-version", a.unity_version,
            "--timeout", str(a.timeout), "--max-lines", "2"]
    for flag, val in (("--kw", a.kw), ("--stages", a.stages), ("--fxc", a.fxc), ("--cgincludes", a.cgincludes)):
        if val:
            base += [flag, val]
    if a.no_default_kw:
        base.append("--no-default-kw")
    for m in a.map or []:
        base += ["--map", m]
    for m in a.compare_map or []:
        base += ["--compare-map", m]

    def run(job):
        i, (sh, other, spec) = job
        name, _, mode = spec.partition(":")
        cmd = base + [sh, "--pass", name, "--compare", other, "--out", os.path.join(a.out, "sweep_%03d" % i)]
        if mode:
            cmd += ["--lightmode", mode]
        r = subprocess.run(cmd, capture_output=True, text=True)
        out = r.stdout + r.stderr
        label = "%-30s %-24s" % (os.path.basename(sh)[:30], spec)
        if "no pass matches" in out:
            return "skip", "%s no such pass" % label
        stages = VERDICT.findall(out)
        errs = [ln.strip()[2:] for ln in out.splitlines() if ln.strip().startswith("E ")]
        if errs or any(v.startswith("not compared") for _, v in stages) or not stages:
            return "fail", "%s FAIL %s" % (label, (errs or [out.strip().splitlines()[-1] if out.strip() else "no output"])[0][-160:])
        diff = [s for s, v in stages if v != "identical"]
        if diff:
            return "diff", "%s DIFFERENT in %s; identical %s" % (label, ", ".join(diff), ", ".join(s for s, v in stages if v == "identical") or "none")
        return "same", "%s identical (%s)" % (label, ", ".join(s for s, _ in stages))

    count = collections.Counter()
    with ThreadPoolExecutor(max(1, a.parallel)) as ex:
        for kind, line in ex.map(run, enumerate(jobs)):
            count[kind] += 1
            print(line, flush=True)
    print("%d job(s): %d identical, %d different, %d failed, %d without the pass%s" % (
        len(jobs), count["same"], count["diff"], count["fail"], count["skip"], ", %d shader(s) missing" % fail if fail else ""))
    print("files: %s" % a.out)
    return 1 if count["diff"] or count["fail"] or fail else 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("shader", nargs="?", help="the .shader file")
    ap.add_argument("--sweep", nargs="+", metavar="SHADER", help="compare many shaders in one run, one verdict line per shader and pass: each against --compare-dir/<same file name>, or against itself with --compare-map")
    ap.add_argument("--passes", default="FORWARD:ForwardBase,FORWARD:ForwardAdd,ShadowCaster", help="with --sweep, comma separated NAME or NAME:LIGHTMODE (default %(default)s)")
    ap.add_argument("--compare-dir", help="with --sweep, the folder holding the old copy of each shader, e.g. a snapshot's Shaders folder")
    ap.add_argument("--parallel", type=int, default=4, help="with --sweep, jobs at once")
    ap.add_argument("--pass", dest="pass_spec", help='pass Name, or @LINE for the pass that contains that line')
    ap.add_argument("--lightmode", help="with a Name, pick the pass with this LightMode (FORWARD is used twice)")
    ap.add_argument("--map", action="append", help="PREFIX=DIR: serve includes under PREFIX from DIR, e.g. Assets/MyShader/Editor/cginc=path/to/MyShader/Editor/cginc (repeatable)")
    ap.add_argument("--api", choices=sorted(API), default="d3d11")
    ap.add_argument("--kw", help="comma separated keywords to define (the variant)")
    ap.add_argument("--no-default-kw", action="store_true", help="do not add the light mode's own light keyword (POINT for ForwardAdd, DIRECTIONAL for ForwardBase), so --kw can name SPOT or a cookie variant")
    ap.add_argument("--stages", help="comma separated subset: vertex,hull,domain,geometry,fragment")
    ap.add_argument("--compare", help="a second .shader; compile the same pass and variant and compare the bytecode per stage")
    ap.add_argument("--compare-map", action="append", help="PREFIX=DIR for the --compare shader (default: the same --map)")
    ap.add_argument("--out", help="working folder (default: a temp folder)")
    ap.add_argument("--fxc", help="path to fxc.exe (default: newest Windows Kits 10)")
    ap.add_argument("--cgincludes", help="Unity CGIncludes folder (default: the --unity-version install)")
    ap.add_argument("--unity-version", default="2022.3.22f1")
    ap.add_argument("--opt", choices=["Od", "O0", "O1", "O2", "O3"], default="O3", help="fxc optimisation level (default O3, the level Unity uses)")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--max-lines", type=int, default=6)
    ap.add_argument("--selftest", action="store_true", help="check that fxc passes a valid shader and fails a broken one")
    a = ap.parse_args()

    fxc = find_fxc(a.fxc)
    cgi = find_cgincludes(a.cgincludes, a.unity_version)
    if not fxc or not os.path.exists(fxc):
        print("fxc.exe not found; pass --fxc")
        return 2
    if not cgi or not os.path.isdir(cgi):
        print("Unity CGIncludes not found; pass --cgincludes")
        return 2
    a.out = a.out or os.path.join(tempfile.gettempdir(), "fxc_harness")
    os.makedirs(a.out, exist_ok=True)
    if a.selftest:
        return selftest(fxc, cgi, a.out)
    if a.sweep:
        return sweep(a)
    if not a.shader or not a.pass_spec:
        print("give a shader and --pass")
        return 2

    maps = parse_maps(a.map)
    first = compile_pass(a, a.shader, maps, "a", fxc, cgi)
    if first is None:
        return 1
    failed = any(r["rc"] != 0 for r in first.values())
    if a.compare:
        second = compile_pass(a, a.compare, parse_maps(a.compare_map) if a.compare_map else maps, "b", fxc, cgi)
        if second is None:
            return 1
        failed = failed or any(r["rc"] != 0 for r in second.values())
        print("compare:")
        for stage in sorted(set(first) | set(second), key=[s[0] for s in STAGES].index):
            x, y = first.get(stage), second.get(stage)
            if not x or not y:
                print(f"  {stage:9} only in {'a' if x else 'b'}")
                failed = True
            elif x["rc"] or y["rc"]:
                print(f"  {stage:9} not compared (compile failed)")
            elif x["asm"] == y["asm"]:
                print(f"  {stage:9} identical")
            else:
                ax = set(l.strip() for l in x["asm"].split("\n") if l.strip().startswith("dcl_"))
                bx = set(l.strip() for l in y["asm"].split("\n") if l.strip().startswith("dcl_"))
                print(f"  {stage:9} DIFFERENT (slots {x['info']['slots']} -> {y['info']['slots']})")
                for l in sorted(ax - bx)[:a.max_lines]:
                    print(f"      only a: {l}")
                for l in sorted(bx - ax)[:a.max_lines]:
                    print(f"      only b: {l}")
                failed = True
    print(f"files: {a.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
