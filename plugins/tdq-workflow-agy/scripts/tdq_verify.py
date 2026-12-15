#!/usr/bin/env python3
"""Authoritative Spec Ledger verification (`tdq verify`), scope matching, and git diff guards.

Env:
    TDQ_PROJECT_DIR  Override workspace root.
    TDQ_RUST_CLI=0   Force pure-Python execution instead of Rust forwarding.
    TDQ_LOG=0        Silence ISO-8601 stderr diagnostics.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import utf8_io  # noqa: E402,F401

SDD2_MOC = "2026-12-14-0000"
_SLUG_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_TASK_RE = re.compile(r"^(\s*)-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*\s*(.*)$")
_DOD_Q_RE = re.compile(r"^\s*-\s*\[( |~|x|>)\]\s*(?:\*\*(Q\d+)\*\*|(Q\d+)(?![A-Za-z0-9_]))(.*)$")
_DOD_HEADING_RE = re.compile(r"(?i)^##\s+(?:definition\s+of\s+done|dod|định\s+nghĩa\s+xong)\b")  # i18n-allow
_H2_2B_RE = re.compile(r"(?i)^##\s+2b(?:\.|\s|$)")
_TEST_CLAUSE_RE = re.compile(r"\bTest\s*:\s*(.*)$", re.DOTALL)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_PATH_TOKEN_RE = re.compile(r"(?:^|[\s,'\"(])([A-Za-z0-9_./{}*-]+(?:/[A-Za-z0-9_./{}*-]*|\.[A-Za-z0-9]+))")
_OOS_SPLIT_RE = re.compile(r"(?i)·\s*(?:\*\*)?(?:ngoài\s+phạm\s+vi|ngoai\s+pham\s+vi|out\s+of\s+scope|giữ\s+nguyên)\b")  # i18n-allow
_M_ID_RE = re.compile(r"(?i)\b(M\d+)\b")
_NON_1C_PFX_RE = re.compile(r"§\s*[2-9][A-Za-z]?\s*[#:]\s*$")
_VERIFY_ID_RE = re.compile(r"^(M|Q)\d+$", re.IGNORECASE)
_ROOT_FILES = frozenset({"CLAUDE.md", "AGENTS.md", "Cargo.toml", "pyproject.toml", "package.json", "pyrightconfig.json", "tdq-config.json"})
_MIRROR_PAIRS = (
    ("skills/", "plugins/tdq-workflow-agy/skills/"),
    ("scripts/", "plugins/tdq-workflow-agy/scripts/"),
    ("agents/", "plugins/tdq-workflow-agy/agents/"),
)
_CASE_INSENSITIVE = os.name == "nt" or sys.platform == "darwin"

CORE_HUB_FILES: tuple[str, ...] = (
    "Cargo.toml",
    "hooks.json",
    "plugins/tdq-workflow-agy/hooks.json",
    "storage.rs",
    "tdq_state.py",
    "guards.rs",
    "gates.rs",
    "tdq_verify.py",
    "tdq_state_gates.py",
    "sandbox.rs",
    "tdq_sandbox.py",
)
_CCR_BYTE_LIMIT = 32 * 1024


def _log(msg: str) -> None:
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().replace(microsecond=0).isoformat()
        print(f"[{stamp}] tdq_verify: {msg}", file=sys.stderr)


def _now_iso_offset() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def is_sdd2_slug(slug: str | None) -> bool:
    """Return True when slug carries YYYY-MM-DD-HHMM >= SDD2_MOC."""
    return bool(slug and isinstance(slug, str) and _SLUG_PREFIX_RE.match(slug) and slug[:15] >= SDD2_MOC)


def spec_ledger_path(cwd: str | Path, slug: str) -> Path:
    """Return canonical path `docs/tdq/.tdq-runtime/spec-ledger-<slug>.json`."""
    return Path(cwd) / "docs" / "tdq" / ".tdq-runtime" / f"spec-ledger-{slug}.json"


def normalize_scope_path(raw: str, *, keep_trailing_slash: bool = False) -> str:
    """Normalize slash direction, `./`, `//`, and `..` segments cleanly."""
    s = str(raw or "").strip().replace("\\", "/")
    had_slash = s.endswith("/")
    if not s:
        return ""
    leading_slash = s.startswith("/")
    stack: list[str] = []
    for part in s.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if stack and stack[-1] != "..":
                stack.pop()
            elif not leading_slash:
                stack.append("..")
        else:
            stack.append(part)
    out = ("/" if leading_slash else "") + "/".join(stack)
    if keep_trailing_slash and had_slash and out and not out.endswith("/"):
        out += "/"
    return out


def _split_top_level_braces(inner: str) -> list[str]:
    parts, buf, depth = [], [], 0
    for ch in inner:
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def expand_brace_globs(pattern: str, _cap: int = 256) -> list[str]:
    """Expand `{a,b}` brace globs deterministically up to `_cap` variants."""
    open_idx = pattern.find("{")
    if open_idx < 0:
        return [pattern]
    depth, close_idx = 0, -1
    for i in range(open_idx, len(pattern)):
        if pattern[i] == "{":
            depth += 1
        elif pattern[i] == "}":
            depth -= 1
            if depth == 0:
                close_idx = i
                break
    if close_idx < 0:
        return [pattern]
    prefix, inner, suffix = pattern[:open_idx], pattern[open_idx + 1:close_idx], pattern[close_idx + 1:]
    out: list[str] = []
    for alt in _split_top_level_braces(inner):
        for tail in expand_brace_globs(suffix, _cap=_cap):
            for expanded in expand_brace_globs(f"{prefix}{alt}{tail}", _cap=_cap):
                if expanded not in out:
                    out.append(expanded)
                if len(out) >= _cap:
                    return out
    return out or [pattern]


def mirror_variants(norm_pat: str) -> list[str]:
    """Return pattern plus bidirectional 6-surface plugin mirror counterparts."""
    out = [norm_pat]
    low = norm_pat.lower()
    for a, b in _MIRROR_PAIRS:
        a_dir, b_dir = a.rstrip("/"), b.rstrip("/")
        if low.startswith(a):
            cand = b + norm_pat[len(a):]
            if cand not in out:
                out.append(cand)
        elif low == a_dir and b_dir not in out:
            out.append(b_dir)
        elif low.startswith(b):
            cand = a + norm_pat[len(b):]
            if cand not in out:
                out.append(cand)
        elif low == b_dir and a_dir not in out:
            out.append(a_dir)
    return out


def is_exempt_scope_path(rel_norm: str) -> bool:
    """Exempt tests/, docs/tdq/, and docs/workinglog/ from Chạm: product scope lock."""  # i18n-allow
    low = normalize_scope_path(rel_norm).lower()
    return low in ("tests", "docs/tdq", "docs/workinglog") or low.startswith(("tests/", "docs/tdq/", "docs/workinglog/"))


def _fold_case(s: str) -> str:
    return s.lower() if _CASE_INSENSITIVE else s


def _glob_to_regex(pat: str) -> re.Pattern[str]:
    parts, i, n = ["^"], 0, len(pat)
    while i < n:
        if pat[i:i + 2] == "**":
            if i + 2 < n and pat[i + 2] == "/":
                parts.append("(?:.*/)?")
                i += 3
            else:
                parts.append(".*")
                i += 2
        elif pat[i] == "*":
            parts.append("[^/]*")
            i += 1
        else:
            parts.append(re.escape(pat[i]))
            i += 1
    parts.append("$")
    flags = re.IGNORECASE if _CASE_INSENSITIVE else 0
    return re.compile("".join(parts), flags)


def _is_bare_wildcard_scope_pattern(np: str) -> bool:
    clean = np.rstrip("/")
    if not clean or clean in (".", "..") or clean.startswith(("/", "../")):
        return True
    if len(clean) >= 2 and clean[0].isalpha() and clean[1] == ":":
        return True
    return all(seg in ("", ".", "*", "**") for seg in clean.split("/"))


def _is_protected_scope_path(norm_rel: str) -> bool:
    low = norm_rel.rstrip("/").lower()
    protected_exact = (
        "docs/tdq", "docs/tdq/state.json", "docs/tdq/state.md", "docs/tdq/mcp-policy.json",
        "docs/tdq/.tdq-runtime", ".tdq-runtime", ".git", "docs/tdq/memory", ".gemini/tdq-memory",
    )
    protected_pfx = (
        "docs/tdq/.tdq-runtime/", ".tdq-runtime/", ".git/", "docs/tdq/memory/", ".gemini/tdq-memory/",
    )
    return low in protected_exact or low.startswith(protected_pfx)


def _has_balanced_braces(s: str) -> bool:
    depth = 0
    for ch in s:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _is_valid_single_scope_target(raw_clean: str) -> bool:
    t = raw_clean.strip()
    while t.startswith("./"):
        t = t[2:]
    clean = t.rstrip("/")
    if not clean or clean in (".", "..") or clean.startswith("/") or "\0" in clean:
        return False
    if len(clean) >= 2 and clean[0].isalpha() and clean[1] == ":":
        return False
    if any(ch in clean for ch in "*?[]") or ".." in clean.split("/"):
        return False
    norm = normalize_scope_path(clean)
    return bool(norm) and not _is_bare_wildcard_scope_pattern(norm) and not _is_protected_scope_path(norm)


def validate_lech_scope_target(raw_target: str) -> str:
    """Validate and normalize `lech add --kind scope --target`; raise ValueError on invalid input."""
    trimmed = str(raw_target or "").strip().replace("\\", "/")
    while trimmed.startswith("./"):
        trimmed = trimmed[2:]
    if not trimmed or not _has_balanced_braces(trimmed):
        raise ValueError("lech add --kind scope requires a valid workspace-relative --target <rel_path>.")
    first_brace, first_slash = trimmed.find("{"), trimmed.find("/")
    if first_brace >= 0 and (first_slash < 0 or first_brace < first_slash):
        raise ValueError("lech add --kind scope rejects root-wide brace expansions.")
    expanded = expand_brace_globs(trimmed)
    if any(not _is_valid_single_scope_target(exp) for exp in expanded):
        raise ValueError("lech add --kind scope rejects wildcards, '..', external paths, and protected TDQ/git paths.")
    norm_t = normalize_scope_path(trimmed, keep_trailing_slash=True)
    if not norm_t or _is_bare_wildcard_scope_pattern(norm_t) or _is_protected_scope_path(norm_t):
        raise ValueError("lech add --kind scope requires a non-protected workspace-relative --target <rel_path>.")
    return norm_t


def _strip_glob_prefix(pat: str) -> str | None:
    if pat.endswith("/**"):
        return pat[:-3].rstrip("/")
    if pat.endswith("/*"):
        return pat[:-2].rstrip("/")
    if pat.endswith("/"):
        return pat[:-1].rstrip("/")
    return None


def scope_pattern_matches(pattern: str, target: str) -> bool:
    """Return True when target matches pattern after brace, mirror, prefix, and glob expansion."""
    norm_t = normalize_scope_path(target)
    if not norm_t or norm_t.startswith("/") or norm_t == ".." or norm_t.startswith("../"):
        return False
    t_cmp = _fold_case(norm_t)
    for exp in expand_brace_globs(pattern):
        np = normalize_scope_path(exp, keep_trailing_slash=True)
        if _is_bare_wildcard_scope_pattern(np):
            continue
        for var in mirror_variants(np):
            if _is_bare_wildcard_scope_pattern(var):
                continue
            dir_base = _strip_glob_prefix(var)
            if dir_base is not None:
                if not dir_base:
                    continue
                b_cmp = _fold_case(dir_base)
                if t_cmp == b_cmp or t_cmp.startswith(b_cmp + "/"):
                    return True
            elif "*" in var:
                if _glob_to_regex(var).fullmatch(norm_t):
                    return True
            elif t_cmp == _fold_case(var):
                return True
    return False


def extract_lech_scope_targets(lech_spec: list[Any] | None) -> list[str]:
    """Return normalized targets for active `lech_spec` entries with `kind == 'scope'`."""
    out: list[str] = []
    for item in lech_spec or ():
        if not isinstance(item, dict) or item.get("kind") != "scope":
            continue
        if item.get("trang_thai") not in ("cho", "duyet"):
            continue
        tgt = normalize_scope_path(str(item.get("target") or ""), keep_trailing_slash=True)
        if tgt and tgt not in out:
            out.append(tgt)
    return out


def check_path_in_allowed_scope(rel_target: str, allowed_patterns: list[str], lech_targets: list[str]) -> bool:
    """Return True when rel_target is exempt, in Chạm:/Sinh ra:/mirrors, or declared via lech(scope)."""  # i18n-allow
    norm_t = normalize_scope_path(rel_target)
    if not norm_t or norm_t.startswith("/") or norm_t == ".." or norm_t.startswith("../"):
        return False
    if is_exempt_scope_path(norm_t):
        return True
    return any(scope_pattern_matches(pat, norm_t) for pat in (*allowed_patterns, *lech_targets))


def _step_fence(marker: str | None, line: str) -> tuple[str | None, bool]:
    m = _FENCE_RE.match(line)
    if not m:
        return marker, marker is not None
    tok = m.group(1)
    if marker is None:
        return tok, True
    if tok == marker:
        return None, True
    return marker, True


def _is_cham_or_sinh_ra_label(clean_lower: str) -> str | None:
    if clean_lower.startswith("sinh ra:"):  # i18n-allow
        return "sinh_ra"
    for pfx in ("chạm", "cham"):  # i18n-allow
        if not clean_lower.startswith(pfx):
            continue
        rest = clean_lower[len(pfx):].lstrip()
        if rest.startswith(":"):
            return "cham"
        if rest.startswith("/"):
            sub = rest[1:].lstrip()
            if sub.startswith("sinh ra") and sub[len("sinh ra"):].lstrip().startswith(":"):  # i18n-allow
                return "cham"
    return None


def _extract_paths_from_text(text: str) -> list[str]:
    found: list[str] = []
    for tok in _BACKTICK_RE.findall(text):
        c = tok.strip().replace("\\", "/")
        if ("/" in c or c in _ROOT_FILES) and c not in found:
            found.append(c)
    if not found:
        for m in _PATH_TOKEN_RE.finditer(text):
            c = m.group(1).strip().replace("\\", "/")
            if ("/" in c or c in _ROOT_FILES) and c not in found:
                found.append(c)
    return found


def _extract_req_m_ids(body: str) -> list[str]:
    req_part = _OOS_SPLIT_RE.split(body, maxsplit=1)[0]
    ids: list[str] = []
    for m in _M_ID_RE.finditer(req_part):
        if _NON_1C_PFX_RE.search(req_part[:m.start()]):
            continue
        mid = m.group(1).upper()
        if mid not in ids:
            ids.append(mid)
    return ids


def _extract_dod_cmd(tail: str) -> str | None:
    for sep in (" — ", "Test:", "test:"):
        if sep in tail:
            after = tail.rsplit(sep, 1)[1]
            cmds = _BACKTICK_RE.findall(after)
            if cmds and cmds[-1].strip():
                return cmds[-1].strip()
    if tail.rstrip().endswith("`"):
        cmds = _BACKTICK_RE.findall(tail)
        if cmds and cmds[-1].strip():
            return cmds[-1].strip()
    return None


def _extract_task_test_cmd(lines: list[str]) -> str:
    for ln in lines:
        m = _TEST_CLAUSE_RE.search(ln)
        if m:
            bt = _BACKTICK_RE.search(m.group(1))
            if bt and bt.group(1).strip():
                return bt.group(1).strip()
    return ""


def _parse_task_block(task_id: str, header_rest: str, body_lines: list[str]) -> dict[str, Any]:
    task_files: list[str] = []
    m_ids: list[str] = []
    sec_kind: str | None = None
    sec_indent = 0
    for ln in body_lines:
        stripped = ln.strip()
        if not stripped:
            sec_kind = None
            continue
        indent = len((ln[:len(ln) - len(ln.lstrip(" \t"))]).expandtabs(4))
        if stripped.startswith(("- ", "* ")):
            body = stripped[2:].strip()
            clean_low = body.replace("**", "").strip().lower()
            label_kind = _is_cham_or_sinh_ra_label(clean_low)
            sec_indent = indent
            if label_kind:
                sec_kind = label_kind
                for p in _extract_paths_from_text(body.split(":", 1)[1]):
                    if p not in task_files:
                        task_files.append(p)
            elif clean_low.startswith("req:"):
                sec_kind = "req"
                for mid in _extract_req_m_ids(body.split(":", 1)[1]):
                    if mid not in m_ids:
                        m_ids.append(mid)
            else:
                sec_kind = None
        elif sec_kind in ("cham", "sinh_ra") and indent > sec_indent:
            for p in _extract_paths_from_text(stripped):
                if p not in task_files:
                    task_files.append(p)
        else:
            sec_kind = None
    return {
        "id": task_id,
        "files": task_files,
        "m_ids": m_ids,
        "test_cmd": _extract_task_test_cmd([header_rest, *body_lines]),
    }


def _collect_task_body(lines: list[str], start_idx: int, t_indent: int, fence: str | None) -> tuple[list[str], int, str | None]:
    body: list[str] = []
    j = start_idx + 1
    while j < len(lines):
        nxt = lines[j]
        nf, nskip = _step_fence(fence, nxt)
        if nskip:
            fence = nf
            j += 1
            continue
        if nxt.lstrip().startswith("## ") or _TASK_RE.match(nxt):
            break
        if nxt.strip() and len((nxt[:len(nxt) - len(nxt.lstrip(" \t"))]).expandtabs(4)) <= t_indent:
            break
        body.append(nxt)
        j += 1
    return body, j, fence


def _is_qc_round_heading(line: str) -> bool:
    if not line.startswith("## "):
        return False
    low = line[3:].lstrip().lower()
    if not low.startswith("qc") or not low[2:3].isspace():
        return False
    after_sp = low[2:].lstrip()
    for kw in ("vòng", "vong", "round"):  # i18n-allow
        if after_sp.startswith(kw) and after_sp[len(kw):len(kw) + 1].isspace():
            tail = after_sp[len(kw):].lstrip()
            digits = len(tail) - len(tail.lstrip("0123456789"))
            if digits > 0:
                nxt = tail[digits:digits + 1]
                return not nxt or not nxt.isalnum()
    return False


def _iter_plan_tasks_and_dod(plan_text: str) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    lines = plan_text.splitlines()
    fence, in_dod, in_qc_round, tasks, dod_items, i = None, False, False, [], [], 0
    while i < len(lines):
        line = lines[i]
        fence, skip = _step_fence(fence, line)
        if skip:
            i += 1
            continue
        if line.lstrip().startswith("## "):
            in_dod = bool(_DOD_HEADING_RE.match(line.strip()))
            in_qc_round = _is_qc_round_heading(line.lstrip())
            i += 1
            continue
        if in_qc_round:
            i += 1
            continue
        if in_dod:
            qm = _DOD_Q_RE.match(line)
            if qm and (cmd := _extract_dod_cmd(qm.group(4))):
                dod_items.append(((qm.group(2) or qm.group(3)).upper(), cmd))
            i += 1
            continue
        tm = _TASK_RE.match(line)
        if not tm:
            i += 1
            continue
        t_indent = len(tm.group(1).expandtabs(4))
        body, next_i, fence = _collect_task_body(lines, i, t_indent, fence)
        tasks.append(_parse_task_block(tm.group(3), tm.group(4), body))
        i = next_i
    return tasks, dod_items


def _extract_related_test_paths(cmd: str, allowed_files: list[str]) -> list[str]:
    norm_allowed = {normalize_scope_path(a, keep_trailing_slash=False) for a in allowed_files}
    out: list[str] = []
    for raw in _extract_paths_from_text(cmd):
        keep_slash = raw.rstrip().endswith("/")
        norm = normalize_scope_path(raw, keep_trailing_slash=keep_slash)
        norm_file = normalize_scope_path(norm, keep_trailing_slash=False)
        if is_test_rel_path(norm) and norm_file not in norm_allowed and norm not in out:
            out.append(norm)
    return out


def extract_plan_ledger_spec(plan_text: str) -> dict[str, Any]:
    """Deterministically extract `allowed_files` union and `M<k>`/`Q<n>` ledger entries from Plan."""
    tasks, dod_items = _iter_plan_tasks_and_dod(plan_text)
    all_allowed: list[str] = []
    m_buckets: dict[str, dict[str, Any]] = {}
    for parsed in tasks:
        for p in parsed["files"]:
            if p not in all_allowed:
                all_allowed.append(p)
        for mid in parsed["m_ids"]:
            b = m_buckets.setdefault(mid, {"owners": [], "files": [], "cmds": []})
            if parsed["id"] not in b["owners"]:
                b["owners"].append(parsed["id"])
            for p in parsed["files"]:
                if p not in b["files"]:
                    b["files"].append(p)
            if parsed["test_cmd"] and parsed["test_cmd"] not in b["cmds"]:
                b["cmds"].append(parsed["test_cmd"])
    entries: list[dict[str, Any]] = []
    for mid, b in m_buckets.items():
        if b["cmds"]:
            cmd = " && ".join(b["cmds"])
            entry: dict[str, Any] = {
                "id": mid, "kind": "M", "owner_task": ", ".join(b["owners"]),
                "allowed_files": b["files"], "test_cmd": cmd,
                "cmd_sha256": _sha256_text(cmd), "receipt": None,
            }
            if any(is_core_hub_file(p) for p in b["files"]):
                entry["touches_hub"] = True
            rel_tests = _extract_related_test_paths(cmd, b["files"])
            if rel_tests:
                entry["related_tests"] = rel_tests
            entries.append(entry)
    for qid, qcmd in dod_items:
        entries.append({
            "id": qid, "kind": "Q", "owner_task": "DoD",
            "allowed_files": [], "test_cmd": qcmd,
            "cmd_sha256": _sha256_text(qcmd), "receipt": None,
        })
    return {"allowed_files": all_allowed, "entries": entries}


def compute_spec_ledger_core_sha256(ledger: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over structural ledger fields (receipts nulled)."""
    norm_entries = []
    for e in ledger.get("entries") or []:
        if isinstance(e, dict):
            item: dict[str, Any] = {
                "id": e.get("id", ""), "kind": e.get("kind", ""),
                "owner_task": e.get("owner_task", ""),
                "allowed_files": list(e.get("allowed_files") or []),
                "test_cmd": e.get("test_cmd", ""),
                "cmd_sha256": e.get("cmd_sha256", ""),
                "receipt": None,
            }
            if e.get("related_tests"):
                item["related_tests"] = list(e["related_tests"])
            norm_entries.append(item)
    core = {
        "schema_version": ledger.get("schema_version", 1),
        "slug": ledger.get("slug", ""),
        "plan_sha256": ledger.get("plan_sha256", ""),
        "allowed_files": list(ledger.get("allowed_files") or []),
        "entries": norm_entries,
    }
    raw = json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256_text(raw)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".ledger-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp_name, str(path))
    except BaseException:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise


