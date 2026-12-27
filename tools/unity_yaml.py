"""Read-only tracing through Unity YAML: which animator states and clips drive a material property or swap materials, which materials sit in a scene renderer's slots, and one material's values against its shader or another material."""

import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

DOC = re.compile(r"(?m)^--- !u!(\d+) &(-?\d+)[^\n]*\n")
MOTION = re.compile(r"m_Motion: \{fileID: (-?\d+)(?:, guid: ([0-9a-f]{32}))?")
KIND = {"1102": "state", "206": "tree", "1107": "machine"}


def parse_docs(path):
    text = vixio.collapse(open(path, "rb").read()).decode("utf-8", "replace")
    docs = {}
    heads = list(DOC.finditer(text))
    for n, m in enumerate(heads):
        end = heads[n + 1].start() if n + 1 < len(heads) else len(text)
        docs[m.group(2)] = (m.group(1), text[m.end():end])
    return docs


def name_of(body):
    m = re.search(r"(?m)^\s*m_Name: ?(.*)$", body)
    return m.group(1).strip() if m else ""


def graph(docs):
    parent = {}
    external = {}
    layers = {}
    for fid, (t, body) in docs.items():
        if t in ("1102", "206"):
            for ref, guid in MOTION.findall(body):
                if guid:
                    external.setdefault(guid, []).append(fid)
                else:
                    parent.setdefault(ref, fid)
        elif t == "1107":
            for ref in re.findall(r"m_State: \{fileID: (-?\d+)", body):
                parent.setdefault(ref, fid)
            for ref in re.findall(r"m_StateMachine: \{fileID: (-?\d+)", body):
                parent.setdefault(ref, fid)
        elif t == "91":
            for lname, sm in re.findall(r"m_Name: (.*)\n\s+m_StateMachine: \{fileID: (-?\d+)", body):
                layers[sm] = lname.strip()
    return parent, external, layers


def chain(docs, parent, layers, fid, include_self=False):
    out = []
    seen = set()
    cur = fid
    if include_self and fid in docs:
        t, body = docs[fid]
        out.append("%s '%s'" % (KIND.get(t, t), name_of(body)))
    while cur in parent and cur not in seen:
        seen.add(cur)
        cur = parent[cur]
        t, body = docs.get(cur, ("?", ""))
        out.append("LAYER " + layers[cur] if cur in layers else "%s '%s'" % (KIND.get(t, t), name_of(body)))
    return " < ".join(out) or "(not reachable from a layer)"


def curve_entries(body, section):
    if section + ":" not in body:
        return []
    part = body.split(section + ":", 1)[1]
    part = re.split(r"\n  m_\w+:", part, maxsplit=1)[0]
    out = []
    for blk in re.split(r"\n  - ", "\n" + part)[1:]:
        attr = re.search(r"(?m)^\s+attribute: (\S+)", blk)
        path = re.search(r"(?m)^\s+path: (.*(?:\n\s{6,}\S.*)*)", blk)
        cls = re.search(r"(?m)^\s+classID: (\d+)", blk)
        out.append({
            "attr": attr.group(1) if attr else "",
            "path": re.sub(r"\n\s+", " ", path.group(1)).strip() if path else "",
            "class": cls.group(1) if cls else "",
            "values": re.findall(r"(?m)^\s+value: (\S+)$", blk),
            "refs": re.findall(r"value: \{fileID: (-?\d+)(?:, guid: ([0-9a-f]{32}))?", blk),
        })
    return out


def meta_index(root, suffix):
    idx = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in vixio.SKIP_DIRS]
        for fn in fns:
            if fn.endswith(suffix + ".meta"):
                p = os.path.join(dp, fn)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    g = re.search(r"guid: ([0-9a-f]{32})", fh.read(300))
                if g:
                    idx[g.group(1)] = p[:-5]
    return idx


