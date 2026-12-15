#!/usr/bin/env python3
"""User-level Caveman opt-in config (~/.tdq/caveman.json) and MCP config wrapping."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import utf8_io  # noqa: F401 — forces UTF-8 stdio on Windows

CAVEMAN_MCP_SERVERS: tuple[str, ...] = ("chrome-devtools", "tavily-primary")
LEGACY_CAVEMAN_SERVERS: tuple[str, ...] = ("lsp",)
PROXY_SCRIPT_NAME = "tdq_mcp_shrink.py"
LAUNCHER_SCRIPT_NAME = "tdq_mcp_launcher.mjs"
BACKUP_FILENAME = "caveman-mcp-config.bak.json"
PROXY_ENV_VARS: dict[str, str] = {
    "PYTHONUTF8": "1",
    "PYTHONUNBUFFERED": "1",
}


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] caveman_config: {message}", file=sys.stderr)


def _now_iso() -> str:
    """Return current local ISO-8601 timestamp with second precision."""
    return datetime.now().isoformat(timespec="seconds")


def _default_config() -> dict[str, Any]:
    """Return a fresh default Caveman user configuration dictionary."""
    return {
        "enabled": False,
        "prompt_muted": False,
        "wrapped_servers": [],
        "updated_at": "",
    }


def _atomic_write_text(path: Path, content: str) -> None:
    """Atomically write UTF-8 text to `path` via temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Serialize `data` as formatted UTF-8 JSON and write atomically."""
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(path, payload)


def config_path(home: str | None = None) -> Path:
    """Resolve user-level Caveman config path (~/.tdq/caveman.json)."""
    if home is not None:
        return Path(home).expanduser() / ".tdq" / "caveman.json"
    override = os.environ.get("TDQ_CAVEMAN_CONFIG", "").strip()
    if override:
        return Path(override).expanduser()
    env_home = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    base = Path(env_home).expanduser() if env_home else Path.home()
    return base / ".tdq" / "caveman.json"


def backup_path(home: str | None = None) -> Path:
    """Resolve user-level MCP backup path (~/.tdq/caveman-mcp-config.bak.json)."""
    return config_path(home=home).parent / BACKUP_FILENAME


def _legacy_backup_path(mcp_path: Path) -> Path:
    """Return legacy in-plugin backup path (`mcp_config.json.bak`) for migration."""
    return mcp_path.with_name(f"{mcp_path.name}.bak")


def migrate_legacy_backup(mcp_file: Path, home: str | None = None) -> Path | None:
    """Move legacy in-plugin `mcp_config.json.bak` to `~/.tdq/caveman-mcp-config.bak.json`."""
    legacy_bak = _legacy_backup_path(Path(mcp_file))
    if not legacy_bak.is_file():
        return None
    target_bak = backup_path(home=home)
    if not target_bak.exists():
        _atomic_write_text(target_bak, legacy_bak.read_text(encoding="utf-8"))
        _log(f"migrated legacy backup {legacy_bak} -> {target_bak}")
    try:
        legacy_bak.unlink()
    except OSError:
        pass
    return target_bak


def restore_mcp_backup(mcp_file: Path, home: str | None = None) -> bool:
    """Restore `mcp_config.json` from `~/.tdq/caveman-mcp-config.bak.json` or legacy `.bak`."""
    mcp_path = Path(mcp_file)
    primary_bak = backup_path(home=home)
    legacy_bak = _legacy_backup_path(mcp_path)
    src_bak = primary_bak if primary_bak.is_file() else (legacy_bak if legacy_bak.is_file() else None)
    if src_bak is None:
        return False
    raw = src_bak.read_text(encoding="utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise TypeError(f"Expected JSON object in backup {src_bak}")
    _atomic_write_text(mcp_path, raw)
    if src_bak == legacy_bak:
        migrate_legacy_backup(mcp_path, home=home)
    _log(f"restore_mcp_backup: {src_bak} -> {mcp_path}")
    return True


def load_config(home: str | None = None) -> dict[str, Any]:
    """Read Caveman config safely, returning opt-out defaults when missing or invalid."""
    cfg = _default_config()
    target = config_path(home=home)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    servers = raw.get("wrapped_servers")
    raw_muted = raw.get("prompt_muted")
    if raw_muted is None:
        raw_muted = raw.get("mute_prompt", False)
    cfg.update({
        "enabled": bool(raw.get("enabled", False)),
        "prompt_muted": bool(raw_muted),
        "wrapped_servers": (
            [str(item) for item in servers] if isinstance(servers, list) else []
        ),
        "updated_at": str(raw.get("updated_at") or ""),
    })
    return cfg


def is_prompt_muted(home: str | None = None) -> bool:
    """Return True when the user muted SessionStart Caveman setup reminders."""
    return bool(load_config(home=home).get("prompt_muted", False))


def set_prompt_muted(muted: bool, home: str | None = None) -> Path:
    """Persist the user's SessionStart Caveman mute preference without enabling."""
    target = config_path(home=home)
    cfg = load_config(home=home)
    cfg["prompt_muted"] = bool(muted)
    cfg["updated_at"] = _now_iso()
    _atomic_write_json(target, cfg)
    _log(f"set_prompt_muted: {bool(muted)} -> {target}")
    return target


