"""Read a Unity shader's Properties block and passes: list controls by inspector section, find missing tooltips and dead properties, check speed phase partners, collect display labels, resolve bolded names in docs, audit keyword pragmas, and list what a material lock can never bake."""

import argparse
import collections
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

DECL = re.compile(r'^\s*((?:\[[^\]]*\]\s*)*)([A-Za-z_]\w*)\s*\(\s*"([^"]*)"\s*,\s*([A-Za-z0-9]+)\s*(\([^)]*\))?\s*\)\s*=\s*(.*?)\s*$')
ATTR = re.compile(r"\[([A-Za-z_]\w*)\s*(?:\(([^\]]*)\))?\]")
PSEUDO_PREFIX = ("footer_", "shader_")
EDITOR_NAMES = {"Instancing", "DSGI", "LightmapFlags", "GeometryShader_Enabled", "Tessellation_Enabled", "_ShaderOptimizerEnabled"}
WIDGET_ATTR = re.compile(r"(Helpbox|Button$|LayerCopy$)", re.I)
ENUM_ATTR = re.compile(r"(Enum)$")
PRAGMA = re.compile(r"(?m)^[ \t]*#pragma[ \t]+(multi_compile|shader_feature|dynamic_branch)(_local)?(_vertex|_fragment|_hull|_domain|_geometry|_raytracing)?[ \t]+(.+?)\s*$")
PROGRAM = re.compile(r"\b(CGPROGRAM|HLSLPROGRAM)\b")
PROGRAM_END = {"CGPROGRAM": "ENDCG", "HLSLPROGRAM": "ENDHLSL"}


def label_of(display):
    cut = display.find("--{")
    return (display[:cut] if cut >= 0 else display).strip()


def parse(path):
    doc = vixio.Doc(path)
    text = doc.text
    stripped = vixio.strip_code(text, "hlsl")
    pm = re.search(r"\bProperties\s*\{", stripped)
    doc.props_span = (0, 0)
    if not pm:
        return doc, []
    a, b = vixio.find_block(text, stripped, pm.end() - 1)
    doc.props_span = (a, b)
    first_line = text.count("\n", 0, a) + 1
    stack = []
    rows = []
    for off, line in enumerate(text[a:b].split("\n")):
        m = DECL.match(line)
        if not m:
            continue
        attrs_raw, name, display, ptype, prange, default = m.groups()
        attrs = [(x.group(1), (x.group(2) or "").strip()) for x in ATTR.finditer(attrs_raw)]
        label = label_of(display)
        row = {"line": first_line + off, "name": name, "label": label, "type": ptype + (prange or ""),
               "default": default, "attrs": [x[0] for x in attrs], "attr_args": attrs,
               "tooltip": "tooltip:" in display, "section": [s[2] for s in stack if s[0] != "t"],
               "top": next((s[2] for s in stack if s[0] == "t"), None)}
        if name.startswith("m_start_") or name.startswith("s_start_"):
            row["kind"] = "group"
            rows.append(row)
            stack.append((name[0], name[8:], label))
            continue
        if name.startswith("m_end_") or name.startswith("s_end_"):
            kind, key = name[0], name[6:]
            for d in range(len(stack) - 1, -1, -1):
                if stack[d][0] == "t":
                    break
                if stack[d][0] == kind and stack[d][1] == key:
                    del stack[d:]
                    break
            continue
        if name.startswith("m_"):
            row["kind"] = "header"
            rows.append(row)
            stack = [("t", name[2:], label)]
            continue
        if name in EDITOR_NAMES:
            row["kind"] = "editor"
        elif "HideInInspector" in row["attrs"]:
            row["kind"] = "hidden"
        elif name.startswith(PSEUDO_PREFIX) or any(WIDGET_ATTR.search(x) for x in row["attrs"]):
            row["kind"] = "widget"
        else:
            row["kind"] = "control"
        rows.append(row)
    return doc, rows


def enum_labels(row):
    out = []
    for name, args in row["attr_args"]:
        if not ENUM_ATTR.search(name) or not args:
            continue
        vals = [v.strip() for v in args.split(",")]
        if name == "KeywordEnum":
            out.extend(vals)
        elif len(vals) % 2 == 0 and all(re.match(r"^-?\d+(\.\d+)?$", vals[i]) for i in range(1, len(vals), 2)):
            out.extend(vals[i] for i in range(0, len(vals), 2))
        elif len(vals) > 1:
            out.extend(v for v in vals if not re.match(r"^-?\d+(\.\d+)?$", v) and "." not in v)
    return out