def mint_spec_ledger(cwd: str | Path, slug: str, plan_rel: str, plan_sha256: str) -> tuple[Path, str]:
    """Mint authoritative `docs/tdq/.tdq-runtime/spec-ledger-<slug>.json` on `approve plan`."""
    plan_path = Path(plan_rel) if os.path.isabs(plan_rel) else Path(cwd) / plan_rel
    plan_text = plan_path.read_text(encoding="utf-8")
    spec = extract_plan_ledger_spec(plan_text)
    ledger = {
        "schema_version": 1,
        "slug": slug,
        "plan_sha256": plan_sha256,
        "allowed_files": spec["allowed_files"],
        "entries": spec["entries"],
    }
    out_path = spec_ledger_path(cwd, slug)
    _atomic_write_json(out_path, ledger)
    return out_path, compute_spec_ledger_core_sha256(ledger)


def resolve_rel_within_workspace(raw_target: str, workspace_root: str | Path) -> str | None:
    """Resolve `raw_target` inside `workspace_root` without following escaping/dangling symlinks."""
    trimmed = str(raw_target or "").strip()
    if not trimmed or "\0" in trimmed:
        return None
    cleaned = trimmed if trimmed.startswith("\\\\?\\") else trimmed.replace("\\", "/")
    root = Path(workspace_root)
    abs_p = Path(cleaned) if os.path.isabs(cleaned) else root / cleaned
    if os.path.islink(abs_p) and not os.path.exists(abs_p):
        return None
    cur = abs_p
    tail: list[str] = []
    while True:
        if os.path.lexists(cur):
            if os.path.islink(cur) and not os.path.exists(cur):
                return None
            canon_anc = os.path.realpath(cur)
            canon_full = os.path.join(canon_anc, *reversed(tail)) if tail else canon_anc
            break
        parent = cur.parent
        if parent == cur or cur.name == "..":
            return None
        if cur.name and cur.name != ".":
            tail.append(cur.name)
        cur = parent
    canon_root = os.path.realpath(str(root))
    rel_norm = canon_full.replace("\\", "/")
    root_norm = canon_root.replace("\\", "/").rstrip("/")
    prefix = f"{root_norm}/"
    if _CASE_INSENSITIVE:
        if not rel_norm.lower().startswith(prefix.lower()):
            return None
    elif not rel_norm.startswith(prefix):
        return None
    return rel_norm[len(prefix):]


