#!/usr/bin/env python3
"""User-level Caveman opt-in config (~/.tdq/caveman.json) and MCP config wrapping."""

from __future__ import annotations

import argparse
import json
import os
import re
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


def _resolve_user_home(home: str | Path | None = None) -> Path:
    """Resolve user home from explicit arg, HOME, USERPROFILE, or Path.home."""
    if home is not None and str(home).strip():
        return Path(str(home)).expanduser()
    env_home = os.environ.get("HOME", "").strip() or os.environ.get("USERPROFILE", "").strip()
    return Path(env_home).expanduser() if env_home else Path.home()


def _detect_host_from_env(explicit: str) -> str | None:
    """Resolve host from explicit arg or environment variables, else None."""
    if explicit in ("antigravity", "agy", "claude", "codex"):
        return "antigravity" if explicit == "agy" else explicit
    env_host = os.environ.get("TDQ_HOST", "").strip().lower()
    if env_host in ("antigravity", "agy", "claude", "codex"):
        return "antigravity" if env_host == "agy" else env_host
    if os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip():
        return "claude"
    if os.environ.get("CODEX_PLUGIN_ROOT", "").strip() or os.environ.get("CODEX_HOME", "").strip():
        return "codex"
    return None


def _detect_host_from_home(base: Path) -> str:
    """Infer host from user home directory layout."""
    if (base / ".gemini" / "config").is_dir() or (base / ".gemini" / "antigravity").is_dir():
        return "antigravity"
    if (base / ".codex" / "config.toml").is_file():
        return "codex"
    if (base / ".claude.json").is_file() or (base / ".claude").is_dir():
        return "claude"
    return "antigravity"


def normalize_host(host: str | None = None, home: str | Path | None = None) -> str:
    """Resolve host (`antigravity`, `claude`, or `codex`) from flag, env, or home."""
    explicit = str(host or "").strip().lower()
    from_env = _detect_host_from_env(explicit)
    if from_env is not None:
        return from_env
    return _detect_host_from_home(_resolve_user_home(home))


def codex_config_toml_path(home: str | Path | None = None) -> Path:
    """Resolve Codex config.toml path respecting explicit home or CODEX_HOME."""
    if home is None:
        codex_home = os.environ.get("CODEX_HOME", "").strip()
        if codex_home:
            return Path(codex_home).expanduser() / "config.toml"
    return _resolve_user_home(home) / ".codex" / "config.toml"


def _advance_quote_state(ch: str, quote: str, escaped: bool) -> tuple[str, bool, bool]:
    """Step single-char TOML quote state -> `(new_quote, new_escaped, inside_quote)`."""
    if not quote:
        return (ch, False, False) if ch in ('"', "'") else ("", False, False)
    if quote == '"' and escaped:
        return quote, False, True
    if quote == '"' and ch == "\\":
        return quote, True, True
    if ch == quote:
        return "", False, True
    return quote, False, True


def _strip_toml_comment(line: str) -> str:
    """Strip inline `#` comment outside single or double TOML quotes."""
    quote, escaped = "", False
    for idx, ch in enumerate(line):
        quote, escaped, inside = _advance_quote_state(ch, quote, escaped)
        if not inside and not quote and ch == "#":
            return line[:idx]
    return line


def _split_dotted_toml_keys(raw: str) -> list[str]:
    """Split a TOML table path like `mcp_servers."tavily-primary".env` into key parts."""
    parts: list[str] = []
    buf: list[str] = []
    quote, escaped = "", False
    for ch in raw:
        was_quoted = bool(quote)
        quote, escaped, _ = _advance_quote_state(ch, quote, escaped)
        opened_or_closed = was_quoted != bool(quote)
        if not was_quoted and ch == ".":
            parts.append("".join(buf).strip())
            buf.clear()
        elif not opened_or_closed:
            buf.append(ch)
    parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _parse_toml_table_path(line: str) -> list[str] | None:
    """Return dotted table path for `[section]` header lines, else None."""
    cleaned = _strip_toml_comment(line).strip()
    if not cleaned.startswith("[") or cleaned.startswith("[[") or not cleaned.endswith("]"):
        return None
    inner = cleaned[1:-1].strip()
    return _split_dotted_toml_keys(inner) if inner else None


