#!/usr/bin/env python3
"""Read TDQ agent and QC configuration with env > project > plugin precedence.

Usage:
    python3 scripts/tdq_config.py show [--json] [--cwd <path>]
    python3 scripts/tdq_config.py max-qc [--json] [--cwd <path>]

Env:
    TDQ_MAX_QC_SUBAGENTS          Override qc.ultra_max_subagents (positive int or unlimited/0/none).
    TDQ_DOMAIN_ROUTER_ENABLED     Override p1.domain_router_enabled (0/false/no/off or 1/true/yes/on).
    TDQ_ZERO_DOWNGRADE_ENABLED    Override p1.zero_downgrade_enabled (0/false/no/off or 1/true/yes/on).
    TDQ_ENFORCEMENT_PROFILE       Override p0.enforcement_profile (guided or strict).
    TDQ_MCP_QUARANTINE_ENABLED    Override p0.mcp_quarantine_enabled (0/false/no/off or 1/true/yes/on).
    TDQ_SWARM_ASK_ON_OPEN         Override swarm.ask_on_open (0/false/no/off or 1/true/yes/on).
    TDQ_DISABLE_ASK_QUESTION_UI   Override interview.disable_ask_question_ui (0/false/no/off or 1/true/yes/on).
    TDQ_MAX_PARALLEL_BRANCHES     Override team.max_parallel_branches (int clamped to [1, 16]).
    TDQ_ALLOW_DOC_ONLY_FILE_LUAT  Override team.allow_doc_only_file_luat (0/false/no/off or 1/true/yes/on).
    TDQ_REUSE_CHECK_CACHE         Override team.reuse_check_cache (0/false/no/off or 1/true/yes/on).
    TDQ_WORKTREE_POOL_DEFAULT     Override team.worktree_pool_default (0/false/no/off or 1/true/yes/on).
    TDQ_TCAS_MODE                 Override team.tcas_mode (symbol or import).
    TDQ_MEMORY_ENABLED            Override memory.enabled (0/false/no/off or 1/true/yes/on).
    PAPERCLIP_BRIDGE_ENABLED      Override paperclip_bridge.enabled (1/0).
    TDQ_PAPERCLIP_BRIDGE_ENABLED  Override paperclip_bridge.enabled (1/0, takes precedence).
    TDQ_PROJECT_DIR               Fallback project root when --cwd is omitted.
    TDQ_LOG=0                     Disable ISO-timestamped diagnostics on stderr.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import utf8_io  # noqa: F401 — forces UTF-8 stdio on Windows

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MAX_QC_SUBAGENTS = 5
DEFAULT_AUTO_ESCALATE_RETRIES = 2
UNLIMITED_KEYWORDS: tuple[str, ...] = ("0", "unlimited", "none", "khong-gioi-han")
_BOOL_STR_MAP: dict[str, bool] = {
    "1": True,
    "true": True,
    "yes": True,
    "on": True,
    "0": False,
    "false": False,
    "no": False,
    "off": False,
}
_ENFORCEMENT_PROFILES: tuple[str, ...] = ("guided", "strict")
TEAM_MIN_PARALLEL_BRANCHES = 1
TEAM_MAX_PARALLEL_BRANCHES = 16
TEAM_DEFAULT_PARALLEL_BRANCHES = 6
_TCAS_MODES: tuple[str, ...] = ("symbol", "import")
MEMORY_DEFAULT_DIGEST_CHARS = 400
MEMORY_DEFAULT_PROJECT_BYTES = 2600
MEMORY_DEFAULT_PROJECT_ENTRIES = 40
MEMORY_DEFAULT_USER_ENTRIES = 24
MEMORY_DEFAULT_TTL_DAYS = 60
_MEMORY_INT_KEYS: tuple[str, ...] = (
    "digest_max_chars",
    "project_max_bytes",
    "project_max_entries",
    "user_max_entries",
    "ttl_days",
)
_STRICT_INT_RE = re.compile(r"^[+-]?[0-9]+$")
_SECTION_BOOL_KEYS: dict[str, tuple[str, ...]] = {
    "p0": ("mcp_quarantine_enabled",),
    "p1": ("domain_router_enabled", "zero_downgrade_enabled"),
    "paperclip_bridge": ("enabled",),
    "interview": ("disable_ask_question_ui", "option_include_example", "auto_derive_muc_qc"),
    "swarm": ("ask_on_open", "strict_opt_in"),
    "team": ("allow_doc_only_file_luat", "reuse_check_cache", "worktree_pool_default"),
    "memory": ("enabled", "auto_harvest_on_finish"),
}
_SECTION_BOOL_ENV_OVERRIDES: tuple[tuple[str, str, str], ...] = (
    ("TDQ_MCP_QUARANTINE_ENABLED", "p0", "mcp_quarantine_enabled"),
    ("TDQ_DOMAIN_ROUTER_ENABLED", "p1", "domain_router_enabled"),
    ("TDQ_ZERO_DOWNGRADE_ENABLED", "p1", "zero_downgrade_enabled"),
    ("TDQ_DISABLE_ASK_QUESTION_UI", "interview", "disable_ask_question_ui"),
    ("TDQ_SWARM_ASK_ON_OPEN", "swarm", "ask_on_open"),
    ("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "team", "allow_doc_only_file_luat"),
    ("TDQ_REUSE_CHECK_CACHE", "team", "reuse_check_cache"),
    ("TDQ_WORKTREE_POOL_DEFAULT", "team", "worktree_pool_default"),
    ("TDQ_MEMORY_ENABLED", "memory", "enabled"),
    ("PAPERCLIP_BRIDGE_ENABLED", "paperclip_bridge", "enabled"),
    ("TDQ_PAPERCLIP_BRIDGE_ENABLED", "paperclip_bridge", "enabled"),
)

DEFAULT_CONFIG: dict[str, Any] = {
    "qc": {
        "ultra_max_subagents": DEFAULT_MAX_QC_SUBAGENTS,
        "full_light_qc": True,
        "allow_unlimited_keywords": list(UNLIMITED_KEYWORDS),
    },
    "agents": {
        "default_model": "inherit",
        "auto_escalate_retries": DEFAULT_AUTO_ESCALATE_RETRIES,
        "model_ladder": [
            {
                "tier": 1,
                "family": "gemini-3.8-flash",
                "invoke_model": "flash",
                "swarm_models": [
                    "gemini-3.8-flash-low",
                    "gemini-3.8-flash-medium",
                    "gemini-3.8-flash-high",
                ],
                "use_for": "trinh-sat-don-gian",
            },
            {
                "tier": 2,
                "family": "gemini-4-hydrogen",
                "invoke_model": "inherit",
                "swarm_models": [
                    "gemini-4-hydrogen-low",
                    "gemini-4-hydrogen-medium",
                    "gemini-4-hydrogen-high",
                    "gemini-4-hydrogen-xhigh",
                ],
                "use_for": "code-chuan",
            },
            {
                "tier": 3,
                "family": "gemini-4-neon",
                "invoke_model": "inherit",
                "swarm_models": [
                    "gemini-4-neon-low",
                    "gemini-4-neon-medium",
                    "gemini-4-neon-high",
                    "gemini-4-neon-xhigh",
                ],
                "use_for": "suy-luan-sau-qc-rust",
            },
            {
                "tier": 4,
                "family": "gemini-4-carbon",
                "invoke_model": "pro",
                "swarm_models": [
                    "gemini-4-carbon-low",
                    "gemini-4-carbon-medium",
                    "gemini-4-carbon-high",
                ],
                "use_for": "bao-mat-va-leo-thang",
            },
        ],
    },
    "p0": {
        "lease_enabled": True,
        "lease_ttl_sec": 300,
        "breaker_enabled": True,
        "breaker_consecutive_failures": 3,
        "mcp_quarantine_enabled": True,
        "mcp_mode": "balanced",
        "enforcement_profile": "guided",
        "oldest_dispatch_share": 4,
        "budget_caps": {
            "soft_warn_ratio": 0.8,
            "hard_stop_tokens": None,
            "hard_stop_usd": None,
        },
    },
    "p1": {
        "domain_router_enabled": True,
        "zero_downgrade_enabled": True,
    },
    "paperclip_bridge": {
        "enabled": False,
    },
    "interview": {
        "disable_ask_question_ui": True,
        "channel": "plain_chat",
        "question_ui_mode": "markdown_table",
        "option_include_example": True,
        "max_questions_per_round": 4,
        "auto_derive_muc_qc": True,
    },
    "swarm": {
        "ask_on_open": False,
        "ask_lanes": ["full"],
        "strict_opt_in": True,
        "role_models": {
            "worker": "gemini-4-hydrogen-xhigh",
            "worker_complex": "gemini-4-hydrogen-xhigh",
            "explorer": "gemini-4-hydrogen-high",
            "integrator": "gemini-4-hydrogen-xhigh",
            "monitor": "gemini-4-hydrogen-high",
            "planner": "inherit",
            "plan_verifier": "inherit",
            "qc_tester": "inherit",
            "redteam_reviewer": "inherit",
        },
        "workspace_policy": {
            "concurrent_writers": "branch",
            "readers_verifiers_integrator": "inherit",
        },
    },
    "team": {
        "max_parallel_branches": TEAM_DEFAULT_PARALLEL_BRANCHES,
        "allow_doc_only_file_luat": True,
        "tcas_mode": "symbol",
        "reuse_check_cache": True,
        "worktree_pool_default": False,
    },
    "memory": {
        "enabled": True,
        "auto_harvest_on_finish": True,
        "digest_max_chars": MEMORY_DEFAULT_DIGEST_CHARS,
        "project_max_bytes": MEMORY_DEFAULT_PROJECT_BYTES,
        "project_max_entries": MEMORY_DEFAULT_PROJECT_ENTRIES,
        "user_max_entries": MEMORY_DEFAULT_USER_ENTRIES,
        "ttl_days": MEMORY_DEFAULT_TTL_DAYS,
    },
}

ROLE_DEFAULT_TIERS: dict[str, int] = {
    "tdq-explorer": 1,
    "explorer": 1,
    "tdq-implementer": 2,
    "implementer": 2,
    "tdq-qc-tester": 3,
    "qc-tester": 3,
    "tdq-reviewer": 3,
    "reviewer": 3,
}
_VALID_SWARM_WORKSPACES: tuple[str, ...] = ("inherit", "share", "branch")
_SWARM_ROLE_ALIASES: dict[str, str] = {
    "w": "worker",
    "worker": "worker",
    "implementer": "worker",
    "tdq-implementer": "worker",
    "tdq_implementer": "worker",
    "worker-complex": "worker_complex",
    "worker_complex": "worker_complex",
    "tdq-explorer": "explorer",
    "tdq_explorer": "explorer",
    "explorer": "explorer",
    "integrator": "integrator",
    "monitor": "monitor",
    "planner": "planner",
    "plan-verifier": "plan_verifier",
    "plan_verifier": "plan_verifier",
    "tdq-qc-tester": "qc_tester",
    "tdq_qc_tester": "qc_tester",
    "qc-tester": "qc_tester",
    "qc_tester": "qc_tester",
    "tdq-reviewer": "redteam_reviewer",
    "tdq_reviewer": "redteam_reviewer",
    "redteam-reviewer": "redteam_reviewer",
    "redteam_reviewer": "redteam_reviewer",
    "reviewer": "redteam_reviewer",
}


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_config: {message}", file=sys.stderr)


def _resolve_project_dir(cwd: str | Path | None) -> Path:
    if cwd is not None:
        return Path(cwd)
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    return Path(env_dir) if env_dir else Path.cwd()


def _read_json_object(path: Path, label: str) -> tuple[dict[str, Any] | None, bool]:
    if not path.is_file():
        return None, True
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN unreadable {label} config at {path}: {exc}")
        return None, False
    if not isinstance(raw, dict):
        _log(f"WARN {label} config at {path} is not a JSON object; using defaults")
        return None, False
    return raw, True


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(base.get(key), dict):
            if isinstance(value, dict):
                _deep_merge(base[key], value)
            else:
                _log(f"WARN ignoring non-object override for section {key!r}")
        else:
            base[key] = copy.deepcopy(value)
    return base


def _parse_env_value(raw: str) -> int | str:
    try:
        return int(raw)
    except ValueError:
        return raw


def _parse_bool_value(raw: Any, label: str) -> bool | None:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, int) and raw in (0, 1):
        return bool(raw)
    if isinstance(raw, str):
        norm = raw.strip().lower()
        if norm in _BOOL_STR_MAP:
            return _BOOL_STR_MAP[norm]
    _log(f"WARN invalid boolean {label}={raw!r}; ignoring override")
    return None


def _normalize_section_booleans(
    config: dict[str, Any],
    prev_section: dict[str, Any],
    layer_section: dict[str, Any],
    section: str,
    keys: tuple[str, ...],
) -> None:
    target = config.setdefault(section, {})
    if not isinstance(target, dict):
        return
    for key in keys:
        if key not in layer_section:
            continue
        parsed = _parse_bool_value(layer_section[key], f"{section}.{key}")
        if parsed is not None:
            target[key] = parsed
        elif key in prev_section:
            target[key] = prev_section[key]


def _apply_flat_p1_fallback(config: dict[str, Any], layer: dict[str, Any]) -> None:
    if "domain_router_enabled" not in layer:
        return
    layer_p1 = layer.get("p1")
    if isinstance(layer_p1, dict) and "domain_router_enabled" in layer_p1:
        return
    p1_cfg = config.setdefault("p1", {})
    if not isinstance(p1_cfg, dict):
        return
    parsed = _parse_bool_value(layer["domain_router_enabled"], "domain_router_enabled")
    if parsed is not None:
        p1_cfg["domain_router_enabled"] = parsed


def _parse_choice(raw: Any, valid: tuple[str, ...], label: str) -> str | None:
    """Parse a case-insensitive string against `valid`, or log WARN and return None."""
    if isinstance(raw, str):
        norm = raw.strip().lower()
        if norm in valid:
            return norm
    _log(f"WARN invalid {label}={raw!r}; ignoring override")
    return None


def _parse_enforcement_profile(raw: Any, label: str) -> str | None:
    return _parse_choice(raw, _ENFORCEMENT_PROFILES, label)


def _clamp_team_parallel_branches(value: int, label: str) -> int:
    """Clamp `value` to [1, 16], logging an ISO-8601 stderr WARN if adjusted."""
    if value < TEAM_MIN_PARALLEL_BRANCHES:
        _log(
            f"WARN {label}={value} below minimum {TEAM_MIN_PARALLEL_BRANCHES}; "
            f"clamping to {TEAM_MIN_PARALLEL_BRANCHES}"
        )
        return TEAM_MIN_PARALLEL_BRANCHES
    if value > TEAM_MAX_PARALLEL_BRANCHES:
        _log(
            f"WARN {label}={value} exceeds maximum {TEAM_MAX_PARALLEL_BRANCHES}; "
            f"clamping to {TEAM_MAX_PARALLEL_BRANCHES}"
        )
        return TEAM_MAX_PARALLEL_BRANCHES
    return value


def _parse_team_parallel_branches(raw: Any, label: str) -> int | None:
    """Strictly parse team.max_parallel_branches (reject bools/empty/non-ints) and clamp [1, 16]."""
    if isinstance(raw, bool):
        _log(f"WARN invalid boolean {label}={raw!r}; ignoring override")
        return None
    if isinstance(raw, int):
        return _clamp_team_parallel_branches(raw, label)
    if isinstance(raw, str):
        stripped = raw.strip()
        if _STRICT_INT_RE.match(stripped):
            return _clamp_team_parallel_branches(int(stripped), label)
    _log(f"WARN invalid int {label}={raw!r}; ignoring override")
    return None


def _normalize_choice_field(
    config: dict[str, Any],
    prev_section: dict[str, Any],
    layer: dict[str, Any],
    section: str,
    key: str,
    valid: tuple[str, ...],
) -> None:
    layer_sec = layer.get(section)
    if not isinstance(layer_sec, dict) or key not in layer_sec:
        return
    sec_cfg = config.setdefault(section, {})
    if not isinstance(sec_cfg, dict):
        return
    parsed = _parse_choice(layer_sec[key], valid, f"{section}.{key}")
    if parsed is not None:
        sec_cfg[key] = parsed
    elif key in prev_section:
        sec_cfg[key] = prev_section[key]


def _normalize_team_parallel_branches(
    config: dict[str, Any], prev_team: dict[str, Any], layer: dict[str, Any]
) -> None:
    layer_team = layer.get("team")
    if not isinstance(layer_team, dict) or "max_parallel_branches" not in layer_team:
        return
    team_cfg = config.setdefault("team", {})
    if not isinstance(team_cfg, dict):
        return
    parsed = _parse_team_parallel_branches(
        layer_team["max_parallel_branches"], "team.max_parallel_branches"
    )
    if parsed is not None:
        team_cfg["max_parallel_branches"] = parsed
    elif "max_parallel_branches" in prev_team:
        team_cfg["max_parallel_branches"] = prev_team["max_parallel_branches"]


def _parse_positive_int(raw: Any, label: str) -> int | None:
    """Strictly parse a positive integer (>= 1), rejecting bools/floats/non-ints."""
    if not isinstance(raw, bool):
        if isinstance(raw, int) and raw >= 1:
            return raw
        if isinstance(raw, str):
            stripped = raw.strip()
            if _STRICT_INT_RE.match(stripped):
                val = int(stripped)
                if val >= 1:
                    return val
    _log(f"WARN invalid positive int {label}={raw!r}; ignoring override")
    return None


def _normalize_memory_layer(
    config: dict[str, Any], prev_mem: dict[str, Any], layer: dict[str, Any]
) -> None:
    layer_mem = layer.get("memory")
    if not isinstance(layer_mem, dict):
        return
    mem_cfg = config.setdefault("memory", {})
    if not isinstance(mem_cfg, dict):
        return
    for key in _MEMORY_INT_KEYS:
        if key not in layer_mem:
            continue
        parsed = _parse_positive_int(layer_mem[key], f"memory.{key}")
        if parsed is not None:
            mem_cfg[key] = parsed
        elif key in prev_mem:
            mem_cfg[key] = prev_mem[key]


def _merge_config_layer(config: dict[str, Any], layer: dict[str, Any]) -> None:
    prev_sections = {
        sec: copy.deepcopy(config.get(sec)) if isinstance(config.get(sec), dict) else {}
        for sec in _SECTION_BOOL_KEYS
    }
    _deep_merge(config, layer)
    for sec, keys in _SECTION_BOOL_KEYS.items():
        layer_sec = layer.get(sec)
        if isinstance(layer_sec, dict):
            _normalize_section_booleans(config, prev_sections[sec], layer_sec, sec, keys)
    _normalize_choice_field(
        config, prev_sections["p0"], layer, "p0", "enforcement_profile", _ENFORCEMENT_PROFILES
    )
    _normalize_choice_field(
        config, prev_sections["team"], layer, "team", "tcas_mode", _TCAS_MODES
    )
    _normalize_team_parallel_branches(config, prev_sections["team"], layer)
    _normalize_memory_layer(config, prev_sections["memory"], layer)
    _apply_flat_p1_fallback(config, layer)


def _apply_section_bool_env_overrides(config: dict[str, Any]) -> None:
    for env_name, section, key in _SECTION_BOOL_ENV_OVERRIDES:
        raw_env = os.environ.get(env_name)
        if raw_env is None or not raw_env.strip():
            continue
        section_cfg = config.setdefault(section, {})
        if not isinstance(section_cfg, dict):
            continue
        parsed = _parse_bool_value(raw_env, env_name)
        if parsed is not None:
            section_cfg[key] = parsed


def _apply_choice_env_override(
    config: dict[str, Any],
    env_name: str,
    section: str,
    key: str,
    valid: tuple[str, ...],
) -> None:
    raw_val = os.environ.get(env_name)
    if raw_val is None or not raw_val.strip():
        return
    parsed = _parse_choice(raw_val, valid, env_name)
    if parsed is not None:
        sec_cfg = config.setdefault(section, {})
        if isinstance(sec_cfg, dict):
            sec_cfg[key] = parsed


def _apply_team_branches_env_override(config: dict[str, Any]) -> None:
    raw_branches = os.environ.get("TDQ_MAX_PARALLEL_BRANCHES")
    if raw_branches is None:
        return
    parsed = _parse_team_parallel_branches(raw_branches, "TDQ_MAX_PARALLEL_BRANCHES")
    if parsed is not None:
        team_cfg = config.setdefault("team", {})
        if isinstance(team_cfg, dict):
            team_cfg["max_parallel_branches"] = parsed


def _apply_env_override(config: dict[str, Any]) -> None:
    raw_env = os.environ.get("TDQ_MAX_QC_SUBAGENTS")
    if raw_env is not None:
        stripped = raw_env.strip()
        if stripped:
            qc_cfg = config.setdefault("qc", {})
            if isinstance(qc_cfg, dict):
                qc_cfg["ultra_max_subagents"] = _parse_env_value(stripped)
    _apply_section_bool_env_overrides(config)
    _apply_choice_env_override(
        config, "TDQ_ENFORCEMENT_PROFILE", "p0", "enforcement_profile", _ENFORCEMENT_PROFILES
    )
    _apply_choice_env_override(config, "TDQ_TCAS_MODE", "team", "tcas_mode", _TCAS_MODES)
    _apply_team_branches_env_override(config)


def load_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Load merged plugin, project, and env configuration with safe defaults."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    plugin_data, plugin_ok = _read_json_object(PLUGIN_ROOT / "tdq-config.json", "plugin")
    if not plugin_ok:
        config = copy.deepcopy(DEFAULT_CONFIG)
    elif plugin_data is not None:
        _merge_config_layer(config, plugin_data)

    project_file = _resolve_project_dir(cwd) / "docs" / "tdq" / "config.json"
    project_data, project_ok = _read_json_object(project_file, "project")
    if not project_ok:
        config = copy.deepcopy(DEFAULT_CONFIG)
    elif project_data is not None:
        _merge_config_layer(config, project_data)

    _apply_env_override(config)
    return config


def _unlimited_keywords(qc_cfg: dict[str, Any]) -> set[str]:
    raw_kw = qc_cfg.get("allow_unlimited_keywords")
    if isinstance(raw_kw, list):
        return {str(item).strip().lower() for item in raw_kw if str(item).strip()}
    return set(UNLIMITED_KEYWORDS)


def _positive_or_unlimited(value: int, raw: Any) -> int | None:
    if value == 0:
        return None
    if value > 0:
        return value
    _log(f"WARN invalid ultra_max_subagents={raw!r}; falling back to {DEFAULT_MAX_QC_SUBAGENTS}")
    return DEFAULT_MAX_QC_SUBAGENTS


def _parse_max_qc(raw: Any, keywords: set[str]) -> int | None:
    if isinstance(raw, bool):
        _log(f"WARN invalid boolean ultra_max_subagents={raw!r}; falling back to {DEFAULT_MAX_QC_SUBAGENTS}")
        return DEFAULT_MAX_QC_SUBAGENTS
    if isinstance(raw, int):
        return _positive_or_unlimited(raw, raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in keywords:
            return None
        try:
            return _positive_or_unlimited(int(text), raw)
        except ValueError:
            pass
    _log(f"WARN invalid ultra_max_subagents={raw!r}; falling back to {DEFAULT_MAX_QC_SUBAGENTS}")
    return DEFAULT_MAX_QC_SUBAGENTS


def get_enforcement_profile(project_dir: str | Path | None = None) -> str:
    """Return effective enforcement profile ('guided' or 'strict')."""
    cfg = load_config(cwd=project_dir)
    p0_cfg = cfg.get("p0") if isinstance(cfg.get("p0"), dict) else {}
    raw = p0_cfg.get("enforcement_profile", "guided")
    parsed = _parse_enforcement_profile(raw, "p0.enforcement_profile")
    return parsed if parsed is not None else "guided"


def max_qc_subagents(cwd: str | Path | None = None) -> int | None:
    """Return max parallel QC subagents for ultra mode, or None when unlimited."""
    cfg = load_config(cwd=cwd)
    qc_cfg = cfg.get("qc") if isinstance(cfg.get("qc"), dict) else {}
    raw = qc_cfg.get("ultra_max_subagents", DEFAULT_MAX_QC_SUBAGENTS)
    return _parse_max_qc(raw, _unlimited_keywords(qc_cfg))


def _tier_sort_key(entry: dict[str, Any]) -> int:
    raw = entry.get("tier", 99)
    if isinstance(raw, bool):
        return 99
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 99


def _extract_ladder(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    agents_cfg = cfg.get("agents") if isinstance(cfg.get("agents"), dict) else {}
    raw_ladder = agents_cfg.get("model_ladder")
    if (
        not isinstance(raw_ladder, list)
        or not raw_ladder
        or not all(isinstance(item, dict) for item in raw_ladder)
    ):
        _log("WARN invalid agents.model_ladder; falling back to defaults")
        return copy.deepcopy(DEFAULT_CONFIG["agents"]["model_ladder"])
    return sorted(copy.deepcopy(raw_ladder), key=_tier_sort_key)


def model_ladder(cwd: str | Path | None = None) -> list[dict[str, Any]]:
    """Return the ordered 4-tier Gemini model ladder from configuration."""
    return _extract_ladder(load_config(cwd=cwd))


def _normalize_positive_int(value: Any, default: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _log(f"WARN invalid {name}={value!r}; using {default}")
        return default
    return value


def _pick_swarm_model(entry: dict[str, Any], escalated: bool) -> str:
    models = entry.get("swarm_models")
    if not isinstance(models, list) or not models:
        return str(entry.get("family") or "inherit")
    preferred = ("-xhigh", "-high") if escalated else ("-high",)
    for suffix in preferred:
        for candidate in models:
            if str(candidate).endswith(suffix):
                return str(candidate)
    return str(models[-1])


def _selected_base_tier(entry: dict[str, Any], fallback: int) -> int:
    raw = entry.get("tier")
    return raw if isinstance(raw, int) and not isinstance(raw, bool) else fallback


def resolve_model_for_role(
    role: str, attempt: int = 1, cwd: str | Path | None = None
) -> dict[str, Any]:
    """Resolve model tier recommendation for an agent role and attempt number."""
    cfg = load_config(cwd=cwd)
    ladder = _extract_ladder(cfg)
    agents_cfg = cfg.get("agents") if isinstance(cfg.get("agents"), dict) else {}
    retries = _normalize_positive_int(
        agents_cfg.get("auto_escalate_retries", DEFAULT_AUTO_ESCALATE_RETRIES),
        DEFAULT_AUTO_ESCALATE_RETRIES,
        "auto_escalate_retries",
    )
    norm_attempt = _normalize_positive_int(attempt, 1, "attempt")
    norm_role = (role or "").strip().lower()
    base_tier = ROLE_DEFAULT_TIERS.get(norm_role, 2)

    base_idx = min(
        range(len(ladder)),
        key=lambda idx: abs(_tier_sort_key(ladder[idx]) - base_tier),
    )
    escalated = norm_attempt > retries
    bump = (norm_attempt - retries) if escalated else 0
    target_idx = min(len(ladder) - 1, base_idx + bump)
    selected = ladder[target_idx]
    return {
        "role": norm_role or "unknown",
        "attempt": norm_attempt,
        "escalated": escalated,
        "base_tier": _selected_base_tier(ladder[base_idx], base_tier),
        "tier": selected.get("tier", target_idx + 1),
        "family": selected.get("family", ""),
        "invoke_model": selected.get("invoke_model", "inherit"),
        "swarm_models": list(selected.get("swarm_models") or []),
        "recommended_swarm_model": _pick_swarm_model(selected, escalated),
        "use_for": selected.get("use_for", ""),
    }


def _normalize_section_bool(
    raw_section: dict[str, Any], section: str, key: str, default: bool
) -> bool:
    """Return a normalized boolean field from a named config section."""
    val = raw_section.get(key, default)
    if isinstance(val, bool):
        return val
    parsed = _parse_bool_value(val, f"{section}.{key}")
    return default if parsed is None else parsed


def _normalize_swarm_bool(raw_swarm: dict[str, Any], key: str, default: bool) -> bool:
    """Return a normalized boolean field from the swarm section."""
    return _normalize_section_bool(raw_swarm, "swarm", key, default)


def _normalize_ask_lanes(raw_lanes: Any, default_lanes: list[str]) -> list[str]:
    """Validate swarm.ask_lanes as a non-empty list of non-blank strings."""
    if (
        isinstance(raw_lanes, list)
        and raw_lanes
        and all(isinstance(item, str) and item.strip() for item in raw_lanes)
    ):
        return [item.strip() for item in raw_lanes]
    _log(f"WARN invalid swarm.ask_lanes={raw_lanes!r}; falling back to defaults")
    return list(default_lanes)


def _coerce_model_str(raw: Any, label: str, fallback: str) -> str:
    """Return stripped non-empty model string or log warning and return fallback."""
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    _log(f"WARN invalid {label}={raw!r}; falling back to {fallback!r}")
    return fallback


def _normalize_role_models(
    raw_models: Any, default_models: dict[str, str]
) -> dict[str, str]:
    """Normalize swarm.role_models, falling back per key on invalid entries."""
    if not isinstance(raw_models, dict):
        _log(f"WARN invalid swarm.role_models={raw_models!r}; falling back to defaults")
        return dict(default_models)
    normalized: dict[str, str] = {}
    for role, default_model in default_models.items():
        if role not in raw_models:
            _log(f"WARN missing swarm.role_models.{role}; falling back to {default_model!r}")
            normalized[role] = default_model
        else:
            normalized[role] = _coerce_model_str(
                raw_models[role], f"swarm.role_models.{role}", default_model
            )
    for role, val in raw_models.items():
        if role in normalized:
            continue
        if isinstance(val, str) and val.strip():
            normalized[role] = val.strip()
        else:
            _log(f"WARN invalid swarm.role_models.{role}={val!r}; ignoring entry")
    return normalized


def _normalize_workspace_policy(
    raw_policy: Any, default_policy: dict[str, str]
) -> dict[str, str]:
    """Normalize swarm.workspace_policy, falling back per key on invalid entries."""
    if not isinstance(raw_policy, dict):
        _log(f"WARN invalid swarm.workspace_policy={raw_policy!r}; falling back to defaults")
        return dict(default_policy)
    normalized: dict[str, str] = {}
    for key, default_mode in default_policy.items():
        val = raw_policy.get(key)
        if isinstance(val, str) and val.strip().lower() in _VALID_SWARM_WORKSPACES:
            normalized[key] = val.strip().lower()
        else:
            _log(
                f"WARN invalid swarm.workspace_policy.{key}={val!r}; "
                f"falling back to {default_mode!r}"
            )
            normalized[key] = default_mode
    return normalized


def resolve_interview_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Load merged config and return a validated, normalized interview section."""
    defaults = copy.deepcopy(DEFAULT_CONFIG["interview"])
    cfg = load_config(cwd=cwd)
    raw_iv = cfg.get("interview")
    if not isinstance(raw_iv, dict):
        _log(f"WARN invalid interview={raw_iv!r}; falling back to defaults")
        return defaults
    channel = raw_iv.get("channel")
    if not isinstance(channel, str) or channel.strip().lower() not in ("plain_chat", "ask_question"):
        channel = defaults["channel"]
    else:
        channel = channel.strip().lower()
    ui_mode = raw_iv.get("question_ui_mode")
    valid_modes = ("markdown_table", "widget_plus_markdown", "markdown_only", "hybrid")
    if not isinstance(ui_mode, str) or ui_mode.strip().lower() not in valid_modes:
        ui_mode = defaults["question_ui_mode"]
    else:
        ui_mode = ui_mode.strip().lower()
    max_q = defaults["max_questions_per_round"]
    if "max_questions_per_round" in raw_iv:
        parsed_q = _parse_positive_int(raw_iv["max_questions_per_round"], "interview.max_questions_per_round")
        if parsed_q is not None:
            max_q = max(1, min(8, parsed_q))
    return {
        "disable_ask_question_ui": _normalize_section_bool(
            raw_iv, "interview", "disable_ask_question_ui", defaults["disable_ask_question_ui"]
        ),
        "channel": channel,
        "question_ui_mode": ui_mode,
        "option_include_example": _normalize_section_bool(
            raw_iv, "interview", "option_include_example", defaults["option_include_example"]
        ),
        "max_questions_per_round": max_q,
        "auto_derive_muc_qc": _normalize_section_bool(
            raw_iv, "interview", "auto_derive_muc_qc", defaults["auto_derive_muc_qc"]
        ),
    }


