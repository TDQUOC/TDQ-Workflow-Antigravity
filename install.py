#!/usr/bin/env python3
"""TDQ-Workflow Antigravity User-Level Plugin Installer (`tdq-workflow-agy`).

Installs the TDQ-Workflow native plugin directly into the user-level configuration directory:
  Windows: %USERPROFILE%\\.gemini\\config\\plugins\\tdq-workflow-agy
  macOS/Linux: ~/.gemini/config/plugins/tdq-workflow-agy

Usage:
  python install.py
  python install.py --update
  python install.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PLUGIN_NAME = "tdq-workflow-agy"
ROOT_DIR = Path(__file__).resolve().parent
PLUGIN_SRC = ROOT_DIR / "plugins" / PLUGIN_NAME
USER_PLUGINS_DIR = Path.home() / ".gemini" / "config" / "plugins"
TARGET_DIR = USER_PLUGINS_DIR / PLUGIN_NAME
_SKIP_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache"})
_SKIP_FILE_EXTS = (".pyc", ".pyo")


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] install: {message}", file=sys.stderr)


def _rotate_locked_exe(target_file: Path) -> None:
    """Rotate a locked Windows .exe out of the way before replacement."""
    for stale in target_file.parent.glob(f"{target_file.name}.old.*"):
        try:
            stale.unlink()
        except OSError:
            pass
    rotated = target_file.with_name(f"{target_file.name}.old.{os.getpid()}")
    os.replace(target_file, rotated)


def _copy_file_safe(src_file: Path, target_file: Path) -> None:
    """Copy a single plugin file, rotating locked Windows .exe files if needed."""
    if target_file.exists():
        os.chmod(target_file, stat.S_IWRITE)
    try:
        shutil.copy2(src_file, target_file)
    except PermissionError:
        if os.name != "nt" or target_file.suffix.lower() != ".exe":
            raise
        _rotate_locked_exe(target_file)
        shutil.copy2(src_file, target_file)


def _prune_stale_entries(dst: Path, expected_files: set[Path], expected_dirs: set[Path]) -> None:
    """Remove files/directories from dst that are no longer in src."""
    for root, _dirs, files in os.walk(dst, topdown=False):
        rel_root = Path(root).relative_to(dst)
        for name in files:
            rel_file = rel_root / name if rel_root != Path(".") else Path(name)
            if rel_file not in expected_files and ".old." not in name:
                stale = Path(root) / name
                os.chmod(stale, stat.S_IWRITE)
                stale.unlink()
        if rel_root != Path(".") and rel_root not in expected_dirs:
            try:
                os.chmod(Path(root), stat.S_IWRITE)
                Path(root).rmdir()
            except OSError:
                pass


def _copy_tree(src: Path, dst: Path) -> int:
    """Sync plugin files in-place without removing dst root or leaving .pyc caches."""
    dst.mkdir(parents=True, exist_ok=True)
    expected_files, expected_dirs, count = set(), set(), 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIR_NAMES]
        rel_root = Path(root).relative_to(src)
        if rel_root != Path("."):
            expected_dirs.add(rel_root)
        out_dir = dst / rel_root
        out_dir.mkdir(parents=True, exist_ok=True)
        for d in dirs:
            expected_dirs.add(rel_root / d if rel_root != Path(".") else Path(d))
        for name in files:
            if name.endswith(_SKIP_FILE_EXTS):
                continue
            rel_file = rel_root / name if rel_root != Path(".") else Path(name)
            expected_files.add(rel_file)
            _copy_file_safe(Path(root) / name, out_dir / name)
            count += 1
    _prune_stale_entries(dst, expected_files, expected_dirs)
    return count


_HOOK_CMD_PREFIXES = (
    "<INSTALLER_BIN> --event",
    "bin\\tdq-dispatch.exe --event",
    "./bin/tdq-dispatch --event",
)


def _is_temp_binary_path(candidate: Path) -> bool:
    """Return True when `candidate` lives under system temp or active test job root."""
    try:
        resolved = candidate.resolve()
        roots = [Path(tempfile.gettempdir()).resolve()]
        job_root = os.environ.get("TDQ_TEST_JOB_ROOT", "").strip()
        if job_root:
            roots.append(Path(job_root).resolve())
        return any(resolved == root or root in resolved.parents for root in roots)
    except OSError:
        return False


def _read_expected_version(hint_dir: Path | None = None, default: str = "2.11.0") -> str:
    """Read expected plugin version from plugin.json, defaulting to 2.11.0."""
    candidates = []
    if hint_dir is not None:
        candidates.append(hint_dir / "plugin.json")
    candidates.append(PLUGIN_SRC / "plugin.json")
    for manifest in candidates:
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                ver = str(data.get("version") or "").strip()
                if ver:
                    return ver
            except (OSError, ValueError):
                pass
    return default


def _subprocess_kwargs(timeout: int = 3) -> dict:
    """Build cross-platform subprocess.run kwargs with UTF-8 and hidden console on Windows."""
    kw: dict = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "env": dict(os.environ, TDQ_LOG="0"),
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return kw


def smoke_test_rust_binary(bin_path: Path, expected_version: str | None = None) -> bool:
    """Verify binary `--version` matches expected and `--event SessionStart --silent-on-idle` emits JSON."""
    candidate = Path(bin_path)
    if not candidate.is_file():
        return False
    if os.environ.get("TDQ_KHONG_CHAM_MAY") == "1" and not _is_temp_binary_path(candidate):
        return False
    want_ver = expected_version or _read_expected_version(candidate.parent.parent)
    try:
        ver_proc = subprocess.run([str(candidate), "--version"], check=False, **_subprocess_kwargs(3))
        if ver_proc.returncode != 0:
            _log(f"smoke_test_rust_binary --version failed rc={ver_proc.returncode}")
            return False
        ver_out = (ver_proc.stdout or "").strip()
        ver_pat = rf"(?:^|[\s(v]){re.escape(want_ver)}(?:$|[\s),])"
        if not re.search(ver_pat, ver_out):
            _log(f"smoke_test_rust_binary version mismatch: got={ver_out!r} want={want_ver!r}")
            return False
        proc = subprocess.run(
            [str(candidate), "--event", "SessionStart", "--silent-on-idle"],
            input="{}",
            check=False,
            **_subprocess_kwargs(3),
        )
        if proc.returncode != 0:
            return False
        parsed = json.loads((proc.stdout or "").strip())
        return isinstance(parsed, dict)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return False


def _rewrite_hooks_command_prefix(hooks_file: Path, target_prefix: str) -> None:
    try:
        data = json.loads(hooks_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    changed = False

    def _walk(node: object) -> None:
        nonlocal changed
        if isinstance(node, dict):
            cmd = node.get("command")
            if isinstance(cmd, str):
                for old_prefix in _HOOK_CMD_PREFIXES:
                    if cmd.startswith(old_prefix) and old_prefix != target_prefix:
                        node["command"] = target_prefix + cmd[len(old_prefix):]
                        changed = True
                        break
            for val in node.values():
                _walk(val)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(data)
    if changed:
        hooks_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _prepare_native_binary(bin_dir: Path, installed_dir: Path) -> tuple[Path | None, str]:
    if platform.system() != "Windows":
        scripts_dir = installed_dir / "scripts"
        for pattern in ("*.mjs", "*.sh"):
            for script_path in scripts_dir.glob(pattern):
                try:
                    script_path.chmod(0o755)
                except OSError:
                    pass
        arch = platform.machine().lower()
        target_name = (
            ("tdq-dispatch-darwin-arm64" if arch in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64")
            if platform.system() == "Darwin"
            else "tdq-dispatch-linux-x86_64"
        )
        unix_bin = bin_dir / "tdq-dispatch"
        specific_bin = bin_dir / target_name
        if specific_bin.is_file() and not unix_bin.exists():
            shutil.copy2(specific_bin, unix_bin)
        if unix_bin.is_file():
            try:
                unix_bin.chmod(0o755)
            except OSError:
                pass
        return (unix_bin if unix_bin.is_file() else None), "./bin/tdq-dispatch --event"
    win_bin = bin_dir / "tdq-dispatch.exe"
    return (win_bin if win_bin.is_file() else None), "bin\\tdq-dispatch.exe --event"


def _try_cargo_build_fallback(
    installed_dir: Path, repo_root: Path, expected_version: str
) -> Path | None:
    """Attempt local `cargo build --release` when prebuilt tdq-dispatch fails or is missing."""
    if os.environ.get("TDQ_KHONG_CHAM_MAY") == "1":
        return None
    cargo_bin = shutil.which("cargo")
    manifest = repo_root / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
    if not cargo_bin or not manifest.is_file():
        return None
    _log(f"attempting cargo build --release fallback from {manifest}")
    proc = subprocess.run(
        [cargo_bin, "build", "--release", "--manifest-path", str(manifest)],
        check=False,
        **_subprocess_kwargs(180),
    )
    if proc.returncode != 0:
        _log(f"cargo build fallback failed rc={proc.returncode}")
        return None
    bin_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    built_bin = manifest.parent / "target" / "release" / bin_name
    if not built_bin.is_file():
        return None
    dest_bin = installed_dir / "bin" / bin_name
    dest_bin.parent.mkdir(parents=True, exist_ok=True)
    _copy_file_safe(built_bin, dest_bin)
    if platform.system() != "Windows":
        try:
            dest_bin.chmod(0o755)
        except OSError:
            pass
    if smoke_test_rust_binary(dest_bin, expected_version=expected_version):
        return dest_bin
    return None


def _install_tdq_cli_alias(
    native_bin: Path,
    installed_dir: Path,
    local_bin_dir: Path | None = None,
) -> Path | None:
    """Create `tdq` / `tdq.exe` multi-call alias next to native_bin and in ~/.local/bin."""
    if not native_bin.is_file():
        return None
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    sibling_alias = native_bin.parent / alias_name
    _copy_file_safe(native_bin, sibling_alias)
    if platform.system() != "Windows":
        try:
            sibling_alias.chmod(0o755)
        except OSError:
            pass
    if os.environ.get("TDQ_KHONG_CHAM_MAY") == "1" and local_bin_dir is None:
        return sibling_alias
    user_bin = local_bin_dir if local_bin_dir is not None else (Path.home() / ".local" / "bin")
    user_bin.mkdir(parents=True, exist_ok=True)
    user_alias = user_bin / alias_name
    if platform.system() != "Windows":
        try:
            if user_alias.exists() or user_alias.is_symlink():
                user_alias.unlink()
            os.symlink(native_bin, user_alias)
            return user_alias
        except OSError:
            pass
    _copy_file_safe(native_bin, user_alias)
    return user_alias


def _adjust_hooks_for_platform(installed_dir: Path, repo_root: Path | None = None) -> None:
    """Verify native tdq-dispatch binary (with optional cargo build fallback) and rewrite hooks.json."""
    hooks_file = installed_dir / "hooks.json"
    bin_dir = installed_dir / "bin"
    if not hooks_file.is_file():
        return
    expected_version = _read_expected_version(installed_dir)
    native_bin, direct_prefix = _prepare_native_binary(bin_dir, installed_dir)
    if native_bin and smoke_test_rust_binary(native_bin, expected_version=expected_version):
        _install_tdq_cli_alias(native_bin, installed_dir)
        _rewrite_hooks_command_prefix(hooks_file, direct_prefix)
        return
    built_bin = _try_cargo_build_fallback(installed_dir, repo_root or ROOT_DIR, expected_version)
    if built_bin is not None:
        _install_tdq_cli_alias(built_bin, installed_dir)
        _rewrite_hooks_command_prefix(hooks_file, direct_prefix)
        return
    msg = (
        f"[ERROR] Native tdq-dispatch binary missing or failed v{expected_version} smoke/version check "
        f"under {bin_dir}. Build it with: cargo build --release --manifest-path "
        "hooks/rust/tdq-dispatch/Cargo.toml"
    )
    print(msg, file=sys.stderr)
    raise RuntimeError(msg)


def _find_agy_cli() -> str:
    if platform.system() == "Windows":
        found = shutil.which("agy.EXE") or shutil.which("agy.exe") or shutil.which("agy")
        if found:
            return found
        fallback = Path.home() / "AppData" / "Local" / "Programs" / "Antigravity" / "bin" / "agy.EXE"
        if fallback.is_file():
            return str(fallback)
        return "agy.exe"
    return shutil.which("agy") or "agy"


def _run_agy_command(*args) -> subprocess.CompletedProcess:
    agy_cmd = _find_agy_cli()
    kw = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 30}
    if platform.system() == "Windows":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        return subprocess.run([agy_cmd, *args], check=False, **kw)
    except FileNotFoundError:
        return subprocess.CompletedProcess([agy_cmd, *args], returncode=127, stdout="", stderr="agy CLI not found on PATH")


def _git_pull_ff_only(repo_root: Path) -> bool:
    print("\n0. Pulling latest updates from git remote (git pull --ff-only)...")
    kw = {"cwd": str(repo_root), "capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 60}
    if platform.system() == "Windows":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run(["git", "-C", str(repo_root), "pull", "--ff-only"], check=False, **kw)
    except FileNotFoundError:
        print("   [ERROR] git CLI not found on PATH.", file=sys.stderr)
        return False
    if proc.returncode != 0:
        print(f"   [ERROR] git pull --ff-only failed ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}", file=sys.stderr)
        return False
    print(f"   [OK] {proc.stdout.strip() or 'Repository is up to date.'}")
    return True


def _prompt_rtk_install(args, stdin_tty=None, ask_fn=input) -> bool:
    """Return True when --with-rtk is passed or interactive user approves."""
    if getattr(args, "with_rtk", False):
        return True
    is_tty = bool(stdin_tty) if stdin_tty is not None else bool(sys.stdin.isatty())
    if not is_tty:
        return False
    print("\n   Optional token-saving tools missing (rtk + rg).")
    print(
        "   Sources: github.com/rtk-ai/rtk & BurntSushi/ripgrep"
        " (SHA256-verified -> ~/.local/bin)"
    )
    try:
        ans = ask_fn("   Install rtk + rg user-level now? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes")


def _handle_rtk_trigger(
    args, src: Path | None = None, stdin_tty=None, ask_fn=input
) -> int:
    """Detect rtk/rg after install and ask consent before user-level setup."""
    tools_dir = str(ROOT_DIR / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from patches.common_utils import import_rtk_integration

    rtk_mod = import_rtk_integration(ROOT_DIR, src)
    if getattr(args, "skip_rtk", False):
        print("   [NOTE] RTK/rg trigger skipped (--skip-rtk).")
        return 0
    st_rtk = rtk_mod.probe_rtk(cwd=str(ROOT_DIR))
    rg_bin = rtk_mod.locate_rg_binary()
    if st_rtk.get("valid") and rg_bin:
        if not getattr(args, "dry_run", False):
            rtk_mod.ensure_rtk_config()
        print(f"   [OK] rtk ({st_rtk.get('version')}) & rg ready.")
        return 0
    if getattr(args, "dry_run", False):
        msg = (
            "Would install SHA256-verified rtk + rg into ~/.local/bin."
            if getattr(args, "with_rtk", False)
            else "Missing rtk/rg detected; run with --with-rtk or approve prompt."
        )
        print(f"[DRY-RUN] {msg}")
        return 0
    if not _prompt_rtk_install(args, stdin_tty=stdin_tty, ask_fn=ask_fn):
        print(
            "   [NOTE] rtk/rg not installed. Install with permission anytime:"
            " py -3 install.py --with-rtk"
        )
        return 0
    res = rtk_mod.install_rtk_and_rg(approve=True)
    if res.get("ok"):
        print(
            f"   [OK] Installed rtk ({res.get('rtk_version')})"
            f" & rg ({res.get('rg_version')})."
        )
        return 0
    print(f"   [WARN] rtk/rg install failed: {res.get('reason')}", file=sys.stderr)
    return 1 if getattr(args, "with_rtk", False) else 0


def _import_caveman_config(src: Path | None = None):
    """Import caveman_config from compiled plugin scripts or repo scripts."""
    candidates = []
    if src is not None:
        candidates.append(str(Path(src) / "scripts"))
    candidates.append(str(PLUGIN_SRC / "scripts"))
    candidates.append(str(ROOT_DIR / "scripts"))
    for cand in candidates:
        if cand not in sys.path and os.path.isdir(cand):
            sys.path.insert(0, cand)
    import caveman_config

    return caveman_config


def _preserve_legacy_caveman_backup(src: Path, target: Path) -> None:
    """Migrate any legacy `target/mcp_config.json.bak` to `~/.tdq/caveman-mcp-config.bak.json` before sync."""
    legacy_bak = target / "mcp_config.json.bak"
    if not legacy_bak.is_file():
        return
    try:
        caveman_mod = _import_caveman_config(src)
        if hasattr(caveman_mod, "migrate_legacy_backup"):
            caveman_mod.migrate_legacy_backup(target / "mcp_config.json")
    except (ImportError, OSError, ValueError) as exc:
        _log(f"could not migrate legacy Caveman backup: {exc}")


def _prompt_caveman_enable(args, stdin_tty=None, ask_fn=input) -> bool:
    """Return True when --with-caveman is passed or interactive user approves."""
    if getattr(args, "with_caveman", False):
        return True
    is_tty = bool(stdin_tty) if stdin_tty is not None else bool(sys.stdin.isatty())
    if not is_tty:
        return False
    print("\n   Optional Caveman MCP schema shrink proxy (opt-in).")
    print("   Wraps chrome-devtools, tavily-primary via tdq_mcp_launcher.mjs (~/.tdq/caveman.json).")
    try:
        ans = ask_fn("   Enable Caveman MCP schema shrink now? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes")


def _wrap_target_mcp(caveman_mod, src: Path | None, target: Path | None) -> list[str]:
    """Wrap installed target mcp_config.json if present; return wrapped server names."""
    if target is None:
        return []
    mcp_file = Path(target) / "mcp_config.json"
    if not mcp_file.is_file():
        return []
    proxy_script = Path(target) / "scripts" / caveman_mod.PROXY_SCRIPT_NAME
    if not proxy_script.is_file() and src is not None:
        src_proxy = Path(src) / "scripts" / caveman_mod.PROXY_SCRIPT_NAME
        if src_proxy.is_file():
            proxy_script = src_proxy
    caveman_mod.wrap_mcp_config(mcp_file, proxy_script)
    after = caveman_mod.probe_caveman(plugin_root=Path(target))
    return list(after.get("mcp_wrapped_servers") or [])


def _handle_caveman_trigger(
    args,
    src: Path | None = None,
    target: Path | None = None,
    stdin_tty=None,
    ask_fn=input,
) -> int:
    """Detect Caveman opt-in state and wrap MCP config only with explicit consent."""
    if getattr(args, "skip_caveman", False):
        print("   [NOTE] Caveman MCP shrink trigger skipped (--skip-caveman).")
        return 0
    caveman_mod = _import_caveman_config(src)
    dry_run = bool(getattr(args, "dry_run", False))
    probe_root = target if (target is not None and not dry_run) else src
    probe = caveman_mod.probe_caveman(plugin_root=probe_root)
    if probe.get("enabled"):
        if dry_run:
            print("[DRY-RUN] Caveman MCP shrink already enabled; would wrap installed mcp_config.json.")
            return 0
        wrapped = _wrap_target_mcp(caveman_mod, src, target)
        caveman_mod.enable_caveman(approve=True, wrapped_servers=wrapped)
        print(f"   [OK] Caveman MCP shrink active (wrapped: {', '.join(wrapped) or 'none'}).")
        return 0
    if dry_run:
        msg = (
            "Would enable Caveman opt-in (~/.tdq/caveman.json) and wrap mcp_config.json."
            if getattr(args, "with_caveman", False)
            else "Caveman MCP shrink is opt-in (disabled); run with --with-caveman or approve prompt."
        )
        print(f"[DRY-RUN] {msg}")
        return 0
    if not _prompt_caveman_enable(args, stdin_tty=stdin_tty, ask_fn=ask_fn):
        print(
            "   [NOTE] Caveman MCP shrink left disabled (opt-in). Enable anytime:"
            " py -3 scripts/tdq_setup.py --with-caveman"
        )
        return 0
    wrapped = _wrap_target_mcp(caveman_mod, src, target)
    caveman_mod.enable_caveman(approve=True, wrapped_servers=wrapped)
    print(f"   [OK] Caveman MCP shrink enabled (wrapped: {', '.join(wrapped) or 'none'}).")
    return 0


def _import_devtool_mcp(src: Path | None = None):
    """Import tdq_devtool_mcp from compiled plugin scripts or repo scripts."""
    candidates = []
    if src is not None:
        candidates.append(str(Path(src) / "scripts"))
    candidates.extend((str(PLUGIN_SRC / "scripts"), str(ROOT_DIR / "scripts")))
    for cand in candidates:
        if cand not in sys.path and os.path.isdir(cand):
            sys.path.insert(0, cand)
    import tdq_devtool_mcp

    return tdq_devtool_mcp


def _apply_full_mcp_sync(devtool_mod, mode: str) -> tuple[bool, str, int]:
    """Run user-level Chrome DevTools MCP sync helpers and return (ok, warning, removed_count)."""
    res_cfg = devtool_mod.sync_chrome_devtools_config(workspace_mode=mode)
    res_mcp = devtool_mod.sync_user_gemini_mcp(workspace_mode=mode, enable_memory_debugging=True)
    res_cli = devtool_mod.sync_agy_cli_trusted_workspaces()
    res_locks = devtool_mod.clean_stale_chrome_locks()
    ok = all(bool(item.get("ok")) for item in (res_cfg, res_mcp, res_cli, res_locks))
    warn = str(res_cfg.get("security_warning") or "")
    removed = len(res_locks.get("removed") or [])
    return ok, warn, removed


def _run_full_mcp_live(devtool_mod, mode: str, sec_warn: str) -> int:
    """Apply live user-level Chrome DevTools MCP configuration and emit status."""
    ok, warn, removed = _apply_full_mcp_sync(devtool_mod, mode)
    final_warn = warn or sec_warn
    if final_warn:
        print(f"   [WARN] {final_warn}")
    if not ok:
        _log("full Chrome DevTools MCP sync failed or hit corrupt JSON")
        return 1
    print(f"   [OK] Full Chrome DevTools MCP configured (mode={mode}, stale_locks_cleaned={removed}).")
    return 0


def _handle_full_mcp_trigger(args, src: Path | None = None) -> int:
    """Configure opt-in user-level full Chrome DevTools MCP without altering plugin bundle."""
    if getattr(args, "skip_full_mcp", False):
        print("   [NOTE] Full Chrome DevTools MCP setup skipped (--skip-full-mcp).")
        return 0
    is_cli_dry = bool(getattr(args, "dry_run", False))
    if not getattr(args, "with_full_mcp", False):
        tag = "[DRY-RUN] " if is_cli_dry else "   [NOTE] "
        print(f"{tag}Full Chrome DevTools MCP is opt-in; pass --with-full-mcp to configure.")
        return 0
    mode = str(getattr(args, "chrome_workspace_mode", "all_drives"))
    devtool_mod = _import_devtool_mcp(src)
    sec_warn = devtool_mod.ALL_DRIVES_SECURITY_WARNING if mode == "all_drives" else ""
    if is_cli_dry or os.environ.get("TDQ_KHONG_CHAM_MAY", "").strip() == "1":
        print(f"[DRY-RUN] Would configure user-level Chrome DevTools MCP (mode={mode}) and clean stale locks.")
        if sec_warn:
            print(f"[DRY-RUN] [WARN] {sec_warn}")
        return 0
    return _run_full_mcp_live(devtool_mod, mode, sec_warn)


def _build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for the Antigravity user-level installer."""
    parser = argparse.ArgumentParser(description=f"Install {PLUGIN_NAME} native plugin to user-level Antigravity.")
    parser.add_argument("--src", type=Path, default=PLUGIN_SRC, help=f"Source plugin directory (default: ./plugins/{PLUGIN_NAME})")
    parser.add_argument("--target", type=Path, default=TARGET_DIR, help=f"Target user-level directory (default: ~/.gemini/config/plugins/{PLUGIN_NAME})")
    parser.add_argument("--dry-run", action="store_true", help="Simulate installation without writing to disk")
    parser.add_argument("--no-enable", action="store_true", help="Do not automatically enable the plugin after install")
    parser.add_argument("--update", action="store_true", help="Run 'git pull --ff-only' in the repository before reinstalling")
    parser.add_argument("--with-rtk", action="store_true", help="Download and install SHA256-verified rtk + rg into ~/.local/bin")
    parser.add_argument("--skip-rtk", action="store_true", help="Skip rtk + rg installation check/prompt")
    parser.add_argument("--with-caveman", action="store_true", help="Enable Caveman MCP schema shrink proxy (opt-in -> ~/.tdq/caveman.json)")
    parser.add_argument("--skip-caveman", action="store_true", help="Skip Caveman MCP schema shrink check/prompt")
    parser.add_argument("--with-full-mcp", action="store_true", help="Configure opt-in user-level full Chrome DevTools MCP")
    parser.add_argument("--skip-full-mcp", action="store_true", help="Skip user-level full Chrome DevTools MCP setup")
    parser.add_argument(
        "--host",
        choices=("antigravity", "claude", "codex", "all", "auto"),
        default="auto",
        help="Target AI host (antigravity|claude|codex|all|auto)",
    )
    parser.add_argument("--scan-json", action="store_true", help="Print read-only multi-host manifest JSON and exit")
    parser.add_argument("--apply-manifest", action="store_true", help="Apply multi-host manifest configuration cleanly")
    parser.add_argument("--backup", action="store_true", help="Create .truoc-tdq.bak before mutating host configs")
    parser.add_argument(
        "--chrome-workspace-mode",
        choices=("all_drives", "safe_drives_plus_cwd", "scoped", "cwd"),
        default="all_drives",
        help="Workspace access mode for Chrome DevTools MCP (default: all_drives)",
    )
    return parser


