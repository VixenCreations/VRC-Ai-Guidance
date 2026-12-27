"""Compare a source tree with its deployed copy, or a saved snapshot with the live folder, ignoring line endings and BOM: files that differ with both modified times, files never deployed, deployed files with no source, and optionally .meta GUIDs."""

import argparse
import difflib
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

SKIP = (".parked", "__pycache__", ".git")
GUID = re.compile(rb"^guid: ([0-9a-f]{32})", re.M)


def normalised(raw, subs, ignore_blank):
    text = vixio.collapse(raw).decode("utf-8", "replace").lstrip(chr(0xFEFF))
    for rx, rep in subs:
        text = rx.sub(rep, text)
    if ignore_blank:
        text = "\n".join(l for l in text.split("\n") if l.strip())
    return text


def parse_subs(items):
    out = []
    for s in items:
        if "=" not in s:
            raise SystemExit("--sub needs REGEX=TEXT, got %r" % s)
        rx, rep = s.split("=", 1)
        out.append((re.compile(rx), rep.replace("\\", "\\\\")))
    return out


def files_under(root, exts, excludes):
    out = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP]
        rel_dir = os.path.relpath(dp, root)
        for fn in fns:
            rel = os.path.normpath(os.path.join(rel_dir, fn))
            if exts and os.path.splitext(fn)[1].lower() not in exts:
                continue
            if any(x.lower() in rel.replace("\\", "/").lower() for x in excludes):
                continue
            out[os.path.normcase(rel)] = rel
    return out


def stamp(path):
    return time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(path)))


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="authoring root (e.g. the repo Work folder) or a saved snapshot")
    ap.add_argument("deployed", help="deployed copy (e.g. a Unity project's Assets/MyPackage) or the live folder")
    ap.add_argument("--ext", help="comma separated extensions to compare, e.g. .cs,.cginc,.shader")
    ap.add_argument("--exclude", action="append", default=[], help="path substring to skip; repeatable")
    ap.add_argument("--extra", action="store_true", help="also list deployed files with no source (.meta never counts unless --meta)")
    ap.add_argument("--meta", action="store_true", help="compare .meta files on both sides by their guid: line, not their bytes")
    ap.add_argument("--ignore-blank", action="store_true", help="drop blank lines before comparing")
    ap.add_argument("--sub", action="append", default=[], metavar="REGEX=TEXT", help="replace a pattern on both sides before comparing, e.g. a hash or a locked-folder prefix; repeatable")
    ap.add_argument("--show", type=int, default=0, metavar="N", help="print up to N changed lines for each file that differs")
    ap.add_argument("--max", type=int, default=80)
    a = ap.parse_args()
    exts = {e.strip().lower() for e in a.ext.split(",")} if a.ext else None
    if a.meta and exts:
        exts = exts | {e + ".meta" for e in exts} | {".meta"}
    subs = parse_subs(a.sub)
    plain = not (subs or a.ignore_blank)
    src = files_under(a.source, exts, a.exclude)
    dst = files_under(a.deployed, exts, a.exclude + ([] if a.meta else [".meta"]))
    same, differ, missing, guid_same, guid_changed = 0, [], [], 0, []
    for key, rel in sorted(src.items()):
        if key not in dst:
            missing.append(rel)
            continue
        sp, dp = os.path.join(a.source, rel), os.path.join(a.deployed, dst[key])
        sb, db = open(sp, "rb").read(), open(dp, "rb").read()
        if a.meta and key.endswith(".meta"):
            gs, gd = GUID.search(sb), GUID.search(db)
            if gs and gd and gs.group(1) == gd.group(1):
                guid_same += 1
            elif gs or gd:
                guid_changed.append((rel, gs.group(1).decode()[:8] if gs else "none", gd.group(1).decode()[:8] if gd else "none"))
            continue
        if plain:
            equal = vixio.content_hash(sb) == vixio.content_hash(db)
        else:
            equal = normalised(sb, subs, a.ignore_blank) == normalised(db, subs, a.ignore_blank)
        if equal:
            same += 1
        else:
            differ.append((os.path.getmtime(sp), rel, os.path.getsize(sp), dp, sp))
    rules = "line endings and BOM" + (", blank lines" if a.ignore_blank else "") + (", %d --sub pattern(s)" % len(subs) if subs else "")
    print("%d identical (%s ignored), %d differ, %d not deployed" % (same, rules, len(differ), len(missing)))
    if a.meta:
        print("%d .meta GUID(s) kept, %d changed" % (guid_same, len(guid_changed)))
    if differ:
        print("== differ, newest source first:  source mtime | deployed mtime | source bytes | path")
        for _, rel, size, dp, sp in sorted(differ, reverse=True)[:a.max]:
            newer = "source newer" if os.path.getmtime(sp) > os.path.getmtime(dp) else "DEPLOYED NEWER"
            print("  %s | %s | %8d | %s  (%s)" % (stamp(sp), stamp(dp), size, rel, newer))
            if a.show:
                x = normalised(open(sp, "rb").read(), subs, a.ignore_blank).split("\n")
                y = normalised(open(dp, "rb").read(), subs, a.ignore_blank).split("\n")
                lines = [l for l in difflib.unified_diff(x, y, lineterm="", n=0) if l[:1] in "+-" and not l.startswith(("+++", "---"))]
                for l in lines[:a.show]:
                    print("      " + l[:200])
                if len(lines) > a.show:
                    print("      ... %d more changed line(s)" % (len(lines) - a.show))
    if guid_changed:
        print("== .meta GUID changed:  source -> deployed")
        for rel, g1, g2 in guid_changed[:a.max]:
            print("  %s  %s -> %s" % (rel, g1, g2))
    if missing:
        print("== not deployed")
        for rel in missing[:a.max]:
            print("  " + rel)
    if a.extra:
        extra = [rel for key, rel in sorted(dst.items()) if key not in src]
        print("== deployed with no source (%d)" % len(extra))
        for rel in extra[:a.max]:
            print("  " + rel)
    return 1 if differ or missing or guid_changed else 0


if __name__ == "__main__":
    sys.exit(main())
