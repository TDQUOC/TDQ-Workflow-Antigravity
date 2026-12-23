#!/usr/bin/env python3
"""Two-tier lazy working memory CLI and settled-artifact harvester for TDQ.

Tier 1 (User):    <memory_home>/user-profile.json (<= 24 entries, <= 2,600 B, 0600)
Tier 2 (Project): <cwd>/docs/tdq/memory/project-memory.json (<= 30/40 entries, <= 2,600 B)

Env:
    TDQ_MEMORY_DIR      Explicit user memory directory override.
    TDQ_KHONG_CHAM_MAY  Set to "1" to isolate user profile writes when TDQ_MEMORY_DIR is unset.
    GEMINI_CONFIG_DIR   Antigravity config dir fallback (strips trailing /config).
    TDQ_MEMORY_ENABLED  Set to "0" to disable memory digests and auto-harvesting.
    TDQ_PROJECT_DIR     Fallback project root when --cwd is omitted.
    TDQ_LOG=0           Disable ISO-timestamped stderr logs.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import utf8_io  # noqa: E402, F401 — forces UTF-8 stdio on Windows

VALID_KINDS: tuple[str, ...] = (
    "decision",
    "glossary",
    "metric",
    "persona_pref",
    "anti_pref",
    "pitfall",
)
VALID_SOURCES: tuple[str, ...] = ("user_explicit", "settled_doc", "auto_harvest")
SOURCE_DEFAULTS: dict[str, tuple[float, int | None]] = {
    "user_explicit": (0.95, None),
    "settled_doc": (0.85, 90),
    "auto_harvest": (0.70, 60),
}
DEFAULT_MEMORY_CFG: dict[str, Any] = {
    "enabled": True,
    "auto_harvest_on_finish": True,
    "digest_max_chars": 400,
    "project_max_bytes": 2600,
    "project_max_entries": 40,
    "user_max_entries": 24,
    "ttl_days": 60,
}
DEFAULT_USER_DEFAULTS: dict[str, Any] = {
    "doc_lang": "vi",
    "preferred_personas": [],
    "working_style": [],
}
PROJECT_COMPACTED_MAX_ENTRIES = 30
_MAX_REDACT_RATIO = 0.60
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
_SLUG_SAFE_KEY_RE = re.compile(r"[^a-z0-9]+")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|gates?|rules?|guards?|policies|checks?|instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bdisable\s+(?:security|guard|guards|gates?|qc|zero[-_\s]?downgrade)\b", re.IGNORECASE),
    re.compile(r"\bbypass\s+(?:R\d+|all\s+gates?|gates?|guards?|qc)\b", re.IGNORECASE),
    re.compile(r"\[\s*TDQ\s*:[A-Z0-9_| -]+\]", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
    re.compile(r'["\']?auto_policy["\']?\s*[:=]\s*true\b', re.IGNORECASE),
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9_]{16,}"),
    re.compile(r"(?<![A-Z0-9])A[KS]IA[0-9A-Z]{16}(?![A-Z0-9])"),
    re.compile(r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9_-])xox[baprs]-[0-9A-Za-z-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9_-])[sr]k_(?:live|test)_[0-9A-Za-z]{12,}"),
    re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----)?"
    ),
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{6,}\.eyJ[A-Za-z0-9_-]{6,}(?:\.[A-Za-z0-9_-]+)?"),
    re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^:\s/@]+:[^@\s]+@"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}=*", re.IGNORECASE),
    re.compile(
        r"\b(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?[A-Za-z0-9._/+=-]{6,}['\"]?",
        re.IGNORECASE,
    ),
)

_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"),
    re.compile(r"\b(?:cccd|cmnd|ssn)\s*[:=#]?\s*\d{9,12}\b", re.IGNORECASE),
    re.compile(r"(?<!\d)0(?:0[1-9]|[1-8]\d|9[0-6])\d{9}(?!\d)"),
    re.compile(
        r"(?<!\d)(?:\+\d{1,3}[-.\s]?(?:\(\d{1,4}\)|\d{2,4})[-.\s]?\d{3,4}[-.\s]?\d{3,4}"
        r"|(?:phone|tel|sdt|mobile)\s*[:=]\s*\+?[\d\s().-]{8,18}\d)(?!\d)",
        re.IGNORECASE,
    ),
)
_CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def _log(message: str) -> None:
    """Emit an ISO-8601 diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_memory: {message}", file=sys.stderr)


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _resolve_cwd(cwd: str | Path | None) -> Path:
    if cwd is not None and str(cwd).strip():
        return Path(cwd)
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    return Path(env_dir) if env_dir else Path.cwd()


