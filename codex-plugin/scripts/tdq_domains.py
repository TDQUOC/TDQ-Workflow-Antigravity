#!/usr/bin/env python3
"""Load, route, synthesize, and enforce TDQ domain packs and zero-downgrade locks.

Env:
    TDQ_DOMAIN_ROUTER_ENABLED   Override p1.domain_router_enabled (1/0).
    TDQ_ZERO_DOWNGRADE_ENABLED  Override p1.zero_downgrade_enabled (1/0).
    TDQ_PROJECT_DIR             Fallback project root when cwd is omitted.
    TDQ_LOG=0                   Disable ISO-timestamped diagnostics on stderr.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import tdq_config
import tdq_rust_cli
import utf8_io

DEFAULT_DOMAIN_ID = "code-build"
LEGACY_ALIAS_IDS = {"research-rca": "deep-research"}
DEFAULT_DOMAINS_DIR = Path(__file__).resolve().parent / "defaults" / "domains"
PROJECT_DOMAINS_REL = Path("docs") / "tdq" / "domains"
STATE_REL = Path("docs") / "tdq" / "state.json"

REQUIRED_PACK_KEYS: tuple[str, ...] = (
    "schema_version",
    "domain_id",
    "title",
    "default_work_kind",
    "allow_downgrade",
    "escalate_on_code_edit",
    "preferred_lane",
    "default_muc_qc",
    "preferred_skills",
    "keywords_en",
    "keywords_vi_ascii",
)

REQUIRED_PACK_KEYS_V2: tuple[str, ...] = (
    "aliases",
    "persona_title",
    "mandate",
    "methodology",
    "diagnostic_probes",
    "anti_shortcuts",
    "deliverable_shape",
    "qc_profile",
    "artifact_exec_policy",
)

_VALID_WORK_KINDS = frozenset({"build", "investigate"})
_VALID_LANES = frozenset({"quick", "full"})
_VALID_MUC_QC = frozenset({"lite", "standard", "full", "ultra", "off"})
_SLUG_RE = re.compile(r"\A[a-z0-9][a-z0-9-]*\Z", re.ASCII)

_BOOL_MAP: dict[str, bool] = {
    "1": True, "true": True, "yes": True, "on": True,
    "0": False, "false": False, "no": False, "off": False,
}

_BUILTIN_CODE_BUILD: dict[str, Any] = {
    "schema_version": 2,
    "domain_id": DEFAULT_DOMAIN_ID,
    "aliases": ["software", "engineering", "build"],
    "title": "Engineering Code and Feature Delivery",
    "persona_title": "Principal Product & Software Engineer",
    "default_work_kind": "build",
    "allow_downgrade": False,
    "escalate_on_code_edit": False,
    "preferred_lane": "full",
    "default_muc_qc": "full",
    "priority": 0,
    "preferred_skills": ["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report"],
    "keywords_en": ["implement", "fix", "refactor", "feature", "bug", "test", "api", "script", "code"],
    "keywords_vi_ascii": ["sua loi", "tinh nang", "viet code", "nang cap", "tai cau truc"],
}

_NEG_OR_COND_TOKENS = frozenset({
    "khong", "dung", "chua", "tranh", "not", "never", "dont", "no",
    "neu", "if", "when", "suppose", "test", "fixture", "example", "mock",
})

_YOU_ARE_ROLE_WORDS = frozenset({
    "expert", "specialist", "architect", "auditor", "analyst", "engineer",
    "designer", "researcher", "scientist", "strategist", "reviewer", "advisor",
    "lawyer", "consultant", "commander", "lead", "developer", "officer",
    "chuyen", "kien", "kiem", "nha", "ky", "luat",
})

_CUSTOM_MARKER_TOKENS = frozenset({
    "lawyer", "attorney", "legal", "gdpr", "compliance", "ccpa", "hipaa",
    "bioinformatics", "epidemiology", "clinical", "medical", "physician",
    "doctor", "nurse", "pharma", "pharmacist", "accountant", "tax",
    "payroll", "curriculum", "teacher", "professor", "supply", "logistics",
    "procurement", "recruiter", "hr", "economist",
})

_CUSTOM_MARKER_PHRASES = (
    ("luat", "su"), ("tuan", "thu"), ("nghi", "dinh"), ("bac", "si"),
    ("y", "te"), ("sinh", "tin"), ("game", "economy"), ("kinh", "te", "game"),
    ("ke", "toan"), ("nhan", "su"), ("chuoi", "cung", "ung"),
)

_BUILD_SINGLES = frozenset({"code", "implement", "refactor", "build", "coding", "develop", "patch"})
_BUILD_PHRASES = (
    ("viet", "code"), ("sua", "loi"), ("va", "loi"), ("lap", "trinh"),
    ("write", "code"), ("fix", "bug"), ("xay", "dung"), ("xay", "he", "thong"),
    ("xay", "pipeline"), ("xay", "ung", "dung"), ("xay", "app"),
    ("xay", "api"), ("xay", "tinh", "nang"), ("xay", "chuc", "nang"),
    ("xay", "web"), ("xay", "bot"),
)

_RESET_RE = re.compile(
    r"^(?:hay\s+)?(?:bo\s+vai\s+tro|huy\s+vai\s+tro|reset\s+persona|clear\s+persona|stop\s+acting\s+as|quay\s+ve\s+mac\s+dinh)\b"
)
_LATCH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("vi_identity", re.compile(r"\b(?:ban|jarvis|he\s+thong)\s+(?:la|hay\s+la|se\s+la)\s+(?:mot\s+)?([^,.;:!?\n]{3,80})")),
    ("vi_role", re.compile(r"\b(?:hay\s+)?(?:dong\s+vai|nhan\s+vai|vao\s+vai|giu\s+vai|lam\s+vai|voi\s+tu\s+cach|duoi\s+goc\s+nhin(?:\s+cua)?|tu\s+goc\s+nhin(?:\s+cua)?)\s+(?:mot\s+|la\s+)?([^,.;:!?\n]{2,80})")),
    ("vi_switch", re.compile(r"\b(?:chuyen\s+sang|them)\s+(?:vai(?:\s+tro)?|chuyen\s+gia|goc\s+nhin)\s+(?:cua\s+)?([^,.;:!?\n]{2,80})")),
    ("en_act", re.compile(r"\b(?:act|behave|respond|think|review|audit|design|analyze)\s+as\s+(?:an?\s+)?([^,.;:!?\n]{2,80})")),
    ("en_you_are", re.compile(r"\b(?:you\s+are|you're|assume\s+the\s+role\s+of|take\s+the\s+persona\s+of|switch\s+(?:role|persona)\s+to|put\s+on\s+the\s+hat\s+of)\s+(?:an?\s+)?([^,.;:!?\n]{2,80})")),
)
_CLAUSE_TRIM_RE = re.compile(
    r"\s+(?:de|hay|giup|to|for|who|that|and\s+(?:fix|write|check|build|review|analyze|backtest|audit|design)|reviewing|analyzing|building)\b"
)
_ROLE_SPLIT_RE = re.compile(r"\s*(?:\+|&|,|\bva\b|\band\b|\bhoi\s+dong\b)\s*")


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_domains: {message}", file=sys.stderr)


def _resolve_cwd(cwd: str | Path | None) -> Path:
    if cwd is not None:
        return Path(cwd)
    env_dir = os.environ.get("TDQ_PROJECT_DIR", "").strip()
    return Path(env_dir) if env_dir else Path.cwd()


def _parse_bool_flag(raw: Any, default: bool, label: str) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, int) and raw in (0, 1):
        return bool(raw)
    if isinstance(raw, str):
        norm = raw.strip().lower()
        if norm in _BOOL_MAP:
            return _BOOL_MAP[norm]
    _log(f"WARN invalid boolean {label}={raw!r}; using {default}")
    return default


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _is_enum(value: Any, allowed: frozenset[str]) -> bool:
    return isinstance(value, str) and value.strip().lower() in allowed


_FIELD_RULES: dict[str, tuple[Callable[[Any], bool], str]] = {
    "schema_version": (lambda v: _is_strict_int(v) and v >= 1, "positive int"),
    "domain_id": (lambda v: isinstance(v, str) and bool(v.strip()), "non-empty str"),
    "title": (lambda v: isinstance(v, str), "str"),
    "default_work_kind": (lambda v: _is_enum(v, _VALID_WORK_KINDS), "build|investigate"),
    "allow_downgrade": (lambda v: isinstance(v, bool), "bool"),
    "escalate_on_code_edit": (lambda v: isinstance(v, bool), "bool"),
    "preferred_lane": (lambda v: _is_enum(v, _VALID_LANES), "quick|full"),
    "default_muc_qc": (lambda v: _is_enum(v, _VALID_MUC_QC), "lite|standard|full|ultra|off"),
    "preferred_skills": (_is_str_list, "list[str]"),
    "keywords_en": (_is_str_list, "list[str]"),
    "keywords_vi_ascii": (_is_str_list, "list[str]"),
    "priority": (_is_strict_int, "int"),
    "aliases": (_is_str_list, "list[str]"),
    "persona_title": (lambda v: isinstance(v, str) and bool(v.strip()), "non-empty str"),
    "mandate": (lambda v: isinstance(v, str) and bool(v.strip()), "non-empty str"),
    "methodology": (_is_str_list, "list[str]"),
    "diagnostic_probes": (_is_str_list, "list[str]"),
    "anti_shortcuts": (_is_str_list, "list[str]"),
    "deliverable_shape": (lambda v: isinstance(v, dict), "object"),
    "qc_profile": (lambda v: isinstance(v, dict), "object"),
    "artifact_exec_policy": (lambda v: isinstance(v, dict), "object"),
}


def _validate_pack_fields(raw: dict[str, Any], *, require_all: bool = False) -> list[str]:
    """Validate present pack field types and required keys when require_all is True."""
    errors: list[str] = []
    if require_all:
        for key in REQUIRED_PACK_KEYS:
            if key not in raw:
                errors.append(f"missing required key '{key}'")
        if _is_strict_int(raw.get("schema_version")) and raw["schema_version"] >= 2:
            for key in REQUIRED_PACK_KEYS_V2:
                if key not in raw:
                    errors.append(f"missing required v2 key '{key}'")
    elif "domain_id" not in raw:
        errors.append("missing required key 'domain_id'")
    for key, (check, expected) in _FIELD_RULES.items():
        if key in raw and not check(raw[key]):
            errors.append(f"invalid '{key}': expected {expected}")
    return errors


def _read_pack_file(path: Path, source_label: str) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN unreadable {source_label} domain pack at {path}: {exc}")
        return None
    if not isinstance(raw, dict):
        _log(f"WARN {source_label} domain pack at {path} is not a JSON object")
        return None
    errors = _validate_pack_fields(raw, require_all=False)
    if errors:
        _log(f"WARN invalid {source_label} domain pack at {path}: {'; '.join(errors)}; skipping")
        return None
    normalized = copy.deepcopy(raw)
    normalized["domain_id"] = raw["domain_id"].strip()
    return normalized


def _merge_pack_entry(
    base: dict[str, Any] | None, incoming: dict[str, Any], did: str
) -> dict[str, Any]:
    merged = copy.deepcopy(base) if base is not None else {}
    base_aliases = list(merged.get("aliases") or []) if isinstance(merged.get("aliases"), list) else []
    merged.update(copy.deepcopy(incoming))
    if base_aliases and isinstance(incoming.get("aliases"), list):
        merged["aliases"] = list(dict.fromkeys([*base_aliases, *incoming["aliases"]]))
    merged["domain_id"] = did
    return merged


def build_alias_map(packs: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Build case-insensitive alias-to-canonical domain_id lookup map."""
    aliases: dict[str, str] = {}
    for did, pack in sorted(packs.items()):
        for raw_alias in pack.get("aliases", []) if isinstance(pack.get("aliases"), list) else []:
            if isinstance(raw_alias, str) and raw_alias.strip():
                key = raw_alias.strip().lower()
                for var in (key, key.replace(" ", "-"), key.replace("-", " ")):
                    if var and var not in packs:
                        aliases.setdefault(var, did)
    for leg, canon in LEGACY_ALIAS_IDS.items():
        if canon in packs and leg not in packs:
            aliases.setdefault(leg, canon)
    for did in packs:
        aliases[did.lower()] = did
    return aliases


