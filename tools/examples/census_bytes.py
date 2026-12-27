"""Count line endings, BOM, control characters and banned typography from the bytes of each file, the check that replaces grep for an invisible character, with a self-test that shows why the grep form gives a false pass."""
import argparse
import subprocess
import sys
import tempfile
import os

BOM = b"\xef\xbb\xbf"
BANNED = {chr(0x2014): "em-dash", chr(0x2013): "en-dash", chr(0x2018): "curly quote", chr(0x2019): "curly quote", chr(0x201C): "curly quote", chr(0x201D): "curly quote"}


def census(raw):
    body = raw[3:] if raw.startswith(BOM) else raw
    crlf = body.count(b"\r\n")
    lone_lf = body.count(b"\n") - crlf
    lone_cr = body.count(b"\r") - crlf
    control = sum(1 for b in body if b < 32 and b not in (9, 10, 13))
    text = body.decode("utf-8", "replace")
    banned = {}
    for ch, name in BANNED.items():
        if ch in text:
            banned[name] = banned.get(name, 0) + text.count(ch)
    return {"bom": raw.startswith(BOM), "crlf": crlf, "lf": lone_lf, "cr": lone_cr, "control": control, "banned": banned}


def report(path, c):
    kind = "mixed" if c["crlf"] and c["lf"] else ("crlf" if c["crlf"] else "lf")
    flags = []
    if kind == "mixed":
        flags.append("MIXED")
    if c["cr"] or c["control"]:
        flags.append("CONTROL")
    if c["banned"]:
        flags.append("BANNED %s" % c["banned"])
    print("%-8s %-5s BOM=%-3s CRLF=%-5d LF=%-5d %s" % ("ok" if not flags else "PROBLEM", kind, "yes" if c["bom"] else "no", c["crlf"], c["lf"], path + ("  " + " ".join(flags) if flags else "")))
    return not flags


def selftest():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "pure_lf.txt")
        with open(p, "wb") as fh:
            fh.write(b"one\ntwo\nthree\n")
        c = census(open(p, "rb").read())
        ok = c["crlf"] == 0 and c["lf"] == 3
        print("byte census of a pure LF file: CRLF=%d LF=%d (correct)" % (c["crlf"], c["lf"]))
        try:
            r = subprocess.run(["grep", "-c", "$", p], capture_output=True, text=True)
            print("through an agent's shell the carriage-return escape degrades to '$'; grep -c '$' reports %s of 3 lines, so a pure LF file reads as all CRLF" % r.stdout.strip())
        except FileNotFoundError:
            print("grep is not installed here; the false pass is shown in guidance/engineering/practice.md")
    print("self-test %s" % ("passed" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bad = 0
    for f in a.files:
        bad += not report(f, census(open(f, "rb").read()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
