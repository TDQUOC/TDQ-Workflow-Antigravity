#!/usr/bin/env python3
"""Impact radius of a set of changed files: which test modules must run.

Intermediate steps run only the tests of the touched zone plus its impact radius; the full
suite runs at two gates only (QC-F1, and after the last QC fix round). This module computes the
radius. `ban_kinh(files, repo)` is pure: it reads files under `repo`, never runs a subprocess,
never writes, and never imports anything from `hooks/` (hook sources are read with `ast`).

A test module is selected when any of these holds (union):

- (a) it IS a changed test file;
- (b) its source mentions the changed file's repo-relative path (forward or back slashes, or
  split into string segments as in `os.path.join(ROOT, "skills", "x", "SKILL.md")`). Files under
  `skills/`, `agents/`, and data files outside `TOP_DIRS` (e.g. `docs/...`) match by PATH only
  — a bare `SKILL.md` matches every skill (the prototype over-selected 37 modules that way).
  Other files also match by bare file name;
- (c) for a changed `.py` under `scripts/` or `hooks/scripts/`: it mentions, as a word or as
  `name.py`, any module of the reverse transitive import closure (AST, imports inside functions
  included) among those two dirs. Matching the NAME, not only the import, catches tests that
  run hooks through a subprocess (`run_hook("stop_gate.py", ...)`). For a changed non-test
  `.py` directly under `tests/` (e.g. `helper.py`): it belongs to that module's reverse
  transitive import closure among `tests/*.py` (AST imports only — a bare word `helper` is too
  common to match by name);
- (d) it SCANS the top-level dir of a changed file: an AST call to `os.walk`, `os.listdir`,
  `os.scandir`, `glob.glob`, `glob.iglob`, `Path.glob`/`rglob`/`iterdir` whose path expression
  holds a string constant naming that dir. Names are resolved through local assignments, `for`
  targets, `with` targets, attribute assignments and the call sites of the enclosing function,
  so `SKILLS = os.path.join(ROOT, "skills")` then `os.walk(SKILLS)` is caught.

The caller must run the full suite instead (`ly_do_tron_bo` is set, `modules` is every module)
when a changed CODE file or file of unknown kind lies outside `TOP_DIRS` (only the kinds in
`DATA_EXTS` / `DATA_NAMES` count as data — when unsure, run everything; a data file outside
`TOP_DIRS` selects only the tests naming its path, and none when no test does — spec deviation
#1, Q4), a changed `.py` cannot be parsed, or the selection
reaches `NGUONG_TRON_BO` of all modules — at that size one full-suite process is cheaper than
picking, and safer.

Measured by the prototype in the brief (2026-10-03, 126 modules, name + import matching only):
leaf files (`ask_gate.py`, `tdq_bench.py`) 2 modules; `stop_gate.py` 11 (29 s instead of 353.9 s);
`qc.md` 7 (22 s); `_common.py` 38 (30%); the hub `tdq_state.py` / `doc_lint.py` 96-102 (76%+),
where the full suite is the right call. Rule (d) adds the directory scanners on top of that.

CLI (`python scripts/tdq_test.py <command>`):

- `vung-cham [--files F ...] [--repo DIR]`: run the tests of the touched zone. Without
  `--files` the file set is `git diff --name-only <nhanh_goc>...HEAD` plus every uncommitted
  change (staged, unstaged, untracked); `nhanh_goc` comes from `docs/tdq/state.json` (fallback
  `main`). When git fails, or `ban_kinh` gives a reason, the full suite runs instead. The
  selected modules use the same isolated pytest backend as Full. Empty direct
  selection for source tries transitive selection, then full fallback.
  A no-op is SKIP (exit 0); missing execution evidence is INCOMPLETE (exit 1).
  One versioned JSON result goes to the test ledger.
- `tron-bo [--repo DIR]`: collect all pytest/unittest cases and verify execution; exit 0/1. One `tron-bo` row
  (with `failed_modules`), then one `bo-sot` row per red module that no `vung-cham` row of the
  same request selected (none when such a row fell back to the full suite): the radius missed it.
  With no `vung-cham` row for the request at all, no miss is judged; one "radius check skipped"
  line is printed instead.
- `so [--json] [--repo DIR]`: for the active request, the number of `tron-bo` runs, of `bo-sot`
  rows, the missed modules, and the full-suite budget (`dem()`; 2, or 3 after a red `tron-bo`).
- `report --result PATH --out-prefix PATH`: export source-bound JSON/MD/HTML offline.
  The source result is unchanged; FAIL/ERROR/INCOMPLETE sources keep exit 1.

Log service: one ISO-timestamped line per command on stderr, on by default; `TDQ_LOG=0` turns
it off. Only paths, counts and reasons are logged, never file contents.

Both execution commands accept --workers (default auto: min(6, cpu_count)), --parallel (alias 2),
--timeout (shared collection/execution deadline, default 1800), --reuse off|auto,
and --fresh. Full evidence is persisted with a TDQ_RESULT digest marker. The legacy
selected-module Python API retains unittest load_tests in an isolated subprocess.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tdq_state  # noqa: E402 — log service, timestamp, project root (it imports us lazily)
import tdq_ten_lenh  # noqa: E402
import tdq_test_result  # noqa: E402
import tdq_test_manifest  # noqa: E402
import tdq_test_process  # noqa: E402
import tdq_test_receipt  # noqa: E402
import tdq_test_report  # noqa: E402
from tdq_test_process import IsolatedJob  # noqa: E402

TOP_DIRS = frozenset({"scripts", "hooks", "skills", "tests", "agents"})
# Under these top dirs a file matches by path only; so does every file outside `TOP_DIRS`.
PATH_ONLY_DIRS = frozenset({"skills", "agents"})
SOURCE_DIRS = ("scripts", "plugins/tdq-workflow-agy/scripts")
TEST_DIR = "tests"
# Data kinds: outside `TOP_DIRS` these match by path only. Anything else there (`.py .ps1 .sh
# .js .ts .cmd .bat`, or an extension not listed) is code or unknown -> the full suite runs.
DATA_EXTS = frozenset({".md", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".toml", ".csv",
                       ".png", ".svg", ".html", ".htm", ".lock"})
DATA_NAMES = frozenset({".gitignore", ".gitattributes", "LICENSE"})
NGUONG_TRON_BO = 0.6

# Directory-scanning functions -> the module that owns them (a bare name means `from X import f`).
MODULE_SCAN_FUNCS = {"walk": ("os",), "listdir": ("os",), "scandir": ("os",),
                     "glob": ("glob",), "iglob": ("glob",)}
PATH_SCAN_METHODS = frozenset({"glob", "rglob", "iterdir"})
KNOWN_MODULES = frozenset({"os", "glob", "ast", "re", "fnmatch", "pathlib"})
RESOLVE_DEPTH = 5
# Between two path segments in test source: a slash, or a quote-comma-quote / quote-slash-quote
# seam left by `os.path.join(..., "a", "b")` and `Path(...) / "a" / "b"`.
SEGMENT_SEAM = r"""(?:[/\\]+|["']\s*[,/]\s*r?["'])"""


# ---------- paths and the test universe ----------

def chuan_hoa(path):
    """Repo-relative path with forward slashes and no leading `./`."""
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def tat_ca_module(repo):
    """Every `tests/test_*.py` file name, sorted."""
    tests_dir = os.path.join(repo, "tests")
    if not os.path.isdir(tests_dir):
        return []
    return sorted(n for n in os.listdir(tests_dir)
                  if n.startswith("test_") and n.endswith(".py"))


def _doc(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _nguon_test(repo):
    """{test module name: source text}."""
    return {m: _doc(os.path.join(repo, "tests", m)) for m in tat_ca_module(repo)}


# ---------- (b) path mentions ----------

def _in_known_top(path):
    """Return True when `path` lies under `TOP_DIRS` or a configured `SOURCE_DIRS` tree."""
    return path.split("/")[0] in TOP_DIRS or os.path.dirname(path) in SOURCE_DIRS


def _mau_duong_dan(path):
    """Regexes that count as a mention of `path` inside test source."""
    segs = path.split("/")
    patterns = [SEGMENT_SEAM.join(re.escape(s) for s in segs)]
    if len(segs) >= 3:  # the path below the top dir, e.g. `tdq-build/references/qc.md`
        patterns.append(SEGMENT_SEAM.join(re.escape(s) for s in segs[1:]))
    if _in_known_top(path) and segs[0] not in PATH_ONLY_DIRS:
        patterns.append(re.escape(segs[-1]))
    return [re.compile(r"(?<![\w.-])" + p + r"(?![\w-])") for p in patterns]


def chon_theo_duong_dan(path, sources):
    # Every pattern contains the path's last segment literally, so a plain substring test drops
    # most sources before the (slow, lookbehind-anchored) regexes run — same result, ~50x cheaper.
    last = path.split("/")[-1]
    patterns = _mau_duong_dan(path)
    return {m for m, src in sources.items()
            if last in src and any(p.search(src) for p in patterns)}


# ---------- (c) reverse import closure ----------

AST_INDEX_PATH = ("docs", "tdq", "cache", "ast-index.json")
AST_INDEX_VERSION = 1


def _ast_cache_path(repo):
    return os.path.join(repo, *AST_INDEX_PATH)


def _load_ast_cache(repo):
    path = _ast_cache_path(repo)
    empty = {"version": AST_INDEX_VERSION, "entries": {}}
    if not os.path.isfile(path):
        return empty
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        _log("ast-index cache reset (unreadable or corrupt JSON)")
        return empty
    if (not isinstance(data, dict) or data.get("version") != AST_INDEX_VERSION
            or not isinstance(data.get("entries"), dict)):
        _log("ast-index cache reset (invalid schema)")
        return empty
    return data


def _save_ast_cache(repo, cache):
    path = _ast_cache_path(repo)
    folder = os.path.dirname(path)
    tmp_path = None
    try:
        os.makedirs(folder, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=folder, prefix=".ast-index-", suffix=".tmp", delete=False
        ) as fh:
            tmp_path = fh.name
            json.dump(cache, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, path)
    except OSError:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)


def _file_stat_key(full_path):
    try:
        st = os.stat(full_path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def _cache_slot(cache, rel_path, stat_key):
    """Return existing valid cache entry dict or reset a fresh one for `rel_path`."""
    entries = cache["entries"]
    entry = entries.get(rel_path)
    mtime_ns, size = stat_key
    if isinstance(entry, dict) and entry.get("mtime_ns") == mtime_ns and entry.get("size") == size:
        return entry
    fresh = {"mtime_ns": mtime_ns, "size": size}
    entries[rel_path] = fresh
    return fresh


def _imports_for_py(full_path, rel_path, ast_cache, dirty):
    stat_key = _file_stat_key(full_path) if ast_cache is not None else None
    if stat_key is not None:
        slot = _cache_slot(ast_cache, rel_path, stat_key)
        if "imports" in slot:
            return slot["imports"]
    try:
        tree = ast.parse(_doc(full_path))
        imports = sorted(_ten_import(tree))
    except SyntaxError:
        imports = None
    if stat_key is not None:
        slot["imports"] = imports
        dirty[0] = True
    return imports


def _ten_import(tree):
    """Top-level module names a parsed file imports, anywhere in its body."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module and not node.level:
                names.add(node.module.split(".")[0])
            elif not node.module:
                names.update(a.name for a in node.names)
    return names


def do_thi_import(repo, dirs=SOURCE_DIRS, ast_cache=None, _dirty=None):
    """{module name: set of module names it imports} over the `.py` files directly in `dirs`."""
    own_cache = ast_cache is None
    cache = _load_ast_cache(repo) if own_cache else ast_cache
    dirty = [False] if _dirty is None else _dirty
    graph = {}
    for d in dirs:
        folder = os.path.join(repo, *d.split("/"))
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            rel_path = chuan_hoa(f"{d}/{name}")
            imports = _imports_for_py(os.path.join(folder, name), rel_path, cache, dirty)
            if imports is not None:
                graph.setdefault(name[:-3], set()).update(imports)
    if own_cache and dirty[0]:
        _save_ast_cache(repo, cache)
    return graph


def bao_dong_nguoc(start, graph):
    """`start` plus every module that imports it, directly or transitively."""
    closure, frontier = {start}, [start]
    while frontier:
        target = frontier.pop()
        for mod, imports in graph.items():
            if target in imports and mod not in closure:
                closure.add(mod)
                frontier.append(mod)
    return closure


def chon_theo_ten_module(names, sources):
    if not names:
        return set()
    alt = "|".join(re.escape(n) for n in sorted(names))
    pattern = re.compile(r"(?<![\w.])(?:" + alt + r")(?:\.py)?(?!\w)")
    return {m for m, src in sources.items() if pattern.search(src)}


# ---------- (d) directory scanners ----------

class _BangTen(ast.NodeVisitor):
    """name -> expressions it may hold: assignments, loop/with targets, parameters by call site."""

    def __init__(self):
        self.values = {}
        self.params = {}  # function name -> list of parameter names
        self.calls = []

    def _gan(self, target, value):
        if isinstance(target, ast.Name):
            self.values.setdefault(target.id, []).append(value)
        elif isinstance(target, ast.Attribute):
            self.values.setdefault("." + target.attr, []).append(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            same = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
            for i, elt in enumerate(target.elts):
                self._gan(elt, value.elts[i] if same else value)
        elif isinstance(target, ast.Starred):
            self._gan(target.value, value)

    def visit_Assign(self, node):
        for t in node.targets:
            self._gan(t, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self._gan(node.target, node.value)
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        self._gan(node.target, node.value)
        self.generic_visit(node)

    def visit_NamedExpr(self, node):
        self._gan(node.target, node.value)
        self.generic_visit(node)

    def visit_For(self, node):
        self._gan(node.target, node.iter)
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_comprehension(self, node):
        self._gan(node.target, node.iter)
        self.generic_visit(node)

    def visit_withitem(self, node):
        if node.optional_vars is not None:
            self._gan(node.optional_vars, node.context_expr)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        args = node.args
        names = [a.arg for a in args.posonlyargs + args.args]
        self.params[node.name] = names
        for arg, default in zip(reversed(names), reversed(args.defaults)):
            self.values.setdefault(arg, []).append(default)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        self.calls.append(node)
        self.generic_visit(node)

    def gan_tham_so(self):
        """Bind each function parameter to the arguments its call sites pass."""
        for call in self.calls:
            fn = call.func
            fname = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", None)
            names = self.params.get(fname)
            if not names:
                continue
            skip = 1 if isinstance(fn, ast.Attribute) and names[0] in ("self", "cls") else 0
            for name, arg in zip(names[skip:], call.args):
                self.values.setdefault(name, []).append(arg)
            for kw in call.keywords:
                if kw.arg in names:
                    self.values.setdefault(kw.arg, []).append(kw.value)


def _bieu_thuc_quet(call):
    """Path expressions a scanning call reads, or [] when the call is not a scan.

    `os.walk` / `glob.glob` take the path as an argument; `Path.glob` / `rglob` / `iterdir` scan
    their receiver. Any other receiver of `walk` (e.g. `ast.walk(tree)`) is not a scan."""
    fn = call.func
    args = list(call.args) + [kw.value for kw in call.keywords]
    if isinstance(fn, ast.Name):
        return args if fn.id in MODULE_SCAN_FUNCS else []
    if not isinstance(fn, ast.Attribute):
        return []
    receiver = fn.value
    if isinstance(receiver, ast.Name) and receiver.id in MODULE_SCAN_FUNCS.get(fn.attr, ()):
        return args
    if fn.attr in PATH_SCAN_METHODS and not (
            isinstance(receiver, ast.Name) and receiver.id in KNOWN_MODULES):
        return args + [receiver]
    return []


def _hang_chuoi(expr, table, depth=0, seen=None):
    """Every string constant `expr` may hold, following names up to `RESOLVE_DEPTH` levels."""
    seen = set() if seen is None else seen
    found = set()
    for node in ast.walk(expr):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.add(node.value)
            continue
        key = node.id if isinstance(node, ast.Name) else (
            "." + node.attr if isinstance(node, ast.Attribute) else None)
        if key is None or key in seen or depth >= RESOLVE_DEPTH:
            continue
        seen.add(key)
        for value in table.values.get(key, ()):
            found |= _hang_chuoi(value, table, depth + 1, seen)
    return found


def thu_muc_bi_quet(source):
    """Top-level dirs (of `TOP_DIRS`) a test module scans; None when the source does not parse."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    table = _BangTen()
    table.visit(tree)
    table.gan_tham_so()
    dirs = set()
    for call in table.calls:
        for expr in _bieu_thuc_quet(call):
            for const in _hang_chuoi(expr, table):
                first = chuan_hoa(const).split("/")[0]
                if first in TOP_DIRS:
                    dirs.add(first)
    return dirs


def _scan_dirs_cached(name, src, repo, ast_cache, dirty):
    if repo is None or ast_cache is None:
        return thu_muc_bi_quet(src)
    stat_key = _file_stat_key(os.path.join(repo, TEST_DIR, name))
    if stat_key is None:
        return thu_muc_bi_quet(src)
    slot = _cache_slot(ast_cache, f"{TEST_DIR}/{name}", stat_key)
    if "scan_dirs" in slot:
        raw = slot["scan_dirs"]
        return None if raw is None else set(raw)
    scanned = thu_muc_bi_quet(src)
    slot["scan_dirs"] = None if scanned is None else sorted(scanned)
    dirty[0] = True
    return scanned


def chon_theo_quet(top_dirs, sources, repo=None, ast_cache=None, _dirty=None):
    """Test modules that scan any of `top_dirs`; an unparsable test counts as a scanner."""
    chosen = set()
    dirty = [False] if _dirty is None else _dirty
    for m, src in sources.items():
        scanned = _scan_dirs_cached(m, src, repo, ast_cache, dirty)
        if scanned is None or scanned & top_dirs:
            chosen.add(m)
    return chosen


# ---------- the radius ----------

def la_du_lieu(path):
    """True when `path` is a data file by kind (`DATA_NAMES`, or an extension in `DATA_EXTS`)."""
    name = path.rsplit("/", 1)[-1]
    return name in DATA_NAMES or os.path.splitext(name)[1].lower() in DATA_EXTS


def _ly_do_ngoai(paths):
    """Reason to run everything: a code or unknown-kind file outside `TOP_DIRS`; else None."""
    outside = sorted(p for p in paths
                     if not _in_known_top(p) and not la_du_lieu(p))
    if outside:
        return "changed code or unknown-kind file outside %s: %s" % (
            "/ ".join(sorted(TOP_DIRS)) + "/", outside[0])
    return None


def _la_nguon_py(path):
    return path.endswith(".py") and os.path.dirname(path) in SOURCE_DIRS


def _la_module_phu_test(path):
    """A non-test `.py` directly under `tests/` (e.g. `helper.py`): importable by tests."""
    name = path.rsplit("/", 1)[-1]
    return (path.endswith(".py") and os.path.dirname(path) == TEST_DIR
            and not name.startswith("test_"))


def _ly_do_khong_doc_duoc(paths, repo):
    for p in paths:
        if not p.endswith(".py"):
            continue
        full = os.path.join(repo, *p.split("/"))
        if not os.path.isfile(full):
            return "changed .py is missing (deleted or renamed): %s" % p
        try:
            with open(full, encoding="utf-8") as source:
                ast.parse(source.read())
        except (OSError, UnicodeError, SyntaxError):
            return "changed .py cannot be read or parsed: %s" % p
    return None


def _chon(paths, repo, sources, quet=True, truc_tiep=False, ast_cache=None, _dirty=None):
    chosen = set()
    graph = test_graph = None
    for p in paths:
        name = p.rsplit("/", 1)[-1]
        if p.startswith("tests/") and name in sources:
            chosen.add(name)
        chosen |= chon_theo_duong_dan(p, sources)
        if _la_nguon_py(p):
            if truc_tiep:
                chosen |= chon_theo_ten_module({name[:-3]}, sources)
            else:
                graph = do_thi_import(repo, ast_cache=ast_cache, _dirty=_dirty) if graph is None else graph
                chosen |= chon_theo_ten_module(bao_dong_nguoc(name[:-3], graph), sources)
        elif _la_module_phu_test(p):
            if test_graph is None:
                test_graph = do_thi_import(repo, (TEST_DIR,), ast_cache=ast_cache, _dirty=_dirty)
            chosen |= {m + ".py" for m in bao_dong_nguoc(name[:-3], test_graph)
                       if m + ".py" in sources}
    if quet:
        chosen |= chon_theo_quet({p.split("/")[0] for p in paths}, sources,
                                 repo=repo, ast_cache=ast_cache, _dirty=_dirty)
    return chosen


def ban_kinh(files, repo, ep_tron_bo=True, quet=True, truc_tiep=False):
    """(sorted test module names, reason to run the full suite instead or None)."""
    paths = sorted({chuan_hoa(f) for f in files if chuan_hoa(f)})
    everything = tat_ca_module(repo)
    if not paths:
        return [], None
    reason = _ly_do_ngoai(paths) or _ly_do_khong_doc_duoc(paths, repo)
    if reason:
        return everything, reason
    sources = _nguon_test(repo)
    ast_cache = _load_ast_cache(repo)
    dirty = [False]
    chosen = _chon(paths, repo, sources, quet=quet, truc_tiep=truc_tiep,
                   ast_cache=ast_cache, _dirty=dirty)
    if dirty[0]:
        _save_ast_cache(repo, ast_cache)
    if ep_tron_bo and everything and len(chosen) >= NGUONG_TRON_BO * len(everything):
        return everything, "radius %d/%d modules reaches the %d%% threshold" % (
            len(chosen), len(everything), round(NGUONG_TRON_BO * 100))
    return sorted(chosen), None


# ---------- log, state and ledger ----------

STATE_PATH = ("docs", "tdq", "state.json")
LEDGER_PATH = ("docs", "tdq", ".tdq-test.jsonl")
NHANH_GOC_MAC_DINH = "main"
GIT_TIMEOUT = 30


def _now_iso():
    return tdq_state.now_iso()


def _log(message):
    if tdq_state.log_enabled():
        print(f"[{_now_iso()}] tdq_test: {message}", file=sys.stderr)


def _warn(message):
    _log(f"warning: {message}")


def _doc_state(repo):
    """`docs/tdq/state.json` as a dict; {} when missing or corrupt (corrupt is warned)."""
    path = os.path.join(repo, *STATE_PATH)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError) as exc:
        _warn(f"cannot read {'/'.join(STATE_PATH)} ({exc.__class__.__name__}); treated as empty")
        return {}
    if not isinstance(state, dict):
        _warn(f"{'/'.join(STATE_PATH)} is not an object; treated as empty")
        return {}
    return state


def _ghi_so(repo, row):
    """Append one JSON row to the ledger. True when written; never raises."""
    path = os.path.join(repo, *LEDGER_PATH)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
    except OSError as exc:
        _warn(f"cannot write the ledger {'/'.join(LEDGER_PATH)} ({exc.__class__.__name__})")
        return False


def _doc_so(repo):
    """Every valid row of the ledger, in order; a missing ledger is []; bad lines are skipped."""
    path = os.path.join(repo, *LEDGER_PATH)
    if not os.path.isfile(path):
        return []
    rows, bad = [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if isinstance(row, dict):
                    rows.append(row)
                else:
                    bad += 1
    except OSError as exc:
        _warn(f"cannot read the ledger {'/'.join(LEDGER_PATH)} ({exc.__class__.__name__})")
        return []
    if bad:
        _warn(f"skipped {bad} corrupt line(s) in {'/'.join(LEDGER_PATH)}")
    return rows


# ---------- the changed files, from git ----------

def _git(repo, *args):
    """stdout of `git -C repo args...`; raises RuntimeError on any failure."""
    try:
        proc = tdq_ten_lenh.chay_subprocess(["git", "-C", repo, *args], capture_output=True,
                                            timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"git {args[0]} could not run ({exc.__class__.__name__})") from exc
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(f"git {args[0]} failed: {err[0] if err else proc.returncode}")
    return proc.stdout.decode("utf-8", "replace")


def nhanh_goc_mac_dinh(repo):
    """Default base branch: 'dev' when refs/heads/dev exists in the repo, else NHANH_GOC_MAC_DINH."""
    try:
        _git(repo, "show-ref", "--verify", "--quiet", "refs/heads/dev")
        return "dev"
    except RuntimeError:
        return NHANH_GOC_MAC_DINH


def file_doi_git(repo, base):
    """(changed repo-relative paths, reason when git fails or None).

    Committed since `base` (`git diff --name-only base...HEAD`) plus every uncommitted change:
    staged, unstaged and untracked. The ledger itself is left out — the command writes it."""
    try:
        committed = _git(repo, "diff", "--name-only", "-z", f"{base}...HEAD").split("\0")
        status = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    except RuntimeError as exc:
        return [], str(exc)
    uncommitted = []
    entries = status.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        uncommitted.append(entry[3:])
        if entry[0] in "RC":  # with -z the rename source follows as its own entry
            uncommitted.append(entries[i])
            i += 1
    files = {chuan_hoa(p) for p in committed + uncommitted if p.strip()}
    return sorted(f for f in files if f and not _generated_test_path(f)), None


def _generated_test_path(path):
    return (path in {"/".join(LEDGER_PATH), "docs/tdq/.tdq-test.log"}
            or path.startswith("docs/tdq/cache/"))


# ---------- running the modules in one process ----------

def _bo_module_cu(tests_dir, modules):
    """Drop cached test modules imported from another tree, so `discover` loads ours."""
    for m in modules:
        cached = sys.modules.get(m[:-3])
        where = getattr(cached, "__file__", None)
        if cached is not None and (not where or os.path.dirname(os.path.abspath(where))
                                   != os.path.abspath(tests_dir)):
            del sys.modules[m[:-3]]


def chay_module(repo, modules, stream=None):
    """Keep the boolean API; only verified test execution returns True."""
    return chay_module_result(repo, modules, stream=stream)["status"] == "PASS"


def _suite_modules(suite, inventory):
    import unittest
    observed, complete = set(), True
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            modules, mapped = _suite_modules(test, inventory)
            observed.update(modules)
            complete = complete and mapped
        else:
            # Reuse the shared internal mapper for actual discovered test IDs.
            identifier = tdq_test_result._test_id(test)
            module = tdq_test_result._module_for(identifier, inventory)
            complete = complete and module is not None
            if module is not None:
                observed.add(module)
    return sorted(observed), complete


def _run_unittest_suite(suite, modules, stream):
    import unittest  # lazy: see the import note at the top of the module
    runner = unittest.TextTestRunner(stream=stream or sys.stderr, verbosity=1)
    result = unittest.TextTestResult(runner.stream, runner.descriptions,
                                     runner.verbosity)
    runner.resultclass = lambda *args: result
    try:
        runner.run(suite)
    except KeyboardInterrupt:
        parsed = tdq_test_result.from_unittest_result(
            result, modules, exit_code=130)
        parsed["details_complete"] = False
        parsed["reason"] = "Unittest interrupted; " + parsed["reason"]
        return parsed
    except Exception:
        result.addError(unittest.suite._ErrorHolder("<runner>"),
                        sys.exc_info())
        parsed = tdq_test_result.from_unittest_result(result, modules,
                                                     exit_code=1)
        parsed["details_complete"] = False
        parsed["reason"] = "Unittest runner error; " + parsed["reason"]
        return parsed
    return tdq_test_result.from_unittest_result(result, modules)


def _run_unittest_inline(repo, modules, stream=None, *, full=False):
    """Run selected modules and return the shared structured result."""
    import unittest
    if not modules:
        return tdq_test_result.empty_result("unittest", "No test modules")
    tests_dir = os.path.join(repo, "tests")
    _bo_module_cu(tests_dir, modules)
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    try:
        if full:
            suite = loader.discover(tests_dir, pattern="test_*.py",
                                     top_level_dir=tests_dir)
        else:
            for module in modules:
                suite.addTests(loader.discover(
                    tests_dir, pattern=module, top_level_dir=tests_dir))
        observed, mapped = _suite_modules(suite, modules)
        result = _run_unittest_suite(suite, modules, stream)
        result["modules"] = observed
        result["details_complete"] = result["details_complete"] and mapped
        if not mapped:
            result["reason"] += "; Discovered module mapping is incomplete"
    except KeyboardInterrupt:
        result = tdq_test_result.empty_result(
            "unittest", "Unittest collection interrupted", exit_code=130)
    except Exception as exc:
        result = tdq_test_result.empty_result(
            "unittest", f"Runner error: {exc}", status="ERROR")
    _log(f"backend=unittest status={result['status']} "
         f"tests_run={result['tests_run']} reason={result['reason']}")
    return result


def chay_module_result(repo, modules, stream=None, *, full=False):
    """Preserve legacy unittest/load_tests APIs in an isolated child process."""
    if full:
        return chay_tron_bo_result(repo, stream=stream)
    if not modules:
        return tdq_test_result.empty_result("unittest", "No test modules")
    directory = _artifact_directory(repo, _doc_state(repo).get("active_request"), None)
    report = directory / "legacy.json"
    code = ("import json,sys; import tdq_test; from pathlib import Path; "
            "value=tdq_test._run_unittest_inline(sys.argv[1],json.loads(sys.argv[2])); "
            "Path(sys.argv[3]).write_text(json.dumps(value),encoding='utf-8')")
    with IsolatedJob(repo) as job:
        process = job.run([sys.executable, "-c", code, str(repo), json.dumps(modules),
                           str(report)], phase="execution")
    try:
        result = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        result = tdq_test_result.empty_result("unittest", "Legacy child evidence unavailable")
    if process["reason"] != "exited" or not process["cleanup_complete"]:
        _invalidate_result(result, "Legacy child " + process["reason"])
    result.update(action="executed", process={"execution": process},
                  coverage={"complete": False, "diagnostics": ["Legacy unittest has no case manifest"]})
    if stream:
        stream.write(process["stdout"] + process["stderr"])
    return result


# ---------- commands ----------

def _changed_files(args, repo, state):
    if args.files is not None:
        return sorted({chuan_hoa(f) for f in args.files if chuan_hoa(f)}), None
    base = state.get("nhanh_goc") or nhanh_goc_mac_dinh(repo)
    return file_doi_git(repo, base)


def _select_tests(files, repo, can_ep, reason=None):
    if reason:
        return tat_ca_module(repo), reason, "full"
    modules, reason = ban_kinh(files, repo, ep_tron_bo=can_ep,
                               quet=can_ep, truc_tiep=not can_ep)
    if reason:
        return modules, reason, "full"
    if modules:
        return modules, None, "transitive" if can_ep else "direct"
    if not any(not la_du_lieu(path) for path in files):
        return [], None, "none"
    modules, reason = ban_kinh(files, repo, ep_tron_bo=can_ep,
                               quet=can_ep, truc_tiep=False)
    if reason:
        return modules, reason, "full"
    if modules:
        return (modules, "direct selection empty; transitive fallback",
                "transitive")
    return (tat_ca_module(repo), "source has no selected tests; full fallback",
            "full")


def _output_stream(repo, silent):
    if not silent:
        return contextlib.nullcontext(None)
    path = os.path.join(repo, "docs", "tdq", ".tdq-test.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return open(path, "w", encoding="utf-8")


def _ledger_result(result):
    """Keep the ledger small; exact case/source evidence is digest-bound on disk."""
    large = {"manifest", "case_outcomes", "evidence", "evidence_paths",
             "source_before", "source_after", "process", "coverage", "slow_tests"}
    value = {key: item for key, item in result.items() if key not in large}
    value["case_inventory_count"] = len(result.get("manifest", {}).get("case_ids", []))
    value["coverage_summary"] = {key: result.get("coverage", {}).get(key)
                                 for key in ("complete", "counts", "diagnostics")}
    value["source_fingerprints"] = {key: result.get(key, {}).get("key")
                                    for key in ("source_before", "source_after")}
    value["process"] = {phase: {key: item for key, item in facts.items()
                                if key not in {"stdout", "stderr"}}
                        for phase, facts in result.get("process", {}).items()}
    return value


def _record_result(repo, state, kind, result, *, seconds, selection_scope,
                   modules, files=None, fallback=None, radius_complete=None):
    status = result["status"]
    modules = _case_inventory(modules, result.get("manifest", {}))
    row = dict(_ledger_result(result), schema_version=2, ts=_now_iso(), kind=kind,
               request=state.get("active_request"), phase=state.get("phase"),
               files=files or [], modules=result.get("modules", []),
               selected_modules=modules, fallback=fallback,
               ok=None if status == "SKIP" else status == "PASS",
               seconds=float(seconds), selection_scope=selection_scope)
    if radius_complete is not None:
        row["radius_complete"] = radius_complete
    _ghi_so(repo, row)
    _log(f"{kind} backend={result['backend']} scope={selection_scope} "
         f"status={status} tests_run={result['tests_run']} "
         f"details_complete={result['details_complete']} "
         f"fallback={fallback or 'none'} seconds={seconds} "
         f"reason={result['reason']}")


def _print_slow_tests(summary):
    print(f"Slow-test duration quality: {summary['quality']['status']}; "
          f"execution phases={summary['execution_phase_seconds']}s; "
          f"wall={summary['wall_seconds']}s (separate).")
    print("Top20 cases (execution phase seconds)")
    for row in summary["top_cases"]:
        print(f"  {row['duration_seconds']:.6f}  {row['case_id']}  {row['outcome']}")
    if not summary["top_cases"]:
        print("  unavailable")
    print("Top20 modules (execution phase seconds)")
    for row in summary["top_modules"]:
        print(f"  {row['duration_seconds']:.6f}  {row['module']}  cases={row['case_count']}")
    if not summary["top_modules"]:
        print("  unavailable")


def _print_result(result, seconds, scope, *, silent=False, as_json=False):
    if as_json:
        _print_json_result(result, seconds, scope)
        return
    print(f"[TDQ:TEST] {result['status']} — scope={scope} "
          f"backend={result['backend']} tests={result['tests_run']} "
          f"skipped={result['skipped']} in {seconds}s.")
    if not silent and result.get("slow_tests"):
        _print_slow_tests(result["slow_tests"])
    if result.get("result_artifact"):
        print("TDQ_RESULT " + json.dumps(result["result_artifact"], ensure_ascii=False))
    elif result["status"] != "PASS":
        print(f"  {result['reason']}")


def _print_json_result(result, seconds, scope):
    payload = {
        "ok": result["status"] in {"PASS", "SKIP"},
        "status": result["status"],
        "backend": result.get("backend"),
        "scope": scope,
        "tests_run": result.get("tests_run", 0),
        "skipped": result.get("skipped", 0),
        "seconds": seconds,
        "reason": result.get("reason", ""),
        "modules": result.get("modules", []),
        "failed_modules": result.get("failed_modules", []),
        "details_complete": bool(result.get("details_complete", False)),
        "result_artifact": result.get("result_artifact"),
    }
    print(json.dumps(payload, ensure_ascii=False))


def _run_options(args):
    raw_workers = getattr(args, "workers", None)
    parallel = getattr(args, "parallel", False)
    resolved = _worker_count(raw_workers, parallel)
    workers = "auto" if _is_auto_workers(raw_workers, parallel) else resolved
    return {"workers": workers,
            "dist": getattr(args, "dist", DEFAULT_XDIST_DIST),
            "timeout_seconds": getattr(args, "timeout", 1800),
            "fresh": getattr(args, "fresh", False),
            "reuse": getattr(args, "reuse", "off"),
            "artifact_dir": getattr(args, "artifact_dir", None)}


def _print_selection(files, modules, total, scope, reason):
    selection = "full suite" if scope == "full" else scope
    print(f"vung-cham: {len(files)} changed file(s); "
          f"selected {len(modules)}/{total} modules ({selection}): "
          f"{' '.join(modules) or '(none)'}; {reason or 'no fallback'}")
    sys.stdout.flush()


def _print_vung_cham_plan(repo, scope, modules, total, reason, as_json):
    runner = _detect_non_python_runner(repo) or "pytest"
    selectors = ["tests"] if scope == "full" else ["tests/" + m for m in modules]
    if as_json:
        print(json.dumps({
            "scope": scope, "selected": len(modules), "total": total,
            "selectors": selectors, "modules": modules, "reason": reason,
            "runner": runner,
        }, ensure_ascii=False))
        return
    print(f"scope={scope} selected={len(modules)}/{total} "
          f"selectors={','.join(selectors) or '(none)'} "
          f"modules={','.join(modules) or '(none)'} "
          f"reason={reason or 'no fallback'}")


def cmd_vung_cham(args):
    """Run selected tests; distinguish no-op from missing test evidence."""
    start = time.monotonic()
    repo = os.path.abspath(args.repo)
    state = _doc_state(repo)
    can_ep = getattr(args, "ep_tron_bo", False) or (
        state.get("phase") != "implement" and not getattr(args, "khong_ep_tron_bo", False)
    )
    files, reason = _changed_files(args, repo, state)
    modules, reason, scope = _select_tests(files, repo, can_ep, reason)
    if scope == "full":
        modules = _result_inventory(repo)
    as_json = getattr(args, "json", False)
    total = len(_result_inventory(repo)) if getattr(args, "plan_only", False) else len(tat_ca_module(repo))
    if getattr(args, "plan_only", False):
        _print_vung_cham_plan(repo, scope, modules, total, reason, as_json)
        return 0
    silent = getattr(args, "silent", False) or as_json
    if not silent:
        _print_selection(files, modules, total, scope, reason)
    result = _execute_vung_cham(repo, state, scope, modules, args, silent)
    seconds = round(time.monotonic() - start, 2)
    _record_result(repo, state, "vung-cham", result, seconds=seconds,
                   selection_scope=scope, modules=modules, files=files, fallback=reason)
    _print_result(result, seconds, scope, silent=silent, as_json=as_json)
    return 0 if result["status"] in {"PASS", "SKIP"} else 1


def _execute_vung_cham(repo, state, scope, modules, args, silent):
    with _output_stream(repo, silent) as stream:
        if scope == "none":
            return tdq_test_result.empty_result(
                "none", "No changed source or related tests", status="SKIP", exit_code=0)
        selectors = ["tests"] if scope == "full" else ["tests/" + m for m in modules]
        return _run_pytest(repo, modules, stream=stream, selectors=selectors,
                           scope=scope, request=state.get("active_request"),
                           **_run_options(args))


def chay_tron_bo(repo, stream=None, parallel=False):
    """Keep the tuple API; only verified test execution returns True."""
    result = chay_tron_bo_result(repo, stream=stream, parallel=parallel)
    return result["status"] == "PASS", result["failed_modules"]


def _result_inventory(repo):
    tests_dir = os.path.join(repo, "tests")
    return sorted(os.path.relpath(os.path.join(folder, name), tests_dir)
                  .replace("\\", "/")
                  for folder, _, names in os.walk(tests_dir)
                  for name in names
                  if name.startswith("test_") and name.endswith(".py"))


def _case_inventory(inventory, manifest):
    """Map actual collected Python modules, including pytest's *_test.py pattern."""
    modules = set(inventory)
    identifiers = list(manifest.get("case_ids", []))
    identifiers += [item.get("nodeid", "") for item in manifest.get("diagnostics", [])
                    if isinstance(item, dict)]
    for identifier in identifiers:
        path = (identifier or "").partition("::")[0]
        if path.startswith("tests/") and path.endswith(".py"):
            modules.add(path.removeprefix("tests/"))
    return sorted(modules)


_VENV_PROBE_CACHE = {}


def _find_spec_safe(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, OSError, ValueError) as exc:
        _warn(f"pytest dependency check failed: {exc}")
        return False


def _pytest_available(workers=1):
    """Return True when pytest (and xdist for workers > 1) is importable in sys.executable."""
    return _find_spec_safe("pytest") and (workers <= 1 or _find_spec_safe("xdist"))


def _venv_python_candidates(repo):
    """Yield existing `.venv` or `VIRTUAL_ENV` Python executables distinct from `sys.executable`."""
    rels = (("Scripts", "python.exe"),) if os.name == "nt" else (("bin", "python"), ("bin", "python3"))
    roots = [Path(repo) / ".venv"]
    active_venv = os.environ.get("VIRTUAL_ENV", "").strip()
    if active_venv:
        roots.append(Path(active_venv))
    current = os.path.abspath(sys.executable)
    current_real = os.path.realpath(sys.executable)
    prefix_real = os.path.realpath(sys.prefix)
    seen = set()
    for root in roots:
        if os.path.realpath(root) == prefix_real:
            continue
        for rel in rels:
            candidate = root.joinpath(*rel)
            key = os.path.abspath(candidate)
            if (key != current and key not in seen and candidate.is_file()
                    and os.path.realpath(candidate) != current_real):
                seen.add(key)
                yield str(candidate)


def _probe_python_pytest(python_exe):
    """Return (has_pytest, has_xdist) for `python_exe`, cached by path and mtime."""
    try:
        mtime_ns = os.stat(python_exe).st_mtime_ns
    except OSError:
        return False, False
    cache_key = (python_exe, mtime_ns)
    if cache_key in _VENV_PROBE_CACHE:
        return _VENV_PROBE_CACHE[cache_key]
    code = ("import importlib.util,json; "
            "print(json.dumps({m: importlib.util.find_spec(m) is not None for m in ('pytest','xdist')}))")
    try:
        proc = tdq_ten_lenh.chay_subprocess(
            [python_exe, "-c", code], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10,
        )
        data = json.loads(proc.stdout) if proc.returncode == 0 else {}
        caps = (bool(data.get("pytest")), bool(data.get("xdist")))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _warn(f"venv pytest probe failed for {python_exe}: {exc}")
        caps = (False, False)
    _VENV_PROBE_CACHE[cache_key] = caps
    return caps


def _resolve_pytest_env(repo):
    """Return (python_exe, has_pytest, has_xdist), preferring active Python then `.venv`."""
    if _pytest_available(1):
        return sys.executable, True, _pytest_available(2)
    for candidate in _venv_python_candidates(repo):
        cand_pytest, cand_xdist = _probe_python_pytest(candidate)
        if cand_pytest:
            return candidate, True, cand_xdist
    return sys.executable, False, False


def _junit_modules(xml, inventory):
    if not xml:
        return [], False
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError):
        return [], False
    modules, complete = set(), True
    for case in root.iter():
        if case.tag.rsplit("}", 1)[-1] != "testcase":
            continue
        identifier = ".".join(filter(None, (case.get("classname"),
                                             case.get("name"))))
        module = tdq_test_result._module_for(
            identifier, inventory, case.get("file", ""))
        if module is not None:
            modules.add(module)
        else:
            complete = False
    return sorted(modules), complete


def _read_pytest_result(path, exit_code, inventory, output):
    try:
        with open(path, encoding="utf-8") as report:
            xml = report.read()
    except (OSError, UnicodeError) as exc:
        _warn(f"JUnit report unavailable: {exc}")
        xml = None
    result = tdq_test_result.from_junit_xml(
        xml, exit_code, inventory, output=output)
    modules, mapped = _junit_modules(xml, inventory)
    result["modules"] = modules
    result["details_complete"] = result["details_complete"] and mapped
    if not mapped:
        result["reason"] += "; Report module mapping is incomplete"
    return result


def _partial_output(exc):
    parts = [getattr(exc, "stdout", ""), getattr(exc, "stderr", "")]
    return "\n".join(part.decode("utf-8", "replace")
                     if isinstance(part, bytes) else part or ""
                     for part in parts)


def _is_auto_workers(workers, parallel):
    """Return True when workers should default to bounded auto concurrency."""
    return (not parallel
            and (workers is None
                 or (isinstance(workers, str) and workers.strip().lower() == "auto")))


def _auto_worker_limit():
    """Return bounded auto worker count (`min(6, cpu_count)`)."""
    cpus = os.cpu_count()
    return min(6, max(1, cpus if cpus else 1))


def _worker_count(workers, parallel):
    """Resolve explicit or auto worker concurrency (capped at 6)."""
    if parallel:
        if workers is not None:
            raise ValueError("--parallel and --workers cannot be combined")
        return 2
    if workers is None:
        return _auto_worker_limit()
    if isinstance(workers, str):
        if workers.strip().lower() == "auto":
            return _auto_worker_limit()
        raise ValueError("workers must be a positive integer or 'auto'")
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be a positive integer or 'auto'")
    return workers


def _invalidate_result(result, reason):
    if result["status"] not in {"FAIL", "ERROR"}:
        result["status"] = "INCOMPLETE"
    result["details_complete"] = False
    if "coverage" in result:
        result["coverage"]["complete"] = False
    result["reason"] += "; " + reason


def _artifact_directory(repo, request, artifact_dir):
    parent = (Path(artifact_dir) if artifact_dir else
              Path(repo, "docs/tdq/cache/test-runs", hashlib.sha256(
                  str(request).encode()).hexdigest()[:16]))
    path = parent.resolve() / uuid.uuid4().hex
    path.mkdir(parents=True)
    return path


def _artifact_digest(path):
    return {"path": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _persist_result(result, directory):
    # The enclosing API/CLI binds this file's digest, avoiding a recursive hash.
    result.pop("result_artifact", None)
    result["evidence"] = {str(path): _artifact_digest(Path(path))
                          for path in result.get("evidence_paths", [])}
    path = directory / "result.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["result_artifact"] = _artifact_digest(path)


DEFAULT_XDIST_DIST = "loadgroup"
XDIST_DIST_CHOICES = ("no", "load", "loadscope", "loadfile", "loadgroup", "worksteal")


def _pytest_command(job, selectors, workers, report, *, collect=False):
    python_exe = getattr(job, "python_exe", None) or sys.executable
    has_xdist = getattr(job, "has_xdist", None)
    if has_xdist is None:
        has_xdist = _find_spec_safe("xdist")
    command = [python_exe, "-m", "pytest", "-p", "tdq_test_manifest",
               *job.pytest_args(), "-q", "--tb=line", "--rootdir=" + str(job.repo)]
    if has_xdist:
        command += ["-n", str(0 if collect or workers == 1 else workers)]
    if workers > 1 and not collect:
        command += [f"--dist={DEFAULT_XDIST_DIST}"]
    command += ["--junitxml=" + str(report)]
    if collect:
        command.append("--collect-only")
    return command + selectors


def _apply_dist_override(command, workers, phase, dist):
    if dist == DEFAULT_XDIST_DIST or workers <= 1 or phase == "collection":
        return tuple(command)
    default_flag = f"--dist={DEFAULT_XDIST_DIST}"
    return tuple(f"--dist={dist}" if item == default_flag else item for item in command)


def _launch_options(command, python_exe=None):
    """Record only safe scheduling options from the immutable launched command."""
    import argparse
    expected_python = python_exe or sys.executable
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("-n", "--numprocesses", type=int, default=0)
    parser.add_argument("--dist", choices=XDIST_DIST_CHOICES, default="no")
    parser.add_argument("--collect-only", action="store_true")
    launch = {"schema_version": 1, "backend": "pytest", "valid": False,
              "numprocesses": None, "workers": None, "dist": None, "collect_only": None}
    try:
        options, _ = parser.parse_known_args(command[3:])
    except argparse.ArgumentError:
        return launch
    launch.update(numprocesses=options.numprocesses, workers=max(1, options.numprocesses),
                  dist=options.dist, collect_only=options.collect_only,
                  valid=tuple(command[:3]) == (expected_python, "-m", "pytest") and options.numprocesses >= 0)
    return launch


def _launch_matches_request(launch, workers, phase, dist=DEFAULT_XDIST_DIST):
    collect = phase == "collection"
    numprocesses = 0 if collect or workers == 1 else workers
    expected_dist = dist if numprocesses else "no"
    return (launch["valid"] and launch["numprocesses"] == numprocesses
            and launch["dist"] == expected_dist
            and launch["collect_only"] == collect)


def _run_phase(job, directory, selectors, workers, scope, phase, *, dist=DEFAULT_XDIST_DIST):
    sidecar, report = directory / (phase + ".json"), directory / (phase + ".xml")
    job.env.update(TDQ_TEST_MANIFEST_OUTPUT=str(sidecar), TDQ_TEST_SCOPE=scope)
    job.env.pop("TDQ_TEST_FINGERPRINT", None)
    raw_cmd = _pytest_command(job, selectors, workers, report, collect=phase == "collection")
    command = _apply_dist_override(raw_cmd, workers, phase, dist)
    python_exe = getattr(job, "python_exe", None) or sys.executable
    launch = _launch_options(command, python_exe=python_exe)
    if not launch["valid"]:
        raise ValueError("Unsupported pytest launch options")
    process = job.run(command, phase=phase)
    process.update(
        launch_options=launch,
        launch_matches_request=_launch_matches_request(launch, workers, phase, dist=dist),
    )
    for name in ("stdout", "stderr"):
        (directory / (phase + "." + name + ".txt")).write_text(
            process.get(name, ""), encoding="utf-8")
    return process, tdq_test_manifest.load_run_evidence(sidecar)


def _phase_result(directory, phase, process, evidence, inventory, expected=None):
    report = directory / (phase + ".xml")
    output = process.get("stdout", "") + "\n" + process.get("stderr", "")
    try:
        xml = report.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        xml = None
    manifest = evidence["manifest"] if expected is None else expected
    result = tdq_test_result.from_junit_xml(
        xml, process["exit_code"], inventory, output=output, manifest=manifest,
        outcomes=evidence["outcomes"], completed=evidence["completed"])
    result["modules"], mapped = _junit_modules(xml, inventory)
    if not mapped:
        _invalidate_result(result, "Report module mapping is incomplete")
    if expected is not None and evidence["manifest"] != expected:
        _invalidate_result(result, "Collection/execution manifest mismatch")
    if process["reason"] != "exited" or not process["cleanup_complete"]:
        _invalidate_result(result, "Process " + process["reason"] + "; cleanup verified="
                           + str(process["cleanup_complete"]))
    if not process["launch_matches_request"]:
        _invalidate_result(result, "Pytest launch options mismatch")
    return result


def _source_fingerprint(repo, request, environment):
    # Workers are deliberately absent: paired benchmark jobs share this envelope.
    implementation = {"tdq_test": _artifact_digest(Path(__file__)),
                      "tdq_test_process": _artifact_digest(Path(tdq_test_process.__file__)),
                      "tdq_test_report": _artifact_digest(Path(tdq_test_report.__file__))}
    value = tdq_test_receipt.build_fingerprint(
        repo, request, {}, environment=environment, flags={"implementation": implementation})
    value["implementation"] = implementation
    return value


def source_fingerprint(repo, request, *, environment=None):
    """Return the runner's source/runtime envelope without starting a test job."""
    job = IsolatedJob(repo, env=environment)
    return _source_fingerprint(repo, request, dict(job.env))


_PYTEST_CONFIG_FILES = frozenset({"pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini", "conftest.py"})
_CASE_INVENTORY_DIR = ("docs", "tdq", "cache", "case-inventory")


def _ccr_store_dir(repo):
    """Return CCR store path (honoring TDQ_CCR_DIR or repo `docs/tdq/cache/ccr`)."""
    override = os.environ.get("TDQ_CCR_DIR", "").strip()
    return Path(override) if override else (Path(repo) / "docs" / "tdq" / "cache" / "ccr")


def _combine_process_output(process):
    """Join process stdout and stderr cleanly for threshold checks and CCR ingestion."""
    stdout = process.get("stdout", "") or ""
    stderr = process.get("stderr", "") or ""
    if stdout and stderr and not stdout.endswith("\n"):
        return stdout + "\n" + stderr
    return stdout + stderr


def _offload_text_to_ccr(raw_text, repo, phase):
    """Store >32 KB text in tdq_ccr and return (summary, record) or (None, None)."""
    raw_bytes = raw_text.encode("utf-8", errors="replace")
    import tdq_ccr
    if len(raw_bytes) <= tdq_ccr.CCR_MIN_BYTES:
        return None, None
    store_dir = _ccr_store_dir(repo)
    try:
        with tempfile.TemporaryDirectory(prefix="tdq-ccr-") as tmp_dir:
            log_path = Path(tmp_dir) / f"{phase}.log"
            log_path.write_bytes(raw_bytes)
            summary = tdq_ccr.summarize_file(str(log_path), store_dir=store_dir)
    except (OSError, ValueError, TypeError) as exc:
        _warn(f"CCR offload failed for {phase}: {type(exc).__name__}")
        return None, None
    match = re.search(r"CCR_ID=([0-9a-f]{6,64})\b", summary)
    if not match:
        return None, None
    record = {"phase": phase, "id": match.group(1),
              "bytes": len(raw_bytes), "store_dir": str(store_dir)}
    return summary, record


def _offload_process_output(process, repo, phase):
    """Compact >32 KB process output via tdq_ccr while keeping evidence files intact."""
    if not isinstance(process, dict) or "ccr" in process:
        return process.get("ccr") if isinstance(process, dict) else None
    summary, record = _offload_text_to_ccr(_combine_process_output(process), repo, phase)
    if record is None:
        return None
    process["ccr"] = record
    process["stdout"] = summary + "\n"
    process["stderr"] = ""
    return record


def _offload_large_outputs(result, repo):
    """Offload >32 KB stdout/stderr across recorded process phases idempotently."""
    records = []
    for phase, process in result.get("process", {}).items():
        rec = _offload_process_output(process, repo, phase)
        if rec is not None:
            records.append(rec)
    if records:
        result["ccr_records"] = records


def _inventory_cache_key(before, selectors, scope, python_exe):
    """Build deterministic cache key for pytest case inventory."""
    inputs = before.get("inputs", {})
    files = inputs.get("files", {})
    test_files = {k: v for k, v in files.items()
                  if k.startswith("tests/") or k in _PYTEST_CONFIG_FILES}
    payload = {
        "schema_version": 1, "selectors": list(selectors), "scope": scope,
        "python_exe": str(python_exe),
        "packages": inputs.get("runtime", {}).get("packages", []),
        "environment_sha256": inputs.get("environment_sha256", ""),
        "manifest_sha256": before.get("implementation", {}).get("tdq_test_manifest", {}).get("sha256", ""),
        "files": test_files,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _inventory_cache_path(repo, cache_key):
    return Path(repo, *_CASE_INVENTORY_DIR, f"{cache_key[:32]}.json")


def _load_case_inventory(repo, cache_key, scope):
    """Load validated cached manifest or return None on miss/corruption."""
    if not cache_key:
        return None
    path = _inventory_cache_path(repo, cache_key)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _log("case-inventory cache reset (unreadable or corrupt JSON)")
        return None
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("key") != cache_key:
        return None
    manifest = data.get("manifest")
    if not isinstance(manifest, dict) or manifest.get("scope") != scope:
        return None
    if tdq_test_manifest._manifest_issues(manifest):
        return None
    return manifest


def _save_case_inventory(repo, cache_key, manifest):
    """Atomically store validated case inventory under docs/tdq/cache/case-inventory/."""
    if not cache_key:
        return
    path = _inventory_cache_path(repo, cache_key)
    tmp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=".inv-", suffix=".tmp", delete=False
        ) as fh:
            tmp_path = Path(fh.name)
            json.dump({"schema_version": 1, "key": cache_key, "manifest": manifest},
                      fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, path)
    except OSError as exc:
        _warn(f"case-inventory cache write skipped: {type(exc).__name__}")
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _invalidate_case_inventory(repo, cache_key):
    if cache_key:
        with contextlib.suppress(OSError):
            _inventory_cache_path(repo, cache_key).unlink(missing_ok=True)


def _recover_stale_inventory(context):
    """Re-verify collection if a cached inventory differed from dynamic execution collection."""
    job = context["job"]
    _invalidate_case_inventory(job.repo, context.get("inventory_cache_key"))
    col_proc, col_ev = _run_phase(
        job, context["directory"], context["selectors"], context["workers"],
        context["scope"], "collection", dist=context.get("dist", DEFAULT_XDIST_DIST),
    )
    if (col_proc["exit_code"] == 0 and col_ev["manifest"]["complete"]
            and col_proc["cleanup_complete"] and col_proc["launch_matches_request"]):
        _save_case_inventory(job.repo, context.get("inventory_cache_key"), col_ev["manifest"])
        return col_ev["manifest"], col_proc
    return context["manifest"], col_proc


def _execute_cases(context):
    dist = context.get("dist", DEFAULT_XDIST_DIST)
    process, evidence = _run_phase(context["job"], context["directory"],
                                  context["selectors"], context["workers"],
                                  context["scope"], "execution", dist=dist)
    expected, inventory = context["manifest"], context["inventory"]
    extra_collection = None
    if (context.get("manifest_from_cache") and evidence["manifest"] != expected
            and evidence["manifest"]["complete"]
            and process["cleanup_complete"] and process["launch_matches_request"]):
        expected, extra_collection = _recover_stale_inventory(context)
        inventory = _case_inventory(inventory, expected)
    result = _phase_result(context["directory"], "execution", process, evidence,
                           inventory, expected)
    result["process"] = {"execution": process}
    if extra_collection is not None:
        result["process"]["collection"] = extra_collection
    result["evidence_paths"] = [str(path) for path in context["directory"].iterdir()
                                if path.is_file()]
    return result


def _receipt_boundary_error(context, observed, error, elapsed):
    result = observed["result"]
    if result is None:
        result = tdq_test_result.from_case_evidence(
            context["manifest"], [], None, context["inventory"], completed=False)
        result["status"] = "ERROR"
    _invalidate_result(result, f"Receipt boundary error: {type(error).__name__}")
    result.update(action="executed", source_receipt_id=None,
                  receipt_reason="receipt_boundary_error", execution_not_started=not observed["started"],
                  timings={"verify_seconds": max(0, elapsed - observed["seconds"]),
                           "wait_seconds": 0, "execute_seconds": observed["seconds"]})
    return result


def _run_receipted_cases(context):
    started = time.monotonic()
    observed = {"result": None, "started": False, "seconds": 0}
    def execute():
        observed["started"] = True
        clock = time.monotonic()
        try:
            observed["result"] = _execute_cases(context)
            return observed["result"]
        finally:
            observed["seconds"] = time.monotonic() - clock
    job = context["job"]
    flags = {key: context[key] for key in ("workers", "selectors", "scope", "implementation")}
    try:
        return tdq_test_receipt.run_with_receipt(
            job.repo, context["request"], context["manifest"], execute,
            reuse=context["reuse"], fresh=context["fresh"], flags=flags,
            environment=context["environment"],
            timeout_seconds=max(0.001, job.deadline - time.monotonic()))
    except (OSError, ValueError) as error:
        return _receipt_boundary_error(context, observed, error, time.monotonic() - started)


def _collect_and_execute(job, directory, selectors, inventory, options):
    dist = options.get("dist", DEFAULT_XDIST_DIST)
    cache_key = options.get("inventory_cache_key")
    collect_clock = time.perf_counter()
    cached = None if options.get("fresh") else _load_case_inventory(job.repo, cache_key, options["scope"])
    if cached is not None:
        inventory = _case_inventory(inventory, cached)
        context = dict(options, job=job, directory=directory, selectors=selectors,
                       inventory=inventory, manifest=cached, manifest_from_cache=True)
        result = _run_receipted_cases(context)
        collect_seconds = max(1e-6, time.perf_counter() - collect_clock)
    else:
        process, evidence = _run_phase(job, directory, selectors, options["workers"],
                                      options["scope"], "collection", dist=dist)
        manifest = evidence["manifest"]
        inventory = _case_inventory(inventory, manifest)
        if (process["exit_code"] != 0 or not manifest["complete"]
                or not process["cleanup_complete"] or not process["launch_matches_request"]):
            result = _phase_result(directory, "collection", process, evidence, inventory)
            result.update(action="executed", source_receipt_id=None,
                          timings={"verify_seconds": 0, "wait_seconds": 0, "execute_seconds": 0})
        else:
            _save_case_inventory(job.repo, cache_key, manifest)
            context = dict(options, job=job, directory=directory, selectors=selectors,
                           inventory=inventory, manifest=manifest, manifest_from_cache=False)
            result = _run_receipted_cases(context)
        result.setdefault("process", {})["collection"] = process
        collect_seconds = process["duration_seconds"]
    result["run_options"] = {"schema_version": 1, "workers": options["workers"],
                             "reuse": options["reuse"], "fresh": options["fresh"],
                             "timeout_seconds": job.timeout_seconds}
    result["timings"]["collection_seconds"] = collect_seconds
    return result


def _finish_run(result, before, after, directory, verify_seconds, start, repo=None):
    result.update(source_before=before, source_after=after)
    if before != after:
        _invalidate_result(result, "Source/environment changed during runner job")
    result["timings"]["verify_seconds"] += verify_seconds
    result["timings"]["wall_seconds"] = time.monotonic() - start
    paths = result.get("evidence_paths", [])
    paths += [str(path) for path in directory.iterdir() if path.is_file()]
    result["evidence_paths"] = sorted(set(paths))
    _offload_large_outputs(result, repo or directory.parent)
    try:
        result["slow_tests"] = tdq_test_report.summarize_result(result)
        summary = result["slow_tests"]
        _log(f"summary stage=complete cases={summary['case_count']} "
             f"quality={summary['quality']['status']} status={summary['result_status']}")
    except Exception as error:
        # Keep executed evidence and its FAIL verdict on presentation failure.
        result["slow_tests_error"] = {"stage": "summary", "error_type": type(error).__name__}
        _log(f"summary unavailable: error={type(error).__name__}")
        raise tdq_test_report.ReportError("Slow-test summary unavailable") from error
    _persist_result(result, directory)
    return result


def _proof_error_result(result, error, stage, start, verify_seconds):
    reason = f"Runner evidence error at {stage}: {type(error).__name__}"
    if result is None:
        result = tdq_test_result.empty_result("pytest", reason, status="ERROR")
    else:
        _invalidate_result(result, reason)
    result.pop("result_artifact", None)
    result.pop("slow_tests", None)  # Finalization can downgrade the original verdict.
    result["finalization"] = {"complete": False, "stage": stage,
                               "error_type": type(error).__name__, "reason": "runner_evidence_error"}
    timings = result.setdefault("timings", {})
    if stage != "persist":  # _finish_run already adds verification before persisting.
        timings["verify_seconds"] = timings.get("verify_seconds", 0) + verify_seconds
    timings["wall_seconds"] = time.monotonic() - start
    return result


_NON_PY_EXCLUDES = frozenset({
    ".git", "node_modules", ".venv", ".venv-tokens", ".tdq-worktrees",
    "dist", "build", "target", "__pycache__", "docs",
})
_JS_TEST_SUFFIXES = (
    ".test.js", ".test.mjs", ".test.cjs", ".test.ts",
    ".spec.js", ".spec.mjs", ".spec.cjs", ".spec.ts",
)
_JS_RAW_EXTS = (".js", ".mjs", ".cjs", ".ts")


def _js_test_files(repo):
    root = Path(repo)
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in _NON_PY_EXCLUDES)
        rel_dir = Path(folder).relative_to(root).as_posix()
        in_test_dir = rel_dir == "test" or rel_dir.startswith("test/") or rel_dir == "tests" or rel_dir.startswith("tests/")
        for name in sorted(names):
            low = name.lower()
            if low.endswith(_JS_TEST_SUFFIXES) or (in_test_dir and low.endswith(_JS_RAW_EXTS)):
                found.append(f"{rel_dir}/{name}" if rel_dir != "." else name)
    return found


def _has_python_tests(repo):
    tests_dir = Path(repo, "tests")
    if not tests_dir.is_dir():
        return False
    return any(
        name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))
        for _, _, names in os.walk(tests_dir)
        for name in names
    )


def _detect_non_python_runner(repo):
    if _has_python_tests(repo):
        return None
    if Path(repo, "package.json").is_file() or _js_test_files(repo):
        return "node"
    if Path(repo, "Cargo.toml").is_file():
        return "cargo"
    return None


def _parse_node_tap(output, exit_code):
    def _count(label):
        matches = re.findall(rf"(?m)^(?:#|ℹ)\s+{label}\s+(\d+)\b", output)
        return sum(int(m) for m in matches)
    total, passed, failed, skipped = _count("tests"), _count("pass"), _count("fail"), _count("skipped")
    if total == 0 and exit_code == 0:
        return "INCOMPLETE", 0, 0, "node --test produced 0 test cases"
    if exit_code != 0 or failed > 0:
        return "FAIL", max(total, failed), skipped, f"node --test exited {exit_code} (fail={failed})"
    return "PASS", max(total, passed), skipped, f"node --test passed ({passed}/{total})"


def _emit_fallback_output(res, process, repo, stream):
    """Offload >32 KB fallback runner output via tdq_ccr and write to `stream`."""
    rec = _offload_process_output(process, repo, "execution")
    if rec is not None:
        res["ccr_records"] = [rec]
    if stream:
        stream.write(process.get("stdout", "") + ("" if rec else "\n") + process.get("stderr", ""))


def _run_node_tests(repo, *, timeout_seconds=1800, environment=None, stream=None):
    node_bin = shutil.which("node")
    if not node_bin:
        return tdq_test_result.empty_result("node", "node executable unavailable before launch", status="ERROR")
    files = _js_test_files(repo)
    cmd = [node_bin, "--test", *files] if files else [node_bin, "--test"]
    with tdq_test_process.OwnedProcessJob(repo, timeout_seconds=timeout_seconds, env=environment) as job:
        process = job.run(cmd, phase="execution")
    output = process.get("stdout", "") + "\n" + process.get("stderr", "")
    exit_code = process.get("exit_code")
    if process["reason"] != "exited" or not process["cleanup_complete"]:
        res = tdq_test_result.empty_result("node", f"node --test {process['reason']}", status="INCOMPLETE")
        res["process"] = {"execution": process}
    else:
        status, tests_run, skipped, reason = _parse_node_tap(output, exit_code)
        failures = [{"id": "node --test", "kind": "failure", "message": reason, "module": files[0] if files else "node"}] if status in ("FAIL", "ERROR") else []
        res = tdq_test_result._result("node", status, tests_run, skipped, failures, status == "PASS", exit_code, reason)
        res.update(modules=files if status == "PASS" else [], process={"execution": process})
    _emit_fallback_output(res, process, repo, stream)
    return res


def _run_cargo_tests(repo, *, timeout_seconds=1800, environment=None, stream=None):
    cargo_bin = shutil.which("cargo")
    if not cargo_bin:
        return tdq_test_result.empty_result("cargo", "cargo executable unavailable before launch", status="ERROR")
    with tdq_test_process.OwnedProcessJob(repo, timeout_seconds=timeout_seconds, env=environment) as job:
        process = job.run([cargo_bin, "test"], phase="execution")
    output = process.get("stdout", "") + "\n" + process.get("stderr", "")
    exit_code = process.get("exit_code")
    matches = re.findall(r"test result:\s+\w+\.\s+(\d+)\s+passed;\s+(\d+)\s+failed;\s+(\d+)\s+ignored", output)
    passed = sum(int(m[0]) for m in matches)
    failed = sum(int(m[1]) for m in matches)
    skipped = sum(int(m[2]) for m in matches)
    tests_run = passed + failed
    if process["reason"] != "exited" or not process["cleanup_complete"]:
        status, reason = "INCOMPLETE", f"cargo test {process['reason']}"
    elif exit_code != 0 or failed > 0:
        status, reason = "FAIL", f"cargo test exited {exit_code} (failed={failed})"
    elif tests_run == 0:
        status, reason = "INCOMPLETE", "cargo test ran 0 tests"
    else:
        status, reason = "PASS", f"cargo test passed ({passed} passed)"
    failures = [{"id": "cargo test", "kind": "failure", "message": reason, "module": "Cargo.toml"}] if status in ("FAIL", "ERROR") else []
    res = tdq_test_result._result("cargo", status, tests_run, skipped, failures, status == "PASS", exit_code, reason)
    res["process"] = {"execution": process}
    _emit_fallback_output(res, process, repo, stream)
    return res


def _module_uses_pytest(repo, rel_mod):
    text = _doc(os.path.join(repo, "tests", rel_mod))
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "pytest" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "pytest":
            return True
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and any(
            isinstance(p, ast.FunctionDef) and p is node for p in tree.body
        ):
            return True
    return False


def _parse_unittest_output(output):
    ran_m = re.search(r"(?m)^Ran\s+(\d+)\s+test", output)
    tests_run = int(ran_m.group(1)) if ran_m else 0
    skip_m = re.search(r"skipped=(\d+)", output)
    skipped = int(skip_m.group(1)) if skip_m else 0
    fail_m = re.search(r"failures=(\d+)", output)
    err_m = re.search(r"errors=(\d+)", output)
    failures = int(fail_m.group(1)) if fail_m else 0
    errors = int(err_m.group(1)) if err_m else 0
    return tests_run, skipped, failures, errors


def _unittest_verdict(repo, modules, scope, process, tests_run, skipped, failures, errors):
    """Determine (status, reason) for the unittest fallback runner."""
    exit_code = process.get("exit_code")
    if process["reason"] != "exited" or not process["cleanup_complete"]:
        return "INCOMPLETE", f"unittest {process['reason']}"
    if (exit_code, failures, errors) != (0, 0, 0):
        kind = "ERROR" if errors and not failures else "FAIL"
        return kind, f"unittest exited {exit_code}"
    if tests_run in (0, skipped):
        return "INCOMPLETE", "unittest ran 0 non-skipped tests"
    if scope == "full":
        return "INCOMPLETE", "pytest unavailable on host; python3 -m unittest fallback cannot certify full mixed suite"
    if any(_module_uses_pytest(repo, m) for m in modules):
        return "INCOMPLETE", "pytest unavailable on host and selected module requires pytest"
    return "PASS", f"python3 -m unittest fallback passed ({tests_run} tests)"


def _run_unittest_fallback(repo, inventory, scope, *, timeout_seconds=1800, environment=None, stream=None):
    modules = list(inventory or [])
    if scope == "full" or not modules:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"]
    else:
        cmd = [sys.executable, "-m", "unittest", "-v", *("tests/" + m for m in modules)]
    with IsolatedJob(repo, timeout_seconds=timeout_seconds, env=environment) as job:
        process = job.run(cmd, phase="execution")
    output = process.get("stdout", "") + "\n" + process.get("stderr", "")
    tests_run, skipped, failures, errors = _parse_unittest_output(output)
    exit_code = process.get("exit_code")
    status, reason = _unittest_verdict(repo, modules, scope, process, tests_run, skipped, failures, errors)
    failures_list = (
        [{"id": "unittest", "kind": "error" if status == "ERROR" else "failure", "message": reason,
          "module": modules[0] if modules else None}]
        if status in ("FAIL", "ERROR") else []
    )
    res = tdq_test_result._result(
        "unittest", status, tests_run, skipped, failures_list, status == "PASS", exit_code, reason
    )
    res.update(modules=modules if status == "PASS" else [], process={"execution": process})
    _emit_fallback_output(res, process, repo, stream)
    return res


def _validate_pytest_prereqs(repo, workers, dist, *, auto_workers=False, env_caps=None):
    """Validate pytest/xdist availability; auto mode falls back cleanly to 1 worker if xdist is missing."""
    if dist not in XDIST_DIST_CHOICES:
        raise ValueError(f"Unsupported xdist mode: {dist}")
    if isinstance(workers, str) and workers.strip().lower() == "auto":
        auto_workers = True
        workers = _worker_count(workers, False)
    if not Path(repo, "tests").is_dir():
        return tdq_test_result.empty_result("pytest", "No test modules")
    _, has_pytest, has_xdist = env_caps or _resolve_pytest_env(repo)
    if not has_pytest:
        return tdq_test_result.empty_result(
            "pytest", "pytest/xdist unavailable before launch; full evidence required", status="ERROR")
    if workers > 1 and not has_xdist:
        if auto_workers:
            _log("xdist unavailable in target python; falling back to workers=1")
            return None
        return tdq_test_result.empty_result(
            "pytest", "pytest/xdist unavailable before launch; full evidence required", status="ERROR")
    return None


def _try_fallback_runner(repo, inventory, stream, *, workers, dist, scope,
                         timeout_seconds, environment, has_pytest=None):
    if dist not in XDIST_DIST_CHOICES:
        raise ValueError(f"Unsupported xdist mode: {dist}")
    runner = _detect_non_python_runner(repo)
    if runner == "node":
        return _run_node_tests(repo, timeout_seconds=timeout_seconds, environment=environment, stream=stream)
    if runner == "cargo":
        return _run_cargo_tests(repo, timeout_seconds=timeout_seconds, environment=environment, stream=stream)
    if has_pytest is None:
        has_pytest = _pytest_available(1)
    if workers == 1 and Path(repo, "tests").is_dir() and not has_pytest:
        return _run_unittest_fallback(
            repo, inventory, scope, timeout_seconds=timeout_seconds, environment=environment, stream=stream
        )
    return None


def _resolve_pytest_prereq(repo, inventory, stream, *, workers, dist, scope,
                           timeout_seconds, environment, auto_workers=False):
    """Resolve fallback runners, target python/.venv, and auto-worker fallback."""
    if dist not in XDIST_DIST_CHOICES:
        raise ValueError(f"Unsupported xdist mode: {dist}")
    env_caps = _resolve_pytest_env(repo)
    python_exe, has_pytest, has_xdist = env_caps
    effective_workers = workers
    if workers > 1 and not has_xdist and auto_workers:
        effective_workers = 1
        if has_pytest:
            _log("xdist unavailable in target python; falling back to workers=1")
    fallback_res = _try_fallback_runner(
        repo, inventory, stream, workers=effective_workers, dist=dist, scope=scope,
        timeout_seconds=timeout_seconds, environment=environment, has_pytest=has_pytest,
    )
    if fallback_res is not None:
        return fallback_res, effective_workers, python_exe, has_xdist
    check_workers = 1 if (effective_workers == 1 and workers > 1 and auto_workers) else workers
    err = _validate_pytest_prereqs(
        repo, check_workers, dist, auto_workers=auto_workers, env_caps=env_caps,
    )
    return err, effective_workers, python_exe, has_xdist


def _execute_isolated_run(repo, inventory, options, before, directory, job,
                          selectors, start, verify_seconds, job_classification):
    """Execute inside `job`, verify post-state fingerprint, and finish/persist result."""
    stage, result, verifying = "execution", None, 0.0
    try:
        with job:
            result = _collect_and_execute(job, directory, selectors, inventory, options)
            result["source_before"] = before
            result["job_classification"] = job_classification
            result["execution_provenance"] = ("current_job" if result.get("action") == "executed"
                                               else "source_receipt")
            stage = "cleanup"
        stage = "source_after"
        verifying = time.monotonic()
        after = _source_fingerprint(repo, options["request"], options["environment"])
        verify_seconds += time.monotonic() - verifying
        stage = "persist"
        return _finish_run(result, before, after, directory, verify_seconds, start, repo=repo)
    except (OSError, ValueError) as exc:
        if stage == "source_after":
            verify_seconds += time.monotonic() - verifying
        return _proof_error_result(result, exc, stage, start, verify_seconds)


def _run_pytest(repo, inventory, stream=None, *, selectors=None, scope="full",
                workers="auto", dist=DEFAULT_XDIST_DIST, timeout_seconds=1800,
                fresh=False, reuse="off", request=None, artifact_dir=None,
                environment=None, job_classification="correctness",
                auto_workers=None):
    start = time.monotonic()
    if auto_workers is None:
        auto_workers = isinstance(workers, str) and workers.strip().lower() == "auto"
    workers = _worker_count(workers, False) if isinstance(workers, str) else workers
    prereq_err, workers, python_exe, has_xdist = _resolve_pytest_prereq(
        repo, inventory, stream, workers=workers, dist=dist, scope=scope,
        timeout_seconds=timeout_seconds, environment=environment, auto_workers=auto_workers,
    )
    if prereq_err is not None:
        return prereq_err
    result, verify_seconds = None, 0
    try:
        directory = _artifact_directory(repo, request, artifact_dir)
        job = IsolatedJob(repo, timeout_seconds=timeout_seconds, env=environment)
        job.python_exe, job.has_xdist = python_exe, has_xdist
        # Snapshot the exact inherited/overridden envelope before private HOME/TMP
        # are assigned. Partial overrides must not hide inherited feature flags.
        environment = dict(job.env)
        verifying = time.monotonic()
        before = _source_fingerprint(repo, request, environment)
        resolved_selectors = selectors or ["tests"]
        options = {
            "workers": workers, "dist": dist, "scope": scope, "reuse": reuse,
            "fresh": fresh, "request": request, "environment": environment,
            "implementation": before["implementation"],
            "inventory_cache_key": _inventory_cache_key(before, resolved_selectors, scope, python_exe),
        }
        verify_seconds = time.monotonic() - verifying
        result = _execute_isolated_run(
            repo, inventory, options, before, directory, job,
            resolved_selectors, start, verify_seconds, job_classification,
        )
    except (OSError, ValueError) as exc:
        result = _proof_error_result(result, exc, "prepare", start, verify_seconds)
    _offload_large_outputs(result, repo)
    target = stream or sys.stderr
    for process in result.get("process", {}).values():
        target.write(process.get("stdout", "") + process.get("stderr", ""))
    return result


def chay_tron_bo_result(repo, stream=None, parallel=False, *, workers=None,
                        dist=DEFAULT_XDIST_DIST, timeout_seconds=1800, fresh=False,
                        reuse="off", request=None, job_kind=None, artifact_dir=None,
                        environment=None):
    """Run the full mixed suite; optional ledger classification is explicit."""
    auto_workers = _is_auto_workers(workers, parallel)
    workers = _worker_count(workers, parallel)
    if timeout_seconds <= 0 or reuse not in {"off", "auto"}:
        raise ValueError("Invalid timeout or reuse mode")
    if job_kind not in {None, "correctness", "benchmark"}:
        raise ValueError("Invalid job classification")
    state = _doc_state(repo)
    request = state.get("active_request") if request is None else request
    inventory = _result_inventory(repo)
    result = _run_pytest(repo, inventory, stream, workers=workers, dist=dist,
                         timeout_seconds=timeout_seconds, fresh=fresh, reuse=reuse,
                         request=request, artifact_dir=artifact_dir, environment=environment,
                         job_classification=job_kind or "correctness",
                         auto_workers=auto_workers)
    result["job_classification"] = job_kind or "correctness"
    if job_kind is not None:
        state["active_request"] = request
        _record_result(repo, state, "tron-bo", result,
                       seconds=result.get("timings", {}).get("wall_seconds", 0),
                       selection_scope="full", modules=inventory)
    return result


def _radius_rows(rows, request):
    return [row for row in rows if isinstance(row, dict)
            and row.get("kind") == "vung-cham"
            and row.get("request") == request
            and (row.get("schema_version") != 2
                 or row.get("status") != "SKIP")]


def module_bo_sot(rows, request, failed_modules):
    """Failing modules that no `vung-cham` row of `request` ever selected.

    Version 2 compares discovered/reported modules, never a fallback label.
    Legacy rows keep the old convention that fallback meant the full suite.
    Nothing can be judged when the request has no `vung-cham` row at all (e.g. the radius ran
    in other worktrees): a miss needs at least one recorded radius run to compare against."""
    selected = set()
    radius = _radius_rows(rows, request)
    for row in radius:
        if row.get("schema_version") != 2 and row.get("fallback"):
            return []
        mods = row.get("modules")
        if isinstance(mods, list):
            selected.update(m for m in mods if isinstance(m, str))
    if not radius:
        return []
    return sorted(m for m in failed_modules if m not in selected)


def co_vung_cham(rows, request):
    """True when the request has a radius attempt beyond a version 2 no-op."""
    return bool(_radius_rows(rows, request))


def _radius_complete(rows, request, result):
    radius = _radius_rows(rows, request)
    if not radius or not result["details_complete"]:
        return False
    for row in radius:
        if row.get("schema_version") != 2:
            continue
        if row.get("status") == "INCOMPLETE":
            return False
        if not row.get("details_complete"):
            return False
    return True


def _radius_summary(rows, request):
    comparisons = [row for row in rows if isinstance(row, dict)
                   and row.get("request") == request
                   and row.get("kind") == "tron-bo"
                   and row.get("schema_version") == 2]
    if not comparisons:
        return {}
    complete = all(row.get("radius_complete") is True for row in comparisons)
    reason = ("Recorded comparisons have complete failure mapping"
              if complete else "Radius misses are partial or unavailable")
    return {"radius_complete": complete, "radius_reason": reason}


def dem(rows, request):
    """Counts of one request over ledger rows; pure (reads `rows`, changes nothing).

    `ngan_sach` is the full-suite budget: 2 (QC-F1 + after the last fix round), or 3 once a
    red `tron-bo` exists in the request — a red QC-F1 implies a QC fix round."""
    tron_bo = bo_sot = 0
    missed, red = set(), False
    for row in rows:
        if not isinstance(row, dict) or row.get("request") != request:
            continue
        kind = row.get("kind")
        if kind == "tron-bo" and row.get("action") not in {"reused", "joined"}:
            tron_bo += 1
            red = red or row.get("ok") is False
        elif kind == "bo-sot":
            bo_sot += 1
            if isinstance(row.get("module"), str):
                missed.add(row["module"])
    return {"request": request, "tron_bo": tron_bo, "bo_sot": bo_sot,
            "modules_bo_sot": sorted(missed), "ngan_sach": 3 if red else 2,
            **_radius_summary(rows, request)}


def _report_misses(repo, rows, request, result, silent):
    failed = result["failed_modules"]
    missed = module_bo_sot(rows, request, failed)
    for module in missed:
        _ghi_so(repo, {"ts": _now_iso(), "kind": "bo-sot",
                       "request": request, "module": module})
        if not silent:
            print(f"tron-bo: {module} is red but no vung-cham run of "
                  f"request {request} selected it (the radius missed it)")
    if failed and not co_vung_cham(rows, request) and not silent:
        reason = ("radius check skipped: "
                  "no vung-cham run recorded for this request")
        print("tron-bo: " + reason)
        _log(f"tron-bo {reason} request={request}")
    if failed and not silent:
        print(f"tron-bo: red modules: {' '.join(failed)}")
    complete = _radius_complete(rows, request, result)
    if not complete:
        _warn("radius misses are partial or unavailable; "
              "not a zero-miss certificate")
    return complete


def cmd_tron_bo(args):
    """Run the full suite and persist the same verdict shown by the CLI."""
    start = time.monotonic()
    repo = os.path.abspath(args.repo)
    state = _doc_state(repo)
    request = state.get("active_request")
    inventory = _result_inventory(repo)
    as_json = getattr(args, "json", False)
    silent = getattr(args, "silent", False) or as_json
    parallel = getattr(args, "parallel", False)
    if not silent:
        parallel_label = " [parallel xdist]" if parallel else ""
        print(f"tron-bo: running the full suite "
              f"({len(inventory)} modules){parallel_label}")
        sys.stdout.flush()
    with _output_stream(repo, silent) as stream:
        result = chay_tron_bo_result(repo, stream=stream, **_run_options(args))
    seconds = round(time.monotonic() - start, 2)
    rows = _doc_so(repo)
    complete = _radius_complete(rows, request, result)
    _record_result(repo, state, "tron-bo", result, seconds=seconds,
                   selection_scope="full", modules=inventory,
                   radius_complete=complete)
    if result.get("action", "executed") == "executed":
        _report_misses(repo, rows, request, result, silent)
    _print_result(result, seconds, "full", silent=silent, as_json=as_json)
    return 0 if result["status"] == "PASS" else 1


def dem_repo(repo, request):
    """`dem()` over the ledger of `repo` — the entry point `tdq_state.render_next` calls."""
    return dem(_doc_so(repo), request)


def cmd_so(args):
    """Print how many full-suite runs and radius misses the current request has."""
    repo = os.path.abspath(args.repo)
    state = _doc_state(repo)
    request = state.get("active_request")
    counts = dem_repo(repo, request)
    if args.json:
        print(json.dumps(counts, ensure_ascii=False))
    else:
        print(f"request: {request} (phase {state.get('phase')})")
        print(f"full-suite runs: {counts['tron_bo']} of budget {counts['ngan_sach']}")
        print(f"radius misses: {counts['bo_sot']}"
              + (f" ({' '.join(counts['modules_bo_sot'])})" if counts["modules_bo_sot"] else ""))
        if counts.get("radius_complete") is False:
            print("radius statistics: partial or unavailable")
    _log(f"so request={request} tron_bo={counts['tron_bo']} bo_sot={counts['bo_sot']} "
         f"budget={counts['ngan_sach']}")
    return 0


def cmd_report(args):
    """Export an existing result without resolving a project or running tests."""
    try:
        exported = tdq_test_report.export_report(args.result, args.out_prefix)
    except Exception as error:
        reason = f" reason={error}" if isinstance(error, tdq_test_report.ReportError) else ""
        print(f"report failed: input={args.result} prefix={args.out_prefix} "
              f"error={type(error).__name__}{reason}", file=sys.stderr)
        return 1
    status = exported["result_status"]
    payload = {"input_sha256": exported["input_sha256"],
               "result_status": status, "outputs": exported["outputs"]}
    if getattr(args, "json", False):
        print(json.dumps(dict(ok=status in {"PASS", "SKIP"}, **payload), ensure_ascii=False))
    else:
        print("TDQ_REPORT " + json.dumps(payload, ensure_ascii=False))
    return 0 if status in {"PASS", "SKIP"} else 1


def _positive_number(value):
    import argparse
    import math
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be positive and finite")
    return number


SMOKE_ROUTES = (
    {
        "name": "agents",
        "prefixes": ("agents/",),
        "marker": "smoke or e2e",
        "modules": (
            "tests/test_agent_frontmatter.py",
            "tests/test_agy_plugin_validate.py",
            "tests/test_v01030_regression_smoke.py",
        ),
    },
    {
        "name": "tools_patches",
        "prefixes": ("tools/patches/", "tools/build_"),
        "marker": "smoke or e2e",
        "modules": (
            "tests/test_agy_plugin_validate.py",
            "tests/test_build_portable.py",
            "tests/test_v01030_regression_smoke.py",
        ),
    },
    {
        "name": "hooks",
        "prefixes": ("hooks/",),
        "marker": "smoke or e2e",
        "modules": (
            "tests/test_rust_dispatch_parity.py",
            "tests/test_bash_gate.py",
            "tests/test_command_gate.py",
            "tests/test_agy_hooks.py",
            "tests/test_read_gate.py",
        ),
    },
    {
        "name": "scripts_tdq_test",
        "prefixes": ("scripts/tdq_test",),
        "marker": "smoke",
        "modules": (
            "tests/test_tdq_runner_integration.py",
            "tests/test_smoke_e2e_routing.py",
            "tests/test_v01030_regression_smoke.py",
        ),
    },
    {
        "name": "scripts_tdq_state",
        "prefixes": ("scripts/tdq_state",),
        "marker": "smoke",
        "modules": (
            "tests/test_state_muc_qc.py",
            "tests/test_tdq_finish.py",
            "tests/test_command_gate.py",
        ),
    },
    {
        "name": "scripts_doc_lint",
        "prefixes": ("scripts/doc_lint", "scripts/tdq_meta_gate", "scripts/i18n_check"),
        "marker": "smoke",
        "modules": (
            "tests/test_doc_lint_r15.py",
            "tests/test_meta_gate.py",
            "tests/test_i18n_check.py",
        ),
    },
    {
        "name": "scripts_tdq_timing",
        "prefixes": ("scripts/tdq_timing",),
        "marker": "smoke",
        "modules": (
            "tests/test_timing.py",
            "tests/test_phase1_contract.py",
        ),
    },
    {
        "name": "skills",
        "prefixes": ("skills/",),
        "marker": "smoke",
        "modules": (
            "tests/test_token_budget.py",
            "tests/test_i18n_check.py",
            "tests/test_dev_qc_card_rules.py",
            "tests/test_vision_test_loop_doc.py",
        ),
    },
    {
        "name": "docs",
        "prefixes": ("docs/",),
        "marker": "smoke",
        "modules": (
            "tests/test_doc_lint_r15.py",
            "tests/test_devtool_mcp_integration.py",
            "tests/test_i18n_check.py",
        ),
    },
)

DEFAULT_SMOKE_MODULES = (
    "tests/test_smoke_e2e_routing.py",
    "tests/test_tdq_runner_integration.py",
    "tests/test_v01030_regression_smoke.py",
    "tests/test_agent_frontmatter.py",
    "tests/test_doc_lint_r15.py",
)

SMOKE_MARKER_OPTION = (
    "markers=smoke: fast changed-flow smoke tests\n"
    "e2e: end-to-end integration tests\n"
    "slow: slow tests excluded from smoke\n"
    "xdist_group(name): group tests onto the same pytest-xdist worker"
)


def _is_test_module_path(path):
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") and path.endswith(".py") and (
        name.startswith("test_") or name.endswith("_test.py")
    )


