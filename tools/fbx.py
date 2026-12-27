"""Read binary FBX 7.x files in pure Python: list meshes with their model, counts, skin and blend shapes in Unity order, find meshes across folders, and compare blend shapes by their vertex deltas."""

import argparse
import array
import json
import math
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

MAGIC = b"Kaydara FBX Binary  \x00"
SCALAR = {"Y": "<h", "C": "<?", "I": "<i", "L": "<q", "F": "<f", "D": "<d"}
ARRAY = {"f": ("f", 4), "d": ("d", 8), "l": ("q", 8), "i": ("i", 4), "b": ("b", 1)}


class Arr:
    __slots__ = ("data", "t", "n", "enc", "off", "clen")

    def __init__(self, data, t, n, enc, off, clen):
        self.data, self.t, self.n, self.enc, self.off, self.clen = data, t, n, enc, off, clen

    def values(self):
        raw = self.data[self.off:self.off + self.clen]
        if self.enc == 1:
            raw = zlib.decompress(raw)
        code, size = ARRAY[self.t]
        a = array.array(code)
        a.frombytes(raw[:self.n * size])
        if sys.byteorder != "little":
            a.byteswap()
        return a


class Node:
    __slots__ = ("name", "props", "kids")

    def __init__(self, name, props, kids):
        self.name, self.props, self.kids = name, props, kids

    def child(self, name):
        return next((k for k in self.kids if k.name == name), None)