def resolve_domain_alias(packs: dict[str, dict[str, Any]], raw_id: str | None) -> str:
    """Resolve an alias such as 'research-rca' to its canonical domain_id."""
    cleaned = str(raw_id or "").strip()
    if not cleaned:
        return ""
    if cleaned in packs:
        return cleaned
    return build_alias_map(packs).get(cleaned.lower(), cleaned)


def _fold_legacy_default_packs(raw_packs: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Skip legacy research-rca default when deep-research declares it in aliases."""
    deep = raw_packs.get("deep-research")
    if isinstance(deep, dict):
        aliases = [str(a).strip().lower() for a in deep.get("aliases", []) if isinstance(a, str)]
        if "research-rca" in aliases and "research-rca" in raw_packs:
            raw_packs.pop("research-rca", None)
    return raw_packs


def _load_dir_packs(
    directory: Path,
    packs: dict[str, dict[str, Any]],
    label: str,
    alias_map: dict[str, str] | None = None,
) -> None:
    if not directory.is_dir():
        return
    for path in sorted(directory.glob("*.json")):
        parsed = _read_pack_file(path, label)
        if parsed is None:
            continue
        raw_did = parsed["domain_id"]
        did = alias_map.get(raw_did.lower(), raw_did) if alias_map is not None else raw_did
        packs[did] = _merge_pack_entry(packs.get(did), parsed, did)


def load_domain_packs(cwd: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Load default domain packs and merge project overrides from docs/tdq/domains/."""
    packs: dict[str, dict[str, Any]] = {}
    _load_dir_packs(DEFAULT_DOMAINS_DIR, packs, "default")
    _fold_legacy_default_packs(packs)
    if DEFAULT_DOMAIN_ID not in packs:
        packs[DEFAULT_DOMAIN_ID] = copy.deepcopy(_BUILTIN_CODE_BUILD)
    alias_map = build_alias_map(packs)
    project_dir = _resolve_cwd(cwd) / PROJECT_DOMAINS_REL
    _load_dir_packs(project_dir, packs, "override", alias_map=alias_map)
    return packs


def _p1_flag_enabled(
    cwd: Path, config: dict[str, Any] | None, env_name: str, key: str
) -> bool:
    raw_env = os.environ.get(env_name)
    if raw_env is not None and raw_env.strip():
        return _parse_bool_flag(raw_env, True, env_name)
    cfg = config if isinstance(config, dict) else tdq_config.load_config(cwd=cwd)
    p1_cfg = cfg.get("p1")
    if isinstance(p1_cfg, dict) and key in p1_cfg:
        return _parse_bool_flag(p1_cfg[key], True, f"p1.{key}")
    if key in cfg:
        return _parse_bool_flag(cfg[key], True, key)
    return True


def _fold_ascii(text: str) -> str:
    from skill_router import bo_dau  # lazy import keeps hook imports decoupled

    return bo_dau(str(text or ""))


def _tokenize_for_routing(text: str) -> list[str]:
    from skill_router import tach_tu  # lazy import keeps hook imports decoupled

    return tach_tu(_fold_ascii(text), bo_hu_tu=False)


def _extract_pack_keywords(
    pack: dict[str, Any],
) -> tuple[list[tuple[str, ...]], set[str]]:
    phrases: list[tuple[str, ...]] = []
    singles: set[str] = set()
    seen_phrases: set[tuple[str, ...]] = set()
    for field in ("keywords_en", "keywords_vi_ascii"):
        items = pack.get(field)
        if not isinstance(items, list):
            continue
        for kw in items:
            words = _tokenize_for_routing(str(kw))
            if len(words) > 1 and tuple(words) not in seen_phrases:
                seen_phrases.add(tuple(words))
                phrases.append(tuple(words))
            elif len(words) == 1:
                singles.add(words[0])
    phrases.sort(key=lambda pw: (-len(pw), pw))
    return phrases, singles


_NHUNG_FALSE_POSITIVES = frozenset({"những", "nhửng", "nhùng", "nhụng"})  # i18n-allow


def _tokenize_with_surface(text: str) -> tuple[list[str], list[str]]:
    """Return `(folded_tokens, raw_surface_words_lower)` aligned for false-positive guards."""
    raw_words = re.findall(r"[^\W_]+", str(text or "").lower())
    from skill_router import tach_tu

    raw_tokens = tach_tu(_fold_ascii(text), bo_hu_tu=False)
    return raw_tokens, raw_words


def _nhung_fp_guard_active(text: str) -> bool:
    """Return True when Vietnamese plural determiner appears without embedded keyword."""
    words = re.findall(r"[^\W_]+", str(text or "").lower())
    has_fp = any(w in _NHUNG_FALSE_POSITIVES for w in words)
    has_real = any(w in ("nhúng", "nhung") for w in words)  # i18n-allow
    return has_fp and not has_real


def _score_pack_spans(
    pack: dict[str, Any],
    raw_tokens: list[str],
    blocked: frozenset[int] | set[int] = frozenset(),
    *,
    source_text: str = "",
) -> tuple[int, set[int]]:
    phrases, singles = _extract_pack_keywords(pack)
    if source_text and "nhung" in singles and _nhung_fp_guard_active(source_text):
        singles = singles - {"nhung"}
    n = len(raw_tokens)
    used: set[int] = set()
    score = 0
    for pw in phrases:
        m = len(pw)
        if n < m:
            continue
        for i in range(n - m + 1):
            if any(k in blocked or k in used for k in range(i, i + m)):
                continue
            if tuple(raw_tokens[i : i + m]) == pw:
                score += 2 + m
                used.update(range(i, i + m))
    for i, tok in enumerate(raw_tokens):
        if i not in blocked and i not in used and tok in singles:
            score += 1
            used.add(i)
    return score, used


def _resolve_route_inputs(
    prompt: str | Path | None,
    cwd: str | Path | None,
    prompt_text: str | None,
) -> tuple[str, Path]:
    if prompt_text is not None:
        raw_cwd = cwd if cwd is not None else prompt
        return str(prompt_text), _resolve_cwd(raw_cwd)
    if isinstance(prompt, Path):
        return ("" if cwd is None else str(cwd)), prompt
    if (
        isinstance(prompt, str)
        and isinstance(cwd, str)
        and os.path.isdir(prompt)
        and not os.path.isdir(cwd)
    ):
        return cwd, Path(prompt)
    return ("" if prompt is None else str(prompt)), _resolve_cwd(cwd)


def _pack_priority(pack: dict[str, Any]) -> int:
    raw = pack.get("priority", 0)
    return raw if _is_strict_int(raw) else 0


def _requires_code_escalation(pack: dict[str, Any]) -> bool:
    if bool(pack.get("escalate_on_code_edit", False)):
        return True
    return str(pack.get("default_work_kind", "")).strip().lower() == "investigate"


def _break_tie(
    packs: dict[str, dict[str, Any]], leaders: list[str], top_score: int
) -> tuple[str, str, list[str]]:
    top_prio = max(_pack_priority(packs[did]) for did in leaders)
    prio_leaders = sorted(did for did in leaders if _pack_priority(packs[did]) == top_prio)
    if len(prio_leaders) == 1:
        return prio_leaders[0], "priority_tie_break", []
    if top_score < 4 or DEFAULT_DOMAIN_ID in prio_leaders:
        return DEFAULT_DOMAIN_ID, "ambiguous_tie_fallback", []
    ordered = sorted(
        prio_leaders,
        key=lambda d: (0 if _requires_code_escalation(packs[d]) else 1, d),
    )
    return ordered[0], "multi_domain_tie", [d for d in ordered[1:]]


def _has_explicit_build_intent(raw_tokens: list[str], blocked: set[int]) -> bool:
    n = len(raw_tokens)
    for i, tok in enumerate(raw_tokens):
        if i not in blocked and tok in _BUILD_SINGLES:
            return True
    for pw in _BUILD_PHRASES:
        m = len(pw)
        for i in range(max(0, n - m + 1)):
            if not any(k in blocked for k in range(i, i + m)):
                if tuple(raw_tokens[i : i + m]) == pw:
                    return True
    return False


def _compute_secondary_lenses(
    packs: dict[str, dict[str, Any]],
    raw_tokens: list[str],
    winner: str,
    winner_used: set[int],
    extra_tied: list[str] | None = None,
    *,
    source_text: str = "",
) -> list[str]:
    tied_set = set(extra_tied or ())
    cands: list[tuple[int, int, str]] = []
    for did in sorted(packs):
        if did == winner:
            continue
        d_score, _ = _score_pack_spans(packs[did], raw_tokens, winner_used, source_text=source_text)
        if d_score >= 4 or did in tied_set:
            cands.append((-d_score, -_pack_priority(packs[did]), did))
    cands.sort()
    return [did for _, _, did in cands]


def _select_best_pack(
    packs: dict[str, dict[str, Any]], prompt: str
) -> tuple[str, str, dict[str, int], list[str], bool]:
    raw_tokens = _tokenize_for_routing(prompt)
    if not raw_tokens:
        return DEFAULT_DOMAIN_ID, "empty_prompt_fallback", {}, [], False
    scored = {did: _score_pack_spans(packs[did], raw_tokens, source_text=prompt) for did in sorted(packs)}
    scores = {did: val for did, (val, _) in scored.items()}
    top_score = max(scores.values(), default=0)
    if top_score <= 0:
        return DEFAULT_DOMAIN_ID, "no_keyword_match_fallback", scores, [], False
    leaders = [did for did in sorted(scores) if scores[did] == top_score]
    if len(leaders) == 1:
        winner, reason, extra_tied = leaders[0], f"keyword_score={top_score}", []
    else:
        winner, reason, extra_tied = _break_tie(packs, leaders, top_score)
    winner_used = scored[winner][1]
    lenses = _compute_secondary_lenses(packs, raw_tokens, winner, winner_used, extra_tied, source_text=prompt)
    code_blocked = set() if winner == DEFAULT_DOMAIN_ID else winner_used
    code_intent = _has_explicit_build_intent(raw_tokens, code_blocked)
    return winner, reason, scores, lenses, code_intent


def _mask_quoted_and_code(text: str) -> str:
    masked = re.sub(r"```[\s\S]*?```", " ", str(text or ""))
    masked = re.sub(r"`[^`\n]+`", " ", masked)
    masked = re.sub(r'"[^"\n]*"', " ", masked)
    return re.sub(r"(?:^|\s)'[^'\n]{1,120}'(?:\s|[.,;!?]|$)", " ", masked)


def _has_neg_or_cond_prefix(folded: str, start: int) -> bool:
    prefix = folded[max(0, start - 24) : start].replace("'", "")
    toks = re.findall(r"[a-z0-9]+", prefix)
    if any(t in _NEG_OR_COND_TOKENS for t in toks):
        return True
    return any(toks[i : i + 2] == ["gia", "su"] for i in range(len(toks) - 1))


def _trim_role_clause(raw_clause: str) -> str:
    trimmed = _CLAUSE_TRIM_RE.split(raw_clause.strip(), maxsplit=1)[0].strip()
    for art in ("a ", "an ", "the ", "mot "):
        if trimmed.startswith(art):
            trimmed = trimmed[len(art) :].strip()
    return trimmed


def extract_persona_latch(prompt: str) -> tuple[str, str]:
    """Extract explicit role assignment or reset command from natural VI/EN text."""
    masked = _mask_quoted_and_code(prompt)
    folded = _fold_ascii(masked).lower()
    if _RESET_RE.match(folded.lstrip()):
        return "clear", ""
    for kind, pattern in _LATCH_PATTERNS:
        for match in pattern.finditer(folded):
            if _has_neg_or_cond_prefix(folded, match.start()):
                continue
            clause = _trim_role_clause(match.group(1))
            if not clause:
                continue
            if kind == "en_you_are":
                words = set(re.findall(r"[a-z0-9]+", clause))
                if not words.intersection(_YOU_ARE_ROLE_WORDS):
                    continue
            return "set", clause
    return "none", ""


def _is_custom_role_phrase(role_tokens: list[str]) -> bool:
    if any(t in _CUSTOM_MARKER_TOKENS for t in role_tokens):
        return True
    n = len(role_tokens)
    for ph in _CUSTOM_MARKER_PHRASES:
        m = len(ph)
        if any(tuple(role_tokens[i : i + m]) == ph for i in range(max(0, n - m + 1))):
            return True
    return False


def _match_single_role(role_text: str, packs: dict[str, dict[str, Any]]) -> str | None:
    tokens = _tokenize_for_routing(role_text)
    if not tokens:
        return None
    alias_map = build_alias_map(packs)
    fillers = {"chuyen", "gia", "expert", "specialist", "senior", "principal", "staff", "lead"}
    core = [t for t in tokens if t not in fillers] or tokens
    for cand in (" ".join(tokens), "-".join(tokens), " ".join(core), "-".join(core)):
        if cand in alias_map:
            return alias_map[cand]
    if _is_custom_role_phrase(tokens):
        return None
    best_did, best_score = None, 0
    for did in sorted(packs):
        sc, _ = _score_pack_spans(packs[did], tokens)
        if did in tokens or did.replace("-", " ") in " ".join(tokens):
            sc += 4
        if sc > best_score:
            best_did, best_score = did, sc
    return best_did if best_score >= 4 else None


def _slugify_role(role_text: str) -> str:
    folded = _fold_ascii(role_text).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:48].strip("-")
    return slug or "specialist"


