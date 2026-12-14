use regex::Regex;
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use super::gates::*;
use super::render::sha256_noi_dung;
use super::schema::*;
use super::time_utils::now_iso_offset;

pub(super) struct ApproveArgs {
    pub(super) target: String,
    pub(super) mode: Option<&'static str>,
    pub(super) by: Option<String>,
    pub(super) bo_qua_do: Option<String>,
    pub(super) bo_qua_archify: Option<String>,
    pub(super) no_ask_reason: Option<String>,
    pub(super) expected_sha: Option<String>,
    pub(super) strict: bool,
    pub(super) legacy: bool,
    pub(super) exclude_ops: Vec<String>,
    pub(super) no_preapprove: bool,
}

pub(super) fn parse_exclude_op_csv(raw: &str, out: &mut Vec<String>) -> Result<(), i32> {
    if raw.trim().is_empty() {
        return Err(fail_syntax("--exclude-op requires at least one operation key."));
    }
    let tokens: Vec<String> = raw
        .split(',')
        .map(|s| s.trim().to_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    if tokens.is_empty() {
        return Err(fail_syntax("--exclude-op requires at least one operation key."));
    }
    for tok in tokens {
        if !crate::cli::plan_cmd::is_valid_protected_op_key(&tok) {
            return Err(fail_syntax(&format!("Invalid --exclude-op key {:?}: disallowed or unknown protected operation key.", tok)));
        }
        if !out.contains(&tok) {
            out.push(tok);
        }
    }
    Ok(())
}

pub(super) fn apply_approve_value_flag(parsed: &mut ApproveArgs, flag: &str, val: &str) -> Result<(), i32> {
    match flag {
        "--bo-qua-do" => {
            if val.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-do needs the user's reason — an empty reason is refused."));
            }
            parsed.bo_qua_do = Some(val.trim().chars().take(BY_MAX).collect());
        }
        "--bo-qua-archify" => {
            if val.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-archify needs the user's reason — an empty reason is refused."));
            }
            parsed.bo_qua_archify = Some(val.trim().chars().take(BY_MAX).collect());
        }
        "--no-ask-reason" => parsed.no_ask_reason = Some(normalize_no_ask_reason(val)?),
        "--expected-sha" => parsed.expected_sha = Some(val.trim().to_ascii_lowercase()),
        "--exclude-op" => parse_exclude_op_csv(val, &mut parsed.exclude_ops)?,
        "--mode" => {
            parsed.mode = Some(normalize_mode_input(val).ok_or_else(|| fail_syntax("Invalid mode (main | subagent | codex)."))?);
        }
        _ => parsed.by = Some(val.chars().take(BY_MAX).collect()),
    }
    Ok(())
}

pub(super) fn parse_approve_args(args: &[String]) -> Result<ApproveArgs, i32> {
    let Some(raw_target) = args.first().map(String::as_str) else {
        return Err(fail_syntax("Missing approval target (spec|plan|quick)."));
    };
    if raw_target == "diagram" {
        return Err(fail_syntax(LOI_SO_DO_DA_GO));
    }
    let target = if matches!(raw_target, "spec" | "plan" | "quick") {
        raw_target.to_string()
    } else if normalize_lane_input(raw_target) == Some("quick") {
        "quick".to_string()
    } else {
        return Err(fail_syntax(&format!("Invalid approval target: {} (spec|plan|quick, aliases of quick: nhanh|express)", raw_target)));
    };
    let mut parsed = ApproveArgs {
        target, mode: None, by: None, bo_qua_do: None, bo_qua_archify: None,
        no_ask_reason: None,
        expected_sha: None, strict: false, legacy: false, exclude_ops: Vec::new(), no_preapprove: false,
    };
    let mut i = 1;
    while i < args.len() {
        let f = args[i].as_str();
        if f == "--no-qc" {
            return Err(fail_syntax("Flag --no-qc was removed on 2026-09-23 — the QC level is a state key now: run `python3 scripts/tdq_state.py set muc_qc=off` instead (levels: lite|full|ultra|off)."));
        } else if f == "--strict" {
            parsed.strict = true;
        } else if f == "--legacy" {
            parsed.legacy = true;
        } else if f == "--no-preapprove" {
            parsed.no_preapprove = true;
        } else if matches!(f, "--mode" | "--by" | "--bo-qua-do" | "--bo-qua-archify" | "--no-ask-reason" | "--expected-sha" | "--exclude-op") {
            let val = args.get(i + 1).ok_or_else(|| fail_syntax(&format!("Missing value for {}", f)))?;
            apply_approve_value_flag(&mut parsed, f, val)?;
            i += 1;
        } else if parsed.mode.is_none() && normalize_mode_input(f).is_some() {
            parsed.mode = normalize_mode_input(f);
        } else {
            return Err(fail_syntax(&format!("Invalid argument: {}", f)));
        }
        i += 1;
    }
    if parsed.strict && parsed.legacy {
        return Err(fail_syntax("Cannot combine --strict and --legacy."));
    }
    Ok(parsed)
}

