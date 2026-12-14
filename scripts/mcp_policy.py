#!/usr/bin/env python3
"""MCP tool policy classifier, schema SHA-256 baseline, and balanced quarantine.

Env: TDQ_LOG=0 disables ISO-timestamped diagnostics on stderr.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import os
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCRIPT_ROOT = Path(__file__).resolve().parent
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

import tdq_config
import tdq_lease
import utf8_io  # noqa: F401

POLICY_DEFAULT_REL = "scripts/defaults/mcp-policy.default.json"
POLICY_PROJECT_REL = "docs/tdq/mcp-policy.json"
_DESTRUCTIVE_VERBS: tuple[str, ...] = (
    "delete",
    "remove",
    "drop",
    "destroy",
    "purge",
    "truncate",
    "wipe",
    "exec",
    "execute",
    "run",
    "push",
    "deploy",
    "reset",
)
_LIST_POLICY_KEYS: tuple[str, ...] = (
    "trusted_servers",
    "read_prefixes",
    "write_prefixes",
)
_APPEND_POLICY_KEYS: tuple[tuple[str, str], ...] = (
    ("append_trusted_servers", "trusted_servers"),
    ("append_read_prefixes", "read_prefixes"),
    ("append_write_prefixes", "write_prefixes"),
)
MCP_PRESETS: dict[str, dict[str, Any]] = {
    "sonarqube": {
        "servers": ["sonarqube"],
        "description": "SonarQube read-only code quality and security analysis.",
    },
    "orca-security": {
        "servers": ["orca-security", "orca"],
        "description": "Orca Security read-only cloud alerts and CVE queries.",
    },
    "harness": {
        "servers": ["harness"],
        "description": "Harness read-only CI/CD pipeline inspection and diagnostics.",
    },
    "arize": {
        "servers": ["arize", "arize-ax"],
        "description": "Arize read-only tracing, datasets, and eval inspection.",
    },
    "figma": {
        "servers": ["figma"],
        "description": "Figma read-only design context and component inspection.",
    },
    "stripe": {
        "servers": ["stripe"],
        "description": "Stripe read-only billing and account lookup tools.",
    },
}
_BUILTIN_DEFAULT_POLICY: dict[str, Any] = {
    "schema_version": 1,
    "mode": "balanced",
    "trusted_servers": [
        "tdq-lsp",
        "tdq-workflow-agy_lsp",
        "gemini-api_gemini-api-docs",
        "chrome-devtools",
        "tdq-workflow-agy_chrome-devtools",
        "tavily-primary",
        "tdq-workflow-agy_tavily-primary",
    ],
    "read_prefixes": [
        "read_",
        "get_",
        "list_",
        "select_",
        "search_",
        "find_",
        "inspect_",
        "explore",
        "go_to_",
        "type_hierarchy",
        "callers",
        "blast_radius",
        "start_lsp",
        "detect_",
        "preview_",
        "take_snapshot",
        "take_screenshot",
        "wait_for",
        "query_",
        "analyze_",
        "compare_",
        "close_heapsnapshot",
        "take_heapsnapshot",
    ],
    "write_prefixes": [
        "write_",
        "edit_",
        "create_",
        "update_",
        "delete_",
        "remove_",
        "apply_",
        "replace_",
        "insert_",
        "rename_",
        "commit_",
        "execute_",
        "run_",
        "push_",
        "deploy_",
        "send_",
        "post_",
        "upload_",
        "fill",
        "click",
        "drag",
        "press_",
        "type_text",
        "evaluate_script",
        "handle_dialog",
        "mock_",
        "install_",
        "emulate",
        "resize_",
        "set_",
    ],
    "approved_tools": {},
}


def _log_enabled() -> bool:
    """Return True unless TDQ_LOG=0 disables stderr logging."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message: str) -> None:
    """Emit one ISO-8601 diagnostic line to stderr when TDQ_LOG is enabled."""
    if _log_enabled():
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        print(f"[{stamp}] mcp_policy: {message}", file=sys.stderr)


def _normalize_server(server: str | None) -> str:
    val = (server or "").strip()
    return "" if val in ("", "_") else val


def _tool_key(server: str | None, tool_name: str) -> str:
    srv = _normalize_server(server)
    tool = (tool_name or "").strip()
    return f"{srv}::{tool}" if srv else tool