def resolve_swarm_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Load merged config and return a validated, normalized swarm section."""
    defaults = copy.deepcopy(DEFAULT_CONFIG["swarm"])
    cfg = load_config(cwd=cwd)
    raw_swarm = cfg.get("swarm")
    if not isinstance(raw_swarm, dict):
        _log(f"WARN invalid swarm={raw_swarm!r}; falling back to defaults")
        return defaults
    return {
        "ask_on_open": _normalize_swarm_bool(raw_swarm, "ask_on_open", defaults["ask_on_open"]),
        "ask_lanes": _normalize_ask_lanes(raw_swarm.get("ask_lanes"), defaults["ask_lanes"]),
        "strict_opt_in": _normalize_swarm_bool(
            raw_swarm, "strict_opt_in", defaults["strict_opt_in"]
        ),
        "role_models": _normalize_role_models(
            raw_swarm.get("role_models"), defaults["role_models"]
        ),
        "workspace_policy": _normalize_workspace_policy(
            raw_swarm.get("workspace_policy"), defaults["workspace_policy"]
        ),
    }


def resolve_swarm_role_model(
    role: str, complex_task: bool = False, cwd: str | Path | None = None
) -> str:
    """Resolve effective swarm model ID (or 'inherit') for a normalized role."""
    norm_role = role.strip().lower() if isinstance(role, str) else ""
    canonical = _SWARM_ROLE_ALIASES.get(norm_role, "worker")
    if canonical == "worker" and complex_task:
        canonical = "worker_complex"
    swarm_cfg = resolve_swarm_config(cwd=cwd)
    default_models = DEFAULT_CONFIG["swarm"]["role_models"]
    model = swarm_cfg["role_models"].get(canonical, default_models[canonical])
    return model.strip() or default_models[canonical]


def resolve_team_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Load merged config and return a validated, normalized team section."""
    defaults = copy.deepcopy(DEFAULT_CONFIG["team"])
    cfg = load_config(cwd=cwd)
    raw_team = cfg.get("team")
    if not isinstance(raw_team, dict):
        _log(f"WARN invalid team={raw_team!r}; falling back to defaults")
        return defaults

    branches = defaults["max_parallel_branches"]
    if "max_parallel_branches" in raw_team:
        parsed_branches = _parse_team_parallel_branches(
            raw_team["max_parallel_branches"], "team.max_parallel_branches"
        )
        if parsed_branches is not None:
            branches = parsed_branches

    tcas_mode = defaults["tcas_mode"]
    if "tcas_mode" in raw_team:
        parsed_mode = _parse_choice(raw_team["tcas_mode"], _TCAS_MODES, "team.tcas_mode")
        if parsed_mode is not None:
            tcas_mode = parsed_mode

    return {
        "max_parallel_branches": branches,
        "allow_doc_only_file_luat": _normalize_section_bool(
            raw_team, "team", "allow_doc_only_file_luat", defaults["allow_doc_only_file_luat"]
        ),
        "tcas_mode": tcas_mode,
        "reuse_check_cache": _normalize_section_bool(
            raw_team, "team", "reuse_check_cache", defaults["reuse_check_cache"]
        ),
        "worktree_pool_default": _normalize_section_bool(
            raw_team, "team", "worktree_pool_default", defaults["worktree_pool_default"]
        ),
    }


