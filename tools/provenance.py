"""Provenance review of code you did not write, without running it: reuse against a reference across full git history with control repos as a baseline, shared or near Unity GUIDs, hidden Unicode, house jargon rates per surface, AI-tool traces in git metadata, invented API members and missing usings in Unity C#, and a self-test that plants disguised copies."""

import argparse
import collections
import datetime
import glob
import html
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import unicodedata


SKIP_DIRS = {".git", "Library", "Temp", "Logs", "obj", "node_modules", "__pycache__"}


def utf8_stdout():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def expand(items, exts):
    out = []
    for item in items:
        if os.path.isdir(item):
            for dp, dns, fns in os.walk(item):
                dns[:] = [d for d in dns if d not in SKIP_DIRS]
                out.extend(os.path.join(dp, f) for f in sorted(fns) if f.endswith(tuple(exts)))
        else:
            out.extend(sorted(glob.glob(item)) or [item])
    return out


TOKEN_RE = re.compile(r"""
 (?P<ws>\s+)
|(?P<lc>//[^\n]*)
|(?P<bc>/\*.*?\*/)
|(?P<vstr>\$?@"(?:[^"]|"")*"|@\$"(?:[^"]|"")*")
|(?P<str>\$?"(?:[^"\\\n]|\\.)*")
|(?P<chr>'(?:[^'\\\n]|\\.)+')
|(?P<num>0[xX][0-9a-fA-F_]+[uUlL]*|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?[fFdDmMuUlL]*)
|(?P<id>@?[A-Za-z_][A-Za-z0-9_]*)
|(?P<pp>\#[^\n]*)
|(?P<op>\?\?=|<<=|>>=|=>|\?\?|\?\.|::|\+\+|--|&&|\|\||[=!<>+\-*/%&|^]=|<<|.)
""", re.S | re.X)
KEYWORDS = set("""abstract as base bool break byte case catch char checked class const continue decimal default delegate do double else enum
event explicit extern false finally fixed float for foreach goto if implicit in int interface internal is lock long namespace new null object
operator out override params private protected public readonly ref return sbyte sealed short sizeof stackalloc static string struct switch this
throw true try typeof uint ulong unchecked unsafe ushort using virtual void volatile while var get set value async await nameof where yield
partial dynamic record init when global add remove""".split())
NOT_TYPE = KEYWORDS - set("bool byte char decimal double float int long object sbyte short string uint ulong ushort var dynamic void".split())
DECL_NEXT = {"=", ";", ",", ")", "(", "{", "in", "=>", ":"}
CONTROL_KW = {"if", "for", "foreach", "while", "switch", "catch", "using", "lock", "fixed", "return", "nameof", "typeof", "sizeof", "default", "checked", "unchecked", "when", "new", "delegate", "base", "this"}
STOP = set("a an the and or of to in on for at by with is are be it its this that these those as from not no do does can will you your we our they them if then else when so but into out up off only one all any each per than more most less".split())
MOD = (1 << 61) - 1
BASE = 1000003
WORD_RE = re.compile(r"[a-z0-9]+")
TAG_RE = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
GUID_RE = re.compile(r"^guid: ([0-9a-fA-F]{32})\s*$", re.M)

JARGON = r"execut\w*|initiali[sz]\w*|eradicat\w*|purg(?:e|es|ed|ing)|cull\w*|strip(?:s|ped|ping)?|topolog\w*|pipelines?|architect\w*|protocols?|(?:sub)?systems?|anomal\w*|heuristics?\w*|vectors?|matrix|matrices|nuk(?:e|es|ed|ing)|starvation|forensic\w*|omni-?\w*|biometric\w*|surgical\w*|steril\w*|violent\w*|engines?|engineer\w*"
FILLER = r"as always|as usual|of course|needless to say|(?:it is|it's) worth noting|importantly|as mentioned (?:above|before|earlier)|groundwork for|no functionality was lost"
SHAPE = r"not just [^.!?\n]{1,60}, (?:it's|it is|but)|(?:it's|it is|is|are) not about [^.!?\n]{1,60}, (?:it's|it is)|not (?:only|merely|simply) [^.!?\n]{1,60} but(?: also)?|more than just|isn't just|aren't just"
DOMAIN = re.compile(r"particle ?systems?|performance ranking system|(?:built-?in |scriptable |universal |high definition )?render ?pipelines?|unity ?engine|vector[234]|matrix4x4|culling ?mode|cull ?completely|cull ?update ?transforms|culling ?mask|occlusion ?culling|cull (?:off|back|front)|input ?system|event ?system|shader (?:variant )?stripping|strip(?:ping)? (?:shader )?variants|physics ?engine|(?:skinned )?motion ?vectors?", re.I)
MATHS = re.compile(r"\b(?:vectors?|matrix|matrices)\b", re.I)
SURFACES = ["comments", "ui labels", "ui help", "menus+titles", "identifiers", "commits", "docs"]
MENU_RE = re.compile(r'\[MenuItem\(\s*"([^"]+)"')
TITLE_RES = [re.compile(r'GetWindow<[^>]+>\(\s*(?:(?:true|false)\s*,\s*)?"([^"]+)"'), re.compile(r'titleContent\s*=\s*new GUIContent\(\s*"([^"]+)"'), re.compile(r'CreateWindow<[^>]+>\(\s*"([^"]+)"')]
PATHLIKE = re.compile(r"^[\w./\\:#{}\[\]<>=+-]+$")
HIDDEN = [
    ("zero-width", {0x200B, 0x200C, 0x200D, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0x180E, 0x034F, 0x00AD}),
    ("bidi control", set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)) | {0x200E, 0x200F, 0x061C}),
    ("odd space", {0x00A0, 0x202F, 0x2007, 0x2008, 0x2009, 0x200A, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x205F, 0x3000, 0x1680}),
    ("line separator", {0x2028, 0x2029, 0x0085}),
    ("BOM inside text", {0xFEFF}),
    ("filler", {0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800}),
    ("variation selector", set(range(0xFE00, 0xFE10)) | set(range(0xE0100, 0xE01F0))),
    ("tag character", set(range(0xE0000, 0xE0080))),
    ("private use", set(range(0xE000, 0xF900))),
]
TEXT_EXT = (".cs", ".md", ".txt", ".meta", ".asmdef", ".shader", ".cginc", ".hlsl", ".json", ".tsv", ".html", ".uss", ".uxml", ".py", ".js")
DEFAULT_EXCLUDE = [".agents/", ".claude/", "Library/", "Temp/", "Packages/com.vrchat."]
AI_WORDS = re.compile(r"co-authored-by:.*(?:claude|anthropic|copilot|openai|chatgpt|gpt|codex|cursor|gemini|devin|aider|windsurf)|generated with|claude-session|(?:copilot|claude|codex|cursor|devin|gemini|openai)[\w-]*\[bot\]", re.I)
AI_FILES = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|GEMINI\.md|\.cursorrules|\.cursor/|\.aider|\.claude/|\.codex|copilot-instructions\.md|\.windsurfrules)", re.I)
AI_BRANCH = re.compile(r"(^|/)(claude|copilot|codex|cursor|devin|gemini|aider)[/-]", re.I)
NEEDS = {
    "UnityEngine.Rendering": ["ShadowCastingMode", "LightProbeUsage", "ReflectionProbeUsage", "GraphicsSettings"],
    "UnityEngine.Profiling": ["Profiler"],
    "UnityEditor.Animations": ["AnimatorController", "AnimatorControllerLayer", "AnimatorState", "AnimatorStateMachine", "BlendTree", "ChildAnimatorState"],
    "System.Text.RegularExpressions": ["Regex", "RegexOptions"],
    "System.Text": ["StringBuilder", "Encoding"],
    "System.Collections.Generic": ["List", "Dictionary", "HashSet", "KeyValuePair", "Queue", "Stack"],
    "System.IO": ["File", "Path", "Directory", "StreamWriter"],
    "System.Reflection": ["BindingFlags", "FieldInfo", "PropertyInfo", "MethodInfo", "Assembly"],
    "System.Linq": [".Where(", ".Select(", ".Any(", ".ToList(", ".ToArray(", ".OrderBy(", ".OrderByDescending(", ".FirstOrDefault(", ".Distinct(", ".SelectMany(", ".GroupBy("],
}


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false"] + list(args), capture_output=True).stdout.decode("utf-8", "replace")