def _match_smoke_routes(paths):
    routes, modules, markers = [], [], []
    unmatched = False
    for path in paths:
        matched = [route for route in SMOKE_ROUTES if path.startswith(route["prefixes"])]
        for route in matched:
            routes.append(route["name"])
            modules.extend(route["modules"])
            markers.append(route["marker"])
        if not matched and _is_test_module_path(path):
            routes.append("tests")
            modules.append(path)
            markers.append("smoke")
        elif not matched:
            unmatched = True
    return routes, modules, markers, unmatched


def select_smoke_targets(files, repo=None):
    """Map changed repo paths to deterministic smoke-e2e routes and test targets."""
    paths = sorted({chuan_hoa(f) for f in (files or ()) if chuan_hoa(f)})
    routes, modules, markers, unmatched = _match_smoke_routes(paths)
    fallback = not paths or unmatched or not routes
    if fallback:
        routes.append("default")
        modules.extend(DEFAULT_SMOKE_MODULES)
        markers.append("smoke")
    unique_routes = list(dict.fromkeys(routes))
    unique_modules = list(dict.fromkeys(modules))
    if repo is not None:
        unique_modules = [
            m for m in unique_modules
            if os.path.isfile(os.path.join(repo, *m.split("/")))
        ]
    marker = "smoke or e2e" if any("e2e" in item for item in markers) else "smoke"
    return {
        "routes": unique_routes,
        "modules": unique_modules,
        "marker": marker,
        "fallback": fallback,
        "files": paths,
    }