pub(super) fn slug_prefix_at_least_v242(text: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    re.is_match(text) && text.is_char_boundary(15) && &text[..15] >= OPT_V242_MOC
}

pub(super) fn quick_r14_text(text: &str) -> String {
    static RE_FENCE: OnceLock<Regex> = OnceLock::new();
    static RE_DOD: OnceLock<Regex> = OnceLock::new();
    let fence_re = RE_FENCE.get_or_init(|| Regex::new(r"^\s*```").unwrap());
    let dod_re = RE_DOD.get_or_init(|| {
        Regex::new(r"(?i)^##\s+(?:dod|definition of done|định nghĩa xong)\b.*").unwrap() // i18n-allow
    });
    let mut fenced = false;
    let lines: Vec<String> = text
        .lines()
        .map(|line| {
            if fence_re.is_match(line) {
                fenced = !fenced;
                line.to_string()
            } else if !fenced && dod_re.is_match(line) {
                "## 6. DoD".to_string()
            } else {
                line.to_string()
            }
        })
        .collect();
    lines.join("\n")
}

pub(super) fn r14_target_doc(cwd: &Path, state: &Value, target: &str) -> Option<(String, String, String)> {
    if target == "spec" {
        if effective_lane(state, false) != Some("full") {
            return None;
        }
        let rel = state.get("spec_file").and_then(Value::as_str).filter(|s| !s.is_empty())?;
        let path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { cwd.join(rel) };
        let text = fs::read_to_string(&path).ok()?.trim_start_matches('\u{feff}').to_string();
        let name = path.file_name().and_then(|n| n.to_str()).unwrap_or(rel).to_string();
        return Some((rel.to_string(), name, text));
    }
    if target != "quick"
        || effective_lane(state, false) != Some("quick")
        || effective_work_kind(state, false) == "investigate"
    {
        return None;
    }
    let req = active_req_str(state);
    let rel = state
        .get("plan_file")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .or_else(|| req.map(|r| format!("docs/tdq/plan/{}.md", r)))?;
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let slug_re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    let base = Path::new(&rel).file_name().and_then(|n| n.to_str()).unwrap_or("");
    let has_slug_base = base.len() >= 15 && slug_prefix_at_least_v242(base);
    let allowed = if slug_re.is_match(base) {
        has_slug_base
    } else {
        req.is_some_and(slug_prefix_at_least_v242)
    };
    if !allowed {
        return None;
    }
    let text = resolve_plan_text_for_approve(cwd, state, "quick")?;
    let lint_name = if has_slug_base { base.to_string() } else { format!("{}.md", req.unwrap_or("")) };
    Some((rel, lint_name, quick_r14_text(&text)))
}

pub(super) fn run_approve_r14_gate(cwd: &Path, state: &mut Value, target: &str, bo_qua_do: Option<&str>) -> Result<(), i32> {
    if !matches!(target, "spec" | "quick") {
        return Ok(());
    }
    state.as_object_mut().unwrap().insert("spec_bo_qua_do".to_string(), Value::Null);
    let Some((rel, lint_name, text)) = r14_target_doc(cwd, state, target) else {
        return Ok(());
    };
    let loi = crate::cli::doc_lint_cmd::r14_check_text(&text, &lint_name);
    if loi.is_empty() {
        return Ok(());
    }
    if let Some(reason) = bo_qua_do {
        state.as_object_mut().unwrap().insert(
            "spec_bo_qua_do".to_string(),
            json!({ "ly_do": reason, "at": now_iso_offset(), "so_loi": loi.len() }),
        );
        warn_log(&format!(
            "R14: {} threshold row(s) in {} lack a prior measurement or a fallback — approved anyway via --bo-qua-do (reason recorded in spec_bo_qua_do).",
            loi.len(),
            rel
        ));
        return Ok(());
    }
    for (line, msg) in &loi {
        eprintln!("{}:{}: [R14] {}", rel, line, msg);
    }
    eprintln!("Measure each threshold (Đo trước) and pick a fallback (Dự phòng nếu trượt), or the user may pass --bo-qua-do \"<reason>\"."); // i18n-allow
    warn_log(&format!(
        "approve {} refused by R14: {} finding(s) in {} — {}_approved unchanged.",
        target,
        loi.len(),
        rel,
        target
    ));
    Err(1)
}