class FBX:
    def __init__(self, path):
        self.path = path
        data = open(path, "rb").read()
        if not data.startswith(MAGIC):
            raise ValueError("not a binary FBX (ASCII FBX is not read)")
        self.data = data
        self.version = struct.unpack_from("<I", data, 23)[0]
        if self.version < 7000:
            raise ValueError("FBX %d: only FBX 7.x is read" % self.version)
        self.wide = self.version >= 7500
        self.top = {}
        off = 27
        while off < len(data):
            node, off = self.node(off)
            if node is None:
                break
            self.top.setdefault(node.name, node)
        self.objs = {}
        for n in self.top["Objects"].kids if "Objects" in self.top else []:
            if len(n.props) >= 3 and isinstance(n.props[1], bytes):
                name = n.props[1].partition(b"\x00\x01")[0].decode("utf-8", "replace")
                sub = n.props[2].decode("utf-8", "replace") if isinstance(n.props[2], bytes) else ""
                self.objs[n.props[0]] = (n.name, name, sub, n)
        self.children, self.parents = {}, {}
        for c in self.top["Connections"].kids if "Connections" in self.top else []:
            if c.name == "C" and len(c.props) >= 3 and c.props[0] in (b"OO", b"OP"):
                self.children.setdefault(c.props[2], []).append(c.props[1])
                self.parents.setdefault(c.props[1], []).append(c.props[2])

    def node(self, off):
        data = self.data
        if self.wide:
            end, nprops, plen = struct.unpack_from("<QQQ", data, off)
            off += 24
        else:
            end, nprops, plen = struct.unpack_from("<III", data, off)
            off += 12
        nlen = data[off]
        name = data[off + 1:off + 1 + nlen].decode("ascii", "replace")
        off += 1 + nlen
        if end == 0:
            return None, off
        props = []
        p = off
        for _ in range(nprops):
            t = chr(data[p])
            p += 1
            if t in SCALAR:
                props.append(struct.unpack_from(SCALAR[t], data, p)[0])
                p += struct.calcsize(SCALAR[t])
            elif t in "SR":
                (n,) = struct.unpack_from("<I", data, p)
                props.append(data[p + 4:p + 4 + n])
                p += 4 + n
            elif t in ARRAY:
                n, enc, clen = struct.unpack_from("<III", data, p)
                props.append(Arr(data, t, n, enc, p + 12, clen))
                p += 12 + clen
            else:
                raise ValueError("bad property type %r at byte %d" % (t, p - 1))
        off += plen
        kids = []
        while off < end:
            k, off = self.node(off)
            if k is None:
                break
            kids.append(k)
        return Node(name, props, kids), end

    def kind(self, oid, node, sub=None):
        o = self.objs.get(oid)
        return o is not None and o[0] == node and (sub is None or o[2] == sub)

    def meshes(self, counts=True):
        out = []
        for gid, (node, gname, sub, n) in self.objs.items():
            if node != "Geometry" or sub != "Mesh":
                continue
            models = [p for p in self.parents.get(gid, []) if self.kind(p, "Model")]
            model = models[0] if models else None
            chain, m, seen = [], model, set()
            while m is not None and m not in seen:
                seen.add(m)
                ups = [p for p in self.parents.get(m, []) if self.kind(p, "Model")]
                m = ups[0] if ups else None
                if m is not None:
                    chain.append(self.objs[m][1])
            verts = n.child("Vertices")
            info = {"model": self.objs[model][1] if model else "?", "geometry": gname, "parents": chain,
                    "points": verts.props[0].n // 3 if verts and verts.props else 0,
                    "polygons": None, "triangles": None, "clusters": 0, "materials": [], "shapes": [], "gid": gid}
            pvi = n.child("PolygonVertexIndex")
            if counts and pvi and pvi.props:
                polys = tris = k = 0
                for i in pvi.props[0].values():
                    k += 1
                    if i < 0:
                        polys += 1
                        tris += k - 2
                        k = 0
                info["polygons"], info["triangles"] = polys, tris
            for d in self.children.get(gid, []):
                if self.kind(d, "Deformer", "Skin"):
                    info["clusters"] += sum(1 for c in self.children.get(d, [])
                                            if self.kind(c, "Deformer", "Cluster") or self.kind(c, "SubDeformer", "Cluster"))
                elif self.kind(d, "Deformer", "BlendShape"):
                    for ch in self.children.get(d, []):
                        if self.kind(ch, "Deformer", "BlendShapeChannel"):
                            geos = [s for s in self.children.get(ch, []) if self.kind(s, "Geometry", "Shape")]
                            info["shapes"].append((self.objs[ch][1], geos))
            if model is not None:
                info["materials"] = [self.objs[x][1] for x in self.children.get(model, []) if self.kind(x, "Material")]
            out.append(info)
        return out

    def deltas(self, shape_gid):
        n = self.objs[shape_gid][3]
        idx, verts = n.child("Indexes"), n.child("Vertices")
        if not idx or not verts:
            return {}
        iv, vv = idx.props[0].values(), verts.props[0].values()
        return {vi: (vv[3 * j], vv[3 * j + 1], vv[3 * j + 2]) for j, vi in enumerate(iv)}


def open_fbx(path):
    try:
        return FBX(path)
    except (OSError, ValueError, struct.error, zlib.error, KeyError) as e:
        print("skip %s: %s" % (path, e))
        return None


def describe(m):
    tris = "?" if m["triangles"] is None else m["triangles"]
    return "points %-6d tris %-7s skin %-4d shapes %-4d materials %d" % (
        m["points"], tris, m["clusters"], len(m["shapes"]), len(m["materials"]))


def cmd_meshes(a):
    dump = []
    for path in vixio.expand(a.files, [".fbx"]):
        f = open_fbx(path)
        if f is None:
            continue
        ms = f.meshes()
        print("== %s: FBX %d, %d mesh(es)" % (os.path.basename(path), f.version, len(ms)))
        for m in sorted(ms, key=lambda m: -len(m["shapes"])):
            print("  %-36s parent: %-32s %s" % (m["model"], " < ".join(m["parents"]) or "(root)", describe(m)))
            if a.shapes:
                for i, (name, geos) in enumerate(m["shapes"]):
                    print("     %4d  %s%s" % (i, name, "" if len(geos) == 1 else "  (%d shape geometries)" % len(geos)))
            if a.materials and m["materials"]:
                print("     materials: " + ", ".join(m["materials"]))
            dump.append({"file": path, "model": m["model"], "geometry": m["geometry"], "parents": m["parents"],
                         "points": m["points"], "polygons": m["polygons"], "triangles": m["triangles"],
                         "clusters": m["clusters"], "materials": m["materials"], "shapes": [s for s, _ in m["shapes"]]})
    if a.json:
        with open(a.json, "wb") as fh:
            fh.write(json.dumps(dump, ensure_ascii=False, indent=1).encode("utf-8"))
        print("wrote %d mesh(es) to %s" % (len(dump), a.json))
    return 0