def _has_marker_config(repo):
    for name in ("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"):
        path = os.path.join(repo, name)
        if os.path.isfile(path):
            text = _doc(path)
            if "markers" in text and "smoke" in text:
                return True
    return False


def _marker_names(marker_expr):
    return tuple(name for name in ("smoke", "e2e") if name in marker_expr)


def _node_has_marker(node, names):
    for child in ast.walk(node):
        if not isinstance(child, ast.Attribute) or child.attr not in names:
            continue
        owner = child.value
        if (isinstance(owner, ast.Attribute) and owner.attr == "mark") or (
                isinstance(owner, ast.Name) and owner.id == "mark"):
            return True
    return False


def _file_has_smoke_marker(path, names):
    try:
        tree = ast.parse(_doc(path))
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if any(_node_has_marker(dec, names) for dec in node.decorator_list):
                return True
        elif isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "pytestmark"
                for target in node.targets) and _node_has_marker(node.value, names):
            return True
    return False


def _marked_smoke_files(repo, marker_expr, candidates=None):
    names = _marker_names(marker_expr)
    if not names:
        return []
    if candidates is None:
        if not os.path.isdir(os.path.join(repo, "tests")):
            return []
        candidates = ["tests/" + item for item in _result_inventory(repo)]
    return [
        rel for rel in candidates
        if _file_has_smoke_marker(os.path.join(repo, *rel.split("/")), names)
    ]


