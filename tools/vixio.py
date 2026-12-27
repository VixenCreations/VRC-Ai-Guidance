"""Shared byte-safe text I/O for these tools: census, convention-preserving load and save, banned characters, code stripping, bracket walking."""

import bisect
import difflib
import glob
import hashlib
import os
import re
import shutil
import sys
import time

BOM = b"\xef\xbb\xbf"
BANNED = {
    chr(0x2014): "em-dash",
    chr(0x2013): "en-dash",
    chr(0x2018): "curly quote",
    chr(0x2019): "curly quote",
    chr(0x201C): "curly quote",
    chr(0x201D): "curly quote",
}
CTRL_RX = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
TEXT_EXTS = {
    ".cs", ".shader", ".cginc", ".hlsl", ".compute", ".glsl", ".md", ".html", ".htm", ".js", ".ts",
    ".css", ".uss", ".uxml", ".json", ".py", ".ps1", ".txt", ".asmdef", ".yml", ".yaml", ".xml",
}
SKIP_DIRS = {".git", "Library", "Temp", "Logs", "obj", "node_modules", "__pycache__"}
LANG_BY_EXT = {
    ".cs": "cs", ".shader": "hlsl", ".cginc": "hlsl", ".hlsl": "hlsl", ".compute": "hlsl", ".glsl": "hlsl",
    ".js": "js", ".ts": "js", ".css": "css", ".uss": "css", ".py": "py",
}


def utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def transcript_time(path):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 262144))
            tail = fh.read()
    except OSError:
        return ""
    at = tail.rfind(b'"timestamp":"')
    if at >= 0:
        end = tail.find(b'"', at + 13)
        if end > at:
            return tail[at + 13:end].decode("ascii", "replace")
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(os.path.getmtime(path)))


def census(raw):
    crlf = raw.count(b"\r\n")
    return {
        "crlf": crlf,
        "lf": raw.count(b"\n") - crlf,
        "cr": raw.count(b"\r") - crlf,
        "bom": raw.startswith(BOM),
        "ctrl": [m.start() for m in CTRL_RX.finditer(raw)],
    }


def convention(c):
    if c["crlf"] and not c["lf"] and not c["cr"]:
        return "crlf"
    if c["lf"] and not c["crlf"] and not c["cr"]:
        return "lf"
    if not (c["crlf"] or c["lf"] or c["cr"]):
        return "none"
    return "mixed"


def dominant_newline(c):
    return "\r\n" if c["crlf"] >= c["lf"] and c["crlf"] > 0 else "\n"


def collapse(raw):
    body = raw[3:] if raw.startswith(BOM) else raw
    return body.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def content_hash(raw):
    return hashlib.sha256(collapse(raw)).hexdigest()


def banned_counts(text):
    out = {}
    for ch, name in BANNED.items():
        n = text.count(ch)
        if n:
            out[name] = out.get(name, 0) + n
    return out


def banned_lines(text, limit=5):
    hits = []
    for no, line in enumerate(text.split("\n"), 1):
        if any(ch in line for ch in BANNED):
            hits.append(no)
            if len(hits) >= limit:
                break
    return hits


class Doc:
    def __init__(self, path):
        self.path = path
        self.raw = open(path, "rb").read()
        self.census = census(self.raw)
        self.bom = self.census["bom"]
        self.convention = convention(self.census)
        self.newline = dominant_newline(self.census)
        self.text = collapse(self.raw).decode("utf-8")

    def encode(self, text, newline=None, bom=None):
        nl = self.newline if newline is None else newline
        body = text.replace("\n", nl).encode("utf-8")
        keep = self.bom if bom is None else bom
        return (BOM + body) if keep else body

    def save(self, text, backup_root=None, newline=None, bom=None):
        if backup_root:
            backup(self.path, backup_root)
        data = self.encode(text, newline, bom)
        with open(self.path, "wb") as fh:
            fh.write(data)
        return data