def clips(controller, assets):
    docs = parse_docs(controller)
    parent, external, layers = graph(docs)
    standalone = not any(t == "91" for t, _ in docs.values())
    found = []
    for fid, (t, body) in docs.items():
        if t == "74":
            owner = "(clip file %s)" % os.path.basename(controller) if standalone else chain(docs, parent, layers, fid)
            found.append((name_of(body), body, [owner]))
    if external and assets:
        idx = meta_index(assets, ".anim")
        for guid, owners in external.items():
            path = idx.get(guid)
            if not path:
                continue
            for cfid, (t, body) in parse_docs(path).items():
                if t == "74":
                    found.append((name_of(body) + " (" + os.path.basename(path) + ")", body,
                                  [chain(docs, parent, layers, o, include_self=True) for o in owners]))
    elif external:
        print("note: %d clip(s) are external .anim files; pass --assets to follow them" % len(external))
    return docs, found


def cmd_curves(a):
    _, found = clips(a.controller, a.assets)
    want = "material." + a.property
    hits = 0
    for cname, body, owners in sorted(found, key=lambda x: x[2]):
        for e in curve_entries(body, "m_FloatCurves"):
            if e["attr"] == want or e["attr"].startswith(want + "."):
                hits += 1
                for o in owners:
                    print("%s | clip '%s' | %s | %s | values %s" % (o, cname, e["path"], e["attr"], ",".join(e["values"][:8])))
    print("%d curve(s) drive %s" % (hits, want))
    return 0


def cmd_swaps(a):
    docs, found = clips(a.controller, a.assets)
    mats = meta_index(a.assets, ".mat") if a.assets else {}
    hits = 0
    for cname, body, owners in found:
        for e in curve_entries(body, "m_PPtrCurves"):
            if "m_Materials" not in e["attr"] or (a.path_contains and a.path_contains not in e["path"]):
                continue
            names = []
            for rf, g in e["refs"]:
                if rf in docs:
                    names.append(name_of(docs[rf][1]))
                elif g in mats:
                    names.append(os.path.basename(mats[g]))
                else:
                    names.append("guid " + g if g else "fileID " + rf)
            hits += 1
            for o in owners:
                print("%s | clip '%s' | %s %s -> %s" % (o, cname, e["path"], e["attr"], ", ".join(names)))
    print("%d material swap curve(s)" % hits)
    return 0


def machine_states(docs, sm, trail=()):
    t, body = docs.get(sm, ("?", ""))
    out = []
    here = trail + (name_of(body),)
    for ref in re.findall(r"m_State: \{fileID: (-?\d+)", body):
        out.append((here, ref))
    for ref in re.findall(r"m_StateMachine: \{fileID: (-?\d+)", body):
        if ref != sm:
            out.extend(machine_states(docs, ref, here))
    return out


def motion_label(docs, body, anims):
    m = MOTION.search(body)
    if not m or m.group(1) == "0":
        return None
    ref, guid = m.groups()
    if not guid:
        t, b = docs.get(ref, ("?", ""))
        return "%s '%s'" % ({"74": "clip", "206": "tree"}.get(t, t), name_of(b))
    return os.path.basename(anims[guid]) if guid in anims else "guid " + guid


