"""Replace one exact text in a file without changing its line endings or BOM: the anchor must match an exact count, nothing is written without --write, a backup is kept, and the result is checked against the original convention."""
import argparse
import difflib
import os
import sys
import tempfile

BOM = b"\xef\xbb\xbf"


def convention(raw):
    body = raw[3:] if raw.startswith(BOM) else raw
    crlf = body.count(b"\r\n")
    lf = body.count(b"\n") - crlf
    return {"bom": raw.startswith(BOM), "crlf": crlf, "lf": lf}


def edit(path, old, new, count, write):
    raw = open(path, "rb").read()
    conv = convention(raw)
    if conv["crlf"] and conv["lf"]:
        print("%s: mixed line endings (%d CRLF, %d LF); repair it first with tools/census.py --fix" % (path, conv["crlf"], conv["lf"]))
        return 1
    newline = "\r\n" if conv["crlf"] else "\n"
    text = raw[3:].decode("utf-8") if conv["bom"] else raw.decode("utf-8")
    norm = text.replace("\r\n", "\n")
    old_n, new_n = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
    found = norm.count(old_n)
    if found != count:
        print("%s: anchor found %d times, expected %d; nothing written" % (path, found, count))
        return 1
    result = norm.replace(old_n, new_n)
    for line in difflib.unified_diff(norm.split("\n"), result.split("\n"), path, path + " (after)", lineterm="", n=1):
        print(line)
    if not write:
        print("dry run: pass --write to apply")
        return 0
    data = (BOM if conv["bom"] else b"") + result.replace("\n", newline).encode("utf-8")
    backup = path + ".bak"
    with open(backup, "wb") as fh:
        fh.write(raw)
    with open(path, "wb") as fh:
        fh.write(data)
    after = convention(data)
    kept = after["bom"] == conv["bom"] and bool(after["crlf"]) == bool(conv["crlf"]) and not (after["crlf"] and after["lf"])
    print("written: %s line endings and BOM %s; undo: copy %s back over %s" % ("CRLF" if conv["crlf"] else "LF", "kept" if conv["bom"] else "absent", backup, path))
    return 0 if kept else 1


def selftest():
    ok = True
    with tempfile.TemporaryDirectory() as d:
        crlf = os.path.join(d, "crlf_bom.cs")
        with open(crlf, "wb") as fh:
            fh.write(BOM + b"int a = 1;\r\nint b = 2;\r\n")
        lf = os.path.join(d, "lf.cs")
        with open(lf, "wb") as fh:
            fh.write(b"int a = 1;\nint a2 = 1;\n")
        ok &= edit(crlf, "int b = 2;", "int b = 3;", 1, True) == 0
        ok &= open(crlf, "rb").read() == BOM + b"int a = 1;\r\nint b = 3;\r\n"
        ok &= edit(lf, "= 1;", "= 5;", 1, True) == 1
        ok &= open(lf, "rb").read() == b"int a = 1;\nint a2 = 1;\n"
    print("self-test %s" % ("passed" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--old", help="exact text to replace")
    ap.add_argument("--new", help="replacement text")
    ap.add_argument("--count", type=int, default=1, help="how many times the old text must appear")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.file and a.old is not None and a.new is not None):
        ap.error("give FILE, --old and --new, or --selftest")
    return edit(a.file, a.old, a.new, a.count, a.write)


if __name__ == "__main__":
    sys.exit(main())
