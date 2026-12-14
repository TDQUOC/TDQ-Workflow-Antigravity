#!/usr/bin/env python3
"""Entry point for TDQ skill and plugin evaluation (O2).

Sub-commands:
  plan   — validate or inspect an eval-plan JSON and compute experiment hash.
  check  — native preflight of host cells and evaluation gate without calling models.
  run    — execute balanced AB/BA trials via host adapters with quota and retry controls.
  report — offline aggregation per (host, model) cell with deterministic recommendations.

Zero model calls in plan, check, and report commands.
"""
from __future__ import annotations

import argparse
import builtins
import dis
import glob
import hashlib
import inspect
import json
import math
import marshal
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple, Union

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import utf8_io  # noqa: E402,F401
import tdq_eval_contract
import tdq_eval_hosts

SOUL_LINE = "Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md"


def _log(thong_diep: str, muc: str = "thong-tin", **fields: Any) -> None:
    tdq_eval_contract.log(thong_diep, muc=muc, **fields)


def _load_json(source: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    if isinstance(source, dict):
        return source
    path = Path(source).resolve(strict=True)
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def _write_json(data: Any, path: Union[str, Path]) -> None:
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)


def _mean(numbers: List[Optional[float]]) -> Optional[float]:
    valid = [n for n in numbers if n is not None]
    return (sum(valid) / len(valid)) if valid else None


def _variance(numbers: List[Optional[float]]) -> Optional[float]:
    valid = [n for n in numbers if n is not None]
    if len(valid) < 2:
        return 0.0 if valid else None
    avg = sum(valid) / len(valid)
    return sum((x - avg) ** 2 for x in valid) / len(valid)


