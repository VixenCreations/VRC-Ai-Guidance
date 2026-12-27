"""Simulate the lock-time //ifex strip: strip a file, or a whole include folder with literal values pasted, for chosen property values; prove Properties groups still pair up over random toggle sets; and find identifiers declared under an //ifex but used outside it."""

import argparse
import collections
import os
import random
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

CLAUSE = re.compile(r"(_[A-Za-z0-9_]+)\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+)")
PROP = re.compile(r'^\s*((?:\[[^\]]*\]\s*)*)([A-Za-z_]\w*)\s*\(\s*"([^"]*)"\s*,\s*(\w+)\s*(\([^)]*\))?\s*\)\s*=\s*(.*?)\s*$')
TOGGLES = r"^_Use\w+$|^_\w+(_On|Enabled)$|^_Glit\d?_\w+$|^_Decal\d?Enabled$"
CODE_DECL = [
    re.compile(r"^\s*(?:UNITY_DECLARE_TEX2D(?:_NOSAMPLER)?|UNITY_DECLARE_TEX2DARRAY(?:_NOSAMPLER)?|UNITY_DECLARE_TEXCUBE(?:_NOSAMPLER)?|VF_DECLARE_\w+)\s*\(\s*(\w+)"),
    re.compile(r"^\s*(?:uniform\s+)?(?:sampler2D|samplerCUBE|Texture2D|Texture2DArray|TextureCube|SamplerState)\s+(\w+)\s*;"),
    re.compile(r"^\s*(?:uniform\s+)?(?:float|half|int|uint|fixed)[234]?(?:x[234])?\s+(\w+)\s*;"),
]
IDENT = re.compile(r"\b[_A-Za-z]\w*\b")
LOCK_ONLY = "//VF_LOCK "


def evaluate(cond, vals, anim=frozenset()):
    expr = re.sub(r"isNotAnimated\(\s*([^)]*?)\s*\)", lambda m: "False" if m.group(1) in anim else "True", cond.strip())

    def rep(m):
        name, op, num = m.groups()
        return "False" if name not in vals else "(%r %s %s)" % (vals[name], op, num)

    expr = CLAUSE.sub(rep, expr).replace("&&", " and ").replace("||", " or ")
    if re.search(r"[A-Za-z_]\w*", re.sub(r"\b(and|or|not|True|False)\b", "", expr)):
        return False
    try:
        return bool(eval(expr, {"__builtins__": {}}, {}))
    except Exception:
        return False