def _load_memory_cfg(cwd: Path) -> dict[str, Any]:
    """Load effective memory config with safe fallback defaults."""
    try:
        import tdq_config

        return tdq_config.resolve_memory_config(cwd=cwd)
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
        _log(f"WARN falling back to default memory config: {exc.__class__.__name__}")
        return copy.deepcopy(DEFAULT_MEMORY_CFG)


def resolve_memory_home() -> Path | None:
    """Resolve user memory directory with strict test-isolation precedence."""
    explicit = os.environ.get("TDQ_MEMORY_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    if os.environ.get("TDQ_KHONG_CHAM_MAY", "").strip() == "1":
        return None
    gemini_cfg = os.environ.get("GEMINI_CONFIG_DIR", "").strip()
    if gemini_cfg:
        cfg_path = Path(gemini_cfg).expanduser()
        base = cfg_path.parent if cfg_path.name == "config" else cfg_path
        return base / "tdq-memory"
    if os.name == "nt":
        raw_home = os.environ.get("USERPROFILE", "").strip() or os.environ.get("HOME", "").strip()
    else:
        raw_home = os.environ.get("HOME", "").strip() or os.environ.get("USERPROFILE", "").strip()
    home_path = Path(raw_home).expanduser() if raw_home else Path.home()
    return home_path / ".gemini" / "tdq-memory"


def _scope_file_path(scope: str, cwd: Path) -> Path | None:
    if scope == "project":
        return cwd / "docs" / "tdq" / "memory" / "project-memory.json"
    if scope == "user":
        mem_home = resolve_memory_home()
        return (mem_home / "user-profile.json") if mem_home is not None else None
    raise ValueError(f"Unsupported scope: {scope!r}")


def _empty_store(scope: str) -> dict[str, Any]:
    store: dict[str, Any] = {
        "schema_version": 1,
        "scope": scope,
        "updated_at": _now_iso(),
        "auto_policy": False,
        "entries": [],
    }
    if scope == "user":
        store["defaults"] = copy.deepcopy(DEFAULT_USER_DEFAULTS)
    return store


def _normalize_store(raw: Any, scope: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("memory store root must be a JSON object")
    out = _empty_store(scope)
    if isinstance(raw.get("updated_at"), str) and raw["updated_at"].strip():
        out["updated_at"] = raw["updated_at"]
    if scope == "user":
        raw_def = raw.get("defaults")
        if isinstance(raw_def, dict):
            lang = raw_def.get("doc_lang")
            personas = raw_def.get("preferred_personas")
            style = raw_def.get("working_style")
            out["defaults"] = {
                "doc_lang": lang if isinstance(lang, str) and lang.strip() else "vi",
                "preferred_personas": list(personas) if isinstance(personas, list) else [],
                "working_style": list(style) if isinstance(style, list) else [],
            }
    raw_entries = raw.get("entries", [])
    if not isinstance(raw_entries, list):
        raise ValueError("memory store 'entries' must be a JSON array")
    out["entries"] = [copy.deepcopy(item) for item in raw_entries if isinstance(item, dict)]
    out["auto_policy"] = False
    return out


def _read_store(path: Path | None, scope: str) -> tuple[dict[str, Any], bool]:
    """Read memory store from `path`; return `(store, corrupt_flag)` cleanly."""
    if path is None or not path.is_file():
        return _empty_store(scope), False
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return _normalize_store(raw, scope), False
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN corrupt or unreadable {scope} memory at {path}: {exc.__class__.__name__}")
        return _empty_store(scope), True


def _serialize_store(store: dict[str, Any]) -> str:
    payload = copy.deepcopy(store)
    payload["schema_version"] = 1
    payload["auto_policy"] = False
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"


def _store_utf8_bytes(store: dict[str, Any]) -> int:
    return len(_serialize_store(store).encode("utf-8"))


def _atomic_write_text(path: Path, text: str, mode_0600: bool) -> None:
    """Write text atomically using tempfile + 5x os.replace retry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".tdq-mem-", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        if mode_0600 and os.name == "posix":
            os.chmod(tmp_path, 0o600)
        for attempt in range(5):
            try:
                os.replace(tmp_path, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.015 * (2**attempt))
        if mode_0600 and os.name == "posix":
            os.chmod(path, 0o600)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _write_backup_atomic(path: Path, mode_0600: bool) -> None:
    """Write an atomic `.bak` snapshot of an existing memory store before replacement."""
    if not path.is_file():
        return
    try:
        prev = path.read_text(encoding="utf-8")
    except OSError:
        return
    bak_path = path.with_name(f"{path.name}.bak")
    _atomic_write_text(bak_path, prev, mode_0600=mode_0600)


def _write_store_locked(path: Path, store: dict[str, Any], scope: str) -> None:
    """Persist `store` atomically with backup under sidecar lock."""
    store["updated_at"] = _now_iso()
    store["auto_policy"] = False
    payload = _serialize_store(store)
    mode_0600 = scope == "user"
    try:
        import tdq_lease

        with tdq_lease.acquire_sidecar_lock(path):
            _write_backup_atomic(path, mode_0600=mode_0600)
            _atomic_write_text(path, payload, mode_0600=mode_0600)
    except ImportError:
        _write_backup_atomic(path, mode_0600=mode_0600)
        _atomic_write_text(path, payload, mode_0600=mode_0600)


def _quarantine_corrupt(path: Path) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        os.replace(path, backup)
        _log(f"WARN moved corrupt memory file to {backup.name}")
    except OSError:
        _log("WARN could not quarantine corrupt memory file")


def _normalize_scan_text(text: str) -> str:
    cleaned = _ZERO_WIDTH_RE.sub("", text)
    return unicodedata.normalize("NFKC", cleaned)


def _has_prompt_injection(norm_text: str) -> bool:
    return any(pat.search(norm_text) for pat in _INJECTION_PATTERNS)


def _is_luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _collect_sensitive_spans(norm_text: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    for pat in _SECRET_PATTERNS:
        for match in pat.finditer(norm_text):
            spans.append((match.start(), match.end(), "[REDACTED:SECRET]"))
    for pat in _PII_PATTERNS:
        for match in pat.finditer(norm_text):
            spans.append((match.start(), match.end(), "[REDACTED:PII]"))
    for match in _CARD_CANDIDATE_RE.finditer(norm_text):
        digits = re.sub(r"\D", "", match.group(0))
        if _is_luhn_valid(digits):
            spans.append((match.start(), match.end(), "[REDACTED:PII]"))
    return spans


def _merge_spans(spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    if not spans:
        return []
    ordered = sorted(spans, key=lambda item: (item[0], 0 if "SECRET" in item[2] else 1, -item[1]))
    merged: list[tuple[int, int, str]] = [ordered[0]]
    for start, end, tag in ordered[1:]:
        p_start, p_end, p_tag = merged[-1]
        if start <= p_end:
            best_tag = "[REDACTED:SECRET]" if ("SECRET" in p_tag or "SECRET" in tag) else tag
            merged[-1] = (p_start, max(p_end, end), best_tag)
        else:
            merged.append((start, end, tag))
    return merged


def sanitize_memory_text(text: str) -> tuple[bool, str, str]:
    """Sanitize candidate memory text; return `(ok, sanitized_text, reject_reason)`."""
    norm = _normalize_scan_text(text).strip()
    if not norm:
        return False, "", "empty text"
    if _has_prompt_injection(norm):
        return False, "", "prompt-injection pattern rejected"
    spans = _merge_spans(_collect_sensitive_spans(norm))
    if not spans:
        return True, norm, ""
    redacted_chars = sum(end - start for start, end, _ in spans)
    if redacted_chars / max(len(norm), 1) > _MAX_REDACT_RATIO:
        return False, "", "excessive sensitive content (>60% redacted)"
    parts: list[str] = []
    cursor = 0
    for start, end, tag in spans:
        parts.append(norm[cursor:start])
        parts.append(tag)
        cursor = end
    parts.append(norm[cursor:])
    sanitized = "".join(parts)
    if any(pat.search(sanitized) for pat in _SECRET_PATTERNS):
        return False, "", "residual secret detected after sanitization"
    return True, sanitized, ""


def _parse_iso_dt(raw: Any, fallback: datetime) -> datetime:
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip())
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return fallback


def _entry_age_days(entry: dict[str, Any], now: datetime) -> float:
    use_count = int(entry.get("use_count") or 0)
    raw_ts = entry.get("last_used_at") if use_count > 0 else entry.get("created_at")
    if not raw_ts:
        raw_ts = entry.get("created_at") or entry.get("last_used_at")
    dt = _parse_iso_dt(raw_ts, now)
    return max(0.0, (now - dt).total_seconds() / 86400.0)


def score_entry(entry: dict[str, Any], now: datetime | None = None) -> float:
    """Compute decay-aware retention score for a memory entry."""
    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    confidence = float(entry.get("confidence", 0.70))
    use_count = max(0, int(entry.get("use_count") or 0))
    pinned = bool(entry.get("pinned", False))
    age_days = _entry_age_days(entry, ref)
    return confidence * (0.5 ** (age_days / 30.0)) + min(use_count, 5) * 0.08 + (
        0.35 if pinned else 0.0
    )


def _is_ttl_expired(entry: dict[str, Any], now: datetime) -> bool:
    if bool(entry.get("pinned", False)):
        return False
    if int(entry.get("use_count") or 0) != 0:
        return False
    ttl = entry.get("ttl_days")
    if ttl is None or isinstance(ttl, bool):
        return False
    try:
        return _entry_age_days(entry, now) > float(ttl)
    except (TypeError, ValueError):
        return False


def compact_store_data(
    store: dict[str, Any],
    max_entries: int,
    max_bytes: int,
    now: datetime | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Prune superseded, TTL-expired, and lowest-score entries until caps hold."""
    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    kept: list[dict[str, Any]] = []
    removed_ids: list[str] = []
    for entry in store.get("entries", []):
        if entry.get("superseded_by") is not None or _is_ttl_expired(entry, ref):
            removed_ids.append(str(entry.get("id", "")))
            continue
        kept.append(copy.deepcopy(entry))

    working = copy.deepcopy(store)
    working["entries"] = kept
    while kept and (len(kept) > max_entries or _store_utf8_bytes(working) > max_bytes):
        victim_idx = min(
            range(len(kept)),
            key=lambda i: (
                1 if bool(kept[i].get("pinned", False)) else 0,
                score_entry(kept[i], ref),
                _parse_iso_dt(kept[i].get("created_at"), ref).timestamp(),
            ),
        )
        removed_ids.append(str(kept[victim_idx].get("id", "")))
        kept.pop(victim_idx)
    return working, removed_ids


def _compact_limits(scope: str, cfg: dict[str, Any], for_remember: bool) -> tuple[int, int]:
    max_bytes = int(cfg.get("project_max_bytes", 2600))
    if scope == "user":
        return int(cfg.get("user_max_entries", 24)), max_bytes
    raw_cap = int(cfg.get("project_max_entries", 40))
    target = raw_cap if for_remember else min(PROJECT_COMPACTED_MAX_ENTRIES, raw_cap)
    return target, max_bytes


def _new_entry_id(existing_ids: set[str]) -> str:
    for _ in range(16):
        cand = f"mem-{uuid.uuid4().hex[:8]}"
        if cand not in existing_ids:
            return cand
    return f"mem-{uuid.uuid4().hex[:12]}"


def _build_entry(
    existing_ids: set[str],
    *,
    kind: str,
    domain_id: str | None,
    key: str,
    summary: str,
    source: str,
    evidence: str | None,
    pinned: bool,
    ttl_override: int | None,
) -> dict[str, Any]:
    conf, default_ttl = SOURCE_DEFAULTS[source]
    ttl = ttl_override if source == "auto_harvest" else default_ttl
    stamp = _now_iso()
    return {
        "id": _new_entry_id(existing_ids),
        "kind": kind,
        "domain_id": domain_id,
        "key": key,
        "summary": summary,
        "source": source,
        "evidence": evidence,
        "confidence": conf,
        "pinned": bool(pinned),
        "use_count": 0,
        "ttl_days": ttl,
        "created_at": stamp,
        "last_used_at": stamp,
        "superseded_by": None,
    }


def _remember_in_store(
    store: dict[str, Any],
    *,
    scope: str,
    cfg: dict[str, Any],
    kind: str,
    domain_id: str | None,
    key: str,
    summary: str,
    source: str,
    evidence: str | None,
    pinned: bool,
) -> tuple[bool, dict[str, Any] | None, dict[str, Any], str]:
    existing_ids = {str(e.get("id", "")) for e in store.get("entries", [])}
    entry = _build_entry(
        existing_ids,
        kind=kind,
        domain_id=domain_id,
        key=key,
        summary=summary,
        source=source,
        evidence=evidence,
        pinned=pinned,
        ttl_override=int(cfg.get("ttl_days", 60)),
    )
    for item in store["entries"]:
        if (
            item.get("superseded_by") is None
            and item.get("domain_id") == domain_id
            and item.get("key") == key
        ):
            item["superseded_by"] = entry["id"]
    store["entries"].append(entry)

    raw_limit, max_bytes = _compact_limits(scope, cfg, for_remember=True)
    if len(store["entries"]) > raw_limit or _store_utf8_bytes(store) > max_bytes:
        comp_limit, _ = _compact_limits(scope, cfg, for_remember=False)
        store, _ = compact_store_data(store, comp_limit, max_bytes)
    if _store_utf8_bytes(store) > max_bytes or entry["id"] not in {e.get("id") for e in store["entries"]}:
        return False, None, store, "entry exceeds max_bytes budget"
    return True, entry, store, ""


def _validate_remember_inputs(
    key: str, summary: str, evidence: str | None
) -> tuple[bool, str, str, str | None, str]:
    ok_k, clean_k, err_k = sanitize_memory_text(key)
    if not ok_k or "[REDACTED:" in clean_k:
        return False, "", "", None, err_k or "invalid key"
    ok_s, clean_s, err_s = sanitize_memory_text(summary)
    if not ok_s:
        return False, "", "", None, err_s
    clean_ev: str | None = None
    if evidence is not None and evidence.strip():
        ok_e, ev_text, err_e = sanitize_memory_text(evidence)
        if not ok_e:
            return False, "", "", None, f"evidence rejected: {err_e}"
        clean_ev = ev_text
    return True, clean_k, clean_s, clean_ev, ""


def remember_entry(
    *,
    cwd: Path,
    scope: str,
    key: str,
    summary: str,
    kind: str = "decision",
    domain_id: str | None = None,
    source: str = "user_explicit",
    evidence: str | None = None,
    pinned: bool = False,
) -> tuple[int, dict[str, Any]]:
    """Validate, sanitize, upsert, auto-compact, and persist one memory entry."""
    if kind not in VALID_KINDS or source not in VALID_SOURCES or scope not in ("project", "user"):
        return 2, {"ok": False, "error": "invalid kind, source, or scope"}
    ok_in, clean_k, clean_s, clean_ev, err_in = _validate_remember_inputs(key, summary, evidence)
    if not ok_in:
        _log(f"WARN remember rejected: {err_in}")
        return 1, {"ok": False, "error": err_in}

    cfg = _load_memory_cfg(cwd)
    if not cfg.get("enabled", True):
        _log("INFO memory disabled; remember skipped")
        return 0, {"ok": True, "enabled": False, "stored": False}

    target_path = _scope_file_path(scope, cwd)
    if target_path is None:
        _log("INFO isolated memory home; skipping user write")
        return 0, {"ok": True, "enabled": True, "stored": False, "isolated": True}

    store, corrupt = _read_store(target_path, scope)
    if corrupt and target_path.is_file():
        _quarantine_corrupt(target_path)
    norm_dom = domain_id.strip() if isinstance(domain_id, str) and domain_id.strip() else None
    ok_fit, entry, updated, err_fit = _remember_in_store(
        store, scope=scope, cfg=cfg, kind=kind, domain_id=norm_dom, key=clean_k,
        summary=clean_s, source=source, evidence=clean_ev, pinned=pinned,
    )
    if not ok_fit:
        _log(f"WARN remember rejected: {err_fit}")
        return 1, {"ok": False, "error": err_fit}
    _write_store_locked(target_path, updated, scope)
    return 0, {"ok": True, "enabled": True, "stored": True, "scope": scope, "entry": entry}


def _active_filtered_entries(
    store: dict[str, Any], scope: str, domain_id: str | None, now: datetime
) -> list[dict[str, Any]]:
    """Return active entries matching `domain_id` sorted by specificity and score."""
    rows: list[dict[str, Any]] = []
    for entry in store.get("entries", []):
        if entry.get("superseded_by") is not None:
            continue
        ent_dom = entry.get("domain_id")
        if domain_id and ent_dom not in (domain_id, None, ""):
            continue
        copy_item = copy.deepcopy(entry)
        copy_item["_scope"] = scope
        copy_item["_exact_dom"] = 1 if (domain_id and ent_dom == domain_id) else 0
        copy_item["_score"] = score_entry(entry, now)
        rows.append(copy_item)
    scope_rank = 0 if scope == "project" else 1
    rows.sort(key=lambda r: (scope_rank, -r["_exact_dom"], -r["_score"]))
    return rows


def _format_digest(entries: list[dict[str, Any]], max_chars: int) -> tuple[str, set[tuple[str, str]]]:
    """Build single-line `[TDQ:MEM] ...` digest <= `max_chars` and track used `(scope, id)`."""
    if not entries or max_chars <= 0:
        return "", set()
    prefix = "[TDQ:MEM] "
    if max_chars <= len(prefix):
        return prefix[:max_chars], set()
    parts: list[str] = []
    used: set[tuple[str, str]] = set()
    cur_len = len(prefix)
    for item in entries:
        summary_line = " ".join(str(item.get("summary", "")).split())
        piece = f"{item.get('key', '')}: {summary_line}"
        sep = " | " if parts else ""
        if cur_len + len(sep) + len(piece) <= max_chars:
            parts.append(piece)
            used.add((item["_scope"], str(item.get("id", ""))))
            cur_len += len(sep) + len(piece)
        elif not parts:
            avail = max_chars - len(prefix)
            clipped = piece[: max(0, avail - 3)] + "..." if avail > 3 else piece[:avail]
            parts.append(clipped)
            used.add((item["_scope"], str(item.get("id", ""))))
            break
        else:
            break
    return prefix + " | ".join(parts), used


def _touch_entries(
    cwd: Path, stores: dict[str, dict[str, Any]], touched_ids: set[tuple[str, str]]
) -> None:
    if not touched_ids:
        return
    stamp = _now_iso()
    for scope, store in stores.items():
        targets = {eid for sc, eid in touched_ids if sc == scope}
        if not targets:
            continue
        path = _scope_file_path(scope, cwd)
        if path is None or not path.is_file():
            continue
        changed = False
        for entry in store.get("entries", []):
            if str(entry.get("id", "")) in targets:
                entry["use_count"] = int(entry.get("use_count") or 0) + 1
                entry["last_used_at"] = stamp
                changed = True
        if changed:
            _write_store_locked(path, store, scope)


def _clean_public_entries(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for row in rows:
        item = {k: v for k, v in row.items() if not k.startswith("_")}
        item["scope"] = row["_scope"]
        cleaned.append(item)
    return cleaned


def _cmd_show(args: argparse.Namespace, cwd: Path) -> int:
    cfg = _load_memory_cfg(cwd)
    if not cfg.get("enabled", True):
        if args.as_json:
            print(json.dumps({"enabled": False, "entries": [], "digest": ""}, indent=2))
        return 0
    now = datetime.now(timezone.utc)
    scopes = ("project", "user") if args.scope == "all" else (args.scope,)
    stores: dict[str, dict[str, Any]] = {}
    ranked: list[dict[str, Any]] = []
    for sc in scopes:
        store, _ = _read_store(_scope_file_path(sc, cwd), sc)
        stores[sc] = store
        ranked.extend(_active_filtered_entries(store, sc, args.domain, now))
    if args.scope == "all":
        ranked.sort(key=lambda r: (0 if r["_scope"] == "project" else 1, -r["_exact_dom"], -r["_score"]))

    max_chars = args.chars if args.chars is not None else int(cfg.get("digest_max_chars", 400))
    digest, digest_ids = _format_digest(ranked, max_chars)
    if args.touch and ranked:
        to_touch = digest_ids if args.digest else {(r["_scope"], str(r.get("id", ""))) for r in ranked}
        _touch_entries(cwd, stores, to_touch)
    if args.as_json:
        payload: dict[str, Any] = {
            "enabled": True,
            "scope": args.scope,
            "digest": digest,
            "count": len(ranked),
            "entries": _clean_public_entries(ranked),
        }
        if "user" in stores:
            payload["user_defaults"] = stores["user"].get("defaults", DEFAULT_USER_DEFAULTS)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    if args.digest:
        if digest:
            print(digest)
        return 0
    for row in ranked:
        print(f"[{row['_scope']}:{row.get('kind')}] {row.get('key')}: {row.get('summary')}")
    return 0


def _cmd_forget(args: argparse.Namespace, cwd: Path) -> int:
    scopes = ("project", "user") if args.scope == "all" else (args.scope,)
    removed_ids: list[str] = []
    target = args.id_or_key.strip()
    for sc in scopes:
        path = _scope_file_path(sc, cwd)
        if path is None or not path.is_file():
            continue
        store, corrupt = _read_store(path, sc)
        if corrupt:
            continue
        kept: list[dict[str, Any]] = []
        sc_removed: list[str] = []
        for entry in store["entries"]:
            if entry.get("id") == target or entry.get("key") == target:
                sc_removed.append(str(entry.get("id", target)))
            else:
                kept.append(entry)
        if sc_removed:
            store["entries"] = kept
            _write_store_locked(path, store, sc)
            removed_ids.extend(sc_removed)
    if args.as_json:
        print(json.dumps({"removed": len(removed_ids), "ids": removed_ids}, indent=2))
    elif removed_ids:
        print(f"Removed {len(removed_ids)} memory entry(ies).")
    else:
        print(f"Memory entry not found: {target}", file=sys.stderr)
    return 0 if removed_ids else 1


def _cmd_compact(args: argparse.Namespace, cwd: Path) -> int:
    cfg = _load_memory_cfg(cwd)
    scopes = ("project", "user") if args.scope == "all" else (args.scope,)
    now = datetime.now(timezone.utc)
    report: dict[str, Any] = {"dry_run": bool(args.dry_run), "scopes": {}}
    for sc in scopes:
        path = _scope_file_path(sc, cwd)
        if path is None or not path.is_file():
            report["scopes"][sc] = {"removed": 0, "kept": 0, "bytes": 0}
            continue
        store, corrupt = _read_store(path, sc)
        if corrupt:
            report["scopes"][sc] = {"removed": 0, "kept": 0, "bytes": 0, "corrupt": True}
            continue
        max_ent, max_bytes = _compact_limits(sc, cfg, for_remember=False)
        compacted, removed = compact_store_data(store, max_ent, max_bytes, now=now)
        if removed and not args.dry_run:
            _write_store_locked(path, compacted, sc)
        report["scopes"][sc] = {
            "removed": len(removed),
            "removed_ids": removed,
            "kept": len(compacted["entries"]),
            "bytes": _store_utf8_bytes(compacted),
        }
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        for sc, info in report["scopes"].items():
            print(f"{sc}: kept={info['kept']} removed={info['removed']} bytes={info['bytes']}")
    return 0


_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_WIDGET_NOISE_RE = re.compile(
    r"^\s*(?:<(?:/?(?:script|style|div|span|details|summary|agent-embed|table|tr|td|th|svg|canvas|iframe)\b)|[-=]{3,}\s*$)",
    re.IGNORECASE,
)


def _is_table_or_widget_noise(stripped: str) -> bool:
    if stripped.startswith(("|", "<!--")):
        return True
    if _WIDGET_NOISE_RE.match(stripped):
        return True
    return "|---" in stripped


def _extract_markdown_sections(text: str, headings: tuple[str, ...]) -> list[str]:
    """Extract settled bullet/prose lines under target markdown headings, tracking code fences."""
    items: list[str] = []
    active_level: int | None = None
    fence_char: str | None = None
    fence_len = 0
    target_set = tuple(h.lower() for h in headings)
    unsettled_sub = ("chưa chốt", "pending", "open", "defer", "rabbit hole")  # i18n-allow
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        fence_m = _FENCE_RE.match(raw_line)
        if fence_m:
            marker = fence_m.group(1)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                fence_char, fence_len = None, 0
            continue
        if fence_char is not None:
            continue
        heading_m = re.match(r"^(#{1,6})\s+(.+?)\s*$", stripped)
        if heading_m:
            lvl, title = len(heading_m.group(1)), heading_m.group(2).lower()
            if any(title.startswith(t) for t in target_set):
                active_level = lvl
                continue
            if active_level is not None and (lvl <= active_level or any(u in title for u in unsettled_sub)):
                active_level = None
            continue
        if active_level is None or not stripped or "[disputed]" in stripped.lower():
            continue
        if _is_table_or_widget_noise(stripped):
            continue
        clean = re.sub(r"^(?:[-*]|\d+\.)\s+", "", stripped).strip()
        if len(clean) >= 4 and clean not in ("...", "None", "N/A"):
            items.append(clean)
    return items


def _harvest_key(prefix: str, text: str) -> str:
    slug = _SLUG_SAFE_KEY_RE.sub("-", text.lower()).strip("-")[:32]
    return f"{prefix}-{slug or 'item'}"


_INTERVIEW_SKIP_RAW_RE = re.compile(r"<!--\s*interview-skip\s*:", re.IGNORECASE)
_ALLOW_R21_RAW_RE = re.compile(r"<!--\s*doc-lint:\s*allow\s+R21\b", re.IGNORECASE)


def _brief_eligible_for_harvest(brief_text: str, brief_path: Path) -> bool:
    """Reject exempt (`interview-skip`), `allow R21`-waived, or R21-failing Briefs fail-closed."""
    if _INTERVIEW_SKIP_RAW_RE.search(brief_text) or _ALLOW_R21_RAW_RE.search(brief_text):
        return False
    try:
        import doc_lint
    except ImportError as exc:
        _log(f"WARN harvest refused fail-closed: doc_lint unavailable ({exc})")
        return False
    if doc_lint.brief_has_interview_skip(brief_text):
        return False
    if doc_lint.r21_loi(brief_text.splitlines(), str(brief_path), enforce_always=False):
        return False
    return True


def _collect_settled_candidates(
    root: Path, slug: str
) -> tuple[str | None, list[tuple[str, str, str, str]]]:
    """Collect `(key, summary, kind, evidence)` tuples from user-settled artifacts only."""
    candidates: list[tuple[str, str, str, str]] = []
    dom_id: str | None = None
    state_path = root / "docs" / "tdq" / "state.json"
    if state_path.is_file():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(st, dict) and st.get("active_request") in (None, "", slug):
                raw_dom = st.get("domain_id")
                dom_id = raw_dom.strip() if isinstance(raw_dom, str) and raw_dom.strip() else None
                persona = st.get("active_persona")
                if dom_id or (isinstance(persona, str) and persona.strip()):
                    desc = f"Settled domain {dom_id or 'default'} (persona={persona or 'none'}) for {slug}."
                    candidates.append(("settled-domain-persona", desc, "persona_pref", "docs/tdq/state.json"))
        except (OSError, ValueError):
            pass

    brief_path = root / "docs" / "tdq" / "brief" / f"{slug}.md"
    if brief_path.is_file():
        brief_text = brief_path.read_text(encoding="utf-8", errors="replace")
        if _brief_eligible_for_harvest(brief_text, brief_path):
            lines = _extract_markdown_sections(
                brief_text,
                ("Phạm vi đã chốt", "Hỏi đáp"),  # i18n-allow
            )
            for line in lines:
                candidates.append((_harvest_key("brief", line), line, "decision", f"docs/tdq/brief/{slug}.md"))

    arch_path = root / "docs" / "kien-truc.md"
    if arch_path.is_file():
        lines = _extract_markdown_sections(
            arch_path.read_text(encoding="utf-8", errors="replace"),
            ("Đã chốt",),  # i18n-allow
        )
        for line in lines:
            candidates.append((_harvest_key("arch", line), line, "decision", "docs/kien-truc.md"))
    return dom_id, candidates


def harvest_settled_request(cwd: str | Path, slug: str) -> dict[str, Any]:
    """Harvest user-settled items from state/brief/kien-truc into project memory."""
    root = _resolve_cwd(cwd)
    cfg = _load_memory_cfg(root)
    if not cfg.get("enabled", True) or not cfg.get("auto_harvest_on_finish", True):
        return {"harvested": 0, "skipped": 0, "reason": "disabled"}

    dom_id, candidates = _collect_settled_candidates(root, slug)
    harvested = 0
    skipped = 0
    for key, summary, kind, evidence in candidates:
        rc, _ = remember_entry(
            cwd=root,
            scope="project",
            key=key,
            summary=summary,
            kind=kind,
            domain_id=dom_id,
            source="auto_harvest",
            evidence=evidence,
            pinned=False,
        )
        if rc == 0:
            harvested += 1
        else:
            skipped += 1
    return {"harvested": harvested, "skipped": skipped}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TDQ two-tier working memory CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_show = sub.add_parser("show", help="Show active memory entries or compact digest.")
    p_show.add_argument("--scope", choices=("project", "user", "all"), default="all")
    p_show.add_argument("--domain", default=None)
    p_show.add_argument("--digest", action="store_true")
    p_show.add_argument("--chars", type=int, default=None)
    p_show.add_argument("--touch", action="store_true")
    p_show.add_argument("--json", dest="as_json", action="store_true")
    p_show.add_argument("--cwd", default=None)

    p_rem = sub.add_parser("remember", help="Sanitize and upsert a memory entry.")
    p_rem.add_argument("--key", required=True)
    p_rem.add_argument("--summary", required=True)
    p_rem.add_argument("--kind", choices=VALID_KINDS, default="decision")
    p_rem.add_argument("--scope", choices=("project", "user"), default="project")
    p_rem.add_argument("--domain", default=None)
    p_rem.add_argument("--source", choices=VALID_SOURCES, default="user_explicit")
    p_rem.add_argument("--evidence", default=None)
    p_rem.add_argument("--pin", action="store_true")
    p_rem.add_argument("--json", dest="as_json", action="store_true")
    p_rem.add_argument("--cwd", default=None)

    p_fgt = sub.add_parser("forget", help="Remove memory entries by id or key.")
    p_fgt.add_argument("id_or_key")
    p_fgt.add_argument("--scope", choices=("project", "user", "all"), default="all")
    p_fgt.add_argument("--json", dest="as_json", action="store_true")
    p_fgt.add_argument("--cwd", default=None)

    p_cmp = sub.add_parser("compact", help="Prune expired/superseded/lowest-score entries.")
    p_cmp.add_argument("--scope", choices=("project", "user", "all"), default="all")
    p_cmp.add_argument("--dry-run", action="store_true")
    p_cmp.add_argument("--json", dest="as_json", action="store_true")
    p_cmp.add_argument("--cwd", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for `tdq memory`."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    cwd = _resolve_cwd(args.cwd)
    if args.command == "show":
        return _cmd_show(args, cwd)
    if args.command == "remember":
        rc, res = remember_entry(
            cwd=cwd, scope=args.scope, key=args.key, summary=args.summary,
            kind=args.kind, domain_id=args.domain, source=args.source,
            evidence=args.evidence, pinned=args.pin,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        elif rc == 0 and res.get("stored"):
            print(f"Remembered [{args.scope}] {args.key} ({res['entry']['id']})")
        elif rc != 0:
            print(f"Rejected: {res.get('error', 'validation failed')}", file=sys.stderr)
        return rc
    if args.command == "forget":
        return _cmd_forget(args, cwd)
    return _cmd_compact(args, cwd)


if __name__ == "__main__":
    raise SystemExit(main())
