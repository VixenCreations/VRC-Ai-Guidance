"""VRChat SDK versions and API checks from the VCC cache: newest release, installed copies, version diffs, DLL name scans, type fields read from .NET metadata, and a verified refresh of the source library copies."""

import argparse
import difflib
import glob
import hashlib
import json
import os
import re
import struct
import sys
import time
import zipfile

REPOS = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser(os.path.join("~", "AppData", "Local"))), "VRChatCreatorCompanion", "Repos")
PACKAGES = ("com.vrchat.base", "com.vrchat.avatars", "com.vrchat.worlds")
PKG_ID = re.compile(r"[a-z][a-z0-9_-]*(\.[a-z0-9_-]+){2,}")
PKG_HELP = "package ids; any word after them that is not a lower-case dotted id goes back to the names or versions"
PROJECT = None
LIBRARY = None


def vkey(v):
    m = re.match(r"(\d+)\.(\d+)\.(\d+)(?:-([A-Za-z]+)\.?(\d*))?", v)
    if not m:
        return (0, 0, 0, 0, "", 0)
    a, b, c, label, num = m.groups()
    return (int(a), int(b), int(c), 0 if label else 1, label or "", int(num or 0))


def cached(pkg):
    out = {}
    for z in glob.glob(os.path.join(REPOS, pkg, "*.zip")):
        name = os.path.basename(z)[:-4]
        i = name.find(pkg + "-")
        if i >= 0:
            out[name[i + len(pkg) + 1:]] = z
    return out


def zip_for(pkg, ver):
    z = cached(pkg).get(ver)
    if not z:
        sys.exit(f"no cached zip for {pkg} {ver} in {REPOS}")
    return z


def pkg_version(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh).get("version", "?")
    except (OSError, ValueError):
        return "-"


def cmd_versions(a):
    listing = {}
    path = os.path.join(REPOS, "vrc-official.json")
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        listing = d.get("packages") or d.get("repo", {}).get("packages") or {}
        print(f"listing  {path} (modified {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(path)))})")
    except (OSError, ValueError) as e:
        print(f"listing  unreadable: {e}")
    print(f"{'package':<20} {'newest':<16} {'newest stable':<14} {'cached newest':<16} {'project':<16} library")
    for pkg in PACKAGES:
        vs = sorted(listing.get(pkg, {}).get("versions", {}), key=vkey)
        stable = [v for v in vs if "-" not in v]
        cv = sorted(cached(pkg), key=vkey)
        print(f"{pkg:<20} {(vs or ['-'])[-1]:<16} {(stable or ['-'])[-1]:<14} {(cv or ['-'])[-1]:<16} "
              f"{(pkg_version(os.path.join(a.project, 'Packages', pkg, 'package.json')) if a.project else '-'):<16} "
              f"{(pkg_version(os.path.join(a.library, pkg, 'package.json')) if a.library else '-')}")
    return 0


def cmd_scan(a):
    names = [n.encode("utf-8") for n in a.names]
    for pkg in a.packages:
        vs = sorted(cached(pkg), key=vkey)[-a.last:]
        for v in vs:
            hits = {n: [] for n in names}
            with zipfile.ZipFile(cached(pkg)[v]) as zf:
                for info in zf.infolist():
                    low = info.filename.lower()
                    if not (low.endswith(".dll") or low.endswith(".cs") or low.endswith(".cginc") or low.endswith(".hlsl")):
                        continue
                    data = zf.read(info)
                    for n in names:
                        if n in data:
                            hits[n].append(os.path.basename(info.filename))
            cells = "  ".join(f"{n.decode()}={','.join(h[:2]) if h else '-'}" for n, h in hits.items())
            print(f"{pkg:<20} {v:<16} {cells}")
    return 0