def is_git(path):
    return os.path.isdir(os.path.join(path, ".git"))


def blob_dates(repo, keep):
    out = git(repo, "log", "--all", "--date-order", "--reverse", "--format=%x01%ct %h", "--raw", "--no-abbrev", "--no-renames")
    seen, cur = {}, (0, "-")
    for line in out.split("\n"):
        if line.startswith("\x01"):
            p = line[1:].split()
            cur = (int(p[0]), p[1])
        elif line.startswith(":"):
            meta, _, path = line.partition("\t")
            new = meta.split()[3]
            if new.strip("0") and keep(path) and new not in seen:
                seen[new] = (cur[0], path, cur[1])
    return seen


def git_read(repo, shas):
    p = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def feed():
        for s in shas:
            p.stdin.write((s + "\n").encode("utf-8"))
        p.stdin.close()

    threading.Thread(target=feed, daemon=True).start()
    for _ in shas:
        head = p.stdout.readline().split()
        if len(head) < 3:
            continue
        data = p.stdout.read(int(head[2]))
        p.stdout.read(1)
        yield head[0].decode(), data
    p.wait()


def text_of(raw):
    return raw.decode("utf-8-sig", "replace") if isinstance(raw, bytes) else raw


def read_rev(repo, rev, keep):
    paths = [x for x in git(repo, "ls-tree", "-r", "--name-only", rev).split("\n") if x and keep(x)]
    return [(path, text_of(raw)) for path, (_, raw) in zip(paths, git_read(repo, [rev + ":" + x for x in paths]))]


def last_before(repo, date):
    return git(repo, "rev-list", "-1", "--before=" + date, "HEAD").strip()


def tree_files(root, exts, skip=()):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not any((os.path.relpath(os.path.join(dp, d), root).replace(os.sep, "/") + "/").startswith(s) for s in skip)]
        for f in fns:
            if f.endswith(exts):
                p = os.path.join(dp, f)
                try:
                    with open(p, "rb") as fh:
                        yield os.path.relpath(p, root).replace(os.sep, "/"), fh.read()
                except OSError:
                    pass


def day(ct):
    return datetime.datetime.fromtimestamp(ct).strftime("%Y-%m-%d") if ct else "-"


def tokenize(text):
    toks, line = [], 1
    for m in TOKEN_RE.finditer(text):
        kind, s = m.lastgroup, m.group()
        if kind not in ("ws", "lc", "bc", "pp"):
            toks.append((kind, s, line))
        line += s.count("\n")
    return toks


def declared_names(toks):
    out = set()
    for i in range(1, len(toks) - 1):
        kind, s, _ = toks[i]
        if kind != "id" or s in KEYWORDS:
            continue
        pk, ps, _ = toks[i - 1]
        ns = toks[i + 1][1]
        if pk == "id" and ps in ("class", "struct", "enum", "interface", "delegate"):
            out.add(s.lstrip("@"))
        elif ((pk == "id" and ps not in NOT_TYPE) or ps in (">", "]", "?")) and ns in DECL_NEXT:
            out.add(s.lstrip("@"))
            j = i + 1
            while ns == "," and j + 2 < len(toks) and toks[j][1] == "," and toks[j + 1][0] == "id" and toks[j + 2][1] in (",", ";"):
                out.add(toks[j + 1][1].lstrip("@"))
                j += 2
    return out


def literal_text(s):
    s = s.lstrip("$@").lstrip("$@")
    return s[1:-1].replace('""', '"').replace("\\n", " ").replace("\\t", " ").replace('\\"', '"')


class Vocab:
    def __init__(self):
        self.ids = {}

    def get(self, s):
        v = self.ids.get(s)
        if v is None:
            v = self.ids[s] = len(self.ids) + 1
        return v


def norm_ids(toks, mode, declared, vocab):
    out = []
    for kind, s, _ in toks:
        if kind == "id":
            name = s.lstrip("@")
            t = "I" if (mode == "renamed" and name in declared and name not in KEYWORDS) else name
        elif kind in ("str", "vstr"):
            t = "S" if mode == "renamed" else "S:" + literal_text(s)
        elif kind == "chr":
            t = "C" if mode == "renamed" else s
        else:
            t = s
        out.append(vocab.get(t))
    return out


def fingerprints(ids, k, w):
    if len(ids) < k:
        return []
    powk = pow(BASE, k - 1, MOD)
    h = 0
    for t in ids[:k]:
        h = (h * BASE + t) % MOD
    hashes = [h]
    for i in range(k, len(ids)):
        h = ((h - ids[i - k] * powk) * BASE + ids[i]) % MOD
        hashes.append(h)
    out, dq, last = [], collections.deque(), -1
    for i, hv in enumerate(hashes):
        while dq and dq[-1][0] >= hv:
            dq.pop()
        dq.append((hv, i))
        if dq[0][1] <= i - w:
            dq.popleft()
        if i >= w - 1 and dq[0][1] != last:
            out.append(dq[0])
            last = dq[0][1]
    return out


def methods(toks, declared):
    out, i, n = [], 0, len(toks)
    while i < n:
        if toks[i][1] == "{" and i > 0 and toks[i - 1][1] == ")":
            d, j = 0, i - 1
            while j >= 0:
                if toks[j][1] == ")":
                    d += 1
                elif toks[j][1] == "(":
                    d -= 1
                    if d == 0:
                        break
                j -= 1
            name = toks[j - 1][1] if j > 0 else ""
            if j > 0 and toks[j - 1][0] == "id" and name not in CONTROL_KW:
                depth, k = 0, i
                while k < n:
                    if toks[k][1] == "{":
                        depth += 1
                    elif toks[k][1] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    k += 1
                seq = []
                for t in range(i + 1, k):
                    tk, ts, _ = toks[t]
                    nm = ts.lstrip("@")
                    if tk != "id" or nm in declared or nm in KEYWORDS:
                        continue
                    prev = toks[t - 1][1]
                    if prev == ".":
                        q = toks[t - 2] if t >= 2 else None
                        seq.append(q[1] + "." + nm if q and q[0] == "id" and q[1][:1].isupper() and q[1] not in declared else nm)
                    elif prev == "new":
                        seq.append("new " + nm)
                out.append((name, toks[i][2], toks[k][2] if k < n else toks[i][2], seq))
                i = k + 1
                continue
        i += 1
    return out


