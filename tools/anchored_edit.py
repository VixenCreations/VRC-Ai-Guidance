"""Apply anchored text edits across many files byte-safely: every anchor must match an exact count, each file keeps its own line endings and BOM, dry-run diff first, all-or-nothing write."""

import argparse
import glob
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

OPS = ("replace", "insert_before", "insert_after", "delete", "append", "prepend", "regex")
NEEDS_WITH = ("replace", "insert_before", "insert_after", "regex")
LINE_OPS = ("replace", "insert_before", "insert_after", "delete")
MARK = "@@@ "


def line_spots(text, anchor):
    out, i = [], text.find(anchor)
    while i != -1:
        end = i + len(anchor)
        if (i == 0 or text[i - 1] == "\n") and (end == len(text) or text[end] == "\n"):
            out.append(i)
            i = text.find(anchor, end)
        else:
            i = text.find(anchor, i + 1)
    return out


def parse_patch(path, root=None, inline=False):
    base = os.path.abspath(root) if root else os.path.dirname(os.path.abspath(path))
    lines = vixio.Doc(path).text.split("\n")
    edits, problems, cur, part = [], [], None, None

    def close():
        if cur is None:
            return
        for key in ("anchor", "text"):
            if key in cur:
                body = cur[key]
                while body and not body[-1].strip():
                    body.pop()
                cur[key] = "\n".join(body)
        if cur["op"] in NEEDS_WITH and "text" not in cur:
            problems.append("%s: %s needs a '@@@ with' block" % (cur["name"], cur["op"]))
        if not (cur.pop("inline", False) or inline) and cur["op"] in LINE_OPS:
            cur["lines"] = True
        if cur["op"] == "prepend" and cur.get("text"):
            cur["text"] += "\n"
        edits.append(cur)

    for n, line in enumerate(lines, 1):
        if line.startswith(MARK) or line.strip() == "@@@ end":
            words = line[len(MARK):].strip().split(" ")
            head = words[0]
            if head == "end":
                close()
                cur = part = None
                continue
            if head == "with":
                if cur is None or cur["op"] not in NEEDS_WITH or "text" in cur:
                    problems.append("patch line %d: '@@@ with' only follows replace, insert_before, insert_after or regex, once" % n)
                    continue
                cur["text"], part = [], "text"
                continue
            close()
            cur = part = None
            if head not in OPS:
                problems.append("patch line %d: unknown op %r; use one of %s, with or end" % (n, head, ", ".join(OPS)))
                continue
            rest = words[1:]
            edit = {"op": head, "name": "patch line %d" % n}
            while rest and (rest[0] in ("all", "optional", "inline") or re.fullmatch(r"count=\d+", rest[0])):
                w = rest.pop(0)
                if w.startswith("count="):
                    edit["count"] = int(w[6:])
                else:
                    edit[w] = True
            target = " ".join(rest).strip()
            if not target:
                problems.append("patch line %d: %s names no file" % (n, head))
                continue
            edit["files"] = [target if os.path.isabs(target) else os.path.join(base, target)]
            part = "text" if head in ("append", "prepend") else "anchor"
            edit[part] = []
            cur = edit
            continue
        if cur is None:
            if line.strip():
                problems.append("patch line %d: text outside an edit block" % n)
            continue
        cur[part].append(line)
    close()
    return {"edits": edits}, problems


def load_field(edit, key, base):
    if key in edit:
        return edit[key]
    fkey = key + "_file"
    if fkey in edit:
        p = edit[fkey]
        if not os.path.isabs(p):
            p = os.path.join(base, p)
        return vixio.collapse(open(p, "rb").read()).decode("utf-8")
    return None


