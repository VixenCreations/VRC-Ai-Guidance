"""Structural checks a compiler cannot make for C#, shader, cginc and JS files: string-aware bracket balance, preprocessor and ifex pairing, multi-line comments, banned and control characters, shader pass sanity, all comparable against an untouched baseline."""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

PROGRAM = re.compile(r"\b(CGPROGRAM|HLSLPROGRAM|CGINCLUDE|HLSLINCLUDE)\b")
PROGRAM_END = {"CGPROGRAM": "ENDCG", "CGINCLUDE": "ENDCG", "HLSLPROGRAM": "ENDHLSL", "HLSLINCLUDE": "ENDHLSL"}
ENTRY = re.compile(r"(?m)^[ \t]*#pragma[ \t]+(vertex|fragment|hull|domain|geometry)[ \t]+([A-Za-z_]\w*)")
SKIP = re.compile(r"(?m)^[ \t]*#pragma[ \t]+skip_variants[ \t]+(.+)$")
COMPILED = re.compile(r"(?m)^[ \t]*#pragma[ \t]+(?:multi_compile|shader_feature)\w*[ \t]+(.+)$")
INCLUDE = re.compile(r'(?m)^[ \t]*#include[ \t]+"([^"]+)"')


def project_root(path):
    p = os.path.abspath(path).replace("\\", "/")
    i = p.find("/Assets/")
    return p[:i] if i >= 0 else None


INCLUDE_DIRS = []


def resolve_include(inc, from_file):
    cands = [os.path.join(os.path.dirname(from_file), inc)]
    root = project_root(from_file)
    if root and (inc.startswith("Assets/") or inc.startswith("Packages/")):
        cands.insert(0, os.path.join(root, inc))
    cands.extend(os.path.join(d, os.path.basename(inc)) for d in INCLUDE_DIRS)
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def metrics(path, include_depth=2):
    doc = vixio.Doc(path)
    text = doc.text
    lang = vixio.lang_of(path)
    stripped = vixio.strip_code(text, lang)
    idx = vixio.LineIndex(text)
    m = {"file": path, "lang": lang, "convention": doc.convention, "bom": doc.bom,
         "ctrl": len(doc.census["ctrl"]), "banned": sum(vixio.banned_counts(text).values()),
         "banned_lines": vixio.banned_lines(text), "problems": [], "notes": []}

    walk = vixio.bracket_walk(stripped)
    m["unclosed"] = len(walk["unclosed"])
    m["stray"] = len(walk["stray"])
    m["mismatched"] = len(walk["mismatched"])
    m["depth"] = walk["depth"]
    for ch, ln in walk["unclosed"][-3:]:
        m["problems"].append("unclosed %s opened at line %d" % (ch, ln))
    for ch, ln in walk["stray"][:3]:
        m["problems"].append("stray %s at line %d" % (ch, ln))
    for o, ol, c, cl in walk["mismatched"][:3]:
        m["problems"].append("%s at line %d closed by %s at line %d" % (o, ol, c, cl))

    multi = []
    strings_only = vixio.strip_code(text, lang, keep_comments=True)
    for bm in re.finditer(r"/\*.*?\*/", strings_only, re.S):
        if "\n" in bm.group(0):
            multi.append(idx.line(bm.start()))
    for hm in re.finditer(r"<!--.*?-->", strings_only, re.S):
        if "\n" in hm.group(0):
            multi.append(idx.line(hm.start()))
    m["multiline_comments"] = len(multi)
    if multi:
        m["problems"].append("multi-line comment block(s) at line(s) %s" % multi[:5])

    if lang in ("cs", "hlsl", "c"):
        stack, pp = vixio.preprocessor_stack(text)
        m["pp_open"] = len(stack)
        m["problems"].extend(pp[:3])
        for ln, line in stack[-3:]:
            m["problems"].append("#if never closed: line %d %s" % (ln, line[:60]))

    if lang == "hlsl":
        ifex = len(re.findall(r"(?m)^\s*//ifex\b", text))
        endex = len(re.findall(r"(?m)^\s*//endex\b", text))
        m["ifex"] = ifex - endex
        if ifex != endex:
            m["problems"].append("//ifex %d against //endex %d" % (ifex, endex))
        shader_checks(path, text, stripped, idx, m, include_depth)

    if m["convention"] == "mixed":
        m["problems"].append("mixed line endings (CRLF %d, lone LF %d)" % (doc.census["crlf"], doc.census["lf"]))
    if m["ctrl"]:
        m["problems"].append("%d control character(s)" % m["ctrl"])
    if m["banned"]:
        m["problems"].append("%d banned character(s) at lines %s" % (m["banned"], m["banned_lines"]))
    return m


def gather_includes(path, text, depth, seen):
    if depth <= 0:
        return ""
    body = ""
    for inc in INCLUDE.findall(text):
        full = resolve_include(inc, path)
        if not full or full in seen:
            continue
        seen.add(full)
        t = vixio.collapse(open(full, "rb").read()).decode("utf-8", "replace")
        body += t + gather_includes(full, t, depth - 1, seen)
    return body