def grams(seq, n):
    return {tuple(seq[i:i + n]) for i in range(len(seq) - n + 1)}


def doc_text(path, text):
    return html.unescape(TAG_RE.sub(" ", text)) if path.endswith((".html", ".htm")) else text


def units_of(text):
    for part in re.split(r"[\n\r]+|(?<=[.!?])\s+", text):
        if part.strip():
            yield part.strip()


def words(s):
    return WORD_RE.findall(s.lower())


def content_words(s):
    return [w for w in words(s) if w not in STOP and len(w) > 1]


def excluder(prefixes):
    return lambda p: p.startswith(tuple(prefixes))


def versions(repo, keep, local=False, extra_dir=None, extra_ct=0, extra_prefix="extra/"):
    if is_git(repo):
        blobs = blob_dates(repo, keep)
        order = sorted(blobs, key=lambda s: blobs[s][0])
        for sha, raw in git_read(repo, order):
            ct, path, _ = blobs[sha]
            yield sha, ct, path, text_of(raw)
    if local or not is_git(repo):
        for rel, raw in tree_files(repo, TEXT_EXT):
            if keep(rel):
                yield "local:" + rel, int(os.path.getmtime(os.path.join(repo, rel))), ("[local] " if is_git(repo) else "") + rel, text_of(raw)
    if extra_dir:
        for rel, raw in tree_files(extra_dir, (".cs",)):
            if "PrivateImplementationDetails" not in rel:
                yield "extra:" + rel, extra_ct, extra_prefix + rel, text_of(raw)


