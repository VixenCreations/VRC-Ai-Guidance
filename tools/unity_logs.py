"""Read Unity logs and shader dumps: per-relock variant blocks, grouped errors, marker counts, leak stacks, memory growth, a condensed copy of Editor.log, and per-pass cost from Compiled-*.shader dumps."""

import argparse
import collections
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio

DEFAULT_LOG = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Unity", "Editor", "Editor.log")
HEAD = re.compile(r'Compiling shader "(?P<shader>[^"]+)" pass "(?P<pass>[^"]*)" \((?P<stage>\w+)\)')
FIELD = re.compile(r"^\s*(Full variant space|After settings filtering|After built-in stripping|After scriptable stripping):\s*(\d+)")
DONE = re.compile(r"compiled (\d+) variants \(([\d.]+)s CPU time\)")
KEY = re.compile(r"ShaderCacheRemote uploaded key '([0-9a-f]+)'")
COLS = [("Full variant space", "full"), ("After settings filtering", "settings"), ("After built-in stripping", "builtin"),
        ("After scriptable stripping", "script"), ("compiled", "compiled"), ("cpu", "cpu s"), ("keys", "keys")]


def read_blocks(path):
    blocks = []
    cur = None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for no, line in enumerate(fh, 1):
            m = HEAD.search(line)
            if m:
                cur = {"shader": m.group("shader"), "pass": m.group("pass"), "stage": m.group("stage"), "line": no, "keys": set()}
                blocks.append(cur)
                continue
            if cur is None:
                continue
            f = FIELD.match(line)
            if f:
                cur[f.group(1)] = int(f.group(2))
                continue
            d = DONE.search(line)
            if d and "compiled" not in cur:
                cur["compiled"] = int(d.group(1))
                cur["cpu"] = float(d.group(2))
                continue
            k = KEY.search(line)
            if k:
                cur["keys"].add(k.group(1))
    return blocks


def runs_for(blocks):
    runs = collections.defaultdict(list)
    for b in blocks:
        rs = runs[b["shader"]]
        key = (b["pass"], b["stage"])
        if not rs or (rs[-1] and (rs[-1][0]["pass"], rs[-1][0]["stage"]) == key):
            rs.append([])
        rs[-1].append(b)
    return runs


def total(run, col):
    if col == "keys":
        return len(set().union(*[b["keys"] for b in run]))
    return sum(b.get(col, 0) for b in run)


def print_run(shader, n, run, detail):
    first, last = run[0]["line"], run[-1]["line"]
    comp = total(run, "compiled")
    keys = total(run, "keys")
    print("\n%s  run %d  (log lines %d-%d, %d pass/stage blocks)" % (shader, n, first, last, len(run)))
    if detail:
        print("  %-22s %-5s " % ("pass", "stage") + " ".join("%9s" % c[1] for c in COLS))
        for b in run:
            vals = []
            for col, _ in COLS:
                v = len(b["keys"]) if col == "keys" else b.get(col, "-")
                vals.append("%9s" % (("%.1f" % v) if col == "cpu" and v != "-" else v))
            print("  %-22s %-5s " % (b["pass"][:22] or '""', b["stage"]) + " ".join(vals))
    print("  %-28s " % "TOTAL" + " ".join("%9s" % (("%.1f" % total(run, c)) if c == "cpu" else total(run, c)) for c, _ in COLS))
    if comp == 0:
        print("  note: 0 variants compiled, a cache hit. Never form a ratio against this run.")
    elif keys and keys < comp:
        print("  note: %d distinct uploaded keys for %d compiled variants; identical programs were compiled again (a keyword may add cost for nothing)" % (keys, comp))


def cmd_variants(a):
    blocks = read_blocks(a.log)
    runs = runs_for(blocks)
    if not a.shader:
        rows = []
        for sh, rs in runs.items():
            r = rs[-1]
            rows.append((total(r, "cpu"), total(r, "compiled"), total(r, "Full variant space"), len(rs), sh))
        rows.sort(reverse=True)
        print("last run of each shader in %s (%d blocks)" % (a.log, len(blocks)))
        print("%10s %9s %11s %5s  %s" % ("cpu s", "compiled", "full space", "runs", "shader"))
        for r in rows[:a.top]:
            print("%10.1f %9d %11d %5d  %s" % r)
        return 0
    names = [s for s in runs if (s == a.shader if not a.match else a.shader.lower() in s.lower())]
    if not names:
        print("no compile blocks for %r (use --match for a substring; locked copies are named Hidden/Locked/...)" % a.shader)
        return 1
    for sh in names:
        rs = runs[sh]
        print("%s: %d run(s) in this log. Editor.log is append-only; never sum across runs." % (sh, len(rs)))
        chosen = list(enumerate(rs, 1)) if a.all_runs else [(len(rs), rs[-1])]
        for n, run in chosen:
            print_run(sh, n, run, not a.totals)
    return 0


