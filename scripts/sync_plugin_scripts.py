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

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
import utf8_io  # noqa: E402

utf8_io.force_utf8()

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "plugins" / "tdq-workflow-agy" / "scripts"
DST_DIR = ROOT_DIR / "scripts"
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


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting `--check` and sync execution."""
    parser = argparse.ArgumentParser(description="Sync canonical plugin scripts to scripts/.")
    parser.add_argument("--check", action="store_true", help="Exit 1 on drift without writing.")
    args = parser.parse_args(argv)
    if args.check:
        drift = check_parity()
        _log(f"check completed: {len(drift)} drift item(s)")
        for item in drift:
            print(item)
        return 1 if drift else 0
    changed = sync_all()
    _log(f"synced {changed} updated file(s) from plugins/tdq-workflow-agy/scripts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