def known_labels(paths):
    known = set()
    for p in paths:
        _, rows = parse(p)
        for r in rows:
            if r["label"]:
                known.add(r["label"])
            known.update(enum_labels(r))
    return known


def cmd_list(a):
    for path in a.shaders:
        _, rows = parse(path)
        if a.json:
            print(json.dumps(rows, indent=1))
            continue
        print("== %s (%d properties)" % (os.path.basename(path), len(rows)))
        for r in rows:
            if r["kind"] in ("hidden", "widget") and not a.all:
                continue
            if a.filter and not re.search(a.filter, r["name"] + " " + r["label"] + " " + " > ".join(r["section"]), re.I):
                continue
            trail = " > ".join(([r["top"]] if r["top"] else []) + r["section"])
            if r["kind"] == "header":
                print("\n%5d # %s" % (r["line"], r["label"]))
            elif r["kind"] == "group":
                print("%5d   [%s]" % (r["line"], trail + (" > " if trail else "") + r["label"]))
            else:
                print("%5d     %-28s %-30s %-16s = %-12s %s%s" % (
                    r["line"], r["name"], r["label"][:30], r["type"][:16], r["default"][:12],
                    "" if r["tooltip"] else "(no tooltip) ", r["kind"] if r["kind"] != "control" else ""))
    return 0


def cmd_tooltips(a):
    merged = collections.OrderedDict()
    for path in a.shaders:
        _, rows = parse(path)
        ctl = [r for r in rows if r["kind"] == "control"]
        miss = [r for r in ctl if not r["tooltip"]]
        print("%-34s controls=%-4d tooltipped=%-4d missing=%d" % (os.path.basename(path)[:34], len(ctl), len(ctl) - len(miss), len(miss)))
        for r in ctl:
            if r["name"] not in merged or (not merged[r["name"]]["tooltip"] and r["tooltip"]):
                merged[r["name"]] = r
    miss = [r for r in merged.values() if not r["tooltip"]]
    print("\ndistinct controls %d, without a tooltip %d" % (len(merged), len(miss)))
    bysec = collections.OrderedDict()
    for r in miss:
        bysec.setdefault(r["top"] or "(none)", []).append(r)
    for sec, items in bysec.items():
        print("  %-30s %d" % (sec, len(items)))
        if a.list:
            for r in items:
                print("      %-28s %-30s %s" % (r["name"], r["label"], " > ".join(r["section"])))
    return 0


def cmd_labels(a):
    for lab in sorted(known_labels(a.shaders)):
        print(lab)
    return 0


def bold_names(text, is_html):
    if is_html:
        found = re.findall(r"<strong>(.*?)</strong>", re.sub(r"<h\d[^>]*>.*?</h\d>", "", text, flags=re.S), re.S)
        return [html.unescape(re.sub(r"\s+", " ", f)) for f in found]
    body = "\n".join(l for l in text.split("\n") if not l.startswith("#"))
    return re.findall(r"\*\*([^*\n]+)\*\*", body)


def cmd_names(a):
    known = known_labels(a.shaders)
    hay = ""
    for s in a.source or []:
        hay += vixio.collapse(open(s, "rb").read()).decode("utf-8", "replace")
    ignore = {x.strip() for x in (a.ignore or "").split(",") if x.strip()} | {"Status"}
    doc = vixio.Doc(a.doc)
    names = sorted(set(re.sub(r"<[^>]+>", "", n).strip().rstrip(".:,") for n in bold_names(doc.text, a.doc.lower().endswith((".html", ".htm")))))
    unresolved = []
    for n in names:
        if not n or n in ignore:
            continue
        parts = [p.strip() for p in re.split(r"\s*>\s*", n)]
        if all(p in known or p.upper() in {k.upper() for k in known} or (hay and p in hay) for p in parts):
            continue
        unresolved.append(n)
    print("%d bolded names, %d resolve against %d labels%s" % (len(names), len(names) - len(unresolved), len(known), " and %d source file(s)" % len(a.source) if a.source else ""))
    for n in unresolved:
        print("  NOT FOUND: " + n)
    return 1 if unresolved else 0