ERR_NOISE = re.compile(r"(\berrors?: ?0\b|\b0 errors?\b|warnings?: ?0\b|UnityShaderCompiler.exe.*(started|exited)|Shader warmup|errorCode: 0|ShaderCompilationError: false)", re.I)
HIT = re.compile(r"(error|warning|exception|failed|invalid|missing|could not|cannot|not found)", re.I)
ERR_FRAME = re.compile(r"^\s*(0x[0-9a-fA-F]{8,16} \(|\S+:\S+ ?\(.*\) \(at |at \S+ \(.*\) \[0x[0-9a-f]+\] in |[\w.`<>/+|]+:[\w.`<>|]+ ?\(.*\)\s*$)")
LOGCALL = re.compile(r"UnityEngine\.Debug:(LogWarning|LogError|LogException|LogAssertion)\w*")


def norm(s):
    s = re.sub(r"[A-Fa-f0-9]{32}", "<guid>", s)
    s = re.sub(r"0x[0-9a-fA-F]+", "#", s)
    s = re.sub(r"\d+(\.\d+)?", "#", s)
    return s.strip()[:220]


def cmd_errors(a):
    logs = list(a.log_files or [a.log])
    if a.project:
        logs += sorted(glob.glob(os.path.join(a.project, "Logs", "shadercompiler-*.log")))
        logs += sorted(glob.glob(os.path.join(a.project, "Logs", "AssetImportWorker*.log")))
    for log in logs:
        if not os.path.isfile(log):
            continue
        groups = collections.OrderedDict()
        count = 0
        last, last_no, last_key, pending = "", 0, None, None

        def settle(caller):
            kind, body, body_no, plain = pending
            if plain in groups:
                groups[plain][0] -= 1
                if not groups[plain][0]:
                    del groups[plain]
            text = "[%s %s] %s" % (kind, caller or "?", body.strip())
            if not a.filter or re.search(a.filter, text, re.I):
                g = groups.setdefault(norm(text), [0, body_no, text[:300]])
                g[0] += 1

        with open(log, encoding="utf-8", errors="replace") as fh:
            for no, line in enumerate(fh, 1):
                count = no
                line = line.replace("\x00", "")
                if ERR_FRAME.match(line):
                    if pending:
                        c = re.search(r"(?:Code\) |^\s*)([\w.`<>/+]+:[\w.`<>]+)", line)
                        settle(c.group(1) if c else None)
                        pending = None
                    m = LOGCALL.search(line)
                    if m and last:
                        pending, last = (m.group(1), last, last_no, last_key), ""
                    continue
                if pending:
                    settle(None)
                    pending = None
                if not line.strip():
                    continue
                last, last_no, last_key = line, no, None
                if not HIT.search(line) or ERR_NOISE.search(line):
                    continue
                if a.filter and not re.search(a.filter, line, re.I):
                    continue
                last_key = norm(line)
                g = groups.setdefault(last_key, [0, no, line.strip()[:300]])
                g[0] += 1
        if pending:
            settle(None)
        if groups:
            print("===== %s: %d lines, %d distinct" % (os.path.basename(log), count, len(groups)))
            for key, (n, first, example) in list(groups.items())[:a.top]:
                print("  x%-5d L%-7d %s" % (n, first, example))
    return 0


STAT_FOR = re.compile(r"^\s*// Stats for (Vertex|Fragment|Hull|Domain|Geometry) shader:")
STAT_BODY = re.compile(r"^\s*//\s+(d3d11|glcore|vulkan|gles3|metal):\s*(.+?)\s*$")
PASS_NAME = re.compile(r'^\s*Name\s+"([^"]+)"')
LIGHTMODE = re.compile(r'"LightMode"\s*=\s*"([^"]+)"', re.I)
KEYWORDS = re.compile(r"^\s*Keywords:\s*(.*)$")
STAGE = re.compile(r'^\s*--\s+(Vertex|Fragment|Hull|Domain|Geometry) shader for "([^"]+)"')
VSTATS = re.compile(r"^\s*// Stats:\s*(.+?)\s*$")
CBUF = re.compile(r'^\s*Constant Buffer "([^"]+)"')
NUM = re.compile(r"(\d+)\s+(math|temp registers|textures?|branch(?:es)?)")


