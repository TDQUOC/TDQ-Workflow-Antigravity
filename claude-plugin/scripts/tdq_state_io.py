#!/usr/bin/env python3
"""Atomic I/O, locking, schema defaults, git digests, and runtime paths for TDQ state.

Env:
    TDQ_PROJECT_DIR   Override resolved project root.
    TDQ_LOG=0         Silence diagnostic warnings and info logs on stderr.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, NoReturn

STATE_REL = os.path.join("docs", "tdq", "state.json")
STATE_MD_REL = os.path.join("docs", "tdq", "STATE.md")
TURN_LOG_REL = os.path.join("docs", "tdq", ".tdq-turn.jsonl")
PROMPT_CONTEXT_REL = os.path.join("docs", "tdq", ".tdq-prompt-last.json")
RUNTIME_REL = os.path.join("docs", "tdq", ".tdq-runtime")
LEGACY_RUNTIME_REL = ".tdq-runtime"

APPROVE_TARGETS = ("spec", "plan", "quick")
VALID_MODES = ("main", "subagent", "codex")
BY_MAX = 200
VALID_LANES = {"quick", "full", None}

LANE_LABELS = {
    "quick": "express mode",
    "full": "deep mode",
}
LANE_ALIASES = {
    "quick": "quick", "nhanh": "quick", "express": "quick",
    "full": "full", "deep": "full",
    "chuyen-sau": "full", "chuyensau": "full", "chuyên sâu": "full",  # i18n-allow
    "chuyen sau": "full", "chuyên-sâu": "full",  # i18n-allow
}
MODE_LABELS = {
    "main": "inline implement",
    "subagent": "sub-agent implement",
    "codex": "codex implement",
}
MODE_ALIASES = {
    "main": "main", "inline": "main",
    "inline implement": "main", "inline-implement": "main",
    "subagent": "subagent", "sub-agent": "subagent", "sub agent": "subagent",
    "sub-agent implement": "subagent", "sub agent implement": "subagent",
    "subagent implement": "subagent", "sub-agent-implement": "subagent",
    "codex": "codex", "codex implement": "codex", "codex-implement": "codex",
}
VALID_PHASES = {"idle", "analyze", "spec", "plan", "mode", "implement", "qc", "report"}
VALID_WORK_KINDS = ("build", "investigate")
WORK_KIND_MAC_DINH = "build"
WORK_KIND_ALIASES = {
    "build": "build", "code": "build", "dev": "build", "feature": "build",
    "investigate": "investigate", "research": "investigate",
    "analysis": "investigate", "audit": "investigate",
    "debug-rca": "investigate", "rca": "investigate",
    "report": "investigate", "phan-tich": "investigate",
    "dieu-tra": "investigate", "nghien-cuu": "investigate",
}
PHASE_DA_GO = {"diagram": "spec"}
LOI_SO_DO_DA_GO = (
    "The diagram phase was removed from the workflow on "
    "2026-09-01 — there is no diagram to register or approve "
    "any more; go straight from spec to plan."
)
USAGE = (
    "Usage: tdq_state.py next [--brief] | get [key] | "
    "init <slug> [nhanh|express|quick — express mode | chuyen-sau|deep|full — "  # i18n-allow
    "deep mode] [--phase analyze|idle] [--kind build|investigate] [--lang <code>] "
    "[--bo-qua-lsp \"<user's reason>\"] | "
    "set k=v ... [--no-ask-reason prd|deterministic|followup] | "
    "approve <spec|plan|quick (aliases: nhanh|express)> "  # i18n-allow
    "[--mode main|subagent|codex] [--by \"<user sentence>\"] [--expected-sha <sha256>] "
    "[--strict] [--bo-qua-do \"<user's reason>\"] "
    "[--no-ask-reason prd|deterministic|followup] [--exclude-op <k1,k2>] [--no-preapprove] | "
    "reopen-spec --by \"<user words>\" [--json] | "
    "escalate-to-build --by \"<user words>\" [--inline-fix] [--json] | "
    "pause --loai mat-truy-cap|pha-huy|dau-vao-user|tran-qc --ly-do \"<why>\" | resume | "
    "eval-enable --by \"<user words>\" | "
    "lech add --q Qn --nguong \"<..>\" --do \"<..>\" --chon \"<..>\" --ly-do \"<..>\" | "
    "lech list [--json] | lech duyet|bac <id> --by \"<user sentence>\" | "
    "reset-breaker [--json] | reset | phases-doc | modes [--json]"
)
EXIT_SYNTAX = 2

SLUG_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$")
SLUG_FORMULA = "YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>"
DEFAULT_DOC_LANG = "vi"
DOC_LANG_RE = re.compile(r"^[a-z]{2,3}(-[a-z]{2,8})*$")
VALID_MUC_GAT = ("lite", "full", "ultra", "off")
MUC_GAT_MAC_DINH = "full"
VALID_MUC_QC = ("lite", "full", "ultra", "off")
MUC_QC_MAC_DINH = "full"

_MISSING = object()
PRUNE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", "target", ".pytest_cache", ".idea", ".claude", ".gemini", ".agents", ".tdq-worktrees",
}

GIT_STATUS_TIMEOUT = 10
UNTRACKED_STAT_CAP = 200
UNTRACKED_HASH_MAX_BYTES = 262144
UNTRACKED_HASH_BUDGET = 4194304
BOOKKEEPING_PATHS = ("docs/tdq", "docs/workinglog", "graphify-out")
_EXCLUDE = tuple(f":(top,exclude){p}" for p in BOOKKEEPING_PATHS)
_WORKTREE_DIFF_BOOKKEEPING = ("docs/tdq", "docs/workinglog")
_WORKTREE_DIFF_EXCLUDE = tuple(f":(top,exclude){p}" for p in _WORKTREE_DIFF_BOOKKEEPING)
_ROOT_CACHE: dict[str, str | None] = {}
_REPO_ROOT_CACHE_MAX = 64
TURN_STALE_SECONDS = 6 * 3600

_FACADES: list[Any] = []


def set_facade(mod: Any) -> None:
    """Register a `tdq_state` facade module so test patches propagate."""
    if mod is not None and mod not in _FACADES:
        _FACADES.append(mod)


def _facade_attr(name: str, default: Any = None) -> Any:
    """Resolve an attribute from registered `tdq_state` facades, preferring patched overrides."""
    mods = list(_FACADES)
    for mod_name in ("tdq_state", "scripts.tdq_state"):
        m = sys.modules.get(mod_name)
        if m is not None and m not in mods:
            mods.append(m)
    fallback = default
    for mod in mods:
        if hasattr(mod, name):
            val = getattr(mod, name)
            if val is not default:
                return val
            fallback = val
    return fallback


def log_enabled() -> bool:
    """Return True unless TDQ_LOG=0 disables stderr diagnostics."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def now_iso_impl() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def now_iso() -> str:
    fn = _facade_attr("now_iso", now_iso)
    return now_iso_impl() if fn is now_iso else fn()


