#!/usr/bin/env python3
"""Approval gates, canonical plan hashing, scope guards, and SDD 2.0 ledger checks."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from tdq_state_io import (
    _atomic_write,
    _facade_attr,
    _fail,
    _info,
    _refuse_gate,
    _refuse_set,
    _warn,
    effective_lane,
    effective_mode,
    effective_phase,
    legacy_runtime_dir_path,
    load,
    now_iso,
    runtime_dir_path,
    sha256_noi_dung,
    work_kind_hieu_luc,
)
from tdq_state_render import (
    _FENCE,
    _TASK_LINE,
    _plan_path,
)

ARCHIFY_MOC = "2026-11-09-0143"
OPT_V242_MOC = "2026-12-08-2113"
R21_MOC = "2026-12-13-0000"
VALID_NO_ASK_REASONS = ("prd", "deterministic", "followup")
CONG_THEO_LANE: dict[str | None, tuple[str, ...]] = {
    "quick": ("quick",),
    "full": ("spec", "plan"),
    None: ("spec", "plan", "quick"),
}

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


def _step_fence(fence_marker: str | None, line: str) -> tuple[str | None, bool]:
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


def _is_qc_round_heading(line: str) -> bool:
    """Return True when a non-fenced `## ` heading begins a `QC vòng N` / `QC round N` section."""  # i18n-allow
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


def _normalize_plan_checkbox_line(line: str) -> str:
    """Replace `- [ ]`/`[~]`/`[x]`/`[>]` status marks outside fences with `[.]`."""
    trimmed = line.lstrip(" \t")
    indent = line[:len(line) - len(trimmed)]
    if not (trimmed.startswith("- ") or trimmed.startswith("* ")):
        return line
    bullet, after_ws = trimmed[:2], trimmed[2:].lstrip(" \t")
    if (
        len(after_ws) >= 3 and after_ws[0] == "[" and after_ws[1] in " ~xX>"
        and after_ws[2] == "]" and (len(after_ws) == 3 or after_ws[3] in " \t")
    ):
        return f"{indent}{bullet}[.]{after_ws[3:]}"
    return line


def _collapse_canonical_lines(kept: list[tuple[str, bool]]) -> str:
    out: list[str] = []
    prev_blank = False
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


def _flush_qc_round_buf(
    qc_buf: list[tuple[str, bool, str | None]],
    non_qc_ids: list[str],
    kept: list[tuple[str, bool]],
) -> None:
    lower_non_qc = {x.lower() for x in non_qc_ids}
    has_shadow = any(
        tid is not None and (not tid.lower().startswith("qc") or tid.lower() in lower_non_qc)
        for _body, _raw, tid in qc_buf
    )
    if has_shadow:
        for body, raw_flag, _tid in qc_buf:
            kept.append((body, raw_flag))
    qc_buf.clear()


def _canonical_plan_sha256_slice(raw: str, *, legacy_skip_top: bool) -> str:
    norm = raw.replace("\r\n", "\n").replace("\r", "\n")
    if not norm:
        return hashlib.sha256(b"").hexdigest()
    lines = (norm[:-1] if norm.endswith("\n") else norm).split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith("## ")), 0) if legacy_skip_top else 0
    kept: list[tuple[str, bool]] = []
    qc_buf: list[tuple[str, bool, str | None]] = []
    non_qc_ids: list[str] = []
    fence, in_qc, seen_main_task = None, False, False
    for line in lines[start:]:
        next_fence, in_fence = _step_fence(fence, line)
        plain = not (in_fence or next_fence != fence)
        fence = next_fence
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
    return hashlib.sha256(_collapse_canonical_lines(kept).encode("utf-8")).hexdigest()


def canonical_plan_sha256_text(raw: str) -> str:
    """Hash canonical plan text from line 1 (index 0) so top-of-file edits are covered."""
    return _canonical_plan_sha256_slice(raw, legacy_skip_top=False)


def plan_text_matches_stored_sha(raw: str, stored_sha: str, descriptor: Any = None) -> bool:
    """Match plan text against stored SHA, allowing legacy v1 only for pre-v2.8.0 descriptors."""
    if canonical_plan_sha256_text(raw) == stored_sha:
        return True
    ver = descriptor.get("canonical_hash_version", 1) if isinstance(descriptor, dict) else 1
    return int(ver or 1) < 2 and _canonical_plan_sha256_slice(raw, legacy_skip_top=True) == stored_sha


def canonical_plan_sha256(path: str) -> str:
    """Compute canonical plan SHA-256 from a plan file on disk."""
    with open(path, encoding="utf-8") as f:
        return canonical_plan_sha256_text(f.read())


def spec_drifted(cwd: str, state: dict[str, Any] | None) -> bool:
    """Return True when an approved spec's content hash differs from disk."""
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


def plan_drifted(cwd: str, state: dict[str, Any] | None) -> bool:
    """Return True when an approved plan's canonical hash differs from disk."""
    if not isinstance(state, dict) or not state.get("plan_approved"):
        return False
    rel, sha = state.get("plan_file"), state.get("plan_sha256")
    if not rel or not sha or not cwd:
        return False
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        with open(path, encoding="utf-8") as f:
            return not plan_text_matches_stored_sha(f.read(), sha, state.get("plan_descriptor"))
    except OSError:
        return True


def cong_dang_cho(state: dict[str, Any] | None, cwd: str | None = None) -> str | None:
    """Return the approval gate still missing for the running lane, or None."""
    lane = effective_lane(state, warn=False)
    for cong in CONG_THEO_LANE.get(lane, CONG_THEO_LANE[None]):
        if not (state or {}).get(f"{cong}_approved"):
            return cong
        if cong == "spec" and ((state or {}).get("spec_drifted") or (cwd and spec_drifted(cwd, state))):
            return "spec"
        if cong == "plan" and cwd and plan_drifted(cwd, state):
            return "plan"
    return None