def _marker_flags(repo, flags, marker_expr):
    extra = [] if _has_marker_config(repo) else ["-o", SMOKE_MARKER_OPTION]
    return [*flags, *extra, "-m", marker_expr]


def _smoke_pytest_selectors(repo, plan, *, fail_fast=False):
    flags = ["--tb=short", *(["-x"] if fail_fast else [])]
    modules = plan["modules"]
    if not plan["fallback"] and modules:
        marked = _marked_smoke_files(repo, plan["marker"], modules)
        if marked:
            return [*_marker_flags(repo, flags, plan["marker"]), *marked], marked
        return [*flags, *modules], modules
    marked = _marked_smoke_files(repo, plan["marker"])
    if marked:
        return [*_marker_flags(repo, flags, plan["marker"]), "tests"], marked
    targets = modules or ["tests"]
    return [*flags, *targets], modules or _result_inventory(repo)


def _print_smoke_plan(plan, selectors, targets, reason):
    _log(f"smoke-e2e plan routes={','.join(plan['routes'])} "
         f"marker={plan['marker']} targets={len(targets)}")
    names = ",".join(m.removeprefix("tests/") for m in targets) or "(none)"
    selector_text = ",".join(s.replace("\n", "; ") for s in selectors)
    print(f"scope=smoke-e2e routes={','.join(plan['routes'])} "
          f"marker={plan['marker']} selectors={selector_text} "
          f"modules={names} reason={reason or 'no fallback'}")


