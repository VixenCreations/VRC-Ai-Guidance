"""Add a tooltip to shader properties that have none, merging into whatever Thry options the control already carries."""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

PROP = re.compile(r'^(\s*)((?:\[[^\]]*\]\s*)*)([A-Za-z_]\w*)(\s*\(\s*")([^"]*)("\s*,\s*\w+.*)$')


def add_tooltip(display, tip):
    """Return the display string with tooltip:'' '' merged into its --{...} options."""
    if "tooltip:" in display:
        return None
    if "--{" in display:
        head, _sep, opts = display.partition("--{")
        if not opts.rstrip().endswith("}"):
            return None
        body = opts.rstrip()[:-1].rstrip()
        joiner = "," if body else ""
        return "%s--{%s%stooltip:''%s''}" % (head, body, joiner, tip)
    return "%s--{tooltip:''%s''}" % (display, tip)


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+", help="shader files, folders or globs; on Windows use drive paths with forward slashes, not Git Bash /c/ paths")
    ap.add_argument("--table", required=True, help="JSON: {\"_Prop\": \"tooltip\", ...}")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--backup", default="", help="backup root: each file is copied byte for byte under a timestamped folder before it is written")
    ap.add_argument("--diff-lines", type=int, default=60, help="dry run: diff lines shown per file")
    args = ap.parse_args()

    with open(args.table, encoding="utf-8") as fh:
        table = json.load(fh)
    for name, tip in table.items():
        if vixio.banned_counts(tip):
            print("REFUSED %s: tooltip carries %s" % (name, vixio.banned_counts(tip)))
            return 1
        if "''" in tip or '"' in tip:
            print("REFUSED %s: tooltip carries a quote the parser will cut on" % name)
            return 1

    paths = vixio.expand(args.files, [".shader"])
    if not paths:
        return 1

    total = 0
    changed_files = 0
    for path in paths:
        try:
            doc = vixio.Doc(path)
        except UnicodeDecodeError:
            print("  %-34s SKIPPED: not UTF-8" % os.path.basename(path))
            continue
        lines = doc.text.split("\n")
        out = list(lines)
        hits = 0
        for i, ln in enumerate(lines):
            m = PROP.match(ln)
            if not m:
                continue
            name, display = m.group(3), m.group(5)
            if name not in table:
                continue
            new_display = add_tooltip(display, table[name])
            if new_display is None:
                continue
            out[i] = "%s%s%s%s%s%s" % (m.group(1), m.group(2), name, m.group(4),
                                       new_display, m.group(6))
            hits += 1
        if not hits:
            print("  %-34s no change" % os.path.basename(path))
            continue
        total += hits
        changed_files += 1
        new_text = "\n".join(out)
        target = "crlf" if doc.newline == "\r\n" else "lf"
        note = "  (MIXED line endings: written as %s throughout)" % target.upper() if doc.convention == "mixed" else ""
        print("  %-34s %d tooltip(s)%s" % (os.path.basename(path), hits, note))
        if not args.write:
            print(vixio.udiff(doc.text, new_text, os.path.basename(path), 0, args.diff_lines))
            continue
        doc.save(new_text, args.backup or None)
        after = vixio.Doc(path)
        if after.text != new_text or after.bom != doc.bom or after.convention not in (target, "none"):
            with open(path, "wb") as fh:
                fh.write(doc.raw)
            print("    VERIFY FAILED (text, BOM or line endings); original bytes restored")
            return 1

    print()
    print("%d tooltip(s) across %d file(s)%s"
          % (total, changed_files, "" if args.write else "  DRY RUN, pass --write"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