pub(super) fn read_plan_declared_mode(plan_text: &str) -> Option<&'static str> {
    static RE_LINE: OnceLock<Regex> = OnceLock::new();
    static RE_VAL: OnceLock<Regex> = OnceLock::new();
    let line_re = RE_LINE.get_or_init(|| {
        Regex::new(r"(?i)\b(?:mode thực thi|chế độ thực thi|execution mode|mode)\s*:\s*([^\n]+)").unwrap() // i18n-allow
    });
    let val_re = RE_VAL.get_or_init(|| {
        Regex::new(r"(?i)\b(sub[-\s]?agent(?:\s+implement)?|inline(?:\s+implement)?|main)\b").unwrap()
    });
    for line in plan_text.lines().take(60) {
        let Some(caps) = line_re.captures(line) else { continue; };
        let raw = caps[1].trim();
        let head = raw.split(['—', '·', '(', ',', ';']).next().unwrap_or(raw).trim();
        let head = head.split(" - ").next().unwrap_or(head).trim();
        let cleaned = head.trim_matches(|c: char| matches!(c, '`' | '*' | '_' | '\'' | '"'));
        let low = cleaned.to_ascii_lowercase();
        let raw_low = raw.to_ascii_lowercase();
        if low.starts_with('<')
            || low.contains('|')
            || low.contains(" hoặc ")
            || low.contains(" or ")
            || raw_low.starts_with("<main|subagent")
        {
            continue;
        }
        if let Some(vc) = val_re.captures(cleaned) {
            let tok = vc[1].to_ascii_lowercase();
            return Some(if tok.starts_with("sub") { "subagent" } else { "main" });
        }
    }
    None
}

pub(super) fn run_approve_archify_gate(cwd: &Path, state: &mut Value, target: &str, bo_qua: Option<&str>) -> Result<(), i32> {
    if matches!(target, "plan" | "quick") || !archify_required(state) {
        return Ok(());
    }
    if effective_lane(state, false) != Some("full") || effective_work_kind(state, false) == "investigate" {
        return Ok(());
    }
    let Some(sf) = state
        .get("spec_file")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_string)
    else {
        return Ok(());
    };
    let slug = active_req_str(state).unwrap_or("");
    let man_rel = format!("docs/tdq/spec/{}-preview.manifest.json", slug);
    let render_cmd = format!(
        "Render preview command: tdq archify render --candidate <cand> --out docs/tdq/spec/{}-preview.html --document {} --type drilldown",
        slug, sf
    );
    let (status, reasons) = verify_archify_gate_result(cwd, &sf, &man_rel);
    if status == "current" {
        return Ok(());
    }
    if let Some(reason) = bo_qua {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("archify_bo_qua".to_string(), json!({ "ly_do": reason, "at": now_iso_offset(), "cong": target }));
        }
        warn_log(&format!("Archify gate: {} manifest status is {} — approved anyway via --bo-qua-archify.", sf, status));
        return Ok(());
    }
    eprintln!("Refusal: {} Archify preview/flow is missing or not current (status: {}).", sf, status);
    for r in reasons {
        eprintln!("  - {}", r);
    }
    eprintln!("{}", render_cmd);
    eprintln!("Or bypass with user confirmation: --bo-qua-archify \"<reason>\"");
    warn_log(&format!("approve {} refused by Archify gate ({}): {} — approval unchanged.", target, status, man_rel));
    Err(1)
}

#[derive(PartialEq, Eq, Clone)]
pub(super) struct PreApproveFields {
    pub(super) pre_approved_ops: Vec<String>,
    pub(super) pre_approved_ops_excluded: Vec<String>,
    pub(super) ops_section_sha256: Option<String>,
    pub(super) pre_approved_scope: &'static str,
}

pub(super) fn resolve_plan_text_for_approve(cwd: &Path, state: &Value, target: &str) -> Option<String> {
    let rel = if target == "plan" {
        state.get("plan_file").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).map(str::to_string)
    } else if target == "quick" {
        state
            .get("plan_file")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .or_else(|| active_req_str(state).map(|r| format!("docs/tdq/plan/{}.md", r)))
    } else {
        None
    }?;
    let path = if Path::new(&rel).is_absolute() { PathBuf::from(&rel) } else { cwd.join(&rel) };
    let (Ok(canon_cwd), Ok(canon_path)) = (fs::canonicalize(cwd), fs::canonicalize(&path)) else {
        return None;
    };
    if canon_path == canon_cwd || !canon_path.starts_with(&canon_cwd) {
        return None;
    }
    if !canon_path.is_file() {
        return None;
    }
    fs::read_to_string(&canon_path).ok()
}

