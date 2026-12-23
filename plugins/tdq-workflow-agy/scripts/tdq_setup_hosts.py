#!/usr/bin/env python3
"""Multi-host setup orchestrator for Antigravity, Claude Code, and Codex CLI."""

from __future__ import annotations

import json
import os
import platform
import shutil
import stat
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import caveman_config  # noqa: E402
import rtk_integration  # noqa: E402
import tdq_devtool_mcp  # noqa: E402
import tdq_lsp  # noqa: E402
import utf8_io  # noqa: E402, F401

VALID_HOST_FLAGS = ("antigravity", "claude", "codex", "all", "auto")
_SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache"})
_SKIP_EXTS = (".pyc", ".pyo")
_PRE_TOOL_GUARDS: dict[str, tuple[tuple[str, str], ...]] = {
    "claude": (
        ("Edit|Write|MultiEdit|NotebookEdit|AskUserQuestion|EnterPlanMode|ExitPlanMode|Agent", "--profile guided --edit-guard"),
        ("Bash|PowerShell", "--profile guided --shell-guard"),
        ("mcp__.*", "--profile guided --mcp-guard"),
    ),
    "codex": (
        ("apply_patch|edit_file|write_file|Edit|Write", "--profile guided --edit-guard"),
        ("shell|Bash|exec_command|run_command", "--profile guided --shell-guard"),
        ("mcp__.*", "--profile guided --mcp-guard"),
    ),
}
_PASSTHROUGH_FLAGS = (
    "check_rtk", "check_caveman", "check_full_mcp", "doctor",
    "restart_check", "refresh_config", "enable_caveman", "disable_caveman",
    "install_rtk", "set_tavily_key", "tui",
)


def _log(message: str) -> None:
    """Emit an ISO-timestamped line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_setup_hosts: {message}", file=sys.stderr)


def resolve_user_home(home: Path | str | None = None) -> Path:
    """Resolve user home directory from explicit arg, HOME, USERPROFILE, or Path.home."""
    return caveman_config._resolve_user_home(home)


def resolve_codex_home(home: Path | str | None = None) -> Path:
    """Resolve Codex home directory respecting CODEX_HOME only when home unspecified."""
    if home is None:
        env_codex = os.environ.get("CODEX_HOME", "").strip()
        if env_codex:
            return Path(env_codex).expanduser()
    return resolve_user_home(home) / ".codex"


def resolve_target_hosts(host: str = "auto", home: Path | str | None = None) -> list[str]:
    """Expand `--host` flag (`all`, `auto`, or concrete host) into ordered host list."""
    raw = str(host or "auto").strip().lower()
    if raw == "all":
        return ["antigravity", "claude", "codex"]
    if raw in ("antigravity", "agy"):
        return ["antigravity"]
    if raw in ("claude", "codex"):
        return [raw]
    return [caveman_config.normalize_host("auto", home=home)]


def _native_binary_name(platform_name: str | None = None, arch: str | None = None) -> str:
    """Return platform-specific `tdq-dispatch` binary filename."""
    plat = (platform_name or sys.platform).lower()
    if plat.startswith("win"):
        return "tdq-dispatch.exe"
    mach = (arch or platform.machine()).lower()
    if plat == "darwin":
        return "tdq-dispatch-darwin-arm64" if mach in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
    return "tdq-dispatch-linux-x86_64"


def _is_tdq_cli_symlink(cand: Path) -> bool:
    """Reject candidate binaries that resolve to `tdq` / `tdq.exe` symlink mode."""
    if not cand.is_symlink():
        return False
    return Path(os.path.realpath(cand)).name.lower() in ("tdq", "tdq.exe")


def resolve_native_dispatch_binary(
    plugin_root: Path,
    repo_root: Path | None = None,
    platform_name: str | None = None,
    arch: str | None = None,
) -> Path:
    """Resolve absolute non-symlink native `tdq-dispatch` path, failing closed if absent."""
    plat = (platform_name or sys.platform).lower()
    name = _native_binary_name(plat, arch)
    roots = [Path(plugin_root)]
    if repo_root is not None:
        roots.append(Path(repo_root))
    candidates = [r / "bin" / name for r in roots]
    if not plat.startswith("win"):
        candidates.extend(r / "bin" / "tdq-dispatch" for r in roots)
    for cand in candidates:
        if cand.is_file() and cand.stat().st_size > 0 and not _is_tdq_cli_symlink(cand):
            if not plat.startswith("win"):
                os.chmod(cand, 0o755)
            return cand.resolve()
    raise FileNotFoundError(f"Missing native binary {name} under {plugin_root}")


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    """Atomically write bytes via sibling temp file and os.replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), prefix=f".{dest.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp_name, dest)
    except OSError:
        if os.path.lexists(tmp_name):
            os.unlink(tmp_name)
        raise