def _pick_safety_anchor(role_tokens: list[str], packs: dict[str, dict[str, Any]]) -> str:
    joined = " ".join(role_tokens)
    rules: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("security", ("privacy", "gdpr", "ccpa", "hipaa", "compliance", "tuan thu", "nghi dinh", "bao mat", "cyber", "security", "fraud")),
        ("data-analytics", ("bioinformatics", "sinh tin", "epidemiology", "game economy", "kinh te game", "actuarial", "economist", "statistics", "thong ke", "biostatistics", "analytics")),
        ("finance-quant", ("tax", "thue", "accountant", "ke toan", "financial", "valuation", "portfolio", "credit", "treasury", "fintech")),
        ("designer", ("ui", "ux", "brand", "visual", "game design", "industrial design")),
        ("pm-ba-content", ("curriculum", "pedagogy", "copywriter", "content", "product", "hr", "recruiter")),
        ("hardware-iot", ("mechanical", "electrical", "robotics", "aerospace", "automotive", "pcb", "thermal", "physics", "cad", "sensor")),
        ("ai-ml", ("nlp", "computer vision", "reinforcement", "neural", "llm", "ai", "ml")),
    )
    tset = set(role_tokens)
    for anchor, needles in rules:
        if anchor in packs and any((n in tset if " " not in n else n in joined) for n in needles):
            return anchor
    return "deep-research" if "deep-research" in packs else DEFAULT_DOMAIN_ID


