"""Run TDQ's full Graphify transaction and verify its provenance (stdlib only)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import utf8_io  # noqa: F401,E402

MANIFEST = Path("graphify-out") / "tdq-full-manifest.json"
BUILD_FILE = Path("graphify-out") / ".graphify_build.json"
GRAPH_FILE = Path("graphify-out") / "graph.json"
WIKI_INDEX = Path("graphify-out") / "wiki" / "index.md"
OUTPUT_DIRS = {".git", ".venv", "__pycache__", "graphify-out", "node_modules"}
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


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_digest(items):
    body = "\n".join(f"{name}\0{value}" for name, value in sorted(items.items()))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def input_files(project, *, code_only=False):
    """Return source (and optional doc/data) inputs, never Graphify's derived output."""
    root = Path(project)
    allowed = CODE_SUFFIXES if code_only else INPUT_SUFFIXES
    files = []
    for path in root.rglob("*"):
        if not path.is_file() or any(part in OUTPUT_DIRS for part in path.relative_to(root).parts):
            continue
        if path.suffix.lower() in allowed:
            files.append(path)
    return sorted(files)


def _config_files(project):
    root = Path(project)
    return [root / name for name in CONFIG_NAMES if (root / name).is_file()]


def _runtime_marker():
    """Record selection metadata only; secrets are intentionally never read or logged."""
    return {"backend": os.environ.get("GRAPHIFY_BACKEND", "auto"),
            "model": os.environ.get("GRAPHIFY_MODEL") or os.environ.get("OPENAI_MODEL")
            or os.environ.get("ANTHROPIC_MODEL") or "auto"}


def _fingerprint(project, *, code_only=False):
    root = Path(project)
    inputs = {str(path.relative_to(root)).replace("\\", "/"): _sha256(path)
              for path in input_files(root, code_only=code_only)}
    configs = {str(path.relative_to(root)).replace("\\", "/"): _sha256(path)
               for path in _config_files(root)}
    return {"inputs": inputs, "input_digest": _stable_digest(inputs),
            "configs": configs, "config_digest": _stable_digest(configs),
            "runtime": _runtime_marker()}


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
    fingerprint = _fingerprint(project, code_only=code_only)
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
    temp = manifest.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(manifest)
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
    current = _fingerprint(project, code_only=effective_code_only)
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


def _query_graph(project, term, limit=20, *, allow_stale=False):
    root = Path(project)
    fresh_out = freshness(root)
    manifest_exists = (root / MANIFEST).is_file()
    graph_path = root / GRAPH_FILE
    data = _read_json_safe(graph_path)
    if data is None:
        return {
            "ok": False, "fresh": False, "stale": True, "query": term,
            "matches": [], "edges": [],
            "error": f"Graph file missing or unreadable: {GRAPH_FILE}",
        }
    if not fresh_out.ok:
        _log(f"stale_warning: {fresh_out.message}")
        if manifest_exists and not allow_stale:
            return {
                "ok": False, "fresh": False, "stale": True, "query": term,
                "matches": [], "edges": [],
                "error": f"Stale graph refused: {fresh_out.message}",
            }
    scored = _rank_graph_nodes(data, term.lower())
    top_nodes = [
        {
            "id": n.get("id"), "label": n.get("label"),
            "source_file": n.get("source_file"), "source_location": n.get("source_location"),
            "community_name": n.get("community_name"),
        }
        for _, n in scored[:limit]
    ]
    matched_ids = {n["id"] for n in top_nodes if n.get("id")}
    raw_edges = data.get("links") if isinstance(data.get("links"), list) else data.get("edges") or []
    edges = [
        {"source": e.get("source"), "target": e.get("target"), "relation": e.get("relation")}
        for e in raw_edges
        if isinstance(e, dict) and (e.get("source") in matched_ids or e.get("target") in matched_ids)
    ][: limit * 2]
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


def _cmd_query(project, term, limit, as_json, *, allow_stale=False):
    payload = _query_graph(project, term, limit=limit, allow_stale=allow_stale)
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
    parser.set_defaults(project=None, json=False, code_only=False, allow_stale=False)
    sub = parser.add_subparsers(dest="command")
    fp = sub.add_parser("freshness", parents=[common], help="Check full-extract provenance freshness.")
    fp.add_argument("--code-only", action="store_true", help="Check freshness against code suffixes only.")
    sub.add_parser("status", parents=[common], help="Inspect manifest, graph.json, and wiki status.")
    qp = sub.add_parser("query", parents=[common], help="Query nodes and edges in graphify-out/graph.json.")
    qp.add_argument("term", nargs="+", help="Search term or symbol fragment.")
    qp.add_argument("--limit", type=int, default=20, help="Maximum matched nodes to return.")
    qp.add_argument("--allow-stale", action="store_true", help="Allow querying even when manifest is stale.")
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
    return _cmd_query(project, term, max(1, args.limit), args.json, allow_stale=args.allow_stale)


if __name__ == "__main__":
    raise SystemExit(main())