def cmd_diff(a):
    for pkg in a.packages:
        za, zb = zipfile.ZipFile(zip_for(pkg, a.old)), zipfile.ZipFile(zip_for(pkg, a.new))
        ha = {i.filename: hashlib.md5(za.read(i)).hexdigest() for i in za.infolist() if not i.is_dir()}
        hb = {i.filename: hashlib.md5(zb.read(i)).hexdigest() for i in zb.infolist() if not i.is_dir()}
        real = lambda s: sorted(f for f in s if not f.endswith(".meta"))
        changed = real(f for f in ha if f in hb and ha[f] != hb[f])
        print(f"== {pkg} {a.old} -> {a.new}: {len(real(set(hb) - set(ha)))} added, {len(real(set(ha) - set(hb)))} removed, {len(changed)} changed")
        for tag, items in (("+", real(set(hb) - set(ha))), ("-", real(set(ha) - set(hb))), ("~", changed)):
            for f in items:
                print(f"   {tag} {f}")
        for f in sorted(set(ha) | set(hb)):
            if not any(f.endswith(s) for s in a.show):
                continue
            if ha.get(f) == hb.get(f):
                print(f"   {f}: identical")
                continue
            if f.lower().endswith(".dll"):
                print(f"   {f}: binary, changed (use: fields TYPE --version {a.new})")
                continue
            x = za.read(f).decode("utf-8", "replace").splitlines() if f in ha else []
            y = zb.read(f).decode("utf-8", "replace").splitlines() if f in hb else []
            print("\n".join(difflib.unified_diff(x, y, f"{a.old}/{f}", f"{a.new}/{f}", lineterm="", n=1)))
    return 0


def metadata_types(pe):
    lfanew = struct.unpack_from("<I", pe, 0x3C)[0]
    if pe[lfanew:lfanew + 4] != b"PE\0\0":
        raise ValueError("not a PE file")
    nsec, optsize = struct.unpack_from("<H", pe, lfanew + 6)[0], struct.unpack_from("<H", pe, lfanew + 20)[0]
    opt = lfanew + 24
    dd = opt + (96 if struct.unpack_from("<H", pe, opt)[0] == 0x10B else 112)
    clr_rva = struct.unpack_from("<I", pe, dd + 14 * 8)[0]
    secs = [struct.unpack_from("<IIII", pe, opt + optsize + i * 40 + 8) for i in range(nsec)]

    def off(rva):
        for vsize, va, rawsize, raw in secs:
            if va <= rva < va + max(vsize, rawsize):
                return rva - va + raw
        raise ValueError(f"rva {rva:#x} outside every section")

    if not clr_rva:
        raise ValueError("no CLR header: not a .NET assembly")
    md = off(struct.unpack_from("<I", pe, off(clr_rva) + 8)[0])
    if struct.unpack_from("<I", pe, md)[0] != 0x424A5342:
        raise ValueError("metadata signature missing")
    vlen = struct.unpack_from("<I", pe, md + 12)[0]
    p = md + 16 + vlen
    nstreams = struct.unpack_from("<H", pe, p + 2)[0]
    p += 4
    streams = {}
    for _ in range(nstreams):
        so, size = struct.unpack_from("<II", pe, p)
        end = pe.index(b"\0", p + 8)
        streams[pe[p + 8:end].decode()] = md + so
        p = (end + 4) & ~3
    if "#~" not in streams:
        raise ValueError("uncompressed metadata (#-) is not supported")
    t, strings = streams["#~"], streams["#Strings"]
    heaps = pe[t + 6]
    valid = struct.unpack_from("<Q", pe, t + 8)[0]
    rows, q = [0] * 64, t + 24
    for i in range(64):
        if valid >> i & 1:
            rows[i] = struct.unpack_from("<I", pe, q)[0]
            q += 4
    if heaps & 0x40:
        q += 4
    if rows[3]:
        raise ValueError("FieldPtr table present: not supported")
    s, g, b = (4 if heaps & 1 else 2), (4 if heaps & 2 else 2), (4 if heaps & 4 else 2)
    idx = lambda tb: 4 if rows[tb] >= 65536 else 2
    coded = lambda tbs, bits: 2 if max(rows[x] for x in tbs) < (1 << (16 - bits)) else 4
    module_sz = 2 + s + 3 * g
    typeref_sz = coded((0x00, 0x1A, 0x23, 0x01), 2) + 2 * s
    ext = coded((0x02, 0x01, 0x1B), 2)
    typedef_sz = 4 + 2 * s + ext + idx(0x04) + idx(0x06)
    field_sz = 2 + s + b
    td0 = q + rows[0] * module_sz + rows[1] * typeref_sz
    f0 = td0 + rows[2] * typedef_sz
    rd = lambda o, n: struct.unpack_from("<I" if n == 4 else "<H", pe, o)[0]
    string = lambda o: pe[strings + o:pe.index(b"\0", strings + o)].decode("utf-8", "replace")

    defs = []
    for i in range(rows[2]):
        r = td0 + i * typedef_sz
        name, ns = string(rd(r + 4, s)), string(rd(r + 4 + s, s))
        flist = rd(r + 4 + 2 * s + ext, idx(0x04))
        defs.append((ns, name, flist))
    out = []
    for i, (ns, name, flist) in enumerate(defs):
        last = defs[i + 1][2] if i + 1 < len(defs) else rows[4] + 1
        fields = []
        for fi in range(flist, last):
            r = f0 + (fi - 1) * field_sz
            fields.append((rd(r, 2), string(rd(r + 2, s))))
        out.append((ns, name, fields))
    return out