def cmd_layers(a):
    docs = parse_docs(a.controller)
    ctrl = next((b for t, b in docs.values() if t == "91"), None)
    if ctrl is None:
        print("no AnimatorController in %s" % a.controller)
        return 1
    anims = meta_index(a.assets, ".anim") if a.assets else {}
    section = ctrl.split("m_AnimatorLayers:", 1)[1] if "m_AnimatorLayers:" in ctrl else ""
    layers = []
    for entry in re.split(r"\n  - serializedVersion: \d+\n", section)[1:]:
        lname = re.search(r"(?m)^\s+m_Name: ?(.*)$", entry)
        sm = re.search(r"m_StateMachine: \{fileID: (-?\d+)\}", entry)
        weight = re.search(r"m_DefaultWeight: ([\d.]+)", entry)
        if lname and sm:
            layers.append((lname.group(1), sm.group(1), weight.group(1) if weight else "?"))
    problems = 0
    reached = set()
    print("%-3s %-30s %6s %7s %6s %6s %8s" % ("#", "layer", "weight", "states", "WD on", "WD off", "no motion"))
    for n, (lname, sm, weight) in enumerate(layers):
        states = machine_states(docs, sm)
        reached.update(s for _, s in states)
        wd = [re.search(r"m_WriteDefaultValues: (\d)", docs.get(s, ("", ""))[1]) for _, s in states]
        on = sum(1 for w in wd if w and w.group(1) == "1")
        off = sum(1 for w in wd if w and w.group(1) == "0")
        empty = [s for _, s in states if motion_label(docs, docs.get(s, ("", ""))[1], anims) is None]
        flags = []
        if n > 0 and weight != "?" and float(weight) == 0:
            flags.append("weight 0: silent unless a layer control behaviour raises it")
        if on and off:
            flags.append("mixes Write Defaults on and off")
        problems += len(flags)
        print("%-3d %-30s %6s %7d %6d %6d %8d  %s" % (n, lname.strip()[:30], weight, len(states), on, off, len(empty), "; ".join(flags)))
        if a.states:
            for trail, s in states:
                body = docs.get(s, ("", ""))[1]
                w = re.search(r"m_WriteDefaultValues: (\d)", body)
                print("      %-40s WD=%s  %s" % (" / ".join(trail[1:] + (name_of(body),))[:40], w.group(1) if w else "?", motion_label(docs, body, anims) or "(no motion)"))
    params = re.findall(r"- m_Name: (.*)\n\s+m_Type: (\d+)", ctrl)
    all_states = [f for f, (t, _) in docs.items() if t == "1102"]
    orphans = [f for f in all_states if f not in reached]
    print("\n%d layers, %d animator parameters, %d states reachable of %d in the file" % (len(layers), len(params), len(reached), len(all_states)))
    if orphans:
        roots = set(re.findall(r"m_StateMachine: \{fileID: (-?\d+)\}", section))
        children = {r for f, (t, b) in docs.items() if t == "1107" for r in re.findall(r"m_StateMachine: \{fileID: (-?\d+)", b) if r != f}
        dead = [f for f, (t, _) in docs.items() if t == "1107" and f not in roots and f not in children]
        print("note: %d AnimatorState sub-assets are unreachable from any layer; %d state machines are referenced by nothing (left behind by deleted layers or tools, they only bloat the asset)" % (len(orphans), len(dead)))
    return 1 if problems else 0


VRC_BUILTIN = set("IsLocal PreviewMode Viseme Voice GestureLeft GestureRight GestureLeftWeight GestureRightWeight AngularY "
                  "VelocityX VelocityY VelocityZ VelocityMagnitude Upright Grounded Seated AFK TrackingType VRMode MuteSelf "
                  "InStation Earmuffs IsOnFriendsList AvatarVersion IsAnimatorEnabled ScaleModified ScaleFactor "
                  "ScaleFactorInverse EyeHeightAsMeters EyeHeightAsPercent".split())
EXPR_TYPE = {"0": "Int", "1": "Float", "2": "Bool"}
ANIM_TYPE = {"1": "Float", "3": "Int", "4": "Bool", "9": "Trigger"}
BITS = {"Int": 8, "Float": 8, "Bool": 1}
CONTROL = {"101": "Button", "102": "Toggle", "103": "SubMenu", "201": "TwoAxis", "202": "FourAxis", "203": "Radial"}


