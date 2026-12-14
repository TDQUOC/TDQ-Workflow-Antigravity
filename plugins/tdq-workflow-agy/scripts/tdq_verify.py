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
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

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
            entries.append({
                "id": mid, "kind": "M", "owner_task": ", ".join(b["owners"]),
                "allowed_files": b["files"], "test_cmd": cmd,
                "cmd_sha256": _sha256_text(cmd), "receipt": None,
            })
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
            norm_entries.append({
                "id": e.get("id", ""), "kind": e.get("kind", ""),
                "owner_task": e.get("owner_task", ""),
                "allowed_files": list(e.get("allowed_files") or []),
                "test_cmd": e.get("test_cmd", ""),
                "cmd_sha256": e.get("cmd_sha256", ""),
                "receipt": None,
            })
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
    for entry in ledger.get("entries") or []:
        if not isinstance(entry, dict):
            return "Corrupt ledger entry."
        eid, cmd, csha = entry.get("id", ""), entry.get("test_cmd", ""), entry.get("cmd_sha256", "")
        if not cmd or _sha256_text(cmd) != csha:
            return f"Tampered cmd_sha256 for ledger entry {eid}."
        exp = exp_by_id.get(eid)
        if exp is None or exp["test_cmd"] != cmd or exp["cmd_sha256"] != csha:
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


_VERIFY_USAGE = "Usage: tdq verify (<M<k>|Q<n>> | --all) [--json] [--cwd <dir>] [--sandbox] [--timeout <sec>]"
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
        "sandbox": False, "timeout": _DEFAULT_VERIFY_TIMEOUT,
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
        if a in ("--json", "--all", "--sandbox"):
            opts[a[2:]] = True
            i += 1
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
    argv = ["cmd", "/C", cmd] if os.name == "nt" else ["sh", "-c", cmd]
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


def _verify_one_entry(entry: dict[str, Any], cwd: Path, git_head: str, *, timeout_sec: float, use_sandbox: bool) -> dict[str, Any]:
    target_id = str(entry["id"])
    cmd = str(entry["test_cmd"])
    rc, out_bytes, timed_out, sb_backend = _execute_verify_cmd(
        cmd, cwd, timeout_sec=timeout_sec, use_sandbox=use_sandbox
    )
    out_sha = _sha256_bytes(out_bytes)
    receipt = None
    if rc == 0:
        receipt = {"exit": 0, "at": _now_iso_offset(), "output_sha256": out_sha, "git_head": git_head}
        if (cwd / ".git").exists():
            try:
                import tdq_state_io
                wd_sha = tdq_state_io.worktree_diff_sha256(str(cwd))
            except (ImportError, OSError, subprocess.SubprocessError, ValueError) as exc:
                _log(f"verify {target_id} failed-closed computing worktree_diff_sha256: {exc}")
                wd_sha = ""
            if not wd_sha:
                rc = 1
                receipt = None
            else:
                receipt["worktree_diff_sha256"] = wd_sha
        if receipt is not None:
            entry["receipt"] = receipt
    _log(f"verify {target_id} rc={rc} timed_out={timed_out} sandbox={sb_backend} output_sha256={out_sha[:12]}")
    return {
        "ok": rc == 0, "id": target_id, "exit": rc, "timed_out": timed_out,
        "sandbox": sb_backend, "receipt": receipt, "output_sha256": out_sha,
        "git_head": git_head, "out_bytes": out_bytes,
    }


def _emit_single_verify(res: dict[str, Any], want_json: bool) -> None:
    if want_json:
        payload = {k: v for k, v in res.items() if k != "out_bytes"}
        print(json.dumps(payload, ensure_ascii=False))
    elif res["ok"]:
        short_git = res["git_head"][:8] or "none"
        print(f"✅ verify {res['id']}: exit=0 sha256={res['output_sha256'][:12]} git={short_git}")
    else:
        suffix = " (timed out)" if res["timed_out"] else ""
        print(f"❌ verify {res['id']}: exit={res['exit']}{suffix}", file=sys.stderr)
        if res["out_bytes"]:
            sys.stderr.write(res["out_bytes"].decode("utf-8", errors="replace")[-2000:])


def _run_verify_cmd(opts: dict[str, Any], cwd: Path) -> int:
    slug, lpath, ledger = _load_verified_ledger(cwd)
    if ledger is None or lpath is None:
        return 1
    entries = ledger.get("entries") or []
    if opts["all"]:
        return _run_verify_all(opts, cwd, slug or "", lpath, ledger, entries)
    target_id = str(opts["target_id"])
    entry = next((e for e in entries if isinstance(e, dict) and e.get("id") == target_id), None)
    if entry is None:
        print(f"Entry {target_id} not found in spec-ledger-{slug}.json.", file=sys.stderr)
        return 1
    res = _verify_one_entry(entry, cwd, _read_git_head(cwd), timeout_sec=opts["timeout"], use_sandbox=opts["sandbox"])
    if res["ok"]:
        _atomic_write_json(lpath, ledger)
    _emit_single_verify(res, opts["json"])
    return 0 if res["ok"] else 1


def _run_verify_all(
    opts: dict[str, Any], cwd: Path, slug: str, lpath: Path, ledger: dict[str, Any], entries: list[Any]
) -> int:
    valid_entries = [e for e in entries if isinstance(e, dict) and e.get("id") and e.get("test_cmd")]
    if not valid_entries:
        print(f"No verifiable entries in spec-ledger-{slug}.json.", file=sys.stderr)
        return 1
    git_head = _read_git_head(cwd)
    results = [
        _verify_one_entry(e, cwd, git_head, timeout_sec=opts["timeout"], use_sandbox=opts["sandbox"])
        for e in valid_entries
    ]
    if any(r["ok"] for r in results):
        _atomic_write_json(lpath, ledger)
    all_ok = all(r["ok"] for r in results)
    if opts["json"]:
        clean = [{k: v for k, v in r.items() if k != "out_bytes"} for r in results]
        print(json.dumps({
            "ok": all_ok, "all": True, "passed": sum(1 for r in results if r["ok"]),
            "total": len(results), "results": clean,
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
