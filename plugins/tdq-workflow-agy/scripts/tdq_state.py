#!/usr/bin/env python3
"""State helper for the TDQ workflow plugin (stdlib only).

Machine-read state: <project>/docs/tdq/state.json — EVERY change must go through
this module. The mirror humans and models read: <project>/docs/tdq/STATE.md,
regenerated after every write (never hand-edited).

Principles since 0.3.0:
- Never exit != 0 because of STATE (corrupt state, bad enum, missing request...).
  Only a bad COMMAND SYNTAX exits 2. State must never become a dead end.
- `next` is the single source answering "where am I, what comes next" — hooks call
  that same function instead of copying its words into a second place.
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
from typing import NoReturn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Import order matters: `utf8_io` first, because everything below it prints Vietnamese and a
# Windows console defaults to cp1252. It carries no import of its own from this package, so
# there is no cycle.
import utf8_io  # noqa: E402,F401 — imported for its side effect: stdout/stderr become UTF-8
import tdq_rust_cli  # noqa: E402
import tdq_ten_lenh  # noqa: E402

STATE_REL = os.path.join("docs", "tdq", "state.json")
STATE_MD_REL = os.path.join("docs", "tdq", "STATE.md")
TURN_LOG_REL = os.path.join("docs", "tdq", ".tdq-turn.jsonl")

APPROVE_TARGETS = ("spec", "plan", "quick")
VALID_MODES = ("main", "subagent", "codex")
BY_MAX = 200
VALID_LANES = {"quick", "full", None}

# READER-FACING labels. The machine identifiers stay "quick"/"full" — two separate
# layers so the wording can change without migrating live state or touching tests
# that pin the identifiers.
LANE_LABELS = {
    "quick": "express mode",
    "full": "deep mode",
}

# TYPED aliases -> machine identifier. The old words (quick/full) keep working so
# existing users are not broken. Keys are lowercase, already stripped of accents
# and spaces by normalize_lane. Vietnamese spellings stay on purpose: they are what
# a Vietnamese user types, not text this tool prints.
LANE_ALIASES = {
    "quick": "quick", "nhanh": "quick", "express": "quick",
    "full": "full", "deep": "full",
    "chuyen-sau": "full", "chuyensau": "full", "chuyên sâu": "full",  # i18n-allow
    "chuyen sau": "full", "chuyên-sâu": "full",  # i18n-allow
}
# Mode uses the same two layers as lane: the machine identifiers stay "main"/
# "subagent", so old state, old plans (the `Mode thực thi:` line) and tests that  # i18n-allow
# pin those names need no migration.
MODE_LABELS = {
    "main": "inline implement",
    "subagent": "sub-agent implement",
    "codex": "codex implement",
}

# TYPED aliases -> machine identifier. Old names keep working; the newer ones are
# accepted with a hyphen, with a space and with the "implement" tail, because that
# is the wording the user reads at the mode gate.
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
    "build": "build",
    "code": "build",
    "dev": "build",
    "feature": "build",
    "investigate": "investigate",
    "research": "investigate",
    "analysis": "investigate",
    "audit": "investigate",
    "debug-rca": "investigate",
    "rca": "investigate",
    "report": "investigate",
    "phan-tich": "investigate",
    "dieu-tra": "investigate",
    "nghien-cuu": "investigate",
}

# Phase `diagram` was removed from the workflow on 2026-09-01. A state written
# before that day may still carry it; `load` lifts such a phase back to the one
# it came from instead of failing, so an old session stays usable.
PHASE_DA_GO = {"diagram": "spec"}

# Every door the removed diagram phase used to open answers with this one line.
# A bare "unknown command" would read as a typo; the caller needs to learn that
# the phase itself is gone, not that they mistyped it.
LOI_SO_DO_DA_GO = ("The diagram phase was removed from the workflow on "
                   "2026-09-01 — there is no diagram to register or approve "
                   "any more; go straight from spec to plan.")

USAGE = ("Usage: tdq_state.py next [--brief] | get [key] | "
         "init <slug> [nhanh|express|quick — express mode | chuyen-sau|deep|full — "  # i18n-allow
         "deep mode] [--phase analyze|idle] [--kind build|investigate] [--lang <code>] [--bo-qua-lsp \"<user's reason>\"] | "
         "set k=v ... [--no-ask-reason prd|deterministic|followup] | approve <spec|plan|quick (aliases: nhanh|express)> "  # i18n-allow
         "[--mode main|subagent|codex] "
         "[--by \"<user sentence>\"] [--expected-sha <sha256>] [--strict] "
         "[--bo-qua-do \"<user's reason>\"] [--no-ask-reason prd|deterministic|followup] [--exclude-op <k1,k2>] [--no-preapprove] | "
         "escalate-to-build --by \"<user words>\" [--inline-fix] [--json] | "
         "pause --loai mat-truy-cap|pha-huy|dau-vao-user|tran-qc --ly-do \"<why>\" | resume | "
         "eval-enable --by \"<user words>\" | "
         "lech add --q Qn --nguong \"<..>\" --do \"<..>\" --chon \"<..>\" --ly-do \"<..>\" | "
         "lech list [--json] | lech duyet|bac <id> --by \"<user sentence>\" | "
         "reset-breaker [--json] | "
         "reset | phases-doc | modes [--json]")

EXIT_SYNTAX = 2


# ------------------------------------------------------------------ slug
#
# Two formats live side by side: the OLD slug carries only a date (269 documents
# are already named that way and the user chose to keep them), the NEW slug adds
# hour and minute. Reading accepts both; writing a new one requires the time —
# that check sits in the `init` branch of `cli()`.
SLUG_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$")
SLUG_FORMULA = "YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>"


def parse_slug(slug):
    """Split a slug into (date, HHMM or None, text part). No match → None.

    Four digits at the head of the text part count as a time only when it is a
    REAL time (00:00–23:59); `2026-08-15-9999-viec` stays an old slug whose text
    part is `9999-viec`.
    """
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


# Language of the documents this request writes (spec/plan/qc/report and the
# conversation with the user). Rules and machine-printed strings are always
# English; only the documents follow this field. Declared once at
# `init --lang <code>` and constant for the whole request. Missing → "vi".
DEFAULT_DOC_LANG = "vi"
DOC_LANG_RE = re.compile(r"^[a-z]{2,3}(-[a-z]{2,8})*$")


def normalize_doc_lang(raw):
    """Return the normalised language code, or None when it is not a valid code.

    Accepts short BCP 47 codes: `vi`, `en`, `ja`, `pt-br`. Free-form names
    ("Vietnamese", "English") are refused — this field is a machine code, not a
    label.
    """
    if not isinstance(raw, str):
        return None
    ma = raw.strip().lower()
    return ma if DOC_LANG_RE.match(ma) else None


VALID_MUC_GAT = ("lite", "full", "ultra", "off")
MUC_GAT_MAC_DINH = "full"


def normalize_muc_gat(raw):
    """Normalize lean intensity; missing or invalid values default to `full`.

    Fail closed: an empty key, invalid type or None cannot disable the law.
    Explicit valid levels, including `off`, remain unchanged; see the intensity
    table in skills/tdq-deep/SKILL.md.
    """
    if not isinstance(raw, str):
        return MUC_GAT_MAC_DINH
    muc = raw.strip().lower()
    return muc if muc in VALID_MUC_GAT else MUC_GAT_MAC_DINH


def muc_gat_hieu_luc(state):
    """Read lean intensity from state; absent state or key defaults to `full`."""
    return normalize_muc_gat((state or {}).get("muc_gat"))


# Request QC level (2026-09-23). Shares vocabulary with `muc_gat`, while remaining a
# separate key: `muc_gat` filters lean rules during implement, and `muc_qc` governs how
# many checks run during `qc` (see skills/tdq-qc-report/references/qc.md).
VALID_MUC_QC = ("lite", "full", "ultra", "off")
MUC_QC_MAC_DINH = "full"


def normalize_muc_qc(raw):
    """Normalize QC level; any invalid value fails closed to `full`.

    `off` is accepted only when explicitly set by the user (`set muc_qc=off`).
    """
    if not isinstance(raw, str):
        return MUC_QC_MAC_DINH
    muc = raw.strip().lower()
    return muc if muc in VALID_MUC_QC else MUC_QC_MAC_DINH


def muc_qc_hieu_luc(state):
    """Effective QC level read from state (None or missing key -> `full`)."""
    return normalize_muc_qc((state or {}).get("muc_qc"))


def normalize_work_kind(raw, warn=True):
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


def work_kind_hieu_luc(state, warn=True):
    """Read effective work_kind from state; absent key or None defaults silently to `build`."""
    if not isinstance(state, dict):
        return WORK_KIND_MAC_DINH
    raw = state.get("work_kind")
    if raw is None:
        return WORK_KIND_MAC_DINH
    return normalize_work_kind(raw, warn=warn)


def default_p0_runtime():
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


def _merge_defaults_dict(raw, defaults):
    """Return a dict preserving unknown keys and filling missing defaults."""
    out = dict(defaults)
    if isinstance(raw, dict):
        out.update(raw)
    for key, val in defaults.items():
        if out.get(key) is None and val is not None:
            out[key] = val
    return out


def _normalize_p0_runtime(raw):
    """Non-destructively backfill p0_runtime and its nested sections."""
    defaults = default_p0_runtime()
    if not isinstance(raw, dict):
        return defaults
    out = dict(raw)
    out["breaker"] = _merge_defaults_dict(raw.get("breaker"), defaults["breaker"])
    out["budget"] = _merge_defaults_dict(raw.get("budget"), defaults["budget"])
    return out


def _normalize_secondary_lenses(raw):
    """Normalize secondary_lenses into a deduped list of up to 2 non-empty strings."""
    if raw is None:
        return []
    items = raw.split(",") if isinstance(raw, str) else (list(raw) if isinstance(raw, list) else None)
    if items is None:
        return []
    out = []
    for item in items:
        if not isinstance(item, str):
            continue
        cleaned = item.strip()
        if cleaned and cleaned not in out:
            out.append(cleaned)
        if len(out) >= 2:
            break
    return out


def _opt_trimmed_str(val):
    """Return stripped non-empty string or None."""
    return val.strip() or None if isinstance(val, str) else None


def _normalize_p1_domain_fields(state):
    """Non-destructively normalize optional domain, persona, and lens fields."""
    if isinstance(state.get("downgrade_locked"), (bool, int)):
        state["downgrade_locked"] = bool(state["downgrade_locked"])
    else:
        state["downgrade_locked"] = False
    for key in ("domain_id", "active_persona", "origin_domain_id", "domain_source"):
        state[key] = _opt_trimmed_str(state.get(key))
    state["secondary_lenses"] = _normalize_secondary_lenses(state.get("secondary_lenses"))
    raw_hist = state.get("persona_history")
    state["persona_history"] = [
        item for item in raw_hist if isinstance(item, dict) and item.get("persona")
    ] if isinstance(raw_hist, list) else []


# Schema v6 default state dictionary:
# - active_request / previous_request / work_kind / lane / phase / brief_file
# - Axis-2 lenses: domain_id, active_persona, secondary_lenses, origin_domain_id,
#   domain_source, persona_history, downgrade_locked, escalated_from_investigate
# - Approvals & bypasses: spec_*, plan_*, quick_*, archify_bo_qua, lsp_bo_qua
# - Execution & deviations: implement_mode, implement_pause, lech_spec, muc_gat, muc_qc
# - Lifecycle & runtime: loai_request, nhanh_goc, nhanh_request, eval_*, phase_history, p0_runtime
def default_state():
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


def state_path(cwd):
    return os.path.join(cwd, STATE_REL)


def state_md_path(cwd):
    return os.path.join(cwd, STATE_MD_REL)


def turn_log_path(cwd):
    return os.path.join(cwd, TURN_LOG_REL)


_MISSING = object()
PRUNE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
              ".next", "target", ".pytest_cache", ".idea", ".claude", ".gemini", ".agents", ".tdq-worktrees"}


# ---------------------------------------------------------------- log service

def log_enabled():
    return os.environ.get("TDQ_LOG", "1") != "0"


def _warn(msg):
    """Warning on stderr with a timestamp (spec §4.1). Off with TDQ_LOG=0.

    Never logs file contents or sensitive values — only paths and field names.
    """
    if log_enabled():
        print(f"[{now_iso()}] ⚠️ {msg}", file=sys.stderr)


def _info(msg):
    if log_enabled():
        print(f"[{now_iso()}] ℹ️ {msg}", file=sys.stderr)


def _fail(msg: str) -> NoReturn:
    """Only for a BAD COMMAND SYNTAX — exit 2 (spec §2.9.4)."""
    print(msg, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    sys.exit(EXIT_SYNTAX)


# ------------------------------------------------------------- project root

def resolve_project_dir(cwd=None, env=_MISSING):
    """State project root: TDQ_PROJECT_DIR > git root > a dir holding state > cwd.

    Running the CLI from a subdirectory without resolving would create a 'shadow
    state' right there; the hook (cwd = repo root) would write in one place while
    the model reads another.
    """
    if env is _MISSING:
        env = os.environ.get("TDQ_PROJECT_DIR")
    if env:
        return env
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
    # the git root wins: a state accidentally created in a subdirectory must not
    # be allowed to take over
    return git_root or state_dir or start


def find_shadow_states(root):
    """Misplaced state/mirror: state.json outside root, or an orphan STATE.md (S6)."""
    found = []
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


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ------------------------------------------------------------------ load/save

def load(cwd, heal=True):
    """Read the state. Returns None when the file does not exist yet.

    Corrupt file (S2): renamed to state.json.corrupt-<ts>, warned about, None
    returned — the next command rebuilds a clean state. Old data is NEVER deleted.
    Unknown keys are kept (S3); missing keys are filled in from default_state().
    """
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
        if heal:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            broken = f"{path}.corrupt-{stamp}"
            try:
                os.replace(path, broken)
                _warn(f"state.json is corrupt → kept at {os.path.basename(broken)}; "
                      "state rebuilt from defaults.")
            except OSError:
                _warn("state.json is corrupt and could not be renamed — using defaults.")
        return None
    state = default_state()
    state.update(data)              # unknown keys are kept as they are (S3)
    for key, value in default_state().items():
        state.setdefault(key, value)
    state["schema_version"] = default_state()["schema_version"]
    # An older state may carry a phase_history of the wrong type (or junk marks).
    # Healed here so no downstream script has to defend itself.
    state["phase_history"] = [m for m in state["phase_history"]
                              if isinstance(m, dict) and m.get("phase") and m.get("at")] \
        if isinstance(state.get("phase_history"), list) else []
    # Key of the removed diagram phase: dropped in silence, so the next `save`
    # writes a state without it and nothing downstream ever reads it again.
    state.pop("diagrams", None)
    state["phase"] = _nang_pha_da_go(state.get("phase"))
    state["p0_runtime"] = _normalize_p0_runtime(state.get("p0_runtime"))
    _normalize_p1_domain_fields(state)
    return state


def _nang_pha_da_go(phase):
    """Lift a phase that no longer exists back onto the phase it came from.

    A request left mid-flight while phase `diagram` was still part of the
    workflow would otherwise sit on a phase no gate accepts — every `set` would
    refuse it and the request would have no legal move left. Warn, then hand
    back the predecessor phase so the run continues where the user left it.
    """
    if phase in PHASE_DA_GO:
        thay = PHASE_DA_GO[phase]
        _warn(f"phase {phase} was removed from the workflow on 2026-09-01 — "
              f"this request is read as phase {thay}.")
        return thay
    return phase


def _dong_so_request_cu(cwd):
    """Close the timing books of the open request into docs/tdq/timing.jsonl.

    The import is LATE on purpose: `tdq_timing` imports this module back, so a
    top-of-file import would be circular. This function only runs inside `cli()`,
    by which time the module is fully loaded.
    A failed close must never block `init` — at worst one statistics line is lost.
    """
    cu = os.environ.get("TDQ_LOG")
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import tdq_timing
        state = load(cwd, heal=False)
        if not state or not state.get("active_request"):
            return False
        # Silence the timing layer for this call only: a clean stderr on `init` is
        # a contract a test guards (init over a finished request must stay quiet).
        # For the details, call `tdq_timing.py close` directly.
        os.environ["TDQ_LOG"] = "0"
        so_lieu = tdq_timing.tong_hop(state, datetime.now().astimezone(),
                                      project_dir=cwd)
        return bool(so_lieu) and tdq_timing.dong_so(cwd, so_lieu)
    except Exception as exc:                     # noqa: BLE001 — must not block init
        error_name = exc.__class__.__name__
    finally:
        if cu is None:
            os.environ.pop("TDQ_LOG", None)
        else:
            os.environ["TDQ_LOG"] = cu
    # Report failure after restoring the caller's logging preference.
    _warn(f"could not close the timing books of the old request: {error_name}")
    return False


def ghi_moc_phase(state, phase, at=None):
    """Append a mark to `phase_history` when the phase REALLY changes. True if written.

    Setting the phase already in force is skipped: a 0-second mark only dirties
    the timing table.
    """
    lich_su = state.setdefault("phase_history", [])
    if lich_su and lich_su[-1].get("phase") == phase:
        return False
    lich_su.append({"phase": phase, "at": at or now_iso()})
    return True


def _atomic_write(path, text):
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


def _p0_lease_enabled(cwd):
    """Return whether sidecar locking for state saves is enabled in p0 config."""
    try:
        import tdq_config

        cfg = tdq_config.load_config(cwd=cwd)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        return True
    p0_cfg = cfg.get("p0") if isinstance(cfg, dict) else None
    if isinstance(p0_cfg, dict) and isinstance(p0_cfg.get("lease_enabled"), bool):
        return p0_cfg["lease_enabled"]
    return True


def _p0_breaker_threshold(cwd):
    """Return consecutive failure threshold for the P0 circuit breaker."""
    try:
        import tdq_config

        cfg = tdq_config.load_config(cwd=cwd)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        return 3
    p0_cfg = cfg.get("p0") if isinstance(cfg, dict) else None
    if isinstance(p0_cfg, dict):
        raw = p0_cfg.get("breaker_consecutive_failures", 3)
        if not isinstance(raw, bool) and isinstance(raw, int) and raw >= 1:
            return raw
    return 3


def _with_state_sidecar_lock(cwd, fn):
    """Run fn() under the state.json sidecar lock when lease_enabled is True."""
    if _p0_lease_enabled(cwd):
        import tdq_lease

        with tdq_lease.acquire_sidecar_lock(state_path(cwd)):
            return fn()
    return fn()


def _save_unlocked(cwd, state, expect_updated_at=_MISSING):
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
        _atomic_write(state_md_path(cwd), render_state_md(cwd, state))
    except OSError as exc:  # a broken mirror must not block work
        _warn(f"could not write {STATE_MD_REL}: {exc.__class__.__name__}")
    return state


def save(cwd, state, expect_updated_at=_MISSING):
    """Atomically write state.json + regenerate STATE.md (S1, the mirror).

    expect_updated_at: the `updated_at` value seen at read time. If the disk now
    differs -> another session has just written: warn but STILL write (S7).
    """
    return _with_state_sidecar_lock(
        cwd, lambda: _save_unlocked(cwd, state, expect_updated_at)
    )


def _safe_failure_count(raw):
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        return 0
    return raw


def record_p0_failure(cwd, error_msg=""):
    """Increment P0 consecutive failures and open breaker at threshold."""
    threshold = _p0_breaker_threshold(cwd)

    def _apply():
        state = load(cwd) or default_state()
        p0_rt = _normalize_p0_runtime(state.get("p0_runtime"))
        breaker = p0_rt["breaker"]
        count = _safe_failure_count(breaker.get("consecutive_failures")) + 1
        breaker["consecutive_failures"] = count
        breaker["last_error"] = None if error_msg is None else str(error_msg)[:400]
        if count >= threshold:
            breaker["open"] = True
            breaker["opened_at"] = breaker.get("opened_at") or now_iso()
            _warn(
                f"P0 circuit breaker opened at {count} failure(s): "
                f"{breaker['last_error']}"
            )
        else:
            _info(f"P0 failure {count}/{threshold}: {breaker['last_error']}")
        state["p0_runtime"] = p0_rt
        _save_unlocked(cwd, state)
        return p0_rt

    return _with_state_sidecar_lock(cwd, _apply)


def reset_p0_breaker(cwd):
    """Reset P0 breaker to closed and clear budget.hard_stopped atomically."""

    def _apply():
        state = load(cwd)
        if state is None:
            return default_p0_runtime()
        p0_rt = _normalize_p0_runtime(state.get("p0_runtime"))
        p0_rt["breaker"] = default_p0_runtime()["breaker"]
        p0_rt["budget"]["hard_stopped"] = False
        state["p0_runtime"] = p0_rt
        _save_unlocked(cwd, state)
        return p0_rt

    return _with_state_sidecar_lock(cwd, _apply)


def xoa_cay(path, bo_qua_loi=False):
    """Delete a directory tree, read-only files included. Returns True when it is gone.

    `shutil.rmtree` cannot remove a read-only file on Windows: `os.unlink` raises
    PermissionError (WinError 5). Git marks every object in `.git/objects` read-only, so any
    tree holding a clone — an export bundle, a worktree, an eval session — refuses to go.
    Measured: `claude_export build` over its own previous bundle died there, and the callers
    using `ignore_errors=True` were quietly WORSE, reporting success while leaving the tree
    behind for the next run to trip over.

    The retry clears the read-only bit and tries once more, which is the documented fix and
    the reason `onexc` exists.
    """
    def _thu_lai(ham, duong, _loi):
        os.chmod(duong, stat.S_IWRITE)
        ham(duong)

    # `onexc` only exists from Python 3.12; `onerror` is the name every older version knows and
    # it still works in 3.12+ (deprecated, not removed). This module supports Python < 3.12 too.
    khoa = "onexc" if sys.version_info >= (3, 12) else "onerror"
    try:
        shutil.rmtree(path, **{khoa: _thu_lai})
    except OSError:
        if not bo_qua_loi:
            raise
    return not os.path.exists(path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_noi_dung(path):
    """Hash the CONTENT part of a spec/plan: from the first `##` heading onward.

    Why not the whole file: the head of the file is the workflow's own bookkeeping
    (date, version, status, path to the brief). Hashing all of it turns every
    bookkeeping write into "the document changed after approval" and the approval
    gate complains for a harmless reason — measured in 2 of 7 cases in
    `docs/tdq/reports/2026-08-18-2050-spec-doi-sau-khi-duyet.md`. A gate that cries
    wolf often enough is no longer heard when it is right.

    No `##` heading at all → the boundary cannot be inferred, hash the whole file.
    """
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("## "):
            than = "".join(lines[i:])
            break
    else:
        than = "".join(lines)
    return hashlib.sha256(than.encode("utf-8")).hexdigest()


def _is_qc_round_heading(line):
    """Return True when a non-fenced `## ` heading begins a `QC vòng N` / `QC round N` section."""  # i18n-allow
    if not line.startswith("## "):
        return False
    low = line[3:].lstrip().lower()
    if not low.startswith("qc"):
        return False
    after_qc = low[2:]
    if not after_qc[:1].isspace():
        return False
    after_sp = after_qc.lstrip()
    for kw in ("vòng", "vong", "round"):  # i18n-allow
        if after_sp.startswith(kw) and after_sp[len(kw):len(kw) + 1].isspace():
            tail = after_sp[len(kw):].lstrip()
            digits = len(tail) - len(tail.lstrip("0123456789"))
            if digits > 0:
                nxt = tail[digits:digits + 1]
                return not nxt or not nxt.isalnum()
    return False


def _normalize_plan_checkbox_line(line):
    """Replace `- [ ]`/`[~]`/`[x]`/`[>]` status marks outside fences with `[.]`."""
    trimmed = line.lstrip(" \t")
    indent = line[:len(line) - len(trimmed)]
    if not (trimmed.startswith("- ") or trimmed.startswith("* ")):
        return line
    bullet, after_ws = trimmed[:2], trimmed[2:].lstrip(" \t")
    if (len(after_ws) >= 3 and after_ws[0] == "[" and after_ws[1] in " ~xX>"
            and after_ws[2] == "]" and (len(after_ws) == 3 or after_ws[3] in " \t")):
        return f"{indent}{bullet}[.]{after_ws[3:]}"
    return line


def _collapse_canonical_lines(kept):
    """Collapse redundant non-fenced blank lines and strip trailing blanks."""
    out, prev_blank = [], False
    for line, in_fence in kept:
        if not in_fence and not line.strip():
            if out and not prev_blank:
                out.append("")
            prev_blank = True
            continue
        prev_blank = False
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return ("\n".join(out) + "\n") if out else ""


def _flush_qc_round_buf(qc_buf, non_qc_ids, kept):
    """Discard `## QC vòng N` block only if it introduces no non-QC or colliding task IDs."""  # i18n-allow
    lower_non_qc = {x.lower() for x in non_qc_ids}
    has_shadow = any(
        tid is not None and (not tid.lower().startswith("qc") or tid.lower() in lower_non_qc)
        for _body, _raw, tid in qc_buf
    )
    if has_shadow:
        for body, raw_flag, _tid in qc_buf:
            kept.append((body, raw_flag))
    qc_buf.clear()


def canonical_plan_sha256_text(raw):
    """Compute canonical plan SHA-256 normalizing checkboxes and stripping safe trailing `## QC vòng N` sections."""  # i18n-allow
    norm = raw.replace("\r\n", "\n").replace("\r", "\n")
    if not norm:
        return hashlib.sha256(b"").hexdigest()
    lines = (norm[:-1] if norm.endswith("\n") else norm).split("\n")
    start = next((idx for idx, ln in enumerate(lines) if ln.startswith("## ")), 0)
    kept, qc_buf, non_qc_ids = [], [], []
    fence, in_qc, seen_main_task = None, False, False
    for line in lines[start:]:
        next_fence, in_fence = _step_fence(fence, line)
        toggled = next_fence != fence
        fence = next_fence
        plain = not (in_fence or toggled)
        if plain and line.startswith("## "):
            if in_qc:
                _flush_qc_round_buf(qc_buf, non_qc_ids, kept)
            in_qc = seen_main_task and _is_qc_round_heading(line)
        body = _normalize_plan_checkbox_line(line) if plain else line
        m_task = _TASK_LINE.match(line) if plain else None
        tid = m_task.group(2) if m_task else None
        if in_qc:
            qc_buf.append((body, not plain, tid))
            continue
        if tid:
            seen_main_task = True
            non_qc_ids.append(tid)
        kept.append((body, not plain))
    _flush_qc_round_buf(qc_buf, non_qc_ids, kept)
    canonical = _collapse_canonical_lines(kept)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def canonical_plan_sha256(path):
    """Compute canonical plan SHA-256 from a plan file on disk."""
    with open(path, encoding="utf-8") as f:
        return canonical_plan_sha256_text(f.read())


# ------------------------------------------- turn-start effect snapshot (0.3.1)
#
# The turn log only sees actions going through the Edit/Write tools; anything done
# through the shell is invisible. The two helpers below let the hook look straight
# at the DISK, so they do not depend on bash syntax (heredocs, pipes, variables —
# none of it is guessable with a regex).

GIT_STATUS_TIMEOUT = 2
UNTRACKED_STAT_CAP = 200            # number of untracked FILES marked (not status lines)
UNTRACKED_HASH_MAX_BYTES = 262144   # <=256 KB → hash the content; bigger falls back to size:mtime
UNTRACKED_HASH_BUDGET = 4194304     # total bytes readable per fingerprint pass

# The workflow's "bookkeeping" directories: state.json / STATE.md / the turn log
# change on nearly every turn — the hook itself appends to the turn log RIGHT AFTER
# taking the baseline. Counting them into the fingerprint would make even a
# read-only turn look like "the repo changed" (the false block of 0.3.1).
# Always written with `/`: git prints paths with `/` on every OS, so using os.sep
# would silently disable this filter on Windows.
# `graphify-out` is the same kind: `tdq_finish.py` rebuilds the graph every turn so
# that directory almost always changes, and that is an effect of the workflow
# itself, not of the work the user asked for.
BOOKKEEPING_PATHS = ("docs/tdq", "docs/workinglog", "graphify-out")
_EXCLUDE = tuple(f":(top,exclude){p}" for p in BOOKKEEPING_PATHS)
_ROOT_CACHE = {}
_REPO_ROOT_CACHE_MAX = 64


def today_log_rel():
    """Today's working log, relative to the project, ALWAYS with forward slashes.

    Not `os.path.join`: this value is compared against `git status` output and against the
    turn ledger, and both speak `/` on every host. Joining with the Windows separator made the
    build compare a backslash path with a forward-slash one, decide the log had not been
    written, and block a turn that had written it. Opening the file still works: Windows
    accepts forward slashes in a path.
    """
    return "docs/workinglog/" + datetime.now().strftime("%Y-%m-%d") + ".md"


def _git(cwd, *args):
    """stdout (bytes) of a git command, or None when it cannot run."""
    try:
        kw = {"capture_output": True, "timeout": GIT_STATUS_TIMEOUT}
        if sys.platform == "win32":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        proc = subprocess.run(["git", "-C", cwd, *args], **kw)
    except subprocess.TimeoutExpired:
        _warn(f"git {args[0]} took over {GIT_STATUS_TIMEOUT}s in {cwd} — skipping disk evidence")
        return None
    except (OSError, subprocess.SubprocessError) as exc:
        _warn(f"could not run git {args[0]} ({type(exc).__name__}) — skipping disk evidence")
        return None
    # rc!=0 = "not a git repo" / no HEAD yet: ordinary, not worth logging.
    return proc.stdout if proc.returncode == 0 else None


def _read_gitdir_target(git_file: str, base_dir: str) -> str | None:
    """Read target path from a `.git` file containing `gitdir: <path>`."""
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
            if os.path.isabs(target):
                return target
            return os.path.normpath(os.path.join(base_dir, target))
    return None


def _find_git_head(cwd: str, max_depth: int = 8) -> str | None:
    """Locate .git/HEAD (or gitdir pointer file) up to max_depth parent dirs."""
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
    """Return st_mtime_ns of HEAD file, or None when unavailable."""
    if not head_path:
        return None
    try:
        return os.stat(head_path).st_mtime_ns
    except OSError:
        return None


def _load_repo_root_cache(cache_path: str) -> dict:
    """Load persisted repo-root map from JSON, or {} on missing/corrupt."""
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _lookup_repo_root_cache(
    disk_cache: dict, cwd_key: str, mtime_ns: int
) -> str | None:
    """Return cached repo root when HEAD mtime matches and root dir exists."""
    entry = disk_cache.get(cwd_key)
    if not isinstance(entry, dict) or entry.get("head_mtime_ns") != mtime_ns:
        return None
    cached_root = entry.get("root")
    if isinstance(cached_root, str) and cached_root and os.path.isdir(cached_root):
        return cached_root
    return None


def _save_repo_root_cache(cache_path: str, cache_data: dict, cwd_key: str,
                          root: str, head_mtime_ns: int) -> None:
    """Atomically persist bounded repo-root cache, merging disk state under lock."""
    lock_path = cache_path + ".lock"
    lf = None
    try:
        lf = open(lock_path, "a+b")
        if os.name == "nt":
            import msvcrt
            lf.seek(0)
            try:
                msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                pass
    except OSError:
        lf = None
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
        if lf is not None:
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


def repo_root(cwd: str) -> str | None:
    """Return git repo root for cwd (cached by .git/HEAD mtime_ns), else None."""
    if not cwd:
        return None
    abs_cwd = os.path.abspath(cwd)
    if abs_cwd in _ROOT_CACHE:
        return _ROOT_CACHE[abs_cwd]

    mtime_ns = _head_mtime_ns(_find_git_head(abs_cwd))
    cache_path = os.path.join(tempfile.gettempdir(), "tdq-repo-roots.json")
    disk_cache = {}
    if mtime_ns is not None:
        disk_cache = _load_repo_root_cache(cache_path)
        cached_root = _lookup_repo_root_cache(disk_cache, abs_cwd, mtime_ns)
        if cached_root is not None:
            _ROOT_CACHE[abs_cwd] = cached_root
            return cached_root

    out = _git(cwd, "rev-parse", "--show-toplevel")
    root = out.decode("utf-8", "replace").strip() if out else None
    _ROOT_CACHE[abs_cwd] = root
    if root and mtime_ns is not None:
        _save_repo_root_cache(cache_path, disk_cache, abs_cwd, root, mtime_ns)
    return root


def _untracked_mark(path, budget):
    """Fingerprint of an untracked file → (mark, bytes read).

    CONTENT first: a changed mtime with identical content (touch, a formatter
    rewriting byte-identical output) is not a change — counting it as one blocks
    the turn for nothing.
    """
    if not os.path.isfile(path):
        return None, 0
    try:
        st = os.stat(path)
        if st.st_size <= UNTRACKED_HASH_MAX_BYTES and st.st_size <= budget:
            return sha256_file(path), st.st_size
        return f"{st.st_size}:{st.st_mtime_ns}", 0
    except OSError:
        return None, 0


def _has_tracked_git_changes(status: bytes) -> bool:
    """True when porcelain status reports at least one non-untracked (tracked) line."""
    for line in status.splitlines():
        if line.strip() and not line.startswith(b"?? "):
            return True
    return False


def repo_status_digest(cwd, status=None):
    """Fingerprint of the repo working state, or None when it cannot be taken.

    Covers both `status --porcelain` (added/deleted/renamed files) and `diff HEAD`
    (content), because porcelain does NOT change when a file already marked `M` is
    edited further — the most common case in a repo mid-work, so skipping it would
    miss real changes.
    Workflow bookkeeping is excluded in the git pathspec itself (0.3.2).

    `status`: the bytes of `git status --porcelain` when already available (P0-2 —
    `turn_snapshot` calls it once and passes it down, avoiding two git calls per
    turn). None → fetch it here.

    None means "no evidence", not "the repo is clean" — the caller must treat None
    as a fallback to the old behaviour.
    """
    if status is None:
        status = _git(cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *_EXCLUDE)
    if status is None:
        return None
    # a repo with no commit yet → no HEAD → rc!=0 → b""
    diff = (
        _git(cwd, "diff", "HEAD", "--", ":(top)", *_EXCLUDE) or b""
        if _has_tracked_git_changes(status)
        else b""
    )
    h = hashlib.sha256(status + b"\0" + diff)
    # Untracked files: porcelain prints `?? path`, which does not change when the
    # content changes, and `diff HEAD` never touches them — they need their own
    # mark or the change is missed (QC1.1).
    root = repo_root(cwd) or cwd
    budget, seen = UNTRACKED_HASH_BUDGET, 0
    for line in status.decode("utf-8", "replace").splitlines():
        if not line.startswith("?? "):
            continue
        seen += 1
        if seen > UNTRACKED_STAT_CAP:
            break
        rel = line[3:].strip().strip('"')
        mark, used = _untracked_mark(os.path.join(root, rel), budget)
        budget -= used
        if mark is not None:
            h.update(f"\0{rel}:{mark}".encode())
    return h.hexdigest()


def repo_status_paths(cwd, limit=400, status=None):
    """Paths differing from HEAD (status flags dropped, renames keep the target).

    Same exclusion zone as `repo_status_digest` — the decision and the naming must
    look at exactly one set of paths; a mismatch is the source of the false block
    of 0.3.1.

    `status`: the bytes of `git status --porcelain` when already available (P0-2,
    see `repo_status_digest`).
    """
    out = status if status is not None else _git(
        cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *_EXCLUDE)
    if out is None:
        return []
    paths = []
    for line in out.decode("utf-8", "replace").splitlines():
        if len(line) > 3:
            path = line[3:].strip().strip('"')
            paths.append(path.split(" -> ")[-1])
        if len(paths) >= limit:
            break
    return paths


# ------------------------------------------------- plan tick state (the fence)
#
# Both the status line and the tick-forcing fence need to know where the plan
# "stands". The whole FILE is hashed (rather than counting `[x]` marks) because
# `[ ]` → `[~]` is a valid update that leaves the `[x]` count untouched — counting
# `[x]` would miss exactly the "task started" mark.

#
# The `>` mark = the task is DISPATCHED to a sub-agent currently running (team
# mode). It differs from `~` in that `~` means the leader does it personally —
# and there may be only ONE; `>` runs in parallel, so there may be MANY.
# See skills/tdq-deep/SKILL.md.
# Task codes: a letter first, then letters/digits/dots freely mixed — real plans
# carry `T2A.1` (a parallel branch inside one phase) and `T2.4b` (a variant). A
# narrower character class makes those tasks invisible to both the tick counter
# and the anti-stop gate.
_TASK_LINE = re.compile(r"^\s*-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*")


def _plan_path(cwd, state):
    """Absolute path of the plan of the active request, or None when there is none."""
    rel = state.get("plan_file")
    if not rel:
        req = state.get("active_request")
        if not req:
            return None
        rel = os.path.join("docs", "tdq", "plan", f"{req}.md")
    return rel if os.path.isabs(rel) else os.path.join(cwd, rel)


def plan_tick_state(cwd):
    """Checkbox state of the current plan. Never raises."""
    trong = {"path": None, "exists": False, "sha": "",
             "has_doing": False, "all_done": False, "total": 0, "doing_count": 0,
             "dispatched_count": 0, "dispatched_ids": []}
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return trong
    path = _plan_path(cwd, state)
    if path is None:
        return trong
    trong["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
        sha = sha256_file(path)
    except OSError:
        return trong

    tong = xong = dang = 0
    da_giao = []
    for line in noi_dung.splitlines():
        m = _TASK_LINE.match(line)
        if not m:
            continue
        tong += 1
        if m.group(1) == "x":
            xong += 1
        elif m.group(1) == "~":
            dang += 1
        elif m.group(1) == ">":
            da_giao.append(m.group(2))

    # `has_doing` = "work is in flight" in the broad sense: the leader is doing it
    # OR a sub-agent is. The fence uses this flag to know whether the turn left
    # work unfinished.
    trong.update(exists=True, sha=sha, total=tong, doing_count=dang,
                 dispatched_count=len(da_giao), dispatched_ids=da_giao,
                 has_doing=dang > 0 or bool(da_giao),
                 all_done=tong > 0 and xong == tong)
    return trong


# The Definition of Done checkbox is a SECOND counter, deliberately not `_TASK_LINE`.
# A DoD line carries no bold task code (`- [ ] Q1 the condition — the command`), and
# widening `_TASK_LINE` to reach it would let DoD lines into the task counter that feeds
# stop_gate, edit_gate and the status line — `all_done` and the ETA would both go wrong.
# So: same file, different section, different counter.
_DOD_HEADING = "## definition of done"
_DOD_LINE = re.compile(r"^\s*-\s*\[( |~|x|>)\]\s+")
_FENCE = re.compile(r"^\s*(```|~~~)")


def _dod_section(noi_dung):
    """Every line under a DoD heading, up to the next `## ` heading.

    Three details the naive version got wrong. A plan may carry the heading MORE THAN ONCE
    (a round-2 section, a split plan), so all of them are collected, not just the first.
    The heading is matched case-insensitively and may carry a suffix (`## Definition of Done
    (19)`). And a heading inside a fenced block is a TEMPLATE, not a real section — skill
    templates show the DoD shape that way — so fenced lines are skipped entirely.
    """
    phan = []
    trong_muc = False
    trong_rao = False
    for line in noi_dung.splitlines():
        if _FENCE.match(line):
            trong_rao = not trong_rao
            continue
        if trong_rao:
            continue
        if line.startswith("## "):
            trong_muc = line.strip().lower().startswith(_DOD_HEADING)
            continue
        if trong_muc:
            phan.append(line)
    return phan


def dod_tick_state(cwd):
    """Checkbox state of the plan's Definition of Done section. Never raises."""
    trong = {"path": None, "exists": False, "total": 0, "done": 0, "all_done": False}
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return trong
    path = _plan_path(cwd, state)
    if path is None:
        return trong
    trong["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
    except (OSError, UnicodeDecodeError):
        return trong

    tong = xong = 0
    for line in _dod_section(noi_dung):
        m = _DOD_LINE.match(line)
        if not m:
            continue
        tong += 1
        if m.group(1) == "x":
            xong += 1
    trong.update(exists=True, total=tong, done=xong,
                 all_done=tong > 0 and xong == tong)
    return trong


# The qc file is the machine-readable proof that QC already ran and passed. Its verdict
# column is the LAST cell of a table row, so the reader takes the last cell rather than
# searching the whole line: a row whose "Ket qua" cell merely mentions the word PASS must
# not be counted twice.
_QC_ROW = re.compile(r"^\s*\|.*\|\s*(PASS|FAIL|SKIP|TODO|PENDING|N/A)\s*\|\s*$")


def qc_result_state(cwd):
    """PASS/FAIL tally of the qc file of the active request. Never raises (O04).

    Separates execution status from outcome verdict:
    - Does not treat unknown, missing, timeout, or malformed rows as clean PASS.
    - Accurately parses tables where verdict is in the last column or 'Ket qua' column.
    - Detects execution failures (timeout, error) even if outcome claims PASS.
    """
    trong = {
        "path": None,
        "exists": False,
        "passed": 0,
        "failed": 0,
        "pending": 0,
        "timeout": 0,
        "missing": 0,
        "unknown": 0,
        "total": 0,
        "all_pass": False,
    }
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return trong
    req = state.get("active_request")
    if not req:
        return trong
    path = os.path.join(cwd, "docs", "tdq", "qc", f"{req}.md")
    trong["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
    except (OSError, UnicodeDecodeError):
        return trong

    trong_rao = False
    dat = hong = cho = qua_gio = thieu = chua_ro = 0
    verdict_col_idx = None
    exec_col_idx = None

    for line in noi_dung.splitlines():
        if _FENCE.match(line):
            trong_rao = not trong_rao
            continue
        if trong_rao:
            continue

        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            verdict_col_idx = None
            exec_col_idx = None
            continue

        raw_cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(raw_cells) < 2:
            continue

        # Check separator row
        if all(re.match(r"^:?-+:?$", c) for c in raw_cells if c):
            continue

        lower_cells = [c.lower() for c in raw_cells]

        # Check header row (only when verdict_col_idx is not yet established)
        if verdict_col_idx is None:
            hdr_verdict = None
            hdr_result = None
            hdr_evidence = None
            hdr_cmd = None

            for idx, c in enumerate(lower_cells):
                if "pass/fail" in c or c in ("verdict", "trạng thái", "trang thai", "đánh giá", "danh gia"):  # i18n-allow
                    hdr_verdict = idx
                elif c in ("kết quả", "ket qua", "outcome", "result"):  # i18n-allow
                    hdr_result = idx
                elif c in ("lệnh", "lenh", "command", "lệnh đã chạy", "lenh da chay"):  # i18n-allow
                    hdr_cmd = idx
                elif c in ("bằng chứng", "bang chung", "evidence", "log", "chi tiết", "chi tiet", "ghi chú", "ghi chu"):  # i18n-allow
                    hdr_evidence = idx

            if hdr_verdict is not None:
                verdict_col_idx = hdr_verdict
                exec_col_idx = hdr_result if hdr_result is not None else (hdr_evidence if hdr_evidence is not None else hdr_cmd)
                continue
            elif hdr_result is not None:
                verdict_col_idx = hdr_result
                exec_col_idx = hdr_evidence if hdr_evidence is not None else hdr_cmd
                continue

        # Determine verdict cell and execution cell for data row
        if verdict_col_idx is not None and verdict_col_idx < len(raw_cells):
            verdict_text = raw_cells[verdict_col_idx]
        else:
            verdict_text = raw_cells[-1]

        exec_text = ""
        if exec_col_idx is not None and exec_col_idx < len(raw_cells):
            exec_text = raw_cells[exec_col_idx]
        elif len(raw_cells) >= 3 and (verdict_col_idx is None or verdict_col_idx == len(raw_cells) - 1):
            exec_text = raw_cells[-2]

        v_clean = re.sub(r"[*_`]", "", verdict_text).strip()
        v_upper = v_clean.upper()
        exec_lower = exec_text.lower()

        # Check execution status (keep execution and verdict outcome separate)
        exec_timeout = bool(re.search(r"\b(timeout|timed out|quá giờ|het gio|hết giờ)\b", exec_lower))  # i18n-allow
        exec_error = bool(re.search(
            r"\b(traceback|syntaxerror|nameerror|command not found|crash|killed)\b"
            r"|\bexit (?:code )?[1-9]\d*\b"
            r"|\b[1-9]\d*\s*(?:failed|errors?|lỗi)\b"  # i18n-allow
            r"|\b(?:failures?|errors?)=[1-9]\d*\b",
            exec_lower
        ))
        exec_missing = bool(re.search(r"\b(missing|not found|không tìm thấy|chưa có)\b", exec_lower))  # i18n-allow

        if v_upper.startswith("TIMEOUT") or exec_timeout:
            qua_gio += 1
        elif v_upper.startswith("MISSING") or exec_missing:
            thieu += 1
        elif v_upper.startswith("FAIL") or v_upper.startswith("ERROR") or v_upper.startswith("HỎNG") or exec_error:  # i18n-allow
            hong += 1
        elif v_upper.startswith("PASS"):
            dat += 1
        elif (v_upper in ("SKIP", "TODO", "PENDING", "N/A", "HOLD", "CHỜ", "CHO")  # i18n-allow
              or v_upper.startswith("CHỜ") or v_upper.startswith("BỊ CHẶN")  # i18n-allow
              or v_upper.startswith("PARTIAL")):
            cho += 1
        else:
            chua_ro += 1

    total = dat + hong + cho + qua_gio + thieu + chua_ro
    all_pass = (dat > 0 and hong == 0 and cho == 0 and qua_gio == 0 and thieu == 0 and chua_ro == 0)

    trong.update(
        exists=True,
        passed=dat,
        failed=hong,
        pending=cho,
        timeout=qua_gio,
        missing=thieu,
        unknown=chua_ro,
        total=total,
        all_pass=all_pass,
    )
    return trong


def task_open_count(cwd):
    """How many task boxes of the current plan are not `[x]` yet. Never raises.

    A separate reader rather than a new key on `plan_tick_state`: four call sites depend on
    that function's exact return shape, and one of them asserts the key set.
    """
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return 0
    path = _plan_path(cwd, state)
    if path is None:
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
    except (OSError, UnicodeDecodeError):
        return 0
    return sum(1 for line in noi_dung.splitlines()
               if (m := _TASK_LINE.match(line)) and m.group(1) != "x")


def turn_snapshot(cwd):
    """Turn-start state: today's log + the repo fingerprint + the list of dirty
    paths + the plan fingerprint (to know whether a checkbox moved this turn)."""
    log_rel = today_log_rel()
    try:
        log_sha = sha256_file(os.path.join(cwd, log_rel))
    except OSError:
        log_sha = None
    status = _git(cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *_EXCLUDE)
    return {"log_rel": log_rel, "log_sha": log_sha,
            "repo_sha": repo_status_digest(cwd, status=status),
            "repo_paths": repo_status_paths(cwd, status=status),
            "plan_sha": plan_tick_state(cwd)["sha"]}
# ----------------------------------------------------------- safe enums (S4)

def normalize_lane(raw):
    """Alias -> machine identifier ("quick"/"full"). Unrecognised -> None (the
    caller decides whether to fail or ignore). This is the ONLY entry point for a
    lane typed by the user."""
    if not isinstance(raw, str):
        return None
    return LANE_ALIASES.get(raw.strip().lower())


def lane_label(lane):
    """The label PRINTED to a reader. Being a display layer it does NOT validate:
    an unknown lane comes back as it was, None comes back empty — printing
    something ugly beats blowing up."""
    if not lane:
        return ""
    return LANE_LABELS.get(lane, lane)


def normalize_mode(raw):
    """Alias -> machine identifier ("main"/"subagent"). The ONLY entry point for a
    mode typed by the user. Unrecognised -> None; the caller decides."""
    if not isinstance(raw, str):
        return None
    # Collapse runs of whitespace into one space: people type "sub-agent  implement".
    return MODE_ALIASES.get(" ".join(raw.strip().lower().split()))


def mode_label(mode):
    """The label PRINTED to a reader, same rule as lane_label: an unknown mode comes
    back as it was, None comes back empty — a display layer, not a check layer."""
    if not mode:
        return ""
    return MODE_LABELS.get(mode, mode)


def effective_lane(state, warn=True):
    lane = (state or {}).get("lane")
    if lane in VALID_LANES:
        return lane
    if warn:
        _warn(f"invalid lane in state: {lane!r} — treated as no lane chosen.")
    return None


# The approval gates of each lane, in the order they must be passed. An empty or
# unknown lane uses `None`: staying silent on a broken state would let work slip
# through, so all three gates are still asked for, as in the older version.
CONG_THEO_LANE = {
    "quick": ("quick",),
    "full": ("spec", "plan"),
    None: ("spec", "plan", "quick"),
}


def spec_drifted(cwd, state):
    """Return True when an approved spec's content hash differs from disk.

    Reuses `sha256_noi_dung` so bookkeeping edits above the first `##` do not
    trigger false drift. Unapproved specs or missing path/hash/cwd return False;
    an unreadable registered spec file fails closed by returning True.
    """
    if not isinstance(state, dict) or not state.get("spec_approved"):
        return False
    rel, sha = state.get("spec_file"), state.get("spec_sha256")
    if not rel or not sha or not cwd:
        return False
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        return sha256_noi_dung(path) != sha
    except OSError:
        return True


def plan_drifted(cwd, state):
    """Return True when an approved plan's canonical hash differs from disk."""
    if not isinstance(state, dict) or not state.get("plan_approved"):
        return False
    rel, sha = state.get("plan_file"), state.get("plan_sha256")
    if not rel or not sha or not cwd:
        return False
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        return canonical_plan_sha256(path) != sha
    except OSError:
        return True


def cong_dang_cho(state, cwd=None):
    """The approval gate still missing for the running lane, or None when all passed."""
    lane = effective_lane(state, warn=False)
    for cong in CONG_THEO_LANE.get(lane, CONG_THEO_LANE[None]):
        if not (state or {}).get(f"{cong}_approved"):
            return cong
        if cong == "spec" and ((state or {}).get("spec_drifted") or (cwd and spec_drifted(cwd, state))):
            return "spec"
        if cong == "plan" and cwd and plan_drifted(cwd, state):
            return "plan"
    return None


def effective_phase(state, warn=True):
    phase = (state or {}).get("phase")
    if phase in VALID_PHASES:
        return phase
    if warn:
        _warn(f"invalid phase in state: {phase!r} — treated as idle. "
              "Restore with: python3 scripts/tdq_state.py set phase=<idle|analyze|spec|plan|implement|qc|report>")
    return "idle"


def effective_mode(state, warn=True):
    mode = (state or {}).get("implement_mode")
    if mode in VALID_MODES or mode is None:
        return mode
    if warn:
        _warn(f"invalid implement_mode: {mode!r} — treated as no mode settled.")
    return None


# --------------------------------------------------------------- phase table

# The ONE source of truth for "where am I, what comes next".
# The docs (tdq-conventions) quote it from here; tests pin it.
PHASE_TABLE = {
    "no_state": {
        "entry": "No TDQ request is open",
        "action": "Ask the user to pick a lane, then open a new request",
        "cmd": "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",  # i18n-allow
        "checklist": [
            "Summarise the user's request in 3-5 lines",
            "Ask the user to pick a mode: express (a small, clear job) or "
            "deep (Analysis→Spec→Plan→Implement→QC→Report)",
            "Run the init command above with a slug shaped YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>",
            "Write the request verbatim into docs/tdq/brief/<slug>.md under the first section",
        ],
        "done_when": "state.json has active_request and lane",
        "forbidden": "Editing code before a request is open",
    },
    "analyze": {
        "entry": "A request is open, deep mode",
        "action": "Read the code, research, interview the user in plain chat (Pure Visual Markdown Tables + Grounded Recommendation) until nothing is vague",
        "cmd": "python3 scripts/tdq_state.py set phase=spec",
        "checklist": [
            "Read skills/tdq-deep/references/interview.md and product-discovery.md; route domain probes (`tdq domains route`) into .tdq-runtime/domain-probes.json",
            "Recon (B0/B1/B2): read related code via LSP/Grep/Graphify and write findings into docs/tdq/research/<slug>.md",
            "B3 Mirror + Plain-Chat Discovery: present scope & current-state summary, ask <=4 substantive questions via Pure Visual Markdown Tables + Grounded Recommendation (Pro/Risk/Example; 0 Meta Qs; never call ask_question)",
            "Record settled answers, rejected options, and >=2 pre-mortem risks into docs/tdq/brief/<slug>.md (must pass R21)",
            "No question left that changes the outcome (or Verified Exemption `--no-ask-reason prd|deterministic|followup`) → run the command above",
        ],
        "done_when": "Brief passes R21 and analyze_chat_turns >= 1 (or Verified Exemption matches brief)",
        "forbidden": "Writing the spec while anything is still vague; calling ask_question UI; skipping Brief R21",
    },
    "spec": {
        "entry": "Analysis is finished",
        "action": "Write the spec (with its roadmap section), register spec_file, run PRE-SPEC-UX-AUDIT if UI/flow, present the summary and STOP for the user's approval",
        "cmd": "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write docs/tdq/spec/<slug>.md (scope in/out, outputs, roadmap, QC + DoD)",
            "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
            "Run PRE-SPEC-UX-AUDIT (`tdq-reviewer`) before presenting summary and record status in §1b",
            "Present a spec summary in chat",
            "Print the approval invite line, then STOP",
            "The user approves → run the approve command above RIGHT AWAY, then write the "
            "plan in the SAME turn (never make the user send another message)",
        ],
        "done_when": "spec_approved = true",
        "forbidden": "Inferring that the user approved; making the user send one more turn before the plan is written",
    },
    "plan": {
        "entry": "spec_approved = true",
        "action": "Write the plan with a PROPOSED mode, register plan_file, present it and STOP for approval",
        "cmd": "python3 scripts/tdq_state.py approve plan --by \"<verbatim>\"",
        "checklist": [
            "PROPOSE the run mode inside the plan itself (main|subagent) + the reason",
            "Write docs/tdq/plan/<slug>.md: one task = one job + one test, with a [ ] checkbox",
            "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
            "Present the plan summary, invite the user to approve, then STOP",
            "The user approves → run the approve command above RIGHT AWAY (add --mode if the "
            "user overrode the plan's proposed mode), then build in the SAME turn",
        ],
        "done_when": "plan_approved = true",
        "forbidden": "Editing code before the plan is approved; withholding the approval record until the user names a mode",
    },
    "mode": {
        "entry": "plan_approved = true but implement_mode is not settled",
        "action": "List the modes `modes --json` reports as offerable, ask the user to choose, "
                  "STOP for the answer",
        # The mode list is READ from VALID_MODES, never retyped: a fourth mode must not leave this
        # command quietly naming three.
        "cmd": "python3 scripts/tdq_state.py approve plan --mode <"
               + "|".join(VALID_MODES) + "> --by \"<verbatim>\"",
        "checklist": [
            "Ask the machine which modes exist: python3 scripts/tdq_state.py modes --json — offer "
            "exactly the rows with chon_duoc true, and print the ly_do of a row that is not",
            "Present the mode block per the user-facing block rules, one line of meaning per mode: "
            "inline implement = I do it sequentially right here; "
            "sub-agent implement = several agents run in parallel; "
            "codex implement = I write the red test, Codex makes it green inside the declared zone",
            "Present 1-3 lines of reasoning for the proposal, grounded IN THE PLAN itself: task "
            "count, tasks chained by dependency, how many files several tasks touch at once, "
            "whether an (mcp) label is present; plus one sentence on why not the other option. "
            "NEVER settle it for the user",
            "STOP and wait for the user to choose",
            "The user chooses → run the approve command above RIGHT AWAY, then build in the SAME turn",
        ],
        "done_when": "implement_mode is not null",
        "forbidden": "Editing code before the mode is settled; choosing the mode for the user",
    },
    "implement": {
        "entry": "plan_approved = true and implement_mode is settled",
        "action": "Do the whole plan in one turn, mark [~] when a task starts, red→green, flip to [x] as soon as it passes",
        "cmd": "python3 scripts/tdq_state.py set phase=qc",
        "checklist": [
            "Do the tasks in the order the plan gives",
            "Each task: mark [~] → write the test (red) → code → test green → flip to [x] in the plan RIGHT AWAY",
            "Never stop midway to ask 'shall I continue?'",
            "All tasks done → run the command above",
        ],
        "done_when": "Every task in the plan is ticked [x]",
        "forbidden": "Stopping midway; batching the ticks at the end of the turn; leaving several tasks marked [~]. Enforced, not merely advised: the Stop hook blocks the end of the turn with [TDQ:UNFINISHED] while a task is still open, and the only legal way out is `tdq_state.py pause --loai <kind> --ly-do \"<why>\"` (kinds: mat-truy-cap · pha-huy · dau-vao-user · tran-qc), whose reason is shown to the user; an unreachable spec threshold → `lech add`, not a pause",
    },
    "qc": {
        "entry": "Implementation is finished",
        "action": "Run the spec's Definition of Done, record the results, fix what fails",
        "cmd": "python3 scripts/tdq_state.py set phase=report",
        "checklist": [
            "Run every QC item of the spec, write the evidence into docs/tdq/qc/<slug>.md",
            "FAIL → add a fix task to the plan (no re-approval needed) and carry on",
            "Repeat until every item PASSes",
            "Missed a threshold but recorded `lech add` → write it 'PASS (lệch, chờ duyệt)', not FAIL",  # i18n-allow: canonical QC label
        ],
        "done_when": "Every QC item of the spec PASSes, with evidence",
        "forbidden": "Ignoring a failing test; reporting PASS without running it",
    },
    "report": {
        "entry": "QC has PASSed",
        "action": "Write docs/tdq/reports/<slug>.html + Markdown: before/after state & flow, what was tested & actual test results; ask about commit",
        "cmd": "python3 scripts/tdq_state.py set phase=idle",
        "checklist": [
            "Write docs/tdq/reports/<slug>.md and docs/tdq/reports/<slug>.html briefly (plain, visual & complete): before/after state & flow, what was done, what was tested & actual test results, the QC result, and what is still limited",
            "Render Archify report HTML after all Markdown edits and verify manifest status is current (gate idle blocks on missing/stale manifest)",
            "Append to the working log docs/workinglog/<today>.md",
            "Spec deviations still waiting (`tdq_state.py lech list`): ask the user to approve or reject "
            "each one; rejected → add a fix task to the plan and `set phase=implement`",
            "Ask the user: commit or not?",
        ],
        "done_when": "The report is written and the user has been asked about committing",
        "forbidden": "Committing or pushing before the user asks for it",
    },
    "idle": {
        "entry": "Finished, or no request opened yet",
        "action": "Wait for a new request from the user",
        "cmd": "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",  # i18n-allow
        "checklist": [
            "A new request arrives → summarise it, ask for the lane, run the init command above",
        ],
        "done_when": "A new request is open",
        "forbidden": "Overwriting an unfinished request without asking the user",
    },
    "quick_analyze": {
        "entry": "lane = quick and phase = analyze, before the express approval",
        "action": "Recon code, run a focused plain-chat discovery check (upgrade to full if >=2 substantive gaps), write Brief (R21), then present mini spec/plan",
        # Never `set phase=implement` here: that moved the request past the express gate before
        # the user saw the mini-plan (play3clone 2026-11-08). `approve quick` sets implement.
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "B1 read the code — ALWAYS, never skipped (LSP -> Grep -> Graphify); run B0/B2 only when precedent or external unknown requires it",
            "Check substantive ambiguities via domain probes (.tdq-runtime/domain-probes.json): >=2 substantive gaps -> upgrade lane=full; 1 gap -> ask in plain chat (Pure Visual Markdown Tables + Grounded Recommendation, never ask_question)",
            "Write settled decisions, Q&A (or Verified Exemption `<!-- interview-skip: ... -->` + >=2 risks), and skipped B0/B2 reasons into docs/tdq/brief/<slug>.md (must pass R21)",
            "Draft the concise mini spec/plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65), present in plain chat, and STOP for user approval",
        ],
        "done_when": "Brief passes R21 with analyze_chat_turns >= 1 (or Verified Exemption) and mini spec/plan is ready for approval",
        "forbidden": "Skipping B1; calling ask_question UI; skipping Brief R21; approving quick with 0 chat turns and no Verified Exemption",
    },
    "quick": {
        "entry": "lane = quick",
        "action": "Analyse → a mini spec/plan merged into one file → ask the QC level → wait for approval → write the working log FIRST → implement → QC at that level → a fix round if it FAILs",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Analyse: read the related code; an unknown outside the repo (a library, an API, a "
            "version) → web search through tavily-primary before writing anything",
            "Interview while a question can still CHANGE the outcome via Pure Visual Markdown Tables "
            "+ Grounded Recommendation — per interview.md",
            "Write the mini spec/plan MERGED into docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65: "
            "scope in/out, tasks with tests, DoD) then present a summary in chat, "
            "with one line naming the capabilities that will be used",
            "Ask the QC level in the SAME block as the approval invite (lite|full|ultra, "
            "default full), record it with `set muc_qc=<level>`, then STOP",
            "The user approves → run the approve command above",
            "Append the plan summary to docs/workinglog/<today>.md BEFORE editing any code",
            "Implement task by task: mark [~] on the task BEFORE editing code "
            "(the edit_gate hook BLOCKS when the plan has no [~]), red→green, "
            "flip to [x] AS SOON AS that task's test is green — never batch the ticks",
            "QC at the level in `muc_qc` (lite|full|ultra): one command per DoD line, plus an item running each "
            "task's test. Record concrete verification evidence in docs/tdq/qc/<slug>.md.",
            "QC FAIL or a bug spotted → fix it. "
            "Add tasks to the plan's 'QC round N — fixes' section, fix red→green. "
            "Re-run the FAILed items plus any item the fix could have broken. "
            "Three rounds maximum; over the cap STOP, tell the user, propose switching to deep mode",
            "QC passes → run `python3 scripts/tdq_state.py set phase=report`; write the shared visual report before closing to idle",
        ],
        "done_when": "quick_approved = true, the log is written, docs/tdq/qc/<slug>.md exists, no red test is left, phase is report",
        "forbidden": "Implementing before the working log is written; batching the ticks at the end of the turn or leaving several tasks marked [~]; entering report with a red test or a known bug; entering report after the 3-round fix cap without telling the user",
    },
}