def read_menu(path, assets_idx, seen, out):
    key = os.path.normcase(os.path.abspath(path))
    if key in seen:
        return
    seen.add(key)
    body = next((b for t, b in parse_docs(path).values() if t == "114"), "")
    controls = re.split(r"\n  - name: ", "\n" + body.split("controls:", 1)[1]) if "controls:" in body else []
    entries = []
    for c in controls[1:]:
        name = c.split("\n", 1)[0].strip()
        ctype = re.search(r"type: (\d+)", c)
        param = re.search(r"parameter:\s*\n\s+name: ?(.*)", c)
        subs = re.findall(r"(?m)^\s+- name: ?(.*)$", c.split("subParameters:", 1)[1].split("labels:", 1)[0]) if "subParameters:" in c else []
        sub = re.search(r"subMenu: \{fileID: (-?\d+)(?:, guid: ([0-9a-f]{32}))?", c)
        entries.append({"name": name, "type": CONTROL.get(ctype.group(1), ctype.group(1)) if ctype else "?",
                        "param": param.group(1).strip() if param else "", "subs": [s.strip() for s in subs if s.strip()],
                        "sub_guid": sub.group(2) if sub and sub.group(1) != "0" else None})
    out.append((path, entries))
    for e in entries:
        if e["type"] == "SubMenu" and e["sub_guid"] and e["sub_guid"] in assets_idx:
            read_menu(assets_idx[e["sub_guid"]], assets_idx, seen, out)


def cmd_params(a):
    exprs = {}
    for name, vtype, default, synced in re.findall(r"- name: (.*)\n\s+valueType: (\d)\n(?:\s+saved: \d\n)?\s+defaultValue: ([-\d.]+)\n\s+networkSynced: (\d)",
                                                  next((b for t, b in parse_docs(a.params).values() if t == "114"), "")):
        exprs[name.strip()] = (EXPR_TYPE.get(vtype, vtype), default, synced == "1")
    anim = {}
    for c in a.controller or []:
        ctrl = next((b for t, b in parse_docs(c).values() if t == "91"), "")
        for name, mtype in re.findall(r"- m_Name: (.*)\n\s+m_Type: (\d+)", ctrl):
            anim.setdefault(name.strip(), ANIM_TYPE.get(mtype, mtype))
    menus = []
    idx = meta_index(a.assets, ".asset") if a.assets and a.menu else {}
    for m in a.menu or []:
        read_menu(m, idx, set(), menus)

    fails = []
    notes = []
    bits = sum(BITS.get(t, 0) for t, _, s in exprs.values() if s)
    print("expression parameters %d, synced bits %d of 256" % (len(exprs), bits))
    if bits > 256:
        fails.append("synced parameters use %d bits, over the 256 budget" % bits)
    if a.controller:
        for name, (t, _, _) in exprs.items():
            if name not in anim:
                notes.append("%s is in the parameters asset but no given controller declares it" % name)
            elif anim[name] != t:
                notes.append("%s is %s in the parameters asset and %s in the animator (VRChat converts; confirm it is meant)" % (name, t, anim[name]))
        for name, t in anim.items():
            if name not in exprs and name not in VRC_BUILTIN:
                notes.append("%s (%s) is animator-only: not synced and not in any menu" % (name, t))
    for path, entries in menus:
        label = os.path.basename(path)
        if not entries:
            fails.append("%s has no controls" % label)
        if len(entries) > 8:
            fails.append("%s has %d controls, over the limit of 8" % (label, len(entries)))
        for e in entries:
            for p in ([e["param"]] if e["param"] else []) + e["subs"]:
                if p not in exprs:
                    fails.append("%s > %s (%s) uses parameter %r, which the parameters asset does not declare" % (label, e["name"], e["type"], p))
            if e["type"] == "SubMenu" and not e["sub_guid"]:
                fails.append("%s > %s is a SubMenu with no menu assigned" % (label, e["name"]))
        print("menu %-40s %d controls" % (label[:40], len(entries)))
    if a.menu and not a.assets:
        print("note: pass --assets to follow submenus")
    for f in fails:
        print("  FAIL " + f)
    for n in notes[:a.max]:
        print("  note " + n)
    if len(notes) > a.max:
        print("  ... %d more notes" % (len(notes) - a.max))
    return 1 if fails else 0