pub(super) fn compute_preapprove_fields(
    cwd: &Path,
    state: &Value,
    parsed: &ApproveArgs,
    fail_on_error: bool,
) -> Result<Option<PreApproveFields>, i32> {
    if !matches!(parsed.target.as_str(), "plan" | "quick") {
        return Ok(None);
    }
    let (ops, ops_sha) = match resolve_plan_text_for_approve(cwd, state, &parsed.target) {
        Some(text) => match crate::cli::plan_cmd::parse_protected_ops_section(&text) {
            Ok(pair) => pair,
            Err(errs) => {
                if fail_on_error {
                    let msg = format!("Invalid Protected Operations section in plan:\n  - {}", errs.join("\n  - "));
                    return Err(fail_syntax(&msg));
                }
                return Err(EXIT_SYNTAX);
            }
        },
        None => (Vec::new(), None),
    };
    if ops.is_empty() && !parsed.no_preapprove && parsed.exclude_ops.is_empty() {
        return Ok(None);
    }
    let (approved, excluded) = if parsed.no_preapprove {
        (Vec::new(), ops)
    } else {
        let kept = ops.iter().filter(|op| !parsed.exclude_ops.contains(*op)).cloned().collect();
        let excl = ops.iter().filter(|op| parsed.exclude_ops.contains(*op)).cloned().collect();
        (kept, excl)
    };
    Ok(Some(PreApproveFields {
        pre_approved_ops: approved,
        pre_approved_ops_excluded: excluded,
        ops_section_sha256: ops_sha,
        pre_approved_scope: "implement|qc",
    }))
}

pub(super) fn read_stored_preapprove_fields(state: &Value, target: &str) -> Option<PreApproveFields> {
    let obj = state.get(format!("{}_descriptor", target))?.as_object()?;
    if !obj.contains_key("pre_approved_ops") {
        return None;
    }
    let to_vec = |k: &str| -> Vec<String> {
        obj.get(k)
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
            .unwrap_or_default()
    };
    let scope = match obj.get("pre_approved_scope").and_then(|v| v.as_str()) {
        Some("implement|qc") => "implement|qc",
        _ => "",
    };
    Some(PreApproveFields {
        pre_approved_ops: to_vec("pre_approved_ops"),
        pre_approved_ops_excluded: to_vec("pre_approved_ops_excluded"),
        ops_section_sha256: obj.get("ops_section_sha256").and_then(|v| v.as_str()).map(str::to_string),
        pre_approved_scope: scope,
    })
}

pub(super) fn preapprove_changed_on_reapprove(root: &Path, state: &Value, parsed: &ApproveArgs) -> bool {
    if !matches!(parsed.target.as_str(), "plan" | "quick") {
        return false;
    }
    let old_fields = read_stored_preapprove_fields(state, &parsed.target);
    match compute_preapprove_fields(root, state, parsed, false) {
        Ok(new_fields) => old_fields != new_fields,
        Err(_) => true,
    }
}

pub(super) fn doc_target_sha256(path: &Path, target: &str) -> std::io::Result<String> {
    if target == "plan" {
        crate::storage::canonical_plan_sha256(path)
    } else {
        sha256_noi_dung(path)
    }
}

pub(super) fn handle_already_approved(
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
) -> Option<i32> {
    let target = parsed.target.as_str();
    let already = state.get(format!("{}_approved", target)).and_then(|v| v.as_bool()) == Some(true);
    let file_changed = matches!(target, "spec" | "plan") && {
        let old = state.get(format!("{}_sha256", target)).and_then(|v| v.as_str()).unwrap_or("");
        let rel = state.get(format!("{}_file", target)).and_then(|v| v.as_str()).unwrap_or("");
        !old.is_empty() && !rel.is_empty() && doc_target_sha256(&root.join(rel), target).is_ok_and(|s| s != old)
    };
    if !already || file_changed || preapprove_changed_on_reapprove(root, state, parsed) {
        return None;
    }
    if target == "plan" && effective_phase(state, false) == "mode" {
        return settle_mode_after_plan_approved(root, default_root, state, parsed);
    }
    let at = state.get(format!("{}_approved_at", target)).and_then(|v| v.as_str()).unwrap_or("");
    println!("ℹ️ {} was already approved at {} — not recorded again, move on.", target, at);
    if let Some(m) = parsed.mode {
        if effective_mode(state, false) != Some(m) {
            state.as_object_mut().unwrap().insert("implement_mode".to_string(), json!(m));
            if let Err(rc) = save_state(root, default_root, state) {
                return Some(rc);
            }
            println!("ℹ️ implement_mode updated to {}.", m);
        }
    }
    Some(0)
}