def _build_custom_contract(
    title: str, active_persona: str, anchor: str, role_tokens: list[str]
) -> dict[str, Any]:
    reg_words = {"lawyer", "attorney", "legal", "luat", "gdpr", "compliance", "nghi", "medical", "clinical", "doctor", "bac", "physician", "pharmacist", "financial", "investment", "tax", "accountant"}
    if any(t in reg_words for t in role_tokens):
        boundary = "Technical and framework analysis only; not licensed legal, medical, or financial advice."
    else:
        boundary = "Evidence-grounded domain advisory; separate verified facts from assumptions and require explicit sign-off for high-stakes actions."
    return {
        "identity_mandate": {
            "role": title,
            "active_persona": active_persona,
            "safety_anchor_domain": anchor,
            "mandate": f"Protect domain rigor, stakeholder outcomes, and assumption validation as {title}.",
            "epistemic_boundary": boundary,
        },
        "methodology": [
            "Scope, stakeholder objective, and domain constraints framing",
            "Evidence and primary-source verification against domain standards",
            "Structured risk, edge-case, and sensitivity evaluation",
            f"Deliverable synthesis anchored to {anchor} governance",
        ],
        "diagnostic_probes": [
            "What regulatory, operational, or technical constraints bound this decision?",
            "Which baseline metrics, assumptions, or edge cases remain unverified?",
            "What failure mode carries the highest irreversible downside?",
        ],
        "anti_shortcuts": [
            "Never fabricate domain metrics, statutory citations, or unverified claims",
            "Tag every major conclusion as [Verified], [Inferred], or [Disputed]",
            f"Respect {anchor} write-lock and artifact execution boundaries",
        ],
        "deliverable_qc": {
            "qc_code": "QC-CUSTOM",
            "require_r20_crudl": False,
            "deliverable_shape": "Structured domain brief, evidence matrix, and reproducible artifacts in docs/tdq/",
            "checks": [
                "domain_rubric_criteria_ge_3_verified",
                "epistemic_tags_and_provenance_present",
                "zero_pii_or_secret_leakage",
            ],
        },
    }