def cmd_slots(a):
    docs = parse_docs(a.scene)
    objs = {fid: name_of(b) for fid, (t, b) in docs.items() if t == "1" and (not a.objects or name_of(b) in a.objects)}
    rows = []
    for fid, (t, b) in docs.items():
        if t not in ("137", "23"):
            continue
        go = re.search(r"m_GameObject: \{fileID: (-?\d+)\}", b)
        if not go or go.group(1) not in objs:
            continue
        section = b.split("m_Materials:", 1)[1].split("m_StaticBatchInfo", 1)[0] if "m_Materials:" in b else ""
        mats = re.findall(r"\{fileID: (-?\d+), guid: ([0-9a-f]{32}), type: 2\}", section)
        rows.append((objs[go.group(1)], "SkinnedMeshRenderer" if t == "137" else "MeshRenderer", mats))
    idx = meta_index(a.assets, ".mat") if a.assets else {}
    for obj, kind, mats in rows:
        print("%s (%s, %d slots)" % (obj, kind, len(mats)))
        for i, (_, g) in enumerate(mats):
            p = idx.get(g)
            info = ""
            if p and a.property:
                mt = open(p, encoding="utf-8", errors="replace").read()
                v = re.search(r"(?m)^\s*- " + re.escape(a.property) + r": (\S+)", mt)
                tag = re.search(re.escape(a.property) + r"Animated: (\S+)", mt)
                shader = re.search(r"(?m)OriginalShader: (.*)$", mt)
                info = " | %s=%s animatedTag=%s | %s" % (a.property, v.group(1) if v else "absent", tag.group(1) if tag else "-",
                                                          shader.group(1).strip() if shader else "(no OriginalShader tag)")
            print("   slot %d: %s%s" % (i, os.path.relpath(p, a.assets) if p else "guid " + g, info))
    if not rows:
        print("no renderers found on %s" % (", ".join(a.objects) if a.objects else "any object"))
    return 0