def cmd_smoke_e2e(args):
    """Run changed-flow smoke/e2e tests using deterministic SMOKE_ROUTES."""
    start = time.monotonic()
    repo = os.path.abspath(args.repo)
    state = _doc_state(repo)
    if getattr(args, "changed", False) and getattr(args, "files", None) is not None:
        raise ValueError("--changed and --files cannot be combined")
    files, git_reason = _changed_files(args, repo, state)
    plan = select_smoke_targets([] if git_reason else files, repo=repo)
    selectors, targets = _smoke_pytest_selectors(
        repo, plan, fail_fast=getattr(args, "fail_fast", False),
    )
    reason = git_reason or ("default smoke fallback" if plan["fallback"] else None)
    as_json = getattr(args, "json", False)
    if getattr(args, "plan_only", False):
        if as_json:
            print(json.dumps({"scope": "smoke-e2e", "plan": plan, "selectors": selectors, "targets": targets, "reason": reason}, ensure_ascii=False))
        else:
            _print_smoke_plan(plan, selectors, targets, reason)
        return 0
    silent = getattr(args, "silent", False) or as_json
    inventory = _result_inventory(repo)
    with _output_stream(repo, silent) as stream:
        result = _run_pytest(repo, inventory, stream=stream, selectors=selectors,
                             scope="selected", request=state.get("active_request"),
                             **_run_options(args))
    seconds = round(time.monotonic() - start, 2)
    modules = [m.removeprefix("tests/") for m in targets]
    _record_result(repo, state, "smoke-e2e", result, seconds=seconds,
                   selection_scope="smoke-e2e", modules=modules,
                   files=plan["files"], fallback=reason)
    _print_result(result, seconds, "smoke-e2e", silent=silent, as_json=as_json)
    return 0 if result["status"] == "PASS" else 1