def cmd_compare(a):
    modes = {"exact": a.k_exact, "renamed": a.k_renamed}
    skip = excluder(a.exclude)
    code = lambda p: p.endswith(".cs") and not skip(p)
    doc = lambda p: p.endswith((".md", ".txt", ".html")) and not skip(p) and not p.endswith(("TABLE.md", "CLAUDE.md"))
    keep = lambda p: code(p.replace("[local] ", "")) or doc(p.replace("[local] ", ""))
    os.makedirs(a.out, exist_ok=True)
    ect = int(datetime.datetime.strptime(a.suspect_extra_date, "%Y-%m-%d").timestamp())
    print("declared names", flush=True)
    declared = set()
    ctrl_files = {}
    for root in [a.suspect, a.reference] + a.controls + ([a.suspect_extra] if a.suspect_extra else []):
        files = [(r, text_of(t)) for r, t in tree_files(root, (".cs",)) if not skip(r)]
        if root in a.controls:
            ctrl_files[os.path.basename(root.rstrip("/"))] = (root, files)
        for _, t in files:
            declared |= declared_names(tokenize(t))
    vocab = Vocab()
    print("controls", flush=True)
    ctrl_fp = {m: collections.defaultdict(set) for m in modes}
    ctrl_api, ctrl_units = collections.defaultdict(set), []
    for cname, (croot, files) in ctrl_files.items():
        for _, t in files:
            toks = tokenize(t)
            for m, k in modes.items():
                for h, _ in fingerprints(norm_ids(toks, m, declared, vocab), k, a.w):
                    ctrl_fp[m][h].add(cname)
            for _, _, _, seq in methods(toks, declared):
                for g in grams(seq, a.api_n):
                    ctrl_api[g].add(cname)
            ctrl_units.extend((cname, literal_text(s)) for kind, s, _ in toks if kind in ("str", "vstr"))
        for _, raw in tree_files(croot, (".md",)):
            ctrl_units.extend((cname, u) for u in units_of(text_of(raw)))
    print("reference", flush=True)
    r_idx = {m: {} for m in modes}
    r_methods, r_units = {}, {}
    for vid, ct, path, text in versions(a.reference, keep, local=a.reference_local):
        if code(path.replace("[local] ", "")):
            toks = tokenize(text)
            for m, k in modes.items():
                for h, pos in fingerprints(norm_ids(toks, m, declared, vocab), k, a.w):
                    if h not in r_idx[m] or ct < r_idx[m][h][0]:
                        r_idx[m][h] = (ct, path, vid, pos)
            for nm, l1, l2, seq in methods(toks, declared):
                if len(seq) >= a.api_n + 2 and (tuple(seq) not in r_methods or ct < r_methods[tuple(seq)][0]):
                    r_methods[tuple(seq)] = (ct, path, nm, l1, l2, vid)
            units = [literal_text(s) for kind, s, _ in toks if kind in ("str", "vstr")]
        else:
            units = list(units_of(doc_text(path, text)))
        for u in units:
            if len(content_words(u)) >= a.min_words - 1 and len(words(u)) >= a.min_words:
                key = " ".join(words(u))
                if key not in r_units or ct < r_units[key][0]:
                    r_units[key] = (ct, path, u)
    api_index = collections.defaultdict(list)
    r_meth = list(r_methods.items())
    for mi, (seq, _) in enumerate(r_meth):
        for g in grams(list(seq), a.api_n):
            api_index[g].append(mi)
    r_unit_list = [(set(content_words(u)), ct, path, u) for ct, path, u in r_units.values()]
    df = collections.Counter(w for cw, _, _, _ in r_unit_list for w in cw)
    word_index = collections.defaultdict(list)
    for ui, (cw, _, _, _) in enumerate(r_unit_list):
        for w in cw:
            if df[w] <= 400:
                word_index[w].append(ui)
    print("suspect", flush=True)
    regions, api_hits, s_units = [], [], []
    reported = {m: collections.defaultdict(set) for m in modes}
    seen_api = set()
    latest = {}
    for vid, ct, path, text in versions(a.suspect, keep, extra_dir=a.suspect_extra, extra_ct=ect, extra_prefix="extra/"):
        if code(path):
            toks = tokenize(text)
            for m, k in modes.items():
                fps = fingerprints(norm_ids(toks, m, declared, vocab), k, a.w)
                if m == "renamed":
                    latest[path] = {h for h, _ in fps}
                by_ref = collections.defaultdict(list)
                for h, pos in fps:
                    if h in r_idx[m] and h not in reported[m][path]:
                        by_ref[r_idx[m][h][1]].append((pos, h))
                for rpath, its in by_ref.items():
                    its.sort()
                    runs, run = [], [its[0]]
                    for it in its[1:]:
                        if it[0] - run[-1][0] <= 3 * a.w:
                            run.append(it)
                        else:
                            runs.append(run)
                            run = [it]
                    runs.append(run)
                    for run in runs:
                        span = run[-1][0] - run[0][0] + k
                        if span < a.min_span:
                            continue
                        hs = [h for _, h in run]
                        ref = [r_idx[m][h] for h in hs]
                        rvid = collections.Counter(x[2] for x in ref).most_common(1)[0][0]
                        rpos = [x[3] for x in ref if x[2] == rvid]
                        ctrl = collections.Counter(c for h in hs for c in ctrl_fp[m].get(h, ()))
                        regions.append(dict(mode=m, span=span, sct=ct, spath=path, svid=vid, sl=(toks[run[0][0]][2], toks[min(run[-1][0] + k - 1, len(toks) - 1)][2]), rct=min(x[0] for x in ref), rpath=rpath, rvid=rvid, rpos=(min(rpos), max(rpos) + k - 1), ctrl_share=sum(1 for h in hs if h in ctrl_fp[m]) / len(hs), ctrl=",".join(c for c, _ in ctrl.most_common(3))))
                        reported[m][path].update(hs)
            for nm, l1, l2, seq in methods(toks, declared):
                if tuple(seq) in seen_api:
                    continue
                seen_api.add(tuple(seq))
                g = grams(seq, a.api_n)
                if len(g) < a.api_min_shared:
                    continue
                cand = collections.Counter(mi for x in g for mi in set(api_index.get(x, ())))
                if not cand:
                    continue
                mi, shared = cand.most_common(1)[0]
                if shared >= a.api_min_shared and shared / len(g) >= a.api_min_contain:
                    rseq, (rct, rpath, rnm, rl1, rl2, rvid) = r_meth[mi]
                    api_hits.append(dict(contain=shared / len(g), shared=shared, total=len(g), sct=ct, spath=path, snm=nm, sl=(l1, l2), svid=vid, rct=rct, rpath=rpath, rnm=rnm, rl=(rl1, rl2), rvid=rvid, ctrl_share=sum(1 for x in g if x in ctrl_api) / len(g)))
            s_units.extend((ct, path, literal_text(s)) for kind, s, _ in toks if kind in ("str", "vstr"))
        else:
            s_units.extend((ct, path, u) for u in units_of(doc_text(path, text)))
    if a.extra_strings:
        with open(a.extra_strings, encoding="utf-8") as fh:
            next(fh)
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 3:
                    s_units.append((ect, "extra strings: " + p[0], p[2]))
    print("text", flush=True)
    ctrl_sets = [(c, set(content_words(u))) for c, u in ctrl_units if len(content_words(u)) >= a.min_words - 1]
    ctrl_index = collections.defaultdict(list)
    for ci, (_, cw) in enumerate(ctrl_sets):
        for w in cw:
            ctrl_index[w].append(ci)
    text_hits, seen_u = [], set()
    for ct, path, u in sorted(s_units, key=lambda x: x[0]):
        key = " ".join(words(u))
        cw = set(content_words(u))
        if key in seen_u or len(cw) < a.min_words - 1 or len(words(u)) < a.min_words:
            continue
        seen_u.add(key)
        cand = collections.Counter(ui for w in cw for ui in word_index.get(w, ()))
        best = None
        for ui, _ in cand.most_common(20):
            rcw, rct, rpath, ru = r_unit_list[ui]
            jac = len(cw & rcw) / len(cw | rcw)
            if jac >= a.jaccard and (best is None or jac > best[0]):
                best = (jac, rct, rpath, ru)
        if best:
            cc = collections.Counter(ci for w in cw for ci in ctrl_index.get(w, ())[:2000])
            cbest, cname = 0.0, ""
            for ci, _ in cc.most_common(20):
                j = len(cw & ctrl_sets[ci][1]) / len(cw | ctrl_sets[ci][1])
                if j > cbest:
                    cbest, cname = j, ctrl_sets[ci][0]
            text_hits.append(dict(jac=best[0], sct=ct, spath=path, s=u, rct=best[1], rpath=best[2], r=best[3], ctrl=cbest, cname=cname))

    def first(s, r):
        return "reference first" if r < s else ("suspect first" if s < r else "same day")

    regions.sort(key=lambda r: (r["ctrl_share"] > 0.5, -r["span"]))
    api_hits.sort(key=lambda r: (r["ctrl_share"] > 0.5, -r["contain"] * r["shared"]))
    text_hits.sort(key=lambda r: (r["ctrl"] >= r["jac"], -r["jac"]))
    s_latest = set().union(*latest.values()) if latest else set()
    r_tree = set()
    for rel, raw in tree_files(a.reference, (".cs",)):
        if code(rel):
            r_tree.update(h for h, _ in fingerprints(norm_ids(tokenize(text_of(raw)), "renamed", declared, vocab), a.k_renamed, a.w))
    print("\n== background: share of the suspect's latest renamed fingerprints found in each corpus")
    print("   (compare the latest-tree row with the controls; the history row holds every version, so it scores higher by size alone)")
    rows = [("reference (latest tree)", r_tree), ("reference (all history)", set(r_idx["renamed"]))] + [(c, {h for h, cs in ctrl_fp["renamed"].items() if c in cs}) for c in sorted(ctrl_files)]
    for name, fp in rows:
        print("   %-30s %6.2f%%" % (name, 100.0 * len(s_latest & fp) / max(1, len(s_latest))))
    for label, rows_, gen in (("token regions (exact k=%d, renamed k=%d, %d+ tokens)" % (a.k_exact, a.k_renamed, a.min_span), regions, lambda r: r["ctrl_share"] > 0.5), ("method API-order matches", api_hits, lambda r: r["ctrl_share"] > 0.5), ("reworded or copied sentences", text_hits, lambda r: r["ctrl"] >= r["jac"])):
        c = collections.Counter((first(r["sct"], r["rct"]), "also in a control" if gen(r) else "in no control") for r in rows_)
        print("\n== %s: %d" % (label, len(rows_)))
        for k_, n in sorted(c.items()):
            print("   %-16s %-18s %d" % (k_[0], k_[1], n))
    print("   exact-mode regions: %d" % sum(r["mode"] == "exact" for r in regions))
    picked = [r for r in regions if r["ctrl_share"] <= 0.5]
    body = {}
    for repo, vids, extra in ((a.suspect, {r["svid"] for r in picked + api_hits}, a.suspect_extra), (a.reference, {r["rvid"] for r in picked + api_hits}, None)):
        for v in vids:
            if v.startswith("local:"):
                body[v] = text_of(open(os.path.join(repo, v[6:]), "rb").read())
            elif v.startswith("extra:"):
                body[v] = text_of(open(os.path.join(extra, v[6:]), "rb").read())
        for sha, raw in git_read(repo, [v for v in vids if ":" not in v]) if is_git(repo) else []:
            body[sha] = text_of(raw)

    def lines(v, l1, l2, cap=14):
        ls = body[v].split("\n")
        return "\n".join(ls[l1 - 1:min(l2, l1 + cap - 1)]) + ("\n      ..." if l2 - l1 + 1 > cap else "")

    with open(os.path.join(a.out, "snippets.txt"), "w", encoding="utf-8", newline="") as fh:
        for i, r in enumerate(picked):
            rt = tokenize(body[r["rvid"]])
            rl = (rt[r["rpos"][0]][2], rt[min(r["rpos"][1], len(rt) - 1)][2])
            fh.write("== T%d %s %d tok, control share %.0f%% %s, %s\n-- SUSPECT %s %s:%d-%d\n%s\n-- REFERENCE %s %s:%d-%d\n%s\n\n" % (i + 1, r["mode"], r["span"], 100 * r["ctrl_share"], r["ctrl"], first(r["sct"], r["rct"]), day(r["sct"]), r["spath"], r["sl"][0], r["sl"][1], lines(r["svid"], *r["sl"]), day(r["rct"]), r["rpath"], rl[0], rl[1], lines(r["rvid"], *rl)))
        for i, r in enumerate(api_hits):
            fh.write("== A%d API order %.0f%% (%d/%d), control share %.0f%%, %s\n-- SUSPECT %s %s:%d-%d %s()\n%s\n-- REFERENCE %s %s:%d-%d %s()\n%s\n\n" % (i + 1, 100 * r["contain"], r["shared"], r["total"], 100 * r["ctrl_share"], first(r["sct"], r["rct"]), day(r["sct"]), r["spath"], r["sl"][0], r["sl"][1], r["snm"], lines(r["svid"], *r["sl"], 40), day(r["rct"]), r["rpath"], r["rl"][0], r["rl"][1], r["rnm"], lines(r["rvid"], *r["rl"], 40)))
    with open(os.path.join(a.out, "sentences.txt"), "w", encoding="utf-8", newline="") as fh:
        for r in text_hits:
            fh.write("J %.2f (best control %.2f %s) %s\nSUSPECT %s %s: %s\nREFERENCE %s %s: %s\n\n" % (r["jac"], r["ctrl"], r["cname"], first(r["sct"], r["rct"]), day(r["sct"]), r["spath"], r["s"][:300], day(r["rct"]), r["rpath"], r["r"][:300]))
    print("\nwrote snippets.txt and sentences.txt to %s" % a.out)
    return 0