ACCESS = {1: "private", 2: "famandassem", 3: "internal", 4: "protected", 5: "faminternal", 6: "public"}


def describe(flags):
    tags = [ACCESS.get(flags & 7, "compiler")]
    if flags & 0x10:
        tags.append("static")
    if flags & 0x40:
        tags.append("const")
    elif flags & 0x20:
        tags.append("readonly")
    if flags & 0x80:
        tags.append("nonserialized")
    serial = (flags & 7) == 6 and not flags & (0x10 | 0x40 | 0x80 | 0x400)
    return ("S " if serial else "  ") + " ".join(tags)


def cmd_fields(a):
    pkg = a.package
    with zipfile.ZipFile(zip_for(pkg, a.version)) as zf:
        dlls = [i for i in zf.infolist() if i.filename.lower().endswith(".dll") and (not a.dll or os.path.basename(i.filename).lower() == a.dll.lower())]
        found = 0
        for info in dlls:
            try:
                types = metadata_types(zf.read(info))
            except (ValueError, struct.error) as e:
                if a.dll:
                    print(f"{info.filename}: {e}")
                continue
            for ns, name, fields in types:
                if name not in a.types:
                    continue
                found += 1
                print(f"== {pkg} {a.version} {os.path.basename(info.filename)}: {ns + '.' if ns else '(nested) '}{name}, {len(fields)} fields")
                for flags, fname in sorted(fields, key=lambda x: x[1].lower()):
                    if a.public and (flags & 7) != 6:
                        continue
                    print(f"   {describe(flags):<34} {fname}")
    if not found:
        print(f"no type named {', '.join(a.types)} in {pkg} {a.version}")
        return 1
    return 0