def counts(s):
    out = {}
    for n, kind in NUM.findall(s):
        k = {"temp registers": "temp"}.get(kind, kind.rstrip("es") if kind.startswith("branch") else kind.rstrip("s"))
        out["branch" if k.startswith("branch") else k] = int(n)
    return out


def dump_report(path, a):
    passes = []
    pending = {}
    stat_stage = None
    cur = None
    kw = ""
    stage = None
    rx = re.compile(a.keyword_rx) if a.keyword_rx else None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = STAT_FOR.match(line)
            if m:
                stat_stage = m.group(1)
                continue
            if stat_stage:
                b = STAT_BODY.match(line)
                if b:
                    pending[stat_stage] = b.group(2)
                    stat_stage = None
                    continue
                if not line.lstrip().startswith("//"):
                    stat_stage = None
            p = PASS_NAME.match(line)
            if p:
                cur = {"name": p.group(1), "mode": "-", "summary": dict(pending), "frag": 0, "worst": {}, "worst_kw": "",
                       "maxtemp": 0, "buffers": collections.Counter(), "kw": collections.Counter(), "buf_split": collections.Counter()}
                pending = {}
                passes.append(cur)
                continue
            if cur is None:
                continue
            lm = LIGHTMODE.search(line)
            if lm and cur["mode"] == "-":
                cur["mode"] = lm.group(1)
            k = KEYWORDS.match(line)
            if k:
                kw = k.group(1).strip()
                continue
            s = STAGE.match(line)
            if s:
                stage = s.group(1)
                if stage == "Fragment":
                    cur["frag"] += 1
                    for w in kw.split():
                        cur["kw"][w] += 1
                continue
            v = VSTATS.match(line)
            if v and stage:
                c = counts(v.group(1))
                if stage == "Fragment":
                    if c.get("math", 0) > cur["worst"].get("math", -1):
                        cur["worst"], cur["worst_kw"] = c, kw
                    cur["maxtemp"] = max(cur["maxtemp"], c.get("temp", 0))
                continue
            cb = CBUF.match(line)
            if cb and stage:
                cur["buffers"][cb.group(1)] += 1
                if a.buffer and cb.group(1) == a.buffer:
                    cur["buf_split"][(stage, "match" if rx and rx.search(kw) else "no-match")] += 1
    return passes


def cmd_dump(a):
    paths = []
    for p in a.paths:
        if os.path.isdir(p):
            paths += sorted(glob.glob(os.path.join(p, "Compiled-*.shader")))
        else:
            paths += sorted(glob.glob(p)) or [p]
    for path in paths:
        short = re.sub(r"-[0-9a-f]{32}$", "", os.path.basename(path).replace("Compiled-", "").replace(".shader", ""))
        print("=" * 90)
        print("%s  (%.1f MB)" % (short, os.path.getsize(path) / 1048576.0))
        passes = dump_report(path, a)
        print("%-20s %-14s %6s %6s %6s  %s" % ("pass", "lightmode", "frag", "worst", "temp", "fragment summary (Unity, above the Pass block)"))
        for p in passes:
            print("%-20s %-14s %6d %6s %6d  %s" % (p["name"][:20], p["mode"][:14], p["frag"], p["worst"].get("math", "-"), p["maxtemp"], p["summary"].get("Fragment", "-")[:60]))
        for p in passes:
            if p["worst_kw"] and a.verbose:
                print("  %-20s worst %s <- %s" % (p["name"][:20], p["worst"], p["worst_kw"][:120]))
            if a.keywords:
                print("  %-20s keywords %s" % (p["name"][:20], dict(p["kw"].most_common(a.keywords))))
            if a.buffers:
                print("  %-20s buffers %s" % (p["name"][:20], ", ".join(sorted(p["buffers"]))))
            if a.buffer:
                split = {"%s/%s" % k: v for k, v in sorted(p["buf_split"].items())}
                print("  %-20s %s listed by: %s" % (p["name"][:20], a.buffer, split or "no program"))
    return 0


NOISE = re.compile(r"^(Attemping to lock the PersistentManager mutex|Set Dirty|Clear Dirty|Increment Dirty|Causing dirty repaint|"
                   r"Mono : debug :|\[OnDemand\] |Thread: ID \d+, CleanupSafetyData|Check the call stack to find the root cause)")