def _strip_tool_prefix(srv_lower: str, tool_lower: str) -> str:
    stripped = tool_lower
    if srv_lower and tool_lower.startswith(f"mcp__{srv_lower}__"):
        stripped = tool_lower[len(f"mcp__{srv_lower}__") :]
    elif tool_lower.startswith("mcp__") and "__" in tool_lower[5:]:
        stripped = tool_lower.split("__", 2)[2]
    elif tool_lower.startswith("lsp."):
        stripped = tool_lower[4:]
    return stripped or tool_lower


def _lower_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(item).strip().lower() for item in raw if str(item).strip()]


def _is_destructive_verb(tool_short: str) -> bool:
    return any(tool_short == verb or tool_short.startswith(verb) for verb in _DESTRUCTIVE_VERBS)


def _matches_any_prefix(tool_short: str, prefixes: list[str]) -> bool:
    return any(tool_short == prefix or tool_short.startswith(prefix) for prefix in prefixes)


def canonical_schema_hash(schema_obj: Any = None) -> str:
    """Return canonical SHA-256 hex digest for a JSON-serializable schema object."""
    payload = json.dumps(
        schema_obj if schema_obj is not None else {},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _read_json_dict(path: Path, label: str) -> tuple[dict[str, Any] | None, bool]:
    if not path.is_file():
        return None, False
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN unreadable {label} policy at {path}: {exc}")
        return None, True
    if not isinstance(parsed, dict):
        _log(f"WARN {label} policy at {path} is not a JSON object")
        return None, True
    return parsed, False


def _load_baseline() -> dict[str, Any]:
    candidates = (
        SCRIPT_ROOT / "defaults" / "mcp-policy.default.json",
        SCRIPT_ROOT.parent / POLICY_DEFAULT_REL,
    )
    default_path = next((cand for cand in candidates if cand.is_file()), candidates[0])
    data, corrupt = _read_json_dict(default_path, "default")
    if corrupt or data is None:
        return copy.deepcopy(_BUILTIN_DEFAULT_POLICY)
    merged = copy.deepcopy(_BUILTIN_DEFAULT_POLICY)
    merged.update(data)
    if not isinstance(merged.get("approved_tools"), dict):
        merged["approved_tools"] = {}
    return merged


def _merge_list_overrides(
    merged: dict[str, Any], override: dict[str, Any]
) -> bool:
    for key in _LIST_POLICY_KEYS:
        if key not in override:
            continue
        if not isinstance(override[key], list):
            _log(f"WARN invalid {key!r} list in project mcp-policy.json")
            return False
        merged[key] = list(override[key])
    return True


def _append_unique_strings(existing: list[Any], additions: list[str]) -> list[Any]:
    result = list(existing)
    seen = {
        item.strip().lower()
        for item in result
        if isinstance(item, str) and item.strip()
    }
    for raw in additions:
        cleaned = raw.strip()
        norm = cleaned.lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        result.append(cleaned)
    return result


def _merge_append_overrides(
    merged: dict[str, Any], override: dict[str, Any]
) -> bool:
    for append_key, target_key in _APPEND_POLICY_KEYS:
        if append_key not in override:
            continue
        raw_items = override[append_key]
        if not isinstance(raw_items, list) or not all(
            isinstance(item, str) for item in raw_items
        ):
            _log(f"WARN invalid {append_key!r} list in project mcp-policy.json")
            return False
        base_items = merged.get(target_key)
        existing = base_items if isinstance(base_items, list) else []
        merged[target_key] = _append_unique_strings(existing, raw_items)
    return True


def _merge_policy(
    baseline: dict[str, Any], override: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    merged = copy.deepcopy(baseline)
    if "mode" in override:
        raw_mode = override["mode"]
        if not isinstance(raw_mode, str) or not raw_mode.strip():
            _log("WARN invalid mode in project mcp-policy.json")
            return copy.deepcopy(baseline), True
        merged["mode"] = raw_mode.strip().lower()
    if not _merge_list_overrides(merged, override):
        return copy.deepcopy(baseline), True
    if not _merge_append_overrides(merged, override):
        return copy.deepcopy(baseline), True
    if "approved_tools" in override:
        approved = override["approved_tools"]
        if not isinstance(approved, dict):
            _log("WARN invalid approved_tools object in project mcp-policy.json")
            return copy.deepcopy(baseline), True
        merged["approved_tools"].update(copy.deepcopy(approved))
    return merged, False


def get_user_policy_path() -> Path:
    """Return user-level MCP policy path from TDQ_USER_MCP_POLICY or ~/.tdq/mcp-policy.json."""
    override = os.environ.get("TDQ_USER_MCP_POLICY", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".tdq" / "mcp-policy.json"


def _load_user_policy() -> dict[str, Any]:
    """Load user-level MCP policy safely; missing or malformed files return empty defaults."""
    empty: dict[str, Any] = {"schema_version": 1, "trusted_servers": [], "approved_tools": {}}
    data, corrupt = _read_json_dict(get_user_policy_path(), "user")
    if corrupt or data is None:
        return empty
    raw_servers = data.get("trusted_servers")
    servers = (
        [item.strip() for item in raw_servers if isinstance(item, str) and item.strip()]
        if isinstance(raw_servers, list)
        else []
    )
    raw_approved = data.get("approved_tools")
    approved = copy.deepcopy(raw_approved) if isinstance(raw_approved, dict) else {}
    return {
        "schema_version": data.get("schema_version", 1),
        "trusted_servers": servers,
        "approved_tools": approved,
    }


def load_user_trusted_servers() -> list[str]:
    """Return user-trusted MCP server names from ~/.tdq/mcp-policy.json."""
    return list(_load_user_policy()["trusted_servers"])


def _effective_trusted_servers(user_policy: dict[str, Any] | None = None) -> set[str]:
    """Merge baseline and user-level trusted servers (never workspace trusted_servers)."""
    baseline_trusted = set(_lower_list(_load_baseline().get("trusted_servers")))
    u_pol = user_policy if isinstance(user_policy, dict) else _load_user_policy()
    user_trusted = set(_lower_list(u_pol.get("trusted_servers")))
    return baseline_trusted | user_trusted


def load_policy(cwd: str | Path) -> tuple[dict[str, Any], bool]:
    """Load baseline MCP policy merged with project overrides, flagging corruption."""
    baseline = _load_baseline()
    project_path = Path(cwd) / POLICY_PROJECT_REL
    project_data, corrupt = _read_json_dict(project_path, "project")
    if corrupt:
        return baseline, True
    if project_data is None:
        return baseline, False
    return _merge_policy(baseline, project_data)


def classify_tool_tier(server: str, tool_name: str, policy: dict[str, Any]) -> str:
    """Classify an MCP tool into 'read', 'write', or 'destructive'."""
    srv = _normalize_server(server).lower()
    tool = (tool_name or "").strip().lower()
    tool_short = _strip_tool_prefix(srv, tool)

    write_prefixes = _lower_list(policy.get("write_prefixes"))
    if _matches_any_prefix(tool_short, write_prefixes):
        return "destructive" if _is_destructive_verb(tool_short) else "write"

    if _is_destructive_verb(tool_short):
        return "destructive"

    if srv in _effective_trusted_servers() or "lsp" in srv:
        return "read"

    read_prefixes = _lower_list(policy.get("read_prefixes"))
    if _matches_any_prefix(tool_short, read_prefixes):
        return "read"

    return "write"


def _normalize_profile(raw: str | None) -> str | None:
    if raw is None:
        return None
    norm = str(raw).strip().lower()
    if norm in ("guided", "strict"):
        return norm
    _log(f"WARN invalid enforcement_profile={raw!r}; falling back to config/default")
    return None


def _env_quarantine_disabled() -> bool:
    raw = os.environ.get("TDQ_MCP_QUARANTINE_ENABLED", "").strip().lower()
    return raw in ("0", "false", "no", "off")


def _load_p0_settings(
    cwd: str | Path, enforcement_profile: str | None = None
) -> tuple[bool, str]:
    explicit_profile = _normalize_profile(enforcement_profile)
    try:
        cfg = tdq_config.load_config(cwd)
        profile = explicit_profile or tdq_config.get_enforcement_profile(cwd)
    except Exception as exc:  # noqa: BLE001 — fail-closed defaults on config read error
        _log(f"WARN failed loading tdq_config: {exc}")
        env_prof = _normalize_profile(os.environ.get("TDQ_ENFORCEMENT_PROFILE"))
        return (not _env_quarantine_disabled()), (explicit_profile or env_prof or "guided")
    p0_cfg = cfg.get("p0") if isinstance(cfg.get("p0"), dict) else {}
    raw_enabled = p0_cfg.get("mcp_quarantine_enabled", True)
    enabled = raw_enabled if isinstance(raw_enabled, bool) else True
    return enabled, profile


def _lookup_approved_entry(
    approved: dict[str, Any], server: str, tool_name: str
) -> dict[str, Any] | None:
    norm_srv = _normalize_server(server)
    norm_tool = (tool_name or "").strip()
    candidates = [_tool_key(norm_srv, norm_tool)]
    if norm_srv:
        candidates.append(norm_tool)
        prefix = f"mcp__{norm_srv.lower()}__"
        if norm_tool.lower().startswith(prefix) and len(norm_tool) > len(prefix):
            candidates.append(f"{norm_srv}::{norm_tool[len(prefix) :]}")
    for key in candidates:
        entry = approved.get(key)
        if isinstance(entry, dict):
            return entry
    return None


def _allow_result(reason: str, tier: str, sha256: str) -> dict[str, Any]:
    return {
        "decision": "allow",
        "code": None,
        "reason": reason,
        "tier": tier,
        "sha256": sha256,
    }


def _policy_decision(
    decision: str,
    reason: str,
    tier: str,
    sha256: str,
    code: str | None = "MCP-POLICY",
    hint: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "decision": decision,
        "code": code,
        "reason": reason,
        "tier": tier,
        "sha256": sha256,
    }
    if hint is not None:
        payload["hint"] = hint
    return payload


def is_denied(result: Any) -> bool:
    """Return True when an evaluate_tool_call result represents a quarantine deny."""
    return isinstance(result, dict) and result.get("decision") == "deny"


def split_eager_mcp_name(
    tool_name: str, policy: dict[str, Any] | None = None
) -> tuple[str | None, str | None]:
    """Split an MCP tool name (`mcp__srv__tool` or eager `mcp_srv_tool`) cleanly."""
    if not tool_name:
        return None, None
    if tool_name.startswith("mcp__"):
        parts = tool_name[5:].split("__", 1)
        return (parts[0], parts[1]) if len(parts) == 2 and parts[0] and parts[1] else (None, None)
    if not tool_name.startswith("mcp_"):
        return None, None
    rest = tool_name[4:]
    if "__" in rest:
        parts = rest.split("__", 1)
        return (parts[0], parts[1]) if len(parts) == 2 and parts[0] and parts[1] else (None, None)
    src_policy = policy if isinstance(policy, dict) else _BUILTIN_DEFAULT_POLICY
    trusted_raw = src_policy.get("trusted_servers")
    trusted_items = (
        [str(s).strip() for s in trusted_raw if isinstance(s, str) and str(s).strip()]
        if isinstance(trusted_raw, list)
        else []
    )
    rest_low = rest.lower()
    for srv in sorted(trusted_items, key=len, reverse=True):
        prefix_low = f"{srv.lower()}_"
        if rest_low.startswith(prefix_low) and len(rest) > len(prefix_low):
            return rest[: len(srv)], rest[len(srv) + 1 :]
    lsp_idx = rest_low.find("_lsp_")
    if lsp_idx > 0 and "_" not in rest[:lsp_idx] and lsp_idx + 5 < len(rest):
        return rest[: lsp_idx + 4], rest[lsp_idx + 5 :]
    parts = rest.split("_", 1)
    return (parts[0], parts[1]) if len(parts) == 2 and parts[0] and parts[1] else (None, None)


def _has_approved_tool(
    user_policy: dict[str, Any],
    project_policy: dict[str, Any],
    corrupt_project: bool,
    server: str,
    tool_name: str,
    sha256: str,
) -> bool:
    user_approved = user_policy.get("approved_tools")
    if isinstance(user_approved, dict):
        entry = _lookup_approved_entry(user_approved, server, tool_name)
        if entry is not None and entry.get("sha256") == sha256:
            return True
    if corrupt_project:
        return False
    proj_approved = project_policy.get("approved_tools")
    if isinstance(proj_approved, dict):
        entry = _lookup_approved_entry(proj_approved, server, tool_name)
        if entry is not None and entry.get("sha256") == sha256:
            return True
    return False


def _evaluate_untrusted(
    server: str,
    tool_name: str,
    tier: str,
    sha256: str,
    profile: str,
) -> dict[str, Any]:
    srv_arg = _normalize_server(server) or "_"
    key = _tool_key(server, tool_name)
    approve_cmd = f"py -3 scripts/mcp_policy.py approve --server {srv_arg}"
    if tier == "write":
        if profile == "guided":
            _log(f"allow server={server!r} tool={tool_name!r} tier=write profile=guided")
            return _allow_result("guided_write_allowed", tier, sha256)
        _log(f"ask server={server!r} tool={tool_name!r} tier=write profile=strict key={key}")
        return _policy_decision(
            "ask",
            f"MCP write tool '{key}' requires approval in strict profile. Run: {approve_cmd}",
            tier,
            sha256,
            code="MCP-POLICY",
            hint=approve_cmd,
        )
    decision = "deny" if profile == "strict" else "ask"
    _log(f"{decision} server={server!r} tool={tool_name!r} tier={tier} profile={profile} key={key}")
    return _policy_decision(
        decision,
        f"Destructive MCP tool '{key}' from untrusted server '{srv_arg}'. Trust via: {approve_cmd}",
        tier,
        sha256,
        code="MCP-POLICY",
        hint=approve_cmd,
    )


def evaluate_tool_call(
    cwd: str | Path,
    server: str,
    tool_name: str,
    schema_obj: Any = None,
    enforcement_profile: str | None = None,
) -> dict[str, Any]:
    """Evaluate whether an MCP tool call is allowed, asked, or denied under policy."""
    policy, corrupt = load_policy(cwd)
    user_policy = _load_user_policy()
    tier = classify_tool_tier(server, tool_name, policy)
    sha256 = canonical_schema_hash(schema_obj)
    enabled, profile = _load_p0_settings(cwd, enforcement_profile)

    if not enabled:
        _log(f"allow server={server!r} tool={tool_name!r} reason=mcp_quarantine_disabled")
        return _allow_result("mcp_quarantine_disabled", tier, sha256)

    srv = _normalize_server(server).lower()
    if srv in _effective_trusted_servers(user_policy) or "lsp" in srv:
        _log(f"allow server={server!r} tool={tool_name!r} tier={tier} trusted=1")
        return _allow_result("balanced_read_or_trusted", tier, sha256)

    if tier == "read":
        _log(f"allow server={server!r} tool={tool_name!r} tier=read")
        return _allow_result("untrusted_read_allowed", tier, sha256)

    if _has_approved_tool(user_policy, policy, corrupt, server, tool_name, sha256):
        _log(f"allow server={server!r} tool={tool_name!r} tier={tier} approved=1")
        return _allow_result("approved_baseline_match", tier, sha256)

    return _evaluate_untrusted(server, tool_name, tier, sha256, profile)


def _close_quietly(fd: int) -> None:
    with contextlib.suppress(OSError):
        os.close(fd)


def _write_all(fd: int, raw: bytes) -> None:
    view = memoryview(raw)
    written = 0
    while written < len(raw):
        written += os.write(fd, view[written:])
    os.fsync(fd)


def _replace_with_retry(src: Path, dst: Path) -> None:
    last_err: OSError | None = None
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.005 * (attempt + 1))
        except OSError:
            src.unlink(missing_ok=True)
            raise
    src.unlink(missing_ok=True)
    if last_err is not None:
        raise last_err


def _atomic_write_json(target: Path, data: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    tmp_name = f".tmp.{os.getpid()}.{threading.get_ident()}.{target.name}"
    tmp_path = target.with_name(tmp_name)
    fd = os.open(tmp_path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o666)
    try:
        _write_all(fd, raw)
    finally:
        _close_quietly(fd)
    _replace_with_retry(tmp_path, target)


def _read_existing_project_doc(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"schema_version": 1, "approved_tools": {}}
    data, corrupt = _read_json_dict(path, "project")
    if corrupt or data is None:
        raise ValueError(f"Corrupt project policy file: {path}")
    approved = data.get("approved_tools")
    if approved is None:
        data["approved_tools"] = {}
    elif not isinstance(approved, dict):
        raise ValueError(f"Invalid approved_tools in project policy file: {path}")
    return data


def _resolve_digest(schema_obj: Any, sha256_override: str | None) -> str:
    if sha256_override is None:
        return canonical_schema_hash(schema_obj)
    cleaned = sha256_override.strip().lower()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError("sha256_override must be a non-empty digest string")
    return cleaned


def approve_tool(
    cwd: str | Path,
    server: str,
    tool_name: str,
    schema_obj: Any = None,
    sha256_override: str | None = None,
) -> dict[str, Any]:
    """Approve an MCP tool schema SHA-256 into ~/.tdq/mcp-policy.json under sidecar lock."""
    clean_tool = (tool_name or "").strip()
    if not clean_tool:
        raise ValueError("tool_name must be a non-empty string")
    user_path = get_user_policy_path()
    user_path.parent.mkdir(parents=True, exist_ok=True)
    digest = _resolve_digest(schema_obj, sha256_override)
    key = _tool_key(server, clean_tool)
    baseline = _load_baseline()

    with tdq_lease.acquire_sidecar_lock(user_path):
        doc = _read_existing_user_doc(user_path)
        tier = classify_tool_tier(server, clean_tool, baseline)
        entry = {
            "sha256": digest,
            "tier": tier,
            "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        doc.setdefault("schema_version", 1)
        doc["approved_tools"][key] = entry
        _atomic_write_json(user_path, doc)

    _log(f"approved tool_key={key} tier={tier} sha256={digest[:12]}")
    return {
        "ok": True,
        "tool_key": key,
        "sha256": digest,
        "tier": tier,
        "entry": entry,
        "policy_path": str(user_path),
    }


def _reset_all_entries(user_path: Path) -> list[str]:
    if not user_path.is_file():
        return []
    doc = _read_existing_user_doc(user_path)
    approved = doc.get("approved_tools", {})
    cleared = sorted(approved.keys())
    doc["approved_tools"] = {}
    _atomic_write_json(user_path, doc)
    return cleared


def _reset_single_entry(user_path: Path, key: str) -> list[str]:
    if not user_path.is_file():
        return []
    doc = _read_existing_user_doc(user_path)
    approved = doc["approved_tools"]
    if key not in approved:
        return []
    approved.pop(key)
    _atomic_write_json(user_path, doc)
    return [key]


def reset_policy(
    cwd: str | Path,
    server: str | None = None,
    tool_name: str | None = None,
) -> dict[str, Any]:
    """Clear one approved_tools entry (if both given) or all entries in ~/.tdq/mcp-policy.json."""
    if (server is None) != (tool_name is None):
        raise ValueError("Provide both server and tool_name, or neither to reset all")
    user_path = get_user_policy_path()
    with tdq_lease.acquire_sidecar_lock(user_path):
        if server is None and tool_name is None:
            cleared = _reset_all_entries(user_path)
        else:
            cleared = _reset_single_entry(user_path, _tool_key(server, str(tool_name)))

    _log(f"reset cleared={len(cleared)} path={user_path}")
    return {
        "ok": True,
        "cleared": cleared,
        "count": len(cleared),
        "policy_path": str(user_path),
    }


def list_presets() -> dict[str, dict[str, Any]]:
    """Return a copy of all supported read-only Marketplace MCP presets."""
    return copy.deepcopy(MCP_PRESETS)


def apply_preset(cwd: str | Path, preset_name: str) -> dict[str, Any]:
    """Append a read-only Marketplace preset into ~/.tdq/mcp-policy.json under sidecar lock."""
    key = (preset_name or "").strip().lower()
    preset = MCP_PRESETS.get(key)
    if preset is None:
        available = ", ".join(sorted(MCP_PRESETS))
        raise ValueError(f"Unknown MCP preset {preset_name!r}; available: {available}")

    user_path = get_user_policy_path()
    user_path.parent.mkdir(parents=True, exist_ok=True)
    preset_servers = list(preset["servers"])
    with tdq_lease.acquire_sidecar_lock(user_path):
        doc = _read_existing_user_doc(user_path)
        before = list(doc["trusted_servers"])
        after = _append_unique_strings(before, preset_servers)
        added = after[len(before) :]
        doc.setdefault("schema_version", 1)
        doc["trusted_servers"] = after
        _atomic_write_json(user_path, doc)

    _log(f"preset applied={key} added={added} path={user_path}")
    return {
        "ok": True,
        "preset": key,
        "servers": preset_servers,
        "added": added,
        "trusted_servers": after,
        "policy_path": str(user_path),
    }


def _read_existing_user_doc(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"schema_version": 1, "trusted_servers": [], "approved_tools": {}}
    data, corrupt = _read_json_dict(path, "user")
    if corrupt or data is None:
        raise ValueError(f"Corrupt user policy file: {path}")
    raw_servers = data.get("trusted_servers")
    if raw_servers is None:
        data["trusted_servers"] = []
    elif not isinstance(raw_servers, list) or not all(isinstance(s, str) for s in raw_servers):
        raise ValueError(f"Invalid trusted_servers in user policy file: {path}")
    raw_approved = data.get("approved_tools")
    if raw_approved is None:
        data["approved_tools"] = {}
    elif not isinstance(raw_approved, dict):
        raise ValueError(f"Invalid approved_tools in user policy file: {path}")
    return data


def parse_server_list(raw: str) -> list[str]:
    """Split comma-separated MCP server names, rejecting empty entries and deduplicating."""
    parts = str(raw or "").split(",")
    result: list[str] = []
    seen: set[str] = set()
    for piece in parts:
        cleaned = _normalize_server(piece)
        if not cleaned:
            raise ValueError("server must be a non-empty string")
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    if not result:
        raise ValueError("server must be a non-empty string")
    return result


def approve_server(server: str) -> dict[str, Any]:
    """Trust one or more comma-separated MCP servers at user level in ~/.tdq/mcp-policy.json."""
    servers = parse_server_list(server)
    user_path = get_user_policy_path()
    user_path.parent.mkdir(parents=True, exist_ok=True)
    with tdq_lease.acquire_sidecar_lock(user_path):
        doc = _read_existing_user_doc(user_path)
        before = list(doc["trusted_servers"])
        after = _append_unique_strings(before, servers)
        added_servers = [str(item) for item in after[len(before):]]
        added = bool(added_servers)
        doc.setdefault("schema_version", 1)
        doc["trusted_servers"] = after
        _atomic_write_json(user_path, doc)
    joined = ",".join(servers)
    _log(f"approved user_server={joined} added={added} path={user_path}")
    return {
        "ok": True,
        "server": servers[0],
        "servers": servers,
        "added": added,
        "added_servers": added_servers,
        "trusted_servers": after,
        "policy_path": str(user_path),
    }


def _resolve_cli_cwd(raw_cwd: str | None) -> Path:
    if raw_cwd is not None:
        return Path(raw_cwd)
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    return Path(env_dir) if env_dir else Path.cwd()


def _parse_schema_json(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid --schema-json payload: {exc}") from exc


def _emit_output(payload: dict[str, Any], as_json: bool, summary: str) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(summary)


def _reject_project_write(args: argparse.Namespace) -> None:
    if getattr(args, "project", False):
        raise ValueError(
            "untrusted project policy writes are rejected; approvals are stored only in user-level policy"
        )


def _cmd_approve(args: argparse.Namespace) -> int:
    _reject_project_write(args)
    if args.user_server is not None:
        if args.server is not None or args.tool is not None:
            raise ValueError("Cannot combine --server with positional <server> <tool> arguments")
        result = approve_server(args.user_server)
        joined = ",".join(result["servers"])
        _emit_output(
            result,
            args.json,
            f"approved server {joined} policy={result['policy_path']}",
        )
        return 0
    if args.server is None or args.tool is None:
        raise ValueError("Provide either '--server <name>' or '<server> <tool>'")
    schema_obj = _parse_schema_json(args.schema_json)
    result = approve_tool(
        _resolve_cli_cwd(args.cwd),
        args.server,
        args.tool,
        schema_obj=schema_obj,
        sha256_override=args.sha256,
    )
    _emit_output(
        result,
        args.json,
        f"approved {result['tool_key']} tier={result['tier']} sha256={result['sha256']}",
    )
    return 0


def _cmd_reset(args: argparse.Namespace) -> int:
    _reject_project_write(args)
    result = reset_policy(_resolve_cli_cwd(args.cwd), server=args.server, tool_name=args.tool)
    _emit_output(result, args.json, f"reset cleared={result['count']}")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    schema_obj = _parse_schema_json(args.schema_json)
    result = evaluate_tool_call(
        _resolve_cli_cwd(args.cwd),
        args.server,
        args.tool,
        schema_obj=schema_obj,
        enforcement_profile=args.profile,
    )
    _emit_output(
        result,
        args.json,
        f"{result['decision']} tier={result['tier']} reason={result['reason']}",
    )
    return 0 if result["decision"] == "allow" else 1


def _cmd_policy(args: argparse.Namespace) -> int:
    cwd = _resolve_cli_cwd(args.cwd)
    enabled, profile = _load_p0_settings(cwd, args.profile)
    user_policy = _load_user_policy()
    payload = {
        "ok": True,
        "quarantine_enabled": enabled,
        "enforcement_profile": profile,
        "user_policy_path": str(get_user_policy_path()),
        "user_trusted_servers": list(user_policy["trusted_servers"]),
        "effective_trusted_servers": sorted(_effective_trusted_servers(user_policy)),
    }
    summary = (
        f"profile={profile} quarantine={enabled} "
        f"user_trusted={','.join(payload['user_trusted_servers']) or 'none'}"
    )
    _emit_output(payload, args.json, summary)
    return 0


def _cmd_preset(args: argparse.Namespace) -> int:
    if args.preset_action == "list":
        presets = list_presets()
        _log(f"preset list count={len(presets)}")
        lines = [
            f"{name}: {', '.join(info['servers'])} - {info['description']}"
            for name, info in presets.items()
        ]
        _emit_output(
            {"ok": True, "count": len(presets), "presets": presets},
            args.json,
            "\n".join(lines),
        )
        return 0
    _reject_project_write(args)
    result = apply_preset(_resolve_cli_cwd(args.cwd), args.name)
    summary = (
        f"preset {result['preset']} applied "
        f"servers={','.join(result['servers'])} added={len(result['added'])}"
    )
    _emit_output(result, args.json, summary)
    return 0


def _add_preset_parser(subparsers: Any) -> None:
    preset_cmd = subparsers.add_parser("preset", help="List or apply read-only MCP presets.")
    preset_sub = preset_cmd.add_subparsers(dest="preset_action", required=True)

    list_cmd = preset_sub.add_parser("list", help="List available read-only MCP presets.")
    list_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    apply_cmd = preset_sub.add_parser("apply", help="Apply a read-only MCP preset.")
    apply_cmd.add_argument("name", help="Marketplace preset name.")
    apply_cmd.add_argument("--cwd", default=None, help="Project working directory.")
    apply_cmd.add_argument("--project", action="store_true", help=argparse.SUPPRESS)
    apply_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage and evaluate TDQ MCP tool policy.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    app_cmd = subparsers.add_parser("approve", help="Approve an MCP server or tool schema hash.")
    app_cmd.add_argument("server", nargs="?", default=None, help="MCP server name, or '_' for bare tool.")
    app_cmd.add_argument("tool", nargs="?", default=None, help="MCP tool name.")
    app_cmd.add_argument("--server", dest="user_server", default=None, help="Trust server in ~/.tdq/mcp-policy.json.")
    app_cmd.add_argument("--cwd", default=None, help="Project working directory.")
    app_cmd.add_argument("--project", action="store_true", help=argparse.SUPPRESS)
    app_cmd.add_argument("--schema-json", default=None, help="Tool schema JSON string.")
    app_cmd.add_argument("--sha256", default=None, help="Explicit SHA-256 hex digest.")
    app_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    rst_cmd = subparsers.add_parser("reset", help="Reset approved MCP tools.")
    rst_cmd.add_argument("--cwd", default=None, help="Project working directory.")
    rst_cmd.add_argument("--project", action="store_true", help=argparse.SUPPRESS)
    rst_cmd.add_argument("--server", default=None, help="Optional MCP server name.")
    rst_cmd.add_argument("--tool", default=None, help="Optional MCP tool name.")
    rst_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    chk_cmd = subparsers.add_parser("check", help="Evaluate an MCP tool call.")
    chk_cmd.add_argument("server", help="MCP server name, or '_' for bare tool.")
    chk_cmd.add_argument("tool", help="MCP tool name.")
    chk_cmd.add_argument("--cwd", default=None, help="Project working directory.")
    chk_cmd.add_argument("--schema-json", default=None, help="Tool schema JSON string.")
    chk_cmd.add_argument("--profile", choices=("guided", "strict"), default=None, help="Enforcement profile override.")
    chk_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    pol_cmd = subparsers.add_parser("policy", help="Inspect effective MCP trust policy and profile.")
    pol_cmd.add_argument("--cwd", default=None, help="Project working directory.")
    pol_cmd.add_argument("--profile", choices=("guided", "strict"), default=None, help="Enforcement profile override.")
    pol_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    _add_preset_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for approve, reset, check, policy, and preset commands."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("mcp", raw_argv)
    if rust_rc is not None:
        return rust_rc
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "approve":
            return _cmd_approve(args)
        if args.command == "reset":
            return _cmd_reset(args)
        if args.command == "check":
            return _cmd_check(args)
        if args.command == "policy":
            return _cmd_policy(args)
        if args.command == "preset":
            return _cmd_preset(args)
    except ValueError as exc:
        _log(f"ERROR {exc}")
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