def synthesize_custom_persona(
    role_text: str, packs: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Synthesize a 5-part custom:<slug> persona contract anchored to a verified pack."""
    resolved = packs if packs is not None else load_domain_packs(None)
    cleaned = " ".join(str(role_text or "").strip().split())
    slug = _slugify_role(cleaned)
    tokens = _tokenize_for_routing(cleaned)
    anchor = _pick_safety_anchor(tokens, resolved)
    anchor_pack = resolved.get(anchor, resolved.get(DEFAULT_DOMAIN_ID, _BUILTIN_CODE_BUILD))
    active_persona = f"custom:{slug}"
    title = _fold_ascii(cleaned) or slug.replace("-", " ").title()
    return {
        "active_persona": active_persona,
        "custom_domain_id": active_persona,
        "domain_id": anchor,
        "safety_anchor_domain": anchor,
        "persona_title": title,
        "escalate_on_code_edit": bool(anchor_pack.get("escalate_on_code_edit", True)),
        "default_muc_qc": str(anchor_pack.get("default_muc_qc", "ultra")),
        "qc_code": "QC-CUSTOM",
        "contract_skeleton": _build_custom_contract(title, active_persona, anchor, tokens),
    }


def resolve_custom_anchor(persona_id: str, packs: dict[str, dict[str, Any]]) -> str:
    """Resolve a custom:<slug> identifier to its closest verified pack."""
    slug = persona_id.split(":", 1)[1] if ":" in persona_id else persona_id
    return _pick_safety_anchor(_tokenize_for_routing(slug.replace("-", " ")), packs)


def _resolve_role_assignment(
    role_text: str,
    packs: dict[str, dict[str, Any]],
    *,
    source_tag: str,
) -> dict[str, Any]:
    parts = [p.strip() for p in _ROLE_SPLIT_RE.split(_fold_ascii(role_text).lower()) if p.strip()]
    matched: list[str] = []
    for part in parts if len(parts) > 1 else [role_text]:
        hit = _match_single_role(part, packs)
        if hit and hit not in matched:
            matched.append(hit)
    if len(matched) >= 2:
        ordered = sorted(matched, key=lambda d: (0 if _requires_code_escalation(packs[d]) else 1, d))
        primary = ordered[0]
        return {
            "domain_id": primary,
            "active_persona": primary,
            "persona_title": str(packs[primary].get("persona_title", packs[primary].get("title", primary))),
            "secondary_lenses": ordered[1:3],
            "reason": "council",
            "matched_via": "council",
            "custom_contract": None,
        }
    if len(matched) == 1:
        did = matched[0]
        return {
            "domain_id": did,
            "active_persona": did,
            "persona_title": str(packs[did].get("persona_title", packs[did].get("title", did))),
            "secondary_lenses": [],
            "reason": source_tag,
            "matched_via": source_tag,
            "custom_contract": None,
        }
    synth = synthesize_custom_persona(role_text, packs)
    return {
        "domain_id": synth["safety_anchor_domain"],
        "active_persona": synth["active_persona"],
        "persona_title": synth["persona_title"],
        "secondary_lenses": [],
        "reason": "custom_synthesizer",
        "matched_via": "custom_synthesizer",
        "custom_contract": synth["contract_skeleton"],
    }


def _build_route_meta(
    pack: dict[str, Any],
    *,
    reason: str,
    enabled: bool,
    scores: dict[str, int],
    matched_via: str,
    active_persona: str | None = None,
    persona_title: str | None = None,
    secondary_lenses: list[str] | None = None,
    code_intent: bool = False,
    custom_contract: dict[str, Any] | None = None,
) -> dict[str, Any]:
    lenses = list(secondary_lenses or [])
    return {
        "route_reason": reason,
        "router_enabled": enabled,
        "scores": scores,
        "canonical_domain_id": pack["domain_id"],
        "matched_via": matched_via,
        "active_persona": active_persona or pack["domain_id"],
        "persona_title": persona_title or str(pack.get("persona_title", pack.get("title", pack["domain_id"]))),
        "secondary_lenses": lenses,
        "code_intent_detected": bool(code_intent),
        "council_recommended": bool(lenses or matched_via == "council"),
        "custom_contract": custom_contract,
    }


def _route_domain_v2(
    prompt: str | Path | None = None,
    cwd: str | Path | None = None,
    explicit: str | None = None,
    *,
    prompt_text: str | None = None,
    persona: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    text, target_cwd = _resolve_route_inputs(prompt, cwd, prompt_text)
    packs = load_domain_packs(target_cwd)
    enabled = _p1_flag_enabled(target_cwd, None, "TDQ_DOMAIN_ROUTER_ENABLED", "domain_router_enabled")
    if not enabled:
        pack = copy.deepcopy(packs[DEFAULT_DOMAIN_ID])
        return pack, _build_route_meta(pack, reason="router_disabled", enabled=False, scores={}, matched_via="router_disabled")
    if isinstance(explicit, str) and explicit.strip():
        exp_raw = explicit.strip()
        resolved = resolve_domain_alias(packs, exp_raw)
        if resolved in packs:
            pack = copy.deepcopy(packs[resolved])
            via = "explicit_alias" if resolved != exp_raw else "explicit"
            return pack, _build_route_meta(pack, reason="explicit", enabled=True, scores={}, matched_via=via)
        _log(f"WARN unknown explicit domain {explicit!r}; falling back to {DEFAULT_DOMAIN_ID}")
        pack = copy.deepcopy(packs[DEFAULT_DOMAIN_ID])
        return pack, _build_route_meta(pack, reason="unknown_explicit_fallback", enabled=True, scores={}, matched_via="fallback")
    return _route_prompt_and_persona(packs, text, persona)


def _route_prompt_and_persona(
    packs: dict[str, dict[str, Any]], text: str, persona: str | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_tokens = _tokenize_for_routing(text) if text.strip() else []
    scores = {did: _score_pack_spans(packs[did], raw_tokens, source_text=text)[0] for did in sorted(packs)} if raw_tokens else {}
    if isinstance(persona, str) and persona.strip():
        role_res = _resolve_role_assignment(persona.strip(), packs, source_tag="explicit_persona")
    else:
        action, clause = extract_persona_latch(text)
        if action == "clear":
            pack = copy.deepcopy(packs[DEFAULT_DOMAIN_ID])
            return pack, _build_route_meta(pack, reason="clear_persona", enabled=True, scores=scores, matched_via="clear_persona")
        role_res = _resolve_role_assignment(clause, packs, source_tag="nl_latch") if action == "set" else None
    if role_res is not None:
        did = role_res["domain_id"]
        pack = copy.deepcopy(packs[did])
        _, used = _score_pack_spans(pack, raw_tokens, source_text=text) if raw_tokens else (0, set())
        lenses = role_res["secondary_lenses"] or (_compute_secondary_lenses(packs, raw_tokens, did, used, source_text=text) if raw_tokens else [])
        code_intent = _has_explicit_build_intent(raw_tokens, set() if did == DEFAULT_DOMAIN_ID else used) if raw_tokens else False
        return pack, _build_route_meta(
            pack, reason=role_res["reason"], enabled=True, scores=scores, matched_via=role_res["matched_via"],
            active_persona=role_res["active_persona"], persona_title=role_res["persona_title"],
            secondary_lenses=lenses, code_intent=code_intent, custom_contract=role_res["custom_contract"],
        )
    winner, reason, scores, lenses, code_intent = _select_best_pack(packs, text)
    pack = copy.deepcopy(packs[winner])
    via = "fallback" if reason.endswith("_fallback") else "auto_route"
    return pack, _build_route_meta(pack, reason=reason, enabled=True, scores=scores, matched_via=via, secondary_lenses=lenses, code_intent=code_intent)


def _route_domain_detail(
    prompt: str | Path | None = None,
    cwd: str | Path | None = None,
    explicit: str | None = None,
    *,
    prompt_text: str | None = None,
) -> tuple[dict[str, Any], str, bool, dict[str, int]]:
    pack, meta = _route_domain_v2(prompt, cwd, explicit, prompt_text=prompt_text)
    return pack, meta["route_reason"], meta["router_enabled"], meta["scores"]


def route_domain(
    prompt: str | Path | None = None,
    cwd: str | Path | None = None,
    explicit: str | None = None,
    *,
    prompt_text: str | None = None,
) -> dict[str, Any]:
    """Route a prompt to the best matching domain pack, falling back to code-build."""
    pack, meta = _route_domain_v2(prompt, cwd, explicit, prompt_text=prompt_text)
    _log(f"route domain={pack['domain_id']} reason={meta['route_reason']}")
    return pack


def _is_non_escalating_code_pack(domain_id: str, pack: dict[str, Any] | None) -> bool:
    if domain_id == DEFAULT_DOMAIN_ID:
        return True
    if pack is None:
        return False
    return not _requires_code_escalation(pack)


def can_transition_domain(
    current_domain: str | None,
    target_domain: str,
    packs: dict[str, dict[str, Any]] | None = None,
    downgrade_locked: bool = False,
) -> tuple[bool, str]:
    """Allow one-way escalation to code-build; block downgrades once locked or in code."""
    resolved_packs = packs if packs is not None else load_domain_packs(None)
    to_id = resolve_domain_alias(resolved_packs, target_domain)
    if not to_id or to_id not in resolved_packs:
        return False, f"Unknown target domain: {target_domain!r}"
    to_pack = resolved_packs[to_id]
    to_non_code = _requires_code_escalation(to_pack)
    from_id = resolve_domain_alias(resolved_packs, current_domain)
    if from_id == to_id:
        return True, f"domain unchanged ({to_id})"
    if downgrade_locked and to_non_code:
        return False, f"Zero-downgrade lock active: cannot switch to {to_id!r}"
    if not from_id:
        return True, f"initial domain set to {to_id}"
    from_pack = resolved_packs.get(from_id)
    if _is_non_escalating_code_pack(from_id, from_pack) and to_non_code:
        allow_down = bool(from_pack.get("allow_downgrade", False)) if from_pack else False
        if not allow_down:
            return False, f"Downgrade blocked: cannot move from {from_id!r} to {to_id!r}"
    return True, f"transition allowed: {from_id} -> {to_id}"


def should_block_code_edit(
    cwd: str | Path | None,
    state: dict[str, Any] | None,
    config: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Return (True, reason) when code edits outside docs/ require escalate-to-build."""
    if not isinstance(state, dict) or not state.get("active_request"):
        return False, "no active request"
    target_cwd = _resolve_cwd(cwd)
    if not _p1_flag_enabled(
        target_cwd, config, "TDQ_ZERO_DOWNGRADE_ENABLED", "zero_downgrade_enabled"
    ):
        return False, "zero_downgrade_disabled"
    work_kind = str(state.get("work_kind") or "").strip().lower()
    if work_kind == "investigate":
        return True, "work_kind=investigate requires escalate-to-build before editing code"
    domain_id = state.get("domain_id")
    if isinstance(domain_id, str) and domain_id.strip():
        packs = load_domain_packs(target_cwd)
        did = resolve_domain_alias(packs, domain_id.strip())
        pack = packs.get(did)
        if pack is not None and _requires_code_escalation(pack):
            return True, f"domain_id={did} requires escalate-to-build before editing code"
    return False, "code edits allowed"


def _load_state_file(cwd: Path, state_file: str | None) -> dict[str, Any] | None:
    path = Path(state_file) if state_file else (cwd / STATE_REL)
    if not path.is_file():
        return None
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN unreadable state file at {path}: {exc}")
        return None
    return parsed if isinstance(parsed, dict) else None


def _cmd_list(args: argparse.Namespace) -> int:
    packs = load_domain_packs(_resolve_cwd(args.cwd))
    if args.json:
        print(json.dumps(packs, indent=2, ensure_ascii=True))
        return 0
    for did in sorted(packs):
        p = packs[did]
        esc = str(bool(p.get("escalate_on_code_edit", False))).lower()
        print(
            f"{did} | work_kind={p.get('default_work_kind')} | "
            f"escalate_on_code_edit={esc} | lane={p.get('preferred_lane')}"
        )
    return 0


def _runtime_dir(cwd: Path) -> Path:
    return cwd / "docs" / "tdq" / ".tdq-runtime"


def _legacy_runtime_dir(cwd: Path) -> Path:
    return cwd / ".tdq-runtime"


def read_runtime_json(cwd: Path, filename: str) -> dict[str, Any] | None:
    """Read a runtime JSON cache (`domain-probes.json`, `agy-plugins-cache.json`) with legacy fallback."""
    for cand in (_runtime_dir(cwd) / filename, _legacy_runtime_dir(cwd) / filename):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                continue
    return None


def _write_runtime_probes(
    cwd: Path, pack: dict[str, Any], meta: dict[str, Any] | None = None, slug: str | None = None
) -> list[str]:
    """Persist up to 3 concise domain diagnostic probes in `docs/tdq/.tdq-runtime/domain-probes.json`."""
    raw = pack.get("diagnostic_probes")
    probes = [str(p).strip() for p in raw if isinstance(p, str) and p.strip()][:3] if isinstance(raw, list) else []
    if not probes:
        return []
    rt_dir = _runtime_dir(cwd)
    try:
        rt_dir.mkdir(parents=True, exist_ok=True)
        routed_persona = (meta or {}).get("active_persona") if isinstance(meta, dict) else None
        payload: dict[str, Any] = {
            "domain_id": str(pack.get("domain_id") or ""),
            "active_persona": str(routed_persona or pack.get("active_persona") or pack.get("domain_id") or ""),
            "probes": probes,
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        if isinstance(slug, str) and slug.strip():
            payload["slug"] = slug.strip()
        tmp = rt_dir / "domain-probes.json.tmp"
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, rt_dir / "domain-probes.json")
    except OSError as exc:
        _log(f"WARN failed writing domain-probes.json: {exc}")
    return probes


def _cmd_route(args: argparse.Namespace) -> int:
    prompt_val = args.prompt if args.prompt is not None else args.prompt_pos
    if prompt_val is None and not args.explicit and not args.persona:
        raise ValueError("route requires --prompt <text>, positional prompt, --explicit, or --persona")
    target_cwd = _resolve_cwd(args.cwd)
    pack, meta = _route_domain_v2(
        prompt_val or "", target_cwd, args.explicit, persona=args.persona
    )
    if args.no_write:
        raw = pack.get("diagnostic_probes")
        probes = [str(p).strip() for p in raw if isinstance(p, str) and p.strip()][:3] if isinstance(raw, list) else []
    else:
        probes = _write_runtime_probes(target_cwd, pack, meta, slug=args.slug)
    _log(f"route domain={pack['domain_id']} reason={meta['route_reason']}")
    if args.json:
        payload = {**pack, **meta}
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(f"{pack['domain_id']} (work_kind={pack.get('default_work_kind')}, reason={meta['route_reason']})")
        if probes:
            print(f"Probes: {' ; '.join(probes)}")
    return 0


def _cmd_synthesize(args: argparse.Namespace) -> int:
    if not args.role or not args.role.strip():
        raise ValueError("synthesize requires non-empty --role <text>")
    target_cwd = _resolve_cwd(args.cwd)
    packs = load_domain_packs(target_cwd)
    result = synthesize_custom_persona(args.role, packs)
    _log(f"synthesize persona={result['active_persona']} anchor={result['safety_anchor_domain']}")
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=True))
    else:
        print(
            f"{result['active_persona']} (anchor={result['safety_anchor_domain']}, "
            f"qc={result['qc_code']}, title={result['persona_title']})"
        )
    return 0