def _bracket_delta(text: str) -> int:
    """Count net `[` minus `]` depth change outside strings and comments."""
    depth = 0
    quote, escaped = "", False
    for ch in _strip_toml_comment(text):
        quote, escaped, inside = _advance_quote_state(ch, quote, escaped)
        if not inside and not quote:
            depth += (1 if ch == "[" else (-1 if ch == "]" else 0))
    return depth


def validate_toml_text(text: str) -> bool:
    """Validate TOML syntax via stdlib tomllib (3.11+) or Python 3.9 structural check."""
    if sys.version_info >= (3, 11):
        import tomllib
        try:
            tomllib.loads(text)
            return True
        except ValueError:
            return False
    depth = 0
    for line in text.splitlines():
        stripped = _strip_toml_comment(line).strip()
        if depth == 0 and stripped.startswith("[") and _parse_toml_table_path(line) is None and not stripped.startswith("[["):
            return False
        depth += _bracket_delta(line)
        if depth < 0:
            return False
    return depth == 0


def _split_toml_sections_raw(text: str) -> list[tuple[list[str], list[str]]]:
    """Split TOML text into `(table_path_parts, lines)` preserving all lines/comments."""
    sections: list[tuple[list[str], list[str]]] = [([], [])]
    depth = 0
    for line in text.splitlines():
        if depth == 0:
            header_parts = _parse_toml_table_path(line)
            if header_parts is not None:
                sections.append((header_parts, [line]))
                continue
        depth = max(0, depth + _bracket_delta(line))
        sections[-1][1].append(line)
    return sections


def _unescape_toml_dq(raw: str) -> str:
    """Unescape common double-quoted TOML escape sequences."""
    escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
    out: list[str] = []
    idx = 0
    while idx < len(raw):
        if raw[idx] == "\\" and idx + 1 < len(raw) and raw[idx + 1] in escapes:
            out.append(escapes[raw[idx + 1]])
            idx += 2
        else:
            out.append(raw[idx])
            idx += 1
    return "".join(out)


def _split_toml_array_items(inner: str) -> list[str]:
    """Split top-level comma-separated TOML array items respecting strings."""
    items: list[str] = []
    buf: list[str] = []
    quote, escaped = "", False
    for ch in inner:
        was_quoted = bool(quote)
        quote, escaped, _ = _advance_quote_state(ch, quote, escaped)
        if not was_quoted and ch == ",":
            tok = "".join(buf).strip()
            if tok:
                items.append(tok)
            buf.clear()
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_quoted_toml(val: str) -> str | None:
    """Unwrap single- or double-quoted TOML string, else return None."""
    if len(val) < 2:
        return None
    if val[0] == '"' and val[-1] == '"':
        return _unescape_toml_dq(val[1:-1])
    if val[0] == "'" and val[-1] == "'":
        return val[1:-1]
    return None


def _parse_toml_value(raw_val: str) -> Any:
    """Parse scalar or string array TOML value."""
    val = _strip_toml_comment(raw_val).strip()
    quoted = _parse_quoted_toml(val)
    if quoted is not None:
        return quoted
    if val in ("true", "false"):
        return val == "true"
    if val.startswith("[") and val.endswith("]"):
        return [_parse_toml_value(it) for it in _split_toml_array_items(val[1:-1])]
    try:
        return int(val)
    except ValueError:
        return val


def _iter_toml_kv_spans(lines: list[str]) -> list[tuple[int, int, str, str]]:
    """Return `[(start_idx, end_idx, key, raw_value_text)]` inside one TOML section."""
    spans: list[tuple[int, int, str, str]] = []
    idx = 0
    while idx < len(lines):
        cleaned = _strip_toml_comment(lines[idx]).strip()
        if not cleaned or (idx == 0 and cleaned.startswith("[")):
            idx += 1
            continue
        if "=" not in cleaned:
            idx += 1
            continue
        raw_key, rhs = cleaned.split("=", 1)
        key_parts = _split_dotted_toml_keys(raw_key.strip())
        key = key_parts[0] if len(key_parts) == 1 else ".".join(key_parts)
        end_idx = idx
        depth = _bracket_delta(rhs)
        chunks = [rhs.strip()]
        while depth > 0 and end_idx + 1 < len(lines):
            end_idx += 1
            part = _strip_toml_comment(lines[end_idx]).strip()
            chunks.append(part)
            depth += _bracket_delta(part)
        spans.append((idx, end_idx, key, " ".join(chunks)))
        idx = end_idx + 1
    return spans