def enable_caveman(
    approve: bool = False,
    wrapped_servers: list[str] | None = None,
    home: str | None = None,
) -> dict[str, Any]:
    """Enable Caveman opt-in config only when explicit approval is provided."""
    target = config_path(home=home)
    cfg = load_config(home=home)
    if not approve:
        _log("enable_caveman: refused (approval_required)")
        return {
            **cfg,
            "ok": False,
            "reason": "approval_required",
            "config_path": str(target),
        }
    if wrapped_servers is not None:
        servers = [str(item) for item in wrapped_servers]
    else:
        existing = [
            str(item)
            for item in (cfg.get("wrapped_servers") or [])
            if str(item) not in LEGACY_CAVEMAN_SERVERS
        ]
        servers = existing or list(CAVEMAN_MCP_SERVERS)
    cfg["enabled"] = True
    cfg["wrapped_servers"] = servers
    cfg["updated_at"] = _now_iso()
    _atomic_write_json(target, cfg)
    _log(f"enable_caveman: enabled=True servers={servers} -> {target}")
    return {**cfg, "ok": True, "reason": "ok", "config_path": str(target)}


def disable_caveman(home: str | None = None) -> dict[str, Any]:
    """Disable Caveman opt-in config while preserving mute preference."""
    target = config_path(home=home)
    cfg = load_config(home=home)
    cfg["enabled"] = False
    cfg["wrapped_servers"] = []
    cfg["updated_at"] = _now_iso()
    _atomic_write_json(target, cfg)
    _log(f"disable_caveman: enabled=False -> {target}")
    return {**cfg, "ok": True, "reason": "disabled", "config_path": str(target)}


def _script_basename(token: str) -> str:
    """Return cross-platform filename component from a slash or backslash path."""
    return str(token).replace("\\", "/").rsplit("/", 1)[-1]


def _wrap_mode_from_prefix(prefix: list[str]) -> str | None:
    """Identify Caveman wrapper mode from args preceding `--`."""
    if any(_script_basename(item) == PROXY_SCRIPT_NAME for item in prefix):
        return "python_proxy"
    is_node_wrap = (
        len(prefix) >= 2
        and _script_basename(prefix[0]) == LAUNCHER_SCRIPT_NAME
        and any(tok in ("caveman", "caveman-npx") for tok in prefix[1:])
    )
    return "node_launcher" if is_node_wrap else None


