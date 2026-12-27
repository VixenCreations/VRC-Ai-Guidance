"""Read .unitypackage files without Unity: list entries, check asset counts against an emit list and marker strings inside named assets, print one asset, or unpack one into a new empty folder."""

import argparse
import hashlib
import json
import os
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio


class Package:
    def __init__(self, path):
        self.path = path
        self.size = os.path.getsize(path)
        self.tar = tarfile.open(path, "r:gz")
        self.paths, self.assets, self.metas = {}, {}, {}
        pending = []
        for m in self.tar.getmembers():
            guid, _, leaf = m.name.partition("/")
            if leaf == "pathname":
                pending.append((m, guid))
            elif leaf == "asset":
                self.assets[guid] = m
            elif leaf == "asset.meta":
                self.metas[guid] = m
        for m, guid in sorted(pending, key=lambda x: x[0].offset):
            self.paths[guid] = self.tar.extractfile(m).read().decode("utf-8").splitlines()[0].strip()
        self.files = {p: self.assets[g] for g, p in self.paths.items() if self.assets.get(g) is not None}
        self.folders = sorted(p for g, p in self.paths.items() if self.assets.get(g) is None)

    def find(self, suffix):
        suffix = suffix.replace("\\", "/").lstrip("/")
        return sorted(p for p in self.files if p == suffix or p.endswith("/" + suffix))

    def read_many(self, paths):
        members = sorted(((self.files[p], p) for p in set(paths)), key=lambda x: x[0].offset)
        return {p: self.tar.extractfile(m).read() for m, p in members}


def open_pkg(path):
    try:
        return Package(path)
    except (OSError, tarfile.TarError, UnicodeDecodeError, IndexError) as e:
        sys.exit("cannot read %s: %s" % (path, e))


def cmd_list(a):
    for path in vixio.expand(a.packages, [".unitypackage"]):
        pkg = open_pkg(path)
        print("== %s: %.2f MB, %d entries, %d assets, %d folders" % (
            os.path.basename(path), pkg.size / 1048576.0, len(pkg.paths), len(pkg.files), len(pkg.folders)))
        rows = [(p, pkg.files[p].size) for p in sorted(pkg.files)]
        if a.folders:
            rows += [(p, None) for p in pkg.folders]
            rows.sort()
        for p, size in rows:
            if a.filter and a.filter.lower() not in p.lower():
                continue
            print("  %10s  %s" % ("<dir>" if size is None else size, p) if a.sizes else "  " + p + ("/" if size is None else ""))
    return 0


def load_markers(a):
    marks = []
    for spec in a.marker or []:
        key, sep, text = spec.partition("=")
        if not sep or not key or not text:
            sys.exit("--marker needs PATH=TEXT, got: %s" % spec)
        marks.append((key, text))
    if a.markers:
        with open(a.markers, encoding="utf-8") as fh:
            for key, texts in json.load(fh).items():
                for text in ([texts] if isinstance(texts, str) else texts):
                    marks.append((key, text))
    return marks


def emit_list_for(a, path):
    if a.emit_list == "none":
        return None
    if a.emit_list == "auto":
        side = os.path.splitext(path)[0] + ".filelist.txt"
        return side if os.path.isfile(side) else None
    return a.emit_list


def cmd_check(a):
    marks = load_markers(a)
    bad_total = 0
    for path in vixio.expand(a.packages, [".unitypackage"]):
        pkg = open_pkg(path)
        bad = 0
        lst = emit_list_for(a, path)
        head = "== %s: %.2f MB, %d assets, %d entries" % (os.path.basename(path), pkg.size / 1048576.0, len(pkg.files), len(pkg.paths))
        if lst:
            with open(lst, encoding="utf-8-sig") as fh:
                want = {l.strip() for l in fh if l.strip() and not l.lstrip().startswith("#")}
            have = set(pkg.paths.values())
            missing, extra = sorted(want - have), sorted(have - want)
            bad += len(missing) + len(extra)
            head += ", emit-list %d (%s): missing %d, extra %d" % (len(want), os.path.basename(lst), len(missing), len(extra))
            print(head)
            for tag, items in (("missing", missing), ("extra", extra)):
                for p in items[:a.show]:
                    print("   %s %s" % (tag, p))
                if len(items) > a.show:
                    print("   %s ... %d more" % (tag, len(items) - a.show))
        else:
            print(head + ", no emit-list")
        hits = {key: pkg.find(key) for key, _ in marks}
        data = pkg.read_many([p for ps in hits.values() for p in ps])
        for key, text in marks:
            if not hits[key]:
                print("   %-48s NOT IN PACKAGE" % key)
                bad += 1
                continue
            for p in hits[key]:
                ok = text.encode("utf-8") in data[p]
                bad += not ok
                label = key if len(hits[key]) == 1 else p
                print("   %-48s %s  %s" % (label, "yes" if ok else "NO ", text))
        print("   %s" % ("OK" if not bad else "%d problem(s)" % bad))
        bad_total += bad
    return 1 if bad_total else 0


