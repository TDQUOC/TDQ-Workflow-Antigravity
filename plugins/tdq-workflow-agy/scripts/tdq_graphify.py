"""Run TDQ's full Graphify transaction and verify its provenance (stdlib only)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import utf8_io  # noqa: F401,E402

MANIFEST = Path("graphify-out") / "tdq-full-manifest.json"
STAT_CACHE = Path("graphify-out") / "cache" / "tdq-stat-cache.json"
BUILD_FILE = Path("graphify-out") / ".graphify_build.json"
GRAPH_FILE = Path("graphify-out") / "graph.json"
WIKI_INDEX = Path("graphify-out") / "wiki" / "index.md"
OUTPUT_DIRS = {
    ".git", ".venv", "__pycache__", ".tdq-worktrees",
    "docs", "graphify-out", "node_modules", "plugins", "target",
}
CODE_SUFFIXES = frozenset({
    ".c", ".cc", ".cpp", ".cs", ".go", ".h", ".java", ".js", ".jsx",
    ".kt", ".php", ".py", ".rb", ".rs", ".sh", ".swift", ".ts", ".tsx",
})
INPUT_SUFFIXES = set(CODE_SUFFIXES) | {
    ".adoc", ".html", ".json", ".md", ".mdx", ".org", ".rst", ".txt", ".yaml", ".yml",
}
CONFIG_NAMES = {".graphifyignore", "graphify.yaml", "graphify.yml"}


@dataclass(frozen=True)
class Outcome:
    ok: bool
    stale: bool
    message: str


@dataclass(frozen=True)
class _IgnoreRule:
    negate: bool
    dir_only: bool
    anchored: bool
    regex: re.Pattern[str]


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_digest(items):
    body = "\n".join(f"{name}\0{value}" for name, value in sorted(items.items()))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _read_char_class(pattern, start):
    """Consume a [...] character class from pattern, returning (regex_fragment, next_index)."""
    end = pattern.find("]", start + 1)
    if end == -1:
        return re.escape("["), start + 1
    body = pattern[start + 1 : end]
    if body.startswith("!"):
        body = "^" + body[1:]
    return f"[{body}]", end + 1


def _glob_to_regex(pattern):
    """Translate a gitignore-style glob pattern into an anchored compiled regex."""
    parts = ["^"]
    idx, length = 0, len(pattern)
    while idx < length:
        if pattern[idx : idx + 3] == "**/":
            parts.append("(?:.*/)?")
            idx += 3
        elif pattern[idx : idx + 2] == "**":
            parts.append(".*")
            idx += 2
        elif pattern[idx] == "*":
            parts.append("[^/]*")
            idx += 1
        elif pattern[idx] == "?":
            parts.append("[^/]")
            idx += 1
        elif pattern[idx] == "[":
            frag, idx = _read_char_class(pattern, idx)
            parts.append(frag)
        else:
            parts.append(re.escape(pattern[idx]))
            idx += 1
    parts.append("$")
    return re.compile("".join(parts))


def _parse_ignore_line(raw_line):
    """Parse one .graphifyignore line into an _IgnoreRule or None."""
    line = raw_line.strip()
    if not line or line.startswith("#"):
        return None
    negate = line.startswith("!")
    if negate:
        line = line[1:]
    if line.startswith("\\#") or line.startswith("\\!"):
        line = line[1:]
    line = line.replace("\\", "/")
    dir_only = line.endswith("/")
    line = line.rstrip("/")
    if not line:
        return None
    anchored = "/" in line
    line = line.lstrip("/")
    return _IgnoreRule(negate=negate, dir_only=dir_only, anchored=anchored, regex=_glob_to_regex(line))


def _load_ignore_rules(root):
    """Load and compile exclusion rules from root/.graphifyignore if present."""
    ignore_path = root / ".graphifyignore"
    if not ignore_path.is_file():
        return ()
    try:
        lines = ignore_path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        _log(f".graphifyignore unreadable: {error}")
        return ()
    rules = []
    for raw in lines:
        rule = _parse_ignore_line(raw)
        if rule is not None:
            rules.append(rule)
    return tuple(rules)


def _is_ignored(rel_posix, is_dir, rules):
    """Return True when the last matching .graphifyignore rule excludes rel_posix."""
    if not rules:
        return False
    name = rel_posix.rsplit("/", 1)[-1]
    ignored = False
    for rule in rules:
        if rule.dir_only and not is_dir:
            continue
        target = rel_posix if rule.anchored else name
        if rule.regex.match(target):
            ignored = not rule.negate
    return ignored


def _collect_dir_files(dirpath, rel_prefix, filenames, allowed, rules):
    """Return sorted allowed non-ignored file paths inside dirpath."""
    matched = []
    for fname in sorted(filenames):
        cand = Path(dirpath) / fname
        if cand.suffix.lower() in allowed and cand.is_file():
            if not _is_ignored(rel_prefix + fname, False, rules):
                matched.append(cand)
    return matched


def input_files(project, *, code_only=False):
    """Return source (and optional doc/data) inputs, respecting OUTPUT_DIRS and .graphifyignore."""
    root = Path(project)
    if not root.is_dir():
        return []
    allowed = CODE_SUFFIXES if code_only else INPUT_SUFFIXES
    rules = _load_ignore_rules(root)
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        rel_prefix = "" if rel_dir == Path(".") else rel_dir.as_posix() + "/"
        dirnames[:] = [
            d for d in sorted(dirnames)
            if d not in OUTPUT_DIRS and not _is_ignored(rel_prefix + d, True, rules)
        ]
        files.extend(_collect_dir_files(dirpath, rel_prefix, filenames, allowed, rules))
    return sorted(files)


def _config_files(project):
    root = Path(project)
    return [root / name for name in CONFIG_NAMES if (root / name).is_file()]


def _runtime_marker():
    """Record selection metadata only; secrets are intentionally never read or logged."""
    return {"backend": os.environ.get("GRAPHIFY_BACKEND", "auto"),
            "model": os.environ.get("GRAPHIFY_MODEL") or os.environ.get("OPENAI_MODEL")
            or os.environ.get("ANTHROPIC_MODEL") or "auto"}


def _seed_manifest_stats(entries, mapping, stats, prefix=""):
    """Populate stat cache entries from saved manifest hashes and (size, mtime_ns) pairs."""
    if not isinstance(mapping, dict) or not isinstance(stats, dict):
        return
    for rel, digest in mapping.items():
        stat_val = stats.get(rel)
        if isinstance(digest, str) and isinstance(stat_val, list) and len(stat_val) == 2:
            entries[f"{prefix}{rel}"] = (stat_val[0], stat_val[1], digest)


def _load_stat_cache(root, saved_manifest=None):
    """Load {cache_key: (size, mtime_ns, sha256)} from saved manifest and disk stat cache."""
    entries = {}
    if isinstance(saved_manifest, dict):
        _seed_manifest_stats(entries, saved_manifest.get("inputs"), saved_manifest.get("input_stats"))
        _seed_manifest_stats(entries, saved_manifest.get("configs"), saved_manifest.get("config_stats"), prefix="cfg:")
    disk = _read_json_safe(root / STAT_CACHE)
    disk_files = disk.get("files") if isinstance(disk, dict) else None
    if isinstance(disk_files, dict):
        for key, item in disk_files.items():
            if isinstance(item, list) and len(item) == 3 and isinstance(item[2], str):
                entries[key] = (item[0], item[1], item[2])
    return entries


def _save_stat_cache(root, entries):
    """Persist (size, mtime_ns, sha256) cache under graphify-out/cache when graphify-out exists."""
    if not (root / "graphify-out").is_dir():
        return
    cache_path = root / STAT_CACHE
    payload = {"version": 1, "files": entries}
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp = cache_path.with_name(f"{cache_path.name}.{os.getpid()}.tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(cache_path)
    except OSError as error:
        _log(f"stat cache write skipped: {error}")


def _hash_files(root, paths, stat_cache, key_prefix=""):
    """Hash paths with (size, mtime_ns) pre-check against stat_cache."""
    digests, stats, dirty = {}, {}, False
    for path in paths:
        rel = path.relative_to(root).as_posix()
        cache_key = f"{key_prefix}{rel}"
        try:
            st = path.stat()
        except OSError as error:
            _log(f"stat failed for {rel}: {error}")
            continue
        size, mtime_ns = st.st_size, st.st_mtime_ns
        cached = stat_cache.get(cache_key)
        if cached and cached[0] == size and cached[1] == mtime_ns:
            digest = cached[2]
        else:
            try:
                digest = _sha256(path)
            except OSError as error:
                _log(f"read failed for {rel}: {error}")
                continue
            dirty = True
        digests[rel] = digest
        stats[rel] = [size, mtime_ns]
    return digests, stats, dirty


def _build_stat_entries(inputs, input_stats, configs, config_stats):
    """Build combined stat cache entries for inputs and configs."""
    entries = {rel: [input_stats[rel][0], input_stats[rel][1], d] for rel, d in inputs.items() if rel in input_stats}
    for rel, d in configs.items():
        if rel in config_stats:
            entries[f"cfg:{rel}"] = [config_stats[rel][0], config_stats[rel][1], d]
    return entries


def _fingerprint(project, *, code_only=False, saved_manifest=None, use_cache=True, persist_cache=True):
    """Compute input, config, and runtime provenance using (size, mtime_ns) pre-check cache."""
    root = Path(project)
    stat_cache = _load_stat_cache(root, saved_manifest) if use_cache else {}
    inputs, input_stats, in_dirty = _hash_files(root, input_files(root, code_only=code_only), stat_cache)
    configs, config_stats, cfg_dirty = _hash_files(root, _config_files(root), stat_cache, key_prefix="cfg:")
    entries = _build_stat_entries(inputs, input_stats, configs, config_stats)
    if persist_cache and (in_dirty or cfg_dirty or set(stat_cache) != set(entries)):
        _save_stat_cache(root, entries)
    return {
        "inputs": inputs, "input_digest": _stable_digest(inputs), "input_stats": input_stats,
        "configs": configs, "config_digest": _stable_digest(configs), "config_stats": config_stats,
        "runtime": _runtime_marker(),
    }


def _is_code_only_mode(project, saved, explicit=None):
    if explicit is not None:
        return bool(explicit)
    if isinstance(saved, dict):
        if "code_only" in saved:
            return bool(saved.get("code_only"))
        if saved.get("mode") == "code-only":
            return True
    build_meta = _read_json_safe(Path(project) / BUILD_FILE) or {}
    return bool(build_meta.get("code_only") or build_meta.get("mode") == "code-only")


def _fail(detail):
    return Outcome(False, True, f"Graphify full extraction failed: {detail}. Use LSP + grep until it is fresh.")


def full_extract(project, *, runner, timeout=900, code_only=False):
    """Extract code and semantic inputs, export wiki, then atomically publish provenance."""
    project = Path(project)
    fingerprint = _fingerprint(project, code_only=code_only, use_cache=False, persist_cache=False)
    extract_cmd = ["graphify", "extract", ".", "--code-only"] if code_only else ["graphify", "extract", "."]
    code, output = runner(extract_cmd, str(project), timeout)
    if code != 0:
        return _fail(output or f"exit {code}")
    code, output = runner(["graphify", "wiki"], str(project), timeout)
    if code != 0:
        return _fail(output or f"wiki exit {code}")
    manifest = project / MANIFEST
    manifest.parent.mkdir(parents=True, exist_ok=True)
    payload = {"status": "fresh", "mode": "code-only" if code_only else "full",
               "code_only": bool(code_only), "generated_at": datetime.now(timezone.utc).isoformat(),
               **fingerprint, "wiki": "graphify-out/wiki/index.md"}
    temp = manifest.with_name(f"{manifest.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(manifest)
    _save_stat_cache(
        project,
        _build_stat_entries(
            fingerprint["inputs"], fingerprint["input_stats"],
            fingerprint["configs"], fingerprint["config_stats"],
        ),
    )
    return Outcome(True, False, "Graphify full extraction and wiki are fresh.")


def freshness(project, *, code_only=None):
    """Treat absent, malformed, incomplete or changed provenance as stale."""
    manifest = Path(project) / MANIFEST
    if not manifest.is_file():
        return Outcome(False, True, "Graphify full manifest is missing. Use LSP + grep until it is fresh.")
    try:
        saved = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return Outcome(False, True, f"Graphify full manifest is unreadable: {error}. Use LSP + grep until it is fresh.")
    effective_code_only = _is_code_only_mode(project, saved, explicit=code_only)
    current = _fingerprint(project, code_only=effective_code_only, saved_manifest=saved)
    if saved.get("status") != "fresh" or saved.get("inputs") != current["inputs"]:
        return Outcome(False, True, "Graphify full inputs changed. Use LSP + grep until it is fresh.")
    if saved.get("configs") != current["configs"] or saved.get("runtime") != current["runtime"]:
        return Outcome(False, True, "Graphify full configuration changed. Use LSP + grep until it is fresh.")
    if not (Path(project) / saved.get("wiki", "")).is_file():
        return Outcome(False, True, "Graphify wiki is missing. Use LSP + grep until it is fresh.")
    return Outcome(True, False, "Graphify full graph and wiki are fresh.")


def _log(message):
    """Emit one ISO-8601 line on stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_graphify: {message}", file=sys.stderr)