def _cmd_check_transition(args: argparse.Namespace) -> int:
    packs = load_domain_packs(_resolve_cwd(args.cwd))
    allowed, reason = can_transition_domain(
        args.from_domain, args.to_domain, packs, downgrade_locked=args.locked
    )
    if args.json:
        payload = {
            "allowed": allowed,
            "from_domain": args.from_domain,
            "to_domain": args.to_domain,
            "downgrade_locked": args.locked,
            "reason": reason,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(f"{'allow' if allowed else 'deny'}: {reason}")
    return 0 if allowed else 1


def _cmd_check_edit(args: argparse.Namespace) -> int:
    target_cwd = _resolve_cwd(args.cwd)
    state = _load_state_file(target_cwd, args.state_file)
    blocked, reason = should_block_code_edit(target_cwd, state)
    if args.json:
        print(json.dumps({"blocked": blocked, "reason": reason}, indent=2, ensure_ascii=True))
    else:
        print(f"{'block' if blocked else 'allow'}: {reason}")
    return 1 if blocked else 0


def _validate_pack_file(
    path: Path,
    source_label: str,
    default_ids: set[str] | None,
    alias_map: dict[str, str] | None = None,
) -> tuple[str | None, list[str]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        _log(f"WARN unreadable {source_label} domain pack at {path}: {exc}")
        return None, [f"unreadable JSON: {exc}"]
    if not isinstance(raw, dict):
        _log(f"WARN {source_label} domain pack at {path} is not a JSON object")
        return None, ["root value must be a JSON object"]
    raw_id = raw.get("domain_id")
    did = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else None
    resolved_did = alias_map.get(did.lower(), did) if (alias_map and did) else did
    is_override = default_ids is not None and resolved_did is not None and resolved_did in default_ids
    errors = _validate_pack_fields(raw, require_all=not is_override)
    if errors:
        _log(f"WARN invalid {source_label} domain pack at {path}: {'; '.join(errors)}")
    return did, errors


def _default_pack_paths(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    paths = sorted(directory.glob("*.json"))
    deep_path = directory / "deep-research.json"
    if deep_path.is_file():
        deep = _read_pack_file(deep_path, "default")
        aliases = [str(a).strip().lower() for a in (deep or {}).get("aliases", [])]
        if "research-rca" in aliases:
            paths = [p for p in paths if p.name != "research-rca.json"]
    return paths


def _validate_dir_packs(
    directory: Path,
    source_label: str,
    default_ids: set[str] | None,
    valid_ids: list[str],
    failures: list[dict[str, Any]],
    alias_map: dict[str, str] | None = None,
) -> int:
    if not directory.is_dir():
        return 0
    paths = _default_pack_paths(directory) if source_label == "default" else sorted(directory.glob("*.json"))
    for path in paths:
        did, errors = _validate_pack_file(path, source_label, default_ids, alias_map=alias_map)
        if errors:
            failures.append({"path": str(path), "source": source_label, "domain_id": did, "errors": errors})
        elif did is not None:
            valid_ids.append(did)
    return len(paths)


def validate_domain_packs(cwd: str | Path | None = None) -> dict[str, Any]:
    """Validate default and project domain packs, enforcing full schema on non-overrides."""
    valid_defaults: list[str] = []
    valid_project: list[str] = []
    failures: list[dict[str, Any]] = []
    checked = _validate_dir_packs(DEFAULT_DOMAINS_DIR, "default", None, valid_defaults, failures)
    default_packs: dict[str, dict[str, Any]] = {}
    _load_dir_packs(DEFAULT_DOMAINS_DIR, default_packs, "default")
    _fold_legacy_default_packs(default_packs)
    alias_map = build_alias_map(default_packs)
    project_dir = _resolve_cwd(cwd) / PROJECT_DOMAINS_REL
    checked += _validate_dir_packs(
        project_dir, "project", set(valid_defaults), valid_project, failures, alias_map=alias_map
    )
    return {
        "valid": not failures,
        "checked": checked,
        "packs": valid_defaults + valid_project,
        "errors": failures,
    }


def _build_pack_template(domain_id: str) -> dict[str, Any]:
    title_words = " ".join(part.capitalize() for part in domain_id.split("-"))
    phrase = domain_id.replace("-", " ")
    return {
        "schema_version": 1,
        "domain_id": domain_id,
        "title": f"{title_words} Domain Pack",
        "default_work_kind": "investigate",
        "allow_downgrade": False,
        "escalate_on_code_edit": True,
        "preferred_lane": "full",
        "default_muc_qc": "full",
        "priority": 0,
        "preferred_skills": ["tdq-deep", "tdq-spec", "tdq-plan"],
        "keywords_en": [phrase],
        "keywords_vi_ascii": [phrase],
    }


def init_domain_pack(
    domain_id: str, cwd: str | Path | None = None, *, force: bool = False
) -> Path:
    """Create a pure-ASCII project domain pack template under docs/tdq/domains/."""
    if not isinstance(domain_id, str) or not _SLUG_RE.match(domain_id) or len(domain_id) > 64:
        raise ValueError(f"Invalid domain_id {domain_id!r}: must match ^[a-z0-9][a-z0-9-]*$")
    domains_dir = _resolve_cwd(cwd) / PROJECT_DOMAINS_REL
    target = domains_dir / f"{domain_id}.json"
    if target.resolve().parent != domains_dir.resolve():
        raise ValueError(f"Invalid domain_id path outside domains dir: {domain_id!r}")
    if target.exists() and not force:
        raise FileExistsError(f"Domain pack already exists at {target}; pass --force to overwrite")
    domains_dir.mkdir(parents=True, exist_ok=True)
    content = json.dumps(_build_pack_template(domain_id), indent=2, ensure_ascii=True) + "\n"
    target.write_text(content, encoding="utf-8")
    _log(f"init-pack created={target} force={force}")
    return target


def _cmd_validate(args: argparse.Namespace) -> int:
    report = validate_domain_packs(_resolve_cwd(args.cwd))
    _log(f"validate checked={report['checked']} errors={len(report['errors'])}")
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    elif report["valid"]:
        print(f"ok: validated {report['checked']} domain pack(s)")
    else:
        print(f"invalid: {len(report['errors'])} of {report['checked']} domain pack(s) failed")
        for item in report["errors"]:
            print(f"- {item['path']}: {'; '.join(item['errors'])}")
    return 0 if report["valid"] else 1


def _cmd_init_pack(args: argparse.Namespace) -> int:
    try:
        path = init_domain_pack(args.domain_id, _resolve_cwd(args.cwd), force=args.force)
    except FileExistsError as exc:
        _log(f"WARN {exc}")
        if args.json:
            print(json.dumps({"created": False, "error": str(exc)}, indent=2, ensure_ascii=True))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        payload = {"created": True, "domain_id": args.domain_id, "path": str(path)}
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(f"created: {path}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect and route TDQ domain packs.")
    sub = parser.add_subparsers(dest="command", required=True)

    list_cmd = sub.add_parser("list", help="List effective merged domain packs.")
    list_cmd.add_argument("--cwd", default=None, help="Project directory.")
    list_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    route_cmd = sub.add_parser("route", help="Route a prompt to a domain pack.")
    route_cmd.add_argument("prompt_pos", nargs="?", default=None, help="Prompt text.")
    route_cmd.add_argument("--prompt", default=None, help="Prompt text.")
    route_cmd.add_argument("--explicit", default=None, help="Explicit domain_id override.")
    route_cmd.add_argument("--persona", default=None, help="Explicit expert persona role.")
    route_cmd.add_argument("--slug", default=None, help="Active request slug to bind domain-probes.json.")
    route_cmd.add_argument("--no-write", action="store_true", help="Do not persist domain-probes.json.")
    route_cmd.add_argument("--cwd", default=None, help="Project directory.")
    route_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    syn_cmd = sub.add_parser("synthesize", help="Synthesize a 5-part custom persona contract.")
    syn_cmd.add_argument("--role", required=True, help="Expert role title or description.")
    syn_cmd.add_argument("--cwd", default=None, help="Project directory.")
    syn_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    tr_cmd = sub.add_parser("check-transition", help="Check domain transition rules.")
    tr_cmd.add_argument("--from", dest="from_domain", default=None, help="Current domain_id.")
    tr_cmd.add_argument("--to", dest="to_domain", required=True, help="Target domain_id.")
    tr_cmd.add_argument("--locked", action="store_true", help="Set downgrade_locked=True.")
    tr_cmd.add_argument("--cwd", default=None, help="Project directory.")
    tr_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    ed_cmd = sub.add_parser("check-edit", help="Check whether code edit is blocked.")
    ed_cmd.add_argument("--cwd", default=None, help="Project directory.")
    ed_cmd.add_argument("--state-file", default=None, help="Optional state JSON path.")
    ed_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    val_cmd = sub.add_parser("validate", help="Validate default and project domain packs.")
    val_cmd.add_argument("--cwd", default=None, help="Project directory.")
    val_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")

    init_cmd = sub.add_parser("init-pack", help="Scaffold a project domain pack template.")
    init_cmd.add_argument("domain_id", help="Safe slug matching ^[a-z0-9][a-z0-9-]*$.")
    init_cmd.add_argument("--cwd", default=None, help="Project directory.")
    init_cmd.add_argument("--force", action="store_true", help="Overwrite existing file.")
    init_cmd.add_argument("--json", action="store_true", help="Emit JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for domain pack inspection, routing, and synthesis."""
    utf8_io.force_utf8()
    args = _build_parser().parse_args(argv)
    _log(f"command={args.command} cwd={_resolve_cwd(args.cwd)}")
    handlers = {
        "list": _cmd_list,
        "route": _cmd_route,
        "synthesize": _cmd_synthesize,
        "check-transition": _cmd_check_transition,
        "check-edit": _cmd_check_edit,
        "validate": _cmd_validate,
        "init-pack": _cmd_init_pack,
    }
    try:
        if args.command == "route" and (
            args.prompt is not None or args.prompt_pos is not None or args.explicit or args.persona
        ):
            raw_argv = list(sys.argv[1:] if argv is None else argv)
            if args.cwd is None:
                raw_argv.extend(["--cwd", str(_resolve_cwd(args.cwd))])
            res = tdq_rust_cli.try_run_rust_cli("domains-route", raw_argv, single_spawn=True)
            if res is not None:
                sys.stderr.write(res[2])
                sys.stdout.write(res[1])
                return res[0]
        return handlers[args.command](args)
    except ValueError as exc:
        _log(f"ERROR {exc}")
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