def _resolve_plan_within_cwd(cwd: str | Path, state: dict[str, Any]) -> Path | None:
    rel = str(state.get("plan_file") or "").strip()
    if not rel:
        return None
    cand = Path(rel) if os.path.isabs(rel) else Path(cwd) / rel
    try:
        rc = os.path.normcase(os.path.realpath(str(cwd)))
        rp = os.path.normcase(os.path.realpath(str(cand)))
    except OSError:
        return None
    if rp == rc or not rp.startswith(rc + os.sep):
        return None
    return cand if cand.is_file() else None


def _verify_ledger_core_hash(state: dict[str, Any], slug: str, ledger: dict[str, Any]) -> str | None:
    plan_desc = state.get("plan_descriptor") or {}
    raw_core = plan_desc.get("spec_ledger_sha256") if isinstance(plan_desc, dict) else None
    expected_core = raw_core.strip() if isinstance(raw_core, str) else ""
    require_core = (
        is_sdd2_slug(slug)
        and str(state.get("work_kind") or "build").strip().lower() != "investigate"
        and str(state.get("lane") or "full").strip().lower() != "quick"
    )
    if require_core and not expected_core:
        return "Missing plan_descriptor.spec_ledger_sha256 for >= SDD2_MOC build plan; re-approve plan."
    if expected_core and compute_spec_ledger_core_sha256(ledger) != expected_core:
        return "Spec ledger core hash mismatch with plan_descriptor.spec_ledger_sha256."
    return None