def backup(path, root):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rel = os.path.abspath(path).replace(":", "")
    dest = os.path.join(root, stamp, rel.lstrip("\\/"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def expand(items, exts=None):
    exts = {e.lower() for e in exts} if exts else TEXT_EXTS
    out = []
    for item in items:
        matches = glob.glob(item, recursive=True) if any(c in item for c in "*?[") else [item]
        if not any(os.path.exists(m) for m in matches):
            print("no match: %s" % item, file=sys.stderr)
        for m in matches:
            if os.path.isdir(m):
                for dp, dns, fns in os.walk(m):
                    dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")]
                    for fn in sorted(fns):
                        if os.path.splitext(fn)[1].lower() in exts:
                            out.append(os.path.join(dp, fn))
            elif os.path.isfile(m):
                out.append(m)
    seen = set()
    uniq = []
    for p in out:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


def udiff(old, new, name, context=2, limit=None):
    lines = list(difflib.unified_diff(old.split("\n"), new.split("\n"), name, name, n=context, lineterm=""))
    if limit and len(lines) > limit:
        lines = lines[:limit] + ["... %d more diff lines" % (len(lines) - limit)]
    return "\n".join(lines)


class LineIndex:
    def __init__(self, text):
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, pos):
        return bisect.bisect_right(self.starts, pos)


def lang_of(path):
    return LANG_BY_EXT.get(os.path.splitext(path)[1].lower(), "c")


def strip_code(text, lang="c", keep_comments=False):
    out = list(text)
    n = len(text)
    i = 0

    def blank(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = text[i]
        nx = text[i + 1] if i + 1 < n else ""
        if (c == "/" and nx == "/" and lang not in ("css", "py")) or (c == "#" and lang == "py"):
            j = text.find("\n", i)
            j = n if j < 0 else j
            if not keep_comments:
                blank(i, j)
            i = j
            continue
        if lang == "py" and text[i:i + 3] in ('"""', "'''"):
            j = text.find(text[i:i + 3], i + 3)
            j = n if j < 0 else j + 3
            blank(i, j)
            i = j
            continue
        if c == "/" and nx == "*" and lang != "py":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            if not keep_comments:
                blank(i, j)
            i = j
            continue
        if lang == "cs" and c in "@$" and (nx == '"' or (nx in "@$" and i + 2 < n and text[i + 2] == '"')):
            start = i
            verbatim = "@" in text[i:i + 2]
            i = i + (2 if nx in "@$" else 1) + 1
            while i < n:
                if text[i] == '"':
                    if verbatim and i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                if not verbatim and text[i] == "\\":
                    i += 2
                    continue
                i += 1
            blank(start, i)
            continue
        if lang == "cs" and text.startswith('"""', i):
            j = text.find('"""', i + 3)
            j = n if j < 0 else j + 3
            blank(i, j)
            i = j
            continue
        quotes = '"'
        if lang in ("cs", "js", "c", "css", "py"):
            quotes += "'"
        if lang == "js":
            quotes += "`"
        if c in quotes:
            start = i
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == c:
                    i += 1
                    break
                if text[i] == "\n" and c != "`":
                    break
                i += 1
            blank(start, i)
            continue
        i += 1
    return "".join(out)


PAIRS = {"}": "{", ")": "(", "]": "["}


def bracket_walk(stripped):
    idx = LineIndex(stripped)
    stack = []
    mismatches = []
    stray = []
    for m in re.finditer(r"[{}()\[\]]", stripped):
        ch = m.group(0)
        if ch in "{([":
            stack.append((ch, m.start()))
            continue
        if not stack:
            stray.append((ch, idx.line(m.start())))
            continue
        top, pos = stack[-1]
        if top == PAIRS[ch]:
            stack.pop()
        else:
            mismatches.append((top, idx.line(pos), ch, idx.line(m.start())))
            stack.pop()
    return {
        "unclosed": [(ch, idx.line(pos)) for ch, pos in stack],
        "stray": stray,
        "mismatched": mismatches,
        "depth": {o: stripped.count(o) - stripped.count(c) for o, c in (("{", "}"), ("(", ")"), ("[", "]"))},
    }


PP_OPEN = re.compile(r"^\s*#\s*(if|ifdef|ifndef)\b(.*)$")
PP_MID = re.compile(r"^\s*#\s*(else|elif)\b")
PP_END = re.compile(r"^\s*#\s*endif\b")


def preprocessor_stack(text, upto_line=None):
    stack = []
    problems = []
    for no, line in enumerate(text.split("\n"), 1):
        if upto_line is not None and no >= upto_line:
            break
        m = PP_OPEN.match(line)
        if m:
            stack.append((no, line.strip()))
            continue
        if PP_MID.match(line):
            if not stack:
                problems.append("line %d: #else or #elif with no open #if" % no)
            continue
        if PP_END.match(line):
            if stack:
                stack.pop()
            else:
                problems.append("line %d: #endif with no open #if" % no)
    return stack, problems


def find_block(text, stripped, open_pos):
    depth = 0
    for k in range(open_pos, len(stripped)):
        ch = stripped[k]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return open_pos, k
    return open_pos, len(text)