def listing_sha(pkg, ver):
    paths = [os.path.join(REPOS, "vrc-official.json")]
    paths += sorted((p for p in glob.glob(os.path.join(REPOS, "*.json")) if os.path.basename(p) != "vrc-official.json"),
                    key=os.path.getmtime, reverse=True)
    for path in paths:
        try:
            with open(path, encoding="utf-8-sig") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        pk = d.get("packages") or d.get("repo", {}).get("packages") or {}
        sha = ((pk.get(pkg, {}).get("versions", {}).get(ver) or {}).get("zipSHA256") or "").lower()
        if sha:
            return sha
    return None


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cmd_library(a):
    bad = 0
    for pkg in a.packages:
        z = zip_for(pkg, a.version)
        got, want = file_sha(z), listing_sha(pkg, a.version)
        side = z + ".sha256"
        side_sha = None
        if os.path.exists(side):
            with open(side, encoding="utf-8") as fh:
                side_sha = (fh.read().split() or [""])[0].lower()
        print(f"== {pkg} {a.version}: zip {got[:16]}  listing {'match' if got == want else ('absent' if want is None else 'MISMATCH')}"
              f"  sidecar {'-' if side_sha is None else ('match' if got == side_sha else 'MISMATCH')}")
        if got != want or side_sha not in (None, got):
            print("   refused: the zip does not match a VCC listing" + ("" if side_sha in (None, got) else " or its sidecar"))
            bad += 1
            continue
        with zipfile.ZipFile(z) as zf:
            members = [i for i in zf.infolist() if not i.is_dir()]
            unsafe = [i.filename for i in members if i.filename.startswith("/") or ":" in i.filename or ".." in i.filename.split("/")]
            if unsafe:
                print(f"   refused: unsafe member path {unsafe[0]}")
                bad += 1
                continue
            zh = {i.filename: hashlib.sha256(zf.read(i)).hexdigest() for i in members}
        if not a.library:
            sys.exit("pass --library with the folder that holds your com.vrchat.* copies")
        dest = os.path.join(a.library, pkg)
        old = pkg_version(os.path.join(dest, "package.json"))
        have = {}
        for root, _, files in os.walk(dest):
            for f in files:
                p = os.path.join(root, f)
                have[os.path.relpath(p, dest).replace(os.sep, "/")] = p
        changed = sorted(r for r in zh if r in have and file_sha(have[r]) != zh[r])
        new = sorted(r for r in zh if r not in have)
        extra = sorted(r for r in have if r not in zh)
        print(f"   library {old}: {len(zh)} files in zip, {len(changed)} changed, {len(new)} new, {len(extra)} only in library"
              + (f" ({', '.join(extra[:6])}{', ...' if len(extra) > 6 else ''})" if extra else ""))
        for tag, items in (("~", changed), ("+", new)):
            for r in items[:a.show]:
                print(f"   {tag} {r}")
            if len(items) > a.show:
                print(f"   {tag} ... {len(items) - a.show} more")
        if old == a.version and not changed and not new:
            print("   already current")
            continue
        parked, stage = f"{dest}-{old}", f"{dest}.staging-{a.version}"
        if os.path.exists(parked) or os.path.exists(stage):
            print(f"   refused: {parked if os.path.exists(parked) else stage} already exists")
            bad += 1
            continue
        if not a.write:
            print(f"   dry run: would extract to {stage}, verify every file, rename {dest} to {parked}, then {stage} to {dest}")
            continue
        with zipfile.ZipFile(z) as zf:
            zf.extractall(stage, members)
        wrong = [n for n, h in zh.items() if file_sha(os.path.join(stage, *n.split("/"))) != h]
        if wrong:
            print(f"   ABORTED: {len(wrong)} extracted files differ from the zip, first {wrong[0]}; staging left at {stage}")
            bad += 1
            continue
        if os.path.isdir(dest):
            os.rename(dest, parked)
        os.rename(stage, dest)
        print(f"   done: {len(zh)} files verified against the zip; {old} copy now at {parked}")
        print(f"   next: keep or archive the old copy at {parked}, then rebuild any index of the library")
        print(f"   undo: delete {dest}, then rename {parked} to {dest}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=PROJECT, help="Unity project whose installed SDK the versions table shows")
    ap.add_argument("--library", default=LIBRARY, help="source library holding com.vrchat.* copies")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("versions", help="newest listed, newest stable, newest cached, installed and library versions")
    sc = sub.add_parser("scan", help="which cached versions carry each name in their DLL, .cs or .cginc files")
    sc.add_argument("names", nargs="*")
    sc.add_argument("--last", type=int, default=8, help="newest N cached versions per package (default 8)")
    sc.add_argument("--packages", nargs="+", default=list(PACKAGES[:2]), help=PKG_HELP)
    df = sub.add_parser("diff", help="files added, removed and changed between two cached versions")
    df.add_argument("versions", nargs="*", metavar="VERSION", help="the old version, then the new one")
    df.add_argument("--show", nargs="*", default=[], help="file name suffixes to print a text diff for")
    df.add_argument("--packages", nargs="+", default=list(PACKAGES[:2]), help=PKG_HELP)
    fd = sub.add_parser("fields", help="fields of named types read from DLL metadata; S marks a public instance field Unity can serialise")
    fd.add_argument("types", nargs="+")
    fd.add_argument("--version", required=True)
    fd.add_argument("--package", default="com.vrchat.base")
    fd.add_argument("--dll", help="only this DLL file name, for example VRC.Dynamics.dll")
    fd.add_argument("--public", action="store_true", help="public fields only")
    lb = sub.add_parser("library", help="refresh the source library copies from cached zips: listing SHA-256 check, extract, verify, swap; dry run until --write")
    lb.add_argument("version", nargs="?")
    lb.add_argument("--packages", nargs="+", default=list(PACKAGES), help=PKG_HELP)
    lb.add_argument("--show", type=int, default=20, help="changed and new files listed per package (default 20)")
    lb.add_argument("--write", action="store_true", help="extract, verify and swap; without it nothing changes")
    a = ap.parse_args()
    if a.cmd in ("scan", "diff", "library"):
        rest = [p for p in a.packages if not PKG_ID.fullmatch(p)]
        if rest:
            cut = a.packages.index(rest[0])
            rest, a.packages = a.packages[cut:], a.packages[:cut]
        if not a.packages:
            ap.error("--packages needs at least one package id, such as com.vrchat.base")
        if a.cmd == "scan":
            a.names = a.names + rest
            if not a.names:
                ap.error("scan needs at least one name")
        elif a.cmd == "diff":
            got = a.versions + rest
            if len(got) != 2:
                ap.error("diff needs two versions, old then new (got %d)" % len(got))
            a.old, a.new = got
        else:
            got = ([a.version] if a.version else []) + rest
            if len(got) != 1:
                ap.error("library needs one version (got %d)" % len(got))
            a.version = got[0]
    return {"versions": cmd_versions, "scan": cmd_scan, "diff": cmd_diff, "fields": cmd_fields, "library": cmd_library}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