def verify_ledger_against_state_and_plan(cwd: str | Path, state: dict[str, Any], ledger: dict[str, Any]) -> str | None:
    """Verify ledger binding to approved state and plan on disk; return error or None."""
    if not state.get("plan_approved"):
        return "Plan is not approved (plan_approved != true)."
    slug = str(state.get("active_request") or "").strip()
    if not slug or ledger.get("slug") != slug:
        return f"Spec ledger slug mismatch (expected {slug!r}, got {ledger.get('slug')!r})."
    st_sha = str(state.get("plan_sha256") or "").strip()
    if not st_sha or ledger.get("plan_sha256") != st_sha:
        return "Spec ledger plan_sha256 mismatch with state.json."
    plan_path = _resolve_plan_within_cwd(cwd, state)
    if plan_path is None:
        return "Approved plan_file is missing or outside workspace."
    import tdq_state_gates
    plan_text = plan_path.read_text(encoding="utf-8")
    if not tdq_state_gates.plan_text_matches_stored_sha(plan_text, st_sha, state.get("plan_descriptor")):
        return "Approved plan_file drifted from canonical plan_sha256; re-approve plan."
    core_err = _verify_ledger_core_hash(state, slug, ledger)
    if core_err:
        return core_err
    expected_spec = extract_plan_ledger_spec(plan_text)
    exp_by_id = {e["id"]: e for e in expected_spec["entries"]}
    any_bound_rel = any(bool(e.get("related_tests")) for e in (ledger.get("entries") or []) if isinstance(e, dict))
    for entry in ledger.get("entries") or []:
        if not isinstance(entry, dict):
            return "Corrupt ledger entry."
        eid, cmd, csha = entry.get("id", ""), entry.get("test_cmd", ""), entry.get("cmd_sha256", "")
        if not cmd or _sha256_text(cmd) != csha:
            return f"Tampered cmd_sha256 for ledger entry {eid}."
        exp = exp_by_id.get(eid)
        exp_rel = list(exp.get("related_tests") or []) if exp is not None else []
        got_rel = list(entry.get("related_tests") or [])
        if exp is None or exp["test_cmd"] != cmd or exp["cmd_sha256"] != csha or ((any_bound_rel or bool(got_rel)) and exp_rel != got_rel):
            return f"Ledger entry {eid} test_cmd does not match approved plan_file."
    return None


def check_spec_2b_covers_plan_cham(spec_path: str | Path, plan_path: str | Path) -> list[str]:
    """Verify Spec §2b module boundaries cover all non-exempt Plan Chạm:/Sinh ra: targets."""  # i18n-allow
    spec_lines = Path(spec_path).read_text(encoding="utf-8").splitlines()
    plan_text = Path(plan_path).read_text(encoding="utf-8")
    sec2b_pats = _extract_spec_2b_patterns(spec_lines)
    tasks = _extract_all_plan_task_files(plan_text)
    errs: list[str] = []
    for task_id, raw_files in tasks:
        for raw_p in raw_files:
            for exp in expand_brace_globs(raw_p):
                norm = normalize_scope_path(exp, keep_trailing_slash=True)
                if not norm or is_exempt_scope_path(norm):
                    continue
                if not any(scope_pattern_matches(p2b, norm) for p2b in sec2b_pats):
                    errs.append(f"§2b ⊇ Chạm: Plan task {task_id} target '{exp}' is outside Spec §2b module boundaries.")  # i18n-allow
    return errs


def _extract_spec_2b_patterns(spec_lines: list[str]) -> list[str]:
    fence, in_2b = None, False
    raw_lines: list[str] = []
    for ln in spec_lines:
        fence, skip = _step_fence(fence, ln)
        if skip:
            continue
        if ln.lstrip().startswith("## "):
            if _H2_2B_RE.match(ln.strip()):
                in_2b = True
                continue
            if in_2b:
                break
        elif in_2b:
            raw_lines.append(ln)
    patterns: list[str] = []
    for ln in raw_lines:
        s = ln.strip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) >= 2 and not re.match(r"^:?-{2,}", cells[0]):
                hdr_low = cells[0].lower()
                if hdr_low not in ("module", "mô-đun"):  # i18n-allow
                    patterns.extend(_extract_paths_from_text(cells[1]))
        elif s.startswith(("- ", "* ")):
            patterns.extend(_extract_paths_from_text(s[2:]))
    expanded: list[str] = []
    for pat in patterns:
        for item in expand_brace_globs(pat):
            if item not in expanded:
                expanded.append(item)
    return expanded


def _extract_all_plan_task_files(plan_text: str) -> list[tuple[str, list[str]]]:
    tasks, _ = _iter_plan_tasks_and_dod(plan_text)
    return [(t["id"], t["files"]) for t in tasks]


def _git_lines(cwd: str | Path, args: list[str]) -> tuple[int, list[str]]:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
    )
    return proc.returncode, [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


_SELF_HEAD_REF_RE = re.compile(r"^(?:HEAD|@)(?:(?:~|\^)0+|\{0\}|@\{0\}|\^\{\})?$", re.IGNORECASE)


def is_valid_git_commit_ref(cwd: str | Path, raw_ref: str) -> bool:
    """Return True when `raw_ref` is a concrete non-HEAD commit ref resolvable in git repo `cwd`."""
    trimmed = str(raw_ref or "").strip()
    if not trimmed or trimmed.lower() == "null" or trimmed.startswith("-") or _SELF_HEAD_REF_RE.match(trimmed):
        return False
    rc, lines = _git_lines(cwd, ["rev-parse", "--verify", "--quiet", f"{trimmed}^{{commit}}"])
    return rc == 0 and bool(lines)


def collect_git_changed_paths(cwd: str | Path, base_ref: str, head_ref: str = "HEAD", include_working_tree: bool = True) -> list[str]:
    """Collect changed paths from `<base_ref>...<head_ref>` and optional working tree."""
    changed: list[str] = []
    trimmed_base = str(base_ref or "").strip()
    if trimmed_base:
        rc_v, _ = _git_lines(cwd, ["rev-parse", "--verify", "--quiet", trimmed_base])
        if rc_v == 0:
            rc_d, lines = _git_lines(cwd, ["diff", "--name-only", f"{trimmed_base}...{head_ref}"])
            if rc_d != 0:
                _, lines = _git_lines(cwd, ["diff", "--name-only", f"{trimmed_base}..{head_ref}"])
            for p in lines:
                if p not in changed:
                    changed.append(p)
    if include_working_tree:
        for git_cmd in (
            ["diff", "--name-only"],
            ["diff", "--cached", "--name-only"],
            ["diff", "--name-only", "HEAD"],
            ["ls-files", "--others", "--exclude-standard"],
        ):
            rc_w, lines = _git_lines(cwd, git_cmd)
            if rc_w == 0:
                for p in lines:
                    if p not in changed:
                        changed.append(p)
    return changed


def check_git_diff_scope(
    cwd: str | Path,
    base_ref: str,
    allowed_patterns: list[str],
    lech_targets: list[str],
    *,
    head_ref: str = "HEAD",
    include_working_tree: bool = True,
) -> list[str]:
    """Return undeclared product files changed in git diff / working tree."""
    paths = collect_git_changed_paths(cwd, base_ref, head_ref=head_ref, include_working_tree=include_working_tree)
    violations: list[str] = []
    for rel in paths:
        norm = normalize_scope_path(rel)
        if not norm or norm.startswith((".tdq-worktrees/", ".tdq-runtime/", "target/", "__pycache__/")):
            continue
        if not check_path_in_allowed_scope(norm, allowed_patterns, lech_targets):
            violations.append(norm)
    return violations


def _read_git_head(cwd: Path) -> str:
    rc, lines = _git_lines(cwd, ["rev-parse", "HEAD"])
    return lines[0] if rc == 0 and lines else ""


def is_core_hub_file(rel_path: str) -> bool:
    """Return True when `rel_path` matches any canonical path in `CORE_HUB_FILES`."""
    norm = normalize_scope_path(rel_path)
    if not norm or is_exempt_scope_path(norm):
        return False
    folded = _fold_case(norm)
    for hub in CORE_HUB_FILES:
        h = _fold_case(hub)
        if "/" in h:
            if folded == h:
                return True
        elif folded == h or folded.endswith(f"/{h}"):
            return True
    return False


def is_test_rel_path(rel_path: str) -> bool:
    """Return True when `rel_path` is under a test directory or uses a test filename pattern."""
    is_dir = str(rel_path or "").rstrip().endswith("/")
    low = normalize_scope_path(rel_path).lower()
    if not low or low.endswith(".pyc") or "__pycache__/" in low:
        return False
    fname = low.rsplit("/", 1)[-1]
    return (
        (is_dir and (low in ("tests", "test", "__tests__") or low.endswith(("/tests", "/test", "/__tests__"))))
        or low.startswith(("tests/", "test/"))
        or any(seg in low for seg in ("/tests/", "/test/", "/__tests__/"))
        or fname.startswith("test_")
        or any(tok in fname for tok in ("_test.", ".test.", ".spec."))
    )


def _strip_test_filename_core(fname: str) -> str:
    stem = fname.rsplit(".", 1)[0] if "." in fname else fname
    no_pfx = stem[5:] if stem.startswith("test_") else stem
    for sfx in ("_test", ".test", ".spec"):
        if no_pfx.endswith(sfx):
            return no_pfx[:-len(sfx)]
    return no_pfx


def _allowed_pattern_stems(allowed_files: Sequence[str]) -> list[str]:
    out: list[str] = []
    for pat in allowed_files:
        for exp in expand_brace_globs(pat):
            np = normalize_scope_path(exp)
            if not np or _is_bare_wildcard_scope_pattern(np):
                continue
            base = np.rsplit("/", 1)[-1].strip("*")
            stem = (base.rsplit(".", 1)[0] if "." in base else base).strip("*").lower()
            if not stem or stem in (".", ".."):
                continue
            for cand in (
                stem,
                stem[4:] if stem.startswith("tdq_") and len(stem) >= 7 else "",
                stem[:-4] if stem.endswith("_cmd") and len(stem) >= 7 else "",
            ):
                if cand and cand not in out:
                    out.append(cand)
    return out


def is_related_test_file(rel_path: str, allowed_files: Sequence[str]) -> bool:
    """Return True when test file `rel_path` matches a stem from `allowed_files`."""
    if not is_test_rel_path(rel_path):
        return False
    norm = normalize_scope_path(rel_path).lower()
    fname = norm.rsplit("/", 1)[-1]
    core = _strip_test_filename_core(fname)
    segs = [s for s in re.split(r"[_.-]", core) if s]
    for cand in _allowed_pattern_stems(allowed_files):
        if core == cand:
            return True
        if len(cand) >= 3 and (
            core.startswith(f"{cand}_")
            or core.endswith(f"_{cand}")
            or f"_{cand}_" in core
            or cand in segs
            or f"/{cand}/" in norm
        ):
            return True
    return False


def _path_in_cone(
    rel_path: str,
    allowed_files: Sequence[str],
    related_tests: Sequence[str] = (),
) -> bool:
    norm = normalize_scope_path(rel_path)
    return (
        is_core_hub_file(norm)
        or any(scope_pattern_matches(pat, norm) for pat in allowed_files)
        or any(scope_pattern_matches(pat, norm) for pat in related_tests)
        or is_related_test_file(norm, allowed_files)
    )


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


def _git_cmd_bytes(cwd: Path, args: Sequence[str]) -> bytes | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *args],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _parse_porcelain_snapshot(raw: bytes) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    entries, untracked, changed = [], [], []
    for line in raw.decode("utf-8", "replace").splitlines():
        if len(line) < 4:
            continue
        xy, body = line[:2], line[3:]
        if xy[:1] in ("R", "C") and " -> " in body:
            old_p, new_p = body.split(" -> ", 1)
            paths = [_unquote_git_path(old_p).replace("\\", "/"), _unquote_git_path(new_p).replace("\\", "/")]
        else:
            paths = [_unquote_git_path(body).replace("\\", "/")]
        if all(_is_excluded_diff_rel(p) for p in paths):
            continue
        for p in paths:
            if p not in changed:
                changed.append(p)
        is_untracked = xy == "??"
        if is_untracked:
            untracked.append(paths[0])
        entries.append({"line": line, "paths": paths, "untracked": is_untracked})
    entries.sort(key=lambda e: e["line"])
    return entries, sorted(set(untracked)), sorted(changed)