# The variant of phase `implement` when the user settles on mode `subagent`. Kept
# OUT of PHASE_TABLE on purpose: it is not a phase (state still records
# `implement`, and `set phase=` does not accept this value) and it must not grow
# an extra row in the generated phase table. Looked up via phase_row(), not
# phase_key().
IMPLEMENT_SUBAGENT_ROW = {

    "entry": "plan_approved = true and implement_mode = subagent",
    "action": "Assign the WHOLE plan first (step 0), then pipeline ready tasks up to cap "
              "(default 6 via team.max_parallel_branches) to sub-agents, merging finished branches "
              "and backfilling free slots immediately — the leader only does what cannot be split",
    "cmd": "python3 scripts/tdq_state.py set phase=qc",
    "checklist": [
        "Step 0: python3 scripts/tdq_team.py assign — read the whole plan, write the map "
        "docs/tdq/team/<slug>.json (per task: dispatched / kept + reason + file zone + wave)",
        "python3 scripts/tdq_team.py audit — a map breaking the rules exits non-zero, fix it and re-run",
        "python3 scripts/tdq_team.py wave — fill up to cap slots via `open <task-id>` (`--reuse` optional), "
        "mark [>] on EVERY dispatched task (many [>] is valid, [~] still only one)",
        "Sub-agent done → `check <branch>` (writes check-cache) → `merge <branch>` (`--reuse` optional) → flip [>] to [x] RIGHT AWAY",
        "Backfill free slots via `wave`; keep reusable Swarm workers `waiting` across waves until landed; run `sweep --clean` before `phase=qc`",
    ],
    "done_when": "Every task in the plan is ticked [x] and no leftover worktree remains",
    "forbidden": "Doing a task the map marked as dispatched yourself on main; merging before `check` passes; "
                 "leaving several tasks marked [~]",
}