def _read_json_safe(path):
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _graph_stats(project):
    graph_path = Path(project) / GRAPH_FILE
    data = _read_json_safe(graph_path)
    if data is None:
        return {"exists": graph_path.is_file(), "nodes": 0, "edges": 0, "built_at_commit": None}
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    edges = data.get("links") if isinstance(data.get("links"), list) else data.get("edges")
    edge_list = edges if isinstance(edges, list) else []
    return {
        "exists": True,
        "nodes": len(nodes),
        "edges": len(edge_list),
        "built_at_commit": data.get("built_at_commit"),
    }


def _status_payload(project):
    root = Path(project)
    out = freshness(root)
    manifest_path = root / MANIFEST
    saved = _read_json_safe(manifest_path) or {}
    graph = _graph_stats(root)
    wiki_rel = saved.get("wiki") or str(WIKI_INDEX).replace("\\", "/")
    wiki_exists = (root / wiki_rel).is_file()
    state = "fresh" if out.ok else ("stale" if manifest_path.is_file() else ("graph-only" if graph["exists"] else "missing"))
    return {
        "ok": out.ok,
        "stale": out.stale,
        "status": state,
        "message": out.message,
        "project": str(root),
        "manifest": str(MANIFEST).replace("\\", "/"),
        "manifest_exists": manifest_path.is_file(),
        "generated_at": saved.get("generated_at"),
        "graph": graph,
        "wiki_exists": wiki_exists,
    }