def _warn_impl(msg: str) -> None:
    if log_enabled():
        print(f"[{now_iso()}] ⚠️ {msg}", file=sys.stderr)


def _warn(msg: str) -> None:
    """Warning on stderr with timestamp; silenced when TDQ_LOG=0."""
    fn = _facade_attr("_warn", _warn)
    if fn is not _warn:
        fn(msg)
        return
    _warn_impl(msg)


def _info_impl(msg: str) -> None:
    if log_enabled():
        print(f"[{now_iso()}] ℹ️ {msg}", file=sys.stderr)


def _info(msg: str) -> None:
    fn = _facade_attr("_info", _info)
    if fn is not _info:
        fn(msg)
        return
    _info_impl(msg)


def _fail_impl(msg: str) -> NoReturn:
    print(msg, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    sys.exit(EXIT_SYNTAX)


def _fail(msg: str) -> NoReturn:
    """Emit syntax error to stderr and exit 2."""
    fn = _facade_attr("_fail", _fail)
    if fn is not _fail:
        fn(msg)
    _fail_impl(msg)


def _refuse_gate(msg: str) -> NoReturn:
    """Print gate refusal to stderr, log warning, and exit with status 1."""
    print(msg, file=sys.stderr)
    _warn(msg)
    sys.exit(1)


def _refuse_set(msg: str) -> NoReturn:
    """Print set gate refusal to stderr, log warning, and exit 1."""
    print(msg, file=sys.stderr)
    _warn(msg)
    sys.exit(1)


def parse_slug(slug: Any) -> tuple[str, str | None, str] | None:
    """Split a slug into (date, HHMM or None, text part), or None."""
    if not isinstance(slug, str):
        return None
    match = SLUG_RE.match(slug.strip())
    if not match:
        return None
    year, month, day, rest = match.groups()
    try:
        datetime(int(year), int(month), int(day))
    except ValueError:
        return None
    ngay = f"{year}-{month}-{day}"
    head, _, tail = rest.partition("-")
    if len(head) == 4 and head.isdigit() and tail:
        if int(head[:2]) <= 23 and int(head[2:]) <= 59:
            return (ngay, head, tail)
    return (ngay, None, rest)


def normalize_doc_lang(raw: Any) -> str | None:
    """Return normalized BCP 47 short language code, or None if invalid."""
    if not isinstance(raw, str):
        return None
    ma = raw.strip().lower()
    return ma if DOC_LANG_RE.match(ma) else None


def normalize_muc_gat(raw: Any) -> str:
    """Normalize lean intensity; missing or invalid values fail closed to `full`."""
    if not isinstance(raw, str):
        return MUC_GAT_MAC_DINH
    muc = raw.strip().lower()
    return muc if muc in VALID_MUC_GAT else MUC_GAT_MAC_DINH


def muc_gat_hieu_luc(state: dict[str, Any] | None) -> str:
    """Read lean intensity from state; absent state or key defaults to `full`."""
    return normalize_muc_gat((state or {}).get("muc_gat"))


def normalize_muc_qc(raw: Any) -> str:
    """Normalize QC level; invalid values fail closed to `full`."""
    if not isinstance(raw, str):
        return MUC_QC_MAC_DINH
    muc = raw.strip().lower()
    return muc if muc in VALID_MUC_QC else MUC_QC_MAC_DINH


def muc_qc_hieu_luc(state: dict[str, Any] | None) -> str:
    """Effective QC level read from state (None or missing key -> `full`)."""
    return normalize_muc_qc((state or {}).get("muc_qc"))


def normalize_work_kind(raw: Any, warn: bool = True) -> str:
    """Normalize work_kind; invalid, empty, or None inputs fail closed to `build`."""
    if not isinstance(raw, str):
        if warn:
            _warn(f"invalid work_kind {raw!r} — falling back to '{WORK_KIND_MAC_DINH}'.")
        return WORK_KIND_MAC_DINH
    cleaned = " ".join(raw.strip().lower().split())
    mapped = WORK_KIND_ALIASES.get(cleaned)
    if mapped in VALID_WORK_KINDS:
        return mapped
    if warn:
        _warn(f"unknown work_kind {raw!r} — falling back to '{WORK_KIND_MAC_DINH}'.")
    return WORK_KIND_MAC_DINH


def work_kind_hieu_luc(state: dict[str, Any] | None, warn: bool = True) -> str:
    """Read effective work_kind from state; absent key or None defaults to `build`."""
    if not isinstance(state, dict):
        return WORK_KIND_MAC_DINH
    raw = state.get("work_kind")
    if raw is None:
        return WORK_KIND_MAC_DINH
    return normalize_work_kind(raw, warn=warn)


def default_p0_runtime() -> dict[str, Any]:
    """Default additive P0 runtime guard state inside v6 schema."""
    return {
        "breaker": {
            "open": False,
            "consecutive_failures": 0,
            "last_error": None,
            "opened_at": None,
        },
        "budget": {
            "soft_warned": False,
            "hard_stopped": False,
            "ratio": 0.0,
        },
    }


def _merge_defaults_dict(raw: Any, defaults: dict[str, Any]) -> dict[str, Any]:
    """Return a dict preserving unknown keys and filling missing defaults."""
    out = dict(defaults)
    if isinstance(raw, dict):
        out.update(raw)
    for key, val in defaults.items():
        if out.get(key) is None and val is not None:
            out[key] = val
    return out


def _normalize_p0_runtime(raw: Any) -> dict[str, Any]:
    """Non-destructively backfill p0_runtime and its nested sections."""
    defaults = default_p0_runtime()
    if not isinstance(raw, dict):
        return defaults
    out = dict(raw)
    out["breaker"] = _merge_defaults_dict(raw.get("breaker"), defaults["breaker"])
    out["budget"] = _merge_defaults_dict(raw.get("budget"), defaults["budget"])
    return out


def _opt_trimmed_str(val: Any) -> str | None:
    """Return stripped non-empty string or None."""
    return val.strip() or None if isinstance(val, str) else None


def _resolve_valid_lens(cleaned: str, packs: dict[str, Any], resolver: Any) -> str | None:
    """Validate and canonicalize one secondary lens token against domain packs."""
    if cleaned.startswith("custom:"):
        return cleaned if len(cleaned) > len("custom:") else None
    if packs and resolver is not None:
        canon = resolver(packs, cleaned)
        if canon in packs:
            return canon
        _warn(f"Dropped unknown secondary_lens {cleaned!r}.")
        return None
    return cleaned


def _normalize_secondary_lenses(raw: Any, cwd: str | None = None) -> list[str]:
    """Normalize secondary_lenses into unique valid lenses (never slicing at 2)."""
    if raw is None:
        return []
    items = raw.split(",") if isinstance(raw, str) else (list(raw) if isinstance(raw, list) else None)
    if not items:
        return []
    cleaned_items = [item.strip() for item in items if isinstance(item, str) and item.strip()]
    if not cleaned_items:
        return []
    packs, resolver = _load_lens_packs(cwd)
    out: list[str] = []
    for cleaned in cleaned_items:
        canon = _resolve_valid_lens(cleaned, packs, resolver)
        if canon and canon not in out:
            out.append(canon)
    return out


def _load_lens_packs(cwd: str | None) -> tuple[dict[str, Any], Any]:
    """Lazily load domain packs and alias resolver for secondary lens validation."""
    try:
        import tdq_domains

        return tdq_domains.load_domain_packs(cwd), tdq_domains.resolve_domain_alias
    except Exception:  # noqa: BLE001 — fallback when tdq_domains cannot load
        return {}, None


def _normalize_p1_domain_fields(state: dict[str, Any], cwd: str | None = None) -> None:
    """Non-destructively normalize optional domain, persona, and lens fields."""
    if isinstance(state.get("downgrade_locked"), (bool, int)):
        state["downgrade_locked"] = bool(state["downgrade_locked"])
    else:
        state["downgrade_locked"] = False
    for key in ("domain_id", "active_persona", "origin_domain_id", "domain_source"):
        state[key] = _opt_trimmed_str(state.get(key))
    state["secondary_lenses"] = _normalize_secondary_lenses(state.get("secondary_lenses"), cwd=cwd)
    raw_hist = state.get("persona_history")
    state["persona_history"] = [
        item for item in raw_hist if isinstance(item, dict) and item.get("persona")
    ] if isinstance(raw_hist, list) else []


def default_state() -> dict[str, Any]:
    """Return a clean schema_version=6 state dict."""
    return {
        "schema_version": 6, "active_request": None, "previous_request": None,
        "work_kind": WORK_KIND_MAC_DINH, "domain_id": None, "active_persona": None,
        "secondary_lenses": [], "origin_domain_id": None, "domain_source": None,
        "persona_history": [], "downgrade_locked": False, "escalated_from_investigate": None,
        "lane": None, "phase": "idle", "brief_file": None,
        "spec_file": None, "spec_approved": False, "spec_sha256": None,
        "spec_approved_at": None, "spec_descriptor": None, "spec_approved_by": None,
        "spec_bo_qua_do": None, "archify_bo_qua": None, "lsp_bo_qua": None,
        "plan_file": None, "plan_approved": False, "plan_sha256": None,
        "plan_approved_at": None, "plan_approved_by": None, "plan_descriptor": None,
        "quick_approved": False, "quick_approved_at": None, "quick_approved_by": None,
        "quick_descriptor": None, "implement_mode": None, "implement_pause": None,
        "lech_spec": [], "doc_lang": DEFAULT_DOC_LANG,
        "muc_gat": MUC_GAT_MAC_DINH, "muc_qc": MUC_QC_MAC_DINH, "started_at": None,
        "loai_request": None, "nhanh_goc": None, "nhanh_request": None,
        "eval_plan_file": None, "eval_enabled": None, "phase_history": [],
        "p0_runtime": default_p0_runtime(), "updated_at": None,
    }


def normalize_lane(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    return LANE_ALIASES.get(raw.strip().lower())


def lane_label(lane: str | None) -> str:
    if not lane:
        return ""
    return LANE_LABELS.get(lane, lane)


def normalize_mode(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    return MODE_ALIASES.get(" ".join(raw.strip().lower().split()))


def mode_label(mode: str | None) -> str:
    if not mode:
        return ""
    return MODE_LABELS.get(mode, mode)


def effective_lane(state: dict[str, Any] | None, warn: bool = True) -> str | None:
    lane = (state or {}).get("lane")
    if lane in VALID_LANES:
        return lane
    if warn:
        _warn(f"invalid lane in state: {lane!r} — treated as no lane chosen.")
    return None


def effective_phase(state: dict[str, Any] | None, warn: bool = True) -> str:
    phase = (state or {}).get("phase")
    if phase in VALID_PHASES:
        return str(phase)
    if warn:
        _warn(
            f"invalid phase in state: {phase!r} — treated as idle. "
            "Restore with: python3 scripts/tdq_state.py set phase=<idle|analyze|spec|plan|implement|qc|report>"
        )
    return "idle"


def effective_mode(state: dict[str, Any] | None, warn: bool = True) -> str | None:
    mode = (state or {}).get("implement_mode")
    if mode in VALID_MODES or mode is None:
        return mode
    if warn:
        _warn(f"invalid implement_mode: {mode!r} — treated as no mode settled.")
    return None


def state_path(cwd: str) -> str:
    return os.path.join(cwd, STATE_REL)


def state_md_path(cwd: str) -> str:
    return os.path.join(cwd, STATE_MD_REL)


def turn_log_path(cwd: str) -> str:
    return os.path.join(cwd, TURN_LOG_REL)


def prompt_context_path(cwd: str) -> str:
    return os.path.join(cwd, PROMPT_CONTEXT_REL)


def runtime_dir_path(cwd: str) -> str:
    """Return canonical runtime directory (`<cwd>/docs/tdq/.tdq-runtime`)."""
    return os.path.join(cwd, RUNTIME_REL)


def legacy_runtime_dir_path(cwd: str) -> str:
    """Return legacy runtime directory (`<cwd>/.tdq-runtime`)."""
    return os.path.join(cwd, LEGACY_RUNTIME_REL)


def resolve_runtime_read_path(cwd: str, rel_name: str) -> str:
    """Resolve runtime file preferring canonical `docs/tdq/.tdq-runtime/` over legacy `.tdq-runtime/`."""
    canonical = os.path.join(runtime_dir_path(cwd), rel_name)
    if os.path.exists(canonical):
        return canonical
    legacy = os.path.join(legacy_runtime_dir_path(cwd), rel_name)
    if os.path.exists(legacy):
        return legacy
    return canonical


def runtime_write_path(cwd: str, rel_name: str) -> str:
    """Always write runtime files under canonical `docs/tdq/.tdq-runtime/`."""
    return os.path.join(runtime_dir_path(cwd), rel_name)


def resolve_project_dir_impl(cwd: str | None = None, env: Any = _MISSING) -> str:
    if env is _MISSING:
        env = os.environ.get("TDQ_PROJECT_DIR")
    if env:
        return str(env)
    start = os.path.abspath(cwd or os.getcwd())
    current, git_root, state_dir = start, None, None
    while True:
        if state_dir is None and os.path.isfile(state_path(current)):
            state_dir = current
        if git_root is None and os.path.exists(os.path.join(current, ".git")):
            git_root = current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return git_root or state_dir or start


def resolve_project_dir(cwd: str | None = None, env: Any = _MISSING) -> str:
    """Resolve state project root: TDQ_PROJECT_DIR > git root > dir holding state > cwd."""
    fn = _facade_attr("resolve_project_dir", resolve_project_dir)
    if fn is not resolve_project_dir:
        return fn(cwd=cwd, env=env) if env is not _MISSING else fn(cwd)
    return resolve_project_dir_impl(cwd=cwd, env=env)


def find_shadow_states_impl(root: str) -> list[str]:
    found: list[str] = []
    root = os.path.abspath(root)
    canonical_state = os.path.normpath(state_path(root))
    canonical_md = os.path.normpath(state_md_path(root))
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in PRUNE_DIRS]
        if not dirpath.endswith(os.path.join("docs", "tdq")):
            continue
        has_state = "state.json" in files
        if has_state:
            path = os.path.normpath(os.path.join(dirpath, "state.json"))
            if path != canonical_state:
                found.append(os.path.relpath(path, root))
        if "STATE.md" in files and not has_state:
            path = os.path.normpath(os.path.join(dirpath, "STATE.md"))
            if path != canonical_md or not os.path.isfile(canonical_state):
                found.append(os.path.relpath(path, root) + " (orphan mirror, no state.json)")
    return sorted(found)


def find_shadow_states(root: str) -> list[str]:
    """Detect stray state.json or orphan STATE.md outside project root."""
    fn = _facade_attr("find_shadow_states", find_shadow_states)
    return find_shadow_states_impl(root) if fn is find_shadow_states else fn(root)


def today_log_rel() -> str:
    """Today's working log path relative to project root with forward slashes."""
    return "docs/workinglog/" + datetime.now().strftime("%Y-%m-%d") + ".md"


def _nang_pha_da_go(phase: Any) -> Any:
    """Lift a removed phase back to its predecessor phase."""
    if phase in PHASE_DA_GO:
        thay = PHASE_DA_GO[phase]
        _warn(
            f"phase {phase} was removed from the workflow on 2026-09-01 — "
            f"this request is read as phase {thay}."
        )
        return thay
    return phase


def _heal_corrupt_state(path: str, heal: bool) -> None:
    if not heal:
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    broken = f"{path}.corrupt-{stamp}"
    try:
        os.replace(path, broken)
        _warn(
            f"state.json is corrupt → kept at {os.path.basename(broken)}; "
            "state rebuilt from defaults."
        )
    except OSError:
        _warn("state.json is corrupt and could not be renamed — using defaults.")


def _normalize_loaded_state(data: dict[str, Any], cwd: str) -> dict[str, Any]:
    state = default_state()
    state.update(data)
    for key, value in default_state().items():
        state.setdefault(key, value)
    state["schema_version"] = default_state()["schema_version"]
    if "scope_audit_warnings_count" in state:
        raw_wc = state.get("scope_audit_warnings_count")
        if isinstance(raw_wc, int) and not isinstance(raw_wc, bool) and raw_wc >= 0:
            state["scope_audit_warnings_count"] = raw_wc
        else:
            state.pop("scope_audit_warnings_count", None)
    raw_hist = state.get("phase_history")
    state["phase_history"] = [
        m for m in raw_hist if isinstance(m, dict) and m.get("phase") and m.get("at")
    ] if isinstance(raw_hist, list) else []
    state.pop("diagrams", None)
    state["phase"] = _nang_pha_da_go(state.get("phase"))
    state["p0_runtime"] = _normalize_p0_runtime(state.get("p0_runtime"))
    _normalize_p1_domain_fields(state, cwd=cwd)
    return state


def load_impl(cwd: str, heal: bool = True) -> dict[str, Any] | None:
    path = state_path(cwd)
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("state is not an object")
    except ValueError:
        _heal_corrupt_state(path, heal)
        return None
    return _normalize_loaded_state(data, cwd)


def load(cwd: str, heal: bool = True) -> dict[str, Any] | None:
    """Read state.json; returns None if missing or corrupt (preserving corrupt copy)."""
    fn = _facade_attr("load", load)
    if fn is not load:
        return fn(cwd, heal=heal) if not heal else fn(cwd)
    return load_impl(cwd, heal=heal)


def ghi_moc_phase(state: dict[str, Any], phase: str, at: str | None = None) -> bool:
    """Append a mark to `phase_history` when phase changes."""
    lich_su = state.setdefault("phase_history", [])
    if lich_su and lich_su[-1].get("phase") == phase:
        return False
    lich_su.append({"phase": phase, "at": at or now_iso()})
    return True


def _atomic_write_impl(path: str, text: str) -> None:
    import time as _time

    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tdq-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                _time.sleep(0.015 * (2 ** attempt))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _atomic_write(path: str, text: str) -> None:
    fn = _facade_attr("_atomic_write", _atomic_write)
    if fn is not _atomic_write:
        fn(path, text)
        return
    _atomic_write_impl(path, text)


def _load_p0_cfg(cwd: str) -> dict[str, Any]:
    try:
        import tdq_config

        cfg = tdq_config.load_config(cwd=cwd)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        return {}
    p0_cfg = cfg.get("p0") if isinstance(cfg, dict) else None
    return p0_cfg if isinstance(p0_cfg, dict) else {}


def _p0_lease_enabled(cwd: str) -> bool:
    val = _load_p0_cfg(cwd).get("lease_enabled")
    return val if isinstance(val, bool) else True


def _p0_breaker_enabled(cwd: str) -> bool:
    val = _load_p0_cfg(cwd).get("breaker_enabled")
    return val if isinstance(val, bool) else True


def _p0_breaker_threshold(cwd: str) -> int:
    raw = _load_p0_cfg(cwd).get("breaker_consecutive_failures", 3)
    if not isinstance(raw, bool) and isinstance(raw, int) and raw >= 1:
        return raw
    return 3


def _with_state_sidecar_lock(cwd: str, fn: Any) -> Any:
    """Run fn() under the state.json sidecar lock when lease_enabled is True."""
    if _p0_lease_enabled(cwd):
        import tdq_lease

        with tdq_lease.acquire_sidecar_lock(state_path(cwd)):
            return fn()
    return fn()


def _render_state_md_bridge(cwd: str, state: dict[str, Any]) -> str:
    fn = _facade_attr("render_state_md", None)
    if fn is None:
        import tdq_state_render

        fn = tdq_state_render.render_state_md
    return fn(cwd, state)


def _save_unlocked(
    cwd: str, state: dict[str, Any], expect_updated_at: Any = _MISSING
) -> dict[str, Any]:
    """Write state.json atomically and refresh STATE.md without acquiring lock."""
    if expect_updated_at is not _MISSING:
        on_disk = load(cwd, heal=False)
        if on_disk and on_disk.get("updated_at") != expect_updated_at:
            _warn(
                f"state was written by another process at {on_disk.get('updated_at')}"
                " — overwriting anyway, check if two sessions are running."
            )
    state["updated_at"] = now_iso()
    payload = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    _atomic_write(state_path(cwd), payload)
    try:
        _atomic_write(state_md_path(cwd), _render_state_md_bridge(cwd, state))
    except OSError as exc:
        _warn(f"could not write {STATE_MD_REL}: {exc.__class__.__name__}")
    return state


def save_impl(
    cwd: str, state: dict[str, Any], expect_updated_at: Any = _MISSING
) -> dict[str, Any]:
    return _with_state_sidecar_lock(
        cwd, lambda: _save_unlocked(cwd, state, expect_updated_at)
    )


def save(
    cwd: str, state: dict[str, Any], expect_updated_at: Any = _MISSING
) -> dict[str, Any]:
    """Atomically write state.json and regenerate STATE.md."""
    fn = _facade_attr("save", save)
    if fn is not save:
        return fn(cwd, state, expect_updated_at) if expect_updated_at is not _MISSING else fn(cwd, state)
    return save_impl(cwd, state, expect_updated_at)


def _dong_so_under_lock(cwd: str, tdq_timing: Any, state: dict[str, Any]) -> bool:
    slug, started_at = state.get("active_request"), state.get("started_at")
    if tdq_timing.da_dong_so(cwd, slug, started_at):
        return False
    so_lieu = tdq_timing.tong_hop(state, datetime.now().astimezone(), project_dir=cwd)
    return bool(so_lieu) and tdq_timing.dong_so(cwd, so_lieu)


def _dong_so_request_cu_impl(cwd: str) -> bool:
    cu = os.environ.get("TDQ_LOG")
    error_name = ""
    try:
        import tdq_timing

        state = load(cwd, heal=False)
        if not state or not state.get("active_request"):
            return False
        os.environ["TDQ_LOG"] = "0"
        timing_file = os.path.join(cwd, "docs", "tdq", "timing.jsonl")
        if _p0_lease_enabled(cwd):
            import tdq_lease

            with tdq_lease.acquire_sidecar_lock(timing_file):
                return _dong_so_under_lock(cwd, tdq_timing, state)
        return _dong_so_under_lock(cwd, tdq_timing, state)
    except Exception as exc:  # noqa: BLE001 — must not block init
        error_name = exc.__class__.__name__
    finally:
        if cu is None:
            os.environ.pop("TDQ_LOG", None)
        else:
            os.environ["TDQ_LOG"] = cu
    _warn(f"could not close the timing books of the old request: {error_name}")
    return False


def _dong_so_request_cu(cwd: str) -> bool:
    """Close the timing books of the open request into docs/tdq/timing.jsonl."""
    fn = _facade_attr("_dong_so_request_cu", _dong_so_request_cu)
    return _dong_so_request_cu_impl(cwd) if fn is _dong_so_request_cu else fn(cwd)


def _safe_failure_count(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        return 0
    return raw


def record_p0_failure(cwd: str, error_msg: str = "") -> dict[str, Any]:
    """Increment P0 consecutive failures and open breaker at threshold."""
    threshold = _p0_breaker_threshold(cwd)
    enabled = _p0_breaker_enabled(cwd)

    def _apply() -> dict[str, Any]:
        state = load(cwd) or default_state()
        p0_rt = _normalize_p0_runtime(state.get("p0_runtime"))
        breaker = p0_rt["breaker"]
        count = _safe_failure_count(breaker.get("consecutive_failures")) + 1
        breaker["consecutive_failures"] = count
        breaker["last_error"] = None if error_msg is None else str(error_msg)[:400]
        if enabled and count >= threshold:
            breaker["open"] = True
            breaker["opened_at"] = breaker.get("opened_at") or now_iso()
            _warn(f"P0 circuit breaker opened at {count} failure(s): {breaker['last_error']}")
        else:
            _info(f"P0 failure {count}/{threshold}: {breaker['last_error']}")
        state["p0_runtime"] = p0_rt
        _save_unlocked(cwd, state)
        return p0_rt

    return _with_state_sidecar_lock(cwd, _apply)


def _telemetry_row_matches_slug(row: dict[str, Any], active_slug: str | None) -> bool:
    raw = row.get("slug") or row.get("request_slug") or row.get("request")
    row_slug = raw.strip() if isinstance(raw, str) and raw.strip() else None
    active = active_slug.strip() if isinstance(active_slug, str) and active_slug.strip() else None
    if active and row_slug:
        return row_slug == active
    if active and row_slug is None:
        return True
    return not (active is None and row_slug is not None)


def _reset_telemetry_baseline(cwd: str, active_slug: str | None) -> None:
    """Archive matching rows from `.tdq-agent-telemetry.jsonl` so budget hard_stop clears."""
    tel_path = os.path.join(cwd, "docs", "tdq", ".tdq-agent-telemetry.jsonl")
    if not os.path.isfile(tel_path):
        return
    try:
        with open(tel_path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return
    kept, archived = _partition_telemetry_lines(lines, active_slug)
    if not archived:
        return
    arch_path = runtime_write_path(cwd, "agent-telemetry-reset.jsonl")
    try:
        os.makedirs(os.path.dirname(arch_path), exist_ok=True)
        with open(arch_path, "a", encoding="utf-8") as afh:
            afh.write("".join(ln + "\n" for ln in archived))
        _atomic_write(tel_path, "".join(ln + "\n" for ln in kept))
    except OSError as exc:
        _warn(f"could not reset agent telemetry baseline ({exc.__class__.__name__})")


def _partition_telemetry_lines(
    lines: list[str], active_slug: str | None
) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    archived: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            row = json.loads(stripped)
        except ValueError:
            kept.append(stripped)
            continue
        if isinstance(row, dict) and _telemetry_row_matches_slug(row, active_slug):
            archived.append(stripped)
        else:
            kept.append(stripped)
    return kept, archived


def reset_p0_breaker(cwd: str) -> dict[str, Any]:
    """Reset P0 breaker, clear budget.hard_stopped, and archive active telemetry rows."""

    def _apply() -> dict[str, Any]:
        state = load(cwd)
        if state is None:
            _reset_telemetry_baseline(cwd, None)
            return default_p0_runtime()
        p0_rt = _normalize_p0_runtime(state.get("p0_runtime"))
        defaults = default_p0_runtime()
        p0_rt["breaker"] = defaults["breaker"]
        p0_rt["budget"] = defaults["budget"]
        state["p0_runtime"] = p0_rt
        _reset_telemetry_baseline(cwd, state.get("active_request"))
        _save_unlocked(cwd, state)
        return p0_rt

    return _with_state_sidecar_lock(cwd, _apply)


def xoa_cay(path: str, bo_qua_loi: bool = False) -> bool:
    """Delete a directory tree including read-only files."""
    def _thu_lai(ham: Any, duong: str, _loi: Any) -> None:
        os.chmod(duong, stat.S_IWRITE)
        ham(duong)

    khoa = "onexc" if sys.version_info >= (3, 12) else "onerror"
    try:
        shutil.rmtree(path, **{khoa: _thu_lai})
    except OSError:
        if not bo_qua_loi:
            raise
    return not os.path.exists(path)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_noi_dung(path: str) -> str:
    """Hash spec/plan content from the first `## ` heading onward."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("## "):
            than = "".join(lines[i:])
            break
    else:
        than = "".join(lines)
    return hashlib.sha256(than.encode("utf-8")).hexdigest()


def _git_impl(cwd: str, *args: str) -> bytes | None:
    try:
        kw: dict[str, Any] = {"capture_output": True, "stdin": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        proc = subprocess.run(["git", "-C", cwd, *args], timeout=GIT_STATUS_TIMEOUT, **kw)
    except subprocess.TimeoutExpired:
        _warn(f"git {args[0]} took over {GIT_STATUS_TIMEOUT}s in {cwd} — skipping disk evidence")
        return None
    except (OSError, subprocess.SubprocessError) as exc:
        _warn(f"could not run git {args[0]} ({type(exc).__name__}) — skipping disk evidence")
        return None
    return proc.stdout if proc.returncode == 0 else None


_IN_FACADE_GIT = False


def _git(cwd: str, *args: str) -> bytes | None:
    """Return stdout bytes of a git command with explicit timeout, or None on error."""
    global _IN_FACADE_GIT
    if _IN_FACADE_GIT:
        return _git_impl(cwd, *args)
    fn = _facade_attr("_git", _git)
    if fn is _git:
        return _git_impl(cwd, *args)
    _IN_FACADE_GIT = True
    try:
        return fn(cwd, *args)
    finally:
        _IN_FACADE_GIT = False


def _read_git_head(cwd: str) -> str:
    out = _git(cwd, "rev-parse", "HEAD")
    return out.decode("utf-8", "replace").strip() if out else ""


def _read_gitdir_target(git_file: str, base_dir: str) -> str | None:
    try:
        with open(git_file, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read(1024)
    except OSError:
        return None
    for line in raw.splitlines():
        if line.lower().startswith("gitdir:"):
            target = line.split(":", 1)[1].strip()
            if not target:
                return None
            return target if os.path.isabs(target) else os.path.normpath(os.path.join(base_dir, target))
    return None


def _find_git_head(cwd: str, max_depth: int = 8) -> str | None:
    cur = os.path.abspath(cwd or os.getcwd())
    for _ in range(max_depth + 1):
        git_entry = os.path.join(cur, ".git")
        git_dir = None
        if os.path.isdir(git_entry):
            git_dir = git_entry
        elif os.path.isfile(git_entry):
            git_dir = _read_gitdir_target(git_entry, cur)
        if git_dir:
            head = os.path.join(git_dir, "HEAD")
            if os.path.isfile(head):
                return head
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _head_mtime_ns(head_path: str | None) -> int | None:
    if not head_path:
        return None
    try:
        return os.stat(head_path).st_mtime_ns
    except OSError:
        return None


def _load_repo_root_cache(cache_path: str) -> dict[str, Any]:
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _lookup_repo_root_cache(
    disk_cache: dict[str, Any], cwd_key: str, mtime_ns: int
) -> str | None:
    entry = disk_cache.get(cwd_key)
    if not isinstance(entry, dict) or entry.get("head_mtime_ns") != mtime_ns:
        return None
    cached_root = entry.get("root")
    if isinstance(cached_root, str) and cached_root and os.path.isdir(cached_root):
        return cached_root
    return None


def _acquire_cache_lock(lock_path: str) -> Any:
    try:
        lf = open(lock_path, "a+b")
        if os.name == "nt":
            import msvcrt

            lf.seek(0)
            try:
                msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                pass
        return lf
    except OSError:
        return None


def _release_cache_lock(lf: Any) -> None:
    if lf is None:
        return
    if os.name == "nt":
        import msvcrt

        try:
            lf.seek(0)
            msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    try:
        lf.close()
    except OSError:
        pass


def _save_repo_root_cache(
    cache_path: str, cache_data: dict[str, Any], cwd_key: str, root: str, head_mtime_ns: int
) -> None:
    lf = _acquire_cache_lock(cache_path + ".lock")
    try:
        fresh = _load_repo_root_cache(cache_path)
        updated = dict(cache_data) if isinstance(cache_data, dict) else {}
        updated.update(fresh)
        updated.pop(cwd_key, None)
        updated[cwd_key] = {"root": root, "head_mtime_ns": head_mtime_ns}
        if len(updated) > _REPO_ROOT_CACHE_MAX:
            keep_keys = list(updated.keys())[-_REPO_ROOT_CACHE_MAX:]
            updated = {key: updated[key] for key in keep_keys}
        _atomic_write(cache_path, json.dumps(updated, ensure_ascii=False))
    except OSError as exc:
        _warn(f"could not write repo root cache ({exc.__class__.__name__})")
    finally:
        _release_cache_lock(lf)


def repo_root_impl(cwd: str) -> str | None:
    if not cwd:
        return None
    abs_cwd = os.path.abspath(cwd)
    cache = _facade_attr("_ROOT_CACHE", _ROOT_CACHE)
    if abs_cwd in cache:
        return cache[abs_cwd]
    mtime_ns = _head_mtime_ns(_find_git_head(abs_cwd))
    cache_path = os.path.join(tempfile.gettempdir(), "tdq-repo-roots.json")
    disk_cache: dict[str, Any] = {}
    if mtime_ns is not None:
        disk_cache = _load_repo_root_cache(cache_path)
        cached_root = _lookup_repo_root_cache(disk_cache, abs_cwd, mtime_ns)
        if cached_root is not None:
            cache[abs_cwd] = cached_root
            return cached_root
    out = _git(cwd, "rev-parse", "--show-toplevel")
    root = out.decode("utf-8", "replace").strip() if out else None
    cache[abs_cwd] = root
    if root and mtime_ns is not None:
        _save_repo_root_cache(cache_path, disk_cache, abs_cwd, root, mtime_ns)
    return root


def repo_root(cwd: str) -> str | None:
    """Return git repo root for cwd (cached by .git/HEAD mtime_ns), else None."""
    fn = _facade_attr("repo_root", repo_root)
    return repo_root_impl(cwd) if fn is repo_root else fn(cwd)


def _untracked_mark(path: str, budget: int) -> tuple[str | None, int]:
    if not os.path.isfile(path):
        return None, 0
    max_bytes = _facade_attr("UNTRACKED_HASH_MAX_BYTES", UNTRACKED_HASH_MAX_BYTES)
    try:
        st = os.stat(path)
        if st.st_size <= max_bytes and st.st_size <= budget:
            return sha256_file(path), st.st_size
        return f"{st.st_size}:{st.st_mtime_ns}", 0
    except OSError:
        return None, 0


def _has_tracked_git_changes(status: bytes) -> bool:
    return any(line.strip() and not line.startswith(b"?? ") for line in status.splitlines())


def _hash_untracked_files(h: Any, status: bytes, root: str) -> None:
    budget = UNTRACKED_HASH_BUDGET
    seen = 0
    cap = _facade_attr("UNTRACKED_STAT_CAP", UNTRACKED_STAT_CAP)
    for line in status.decode("utf-8", "replace").splitlines():
        if not line.startswith("?? "):
            continue
        seen += 1
        if seen > cap:
            break
        rel = line[3:].strip().strip('"')
        mark, used = _untracked_mark(os.path.join(root, rel), budget)
        budget -= used
        if mark is not None:
            h.update(f"\0{rel}:{mark}".encode())


def _git_status_and_diff_sha256(
    cwd: str, excludes: tuple[str, ...], status: bytes | None = None
) -> str | None:
    if status is None:
        status = _git(cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *excludes)
    if status is None:
        return None
    diff = (
        _git(cwd, "diff", "HEAD", "--", ":(top)", *excludes) or b""
        if _has_tracked_git_changes(status)
        else b""
    )
    h = hashlib.sha256(status + b"\0" + diff)
    _hash_untracked_files(h, status, repo_root(cwd) or cwd)
    return h.hexdigest()


def repo_status_digest(cwd: str, status: bytes | None = None) -> str | None:
    """Fingerprint repo working state excluding workflow bookkeeping."""
    return _git_status_and_diff_sha256(cwd, _EXCLUDE, status=status)


def _is_excluded_diff_rel(rel: str) -> bool:
    norm = rel.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm in ("docs/tdq", "docs/workinglog") or norm.startswith(("docs/tdq/", "docs/workinglog/"))


def _unquote_git_path(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        return s[1:-1].replace("\\\\", "\\").replace('\\"', '"')
    return s


def _parse_porcelain_filtered(raw: bytes) -> tuple[list[str], list[str]]:
    kept, untracked = [], []
    for line in raw.decode("utf-8", "replace").splitlines():
        if len(line) < 4:
            continue
        xy, body = line[:2], line[3:]
        if xy[:1] in ("R", "C") and " -> " in body:
            old_p, new_p = body.split(" -> ", 1)
            excl = _is_excluded_diff_rel(_unquote_git_path(old_p)) and _is_excluded_diff_rel(_unquote_git_path(new_p))
        else:
            excl = _is_excluded_diff_rel(_unquote_git_path(body))
        if excl:
            continue
        kept.append(line)
        if xy == "??":
            untracked.append(_unquote_git_path(body).replace("\\", "/"))
    kept.sort()
    return kept, sorted(set(untracked))


def _hash_untracked_canonical(h: Any, cwd: str, rel: str) -> None:
    h.update(rel.encode("utf-8") + b"\0")
    full = os.path.join(cwd, rel)
    if os.path.islink(full):
        h.update(b"SYMLINK\0")
        return
    try:
        with open(full, "rb") as f:
            data = f.read()
        h.update(f"{len(data)}\0".encode("utf-8") + data + b"\0")
    except OSError:
        h.update(b"UNREADABLE\0")


def worktree_diff_sha256(cwd: str) -> str:
    """Hash git status + diff + untracked files matching Rust `compute_worktree_diff_sha256`."""
    if not os.path.exists(os.path.join(cwd, ".git")):
        return ""
    status_raw = _git(cwd, "-c", "core.quotePath=false", "status", "--porcelain", "-uall")
    if status_raw is None:
        return ""
    kept, untracked = _parse_porcelain_filtered(status_raw)
    h = hashlib.sha256()
    h.update(b"STATUS\0" + "\n".join(kept).encode("utf-8") + b"\0DIFF\0")
    ex = (":(exclude)docs/tdq/", ":(exclude)docs/workinglog/")
    has_head = bool((_git(cwd, "rev-parse", "HEAD") or b"").strip())
    if has_head:
        diff_b = _git(cwd, "-c", "core.quotePath=false", "diff", "HEAD", "--", ".", *ex)
        if diff_b is None:
            return ""
        h.update(diff_b)
    else:
        staged = _git(cwd, "-c", "core.quotePath=false", "diff", "--cached", "--", ".", *ex) or b""
        unstaged = _git(cwd, "-c", "core.quotePath=false", "diff", "--", ".", *ex) or b""
        h.update(staged + b"\0" + unstaged)
    h.update(b"\0UNTRACKED\0")
    for rel in untracked:
        _hash_untracked_canonical(h, cwd, rel)
    return h.hexdigest()


def repo_status_paths(cwd: str, limit: int = 400, status: bytes | None = None) -> list[str]:
    """Return paths differing from HEAD outside bookkeeping dirs."""
    out = status if status is not None else _git(
        cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *_EXCLUDE
    )
    if out is None:
        return []
    paths: list[str] = []
    for line in out.decode("utf-8", "replace").splitlines():
        if len(line) > 3:
            path = line[3:].strip().strip('"')
            paths.append(path.split(" -> ")[-1])
        if len(paths) >= limit:
            break
    return paths


def turn_log_append(cwd: str, kind: str, session: str | None = None, **fields: Any) -> dict[str, Any]:
    """Append one event to the turn log under sidecar lock."""
    row: dict[str, Any] = {"ts": now_iso(), "session": session or "", "kind": kind}
    row.update(fields)
    path = turn_log_path(cwd)
    line = json.dumps(row, ensure_ascii=False) + "\n"
    try:
        import tdq_lease

        os.makedirs(os.path.dirname(path), exist_ok=True)
        with tdq_lease.acquire_sidecar_lock(path):
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
    except OSError:
        pass
    return row


def _row_age_ok(row: dict[str, Any]) -> bool:
    try:
        ts = datetime.fromisoformat(row.get("ts", ""))
    except (ValueError, TypeError):
        return False
    if ts.tzinfo is None:
        ts = ts.astimezone()
    return (datetime.now(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds() <= TURN_STALE_SECONDS


def turn_log_read(cwd: str, session: str | None = None) -> list[dict[str, Any]]:
    """Read events of the current session, skipping rows older than 6 hours."""
    rows: list[dict[str, Any]] = []
    try:
        with open(turn_log_path(cwd), "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                if session is not None and row.get("session") != session:
                    continue
                if _row_age_ok(row):
                    rows.append(row)
    except OSError:
        return []
    return rows


def turn_log_clear(cwd: str, session: str) -> None:
    """Drop this session's rows at turn start while preserving other sessions."""
    path = turn_log_path(cwd)
    try:
        with open(path, "r", encoding="utf-8") as f:
            kept: list[str] = []
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except ValueError:
                    continue
                if isinstance(row, dict) and (row.get("session") == session or not _row_age_ok(row)):
                    continue
                kept.append(line if line.endswith("\n") else line + "\n")
    except OSError:
        return
    try:
        _atomic_write(path, "".join(kept))
    except OSError:
        pass


def prompt_context_last(cwd: str, session: str) -> Any:
    """Return last printed prompt digest for session, or None."""
    try:
        with open(prompt_context_path(cwd), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("session") != session:
        return None
    return data.get("digest")


def prompt_context_save(cwd: str, session: str, digest: str) -> None:
    """Store the printed prompt digest across turns."""
    path = prompt_context_path(cwd)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _atomic_write(path, json.dumps({"session": session, "digest": digest}, ensure_ascii=False))
    except OSError:
        pass