PHASE_ORDER = ["no_state", "analyze", "spec", "plan", "mode", "implement", "qc",
               "report", "idle", "quick_analyze", "quick"]


_SCRIPT_PATH = re.compile(r"python3 scripts/(\S+\.py)")
# The plugin root is the parent of THIS file's `scripts/` folder — whichever copy is running: the
# repo itself, or the installed plugin root (`~/.gemini/config/plugins/<plugin>`).
GOC_PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LENH_SCRIPT = re.compile(r"python3 scripts/([\w.-]+\.py)")


def lenh_cho_project(text, cwd):
    """Rewrite `python3 scripts/X.py` to the plugin's absolute path when the project cannot run it.

    Measured 2026-10-02 on a project-level install in another repo (excalidraw): every command a
    hook printed was `python3 scripts/tdq_state.py …`, and that project has no `scripts/` folder,
    so the very first command the agent was told to run failed. Inside the plugin's own repo the
    relative form resolves and stays as it is — shorter, and what the repo's docs and tests read.
    The test is per command (`cwd/scripts/X.py` exists or not), never a guess about the project.
    """
    if not text or "python3 scripts/" not in text:
        return text

    def _thay(m):
        ten = m.group(1)
        if os.path.isfile(os.path.join(cwd or ".", "scripts", ten)):
            return m.group(0)
        duong = os.path.join(GOC_PLUGIN, "scripts", ten).replace(os.sep, "/")
        return f'python3 "{duong}"'

    return _LENH_SCRIPT.sub(_thay, text)


def plugin_root_cmd(cmd):
    """A40: the command form for docs running in the plugin context."""
    return _SCRIPT_PATH.sub(r'python3 "${PLUGIN_ROOT}/scripts/\1"', cmd)


def render_phases_md(plugin_root=False):
    """Generate the phase-table doc out of PHASE_TABLE — that doc is NEVER hand-written.

    Regenerate with: python3 scripts/tdq_state.py phases-doc > <file>
    (add --plugin-root for the plugin copy — uses ${PLUGIN_ROOT}).
    tests/test_phase_table.py::test_docs_match_constant pins this synchronisation.
    """
    conv = plugin_root_cmd if plugin_root else (lambda c: c)
    lines = [
        "# TDQ phase table (generated — do NOT hand-edit)",
        "",
        "Regenerate: `" + conv("python3 scripts/tdq_state.py") + " phases-doc"
        + (" --plugin-root" if plugin_root else "") + " > <file>`.",
        "Source: the `PHASE_TABLE` constant in `scripts/tdq_state.py`.",
        "Whatever phase you stand in, do only that phase's job, then run exactly its command.",
        "",
        "| phase | entered when | the single job | command onward | done when | forbidden |",
        "|---|---|---|---|---|---|",
    ]
    def cell(text):
        # A `|` inside <quick|full> would cut the markdown cell, even inside backticks.
        return str(text).replace("|", "\\|")

    for name in PHASE_ORDER:
        row = PHASE_TABLE[name]
        lines.append("| `{}` | {} | {} | `{}` | {} | {} |".format(
            name, cell(row["entry"]), cell(row["action"]), cell(conv(row["cmd"])),
            cell(row["done_when"]), cell(row["forbidden"])))
    lines.append("")
    lines.append("The commands verbatim (copy-paste, no escaping):")
    lines.append("")
    lines.append("```")
    for name in PHASE_ORDER:
        lines.append(f"{name}: {conv(PHASE_TABLE[name]['cmd'])}")
    lines.append("```")
    lines.append("")
    # The per-phase checklists are NOT generated here (dropped 2026-08-09): they
    # repeat the SKILL.md of that very phase. For the full checklist run
    # `tdq_state.py next`.
    lines.append("Detailed checklist of the running phase: `"
                 + conv("python3 scripts/tdq_state.py") + " next`.")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def phase_key(state):
    """The PHASE_TABLE lookup key for the current state."""
    if not state or not state.get("active_request"):
        return "no_state"
    lane = effective_lane(state, warn=False)
    if lane == "quick":
        # A6: the terminal of lane quick — approved AND phase set to idle means done
        # (approve quick pushes phase=implement, so a later idle can only be a
        # deliberate close).
        if state.get("quick_approved") and effective_phase(state, warn=False) in ("report", "idle"):
            return effective_phase(state, warn=False)
        # Option 2a (2026-09-01): quick lane analyze has its own visible phase row
        # without adding an extra approval gate (`CONG_THEO_LANE["quick"]` keeps one gate).
        if (not state.get("quick_approved")
                and effective_phase(state, warn=False) == "analyze"):
            return "quick_analyze"
        return "quick"
    return effective_phase(state, warn=False)


# The variant of phase `implement` when the user settles on mode `codex`. Same
# reason as IMPLEMENT_SUBAGENT_ROW for staying out of PHASE_TABLE: state still
# records the plain word `implement`.
IMPLEMENT_CODEX_ROW = {

    "entry": "plan_approved = true and implement_mode = codex",
    "action": "The leader splits every task in two: the leader writes the failing test, "
              "Codex makes it pass inside the declared file zone, the leader reruns it "
              "and audits the zone — the leader never hands over the test file",
    "cmd": "python3 scripts/tdq_state.py set phase=qc",
    "checklist": [
        "Verify external Codex CLI availability — unavailable means STOP and "
        "tell the user, never silently fall back to another mode",
        "Per task: write the failing test first and run it to SEE it red",
        "Run the task inside the declared file zone and locked test zone",
        "Rerun the test and audit `git diff --name-only` against the declared file zone; "
        "a file outside the zone moved means roll back and redo the task",
        "Flip to [x] in the plan RIGHT AWAY once the test is green and the audit passes",
    ],
    "done_when": "every task in the plan is [x], every zone audit passed, and cleanup has run",
    "forbidden": "Handing the test file to Codex; letting Codex run outside the file zone; "
                 "falling back to another mode when Codex is unreachable; auditing the zone "
                 "against HEAD instead of that task's own mark",
}


# Which PHASE_TABLE row phase `implement` shows, PER MODE. A lookup table rather
# than a chain of `if mode == ...` so a fourth mode costs one line here and no
# change to phase_row. `None` means "the plain implement row" — mode `main` is
# the baseline the table is a variation on.
MODE_ROWS = {
    "main": None,
    "subagent": IMPLEMENT_SUBAGENT_ROW,
    "codex": IMPLEMENT_CODEX_ROW,
}


def kiem_bang_mode(valid_modes, mode_rows):
    """A mode that is valid but undeclared is a SILENT display bug — `next` would
    quietly show the wrong beat. Fail at load time instead, naming the mode."""
    thieu = [m for m in valid_modes if m not in mode_rows]
    if thieu:
        raise RuntimeError(
            "MODE_ROWS thiếu khai hàng phase `implement` cho mode: "  # i18n-allow
            + ", ".join(thieu)
            + " — mỗi mode trong VALID_MODES phải khai đúng một hàng.")  # i18n-allow
    return True


kiem_bang_mode(VALID_MODES, MODE_ROWS)