fn settle_mode_after_plan_approved(
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
) -> Option<i32> {
    let Some(m) = parsed.mode else {
        println!("ℹ️ plan is approved and waiting at phase=mode — run `tdq state approve plan --mode <main|subagent|codex> --by \"...\"`.");
        return Some(0);
    };
    state.as_object_mut().unwrap().insert("implement_mode".to_string(), json!(m));
    state.as_object_mut().unwrap().insert("phase".to_string(), json!("implement"));
    ghi_moc_phase(state, "implement", None);
    if let Err(rc) = save_state(root, default_root, state) {
        return Some(rc);
    }
    let now = now_iso_offset();
    print_approve_confirmation(root, state, "plan", &now, Some(m), false);
    Some(0)
}

pub(super) fn check_approve_preconditions(
    root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
) -> Result<(Option<String>, Option<String>, &'static str), i32> {
    let target = parsed.target.as_str();
    let lane = effective_lane(state, true);
    let has_active = active_req_str(state).is_some();
    let lane_ok = if target == "quick" { lane == Some("quick") } else { lane == Some("full") };
    let order_ok = target != "plan" || state.get("spec_approved").and_then(|v| v.as_bool()) == Some(true);
    let (mut rel_opt, mut actual_sha, mut file_reg, mut file_read) = (None, None, true, true);
    if matches!(target, "spec" | "plan") {
        if let Some(rel) = state.get(format!("{}_file", target)).and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
            rel_opt = Some(rel.to_string());
            let p = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
            match doc_target_sha256(&p, target) {
                Ok(sha) => {
                    state.as_object_mut().unwrap().insert(format!("{}_sha256", target), json!(sha));
                    actual_sha = Some(sha);
                }
                Err(_) => file_read = false,
            }
        } else {
            file_reg = false;
        }
    }
    let lane_disp = lane.unwrap_or("None");
    let effective_strict = parsed.strict || (has_active && !parsed.legacy);
    if effective_strict {
        if !has_active { return Err(fail_syntax("No TDQ request is open — run init first (--strict).")); }
        if !lane_ok { return Err(fail_syntax(&format!("Approving {} while the request sits in lane {} (--strict).", target, lane_disp))); }
        if !order_ok { return Err(fail_syntax("Approving the plan while no spec approval is recorded — check the order (--strict).")); }
        if !file_reg { return Err(fail_syntax(&format!("{}_file is not registered in state — cannot compute the sha256 (--strict).", target))); }
        if !file_read { return Err(fail_syntax(&format!("Cannot read {} — skipping the sha256 (--strict).", rel_opt.as_deref().unwrap_or("")))); }
    } else {
        if !has_active { warn_log("No TDQ request is open — recording anyway, but you should run init first."); }
        if !lane_ok { warn_log(&format!("Approving {} while the request sits in lane {}.", target, lane_disp)); }
        if !order_ok { warn_log("Approving the plan while no spec approval is recorded — check the order."); }
        if !file_reg { warn_log(&format!("{}_file is not registered in state — cannot compute the sha256.", target)); }
        else if !file_read { warn_log(&format!("Cannot read {} — skipping the sha256.", rel_opt.as_deref().unwrap_or(""))); }
    }
    if let Some(ref exp) = parsed.expected_sha {
        if actual_sha.as_deref() != Some(exp.as_str()) {
            return Err(fail_syntax(&format!("Approval hash mismatch: expected {}, computed {:?}.", exp, actual_sha)));
        }
    }
    let assurance = if has_active && lane_ok && order_ok && file_reg && file_read { "cli-verified" } else { "legacy-unverified" };
    Ok((rel_opt, actual_sha, assurance))
}

pub(super) fn resolve_approve_mode(cwd: &Path, state: &Value, parsed: &ApproveArgs) -> Option<&'static str> {
    if parsed.mode.is_some() {
        return parsed.mode;
    }
    if matches!(parsed.target.as_str(), "plan" | "quick") && effective_mode(state, false).is_none() {
        return resolve_plan_text_for_approve(cwd, state, &parsed.target)
            .as_deref()
            .and_then(read_plan_declared_mode);
    }
    None
}

