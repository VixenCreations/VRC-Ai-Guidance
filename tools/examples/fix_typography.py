"""Template for a safe batch fix, shown on banned typography: find em-dashes, spaced en-dashes and curly quotes in text files, print every change, write only with --write, keep each file's line endings and BOM, back up first, print the undo, and prove the finder on a planted file before trusting it."""
import argparse
import os
import re
import shutil
import sys
import tempfile

EM, EN = chr(0x2014), chr(0x2013)
QUOTES = {chr(0x2018): "'", chr(0x2019): "'", chr(0x201C): '"', chr(0x201D): '"'}
EXTS = (".md", ".txt", ".html", ".cs", ".py")


def fix_text(text):
    count = 0
    out, n = re.subn(r"[ \t]*" + EM + r"[ \t]*", ", ", text)
    count += n
    out, n = re.subn(r" " + EN + r" ", " - ", out)
    count += n
    for ch, rep in QUOTES.items():
        count += out.count(ch)
        out = out.replace(ch, rep)
    return out, count


def files_in(paths):
    for p in paths:
        if os.path.isdir(p):
            for dp, dns, fns in os.walk(p):
                dns[:] = [x for x in dns if x != ".git"]
                for f in sorted(fns):
                    if f.endswith(EXTS):
                        yield os.path.join(dp, f)
        else:
            yield p


def run(paths, write, backup_dir):
    total = changed = 0
    for path in files_in(paths):
        raw = open(path, "rb").read()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
        new, n = fix_text(text)
        if not n:
            continue
        changed += 1
        total += n
        for i, (a, b) in enumerate(zip(text.split("\n"), new.split("\n")), 1):
            if a != b:
                print("%s:%d\n  - %s\n  + %s" % (path, i, a.strip()[:160], b.strip()[:160]))
        if write:
            os.makedirs(backup_dir, exist_ok=True)
            shutil.copy2(path, os.path.join(backup_dir, os.path.basename(path) + ".bak"))
            with open(path, "wb") as fh:
                fh.write((b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
    print("%d change(s) in %d file(s)%s" % (total, changed, "" if write else "; dry run, pass --write to apply"))
    if write and changed:
        print("undo: copy each file in %s back over its original" % backup_dir)
    return total


def selftest():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "planted.md")
        planted = "It works " + EM + " mostly.\r\nPages 3 " + EN + " 5, " + chr(0x201C) + "quoted" + chr(0x201D) + ".\r\n"
        with open(p, "wb") as fh:
            fh.write(planted.encode("utf-8"))
        found = run([p], True, os.path.join(d, "backup"))
        after = open(p, "rb").read()
        ok = found == 4 and after == b"It works, mostly.\r\nPages 3 - 5, \"quoted\".\r\n"
    print("self-test %s (the finder must catch all 4 planted marks and keep CRLF)" % ("passed" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--backup", default="typography-backup", help="folder for the backups")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    run(a.paths, a.write, a.backup)
    return 0


if __name__ == "__main__":
    sys.exit(main())
