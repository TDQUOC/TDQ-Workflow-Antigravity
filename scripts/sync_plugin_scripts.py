#!/usr/bin/env python3
"""Synchronize canonical plugin scripts (`plugins/tdq-workflow-agy/scripts/`) to `scripts/`.

Maintains zero-drift LF-normalized parity for all runtime scripts and default assets
while preserving repo-only developer scripts under `scripts/`.

Usage:
    py -3 -B -X utf8 scripts/sync_plugin_scripts.py
    py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check

Env: TDQ_LOG=0 disables ISO-8601 stderr logging.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
import json

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
import utf8_io  # noqa: E402

utf8_io.force_utf8()

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "plugins" / "tdq-workflow-agy" / "scripts"
DST_DIR = ROOT_DIR / "scripts"
PLUGIN_TARGETS = ("plugins/tdq-workflow-agy", "claude-plugin", "codex-plugin")
_EXCLUDED_DEFAULTS = frozenset({"paperclip-bridge.default.json"})
_TEXT_EXTS = frozenset({".py", ".mjs", ".js", ".json", ".sh", ".ps1", ".md"})


def _log(msg: str) -> None:
    """Emit one ISO-8601 diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        ts = datetime.now().replace(microsecond=0).isoformat()
        print(f"[{ts}] sync_plugin_scripts: {msg}", file=sys.stderr)