def read_mat(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    m = {"path": path, "text": text}
    m["name"] = (re.search(r"(?m)^  m_Name: (.*)$", text) or [None, ""])[1]
    m["shader"] = (re.search(r"m_Shader: \{fileID: -?\d+, guid: (\w+)", text) or [None, "?"])[1]
    m["queue"] = (re.search(r"m_CustomRenderQueue: (-?\d+)", text) or [None, "?"])[1]
    m["floats"] = {n: float(v) for n, v in re.findall(r"(?m)^\s*- (\w+): (-?[\d.eE+-]+)\s*$", text)}
    m["colors"] = {n: tuple(float(x) for x in v) for n, *v in re.findall(
        r"(?m)^\s*- (\w+): \{r: ([-\d.eE+]+), g: ([-\d.eE+]+), b: ([-\d.eE+]+), a: ([-\d.eE+]+)\}", text)}
    m["textures"] = {n: (g or ("none" if f == "0" else "fileID " + f)) for n, f, g in re.findall(
        r"(?m)^\s*- (\w+):\s*\n\s*m_Texture: \{fileID: (-?\d+)(?:, guid: (\w+))?", text)}
    kw = set()
    for block in re.findall(r"(?m)^  m_(?:Valid|Invalid)Keywords:\n((?:  - .*\n)*)", text):
        kw.update(k.strip()[2:].strip() for k in block.splitlines())
    sk = re.search(r"(?m)^  m_ShaderKeywords: (.*)$", text)
    if sk:
        kw.update(sk.group(1).split())
    m["keywords"] = kw
    tags = re.search(r"(?m)^  stringTagMap:\n((?:    .*\n)*)", text)
    m["tags"] = dict(re.findall(r"(?m)^    (\S+): (.*)$", tags.group(1))) if tags else {}
    return m


def cmd_mat(a):
    m = read_mat(a.material)
    print("%s | %s | shader guid %s | OriginalShader %s | queue %s | %d keywords" % (
        os.path.basename(a.material), m["name"], m["shader"], m["tags"].get("OriginalShader", "-"), m["queue"], len(m["keywords"])))
    print("  file saved %s: inspector edits reach the file only when Unity saves the project" % time.strftime(
        "%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(a.material))))
    if a.keywords:
        print("  keywords: " + " ".join(sorted(m["keywords"])))
    if a.tags:
        for k, v in sorted(m["tags"].items()):
            print("  tag %s: %s" % (k, v))
    if a.grep:
        rx = re.compile(a.grep, re.I)
        for kind in ("floats", "colors", "textures"):
            for n, v in sorted(m[kind].items()):
                if rx.search(n):
                    print("  %-36s %s" % (n, v))
    if a.shader:
        import shader_props
        _, rows = shader_props.parse(a.shader)
        diffs = 0
        for r in rows:
            n, d = r["name"], r["default"]
            if n in m["floats"]:
                try:
                    dv = float(d)
                except ValueError:
                    continue
                if abs(m["floats"][n] - dv) > 1e-6:
                    diffs += 1
                    print("  %-36s default %-12g material %g" % (n, dv, m["floats"][n]))
            elif n in m["colors"]:
                dm = re.match(r"\(([^)]*)\)", d)
                if dm:
                    dv = tuple(float(x) for x in dm.group(1).split(","))
                    if any(abs(x - y) > 1e-4 for x, y in zip(m["colors"][n], dv)):
                        diffs += 1
                        print("  %-36s default %s material %s" % (n, dv, m["colors"][n]))
        print("  %d value(s) differ from %s defaults" % (diffs, os.path.basename(a.shader)))
    if a.diff:
        o = read_mat(a.diff)
        print("  vs %s:" % os.path.basename(a.diff))
        for kind in ("floats", "colors", "textures"):
            for n in sorted(set(m[kind]) | set(o[kind])):
                if m[kind].get(n) != o[kind].get(n):
                    print("  %-36s %s -> %s" % (n, m[kind].get(n, "absent"), o[kind].get(n, "absent")))
        for k in sorted(m["keywords"] ^ o["keywords"]):
            print("  keyword %-28s %s" % (k, "only in first" if k in m["keywords"] else "only in second"))
    return 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("mat", help="one material's values: against its shader's defaults, by name pattern, or against a second material")
    p.add_argument("material")
    p.add_argument("--shader", help=".shader whose Properties defaults to compare against")
    p.add_argument("--grep", help="regex over property names; prints their values")
    p.add_argument("--diff", help="a second .mat to compare with")
    p.add_argument("--keywords", action="store_true")
    p.add_argument("--tags", action="store_true", help="stringTagMap: OriginalShader, Animated and preset tags")
    p = sub.add_parser("curves", help="float curves on material.<property> in an AnimatorController, mapped to layer and state")
    p.add_argument("controller")
    p.add_argument("--property", required=True, help="e.g. _EmissionStrength")
    p.add_argument("--assets", help="Assets folder, to follow clips stored as separate .anim files")
    p = sub.add_parser("swaps", help="material swap (m_Materials) curves in an AnimatorController")
    p.add_argument("controller")
    p.add_argument("--path-contains")
    p.add_argument("--assets")
    p = sub.add_parser("layers", help="layers of an AnimatorController: weight, states, Write Defaults mixing, empty states")
    p.add_argument("controller")
    p.add_argument("--states", action="store_true", help="list every state with its WD flag and motion")
    p.add_argument("--assets", help="Assets folder, to name external clips")
    p = sub.add_parser("params", help="cross-check a VRCExpressionParameters asset against controllers and menus")
    p.add_argument("--params", required=True, help="VRCExpressionParameters .asset")
    p.add_argument("--controller", nargs="*", help="FX and other AnimatorControllers")
    p.add_argument("--menu", nargs="*", help="root VRCExpressionsMenu .asset")
    p.add_argument("--assets", help="Assets folder, to follow submenus")
    p.add_argument("--max", type=int, default=25)
    p = sub.add_parser("slots", help="material slots of renderers in a scene or prefab")
    p.add_argument("scene")
    p.add_argument("--objects", nargs="*", help="GameObject names; default every renderer")
    p.add_argument("--assets", help="Assets folder to resolve material guids")
    p.add_argument("--property", help="float property to read from each material")
    a = ap.parse_args()
    return {"curves": cmd_curves, "swaps": cmd_swaps, "layers": cmd_layers, "params": cmd_params, "slots": cmd_slots,
            "mat": cmd_mat}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