def cmd_find(a):
    if a.tris is None and a.bones is None and not a.shape and not a.mesh:
        print("give at least one of --tris, --bones, --shape, --mesh")
        return 2
    hits = 0
    for path in vixio.expand(a.paths, [".fbx"]):
        f = open_fbx(path)
        if f is None:
            continue
        for m in f.meshes(counts=a.tris is not None):
            names = [s for s, _ in m["shapes"]]
            if a.tris is not None and m["triangles"] != a.tris:
                continue
            if a.bones is not None and m["clusters"] != a.bones:
                continue
            if a.shape and a.shape not in names:
                continue
            if a.mesh and a.mesh.lower() not in (m["model"] + " " + m["geometry"]).lower():
                continue
            hits += 1
            print("MATCH %s | %s | %s" % (path, m["model"], describe(m)))
    print("%d match(es)" % hits)
    return 0 if hits else 1


def pick_mesh(f, want):
    ms = [m for m in f.meshes(counts=False) if m["shapes"]]
    if want:
        exact = [m for m in ms if want.lower() in (m["model"].lower(), m["geometry"].lower())]
        part = [m for m in ms if want.lower() in (m["model"] + " " + m["geometry"]).lower()]
        ms = exact or part
    if len(ms) == 1:
        return ms[0]
    print("%s: %d meshes with blend shapes match; pass --mesh with one of: %s" % (
        os.path.basename(f.path), len(ms), ", ".join("%s (%d)" % (m["model"], len(m["shapes"])) for m in ms) or "none"))
    return None