MARKERS = {
    "Couldn't open include file": "include missing (locked material)",
    "Stack empty": "Stack empty (inspector parser)",
    "Releasing render texture that is set to be RenderTexture.active": "RT released while active",
    "RenderTexture.Create failed": "RenderTexture.Create failed",
    "X4580": "fxc X4580",
    "NullReferenceException": "NullReferenceException",
    "ArgumentNullException": "ArgumentNullException",
    "Shader error in": "shader error",
    "Shader warning in": "shader warning",
}
FRAME = re.compile(r"^0x[0-9A-Fa-f]+ \((.*?)\) (.*)$")
PLUMB = ("StackWalker::", "GetStacktrace", "DebugStringToFile", "BaseThreadInitThunk", "RtlUserThreadStart", "__scrt_common_main",
         "WinMain", "MainMessageLoop", "MemoryManager", "malloc", "operator new", "Allocat", "dynamic_array", "core::", "std::",
         "MemLabel", "keywords::", "StackAllocator", "TLSAllocator", "DynamicHeap", "realloc", "free_alloc")
UI = re.compile(r"Inspector|MaterialEditor|IMGUI|GUIView|OnGUI|Preview|GUIUtility|EditorGUI|PropertyEditor|ShaderGUI", re.I)


def cmd_condense(a):
    kept = 0
    blank = False
    with open(a.log, "rb") as f, open(a.out, "w", encoding="utf-8") as o:
        for n, raw in enumerate(f, 1):
            if raw.startswith(b"0x0000"):
                continue
            s = raw.decode("utf-8", "replace").rstrip("\r\n")
            if NOISE.match(s):
                continue
            if not s.strip():
                if blank:
                    continue
                blank = True
            else:
                blank = False
            o.write("%d\t%s\n" % (n, s))
            kept += 1
    print("%s: %d lines kept, each prefixed with its original line number" % (a.out, kept))
    return 0


def cmd_markers(a):
    markers = dict(MARKERS) if not a.only else {}
    for m in a.marker or []:
        label, _, text = m.partition("=")
        markers[text or label] = label
    hits = {t: [0, 0, 0] for t in markers}
    n = 0
    with open(a.log, "rb") as f:
        for n, raw in enumerate(f, 1):
            line = raw.decode("utf-8", "replace")
            for t in markers:
                if t in line:
                    h = hits[t]
                    h[0] += 1
                    h[1] = h[1] or n
                    h[2] = n
    print("%s: %d lines" % (a.log, n))
    for t, (c, first, last) in hits.items():
        if c or not a.hits:
            print("  %-34s %7d   first %-9s last %s" % (markers[t][:34], c, first or "-", last or "-"))
    return 0