def _iter_canonical_files(src_dir: Path) -> list[Path]:
    """Return sorted relative file paths under `src_dir`, excluding Python bytecode caches."""
    out: list[Path] = []
    for path in sorted(src_dir.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        out.append(path.relative_to(src_dir))
    return out


def _normalized_bytes(path: Path) -> bytes:
    """Read `path` and normalize CRLF to LF for text extensions."""
    raw = path.read_bytes()
    if path.suffix.lower() in _TEXT_EXTS:
        return raw.replace(b"\r\n", b"\n")
    return raw


def check_parity(src_dir: Path = SRC_DIR, dst_dir: Path = DST_DIR) -> list[str]:
    """Return a list of drift descriptions between `src_dir` and `dst_dir`."""
    drift: list[str] = []
    for rel in _iter_canonical_files(src_dir):
        src_f = src_dir / rel
        dst_f = dst_dir / rel
        if not dst_f.is_file():
            drift.append(f"missing: {rel.as_posix()}")
            continue
        if _normalized_bytes(src_f) != _normalized_bytes(dst_f):
            drift.append(f"mismatch: {rel.as_posix()}")
    return drift


def _atomic_write(path: Path, data: bytes) -> None:
    """Atomically write `data` to `path` via a sibling temp file to avoid Windows file locks."""
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def sync_all(src_dir: Path = SRC_DIR, dst_dir: Path = DST_DIR) -> int:
    """Copy canonical scripts with LF line endings to `dst_dir`; return synced count."""
    count = 0
    for rel in _iter_canonical_files(src_dir):
        src_f = src_dir / rel
        dst_f = dst_dir / rel
        data = _normalized_bytes(src_f)
        src_raw = src_f.read_bytes()
        if data != src_raw:
            _atomic_write(src_f, data)
        dst_f.parent.mkdir(parents=True, exist_ok=True)
        if not dst_f.is_file() or dst_f.read_bytes() != data:
            _atomic_write(dst_f, data)
            count += 1
    return count


def _load_allowlisted_rels(repo_root: Path) -> list[Path]:
    """Return sorted allowlisted script paths from manifest.json plus defaults/."""
    manifest_path = repo_root / "plugins" / "tdq-workflow-agy" / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing plugin manifest allowlist: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rels: dict[str, Path] = {}
    for entry in manifest.get("scripts", []):
        rel = Path(str(entry))
        if rel.is_absolute() or ".." in rel.parts or rel.suffix == ".pyc":
            continue
        rels[rel.as_posix()] = rel
    defaults_dir = repo_root / "scripts" / "defaults"
    if defaults_dir.is_dir():
        for rel in _iter_canonical_files(defaults_dir):
            if rel.name in _EXCLUDED_DEFAULTS:
                continue
            full_rel = Path("defaults") / rel
            rels[full_rel.as_posix()] = full_rel
    return [rels[k] for k in sorted(rels)]


def _check_plugin_scripts(
    repo_root: Path, plugin_rel: str, allow_rels: list[Path]
) -> list[str]:
    """Return drift list comparing `scripts/` allowlist with `<plugin>/scripts/`."""
    src_root = repo_root / "scripts"
    dst_root = repo_root / plugin_rel / "scripts"
    allow_set = {r.as_posix() for r in allow_rels}
    drift: list[str] = []
    for rel in allow_rels:
        src_f, dst_f = src_root / rel, dst_root / rel
        if not src_f.is_file():
            drift.append(f"missing-src: scripts/{rel.as_posix()}")
        elif not dst_f.is_file():
            drift.append(f"missing: {plugin_rel}/scripts/{rel.as_posix()}")
        elif _normalized_bytes(src_f) != dst_f.read_bytes():
            drift.append(f"mismatch: {plugin_rel}/scripts/{rel.as_posix()}")
    if dst_root.is_dir():
        for extra in _iter_canonical_files(dst_root):
            if extra.as_posix() not in allow_set:
                drift.append(f"extra: {plugin_rel}/scripts/{extra.as_posix()}")
    return drift


def check_multi_plugin_parity(repo_root: Path = ROOT_DIR) -> list[str]:
    """Check LF parity between `scripts/` SSOT and existing plugin script trees."""
    allow_rels = _load_allowlisted_rels(repo_root)
    drift: list[str] = []
    for plugin_rel in PLUGIN_TARGETS:
        if (repo_root / plugin_rel).is_dir():
            drift.extend(_check_plugin_scripts(repo_root, plugin_rel, allow_rels))
    return drift


def _remove_stale_plugin_scripts(dst_root: Path, allow_set: set[str]) -> int:
    """Remove stale or `.pyc` files from `<plugin>/scripts/` outside allowlist."""
    removed = 0
    if not dst_root.is_dir():
        return 0
    for path in sorted(dst_root.rglob("*"), reverse=True):
        if path.is_file():
            rel = path.relative_to(dst_root)
            if path.suffix == ".pyc" or "__pycache__" in path.parts or rel.as_posix() not in allow_set:
                path.unlink()
                removed += 1
        elif path.is_dir() and path != dst_root and not any(path.iterdir()):
            path.rmdir()
    return removed


def _sync_plugin_scripts(
    repo_root: Path, plugin_rel: str, allow_rels: list[Path]
) -> int:
    """Copy allowlisted SSOT scripts with LF endings to `<plugin>/scripts/`."""
    src_root = repo_root / "scripts"
    dst_root = repo_root / plugin_rel / "scripts"
    dst_root.mkdir(parents=True, exist_ok=True)
    changed = _remove_stale_plugin_scripts(dst_root, {r.as_posix() for r in allow_rels})
    for rel in allow_rels:
        src_f, dst_f = src_root / rel, dst_root / rel
        if not src_f.is_file():
            continue
        data = _normalized_bytes(src_f)
        if data != src_f.read_bytes():
            _atomic_write(src_f, data)
        dst_f.parent.mkdir(parents=True, exist_ok=True)
        if not dst_f.is_file() or dst_f.read_bytes() != data:
            _atomic_write(dst_f, data)
            changed += 1
    return changed


def sync_multi_plugin_scripts(repo_root: Path = ROOT_DIR) -> int:
    """Sync allowlisted `scripts/` with LF normalization to all existing plugin dirs."""
    allow_rels = _load_allowlisted_rels(repo_root)
    return sum(
        _sync_plugin_scripts(repo_root, plugin_rel, allow_rels)
        for plugin_rel in PLUGIN_TARGETS
        if (repo_root / plugin_rel).is_dir()
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting `--check`, optional `--multi`, and SSOT sync execution."""
    parser = argparse.ArgumentParser(description="Sync canonical plugin scripts across workspace plugins.")
    parser.add_argument("--check", action="store_true", help="Exit 1 on drift without writing.")
    parser.add_argument("--multi", action="store_true", help="Check/sync scripts/ SSOT across all plugin dirs (default).")
    args = parser.parse_args(argv)
    if args.check:
        drift = check_multi_plugin_parity()
        _log(f"check completed: {len(drift)} drift item(s)")
        for item in drift:
            print(item)
        return 1 if drift else 0
    changed = sync_multi_plugin_scripts()
    _log(f"synced {changed} updated file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