def _hash_untracked_canonical(h: Any, cwd: Path, rel: str) -> None:
    h.update(rel.encode("utf-8") + b"\0")
    full = cwd / rel
    if os.path.islink(full):
        h.update(b"SYMLINK\0")
        return
    try:
        data = full.read_bytes()
        h.update(f"{len(data)}\0".encode("utf-8") + data + b"\0")
    except OSError:
        h.update(b"UNREADABLE\0")


def _hash_diff_parts(cwd: Path, status_lines: list[str], diff_bytes: bytes, untracked: list[str]) -> str:
    h = hashlib.sha256()
    h.update(b"STATUS\0" + "\n".join(status_lines).encode("utf-8") + b"\0DIFF\0" + diff_bytes + b"\0UNTRACKED\0")
    for rel in untracked:
        _hash_untracked_canonical(h, cwd, rel)
    return h.hexdigest()


def _compute_diff_bytes_for_paths(cwd: Path, has_head: bool, tracked_paths: list[str] | None) -> bytes | None:
    ex = (":(exclude)docs/tdq/", ":(exclude)docs/workinglog/")
    if has_head:
        if tracked_paths is None:
            return _git_cmd_bytes(cwd, ["-c", "core.quotePath=false", "diff", "HEAD", "--", ".", *ex])
        if not tracked_paths:
            return b""
        return _git_cmd_bytes(cwd, ["-c", "core.quotePath=false", "diff", "HEAD", "--", *tracked_paths])
    if tracked_paths == []:
        return b"\0"
    tail = [".", *ex] if tracked_paths is None else tracked_paths
    staged = _git_cmd_bytes(cwd, ["-c", "core.quotePath=false", "diff", "--cached", "--", *tail])
    unstaged = _git_cmd_bytes(cwd, ["-c", "core.quotePath=false", "diff", "--", *tail])
    if staged is None or unstaged is None:
        return None
    return staged + b"\0" + unstaged


def capture_worktree_diff_snapshot(cwd: str | Path) -> dict[str, Any] | None:
    """Capture `(git_head, global_diff_sha256, status_entries)` once per verify invocation."""
    root = Path(cwd)
    if not (root / ".git").exists():
        return None
    status_raw = _git_cmd_bytes(root, ["-c", "core.quotePath=false", "status", "--porcelain", "-uall"])
    if status_raw is None:
        return None
    entries, untracked, changed = _parse_porcelain_snapshot(status_raw)
    git_head = _read_git_head(root)
    has_head = bool(git_head)
    diff_bytes = _compute_diff_bytes_for_paths(root, has_head, None)
    if diff_bytes is None:
        return None
    global_sha = _hash_diff_parts(root, [e["line"] for e in entries], diff_bytes, untracked)
    return {
        "git_head": git_head,
        "has_head": has_head,
        "status_entries": entries,
        "untracked": untracked,
        "all_changed_paths": changed,
        "has_dirty_hub": any(is_core_hub_file(p) for p in changed),
        "global_diff_sha256": global_sha,
    }


def compute_cone_diff_sha256(
    cwd: str | Path,
    entry_allowed_files: Sequence[str] | None,
    all_changed_paths_or_diff: Sequence[str] | Mapping[str, Any] | str | None = None,
    related_tests: Sequence[str] | None = None,
) -> str:
    """Compute deterministic `M<k>` cone SHA-256 over allowed files + related tests + dirty hubs."""
    root = Path(cwd)
    snap = all_changed_paths_or_diff if isinstance(all_changed_paths_or_diff, Mapping) and "status_entries" in all_changed_paths_or_diff else capture_worktree_diff_snapshot(root)
    if snap is None:
        return ""
    allowed = list(entry_allowed_files or ())
    rel_tests = list(related_tests or ())
    extra_dirty_hub = (
        isinstance(all_changed_paths_or_diff, Sequence)
        and not isinstance(all_changed_paths_or_diff, (str, bytes))
        and any(is_core_hub_file(str(p)) for p in all_changed_paths_or_diff)
    )
    if not allowed or snap["has_dirty_hub"] or extra_dirty_hub:
        return str(snap["global_diff_sha256"])
    matched = [e for e in snap["status_entries"] if any(_path_in_cone(p, allowed, rel_tests) for p in e["paths"])]
    if not matched:
        return _hash_diff_parts(root, [], b"", [])
    if len(matched) == len(snap["status_entries"]):
        return str(snap["global_diff_sha256"])
    cone_lines = [e["line"] for e in matched]
    cone_untracked = sorted({e["paths"][0] for e in matched if e["untracked"]})
    cone_tracked = sorted({p for e in matched if not e["untracked"] for p in e["paths"] if not _is_excluded_diff_rel(p)})
    diff_bytes = _compute_diff_bytes_for_paths(root, bool(snap["has_head"]), cone_tracked)
    if diff_bytes is None:
        return ""
    return _hash_diff_parts(root, cone_lines, diff_bytes, cone_untracked)


_VERIFY_USAGE = "Usage: tdq verify (<M<k>|Q<n>> | --all) [--json] [--cwd <dir>] [--sandbox|--no-sandbox] [--serial] [--no-cache] [--timeout <sec>]"
_DEFAULT_VERIFY_TIMEOUT = 120.0


def _parse_timeout_val(raw_val: str) -> float | None:
    try:
        val = float(raw_val)
    except ValueError:
        return None
    return val if math.isfinite(val) and val > 0 else None


def _consume_verify_kv(argv: list[str], idx: int, opts: dict[str, Any]) -> tuple[int, int]:
    a = argv[idx]
    if a in ("--cwd", "--timeout"):
        if idx + 1 >= len(argv):
            print(f"Missing value after {a}.", file=sys.stderr)
            return idx, 2
        val, next_idx = argv[idx + 1], idx + 2
    else:
        val, next_idx = a.split("=", 1)[1], idx + 1
    if a.startswith("--cwd"):
        opts["cwd"] = val
        return next_idx, -1
    parsed = _parse_timeout_val(val)
    if parsed is None:
        print(f"Invalid timeout: {val}", file=sys.stderr)
        return idx, 2
    opts["timeout"] = parsed
    return next_idx, -1


def _parse_verify_args(argv: list[str]) -> tuple[dict[str, Any], int]:
    opts: dict[str, Any] = {
        "target_id": None, "all": False, "json": False, "cwd": None,
        "sandbox_opt": "auto", "serial": False, "no_cache": False, "timeout": _DEFAULT_VERIFY_TIMEOUT,
    }
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--cmd" or a.startswith("--cmd="):
            print("Security refusal: --cmd override is forbidden in tdq verify; test_cmd is bound to the approved spec-ledger.", file=sys.stderr)
            return opts, 1
        if a in ("-h", "--help"):
            print(_VERIFY_USAGE)
            return opts, 0
        if a in ("--json", "--all", "--serial"):
            opts[a[2:]] = True
            i += 1
        elif a == "--no-cache":
            opts["no_cache"], i = True, i + 1
        elif a == "--sandbox":
            opts["sandbox_opt"], i = "on", i + 1
        elif a == "--no-sandbox":
            opts["sandbox_opt"], i = "off", i + 1
        elif a in ("--cwd", "--timeout") or a.startswith(("--cwd=", "--timeout=")):
            i, err_rc = _consume_verify_kv(argv, i, opts)
            if err_rc >= 0:
                return opts, err_rc
        elif a.startswith("-"):
            print(f"Unknown flag: {a}", file=sys.stderr)
            return opts, 2
        elif opts["target_id"] is None:
            opts["target_id"], i = a.strip().upper(), i + 1
        else:
            print(f"Unexpected argument: {a}", file=sys.stderr)
            return opts, 2
    if opts["all"] and opts["target_id"] is not None:
        print("Cannot combine --all with a specific <M<k>|Q<n>> target.", file=sys.stderr)
        return opts, 2
    if not opts["all"] and (not opts["target_id"] or not _VERIFY_ID_RE.match(opts["target_id"])):
        print(_VERIFY_USAGE, file=sys.stderr)
        return opts, 2
    return opts, -1


