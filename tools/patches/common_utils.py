"""Shared filesystem, AST, byte-budget, and text transformation helpers."""
import ast
import os
import shutil
import stat
import sys
from collections.abc import Iterable
from pathlib import Path

EXCLUDED_SCRIPTS = {
    "build_portable.py",
    "canvas_a4_ch4_ch7.py",
    "canvas_a4_rebuild.py",
    "canvas_draw.py",
    "canvas_layout_apply.py",
    "canvas_move_block.py",
    "check_canvas_layout.py",
}

EXCLUDED_AGY_HOOKS = {
    "doc_file_gate.py",
    "strategic_compact_gate.py",
    "stop_batch_checker.py",
    "agy_pretooluse_gate.py",
    "agy_stop_gate.py",
    "codex_edit_gate.py",
    "subagent_start.py",
}


def force_writable_rmtree(path: Path) -> None:
    """Remove directory tree safely on Windows even when read-only bits exist."""
    if not path.exists():
        return

    def _on_exc(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onexc=_on_exc)


_SYNC_SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache"})
_SYNC_SKIP_SUFFIXES = (".pyc", ".pyo")


def _cleanup_old_exe_backups(directory: Path, base_name: str) -> None:
    """Best-effort cleanup of stale `<base_name>.old.*` files from prior locked updates."""
    prefix = f"{base_name}.old."
    for entry in directory.iterdir():
        if entry.name.startswith(prefix) and entry.is_file():
            try:
                os.chmod(entry, stat.S_IWRITE)
                entry.unlink()
            except OSError:
                pass


def _copy_file_inplace(src_file: Path, dst_file: Path) -> Path | None:
    """Copy `src_file` to `dst_file`; rotate locked Windows `.exe` target to `<name>.old.<pid>`."""
    is_exe = dst_file.suffix.lower() == ".exe"
    if is_exe and dst_file.parent.is_dir():
        _cleanup_old_exe_backups(dst_file.parent, dst_file.name)
    if dst_file.exists():
        try:
            os.chmod(dst_file, stat.S_IWRITE)
        except OSError:
            pass
    try:
        shutil.copy2(src_file, dst_file)
        return None
    except PermissionError:
        if os.name != "nt" or not is_exe or not dst_file.exists():
            raise
        rotated = dst_file.with_name(f"{dst_file.name}.old.{os.getpid()}")
        if rotated.exists():
            rotated = dst_file.with_name(f"{dst_file.name}.old.{os.getpid()}.{id(dst_file)}")
        dst_file.rename(rotated)
        shutil.copy2(src_file, dst_file)
        return rotated


def _remove_stale_entries(dst: Path, expected_files: set, expected_dirs: set) -> None:
    """Delete files and directories in `dst` absent from `expected_*` (including stale caches)."""
    for root, _dirs, files in os.walk(dst, topdown=False):
        rel_root = Path(root).relative_to(dst)
        for name in files:
            rel_file = rel_root / name if rel_root != Path(".") else Path(name)
            if rel_file in expected_files:
                continue
            stale = Path(root) / name
            try:
                os.chmod(stale, stat.S_IWRITE)
                stale.unlink()
            except PermissionError:
                if ".old." not in name:
                    raise
        if rel_root != Path(".") and rel_root not in expected_dirs:
            stale_dir = Path(root)
            try:
                os.chmod(stale_dir, stat.S_IWRITE)
                stale_dir.rmdir()
            except OSError:
                pass


def sync_tree_inplace(src: Path, dst: Path) -> int:
    """Sync src into dst without removing dst itself, excluding caches and rotating locked .exe."""
    dst.mkdir(parents=True, exist_ok=True)
    expected_files = set()
    expected_dirs = set()
    count = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in _SYNC_SKIP_DIRS)
        rel_root = Path(root).relative_to(src)
        if rel_root != Path("."):
            expected_dirs.add(rel_root)
        out_dir = dst / rel_root
        out_dir.mkdir(parents=True, exist_ok=True)
        for d in dirs:
            expected_dirs.add(rel_root / d if rel_root != Path(".") else Path(d))
        for name in sorted(files):
            if name.endswith(_SYNC_SKIP_SUFFIXES):
                continue
            rel_file = rel_root / name if rel_root != Path(".") else Path(name)
            expected_files.add(rel_file)
            rotated = _copy_file_inplace(Path(root) / name, out_dir / name)
            if rotated is not None:
                expected_files.add(rotated.relative_to(dst))
            count += 1
    _remove_stale_entries(dst, expected_files, expected_dirs)
    return count