def parse_toml_mcp_servers(text: str) -> dict[str, dict[str, Any]]:
    """Parse `[mcp_servers.<name>]` and `.env` tables from Codex config.toml."""
    if sys.version_info >= (3, 11):
        import tomllib
        parsed = tomllib.loads(text)
        raw = parsed.get("mcp_servers")
        return {k: dict(v) for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}
    servers: dict[str, dict[str, Any]] = {}
    for parts, lines in _split_toml_sections_raw(text):
        if len(parts) < 2 or parts[0] != "mcp_servers":
            continue
        entry = servers.setdefault(parts[1], {})
        target = entry.setdefault("env", {}) if parts[2:3] == ["env"] else entry
        for _, _, key, raw_val in _iter_toml_kv_spans(lines):
            target[key] = _parse_toml_value(raw_val)
    return servers


def _format_toml_string(val: str) -> str:
    """Serialize string as double-quoted TOML literal with proper backslash escaping."""
    esc = (
        str(val)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{esc}"'


def _format_toml_value(val: Any) -> str:
    """Serialize string, bool, int, or list into inline TOML syntax."""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, list):
        return "[" + ", ".join(_format_toml_string(str(x)) for x in val) + "]"
    return _format_toml_string(str(val))


def _format_toml_key(key: str) -> str:
    """Format a TOML table/key component as bare key when safe, else quoted."""
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _format_toml_string(key)


def _set_toml_section_kv(lines: list[str], key: str, value_toml: str) -> list[str]:
    """Replace or insert `key = value_toml` inside one TOML section's line list."""
    key_fmt = _format_toml_key(key)
    for start, end, found_key, _ in _iter_toml_kv_spans(lines):
        if found_key == key:
            lines[start : end + 1] = [f"{key_fmt} = {value_toml}"]
            return lines
    insert_at = len(lines)
    while insert_at > 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, f"{key_fmt} = {value_toml}")
    return lines


def _delete_toml_section_kv(lines: list[str], key: str) -> list[str]:
    """Delete `key` span from one TOML section's line list."""
    for start, end, found_key, _ in reversed(_iter_toml_kv_spans(lines)):
        if found_key == key:
            del lines[start : end + 1]
    return lines


def _join_toml_sections(sections: list[tuple[list[str], list[str]]]) -> str:
    """Reassemble TOML sections cleanly preserving comments and blank separation."""
    chunks: list[str] = []
    for parts, lines in sections:
        body = "\n".join(lines).strip("\n")
        if body or parts:
            chunks.append(body)
    return ("\n\n".join(chunks).rstrip() + "\n") if chunks else ""


def upsert_toml_mcp_server(
    raw_text: str,
    server_name: str,
    command: str,
    args: list[str],
    env_updates: dict[str, str] | None = None,
    env_deletes: Iterable[str] = (),
) -> str:
    """Surgically update `[mcp_servers.<name>]` and optional `.env` in TOML text."""
    sections = _split_toml_sections_raw(raw_text)
    srv_path = ["mcp_servers", server_name]
    srv_sec = next((lines for parts, lines in sections if parts == srv_path), None)
    if srv_sec is None:
        srv_sec = [f"[mcp_servers.{_format_toml_key(server_name)}]"]
        sections.append((srv_path, srv_sec))
    _set_toml_section_kv(srv_sec, "command", _format_toml_value(command))
    _set_toml_section_kv(srv_sec, "args", _format_toml_value(list(args)))
    _sync_toml_env_section(sections, server_name, env_updates, env_deletes)
    return _join_toml_sections(sections)