def _positive_workers(value):
    import argparse
    if isinstance(value, str) and value.strip().lower() == "auto":
        return "auto"
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("workers must be a positive integer or 'auto'") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("workers must be a positive integer or 'auto'")
    return number


def _add_run_options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--workers", type=_positive_workers, default=None,
                       help="bounded worker count or 'auto' (default: auto, min(6, cpu_count))")
    group.add_argument("--parallel", "-n", action="store_true", default=False,
                       help="compatibility alias for two workers")
    parser.add_argument("--dist", choices=XDIST_DIST_CHOICES, default=DEFAULT_XDIST_DIST,
                        help="pytest-xdist distribution mode (default: loadgroup)")
    parser.add_argument("--timeout", "--timeout-seconds", dest="timeout",
                        type=_positive_number, default=1800,
                        help="shared collection/execution deadline in seconds")
    parser.add_argument("--reuse", choices=("off", "auto"), default="off")
    parser.add_argument("--fresh", action="store_true", help="require fresh execution")
    parser.add_argument("--artifact-dir", default=None, help="persistent evidence parent directory")


def _add_smoke_subparser(sub, common):
    p = sub.add_parser("smoke-e2e", parents=[common],
                       help="run changed-flow smoke and e2e tests via deterministic routes")
    targets = p.add_mutually_exclusive_group()
    targets.add_argument("--changed", action="store_true", default=False,
                         help="select smoke routes from git diff against base branch (default)")
    targets.add_argument("--files", nargs="*", default=None,
                         help="explicit changed files to map through SMOKE_ROUTES")
    p.add_argument("--plan-only", action="store_true",
                   help="print matched smoke routes, marker, and selectors without running tests")
    p.add_argument("--fail-fast", "-x", action="store_true", default=False,
                   help="stop on first test failure")
    _add_run_options(p)
    p.set_defaults(func=cmd_smoke_e2e)