def cmd_cat(a):
    pkg = open_pkg(a.package)
    hits = pkg.find(a.asset)
    if len(hits) != 1:
        print("%d assets match %s%s" % (len(hits), a.asset, (": " + ", ".join(hits[:8])) if hits else ""))
        return 1
    sys.stdout.write(pkg.read_many(hits)[hits[0]].decode("utf-8", "replace"))
    return 0


BAD_CHARS = set('<>:"|?*') | {chr(c) for c in range(32)}
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"%s%d" % (n, i) for n in ("COM", "LPT") for i in range(1, 10)}


def safe_parts(path):
    parts = path.replace("\\", "/").split("/")
    for part in parts:
        if part in ("", ".", "..") or part != part.rstrip(". ") or set(part) & BAD_CHARS or part.split(".")[0].upper() in RESERVED:
            return None
    return parts


def cmd_extract(a):
    pkg = open_pkg(a.package)
    out = os.path.abspath(a.out)
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        sys.exit("%s exists and is not an empty folder; pick a new one" % out)
    jobs, dirs, skipped, seen = [], [], [], {}
    n_assets = n_meta = 0
    for guid, path in sorted(pkg.paths.items(), key=lambda x: x[1].lower()):
        if a.filter and a.filter.lower() not in path.lower():
            continue
        parts = safe_parts(path)
        key = "/".join(parts).lower() if parts else None
        asset = pkg.assets.get(guid)
        if parts is None:
            skipped.append((path, "unsafe path"))
            continue
        if key in seen:
            skipped.append((path, "same path as guid %s" % seen[key]))
            continue
        if asset is not None and not asset.isfile():
            skipped.append((path, "asset entry is not a regular file"))
            continue
        seen[key] = guid
        dest = os.path.join(out, *parts)
        if asset is None:
            dirs.append(dest)
        else:
            jobs.append((asset, dest))
            n_assets += 1
        meta = pkg.metas.get(guid)
        if a.meta and meta is not None and meta.isfile():
            jobs.append((meta, dest + ".meta"))
            n_meta += 1
    total = sum(m.size for m, _ in jobs)
    print("== %s -> %s: %d assets, %d folders, %d .meta, %.2f MB; skipped %d" % (
        os.path.basename(a.package), out, n_assets, len(dirs), n_meta, total / 1048576.0, len(skipped)))
    for path, why in skipped:
        print("   skipped %s: %s" % (path, why))
    if not a.write:
        print("   dry run; pass --write to unpack")
        return 1 if skipped else 0
    os.makedirs(out, exist_ok=True)
    for d in dirs:
        os.makedirs(d, exist_ok=True)
    digests, failed = {}, []
    for m, dest in sorted(jobs, key=lambda x: x[0].offset):
        data = pkg.tar.extractfile(m).read()
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "xb") as fh:
                fh.write(data)
        except OSError as e:
            failed.append((dest, str(e)))
            continue
        digests[dest] = hashlib.sha256(data).hexdigest()
    mismatched = []
    for dest, digest in digests.items():
        with open(dest, "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() != digest:
                mismatched.append(dest)
    for dest, why in failed:
        print("   FAILED %s: %s" % (dest, why))
    for dest in mismatched:
        print("   MISMATCH %s" % dest)
    print("   wrote %d files, %d verified by SHA-256" % (len(digests), len(digests) - len(mismatched)))
    print("   undo: python -c \"import shutil; shutil.rmtree(r'%s')\"" % out)
    return 1 if skipped or failed or mismatched else 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="entries of each package")
    p.add_argument("packages", nargs="+", help="packages, folders or globs; on Windows use drive paths with forward slashes, not Git Bash /c/ paths")
    p.add_argument("--filter", default="", help="only paths that contain this text (any case)")
    p.add_argument("--sizes", action="store_true", help="show each asset's size in bytes")
    p.add_argument("--folders", action="store_true", help="also list folder entries")
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("check", help="asset count against the emit-list, and marker strings in named assets")
    p.add_argument("packages", nargs="+", help="packages, folders or globs")
    p.add_argument("--emit-list", default="auto", help="file list to compare with; 'auto' (default) uses <package>.filelist.txt beside it when present; 'none' skips")
    p.add_argument("--marker", action="append", help="PATH=TEXT: the asset whose path ends with PATH must contain TEXT; repeat for more")
    p.add_argument("--markers", help="JSON file {\"path suffix\": \"text\" or [\"text\", ...]}")
    p.add_argument("--show", type=int, default=10, help="missing or extra paths shown per package")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("cat", help="print one asset as text")
    p.add_argument("package")
    p.add_argument("asset", help="path suffix that matches exactly one asset")
    p.set_defaults(func=cmd_cat)
    p = sub.add_parser("extract", help="unpack one package into a new or empty folder, laid out the way Unity imports it")
    p.add_argument("package")
    p.add_argument("--out", required=True, help="folder to unpack into; it must not exist yet, or be empty")
    p.add_argument("--filter", default="", help="only paths that contain this text (any case)")
    p.add_argument("--no-meta", dest="meta", action="store_false", help="leave out the .meta files")
    p.add_argument("--write", action="store_true", help="write the files; without it, only report what would be written")
    p.set_defaults(func=cmd_extract)
    a = ap.parse_args()
    try:
        return a.func(a)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(main())