def _should_use_sandbox(opt: str) -> bool:
    if opt == "on":
        return True
    if opt == "off":
        return False
    raw = os.environ.get("TDQ_VERIFY_SANDBOX") or os.environ.get("TDQ_SANDBOX") or ""
    return raw.strip().lower() in ("1", "true", "auto")


def _sandbox_backend_name(use_sandbox: bool) -> str:
    if not use_sandbox:
        return "none"
    import tdq_sandbox
    backend, _ = tdq_sandbox.detect_sandbox_backend()
    return backend or "none"


def _unwrap_quoted_single_arg(rest: str) -> str | None:
    t = rest.strip()
    if len(t) < 2 or t[0] not in ('"', "'"):
        return None
    q, i = t[0], 1
    while i < len(t):
        if q == '"' and t[i] == "\\" and i + 1 < len(t):
            i += 2
            continue
        if t[i] == q:
            return t[1:i] if not t[i + 1:].strip() else None
        i += 1
    return None


def normalize_verify_shell_command(raw_cmd: str) -> str:
    """Normalize outer `sh -c` / `bash -c` / `cmd /C` / `cmd.exe /C` wrappers cleanly."""
    trimmed = raw_cmd.strip()
    low = trimmed.lower()
    for pfx in ("cmd.exe /c ", "cmd /c "):
        if low.startswith(pfx):
            rest = trimmed[len(pfx):].strip()
            inner = _unwrap_quoted_single_arg(rest)
            if inner is not None:
                return inner
            if rest:
                return rest
    for pfx in ("sh -c ", "bash -c "):
        if low.startswith(pfx):
            rest = trimmed[len(pfx):].strip()
            inner = _unwrap_quoted_single_arg(rest)
            if inner is not None:
                return inner
    return trimmed


def _collapse_unquoted_ws(raw: str) -> str:
    out: list[str] = []
    in_sq = in_dq = escaped = pending_ws = False
    for ch in raw.strip():
        if escaped:
            if pending_ws and out:
                out.append(" ")
            pending_ws = escaped = False
            out.append(ch)
            continue
        if ch == "\\" and not in_sq:
            if pending_ws and out:
                out.append(" ")
            pending_ws = False
            out.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        if not in_sq and not in_dq and ch.isspace():
            pending_ws = True
            continue
        if pending_ws and out:
            out.append(" ")
        pending_ws = False
        out.append(ch)
    return "".join(out).strip()


def _scan_safe_and_splits(s: str) -> list[tuple[int, int]] | None:
    in_sq = in_dq = escaped = False
    cuts, start, i, n = [], 0, 0, len(s)
    while i < n:
        ch = s[i]
        if escaped:
            escaped, i = False, i + 1
            continue
        if ch == "\\" and not in_sq:
            escaped, i = True, i + 1
            continue
        if ch == "'" and not in_dq:
            in_sq, i = not in_sq, i + 1
            continue
        if ch == '"' and not in_sq:
            in_dq, i = not in_dq, i + 1
            continue
        if in_dq and (ch == "`" or s[i:i + 2] == "$("):
            return None
        if in_sq or in_dq:
            i += 1
            continue
        if ch in ";|><(){}`\n\r" or s[i:i + 2] == "$(":
            return None
        if ch == "&":
            if s[i:i + 2] == "&&":
                cuts.append((start, i))
                i += 2
                start = i
                continue
            return None
        i += 1
    if in_sq or in_dq or escaped:
        return None
    cuts.append((start, n))
    return cuts


_STATEFUL_HEADS = frozenset({
    "cd", "export", "unset", "set", "source", ".", "eval", "exec",
    "pushd", "popd", "if", "for", "while", "until", "case",
})


def split_safe_and_subcommands(raw_cmd: str) -> list[str]:
    """Split compound `A && B` cleanly when shell-safe; otherwise return single item."""
    norm = normalize_verify_shell_command(raw_cmd)
    collapsed = _collapse_unquoted_ws(norm)
    ranges = _scan_safe_and_splits(norm)
    if not ranges or len(ranges) <= 1:
        return [collapsed]
    segs = [_collapse_unquoted_ws(norm[s:e]) for s, e in ranges]
    if any(not seg or seg.split(None, 1)[0] in _STATEFUL_HEADS for seg in segs):
        return [collapsed]
    return segs


def _split_shell_words(cmd: str) -> list[str]:
    out, cur = [], []
    in_sq = in_dq = escaped = in_tok = False
    for ch in cmd:
        if escaped:
            cur.append(ch); escaped, in_tok = False, True
            continue
        if ch == "\\" and not in_sq:
            escaped = in_tok = True
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq; in_tok = True
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq; in_tok = True
            continue
        if not in_sq and not in_dq and ch.isspace():
            if in_tok:
                out.append("".join(cur)); cur, in_tok = [], False
            continue
        cur.append(ch); in_tok = True
    if in_tok:
        out.append("".join(cur))
    return out


def _is_env_assign(tok: str) -> bool:
    if "=" not in tok:
        return False
    key = tok.split("=", 1)[0]
    return bool(key) and all(c.isalnum() or c == "_" for c in key)


def _strip_env_and_uv_prefix(tokens: list[str]) -> list[str]:
    i = 0
    while i < len(tokens) and _is_env_assign(tokens[i]):
        i += 1
    if i < len(tokens) and tokens[i] == "env":
        i += 1
        while i < len(tokens) and _is_env_assign(tokens[i]):
            i += 1
    if i + 1 < len(tokens) and tokens[i] == "uv" and tokens[i + 1] == "run":
        i += 2
        while i < len(tokens) and tokens[i].startswith("-"):
            i += 2 if tokens[i] in ("--with", "--python", "-p", "--directory") else 1
    return tokens[i:]


def _is_readonly_python_cmd(rest: list[str]) -> bool:
    i = 0
    while i < len(rest) and rest[i].startswith("-") and rest[i] not in ("-m", "-c"):
        i += 2 if rest[i] in ("-X", "-W") else 1
    if i >= len(rest):
        return False
    arg = rest[i]
    if arg == "-m":
        return i + 1 < len(rest) and rest[i + 1] in ("pytest", "unittest")
    fname = arg.replace("\\", "/").rsplit("/", 1)[-1]
    if fname in ("i18n_check.py", "doc_lint.py", "tdq_meta_gate.py", "tdq_test.py"):
        return True
    nxt = rest[i + 1] if i + 1 < len(rest) else ""
    if fname == "tdq_archify.py":
        return nxt in ("verify", "status", "--help")
    if fname == "tdq_graphify.py":
        return nxt in ("status", "query", "--help")
    if fname == "tdq_lsp.py":
        return nxt in ("check", "doctor", "--help")
    return False


def _is_readonly_tdq_cmd(rest: list[str]) -> bool:
    idx = 1 if rest and rest[0] == "cli" else 0
    if idx >= len(rest):
        return False
    grp, nxt = rest[idx], (rest[idx + 1] if idx + 1 < len(rest) else "")
    if grp in ("lint", "doc-lint", "i18n-check", "budget", "token-budget", "readiness"):
        return True
    if grp in ("archify", "graphify"):
        return nxt in ("verify", "status", "query")
    if grp == "plan":
        return any(s in ("--check", "--check-all") for s in rest[idx + 1:])
    return False