def program_blocks(text, stripped):
    for m in PROGRAM.finditer(stripped):
        end = stripped.find(PROGRAM_END[m.group(1)], m.end())
        if end > 0:
            yield text.count("\n", 0, m.start()) + 1, text[m.end():end]


def pass_name(text, stripped, line):
    pos = len("\n".join(text.split("\n")[:line - 1]))
    starts = [m.end() for m in re.finditer(r"\bPass\s*\{", stripped[:pos])]
    if not starts:
        return "(no pass)"
    head = text[starts[-1]:pos]
    name = re.search(r'\bName\s+"([^"]+)"', head)
    mode = re.search(r'"LightMode"\s*=\s*"([^"]+)"', head)
    return "%s/%s" % (name.group(1) if name else "-", mode.group(1) if mode else "-")


def cmd_keywords(a):
    bad = 0
    for path in a.shaders:
        doc = vixio.Doc(path)
        text = doc.text
        stripped = vixio.strip_code(text, "hlsl")
        print("== %s" % os.path.basename(path))
        for line, seg in program_blocks(text, stripped):
            decl = collections.defaultdict(set)
            sets = []
            for fam, local, stage, args in PRAGMA.findall(seg):
                kws = [k for k in args.split() if k != "_"]
                sets.append((fam, local, stage, args.split()))
                for k in kws:
                    decl[k].add(fam + (stage or ""))
            problems = []
            for k, fams in decl.items():
                families = {"dynamic_branch" if f.startswith("dynamic") else ("multi_compile" if f.startswith("multi") else "shader_feature") for f in fams}
                if "dynamic_branch" in families and len(families) > 1:
                    problems.append("%s declared both dynamic_branch and %s; Unity silently makes it dynamic_branch" % (k, "/".join(sorted(families - {"dynamic_branch"}))))
            dyn = {k for k, fams in decl.items() if any(f.startswith("dynamic_branch") for f in fams)}
            for k in sorted(dyn):
                rx = re.compile(r"(?m)^[ \t]*#\s*(?:if|elif)\b[^\n]*\bdefined\s*\(\s*%s\s*\)|^[ \t]*#\s*ifn?def\s+%s\b" % (re.escape(k), re.escape(k)))
                hit = rx.search(seg)
                if hit:
                    problems.append("%s is dynamic_branch but tested with #if defined/#ifdef (always false); use if (%s)" % (k, k))
            space = 1
            for fam, local, stage, toks in sets:
                if fam != "dynamic_branch":
                    space *= max(1, len(toks))
            staged = sorted({k for k, fams in decl.items() for f in fams if re.search(r"_(vertex|fragment|hull|domain|geometry)$", f)})
            print("  %-30s line %-6d pragmas=%-3d dynamic=%-3d declared space x%d%s" % (
                pass_name(text, stripped, line)[:30], line, len(sets), len(dyn), space, " (stage-scoped: %s)" % ", ".join(staged[:6]) if staged else ""))
            for p in problems:
                print("    - " + p)
            bad += len(problems)
    return 1 if bad else 0


def cmd_dead(a):
    code = ""
    for d in a.include_dir or []:
        for f in vixio.expand([d], [".cginc", ".hlsl", ".compute"]):
            code += vixio.collapse(open(f, "rb").read()).decode("utf-8", "replace")
    for s in a.source or []:
        code += vixio.collapse(open(s, "rb").read()).decode("utf-8", "replace")
    total = 0
    for path in a.shaders:
        doc, rows = parse(path)
        pa, pb = doc.props_span
        body = code + doc.text[:pa] + doc.text[pb:]
        words = set(re.findall(r"[A-Za-z_]\w*", vixio.strip_code(body, "hlsl")))
        if a.source:
            words |= set(re.findall(r'"([A-Za-z_]\w*)"', code))
        dead = [r for r in rows if r["kind"] in ("control", "hidden") and r["name"] not in words and not r["name"].startswith(PSEUDO_PREFIX)]
        total += len(dead)
        print("== %s: %d properties never read by the shader outside Properties, its includes%s" % (os.path.basename(path), len(dead), " or the given sources" if a.source else ""))
        for r in dead[:a.max]:
            print("  %5d %-30s %-28s %s" % (r["line"], r["name"], r["label"][:28], r["kind"]))
    return 1 if total else 0