def mag(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def cmd_shapes(a):
    f = open_fbx(a.file)
    if f is None:
        return 2
    m = pick_mesh(f, a.mesh)
    if m is None:
        return 2
    gids = {}
    for name, geos in m["shapes"]:
        if geos:
            gids.setdefault(name, geos[0])
    for name, geos in m["shapes"]:
        for g in geos:
            gids.setdefault(f.objs[g][1], g)
    cache = {}

    def shape(name):
        if name not in cache:
            cache[name] = f.deltas(gids[name]) if name in gids else None
        return cache[name]

    def combo(body):
        acc = {}
        for term in body.split("+"):
            name, _, sc = term.partition("*")
            s = float(sc) if sc else 1.0
            d = shape(name.strip())
            if d is None:
                raise KeyError(name.strip())
            for k, v in d.items():
                p = acc.get(k, (0, 0, 0))
                acc[k] = (p[0] + s * v[0], p[1] + s * v[1], p[2] + s * v[2])
        return acc

    print("%s: mesh %s, %d blend shapes" % (os.path.basename(a.file), m["model"], len(m["shapes"])))
    left, right = (a.sides.split(",") + [""])[:2]
    for base in a.sum or []:
        L, R, C = shape(base + left), shape(base + right), shape(base)
        if not (L and R and C):
            print("%-16s missing one of the three shapes" % base)
            continue
        err = peak = 0.0
        for k in set(L) | set(R) | set(C):
            l, r, c = L.get(k, (0, 0, 0)), R.get(k, (0, 0, 0)), C.get(k, (0, 0, 0))
            err = max(err, mag((l[0] + r[0] - c[0], l[1] + r[1] - c[1], l[2] + r[2] - c[2])))
            peak = max(peak, mag(c))
        print("%-16s verts C=%-5d L=%-5d R=%-5d L/R overlap=%-4d max|L+R-C|=%.6f peak|C|=%.6f rel=%.4f" % (
            base, len(C), len(L), len(R), len(set(L) & set(R)), err, peak, err / peak if peak else 0))
    if a.match:
        names = sorted(gids)
        norms = {}
        for k in names:
            d = shape(k)
            norms[k] = math.sqrt(sum(x * x + y * y + z * z for x, y, z in d.values())) if d else 0.0
        skip = set(a.exclude.split(",")) if a.exclude else set()
        for t in a.match:
            av = shape(t)
            if av is None:
                print("%-10s not found" % t)
                continue
            na = norms[t]
            if na == 0:
                print("%-10s EMPTY (no vertex moves)" % t)
                continue
            best = []
            for k in names:
                if k == t or k in skip or norms[k] == 0:
                    continue
                b = shape(k)
                dot = sum(av[i][0] * b[i][0] + av[i][1] * b[i][1] + av[i][2] * b[i][2] for i in av.keys() & b.keys())
                best.append((dot / (na * norms[k]), k, norms[k] / na))
            best.sort(reverse=True)
            print("%-10s verts=%-5d best: %s" % (t, len(av), "  ".join("%s cos=%.3f size=%.2f" % (k, c, r) for c, k, r in best[:a.top])))
    for spec in a.sim or []:
        a_body, _, b_body = spec.partition("~")
        try:
            x, y = combo(a_body), combo(b_body)
        except KeyError as e:
            print("%s: no shape %s" % (spec, e))
            continue
        dot = sum(sum(x.get(k, (0, 0, 0))[i] * y.get(k, (0, 0, 0))[i] for i in range(3)) for k in set(x) | set(y))
        na = math.sqrt(sum(mag(v) ** 2 for v in x.values()))
        nb = math.sqrt(sum(mag(v) ** 2 for v in y.values()))
        print("%-12s ~ %-40s cosine=%.3f size ratio=%.2f" % (a_body, b_body, dot / (na * nb) if na and nb else 0, nb / na if na else 0))
    return 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("meshes", help="each mesh: model, parent chain, points, triangles, skin clusters, blend shapes, materials")
    p.add_argument("files", nargs="+", help="FBX files, folders or globs; on Windows use drive paths with forward slashes, not Git Bash /c/ paths")
    p.add_argument("--shapes", action="store_true", help="list blend shape names in Unity order")
    p.add_argument("--materials", action="store_true", help="list material names")
    p.add_argument("--json", help="also write the result as JSON to this file")
    p.set_defaults(func=cmd_meshes)
    p = sub.add_parser("find", help="meshes across files or folders that match every given test")
    p.add_argument("paths", nargs="+")
    p.add_argument("--tris", type=int, help="exact triangle count")
    p.add_argument("--bones", type=int, help="exact skin cluster count")
    p.add_argument("--shape", help="a blend shape with this exact name")
    p.add_argument("--mesh", help="text in the model or geometry name (any case)")
    p.set_defaults(func=cmd_find)
    p = sub.add_parser("shapes", help="compare blend shapes of one mesh by vertex deltas")
    p.add_argument("file")
    p.add_argument("--mesh", help="model or geometry name; needed when more than one mesh has blend shapes")
    p.add_argument("--sum", nargs="+", metavar="BASE", help="check BASE equals BASE<left> + BASE<right> vertex by vertex")
    p.add_argument("--sides", default="Left,Right", help="suffixes for --sum (default Left,Right)")
    p.add_argument("--match", nargs="+", metavar="NAME", help="closest other shapes by cosine of vertex deltas, with size ratio")
    p.add_argument("--exclude", default="", help="comma list of shapes --match never proposes")
    p.add_argument("--top", type=int, default=2, help="--match results per shape")
    p.add_argument("--sim", nargs="+", metavar="A~B", help="cosine and size ratio of two combinations, e.g. 'eyeBlink~blinkL+blinkR*0.5'")
    p.set_defaults(func=cmd_shapes)
    a = ap.parse_args()
    try:
        return a.func(a)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(main())