def _validate_and_enable_plugin(target: Path, no_enable: bool) -> None:
    """Run Antigravity strict plugin validator and enable plugin unless --no-enable."""
    print("\n3. Validating installed user-level plugin with Antigravity validator...")
    val_proc = _run_agy_command("plugin", "validate", str(target), "--strict", "--json")
    if val_proc.returncode == 0:
        try:
            comps = json.loads(val_proc.stdout).get("components", {})
            print("   [OK] Validation passed: 0 errors, 0 warnings.")
            print(f"        Components: {comps.get('skills', 0)} skills, {comps.get('agents', 0)} agents, "
                  f"{comps.get('rules', 0)} rules, {comps.get('mcpServers', 0)} MCP servers, {comps.get('hooks', 0)} hooks.")
        except (ValueError, TypeError, AttributeError):
            print("   [OK] agy plugin validate completed.")
    else:
        print(f"   [NOTE] agy CLI check skipped or returned {val_proc.returncode} ({val_proc.stderr.strip()}).")
    if not no_enable:
        print(f"\n4. Enabling plugin '{PLUGIN_NAME}' in Antigravity...")
        enable_proc = _run_agy_command("plugin", "enable", PLUGIN_NAME)
        if enable_proc.returncode == 0:
            print(f"   [OK] Plugin '{PLUGIN_NAME}' is now ENABLED.")
        else:
            print(f"   [NOTE] Could not run 'agy plugin enable {PLUGIN_NAME}' ({enable_proc.stderr.strip()}).")
            print(f"          You can enable it manually in Antigravity UI or with: agy plugin enable {PLUGIN_NAME}")