LOCK_SPLIT = re.compile(r"[ \t()\[\]+\-*/.,;=!]+")
LOCK_SPLIT_MACRO = re.compile(r"[ \t\r\n()\[\]+\-*/.,;=!]+")
LOCK_SEP = set(" \t\r\n;,.()[]{}><=!&|^+-*/#")
BAKED_TYPES = re.compile(r"^(Float|Int|Integer|Range|Vector|Color)\b")
LOCK_DECL = re.compile(r"(?:^|[\s;{(])(?:uniform\s+)?(?:float|half|int|uint|fixed|bool|min16float)[234]?(?:x[234])?\s+$")
INCLUDE_LINE = re.compile(r'^[ \t]*#[ \t]*include[ \t]+"([^"]+)"', re.M)
DEFINE_LINE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)\(([^)]*)\)[ \t]*(.*)$")
IDENT = re.compile(r"[A-Za-z_]\w*")
UNIFORM_DECL = re.compile(r"^\s*(?:uniform\s+)?(?:float|half|int|uint|fixed|bool|min16float)[234]?(?:x[234])?\s+(_[A-Za-z]\w*)\s*;")
GLOBAL_PREFIX = ("_Udon", "_VRChat", "_AudioTexture", "_LightColor", "_LightTexture", "_LightShadowData", "_ShadowMap",
                 "_WorldSpace", "_Time", "_SinTime", "_CosTime", "_ScreenParams", "_ProjectionParams", "_ZBufferParams",
                 "_LTCGI", "_CameraDepth", "_GrabTexture", "_LightPositionRange", "_LightProjectionParams")


def lock_macros(lines):
    out = []
    for i, line in enumerate(lines):
        if re.sub(r"[ \t]", "", line).strip() != "//KSOEvaluateMacro":
            continue
        body, j = "", i + 1
        while j < len(lines):
            t = lines[j].rstrip()
            if t.endswith("\\"):
                body += t[:-1] + "\n"
                j += 1
                continue
            body += t
            break
        m = DEFINE_LINE.match(body.split("\n")[0])
        if m:
            rest = body[body.index(")") + 1:].strip() if ")" in body else ""
            out.append((m.group(1), [x.strip() for x in m.group(2).split(",")], rest))
    return out


def lock_sub(s, old, new):
    i = 0
    while True:
        k = s.find(old, i)
        if k < 0:
            return s
        i = k + 1
        left = s[k - 1] if k > 0 else " "
        right = s[k + len(old)] if k + len(old) < len(s) else " "
        if left in LOCK_SEP and right in LOCK_SEP:
            s = s[:k] + new + s[k + len(old):]


def lock_expand(line, macros, cut):
    hit = False
    if re.sub(r"[ \t]", "", line).startswith("#define"):
        return line, hit
    for name, args, body in macros:
        k = line.find(name + "(")
        if k < 0:
            continue
        close = line.find(")", k + len(name) + 1)
        if close < 0:
            continue
        given = [x.strip() for x in line[k + len(name) + 1:close].split(",")]
        if "(" in line[k + len(name) + 1:close]:
            cut.append(name)
        for j, arg in enumerate(args):
            if j < len(given) and arg:
                body = lock_sub(body, arg, given[j])
        line = line[:k] + body.replace("##", "") + line[close + 1:]
        hit = True
    return line, hit


def cpp_expand(text, defs, depth=0):
    if depth > 24:
        return text
    out, i, changed = [], 0, False
    while i < len(text):
        m = IDENT.match(text, i) if (text[i].isalpha() or text[i] == "_") and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")) else None
        if not m:
            out.append(text[i])
            i += 1
            continue
        name, j = m.group(0), m.end()
        if name in defs and j < len(text) and text[j] == "(":
            k, level, args, cur = j + 1, 1, [], ""
            while k < len(text) and level:
                ch = text[k]
                if ch == "(":
                    level += 1
                elif ch == ")":
                    level -= 1
                    if not level:
                        break
                if ch == "," and level == 1:
                    args.append(cur)
                    cur = ""
                else:
                    cur += ch
                k += 1
            args.append(cur)
            params, body = defs[name]
            for p, v in zip(params, args):
                body = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(p) + r"(?![A-Za-z0-9_])", lambda _m, v=v.strip(): v, body)
            out.append(re.sub(r"\s*##\s*", "", body))
            i = k + 1
            changed = True
            continue
        out.append(name)
        i = j
    text = "".join(out)
    return cpp_expand(text, defs, depth + 1) if changed else text