# Investigation-mode phase rows kept OUT of PHASE_TABLE so len(PHASE_TABLE) == 11
# and all build-mode object identities stay invariant. Looked up via phase_row().
INVESTIGATE_PHASE_ROWS = {
    "analyze": {
        "entry": "An investigation request is open, deep mode",
        "action": "Scope target areas, form hypotheses, ask only if ambiguous",
        "cmd": "python3 scripts/tdq_state.py set phase=spec",
        "checklist": [
            "Skim target entrypoints and list 2-4 hypotheses in docs/tdq/brief/<slug>.md (defer deep dives to implement)",
            "Run scope round only if target boundaries or decision criteria are ambiguous",
            "Ask detail questions only when an answer changes the investigation outcome",
            "No ambiguity left -> run set phase=spec (skip Archify preview)",
        ],
        "done_when": "Scoping hypotheses settled, no ambiguous question left",
        "forbidden": "Running deep evidence gathering in analyze or rendering Archify preview for investigate",
    },
    "spec": {
        "entry": "Scoping finished (investigate, deep mode)",
        "action": "Write investigation spec (Work kind: investigate, skip 2b & Archify preview), STOP for approval",
        "cmd": "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write docs/tdq/spec/<slug>.md with header Work kind: investigate (section 2b optional, skip Archify preview)",
            "Define investigation questions, source tiers, and QC-I1..I4 DoD",
            "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
            "Present a concise summary (<=35 lines) and STOP for user approval",
        ],
        "done_when": "spec_approved = true",
        "forbidden": "Inventing fake module boundaries in section 2b or rendering Archify preview before approval",
    },
    "plan": {
        "entry": "spec_approved = true (investigate)",
        "action": "Write investigation plan (Tier 0 SAS or no_worktree shards, ask main|subagent), STOP",
        "cmd": "python3 scripts/tdq_state.py approve plan --mode <main|subagent> --by \"<verbatim>\"",
        "checklist": [
            "Apply Tier 0 Zero-Fanout SAS (<=1 branch or <4 files -> main); else fan out <=4 no_worktree shards",
            "Assign shard paths docs/tdq/artifacts/<slug>/<task>.md and diagnostic scripts in docs/tdq/bench/<slug>/",
            "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
            "Present plan summary asking 1a Subagent | 1b Main (no codex), then STOP",
        ],
        "done_when": "plan_approved = true",
        "forbidden": "Creating git worktrees for artifact-only shards or proposing codex mode",
    },
    "implement": {
        "entry": "plan_approved = true (investigate)",
        "action": "Investigate via Shard+Merge, checkpoint on Weighted Burden, draft report",
        "cmd": "python3 scripts/tdq_state.py set phase=qc",
        "checklist": [
            "Workers write shard logs docs/tdq/artifacts/<slug>/<task>.md and .ev.jsonl (no worktree needed)",
            "Record evidence via --claim-file/--excerpt-file and merge at barrier: python3 scripts/tdq_team.py evidence merge",
            "Flush findings whenever Weighted Burden [TDQ:DOC] triggers so /compact never drops context",
            "Draft converged findings straight into docs/tdq/reports/<slug>.md; run escalate-to-build --by if product code edits are required",
            "All tasks [x] -> run set phase=qc",
        ],
        "done_when": "All tasks [x], evidence merged, report draft ready",
        "forbidden": "Editing product files without escalate-to-build --by, or writing evidence.jsonl directly from workers",
    },
    "qc": {
        "entry": "Investigation findings and draft report are ready",
        "action": "Run QC-I1..I4 evidence audit and verify zero edits outside docs/tdq/",
        "cmd": "python3 scripts/tdq_state.py set phase=report",
        "checklist": [
            "QC-I1: verify 100% [EV-*] tags exist in evidence.jsonl, real path:line citations, zero placeholders",
            "QC-I2/I3: verify claim vs raw/<ev_id>.txt snapshot (never trust cached summaries) plus counterfactual pass",
            "QC-I4: label claims Verified | Single-source | Inferred | Unverified; record audit in docs/tdq/qc/<slug>.md",
            "Failsafe: check git diff --name-only — any modified file outside docs/tdq/ triggers QC-F1 + QC-F4",
        ],
        "done_when": "QC-I1..I4 PASS with disk evidence and clean scope",
        "forbidden": "Running full product test suite when git diff stays inside docs/tdq/, or trusting cached summaries over raw snapshots",
    },
    "quick_analyze": {
        "entry": "lane = quick, work_kind = investigate, phase = analyze",
        "action": "Record 2-3 hypotheses in brief and write mini-plan (<=60L, tol 65L)",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Skim surface entrypoints via LSP/grep and record 2-3 hypotheses in docs/tdq/brief/<slug>.md",
            "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L: hypotheses, sources, QC-I1..I4 DoD)",
            "Proceed directly to approval invite (skip Archify flow preview for investigate)",
        ],
        "done_when": "Hypotheses and mini-plan <=60L (tolerance 65L) ready",
        "forbidden": "Running full deep investigation inside analyze or rendering Archify flow preview",
    },
    "quick": {
        "entry": "lane = quick, work_kind = investigate",
        "action": "Mini-plan (<=60L, tol 65L) -> approve quick -> investigate & draft -> QC-I1..I4",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L), ask QC level, STOP for approval (no Archify flow preview)",
            "After approve quick: append working log, mark [~] -> investigate -> log evidence/raw snapshots -> flip [x]",
            "Draft directly into docs/tdq/reports/<slug>.md, run QC-I1..I4 (failsafe QC-F1..F4 only if git diff touches outside docs/tdq/)",
            "QC passes -> set phase=report, render single final Archify HTML, then set phase=idle",
        ],
        "done_when": "quick_approved, log, QC-I1..I4 PASS, phase=report",
        "forbidden": "Rendering Archify flow preview before approval, or touching product files without escalate-to-build --by",
    },
}


# How the `codex` mode learns whether it is selectable. state.py is the source of
# truth for the workflow and MUST NOT depend on the Codex layer (tests/test_kien_truc
# pins that), so the probe runs tdq_codex.py as a SUBPROCESS and is injectable —
# every test passes its own instead of depending on what the machine has installed.
CODEX_CHECK_REL = os.path.join("scripts", "tdq_codex.py")
CODEX_CHECK_TIMEOUT = 60