pub(super) struct ApprovalCtx<'a> {
    pub(super) rel_opt: Option<&'a str>,
    pub(super) actual_sha: Option<&'a str>,
    pub(super) assurance: &'a str,
    pub(super) settled_mode: Option<&'static str>,
    pub(super) now: &'a str,
    pub(super) preapprove: Option<&'a PreApproveFields>,
    pub(super) ledger_sha: Option<&'a str>,
}

pub(super) fn record_approval_fields(state: &mut Value, parsed: &ApproveArgs, ctx: &ApprovalCtx<'_>) {
    let target = parsed.target.as_str();
    let lane = effective_lane(state, false);
    let old_ver = state.get(format!("{}_descriptor", target)).and_then(|v| v.get("version")).and_then(|v| v.as_i64()).unwrap_or(0);
    let mut desc = json!({
        "target": target, "request": state.get("active_request").cloned().unwrap_or(Value::Null),
        "lane": lane.map(|l| json!(l)).unwrap_or(Value::Null), "file": ctx.rel_opt.map(|s| json!(s)).unwrap_or(Value::Null),
        "sha256": ctx.actual_sha.map(|s| json!(s)).unwrap_or(Value::Null), "by": parsed.by.as_deref().map(|s| json!(s)).unwrap_or(Value::Null),
        "at": ctx.now, "assurance": ctx.assurance, "version": old_ver + 1,
    });
    if let (Some(pre), Some(desc_obj)) = (ctx.preapprove, desc.as_object_mut()) {
        desc_obj.insert("pre_approved_ops".to_string(), json!(pre.pre_approved_ops));
        desc_obj.insert("pre_approved_ops_excluded".to_string(), json!(pre.pre_approved_ops_excluded));
        desc_obj.insert("ops_section_sha256".to_string(), pre.ops_section_sha256.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        desc_obj.insert("pre_approved_scope".to_string(), json!(pre.pre_approved_scope));
    }
    if target == "plan" {
        if let Some(desc_obj) = desc.as_object_mut() {
            desc_obj.insert("canonical_hash_version".to_string(), json!(2));
            if let Some(lsha) = ctx.ledger_sha {
                desc_obj.insert("spec_ledger_sha256".to_string(), json!(lsha));
            }
        }
    }
    let has_mode = effective_mode(state, false).is_some() || ctx.settled_mode.is_some();
    let obj = state.as_object_mut().unwrap();
    obj.insert(format!("{}_approved", target), json!(true));
    obj.insert(format!("{}_approved_at", target), json!(ctx.now));
    obj.insert(format!("{}_approved_by", target), parsed.by.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
    obj.insert(format!("{}_descriptor", target), desc);
    if let Some(m) = ctx.settled_mode {
        obj.insert("implement_mode".to_string(), json!(m));
    }
    if target == "quick" {
        obj.insert("phase".to_string(), json!("implement"));
        ghi_moc_phase(state, "implement", None);
    } else if target == "plan" {
        let next_ph = if has_mode { "implement" } else { "mode" };
        obj.insert("phase".to_string(), json!(next_ph));
        ghi_moc_phase(state, next_ph, None);
    }
}

pub(super) fn sdd2_approve_spec_lint_gate(root: &Path, state: &Value, parsed: &ApproveArgs, rel_opt: Option<&str>) -> Result<(), i32> {
    if parsed.legacy || parsed.target != "spec" || !crate::storage::is_sdd2_slug(active_req_str(state)) {
        return Ok(());
    }
    let Some(rel) = rel_opt.filter(|s| !s.is_empty()) else {
        return Ok(());
    };
    let spec_path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
    if !spec_path.is_file() {
        return Ok(());
    }
    let (_rc, mut errs) = crate::cli::doc_lint_cmd::lint_files_in_memory(&[spec_path], root);
    if parsed.bo_qua_do.is_some() {
        errs.retain(|e| !e.contains(": [R14] "));
    }
    if !errs.is_empty() {
        for err in &errs {
            eprintln!("{}", err);
        }
        return Err(refuse_gate(&format!("approve spec refused by doc_lint ({} finding(s)) on {}.", errs.len(), rel)));
    }
    Ok(())
}

pub(super) fn mint_sdd2_ledger_for_approve(
    root: &Path,
    state: &Value,
    slug: &str,
    rel: &str,
    plan_path: &Path,
    actual_sha: Option<&str>,
) -> Result<Option<String>, i32> {
    if !plan_path.is_file() {
        return Ok(None);
    }
    let Some(sha) = actual_sha else {
        return Ok(None);
    };
    if effective_work_kind(state, false) != "investigate" && effective_lane(state, false) == Some("full") {
        let plan_text = fs::read_to_string(plan_path).map_err(|e| refuse_gate(&e.to_string()))?;
        let (_allowed, entries) = crate::storage::extract_plan_ledger_spec(&plan_text);
        if entries.is_empty() {
            return Err(refuse_gate(&format!(
                "approve plan refused: build plan {} (>= SDD2_MOC) has 0 verification entries (`Req: M<k>` + `Test:` or DoD `Q<n>`).",
                rel
            )));
        }
    }
    let (_lp, core_sha) = crate::storage::mint_spec_ledger(root, slug, rel, sha).map_err(|e| refuse_gate(&e))?;
    Ok(Some(core_sha))
}

/// Aligned SDD 2.0 plan gate shared between `plan --check-all` and `approve plan`.
pub fn check_plan_parity_with_approve(
    root: &Path,
    rel: &str,
    spec_from_state: Option<&Path>,
    work_kind: &str,
    lane: Option<&str>,
    legacy: bool,
) -> Result<(), Vec<String>> {
    if legacy {
        return Ok(());
    }
    let plan_path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
    if !plan_path.is_file() {
        return Err(vec![format!("Plan file not found: {}", rel)]);
    }
    let Ok(raw_text) = fs::read_to_string(&plan_path) else {
        return Err(vec![format!("Cannot read plan file: {}", rel)]);
    };
    let mut errs = Vec::new();
    if let Err(mut r15_errs) = crate::cli::doc_lint_cmd::r15_check_plan_file(&plan_path) {
        errs.append(&mut r15_errs);
    }
    if let Err(mut op_errs) = crate::cli::plan_cmd::parse_protected_ops_section(&raw_text) {
        errs.append(&mut op_errs);
    }
    collect_plan_check_all_and_2b_errors(root, rel, &plan_path, &raw_text, spec_from_state, work_kind, lane, &mut errs);
    if errs.is_empty() { Ok(()) } else { Err(errs) }
}

fn collect_plan_check_all_and_2b_errors(
    root: &Path,
    rel: &str,
    plan_path: &Path,
    raw_text: &str,
    spec_from_state: Option<&Path>,
    work_kind: &str,
    lane: Option<&str>,
    errs: &mut Vec<String>,
) {
    let plan_lines: Vec<String> = raw_text.lines().map(str::to_string).collect();
    let spec_resolved = spec_from_state
        .map(Path::to_path_buf)
        .or_else(|| crate::cli::plan_cmd::resolve_plan_spec_path(&plan_lines, plan_path, root, None));
    let spec_arg_str = spec_resolved.as_ref().map(|p| p.to_string_lossy().into_owned());
    let root_str = root.to_string_lossy().into_owned();
    let (_rc, mut all_errs) = crate::cli::plan_cmd::check_all(rel, Some(&root_str), spec_arg_str.as_deref(), root);
    errs.append(&mut all_errs);
    match spec_resolved {
        Some(ref p) if !p.is_file() => errs.push(format!("Referenced Spec file not found on disk: {}", p.display())),
        Some(ref abs_spec) if work_kind != "investigate" => {
            if let Err(mut e2b) = crate::cli::plan_cmd::check_spec_2b_covers_plan_cham(abs_spec, plan_path) {
                errs.append(&mut e2b);
            }
        }
        _ => {}
    }
    if work_kind != "investigate" && lane == Some("full") {
        let (_allowed, entries) = crate::storage::extract_plan_ledger_spec(raw_text);
        if entries.is_empty() {
            errs.push(format!("build plan {} (>= SDD2_MOC) has 0 verification entries (`Req: M<k>` + `Test:` or DoD `Q<n>`).", rel));
        }
    }
}

pub(super) fn sdd2_approve_plan_gate(
    root: &Path,
    state: &Value,
    parsed: &ApproveArgs,
    rel_opt: Option<&str>,
    actual_sha: Option<&str>,
) -> Result<Option<String>, i32> {
    let Some(slug) = active_req_str(state) else { return Ok(None) };
    if parsed.target != "plan" || !crate::storage::is_sdd2_slug(Some(slug)) {
        return Ok(None);
    }
    let Some(rel) = rel_opt.filter(|s| !s.is_empty()) else { return Ok(None) };
    let plan_path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
    if !parsed.legacy && plan_path.is_file() {
        let spec_from_state = state.get("spec_file").and_then(Value::as_str).filter(|s| !s.is_empty()).map(|s| {
            let p = Path::new(s);
            if p.is_absolute() { p.to_path_buf() } else { root.join(p) }
        });
        let raw_text = fs::read_to_string(&plan_path).unwrap_or_default();
        let mut errs = Vec::new();
        collect_plan_check_all_and_2b_errors(
            root, rel, &plan_path, &raw_text, spec_from_state.as_deref(),
            effective_work_kind(state, false), effective_lane(state, false), &mut errs,
        );
        if !errs.is_empty() {
            for err in &errs {
                eprintln!("{}", err);
            }
            return Err(refuse_gate(&format!("approve plan refused by SDD 2.0 check-all/§2b gate on {}.", rel)));
        }
    }
    mint_sdd2_ledger_for_approve(root, state, slug, rel, &plan_path, actual_sha)
}

pub(super) fn run_approve_gates(
    root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
    rel_opt: Option<&str>,
    actual_sha: Option<&str>,
) -> Result<(Option<PreApproveFields>, Option<String>), i32> {
    if parsed.target == "quick" {
        let rc = check_brief_interview_gate(root, state, "approve quick", parsed.no_ask_reason.as_deref());
        if rc != 0 {
            return Err(rc);
        }
    }
    if matches!(parsed.target.as_str(), "plan" | "quick") {
        let cand_plan = state
            .get("plan_file")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .or_else(|| rel_opt.map(str::to_string))
            .or_else(|| active_req_str(state).map(|r| format!("docs/tdq/plan/{}.md", r)));
        if let Some(ref p) = cand_plan {
            check_r15_plan_gate(root, p, effective_lane(state, false))?;
        }
    }
    run_approve_r14_gate(root, state, &parsed.target, parsed.bo_qua_do.as_deref())?;
    run_approve_archify_gate(root, state, &parsed.target, parsed.bo_qua_archify.as_deref())?;
    sdd2_approve_spec_lint_gate(root, state, parsed, rel_opt)?;
    let ledger_sha = sdd2_approve_plan_gate(root, state, parsed, rel_opt, actual_sha)?;
    let pre = compute_preapprove_fields(root, state, parsed, true)?;
    Ok((pre, ledger_sha))
}

pub(super) fn cmd_approve(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let parsed = match parse_approve_args(args) {
        Ok(p) => p,
        Err(rc) => return rc,
    };
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => {
            warn_log("No state yet — building the default state then recording the approval. Run init first.");
            default_state_value()
        }
        Err(rc) => return rc,
    };
    if parsed.legacy && crate::storage::is_sdd2_slug(active_req_str(&state)) {
        return refuse_gate("--legacy is restricted to historical requests prior to SDD2_MOC (2026-12-14-0000) and cannot be used on this request.");
    }
    let reapproved = state.get(format!("{}_approved", parsed.target)).and_then(|v| v.as_bool()) == Some(true);
    if let Some(rc) = handle_already_approved(root, default_root, &mut state, &parsed) {
        return rc;
    }
    let (rel_opt, actual_sha, assurance) = match check_approve_preconditions(root, &mut state, &parsed) {
        Ok(res) => res,
        Err(rc) => return rc,
    };
    let (preapprove, ledger_sha) = match run_approve_gates(root, &mut state, &parsed, rel_opt.as_deref(), actual_sha.as_deref()) {
        Ok(res) => res,
        Err(rc) => return rc,
    };
    let settled_mode = resolve_approve_mode(root, &state, &parsed);
    let now = now_iso_offset();
    let ctx = ApprovalCtx {
        rel_opt: rel_opt.as_deref(),
        actual_sha: actual_sha.as_deref(),
        assurance,
        settled_mode,
        now: &now,
        preapprove: preapprove.as_ref(),
        ledger_sha: ledger_sha.as_deref(),
    };
    record_approval_fields(&mut state, &parsed, &ctx);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    print_approve_confirmation(root, &state, &parsed.target, &now, settled_mode, reapproved);
    0
}

pub(super) fn print_approve_confirmation(root: &Path, state: &Value, target: &str, now: &str, settled_mode: Option<&str>, reapproved: bool) {
    let extra = settled_mode.map(|m| format!(", mode {}", m)).unwrap_or_default();
    let banner = if active_req_str(state).is_some() {
        format!(" · {}", two_hat_banner_rs(root, state))
    } else {
        String::new()
    };
    if reapproved {
        println!("✅ {} changed since the previous approval — recorded the user's re-approval at {}{}, sha256 updated.{}", target, now, extra, banner);
    } else {
        println!("✅ Recorded the user's approval of {} at {}{}.{}", target, now, extra, banner);
    }
}