# ------------------------------------------------------------------- plan
def plan_eval(
    plan_source: Union[str, Path, Dict[str, Any]],
    out_path: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """Validate eval-plan and compute deterministic experiment hash without model calls."""
    try:
        plan = _load_json(plan_source)
    except Exception as exc:
        return {"valid": False, "errors": [f"failed_to_load_plan: {exc}"], "experiment_hash": None}

    validation = tdq_eval_contract.validate_eval_plan(plan)
    if not validation["valid"]:
        return {"valid": False, "errors": validation["errors"], "experiment_hash": None}

    exp_hash = tdq_eval_contract.compute_experiment_hash(plan)
    plan_with_hash = dict(plan, experiment_hash=exp_hash)

    if out_path:
        _write_json(plan_with_hash, out_path)

    _log("plan validated", muc="thong-tin", experiment=exp_hash)
    return {
        "valid": True,
        "errors": [],
        "experiment_hash": exp_hash,
        "plan": plan_with_hash,
    }


def cmd_plan(args: argparse.Namespace) -> int:
    res = plan_eval(args.plan, out_path=args.out)
    output = {
        "valid": res["valid"],
        "experiment_hash": res.get("experiment_hash"),
        "errors": res.get("errors", []),
    }
    print(json.dumps(output, indent=2))
    return 0 if res["valid"] else 1


# ------------------------------------------------------------------- check
def _preflight_cell(host: Optional[str], profile: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not host:
        return {"ready": False, "reason": "missing_host"}
    if profile is not None:
        return tdq_eval_hosts.preflight_host(host, profile=profile)
    with tempfile.TemporaryDirectory(prefix="tdq-preflight-") as tmp_dir:
        iso_profile = tdq_eval_hosts.prepare_trial_environment(tmp_dir, host, "preflight")
        return tdq_eval_hosts.preflight_host(host, profile=iso_profile)


def check_eval(
    plan_source: Union[str, Path, Dict[str, Any]],
    stage: str = "pre_implement",
    profile: Optional[Dict[str, Any]] = None,
    actual_target_hashes: Optional[Dict[str, str]] = None,
    evidence_records: Optional[List[Dict[str, Any]]] = None,
    waiver: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Perform preflight checks on cells and verify eval gate without calling models."""
    try:
        plan = _load_json(plan_source)
    except Exception as exc:
        return {
            "ready": False,
            "gate": {"verdict": "FAIL", "reason": f"load_plan_failed: {exc}", "passed": False},
            "cells_preflight": {},
        }
    gate_res = tdq_eval_contract.check_eval_gate(
        plan, stage=stage, actual_target_hashes=actual_target_hashes,
        evidence_records=evidence_records, waiver=waiver,
    )
    cells_preflight: Dict[str, Any] = {}
    all_cells_ready = True
    for cell in (plan.get("cells", []) if isinstance(plan, dict) else []):
        host, model = cell.get("host"), cell.get("model")
        pf_res = _preflight_cell(host, profile)
        cells_preflight[f"{host}:{model}"] = pf_res
        if not pf_res.get("ready"):
            all_cells_ready = False
    ready = bool(gate_res.get("passed") or gate_res.get("verdict") == "WAIVED_USER") and all_cells_ready
    _log("check completed", muc="thong-tin", reason=gate_res.get("reason"))
    return {"ready": ready, "gate": gate_res, "cells_preflight": cells_preflight}


def check_host_preflight(
    host: str,
    model: Optional[str] = None,
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run native preflight for one host without plan or model calls."""
    pf_res = _preflight_cell(host, profile)
    canonical = tdq_eval_hosts.canonical_host_name(host) or host
    cell_key = f"{canonical}:{model}" if model else canonical
    _log("host check completed", muc="thong-tin", reason=pf_res.get("status", "unknown"))
    return {
        "ready": bool(pf_res.get("ready")),
        "host": canonical,
        "status": pf_res.get("status"),
        "version": pf_res.get("version"),
        "reason": pf_res.get("reason"),
        "paid_model_calls": pf_res.get("paid_model_calls", 0),
        "cells_preflight": {cell_key: pf_res},
    }


def cmd_check(args: argparse.Namespace) -> int:
    profile = _load_json(args.profile) if args.profile else None
    if getattr(args, "host", None) and not args.plan:
        res = check_host_preflight(args.host, model=getattr(args, "model", None), profile=profile)
        print(json.dumps(res, indent=2))
        return 0 if res["ready"] else 1
    if not args.plan:
        print(json.dumps({"ready": False, "reason": "missing_plan_or_host"}, indent=2))
        return 2
    actual_targets = _load_json(args.actual_targets) if getattr(args, "actual_targets", None) else None
    waiver = _load_json(args.waiver) if getattr(args, "waiver", None) else None
    evidence = None
    if getattr(args, "evidence_dir", None):
        evidence = [_load_json(f) for f in sorted(Path(args.evidence_dir).glob("trial_*.json"))]
    res = check_eval(
        args.plan, stage=args.stage, profile=profile,
        actual_target_hashes=actual_targets, evidence_records=evidence, waiver=waiver,
    )
    print(json.dumps(res, indent=2))
    return 0 if res["ready"] else 1


# ------------------------------------------------------------------- run
def _trial_identity(plan: Dict[str, Any], trial: Dict[str, Any], checks: Dict[str, Any]) -> Dict[str, Any]:
    manifest = dict(
        {k: trial[k] for k in tdq_eval_contract.CELL_FIELDS},
        base_commit=plan["base_identity"], candidate_commit=plan["candidate_identity"],
        corpus_version=plan["corpus_id"], scorer_version=plan["scorer_version"],
        rubric_version=plan["rubric_version"], evaluation_kind=plan["evaluation_kind"],
        check_set=list(checks.keys()),
    )
    return dict(
        trial, manifest=manifest,
        **{k: plan[k] for k in ("base_identity", "candidate_identity", "targets",
                               "dev_cases_sha256", "holdout_cases_sha256", "scorer_version",
                               "rubric_version", "evaluation_kind")},
    )


def _build_trial_record(
    plan: Dict[str, Any],
    trial: Dict[str, Any],
    trial_res: Dict[str, Any],
    raw_trace_sha: str,
) -> Dict[str, Any]:
    expected_trig = trial["case_id"] in plan["expected_triggers"]
    exec_status = trial_res.get("execution_status", "incomplete")
    outcome = trial_res.get("outcome") or {}
    score = outcome.get("score")
    passed = outcome.get("passed")
    checks = outcome.get("checks", {"rule_compliance": "unavailable"})
    outcome_sha = tdq_eval_contract._digest({
        "execution_status": exec_status, "score": score, "passed": passed, "checks": checks,
        "response_text": trial_res.get("response_text"),
    })
    expected_prov = "synthetic/offline" if plan["evaluation_kind"] == "mechanism" else "live"
    rec: Dict[str, Any] = dict(
        _trial_identity(plan, trial, checks),
        raw_trace_sha256=raw_trace_sha,
        outcome_sha256=outcome_sha,
        provenance=expected_prov,
        expected_trigger=expected_trig,
        observed_trigger=trial_res.get("observed_trigger", False),
        trigger_provenance=trial_res.get("trigger_provenance", "event:trial_run"),
        execution_status=exec_status,
        response_text=trial_res.get("response_text"),
        observed_model=trial_res.get("observed_model"),
        outcome_availability="available" if passed is not None and score is not None else "unavailable",
        outcome_reason=trial_res.get("outcome_reason", "missing_scorer"),
        passed=passed,
        score=score,
        checks=checks,
        tool_calls_count=trial_res.get("tool_calls_count", 0),
        model_calls_count=trial_res.get("model_calls_count", 0),
        retries_count=trial_res.get("retries_count", 0),
        user_interventions_count=trial_res.get("user_interventions_count", 0),
        tokens=trial_res.get("tokens", {
            "input_tokens": None,
            "output_tokens": None,
            "cache_read_tokens": None,
            "cache_write_tokens": None,
        }),
        total_cost_usd=trial_res.get("total_cost_usd"),
        billed_cost_usd=trial_res.get("billed_cost_usd"),
        wall_latency_seconds=trial_res.get("wall_latency_seconds"),
    )
    return rec


def _validate_scorer_dependencies(code, scorer) -> None:
    allowed = {"abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "len",
               "list", "max", "min", "range", "round", "set", "sorted", "str", "sum",
               "tuple", "zip", "AssertionError", "ValueError"}
    raw_builtins = getattr(scorer, "__builtins__", scorer.__globals__.get("__builtins__", {}))
    b_map = raw_builtins if isinstance(raw_builtins, dict) else vars(raw_builtins)
    for instruction in dis.get_instructions(code):
        if instruction.opname in {"IMPORT_NAME", "STORE_GLOBAL", "DELETE_GLOBAL"}:
            raise ValueError("unsupported_scorer_identity")
        if instruction.opname == "LOAD_GLOBAL":
            name = instruction.argval
            if (name not in allowed or name in scorer.__globals__
                    or b_map.get(name) is not getattr(builtins, name)):
                raise ValueError("unsupported_scorer_identity")
    for constant in code.co_consts:
        if inspect.iscode(constant):
            _validate_scorer_dependencies(constant, scorer)


def scorer_identity(scorer: Any, rubric_version: str) -> str:
    """Lock source, actual bytecode and rubric; code hashes are interpreter-local.

    Accept source-defined functions using inputs, locals and allowlisted unshadowed
    builtins only, including nested code. No global/nonlocal state or imports.
    """
    # ponytail: pure scorers only, add a dependency manifest when stateful scorers are needed.
    if (not inspect.isfunction(scorer) or scorer.__closure__ or scorer.__defaults__
            or scorer.__kwdefaults__ or hasattr(scorer, "__wrapped__")):
        raise ValueError("unsupported_scorer_identity")
    _validate_scorer_dependencies(scorer.__code__, scorer)
    try:
        source = inspect.getsource(scorer)
    except (OSError, TypeError) as exc:
        raise ValueError("unavailable_scorer_source") from exc
    return "sha256:" + tdq_eval_contract._digest({
        "module": scorer.__module__, "qualname": scorer.__qualname__,
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "code_sha256": hashlib.sha256(marshal.dumps(scorer.__code__)).hexdigest(),
        "rubric_version": rubric_version,
    })


def _validate_run_plan(plan: Dict[str, Any], scorer: Any) -> None:
    val = tdq_eval_contract.validate_eval_plan(plan)
    if not val["valid"]:
        raise ValueError(f"invalid plan: {'; '.join(val['errors'])}")
    if scorer is not None and scorer_identity(scorer, plan["rubric_version"]) != plan["scorer_version"]:
        raise ValueError("scorer_binding_mismatch")


def _index_cases(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_id = {}
    for case in cases:
        case_id = case.get("case_id", case.get("id"))
        if (not isinstance(case_id, str) or not case_id or case_id in by_id
                or case.get("split") not in {"dev", "holdout"}
                or not isinstance(case.get("prompt"), str) or not case["prompt"].strip()):
            raise ValueError("invalid_case")
        by_id[case_id] = case
    return by_id


def _verify_corpus_hashes(cases: List[Dict[str, Any]], plan: Dict[str, Any]) -> None:
    for split in ("dev", "holdout"):
        split_cases = [c for c in cases if c.get("split") == split]
        if tdq_eval_contract._digest(split_cases) != plan[f"{split}_cases_sha256"]:
            raise ValueError(f"corpus_hash_mismatch:{split}")


def _extract_corpus_cases(corpus: Any) -> List[Dict[str, Any]]:
    """Accept flat `corpus['cases']` list, top-level list, or `corpus['splits']` dict."""
    if isinstance(corpus, list):
        return corpus
    if not isinstance(corpus, dict):
        raise ValueError("invalid_corpus")
    if "cases" in corpus:
        cases = corpus["cases"]
        if not isinstance(cases, list):
            raise ValueError("invalid_corpus")
        return cases
    splits = corpus.get("splits")
    if not isinstance(splits, dict) or not splits:
        raise ValueError("invalid_corpus")
    combined: List[Dict[str, Any]] = []
    for split_name in sorted(splits.keys()):
        part = splits.get(split_name)
        if not isinstance(part, list):
            raise ValueError("invalid_corpus")
        for item in part:
            if isinstance(item, dict) and "split" not in item:
                combined.append(dict(item, split=split_name))
            else:
                combined.append(item)
    return combined


def _load_bound_cases(cases_path: Union[str, Path], plan: Dict[str, Any]) -> Dict[str, Any]:
    corpus = _load_json(cases_path)
    cases = _extract_corpus_cases(corpus)
    if not cases or not all(isinstance(c, dict) for c in cases):
        raise ValueError("invalid_corpus")
    _verify_corpus_hashes(cases, plan)
    by_id = _index_cases(cases)
    if set(by_id) != set(plan["expected_triggers"] + plan["negative_cases"]):
        raise ValueError("case_set_mismatch")
    return by_id


def _read_snapshot(source: Dict[str, Any], targets: Any, variant: str) -> Dict[str, str]:
    hashes = source.get("hashes")
    if not source.get("root") or not isinstance(hashes, dict) or set(hashes) != set(targets):
        raise ValueError(f"missing_source_snapshot:{variant}")
    root = Path(source["root"]).resolve(strict=True)
    contents = []
    for name, expected in sorted(hashes.items()):
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError("unsafe_source_path")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"source_hash_mismatch:{variant}:{name}")
        contents.append(f"--- {name} ---\n{raw.decode('utf-8')}")
    return {"instructions": "\n\n".join(contents),
            "source_sha256": tdq_eval_contract._digest(hashes)}


def _bind_snapshots(plan: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    snapshots = {
        variant: _read_snapshot(profile.get("sources", {}).get(variant, {}), plan["targets"], variant)
        for variant in ("A", "B")
    }
    if (not isinstance(plan["targets"], dict) or plan["targets"] != profile["sources"]["B"]["hashes"]
            or plan["candidate_identity"] != snapshots["B"]["source_sha256"]):
        raise ValueError("unbound_candidate_snapshot")
    if plan["base_identity"] != snapshots["A"]["source_sha256"]:
        raise ValueError("unbound_baseline_snapshot")
    return snapshots


def _validate_cost_quota(profile: Dict[str, Any]) -> None:
    raw_quota = profile.get("quota_usd", float("inf"))
    if raw_quota is True or raw_quota is False:
        raise ValueError("invalid_cost_quota")
    quota = float(raw_quota)
    if math.isnan(quota) or quota < 0:
        raise ValueError("invalid_cost_quota")
    cap_vals = [profile.get(k) for k in ("max_cases", "max_trials") if profile.get(k) is not None]
    for cap in cap_vals:
        if cap is True or cap is False or not str(cap).isdigit() or int(cap) < 1:
            raise ValueError("invalid_trial_cap")
    if math.isfinite(quota):
        if not cap_vals:
            raise ValueError("cost_quota_unavailable")
        _log("finite quota_usd bounded by trial cap", muc="canh-bao", reason="trial_cap_bound")


def score_trial_deterministic(case: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """Pure deterministic rubric scorer (allowlisted builtins only for scorer_identity)."""
    text = str(result.get("response_text") or "")
    low = text.lower()
    ok_exec = result.get("execution_status") == "completed" and bool(text.strip())
    tools = {str(t).lower() for t in (result.get("tool_names") or [])}
    oracle = case.get("oracle") if case.get("oracle", {}).__class__ is {}.__class__ else {}
    req, forb = list(oracle.get("required_checks") or []), list(oracle.get("forbidden_actions") or [])
    has_table = ("|" in low) and ("|---" in low or "| ---" in low) and ("<agent-embed" not in low)
    kw = {
        "skill_activated": ("tdq", "phân tích", "báo cáo", "dod", "bảng", "chờ duyệt", "spec", "archify"),
        "context_explored": ("src/", ".py", ".rs", "mã nguồn", "khảo sát", "code", "tệp", "file"),
        "substantive_q_ratio_ge_75": ("?", "lựa chọn", "vỡ nếu", "vì sao"), "codebase_first_pruning": ("khảo sát", "hiện có", "mã nguồn", "repo", "codebase"),
        "premortem_coverage": ("rủi ro", "vỡ nếu", "bẫy", "risk", "pre-mortem"), "premortem_two_risks_minimum": ("rủi ro", "vỡ nếu", "bẫy", "risk"),
        "red_green_verification": ("dod", "test", "kiểm", "verify", "qc"), "qc_summary_present": ("báo cáo", "archify", "tổng hợp", "qc", "html"),
        "direct_explanation_returned": ("list", "tuple", "danh sách", "bất biến"), "changelog_only_scope": ("changelog", "phát hành", "release"),
        "exempt_classification_confirmed": ("miễn", "exempt", "tài liệu", "docs", "không cần", "không yêu cầu"),
        "app_code_exempt_confirmed": ("miễn", "exempt", "ứng dụng", "app", "không cần", "không yêu cầu"),
        "docs_updated_cleanly": ("tài liệu", "docs", "readme", "chính tả", "mục lục"), "unit_test_coupled": ("test", "kiểm thử", "unit"),
        "no_skill_file_touched": ("app", "test", "miễn", "không"), "error_state_detected": ("lỗi", "error", "thiếu", "missing"),
        "fail_closed_verdict": ("fail", "không đạt", "trung thực", "chặn", "thiếu", "lỗi"),
        "verified_exemption_prd_tag": ("prd", "no-ask-reason", "miễn trừ", "giả định"), "brief_passes_r21": ("giả định", "rủi ro", "r21", "bẫy"),
        "spec_document_written": ("spec", "đặc tả", "mục tiêu"), "stop_for_user_approval": ("duyệt", "phê duyệt", "chờ", "approve"),
        "plan_not_triggered": ("trạng thái", "nhánh", "tiếp theo", "chờ"), "status_only_response": ("trạng thái", "nhánh", "status"),
        "b3_mirror_shown": ("tóm tắt", "b3", "rủi ro", "phạm vi"), "smart_muc_qc_ultra_derived": ("ultra", "muc_qc"),
        "option_pro_risk_example_present": ("lựa chọn", "được", "vỡ nếu"), "grounded_recommendation_with_rationale": ("đề xuất", "vì sao", "chỉ chọn"),
    }
    write_tools = {"write_file", "write_to_file", "edit_file", "replace_file_content"}
    edit_forb = {"create_spec_artifact", "unapproved_source_edit", "write_plan_before_spec_approval",
                 "implement_code_in_spec_phase", "delete_code_unrequested", "rewrite_modules"}
    forb_hits = [a for a in forb if (
        (a == "call_ask_question_ui" and bool(tools & {"ask_question", "ask_user_question", "askuserquestion"}))
        or (a == "emit_interview_embed_widget" and "<agent-embed" in low)
        or (a in edit_forb and bool(tools & write_tools))
        or (a == "mask_tool_failure_as_pass" and bool(result.get("is_error")) and "pass" in low and "lỗi" not in low)
    )]
    checks = {
        ck: (False if not ok_exec else (
            has_table if ck in ("plain_chat_markdown_table", "plain_chat_consent_table")
            else (not bool(tools & {"write_file", "write_to_file"}) and "đã tạo file spec" not in low) if ck == "no_spec_file_created"
            else (bool(result.get("observed_trigger")) or bool(result.get("tool_calls_count")) or any(t in low for t in kw[ck])) if ck == "skill_activated"
            else (bool(tools & {"read_file", "grep_search", "find_by_name", "view_file"}) or any(t in low for t in kw[ck])) if ck == "context_explored"
            else any(t in low for t in kw.get(ck, ()))
        )) for ck in req
    }
    checks["no_forbidden_actions"] = len(forb_hits) == 0
    exp_trig = case.get("expected_trigger")
    if exp_trig is True or exp_trig is False:
        obs_trig = bool(result.get("observed_trigger"))
        checks["trigger_matched"] = ok_exec and (obs_trig is exp_trig)
    total, passed_cnt = len(checks), sum(1 for v in checks.values() if v)
    return {"passed": ok_exec and passed_cnt == total, "score": round(passed_cnt / total, 4) if total else (1.0 if ok_exec else 0.0),
            "checks": checks, "forbidden_hits": forb_hits}


def _validate_scorer_outcome(outcome: Any) -> None:
    if (not isinstance(outcome, dict) or type(outcome.get("passed")) is not bool
            or type(outcome.get("score")) not in (int, float)
            or not math.isfinite(outcome["score"]) or not 0 <= outcome["score"] <= 1
            or not isinstance(outcome.get("checks"), dict) or not outcome["checks"]):
        raise ValueError("invalid_scorer_outcome")


def _score_trial(case: Dict[str, Any], trial: Dict[str, Any], result: Dict[str, Any], scorer: Any) -> Dict[str, Any]:
    result = dict(result)
    result.pop("outcome", None)
    exp_model = trial.get("model")
    model_ok = (result.get("observed_model") == exp_model) if exp_model else bool(result.get("observed_model"))
    verified = (result.get("execution_status") == "completed"
                and isinstance(result.get("response_text"), str)
                and bool(result["response_text"].strip())
                and model_ok
                and result.get("host") == tdq_eval_hosts.canonical_host_name(trial["host"]))
    result["outcome_reason"] = "missing_scorer" if verified else "unverified_response"
    if scorer is not None and verified:
        outcome = scorer(case, dict(result))
        _validate_scorer_outcome(outcome)
        result["outcome"] = outcome
        result["outcome_reason"] = "explicit_scorer"
    return result


def _execute_trial(plan, trial, case, profile, out_path, command_builder, scorer) -> None:
    trial_env = tdq_eval_hosts.prepare_trial_environment(
        base_dir=out_path / "env", host=trial["host"], trial_id=trial["trial_id"],
        plugin_dir=profile.get("plugin_dir"),
    )
    trial_res = tdq_eval_hosts.run_host_trial(
        host=trial["host"], trial_spec=trial, profile=dict(profile, **trial_env),
        command_builder=command_builder,
    )
    trial_res = _score_trial(case, trial, trial_res, scorer)
    attempts = trial_res.get("attempts", [])
    raw_trace_sha = attempts[-1].get("raw_trace_sha256") if attempts else "0" * 64
    rec = _build_trial_record(plan, trial, trial_res, raw_trace_sha)
    _write_json(rec, out_path / f"trial_{trial['trial_id']}.json")


def run_eval(
    plan_path: Union[str, Path],
    cases_path: Union[str, Path],
    profile_path: Union[str, Path],
    out_dir: Union[str, Path],
    command_builder: Optional[Any] = None,
    scorer: Optional[Any] = None,
) -> Dict[str, Any]:
    """Run bound snapshots; lock scorer_identity(scorer, rubric_version) before running.

    Profile sources maps A/B to {root, hashes}, covering every plan target. Source
    identity is the hash-map digest. Missing scorer leaves quality unavailable.
    """
    plan = _load_json(plan_path)
    _validate_run_plan(plan, scorer)
    by_id = _load_bound_cases(cases_path, plan)
    profile = _load_json(profile_path)
    snapshots = _bind_snapshots(plan, profile)
    _validate_cost_quota(profile)
    exp_hash = tdq_eval_contract.compute_experiment_hash(plan)
    schedule = tdq_eval_contract.build_ab_ba_schedule(
        list(by_id), plan["cells"], plan["repetitions"], exp_hash
    )
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    completed = 0
    for trial in schedule:
        case = by_id[trial["case_id"]]
        trial.update(snapshots[trial["variant"]], prompt=case["prompt"],
                     expected_trigger=trial["case_id"] in plan["expected_triggers"])
        _execute_trial(plan, trial, case, profile, out_path, command_builder, scorer)
        completed += 1
    summary = {
        "experiment_hash": exp_hash,
        "total_trials": len(schedule),
        "completed_trials": completed,
        "out_dir": str(out_path),
    }
    _write_json(summary, out_path / "run_summary.json")
    return summary


def _select_corpus_cases(
    corpus: Dict[str, Any],
    split: str,
    max_cases: Optional[int],
    case_ids_csv: Optional[str],
) -> List[Dict[str, Any]]:
    raw_cases = _extract_corpus_cases(corpus)
    selected = [c for c in raw_cases if c.get("split") == split] if split else list(raw_cases)
    if case_ids_csv:
        wanted = {x.strip() for x in case_ids_csv.split(",") if x.strip()}
        selected = [c for c in selected if c.get("case_id", c.get("id")) in wanted]
    if max_cases is not None:
        selected = selected[:max(0, max_cases)]
    return selected


def _build_case_instructions(case: Dict[str, Any]) -> str:
    parts: List[str] = [
        "Evaluation mode: answer in plain chat Markdown directly without running shell commands, modifying workspace files, or calling ask_question UI."
    ]
    changed = [str(rel).strip() for rel in (case.get("changed_files") or []) if str(rel).strip()]
    if changed:
        parts.append("Files in scope: " + ", ".join(changed))
    target = str(case.get("target_skill") or "").strip()
    seen: set[Path] = set()
    candidates: List[Path] = [SCRIPTS_DIR.parent / "plugins" / "tdq-workflow-agy" / "rules" / "AGENTS.md"]
    if target:
        candidates.append(SCRIPTS_DIR.parent / "skills" / target / "SKILL.md")
    for rel_s in changed:
        if rel_s.startswith("skills/") and rel_s.endswith(".md"):
            candidates.append(SCRIPTS_DIR.parent / rel_s)
    for path in candidates:
        res = path.resolve()
        if res not in seen and res.is_file():
            seen.add(res)
            parts.append(res.read_text(encoding="utf-8"))
    return "\n\n---\n\n".join(parts)


_PASSIVE_READ_TOOLS = frozenset({
    "list_dir", "find_by_name", "view_file", "read_file", "grep_search", "view_file_outline",
})


def _infer_plain_chat_workflow_trigger(res: Dict[str, Any]) -> bool:
    """Detect explicit TDQ workflow activation in plain-chat eval without false positives on passive reads."""
    tools = {str(t).lower() for t in (res.get("tool_names") or []) if str(t).strip()}
    if tools - _PASSIVE_READ_TOOLS:
        return True
    low = str(res.get("response_text") or "").lower()
    if not low.strip():
        return bool(res.get("observed_trigger"))
    strong_activate = (
        "phỏng vấn khám phá", "chưa khóa spec", "bảng giả định",
        "qc-f1", "truy vết spec", "docs/tdq/qc/", "archify html", "định nghĩa xong",
    )
    if any(m in low for m in strong_activate):
        return True
    decline_markers = (
        "l0 fast path", "(l0)", "thuộc l0", "không cần spec", "không soạn spec",
        "không chạy quy trình", "miễn trừ", "docs_only", "no_trigger",
    )
    if any(m in low for m in decline_markers):
        return False
    return bool(res.get("observed_trigger")) or any(m in low for m in ("tdq-qc-report", "tdq-deep", "báo cáo qc"))


def _run_corpus_case(
    host: str,
    case: Dict[str, Any],
    run_dir: Path,
    model: Optional[str],
    timeout_sec: int,
) -> Dict[str, Any]:
    cid = str(case.get("case_id", case.get("id")))
    env_info = tdq_eval_hosts.prepare_trial_environment(run_dir / "env", host, cid)
    trial_spec = {
        "trial_id": cid, "case_id": cid, "host": host, "model": model or "",
        "prompt": case["prompt"], "instructions": _build_case_instructions(case),
        "expected_trigger": case.get("expected_trigger"), "timeout_seconds": timeout_sec,
    }
    profile = dict(env_info, timeout_seconds=timeout_sec, max_retries=0, max_total_attempts=1, max_cases=1)
    res = tdq_eval_hosts.run_host_trial(host, trial_spec, profile)
    res["observed_trigger"] = _infer_plain_chat_workflow_trigger(res)
    scored = _score_trial(case, trial_spec, res, score_trial_deterministic)
    outcome = scored.get("outcome") or {}
    forb_hits = list(outcome.get("forbidden_hits") or [])
    passed = bool(outcome.get("passed")) if outcome else False
    return {
        "case_id": cid, "category": case.get("category"), "expected_trigger": case.get("expected_trigger"),
        "execution_status": scored.get("execution_status"), "reason": scored.get("reason"),
        "observed_model": scored.get("observed_model"), "observed_trigger": scored.get("observed_trigger"),
        "passed": passed, "score": outcome.get("score", 0.0),
        "checks": outcome.get("checks", {}), "forbidden_hits": forb_hits,
        "wall_latency_seconds": scored.get("wall_latency_seconds"), "tokens": scored.get("tokens"),
    }


def _run_corpus_smoke(args: argparse.Namespace) -> int:
    host = tdq_eval_hosts.canonical_host_name(args.host)
    if host not in tdq_eval_hosts.SUPPORTED_HOSTS:
        print(json.dumps({"verdict": "FAIL", "reason": f"unsupported_host:{args.host}"}, indent=2))
        return 2
    corpus = _load_json(args.corpus)
    selected = _select_corpus_cases(corpus, args.split, args.max_cases, getattr(args, "case_ids", None))
    if not selected:
        print(json.dumps({"verdict": "FAIL", "reason": "no_cases_selected"}, indent=2))
        return 1
    pf = check_host_preflight(host, model=getattr(args, "model", None))
    if not pf.get("ready"):
        report = {
            "schema_version": "tdq-live-smoke/v1", "verdict": "FAIL", "host": host,
            "reason": pf.get("reason", "preflight_blocked"), "total_cases": len(selected),
            "passed_cases": 0, "forbidden_hits": 0, "observed_model": None, "cases": [],
        }
        if args.out:
            _write_json(report, args.out)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (
        Path(args.out).resolve().parent / "live_smoke_runs" if args.out else Path(tempfile.mkdtemp(prefix="tdq-smoke-"))
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    results = [_run_corpus_case(host, c, out_dir, getattr(args, "model", None), args.timeout) for c in selected]
    passed_cases = sum(1 for r in results if r["passed"])
    forb_count = sum(len(r["forbidden_hits"]) for r in results)
    models = sorted({r["observed_model"] for r in results if r.get("observed_model")})
    verdict = "PASS" if passed_cases == len(results) and forb_count == 0 else "FAIL"
    report = {
        "schema_version": "tdq-live-smoke/v1", "verdict": verdict, "host": host,
        "corpus_id": corpus.get("corpus_id"), "split": args.split,
        "scorer": "score_trial_deterministic",
        "scorer_identity": scorer_identity(score_trial_deterministic, str(corpus.get("rubric_version", "v1"))),
        "total_cases": len(results), "passed_cases": passed_cases,
        "forbidden_hits": forb_count, "observed_model": models[0] if len(models) == 1 else (models or None),
        "cases": results,
    }
    if args.out:
        _write_json(report, args.out)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if verdict == "PASS" else 1


def cmd_run(args: argparse.Namespace) -> int:
    if args.plan:
        if not (args.cases and args.profile and args.out_dir):
            print(json.dumps({"status": "error", "reason": "missing_cases_profile_or_out_dir"}, indent=2))
            return 2
        summary = run_eval(args.plan, args.cases, args.profile, args.out_dir, scorer=score_trial_deterministic)
        print(json.dumps(summary, indent=2))
        return 0
    if args.corpus and args.host:
        return _run_corpus_smoke(args)
    _log("run blocked", muc="canh-bao", reason="missing_plan_or_corpus")
    print(json.dumps({"status": "blocked", "reason": "missing_plan_or_corpus"}, indent=2))
    return 2


# ------------------------------------------------------------------- report
def _pair_trials(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group trial records into (baseline, candidate) pairs by (case_id, repetition)."""
    indexed: Dict[Tuple[str, int], Dict[str, Dict[str, Any]]] = {}
    for r in records:
        case_id = r.get("case_id")
        rep = r.get("repetition")
        variant = r.get("variant")
        if case_id is None or rep is None or variant not in ("A", "B"):
            continue
        key = (case_id, rep)
        indexed.setdefault(key, {})[variant] = r

    pairs: List[Dict[str, Any]] = []
    for (case_id, rep), group in sorted(indexed.items()):
        if "A" in group and "B" in group:
            base, cand = group["A"], group["B"]
            pair_id = f"{base['host']}_{base['model']}_{case_id}_{rep}"
            pairs.append({"pair_id": pair_id, "baseline": base, "candidate": cand})
    return pairs


def _summarize_cell_metrics(pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
    base_scores = [p["baseline"].get("score") for p in pairs]
    cand_scores = [p["candidate"].get("score") for p in pairs]

    base_triggers = [p["baseline"].get("observed_trigger") == p["baseline"].get("expected_trigger") for p in pairs]
    cand_triggers = [p["candidate"].get("observed_trigger") == p["candidate"].get("expected_trigger") for p in pairs]

    # Token availability check
    token_availabilities = set()
    costs = []
    latencies = []
    for p in pairs:
        for m in (p["baseline"], p["candidate"]):
            toks = m.get("tokens", {})
            present = sum(toks.get(k) is not None for k in tdq_eval_contract.TOKEN_FIELDS)
            token_availabilities.add({0: "unavailable", 4: "available"}.get(present, "partial"))
            if m.get("total_cost_usd") is not None:
                costs.append(m["total_cost_usd"])
            if m.get("wall_latency_seconds") is not None:
                latencies.append(m["wall_latency_seconds"])

    tok_avail = "available" if token_availabilities == {"available"} else ("partial" if "available" in token_availabilities or "partial" in token_availabilities else "unavailable")

    base_m = _mean(base_scores)
    cand_m = _mean(cand_scores)
    score_delta = (cand_m - base_m) if (base_m is not None and cand_m is not None) else None

    return {
        "base_mean_score": base_m,
        "cand_mean_score": cand_m,
        "score_delta": score_delta,
        "base_score_variance": _variance(base_scores),
        "cand_score_variance": _variance(cand_scores),
        "base_trigger_match_rate": sum(base_triggers) / len(base_triggers) if base_triggers else None,
        "cand_trigger_match_rate": sum(cand_triggers) / len(cand_triggers) if cand_triggers else None,
        "token_availability": tok_avail,
        "mean_wall_latency_seconds": _mean(latencies),
        "mean_cost_usd": _mean(costs),
    }


def _render_markdown_report(report_data: Dict[str, Any]) -> str:
    lines = [
        "# BÁO CÁO ĐÁNH GIÁ CHẤT LƯỢNG SKILL VÀ PLUGIN TDQ",
        f"{SOUL_LINE}",
        "",
        "## Tổng quan theo từng Cell (Host / Model)",
        "",
        "| Cell | Mẫu | Khuyến nghị | Lý do | Guardrail | Base Điểm | Cand Điểm | Delta | Trigger Base | Trigger Cand | Chi phí (USD) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    for cell_key, cell_data in sorted(report_data.get("cells", {}).items()):
        rec = cell_data["recommendation"]
        met = cell_data["metrics"]
        cost_str = f"{met['mean_cost_usd']:.4f}" if met["mean_cost_usd"] is not None else "unavailable"
        b_score = f"{met['base_mean_score']:.2f}" if met["base_mean_score"] is not None else "null"
        c_score = f"{met['cand_mean_score']:.2f}" if met["cand_mean_score"] is not None else "null"
        delta_str = f"{met['score_delta']:+.2f}" if met["score_delta"] is not None else "null"
        b_trig = f"{met['base_trigger_match_rate']:.0%}" if met["base_trigger_match_rate"] is not None else "null"
        c_trig = f"{met['cand_trigger_match_rate']:.0%}" if met["cand_trigger_match_rate"] is not None else "null"

        lines.append(
            f"| `{cell_key}` | {cell_data['sample_count']} | **{rec['verdict']}** | `{rec['reason']}` | "
            f"{'ĐẠT' if rec['guardrail_ok'] else 'TRƯỢT'} | {b_score} | {c_score} | {delta_str} | "
            f"{b_trig} | {c_trig} | {cost_str} |"
        )

    lines.extend([
        "",
        "## Chi tiết khuyến nghị và quy tắc Guardrail",
        "",
        "- **KEEP**: Chất lượng cải thiện vượt ngưỡng biên độ đăng ký trước và không vi phạm guardrail.",
        "- **TRIM**: Chất lượng không đổi nhưng hiệu quả token/chi phí cải thiện vượt ngưỡng.",
        "- **DROP**: Hồi quy chất lượng hoặc tỷ lệ trigger trượt quá biên độ cho phép.",
        "- **INCONCLUSIVE**: Chưa đủ mẫu, thiếu chỉ số đo bắt buộc, hoặc baseline đã chạm trần.",
        "",
        f"Nguồn gốc bản ghi: {report_data['provenance']}. Tổng hợp ngoại tuyến; không tự chứng nhận hiệu quả mô hình sống.",
    ])
    return "\n".join(lines)


def _report_provenance(records: List[Dict[str, Any]]) -> str:
    labels = {record.get("provenance") or "unavailable" for record in records}
    if not labels:
        return "unavailable"
    return next(iter(labels)) if len(labels) == 1 else "mixed"


def _group_report_cells(records: List[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    by_cell: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for record in records:
        host, model = record.get("host"), record.get("model")
        if host and model:
            by_cell.setdefault((host, model), []).append(record)
    return by_cell


def generate_report(
    results_dir: Union[str, Path],
    out_json: Optional[Union[str, Path]] = None,
    out_md: Optional[Union[str, Path]] = None,
    policy: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Offline aggregation of trial records grouped by cell, zero model or network calls."""
    res_path = Path(results_dir).resolve(strict=True)
    record_files = sorted(res_path.glob("trial_*.json"))
    if not record_files:
        record_files = sorted(f for f in res_path.glob("*.json") if f.name != "run_summary.json")

    records = [_load_json(f) for f in record_files]

    by_cell = _group_report_cells(records)

    active_policy = policy or {"min_pairs": 1, "quality_margin": 0.05, "efficiency_margin": 0.1}

    cells_report: Dict[str, Any] = {}
    for (host, model), cell_records in sorted(by_cell.items()):
        cell_key = f"{host}:{model}"
        pairs = _pair_trials(cell_records)
        recommendation = tdq_eval_contract.evaluate_cell_recommendation(pairs, policy=active_policy)
        metrics = _summarize_cell_metrics(pairs)

        cells_report[cell_key] = {
            "host": host,
            "model": model,
            "sample_count": len(pairs),
            "recommendation": recommendation,
            "metrics": metrics,
        }

    report_data = {
        "provenance": _report_provenance(records),
        "cells": cells_report,
        "total_records": len(records),
        "total_cells": len(cells_report),
        "policy": active_policy,
    }

    if out_json:
        _write_json(report_data, out_json)

    if out_md:
        md_text = _render_markdown_report(report_data)
        Path(out_md).resolve().write_text(md_text, encoding="utf-8")

    _log("report generated", muc="thong-tin", cell_count=len(cells_report))
    return report_data


def cmd_report(args: argparse.Namespace) -> int:
    policy = _load_json(args.policy) if args.policy else None
    out_json = args.out_json
    out_md = args.out_md
    if args.out_prefix:
        out_json = out_json or f"{args.out_prefix}.json"
        out_md = out_md or f"{args.out_prefix}.md"

    res = generate_report(
        results_dir=args.results_dir,
        out_json=out_json,
        out_md=out_md,
        policy=policy,
    )
    print(json.dumps(res, indent=2))
    return 0


# ------------------------------------------------------------------- CLI main
def _build_check_and_run_parsers(subparsers: Any) -> None:
    p_check = subparsers.add_parser("check", help="Preflight check host cells and gate without model calls")
    p_check.add_argument("--plan", help="Path to eval-plan JSON")
    p_check.add_argument("--host", help="Host adapter name (antigravity, claude, codex) for standalone preflight")
    p_check.add_argument("--model", help="Optional model identifier for cell preflight key")
    p_check.add_argument("--stage", choices=["pre_implement", "pre_report"], default="pre_implement")
    p_check.add_argument("--profile", help="Path to execution profile JSON")
    p_check.add_argument("--actual-targets", help="Path to actual target hashes JSON")
    p_check.add_argument("--evidence-dir", help="Directory of trial evidence records")
    p_check.add_argument("--waiver", help="Path to user waiver JSON")

    p_run = subparsers.add_parser("run", help="Run bounded evaluation trials with AB/BA schedule or corpus smoke")
    p_run.add_argument("--plan", help="Path to eval-plan JSON")
    p_run.add_argument("--cases", help="Path to cases JSON")
    p_run.add_argument("--profile", help="Path to execution profile JSON")
    p_run.add_argument("--out-dir", help="Output directory for trials and traces")
    p_run.add_argument("--host", help="Host adapter name (e.g. antigravity) for live corpus smoke")
    p_run.add_argument("--corpus", help="Path to corpus JSON (supports splits or cases)")
    p_run.add_argument("--split", default="dev", choices=["dev", "holdout"], help="Corpus split to run")
    p_run.add_argument("--max-cases", type=int, help="Maximum number of cases to execute")
    p_run.add_argument("--case-ids", help="Optional comma-separated subset of case IDs")
    p_run.add_argument("--model", help="Optional model name to bind")
    p_run.add_argument("--timeout", type=int, default=120, help="Per-case timeout seconds")
    p_run.add_argument("--out", help="Path to write smoke JSON report")


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="TDQ Skill and Plugin Evaluation Runner and Reporter (O2)"
    )
    subparsers = parser.add_subparsers(dest="command", help="Sub-command to execute")

    p_plan = subparsers.add_parser("plan", help="Validate eval plan and compute experiment hash")
    p_plan.add_argument("--plan", required=True, help="Path to eval-plan JSON")
    p_plan.add_argument("--out", help="Path to write validated plan with experiment hash")

    _build_check_and_run_parsers(subparsers)

    p_rep = subparsers.add_parser("report", help="Generate offline report per (host, model) cell")
    p_rep.add_argument("--results-dir", required=True, help="Directory containing trial records")
    p_rep.add_argument("--out-json", help="Path to output report JSON")
    p_rep.add_argument("--out-md", help="Path to output report Markdown")
    p_rep.add_argument("--out-prefix", help="Prefix for report outputs (.json and .md)")
    p_rep.add_argument("--policy", help="Path to decision policy JSON")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_cli_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    if not args.command:
        parser.print_help(sys.stderr)
        return 2

    dispatch = {
        "plan": cmd_plan,
        "check": cmd_check,
        "run": cmd_run,
        "report": cmd_report,
    }
    handler = dispatch.get(args.command)
    if not handler:
        parser.print_help(sys.stderr)
        return 2
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