def _doc_target_sha256(path: str, target: str) -> str:
    return canonical_plan_sha256(path) if target == "plan" else sha256_noi_dung(path)


def _file_changed_since_approval(cwd: str, state: dict[str, Any], target: str) -> bool:
    if target not in ("spec", "plan"):
        return False
    old, rel = state.get(f"{target}_sha256"), state.get(f"{target}_file")
    if not old or not rel:
        return False
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    try:
        return _doc_target_sha256(path, target) != old
    except OSError:
        return False


def _slug_prefix_at_least_v242(text: Any) -> bool:
    return bool(text and re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", str(text))) and str(text)[:15] >= OPT_V242_MOC


def _slug_at_least_r21(slug: Any) -> bool:
    return bool(slug and isinstance(slug, str) and re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", slug)) and slug[:15] >= R21_MOC


def _normalize_no_ask_reason(raw: Any) -> str:
    clean = str(raw or "").strip().lower()
    if clean not in VALID_NO_ASK_REASONS:
        _fail("Invalid --no-ask-reason (expected prd|deterministic|followup).")
    return clean


def _quick_r14_text(text: str) -> str:
    dod_re = re.compile(r"(?i)^##\s+(?:dod|definition of done|định nghĩa xong)\b.*")  # i18n-allow
    fence_re = re.compile(r"^\s*```")
    fenced, out = False, []
    for line in text.splitlines():
        if fence_re.match(line):
            fenced = not fenced
            out.append(line)
        elif not fenced and dod_re.match(line):
            out.append("## 6. DoD")
        else:
            out.append(line)
    return "\n".join(out)


def _r14_target_doc(cwd: str, state: dict[str, Any], target: str) -> tuple[str, str, str] | None:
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


def _r14_findings(text: str, lint_name: str) -> list[tuple[int, str]]:
    try:
        import doc_lint

        return list(doc_lint.r14_loi(text, lint_name))
    except Exception as exc:  # noqa: BLE001 — fail open if doc_lint unavailable
        _warn(f"R14 check skipped — doc_lint failed ({type(exc).__name__}); approving without it.")
        return []


def _r14_gate(cwd: str, state: dict[str, Any], target: str, bo_qua_do: str | None) -> None:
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
        _warn(
            f"R14: {len(loi)} threshold row(s) in {rel} lack a prior measurement or a "
            "fallback — approved anyway via --bo-qua-do (reason recorded in spec_bo_qua_do)."
        )
        return
    for line, msg in loi:
        print(f"{rel}:{line}: [R14] {msg}", file=sys.stderr)
    print(
        "Measure each threshold (Đo trước) and pick a fallback (Dự phòng nếu trượt), "  # i18n-allow
        "or the user may pass --bo-qua-do \"<reason>\".",
        file=sys.stderr,
    )
    _warn(f"approve {target} refused by R14: {len(loi)} finding(s) in {rel} — {target}_approved unchanged.")
    sys.exit(1)


def _iter_turn_meta_files(cwd: str) -> list[str]:
    """List unique `turn-meta-*.json` files across canonical then legacy runtime dirs."""
    seen: set[str] = set()
    paths: list[str] = []
    for rt_dir in (runtime_dir_path(cwd), legacy_runtime_dir_path(cwd)):
        if not os.path.isdir(rt_dir):
            continue
        try:
            names = sorted(os.listdir(rt_dir))
        except OSError:
            continue
        for name in names:
            if name.startswith("turn-meta-") and name.endswith(".json") and name not in seen:
                seen.add(name)
                paths.append(os.path.join(rt_dir, name))
    return paths


def _sum_analyze_chat_turns(cwd: str, slug: str) -> int:
    """Sum analyze_chat_turns across runtime turn-meta-*.json matching slug."""
    total = 0
    for path in _iter_turn_meta_files(cwd):
        try:
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get("analyze_request_slug") == slug:
            turns = meta.get("analyze_chat_turns", 0)
            if isinstance(turns, int) and not isinstance(turns, bool) and turns > 0:
                total += turns
    return total


def _reset_analyze_chat_turns(cwd: str, slug: str) -> None:
    """Reset `analyze_chat_turns` and `last_analyze_stop_ts` for `slug` on `spec -> analyze`."""
    if not slug:
        return
    for rt_dir in (runtime_dir_path(cwd), legacy_runtime_dir_path(cwd)):
        if not os.path.isdir(rt_dir):
            continue
        for name in _safe_listdir(rt_dir):
            if name.startswith("turn-meta-") and name.endswith(".json"):
                _reset_one_turn_meta(os.path.join(rt_dir, name), slug)


def _safe_listdir(rt_dir: str) -> list[str]:
    try:
        return os.listdir(rt_dir)
    except OSError:
        return []


def _reset_one_turn_meta(path: str, slug: str) -> None:
    try:
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(meta, dict) or meta.get("analyze_request_slug") != slug:
        return
    changed = meta.get("analyze_chat_turns", 0) != 0 or "last_analyze_stop_ts" in meta
    if not changed:
        return
    meta["analyze_chat_turns"] = 0
    meta.pop("last_analyze_stop_ts", None)
    try:
        _atomic_write(path, json.dumps(meta, ensure_ascii=False))
    except OSError:
        pass


def _brief_matches_active_slug(cwd: str, slug: str, brief_rel: str) -> bool:
    expected = os.path.normpath(os.path.join(os.path.abspath(cwd), "docs", "tdq", "brief", f"{slug}.md"))
    actual = os.path.normpath(os.path.abspath(brief_rel if os.path.isabs(brief_rel) else os.path.join(cwd, brief_rel)))
    if os.path.normcase(actual) == os.path.normcase(expected):
        return True
    return os.path.normcase(os.path.realpath(actual)) == os.path.normcase(os.path.realpath(expected))


def _check_brief_exists_for_set(cwd: str, state: dict[str, Any], value: str) -> None:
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
            f"Brief file not found on disk: {value}. Write docs/tdq/brief/{slug}.md before registering brief_file."
        )


def _check_chat_turn_or_exemption(
    cwd: str, slug: str, brief_rel: str, skip: Any, gate_name: str, no_ask_reason: str | None
) -> None:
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


def _chan_brief_interview_gate(
    cwd: str, state: dict[str, Any], gate_name: str, no_ask_reason: str | None = None
) -> None:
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
    doc_lint = _facade_attr("_import_doc_lint", _import_doc_lint)()
    if doc_lint is None:
        _refuse_gate(f"{gate_name} refused: doc_lint module unavailable to enforce R21 Brief gate.")
    errs = doc_lint.r21_loi(text.splitlines(), brief_rel, enforce_always=True)
    if errs:
        for line_no, msg in errs:
            print(f"{brief_rel}:{line_no}: [R21] {msg}", file=sys.stderr)
        _refuse_gate(f"{gate_name} refused by R21 Brief gate: fix the Brief findings above before continuing.")
    _check_chat_turn_or_exemption(cwd, slug, brief_rel, doc_lint.brief_has_interview_skip(text), gate_name, no_ask_reason)


def _archify_bat_buoc(state: dict[str, Any] | None) -> bool:
    slug = (state or {}).get("active_request")
    if not slug or not isinstance(slug, str) or not re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", slug):
        return False
    return slug[:15] >= ARCHIFY_MOC


def _archify_paths_and_hint(
    cwd: str, state: dict[str, Any], target: str
) -> tuple[str, str, str, str, str] | None:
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


def _archify_gate(cwd: str, state: dict[str, Any], target: str, bo_qua: str | None) -> None:
    """Archify gate for approve spec (full lane); quick lane and investigate exempt."""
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
        _warn(f"Archify gate: {doc_rel} manifest status is {status} — approved anyway via --bo-qua-archify (reason: {bo_qua}).")
        return
    print(f"Refusal: {doc_rel} Archify preview/flow is missing or not current (status: {status}).", file=sys.stderr)
    for r in reasons:
        print(f"  - {r}", file=sys.stderr)
    print(render_cmd, file=sys.stderr)
    print('Or bypass with user confirmation: --bo-qua-archify "<reason>"', file=sys.stderr)
    _warn(f"approve {target} refused by Archify gate ({status}): {man_rel} — approval unchanged.")
    sys.exit(1)


def _resolve_plan_text_for_approve(cwd: str, state: dict[str, Any], target: str) -> str | None:
    if target == "plan":
        rel = state.get("plan_file")
    elif target == "quick":
        req = state.get("active_request")
        rel = state.get("plan_file") or (os.path.join("docs", "tdq", "plan", f"{req}.md") if req else None)
    else:
        return None
    if not rel:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    real_cwd = os.path.normcase(os.path.realpath(cwd))
    real_path = os.path.normcase(os.path.realpath(path))
    if real_path == real_cwd or not real_path.startswith(real_cwd + os.sep) or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _compute_preapprove_fields(
    cwd: str, state: dict[str, Any], target: str, exclude_ops: list[str], no_preapprove: bool, fail_on_error: bool = True
) -> tuple[dict[str, Any] | None, bool]:
    if target not in ("plan", "quick"):
        return None, False
    plan_text = _resolve_plan_text_for_approve(cwd, state, target)
    ops, ops_sha, errors = [], None, []
    if plan_text is not None:
        import tdq_plan_scaffold

        ops, ops_sha, errors = tdq_plan_scaffold.parse_protected_ops_section(plan_text)
    if errors:
        if fail_on_error:
            _fail("Invalid Protected Operations section in plan:\n" + "\n".join(f"  - {e}" for e in errors))
        return None, True
    if not ops and not no_preapprove and not exclude_ops:
        return None, False
    exclude_set = set(exclude_ops)
    approved_ops = [] if no_preapprove else [op for op in ops if op not in exclude_set]
    excluded_ops = list(ops) if no_preapprove else [op for op in ops if op in exclude_set]
    return {
        "pre_approved_ops": approved_ops,
        "pre_approved_ops_excluded": excluded_ops,
        "ops_section_sha256": ops_sha,
        "pre_approved_scope": "implement|qc",
    }, False


def _preapprove_changed_on_reapprove(
    cwd: str, state: dict[str, Any], target: str, exclude_ops: list[str], no_preapprove: bool
) -> bool:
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


def _doc_mode_tu_plan(plan_text: str | None) -> str | None:
    """Extract unambiguous proposed 'main' or 'subagent' mode from first 60 lines."""
    if not plan_text:
        return None
    line_re = re.compile(r"(?i)\b(?:mode thực thi|chế độ thực thi|execution mode|mode)\s*:\s*([^\n]+)")  # i18n-allow
    val_re = re.compile(r"(?i)\b(sub[-\s]?agent(?:\s+implement)?|inline(?:\s+implement)?|main|swarm)\b")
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
        if "|" in cleaned or "/" in cleaned or " hoặc " in low or " or " in low or len(val_re.findall(cleaned)) > 1:  # i18n-allow
            return None
        vm = val_re.search(cleaned)
        if vm:
            tok = vm.group(1).lower()
            return "subagent" if tok.startswith(("sub", "swarm")) else "main"
    return None


def _resolve_brain_root() -> Path | None:
    """Resolve Antigravity brain root matching Rust `swarm_scope::resolve_brain_root`."""
    raw = os.environ.get("ANTIGRAVITY_GEMINI_DIR", "").strip()
    if raw:
        base = Path(raw)
        return (base / "brain") if base.name.lower() == "antigravity" else (base / "antigravity" / "brain")
    home = (os.environ.get("USERPROFILE") or os.environ.get("HOME")) if os.name == "nt" else (os.environ.get("HOME") or os.environ.get("USERPROFILE"))
    return (Path(home.strip()) / ".gemini" / "antigravity" / "brain") if (home and home.strip()) else None


def _swarm_plan_is_active(plan_path: str | Path) -> bool:
    try:
        data = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict) or not data:
        return False
    if str(data.get("status") or "").lower() in ("done", "completed", "closed"):
        return False
    for key in ("members", "workers", "roster"):
        arr = data.get(key)
        if isinstance(arr, list) and arr:
            return any(
                isinstance(m, dict) and (m.get("state") or m.get("status")) != "killed"
                for m in arr
            )
    return True