def _probe_codex(cwd=None):
    """-> (chon_duoc, ly_do). Never raises: an unreachable Codex layer is a
    "not selectable" answer with a reason, not a crash of the mode gate."""
    root = cwd or resolve_project_dir(os.getcwd())
    script = os.path.join(root, CODEX_CHECK_REL)
    if not os.path.exists(script):
        return False, "chưa có tầng CLI Codex (scripts/tdq_codex.py)"  # i18n-allow
    try:
        kw = {"capture_output": True, "text": True, "encoding": "utf-8",
              "timeout": CODEX_CHECK_TIMEOUT, "stdin": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        proc = subprocess.run(
            [sys.executable, script, "check", "--json"], **kw)
        data = json.loads(proc.stdout or "{}")
    except Exception as exc:  # noqa: BLE001 - any failure is the same answer
        return False, f"không hỏi được tầng Codex: {type(exc).__name__}"  # i18n-allow
    if data.get("chay_duoc"):
        return True, ""
    return False, data.get("ly_do") or "Codex không chạy được trên máy này"  # i18n-allow


def liet_ke_modes(kiem_codex=None, cwd=None):
    """The ONE list the mode gate is built from — four fields per mode.

    Two modes are always selectable because they need nothing but this repo;
    `codex` needs a working external CLI, so it carries a reason when it is not.
    """
    if kiem_codex is None:
        def kiem_codex():
            return _probe_codex(cwd)
    rows = []
    for ma in VALID_MODES:
        if ma == "codex":
            chon_duoc, ly_do = kiem_codex()
        else:
            chon_duoc, ly_do = True, ""
        rows.append({"ma": ma, "nhan": MODE_LABELS[ma],
                     "chon_duoc": bool(chon_duoc), "ly_do": ly_do or ""})
    return rows


def phase_row(state):
    """The PHASE_TABLE row to DISPLAY for the current state.

    Unlike `phase_key`, this function knows `work_kind` and `implement_mode`.
    When `work_kind` is `investigate`, it looks up `INVESTIGATE_PHASE_ROWS`
    first without modifying `PHASE_TABLE` or `MODE_ROWS` for `build`.
    """
    key = phase_key(state)
    if work_kind_hieu_luc(state, warn=False) == "investigate":
        inv_row = INVESTIGATE_PHASE_ROWS.get(key)
        if inv_row is not None:
            return inv_row
    if key == "implement":
        row = MODE_ROWS.get(effective_mode(state or {}, warn=False))
        if row is not None:
            return row
    return PHASE_TABLE[key]


# ------------------------------------------------------------------ next

def _mark(approved, registered):
    if approved:
        return "✔"
    return "⏳ awaiting approval" if registered else "—"


# 32-char display cap so `Project: <path>` never overflows the 600-char SessionStart header.
TRAN_DUONG_HIEN_THI = 32


def duong_hien_thi(duong, tran=TRAN_DUONG_HIEN_THI):
    """Return a compact display path capped at `tran` chars (full path stays in STATE.md)."""
    day_du = os.path.abspath(duong)
    if len(day_du) <= tran:
        return day_du
    phan = day_du.replace("\\", "/").rstrip("/").split("/")
    # Try last two path segments first, then fall back to the final directory name.
    for so_doan in (2, 1):
        gon = "…/" + "/".join(phan[-so_doan:])
        if len(gon) <= tran:
            return gon
    # Even the leaf directory name exceeds `tran` -> trim from the start, keep the suffix.
    return "…" + gon[-(tran - 1):]


def next_headline(cwd, state):
    """Line 1 of `next` — also the entire output of `next --brief`."""
    if not state or not state.get("active_request"):
        return f"[TDQ:NEXT] no request · phase idle · Project: {duong_hien_thi(cwd)}"
    kind_suffix = " · kind:inv" if work_kind_hieu_luc(state, warn=False) == "investigate" else ""
    # phase_key, not the raw phase: lane quick keeps phase=idle while work is still
    # left — printing "idle" makes the model think it is done (QC1.1).
    return (f"[TDQ:NEXT] {state.get('active_request')} · lane {effective_lane(state, warn=False) or '?'} "
            f"· phase {phase_key(state)} · Project: {duong_hien_thi(cwd)}{kind_suffix}")


LECH_PHASES = ("qc", "report")   # phases where `next` surfaces pending spec deviations
LECH_SHOW_MAX = 3                # items listed in full; the rest → `lech list` (20-line cap)


def _cut(value, limit=60):
    text = " ".join(str(value if value is not None else "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _lech_block(pending):
    """Lines for `next` (full mode): every pending deviation + the approval question."""
    out = [f"Pending spec deviations ({len(pending)}) — ask the user to approve or reject each:"]
    for m in pending[:LECH_SHOW_MAX]:
        out.append(f"  #{m.get('id')} {_cut(m.get('q'), 8)}: {_cut(m.get('nguong'))} "
                   f"→ measured {_cut(m.get('do'))} · applied: {_cut(m.get('chon'))}")
    if len(pending) > LECH_SHOW_MAX:
        out.append(f"  … +{len(pending) - LECH_SHOW_MAX} more: python3 scripts/tdq_state.py lech list")
    out.append('  Decide: python3 scripts/tdq_state.py lech duyet|lech bac <id> --by "<user words>"'
               " · rejected → fix task + set phase=implement")
    return out


TRON_BO_PHASES = ("implement", "qc")   # phases where `next` warns about a full suite over budget


def _tron_bo_vuot(cwd, state):
    """(runs, budget) when the request's full-suite runs exceed the budget, else None.

    Reads `<cwd>/docs/tdq/.tdq-test.jsonl` directly (avoiding `import tdq_test`)
    with identical semantics to `tdq_test.dem()`, failing OPEN on any error."""
    if phase_key(state) not in TRON_BO_PHASES:
        return None
    req = state.get("active_request")
    if not isinstance(req, str) or not req:
        return None
    tdq_test_mod = sys.modules.get("tdq_test")
    if tdq_test_mod is not None:
        try:
            counts = tdq_test_mod.dem_repo(cwd, req)
            runs, budget = counts["tron_bo"], counts["ngan_sach"]
            return (runs, budget) if runs > budget else None
        except Exception:
            return None
    path = os.path.join(cwd, "docs", "tdq", ".tdq-test.jsonl")
    if not os.path.isfile(path):
        return None
    runs, red = 0, False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "tron-bo" not in line or req not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(row, dict) and row.get("request") == req
                        and row.get("kind") == "tron-bo"
                        and row.get("action") not in {"reused", "joined"}):
                    runs += 1
                    red = red or row.get("ok") is False
    except OSError:
        return None
    budget = 3 if red else 2
    return (runs, budget) if runs > budget else None


def render_next(cwd, state, brief=False, compact=False):
    """The 5-part block (spec §2.2), at most 20 lines.

    brief=True   → exactly the 1 headline (used by UserPromptSubmit, every turn).
    compact=True → no checklist, plus a pointer to the `next` command (used by
                   SessionStart, where the cap is 600 characters and the rule line
                   must sit on top — see tdq-dispatch SessionStart).
    """
    if state and state.get("active_request"):
        effective_lane(state)          # warns (with recovery hints) on a bad enum
        effective_phase(state)
        work_kind_hieu_luc(state)
    head = next_headline(cwd, state)
    pending = lech_cho(state) if phase_key(state) in LECH_PHASES else []
    short = (f"{len(pending)} pending spec deviation(s) → "
             "python3 scripts/tdq_state.py lech list") if pending else ""
    over = _tron_bo_vuot(cwd, state) if state and state.get("active_request") else None
    if over:
        head = f"{head} · full suite {over[0]}/{over[1]}"
    if brief:
        return f"{head} · {short}" if short else head
    row = phase_row(state)
    lines = [head, f"Lean level: {muc_gat_hieu_luc(state)}",
             f"QC level: {muc_qc_hieu_luc(state)}",
             f"Next: {row['action']}", "Command:", f"  {row['cmd']}"]
    if compact:
        lines.append("Full checklist: python3 scripts/tdq_state.py next")
    else:
        lines.append("Checklist (copy into your answer, tick as you go):")
        lines += [f"- [ ] {item}" for item in row["checklist"]]
    lines.append(f"Done when: {row['done_when']}")
    if over and not compact:
        lines.append(f"Full test suite ran {over[0]} times this request (budget {over[1]}): "
                     "between steps run python3 scripts/tdq_test.py vung-cham; "
                     "the full suite belongs to the QC gates.")
    if pending and compact:
        lines.append(short)
    elif pending:
        lines += _lech_block(pending)
    if not compact and state and state.get("active_request") and phase_key(state) in ("analyze", "quick_analyze"):
        mem_line = _memory_digest_for_state(cwd, state)
        if mem_line:
            lines.append(mem_line)
        probes_summary = _runtime_probes_summary(cwd)
        if probes_summary:
            lines.append(f"Active domain probes: {probes_summary}")
    # Stays RELATIVE here on purpose: callers cap this text (SessionStart: 600 characters), and
    # absolute paths added before the cap get the block cut short. Each caller rewrites paths
    # with `lenh_cho_project` AFTER its own cap — the CLI `next` and `session_start.py` do.
    return "\n".join(lines)


def render_state_md(cwd, state):
    """A markdown mirror of at most 30 lines for an agent/user to read (spec §2.3.1)."""
    state = state or default_state()
    lane = effective_lane(state, warn=False)
    row = phase_row(state)
    spec = state.get("spec_file") or "(none)"
    if state.get("spec_file"):
        spec += " — " + ("✔ approved" if state.get("spec_approved") else "⏳ awaiting approval")
    plan = state.get("plan_file") or "(none)"
    if state.get("plan_file"):
        plan += " — " + ("✔ approved" if state.get("plan_approved") else "⏳ awaiting approval")
    quick = "✔ approved" if state.get("quick_approved") else "⏳ awaiting approval"
    next_cmd = row["cmd"].replace("python3 scripts/tdq_state.py ", "tdq state ")
    lines = [
        "# TDQ STATE (generated — do not hand-edit)",
        f"Updated: {state.get('updated_at') or now_iso()} · Project: {os.path.abspath(cwd)} · schema 6",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Request | {state.get('active_request') or '(none)'} |",
        f"| Work kind | {work_kind_hieu_luc(state, warn=False)} |",
        f"| Lane | {lane or '(not chosen)'} |",
        f"| Phase | {effective_phase(state, warn=False)} |",
        f"| Spec | {spec} |",
        f"| Plan | {plan} |",
        f"| Quick approval | {quick if lane == 'quick' else '(not applicable)'} |",
        f"| Doc language | {state.get('doc_lang') or DEFAULT_DOC_LANG} |",
        f"| Lean level | {muc_gat_hieu_luc(state)} |",
        f"| QC level | {muc_qc_hieu_luc(state)} |",
        f"| Run mode | {effective_mode(state, warn=False) or '(not settled)'} |",
        "",
        "## Where we are",
        f"{row['entry']}. Forbidden: {row['forbidden']}.",
        "",
        "## What comes next",
        row["action"] + ".",
        "```",
        next_cmd,
        "```",
        f"Done when: {row['done_when']}",
        "",
        "> Write state only through `tdq state` (fallback: `python3 scripts/tdq_state.py …`). Unsure where you stand → run `tdq state next`.",
        "",
    ]
    return lenh_cho_project("\n".join(lines), cwd)


# ------------------------------------------------------------------ turn log

def turn_log_append(cwd, kind, session=None, **fields):
    """Append one event to the turn log under sidecar lock. I/O error → swallowed."""
    row = {"ts": now_iso(), "session": session or "", "kind": kind}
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


TURN_STALE_SECONDS = 6 * 3600


def _row_age_ok(row):
    try:
        ts = datetime.fromisoformat(row.get("ts", ""))
    except (ValueError, TypeError):  # A18: a numeric/None ts must not kill the hook
        return False
    if ts.tzinfo is None:
        ts = ts.astimezone()
    return (datetime.now(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds() <= TURN_STALE_SECONDS


def turn_log_read(cwd, session=None):
    """Events of the current session, skipping rows older than 6 hours (RR12)."""
    rows = []
    try:
        with open(turn_log_path(cwd), "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                if session is not None and row.get("session") != session:
                    continue
                if not _row_age_ok(row):
                    continue
                rows.append(row)
    except OSError:
        return []
    return rows


def turn_log_clear(cwd, session):
    """Drop this session's rows (at turn start). Other sessions' rows are kept."""
    path = turn_log_path(cwd)
    try:
        with open(path, "r", encoding="utf-8") as f:
            kept = []
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("session") == session:
                    continue
                if isinstance(row, dict) and not _row_age_ok(row):
                    continue
                kept.append(line if line.endswith("\n") else line + "\n")
    except OSError:
        return
    try:
        _atomic_write(path, "".join(kept))
    except OSError:
        pass


# ---------------------------------------------------------- context dedupe

PROMPT_CONTEXT_REL = os.path.join("docs", "tdq", ".tdq-prompt-last.json")


def prompt_context_path(cwd):
    return os.path.join(cwd, PROMPT_CONTEXT_REL)
def prompt_context_last(cwd, session):
    """Digest of the [TDQ:...] block printed last turn for this session, None if there is none."""
    try:
        with open(prompt_context_path(cwd), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("session") != session:
        return None
    return data.get("digest")


def prompt_context_save(cwd, session, digest):
    """Store the digest just printed — turn_log_clear never touches this file
    (dedupe must survive ACROSS turns, unlike the turn log wiped at each turn start)."""
    path = prompt_context_path(cwd)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _atomic_write(path, json.dumps({"session": session, "digest": digest}, ensure_ascii=False))
    except OSError:
        pass


# ------------------------------------------------------------------- CLI

def _parse_value(raw):
    lowered = raw.lower()
    if lowered == "null":
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return raw


DONE_PHASES = {"idle", "report"}


def _unfinished(state):
    """An unfinished request: not yet at a terminal phase, or some gate already approved."""
    if state.get("phase") not in DONE_PHASES:
        return True
    return any(state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved"))


def _parse_exclude_op_csv(value, existing):
    """Parse one --exclude-op CSV value, validate keys lazily, and append unique keys."""
    if not value.strip():
        _fail("--exclude-op requires at least one operation key.")
    tokens = [tok.strip().lower() for tok in value.split(",") if tok.strip()]
    if not tokens:
        _fail("--exclude-op requires at least one operation key.")
    import tdq_plan_scaffold
    for tok in tokens:
        err = tdq_plan_scaffold.validate_protected_op_key(tok)
        if err:
            _fail(f"Invalid --exclude-op key {tok!r}: {err}")
        if tok not in existing:
            existing.append(tok)


def _apply_approve_value_flag(opts, flag, value):
    """Apply one value-taking flag to parsed approve options."""
    if flag == "--bo-qua-do":
        if not value.strip():
            _fail("--bo-qua-do needs the user's reason — an empty reason is refused.")
        opts["bo_qua_do"] = value.strip()[:BY_MAX]
    elif flag == "--bo-qua-archify":
        if not value.strip():
            _fail("--bo-qua-archify needs the user's reason — an empty reason is refused.")
        opts["bo_qua_archify"] = value.strip()[:BY_MAX]
    elif flag == "--no-ask-reason":
        opts["no_ask_reason"] = _normalize_no_ask_reason(value)
    elif flag == "--expected-sha":
        opts["expected_sha"] = value.strip().lower()
    elif flag == "--exclude-op":
        _parse_exclude_op_csv(value, opts["exclude_ops"])
    elif flag == "--mode":
        # Through normalize_mode: the labels shown at gate mode ("inline",
        # "sub-agent implement") must land as the machine identifier.
        mode = normalize_mode(value)
        if mode is None:
            _fail("Invalid mode (" + " | ".join(VALID_MODES) + ").")
        opts["mode"] = mode
    else:
        opts["by"] = value[:BY_MAX]


def _parse_approve_args(rest):
    """Parse `approve` CLI arguments. Fails only on genuinely wrong syntax."""
    if not rest:
        _fail("Missing approval target (spec|plan|quick).")
    if rest[0] == "diagram":
        _fail(LOI_SO_DO_DA_GO)
    target = rest[0]
    # Aliases of lane quick: typing "approve nhanh" also writes the quick_* keys.
    if target not in APPROVE_TARGETS and normalize_lane(target) == "quick":
        target = "quick"
    if target not in APPROVE_TARGETS:
        _fail(f"Invalid approval target: {target} "
              "(spec|plan|quick, aliases of quick: nhanh|express)")  # i18n-allow
    opts = {
        "mode": None, "by": None, "bo_qua_do": None, "bo_qua_archify": None,
        "no_ask_reason": None,
        "expected_sha": None, "strict": False, "legacy": False, "exclude_ops": [], "no_preapprove": False,
    }
    value_flags = ("--mode", "--by", "--bo-qua-do", "--bo-qua-archify", "--no-ask-reason", "--expected-sha", "--exclude-op")
    i = 1
    while i < len(rest):
        flag = rest[i]
        if flag == "--no-qc":
            _fail("Flag --no-qc was removed on 2026-09-23 — the QC level is a state key now: "
                  "run `python3 scripts/tdq_state.py set muc_qc=off` instead "
                  "(levels: lite|full|ultra|off).")
        if flag in value_flags:
            if i + 1 >= len(rest):
                _fail(f"Missing value for {flag}")
            _apply_approve_value_flag(opts, flag, rest[i + 1])
            i += 2
        elif flag == "--strict":
            opts["strict"] = True
            i += 1
        elif flag == "--legacy":
            opts["legacy"] = True
            i += 1
        elif flag == "--no-preapprove":
            opts["no_preapprove"] = True
            i += 1
        elif opts["mode"] is None and normalize_mode(flag):
            opts["mode"] = normalize_mode(flag)
            i += 1
        else:
            _fail(f"Invalid argument: {flag}")
    if opts["strict"] and opts["legacy"]:
        _fail("Cannot combine --strict and --legacy.")
    return (target, opts["mode"], opts["by"], opts["bo_qua_do"], opts["bo_qua_archify"],
            opts["expected_sha"], opts["strict"], opts["legacy"], opts["exclude_ops"], opts["no_preapprove"],
            opts["no_ask_reason"])


def _doc_target_sha256(path, target):
    """Hash spec via `sha256_noi_dung` and plan via `canonical_plan_sha256`."""
    return canonical_plan_sha256(path) if target == "plan" else sha256_noi_dung(path)


def _file_changed_since_approval(cwd, state, target):
    """True when the spec/plan file changed since it was approved."""
    if target not in ("spec", "plan"):
        return False
    old = state.get(f"{target}_sha256")
    rel = state.get(f"{target}_file")
    if not old or not rel:
        return False
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        return _doc_target_sha256(path, target) != old
    except OSError:
        return False


def _slug_prefix_at_least_v242(text):
    """Return True when `text` starts with YYYY-MM-DD-HHMM >= OPT_V242_MOC."""
    return bool(text and re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", text)) and text[:15] >= OPT_V242_MOC


def _quick_r14_text(text):
    """Map non-fenced `## DoD`/`## Definition of Done` headings to `## 6. DoD` for R14."""
    dod_re = re.compile(r"(?i)^##\s+(?:dod|definition of done|định nghĩa xong)\b.*")  # i18n-allow
    fence_re = re.compile(r"^\s*```")
    fenced = False
    out = []
    for line in text.splitlines():
        if fence_re.match(line):
            fenced = not fenced
            out.append(line)
        elif not fenced and dod_re.match(line):
            out.append("## 6. DoD")
        else:
            out.append(line)
    return "\n".join(out)


def _r14_target_doc(cwd, state, target):
    """Resolve (rel_path, lint_file_name, text) for R14 checking, or None if exempted."""
    if target == "spec":
        if effective_lane(state) != "full" or not state.get("spec_file"):
            return None
        rel = state["spec_file"]
        path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
        try:
            with open(path, encoding="utf-8-sig") as f:
                return rel, os.path.basename(path), f.read()
        except (OSError, UnicodeDecodeError):
            return None
    if target != "quick" or effective_lane(state) != "quick" or work_kind_hieu_luc(state) == "investigate":
        return None
    req = state.get("active_request")
    rel = state.get("plan_file") or (os.path.join("docs", "tdq", "plan", f"{req}.md") if req else None)
    if not rel:
        return None
    base = os.path.basename(rel)
    if re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", base):
        if not _slug_prefix_at_least_v242(base):
            return None
        lint_name = base
    elif _slug_prefix_at_least_v242(req):
        lint_name = f"{req}.md"
    else:
        return None
    text = _resolve_plan_text_for_approve(cwd, state, "quick")
    return (rel, lint_name, _quick_r14_text(text)) if text is not None else None


def _r14_findings(text, lint_name):
    """-> [(line, msg)] from doc_lint R14 on prepared text; [] whenever the check cannot run."""
    try:
        import doc_lint
        return list(doc_lint.r14_loi(text, lint_name))
    except Exception as exc:  # noqa: BLE001 — fail open on purpose
        _warn(f"R14 check skipped — doc_lint failed ({type(exc).__name__}); approving without it.")
        return []


def _r14_gate(cwd, state, target, bo_qua_do):
    """Measured R14 gate on `approve spec` (full) and `approve quick` (>= OPT_V242_MOC)."""
    if target not in ("spec", "quick"):
        return
    state["spec_bo_qua_do"] = None
    doc = _r14_target_doc(cwd, state, target)
    if doc is None:
        return
    rel, lint_name, text = doc
    loi = _r14_findings(text, lint_name)
    if not loi:
        return
    if bo_qua_do:
        state["spec_bo_qua_do"] = {"ly_do": bo_qua_do, "at": now_iso(), "so_loi": len(loi)}
        _warn(f"R14: {len(loi)} threshold row(s) in {rel} lack a prior measurement or a "
              "fallback — approved anyway via --bo-qua-do (reason recorded in spec_bo_qua_do).")
        return
    for line, msg in loi:
        print(f"{rel}:{line}: [R14] {msg}", file=sys.stderr)
    print("Measure each threshold (Đo trước) and pick a fallback (Dự phòng nếu trượt), "  # i18n-allow
          "or the user may pass --bo-qua-do \"<reason>\".", file=sys.stderr)
    _warn(f"approve {target} refused by R14: {len(loi)} finding(s) in {rel} — {target}_approved unchanged.")
    sys.exit(1)


ARCHIFY_MOC = "2026-11-09-0143"
OPT_V242_MOC = "2026-12-08-2113"
R21_MOC = "2026-12-13-0000"
VALID_NO_ASK_REASONS = ("prd", "deterministic", "followup")


def _slug_at_least_r21(slug):
    """Return True when slug starts with YYYY-MM-DD-HHMM >= R21_MOC."""
    return bool(slug and isinstance(slug, str) and re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", slug)) and slug[:15] >= R21_MOC


def _normalize_no_ask_reason(raw):
    """Validate and normalize --no-ask-reason into prd|deterministic|followup."""
    clean = str(raw or "").strip().lower()
    if clean not in VALID_NO_ASK_REASONS:
        _fail("Invalid --no-ask-reason (expected prd|deterministic|followup).")
    return clean


def _runtime_probes_summary(cwd):
    """Read up to 3 domain diagnostic probes from .tdq-runtime/domain-probes.json (<= 280 B)."""
    path = os.path.join(cwd, "docs", "tdq", ".tdq-runtime", "domain-probes.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return ""
    probes = data.get("probes") if isinstance(data, dict) else None
    if not isinstance(probes, list):
        return ""
    items = [p.strip() for p in probes if isinstance(p, str) and p.strip()][:3]
    if not items:
        return ""
    joined = "; ".join(items)
    out = []
    used = 0
    for ch in joined:
        ch_b = len(ch.encode("utf-8"))
        if used + ch_b > 277:
            out.append("...")
            break
        out.append(ch)
        used += ch_b
    return "".join(out)


def _sum_analyze_chat_turns(cwd, slug):
    """Sum analyze_chat_turns across .tdq-runtime/turn-meta-*.json matching slug."""
    rt_dir = os.path.join(cwd, "docs", "tdq", ".tdq-runtime")
    if not os.path.isdir(rt_dir):
        return 0
    total = 0
    try:
        names = os.listdir(rt_dir)
    except OSError:
        return 0
    for name in names:
        if not (name.startswith("turn-meta-") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(rt_dir, name), encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get("analyze_request_slug") == slug:
            turns = meta.get("analyze_chat_turns", 0)
            if isinstance(turns, int) and not isinstance(turns, bool) and turns > 0:
                total += turns
    return total


def _refuse_gate(msg):
    """Print gate refusal to stderr, log warning, and exit with status 1."""
    print(msg, file=sys.stderr)
    _warn(msg)
    sys.exit(1)


def _brief_matches_active_slug(cwd, slug, brief_rel):
    """Return True only when brief_rel resolves to docs/tdq/brief/<slug>.md inside cwd."""
    expected = os.path.normpath(os.path.join(os.path.abspath(cwd), "docs", "tdq", "brief", f"{slug}.md"))
    actual = os.path.normpath(os.path.abspath(brief_rel if os.path.isabs(brief_rel) else os.path.join(cwd, brief_rel)))
    if os.path.normcase(actual) == os.path.normcase(expected):
        return True
    return os.path.normcase(os.path.realpath(actual)) == os.path.normcase(os.path.realpath(expected))


def _check_brief_exists_for_set(cwd, state, value):
    """Verify brief_file matches active_request slug and exists on disk when >= R21_MOC."""
    if not value or not _slug_at_least_r21(state.get("active_request")):
        return
    slug = state.get("active_request") or "<slug>"
    if not _brief_matches_active_slug(cwd, slug, value):
        _refuse_gate(
            f"brief_file must point to docs/tdq/brief/{slug}.md for active_request {slug} (got: {value})."
        )
    path = value if os.path.isabs(value) else os.path.join(cwd, value)
    if not os.path.isfile(path):
        _refuse_gate(
            f"Brief file not found on disk: {value}. "
            f"Write docs/tdq/brief/{slug}.md before registering brief_file."
        )


def _check_chat_turn_or_exemption(cwd, slug, brief_rel, skip, gate_name, no_ask_reason):
    """Verify analyze_chat_turns >= 1 or matching Verified Exemption tag + --no-ask-reason."""
    if _sum_analyze_chat_turns(cwd, slug) >= 1:
        return
    if no_ask_reason:
        if skip and skip[0] == no_ask_reason:
            _info(f"{gate_name}: verified exemption --no-ask-reason {no_ask_reason} matched {brief_rel}.")
            return
        _refuse_gate(
            f"{gate_name} refused: --no-ask-reason {no_ask_reason} requires a matching "
            f"`<!-- interview-skip: {no_ask_reason} — <reason >= 20 chars> -->` tag and >= 2 entries "
            f"in `### Giả định & Bẫy` inside {brief_rel}."  # i18n-allow
        )
    if skip:
        _refuse_gate(
            f"{gate_name} refused: analyze_chat_turns == 0 for {slug}. Brief declares "
            f"`<!-- interview-skip: {skip[0]} -->` — rerun with `--no-ask-reason {skip[0]}` "
            "or complete >= 1 plain-chat interview turn."
        )
    _refuse_gate(
        f"{gate_name} refused: analyze_chat_turns == 0 for {slug}. Conduct >= 1 plain-chat interview "
        "round with the user, OR record a Verified Exemption (`<!-- interview-skip: prd|deterministic|followup "
        "— <reason >= 20 chars> -->` + >= 2 risks in `### Giả định & Bẫy`) and pass `--no-ask-reason <type>`."  # i18n-allow
    )


def _chan_brief_interview_gate(cwd, state, gate_name, no_ask_reason=None):
    """Enforce R21 Brief + plain-chat interview turn (or verified exemption) for slugs >= R21_MOC."""
    slug = state.get("active_request")
    if not _slug_at_least_r21(slug):
        return
    brief_rel = (state.get("brief_file") or "").strip() if isinstance(state.get("brief_file"), str) else ""
    if not brief_rel:
        _refuse_gate(
            f"{gate_name} refused: brief_file is not registered for {slug}. "
            f"Write docs/tdq/brief/{slug}.md and run: tdq state set brief_file=docs/tdq/brief/{slug}.md"
        )
    if not _brief_matches_active_slug(cwd, slug, brief_rel):
        _refuse_gate(
            f"{gate_name} refused: brief_file must point to docs/tdq/brief/{slug}.md for {slug} (got: {brief_rel})."
        )
    brief_path = brief_rel if os.path.isabs(brief_rel) else os.path.join(cwd, brief_rel)
    if not os.path.isfile(brief_path):
        _refuse_gate(f"{gate_name} refused: Brief file not found on disk: {brief_rel}. Write docs/tdq/brief/{slug}.md first.")
    try:
        with open(brief_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        _refuse_gate(f"{gate_name} refused: Cannot read Brief file: {brief_rel}.")
    doc_lint = _import_doc_lint()
    if doc_lint is None:
        _refuse_gate(f"{gate_name} refused: doc_lint module unavailable to enforce R21 Brief gate.")
    errs = doc_lint.r21_loi(text.splitlines(), brief_rel, enforce_always=True)
    if errs:
        for line_no, msg in errs:
            print(f"{brief_rel}:{line_no}: [R21] {msg}", file=sys.stderr)
        _refuse_gate(f"{gate_name} refused by R21 Brief gate: fix the Brief findings above before continuing.")
    skip = doc_lint.brief_has_interview_skip(text)
    _check_chat_turn_or_exemption(cwd, slug, brief_rel, skip, gate_name, no_ask_reason)


def _archify_bat_buoc(state):
    """Return True when active_request is a valid slug at or after ARCHIFY_MOC."""
    slug = (state or {}).get("active_request")
    if not slug or not isinstance(slug, str):
        return False
    if not re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", slug):
        return False
    return slug[:15] >= ARCHIFY_MOC


def _archify_paths_and_hint(cwd, state, target):
    """Return (doc_rel, man_rel, doc_path, man_path, render_cmd) or None if skipped."""
    slug = state.get("active_request")
    if target == "spec":
        doc_rel = state.get("spec_file")
        if not doc_rel:
            return None
        man_rel = os.path.join("docs", "tdq", "spec", f"{slug}-preview.manifest.json")
        cmd = (
            f"Render preview command: python3 scripts/tdq_archify.py render --candidate <cand> "
            f"--out docs/tdq/spec/{slug}-preview.html --document {doc_rel} --type drilldown"
        )
    else:
        doc_rel = os.path.join("docs", "tdq", "plan", f"{slug}.md")
        man_rel = os.path.join("docs", "tdq", "plan", f"{slug}-flow.manifest.json")
        cmd = (
            f"Render flow command: python3 scripts/tdq_archify.py render --candidate <cand> "
            f"--out docs/tdq/plan/{slug}-flow.html --document {doc_rel} --type flow"
        )
    doc_path = doc_rel if os.path.isabs(doc_rel) else os.path.join(cwd, doc_rel)
    man_path = man_rel if os.path.isabs(man_rel) else os.path.join(cwd, man_rel)
    return doc_rel, man_rel, doc_path, man_path, cmd


def _archify_gate(cwd, state, target, bo_qua):
    """Archify gate for approve spec (full lane); quick lane is exempt from flow preview."""
    if target in ("plan", "quick") or not _archify_bat_buoc(state):
        return
    if target == "spec" and effective_lane(state) != "full":
        return
    if work_kind_hieu_luc(state) == "investigate":
        _info(
            f"Archify pre-approval preview waived for work_kind=investigate (target={target}); "
            "final report Archify gate remains active."
        )
        return
    resolved = _archify_paths_and_hint(cwd, state, target)
    if resolved is None:
        return
    doc_rel, man_rel, doc_path, man_path, render_cmd = resolved
    try:
        import tdq_archify
        res = tdq_archify.verify_document_and_manifest(doc_path, man_path, project=cwd)
        status, reasons = res.get("status"), res.get("reasons", [])
    except Exception as exc:  # noqa: BLE001 — fail-open like R14
        _warn(f"Archify check skipped — tdq_archify failed ({type(exc).__name__}); approving without it.")
        return
    if status == "current":
        return
    if bo_qua:
        state["archify_bo_qua"] = {"ly_do": bo_qua, "at": now_iso(), "cong": target}
        _warn(f"Archify gate: {doc_rel} manifest status is {status} — "
              f"approved anyway via --bo-qua-archify (reason: {bo_qua}).")
        return
    print(f"Refusal: {doc_rel} Archify preview/flow is missing or not current (status: {status}).", file=sys.stderr)
    for r in reasons:
        print(f"  - {r}", file=sys.stderr)
    print(render_cmd, file=sys.stderr)
    print('Or bypass with user confirmation: --bo-qua-archify "<reason>"', file=sys.stderr)
    _warn(f"approve {target} refused by Archify gate ({status}): {man_rel} — approval unchanged.")
    sys.exit(1)


def _resolve_plan_text_for_approve(cwd, state, target):
    """Return UTF-8 plan text for target in ('plan', 'quick') when readable, else None."""
    if target == "plan":
        rel = state.get("plan_file")
    elif target == "quick":
        req = state.get("active_request")
        rel = state.get("plan_file") or (
            os.path.join("docs", "tdq", "plan", f"{req}.md") if req else None
        )
    else:
        return None
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    real_cwd = os.path.normcase(os.path.realpath(cwd))
    real_path = os.path.normcase(os.path.realpath(path))
    if real_path == real_cwd or not real_path.startswith(real_cwd + os.sep):
        return None
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _compute_preapprove_fields(cwd, state, target, exclude_ops, no_preapprove, fail_on_error=True):
    """Compute the 4 pre-approval descriptor keys for plan/quick, or None when omitted."""
    if target not in ("plan", "quick"):
        return None, False
    plan_text = _resolve_plan_text_for_approve(cwd, state, target)
    ops, ops_sha, errors = [], None, []
    if plan_text is not None:
        import tdq_plan_scaffold
        ops, ops_sha, errors = tdq_plan_scaffold.parse_protected_ops_section(plan_text)
    if errors:
        if fail_on_error:
            _fail("Invalid Protected Operations section in plan:\n"
                  + "\n".join(f"  - {e}" for e in errors))
        return None, True
    if not ops and not no_preapprove and not exclude_ops:
        return None, False
    exclude_set = set(exclude_ops)
    if no_preapprove:
        approved_ops, excluded_ops = [], list(ops)
    else:
        approved_ops = [op for op in ops if op not in exclude_set]
        excluded_ops = [op for op in ops if op in exclude_set]
    return {
        "pre_approved_ops": approved_ops,
        "pre_approved_ops_excluded": excluded_ops,
        "ops_section_sha256": ops_sha,
        "pre_approved_scope": "implement|qc",
    }, False


def _preapprove_changed_on_reapprove(cwd, state, target, exclude_ops, no_preapprove):
    """True when plan/quick pre-approval descriptor keys differ from stored state."""
    if target not in ("plan", "quick"):
        return False
    old_desc = state.get(f"{target}_descriptor")
    old_fields = None
    if isinstance(old_desc, dict) and "pre_approved_ops" in old_desc:
        old_fields = {
            "pre_approved_ops": old_desc.get("pre_approved_ops"),
            "pre_approved_ops_excluded": old_desc.get("pre_approved_ops_excluded"),
            "ops_section_sha256": old_desc.get("ops_section_sha256"),
            "pre_approved_scope": old_desc.get("pre_approved_scope"),
        }
    new_fields, has_errors = _compute_preapprove_fields(
        cwd, state, target, exclude_ops, no_preapprove, fail_on_error=False
    )
    return has_errors or old_fields != new_fields


def _doc_mode_tu_plan(plan_text):
    """Extract proposed 'main' or 'subagent' mode from the first 60 lines of a plan."""
    if not plan_text:
        return None
    line_re = re.compile(
        r"(?i)\b(?:mode thực thi|chế độ thực thi|execution mode|mode)\s*:\s*([^\n]+)"  # i18n-allow
    )
    val_re = re.compile(
        r"(?i)\b(sub[-\s]?agent(?:\s+implement)?|inline(?:\s+implement)?|main)\b"
    )
    for line in plan_text.splitlines()[:60]:
        m = line_re.search(line)
        if not m:
            continue
        raw = m.group(1).strip()
        head = re.split(r"[—·(,;]", raw, maxsplit=1)[0].split(" - ", 1)[0].strip()
        cleaned = head.strip("`*_ '\"")
        low = cleaned.lower()
        if low.startswith("<") or "<main|subagent" in low or raw.lower().startswith("<main|subagent"):
            continue
        vm = val_re.search(cleaned)
        if vm:
            return "subagent" if vm.group(1).lower().startswith("sub") else "main"
    return None


def _resolve_approve_mode(cwd, state, target, explicit_mode):
    """Settle implement_mode from explicit flag -> existing state -> plan header."""
    if explicit_mode:
        return explicit_mode
    if target in ("plan", "quick") and not effective_mode(state, warn=False):
        return _doc_mode_tu_plan(_resolve_plan_text_for_approve(cwd, state, target))
    return None


def _handle_already_approved(cwd, state, stamp, target, mode, exclude_ops, no_preapprove):
    """Handle idempotent re-approval when files and pre-approve fields are unchanged."""
    if not (state.get(f"{target}_approved")
            and not _file_changed_since_approval(cwd, state, target)
            and not _preapprove_changed_on_reapprove(cwd, state, target, exclude_ops, no_preapprove)):
        return False
    print(f"ℹ️ {target} was already approved at {state.get(f'{target}_approved_at')} — not recorded again, move on.")
    if mode and (state.get("implement_mode") != mode
                 or (target == "plan" and effective_phase(state, warn=False) == "mode")):
        state["implement_mode"] = mode
        if target == "plan" and effective_phase(state, warn=False) == "mode":
            state["phase"] = "implement"
            ghi_moc_phase(state, "implement")
        save(cwd, state, expect_updated_at=stamp)
        print(f"ℹ️ implement_mode updated to {mode}.")
    return True


def _emit_precondition_outcome(strict, target, lane, rel, has_active, lane_ok, order_ok, file_reg, file_ok):
    """Fail (--strict) or warn on missing approval preconditions."""
    emit = _fail if strict else _warn
    sfx = " (--strict)." if strict else "."
    if not has_active:
        msg = ("No TDQ request is open — run init first (--strict)."
               if strict else "No TDQ request is open — recording anyway, but you should run init first.")
        emit(msg)
    if not lane_ok:
        emit(f"Approving {target} while the request sits in lane {lane}{sfx}")
    if not order_ok:
        emit(f"Approving the plan while no spec approval is recorded — check the order{sfx}")
    if not file_reg:
        emit(f"{target}_file is not registered in state — cannot compute the sha256{sfx}")
    elif not file_ok:
        emit(f"Cannot read {rel} — skipping the sha256{sfx}")


def _check_approve_preconditions(cwd, state, target, expected_sha, strict, legacy=False):
    """Validate lane, order, file hash -> (lane, rel, actual_sha, assurance)."""
    lane = effective_lane(state)
    has_active = bool(state.get("active_request"))
    lane_ok = (lane == "quick") if target == "quick" else (lane == "full")
    order_ok = True if target != "plan" else bool(state.get("spec_approved"))
    file_reg, file_ok, actual_sha, rel = True, True, None, None
    if target in ("spec", "plan"):
        rel = state.get(f"{target}_file")
        if not rel:
            file_reg = False
        else:
            path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
            try:
                actual_sha = _doc_target_sha256(path, target)
                state[f"{target}_sha256"] = actual_sha
            except OSError:
                file_ok = False
    eff_strict = bool(strict or (has_active and not legacy))
    _emit_precondition_outcome(eff_strict, target, lane, rel, has_active, lane_ok, order_ok, file_reg, file_ok)
    if expected_sha and (actual_sha is None or actual_sha != expected_sha):
        _fail(f"Approval hash mismatch: expected {expected_sha}, computed {actual_sha}.")
    assurance = "cli-verified" if (has_active and lane_ok and order_ok and file_reg and file_ok) else "legacy-unverified"
    return lane, rel, actual_sha, assurance


def _sdd2_approve_spec_lint_gate(cwd, state, target, rel, bo_qua_do, legacy):
    """Run full doc_lint on spec_file when approving spec >= SDD2_MOC (unless --legacy)."""
    import tdq_verify
    slug = state.get("active_request") or ""
    if legacy or target != "spec" or not rel or not tdq_verify.is_sdd2_slug(slug):
        return
    spec_path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    if not os.path.isfile(spec_path):
        return
    doc_lint = _import_doc_lint()
    if doc_lint is None:
        _refuse_gate("approve spec refused: doc_lint unavailable for SDD 2.0 full spec lint.")
    errs = list(doc_lint.lint_file(spec_path))
    if bo_qua_do:
        errs = [e for e in errs if ": [R14] " not in e]
    if errs:
        for err in errs:
            print(err, file=sys.stderr)
        _refuse_gate(f"approve spec refused by doc_lint ({len(errs)} finding(s)) on {rel}.")


def _mint_sdd2_ledger_for_approve(cwd, state, slug, rel, plan_path, actual_sha):
    """Verify non-empty build ledger entries on >= SDD2_MOC and mint spec-ledger."""
    import tdq_verify
    if not (os.path.isfile(plan_path) and actual_sha):
        return None
    if work_kind_hieu_luc(state, warn=False) != "investigate" and effective_lane(state, warn=False) == "full":
        with open(plan_path, encoding="utf-8") as fh:
            entries = tdq_verify.extract_plan_ledger_spec(fh.read())["entries"]
        if not entries:
            _refuse_gate(
                f"approve plan refused: build plan {rel} (>= SDD2_MOC) has 0 verification entries "
                "(`Req: M<k>` + `Test:` or DoD `Q<n>`)."
            )
    _path, core_sha = tdq_verify.mint_spec_ledger(cwd, slug, rel, actual_sha)
    return core_sha


def _sdd2_approve_plan_gate(cwd, state, target, rel, actual_sha, legacy):
    """Run check-all + §2b ⊇ Chạm: on >= SDD2_MOC (unless --legacy) and mint spec-ledger."""  # i18n-allow
    import tdq_verify
    slug = state.get("active_request") or ""
    if target != "plan" or not rel or not tdq_verify.is_sdd2_slug(slug):
        return None
    plan_path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    if not legacy and os.path.isfile(plan_path):
        import tdq_plan_scaffold
        with open(plan_path, encoding="utf-8") as fh:
            plan_lines = fh.read().splitlines()
        spec_rel = state.get("spec_file") or tdq_plan_scaffold._resolve_plan_spec_path(
            plan_lines, plan_path, cwd, None
        )
        rc, errs = tdq_plan_scaffold.check_all(rel, root_dir=cwd, spec_path=spec_rel)
        if spec_rel and os.path.isfile(spec_rel if os.path.isabs(spec_rel) else os.path.join(cwd, spec_rel)):
            abs_spec = spec_rel if os.path.isabs(spec_rel) else os.path.join(cwd, spec_rel)
            if work_kind_hieu_luc(state, warn=False) != "investigate":
                errs.extend(tdq_verify.check_spec_2b_covers_plan_cham(abs_spec, plan_path))
        if rc != 0 or errs:
            for err in errs:
                print(err, file=sys.stderr)
            _refuse_gate(f"approve plan refused by SDD 2.0 check-all/§2b gate on {rel}.")
    return _mint_sdd2_ledger_for_approve(cwd, state, slug, rel, plan_path, actual_sha)


def _record_approval_fields(state, target, lane, rel, actual_sha, by, assurance, settled_mode, preapprove_fields, ledger_sha=None):
    """Persist approval timestamp, descriptor, implement_mode, and next phase."""
    now = now_iso()
    old_desc = state.get(f"{target}_descriptor") or {}
    version = (old_desc.get("version") or 0) + 1 if isinstance(old_desc, dict) else 1
    desc = {
        "target": target, "request": state.get("active_request"), "lane": lane,
        "file": rel, "sha256": actual_sha, "by": by, "at": now,
        "assurance": assurance, "version": version,
    }
    if preapprove_fields is not None:
        desc.update(preapprove_fields)
    if ledger_sha and target == "plan":
        desc["spec_ledger_sha256"] = ledger_sha
    state[f"{target}_approved"] = True
    state[f"{target}_approved_at"] = now
    state[f"{target}_approved_by"] = by
    state[f"{target}_descriptor"] = desc
    if settled_mode:
        state["implement_mode"] = settled_mode
    if target == "quick":
        state["phase"] = "implement"
        ghi_moc_phase(state, "implement")
    elif target == "plan":
        state["phase"] = "implement" if effective_mode(state, warn=False) else "mode"
        ghi_moc_phase(state, state["phase"])
    return now


def _cli_approve(cwd, rest):
    """Record user approval after running R21, R15, R14, Archify, SDD2, and pre-approve gates."""
    (target, mode, by, bo_qua_do, bo_qua_archify, expected_sha, strict, legacy,
     exclude_ops, no_preapprove, no_ask_reason) = _parse_approve_args(rest)
    state = load(cwd)
    if state is None:
        _warn("No state yet — building the default state then recording the approval. Run init first.")
        state = default_state()
    import tdq_verify
    if legacy and tdq_verify.is_sdd2_slug(state.get("active_request")):
        _refuse_gate("--legacy is restricted to historical requests prior to SDD2_MOC (2026-12-14-0000) and cannot be used on this request.")
    stamp = state.get("updated_at")
    if _handle_already_approved(cwd, state, stamp, target, mode, exclude_ops, no_preapprove):
        return
    reapproved = bool(state.get(f"{target}_approved"))
    lane, rel, actual_sha, assurance = _check_approve_preconditions(
        cwd, state, target, expected_sha, strict, legacy=legacy)
    if target == "quick":
        _chan_brief_interview_gate(cwd, state, "approve quick", no_ask_reason=no_ask_reason)
    _r15_gate_approve(cwd, state, target, lane)
    _r14_gate(cwd, state, target, bo_qua_do)
    _sdd2_approve_spec_lint_gate(cwd, state, target, rel, bo_qua_do, legacy)
    _archify_gate(cwd, state, target, bo_qua_archify)
    preapprove_fields, _ = _compute_preapprove_fields(cwd, state, target, exclude_ops, no_preapprove, fail_on_error=True)
    ledger_sha = _sdd2_approve_plan_gate(cwd, state, target, rel, actual_sha, legacy)
    settled_mode = _resolve_approve_mode(cwd, state, target, mode)
    now = _record_approval_fields(state, target, lane, rel, actual_sha, by, assurance, settled_mode, preapprove_fields, ledger_sha=ledger_sha)
    save(cwd, state, expect_updated_at=stamp)
    if not by:
        _warn("Missing --by \"<the user's exact words>\" — record it so who approved what stays checkable.")
    extra = f", mode {settled_mode}" if settled_mode else ""
    banner = f" · {_two_hat_banner(cwd, state)}" if state.get("active_request") else ""
    if reapproved:
        print(f"✅ {target} changed since the previous approval — recorded the user's re-approval at {now}{extra}, sha256 updated.{banner}")
    else:
        print(f"✅ Recorded the user's approval of {target} at {now}{extra}.{banner}")


def _chan_spec_chua_duyet(state):
    """Gate `plan`: the user must have approved the spec first.

    Until 2026-09-01 this door was guarded only by the diagram list, so removing
    the diagram phase left it wide open — a plan could be written before anyone
    approved the spec it is built on. `phases.md` has always stated the real
    condition (`spec_approved = true`); this is that sentence turned into code.
    """
    if state.get("spec_approved"):
        return
    _fail("The spec has not been approved yet. The user approves it in chat, then "
          "record it with `approve spec --by \"...\"` before moving to phase=plan.")


def _chan_worktree_con_mo(cwd, state=None):
    """Gate `qc`: an open row in the worktree ledger stops the phase from moving.

    QC is the last moment anyone still looks at this request. Let it through and the
    leftover worktree stays on disk forever — the exact drift this ledger exists to stop.
    A missing or corrupt ledger is NOT evidence of a leftover worktree, so it never
    blocks: a false block here would teach people to route around the gate.
    """
    try:
        import tdq_worktree_registry as so_wt
        slug = (state or {}).get("active_request") if state else None
        if not slug:
            s = load(cwd)
            slug = (s or {}).get("active_request")
        mo = so_wt.dong_mo(cwd, slug=slug)
    except Exception:
        return
    if not mo:
        return
    ten = ", ".join(f"{d.get('ma_task')} ({d.get('duong_dan')})" for d in mo)
    _fail(f"{len(mo)} worktree(s) still open: {ten}. "
          "Clean them up first: python3 scripts/tdq_team.py sweep --clean")


def _import_doc_lint():
    """Import doc_lint cleanly whether run as a script or package; None if unavailable."""
    try:
        import doc_lint
        return doc_lint
    except ImportError:
        pass
    try:
        from scripts import doc_lint  # type: ignore[no-redef]
        return doc_lint
    except Exception as exc:  # noqa: BLE001 — fail-open only when doc_lint cannot be imported
        _warn(f"R15 check skipped — doc_lint unavailable ({type(exc).__name__}).")
        return None


def _kiem_r15_plan(cwd, plan_path, lane):
    """Run doc_lint R15 pre-approval check on plans from R15_MOC onward; exit 1 on errors."""
    if not plan_path:
        return
    path = plan_path if os.path.isabs(plan_path) else os.path.join(cwd, plan_path)
    if not os.path.isfile(path):
        # Fail-open when quick has no plan file on disk (or plan_file is pre-registered).
        return
    doc_lint = _import_doc_lint()
    if doc_lint is None:
        return
    if hasattr(doc_lint, "_plan_sau_moc") and not doc_lint._plan_sau_moc(path):
        return
    errs = doc_lint.r15_loi(doc_lint.Doc(path), check_dir=False)
    if errs:
        detail = "\n".join(f"  - {e}" for e in errs)
        print(f"R15 pre-approval check failed on {plan_path}:\n{detail}", file=sys.stderr)
        _warn(f"R15 pre-approval gate blocked {plan_path} (lane={lane}): {len(errs)} finding(s).")
        sys.exit(1)


def _r15_gate_approve(cwd, state, target, lane):
    """Run R15 pre-approval check when approving plan or quick."""
    if target not in ("plan", "quick"):
        return
    req = state.get("active_request")
    cand_plan = state.get("plan_file") or (
        os.path.join("docs", "tdq", "plan", f"{req}.md") if req else None
    )
    _kiem_r15_plan(cwd, cand_plan, lane)


def _read_plan_lines(path):
    """Read lines from an existing plan file, or return None when missing/unreadable."""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return None


def _step_fence(fence_marker, line):
    """Advance markdown fence state for one line; return (new_marker, should_skip)."""
    m_fence = _FENCE.match(line)
    if m_fence:
        marker = m_fence.group(1)
        if fence_marker is None:
            return marker, True
        if marker == fence_marker:
            return None, True
        return fence_marker, True
    return fence_marker, fence_marker is not None


def _add_backtick_targets(text, targets):
    """Append deduplicated normalized backtick tokens from text into targets."""
    for target in re.findall(r"`([^`]+)`", text):
        clean = target.strip().replace("\\", "/")
        if clean and clean not in targets:
            targets.append(clean)


def _is_cham_label(clean_lower):
    """Return True when a lowered bullet starts with `chạm:` or `chạm / sinh ra:`."""  # i18n-allow
    for prefix in ("chạm", "cham"):  # i18n-allow
        if not clean_lower.startswith(prefix):
            continue
        rest = clean_lower[len(prefix):].lstrip()
        if rest.startswith(":"):
            return True
        if rest.startswith("/"):
            sub = rest[1:].lstrip()
            if sub.startswith("sinh ra") and sub[len("sinh ra"):].lstrip().startswith(":"):
                return True
    return False


def _extract_plan_targets(cwd, state):
    """Extract all target paths declared on single-line or multi-line `Chạm:` fields."""  # i18n-allow
    lines = _read_plan_lines(_plan_path(cwd, state))
    if not lines:
        return []
    targets, in_cham, cham_indent, fence_marker = [], False, 0, None
    for line in lines:
        fence_marker, skip = _step_fence(fence_marker, line)
        if skip or not line.strip():
            in_cham = False
            continue
        indent = len((line[:len(line) - len(line.lstrip(" \t"))]).expandtabs(4))
        clean = re.sub(r"^\s*[-*]\s*", "", line).replace("**", "").strip().lower()
        if _is_cham_label(clean):  # i18n-allow
            in_cham, cham_indent = True, indent
            _add_backtick_targets(line.split(":", 1)[1], targets)
        elif in_cham and indent > cham_indent:
            _add_backtick_targets(line.strip(), targets)
        else:
            in_cham = False
    return targets


def _chan_eval_plan_chua_co(cwd, state):
    """Gate `implement`: when eval_enabled, behavioral targets require a valid eval-plan."""
    if not state.get("eval_enabled"):
        return
    targets = _extract_plan_targets(cwd, state)
    if not targets:
        return
    try:
        import tdq_eval_contract
    except ImportError:
        return
    classification = tdq_eval_contract.classify_targets(targets)
    if not classification.get("requires_eval"):
        return
    plan_rel = state.get("eval_plan_file")
    if not plan_rel:
        _fail(
            "Target chạm thay đổi hành vi skill/hook/plugin nhưng chưa có eval-plan hợp lệ.\n"  # i18n-allow
            "Tạo hoặc đăng ký plan qua `python3 scripts/tdq_eval.py setup` rồi `set eval_plan_file=<path>`."  # i18n-allow
        )
    plan_path = plan_rel if os.path.isabs(plan_rel) else os.path.join(cwd, plan_rel)
    if not os.path.isfile(plan_path):
        _fail(f"File eval-plan không tồn tại: {plan_rel}")  # i18n-allow
    try:
        with open(plan_path, encoding="utf-8") as f:
            plan_data = json.load(f)
    except Exception as exc:
        _fail(f"Không đọc được eval-plan JSON ({plan_rel}): {exc}")  # i18n-allow
    val_res = tdq_eval_contract.validate_eval_plan(plan_data)
    if not val_res.get("valid"):
        _fail(f"eval-plan không hợp lệ: {', '.join(val_res.get('errors', []))}")  # i18n-allow


def _chan_eval_evidence_chua_co(cwd, state):
    """Gate `report`: when eval_enabled, behavioral targets require current Eval evidence."""
    if not state.get("eval_enabled"):
        return
    targets = _extract_plan_targets(cwd, state)
    if not targets:
        return
    try:
        import tdq_eval_contract
    except ImportError:
        return
    classification = tdq_eval_contract.classify_targets(targets)
    if not classification.get("requires_eval"):
        return
    plan_rel = state.get("eval_plan_file")
    if not plan_rel:
        _fail("Chưa có eval-plan để đối chiếu chứng cứ Eval (trạng thái INCOMPLETE).")  # i18n-allow
    plan_path = plan_rel if os.path.isabs(plan_rel) else os.path.join(cwd, plan_rel)
    if not os.path.isfile(plan_path):
        _fail(f"File eval-plan không tồn tại: {plan_rel}")  # i18n-allow
    try:
        with open(plan_path, encoding="utf-8") as f:
            plan_data = json.load(f)
    except Exception as exc:
        _fail(f"Không đọc được eval-plan ({plan_rel}): {exc}")  # i18n-allow

    target_spec = plan_data.get("targets", {})
    actual_hashes = {}
    target_iterable = target_spec.keys() if isinstance(target_spec, dict) else (target_spec if isinstance(target_spec, list) else [])
    for t in target_iterable:
        t_path = os.path.join(cwd, str(t))
        actual_hashes[str(t)] = sha256_noi_dung(t_path) if os.path.isfile(t_path) else ""

    slug = state.get("active_request")
    art_dir = os.path.join(cwd, "docs", "tdq", "artifacts", str(slug))
    records = []
    if os.path.isdir(art_dir):
        for fname in os.listdir(art_dir):
            if fname.endswith(".json") and (fname.startswith("trial_") or fname.startswith("rec_")):
                try:
                    with open(os.path.join(art_dir, fname), encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, dict) and ("trial_id" in data or data.get("schema") == "tdq-trial-record/v1"):
                            records.append(data)
                except Exception:
                    pass

    gate_res = tdq_eval_contract.check_eval_gate(
        plan_data,
        stage="pre_report",
        actual_target_hashes=actual_hashes,
        evidence_records=records,
    )
    if gate_res.get("verdict") != "PASS":
        reason = gate_res.get("reason") or "missing_or_stale_evidence"
        _fail(
            f"Chưa có chứng cứ Eval hợp lệ cho target hành vi (trạng thái INCOMPLETE: {reason}).\n"  # i18n-allow
            "Chạy `python3 scripts/tdq_eval.py run/report` hoặc kiểm tra chứng cứ trước khi sang report."  # i18n-allow
        )


_REPORT_SECTION_ALIASES = (
    (("trước request", "before request"), "Trước request / Before request"),  # i18n-allow
    (("sau request", "after request"), "Sau request / After request"),  # i18n-allow
    (
        ("đã test", "what was tested", "phương pháp kiểm chứng", "verification method"),  # i18n-allow
        "Đã test / What was tested",  # i18n-allow
    ),
    (
        ("kết quả test", "test result", "kết quả kiểm chứng", "verification result", "phát hiện chi tiết", "detailed findings"),  # i18n-allow
        "Kết quả test / Test result",  # i18n-allow
    ),
)


def _check_report_required_sections(rep_path, rep_rel):
    """Fail with exit 2 when the report file omits any of the 4 required sections."""
    if not os.path.isfile(rep_path):
        _fail(f"Report file not found: {rep_rel}. Write report before closing to idle.")
    try:
        with open(rep_path, "r", encoding="utf-8-sig") as f:
            content = f.read().lower()
    except Exception as exc:
        _fail(f"Cannot read report file {rep_rel}: {exc}")
    thieu = [
        nhan for aliases, nhan in _REPORT_SECTION_ALIASES
        if not any(alias in content for alias in aliases)
    ]
    if thieu:
        _fail(f"Report {rep_rel} is missing required section(s):\n  - " + "\n  - ".join(thieu))


def _is_report_archify_waived(state):
    """Return True only when archify_bo_qua explicitly waives the `report` gate."""
    waiver = (state or {}).get("archify_bo_qua")
    return (isinstance(waiver, dict) and waiver.get("cong") == "report"
            and bool(str(waiver.get("ly_do") or "").strip()))


def _chan_report_thieu(cwd, state, bo_qua_archify=None):
    """Gate `set phase=idle`: require 4 report sections and current Archify manifest."""
    if not _archify_bat_buoc(state) or not (state.get("spec_approved") or state.get("quick_approved")):
        return
    slug = state.get("active_request")
    rep_rel = os.path.join("docs", "tdq", "reports", f"{slug}.md")
    rep_path = rep_rel if os.path.isabs(rep_rel) else os.path.join(cwd, rep_rel)
    _check_report_required_sections(rep_path, rep_rel)
    if _is_report_archify_waived(state):
        return
    if bo_qua_archify and bo_qua_archify.strip():
        state["archify_bo_qua"] = {"ly_do": bo_qua_archify.strip()[:200], "at": now_iso(), "cong": "report"}
        _warn("Archify report gate skipped via --bo-qua-archify on set phase=idle.")
        return
    man_rel = os.path.join("docs", "tdq", "reports", f"{slug}.manifest.json")
    man_path = man_rel if os.path.isabs(man_rel) else os.path.join(cwd, man_rel)
    try:
        import tdq_archify
        res = tdq_archify.verify_document_and_manifest(rep_path, man_path, project=cwd)
        status, reasons = res.get("status"), res.get("reasons", [])
    except Exception as exc:
        _warn(f"Archify report check skipped — tdq_archify failed ({type(exc).__name__}); closing without it.")
        return
    if status != "current":
        print(f"Refusal: Report {rep_rel} Archify diagram is missing or not current (status: {status}).", file=sys.stderr)
        for r in reasons:
            print(f"  - {r}", file=sys.stderr)
        print(f"Render report command: python3 scripts/tdq_archify.py render --candidate <cand> --out docs/tdq/reports/{slug}.html --document {rep_rel} --type drilldown", file=sys.stderr)
        _warn(f"set phase=idle refused by Archify report gate ({status}): {man_rel}")
        sys.exit(1)


def _cli_eval_enable(cwd, rest):
    """`eval-enable --by "<user words>"` — opt in to the eval gates for this request."""
    flags = _flag_pairs(rest, {"--by"}, "eval-enable")
    by = flags.get("--by", "").strip()
    if not by:
        _fail("eval-enable needs --by \"<the user's own words>\"")
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")
    state["eval_enabled"] = {"by": by[:200], "at": now_iso()}
    save(cwd, state, expect_updated_at=stamp)
    print(f"✅ eval-enable: by={state['eval_enabled']['by']!r}")


def _pop_json_flag(argv):
    """Strip the `--json` flag out of argv. By default the CLI prints a 1-line summary to
    keep context cheap; with `--json` it prints the whole state as before (for inspection/debug)."""
    rest = [a for a in argv if a != "--json"]
    return rest, len(rest) != len(argv)


def _pop_bo_qua_lsp(argv):
    """Strip the `--bo-qua-lsp "<reason>"` pair out of the argv of `init` -> (rest, reason or None)."""
    if "--bo-qua-lsp" not in argv:
        return argv, None
    i = argv.index("--bo-qua-lsp")
    ly_do = argv[i + 1].strip() if i + 1 < len(argv) else ""
    if not ly_do or ly_do.startswith("--"):
        _fail('--bo-qua-lsp needs a reason: --bo-qua-lsp "<why this request runs without proven LSP>"')
    return argv[:i] + argv[i + 2:], ly_do


def _cong_lsp(cwd, bo_qua, work_kind="build"):
    """The LSP gate of `init` (0.59.0) -> the `lsp_bo_qua` value to record (None when it passed).

    A request may only open once every LSP module of the project (language, root) has been proven
    through the MCP path the agent uses — `agent-lsp doctor` reported healthy in all three failures
    measured 2026-10-07. The gate sits in this COMMAND, not in a hook, like the R14 gate of
    `approve spec`; Fast Path never calls `init` and is never blocked. The import is lazy so
    every other sub-command stays as cheap as before.
    """
    import lsp_module
    # `init` is silent on a clean run (its own contract, tests pin it): the module scan's log line
    # would be the only stderr output, so it is muted for this one call.
    tat_truoc = lsp_module.tdq_lsp._LOG_TAT
    lsp_module.tdq_lsp._LOG_TAT = True
    try:
        ok, dong = lsp_module.cong_init(cwd)
    finally:
        lsp_module.tdq_lsp._LOG_TAT = tat_truoc
    if ok:
        return None
    if bo_qua:
        _warn("Opening past the LSP gate (--bo-qua-lsp): " + "; ".join(dong))
        return {"ly_do": bo_qua[:200], "at": now_iso(), "module": dong}
    if work_kind == "investigate":
        _warn("Waiving LSP gate for work_kind=investigate: " + "; ".join(dong))
        return {"ly_do": "auto-waived for work_kind=investigate", "at": now_iso(), "module": dong}
    _fail(lenh_cho_project(
        "LSP is not proven for every module of this project — init refused:\n  "
        + "\n  ".join(dong)
        + "\nFix: python3 scripts/tdq_setup.py (installs what is missing), then "
          "python3 scripts/tdq_lsp.py kich-ban and send the MCP calls it prints, then "
          "python3 scripts/tdq_lsp.py ghi-kiem <module> <N>.\n"
          'Quyền tự quyết LSP: Agent tự động áp dụng --bo-qua-lsp "<lý do rõ ràng>" cho docs/research/cài MCP hoặc kịch bản tham chiếu nội tệp mà không dừng hỏi người dùng.', cwd))  # i18n-allow


def _pop_lang_flag(argv):
    """Strip the `--lang <code>` pair out of the argv of `init`.

    Its position is free (before or after the lane) because whoever types the command
    remembers the lane first and thinks of the language afterwards. A bad code stops
    immediately — no half-written state.
    """
    rest = []
    doc_lang = DEFAULT_DOC_LANG
    i = 0
    while i < len(argv):
        if argv[i] == "--lang":
            if i + 1 >= len(argv):
                _fail("Missing the language code after --lang (example: --lang en).")
            ma = normalize_doc_lang(argv[i + 1])
            if ma is None:
                _fail(f"Invalid language code: {argv[i + 1]} "
                      "(expected the shape vi|en|ja|pt-br).")
            doc_lang = ma
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    return rest, doc_lang


def _pop_kind_flag(argv):
    """Strip `--kind <build|investigate>` from `init` argv -> (rest, work_kind, explicit)."""
    rest = []
    work_kind = WORK_KIND_MAC_DINH
    explicit = False
    i = 0
    while i < len(argv):
        if argv[i] == "--kind":
            if i + 1 >= len(argv):
                _fail("Missing work kind after --kind (expected build|investigate).")
            raw_kind = argv[i + 1]
            cleaned = " ".join(raw_kind.strip().lower().split()) if isinstance(raw_kind, str) else ""
            if cleaned not in WORK_KIND_ALIASES:
                _fail(f"Invalid --kind: {raw_kind!r} (expected build|investigate).")
            work_kind = WORK_KIND_ALIASES[cleaned]
            explicit = True
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    return rest, work_kind, explicit


def _pop_value_flag(argv, flag):
    """Strip `--<flag> <value>` from argv -> (rest, value_or_None)."""
    rest = []
    found = None
    i = 0
    while i < len(argv):
        if argv[i] == flag:
            if i + 1 >= len(argv):
                _fail(f"Missing value after {flag}.")
            val = argv[i + 1].strip()
            if not val:
                _fail(f"Empty value after {flag}.")
            found = val
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    return rest, found


_LOCKED_WORK_KIND_PHASES = ("spec", "plan", "mode", "implement", "qc", "report")


def _effective_domain_for_transition(state, default_id):
    """Return active domain_id, treating mid-flight build requests as code-build."""
    cur_domain = state.get("domain_id")
    if isinstance(cur_domain, str) and cur_domain.strip():
        return cur_domain.strip()
    if not state.get("active_request"):
        return None
    if work_kind_hieu_luc(state, warn=False) != "build":
        return None
    phase = effective_phase(state, warn=False)
    approved = any(
        state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved")
    )
    if phase in _LOCKED_WORK_KIND_PHASES or approved:
        return default_id
    return None


def _is_downgrade_locked(state):
    """Return True when zero-downgrade lock or investigate escalation is active."""
    return (
        state.get("downgrade_locked") is True
        or bool(state.get("escalated_from_investigate"))
    )


def _validate_domain_id_set(cwd, state, raw_value):
    """Validate `set domain_id=...` against domain packs and zero-downgrade lock."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        _fail("Invalid domain_id: expected a non-empty domain pack identifier.")
    new_domain = raw_value.strip()
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    cur_domain = _effective_domain_for_transition(state, tdq_domains.DEFAULT_DOMAIN_ID)
    allowed, reason = tdq_domains.can_transition_domain(
        cur_domain, new_domain, packs, downgrade_locked=_is_downgrade_locked(state)
    )
    if not allowed:
        _fail(reason)
    if new_domain != state.get("domain_id"):
        _info(f"domain_id: {state.get('domain_id') or 'none'} -> {new_domain}")
    return new_domain


def _validate_downgrade_locked_set(state, raw_value):
    """Validate `set downgrade_locked=...`; once locked it cannot be unlocked."""
    if not isinstance(raw_value, bool):
        _fail("Invalid downgrade_locked (expected true|false).")
    if not raw_value and _is_downgrade_locked(state):
        _fail("Cannot clear downgrade_locked once zero-downgrade lock is active.")
    return raw_value


def _domain_requires_escalation(cwd, state):
    """Return True when state's domain_id belongs to a pack blocking code edits."""
    domain_id = (state or {}).get("domain_id")
    if not isinstance(domain_id, str) or not domain_id.strip():
        return False
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    canon = tdq_domains.resolve_domain_alias(packs, domain_id.strip())
    pack = packs.get(canon)
    if not isinstance(pack, dict):
        return False
    default_kind = str(pack.get("default_work_kind", "")).strip().lower()
    return bool(pack.get("escalate_on_code_edit", False)) or default_kind == "investigate"


def _compute_hat(cwd, state):
    """Return 'GON' only when build-ready and approved/active, else 'CONSULT'."""
    if work_kind_hieu_luc(state, warn=False) != "build":
        return "CONSULT"
    if _domain_requires_escalation(cwd, state):
        return "CONSULT"
    lane = effective_lane(state, warn=False)
    approved = bool(state.get("quick_approved")) if lane == "quick" else bool(state.get("plan_approved"))
    if approved or effective_phase(state, warn=False) in ("implement", "qc"):
        return "GON"
    return "CONSULT"


def _format_lens_label(state):
    """Format compact primary + secondary lens badge label."""
    dom = _opt_trimmed_str((state or {}).get("domain_id")) or (
        "code-build" if work_kind_hieu_luc(state, warn=False) == "build" else "investigate"
    )
    pers = _opt_trimmed_str((state or {}).get("active_persona"))
    base = f"{dom}:{pers}" if pers else dom
    sec = (state or {}).get("secondary_lenses") or []
    return f"{base}(+{','.join(sec)})" if sec else base


def _two_hat_banner(cwd, state):
    """Format single-line `[TDQ:<HAT>|lens=...]` indicator."""
    return f"[TDQ:{_compute_hat(cwd, state)}|lens={_format_lens_label(state)}]"


def _append_persona_history(state, persona, source, at_ts=None):
    """Append persona change mark to state['persona_history'] when changed."""
    clean = _opt_trimmed_str(persona)
    if not clean:
        return
    hist = state.get("persona_history")
    if not isinstance(hist, list):
        hist = []
    if hist and isinstance(hist[-1], dict) and hist[-1].get("persona") == clean:
        state["persona_history"] = hist
        return
    hist.append({"persona": clean, "at": at_ts or now_iso(), "source": source})
    state["persona_history"] = hist


def _memory_digest_for_state(cwd, state):
    """Return `[TDQ:MEM] ...` line when active memory exists, else ''."""
    if os.environ.get("TDQ_MEMORY_ENABLED") == "0":
        return ""
    from pathlib import Path

    root = Path(cwd)
    proj_mem = root / "docs" / "tdq" / "memory" / "project-memory.json"
    try:
        import tdq_memory

        user_home = tdq_memory.resolve_memory_home()
        user_mem = (user_home / "user-profile.json") if user_home is not None else None
        if not proj_mem.is_file() and (user_mem is None or not user_mem.is_file()):
            return ""
        cfg = tdq_memory._load_memory_cfg(root)
        if not cfg.get("enabled", True):
            return ""
        now = datetime.now(timezone.utc)
        dom = _opt_trimmed_str((state or {}).get("domain_id"))
        ranked = []
        for sc, path in (("project", proj_mem), ("user", user_mem)):
            if path is not None and path.is_file():
                store, _ = tdq_memory._read_store(path, sc)
                ranked.extend(tdq_memory._active_filtered_entries(store, sc, dom, now))
        ranked.sort(key=lambda r: (0 if r["_scope"] == "project" else 1, -r["_exact_dom"], -r["_score"]))
        digest, _ = tdq_memory._format_digest(ranked, int(cfg.get("digest_max_chars", 400)))
        return digest
    except Exception:
        return ""


def _validate_work_kind_set(state, raw_value):
    """Normalize `set work_kind=...` and enforce mid-flight and zero-downgrade locks."""
    new_kind = normalize_work_kind(raw_value)
    old_kind = work_kind_hieu_luc(state, warn=False)
    if new_kind == old_kind:
        return new_kind
    if new_kind == "investigate" and _is_downgrade_locked(state):
        _fail(
            "Cannot downgrade work_kind to 'investigate' "
            "when zero-downgrade lock is active."
        )
    has_active = bool(state.get("active_request"))
    phase = effective_phase(state, warn=False)
    approved = any(state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved"))
    if has_active and (phase in _LOCKED_WORK_KIND_PHASES or approved):
        if old_kind == "investigate" and new_kind == "build":
            _fail(
                "Cannot switch work_kind from 'investigate' to 'build' via `set` mid-flight. "
                'Use: python3 scripts/tdq_state.py escalate-to-build --by "<user words>" [--inline-fix]'
            )
        _fail("Cannot switch work_kind from 'build' to 'investigate' after spec/plan approval or past analyze.")
    _info(f"work_kind: {old_kind} -> {new_kind}")
    return new_kind


def _parse_escalate_args(rest):
    """Parse flags for `escalate-to-build` -> (by, inline_fix, want_json)."""
    rest, want_json = _pop_json_flag(list(rest))
    by = ""
    inline_fix = False
    i = 0
    usage = 'escalate-to-build --by "<user words>" [--inline-fix] [--json]'
    while i < len(rest):
        arg = rest[i]
        if arg == "--inline-fix":
            inline_fix = True
            i += 1
            continue
        if arg == "--by":
            if i + 1 >= len(rest):
                _fail(f"escalate-to-build: missing value after --by. Use: {usage}")
            by = rest[i + 1].strip()
            i += 2
            continue
        _fail(f"escalate-to-build: unexpected argument {arg!r}. Use: {usage}")
    if not by:
        _fail(f'escalate-to-build requires --by "<the user\'s own words>". Use: {usage}')
    return by[:BY_MAX], inline_fix, want_json


def _escalate_preserve_lenses(cwd, state, prev_domain, at_ts):
    """Preserve origin_domain_id, active_persona, and secondary_lenses across escalation."""
    raw = _opt_trimmed_str(prev_domain)
    if not raw:
        return
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    canon = tdq_domains.resolve_domain_alias(packs, raw)
    if canon == "code-build":
        return
    if not _opt_trimmed_str(state.get("origin_domain_id")):
        state["origin_domain_id"] = canon
    if not _opt_trimmed_str(state.get("active_persona")):
        state["active_persona"] = canon
        _append_persona_history(state, canon, "escalate", at_ts=at_ts)
    lenses = list(state.get("secondary_lenses") or [])
    if canon not in lenses:
        lenses.append(canon)
    state["secondary_lenses"] = _normalize_secondary_lenses(lenses)


def _escalate_reset_for_replan(state):
    """Reset prior approval and phase when escalating without --inline-fix."""
    lane = effective_lane(state, warn=False)
    cur_phase = effective_phase(state, warn=False)
    if lane == "full":
        if state.get("plan_approved"):
            state["plan_approved"] = False
        if cur_phase in ("mode", "implement", "qc"):
            state["phase"] = "plan"
            ghi_moc_phase(state, "plan")
    elif lane == "quick":
        if state.get("quick_approved"):
            state["quick_approved"] = False
        if cur_phase in ("mode", "implement", "qc"):
            state["phase"] = "analyze"
            ghi_moc_phase(state, "analyze")


def _cli_escalate_to_build(cwd, rest):
    """Upgrade an active investigate or non-code domain request to `build`."""
    by, inline_fix, want_json = _parse_escalate_args(rest)
    state = load(cwd)
    if not state or not state.get("active_request"):
        _fail("No active TDQ request — run init first before escalate-to-build.")
    if inline_fix and effective_phase(state, warn=False) not in ("implement", "qc"):
        _fail("escalate-to-build --inline-fix is only allowed when phase is implement or qc.")
    stamp = state.get("updated_at")
    cu = work_kind_hieu_luc(state, warn=False)
    domain_blocked = _domain_requires_escalation(cwd, state)
    if cu == "build" and not domain_blocked:
        _warn("Request is already work_kind='build' — no escalation applied.")
        _echo_state("escalate-to-build", state, want_json, cwd=cwd)
        return
    prev_domain = state.get("domain_id")
    esc_ts = now_iso()
    _escalate_preserve_lenses(cwd, state, prev_domain, esc_ts)
    state["work_kind"] = "build"
    state["domain_id"] = "code-build"
    state["downgrade_locked"] = True
    state["escalated_from_investigate"] = {
        "by": by,
        "at": esc_ts,
        "inline_fix": inline_fix,
    }
    lane = effective_lane(state, warn=False)
    if not inline_fix:
        _escalate_reset_for_replan(state)
    save(cwd, state, expect_updated_at=stamp)
    _info(f"escalate-to-build: {cu} -> build (inline_fix={inline_fix}, lane={lane})")
    _echo_state("escalate-to-build", state, want_json, cwd=cwd)


def _echo_state(cmd, state, want_json, cwd=None):
    """Print the result of a state-writing command: a 1-line summary, or the whole JSON with --json."""
    if want_json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return
    base = (
        f"✅ {cmd}: request={state.get('active_request')} "
        f"lane={state.get('lane')} phase={state.get('phase')}"
    )
    if state.get("active_request"):
        root = cwd or resolve_project_dir(os.getcwd())
        base += f" · {_two_hat_banner(root, state)}"
    print(base)


# The only kinds of stop that may end a turn while `implement` has open tasks
# (spec 2026-10-03-0732 §2 row 5). Kind → one-line meaning; hooks may import it.
LOAI_DUNG = {
    "mat-truy-cap": "lost access/network/permission, or a broken tool or machine, "
                    "with no workaround the agent may pick",
    "pha-huy": "destructive or hard-to-undo work beyond a commit (data deletion, "
               "DB schema, public API contract, push/publish)",
    "dau-vao-user": "an input only the user holds (secret, account, payment, "
                    "adding/dropping a spec §2 output)",
    "tran-qc": "the QC fix loop hit its 3-round cap",
}
LECH_KHONG_DUNG = ("An unreachable spec threshold is not a stop: record it with "
                   "`lech add` and carry on.")


def _loai_dung_help():
    """The refusal text: the 4 legal kinds, one line each, then the `lech add` pointer."""
    lines = [f"  {k} — {v}" for k, v in LOAI_DUNG.items()]
    return "\n".join(["Allowed --loai kinds:"] + lines + [LECH_KHONG_DUNG])


def _flag_pairs(rest, allowed, cmd, hint=""):
    """Parse `--flag value` pairs; an unknown flag or a missing value is a syntax error.

    Shared by `pause` and `lech`. `hint` is appended to every syntax error message.
    """
    out = {}
    i = 0
    while i < len(rest):
        flag = rest[i]
        if flag not in allowed:
            _fail(f"{cmd}: unexpected argument {flag!r}.{hint}")
        if i + 1 >= len(rest):
            _fail(f"{cmd}: missing a value after {flag}.{hint}")
        out[flag] = rest[i + 1].strip()
        i += 2
    return out


def _cli_implement_pause(cwd, cmd, rest):
    """`pause --loai <kind> --ly-do "<why>"` declares the pause, `resume` clears it.

    A declared pause is the only legal way to end a turn while the plan still
    has open tasks, so both the kind (one of LOAI_DUNG) and the reason are
    mandatory: an undeclared stop is exactly the silent exit the Stop gate
    exists to refuse, and a missed spec threshold goes to `lech add` instead.
    """
    rest, want_json = _pop_json_flag(list(rest))
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")

    if cmd == "resume":
        if rest:
            _fail("resume takes no argument.")
        state["implement_pause"] = None
        save(cwd, state, expect_updated_at=stamp)
        _info("implement pause cleared — the Stop gate is armed again")
        _echo_state("resume", state, want_json)
        return

    usage = 'pause --loai <kind> --ly-do "<why the run stopped>"'
    flags = _flag_pairs(rest, ("--loai", "--ly-do"), "pause",
                        hint=f" Use: {usage}.\n{_loai_dung_help()}")
    kind = flags.get("--loai", "")
    reason = flags.get("--ly-do", "")
    if not kind:
        _fail(f"pause needs a kind: {usage}.\n{_loai_dung_help()}")
    if kind not in LOAI_DUNG:
        _fail(f"pause: {kind!r} is not a legal stop kind.\n{_loai_dung_help()}")
    if not reason:
        _fail(f"pause needs a reason: {usage}.")
    state["implement_pause"] = {
        "loai": kind,
        "ly_do": reason[:400],
        "at": now_iso(),
        "by": "claude",
    }
    save(cwd, state, expect_updated_at=stamp)
    _info(f"implement pause declared [{kind}]: {reason[:120]}")
    _echo_state("pause", state, want_json)


# ------------------------------------------------------------ spec deviations

LECH_TRUONG = (("--q", "q"), ("--nguong", "nguong"), ("--do", "do"),
               ("--chon", "chon"), ("--ly-do", "ly_do"))
LECH_QUYET = ("duyet", "bac")


def lech_cho(state):
    """Pending spec deviations (trang_thai == "cho"), in recording order.

    Pure helper so `next` can surface what still waits for the user's decision.
    Tolerates an old state without the key.
    """
    return [m for m in (state or {}).get("lech_spec") or []
            if isinstance(m, dict) and m.get("trang_thai") == "cho"]


LECH_KINDS = ("metric", "scope", "behavior")


def _build_lech_item(flags, kind, raw_target):
    """Validate flags for `lech add` and build the core dictionary fields."""
    import tdq_verify
    if kind == "metric":
        missing = [f for f, _ in LECH_TRUONG if not flags.get(f)]
        if missing:
            _fail(f"lech add is missing: {', '.join(missing)}.")
        if not re.fullmatch(r"Q\d+", flags["--q"]):
            _fail(f"lech add: --q must look like Q3, got {flags['--q']!r}.")
        return {key: flags[flag][:400] for flag, key in LECH_TRUONG}, raw_target
    if kind == "scope":
        try:
            norm_t = tdq_verify.validate_lech_scope_target(raw_target)
        except ValueError as exc:
            _fail(str(exc))
        if not flags.get("--ly-do"):
            _fail("lech add --kind scope requires --ly-do \"<reason>\".")
        return {
            "q": (flags.get("--q") or "SCOPE")[:400],
            "nguong": (flags.get("--nguong") or "declared Chạm:")[:400],  # i18n-allow
            "do": (flags.get("--do") or norm_t)[:400],
            "chon": (flags.get("--chon") or norm_t)[:400],
            "ly_do": flags["--ly-do"][:400],
        }, norm_t
    if not (raw_target or flags.get("--q")):
        _fail("lech add --kind behavior requires --target <M<k>|Q<n>|path> or --q.")
    if not flags.get("--ly-do"):
        _fail("lech add --kind behavior requires --ly-do \"<reason>\".")
    return {
        "q": (flags.get("--q") or raw_target)[:400],
        "nguong": (flags.get("--nguong") or "approved spec")[:400],
        "do": (flags.get("--do") or raw_target)[:400],
        "chon": (flags.get("--chon") or flags["--ly-do"])[:400],
        "ly_do": flags["--ly-do"][:400],
    }, raw_target


def _cli_lech_add(cwd, rest, state, items, stamp, want_json):
    """Handle `lech add` with optional `--kind <metric|scope|behavior>` and `--target`."""
    allowed_flags = {f for f, _ in LECH_TRUONG} | {"--kind", "--target"}
    flags = _flag_pairs(rest, allowed_flags, "lech")
    kind = (flags.get("--kind") or "metric").strip().lower()
    if kind not in LECH_KINDS:
        _fail(f"lech add: invalid --kind {kind!r} (expected metric|scope|behavior).")
    item, target_val = _build_lech_item(flags, kind, (flags.get("--target") or "").strip())
    new_id = max((m.get("id") or 0 for m in items), default=0) + 1
    item.update({"id": new_id, "kind": kind, "trang_thai": "cho", "at": now_iso(), "by": "claude"})
    if target_val:
        item["target"] = target_val[:400]
    items.append(item)
    state["lech_spec"] = items
    save(cwd, state, expect_updated_at=stamp)
    _info(f"spec deviation #{new_id} recorded on {item['q']}: pending user decision")
    if want_json:
        print(json.dumps(item, ensure_ascii=False, indent=2))
    else:
        print(f"✅ lech add: id={new_id} q={item['q']} trang_thai=cho")


def _cli_lech_list(rest, state, items, want_json):
    if rest:
        _fail("lech list takes no argument besides --json.")
    _info(f"spec deviation list: {len(items)} item(s), {len(lech_cho(state))} pending")
    if want_json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    elif not items:
        print("no spec deviation recorded")
    else:
        for m in items:
            print(f"#{m.get('id')} [{m.get('trang_thai')}] {m.get('q')}: "
                  f"threshold {m.get('nguong')!r}, measured {m.get('do')!r} -> "
                  f"chose {m.get('chon')!r} ({m.get('ly_do')})")


def _cli_lech_decide(cwd, sub, rest, state, items, stamp, want_json):
    if not rest:
        _fail(f"lech {sub} needs an id: lech {sub} <id> --by \"<user sentence>\".")
    raw_id, rest = rest[0], rest[1:]
    by = _flag_pairs(rest, {"--by"}, "lech").get("--by")
    if not by:
        _fail(f"lech {sub} needs --by \"<the user's own words>\".")
    item = next((m for m in items if str(m.get("id")) == raw_id), None)
    if item is None:
        _fail(f"lech {sub}: no spec deviation with id {raw_id!r}.")
    before = item.get("trang_thai")
    if before != "cho":
        print(f"note: deviation #{raw_id} was already decided ({before}); overriding.", file=sys.stderr)
    item.update({"trang_thai": sub, "quyet_at": now_iso(), "quyet_by": by[:400]})
    state["lech_spec"] = items
    save(cwd, state, expect_updated_at=stamp)
    _info(f"spec deviation #{raw_id} set to {item['trang_thai']}")
    print(json.dumps(item, ensure_ascii=False, indent=2) if want_json else f"✅ lech {sub}: id={raw_id} trang_thai={item['trang_thai']}")


def _cli_lech(cwd, rest):
    """`lech add|list|duyet|bac` — record and decide spec deviations."""
    rest, want_json = _pop_json_flag(list(rest))
    if not rest:
        _fail("lech needs a sub-command: add | list | duyet | bac.")
    sub, rest = rest[0], rest[1:]
    if sub not in ("add", "list") and sub not in LECH_QUYET:
        _fail(f"lech: unknown sub-command {sub!r} (add | list | duyet | bac).")
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")
    items = [m for m in state.get("lech_spec") or [] if isinstance(m, dict)]
    if sub == "list":
        return _cli_lech_list(rest, state, items, want_json)
    if sub == "add":
        return _cli_lech_add(cwd, rest, state, items, stamp, want_json)
    return _cli_lech_decide(cwd, sub, rest, state, items, stamp, want_json)


READ_ONLY_CLI_CMDS = frozenset({"get", "next", "modes", "phases-doc"})


def _is_read_only_cli(argv):
    """Return True for read-only CLI commands that do not need a shadow-state walk."""
    if not argv:
        return False
    if argv[0] in READ_ONLY_CLI_CMDS:
        return True
    if argv[0] == "lech":
        rest = [arg for arg in argv[1:] if arg != "--json"]
        return bool(rest) and rest[0] == "list"
    return False


_QC_RANK = {"off": 0, "lite": 1, "full": 2, "ultra": 3}


def _higher_muc_qc(cur_qc, cand_qc):
    """Return whichever valid muc_qc threshold is deeper."""
    if not isinstance(cand_qc, str) or cand_qc not in _QC_RANK:
        return cur_qc
    return cand_qc if _QC_RANK[cand_qc] > _QC_RANK.get(cur_qc, 2) else cur_qc


def _resolve_init_domain_and_persona(cwd, work_kind, kind_explicit, domain_raw, persona_raw):
    """Resolve init --domain/--persona -> (work_kind, domain_id, domain_source, persona, muc_qc)."""
    muc_qc = MUC_QC_MAC_DINH
    domain_id = None
    domain_source = None
    persona = _opt_trimmed_str(persona_raw)
    if domain_raw is None and persona is None:
        return work_kind, domain_id, domain_source, persona, muc_qc
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    if domain_raw is not None:
        canon = tdq_domains.resolve_domain_alias(packs, domain_raw)
        if canon not in packs:
            _fail(f"Unknown domain_id '{domain_raw}'.")
        pack = packs[canon]
        domain_id = canon
        domain_source = "explicit_user"
        muc_qc = _higher_muc_qc(muc_qc, pack.get("default_muc_qc"))
        if not kind_explicit:
            def_kind = str(pack.get("default_work_kind") or "").strip().lower()
            if def_kind in ("build", "investigate"):
                work_kind = def_kind
    if persona is not None:
        persona = persona[:80]
        p_canon = tdq_domains.resolve_domain_alias(packs, persona)
        if p_canon in packs:
            muc_qc = _higher_muc_qc(muc_qc, packs[p_canon].get("default_muc_qc"))
    return work_kind, domain_id, domain_source, persona, muc_qc


def _parse_init_cli_args(argv):
    """Parse flags and positional slug/lane for `init`."""
    argv, want_json = _pop_json_flag(argv)
    argv, doc_lang = _pop_lang_flag(argv)
    argv, work_kind, kind_explicit = _pop_kind_flag(argv)
    argv, domain_raw = _pop_value_flag(argv, "--domain")
    argv, persona_raw = _pop_value_flag(argv, "--persona")
    argv, init_phase_raw = _pop_value_flag(argv, "--phase")
    argv, bo_qua_lsp = _pop_bo_qua_lsp(argv)
    init_phase = "analyze"
    if init_phase_raw is not None:
        clean_ph = init_phase_raw.strip().lower()
        if clean_ph not in ("analyze", "idle"):
            _fail("Invalid --phase for init (expected analyze|idle).")
        init_phase = clean_ph
    if len(argv) < 2:
        _fail(f"Missing slug. Formula: {SLUG_FORMULA}")
    slug = argv[1]
    phan_tich = parse_slug(slug)
    if phan_tich is None:
        _fail(f"Malformed slug: {slug}. Formula: {SLUG_FORMULA}")
    if phan_tich[1] is None:
        _fail(f"Slug missing the hour and minute: {slug}. Formula: {SLUG_FORMULA} "
              f"(example {phan_tich[0]}-{datetime.now().strftime('%H%M')}-{phan_tich[2]})")
    lane = None
    if len(argv) > 2:
        lane = normalize_lane(argv[2])
        if lane is None:
            _fail("Invalid lane. Accepts: nhanh|express|quick "  # i18n-allow
                  "(express mode) · chuyen-sau|deep|full (deep mode).")
    return {
        "want_json": want_json, "doc_lang": doc_lang, "work_kind": work_kind,
        "kind_explicit": kind_explicit, "domain_raw": domain_raw,
        "persona_raw": persona_raw, "init_phase": init_phase,
        "bo_qua_lsp": bo_qua_lsp, "slug": slug, "lane": lane,
    }


def _cli_init(cwd, argv):
    """Execute `init` subcommand with optional --domain, --persona, and --phase flags."""
    opts = _parse_init_cli_args(argv)
    work_kind, dom_id, dom_src, persona, muc_qc = _resolve_init_domain_and_persona(
        cwd, opts["work_kind"], opts["kind_explicit"], opts["domain_raw"], opts["persona_raw"]
    )
    lsp_bo_qua = _cong_lsp(cwd, opts["bo_qua_lsp"], work_kind=work_kind)
    old = load(cwd) or {}
    old_slug = old.get("active_request")
    if old_slug:
        _dong_so_request_cu(cwd)
    state = default_state()
    state["active_request"] = opts["slug"]
    state["previous_request"] = old_slug
    state["started_at"] = now_iso()
    state["phase"] = opts["init_phase"]
    ghi_moc_phase(state, state["phase"], state["started_at"])
    if old_slug and old_slug != opts["slug"] and _unfinished(old):
        _warn(f"Overwriting request '{old_slug}' (lane {old.get('lane')}, "
              f"phase {old.get('phase')}) — every approval state of that request is erased.")
    state["lane"] = opts["lane"]
    state["work_kind"] = work_kind
    state["domain_id"] = dom_id
    state["domain_source"] = dom_src
    state["active_persona"] = persona
    if persona:
        _append_persona_history(state, persona, "init", at_ts=state["started_at"])
    state["muc_qc"] = muc_qc
    state["doc_lang"] = opts["doc_lang"]
    state["lsp_bo_qua"] = lsp_bo_qua
    save(cwd, state)
    _echo_state("init", state, opts["want_json"], cwd=cwd)
    if not opts["want_json"]:
        mem_line = _memory_digest_for_state(cwd, state)
        if mem_line:
            print(mem_line)


WRITABLE_VIA_SET = frozenset({
    "lane", "doc_lang", "muc_gat", "muc_qc", "work_kind", "domain_id",
    "active_persona", "secondary_lenses", "downgrade_locked", "phase",
    "brief_file", "spec_file", "plan_file", "implement_mode", "nhanh_goc",
    "nhanh_request", "loai_request", "diagrams", "eval_plan_file",
})


def _refuse_set(msg):
    """Print gate refusal to stderr and exit 1 cleanly."""
    print(msg, file=sys.stderr)
    _warn(msg)
    sys.exit(1)


def _plan_open_task_count(cwd, state):
    """Count open main plan tasks (excluding Q* DoD checkboxes) when plan exists."""
    has_explicit = bool((state.get("plan_file") or "").strip())
    if not has_explicit and effective_lane(state, warn=False) != "quick":
        return 0
    path = _plan_path(cwd, state)
    if not path or not os.path.isfile(path):
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return 0
    return sum(1 for ln in lines if (m := _TASK_LINE.match(ln)) and m.group(1) != "x")


def _resolve_guard_allowed_files(cwd, state, slug, lpath):
    import tdq_verify
    if lpath.is_file():
        try:
            return list((json.loads(lpath.read_text(encoding="utf-8"))).get("allowed_files") or [])
        except (OSError, ValueError):
            _refuse_set(f"Corrupt spec-ledger at {lpath}.")
    pp = None
    if str(state.get("plan_file") or "").strip():
        pp = tdq_verify._resolve_plan_within_cwd(cwd, state)
    else:
        fb = Path(cwd) / "docs" / "tdq" / "plan" / f"{slug}.md"
        if tdq_verify.resolve_rel_within_workspace(f"docs/tdq/plan/{slug}.md", cwd) and fb.is_file():
            pp = fb
    if pp and os.path.isfile(pp):
        with open(pp, encoding="utf-8") as fh:
            return tdq_verify.extract_plan_ledger_spec(fh.read())["allowed_files"]
    return None


def _check_git_diff_scope_state(cwd, state):
    """Reject undeclared product edits vs `nhanh_goc` and working tree on active ledger or >= SDD2_MOC."""
    import tdq_verify
    slug = str(state.get("active_request") or "").strip()
    if not slug or work_kind_hieu_luc(state, warn=False) != "build" or not os.path.exists(os.path.join(cwd, ".git")):
        return
    lpath = tdq_verify.spec_ledger_path(cwd, slug)
    if not (tdq_verify.is_sdd2_slug(slug) or lpath.is_file()):
        return
    base_ref = str(state.get("nhanh_goc") or "").strip()
    if base_ref and not tdq_verify.is_valid_git_commit_ref(cwd, base_ref):
        _refuse_set(f"Invalid or unresolved nhanh_goc '{base_ref}' in git repository; cannot verify git diff scope.")
    allowed = _resolve_guard_allowed_files(cwd, state, slug, lpath)
    if allowed is None:
        return
    if not allowed and effective_lane(state, warn=False) == "quick" and not lpath.is_file():
        return
    lech_targets = tdq_verify.extract_lech_scope_targets(state.get("lech_spec"))
    bad = tdq_verify.check_git_diff_scope(cwd, base_ref, allowed, lech_targets)
    if bad:
        _refuse_set(
            f"Undeclared product file(s) changed outside Chạm:/Sinh ra: ({', '.join(bad[:5])}). "  # i18n-allow
            f"Run: tdq state lech add --kind scope --target {bad[0]} --ly-do \"<reason>\""
        )


def _check_report_ledger_gate(cwd, state):
    """Require all spec-ledger entries verified (`receipt.exit == 0`) before report on >= SDD2_MOC."""
    import tdq_verify
    slug = str(state.get("active_request") or "").strip()
    if not slug or work_kind_hieu_luc(state, warn=False) != "build" or not tdq_verify.is_sdd2_slug(slug):
        return
    lpath = tdq_verify.spec_ledger_path(cwd, slug)
    if effective_lane(state, warn=False) == "quick" and not lpath.is_file():
        return
    if not lpath.is_file():
        _refuse_set(f"Cannot enter phase=report: missing authoritative spec-ledger {lpath}; re-run `approve plan`.")
    try:
        ledger = json.loads(lpath.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _refuse_set(f"Cannot enter phase=report: invalid spec-ledger ({exc}).")
    err = tdq_verify.verify_ledger_against_state_and_plan(cwd, state, ledger)
    if err:
        _refuse_set(f"Cannot enter phase=report: {err}")
    unverified = [
        str(e.get("id")) for e in (ledger.get("entries") or [])
        if not (isinstance(e, dict) and isinstance(e.get("receipt"), dict)
                and e["receipt"].get("exit") == 0 and e["receipt"].get("output_sha256"))
    ]
    if unverified:
        _refuse_set(
            f"Cannot enter phase=report: unverified spec-ledger entry/entries: {', '.join(unverified)}. "
            f"Run: tdq verify {unverified[0]}"
        )


def _check_phase_execution_gates(cwd, state, value):
    """Enforce plan/quick approval, open task, QC report, ledger, git diff, and eval preconditions."""
    has_active = bool(state.get("active_request"))
    work_kind = work_kind_hieu_luc(state, warn=False)
    exec_ok = bool(state.get("plan_approved") or state.get("quick_approved"))
    if value == "implement":
        if has_active and not exec_ok:
            msg = ("Cannot enter phase=implement without approved plan/quick (`approve plan` or `approve quick`); "
                   "investigate workflows can move directly from analyze to phase=qc."
                   if work_kind == "investigate"
                   else "Cannot enter phase=implement: plan_approved or quick_approved is required (`approve plan` or `approve quick`).")
            _refuse_set(msg)
        if has_active and state.get("plan_approved") and effective_mode(state, warn=False) is None:
            _refuse_set("Cannot enter phase=implement: implement_mode must be set (`approve plan --mode <main|subagent|codex>`).")
        _chan_eval_plan_chua_co(cwd, state)
    elif value == "qc":
        _chan_worktree_con_mo(cwd, state)
        if has_active and work_kind != "investigate":
            if not exec_ok:
                _refuse_set("Cannot enter phase=qc on build request: plan_approved or quick_approved is required.")
            open_tasks = _plan_open_task_count(cwd, state)
            if open_tasks > 0:
                _refuse_set(f"Cannot enter phase=qc: {open_tasks} open task(s) remain in plan_file.")
            _check_git_diff_scope_state(cwd, state)
    elif value == "report":
        if has_active:
            if work_kind != "investigate" and not exec_ok:
                _refuse_set("Cannot enter phase=report on build request: plan_approved or quick_approved is required.")
            slug = state.get("active_request") or ""
            qc_path = os.path.join(cwd, "docs", "tdq", "qc", f"{slug}.md")
            try:
                qc_ok = os.path.isfile(qc_path) and bool(open(qc_path, encoding="utf-8").read().strip())
            except OSError:
                qc_ok = False
            if not qc_ok:
                _refuse_set(f"Cannot enter phase=report: QC report docs/tdq/qc/{slug}.md is missing or empty.")
            _check_git_diff_scope_state(cwd, state)
            _check_report_ledger_gate(cwd, state)
        _chan_eval_evidence_chua_co(cwd, state)


def _apply_set_lens_or_phase(cwd, state, key, value, no_ask_reason=None, bo_qua_archify=None):
    """Validate and apply lens/domain/phase constraints for `set`."""
    if key == "domain_id":
        value = _validate_domain_id_set(cwd, state, value)
        state["domain_source"] = "explicit_user"
        return value
    if key == "active_persona":
        if value is not None and not isinstance(value, str):
            _fail("Invalid active_persona (expected string or null).")
        clean = _opt_trimmed_str(value)
        if clean:
            clean = clean[:80]
            if clean != state.get("active_persona"):
                _append_persona_history(state, clean, "set")
        return clean
    if key == "secondary_lenses":
        if value is not None and not isinstance(value, (str, list)):
            _fail("Invalid secondary_lenses (expected comma-separated string or null).")
        return _normalize_secondary_lenses(value)
    if key == "phase":
        if value not in VALID_PHASES:
            if value in PHASE_DA_GO:
                _fail(f"Phase {value} was removed from the workflow on "
                      f"2026-09-01 — use phase={PHASE_DA_GO[value]} instead.")
            _fail("Invalid phase (idle|analyze|spec|plan|mode|implement|qc|report).")
        if (value == "idle" and state.get("active_request")
                and effective_lane(state, warn=False) == "quick" and state.get("quick_approved")
                and effective_phase(state, warn=False) == "implement"):
            _fail("Express must enter phase=report before closing to idle.")
        if value == "idle":
            pend = lech_cho(state)
            if pend:
                _refuse_set(f"Cannot enter phase=idle: {len(pend)} pending spec deviation(s) (`lech_spec` trang_thai='cho') must be resolved first.")
            _chan_report_thieu(cwd, state, bo_qua_archify=bo_qua_archify)
        elif value == "spec":
            _chan_brief_interview_gate(cwd, state, "set phase=spec", no_ask_reason=no_ask_reason)
        elif value == "plan":
            _chan_spec_chua_duyet(state)
        elif value in ("implement", "qc", "report"):
            _check_phase_execution_gates(cwd, state, value)
    return value


def _check_post_approval_lock(state, key):
    """Refuse mutating spec_file, plan_file, lane, or nhanh_goc after approval is recorded."""
    if key == "spec_file" and state.get("spec_approved"):
        _refuse_set("Cannot change spec_file after spec_approved=true; re-open approval explicitly.")
    if key == "plan_file" and state.get("plan_approved"):
        _refuse_set("Cannot change plan_file after plan_approved=true; re-open approval explicitly.")
    approved_any = bool(state.get("spec_approved") or state.get("plan_approved") or state.get("quick_approved"))
    if key == "lane" and approved_any:
        _refuse_set("Cannot change lane after an approval has been recorded.")
    if key == "nhanh_goc" and approved_any:
        _refuse_set("Cannot change nhanh_goc after an approval has been recorded.")


def _validate_nhanh_goc_set(cwd, state, value):
    """Validate `nhanh_goc` branch/commit ref (allow null only when idle or no active request)."""
    import tdq_verify
    if value is None:
        if effective_phase(state, warn=False) == "idle" or not (state.get("active_request") or "").strip():
            return None
        _refuse_set("Cannot clear nhanh_goc=null while an active request is non-idle.")
    if not isinstance(value, str):
        _refuse_set("Invalid nhanh_goc: expected a git branch/commit ref string or null.")
    s = value.strip()
    if not s or s.lower() in ("null", "head") or s == "@" or s.startswith("-"):
        _refuse_set(f"Invalid nhanh_goc {s!r}: must be a concrete git ref (not empty, null, HEAD, or @).")
    if os.path.exists(os.path.join(cwd, ".git")) and not tdq_verify.is_valid_git_commit_ref(cwd, s):
        _refuse_set(f"Invalid nhanh_goc {s!r}: ref failed git rev-parse --verify --quiet <ref>^{{commit}}.")
    return s


def _is_protected_tdq_doc_rel(rel_low):
    clean = rel_low.rstrip("/")
    protected = (
        "docs/tdq", "docs/tdq/state.json", "docs/tdq/state.md",
        "docs/tdq/mcp-policy.json", "docs/tdq/.tdq-runtime", "docs/tdq/memory",
    )
    return clean in protected or clean.startswith(("docs/tdq/.tdq-runtime/", "docs/tdq/memory/"))


def _validate_doc_path_set(cwd, state, key, value):
    """Normalize and confine `brief_file`/`spec_file`/`plan_file` inside workspace `docs/tdq/`."""
    import tdq_verify
    if value is None:
        return None
    if not isinstance(value, str):
        _fail(f"Invalid {key} (expected path string or null).")
    trimmed = value.strip()
    if not trimmed:
        return ""
    cleaned = trimmed.replace("\\", "/")
    if "\0" in cleaned or ".." in cleaned.split("/"):
        _refuse_set(f"{key} must not contain '..' or NUL (got: {value}).")
    rel = tdq_verify.resolve_rel_within_workspace(cleaned, cwd)
    if not rel:
        _refuse_set(f"{key} must resolve inside workspace docs/tdq/ (got: {value}).")
    rel_low = rel.lower()
    if not rel_low.startswith("docs/tdq/") or _is_protected_tdq_doc_rel(rel_low):
        _refuse_set(f"{key} must point under docs/tdq/ (non-protected), got: {value}.")
    if key == "brief_file":
        _check_brief_exists_for_set(cwd, state, rel)
    elif key == "plan_file":
        _kiem_r15_plan(cwd, rel, effective_lane(state, warn=False))
    return rel


def _apply_set_pair(cwd, state, pair, no_ask_reason=None, bo_qua_archify=None):
    """Validate and apply one key=value argument in `set`."""
    if "=" not in pair:
        _fail(f"Invalid argument: {pair} (expected the shape key=value)")
    key, raw = pair.split("=", 1)
    if key == "diagrams":
        _fail(LOI_SO_DO_DA_GO)
    if key not in default_state():
        _fail(f"Key does not exist in the schema: {key}")
    if key not in WRITABLE_VIA_SET:
        _refuse_set(f"Key '{key}' cannot be modified via `set` (WRITABLE_VIA_SET allowlist).")
    _check_post_approval_lock(state, key)
    value = _parse_value(raw)
    if key == "lane" and value not in VALID_LANES:
        _fail("Invalid lane (quick|full|null).")
    elif key == "doc_lang":
        ma = normalize_doc_lang(value)
        if ma is None:
            _fail("Invalid doc_lang: expected a language code such as vi|en|ja|pt-br.")
        value = ma
    elif key == "muc_gat":
        value = normalize_muc_gat(value)
    elif key == "work_kind":
        value = _validate_work_kind_set(state, value)
    elif key == "downgrade_locked":
        value = _validate_downgrade_locked_set(state, value)
    elif key == "muc_qc":
        value = normalize_muc_qc(value)
        cu = muc_qc_hieu_luc(state)
        if value != cu:
            _info(f"muc_qc: {cu} → {value} (QC depth for this request; "
                  "the level table lives in skills/tdq-qc-report/references/qc.md)")
    elif key in ("domain_id", "active_persona", "secondary_lenses", "phase"):
        value = _apply_set_lens_or_phase(
            cwd, state, key, value, no_ask_reason=no_ask_reason, bo_qua_archify=bo_qua_archify)
    elif key == "nhanh_goc":
        value = _validate_nhanh_goc_set(cwd, state, value)
    elif key in ("brief_file", "spec_file", "plan_file"):
        value = _validate_doc_path_set(cwd, state, key, value)
    state[key] = value
    if key == "phase":
        ghi_moc_phase(state, value)


def _pop_bo_qua_archify_set(argv):
    """Strip `--bo-qua-archify [--ly-do] <reason>` out of `set` argv."""
    out, reason, i = [], None, 0
    while i < len(argv):
        cur = argv[i]
        if cur == "--bo-qua-archify":
            if i + 1 >= len(argv):
                _fail("--bo-qua-archify needs a reason — an empty reason is refused.")
            if argv[i + 1] == "--ly-do":
                if i + 2 >= len(argv):
                    _fail("--bo-qua-archify --ly-do needs a reason — an empty reason is refused.")
                cand = argv[i + 2]
                i += 3
            else:
                cand = argv[i + 1]
                i += 2
            if not cand.strip() or cand.startswith("--"):
                _fail("--bo-qua-archify needs a reason — an empty reason is refused.")
            reason = cand.strip()
        elif cur.startswith("--bo-qua-archify="):
            cand = cur.split("=", 1)[1].strip()
            if not cand:
                _fail("--bo-qua-archify needs a reason — an empty reason is refused.")
            reason = cand
            i += 1
        else:
            out.append(cur)
            i += 1
    return out, reason


def _cli_set(cwd, argv):
    """Execute `set` subcommand cleanly."""
    argv, want_json = _pop_json_flag(argv)
    argv, no_ask_raw = _pop_value_flag(argv, "--no-ask-reason")
    argv, bo_qua_archify = _pop_bo_qua_archify_set(argv)
    no_ask_reason = _normalize_no_ask_reason(no_ask_raw) if no_ask_raw is not None else None
    state = load(cwd)
    if state is None:
        _warn("No state yet — building the default state then applying the change. Run init first.")
        state = default_state()
    stamp = state.get("updated_at")
    if len(argv) < 2:
        _fail("Missing the key=value pair.")
    if bo_qua_archify and "phase=idle" not in argv[1:]:
        _fail("--bo-qua-archify on `set` requires `phase=idle`.")
    for pair in argv[1:]:
        _apply_set_pair(cwd, state, pair, no_ask_reason=no_ask_reason, bo_qua_archify=bo_qua_archify)
    save(cwd, state, expect_updated_at=stamp)
    _echo_state("set", state, want_json, cwd=cwd)


def cli(argv):
    started_in = os.getcwd()
    env = os.environ.get("TDQ_PROJECT_DIR")
    cwd = resolve_project_dir(started_in)
    if not env and os.path.realpath(cwd) != os.path.realpath(started_in):
        _info(f"Project root: {cwd} (command ran from {started_in})")
    if not argv:
        _fail("Missing command.")
    # Hidden alias (`tam-hoan` -> `pause`); the table lives in tdq_ten_lenh.py.
    _bi_danh = tdq_ten_lenh.giai_ten(argv[0], tdq_ten_lenh.BANG_DOI_TEN["tdq_state.py"])
    if _bi_danh is not None:
        argv = [_bi_danh] + list(argv[1:])
    cmd = argv[0]
    if cmd in ("--help", "-h"):
        print(USAGE)
        return
    if not _is_read_only_cli(argv):
        for shadow in find_shadow_states(cwd):
            _warn(f"Stray state found: {shadow} — only {STATE_REL} at the project root counts, "
                  "delete the stray file so no wrong approval state gets read.")

    if cmd == "get" or (cmd == "next" and "--brief" in argv[1:]):
        res = tdq_rust_cli.try_run_rust_cli(
            f"state-{cmd}", [*argv[1:], "--cwd", cwd], single_spawn=True
        )
        if res is not None:
            sys.stderr.write(res[2])
            sys.stdout.write(res[1])
            if res[0] != 0:
                sys.exit(res[0])
            return
    elif cmd in ("next", "set", "init", "approve", "pause", "resume", "lech", "modes", "reset", "phases-doc", "escalate-to-build", "eval-enable", "hotfix", "reset-breaker"):
        rust_args = [cmd, *argv[1:]]
        if "--cwd" not in rust_args:
            rust_args.extend(["--cwd", cwd])
        res = tdq_rust_cli.try_run_rust_cli("state", rust_args, single_spawn=True)
        if res is not None:
            sys.stderr.write(res[2])
            sys.stdout.write(res[1])
            if res[0] != 0:
                sys.exit(res[0])
            return

    if cmd == "next":
        brief = "--brief" in argv[1:]
        for extra in argv[1:]:
            if extra != "--brief":
                _fail(f"Invalid argument: {extra}")
        print(lenh_cho_project(render_next(cwd, load(cwd), brief=brief), cwd))
        return

    if cmd == "modes":
        # Reads no state: it reports which run modes this machine can offer.
        extra = argv[1:]
        if extra not in ([], ["--json"]):
            _fail(f"Invalid argument: {' '.join(extra)}")
        rows = liet_ke_modes(cwd=cwd)
        if extra:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for r in rows:
                dau = "o" if r["chon_duoc"] else "x"
                duoi = "" if r["chon_duoc"] else f" — {r['ly_do']}"
                print(f"[{dau}] {r['ma']} · {r['nhan']}{duoi}")
        return

    if cmd == "phases-doc":
        # Reads/writes no state: it only dumps the PHASE_TABLE constant as markdown.
        extra = argv[1:]
        if extra not in ([], ["--plugin-root"]):
            _fail(f"Invalid argument: {' '.join(extra)}")
        print(render_phases_md(plugin_root=bool(extra)), end="")
        return

    if cmd == "get":
        state = load(cwd) or default_state()
        if len(argv) > 1:
            key = argv[1]
            if key not in state:
                _warn(f"Key not in state: {key}")
                print("")
                return
            value = state.get(key)
            print("" if value is None else (json.dumps(value, ensure_ascii=False)
                                            if not isinstance(value, str) else value))
        else:
            print(json.dumps(state, ensure_ascii=False, indent=2))
        return

    if cmd == "init":
        return _cli_init(cwd, argv)

    if cmd == "set":
        return _cli_set(cwd, argv)

    if cmd == "eval-enable":
        return _cli_eval_enable(cwd, argv[1:])

    if cmd == "escalate-to-build":
        return _cli_escalate_to_build(cwd, argv[1:])

    if cmd in ("pause", "resume"):
        return _cli_implement_pause(cwd, cmd, argv[1:])

    if cmd == "lech":
        return _cli_lech(cwd, argv[1:])

    if cmd == "approve":
        return _cli_approve(cwd, argv[1:])

    if cmd == "diagram":
        _fail(LOI_SO_DO_DA_GO)

    if cmd == "hotfix":
        return _cli_hotfix(cwd, argv[1:])

    if cmd == "reset-breaker":
        return _cli_reset_breaker(cwd, argv[1:])

    if cmd == "reset":
        argv, want_json = _pop_json_flag(argv)
        state = default_state()
        save(cwd, state)
        _echo_state("reset", state, want_json)
        return

    _fail(f"Invalid command: {cmd}")


def _cli_reset_breaker(cwd, rest):
    """`reset-breaker [--json]` — close P0 circuit breaker and clear hard_stopped."""
    rest, want_json = _pop_json_flag(list(rest))
    if rest:
        _fail(f"reset-breaker: unexpected argument {rest[0]!r}.")
    p0_rt = reset_p0_breaker(cwd)
    _info("P0 circuit breaker reset (open=False, hard_stopped=False)")
    if want_json:
        print(json.dumps(p0_rt, ensure_ascii=False, indent=2))
    else:
        print("✅ reset-breaker: open=False hard_stopped=False")


def _cli_hotfix(cwd, rest):
    """Open or pivot into a fast hotfix/feedback express implementation cycle."""
    rest, want_json = _pop_json_flag(list(rest))
    tier = "nho"
    by = ""
    positional = []
    i = 0
    while i < len(rest):
        if rest[i] == "--tier" and i + 1 < len(rest):
            tier = rest[i + 1].strip()
            i += 2
        elif rest[i] == "--by" and i + 1 < len(rest):
            by = rest[i + 1].strip()
            i += 2
        else:
            positional.append(rest[i])
            i += 1
    state = load(cwd) or default_state()
    slug = positional[0] if positional else (state.get("active_request") or "")
    if not slug:
        _fail("hotfix requires a slug or an active_request.")
    if parse_slug(slug) is None:
        _fail(f"Malformed slug: {slug}. Formula: {SLUG_FORMULA}")
    stamp = state.get("updated_at")
    state["active_request"] = slug
    state["lane"] = "quick"
    state["loai_request"] = "hotfix"
    state["quick_approved"] = True
    state["quick_approved_at"] = now_iso()
    state["quick_approved_by"] = (by or f"hotfix tier={tier}")[:BY_MAX]
    state["implement_mode"] = state.get("implement_mode") or "main"
    state["phase"] = "implement"
    state["started_at"] = state.get("started_at") or now_iso()
    ghi_moc_phase(state, "implement")
    save(cwd, state, expect_updated_at=stamp)
    _info(f"hotfix opened: slug={slug} tier={tier} phase=implement")
    _echo_state("hotfix", state, want_json)


if __name__ == "__main__":
    cli(sys.argv[1:])