def _sync_toml_env_section(
    sections: list[tuple[list[str], list[str]]],
    server_name: str,
    env_updates: dict[str, str] | None,
    env_deletes: Iterable[str],
) -> None:
    """Update/remove keys in `[mcp_servers.<name>.env]`, pruning section when empty."""
    env_path = ["mcp_servers", server_name, "env"]
    idx = next((i for i, (parts, _) in enumerate(sections) if parts == env_path), None)
    if idx is None:
        if not env_updates:
            return
        env_lines = [f"[mcp_servers.{_format_toml_key(server_name)}.env]"]
        sections.append((env_path, env_lines))
        idx = len(sections) - 1
    else:
        env_lines = sections[idx][1]
    for key in env_deletes:
        _delete_toml_section_kv(env_lines, key)
    for key, val in (env_updates or {}).items():
        _set_toml_section_kv(env_lines, key, _format_toml_value(val))
    if not _iter_toml_kv_spans(env_lines):
        del sections[idx]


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
    """Restore JSON or TOML MCP config from `.tdq` backup or sibling `.bak`."""
    mcp_path = Path(mcp_file)
    legacy_bak = _legacy_backup_path(mcp_path)
    if mcp_path.suffix.lower() == ".toml":
        if not legacy_bak.is_file():
            return False
        raw = legacy_bak.read_text(encoding="utf-8")
        if not validate_toml_text(raw):
            raise TypeError(f"Expected valid TOML in backup {legacy_bak}")
        _atomic_write_text(mcp_path, raw)
        _log(f"restore_mcp_backup: {legacy_bak} -> {mcp_path}")
        return True
    primary_bak = backup_path(home=home)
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


def _wrap_toml_mcp_config(
    mcp_path: Path,
    proxy_path: Path,
    servers: Iterable[str] | None,
) -> list[str]:
    """Wrap Codex `[mcp_servers.*]` tables cleanly while creating sibling `.bak`."""
    raw_text = mcp_path.read_text(encoding="utf-8")
    if not validate_toml_text(raw_text):
        raise ValueError(f"Invalid TOML in {mcp_path}")
    servers_map = parse_toml_mcp_servers(raw_text)
    if not servers_map:
        return []
    targets, legacy = _resolve_wrap_targets(servers)
    wrapped, unwrapped_legacy = _apply_wrap_targets(
        servers_map, targets, legacy, proxy_path, False, False
    )
    if not wrapped and not unwrapped_legacy:
        _log(f"wrap_mcp_config: no changes needed for {mcp_path}")
        return []
    bak_file = _legacy_backup_path(mcp_path)
    if not bak_file.exists():
        _atomic_write_text(bak_file, raw_text)
    updated = raw_text
    for name in wrapped:
        entry = servers_map[name]
        updated = upsert_toml_mcp_server(
            updated, name, str(entry["command"]), list(entry["args"]), env_updates=PROXY_ENV_VARS
        )
    for name in unwrapped_legacy:
        entry = servers_map[name]
        updated = upsert_toml_mcp_server(
            updated, name, str(entry["command"]), list(entry["args"]), env_deletes=PROXY_ENV_VARS.keys()
        )
    _atomic_write_text(mcp_path, updated)
    _log(f"wrap_mcp_config: wrapped={wrapped} in {mcp_path}")
    return wrapped


def _detect_json_wrap_mode(
    mcp_path: Path,
    proxy_path: Path,
) -> tuple[bool, bool, Path | None]:
    """Detect `(require_node, use_agy_launcher, user_gemini_launcher)` for a JSON MCP path."""
    require_node = (
        (mcp_path.parent / "plugin.json").is_file()
        or (mcp_path.parent / ".claude-plugin" / "plugin.json").is_file()
    )
    use_agy = require_node and (mcp_path.parent / "scripts" / LAUNCHER_SCRIPT_NAME).is_file()
    sib = proxy_path.with_name(LAUNCHER_SCRIPT_NAME)
    user_gemini = sib if (not use_agy and _is_user_gemini_mcp(mcp_path) and sib.is_file()) else None
    return require_node, use_agy, user_gemini


def _wrap_json_mcp_config(
    mcp_path: Path,
    proxy_path: Path,
    servers: Iterable[str] | None,
    home: str | None,
) -> list[str]:
    """Wrap target MCP servers in JSON file with user-dir backup."""
    raw_text = mcp_path.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise TypeError(f"Expected JSON object in {mcp_path}")
    servers_map = data.get("mcpServers")
    if not isinstance(servers_map, dict):
        return []
    targets, legacy = _resolve_wrap_targets(servers)
    require_node, use_agy, user_gemini = _detect_json_wrap_mode(mcp_path, proxy_path)
    wrapped, unwrapped_legacy = _apply_wrap_targets(
        servers_map, targets, legacy, proxy_path, require_node, use_agy, user_gemini_launcher=user_gemini
    )
    if not wrapped and not unwrapped_legacy:
        _log(f"wrap_mcp_config: no changes needed for {mcp_path}")
        return []
    migrate_legacy_backup(mcp_path, home=home)
    bak_path = backup_path(home=home)
    if not bak_path.exists():
        _atomic_write_text(bak_path, raw_text)
    _atomic_write_json(mcp_path, data)
    _log(f"wrap_mcp_config: wrapped={wrapped} unwrapped_legacy={unwrapped_legacy} in {mcp_path}")
    return wrapped