def copy_clean_tree(src: Path, dst: Path, exclude_names: Iterable[str] = ()) -> int:
    """Copy directory tree excluding caches and explicitly skipped filenames."""
    skip = {"__pycache__", ".pytest_cache", ".ruff_cache"} | set(exclude_names)
    count = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        rel_root = Path(root).relative_to(src)
        out_dir = dst / rel_root
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in sorted(files):
            if name in skip or name.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(Path(root) / name, out_dir / name)
            count += 1
    return count


def read_utf8(path: Path) -> str:
    """Read UTF-8 file normalizing CRLF to LF for deterministic patching."""
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def write_utf8(path: Path, text: str) -> None:
    """Write UTF-8 text with LF newlines, creating parent folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def replace_exact(path: Path, old: str, new: str, *, label: str = "", sentinel: str = "") -> None:
    """Replace an exact snippet once; idempotent when sentinel/new already landed."""
    text = read_utf8(path)
    if (sentinel and sentinel in text) or (old not in text and new in text):
        return
    if old not in text:
        tag = f" ({label})" if label else ""
        raise RuntimeError(f"Patch anchor not found in {path}{tag}:\n{old[:180]}")
    updated = text.replace(old, new, 1)
    write_utf8(path, updated)


def ensure_utf8_import(path: Path) -> bool:
    """Ensure a Python module imports utf8_io when executed directly on Windows."""
    text = read_utf8(path)
    if "import utf8_io" in text:
        return False
    lines = text.splitlines()
    insert_at = 0
    if lines and lines[0].startswith("#!"):
        insert_at = 1
    while insert_at < len(lines) and (
        not lines[insert_at].strip() or lines[insert_at].startswith('"""') or lines[insert_at].startswith("'''")
    ):
        if lines[insert_at].startswith(('"""', "'''")):
            quote = lines[insert_at][:3]
            if lines[insert_at].count(quote) >= 2 and len(lines[insert_at].strip()) > 3:
                insert_at += 1
                break
            insert_at += 1
            while insert_at < len(lines) and quote not in lines[insert_at]:
                insert_at += 1
            insert_at += 1
            break
        insert_at += 1
    snippet = (
        "import os as _tdq_os, sys as _tdq_sys\n"
        "_tdq_here = _tdq_os.path.dirname(_tdq_os.path.abspath(__file__))\n"
        "_tdq_scripts = _tdq_os.path.normpath(_tdq_os.path.join(_tdq_here, '..', '..', 'scripts'))\n"
        "for _p in (_tdq_scripts, _tdq_here):\n"
        "    if _tdq_os.path.isdir(_p) and _p not in _tdq_sys.path:\n"
        "        _tdq_sys.path.insert(0, _p)\n"
        "import utf8_io  # noqa: E402,F401"
    )
    lines.insert(insert_at, snippet)
    write_utf8(path, "\n".join(lines) + "\n")
    return True


def verify_all_py_ast(root: Path) -> tuple[int, list[str]]:
    """Parse every .py file under root with Python AST to catch syntax/escape faults."""
    checked = 0
    errors: list[str] = []
    for path in sorted(root.rglob("*.py")):
        checked += 1
        try:
            ast.parse(read_utf8(path), filename=str(path))
        except SyntaxError as exc:
            errors.append(f"{path}:{exc.lineno}:{exc.offset}: {exc.msg}")
    return checked, errors


def check_md_byte_budgets(root: Path, limit_bytes: int = 24000) -> tuple[int, list[str]]:
    """Measure UTF-8 byte lengths of all rules/*.md and skills/*/SKILL.md."""
    checked = 0
    violations: list[str] = []
    patterns = ("rules/*.md", "skills/*/SKILL.md")
    for pat in patterns:
        for path in sorted(root.glob(pat)):
            checked += 1
            size = len(path.read_bytes())
            if size >= limit_bytes:
                rel = path.relative_to(root).as_posix()
                violations.append(f"{rel}: {size} bytes >= {limit_bytes}")
    return checked, violations


def make_rule_markdown(filename: str, frontmatter: dict[str, str], body: str) -> str:
    """Format an Antigravity rule markdown document with optional YAML frontmatter."""
    if not frontmatter:
        return body.strip() + "\n"
    fm = ["---"]
    for key, val in frontmatter.items():
        if key == "globs":
            fm.append(f'{key}: "{val}"')
        else:
            fm.append(f"{key}: {val}")
    fm.append("---")
    return "\n".join(fm) + "\n\n" + body.strip() + "\n"


def import_rtk_integration(
    root_dir: Path, src: Path | None = None
):
    """Import rtk_integration from repo scripts or plugin scripts."""
    candidates = [str(Path(root_dir) / "scripts")]
    if src is not None:
        candidates.append(str(Path(src) / "scripts"))
    for cand in candidates:
        if cand not in sys.path and os.path.isdir(cand):
            sys.path.insert(0, cand)
    import rtk_integration

    return rtk_integration
