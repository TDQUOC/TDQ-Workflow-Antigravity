#!/usr/bin/env python3
"""Lifecycle subcommands (`init`, `set`, `approve`, `reopen-spec`, `pause`, `lech`, etc.)."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import tdq_rust_cli
import tdq_ten_lenh
from tdq_state_gates import (
    _archify_gate,
    _chan_brief_interview_gate,
    _chan_spec_chua_duyet,
    _check_brief_exists_for_set,
    _check_phase_execution_gates,
    _compute_preapprove_fields,
    _doc_target_sha256,
    _file_changed_since_approval,
    _kiem_r15_plan,
    _normalize_no_ask_reason,
    _preapprove_changed_on_reapprove,
    _r14_gate,
    _r15_gate_approve,
    _reset_analyze_chat_turns,
    _resolve_approve_mode,
    _sdd2_approve_plan_gate,
    _sdd2_approve_spec_lint_gate,
    canonical_plan_sha256,
)
from tdq_state_io import (
    APPROVE_TARGETS,
    BY_MAX,
    DEFAULT_DOC_LANG,
    LOI_SO_DO_DA_GO,
    MUC_QC_MAC_DINH,
    PHASE_DA_GO,
    STATE_REL,
    SLUG_FORMULA,
    USAGE,
    VALID_LANES,
    VALID_MODES,
    VALID_PHASES,
    WORK_KIND_ALIASES,
    WORK_KIND_MAC_DINH,
    _dong_so_request_cu,
    _fail,
    _info,
    _normalize_secondary_lenses,
    _opt_trimmed_str,
    _refuse_gate,
    _refuse_set,
    _warn,
    default_state,
    effective_lane,
    effective_mode,
    effective_phase,
    find_shadow_states,
    ghi_moc_phase,
    load,
    muc_qc_hieu_luc,
    normalize_doc_lang,
    normalize_lane,
    normalize_mode,
    normalize_muc_gat,
    normalize_muc_qc,
    normalize_work_kind,
    now_iso,
    parse_slug,
    reset_p0_breaker,
    resolve_project_dir,
    save,
    work_kind_hieu_luc,
)
from tdq_state_render import (
    _domain_requires_escalation,
    _memory_digest_for_state,
    _two_hat_banner,
    lech_cho,
    lenh_cho_project,
    liet_ke_modes,
    render_next,
    render_phases_md,
)

DONE_PHASES = {"idle", "report"}
_LOCKED_WORK_KIND_PHASES = ("spec", "plan", "mode", "implement", "qc", "report")
_QC_RANK = {"off": 0, "lite": 1, "full": 2, "ultra": 3}
_SELF_HEAD_REF_RE = re.compile(r"^(?:head|@)(?:[~^]0+|@?\{0+\}|\^\{\})*$", re.IGNORECASE)

LOAI_DUNG = {
    "mat-truy-cap": "lost access/network/permission, or a broken tool or machine, with no workaround the agent may pick",
    "pha-huy": "destructive or hard-to-undo work beyond a commit (data deletion, DB schema, public API contract, push/publish)",
    "dau-vao-user": "an input only the user holds (secret, account, payment, adding/dropping a spec §2 output)",
    "tran-qc": "the QC fix loop hit its 3-round cap",
}
LECH_KHONG_DUNG = "An unreachable spec threshold is not a stop: record it with `lech add` and carry on."

LECH_TRUONG = (("--q", "q"), ("--nguong", "nguong"), ("--do", "do"), ("--chon", "chon"), ("--ly-do", "ly_do"))
LECH_QUYET = ("duyet", "bac")
LECH_KINDS = ("metric", "scope", "behavior", "hub_scope")

READ_ONLY_CLI_CMDS = frozenset({"get", "next", "modes", "phases-doc"})
WRITABLE_VIA_SET = frozenset({
    "lane", "doc_lang", "muc_gat", "muc_qc", "work_kind", "domain_id",
    "active_persona", "secondary_lenses", "downgrade_locked", "phase",
    "brief_file", "spec_file", "plan_file", "implement_mode", "nhanh_goc",
    "nhanh_request", "loai_request", "diagrams", "eval_plan_file",
})


def _parse_value(raw: str) -> Any:
    lowered = raw.lower()
    if lowered == "null":
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return raw


def _unfinished(state: dict[str, Any]) -> bool:
    """Return True when a request has not reached terminal phase or still holds approvals."""
    if state.get("phase") not in DONE_PHASES:
        return True
    return any(state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved"))


def _pop_json_flag(argv: list[str]) -> tuple[list[str], bool]:
    rest = [a for a in argv if a != "--json"]
    return rest, len(rest) != len(argv)


def _pop_bo_qua_lsp(argv: list[str]) -> tuple[list[str], str | None]:
    if "--bo-qua-lsp" not in argv:
        return argv, None
    i = argv.index("--bo-qua-lsp")
    ly_do = argv[i + 1].strip() if i + 1 < len(argv) else ""
    if not ly_do or ly_do.startswith("--"):
        _fail('--bo-qua-lsp needs a reason: --bo-qua-lsp "<why this request runs without proven LSP>"')
    return argv[:i] + argv[i + 2:], ly_do


def _pop_lang_flag(argv: list[str]) -> tuple[list[str], str]:
    rest, doc_lang, i = [], DEFAULT_DOC_LANG, 0
    while i < len(argv):
        if argv[i] == "--lang":
            if i + 1 >= len(argv):
                _fail("Missing the language code after --lang (example: --lang en).")
            ma = normalize_doc_lang(argv[i + 1])
            if ma is None:
                _fail(f"Invalid language code: {argv[i + 1]} (expected the shape vi|en|ja|pt-br).")
            doc_lang = ma
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    return rest, doc_lang


def _pop_kind_flag(argv: list[str]) -> tuple[list[str], str, bool]:
    rest, work_kind, explicit, i = [], WORK_KIND_MAC_DINH, False, 0
    while i < len(argv):
        if argv[i] == "--kind":
            if i + 1 >= len(argv):
                _fail("Missing work kind after --kind (expected build|investigate).")
            raw_kind = argv[i + 1]
            cleaned = " ".join(raw_kind.strip().lower().split()) if isinstance(raw_kind, str) else ""
            if cleaned not in WORK_KIND_ALIASES:
                _fail(f"Invalid --kind: {raw_kind!r} (expected build|investigate).")
            work_kind, explicit = WORK_KIND_ALIASES[cleaned], True
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    return rest, work_kind, explicit


def _pop_value_flag(argv: list[str], flag: str) -> tuple[list[str], str | None]:
    rest, found, i = [], None, 0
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


def _flag_pairs(rest: list[str], allowed: set[str] | tuple[str, ...], cmd: str, hint: str = "") -> dict[str, str]:
    """Parse `--flag value` pairs; fail with syntax error on unknown flag or missing value."""
    out: dict[str, str] = {}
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


def _echo_state(cmd: str, state: dict[str, Any], want_json: bool, cwd: str | None = None) -> None:
    if want_json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return
    base = f"✅ {cmd}: request={state.get('active_request')} lane={state.get('lane')} phase={state.get('phase')}"
    if state.get("active_request"):
        root = cwd or resolve_project_dir(os.getcwd())
        base += f" · {_two_hat_banner(root, state)}"
    print(base)


def _is_read_only_cli(argv: list[str]) -> bool:
    if not argv:
        return False
    if argv[0] in READ_ONLY_CLI_CMDS:
        return True
    if argv[0] == "lech":
        rest = [arg for arg in argv[1:] if arg != "--json"]
        return bool(rest) and rest[0] == "list"
    return False


def _cong_lsp(cwd: str, bo_qua: str | None, work_kind: str = "build") -> dict[str, Any] | None:
    """Enforce project LSP proof gate on `init`."""
    import lsp_module

    tdq_lsp_mod = getattr(lsp_module, "tdq_lsp", None)
    tat_truoc = getattr(tdq_lsp_mod, "_LOG_TAT", False) if tdq_lsp_mod is not None else False
    if tdq_lsp_mod is not None:
        tdq_lsp_mod._LOG_TAT = True
    try:
        ok, dong = lsp_module.cong_init(cwd)
    finally:
        if tdq_lsp_mod is not None:
            tdq_lsp_mod._LOG_TAT = tat_truoc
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
          'Quyền tự quyết LSP: Agent tự động áp dụng --bo-qua-lsp "<lý do rõ ràng>" '  # i18n-allow
          "cho docs/research/cài MCP hoặc kịch bản tham chiếu nội tệp mà không dừng hỏi người dùng.",
        cwd,
    ))


def _higher_muc_qc(cur_qc: str, cand_qc: Any) -> str:
    if not isinstance(cand_qc, str) or cand_qc not in _QC_RANK:
        return cur_qc
    return cand_qc if _QC_RANK[cand_qc] > _QC_RANK.get(cur_qc, 2) else cur_qc


def _resolve_init_domain_and_persona(
    cwd: str, work_kind: str, kind_explicit: bool, domain_raw: str | None, persona_raw: str | None
) -> tuple[str, str | None, str | None, str | None, str]:
    muc_qc, domain_id, domain_source = MUC_QC_MAC_DINH, None, None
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
        domain_id, domain_source = canon, "explicit_user"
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


def _parse_init_cli_args(argv: list[str]) -> dict[str, Any]:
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
        _fail(f"Slug missing the hour and minute: {slug}. Formula: {SLUG_FORMULA} (example {phan_tich[0]}-{datetime.now().strftime('%H%M')}-{phan_tich[2]})")
    lane = None
    if len(argv) > 2:
        lane = normalize_lane(argv[2])
        if lane is None:
            _fail("Invalid lane. Accepts: nhanh|express|quick (express mode) · chuyen-sau|deep|full (deep mode).")  # i18n-allow
    return {
        "want_json": want_json, "doc_lang": doc_lang, "work_kind": work_kind,
        "kind_explicit": kind_explicit, "domain_raw": domain_raw, "persona_raw": persona_raw,
        "init_phase": init_phase, "bo_qua_lsp": bo_qua_lsp, "slug": slug, "lane": lane,
    }


def _cli_init(cwd: str, argv: list[str]) -> None:
    """Execute `init` subcommand with --domain, --persona, and --phase flags."""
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
    state.update({
        "active_request": opts["slug"], "previous_request": old_slug,
        "started_at": now_iso(), "phase": opts["init_phase"],
        "lane": opts["lane"], "work_kind": work_kind,
        "domain_id": dom_id, "domain_source": dom_src,
        "active_persona": persona, "muc_qc": muc_qc,
        "doc_lang": opts["doc_lang"], "lsp_bo_qua": lsp_bo_qua,
    })
    ghi_moc_phase(state, state["phase"], state["started_at"])
    if old_slug and old_slug != opts["slug"] and _unfinished(old):
        _warn(f"Overwriting request '{old_slug}' (lane {old.get('lane')}, phase {old.get('phase')}) — every approval state of that request is erased.")
    if persona:
        _append_persona_history(state, persona, "init", at_ts=state["started_at"])
    save(cwd, state)
    _echo_state("init", state, opts["want_json"], cwd=cwd)
    if not opts["want_json"]:
        mem_line = _memory_digest_for_state(cwd, state)
        if mem_line:
            print(mem_line)


def _parse_exclude_op_csv(value: str, existing: list[str]) -> None:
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


def _apply_approve_value_flag(opts: dict[str, Any], flag: str, value: str) -> None:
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
        mode = normalize_mode(value)
        if mode is None:
            _fail("Invalid mode (" + " | ".join(VALID_MODES) + ").")
        opts["mode"] = mode
    else:
        opts["by"] = value[:BY_MAX]


def _consume_approve_flag(rest: list[str], i: int, opts: dict[str, Any], value_flags: tuple[str, ...]) -> int:
    flag = rest[i]
    if flag == "--no-qc":
        _fail("Flag --no-qc was removed on 2026-09-23 — the QC level is a state key now: "
              "run `python3 scripts/tdq_state.py set muc_qc=off` instead (levels: lite|full|ultra|off).")
    if flag in value_flags:
        if i + 1 >= len(rest):
            _fail(f"Missing value for {flag}")
        _apply_approve_value_flag(opts, flag, rest[i + 1])
        return i + 2
    if flag == "--strict":
        opts["strict"] = True
    elif flag == "--legacy":
        opts["legacy"] = True
    elif flag == "--no-preapprove":
        opts["no_preapprove"] = True
    elif opts["mode"] is None and normalize_mode(flag):
        opts["mode"] = normalize_mode(flag)
    else:
        _fail(f"Invalid argument: {flag}")
    return i + 1


def _parse_approve_args(rest: list[str]) -> tuple[Any, ...]:
    if not rest:
        _fail("Missing approval target (spec|plan|quick).")
    if rest[0] == "diagram":
        _fail(LOI_SO_DO_DA_GO)
    target = "quick" if rest[0] not in APPROVE_TARGETS and normalize_lane(rest[0]) == "quick" else rest[0]
    if target not in APPROVE_TARGETS:
        _fail(f"Invalid approval target: {target} (spec|plan|quick, aliases of quick: nhanh|express)")  # i18n-allow
    opts: dict[str, Any] = {
        "mode": None, "by": None, "bo_qua_do": None, "bo_qua_archify": None, "no_ask_reason": None,
        "expected_sha": None, "strict": False, "legacy": False, "exclude_ops": [], "no_preapprove": False,
    }
    value_flags = ("--mode", "--by", "--bo-qua-do", "--bo-qua-archify", "--no-ask-reason", "--expected-sha", "--exclude-op")
    i = 1
    while i < len(rest):
        i = _consume_approve_flag(rest, i, opts, value_flags)
    if opts["strict"] and opts["legacy"]:
        _fail("Cannot combine --strict and --legacy.")
    return (
        target, opts["mode"], opts["by"], opts["bo_qua_do"], opts["bo_qua_archify"],
        opts["expected_sha"], opts["strict"], opts["legacy"], opts["exclude_ops"],
        opts["no_preapprove"], opts["no_ask_reason"],
    )


def _handle_already_approved(
    cwd: str, state: dict[str, Any], stamp: str | None, target: str,
    mode: str | None, exclude_ops: list[str], no_preapprove: bool,
) -> bool:
    if not (
        state.get(f"{target}_approved")
        and not _file_changed_since_approval(cwd, state, target)
        and not _preapprove_changed_on_reapprove(cwd, state, target, exclude_ops, no_preapprove)
    ):
        return False
    at_mode_gate = target == "plan" and effective_phase(state, warn=False) == "mode"
    eff_mode = mode or (effective_mode(state, warn=False) if at_mode_gate else None)
    if at_mode_gate and eff_mode:
        state["implement_mode"] = eff_mode
        state["phase"] = "implement"
        state["implement_pause"] = None
        ghi_moc_phase(state, "implement")
        save(cwd, state, expect_updated_at=stamp)
        print(f"✅ plan mode selected: {eff_mode}, moving to phase=implement.")
        return True
    print(f"ℹ️ {target} was already approved at {state.get(f'{target}_approved_at')} — not recorded again, move on.")
    if mode and state.get("implement_mode") != mode:
        state["implement_mode"] = mode
        save(cwd, state, expect_updated_at=stamp)
        print(f"ℹ️ implement_mode updated to {mode}.")
    return True


def _emit_precondition_outcome(
    strict: bool, target: str, lane: str | None, rel: str | None,
    has_active: bool, lane_ok: bool, order_ok: bool, file_reg: bool, file_ok: bool,
) -> None:
    emit = _fail if strict else _warn
    sfx = " (--strict)." if strict else "."
    if not has_active:
        emit("No TDQ request is open — run init first (--strict)." if strict else "No TDQ request is open — recording anyway, but you should run init first.")
    if not lane_ok:
        emit(f"Approving {target} while the request sits in lane {lane}{sfx}")
    if not order_ok:
        emit(f"Approving the plan while no spec approval is recorded — check the order{sfx}")
    if not file_reg:
        emit(f"{target}_file is not registered in state — cannot compute the sha256{sfx}")
    elif not file_ok:
        emit(f"Cannot read {rel} — skipping the sha256{sfx}")


def _check_approve_preconditions(
    cwd: str, state: dict[str, Any], target: str, expected_sha: str | None, strict: bool, legacy: bool = False
) -> tuple[str | None, str | None, str | None, str]:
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


def _record_approval_fields(
    state: dict[str, Any], target: str, lane: str | None, rel: str | None,
    actual_sha: str | None, by: str | None, assurance: str, settled_mode: str | None,
    preapprove_fields: dict[str, Any] | None, ledger_sha: str | None = None,
) -> str:
    now = now_iso()
    old_desc = state.get(f"{target}_descriptor") or {}
    version = (old_desc.get("version") or 0) + 1 if isinstance(old_desc, dict) else 1
    desc: dict[str, Any] = {
        "target": target, "request": state.get("active_request"), "lane": lane,
        "file": rel, "sha256": actual_sha, "by": by, "at": now,
        "assurance": assurance, "version": version,
    }
    if preapprove_fields is not None:
        desc.update(preapprove_fields)
    if target == "plan":
        desc["canonical_hash_version"] = 2
        if ledger_sha:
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
    if state.get("phase") != "implement":
        state["implement_pause"] = None
    return now


def _cli_approve(cwd: str, rest: list[str]) -> None:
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
    lane, rel, actual_sha, assurance = _check_approve_preconditions(cwd, state, target, expected_sha, strict, legacy=legacy)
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


def _cli_reopen_spec(cwd: str, rest: list[str]) -> None:
    """Sanctioned `reopen-spec --by "<reason>"`: clear `spec_approved` and move to `phase=spec`."""
    rest, want_json = _pop_json_flag(list(rest))
    flags = _flag_pairs(rest, {"--by"}, "reopen-spec", hint=' Use: reopen-spec --by "<user reason>".')
    by = flags.get("--by", "").strip()
    if not by:
        _fail('reopen-spec requires non-empty --by "<the user\'s own words>".')
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")
    state["spec_approved"] = False
    state["plan_approved"] = False
    for key in (
        "spec_sha256", "spec_approved_at", "spec_approved_by", "spec_descriptor", "spec_bo_qua_do",
        "plan_sha256", "plan_approved_at", "plan_approved_by", "plan_descriptor",
        "implement_mode", "implement_pause",
    ):
        state[key] = None
    state["phase"] = "spec"
    ghi_moc_phase(state, "spec")
    save(cwd, state, expect_updated_at=stamp)
    _info(f"reopen-spec: slug={state.get('active_request')} by={by[:BY_MAX]!r}")
    _echo_state("reopen-spec", state, want_json, cwd=cwd)


def _effective_domain_for_transition(state: dict[str, Any], default_id: str) -> str | None:
    cur_domain = state.get("domain_id")
    if isinstance(cur_domain, str) and cur_domain.strip():
        return cur_domain.strip()
    if not state.get("active_request") or work_kind_hieu_luc(state, warn=False) != "build":
        return None
    phase = effective_phase(state, warn=False)
    approved = any(state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved"))
    return default_id if (phase in _LOCKED_WORK_KIND_PHASES or approved) else None


def _is_downgrade_locked(state: dict[str, Any]) -> bool:
    return state.get("downgrade_locked") is True or bool(state.get("escalated_from_investigate"))


def _validate_domain_id_set(cwd: str, state: dict[str, Any], raw_value: Any) -> str:
    if not isinstance(raw_value, str) or not raw_value.strip():
        _fail("Invalid domain_id: expected a non-empty domain pack identifier.")
    new_domain = raw_value.strip()
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    cur_domain = _effective_domain_for_transition(state, tdq_domains.DEFAULT_DOMAIN_ID)
    allowed, reason = tdq_domains.can_transition_domain(cur_domain, new_domain, packs, downgrade_locked=_is_downgrade_locked(state))
    if not allowed:
        _fail(reason)
    if new_domain != state.get("domain_id"):
        _info(f"domain_id: {state.get('domain_id') or 'none'} -> {new_domain}")
    return new_domain


def _validate_downgrade_locked_set(state: dict[str, Any], raw_value: Any) -> bool:
    if not isinstance(raw_value, bool):
        _fail("Invalid downgrade_locked (expected true|false).")
    if not raw_value and _is_downgrade_locked(state):
        _fail("Cannot clear downgrade_locked once zero-downgrade lock is active.")
    return raw_value


def _append_persona_history(state: dict[str, Any], persona: Any, source: str, at_ts: str | None = None) -> None:
    clean = _opt_trimmed_str(persona)
    if not clean:
        return
    hist = state.get("persona_history")
    hist = list(hist) if isinstance(hist, list) else []
    if hist and isinstance(hist[-1], dict) and hist[-1].get("persona") == clean:
        state["persona_history"] = hist
        return
    hist.append({"persona": clean, "at": at_ts or now_iso(), "source": source})
    state["persona_history"] = hist


def _validate_work_kind_set(state: dict[str, Any], raw_value: Any) -> str:
    new_kind = normalize_work_kind(raw_value)
    old_kind = work_kind_hieu_luc(state, warn=False)
    if new_kind == old_kind:
        return new_kind
    if new_kind == "investigate" and _is_downgrade_locked(state):
        _fail("Cannot downgrade work_kind to 'investigate' when zero-downgrade lock is active.")
    has_active = bool(state.get("active_request"))
    phase = effective_phase(state, warn=False)
    approved = any(state.get(k) for k in ("spec_approved", "plan_approved", "quick_approved"))
    if has_active and (phase in _LOCKED_WORK_KIND_PHASES or approved):
        if old_kind == "investigate" and new_kind == "build":
            _fail('Cannot switch work_kind from \'investigate\' to \'build\' via `set` mid-flight. Use: python3 scripts/tdq_state.py escalate-to-build --by "<user words>" [--inline-fix]')
        _fail("Cannot switch work_kind from 'build' to 'investigate' after spec/plan approval or past analyze.")
    _info(f"work_kind: {old_kind} -> {new_kind}")
    return new_kind


def _parse_escalate_args(rest: list[str]) -> tuple[str, bool, bool]:
    rest, want_json = _pop_json_flag(list(rest))
    by, inline_fix, i = "", False, 0
    usage = 'escalate-to-build --by "<user words>" [--inline-fix] [--json]'
    while i < len(rest):
        arg = rest[i]
        if arg == "--inline-fix":
            inline_fix = True
            i += 1
        elif arg == "--by":
            if i + 1 >= len(rest):
                _fail(f"escalate-to-build: missing value after --by. Use: {usage}")
            by = rest[i + 1].strip()
            i += 2
        else:
            _fail(f"escalate-to-build: unexpected argument {arg!r}. Use: {usage}")
    if not by:
        _fail(f'escalate-to-build requires --by "<the user\'s own words>". Use: {usage}')
    return by[:BY_MAX], inline_fix, want_json


def _escalate_preserve_lenses(cwd: str, state: dict[str, Any], prev_domain: Any, at_ts: str) -> None:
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
    state["secondary_lenses"] = _normalize_secondary_lenses(lenses, cwd=cwd)


def _escalate_reset_for_replan(state: dict[str, Any]) -> None:
    lane = effective_lane(state, warn=False)
    cur_phase = effective_phase(state, warn=False)
    if lane == "full":
        if state.get("plan_approved"):
            state["plan_approved"] = False
        if cur_phase in ("mode", "implement", "qc"):
            state["phase"] = "plan"
            state["implement_pause"] = None
            ghi_moc_phase(state, "plan")
    elif lane == "quick":
        if state.get("quick_approved"):
            state["quick_approved"] = False
        if cur_phase in ("mode", "implement", "qc"):
            state["phase"] = "analyze"
            state["implement_pause"] = None
            ghi_moc_phase(state, "analyze")


def _read_existing_ledger_sha(lpath: Any, tdq_verify: Any) -> str | None:
    if not lpath.is_file():
        return None
    try:
        return tdq_verify.compute_spec_ledger_core_sha256(json.loads(lpath.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def _ensure_inline_fix_ledger_sha(cwd: str, state: dict[str, Any]) -> None:
    """Populate `plan_descriptor.spec_ledger_sha256` on `--inline-fix` so report gate never deadlocks."""
    if not state.get("plan_approved"):
        return
    desc = state.get("plan_descriptor") if isinstance(state.get("plan_descriptor"), dict) else {}
    if isinstance(desc.get("spec_ledger_sha256"), str) and desc["spec_ledger_sha256"].strip():
        return
    slug = str(state.get("active_request") or "").strip()
    if not slug:
        return
    import tdq_verify

    core_sha = _read_existing_ledger_sha(tdq_verify.spec_ledger_path(cwd, slug), tdq_verify)
    if core_sha is None:
        plan_rel = str(state.get("plan_file") or f"docs/tdq/plan/{slug}.md").strip()
        safe_rel = tdq_verify.resolve_rel_within_workspace(plan_rel, cwd)
        full_p = os.path.join(cwd, safe_rel) if safe_rel else ""
        if safe_rel and os.path.isfile(full_p):
            plan_sha = str(state.get("plan_sha256") or canonical_plan_sha256(full_p))
            state["plan_sha256"] = plan_sha
            _, core_sha = tdq_verify.mint_spec_ledger(cwd, slug, safe_rel, plan_sha)
    if core_sha:
        new_desc = dict(desc)
        new_desc["spec_ledger_sha256"] = core_sha
        new_desc["canonical_hash_version"] = 2
        state["plan_descriptor"] = new_desc


def _cli_escalate_to_build(cwd: str, rest: list[str]) -> None:
    """Upgrade an active investigate or non-code domain request to `build`."""
    by, inline_fix, want_json = _parse_escalate_args(rest)
    state = load(cwd)
    if not state or not state.get("active_request"):
        _fail("No active TDQ request — run init first before escalate-to-build.")
    if inline_fix and effective_phase(state, warn=False) not in ("implement", "qc"):
        _fail("escalate-to-build --inline-fix is only allowed when phase is implement or qc.")
    stamp = state.get("updated_at")
    cu = work_kind_hieu_luc(state, warn=False)
    if cu == "build" and not _domain_requires_escalation(cwd, state):
        _warn("Request is already work_kind='build' — no escalation applied.")
        _echo_state("escalate-to-build", state, want_json, cwd=cwd)
        return
    esc_ts = now_iso()
    _escalate_preserve_lenses(cwd, state, state.get("domain_id"), esc_ts)
    state["work_kind"], state["domain_id"], state["downgrade_locked"] = "build", "code-build", True
    state["escalated_from_investigate"] = {"by": by, "at": esc_ts, "inline_fix": inline_fix}
    if inline_fix:
        _ensure_inline_fix_ledger_sha(cwd, state)
    else:
        _escalate_reset_for_replan(state)
    save(cwd, state, expect_updated_at=stamp)
    _info(f"escalate-to-build: {cu} -> build (inline_fix={inline_fix}, lane={effective_lane(state, warn=False)})")
    _echo_state("escalate-to-build", state, want_json, cwd=cwd)


def _loai_dung_help() -> str:
    lines = [f"  {k} — {v}" for k, v in LOAI_DUNG.items()]
    return "\n".join(["Allowed --loai kinds:"] + lines + [LECH_KHONG_DUNG])


def _cli_implement_pause(cwd: str, cmd: str, rest: list[str]) -> None:
    """Declare a pause (`pause --loai ... --ly-do ...`) or clear it (`resume`)."""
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
    flags = _flag_pairs(rest, ("--loai", "--ly-do"), "pause", hint=f" Use: {usage}.\n{_loai_dung_help()}")
    kind, reason = flags.get("--loai", ""), flags.get("--ly-do", "")
    if not kind:
        _fail(f"pause needs a kind: {usage}.\n{_loai_dung_help()}")
    if kind not in LOAI_DUNG:
        _fail(f"pause: {kind!r} is not a legal stop kind.\n{_loai_dung_help()}")
    if not reason:
        _fail(f"pause needs a reason: {usage}.")
    state["implement_pause"] = {"loai": kind, "ly_do": reason[:400], "at": now_iso(), "by": "claude"}
    save(cwd, state, expect_updated_at=stamp)
    _info(f"implement pause declared [{kind}]: {reason[:120]}")
    _echo_state("pause", state, want_json)


def _apply_waiver_fields(item: dict[str, Any], flags: dict[str, str], kind: str, q_val: str) -> None:
    raw_wk = (flags.get("--waiver-kind") or "").strip()
    if raw_wk:
        if raw_wk not in ("threshold_delta", "scope_filter", "hub_scope"):
            _fail(f"lech add: invalid --waiver-kind {raw_wk!r}.")
        item["waiver_kind"] = raw_wk
    else:
        item["waiver_kind"] = "scope_filter" if kind == "scope" else ("hub_scope" if kind == "hub_scope" else "threshold_delta")
    le = (flags.get("--ledger-id") or "").strip()
    if le:
        item["ledger_entry_id"] = le[:64]
    elif kind == "metric" and q_val:
        item["ledger_entry_id"] = q_val


def _build_lech_item(flags: dict[str, str], kind: str, raw_target: str) -> tuple[dict[str, Any], str]:
    import tdq_verify

    if kind == "metric":
        missing = [f for f, _ in LECH_TRUONG if not flags.get(f)]
        if missing:
            _fail(f"lech add is missing: {', '.join(missing)}.")
        if not re.fullmatch(r"Q\d+", flags["--q"]):
            _fail(f"lech add: --q must look like Q3, got {flags['--q']!r}.")
        out: dict[str, Any] = {key: flags[flag][:400] for flag, key in LECH_TRUONG}
        _apply_waiver_fields(out, flags, kind, flags["--q"])
        return out, raw_target
    if kind == "scope":
        try:
            norm_t = tdq_verify.validate_lech_scope_target(raw_target)
        except ValueError as exc:
            _fail(str(exc))
        if not flags.get("--ly-do"):
            _fail('lech add --kind scope requires --ly-do "<reason>".')
        out = {
            "q": (flags.get("--q") or "SCOPE")[:400],
            "nguong": (flags.get("--nguong") or "declared Chạm:")[:400],  # i18n-allow
            "do": (flags.get("--do") or norm_t)[:400],
            "chon": (flags.get("--chon") or norm_t)[:400],
            "ly_do": flags["--ly-do"][:400],
        }
        _apply_waiver_fields(out, flags, kind, "")
        return out, norm_t
    if not (raw_target or flags.get("--q")):
        _fail("lech add --kind behavior requires --target <M<k>|Q<n>|path> or --q.")
    if not flags.get("--ly-do"):
        _fail('lech add --kind behavior requires --ly-do "<reason>".')
    out = {
        "q": (flags.get("--q") or raw_target)[:400],
        "nguong": (flags.get("--nguong") or "approved spec")[:400],
        "do": (flags.get("--do") or raw_target)[:400],
        "chon": (flags.get("--chon") or flags["--ly-do"])[:400],
        "ly_do": flags["--ly-do"][:400],
    }
    _apply_waiver_fields(out, flags, kind, "")
    return out, raw_target


def _cli_lech_add(
    cwd: str, rest: list[str], state: dict[str, Any], items: list[dict[str, Any]], stamp: str | None, want_json: bool
) -> None:
    allowed_flags = {f for f, _ in LECH_TRUONG} | {"--kind", "--target", "--ledger-id", "--waiver-kind"}
    flags = _flag_pairs(rest, allowed_flags, "lech")
    kind = (flags.get("--kind") or "metric").strip().lower()
    if kind == "hub_scope":
        _fail('Use `tdq state lech hub-backup --file <rel_path> --reason "<why>"` instead of `lech add --kind hub_scope`.')
    if kind not in LECH_KINDS:
        _fail(f"lech add: invalid --kind {kind!r} (expected metric|scope|behavior).")
    item, target_val = _build_lech_item(flags, kind, (flags.get("--target") or "").strip())
    new_id = max((m["id"] for m in items if isinstance(m.get("id"), int) and not isinstance(m.get("id"), bool)), default=0) + 1
    item.update({"id": new_id, "kind": kind, "trang_thai": "cho", "at": now_iso(), "by": "claude"})
    if target_val:
        item["target"] = target_val[:400]
    items.append(item)
    state["lech_spec"] = items
    save(cwd, state, expect_updated_at=stamp)
    _info(f"spec deviation #{new_id} recorded on {item['q']}: pending user decision")
    print(json.dumps(item, ensure_ascii=False, indent=2) if want_json else f"✅ lech add: id={new_id} q={item['q']} trang_thai=cho")


def _git_hub_bytes(cwd: str, args: list[str], idx_path: Path | None = None) -> bytes:
    env = os.environ.copy()
    if idx_path is not None:
        env["GIT_INDEX_FILE"] = str(idx_path)
    proc = subprocess.run(["git", "-C", cwd, *args], stdin=subprocess.DEVNULL, capture_output=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip() or f"git {' '.join(args)} failed")
    return proc.stdout


def _verify_hub_git_preflight(cwd: str) -> str:
    try:
        gdir_s = _git_hub_bytes(cwd, ["rev-parse", "--git-dir"]).decode("utf-8").strip()
        gdir = Path(gdir_s) if os.path.isabs(gdir_s) else Path(cwd) / gdir_s
        for sent in ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
            if (gdir / sent).exists():
                _fail(f"hub-backup blocked during git operation ({sent} exists).")
        if _git_hub_bytes(cwd, ["ls-files", "--unmerged"]).strip():
            _fail("hub-backup blocked: unmerged index entries exist.")
        head = _git_hub_bytes(cwd, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"]).decode("utf-8").strip()
        _git_hub_bytes(cwd, ["rev-parse", "--verify", "--quiet", "HEAD^{tree}"])
        return head
    except RuntimeError as exc:
        _fail(f"hub-backup git preflight failed: {exc}")


def _detect_pre_edit_hub_mode(cwd: str, norm_rel: str, abs_t: Path) -> str:
    try:
        out = _git_hub_bytes(cwd, ["ls-files", "-s", "--", norm_rel]).decode("utf-8", "replace").split()
        if out and out[0] == "100755":
            return "100755"
    except RuntimeError:
        pass
    if os.name != "nt":
        try:
            if os.lstat(abs_t).st_mode & 0o111:
                return "100755"
        except OSError:
            pass
    return "100644"


def _plumb_isolated_hub_ref(cwd: str, slug: str, norm_rel: str, cur_head: str, new_id: int) -> tuple[bool, str | None, str | None, str]:
    tmp_dir = tempfile.mkdtemp(prefix="tdq_hub_idx_")
    if os.name != "nt":
        os.chmod(tmp_dir, 0o700)
    try:
        idx = Path(tmp_dir) / "hub.idx"
        _git_hub_bytes(cwd, ["read-tree", "HEAD"], idx)
        abs_t = Path(cwd) / norm_rel
        if abs_t.is_file():
            mode = _detect_pre_edit_hub_mode(cwd, norm_rel, abs_t)
            sha = _git_hub_bytes(cwd, ["hash-object", "-w", f"--path={norm_rel}", "--", str(abs_t)]).decode("utf-8").strip()
            _git_hub_bytes(cwd, ["update-index", "--add", "--cacheinfo", f"{mode},{sha},{norm_rel}"], idx)
            existed, blob, pmode = True, sha, mode
        elif abs_t.exists():
            _fail(f"hub-backup target is not a regular file: {norm_rel}")
        else:
            existed, blob, pmode = False, None, None
            try:
                lt = _git_hub_bytes(cwd, ["ls-tree", "HEAD", "--", norm_rel]).decode("utf-8").split()
                if len(lt) >= 3 and lt[1] == "blob":
                    existed, blob, pmode = True, lt[2], lt[0]
            except RuntimeError:
                pass
        tree = _git_hub_bytes(cwd, ["write-tree"], idx).decode("utf-8").strip()
        commit = _git_hub_bytes(cwd, ["commit-tree", tree, "-p", cur_head, "-m", f"tdq hub-backup: {new_id} {norm_rel}"]).decode("utf-8").strip()
        bref = f"refs/tdq-backups/{slug}/{new_id}"
        _git_hub_bytes(cwd, ["update-ref", bref, commit, ""])
        return existed, blob, pmode, bref
    except RuntimeError as exc:
        _fail(f"hub-backup plumbing failed: {exc}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _cli_lech_hub_backup(
    cwd: str, rest: list[str], state: dict[str, Any], items: list[dict[str, Any]], stamp: str | None, want_json: bool
) -> None:
    import tdq_verify

    flags = _flag_pairs(rest, {"--file", "--target", "--reason", "--ly-do", "--ledger-id"}, "lech")
    raw_file = (flags.get("--file") or flags.get("--target") or "").strip()
    reason = (flags.get("--reason") or flags.get("--ly-do") or "").strip()
    if not raw_file or not reason:
        _fail('lech hub-backup requires --file <rel_path> and --reason "<why>".')
    try:
        norm_rel = tdq_verify.resolve_scope_rel_strict(raw_file, cwd)
        tdq_verify._check_prefix_symlinks(cwd, norm_rel)
    except ValueError as exc:
        _fail(str(exc))
    if tdq_verify.is_secret_blocked_path(norm_rel):
        _fail(f"Secret path blocked from hub-backup: {norm_rel}")
    if not tdq_verify.is_core_hub_file(norm_rel):
        _fail(f"File `{norm_rel}` is not in CORE_HUB_FILES; use `lech add --kind scope`.")
    slug = str(state.get("active_request") or "").strip()
    if not slug:
        _fail("hub-backup requires an active_request slug.")
    folded = tdq_verify._fold_case(norm_rel)
    existing = next((m for m in items if m.get("kind") == "hub_scope" and m.get("trang_thai") == "cho" and m.get("backup_ref") and tdq_verify._fold_case(str(m.get("target") or "")) == folded), None)
    if existing is not None:
        print(json.dumps(existing, ensure_ascii=False, indent=2) if want_json else f"✅ lech hub-backup (existing): id={existing['id']} backup_ref={existing['backup_ref']}")
        return
    cur_head = _verify_hub_git_preflight(cwd)
    new_id = max((m["id"] for m in items if isinstance(m.get("id"), int) and not isinstance(m.get("id"), bool)), default=0) + 1
    existed, blob, mode, bref = _plumb_isolated_hub_ref(cwd, slug, norm_rel, cur_head, new_id)
    item: dict[str, Any] = {
        "id": new_id, "kind": "hub_scope", "trang_thai": "cho", "target": norm_rel, "ly_do": reason[:400],
        "q": "HUB", "nguong": "CORE_HUB_FILES", "do": norm_rel, "chon": bref, "existed_at_backup": existed,
        "pre_edit_blob_sha": blob, "pre_edit_mode": mode, "backup_ref": bref, "git_head": cur_head,
        "waiver_kind": "hub_scope", "at": now_iso(), "by": "claude",
    }
    if (flags.get("--ledger-id") or "").strip():
        item["ledger_entry_id"] = flags["--ledger-id"].strip()[:64]
    items.append(item)
    state["lech_spec"] = items
    save(cwd, state, expect_updated_at=stamp)
    print(json.dumps(item, ensure_ascii=False, indent=2) if want_json else f"✅ lech hub-backup: id={new_id} backup_ref={bref}")


def _sync_restored_git_exec_mode(cwd: str, target: str, pre_edit_mode: str) -> None:
    if os.name != "nt" or not (Path(cwd) / ".git").exists():
        return
    try:
        _git_hub_bytes(cwd, ["ls-files", "--error-unmatch", "--", target])
        chmod = "--chmod=+x" if pre_edit_mode == "100755" else "--chmod=-x"
        _git_hub_bytes(cwd, ["update-index", chmod, "--", target])
    except RuntimeError:
        pass


def _restore_backed_up_target_1file(cwd: str, item: dict[str, Any]) -> str:
    import tdq_verify

    try:
        target = tdq_verify.resolve_scope_rel_strict(str(item.get("target") or ""), cwd)
        tdq_verify._check_prefix_symlinks(cwd, target)
    except ValueError as exc:
        _fail(str(exc))
    abs_t = Path(cwd) / target
    if not item.get("existed_at_backup"):
        try:
            abs_t.unlink()
        except FileNotFoundError:
            pass
        return target
    bref, exp_sha = str(item.get("backup_ref") or ""), str(item.get("pre_edit_blob_sha") or "")
    try:
        _git_hub_bytes(cwd, ["rev-parse", "--verify", "--quiet", f"{bref}^{{tree}}"])
        lt = _git_hub_bytes(cwd, ["ls-tree", f"{bref}^{{tree}}", "--", target]).decode("utf-8").split()
        if len(lt) < 3 or lt[2] != exp_sha:
            _fail(f"Backup tree blob mismatch for {target} at {bref}")
        blob_bytes = _git_hub_bytes(cwd, ["cat-file", "blob", exp_sha])
    except RuntimeError as exc:
        _fail(f"Rollback failed: {exc}")
    abs_t.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = abs_t.with_name(f".tdq-restore-{os.getpid()}.tmp")
    tmp_p.write_bytes(blob_bytes)
    pre_mode = str(item.get("pre_edit_mode") or "100644")
    if os.name != "nt":
        os.chmod(tmp_p, 0o755 if pre_mode == "100755" else 0o644)
    os.replace(tmp_p, abs_t)
    _sync_restored_git_exec_mode(cwd, target, pre_mode)
    return target


def _invalidate_ledger_on_lech_bac(cwd: str, slug: str, target: str) -> None:
    import tdq_verify

    if not slug:
        return
    lp = tdq_verify.spec_ledger_path(cwd, slug)
    if not lp.is_file():
        return
    ledger = json.loads(lp.read_text(encoding="utf-8"))
    wipe_all = tdq_verify.is_core_hub_file(target)
    for e in ledger.get("entries") or ():
        if isinstance(e, dict) and (
            wipe_all
            or any(tdq_verify.scope_pattern_matches(p, target) for p in (e.get("allowed_files") or ()))
            or any(tdq_verify.scope_pattern_matches(p, target) for p in (e.get("related_tests") or ()))
        ):
            e["receipt"] = None
            e["fallback_receipt"] = None
    tdq_verify._atomic_write_json(lp, ledger)


def _cli_lech_list(rest: list[str], state: dict[str, Any], items: list[dict[str, Any]], want_json: bool) -> None:
    if rest:
        _fail("lech list takes no argument besides --json.")
    _info(f"spec deviation list: {len(items)} item(s), {len(lech_cho(state))} pending")
    if want_json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    elif not items:
        print("no spec deviation recorded")
    else:
        for m in items:
            print(f"#{m.get('id')} [{m.get('trang_thai')}] {m.get('q')}: threshold {m.get('nguong')!r}, measured {m.get('do')!r} -> chose {m.get('chon')!r} ({m.get('ly_do')})")


def _cli_lech_decide(
    cwd: str, sub: str, rest: list[str], state: dict[str, Any], items: list[dict[str, Any]], stamp: str | None, want_json: bool
) -> None:
    if not rest:
        _fail(f'lech {sub} needs an id: lech {sub} <id> --by "<user sentence>".')
    raw_id, tail = rest[0], rest[1:]
    by = _flag_pairs(tail, {"--by"}, "lech").get("--by")
    if not by:
        _fail(f'lech {sub} needs --by "<the user\'s own words>".')
    raw_clean = raw_id.strip()
    item = next(
        (
            m for m in items
            if isinstance(m.get("id"), (int, str))
            and not isinstance(m.get("id"), bool)
            and bool(raw_clean)
            and str(m.get("id")).strip() == raw_clean
        ),
        None,
    )
    if item is None:
        _fail(f"lech {sub}: no spec deviation with id {raw_id!r}.")
    before = item.get("trang_thai")
    if before != "cho":
        _info(f"note: deviation #{raw_id} was already decided ({before}); overriding.")
    if sub == "bac" and str(item.get("backup_ref") or "").strip():
        target = _restore_backed_up_target_1file(cwd, item)
        _invalidate_ledger_on_lech_bac(cwd, str(state.get("active_request") or "").strip(), target)
        if state.get("phase") in ("qc", "report"):
            state["phase"] = "implement"
            ghi_moc_phase(state, "implement")
    item.update({"trang_thai": sub, "quyet_at": now_iso(), "quyet_by": by[:400]})
    state["lech_spec"] = items
    save(cwd, state, expect_updated_at=stamp)
    _info(f"spec deviation #{raw_id} set to {item['trang_thai']}")
    print(json.dumps(item, ensure_ascii=False, indent=2) if want_json else f"✅ lech {sub}: id={raw_id} trang_thai={item['trang_thai']}")


def _cli_lech(cwd: str, rest: list[str]) -> None:
    rest, want_json = _pop_json_flag(list(rest))
    if not rest:
        _fail("lech needs a sub-command: add | list | duyet | bac | hub-backup.")
    sub, tail = rest[0], rest[1:]
    if sub not in ("add", "list", "hub-backup") and sub not in LECH_QUYET:
        _fail(f"lech: unknown sub-command {sub!r} (add | list | duyet | bac | hub-backup).")
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")
    items = [m for m in state.get("lech_spec") or [] if isinstance(m, dict)]
    if sub == "list":
        return _cli_lech_list(tail, state, items, want_json)
    if sub == "add":
        return _cli_lech_add(cwd, tail, state, items, stamp, want_json)
    if sub == "hub-backup":
        return _cli_lech_hub_backup(cwd, tail, state, items, stamp, want_json)
    return _cli_lech_decide(cwd, sub, tail, state, items, stamp, want_json)


def _check_post_approval_lock(state: dict[str, Any], key: str) -> None:
    if key == "spec_file" and state.get("spec_approved"):
        _refuse_set("Cannot change spec_file after spec_approved=true; re-open approval explicitly.")
    if key == "plan_file" and state.get("plan_approved"):
        _refuse_set("Cannot change plan_file after plan_approved=true; re-open approval explicitly.")
    approved_any = bool(state.get("spec_approved") or state.get("plan_approved") or state.get("quick_approved"))
    if key == "lane" and approved_any:
        _refuse_set("Cannot change lane after an approval has been recorded.")
    if key == "nhanh_goc" and approved_any and effective_phase(state, warn=False) != "idle":
        _refuse_set("Cannot change nhanh_goc after an approval has been recorded.")


def _validate_nhanh_goc_set(cwd: str, state: dict[str, Any], value: Any) -> str | None:
    import tdq_verify

    if value is None:
        if effective_phase(state, warn=False) == "idle" or not (state.get("active_request") or "").strip():
            return None
        _refuse_set("Cannot clear nhanh_goc=null while an active request is non-idle.")
    if not isinstance(value, str):
        _refuse_set("Invalid nhanh_goc: expected a git branch/commit ref string or null.")
    s = value.strip()
    if not s or s.lower() == "null" or s.startswith("-") or _SELF_HEAD_REF_RE.match(s):
        _refuse_set(f"Invalid nhanh_goc {s!r}: must be a concrete git ref (not empty, null, HEAD, or @).")
    if os.path.exists(os.path.join(cwd, ".git")) and not tdq_verify.is_valid_git_commit_ref(cwd, s):
        _refuse_set(f"Invalid nhanh_goc {s!r}: ref failed git rev-parse --verify --quiet <ref>^{{commit}}.")
    return s


def _is_protected_tdq_doc_rel(rel_low: str) -> bool:
    clean = rel_low.rstrip("/")
    protected = (
        "docs/tdq", "docs/tdq/state.json", "docs/tdq/state.md",
        "docs/tdq/mcp-policy.json", "docs/tdq/.tdq-runtime", "docs/tdq/memory",
    )
    return clean in protected or clean.startswith(("docs/tdq/.tdq-runtime/", "docs/tdq/memory/"))


def _validate_doc_path_set(cwd: str, state: dict[str, Any], key: str, value: Any) -> str | None:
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


def _validate_phase_set(
    cwd: str, state: dict[str, Any], value: Any, no_ask_reason: str | None, bo_qua_archify: str | None
) -> str:
    if value not in VALID_PHASES:
        if value in PHASE_DA_GO:
            _fail(f"Phase {value} was removed from the workflow on 2026-09-01 — use phase={PHASE_DA_GO[value]} instead.")
        _fail("Invalid phase (idle|analyze|spec|plan|mode|implement|qc|report).")
    if (
        value == "idle" and state.get("active_request")
        and effective_lane(state, warn=False) == "quick"
        and state.get("quick_approved") and effective_phase(state, warn=False) == "implement"
    ):
        _fail("Express must enter phase=report before closing to idle.")
    if value == "idle":
        pend = lech_cho(state)
        if pend:
            _refuse_set(f"Cannot enter phase=idle: {len(pend)} pending spec deviation(s) (`lech_spec` trang_thai='cho') must be resolved first.")
        from tdq_state_gates import _chan_report_thieu

        _chan_report_thieu(cwd, state, bo_qua_archify=bo_qua_archify)
    elif value == "spec":
        _chan_brief_interview_gate(cwd, state, "set phase=spec", no_ask_reason=no_ask_reason)
    elif value == "plan":
        _chan_spec_chua_duyet(state)
    elif value in ("implement", "qc", "report"):
        _check_phase_execution_gates(cwd, state, value)
    return str(value)


def _apply_set_lens_or_phase(
    cwd: str, state: dict[str, Any], key: str, value: Any,
    no_ask_reason: str | None = None, bo_qua_archify: str | None = None,
) -> Any:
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
        return _normalize_secondary_lenses(value, cwd=cwd)
    return _validate_phase_set(cwd, state, value, no_ask_reason, bo_qua_archify)


def _validate_implement_mode_set(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        _fail("Invalid mode (" + " | ".join(VALID_MODES) + ").")
    mode = normalize_mode(value)
    if mode is None:
        _fail("Invalid mode (" + " | ".join(VALID_MODES) + ").")
    return mode


def _apply_set_pair(
    cwd: str, state: dict[str, Any], pair: str,
    no_ask_reason: str | None = None, bo_qua_archify: str | None = None,
) -> None:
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
        value = normalize_doc_lang(value)
        if value is None:
            _fail("Invalid doc_lang: expected a language code such as vi|en|ja|pt-br.")
    elif key == "muc_gat":
        value = normalize_muc_gat(value)
    elif key == "work_kind":
        value = _validate_work_kind_set(state, value)
    elif key == "downgrade_locked":
        value = _validate_downgrade_locked_set(state, value)
    elif key == "muc_qc":
        value = _apply_muc_qc_set(state, value)
    elif key == "implement_mode":
        value = _validate_implement_mode_set(value)
    elif key in ("domain_id", "active_persona", "secondary_lenses", "phase"):
        value = _apply_set_lens_or_phase(cwd, state, key, value, no_ask_reason=no_ask_reason, bo_qua_archify=bo_qua_archify)
    elif key == "nhanh_goc":
        value = _validate_nhanh_goc_set(cwd, state, value)
    elif key in ("brief_file", "spec_file", "plan_file"):
        value = _validate_doc_path_set(cwd, state, key, value)
    _commit_set_value(state, key, value)


def _apply_muc_qc_set(state: dict[str, Any], value: Any) -> str:
    norm = normalize_muc_qc(value)
    cu = muc_qc_hieu_luc(state)
    if norm != cu:
        _info(f"muc_qc: {cu} → {norm} (QC depth for this request; the level table lives in skills/tdq-qc-report/references/qc.md)")
    return norm


def _commit_set_value(state: dict[str, Any], key: str, value: Any) -> None:
    state[key] = value
    if key == "phase":
        if value != "implement":
            state["implement_pause"] = None
        ghi_moc_phase(state, value)
    elif key == "implement_mode" and value and state.get("plan_approved") and effective_phase(state, warn=False) == "mode":
        state["phase"] = "implement"
        state["implement_pause"] = None
        ghi_moc_phase(state, "implement")


def _pop_bo_qua_archify_set(argv: list[str]) -> tuple[list[str], str | None]:
    out, reason, i = [], None, 0
    while i < len(argv):
        cur = argv[i]
        if cur == "--bo-qua-archify":
            if i + 1 >= len(argv):
                _fail("--bo-qua-archify needs a reason — an empty reason is refused.")
            if argv[i + 1] == "--ly-do":
                if i + 2 >= len(argv):
                    _fail("--bo-qua-archify --ly-do needs a reason — an empty reason is refused.")
                cand, step = argv[i + 2], 3
            else:
                cand, step = argv[i + 1], 2
            if not cand.strip() or cand.startswith("--"):
                _fail("--bo-qua-archify needs a reason — an empty reason is refused.")
            reason = cand.strip()
            i += step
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


def _order_set_pairs(pairs: list[str]) -> list[str]:
    modes = [p for p in pairs if p.startswith("implement_mode=")]
    rest = [p for p in pairs if not p.startswith("implement_mode=")]
    return modes + rest


def _cli_set(cwd: str, argv: list[str]) -> None:
    argv, want_json = _pop_json_flag(argv)
    argv, no_ask_raw = _pop_value_flag(argv, "--no-ask-reason")
    argv, bo_qua_archify = _pop_bo_qua_archify_set(argv)
    no_ask_reason = _normalize_no_ask_reason(no_ask_raw) if no_ask_raw is not None else None
    state = load(cwd)
    if state is None:
        _warn("No state yet — building the default state then applying the change. Run init first.")
        state = default_state()
    stamp = state.get("updated_at")
    prev_phase = effective_phase(state, warn=False)
    if len(argv) < 2:
        _fail("Missing the key=value pair.")
    if bo_qua_archify and "phase=idle" not in argv[1:]:
        _fail("--bo-qua-archify on `set` requires `phase=idle`.")
    for pair in _order_set_pairs(argv[1:]):
        _apply_set_pair(cwd, state, pair, no_ask_reason=no_ask_reason, bo_qua_archify=bo_qua_archify)
    save(cwd, state, expect_updated_at=stamp)
    if prev_phase in _LOCKED_WORK_KIND_PHASES and state.get("phase") == "analyze":
        _reset_analyze_chat_turns(cwd, str(state.get("active_request") or "").strip())
    _echo_state("set", state, want_json, cwd=cwd)


def _cli_eval_enable(cwd: str, rest: list[str]) -> None:
    flags = _flag_pairs(rest, {"--by"}, "eval-enable")
    by = flags.get("--by", "").strip()
    if not by:
        _fail('eval-enable needs --by "<the user\'s own words>"')
    state = load(cwd)
    if state is None:
        _fail("No state yet — run init first.")
    stamp = state.get("updated_at")
    state["eval_enabled"] = {"by": by[:200], "at": now_iso()}
    save(cwd, state, expect_updated_at=stamp)
    print(f"✅ eval-enable: by={state['eval_enabled']['by']!r}")


def _cli_reset_breaker(cwd: str, rest: list[str]) -> None:
    rest, want_json = _pop_json_flag(list(rest))
    if rest:
        _fail(f"reset-breaker: unexpected argument {rest[0]!r}.")
    p0_rt = reset_p0_breaker(cwd)
    _info("P0 circuit breaker reset (open=False, hard_stopped=False)")
    print(json.dumps(p0_rt, ensure_ascii=False, indent=2) if want_json else "✅ reset-breaker: open=False hard_stopped=False")


def _parse_hotfix_args(rest: list[str]) -> tuple[str, str, list[str], bool]:
    rest, want_json = _pop_json_flag(list(rest))
    tier, by, pos, i = "nho", "", [], 0
    while i < len(rest):
        if rest[i] == "--tier" and i + 1 < len(rest):
            tier, i = rest[i + 1].strip(), i + 2
        elif rest[i] == "--by" and i + 1 < len(rest):
            by, i = rest[i + 1].strip(), i + 2
        else:
            pos.append(rest[i])
            i += 1
    return tier, by, pos, want_json


def _cli_hotfix(cwd: str, rest: list[str]) -> None:
    tier, by, pos, want_json = _parse_hotfix_args(rest)
    state = load(cwd) or default_state()
    slug = pos[0] if pos else (state.get("active_request") or "")
    if not slug:
        _fail("hotfix requires a slug or an active_request.")
    if parse_slug(slug) is None:
        _fail(f"Malformed slug: {slug}. Formula: {SLUG_FORMULA}")
    stamp = state.get("updated_at")
    state.update({
        "active_request": slug, "lane": "quick", "loai_request": "hotfix",
        "quick_approved": True, "quick_approved_at": now_iso(),
        "quick_approved_by": (by or f"hotfix tier={tier}")[:BY_MAX],
        "implement_mode": state.get("implement_mode") or "main",
        "implement_pause": None, "phase": "implement",
        "started_at": state.get("started_at") or now_iso(),
    })
    ghi_moc_phase(state, "implement")
    save(cwd, state, expect_updated_at=stamp)
    _info(f"hotfix opened: slug={slug} tier={tier} phase=implement")
    _echo_state("hotfix", state, want_json)


def _cli_next(cwd: str, argv: list[str]) -> None:
    brief = "--brief" in argv[1:]
    for extra in argv[1:]:
        if extra != "--brief":
            _fail(f"Invalid argument: {extra}")
    print(lenh_cho_project(render_next(cwd, load(cwd), brief=brief), cwd))


def _cli_modes(cwd: str, argv: list[str]) -> None:
    extra = argv[1:]
    if extra not in ([], ["--json"]):
        _fail(f"Invalid argument: {' '.join(extra)}")
    rows = liet_ke_modes(cwd=cwd)
    if extra:
        print(json.dumps(rows, ensure_ascii=False))
        return
    for r in rows:
        dau = "o" if r["chon_duoc"] else "x"
        duoi = "" if r["chon_duoc"] else f" — {r['ly_do']}"
        print(f"[{dau}] {r['ma']} · {r['nhan']}{duoi}")


def _cli_get(cwd: str, argv: list[str]) -> None:
    state = load(cwd) or default_state()
    if len(argv) <= 1:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return
    key = argv[1]
    if key not in state:
        _warn(f"Key not in state: {key}")
        print("")
        return
    value = state.get(key)
    print("" if value is None else (json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value))


def _try_rust_state_dispatch(cmd: str, argv: list[str], cwd: str) -> bool:
    rust_mod = sys.modules.get("tdq_rust_cli") or tdq_rust_cli
    rust_cmds = {
        "next", "set", "init", "approve", "pause", "resume", "lech", "modes", "reset",
        "phases-doc", "escalate-to-build", "eval-enable", "hotfix", "reset-breaker", "reopen-spec",
    }
    if cmd == "get" or (cmd == "next" and "--brief" in argv[1:]):
        res = rust_mod.try_run_rust_cli(f"state-{cmd}", [*argv[1:], "--cwd", cwd], single_spawn=True)
    elif cmd in rust_cmds:
        rust_args = [cmd, *argv[1:]]
        if "--cwd" not in rust_args:
            rust_args.extend(["--cwd", cwd])
        res = rust_mod.try_run_rust_cli("state", rust_args, single_spawn=True)
    else:
        return False
    if res is None:
        return False
    if cmd == "reopen-spec" and res[0] == 2 and "Invalid command: reopen-spec" in res[2]:
        return False
    sys.stderr.write(res[2])
    sys.stdout.write(res[1])
    if res[0] != 0:
        sys.exit(res[0])
    return True


def _dispatch_state_cmd(cwd: str, cmd: str, argv: list[str]) -> None:
    if cmd == "next":
        return _cli_next(cwd, argv)
    if cmd == "modes":
        return _cli_modes(cwd, argv)
    if cmd == "phases-doc":
        if argv[1:] not in ([], ["--plugin-root"]):
            _fail(f"Invalid argument: {' '.join(argv[1:])}")
        print(render_phases_md(plugin_root=bool(argv[1:])), end="")
        return
    if cmd == "get":
        return _cli_get(cwd, argv)
    handlers = {
        "init": lambda: _cli_init(cwd, argv), "set": lambda: _cli_set(cwd, argv),
        "eval-enable": lambda: _cli_eval_enable(cwd, argv[1:]),
        "escalate-to-build": lambda: _cli_escalate_to_build(cwd, argv[1:]),
        "pause": lambda: _cli_implement_pause(cwd, cmd, argv[1:]),
        "resume": lambda: _cli_implement_pause(cwd, cmd, argv[1:]),
        "lech": lambda: _cli_lech(cwd, argv[1:]), "approve": lambda: _cli_approve(cwd, argv[1:]),
        "reopen-spec": lambda: _cli_reopen_spec(cwd, argv[1:]),
        "hotfix": lambda: _cli_hotfix(cwd, argv[1:]),
        "reset-breaker": lambda: _cli_reset_breaker(cwd, argv[1:]),
    }
    if cmd in handlers:
        return handlers[cmd]()
    if cmd == "diagram":
        _fail(LOI_SO_DO_DA_GO)
    if cmd == "reset":
        _, want_json = _pop_json_flag(argv)
        state = default_state()
        save(cwd, state)
        return _echo_state("reset", state, want_json)
    _fail(f"Invalid command: {cmd}")


def cli(argv: list[str]) -> None:
    """Main CLI entrypoint for `tdq_state.py`."""
    started_in = os.getcwd()
    env = os.environ.get("TDQ_PROJECT_DIR")
    cwd = resolve_project_dir(started_in)
    if not env and os.path.realpath(cwd) != os.path.realpath(started_in):
        _info(f"Project root: {cwd} (command ran from {started_in})")
    if not argv:
        _fail("Missing command.")
    ten_lenh_mod = sys.modules.get("tdq_ten_lenh") or tdq_ten_lenh
    bi_danh = ten_lenh_mod.giai_ten(argv[0], ten_lenh_mod.BANG_DOI_TEN["tdq_state.py"])
    if bi_danh is not None:
        argv = [bi_danh] + list(argv[1:])
    cmd = argv[0]
    if cmd in ("--help", "-h"):
        print(USAGE)
        return
    if not _is_read_only_cli(argv):
        for shadow in find_shadow_states(cwd):
            _warn(f"Stray state found: {shadow} — only {STATE_REL} at the project root counts, delete the stray file so no wrong approval state gets read.")
    if _try_rust_state_dispatch(cmd, argv, cwd):
        return
    _dispatch_state_cmd(cwd, cmd, argv)