def _score_node(node, term_low):
    label = str(node.get("label") or "")
    norm_label = str(node.get("norm_label") or "")
    node_id = str(node.get("id") or "")
    src = str(node.get("source_file") or "")
    comm = str(node.get("community_name") or "")
    exact_fields = (label.lower(), norm_label.lower(), node_id.lower())
    if term_low in exact_fields:
        return (3, label or node_id)
    if any(f.startswith(term_low) for f in exact_fields if f):
        return (2, label or node_id)
    if any(term_low in f.lower() for f in (label, norm_label, node_id, src, comm) if f):
        return (1, label or node_id)
    return None


def _format_matched_nodes(scored_slice):
    """Project ranked graph nodes to compact CLI/JSON summary dictionaries."""
    return [
        {
            "id": n.get("id"), "label": n.get("label"),
            "source_file": n.get("source_file"), "source_location": n.get("source_location"),
            "community_name": n.get("community_name"),
        }
        for _, n in scored_slice
    ]


def _collect_matched_edges(data, top_nodes, max_edges):
    """Return bounded edges touching any node in top_nodes."""
    matched_ids = {n["id"] for n in top_nodes if n.get("id")}
    raw_edges = data.get("links") if isinstance(data.get("links"), list) else data.get("edges") or []
    return [
        {"source": e.get("source"), "target": e.get("target"), "relation": e.get("relation")}
        for e in raw_edges
        if isinstance(e, dict) and (e.get("source") in matched_ids or e.get("target") in matched_ids)
    ][:max_edges]