def cmd_blind(a):
    index = {}
    for d in a.include_dir or []:
        for f in vixio.expand([d], [".cginc", ".hlsl"]):
            index.setdefault(os.path.basename(f).lower(), f)
    total = 0
    for path in a.shaders:
        doc, rows = parse(path)
        names = {}
        for r in rows:
            if r["kind"] not in ("control", "hidden") or r["name"].startswith(PSEUDO_PREFIX):
                continue
            if BAKED_TYPES.match(r["type"]):
                names[r["name"]] = r
            elif r["type"].startswith("2D"):
                names[r["name"] + "_ST"] = r
                names[r["name"] + "_TexelSize"] = r
        pa, pb = doc.props_span
        files = [(os.path.basename(path), doc.text[:pa] + "\n" * doc.text.count("\n", pa, pb) + doc.text[pb:])]
        seen = {os.path.basename(path).lower()}
        k = 0
        while k < len(files):
            for inc in INCLUDE_LINE.findall(files[k][1]):
                base = os.path.basename(inc).lower()
                if base in index and base not in seen:
                    seen.add(base)
                    files.append((os.path.basename(index[base]), vixio.Doc(index[base]).text))
            k += 1
        macros = []
        pasting = []
        defs = {}
        for fname, text in files:
            joined = re.sub(r"\\[ \t]*\n", " ", text)
            for dm in re.finditer(r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)\(([^)]*)\)[ \t]*(.*)$", joined):
                defs.setdefault(dm.group(1), ([x.strip() for x in dm.group(2).split(",")], dm.group(3)))
        for fname, text in files:
            lines = text.split("\n")
            macros += lock_macros(lines)
            for i, line in enumerate(lines):
                m = DEFINE_LINE.match(line)
                if m and m.group(1) in defs and "##" in defs[m.group(1)][1]:
                    marked = i > 0 and re.sub(r"[ \t]", "", lines[i - 1]).strip() == "//KSOEvaluateMacro"
                    pasting.append((m.group(1), fname, i + 1, marked))
        used, declared, missed, cut, calls = set(), set(), {}, [], collections.Counter()
        any_decl, any_read = set(), set()
        macro_names = {p[0] for p in pasting}
        unmarked = {p[0] for p in pasting if not p[3]}
        via = {}
        for fname, text in files:
            for i, line in enumerate(vixio.strip_code(text, "hlsl").split("\n")):
                if "_" not in line:
                    continue
                for mn in macro_names:
                    if mn + "(" in line and not re.sub(r"[ \t]", "", line).startswith("#define"):
                        calls[mn] += 1
                        if mn in unmarked:
                            for n in IDENT.findall(cpp_expand(line, defs)):
                                if n in names:
                                    via.setdefault(n, "%s:%d %s" % (fname, i + 1, mn))
                n_cut = len(cut)
                exp, hit = lock_expand(line, macros, cut)
                if len(cut) > n_cut:
                    cut[-1] = "%s:%d %s" % (fname, i + 1, cut[-1])
                toks = set((LOCK_SPLIT_MACRO if hit else LOCK_SPLIT).split(exp.strip()))
                dm = UNIFORM_DECL.match(exp)
                if dm:
                    any_decl.add(dm.group(1))
                for m in IDENT.finditer(exp):
                    n = m.group(0)
                    if n not in names:
                        if not dm and n.startswith("_"):
                            any_read.add(n)
                        continue
                    s, e = m.start(), m.end()
                    if LOCK_DECL.search(exp[:s]) and exp[e:].lstrip().startswith(";"):
                        declared.add(n)
                        continue
                    left = exp[s - 1] if s > 0 else " "
                    right = exp[e] if e < len(exp) else " "
                    if exp[e:e + 2] == "##" or exp[max(0, s - 2):s] == "##":
                        if n in toks:
                            missed.setdefault(n, []).append("%s:%d paste fragment on a line where the locker also replaces %s, so the paste breaks | %s" % (
                                fname, i + 1, n, re.sub(r"\s+", " ", exp.strip())[:120]))
                        continue
                    used.add(n)
                    if n not in toks:
                        why = "no clean token on the line"
                    elif left not in LOCK_SEP or right not in LOCK_SEP:
                        why = "next to %r" % (left if left not in LOCK_SEP else right)
                    else:
                        continue
                    missed.setdefault(n, []).append("%s:%d %s | %s" % (fname, i + 1, why, re.sub(r"\s+", " ", exp.strip())[:120]))
        only_pasted = sorted(n for n in names if n in declared and n not in used)
        absent = sorted(n for n in names if n not in declared and n not in used)
        blind_macros = [p for p in pasting if not p[3]]
        total += len(missed) + len(only_pasted) + len(blind_macros)
        print("== %s: %d bakeable names, %d read whole, %d with an occurrence the locker misses, %d declared but never read whole, %d never in code, %d files" % (
            os.path.basename(path), len(names), len(used), len(missed), len(only_pasted), len(absent), len(files)))
        for p in blind_macros:
            print("  pasting macro the locker does not expand: %s (%s:%d), %d call line(s)" % (p[0], p[1], p[2], calls[p[0]]))
        for n in sorted(missed)[:a.max]:
            print("  missed %-28s %s" % (n, missed[n][0]) + ("  (+%d more)" % (len(missed[n]) - 1) if len(missed[n]) > 1 else ""))
            if a.verbose:
                for x in missed[n][1:]:
                    print("         %-28s %s" % ("", x))
        if only_pasted:
            print("  declared, never read whole (pasted, or a dead declaration): " + ", ".join(only_pasted[:a.max]))
        if via:
            print("  reached through a pasting macro the locker does not expand, so it stays a uniform at that call (%d): %s" % (
                len(via), ", ".join(sorted(via)[:a.max])))
            if a.verbose:
                for n in sorted(via):
                    print("         %-30s %s" % (n, via[n]))
        for c in cut[:a.max]:
            print("  macro call with a bracket in its arguments, cut at the first ')': " + c)
        if a.verbose and absent:
            print("  never in code (dead, or declared and read through pasting): " + ", ".join(absent))
        orphans = sorted(n for n in any_decl & any_read if n not in names and not n.startswith(GLOBAL_PREFIX))
        if orphans:
            print("  read as a uniform with no property in this shader, so a lock leaves it at 0 and keeps its code (%d): %s" % (
                len(orphans), ", ".join(orphans[:a.max])))
    return 1 if total else 0