def _parse_wrapped_entry(entry: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    """Return `(mode, orig_cmd, orig_args)` for node or python wrapped entries."""
    args = entry.get("args")
    if not isinstance(args, list) or "--" not in args:
        return None
    dash_idx = args.index("--")
    prefix = [str(item) for item in args[:dash_idx]]
    tail = [str(item) for item in args[dash_idx + 1 :]]
    if not tail:
        return None
    mode = _wrap_mode_from_prefix(prefix)
    if mode is None:
        return None
    if mode == "node_launcher" and "caveman-npx" in prefix[1:]:
        return (mode, "node", [prefix[0], "npx", *tail])
    return (mode, tail[0], tail[1:])


def _split_wrapped_args(entry: dict[str, Any]) -> tuple[str, list[str]] | None:
    """Extract `(orig_cmd, orig_args)` if an MCP server entry is Caveman-wrapped."""
    parsed = _parse_wrapped_entry(entry)
    if parsed is None:
        return None
    return parsed[1], parsed[2]


def _is_agy_node_launcher(orig_args: list[str]) -> bool:
    """Return True when entry already delegates through tdq_mcp_launcher.mjs."""
    return bool(orig_args) and _script_basename(orig_args[0]) == LAUNCHER_SCRIPT_NAME


def _is_user_gemini_mcp(mcp_path: Path) -> bool:
    """Return True when `mcp_path` targets user `~/.gemini/config/mcp_config.json`."""
    return (
        mcp_path.name == "mcp_config.json"
        and mcp_path.parent.name == "config"
        and mcp_path.parent.parent.name == ".gemini"
    )


def _wrap_existing_node_launcher(
    entry: dict[str, Any], orig_cmd: str, orig_args: list[str]
) -> None:
    """Streamline existing `node .../tdq_mcp_launcher.mjs npx ...` without nested wrapper."""
    entry["command"] = orig_cmd
    if orig_cmd == "node" and len(orig_args) >= 3 and orig_args[1] == "npx":
        entry["args"] = [orig_args[0], "caveman-npx", "--", *orig_args[2:]]
        return
    entry["args"] = [orig_args[0], "caveman", "--", orig_cmd, *orig_args]


def _wrap_server_entry(
    entry: dict[str, Any],
    proxy_script: Path,
    use_agy_launcher: bool = False,
    user_gemini_launcher: Path | None = None,
) -> bool:
    """Wrap one MCP server entry in-place; return False if skipped/already wrapped."""
    if _split_wrapped_args(entry) is not None:
        return False
    orig_cmd = entry.get("command")
    if not isinstance(orig_cmd, str) or not orig_cmd:
        return False
    raw_args = entry.get("args")
    orig_args = [str(item) for item in raw_args] if isinstance(raw_args, list) else []
    if _is_agy_node_launcher(orig_args):
        _wrap_existing_node_launcher(entry, orig_cmd, orig_args)
    elif use_agy_launcher:
        entry["command"] = "node"
        entry["args"] = [
            f"${{PLUGIN_ROOT}}/scripts/{LAUNCHER_SCRIPT_NAME}",
            "caveman",
            "--",
            orig_cmd,
            *orig_args,
        ]
    elif user_gemini_launcher is not None:
        entry["command"] = "node"
        entry["args"] = [
            str(user_gemini_launcher),
            "caveman",
            "--",
            orig_cmd,
            *orig_args,
        ]
    else:
        entry["command"] = sys.executable
        entry["args"] = ["-u", str(proxy_script), "--", orig_cmd, *orig_args]
    raw_env = entry.get("env")
    env = dict(raw_env) if isinstance(raw_env, dict) else {}
    env.update(PROXY_ENV_VARS)
    entry["env"] = env
    return True


def _unwrap_server_entry(entry: dict[str, Any]) -> bool:
    """Restore original command/args on one wrapped MCP entry; return False if raw."""
    parsed = _split_wrapped_args(entry)
    if parsed is None:
        return False
    orig_cmd, orig_args = parsed
    entry["command"] = orig_cmd
    entry["args"] = orig_args
    raw_env = entry.get("env")
    if isinstance(raw_env, dict):
        for key in PROXY_ENV_VARS:
            raw_env.pop(key, None)
        if not raw_env:
            entry.pop("env", None)
    return True


def _assert_agy_node_wrapped(entry: dict[str, Any], name: str, require_node: bool) -> None:
    """Fail closed when an Antigravity plugin server would wrap via sys.executable."""
    if not require_node or _is_agy_node_launcher(list(entry.get("args") or [])):
        return
    cmd = str(entry.get("command") or "")
    if cmd and Path(cmd).resolve() == Path(sys.executable).resolve():
        raise RuntimeError(
            f"Antigravity server '{name}' must wrap via Node tdq_mcp_launcher.mjs"
        )


def _resolve_wrap_targets(
    servers: Iterable[str] | None,
) -> tuple[list[str], list[str]]:
    """Return `(wrap_targets, legacy_unwrap_targets)` for default or explicit sync."""
    if servers is None:
        return list(CAVEMAN_MCP_SERVERS), list(LEGACY_CAVEMAN_SERVERS)
    explicit = list(dict.fromkeys(str(item) for item in servers if str(item).strip()))
    return explicit, []


def _apply_wrap_targets(
    servers_map: dict[str, Any],
    targets: list[str],
    legacy: list[str],
    proxy_path: Path,
    require_node: bool,
    use_agy_launcher: bool,
    user_gemini_launcher: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Wrap requested servers and unwrap legacy defaults in `servers_map`."""
    wrapped: list[str] = []
    unwrapped_legacy: list[str] = []
    for name in targets:
        entry = servers_map.get(name)
        if isinstance(entry, dict) and _wrap_server_entry(
            entry,
            proxy_path,
            use_agy_launcher=use_agy_launcher,
            user_gemini_launcher=user_gemini_launcher,
        ):
            _assert_agy_node_wrapped(entry, name, require_node)
            wrapped.append(name)
    for name in legacy:
        entry = servers_map.get(name)
        if isinstance(entry, dict) and _unwrap_server_entry(entry):
            unwrapped_legacy.append(name)
    return wrapped, unwrapped_legacy


def wrap_mcp_config(
    mcp_file: Path,
    proxy_script: Path,
    servers: Iterable[str] | None = None,
    home: str | None = None,
) -> list[str]:
    """Idempotently wrap target MCP servers through Caveman proxy with user-dir backup."""
    mcp_path = Path(mcp_file)
    proxy_path = Path(proxy_script)
    raw_text = mcp_path.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise TypeError(f"Expected JSON object in {mcp_path}")
    servers_map = data.get("mcpServers")
    if not isinstance(servers_map, dict):
        return []
    targets, legacy = _resolve_wrap_targets(servers)
    require_node = (mcp_path.parent / "plugin.json").is_file()
    use_agy_launcher = (
        require_node and (mcp_path.parent / "scripts" / LAUNCHER_SCRIPT_NAME).is_file()
    )
    sibling_launcher = proxy_path.with_name(LAUNCHER_SCRIPT_NAME)
    user_gemini_launcher = (
        sibling_launcher
        if not use_agy_launcher and _is_user_gemini_mcp(mcp_path) and sibling_launcher.is_file()
        else None
    )
    wrapped, unwrapped_legacy = _apply_wrap_targets(
        servers_map,
        targets,
        legacy,
        proxy_path,
        require_node,
        use_agy_launcher,
        user_gemini_launcher=user_gemini_launcher,
    )
    if not wrapped and not unwrapped_legacy:
        _log(f"wrap_mcp_config: no changes needed for {mcp_path}")
        return []
    migrate_legacy_backup(mcp_path, home=home)
    bak_path = backup_path(home=home)
    if not bak_path.exists():
        _atomic_write_text(bak_path, raw_text)
    _atomic_write_json(mcp_path, data)
    _log(
        f"wrap_mcp_config: wrapped={wrapped} unwrapped_legacy={unwrapped_legacy} in {mcp_path}"
    )
    return wrapped


def _load_mcp_servers(mcp_path: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Read `(root_data, mcpServers)` safely; return `(None, None)` if unreadable/invalid."""
    if not mcp_path.is_file():
        return None, None
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return (data, servers) if isinstance(servers, dict) else (None, None)


def unwrap_mcp_config(
    mcp_file: Path, servers: Iterable[str] | None = None
) -> list[str]:
    """Restore original command/args on wrapped MCP servers."""
    mcp_path = Path(mcp_file)
    data, servers_map = _load_mcp_servers(mcp_path)
    if data is None or servers_map is None:
        return []
    targets = (
        list(servers_map.keys())
        if servers is None
        else list(dict.fromkeys(str(item) for item in servers if str(item).strip()))
    )
    unwrapped = [
        name
        for name in targets
        if isinstance(servers_map.get(name), dict)
        and _unwrap_server_entry(servers_map[name])
    ]
    if not unwrapped:
        _log(f"unwrap_mcp_config: no wrapped servers in {mcp_path}")
        return []
    _atomic_write_json(mcp_path, data)
    _log(f"unwrap_mcp_config: unwrapped {unwrapped} in {mcp_path}")
    return unwrapped


def _inspect_mcp_file_details(
    mcp_file: Path,
) -> tuple[list[str], list[str], str]:
    """Return `(present_servers, wrapped_servers, wrapper_mode)` for MCP config."""
    _, servers = _load_mcp_servers(mcp_file)
    if servers is None:
        return [], [], "none"
    present: list[str] = []
    wrapped: list[str] = []
    modes: set[str] = set()
    for name, entry in servers.items():
        if not isinstance(entry, dict):
            continue
        parsed = _parse_wrapped_entry(entry)
        if name in CAVEMAN_MCP_SERVERS or parsed is not None:
            present.append(name)
        if parsed is not None:
            wrapped.append(name)
            modes.add(parsed[0])
    mode = next(iter(modes)) if len(modes) == 1 else ("mixed" if modes else "none")
    return present, wrapped, mode


def _inspect_mcp_file(mcp_file: Path) -> tuple[list[str], list[str]]:
    """Return `(present_servers, wrapped_servers)` for known Caveman MCP targets."""
    present, wrapped, _ = _inspect_mcp_file_details(mcp_file)
    return present, wrapped


def probe_caveman(
    plugin_root: Path | None = None,
    home: str | None = None,
) -> dict[str, Any]:
    """Inspect user Caveman config, proxy script, and plugin mcp_config.json."""
    root = (
        Path(plugin_root)
        if plugin_root is not None
        else Path(__file__).resolve().parent.parent
    )
    cfg = load_config(home=home)
    cfg_file = config_path(home=home)
    proxy_path = root / "scripts" / PROXY_SCRIPT_NAME
    launcher_path = root / "scripts" / LAUNCHER_SCRIPT_NAME
    mcp_file = root / "mcp_config.json"
    present, mcp_wrapped, wrapper_mode = _inspect_mcp_file_details(mcp_file)
    return {
        "enabled": bool(cfg["enabled"]),
        "prompt_muted": bool(cfg["prompt_muted"]),
        "wrapped_servers": list(cfg["wrapped_servers"]),
        "updated_at": str(cfg["updated_at"]),
        "config_path": str(cfg_file),
        "config_exists": cfg_file.is_file(),
        "proxy_script": str(proxy_path),
        "proxy_exists": proxy_path.is_file(),
        "launcher_script": str(launcher_path),
        "launcher_exists": launcher_path.is_file(),
        "mcp_config_path": str(mcp_file),
        "mcp_config_exists": mcp_file.is_file(),
        "mcp_present_servers": present,
        "mcp_wrapped_servers": mcp_wrapped,
        "mcp_wrapper_mode": wrapper_mode,
        "active": bool(cfg["enabled"]) and bool(mcp_wrapped),
    }


def _run_cli_mutation(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    """Execute `--wrap`, `--sync`, or `--unwrap` against target mcp_config.json."""
    mcp_file = Path(args.mcp_config) if args.mcp_config else (root / "mcp_config.json")
    proxy_script = root / "scripts" / PROXY_SCRIPT_NAME
    if args.unwrap:
        unwrapped = unwrap_mcp_config(mcp_file, servers=args.servers)
        if args.approve and not args.servers:
            disable_caveman(home=args.home)
        return {"action": "unwrap", "mcp_config": str(mcp_file), "unwrapped": unwrapped}
    wrapped = wrap_mcp_config(mcp_file, proxy_script, servers=args.servers)
    _, active_wrapped, mode = _inspect_mcp_file_details(mcp_file)
    cfg = load_config(home=args.home)
    if args.approve or cfg.get("enabled"):
        enable_caveman(approve=True, wrapped_servers=active_wrapped, home=args.home)
    return {
        "action": "sync" if args.sync else "wrap",
        "mcp_config": str(mcp_file),
        "wrapped": wrapped,
        "mcp_wrapped_servers": active_wrapped,
        "mcp_wrapper_mode": mode,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for probing or syncing user-level Caveman configuration."""
    parser = argparse.ArgumentParser(
        description="Inspect or update user-level Caveman configuration and MCP wrappers."
    )
    parser.add_argument("--plugin-root", type=Path, default=None)
    parser.add_argument("--mcp-config", type=Path, default=None)
    parser.add_argument("--home", default=None)
    parser.add_argument("--wrap", action="store_true")
    parser.add_argument("--unwrap", action="store_true")
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--servers", nargs="+", default=None)
    parser.add_argument("--approve", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    root = (
        Path(args.plugin_root)
        if args.plugin_root is not None
        else Path(__file__).resolve().parent.parent
    )
    if args.wrap or args.unwrap or args.sync:
        payload = _run_cli_mutation(args, root)
        _log(f"{payload['action']}: mcp={payload['mcp_config']}")
    else:
        payload = probe_caveman(plugin_root=args.plugin_root, home=args.home)
        _log(
            f"probe: enabled={payload['enabled']} "
            f"wrapped={len(payload['mcp_wrapped_servers'])}"
        )
    if not args.quiet:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