def main(argv=None):
    import argparse  # lazy: see the import note at the top of the module
    import utf8_io  # noqa: F401 — imported for its side effect: stdout/stderr become UTF-8
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=None,
                        help="repo root (default: the project root found from cwd)")
    common.add_argument("--silent", action="store_true",
                        help="write detailed output to log file, print <= 2 summary lines to terminal")
    common.add_argument("--json", action="store_true", default=False,
                        help="print machine-readable JSON output")
    parser = argparse.ArgumentParser(
        prog="tdq_test.py", description="Run the tests a change can reach.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("vung-cham", parents=[common], help="run the tests of the touched zone and its radius")
    p.add_argument("--files", nargs="*", default=None,
                   help="changed files (default: from git against nhanh_goc)")
    p.add_argument("--ep-tron-bo", action="store_true", default=False,
                   help="ép chạy toàn bộ suite khi vượt ngưỡng radius (mặc định tắt trong phase implement)")
    p.add_argument("--khong-ep-tron-bo", action="store_true", default=False,
                   help="không ép chạy toàn bộ suite ngay cả ngoài phase implement")
    p.add_argument("--plan-only", action="store_true",
                   help="print selected scope, selectors and reason without running tests")
    _add_run_options(p)
    p.set_defaults(func=cmd_vung_cham)
    _add_smoke_subparser(sub, common)
    p = sub.add_parser("tron-bo", parents=[common], help="run the full mixed suite and log misses")
    _add_run_options(p)
    p.set_defaults(func=cmd_tron_bo)
    p = sub.add_parser("so", parents=[common], help="count full-suite runs and radius misses of the request")
    p.set_defaults(func=cmd_so)
    p = sub.add_parser("report", help="export a saved result as JSON/MD/HTML without running tests")
    p.add_argument("--result", required=True, help="saved result JSON input")
    p.add_argument("--out-prefix", required=True, help="output prefix for .json, .md and .html")
    p.add_argument("--json", action="store_true", default=False, help="print machine-readable JSON output")
    p.set_defaults(func=cmd_report)
    args = parser.parse_args(argv)
    if args.command == "report":
        return args.func(args)
    if args.repo is None:
        args.repo = tdq_state.resolve_project_dir(os.getcwd())
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