def is_readonly_verify_subcommand(subcmd: str) -> bool:
    """Classify read-only test/lint/check subcommands safe for parallel execution."""
    ranges = _scan_safe_and_splits(subcmd)
    if ranges is None or len(ranges) != 1:
        return False
    raw_tokens = _split_shell_words(subcmd)
    if any(t in ("--fix", "--write", "--in-place", "-i") for t in raw_tokens):
        return False
    toks = _strip_env_and_uv_prefix(raw_tokens)
    if not toks:
        return False
    pname = toks[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    rest = toks[1:]
    if pname in ("pytest", "py.test", "echo", "true", "printf", "mypy", "pyright", "eslint"):
        return True
    if pname == "cargo":
        return bool(rest) and rest[0] in ("test", "check", "clippy", "metadata", "tree", "version")
    if pname == "node":
        return any(s in ("--check", "-c") for s in rest)
    if pname == "ruff":
        return bool(rest) and rest[0] == "check"
    if pname == "tsc":
        return "--noEmit" in rest
    if pname in ("python", "python3"):
        return _is_readonly_python_cmd(rest)
    if pname == "py":
        return _is_readonly_python_cmd(rest[1:] if rest and rest[0] == "-3" else rest)
    if pname in ("tdq", "tdq-dispatch", "tdq-dispatch-darwin-arm64", "tdq-dispatch-darwin-x64", "tdq-dispatch-linux-x86_64", "tdq-dispatch.exe"):
        return _is_readonly_tdq_cmd(rest)
    return False


def _load_verified_ledger(cwd: Path) -> tuple[str, Path, dict[str, Any]] | tuple[None, None, None]:
    import tdq_state
    state = tdq_state.load(str(cwd), heal=False)
    if not isinstance(state, dict) or not state.get("active_request"):
        print("No active TDQ request in state.json.", file=sys.stderr)
        return None, None, None
    slug = str(state["active_request"])
    lpath = spec_ledger_path(cwd, slug)
    if not lpath.is_file():
        print(f"Authoritative spec-ledger not found: {lpath}", file=sys.stderr)
        return None, None, None
    try:
        ledger = json.loads(lpath.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"Failed to read spec-ledger: {exc}", file=sys.stderr)
        return None, None, None
    err = verify_ledger_against_state_and_plan(cwd, state, ledger)
    if err:
        print(f"Spec ledger verification failed: {err}", file=sys.stderr)
        return None, None, None
    return slug, lpath, ledger


def _execute_verify_cmd(cmd: str, cwd: Path, *, timeout_sec: float, use_sandbox: bool) -> tuple[int, bytes, bool, str]:
    import tdq_test_process
    normalized = normalize_verify_shell_command(cmd)
    argv = ["cmd", "/S", "/C", normalized] if os.name == "nt" else ["sh", "-c", normalized]
    run_env = dict(os.environ)
    sb_backend = "none"
    if use_sandbox:
        import tdq_sandbox
        argv, run_env, sb_backend = tdq_sandbox.wrap_sandbox_command(argv, cwd, env=run_env)
    with tdq_test_process.OwnedProcessJob(
        cwd, timeout_seconds=timeout_sec, idle_timeout_seconds=min(90.0, timeout_sec), env=run_env
    ) as job:
        proc = job.run(argv, phase="verify")
    timed_out = bool(proc.get("timed_out"))
    rc = 124 if timed_out else (proc["exit_code"] if proc["exit_code"] is not None else 1)
    if not proc.get("cleanup_complete") and rc == 0:
        rc = 1
    out_bytes = (proc.get("stdout", "") + proc.get("stderr", "")).encode("utf-8", errors="replace")
    return rc, out_bytes, timed_out, sb_backend


def _offload_verify_output_to_ccr(cwd: Path, entry_id: str, raw_bytes: bytes) -> dict[str, str] | None:
    if len(raw_bytes) <= _CCR_BYTE_LIMIT:
        return None
    import tdq_ccr
    env_dir = os.environ.get("TDQ_CCR_DIR", "").strip()
    store_dir = Path(env_dir) if env_dir else (cwd / "docs" / "tdq" / ".tdq-runtime" / "ccr")
    rec = tdq_ccr.ingest_bytes(raw_bytes, source_path=f"verify:{entry_id}", store_dir=store_dir)
    rid = str(rec["id"])
    text = raw_bytes.decode("utf-8", errors="replace")
    redacted = tdq_ccr.redact_summary_text(text)
    all_lines = redacted.splitlines()
    lines_out = [f"CCR Summary: source=verify kind={rec['kind']} bytes={rec['bytes']} lines={rec['lines']}"]
    cap = 10
    if len(all_lines) <= cap * 2:
        lines_out.extend(f"  {ln[:180]}" for ln in all_lines)
    else:
        lines_out.extend(f"  {ln[:180]}" for ln in all_lines[:cap])
        lines_out.append(f"  ... ({len(all_lines) - cap * 2} lines omitted) ...")
        lines_out.extend(f"  {ln[:180]}" for ln in all_lines[-cap:])
    store_hint = env_dir or "docs/tdq/.tdq-runtime/ccr"
    lines_out.append(f'CCR_ID={rid} sha256={rid} — retrieve: py -3 scripts/tdq_ccr.py --store-dir "{store_hint}" retrieve {rid}')
    summary = "\n".join(lines_out)
    if len(summary.encode("utf-8")) > 3500:
        summary = summary.encode("utf-8")[:3500].decode("utf-8", errors="ignore")
    return {"id": rid, "summary": summary}


def _entry_is_cone_eligible(entry: dict[str, Any]) -> bool:
    return str(entry.get("kind") or "").upper() != "Q" and not str(entry.get("id") or "").upper().startswith("Q")


def _receipt_sandbox_matches(rec: dict[str, Any], use_sandbox: bool, sb_backend: str) -> bool:
    if "use_sandbox" not in rec and "sandbox" not in rec:
        return False
    if "use_sandbox" in rec and rec["use_sandbox"] is not use_sandbox:
        return False
    if "sandbox" in rec:
        sv = rec["sandbox"]
        if isinstance(sv, bool):
            return sv is use_sandbox
        if isinstance(sv, str):
            return (sv in ("none", "off")) if not use_sandbox else (sv == sb_backend)
        return False
    return True


def _is_entry_receipt_fresh(
    entry: dict[str, Any], use_sandbox: bool, sb_backend: str, in_git: bool,
    git_head: str, is_cone: bool, expected_diff_sha: str,
) -> bool:
    if not in_git or not expected_diff_sha:
        return False
    rec = entry.get("receipt")
    if not isinstance(rec, dict) or rec.get("exit") != 0:
        return False
    if not str(rec.get("output_sha256") or "").strip():
        return False
    if rec.get("cmd_sha256") != entry.get("cmd_sha256"):
        return False
    if not _receipt_sandbox_matches(rec, use_sandbox, sb_backend):
        return False
    if str(rec.get("git_head") or "").strip() != git_head:
        return False
    if is_cone:
        return str(rec.get("cone_diff_sha256") or "").strip() == expected_diff_sha
    if "cone_diff_sha256" in rec:
        return False
    return str(rec.get("worktree_diff_sha256") or "").strip() == expected_diff_sha


def _build_verified_receipt(
    entry: dict[str, Any], use_sandbox: bool, sb_backend: str, out_sha: str,
    git_head: str, is_cone: bool, diff_sha: str, ccr: dict[str, str] | None,
) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "exit": 0, "at": _now_iso_offset(), "cmd_sha256": entry["cmd_sha256"],
        "use_sandbox": use_sandbox, "sandbox": sb_backend,
        "output_sha256": out_sha, "git_head": git_head,
    }
    if diff_sha:
        rec["cone_diff_sha256" if is_cone else "worktree_diff_sha256"] = diff_sha
    if ccr:
        rec["ccr_id"] = ccr["id"]
    return rec


def _advance_completed_steps(ep: dict[str, Any], nodes: list[dict[str, Any]]) -> None:
    steps = ep["steps"]
    while ep["next_step"] < len(steps) and not ep["failed"]:
        node = nodes[steps[ep["next_step"]]]
        if node["state"] != "done":
            break
        if node["result"]["rc"] != 0 or node["result"]["timed_out"]:
            ep["failed"] = True
            break
        ep["next_step"] += 1


def _collect_ready_nodes(plans: list[dict[str, Any]], nodes: list[dict[str, Any]]) -> tuple[list[int], list[int], list[int]]:
    ro_ready, ser_ready, needed = [], [], [False] * len(nodes)
    for ep in plans:
        if ep["failed"] or ep["next_step"] >= len(ep["steps"]):
            continue
        for pos in range(ep["next_step"], len(ep["steps"])):
            u = ep["steps"][pos]
            needed[u] = True
            if pos == ep["next_step"] and nodes[u]["state"] == "pending":
                target = ro_ready if nodes[u]["readonly"] else ser_ready
                if u not in target:
                    target.append(u)
            if not nodes[u]["readonly"]:
                break
    orphaned = [u for u, nd in enumerate(nodes) if nd["state"] == "pending" and not needed[u]]
    return ro_ready, ser_ready, orphaned


def _run_node_batch(nodes: list[dict[str, Any]], batch: list[int], cwd: Path, timeout_sec: float, use_sandbox: bool) -> None:
    def _exec_one(idx: int) -> tuple[int, dict[str, Any]]:
        rc, out_b, timed_out, _ = _execute_verify_cmd(nodes[idx]["cmd"], cwd, timeout_sec=timeout_sec, use_sandbox=use_sandbox)
        return idx, {"rc": rc, "out_bytes": out_b, "timed_out": timed_out}

    if len(batch) <= 1:
        for idx in batch:
            _, res = _exec_one(idx)
            nodes[idx]["result"], nodes[idx]["state"] = res, "done"
        return
    workers = min(6, max(2, os.cpu_count() or 2), len(batch))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for idx, res in pool.map(_exec_one, batch):
            nodes[idx]["result"], nodes[idx]["state"] = res, "done"


def _execute_dag_nodes(
    plans: list[dict[str, Any]], nodes: list[dict[str, Any]], cwd: Path,
    timeout_sec: float, use_sandbox: bool, serial: bool,
) -> int:
    executed = 0
    while True:
        for ep in plans:
            _advance_completed_steps(ep, nodes)
        ro_ready, ser_ready, orphaned = _collect_ready_nodes(plans, nodes)
        for u in orphaned:
            nodes[u]["state"] = "skipped"
        if serial:
            nxt = next(
                (ep["steps"][ep["next_step"]] for ep in plans
                 if not ep["failed"] and ep["next_step"] < len(ep["steps"]) and nodes[ep["steps"][ep["next_step"]]]["state"] == "pending"),
                None,
            )
            if nxt is None:
                break
            _run_node_batch(nodes, [nxt], cwd, timeout_sec, use_sandbox)
            executed += 1
        elif ro_ready:
            _run_node_batch(nodes, ro_ready, cwd, timeout_sec, use_sandbox)
            executed += len(ro_ready)
        elif ser_ready:
            _run_node_batch(nodes, [ser_ready[0]], cwd, timeout_sec, use_sandbox)
            executed += 1
        else:
            break
    return executed