def resolve_memory_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Load merged config and return a validated, normalized memory section."""
    defaults = copy.deepcopy(DEFAULT_CONFIG["memory"])
    cfg = load_config(cwd=cwd)
    raw_mem = cfg.get("memory")
    if not isinstance(raw_mem, dict):
        _log(f"WARN invalid memory={raw_mem!r}; falling back to defaults")
        return defaults
    out = {
        "enabled": _normalize_section_bool(raw_mem, "memory", "enabled", defaults["enabled"]),
        "auto_harvest_on_finish": _normalize_section_bool(
            raw_mem, "memory", "auto_harvest_on_finish", defaults["auto_harvest_on_finish"]
        ),
    }
    for key in _MEMORY_INT_KEYS:
        if key in raw_mem:
            parsed = _parse_positive_int(raw_mem[key], f"memory.{key}")
            out[key] = parsed if parsed is not None else defaults[key]
        else:
            out[key] = defaults[key]
    return out


def _print_show_text(cfg: dict[str, Any], max_qc: int | None) -> None:
    agents_cfg = cfg.get("agents") if isinstance(cfg.get("agents"), dict) else {}
    cap_label = "unlimited" if max_qc is None else str(max_qc)
    print(f"ultra_max_subagents: {cap_label}")
    print(f"default_model: {agents_cfg.get('default_model', 'inherit')}")
    print(f"auto_escalate_retries: {agents_cfg.get('auto_escalate_retries', DEFAULT_AUTO_ESCALATE_RETRIES)}")
    for tier in _extract_ladder(cfg):
        print(
            f"tier {tier.get('tier')}: {tier.get('family')} "
            f"(invoke={tier.get('invoke_model')}, use_for={tier.get('use_for')})"
        )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect TDQ plugin and project configuration.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    show_cmd = subparsers.add_parser("show", help="Print effective merged configuration.")
    show_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")
    show_cmd.add_argument("--cwd", default=None, help="Project directory to inspect.")

    max_cmd = subparsers.add_parser("max-qc", help="Print effective ultra QC subagent cap.")
    max_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")
    max_cmd.add_argument("--cwd", default=None, help="Project directory to inspect.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run tdq_config CLI subcommands."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("config", raw_argv)
    if rust_rc is not None:
        return rust_rc
    parser = _build_parser()
    args = parser.parse_args(argv)
    target_cwd = _resolve_project_dir(args.cwd)
    _log(f"command={args.command} cwd={target_cwd}")

    if args.command == "show":
        cfg = load_config(cwd=target_cwd)
        if args.json:
            print(json.dumps(cfg, indent=2, ensure_ascii=False))
        else:
            _print_show_text(cfg, max_qc_subagents(cwd=target_cwd))
        return 0

    cap = max_qc_subagents(cwd=target_cwd)
    if args.json:
        print(json.dumps({"ultra_max_subagents": cap, "unlimited": cap is None}, ensure_ascii=False))
    else:
        print("unlimited" if cap is None else str(cap))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
