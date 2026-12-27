"""Write code that contains backslashes from inside a script without losing any: build the backslash from its code point, write the file in binary, then run the generated code to prove the regex survived every layer."""
import argparse
import os
import subprocess
import sys
import tempfile

BS = chr(92)
NL = chr(10)


def generated_source():
    pattern = "r'" + BS + "d+" + BS + "." + BS + "d+'"
    lines = [
        "import re",
        "PATTERN = " + pattern,
        "print(re.findall(PATTERN, 'versions 2.15 and 3.10.7'))",
    ]
    return NL.join(lines) + NL


def selftest():
    src = generated_source()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "generated.py")
        with open(path, "wb") as fh:
            fh.write(src.encode("utf-8"))
        out = subprocess.run([sys.executable, "-I", path], capture_output=True, text=True).stdout.strip()
    print("generated line: " + src.split(NL)[1])
    print("it prints: " + out)
    ok = out == "['2.15', '3.10']"
    print("self-test %s" % ("passed" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true", help="the default: generate the file, run it, check its output")
    ap.parse_args()
    sys.exit(selftest())