def _copy_file_rotate_locked(src: Path, dest: Path) -> None:
    """Copy `src` to `dest`, rotating locked Windows `.exe` binaries safely."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        os.chmod(dest, stat.S_IWRITE)
    try:
        shutil.copy2(src, dest)
    except PermissionError:
        if os.name != "nt" or dest.suffix.lower() != ".exe":
            raise
        rotated = dest.with_name(f"{dest.name}.old.{os.getpid()}")
        os.replace(dest, rotated)
        shutil.copy2(src, dest)


class _BackupLedger:
    """Track prior file bytes and restore cleanly on rollback."""

    def __init__(self, create_bak: bool = True) -> None:
        self.create_bak = create_bak
        self._records: list[tuple[Path, bytes | None, Path | None, bool]] = []
        self._seen: set[Path] = set()

    def snapshot(self, target: Path) -> None:
        """Record original content (or None) and optionally write `.truoc-tdq.bak`."""
        resolved = target.expanduser()
        if resolved in self._seen:
            return
        self._seen.add(resolved)
        existed = resolved.is_file()
        old_bytes = resolved.read_bytes() if existed else None
        bak_path = resolved.with_name(f"{resolved.name}.truoc-tdq.bak") if existed else None
        bak_existed = bool(bak_path and bak_path.is_file())
        if existed and self.create_bak and bak_path is not None:
            _atomic_write_bytes(bak_path, old_bytes or b"")
        self._records.append((resolved, old_bytes, bak_path, bak_existed))

    def rollback(self) -> None:
        """Restore all recorded files and clean newly created targets/backups."""
        for target, old_bytes, bak_path, bak_existed in reversed(self._records):
            if old_bytes is None:
                if target.is_file():
                    target.unlink()
            else:
                _atomic_write_bytes(target, old_bytes)
            if bak_path is not None and not bak_existed and bak_path.is_file():
                bak_path.unlink()


def _copy_plugin_tree(src: Path, dst: Path, ledger: _BackupLedger) -> int:
    """Copy plugin tree into `dst` skipping `__pycache__`/`.pyc`, tracking every file."""
    count = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        rel = Path(root).relative_to(src)
        for name in sorted(files):
            if name.endswith(_SKIP_EXTS):
                continue
            target = dst / rel / name
            ledger.snapshot(target)
            _copy_file_rotate_locked(Path(root) / name, target)
            count += 1
    return count


def _read_json_obj(path: Path) -> dict[str, Any]:
    """Read JSON object cleanly or raise ValueError if corrupt."""
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _write_json_tracked(path: Path, data: dict[str, Any], ledger: _BackupLedger) -> None:
    """Snapshot `path` and atomically write formatted JSON."""
    ledger.snapshot(path)
    payload = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _atomic_write_bytes(path, payload)


def _is_tdq_hook_entry(entry: Any) -> bool:
    """Return True if a hook group entry invokes TDQ hook runtime."""
    raw = json.dumps(entry, ensure_ascii=False)
    return "tdq-dispatch" in raw or "tdq_hook_" in raw


def _hook_cmd(abs_bin: Path, host: str, event: str, extra: str = "") -> str:
    """Format quoted absolute hook binary command line for Claude or Codex."""
    tail = f" {extra}" if extra else ""
    return f'"{abs_bin}" --host {host} --event {event}{tail}'


def _build_host_hooks(abs_bin: Path, host: str) -> dict[str, list[dict[str, Any]]]:
    """Build 3-event hooks map with split edit/shell/MCP guards and resolved absolute binary."""
    guards = _PRE_TOOL_GUARDS.get(host, _PRE_TOOL_GUARDS["claude"])
    return {
        "SessionStart": [{"matcher": "", "hooks": [{"type": "command", "command": _hook_cmd(abs_bin, host, "SessionStart", "--silent-on-idle")}]}],
        "PreToolUse": [
            {"matcher": matcher, "hooks": [{"type": "command", "command": _hook_cmd(abs_bin, host, "PreToolUse", flags)}]}
            for matcher, flags in guards
        ],
        "Stop": [{"matcher": "", "hooks": [{"type": "command", "command": _hook_cmd(abs_bin, host, "Stop", "--deep-only")}]}],
    }


def _merge_hooks_section(existing_hooks: dict[str, Any], abs_bin: Path, host: str) -> dict[str, Any]:
    """Replace TDQ hook entries inside `existing_hooks` while preserving external hooks."""
    merged = {k: list(v) if isinstance(v, list) else v for k, v in existing_hooks.items()}
    for event, tdq_entries in _build_host_hooks(abs_bin, host).items():
        kept = [item for item in (merged.get(event) or []) if not _is_tdq_hook_entry(item)]
        merged[event] = kept + tdq_entries
    return merged


def _install_claude_user_configs(
    resolved_home: Path,
    installed_plugin: Path,
    abs_bin: Path,
    ledger: _BackupLedger,
) -> list[Path]:
    """Update `~/.claude.json` and `~/.claude/settings.json` with atomic backups."""
    launcher = installed_plugin / "scripts" / "tdq_mcp_launcher.mjs"
    claude_json = resolved_home / ".claude.json"
    c_data = _read_json_obj(claude_json)
    servers = dict(c_data.get("mcpServers") or {})
    servers["lsp"] = {"command": "node", "args": [str(launcher), "lsp"]}
    c_data["mcpServers"] = servers
    _write_json_tracked(claude_json, c_data, ledger)

    settings_json = resolved_home / ".claude" / "settings.json"
    s_data = _read_json_obj(settings_json)
    perms = dict(s_data.get("permissions") or {})
    allows = list(perms.get("allow") or [])
    if "mcp__lsp__*" not in allows:
        allows.append("mcp__lsp__*")
    perms["allow"] = allows
    s_data["permissions"] = perms
    s_data["hooks"] = _merge_hooks_section(dict(s_data.get("hooks") or {}), abs_bin, "claude")
    _write_json_tracked(settings_json, s_data, ledger)
    return [claude_json, settings_json]


def _set_toml_feature_flag(raw_text: str, key: str, value_toml: str) -> str:
    """Ensure `[features] key = value_toml` in Codex config.toml preserving all sections."""
    sections = caveman_config._split_toml_sections_raw(raw_text)
    feat = next((lines for parts, lines in sections if parts == ["features"]), None)
    if feat is None:
        feat = ["[features]"]
        sections.append((["features"], feat))
    caveman_config._set_toml_section_kv(feat, key, value_toml)
    return caveman_config._join_toml_sections(sections)


def _install_codex_agents(src_plugin: Path, codex_dir: Path, ledger: _BackupLedger) -> int:
    """Copy `codex-agents/*.toml` into `~/.codex/agents/` tracking backups."""
    src_agents = src_plugin / "codex-agents"
    if not src_agents.is_dir():
        return 0
    dst_agents = codex_dir / "agents"
    copied = 0
    for agent_file in sorted(src_agents.glob("*.toml")):
        dest = dst_agents / agent_file.name
        ledger.snapshot(dest)
        _copy_file_rotate_locked(agent_file, dest)
        copied += 1
    return copied


def _update_codex_config_toml(
    codex_dir: Path,
    installed_plugin: Path,
    ledger: _BackupLedger,
) -> Path:
    """Enable `multi_agent_v2 = true` and register `[mcp_servers.lsp]` in config.toml."""
    toml_path = codex_dir / "config.toml"
    raw_text = toml_path.read_text(encoding="utf-8") if toml_path.is_file() else ""
    if raw_text and not caveman_config.validate_toml_text(raw_text):
        raise ValueError(f"Corrupt TOML at {toml_path}")
    launcher = installed_plugin / "scripts" / "tdq_mcp_launcher.mjs"
    updated = _set_toml_feature_flag(raw_text, "multi_agent_v2", "true")
    updated = caveman_config.upsert_toml_mcp_server(updated, "lsp", "node", [str(launcher), "lsp"])
    ledger.snapshot(toml_path)
    _atomic_write_bytes(toml_path, updated.encode("utf-8"))
    return toml_path


def _install_codex_hooks_json(codex_dir: Path, abs_bin: Path, ledger: _BackupLedger) -> Path:
    """Update `~/.codex/hooks.json` with resolved native binary paths."""
    hooks_path = codex_dir / "hooks.json"
    data = _read_json_obj(hooks_path)
    data["hooks"] = _merge_hooks_section(dict(data.get("hooks") or {}), abs_bin, "codex")
    _write_json_tracked(hooks_path, data, ledger)
    return hooks_path


def _apply_caveman_addon(host: str, home: Path) -> dict[str, Any]:
    """Wrap host MCP config with Caveman proxy and persist enabled opt-in state."""
    cfg_file = (resolve_codex_home(home) / "config.toml") if host == "codex" else (home / ".claude.json")
    if not cfg_file.is_file():
        return {"wrapped": [], "enabled": None}
    proxy = SCRIPTS_DIR / caveman_config.PROXY_SCRIPT_NAME
    wrapped = list(caveman_config.wrap_mcp_config(cfg_file, proxy, home=str(home)) or [])
    state = caveman_config.enable_caveman(approve=True, wrapped_servers=wrapped, home=str(home))
    if not state.get("ok"):
        raise RuntimeError(f"Caveman enable failed: {state.get('reason') or 'unknown'}")
    return {"wrapped": wrapped, "enabled": state}


def _apply_addons(
    host: str,
    home: Path,
    with_rtk: bool,
    with_caveman: bool,
    with_full_mcp: bool,
    workspace_mode: str,
) -> dict[str, Any]:
    """Optionally configure consented RTK, Chrome DevTools, and Caveman add-ons."""
    out: dict[str, Any] = {}
    if with_rtk:
        rtk_res = rtk_integration.install_rtk_and_rg(approve=True)
        if not rtk_res.get("ok"):
            raise RuntimeError(f"RTK install failed: {rtk_res.get('reason') or 'unknown'}")
        out["rtk"] = rtk_res
    if with_full_mcp:
        out["chrome_devtools"] = tdq_devtool_mcp.sync_host_devtool_mcp(
            home=home, host=host, workspace_mode=workspace_mode
        )
    if with_caveman:
        res = _apply_caveman_addon(host, home)
        out["caveman"] = res["wrapped"]
        if res["enabled"] is not None:
            out["caveman_enabled"] = res["enabled"]
    return out


def _apply_claude(
    repo_root: Path,
    resolved_home: Path,
    ledger: _BackupLedger,
    src_override: Path | None,
) -> dict[str, Any]:
    """Install Claude plugin bundle and update `~/.claude*` configs."""
    src_plugin = Path(src_override) if src_override else (repo_root / "claude-plugin")
    dst_plugin = resolved_home / ".claude" / "plugins" / "tdq-workflow-claude"
    if not src_plugin.is_dir():
        raise FileNotFoundError(f"Missing Claude plugin source at {src_plugin}")
    files_copied = _copy_plugin_tree(src_plugin, dst_plugin, ledger)
    abs_bin = resolve_native_dispatch_binary(dst_plugin, repo_root=repo_root)
    updated_files = _install_claude_user_configs(resolved_home, dst_plugin, abs_bin, ledger)
    return {
        "ok": True,
        "host": "claude",
        "installed_plugin": str(dst_plugin),
        "native_binary": str(abs_bin),
        "files_copied": files_copied,
        "updated_configs": [str(p) for p in updated_files],
    }


def _apply_codex(
    repo_root: Path,
    resolved_home: Path,
    ledger: _BackupLedger,
    src_override: Path | None,
) -> dict[str, Any]:
    """Install Codex plugin bundle, agents/*.toml, config.toml, and hooks.json."""
    src_plugin = Path(src_override) if src_override else (repo_root / "codex-plugin")
    codex_dir = resolve_codex_home(resolved_home)
    dst_plugin = codex_dir / "plugins" / "tdq-workflow-codex"
    if not src_plugin.is_dir():
        raise FileNotFoundError(f"Missing Codex plugin source at {src_plugin}")
    files_copied = _copy_plugin_tree(src_plugin, dst_plugin, ledger)
    agents_copied = _install_codex_agents(src_plugin, codex_dir, ledger)
    abs_bin = resolve_native_dispatch_binary(dst_plugin, repo_root=repo_root)
    toml_path = _update_codex_config_toml(codex_dir, dst_plugin, ledger)
    hooks_path = _install_codex_hooks_json(codex_dir, abs_bin, ledger)
    return {
        "ok": True,
        "host": "codex",
        "installed_plugin": str(dst_plugin),
        "native_binary": str(abs_bin),
        "files_copied": files_copied,
        "agents_copied": agents_copied,
        "updated_configs": [str(toml_path), str(hooks_path)],
    }


def apply_host_setup(
    host: str,
    project: str = ".",
    home: Path | str | None = None,
    repo_root: Path | None = None,
    dry_run: bool = False,
    backup: bool = True,
    with_rtk: bool = False,
    with_caveman: bool = False,
    with_full_mcp: bool = False,
    workspace_mode: str = "all_drives",
    src_override: Path | None = None,
) -> dict[str, Any]:
    """Apply multi-host TDQ setup with atomic `.truoc-tdq.bak` and full rollback."""
    root = Path(repo_root) if repo_root is not None else SCRIPTS_DIR.parent
    resolved_home = resolve_user_home(home)
    norm_host = "antigravity" if host == "agy" else host
    if dry_run:
        return {"ok": True, "host": norm_host, "dry_run": True, "changed": True, "project": str(project)}
    if norm_host == "antigravity":
        import tdq_setup
        receipt = tdq_setup.apply_setup_manifest(
            project=project, setupfully=True, with_full_mcp=with_full_mcp, workspace_mode=workspace_mode, dry_run=False
        )
        return {"ok": True, "host": "antigravity", **receipt}
    ledger = _BackupLedger(create_bak=backup)
    try:
        res = (
            _apply_codex(root, resolved_home, ledger, src_override)
            if norm_host == "codex"
            else _apply_claude(root, resolved_home, ledger, src_override)
        )
        res["addons"] = _apply_addons(norm_host, resolved_home, with_rtk, with_caveman, with_full_mcp, workspace_mode)
        _log(f"apply_host_setup host={norm_host} ok=True")
        return res
    except Exception:
        ledger.rollback()
        raise


def scan_host(host: str, project: str = ".", home: Path | str | None = None) -> dict[str, Any]:
    """Scan read-only readiness for one host (`antigravity`, `claude`, or `codex`)."""
    resolved_home = resolve_user_home(home)
    lsp_reg = tdq_lsp.inspect_host_lsp_registration(host=host, home=str(resolved_home))
    rtk_st = rtk_integration.probe_rtk(cwd=project, host=host)
    caveman_st = caveman_config.probe_caveman(home=str(resolved_home), host=host, project_dir=project)
    devtool_st = tdq_devtool_mcp.check_devtool_setup(home=resolved_home, host=host)
    return {
        "host": host,
        "home": str(resolved_home),
        "lsp": lsp_reg,
        "rtk": rtk_st,
        "rg_path": rtk_integration.locate_rg_binary() or "",
        "caveman": caveman_st,
        "chrome_devtools": devtool_st,
    }


def scan_multi_host(host: str = "auto", project: str = ".", home: Path | str | None = None) -> dict[str, Any]:
    """Scan readiness across resolved target host(s) without modifying disk."""
    hosts = resolve_target_hosts(host, home=home)
    results = {h: scan_host(h, project=project, home=home) for h in hosts}
    _log(f"scan_multi_host hosts={hosts}")
    return {
        "schema_version": 1,
        "requested_host": host,
        "hosts": hosts,
        "claude_debt_count": 0,
        "project": str(project),
        "results": results,
    }


def apply_multi_host_setup(
    host: str = "auto",
    project: str = ".",
    home: Path | str | None = None,
    repo_root: Path | None = None,
    dry_run: bool = False,
    backup: bool = True,
    with_rtk: bool = False,
    with_caveman: bool = False,
    with_full_mcp: bool = False,
    workspace_mode: str = "all_drives",
) -> dict[str, Any]:
    """Apply setup cleanly across all resolved target hosts."""
    hosts = resolve_target_hosts(host, home=home)
    results = [
        apply_host_setup(
            h, project=project, home=home, repo_root=repo_root, dry_run=dry_run, backup=backup,
            with_rtk=with_rtk, with_caveman=with_caveman, with_full_mcp=with_full_mcp, workspace_mode=workspace_mode,
        )
        for h in hosts
    ]
    return {"schema_version": 1, "ok": all(r.get("ok") for r in results), "hosts": hosts, "dry_run": dry_run, "results": results}


def dispatch_cli(args: Any, project: str) -> int | None:
    """Handle explicit multi-host setup CLI invocations before Antigravity hijack."""
    req_host = str(getattr(args, "host", "auto") or "auto").lower()
    if req_host in ("auto", "antigravity") and os.environ.get("TDQ_HOST", "").lower() not in ("claude", "codex"):
        return None
    if any(bool(getattr(args, flag, False)) for flag in _PASSTHROUGH_FLAGS):
        return None
    apply_req = bool(getattr(args, "apply_manifest", False))
    if getattr(args, "scan_json", False) or not apply_req:
        payload = scan_multi_host(req_host, project=project)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    payload = apply_multi_host_setup(
        host=req_host,
        project=project,
        dry_run=bool(getattr(args, "dry_run", False)),
        backup=True,
        with_rtk=bool(getattr(args, "with_rtk", False)),
        with_caveman=bool(getattr(args, "with_caveman", False)),
        with_full_mcp=bool(getattr(args, "with_full_mcp", False)),
        workspace_mode=getattr(args, "chrome_workspace_mode", "all_drives") or "all_drives",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload.get("ok") else 1