def _has_active_team_map(cwd: str, slug: str) -> bool:
    if not slug:
        return False
    tpath = os.path.join(cwd, "docs", "tdq", "team", f"{slug}.json")
    try:
        data = json.loads(Path(tpath).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("swarm") is True:
        return True
    tasks = data.get("tasks")
    return isinstance(tasks, dict) and any(
        isinstance(t, dict) and (t.get("quyet_dinh") == "giao" or t.get("workspace") == "branch")
        for t in tasks.values()
    )


def _has_open_worktree_for_slug(cwd: str, slug: str) -> bool:
    if not slug:
        return False
    wpath = os.path.join(cwd, "docs", "tdq", "worktrees.json")
    try:
        data = json.loads(Path(wpath).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    rows = data.get("dong") if isinstance(data, dict) else None
    return isinstance(rows, list) and any(
        isinstance(r, dict) and r.get("trang_thai") == "mo" and r.get("slug") == slug
        for r in rows
    )


def _has_active_swarm_board_for_project(cwd: str, slug: str, brain_root: Path | None = None) -> bool:
    if _swarm_plan_is_active(os.path.join(cwd, ".system_generated", "swarm", "plan.json")):
        return True
    br = brain_root if brain_root is not None else _resolve_brain_root()
    if br is None or not slug:
        return False
    for path in _iter_turn_meta_files(cwd):
        base = os.path.basename(path)
        if not (base.startswith("turn-meta-") and base.endswith(".json")):
            continue
        sid = base[len("turn-meta-"):-len(".json")]
        try:
            meta = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get("analyze_request_slug") == slug:
            if _swarm_plan_is_active(br / sid / ".system_generated" / "swarm" / "plan.json"):
                return True
    return False


def _infer_swarm_team_mode(cwd: str, state: dict[str, Any], brain_root: Path | None = None) -> str | None:
    if state.get("swarm") is True:
        return "subagent"
    slug = str(state.get("active_request") or "").strip()
    if (
        _has_active_team_map(cwd, slug)
        or _has_open_worktree_for_slug(cwd, slug)
        or _has_active_swarm_board_for_project(cwd, slug, brain_root)
    ):
        return "subagent"
    return None


def _resolve_approve_mode(
    cwd: str, state: dict[str, Any], target: str, explicit_mode: str | None
) -> str | None:
    if explicit_mode:
        return explicit_mode
    if target not in ("plan", "quick") or effective_mode(state, warn=False):
        return None
    declared = _doc_mode_tu_plan(_resolve_plan_text_for_approve(cwd, state, target))
    if declared:
        return declared
    return _infer_swarm_team_mode(cwd, state)


def _chan_spec_chua_duyet(state: dict[str, Any]) -> None:
    if state.get("spec_approved"):
        return
    _fail(
        "The spec has not been approved yet. The user approves it in chat, then "
        "record it with `approve spec --by \"...\"` before moving to phase=plan."
    )


def _chan_worktree_con_mo(cwd: str, state: dict[str, Any] | None = None) -> None:
    try:
        import tdq_worktree_registry as so_wt

        slug = (state or {}).get("active_request") if state else None
        if not slug:
            slug = (load(cwd) or {}).get("active_request")
        mo = so_wt.dong_mo(cwd, slug=slug)
    except Exception:
        return
    if not mo:
        return
    ten = ", ".join(f"{d.get('ma_task')} ({d.get('duong_dan')})" for d in mo)
    _fail(f"{len(mo)} worktree(s) still open: {ten}. Clean them up first: python3 scripts/tdq_team.py sweep --clean")


def _import_doc_lint() -> Any:
    try:
        import doc_lint

        return doc_lint
    except ImportError:
        pass
    try:
        from scripts import doc_lint  # type: ignore[no-redef]

        return doc_lint
    except Exception as exc:  # noqa: BLE001 — fail-open when doc_lint unavailable
        _warn(f"R15 check skipped — doc_lint unavailable ({type(exc).__name__}).")
        return None


def _kiem_r15_plan(cwd: str, plan_path: str | None, lane: str | None) -> None:
    if not plan_path:
        return
    path = plan_path if os.path.isabs(plan_path) else os.path.join(cwd, plan_path)
    if not os.path.isfile(path):
        return
    doc_lint = _facade_attr("_import_doc_lint", _import_doc_lint)()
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


def _r15_gate_approve(cwd: str, state: dict[str, Any], target: str, lane: str | None) -> None:
    if target not in ("plan", "quick"):
        return
    req = state.get("active_request")
    cand_plan = state.get("plan_file") or (os.path.join("docs", "tdq", "plan", f"{req}.md") if req else None)
    _kiem_r15_plan(cwd, cand_plan, lane)


def _sdd2_approve_spec_lint_gate(
    cwd: str, state: dict[str, Any], target: str, rel: str | None, bo_qua_do: str | None, legacy: bool
) -> None:
    import tdq_verify

    slug = state.get("active_request") or ""
    if legacy or target != "spec" or not rel or not tdq_verify.is_sdd2_slug(slug):
        return
    spec_path = rel if os.path.isabs(rel) else os.path.join(cwd, rel)
    if not os.path.isfile(spec_path):
        return
    doc_lint = _facade_attr("_import_doc_lint", _import_doc_lint)()
    if doc_lint is None:
        _refuse_gate("approve spec refused: doc_lint unavailable for SDD 2.0 full spec lint.")
    errs = list(doc_lint.lint_file(spec_path))
    if bo_qua_do:
        errs = [e for e in errs if ": [R14] " not in e]
    if errs:
        for err in errs:
            print(err, file=sys.stderr)
        _refuse_gate(f"approve spec refused by doc_lint ({len(errs)} finding(s)) on {rel}.")


def _mint_sdd2_ledger_for_approve(
    cwd: str, state: dict[str, Any], slug: str, rel: str, plan_path: str, actual_sha: str | None
) -> str | None:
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


def _sdd2_approve_plan_gate(
    cwd: str, state: dict[str, Any], target: str, rel: str | None, actual_sha: str | None, legacy: bool
) -> str | None:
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
        if spec_rel:
            abs_spec = spec_rel if os.path.isabs(spec_rel) else os.path.join(cwd, spec_rel)
            if os.path.isfile(abs_spec) and work_kind_hieu_luc(state, warn=False) != "investigate":
                errs.extend(tdq_verify.check_spec_2b_covers_plan_cham(abs_spec, plan_path))
        if rc != 0 or errs:
            for err in errs:
                print(err, file=sys.stderr)
            _refuse_gate(f"approve plan refused by SDD 2.0 check-all/§2b gate on {rel}.")
    return _mint_sdd2_ledger_for_approve(cwd, state, slug, rel, plan_path, actual_sha)


def _read_plan_lines(path: str | None) -> list[str] | None:
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return None


def _add_backtick_targets(text: str, targets: list[str]) -> None:
    for target in re.findall(r"`([^`]+)`", text):
        clean = target.strip().replace("\\", "/")
        if clean and clean not in targets:
            targets.append(clean)


def _is_cham_label(clean_lower: str) -> bool:
    for prefix in ("chạm", "cham"):  # i18n-allow
        if not clean_lower.startswith(prefix):
            continue
        rest = clean_lower[len(prefix):].lstrip()
        if rest.startswith(":"):
            return True
        if rest.startswith("/"):
            sub = rest[1:].lstrip()
            if sub.startswith("sinh ra") and sub[len("sinh ra"):].lstrip().startswith(":"):  # i18n-allow
                return True
    return False


def _extract_plan_targets(cwd: str, state: dict[str, Any]) -> list[str]:
    """Extract all target paths declared on single-line or multi-line `Chạm:` fields."""  # i18n-allow
    lines = _read_plan_lines(_plan_path(cwd, state))
    if not lines:
        return []
    targets: list[str] = []
    in_cham, cham_indent, fence_marker = False, 0, None
    for line in lines:
        fence_marker, skip = _step_fence(fence_marker, line)
        if skip or not line.strip():
            in_cham = False
            continue
        indent = len((line[:len(line) - len(line.lstrip(" \t"))]).expandtabs(4))
        clean = re.sub(r"^\s*[-*]\s*", "", line).replace("**", "").strip().lower()
        if _is_cham_label(clean):
            in_cham, cham_indent = True, indent
            _add_backtick_targets(line.split(":", 1)[1], targets)
        elif in_cham and indent > cham_indent:
            _add_backtick_targets(line.strip(), targets)
        else:
            in_cham = False
    return targets


def _load_eval_plan_json(cwd: str, state: dict[str, Any], missing_msg: str) -> dict[str, Any]:
    plan_rel = state.get("eval_plan_file")
    if not plan_rel:
        _fail(missing_msg)
    plan_path = plan_rel if os.path.isabs(plan_rel) else os.path.join(cwd, plan_rel)
    if not os.path.isfile(plan_path):
        _fail(f"File eval-plan không tồn tại: {plan_rel}")  # i18n-allow
    try:
        with open(plan_path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        _fail(f"Không đọc được eval-plan ({plan_rel}): {exc}")  # i18n-allow


def _collect_eval_actual_hashes(cwd: str, plan_data: dict[str, Any]) -> dict[str, str]:
    target_spec = plan_data.get("targets", {})
    iterable = target_spec.keys() if isinstance(target_spec, dict) else (target_spec if isinstance(target_spec, list) else [])
    actual: dict[str, str] = {}
    for t in iterable:
        t_path = os.path.join(cwd, str(t))
        actual[str(t)] = sha256_noi_dung(t_path) if os.path.isfile(t_path) else ""
    return actual


def _collect_eval_evidence_records(cwd: str, slug: Any) -> list[dict[str, Any]]:
    art_dir = os.path.join(cwd, "docs", "tdq", "artifacts", str(slug))
    records: list[dict[str, Any]] = []
    if not os.path.isdir(art_dir):
        return records
    for fname in _safe_listdir(art_dir):
        if fname.endswith(".json") and (fname.startswith("trial_") or fname.startswith("rec_")):
            try:
                with open(os.path.join(art_dir, fname), encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and ("trial_id" in data or data.get("schema") == "tdq-trial-record/v1"):
                    records.append(data)
            except Exception:
                pass
    return records


def _chan_eval_plan_chua_co(cwd: str, state: dict[str, Any]) -> None:
    if not state.get("eval_enabled"):
        return
    targets = _extract_plan_targets(cwd, state)
    if not targets:
        return
    try:
        import tdq_eval_contract
    except ImportError:
        return
    if not tdq_eval_contract.classify_targets(targets).get("requires_eval"):
        return
    plan_data = _load_eval_plan_json(
        cwd, state,
        "Target chạm thay đổi hành vi skill/hook/plugin nhưng chưa có eval-plan hợp lệ.\n"  # i18n-allow
        "Tạo hoặc đăng ký plan qua `python3 scripts/tdq_eval.py setup` rồi `set eval_plan_file=<path>`.",  # i18n-allow
    )
    val_res = tdq_eval_contract.validate_eval_plan(plan_data)
    if not val_res.get("valid"):
        _fail(f"eval-plan không hợp lệ: {', '.join(val_res.get('errors', []))}")  # i18n-allow


def _chan_eval_evidence_chua_co(cwd: str, state: dict[str, Any]) -> None:
    if not state.get("eval_enabled"):
        return
    targets = _extract_plan_targets(cwd, state)
    if not targets:
        return
    try:
        import tdq_eval_contract
    except ImportError:
        return
    if not tdq_eval_contract.classify_targets(targets).get("requires_eval"):
        return
    plan_data = _load_eval_plan_json(
        cwd, state, "Chưa có eval-plan để đối chiếu chứng cứ Eval (trạng thái INCOMPLETE)."  # i18n-allow
    )
    gate_res = tdq_eval_contract.check_eval_gate(
        plan_data,
        stage="pre_report",
        actual_target_hashes=_collect_eval_actual_hashes(cwd, plan_data),
        evidence_records=_collect_eval_evidence_records(cwd, state.get("active_request")),
    )
    if gate_res.get("verdict") != "PASS":
        reason = gate_res.get("reason") or "missing_or_stale_evidence"
        _fail(
            f"Chưa có chứng cứ Eval hợp lệ cho target hành vi (trạng thái INCOMPLETE: {reason}).\n"  # i18n-allow
            "Chạy `python3 scripts/tdq_eval.py run/report` hoặc kiểm tra chứng cứ trước khi sang report."  # i18n-allow
        )


def _check_report_required_sections(rep_path: str, rep_rel: str) -> None:
    if not os.path.isfile(rep_path):
        _fail(f"Report file not found: {rep_rel}. Write report before closing to idle.")
    try:
        with open(rep_path, "r", encoding="utf-8-sig") as f:
            content = f.read().lower()
    except Exception as exc:
        _fail(f"Cannot read report file {rep_rel}: {exc}")
    thieu = [nhan for aliases, nhan in _REPORT_SECTION_ALIASES if not any(a in content for a in aliases)]
    if thieu:
        _fail(f"Report {rep_rel} is missing required section(s):\n  - " + "\n  - ".join(thieu))


def _is_report_archify_waived(state: dict[str, Any] | None) -> bool:
    waiver = (state or {}).get("archify_bo_qua")
    return isinstance(waiver, dict) and waiver.get("cong") == "report" and bool(str(waiver.get("ly_do") or "").strip())


def _chan_report_thieu(cwd: str, state: dict[str, Any], bo_qua_archify: str | None = None) -> None:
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


def _plan_open_task_count(cwd: str, state: dict[str, Any]) -> int:
    has_explicit = bool((state.get("plan_file") or "").strip())
    if not has_explicit and effective_lane(state, warn=False) != "quick":
        return 0
    path = _plan_path(cwd, state)
    lines = _read_plan_lines(path)
    if not lines:
        return 0
    return sum(1 for ln in lines if (m := _TASK_LINE.match(ln)) and m.group(1) != "x")


def _resolve_plan_text_for_guard(cwd: str, state: dict[str, Any], slug: str) -> str:
    import tdq_verify

    pp = tdq_verify._resolve_plan_within_cwd(cwd, state) if str(state.get("plan_file") or "").strip() else None
    if pp is None:
        fb = Path(cwd) / "docs" / "tdq" / "plan" / f"{slug}.md"
        if tdq_verify.resolve_rel_within_workspace(f"docs/tdq/plan/{slug}.md", cwd) and fb.is_file():
            pp = fb
    if pp and os.path.isfile(pp):
        try:
            return Path(pp).read_text(encoding="utf-8")
        except OSError:
            return ""
    return ""


def _resolve_guard_allowed_files(
    cwd: str, state: dict[str, Any], slug: str, lpath: Path
) -> list[str] | None:
    import tdq_verify

    if lpath.is_file():
        try:
            return list((json.loads(lpath.read_text(encoding="utf-8"))).get("allowed_files") or [])
        except (OSError, ValueError):
            _refuse_set(f"Corrupt spec-ledger at {lpath}.")
    plan_txt = _resolve_plan_text_for_guard(cwd, state, slug)
    if plan_txt:
        return tdq_verify.extract_plan_ledger_spec(plan_txt, workspace_root=cwd)["allowed_files"]
    return None


def _extract_qc_round_targets(cwd: str, state: dict[str, Any], slug: str, phase: str) -> list[str]:
    import tdq_verify

    if phase not in ("qc", "report"):
        return []
    plan_txt = _resolve_plan_text_for_guard(cwd, state, slug)
    if not plan_txt:
        return []
    return tdq_verify.extract_plan_qc_round_files(plan_txt, workspace_root=cwd)[0]


def _ssot_provenance_verified(cwd: str, changed_paths: list[str]) -> bool:
    lows = [p.strip().replace("\\", "/").lower() for p in changed_paths]
    need_archify = any(p.startswith("docs/architecture/") for p in lows)
    need_budget = any(p in ("scripts/defaults/token-budget.json", "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json") for p in lows)
    if need_archify:
        try:
            import tdq_archify
            if tdq_archify.check_master_status(cwd).get("status") != "current":
                return False
        except Exception:
            return False
    if need_budget:
        try:
            import tdq_finish
            if not tdq_finish._pre_qc_check_token_budget(cwd, []):
                return False
        except Exception:
            return False
    return need_archify or need_budget


def _append_scope_warnings(cwd: str, slug: str, warnings: list[dict[str, Any]]) -> None:
    if not warnings or not slug:
        return
    wpath = Path(cwd) / "docs" / "tdq" / "artifacts" / slug / "scope-warnings.jsonl"
    wpath.parent.mkdir(parents=True, exist_ok=True)
    with open(wpath, "a", encoding="utf-8", newline="\n") as fh:
        for item in warnings:
            fh.write(json.dumps(item, ensure_ascii=False, sort_keys=False) + "\n")


def _check_git_diff_scope_state(cwd: str, state: dict[str, Any]) -> None:
    """Reject undeclared product edits vs `nhanh_goc` and working tree; log Tier 2 warnings."""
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
    if allowed is None or (not allowed and effective_lane(state, warn=False) == "quick" and not lpath.is_file()):
        return
    phase = effective_phase(state, warn=False)
    changed = tdq_verify.collect_git_changed_paths(cwd, base_ref, head_ref="HEAD", include_working_tree=True)
    ssot_ok = _ssot_provenance_verified(cwd, changed)
    rep = tdq_verify.evaluate_git_diff_scope(
        cwd, base_ref, allowed, tdq_verify.extract_lech_scope_targets(state.get("lech_spec")),
        phase=phase, req_id=slug,
        hub_scope_targets=tdq_verify.extract_lech_hub_scope_targets(state.get("lech_spec")),
        qc_round_targets=_extract_qc_round_targets(cwd, state, slug, phase),
        ssot_verified=ssot_ok,
    )
    _append_scope_warnings(cwd, slug, rep["warnings"])
    hub_bad = rep["hub_backup_required"]
    if hub_bad:
        _refuse_set(
            f"Undeclared CORE_HUB_FILES changed outside Chạm: ({', '.join(hub_bad[:5])}). "  # i18n-allow
            f"Run: tdq state lech hub-backup --file {hub_bad[0]} --reason \"<reason>\""
        )
    bad = rep["blocking"]
    if bad:
        _refuse_set(
            f"Undeclared product file(s) changed outside Chạm:/Sinh ra: ({', '.join(bad[:5])}). "  # i18n-allow
            f"Run: tdq state lech add --kind scope --target {bad[0]} --ly-do \"<reason>\""
        )


def _nonempty_str(val: Any) -> str:
    return val.strip() if isinstance(val, str) and val.strip() else ""


def _entry_diff_issue(
    entry: dict[str, Any],
    rec: dict[str, Any],
    has_git: bool,
    cur_diff: str,
    snap: dict[str, Any] | None,
    cwd: str | None,
) -> tuple[str, str] | None:
    import tdq_verify

    eid = str(entry.get("id") or "?")
    is_cone = tdq_verify._entry_is_cone_eligible(entry)
    if not is_cone and "cone_diff_sha256" in rec:
        return eid, f"{eid} (cone_diff_sha256 forbidden on Q<n>)"
    if not (has_git or snap is not None):
        return None
    global_diff = str((snap or {}).get("global_diff_sha256") or cur_diff or "").strip()
    if not global_diff:
        return eid, f"{eid} (missing worktree diff snapshot)"
    if not is_cone:
        if _nonempty_str(rec.get("worktree_diff_sha256")) != global_diff:
            return eid, f"{eid} (stale worktree_diff_sha256)"
        return None
    if "cone_diff_sha256" in rec:
        root = cwd or "."
        cone_src = snap if snap is not None else tdq_verify.capture_worktree_diff_snapshot(root)
        expected_cone = tdq_verify.compute_cone_diff_sha256(root, entry.get("allowed_files") or [], cone_src, related_tests=entry.get("related_tests") or ())
        if not expected_cone or _nonempty_str(rec.get("cone_diff_sha256")) != expected_cone:
            return eid, f"{eid} (stale cone_diff_sha256)"
        return None
    if "worktree_diff_sha256" in rec:
        if _nonempty_str(rec.get("worktree_diff_sha256")) != global_diff:
            return eid, f"{eid} (stale worktree_diff_sha256)"
        return None
    return eid, f"{eid} (missing diff sha256)"


def _entry_receipt_issue(
    entry: Any,
    has_git: bool,
    cur_head: str,
    cur_diff: str,
    snap: dict[str, Any] | None = None,
    cwd: str | None = None,
) -> tuple[str, str] | None:
    """Return (entry_id, label) when receipt is missing, failed, or stale."""
    if not isinstance(entry, dict):
        return "?", "corrupt entry"
    eid = str(entry.get("id") or "?")
    rec = entry.get("receipt")
    if not isinstance(rec, dict) or rec.get("exit") != 0 or not _nonempty_str(rec.get("output_sha256")):
        return eid, eid
    rec_head = _nonempty_str(rec.get("git_head"))
    if has_git and cur_head:
        if rec_head != cur_head:
            return eid, f"{eid} (stale git_head)"
    elif rec_head:
        return eid, f"{eid} (stale git_head)"
    return _entry_diff_issue(entry, rec, has_git, cur_diff, snap, cwd)


def _matching_waiver_item(state: dict[str, Any], eid: str) -> dict[str, Any] | None:
    for item in state.get("lech_spec") or ():
        if not isinstance(item, dict) or item.get("trang_thai") != "duyet":
            continue
        if item.get("waiver_kind") not in ("threshold_delta", "scope_filter"):
            continue
        le_id = _nonempty_str(item.get("ledger_entry_id"))
        if le_id == eid or (not le_id and item.get("kind") == "metric" and _nonempty_str(item.get("q")).upper() == eid.upper()):
            return item
    return None


def _waiver_ids_match(rec_wid: Any, wav_id: Any) -> bool:
    """Compare waiver IDs strictly using scalar (int|str) values."""
    if isinstance(rec_wid, bool) or isinstance(wav_id, bool):
        return False
    if not isinstance(rec_wid, (int, str)) or not isinstance(wav_id, (int, str)):
        return False
    r_s, w_s = str(rec_wid).strip(), str(wav_id).strip()
    return bool(r_s and w_s and r_s == w_s)


def _entry_waiver_receipt_valid(
    entry: Any,
    state: dict[str, Any],
    has_git: bool,
    cur_head: str,
    cur_diff: str,
    snap: dict[str, Any] | None,
    cwd: str,
) -> bool:
    import hashlib

    if not isinstance(entry, dict):
        return False
    eid = str(entry.get("id") or "")
    waiver = _matching_waiver_item(state, eid)
    if waiver is None:
        return False
    fcmd = _nonempty_str(entry.get("fallback_cmd"))
    fsha = _nonempty_str(entry.get("fallback_cmd_sha256"))
    if not fcmd or hashlib.sha256(fcmd.encode("utf-8")).hexdigest() != fsha:
        return False
    rec = entry.get("fallback_receipt")
    if not isinstance(rec, dict) or rec.get("exit") != 0 or not _nonempty_str(rec.get("output_sha256")):
        return False
    if _nonempty_str(rec.get("cmd_sha256")) != fsha or not _waiver_ids_match(rec.get("waiver_id"), waiver.get("id")):
        return False
    rec_head = _nonempty_str(rec.get("git_head"))
    if has_git and cur_head:
        if rec_head != cur_head:
            return False
    elif rec_head:
        return False
    return _entry_diff_issue(entry, rec, has_git, cur_diff, snap, cwd) is None


def _check_report_ledger_gate(cwd: str, state: dict[str, Any]) -> None:
    """Require all spec-ledger entries verified via primary receipt or 4-guard waiver fallback_receipt."""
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
    has_git = os.path.exists(os.path.join(cwd, ".git"))
    snap = tdq_verify.capture_worktree_diff_snapshot(cwd) if has_git else None
    if has_git and snap is None:
        _refuse_set(
            "Cannot enter phase=report: failed to compute git worktree diff snapshot (fail-closed SPE-6)."
        )
    cur_head = str(snap["git_head"]) if snap is not None else ""
    cur_diff = str(snap["global_diff_sha256"]) if snap is not None else ""
    issues = [
        res
        for entry, res in (
            (e, _entry_receipt_issue(e, has_git, cur_head, cur_diff, snap=snap, cwd=cwd))
            for e in (ledger.get("entries") or [])
        )
        if res is not None and not _entry_waiver_receipt_valid(entry, state, has_git, cur_head, cur_diff, snap, cwd)
    ]
    if issues:
        labels = ", ".join(lbl for _, lbl in issues)
        _refuse_set(f"Cannot enter phase=report: unverified spec-ledger entry/entries: {labels}. Run: tdq verify {issues[0][0]}")


def _check_qc_phase_gate(cwd: str, state: dict[str, Any], has_active: bool, work_kind: str) -> None:
    _chan_worktree_con_mo(cwd, state)
    if has_active and work_kind != "investigate":
        if not (state.get("plan_approved") or state.get("quick_approved")):
            _refuse_set("Cannot enter phase=qc on build request: plan_approved or quick_approved is required.")
        open_tasks = _plan_open_task_count(cwd, state)
        if open_tasks > 0:
            _refuse_set(f"Cannot enter phase=qc: {open_tasks} open task(s) remain in plan_file.")
        _check_git_diff_scope_state(cwd, state)


def _check_report_phase_gate(cwd: str, state: dict[str, Any], has_active: bool, work_kind: str) -> None:
    if has_active:
        if work_kind != "investigate" and not (state.get("plan_approved") or state.get("quick_approved")):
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


def _check_phase_execution_gates(cwd: str, state: dict[str, Any], value: str) -> None:
    """Enforce plan/quick approval, open task, QC report, ledger, git diff, and eval gates."""
    has_active = bool(state.get("active_request"))
    work_kind = work_kind_hieu_luc(state, warn=False)
    exec_ok = bool(state.get("plan_approved") or state.get("quick_approved"))
    if value == "implement":
        if has_active and not exec_ok:
            msg = (
                "Cannot enter phase=implement without approved plan/quick (`approve plan` or `approve quick`); "
                "investigate workflows can move directly from analyze to phase=qc."
                if work_kind == "investigate"
                else "Cannot enter phase=implement: plan_approved or quick_approved is required (`approve plan` or `approve quick`)."
            )
            _refuse_set(msg)
        if has_active and state.get("plan_approved") and effective_mode(state, warn=False) is None:
            _refuse_set("Cannot enter phase=implement: implement_mode must be set (`approve plan --mode <main|subagent|codex>`).")
        _chan_eval_plan_chua_co(cwd, state)
    elif value == "qc":
        _check_qc_phase_gate(cwd, state, has_active, work_kind)
    elif value == "report":
        _check_report_phase_gate(cwd, state, has_active, work_kind)