def cmd_leaks(a):
    sigs, sig_bytes, first, tls, ui = collections.Counter(), collections.Counter(), {}, collections.Counter(), collections.Counter()
    phases = collections.Counter()
    state = {"frames": None, "bytes": 0, "line": 0}
    total = [0, 0]

    def flush():
        if state["frames"] is None:
            return
        chain = [s.split(" (at ")[0] for _, s in state["frames"] if not any(p in s for p in PLUMB)]
        key = " < ".join(chain[:a.depth]) or "<no usable frames>"
        phase = "play" if a.play_line and state["line"] >= a.play_line else "edit"
        sigs[(phase, key)] += 1
        sig_bytes[(phase, key)] += state["bytes"]
        first.setdefault((phase, key), state["line"])
        phases[phase] += 1
        if any(UI.search(f) for f in chain):
            ui[(phase, " < ".join(chain[:a.depth * 2]))] += 1
        state["frames"] = None

    with open(a.log, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            m = re.match(r"^TLS Allocator (\S+), underlying allocator (\S+) has unfreed allocations, size (\d+)", line)
            if m:
                tls["%s <- %s" % (m.group(1), m.group(2))] += 1
                continue
            m = re.match(r"^Allocation of (\d+) bytes at ", line)
            if m:
                flush()
                state.update(frames=[], bytes=int(m.group(1)), line=n)
                total[0] += 1
                total[1] += int(m.group(1))
                continue
            if state["frames"] is not None:
                f = FRAME.match(line)
                if f:
                    state["frames"].append((f.group(1), f.group(2).strip()))
                else:
                    flush()
    flush()
    print("leak reports: %d allocations, %d bytes; by phase %s" % (total[0], total[1], dict(phases)))
    if tls:
        print("== TLS allocator reports")
        for k, c in tls.most_common(10):
            print("  x%-6d %s" % (c, k))
    print("== allocating chains, most frequent first")
    for k, c in sigs.most_common(a.top):
        print("  x%-6d %9d bytes  %-4s first line %-9d %s" % (c, sig_bytes[k], k[0], first[k], k[1][:300]))
    if ui:
        print("== chains through the inspector, IMGUI or a preview")
        for (ph, k), c in ui.most_common(a.top):
            print("  x%-6d %-4s %s" % (c, ph, k[:500]))
    return 0


def cmd_memory(a):
    unloads, sysmem, rep = [], [], collections.Counter()
    n = 0
    with open(a.log, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            m = re.search(r"Unloading (\d+) unused Assets.*?Loaded Objects now: (\d+)", line)
            if m:
                unloads.append((n, int(m.group(1)), int(m.group(2))))
            m = re.search(r"System memory in use (before|after): ([\d.]+ ?\w+)", line)
            if m:
                sysmem.append((n, m.group(1), m.group(2)))
            s = line.strip()
            if s and not s.startswith("0x"):
                rep[norm(s)[:140]] += 1
    print("%s: %d lines, %d unload blocks" % (a.log, n, len(unloads)))
    if unloads:
        step = max(1, len(unloads) // 20)
        for ln, gone, now in unloads[::step] + [unloads[-1]]:
            print("  line %-9d unloaded %-7d Loaded Objects now %d" % (ln, gone, now))
        objs = [u[2] for u in unloads]
        print("  loaded objects: first %d, last %d, max %d, net %+d" % (objs[0], objs[-1], max(objs), objs[-1] - objs[0]))
    for ln, which, val in sysmem[-10:]:
        print("  line %-9d system memory %-6s %s" % (ln, which, val))
    print("== most repeated lines")
    for k, c in rep.most_common(a.top):
        print("  %7d  %s" % (c, k))
    return 0


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("condense", help="copy of the log without native frames and diagnostic noise, original line numbers kept")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--out", required=True)
    p = sub.add_parser("markers", help="count known marker strings in one pass, with first and last line")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--marker", action="append", help="LABEL=TEXT to look for; repeatable")
    p.add_argument("--only", action="store_true", help="look only for the --marker strings")
    p.add_argument("--hits", action="store_true", help="print only markers that were found")
    p = sub.add_parser("leaks", help="group leak-detector 'Allocation of' stacks by call chain, edit or play mode")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--play-line", type=int, help="log line where play mode began; reports after it count as play")
    p.add_argument("--depth", type=int, default=6, help="frames kept per chain")
    p.add_argument("--top", type=int, default=12)
    p = sub.add_parser("memory", help="loaded-object growth across unload blocks, system memory, most repeated lines")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--top", type=int, default=15)
    p = sub.add_parser("variants", help="per-relock compile runs from Editor.log")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--shader", help="exact shader name; omit for a summary of every shader's last run")
    p.add_argument("--match", action="store_true", help="treat --shader as a case-insensitive substring")
    p.add_argument("--all-runs", action="store_true")
    p.add_argument("--totals", action="store_true", help="hide per pass/stage rows")
    p.add_argument("--top", type=int, default=20)
    p = sub.add_parser("errors", help="group error and warning lines by normalised message")
    p.add_argument("--log", default=DEFAULT_LOG)
    p.add_argument("--log-files", nargs="*")
    p.add_argument("--project", help="Unity project root; adds Logs/shadercompiler-*.log and AssetImportWorker*.log")
    p.add_argument("--filter")
    p.add_argument("--top", type=int, default=60)
    p = sub.add_parser("dump", help="per pass cost from Compiled-*.shader dumps")
    p.add_argument("paths", nargs="+", help="dump files, globs or a folder of them")
    p.add_argument("--verbose", action="store_true", help="show the worst fragment variant's keywords")
    p.add_argument("--keywords", type=int, default=0, help="show the N most common fragment keywords per pass")
    p.add_argument("--buffers", action="store_true", help="list constant buffer names per pass")
    p.add_argument("--buffer", help="count programs listing this constant buffer, e.g. UnityFog")
    p.add_argument("--keyword-rx", help="with --buffer, split programs by whether their keywords match, e.g. FOG_(LINEAR|EXP2?)")
    a = ap.parse_args()
    return {"variants": cmd_variants, "errors": cmd_errors, "dump": cmd_dump, "condense": cmd_condense,
            "markers": cmd_markers, "leaks": cmd_leaks, "memory": cmd_memory}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