def _query_graph(project, term, limit=20, *, strict=False, allow_stale=True):
    """Query graph.json; soft drift returns matches with stale_warning unless strict=True."""
    root = Path(project)
    fresh_out = freshness(root)
    data = _read_json_safe(root / GRAPH_FILE)
    if data is None:
        return {
            "ok": False, "fresh": False, "stale": True, "query": term,
            "matches": [], "edges": [],
            "error": f"Graph file missing or unreadable: {GRAPH_FILE}",
        }
    if not fresh_out.ok:
        _log(f"stale_warning: {fresh_out.message}")
        if strict or not allow_stale:
            return {
                "ok": False, "fresh": False, "stale": True, "query": term,
                "matches": [], "edges": [],
                "error": f"Stale graph refused: {fresh_out.message}",
            }
    scored = _rank_graph_nodes(data, term.lower())
    top_nodes = _format_matched_nodes(scored[:limit])
    edges = _collect_matched_edges(data, top_nodes, limit * 2)
    res = {
        "ok": True, "fresh": fresh_out.ok, "stale": fresh_out.stale,
        "query": term, "total_matches": len(scored), "matches": top_nodes, "edges": edges,
    }
    if not fresh_out.ok:
        res["stale_warning"] = fresh_out.message
    return res


def _rank_graph_nodes(data, term_low):
    nodes = [n for n in (data.get("nodes") or []) if isinstance(n, dict)]
    scored = []
    for node in nodes:
        rank = _score_node(node, term_low)
        if rank is not None:
            scored.append((rank, node))
    scored.sort(key=lambda item: (-item[0][0], item[0][1].lower(), str(item[1].get("id") or "")))
    return scored