def guids_from(path):
    out = collections.defaultdict(set)
    if path.endswith(".unitypackage"):
        with tarfile.open(path, "r:gz") as t:
            for m in t.getmembers():
                guid, _, leaf = m.name.partition("/")
                if leaf == "pathname":
                    out[guid.lower()].add(t.extractfile(m).read().decode("utf-8").splitlines()[0])
        return out
    if is_git(path):
        lst = [l for l in git(path, "rev-list", "--all", "--objects").split("\n") if l.endswith(".meta") and len(l) > 41]
        for (sha, raw), l in zip(git_read(path, [l[:40] for l in lst]), lst):
            for g in GUID_RE.findall(text_of(raw)):
                out[g.lower()].add(l[41:])
    for rel, raw in tree_files(path, (".meta",)):
        for g in GUID_RE.findall(text_of(raw)):
            out[g.lower()].add(rel)
    return out


def handtyped(g):
    return bool(re.search(r"0123456|1234567|2345678|3456789|456789a|abcdef0|fedcba|9876543|(.)\1{4,}", g)) or len(set(g)) <= 8


def cmd_guids(a):
    sus, ref = collections.defaultdict(set), collections.defaultdict(set)
    for p in a.suspect:
        for g, ps in guids_from(p).items():
            sus[g] |= ps
    for p in a.reference:
        for g, ps in guids_from(p).items():
            ref[g] |= ps
    print("suspect GUIDs: %d   reference GUIDs: %d" % (len(sus), len(ref)))
    shared = sorted(set(sus) & set(ref))
    print("exact shared: %d" % len(shared))
    for g in shared:
        print("  %s  %s  <->  %s" % (g, sorted(sus[g])[0], sorted(ref[g])[0]))
    near = [(x, y) for x in sus for y in ref if x != y and sum(p != q for p, q in zip(x, y)) <= a.near]
    print("near-identical (%d or fewer hex digits differ): %d" % (a.near, len(near)))
    for x, y in near[:20]:
        print("  %s ~ %s" % (x, y))
    for name, d in (("suspect", sus), ("reference", ref)):
        hits = sorted(g for g in d if handtyped(g))
        print("%s GUIDs that look hand-typed: %d" % (name, len(hits)))
        for g in hits[:20]:
            print("  %s  %s" % (g, sorted(d[g])[0]))
    print("A Unity package import replaces any project asset with the same GUID (ImportPackageItem.existingAssetPath), so a shared GUID means one package overwrites the other's file.")
    return 1 if shared else 0


def classify_char(ch, at_start):
    o = ord(ch)
    for name, s in HIDDEN:
        if o in s:
            return "BOM at file start" if (o == 0xFEFF and at_start) else name
    if (o < 32 and ch not in "\t\n\r") or o == 0x7F or 0x80 <= o < 0xA0:
        return "control"
    return None


def scan_hidden(text):
    hits = []
    for ln, line in enumerate(text.split("\n"), 1):
        for col, ch in enumerate(line):
            c = classify_char(ch, ln == 1 and col == 0)
            if c and c != "BOM at file start":
                hits.append((c, ln, col, ch))
        for m in re.finditer(r"[A-Za-z\u0370-\u03FF\u0400-\u04FF]{3,}", line):
            w = m.group()
            if len({"latin" if ord(x) < 0x370 else "greek" if ord(x) < 0x400 else "cyrillic" for x in w}) > 1:
                hits.append(("mixed-script word", ln, m.start(), w))
    return hits


def cmd_hidden(a):
    bad = 0
    for root in a.paths:
        items = []
        if is_git(root):
            blobs = blob_dates(root, lambda p: p.endswith(TEXT_EXT) or os.path.basename(p) in ("LICENSE", ".gitignore"))
            for sha, raw in git_read(root, list(blobs)):
                items.append((blobs[sha], raw))
        else:
            items = [((0, rel, "-"), raw) for rel, raw in tree_files(root, TEXT_EXT)]
        first, visible = {}, collections.Counter()
        for (ct, path, commit), raw in items:
            text = text_of(raw)
            visible.update(ch for ch in text if ord(ch) > 127 and not classify_char(ch, False))
            for cat, ln, col, ch in scan_hidden(text):
                first.setdefault((cat, path, ch), (ct, commit, ln, col))
        print("== %s: %d file versions, %d hidden or unusual (char, file) pairs" % (root, len(items), len(first)))
        for (cat, path, ch), (ct, commit, ln, col) in sorted(first.items(), key=lambda x: x[1])[:a.show]:
            name = ch if cat == "mixed-script word" else "U+%04X %s" % (ord(ch), unicodedata.name(ch, "?"))
            print("   %-18s %s %s %s:%d:%d %s" % (cat, day(ct), commit, path, ln, col + 1, name))
        print("   visible non-ASCII: %s" % (", ".join("U+%04X %s x%d" % (ord(c), unicodedata.name(c, "?").title(), n) for c, n in visible.most_common(10)) or "none"))
        bad += len(first)
    return 1 if bad else 0


def split_ident(name):
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s).replace("_", " ").strip().lower()


def jargon_hits(text, maths=False, rx=None):
    rx = rx or re.compile(r"\b(?:" + JARGON + r")\b", re.I)
    raw = [m.group().lower() for m in rx.finditer(text)]
    cleaned = DOMAIN.sub(" ", text)
    if maths:
        cleaned = MATHS.sub(" ", cleaned)
    return raw, [m.group().lower() for m in rx.finditer(cleaned)]