def _assemble_entry_outcome(
    ep: dict[str, Any], nodes: list[dict[str, Any]], cwd: Path,
    use_sandbox: bool, sb_backend: str, git_head: str,
) -> dict[str, Any]:
    entry = ep["entry"]
    eid = str(entry["id"])
    chunks, rc, timed_out = [], 0, False
    for u in ep["steps"]:
        res = nodes[u]["result"]
        if res is None:
            rc = rc or 1
            break
        chunks.append(res["out_bytes"])
        if res["rc"] != 0 or res["timed_out"]:
            rc, timed_out = res["rc"], res["timed_out"]
            break
    out_bytes = b"".join(chunks)
    out_sha = _sha256_bytes(out_bytes)
    ccr = _offload_verify_output_to_ccr(cwd, eid, out_bytes)
    receipt = None
    if rc == 0 and not timed_out:
        receipt = _build_verified_receipt(entry, use_sandbox, sb_backend, out_sha, git_head, ep["is_cone"], ep["diff_sha"], ccr)
        entry["receipt"] = receipt
    _log(f"verify {eid} rc={rc} timed_out={timed_out} cached=false sandbox={sb_backend} output_sha256={out_sha[:12]}")
    item: dict[str, Any] = {
        "ok": rc == 0 and not timed_out, "id": eid, "exit": rc, "timed_out": timed_out,
        "sandbox": sb_backend, "cached": False, "receipt": receipt,
        "output_sha256": out_sha, "git_head": git_head, "out_bytes": out_bytes,
    }
    if ccr:
        item["ccr_id"], item["ccr_summary"] = ccr["id"], ccr["summary"]
    return item


def _run_verify_entries(
    entries: list[dict[str, Any]], cwd: Path, snap: dict[str, Any] | None, opts: dict[str, Any]
) -> tuple[list[dict[str, Any]], int, int, int] | None:
    use_sandbox = _should_use_sandbox(opts["sandbox_opt"])
    sb_backend = _sandbox_backend_name(use_sandbox)
    in_git = snap is not None
    git_head = snap["git_head"] if snap else ""
    outcomes: dict[int, dict[str, Any]] = {}
    plans, nodes, key_map, raw_subcmds = [], [], {}, 0
    for idx, entry in enumerate(entries):
        is_cone = _entry_is_cone_eligible(entry)
        diff_sha = ""
        if in_git:
            diff_sha = compute_cone_diff_sha256(cwd, entry.get("allowed_files") or [], snap, related_tests=entry.get("related_tests") or ()) if is_cone else str(snap["global_diff_sha256"])
            if not diff_sha:
                print(f"Failed to compute diff SHA-256 for {entry.get('id')} (fail-closed SPE-6).", file=sys.stderr)
                return None
        if not opts["no_cache"] and _is_entry_receipt_fresh(entry, use_sandbox, sb_backend, in_git, git_head, is_cone, diff_sha):
            rec = entry["receipt"]
            out_sha = str(rec.get("output_sha256") or "")
            _log(f"verify {entry['id']} rc=0 timed_out=false cached=true sandbox={sb_backend} output_sha256={out_sha[:12]}")
            outcomes[idx] = {
                "ok": True, "id": str(entry["id"]), "exit": 0, "timed_out": False,
                "sandbox": sb_backend, "cached": True, "receipt": rec,
                "output_sha256": out_sha, "git_head": git_head, "out_bytes": b"",
            }
            continue
        subcmds = split_safe_and_subcommands(str(entry["test_cmd"]))
        raw_subcmds += len(subcmds)
        steps = []
        for cmd in subcmds:
            ck = _sha256_text(cmd)
            if ck not in key_map:
                key_map[ck] = len(nodes)
                nodes.append({"cmd": cmd, "readonly": is_readonly_verify_subcommand(cmd), "state": "pending", "result": None})
            steps.append(key_map[ck])
        plans.append({"idx": idx, "entry": entry, "is_cone": is_cone, "diff_sha": diff_sha, "steps": steps, "next_step": 0, "failed": False})
    reused = len(outcomes)
    executed = _execute_dag_nodes(plans, nodes, cwd, opts["timeout"], use_sandbox, opts["serial"])
    for ep in plans:
        outcomes[ep["idx"]] = _assemble_entry_outcome(ep, nodes, cwd, use_sandbox, sb_backend, git_head)
    ordered = [outcomes[i] for i in range(len(entries))]
    return ordered, reused, executed, max(0, raw_subcmds - executed)


def _emit_single_verify(res: dict[str, Any], want_json: bool) -> None:
    if want_json:
        payload = {k: v for k, v in res.items() if k != "out_bytes"}
        print(json.dumps(payload, ensure_ascii=False))
    elif res["ok"]:
        short_git = res["git_head"][:8] or "none"
        tag = " (cached)" if res.get("cached") else ""
        print(f"✅ verify {res['id']}: exit=0 sha256={res['output_sha256'][:12]} git={short_git}{tag}")
    else:
        suffix = " (timed out)" if res["timed_out"] else ""
        print(f"❌ verify {res['id']}: exit={res['exit']}{suffix}", file=sys.stderr)
        if res.get("ccr_summary"):
            print(res["ccr_summary"], file=sys.stderr)
        elif res["out_bytes"]:
            sys.stderr.write(res["out_bytes"].decode("utf-8", errors="replace")[-2000:])


def _capture_git_snapshot_fail_closed(cwd: Path, want_json: bool) -> tuple[dict[str, Any] | None, bool]:
    if not (cwd / ".git").exists():
        return None, True
    snap = capture_worktree_diff_snapshot(cwd)
    if snap is not None:
        return snap, True
    msg = "Failed to compute git worktree diff SHA-256 inside .git repository (fail-closed SPE-6)."
    print(msg, file=sys.stderr)
    if want_json:
        print(json.dumps({"ok": False, "exit": 1, "error": msg}, ensure_ascii=False))
    return None, False


def _run_verify_cmd(opts: dict[str, Any], cwd: Path) -> int:
    slug, lpath, ledger = _load_verified_ledger(cwd)
    if ledger is None or lpath is None:
        return 1
    snap, snap_ok = _capture_git_snapshot_fail_closed(cwd, opts["json"])
    if not snap_ok:
        return 1
    entries = ledger.get("entries") or []
    if opts["all"]:
        return _run_verify_all(opts, cwd, slug or "", lpath, ledger, entries, snap)
    target_id = str(opts["target_id"])
    entry = next((e for e in entries if isinstance(e, dict) and e.get("id") == target_id), None)
    if entry is None:
        print(f"Entry {target_id} not found in spec-ledger-{slug}.json.", file=sys.stderr)
        return 1
    run_res = _run_verify_entries([entry], cwd, snap, opts)
    if run_res is None:
        return 1
    res = run_res[0][0]
    if res["ok"] and not res.get("cached"):
        _atomic_write_json(lpath, ledger)
    _emit_single_verify(res, opts["json"])
    return 0 if res["ok"] else 1


def _run_verify_all(
    opts: dict[str, Any], cwd: Path, slug: str, lpath: Path, ledger: dict[str, Any],
    entries: list[Any], snap: dict[str, Any] | None,
) -> int:
    valid_entries = [e for e in entries if isinstance(e, dict) and e.get("id") and e.get("test_cmd")]
    if not valid_entries:
        print(f"No verifiable entries in spec-ledger-{slug}.json.", file=sys.stderr)
        return 1
    run_res = _run_verify_entries(valid_entries, cwd, snap, opts)
    if run_res is None:
        return 1
    results, reused, executed, deduped = run_res
    if any(r["ok"] and not r.get("cached") for r in results):
        _atomic_write_json(lpath, ledger)
    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    all_ok = failed == 0
    git_head = snap["git_head"] if snap else ""
    if opts["json"]:
        clean = [{k: v for k, v in r.items() if k != "out_bytes"} for r in results]
        print(json.dumps({
            "ok": all_ok, "all": True, "total": len(results), "passed": passed,
            "failed": failed, "git_head": git_head, "reused_entries": reused,
            "executed_subcommands": executed, "deduped_subcommands": deduped, "results": clean,
        }, ensure_ascii=False))
    else:
        for r in results:
            _emit_single_verify(r, False)
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not any(a == "--timeout" or a.startswith("--timeout=") for a in raw):
        import tdq_rust_cli
        rust_rc = tdq_rust_cli.try_forward_to_rust_cli("verify", raw)
        if rust_rc is not None:
            return rust_rc
    opts, parse_rc = _parse_verify_args(raw)
    if parse_rc >= 0:
        return parse_rc
    import tdq_state
    cwd = Path(opts["cwd"]) if opts["cwd"] else Path(tdq_state.resolve_project_dir(os.getcwd()))
    return _run_verify_cmd(opts, cwd)


if __name__ == "__main__":
    sys.exit(main())