def _run_multi_host_installer(args) -> int | None:
    """Delegate Claude/Codex/All setup cleanly via scripts/tdq_setup_hosts.py."""
    req_host = getattr(args, "host", "auto")
    if req_host in ("auto", "antigravity") and not getattr(args, "scan_json", False):
        return None
    scripts_dir = str(ROOT_DIR / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import tdq_setup_hosts
    if getattr(args, "scan_json", False):
        print(json.dumps(tdq_setup_hosts.scan_multi_host(req_host, project=str(ROOT_DIR)), indent=2, ensure_ascii=False))
        return 0
    if req_host == "antigravity":
        return None
    res = tdq_setup_hosts.apply_multi_host_setup(
        host=req_host,
        project=str(ROOT_DIR),
        repo_root=ROOT_DIR,
        dry_run=bool(args.dry_run),
        backup=True,
        with_rtk=bool(args.with_rtk),
        with_caveman=bool(args.with_caveman),
        with_full_mcp=bool(args.with_full_mcp),
        workspace_mode=getattr(args, "chrome_workspace_mode", "all_drives"),
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("ok") else 1


def main() -> int:
    """Install tdq-workflow plugins across Antigravity, Claude Code, or Codex."""
    args = _build_arg_parser().parse_args()
    multi_rc = _run_multi_host_installer(args)
    if multi_rc is not None:
        return multi_rc
    if args.update and not args.dry_run and not _git_pull_ff_only(ROOT_DIR):
        return 1
    src, target = args.src.resolve(), args.target.resolve()
    if not (src / "plugin.json").is_file():
        print(f"[ERROR] Plugin package not found at: {src}", file=sys.stderr)
        print("Please ensure you run this installer from the repository root.", file=sys.stderr)
        return 1
    print("==================================================================")
    print(f"TDQ-Workflow Antigravity User-Level Installer ({PLUGIN_NAME})")
    print("==================================================================")
    print(f"Source Plugin: {src}\nTarget (User-Level): {target}\nOperating System: {platform.system()} ({platform.release()})")
    if args.dry_run:
        if args.update:
            print("[DRY-RUN] Would run: git -C <repo> pull --ff-only")
        _handle_rtk_trigger(args, src=src)
        _handle_caveman_trigger(args, src=src, target=target)
        _handle_full_mcp_trigger(args, src=src)
        print("[DRY-RUN] Verification complete. No files were copied.")
        return 0
    print("\n1. Installing plugin files into user-level directory...")
    _preserve_legacy_caveman_backup(src, target)
    print(f"   [OK] {_copy_tree(src, target)} files installed to {target}")
    print("\n2. Adjusting runtime commands for current operating system...")
    try:
        _adjust_hooks_for_platform(target)
    except RuntimeError:
        return 1
    print("   [OK] Runtime hook commands configured.")
    _validate_and_enable_plugin(target, args.no_enable)
    print("\n5. Checking optional token-saving tools (rtk + rg)...")
    rtk_rc = _handle_rtk_trigger(args, src=src)
    print("\n6. Checking optional Caveman MCP schema shrink (opt-in)...")
    caveman_rc = _handle_caveman_trigger(args, src=src, target=target)
    print("\n7. Checking optional Full Chrome DevTools MCP (opt-in)...")
    full_mcp_rc = _handle_full_mcp_trigger(args, src=src)
    print("\n==================================================================\nINSTALLATION SUCCESSFUL!\n==================================================================")
    print(f"The {PLUGIN_NAME} plugin is now installed at user-level:\n  {target}\n\nIt will automatically load in any Antigravity workspace.\nTo check status anytime: agy plugin list\n==================================================================")
    return rtk_rc or caveman_rc or full_mcp_rc


if __name__ == "__main__":
    raise SystemExit(main())