class Corpus:
    def __init__(self, name):
        self.name = name
        self.units = {s: {} for s in SURFACES}
        self.declared = set()

    def add(self, surface, text, where):
        text = text.strip()
        if text and text not in self.units[surface]:
            self.units[surface][text] = where

    def add_code(self, path, text):
        for m in TOKEN_RE.finditer(text):
            g = m.lastgroup
            if g in ("lc", "bc"):
                body = m.group()
                body = body[3:] if body.startswith("///") else body[2:]
                self.add("comments", body[:-2] if g == "bc" else body, path)
            elif g in ("str", "vstr"):
                t = literal_text(m.group()).strip()
                if re.search(r"[A-Za-z]{2}", t) and len(t) <= 600 and (" " in t or not PATHLIKE.match(t) or re.match(r"^[A-Z][a-z]+$", t)):
                    self.add("ui labels" if len(t.split()) <= 6 else "ui help", t, path)
        for rx in [MENU_RE] + TITLE_RES:
            for m in rx.finditer(text):
                self.add("menus+titles", m.group(1), path)
        self.declared |= declared_names(tokenize(text))

    def finish(self):
        for n in self.declared:
            if len(n) > 2 and not re.match(r"^(P_\d+|_\d+|[A-Za-z]{1,2}\d*)$", n):
                self.add("identifiers", n, "")

    def report(self, rx):
        rows, tops = {}, collections.Counter()
        for s in SURFACES:
            conv = split_ident if s == "identifiers" else (lambda u: u)
            n_words = raw = adj = flagged = 0
            for u in self.units[s]:
                t = conv(u)
                n_words += len(t.split())
                r, aj = jargon_hits(t, maths=s in ("identifiers", "comments"), rx=rx)
                raw += len(r)
                adj += len(aj)
                flagged += bool(aj)
                tops.update(aj)
            rows[s] = (len(self.units[s]), n_words, raw, adj, flagged)
        return rows, tops


def build_corpus(spec, skip):
    name, _, rest = spec.partition("=")
    path, _, mode = rest.partition("@")
    c = Corpus(name)
    code = lambda p: p.endswith(".cs") and not skip(p)
    doc = lambda p: p.endswith((".md", ".txt")) and not skip(p) and not p.endswith(("TABLE.md", "CLAUDE.md"))
    keep = lambda p: code(p) or doc(p)
    cutoff = None
    if mode == "history":
        files = ((p, t) for _, _, p, t in versions(path, keep))
    elif mode.startswith("rev:"):
        files = read_rev(path, mode[4:], keep)
    elif mode.startswith("before:"):
        cutoff = mode[7:]
        files = read_rev(path, last_before(path, cutoff), keep)
    else:
        files = ((r, text_of(t)) for r, t in tree_files(path, (".cs", ".md", ".txt")) if keep(r))
    for p, t in files:
        if code(p):
            c.add_code(p, t)
        else:
            for u in units_of(t):
                c.add("docs", u, p)
    c.finish()
    if is_git(path):
        args = ["log", "--format=%x01%s%n%b", "HEAD" if mode != "history" else "--all"]
        if cutoff:
            args.insert(1, "--before=" + cutoff)
        for msg in git(path, *args).split("\x01"):
            for line in msg.split("\n"):
                if line.strip() and not re.match(r"^(Co-authored-by|Signed-off-by|Merge )", line.strip(), re.I):
                    c.add("commits", line, "")
    return c


def cmd_jargon(a):
    rx = re.compile(r"\b(?:" + ("|".join(l.strip() for l in open(a.wordlist, encoding="utf-8") if l.strip()) if a.wordlist else JARGON) + r")\b", re.I)
    skip = excluder(a.exclude)
    corpora = [build_corpus(s, skip) for s in a.corpus]
    for spec in a.extra_strings or []:
        name, _, tsv = spec.partition("=")
        for c in corpora:
            if c.name == name:
                with open(tsv, encoding="utf-8") as fh:
                    next(fh)
                    for line in fh:
                        p = line.rstrip("\n").split("\t")
                        if len(p) >= 3 and re.search(r"[A-Za-z]{2}", p[2]) and (" " in p[2] or re.match(r"^[A-Z][a-z]+$", p[2])):
                            c.add("ui labels" if len(p[2].split()) <= 6 else "ui help", p[2], "extra")
    print("jargon per 1,000 words (identifiers: per 1,000 names) after third-party terms are set aside; raw count in brackets")
    print("%-34s" % "corpus" + "".join("%16s" % s for s in SURFACES))
    for c in corpora:
        rows, tops = c.report(rx)
        cells = []
        for s in SURFACES:
            n, w, raw, adj, _ = rows[s]
            d = n if s == "identifiers" else w
            cells.append("%7.1f (%4d)" % (1000.0 * adj / d, raw) if d else "-")
        print("%-34s" % c.name[:34] + "".join("%16s" % x for x in cells))
    print("\ntop words and totals:")
    for c in corpora:
        rows, tops = c.report(rx)
        print("  %-32s total %d raw, %d after set-aside: %s" % (c.name[:32], sum(r[2] for r in rows.values()), sum(r[3] for r in rows.values()), ", ".join("%s %d" % kv for kv in tops.most_common(8))))
    if a.hits:
        c = next(x for x in corpora if x.name == a.hits)
        print("\nevery hit in %s (review by hand: Unity terms and 'strip' as a noun are not jargon):" % c.name)
        for s in SURFACES:
            for u, where in sorted(c.units[s].items()):
                r, aj = jargon_hits(split_ident(u) if s == "identifiers" else u, maths=s in ("identifiers", "comments"), rx=rx)
                if r:
                    print("  %-12s [%s]%s  %s  (%s)" % (s, ", ".join(aj) or "-", "" if aj == r else " raw: " + ", ".join(r), u[:160], where))
    return 0