SPEED_NAME = re.compile(r"(Speed|Spd|Scroll|Spin|Drift|Flow|FPS|Pan|Panning|Rate)(?![a-z])")


def ifex_by_line(text, a, b):
    first = text.count("\n", 0, a) + 1
    stack, out = [], {}
    for off, line in enumerate(text[a:b].split("\n")):
        s = line.strip()
        if s.startswith("//ifex"):
            stack.append(s[6:].strip())
        elif s.startswith("//endex") and stack:
            stack.pop()
        out[first + off] = tuple(stack)
    return out


def cmd_speeds(a):
    code = ""
    for d in a.include_dir or []:
        for f in vixio.expand([d], [".cginc", ".hlsl"]):
            code += vixio.collapse(open(f, "rb").read()).decode("utf-8", "replace") + "\n"
    total = 0
    for path in a.shaders:
        doc, rows = parse(path)
        pa, pb = doc.props_span
        ifx = ifex_by_line(doc.text, pa, pb)
        by = {r["name"]: r for r in rows}
        stripped = vixio.strip_code(code + doc.text[:pa] + "\n" + doc.text[pb:], "hlsl")
        words = set(re.findall(r"[A-Za-z_]\w*", stripped))
        timed = set()
        for line in stripped.split("\n"):
            if "_Time" in line:
                timed.update(re.findall(r"\b_[A-Za-z]\w*", line))
        pairs = [n[:-3] for n in by if n.endswith("_Ph") and n[:-3] in by]
        problems = []
        for x in pairs:
            r, p = by[x], by[x + "_Ph"]
            why = []
            if p["line"] != r["line"] + 1:
                why.append("partner on line %d, not the next line" % p["line"])
            if "HideInInspector" not in p["attrs"]:
                why.append("partner not [HideInInspector]")
            if re.sub(r"[\s()]", "", p["default"]).strip("0,.") != "":
                why.append("partner default %s, not 0" % p["default"])
            if r["type"].startswith("Vector") != p["type"].startswith("Vector"):
                why.append("partner type %s for a %s" % (p["type"], r["type"]))
            if ifx.get(p["line"]) != ifx.get(r["line"]):
                why.append("partner under a different //ifex")
            if code and x + "_Ph" not in words:
                why.append("partner never read by the shader or its includes")
            if why:
                problems.append((r, why))
        unpaired = [r for r in rows if r["kind"] in ("control", "hidden") and not r["name"].endswith("_Ph")
                    and r["name"] + "_Ph" not in by and "_AL_" not in r["name"]
                    and (r["name"] in timed or SPEED_NAME.search(r["name"]))]
        total += len(problems)
        print("== %s: %d speed controls with a phase partner, %d partner problem(s), %d unpaired candidate(s)" % (
            os.path.basename(path), len(pairs), len(problems), len(unpaired)))
        for r, why in problems[:a.max]:
            print("  %5d %-30s %s" % (r["line"], r["name"], "; ".join(why)))
        if unpaired:
            print("  unpaired (speed-named, or on a _Time line marked T; check each):")
            for r in unpaired[:a.max]:
                print("  %5d %-30s %s %-16s %s" % (r["line"], r["name"], "T" if r["name"] in timed else " ", r["type"][:16], r["label"][:40]))
        if a.ranges:
            print("  %-30s %-18s %-18s %s" % ("speed", "type", "default", "label"))
            for x in pairs:
                r = by[x]
                print("  %-30s %-18s %-18s %s" % (x, r["type"][:18], r["default"][:18], r["label"][:40]))
    if not a.include_dir:
        print("no --include-dir given: the 'never read' check only saw the shader's own program blocks, so it was skipped")
    return 1 if total else 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("speeds", help="every time-driven control has a hidden _Ph partner on the next line, same //ifex, read by code")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--include-dir", action="append", help="include folder searched for reads of each partner")
    p.add_argument("--ranges", action="store_true", help="also print every paired speed with its type, range and default")
    p.add_argument("--max", type=int, default=60)
    p = sub.add_parser("list", help="controls in declaration order with section, type, default, tooltip")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--all", action="store_true", help="include hidden and widget properties")
    p.add_argument("--filter", help="regex over name, label and section")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("tooltips", help="visible controls without a tooltip, by top-level section")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--list", action="store_true")
    p = sub.add_parser("labels", help="every display label, section label and enum option")
    p.add_argument("shaders", nargs="+")
    p = sub.add_parser("names", help="check every bolded name in a doc, post or HTML page resolves")
    p.add_argument("doc")
    p.add_argument("--shaders", nargs="+", required=True)
    p.add_argument("--source", nargs="*", help="extra files searched as plain text, e.g. editor C#")
    p.add_argument("--ignore", help="comma separated names that are prose, not controls")
    p = sub.add_parser("keywords", help="per pass pragma audit: dynamic_branch misuse, duplicate declarations, declared space")
    p.add_argument("shaders", nargs="+")
    p = sub.add_parser("dead", help="properties that no program block, include or editor source reads")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--include-dir", action="append")
    p.add_argument("--source", nargs="*")
    p.add_argument("--max", type=int, default=60)
    p = sub.add_parser("blind", help="properties a Thry-style locker cannot bake: occurrences its tokenizer or separators miss, and token-pasting macros it does not expand")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--include-dir", action="append", help="folder whose .cginc files resolve the shader's #include lines by file name")
    p.add_argument("--max", type=int, default=80)
    p.add_argument("--verbose", action="store_true", help="every missed occurrence, and the names never in code")
    a = ap.parse_args()
    a.shaders = vixio.expand(a.shaders, [".shader"])
    if a.cmd in ("names", "dead") and a.source:
        a.source = vixio.expand(a.source)
    return {"list": cmd_list, "tooltips": cmd_tooltips, "labels": cmd_labels, "names": cmd_names,
            "keywords": cmd_keywords, "dead": cmd_dead, "speeds": cmd_speeds, "blind": cmd_blind}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