def shader_checks(path, text, stripped, idx, m, include_depth):
    pm = re.search(r"\bProperties\s*\{", stripped)
    if pm and path.lower().endswith(".shader"):
        a, b = vixio.find_block(text, stripped, pm.end() - 1)
        block = text[a:b]
        names = re.findall(r"(?m)^\s*(?:\[[^\]]*\]\s*)*([A-Za-z_]\w*)\s*\(\s*\"", block)
        dupes = sorted({n for n in names if names.count(n) > 1})
        m["properties"] = len(names)
        if dupes:
            m["problems"].append("duplicate property names: %s" % ", ".join(dupes[:8]))
    blocks = 0
    for pmatch in PROGRAM.finditer(stripped):
        kind = pmatch.group(1)
        end = stripped.find(PROGRAM_END[kind], pmatch.end())
        line = idx.line(pmatch.start())
        if end < 0:
            m["problems"].append("%s at line %d has no %s" % (kind, line, PROGRAM_END[kind]))
            continue
        blocks += 1
        seg = text[pmatch.end():end]
        sseg = stripped[pmatch.end():end]
        label = "%s@%d" % (kind, line)
        for o, c in (("{", "}"), ("(", ")")):
            d = sseg.count(o) - sseg.count(c)
            if d:
                m["problems"].append("[%s] %s%s imbalance %+d" % (label, o, c, d))
        stack, _ = vixio.preprocessor_stack(seg)
        if stack:
            m["problems"].append("[%s] %d #if left open inside the block" % (label, len(stack)))
        skipped = {k for line_ in SKIP.findall(seg) for k in line_.split()}
        compiled = {k for line_ in COMPILED.findall(seg) for k in line_.split() if k != "_"}
        clash = sorted(skipped & compiled)
        if clash:
            m["problems"].append("[%s] keyword both skipped and compiled: %s" % (label, ", ".join(clash)))
        if kind.endswith("PROGRAM"):
            body = seg + gather_includes(path, seg, include_depth, set())
            for stage, fn in ENTRY.findall(seg):
                if not re.search(r"\b" + re.escape(fn) + r"\s*\(", body.replace("#pragma", "")):
                    m["notes"].append("[%s] #pragma %s %s: definition not found in block or resolvable includes" % (label, stage, fn))
            for inc in INCLUDE.findall(seg):
                if resolve_include(inc, path) or inc.startswith("Packages/") or "/" not in inc:
                    continue
                if inc.startswith("Assets/") and not project_root(path):
                    continue
                m["problems"].append("[%s] include does not resolve: %s" % (label, inc))
    m["program_blocks"] = blocks


def if_stack(path, line):
    text = vixio.Doc(path).text
    stack, _ = vixio.preprocessor_stack(text, upto_line=line)
    print("open #if stack before line %d of %s:" % (line, os.path.basename(path)))
    if not stack:
        print("  (none, the anchor is at file scope)")
    for ln, s in stack:
        print("  line %-6d %s" % (ln, s))
    return 0


COMPARE = ["unclosed", "stray", "mismatched", "multiline_comments", "pp_open", "ifex", "ctrl", "banned", "properties", "program_blocks"]


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--ext", default=".cs,.shader,.cginc,.hlsl,.compute,.js")
    ap.add_argument("--baseline", help="untouched copy of a single file, or a directory holding copies with the same names")
    ap.add_argument("--if-stack", type=int, metavar="LINE", help="print the #if stack open at LINE of the first file")
    ap.add_argument("--notes", action="store_true", help="also print unresolved includes and entry points")
    ap.add_argument("--include-dir", action="append", default=[], help="look up unresolved includes by file name here, e.g. a Work/Editor/cginc tree outside any Unity project")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    INCLUDE_DIRS.extend(a.include_dir)
    files = vixio.expand(a.paths, a.ext.split(","))
    if a.if_stack:
        return if_stack(files[0], a.if_stack)
    bad = 0
    results = []
    for path in files:
        m = metrics(path)
        results.append(m)
        if a.baseline:
            base = a.baseline
            if os.path.isdir(base):
                base = os.path.join(base, os.path.basename(path))
            if not os.path.isfile(base):
                print("?    %s: no baseline at %s" % (path, base))
                continue
            b = metrics(base)
            worse = []
            rows = []
            for k in COMPARE:
                if k in m or k in b:
                    x, y = b.get(k, 0), m.get(k, 0)
                    if x != y:
                        rows.append("%s %s -> %s" % (k, x, y))
                        if k not in ("properties", "program_blocks") and abs(y) > abs(x):
                            worse.append(k)
            if b["convention"] != m["convention"] or b["bom"] != m["bom"]:
                rows.append("convention %s/BOM %s -> %s/BOM %s" % (b["convention"], b["bom"], m["convention"], m["bom"]))
                worse.append("convention")
            bad += bool(worse)
            print("%s %s" % ("WORSE" if worse else "same " if not rows else "diff ", path))
            for r in rows:
                print("       " + r)
            if worse:
                for p in m["problems"][:6]:
                    print("       now: " + p)
            continue
        status = "FAIL" if m["problems"] else "ok  "
        bad += bool(m["problems"])
        if not a.json:
            print("%s %s  [%s%s]" % (status, path, m["convention"], ", BOM" if m["bom"] else ""))
            for p in m["problems"][:10]:
                print("     - " + p)
            if a.notes:
                for n in m["notes"][:10]:
                    print("     note: " + n)
    if a.json:
        print(json.dumps(results, indent=1))
    print("%d file(s), %d %s" % (len(files), bad, "worse than baseline" if a.baseline else "with problems"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