def cmd_markers(a):
    for repo in a.repos:
        print("== %s" % repo)
        people = collections.Counter(git(repo, "log", "--all", "--format=%an | %cn").splitlines())
        print("  authors | committers: %s" % ", ".join("%s x%d" % kv for kv in people.most_common(6)))
        domains = collections.Counter(re.sub(r"[^|@\s]+@", "*@", l) for l in git(repo, "log", "--all", "--format=%ae | %ce").splitlines())
        print("  email domains: %s" % ", ".join("%s x%d" % kv for kv in domains.most_common(4)))
        msgs = git(repo, "log", "--all", "--format=%B").splitlines()
        ai = collections.Counter(l.strip() for l in msgs if AI_WORDS.search(l))
        print("  AI words or trailers in messages: %d%s" % (sum(ai.values()), "".join("\n     %s x%d" % kv for kv in ai.most_common(8))))
        refs = [r for r in git(repo, "for-each-ref", "--format=%(refname)").splitlines() if r]
        print("  AI tool branches: %s" % (", ".join(r for r in refs if AI_BRANCH.search(r)) or "none"))
        files = sorted({p for p in git(repo, "log", "--all", "--name-only", "--format=").splitlines() if p and AI_FILES.search(p)})
        print("  AI config files ever committed: %s" % (", ".join(files) or "none"))
        lic = git(repo, "log", "--all", "--reverse", "--format=%cs %h %s", "--diff-filter=AD", "--", "LICENSE", "LICENSE.md", "LICENSE.txt").strip()
        print("  licence file adds and deletes:%s" % ("".join("\n     " + l for l in lic.splitlines()) or " none"))
        tags = [r[10:] for r in refs if r.startswith("refs/tags/") and re.search(r"(?i)mit|licen|gpl|apache|last|final|closed", r)]
        print("  telling tags: %s" % (", ".join(tags) or "none"))
        rows = [l.split("|", 2) for l in git(repo, "log", "--all", "--format=%ct|%T|%s").splitlines() if l.count("|") >= 2]
        by_ct = collections.defaultdict(list)
        for ct, tree, subj in rows:
            by_ct[ct].append(tree)
        dup = sum(1 for v in by_ct.values() if len(v) > 1)
        same = sum(1 for v in by_ct.values() if len(v) > 1 and len(set(v)) == 1)
        print("  commit objects %d, unique commit times %d, rewritten copies %d (%d with identical trees)" % (len(rows), len(by_ct), dup, same))
        ts = sorted(int(t) for t in by_ct)
        if len(ts) > 1:
            gaps = sorted(b - x for x, b in zip(ts, ts[1:]))
            busiest = collections.Counter(day(t) for t in ts).most_common(1)[0]
            print("  pace: median gap %.1f min, %d gaps under 5 min, busiest day %s (%d commits), span %s to %s" % (gaps[len(gaps) // 2] / 60, sum(g < 300 for g in gaps), busiest[0], busiest[1], day(ts[0]), day(ts[-1])))
        subj = [r[2] for r in rows]
        if subj:
            print("  messages ending in a period: %.0f%%; top openings: %s" % (100.0 * sum(s.endswith(".") for s in subj) / len(subj), ", ".join("%s x%d" % kv for kv in collections.Counter(" ".join(s.split()[:2]) for s in subj).most_common(4))))
        hand = sorted({g for g in guids_from(repo) if handtyped(g)})
        print("  hand-typed-looking GUIDs: %s" % (", ".join(hand) or "none"))
    print("\nNone of these proves or rules out AI use: trailers are optional and history can be rewritten. Report hard markers apart from style signals.")
    return 0


def cmd_apicheck(a):
    cache = a.cache or os.path.join(tempfile.gettempdir(), "provenance_api_index.txt")
    if os.path.exists(cache):
        known = set(open(cache, encoding="utf-8").read().split())
    else:
        known = set()
        if not a.source:
            sys.exit("pass --source with Unity's C# reference source and a .NET base library source (see tools/README.md)")
        for root in a.source:
            for _, raw in tree_files(root, (".cs",)):
                known.update(m.decode() for m in re.findall(rb"\b[A-Za-z_][A-Za-z0-9_]*\b", raw))
        with open(cache, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(sorted(known)))
    print("identifier index: %d names (%s)" % (len(known), cache))
    problems = 0
    for f in expand(a.files, [".cs"]):
        text = text_of(open(f, "rb").read())
        toks = tokenize(text)
        decl = declared_names(toks)
        for body in re.findall(r"\benum\s+\w+[^{]*\{([^}]*)\}", text):
            decl.update(re.findall(r"\b([A-Za-z_]\w*)\b(?:\s*=\s*[^,]+)?\s*(?:,|$)", body))
        unknown = {}
        for i in range(1, len(toks)):
            kind, s, line = toks[i]
            if kind == "id" and toks[i - 1][1] in (".", "?.") and s not in decl and s not in known and s not in KEYWORDS:
                unknown.setdefault(s, line)
        usings = set(re.findall(r"^\s*using\s+([\w.]+)\s*;", text, re.M))
        code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', re.sub(r"//[^\n]*", "", text))
        missing = []
        for ns, names in NEEDS.items():
            if ns in usings:
                continue
            for n in names:
                if (n.startswith(".") and n in code) or (not n.startswith(".") and re.search(r"(?<![\w.])" + re.escape(n) + r"\b", code)):
                    missing.append("%s needs using %s" % (n.strip(".("), ns))
                    if n.startswith("."):
                        break
        print("== %s: %d unknown members, %d missing usings" % (f, len(unknown), len(missing)))
        for name, line in sorted(unknown.items(), key=lambda x: x[1]):
            print("   line %5d  .%s" % (line, name))
        for m in missing:
            print("   " + m)
        problems += len(unknown) + len(missing)
    print("Static only: this does not replace a Unity compile, and it cannot see wrong signatures or wrong behaviour.")
    return 1 if problems else 0


def cmd_overlap(a):
    corp = []
    for spec in a.inputs:
        name, sep, path = spec.partition("=")
        if not sep:
            name, path = os.path.splitext(os.path.basename(spec.rstrip("/\\")))[0], spec
        files = [text_of(open(path, "rb").read())] if os.path.isfile(path) else [text_of(raw) for _, raw in tree_files(path, (".cs",))]
        corp.append((name, files))
    declared = set()
    for _, files in corp:
        for t in files:
            declared |= declared_names(tokenize(t))
    vocab, fps = Vocab(), {}
    for name, files in corp:
        fps[name] = {h for t in files for h, _ in fingerprints(norm_ids(tokenize(t), "renamed", declared, vocab), a.k, a.w)}
    names = [n for n, _ in corp]
    print("share of the row's renamed-token fingerprints also found in the column (k=%d, w=%d)" % (a.k, a.w))
    print("%-24s" % "" + "".join("%12s" % n[:11] for n in names))
    for x in names:
        print("%-24s" % x[:24] + "".join(("%11.2f%%" % (100.0 * len(fps[x] & fps[y]) / max(1, len(fps[x])))) if x != y else "%12s" % "-" for y in names))
    print("fingerprints: " + ", ".join("%s %d" % (n, len(fps[n])) for n in names))
    return 0


SAMPLE = "\n".join([
    "public static class Demo",
    "{",
    "    public static int CountWeightedBones(SkinnedMeshRenderer renderer, float threshold)",
    "    {",
    "        var used = new HashSet<Transform>();",
    "        Mesh mesh = renderer.sharedMesh;",
    "        Transform[] bones = renderer.bones;",
    "        if (mesh == null || bones == null) return 0;",
    "        BoneWeight[] weights = mesh.boneWeights;",
    "        for (int i = 0; i < weights.Length; i++)",
    "        {",
    "            BoneWeight w = weights[i];",
    "            if (w.weight0 > threshold && w.boneIndex0 < bones.Length) used.Add(bones[w.boneIndex0]);",
    "            if (w.weight1 > threshold && w.boneIndex1 < bones.Length) used.Add(bones[w.boneIndex1]);",
    "            if (w.weight2 > threshold && w.boneIndex2 < bones.Length) used.Add(bones[w.boneIndex2]);",
    "            if (w.weight3 > threshold && w.boneIndex3 < bones.Length) used.Add(bones[w.boneIndex3]);",
    "        }",
    "        Debug.Log(renderer.name + \" uses \" + used.Count + \" of \" + bones.Length + \" bones\");",
    "        EditorUtility.SetDirty(renderer);",
    "        AssetDatabase.SaveAssets();",
    "        return used.Count;",
    "    }",
    "}",
])


def cmd_selftest(a):
    results = []
    toks = tokenize(SAMPLE)
    decl = declared_names(toks)
    ren = {n: "q%d" % i for i, n in enumerate(sorted(decl))}
    copy = re.sub(r"\b[A-Za-z_]\w*\b", lambda m: ren.get(m.group(), m.group()), SAMPLE)
    copy = re.sub(r"[ \t]+", " ", copy).replace(";", ";\n").replace("{", "\n{\n")
    allowed = decl | set(ren.values())
    vocab = Vocab()
    for mode, k, want_hi in (("renamed", 20, True), ("exact", 15, False)):
        x = {h for h, _ in fingerprints(norm_ids(tokenize(SAMPLE), mode, allowed, vocab), k, 5)}
        y = {h for h, _ in fingerprints(norm_ids(tokenize(copy), mode, allowed, vocab), k, 5)}
        share = len(x & y) / max(1, len(x))
        results.append(("%s fingerprints on a renamed, reformatted copy: %.0f%%" % (mode, 100 * share), share >= 0.9 if want_hi else share < 0.5))
    m1 = methods(tokenize(SAMPLE), allowed)
    m2 = methods(tokenize(copy), allowed)
    g1, g2 = grams(m1[0][3], 3), grams(m2[0][3], 3) if m2 else set()
    results.append(("API order on the same copy: %.0f%%" % (100.0 * len(g1 & g2) / max(1, len(g1))), bool(g1) and len(g1 & g2) / len(g1) >= 0.9))
    s1 = set(content_words("Drop your avatar here and press Scan to see the rank"))
    s2 = set(content_words("Press Scan after you drop the avatar here to see its rank"))
    s3 = set(content_words("Texture memory is estimated from the format and the mip chain"))
    results.append(("reworded sentence scores %.2f, unrelated %.2f" % (len(s1 & s2) / len(s1 | s2), len(s1 & s3) / len(s1 | s3)), len(s1 & s2) / len(s1 | s2) >= 0.5 > len(s1 & s3) / len(s1 | s3)))
    probe = chr(0xFEFF) + "ok" + chr(0x200B) + "line\nplain " + chr(0x202E) + "x"
    cats = sorted({h[0] for h in scan_hidden(probe)})
    results.append(("hidden characters found: %s (start BOM ignored)" % ", ".join(cats), cats == ["bidi control", "zero-width"]))
    results.append(("near GUID: 2 digits differ", sum(p != q for p, q in zip("7e2c9a14b6d84f01a3c5e8d0f1b24791", "7e2c9a14b6d84f01a3c5e8d0f1b24799")) <= 4))
    results.append(("hand-typed GUID spotted", handtyped("3b8d2e1c4a6f4091b7c5d0e12345678b") and not handtyped("7e2c9a14b6d84f01a3c5e8d0f1b24791")))
    counted = [jargon_hits(t)[1] for t in ("Strip unused bones", "Particle Systems", "Animator culling mode", "Quest Conversion Engine", "Disable motion vectors")]
    results.append(("jargon: %s" % counted, counted == [["strip"], [], [], ["engine"], []]))
    ok = all(r[1] for r in results)
    for text, passed in results:
        print("  %s  %s" % ("PASS" if passed else "FAIL", text))
    print("self-test %s" % ("passed" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("compare", help="strict reuse check of a suspect repo against a reference across full history; controls label matches, never drop them")
    p.add_argument("--suspect", required=True, help="git repo (or folder) that may have copied")
    p.add_argument("--suspect-extra", help="folder of later decompiled suspect code, dated --suspect-extra-date")
    p.add_argument("--suspect-extra-date", default=datetime.date.today().isoformat())
    p.add_argument("--reference", required=True, help="git repo it may have copied from")
    p.add_argument("--reference-local", action="store_true", help="also read the reference's uncommitted working files")
    p.add_argument("--controls", nargs="+", required=True, help="unrelated projects in the same field")
    p.add_argument("--extra-strings", help="TSV with a string in column 3, such as decoded strings of a later build")
    p.add_argument("--exclude", nargs="*", default=DEFAULT_EXCLUDE, help="path prefixes to skip")
    p.add_argument("--out", required=True)
    p.add_argument("--k-exact", type=int, default=15)
    p.add_argument("--k-renamed", type=int, default=20)
    p.add_argument("--w", type=int, default=5)
    p.add_argument("--min-span", type=int, default=30)
    p.add_argument("--api-n", type=int, default=3)
    p.add_argument("--api-min-shared", type=int, default=6)
    p.add_argument("--api-min-contain", type=float, default=0.4)
    p.add_argument("--jaccard", type=float, default=0.5)
    p.add_argument("--min-words", type=int, default=5)
    p.set_defaults(func=cmd_compare)
    p = sub.add_parser("guids", help="Unity GUIDs shared, near-identical or hand-typed between two sides (repos with history, folders, .unitypackage)")
    p.add_argument("--suspect", nargs="+", required=True)
    p.add_argument("--reference", nargs="+", required=True)
    p.add_argument("--near", type=int, default=4, help="hex digits that may differ for a near match")
    p.set_defaults(func=cmd_guids)
    p = sub.add_parser("hidden", help="hidden or unusual Unicode in every version of every text file (git repos) or in folders")
    p.add_argument("paths", nargs="+")
    p.add_argument("--show", type=int, default=15)
    p.set_defaults(func=cmd_hidden)
    p = sub.add_parser("jargon", help="house jargon rate per surface: comments, UI labels and help, menus and window titles, identifiers, commits, docs")
    p.add_argument("--corpus", nargs="+", required=True, help="NAME=PATH, NAME=PATH@history, NAME=PATH@rev:REV or NAME=PATH@before:YYYY-MM-DD (main branch)")
    p.add_argument("--extra-strings", nargs="*", help="NAME=TSV to add decoded strings to a corpus")
    p.add_argument("--wordlist", help="one regex per line; default is the house jargon list")
    p.add_argument("--exclude", nargs="*", default=DEFAULT_EXCLUDE)
    p.add_argument("--hits", help="print every hit for this corpus name")
    p.set_defaults(func=cmd_jargon)
    p = sub.add_parser("markers", help="AI-tool traces in git metadata, licence history, rewritten history and commit pace")
    p.add_argument("repos", nargs="+")
    p.set_defaults(func=cmd_markers)
    p = sub.add_parser("apicheck", help="Unity C# without compiling: members no Unity 2022.3 or BCL source declares, and missing usings")
    p.add_argument("files", nargs="+", help="files, folders or globs")
    p.add_argument("--source", nargs="*", help="source roots for the identifier index: Unity's C# reference source and a .NET base library source")
    p.add_argument("--cache", help="index cache file (default in the temp folder)")
    p.set_defaults(func=cmd_apicheck)
    p = sub.add_parser("overlap", help="pairwise renamed-code overlap between files or folders, for a same-task baseline")
    p.add_argument("inputs", nargs="+", help="NAME=PATH or PATH; a .cs file or a folder of them")
    p.add_argument("--k", type=int, default=40)
    p.add_argument("--w", type=int, default=6)
    p.set_defaults(func=cmd_overlap)
    p = sub.add_parser("selftest", help="plant disguised copies and hidden characters and check every detector finds them")
    p.set_defaults(func=cmd_selftest)
    a = ap.parse_args()
    try:
        return a.func(a)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(main())