def properties_block(lines):
    start = next((i for i, ln in enumerate(lines) if re.match(r"^\s*Properties\s*(\{)?\s*$", ln)), None)
    if start is None:
        return None
    depth, opened = 0, False
    for i in range(start, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        opened = opened or "{" in lines[i]
        if opened and depth <= 0:
            return start, i
    return start, len(lines) - 1


def defaults(lines, span):
    vals = {}
    lo, hi = span if span else (0, len(lines) - 1)
    for i in range(lo, hi + 1):
        m = PROP.match(lines[i])
        if m:
            try:
                vals[m.group(2)] = float(m.group(6))
            except ValueError:
                vals[m.group(2)] = 0.0
    return vals


def strip(lines, vals, span=None, anim=frozenset()):
    lo, hi = span if span else (0, len(lines) - 1)
    out, depth, removed = [], 0, 0
    strip.live = 0
    for i, ln in enumerate(lines):
        if i < lo or i > hi:
            out.append(ln)
            continue
        s = ln.strip()
        if s.startswith("//ifex"):
            if depth:
                depth += 1
                continue
            if evaluate(s[6:], vals, anim):
                depth, removed = 1, removed + 1
                continue
            out.append(ln)
            continue
        if s.startswith("//endex"):
            if depth:
                depth -= 1
                continue
            out.append(ln)
            continue
        if not depth:
            if s.startswith(LOCK_ONLY):
                ln = ln.replace(LOCK_ONLY, "", 1)
                strip.live += 1
            out.append(ln)
    return out, depth, removed


def group_balance(lines):
    stack, problems = [], []
    for ln in lines:
        m = PROP.match(ln) or re.match(r'^\s*((?:\[[^\]]*\]\s*)*)([A-Za-z_]\w*)\s*\(', ln)
        if not m:
            continue
        g = re.match(r"^([ms])_(start|end)_(\w+)$", m.group(2))
        if not g:
            continue
        key = g.group(3)
        if g.group(2) == "start":
            stack.append(key)
        elif not stack or key not in stack:
            problems.append("end with no start: %s" % key)
        elif stack[-1] != key:
            problems.append("crossed: closed %s while %s was open" % (key, stack[-1]))
            while stack and stack.pop() != key:
                pass
        else:
            stack.pop()
    return problems + ["start never closed: %s" % k for k in stack]


def parse_set(text):
    vals = {}
    for kv in (text or "").split(","):
        if kv.strip():
            k, v = kv.split("=")
            vals[k.strip()] = float(v)
    return vals


def bracket_problems(text, path):
    w = vixio.bracket_walk(vixio.strip_code(text, vixio.lang_of(path)))
    return w["unclosed"] + w["stray"] + w["mismatched"]


def cmd_strip(a):
    doc = vixio.Doc(a.file)
    lines = doc.text.split("\n")
    span = properties_block(lines) if a.properties_only else None
    vals = {}
    if a.defaults:
        dl = vixio.Doc(a.defaults).text.split("\n")
        vals.update(defaults(dl, properties_block(dl)))
    elif a.file.lower().endswith(".shader"):
        vals.update(defaults(lines, properties_block(lines)))
    vals.update(parse_set(a.set))
    out, depth, removed = strip(lines, vals, span)
    text = "\n".join(out)
    before, after = bracket_problems(doc.text, a.file), bracket_problems(text, a.file)
    new = [p for p in after if p not in before]
    live = strip.live
    print("%s: %d block(s) stripped, %d of %d lines kept, %d //VF_LOCK line(s) made live, ifex depth at end %d" % (
        os.path.basename(a.file), removed, len(out), len(lines), live, depth))
    print("brackets: %d problem(s) before, %d after%s" % (len(before), len(after),
          ", NEW: %s" % new[:6] if new else ", nothing new"))
    if a.out:
        with open(a.out, "wb") as fh:
            fh.write(doc.encode(text))
        print("wrote %s (line endings and BOM kept)" % a.out)
    return 1 if depth or new else 0


def literal_text(v):
    return repr(float(v))


def cmd_lockdir(a):
    vals = {}
    if a.defaults:
        dl = vixio.Doc(a.defaults).text.split("\n")
        vals.update(defaults(dl, properties_block(dl)))
    given = parse_set(a.set)
    vals.update(given)
    anim = frozenset(x.strip() for x in (a.anim or "").split(",") if x.strip())
    for k in anim:
        vals.pop(k, None)
    names = [x.strip() for x in (a.literal or "").split(",") if x.strip()]
    if "@set" in names:
        names = [n for n in names if n != "@set"] + list(given)
    names = [n for n in dict.fromkeys(names) if n not in anim]
    unknown = [n for n in names if n not in vals]
    if unknown:
        print("no value for literal(s) %s; give them in --set or --defaults" % ", ".join(unknown))
        return 1
    if os.path.exists(a.out):
        if not a.replace:
            print("%s exists; pass --replace to rebuild it" % a.out)
            return 1
        shutil.rmtree(a.out)
    shutil.copytree(a.src, a.out)
    exts = {e.strip().lower() for e in a.ext.split(",")}
    name_rx = re.compile(r"(?<![A-Za-z0-9_])(%s)(?![A-Za-z0-9_])" % "|".join(map(re.escape, names))) if names else None
    decl_rx = re.compile(r"^\s*(?:uniform\s+)?(?:float|half|int|uint|fixed)[234]?\s+(%s)\s*;\s*(?://.*)?$" % "|".join(map(re.escape, names))) if names else None
    tot = collections.Counter()
    bad = 0
    for dp, _, fns in os.walk(a.out):
        for fn in sorted(fns):
            if os.path.splitext(fn)[1].lower() not in exts:
                continue
            path = os.path.join(dp, fn)
            doc = vixio.Doc(path)
            lines = doc.text.split("\n")
            out, depth, removed = strip(lines, vals, None, anim)
            live, pasted, dropped = strip.live, 0, 0
            if name_rx:
                kept = []
                for ln in out:
                    if decl_rx.match(ln):
                        dropped += 1
                        continue
                    ln, k = name_rx.subn(lambda m: literal_text(vals[m.group(1)]), ln)
                    pasted += k
                    kept.append(ln)
                out = kept
            if not a.keep_branch:
                out = [ln.replace("UNITY_BRANCH", "").replace("[branch]", "") for ln in out]
            text = "\n".join(out)
            if text == doc.text:
                continue
            new = [p for p in bracket_problems(text, path) if p not in bracket_problems(doc.text, path)]
            with open(path, "wb") as fh:
                fh.write(doc.encode(text))
            tot.update(files=1, blocks=removed, live=live, pasted=pasted, dropped=dropped)
            flag = ""
            if depth or new:
                bad += 1
                flag = "  PROBLEM: ifex depth %d at end, new bracket problems %s" % (depth, new[:4])
            print("%-34s %3d block(s) stripped, %3d //VF_LOCK live, %4d literal(s), %2d declaration(s) dropped%s" % (
                os.path.relpath(path, a.out), removed, live, pasted, dropped, flag))
    print("%s: %d file(s) changed, %d block(s) stripped, %d //VF_LOCK line(s) live, %d literal(s) pasted, %d declaration(s) dropped; %d animated" % (
        a.out, tot["files"], tot["blocks"], tot["live"], tot["pasted"], tot["dropped"], len(anim)))
    return 1 if bad else 0


def cmd_balance(a):
    rng = random.Random(a.seed)
    bad = 0
    for path in vixio.expand(a.shaders, [".shader"]):
        lines = vixio.Doc(path).text.split("\n")
        span = properties_block(lines)
        if not span:
            print("skip %s: no Properties block" % os.path.basename(path))
            continue
        base = defaults(lines, span)
        toggles = [k for k in base if re.match(a.toggles, k)]
        scenarios = [("defaults", dict(base)), ("all toggles off", {**base, **{k: 0.0 for k in toggles}}),
                     ("all toggles on", {**base, **{k: 1.0 for k in toggles}})]
        for t in range(a.trials):
            scenarios.append(("random %d" % t, {**base, **{k: float(rng.randint(0, 1)) for k in toggles}}))
        lo, hi = span
        known = set(group_balance(lines[lo:hi + 1]))
        fails = []
        for label, vals in scenarios:
            out, depth, _ = strip(lines, vals, span)
            end = hi - (len(lines) - len(out))
            probs = [q for q in group_balance(out[lo:end + 1]) if q not in known]
            if depth:
                probs.append("ifex depth %d at end of block" % depth)
            if probs:
                fails.append((label, probs[:4]))
        name = os.path.basename(path)
        if known:
            print("note %-34s the unstripped block already has %d group problem(s), judged against it" % (name, len(known)))
        if fails:
            bad += 1
            print("FAIL %-34s %d of %d scenarios" % (name, len(fails), len(scenarios)))
            for label, probs in fails[:3]:
                print("     %-16s %s" % (label, "; ".join(probs)))
        else:
            print("ok   %-34s %d scenarios, %d toggles, every group pairs up" % (name, len(scenarios), len(toggles)))
    return 1 if bad else 0


def regions(lines):
    stack, out = [], []
    for ln in lines:
        s = ln.strip()
        if s.startswith("//ifex "):
            stack.append(s[7:].strip())
        elif s.startswith("//endex") and stack:
            stack.pop()
        out.append(tuple(stack))
    return out


def file_scope(text, path):
    lines = vixio.strip_code(text, vixio.lang_of(path)).split("\n")
    shader = path.lower().endswith(".shader")
    depth, in_cg, out = 0, not shader, []
    for ln in lines:
        s = ln.strip()
        if shader and s.startswith(("CGPROGRAM", "CGINCLUDE", "HLSLPROGRAM", "HLSLINCLUDE")):
            in_cg, depth = True, 0
        elif shader and s.startswith(("ENDCG", "ENDHLSL")):
            in_cg = False
        out.append(in_cg and depth == 0)
        if in_cg:
            depth += ln.count("{") - ln.count("}")
    return out


def cmd_decl_use(a):
    files = vixio.expand(a.files, [".cginc", ".shader", ".hlsl"])
    decls = collections.defaultdict(set)
    data = {}
    for f in files:
        text = vixio.Doc(f).text
        lines = text.split("\n")
        reg = regions(lines)
        top = file_scope(text, f)
        data[f] = (lines, reg)
        for i, ln in enumerate(lines):
            if i >= len(top) or not top[i]:
                continue
            for d in CODE_DECL:
                m = d.match(ln)
                if m:
                    decls[m.group(1)].add(reg[i])
    gated = {n: s for n, s in decls.items() if all(r for r in s)}
    problems = collections.defaultdict(list)
    for f, (lines, reg) in data.items():
        in_cg = not f.lower().endswith(".shader")
        for i, ln in enumerate(lines):
            s = ln.strip()
            if f.lower().endswith(".shader"):
                if s.startswith(("CGPROGRAM", "CGINCLUDE", "HLSLPROGRAM", "HLSLINCLUDE")):
                    in_cg = True
                    continue
                if s.startswith(("ENDCG", "ENDHLSL")):
                    in_cg = False
                    continue
            code = s.split("//", 1)[0]
            if not in_cg or not code or any(d.match(ln) for d in CODE_DECL):
                continue
            here = set(reg[i])
            for tok in set(IDENT.findall(code)):
                if tok in gated and not any(set(dr) <= here for dr in gated[tok]):
                    problems[tok].append((os.path.basename(f), i + 1, code[:110]))
    print("%d identifiers declared only inside //ifex blocks, across %d files" % (len(gated), len(files)))
    for tok, lst in sorted(problems.items()):
        conds = sorted(set().union(*[set(r) for r in gated[tok]]))
        print("== %s declared under %s, used outside it %d time(s)" % (tok, conds, len(lst)))
        for f, n, c in lst[:a.max]:
            print("   %s:%d  %s" % (f, n, c))
    if not problems:
        print("every gated identifier is only used under a matching gate")
    return 1 if problems else 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("strip", help="strip one file for chosen values and check its brackets still balance")
    p.add_argument("file")
    p.add_argument("--set", help="comma separated name=value, e.g. _UseGlitter=0,_Glit_Space=1")
    p.add_argument("--defaults", help="take starting values from this shader's Properties defaults (a .shader file uses its own)")
    p.add_argument("--properties-only", action="store_true", help="strip only inside the Properties block")
    p.add_argument("--out", help="write the stripped copy here; the source is never touched")
    p.set_defaults(fn=cmd_strip)
    p = sub.add_parser("balance", help="prove m_/s_ start and end groups pair up after the strip, over random toggle sets")
    p.add_argument("shaders", nargs="+")
    p.add_argument("--trials", type=int, default=200)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--toggles", default=TOGGLES, help="regex of property names flipped at random")
    p.set_defaults(fn=cmd_balance)
    p = sub.add_parser("decl-use", help="identifiers declared only under an //ifex that code uses outside a matching gate")
    p.add_argument("files", nargs="+", help="cgincs and shaders, globs allowed")
    p.add_argument("--max", type=int, default=4)
    p.set_defaults(fn=cmd_decl_use)
    p = sub.add_parser("lockdir", help="copy an include folder and lock it for chosen values: //ifex strip, //VF_LOCK lines live, chosen properties pasted as literals; for an fxc_harness comparison")
    p.add_argument("src", help="include folder, e.g. Work/Editor/cginc or a snapshot's copy")
    p.add_argument("out", help="new folder to write; the source is never touched")
    p.add_argument("--defaults", help="take starting values from this shader's Properties defaults")
    p.add_argument("--set", help="comma separated name=value on top of the defaults")
    p.add_argument("--anim", help="comma separated properties marked animated: isNotAnimated() is false for them, no clause on them strips, and they stay uniforms")
    p.add_argument("--literal", help="comma separated properties to paste as literal values (their float declarations dropped); @set means every --set name")
    p.add_argument("--ext", default=".cginc,.hlsl", help="files to lock (default %(default)s)")
    p.add_argument("--replace", action="store_true", help="rebuild OUT if it exists")
    p.add_argument("--keep-branch", action="store_true", help="keep [branch] and UNITY_BRANCH; by default they are removed, as ShaderOptimizer.RemoveUnityBranches does")
    p.set_defaults(fn=cmd_lockdir)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