def _cmd_freshness(project, as_json, *, code_only=False):
    out = freshness(project, code_only=True if code_only else None)
    payload = {
        "ok": out.ok,
        "stale": out.stale,
        "message": out.message,
        "project": str(project),
        "manifest": str(MANIFEST).replace("\\", "/"),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2) if as_json else out.message)
    return 0 if out.ok else 1


def _cmd_status(project, as_json):
    payload = _status_payload(project)
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        g = payload["graph"]
        print(
            f"status={payload['status']} stale={payload['stale']} "
            f"nodes={g['nodes']} edges={g['edges']} wiki={payload['wiki_exists']}"
        )
        print(payload["message"])
    return 0


def _cmd_query(project, term, limit, as_json, *, strict=False, allow_stale=True):
    """Run query subcommand and emit JSON or concise text output."""
    payload = _query_graph(project, term, limit=limit, strict=strict, allow_stale=allow_stale)
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["ok"] else 1
    if not payload["ok"]:
        print(payload["error"], file=sys.stderr)
        return 1
    if payload.get("stale_warning"):
        print(f"Warning: {payload['stale_warning']}", file=sys.stderr)
    if not payload["matches"]:
        print(f"No matches for {term!r}.")
        return 0
    print(f"Matches for {term!r}: {payload['total_matches']} (showing {len(payload['matches'])})")
    for m in payload["matches"]:
        loc = f"{m.get('source_file')}:{m.get('source_location')}" if m.get("source_file") else "-"
        print(f"  {m.get('label') or m.get('id')} [{m.get('id')}] ({loc})")
    return 0


def _build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=argparse.SUPPRESS, help="Project root directory.")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output.")
    parser = argparse.ArgumentParser(
        prog="tdq_graphify.py",
        description="Verify TDQ Graphify provenance, inspect graph status, and query graph.json.",
        parents=[common],
    )
    parser.set_defaults(project=None, json=False, code_only=False, strict=False, allow_stale=False)
    sub = parser.add_subparsers(dest="command")
    fp = sub.add_parser("freshness", parents=[common], help="Check full-extract provenance freshness.")
    fp.add_argument("--code-only", action="store_true", help="Check freshness against code suffixes only.")
    sub.add_parser("status", parents=[common], help="Inspect manifest, graph.json, and wiki status.")
    qp = sub.add_parser("query", parents=[common], help="Query nodes and edges in graphify-out/graph.json.")
    qp.add_argument("term", nargs="+", help="Search term or symbol fragment.")
    qp.add_argument("--limit", type=int, default=20, help="Maximum matched nodes to return.")
    mode_group = qp.add_mutually_exclusive_group()
    mode_group.add_argument("--allow-stale", action="store_true", help="Allow querying even when manifest is stale (default).")
    mode_group.add_argument("--strict", action="store_true", help="Refuse querying when manifest is missing or stale.")
    return parser


def main(argv=None) -> int:
    """Run tdq_graphify CLI subcommands."""
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    if not args.command:
        parser.print_usage(sys.stderr)
        print("Missing sub-command. Available: freshness, status, query", file=sys.stderr)
        return 2
    project = Path(args.project or os.environ.get("TDQ_PROJECT_DIR") or ".").resolve()
    _log(f"command={args.command} project={project}")
    if args.command == "freshness":
        return _cmd_freshness(project, args.json, code_only=args.code_only)
    if args.command == "status":
        return _cmd_status(project, args.json)
    term = " ".join(args.term).strip()
    if not term:
        print("Query term must be non-empty.", file=sys.stderr)
        return 2
    return _cmd_query(
        project, term, max(1, args.limit), args.json,
        strict=args.strict, allow_stale=not args.strict,
    )


if __name__ == "__main__":
    raise SystemExit(main())