def apply_edit(text, edit, label):
    op = edit["op"]
    anchor = edit.get("anchor")
    new = edit.get("text") or ""
    want = edit.get("count", 1)
    every = edit.get("all", False)

    if edit.get("unless") and edit["unless"] in text:
        return text, "skip (unless-marker present)"

    if op == "append":
        body = text if text.endswith("\n") or not text else text + "\n"
        sep = edit.get("separator", "\n")
        if body and not body.endswith("\n\n") and sep:
            body += sep
        return body + (new if new.endswith("\n") else new + "\n"), "appended %d chars" % len(new)
    if op == "prepend":
        return new + text, "prepended %d chars" % len(new)

    if anchor is None or (edit.get("lines") and not anchor):
        raise ValueError("%s: op %s needs an anchor" % (label, op))

    if edit.get("lines") and op in LINE_OPS:
        spots = line_spots(text, anchor)
        found = len(spots)
        if found == 0 and edit.get("optional"):
            return text, "skip (anchor absent, optional)"
        if every:
            if found < 1:
                raise ValueError("%s: anchor lines not found (whole lines; add 'inline' for part of a line)" % label)
        elif found != want:
            raise ValueError("%s: anchor lines matched %d time(s), expected %d (whole lines; add 'inline' for part of a line)" % (label, found, want))
        for start in reversed(spots):
            end = start + len(anchor)
            if op == "replace":
                text = text[:start] + new + text[end:]
            elif op == "insert_after":
                text = text[:end] + "\n" + new + text[end:]
            elif op == "insert_before":
                text = text[:start] + new + "\n" + text[start:]
            else:
                if end < len(text):
                    end += 1
                elif start > 0:
                    start -= 1
                text = text[:start] + text[end:]
        return text, "%s %d whole-line match(es)" % (op, found)

    if op == "regex":
        rx = re.compile(anchor, re.M)
        found = len(rx.findall(text))
    else:
        found = text.count(anchor)

    if found == 0 and edit.get("optional"):
        return text, "skip (anchor absent, optional)"
    if every:
        if found < 1:
            raise ValueError("%s: anchor not found" % label)
    elif found != want:
        raise ValueError("%s: anchor matched %d time(s), expected %d" % (label, found, want))

    limit = 0 if every else want
    if op == "regex":
        return rx.sub(new, text, count=limit), "regex %d match(es)" % found
    if op == "replace":
        repl = new
    elif op == "insert_before":
        repl = new + anchor
    elif op == "insert_after":
        repl = anchor + new
    elif op == "delete":
        repl = ""
    else:
        raise ValueError("%s: unknown op %s" % (label, op))
    return text.replace(anchor, repl, -1 if every else want), "%s %d match(es)" % (op, found)


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", nargs="?", help="JSON spec file: {backup?, edits:[{files, op, anchor|anchor_file, text|text_file, count?, all?, unless?, optional?}]}")
    ap.add_argument("--patch", help="plain-text patch file: '@@@ append PATH', '@@@ replace [count=N|all] [optional] PATH' then '@@@ with', and so on; text is inline, no escaping")
    ap.add_argument("--files", nargs="+", help="single-edit mode: target files or globs")
    ap.add_argument("--op", choices=OPS, default="replace")
    ap.add_argument("--anchor")
    ap.add_argument("--anchor-file")
    ap.add_argument("--text")
    ap.add_argument("--text-file")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--unless")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--backup", help="backup root; overrides the spec's backup")
    ap.add_argument("--allow-banned", action="store_true", help="permit em-dashes, en-dashes and curly quotes in inserted text")
    ap.add_argument("--diff-lines", type=int, default=120)
    ap.add_argument("--no-diff", action="store_true")
    ap.add_argument("--root", help="resolve relative target paths against this folder: a patch's paths (default: the patch file's folder) and a spec's or --files' paths (default: the current folder)")
    ap.add_argument("--inline", action="store_true", help="with --patch: every anchor may match part of a line, as if each block said 'inline'")
    a = ap.parse_args()
    if a.root and not os.path.isdir(a.root):
        print("no such --root folder: %s" % a.root)
        return 1
    if a.inline and not a.patch:
        ap.error("--inline applies to --patch only; a JSON spec or --files edit already matches part of a line")

    base = os.getcwd()
    if a.patch:
        if a.spec or a.files:
            ap.error("--patch replaces a spec file and --files; pass only one")
        if not os.path.isfile(a.patch):
            print("no such patch file: %s" % a.patch)
            return 1
        spec, bad = parse_patch(a.patch, a.root, a.inline)
        if bad or not spec["edits"]:
            print("PATCH PROBLEMS, nothing written:")
            for p in bad or ["the patch holds no '@@@ OP PATH' block"]:
                print("  - " + p)
            return 1
    elif a.spec:
        base = os.path.dirname(os.path.abspath(a.spec))
        try:
            spec = json.load(io.open(a.spec, encoding="utf-8"))
        except ValueError as e:
            print("spec is not valid JSON (%s); write it with the Write tool, not through the shell" % e)
            return 1
    elif a.files:
        spec = {"edits": [{k: v for k, v in {
            "files": a.files, "op": a.op, "anchor": a.anchor, "anchor_file": a.anchor_file,
            "text": a.text, "text_file": a.text_file, "count": a.count, "all": a.all, "unless": a.unless,
        }.items() if v not in (None, False)}]}
        base = os.getcwd()
    else:
        ap.error("pass a spec file or --files")

    backup_root = a.backup or spec.get("backup")
    docs = {}
    texts = {}
    order = []
    problems = []

    for n, edit in enumerate(spec["edits"], 1):
        label = edit.get("name") or "edit %d" % n
        if edit.get("op") not in OPS:
            problems.append("%s: op must be one of %s" % (label, ", ".join(OPS)))
            continue
        edit = dict(edit)
        edit["anchor"] = load_field(edit, "anchor", base)
        edit["text"] = load_field(edit, "text", base)
        if edit["text"] and not a.allow_banned and vixio.banned_counts(edit["text"]):
            problems.append("%s: inserted text contains %s" % (label, vixio.banned_counts(edit["text"])))
            continue
        files = []
        for pattern in (edit["files"] if isinstance(edit["files"], list) else [edit["files"]]):
            if a.root and not os.path.isabs(pattern):
                pattern = os.path.join(a.root, pattern)
            if any(c in pattern for c in "*?["):
                hits = sorted(p for p in glob.glob(pattern, recursive=True) if os.path.isfile(p))
            else:
                hits = [pattern] if os.path.isfile(pattern) else []
            if not hits:
                problems.append("%s: no file matched %s" % (label, pattern))
            files.extend(hits)
        for path in files:
            key = os.path.normcase(os.path.abspath(path))
            if key not in docs:
                docs[key] = vixio.Doc(path)
                texts[key] = docs[key].text
                order.append(key)
            try:
                texts[key], note = apply_edit(texts[key], edit, label)
                print("  %-28s %-40s %s" % (label[:28], os.path.basename(path)[:40], note))
            except ValueError as e:
                problems.append("%s [%s]" % (e, os.path.basename(path)))

    if problems:
        print("\nPROBLEMS, nothing written:")
        for p in problems:
            print("  - " + p)
        return 1

    changed = [k for k in order if texts[k] != docs[k].text]
    for k in changed:
        d = docs[k]
        if not a.no_diff:
            print()
            print(vixio.udiff(d.text, texts[k], os.path.basename(d.path), limit=a.diff_lines))
        if d.convention == "mixed":
            print("  note: %s was MIXED; it will be written as %s throughout" % (
                os.path.basename(d.path), "CRLF" if d.newline == "\r\n" else "LF"))

    print("\n%d file(s) touched, %d changed" % (len(order), len(changed)))
    if not a.write:
        print("DRY RUN, pass --write to apply")
        return 0

    fail = 0
    for k in changed:
        d = docs[k]
        before_banned = sum(vixio.banned_counts(d.text).values())
        d.save(texts[k], backup_root)
        after = vixio.Doc(d.path)
        checks = []
        if after.convention == "mixed":
            checks.append("line endings are mixed after write")
        if d.convention in ("lf", "crlf") and after.convention not in (d.convention, "none"):
            checks.append("convention changed %s -> %s" % (d.convention, after.convention))
        if after.bom != d.bom:
            checks.append("BOM changed")
        if len(after.census["ctrl"]) > len(d.census["ctrl"]):
            checks.append("control characters introduced")
        if sum(vixio.banned_counts(after.text).values()) > before_banned and not a.allow_banned:
            checks.append("banned characters introduced")
        status = "FAIL " + "; ".join(checks) if checks else "ok"
        fail += bool(checks)
        print("  written %-44s %s %s" % (os.path.basename(d.path)[:44], after.convention, status))
    if backup_root:
        print("backups under " + backup_root)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
