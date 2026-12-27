"""Byte census of text files (CRLF, lone LF, BOM, control and banned characters), with a hash-verified repair back to a file's own line-ending convention."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="+", help="files, directories or globs")
    ap.add_argument("--ext", help="comma separated extensions when a directory is given, e.g. .cs,.shader")
    ap.add_argument("--problems", action="store_true", help="print only files with a problem")
    ap.add_argument("--banned-fail", action="store_true", help="treat banned characters as a failure")
    ap.add_argument("--fix", action="store_true", help="normalise mixed files (dry run unless --write)")
    ap.add_argument("--to", choices=["lf", "crlf"], help="target convention for --fix (default: the dominant one)")
    ap.add_argument("--like", help="take the target convention and BOM from this original or backup file")
    ap.add_argument("--all", action="store_true", help="with --fix, also rewrite files that are consistent but differ from the target")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--backup", help="copy each file here before writing")
    a = ap.parse_args()

    files = vixio.expand(a.paths, a.ext.split(",") if a.ext else None)
    if not files:
        print("no files matched")
        return 2

    like = None
    if a.like:
        ld = vixio.Doc(a.like)
        like = (ld.newline if ld.convention != "none" else "\n", ld.bom)
        print("target from %s: %s, BOM=%s" % (os.path.basename(a.like), ld.convention, ld.bom))

    bad = 0
    fixed = 0
    for path in files:
        try:
            doc = vixio.Doc(path)
        except UnicodeDecodeError:
            print("BINARY  %s" % path)
            continue
        c = doc.census
        banned = vixio.banned_counts(doc.text)
        flags = []
        if doc.convention == "mixed":
            flags.append("MIXED")
        if c["ctrl"]:
            flags.append("CTRL")
        if banned:
            flags.append("BANNED")
        failing = [f for f in flags if f != "BANNED" or a.banned_fail]
        if failing:
            bad += 1
        if flags or not a.problems:
            extra = ""
            if c["ctrl"]:
                idx = vixio.LineIndex(doc.raw.decode("utf-8", "replace"))
                extra += " ctrl@lines %s" % sorted({idx.line(p) for p in c["ctrl"][:5]})
            if banned:
                extra += " banned %s @lines %s" % (banned, vixio.banned_lines(doc.text))
            print("%-14s CRLF=%-5d LF=%-5d CR=%-3d BOM=%-3s %s%s" % (
                ",".join(flags) or "ok", c["crlf"], c["lf"], c["cr"], "yes" if doc.bom else "no", path, extra))

        if not a.fix:
            continue
        if like:
            nl, bom = like
        else:
            nl = {"lf": "\n", "crlf": "\r\n"}.get(a.to, doc.newline)
            bom = doc.bom
        current_nl = {"lf": "\n", "crlf": "\r\n"}.get(doc.convention)
        needs = doc.convention == "mixed" or (a.all and (current_nl != nl or doc.bom != bom))
        if not needs:
            continue
        out = doc.encode(doc.text, nl, bom)
        if vixio.content_hash(out) != vixio.content_hash(doc.raw):
            print("  REFUSED: content would change, not only line endings")
            bad += 1
            continue
        after = vixio.census(out)
        print("  fix -> %s BOM=%s (CRLF=%d LF=%d), content hash unchanged" % (
            "crlf" if nl == "\r\n" else "lf", bom, after["crlf"], after["lf"]))
        if a.write:
            if a.backup:
                vixio.backup(path, a.backup)
            with open(path, "wb") as fh:
                fh.write(out)
            fixed += 1

    if a.fix:
        print("%s: %d file(s) %s" % ("WRITE" if a.write else "DRY RUN", fixed, "written" if a.write else "would change, pass --write"))
    print("%d file(s), %d with problems" % (len(files), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