def wrap_mcp_config(
    mcp_file: Path,
    proxy_script: Path,
    servers: Iterable[str] | None = None,
    home: str | None = None,
) -> list[str]:
    """Idempotently wrap target MCP servers in JSON or TOML with backup."""
    mcp_path = Path(mcp_file)
    proxy_path = Path(proxy_script)
    if mcp_path.suffix.lower() == ".toml":
        return _wrap_toml_mcp_config(mcp_path, proxy_path, servers)
    return _wrap_json_mcp_config(mcp_path, proxy_path, servers, home)


def _load_mcp_servers(mcp_path: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Read `(root_data, mcpServers)` safely; return `(None, None)` if unreadable/invalid."""
    if not mcp_path.is_file():
        return None, None
    try:
        raw_text = mcp_path.read_text(encoding="utf-8")
        if mcp_path.suffix.lower() == ".toml":
            servers = parse_toml_mcp_servers(raw_text)
            return {"mcpServers": servers}, servers
        data = json.loads(raw_text)
    except (OSError, ValueError):
        return None, None
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return (data, servers) if isinstance(servers, dict) else (None, None)


def _unwrap_toml_mcp_config(mcp_path: Path, servers: Iterable[str] | None) -> list[str]:
    """Restore original command/args and remove proxy env keys in Codex config.toml."""
    if not mcp_path.is_file():
        return []
    raw_text = mcp_path.read_text(encoding="utf-8")
    if not validate_toml_text(raw_text):
        return []
    servers_map = parse_toml_mcp_servers(raw_text)
    targets = list(servers_map.keys()) if servers is None else [str(s) for s in servers if str(s).strip()]
    unwrapped = [
        n for n in targets if isinstance(servers_map.get(n), dict) and _unwrap_server_entry(servers_map[n])
    ]
    if not unwrapped:
        _log(f"unwrap_mcp_config: no wrapped servers in {mcp_path}")
        return []
    updated = raw_text
    for name in unwrapped:
        entry = servers_map[name]
        updated = upsert_toml_mcp_server(
            updated, name, str(entry["command"]), list(entry["args"]), env_deletes=PROXY_ENV_VARS.keys()
        )
    _atomic_write_text(mcp_path, updated)
    _log(f"unwrap_mcp_config: unwrapped {unwrapped} in {mcp_path}")
    return unwrapped


def unwrap_mcp_config(
    mcp_file: Path, servers: Iterable[str] | None = None
) -> list[str]:
    """Restore original command/args on wrapped MCP servers."""
    mcp_path = Path(mcp_file)
    if mcp_path.suffix.lower() == ".toml":
        return _unwrap_toml_mcp_config(mcp_path, servers)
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


def _host_mcp_targets(
    root: Path,
    host: str,
    home: str | None = None,
    project_dir: str | Path | None = None,
    plugin_root_explicit: bool = False,
) -> list[Path]:
    """Resolve ordered MCP config files for probe/CLI mutations on one host."""
    if plugin_root_explicit:
        return [root / "mcp_config.json"]
    base = _resolve_user_home(home)
    if host == "claude":
        targets = [base / ".claude.json"]
        if project_dir is not None and (Path(project_dir) / ".mcp.json").is_file():
            targets.append(Path(project_dir) / ".mcp.json")
        return targets
    if host == "codex":
        return [codex_config_toml_path(home=home)]
    cands = [
        base / ".gemini" / "config" / "mcp_config.json",
        base / ".gemini" / "config" / "plugins" / "tdq-workflow-agy" / "mcp_config.json",
        root / "mcp_config.json",
    ]
    existing = [p for p in cands if p.is_file()]
    return existing or [cands[-1]]


def probe_caveman(
    plugin_root: Path | None = None,
    home: str | None = None,
    host: str | None = None,
    project_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Inspect user Caveman config, proxy script, and host MCP config(s)."""
    root = Path(plugin_root) if plugin_root is not None else Path(__file__).resolve().parent.parent
    resolved_host = normalize_host(host, home=home)
    cfg = load_config(home=home)
    cfg_file = config_path(home=home)
    proxy_path = root / "scripts" / PROXY_SCRIPT_NAME
    launcher_path = root / "scripts" / LAUNCHER_SCRIPT_NAME
    targets = _host_mcp_targets(root, resolved_host, home, project_dir, plugin_root is not None)
    mcp_file = targets[0]
    present, mcp_wrapped, modes = _collect_multi_mcp_details(targets)
    mode = next(iter(modes)) if len(modes) == 1 else ("mixed" if modes else "none")
    return {
        "host": resolved_host,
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
        "mcp_wrapper_mode": mode,
        "active": bool(cfg["enabled"]) and bool(mcp_wrapped),
    }


def _collect_multi_mcp_details(targets: list[Path]) -> tuple[list[str], list[str], set[str]]:
    """Aggregate present servers, wrapped servers, and modes across MCP files."""
    present: list[str] = []
    wrapped: list[str] = []
    modes: set[str] = set()
    for target in targets:
        p, w, mode = _inspect_mcp_file_details(target)
        for item in p:
            if item not in present:
                present.append(item)
        for item in w:
            if item not in wrapped:
                wrapped.append(item)
        if mode != "none":
            modes.add(mode)
    return present, wrapped, modes


def _run_cli_unwrap(args: argparse.Namespace, resolved_host: str, targets: list[Path]) -> dict[str, Any]:
    """Handle `--unwrap` mutation across existing host targets."""
    unwrapped: list[str] = []
    for target in targets:
        if target.is_file():
            unwrapped.extend(unwrap_mcp_config(target, servers=args.servers))
    if args.approve and not args.servers:
        disable_caveman(home=args.home)
    return {"host": resolved_host, "action": "unwrap", "mcp_config": str(targets[0]), "unwrapped": unwrapped}


def _run_cli_mutation(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    """Execute `--wrap`, `--sync`, or `--unwrap` against host MCP configs."""
    resolved_host = normalize_host(args.host, home=args.home)
    targets = (
        [Path(args.mcp_config)]
        if args.mcp_config
        else _host_mcp_targets(root, resolved_host, args.home, args.project_dir, args.plugin_root is not None)
    )
    if args.unwrap:
        return _run_cli_unwrap(args, resolved_host, targets)
    proxy_script = root / "scripts" / PROXY_SCRIPT_NAME
    wrapped = [
        srv
        for target in targets
        if target.is_file()
        for srv in wrap_mcp_config(target, proxy_script, servers=args.servers, home=args.home)
    ]
    _, active_wrapped, modes = _collect_multi_mcp_details(targets)
    mode = next(iter(modes)) if len(modes) == 1 else ("mixed" if modes else "none")
    if args.approve or load_config(home=args.home).get("enabled"):
        enable_caveman(approve=True, wrapped_servers=active_wrapped, home=args.home)
    return {
        "host": resolved_host,
        "action": "sync" if args.sync else "wrap",
        "mcp_config": str(targets[0]),
        "wrapped": wrapped,
        "mcp_wrapped_servers": active_wrapped,
        "mcp_wrapper_mode": mode,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for probing or syncing user-level Caveman configuration."""
    parser = argparse.ArgumentParser(
        description="Inspect or update user-level Caveman configuration and MCP wrappers."
    )
    parser.add_argument("--host", default="auto")
    parser.add_argument("--plugin-root", type=Path, default=None)
    parser.add_argument("--mcp-config", type=Path, default=None)
    parser.add_argument("--project-dir", type=Path, default=None)
    parser.add_argument("--home", default=None)
    parser.add_argument("--wrap", action="store_true")
    parser.add_argument("--unwrap", action="store_true")
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--servers", nargs="+", default=None)
    parser.add_argument("--approve", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.plugin_root) if args.plugin_root is not None else Path(__file__).resolve().parent.parent
    if args.wrap or args.unwrap or args.sync:
        payload = _run_cli_mutation(args, root)
        _log(f"{payload['action']}: mcp={payload['mcp_config']}")
    else:
        payload = probe_caveman(
            plugin_root=args.plugin_root, home=args.home, host=args.host, project_dir=args.project_dir
        )
        _log(f"probe: enabled={payload['enabled']} wrapped={len(payload['mcp_wrapped_servers'])}")
    if not args.quiet:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
