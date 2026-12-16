use crate::cli::DELEGATE_EXIT;
use regex::Regex;
use serde_json::{json, Map, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use super::schema::*;
use super::time_utils::now_iso_offset;

pub(super) fn parse_set_value(raw: &str) -> Value {
    match raw.to_ascii_lowercase().as_str() {
        "null" => Value::Null,
        "true" => Value::Bool(true),
        "false" => Value::Bool(false),
        _ => Value::String(raw.to_string()),
    }
}

pub(super) fn is_downgrade_locked(state: &Value) -> bool {
    state.get("downgrade_locked").and_then(|v| v.as_bool()) == Some(true)
        || !state.get("escalated_from_investigate").is_none_or(|v| v.is_null())
}

pub(super) fn any_approved(state: &Value) -> bool {
    ["spec_approved", "plan_approved", "quick_approved"]
        .iter()
        .any(|k| state.get(k).and_then(|v| v.as_bool()) == Some(true))
}

pub(super) fn validate_work_kind_set(state: &Value, value: &Value) -> Result<&'static str, i32> {
    let new_kind = normalize_work_kind_val(Some(value), true);
    let old_kind = effective_work_kind(state, false);
    if new_kind == old_kind {
        return Ok(new_kind);
    }
    if new_kind == "investigate" && is_downgrade_locked(state) {
        return Err(fail_syntax("Cannot downgrade work_kind to 'investigate' when zero-downgrade lock is active."));
    }
    let phase = effective_phase(state, false);
    let locked_phase = matches!(phase, "spec" | "plan" | "mode" | "implement" | "qc" | "report");
    if active_req_str(state).is_some() && (locked_phase || any_approved(state)) {
        if old_kind == "investigate" && new_kind == "build" {
            return Err(fail_syntax(
                "Cannot switch work_kind from 'investigate' to 'build' via `set` mid-flight. Use: python3 scripts/tdq_state.py escalate-to-build --by \"<user words>\" [--inline-fix]",
            ));
        }
        return Err(fail_syntax("Cannot switch work_kind from 'build' to 'investigate' after spec/plan approval or past analyze."));
    }
    info_log(&format!("work_kind: {} -> {}", old_kind, new_kind));
    Ok(new_kind)
}

pub(super) fn check_worktree_open(cwd: &Path, state: &Value) -> i32 {
    let path = cwd.join("docs").join("tdq").join("worktrees.json");
    let Ok(raw) = fs::read_to_string(&path) else { return 0; };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else { return 0; };
    let Some(rows) = val.get("dong").and_then(|v| v.as_array()) else { return 0; };
    let slug = active_req_str(state);
    let open: Vec<String> = rows
        .iter()
        .filter(|r| {
            r.get("trang_thai").and_then(|v| v.as_str()) == Some("mo")
                && slug.is_none_or(|s| r.get("slug").and_then(|v| v.as_str()) == Some(s))
        })
        .map(|r| {
            format!(
                "{} ({})",
                r.get("ma_task").and_then(|v| v.as_str()).unwrap_or(""),
                r.get("duong_dan").and_then(|v| v.as_str()).unwrap_or("")
            )
        })
        .collect();
    if open.is_empty() {
        return 0;
    }
    fail_syntax(&format!(
        "{} worktree(s) still open: {}. Clean them up first: python3 scripts/tdq_team.py sweep --clean",
        open.len(),
        open.join(", ")
    ))
}

pub fn archify_required(state: &Value) -> bool {
    let Some(slug) = active_req_str(state) else {
        return false;
    };
    let bytes = slug.as_bytes();
    bytes.len() >= 15
        && bytes[4] == b'-'
        && bytes[7] == b'-'
        && bytes[10] == b'-'
        && slug[..15] >= *ARCHIFY_MOC
}

pub(super) fn verify_report_sections(rep_path: &Path, rep_rel: &str) -> i32 {
    if !rep_path.is_file() {
        return fail_syntax(&format!("Report file not found: {}. Write report before closing to idle.", rep_rel));
    }
    let Ok(raw) = fs::read_to_string(rep_path) else {
        return fail_syntax(&format!("Cannot read report file {}", rep_rel));
    };
    let lower = raw.trim_start_matches('\u{feff}').to_lowercase();
    let reqs: [(&[&str], &str); 4] = [
        (&["trước request", "before request"], "Trước request / Before request"), // i18n-allow
        (&["sau request", "after request"], "Sau request / After request"), // i18n-allow
        (
            &["đã test", "what was tested", "phương pháp kiểm chứng", "verification method"], // i18n-allow
            "Đã test / What was tested", // i18n-allow
        ),
        (
            &["kết quả test", "test result", "kết quả kiểm chứng", "verification result", "phát hiện chi tiết", "detailed findings"], // i18n-allow
            "Kết quả test / Test result", // i18n-allow
        ),
    ];
    let missing: Vec<&str> = reqs
        .iter()
        .filter(|(aliases, _)| !aliases.iter().any(|a| lower.contains(a)))
        .map(|(_, lbl)| *lbl)
        .collect();
    if missing.is_empty() {
        0
    } else {
        fail_syntax(&format!("Report {} is missing required section(s):\n  - {}", rep_rel, missing.join("\n  - ")))
    }
}

pub fn verify_archify_gate_result(project: &Path, doc_arg: &str, man_arg: &str) -> (String, Vec<String>) {
    let res = crate::cli::archify_status::verify_document_and_manifest(doc_arg, man_arg, project);
    let status = res
        .get("status")
        .and_then(Value::as_str)
        .unwrap_or("invalid")
        .to_string();
    let reasons = res
        .get("reasons")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    (status, reasons)
}

pub(super) fn is_report_archify_waived(state: &Value) -> bool {
    let Some(obj) = state.get("archify_bo_qua").and_then(Value::as_object) else {
        return false;
    };
    obj.get("cong").and_then(Value::as_str) == Some("report")
        && obj
            .get("ly_do")
            .and_then(Value::as_str)
            .is_some_and(|s| !s.trim().is_empty())
}

pub(super) fn check_report_before_idle(cwd: &Path, state: &mut Value, bo_qua_archify: Option<&str>) -> i32 {
    let approved = state.get("spec_approved").and_then(|v| v.as_bool()) == Some(true)
        || state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true);
    if !archify_required(state) || !approved {
        return 0;
    }
    let slug = active_req_str(state).unwrap_or("").to_string();
    let rep_rel = format!("docs/tdq/reports/{}.md", slug);
    let rc = verify_report_sections(&cwd.join(&rep_rel), &rep_rel);
    if rc != 0 {
        return rc;
    }
    if is_report_archify_waived(state) {
        return 0;
    }
    if let Some(reason) = bo_qua_archify.map(str::trim).filter(|s| !s.is_empty()) {
        let truncated: String = reason.chars().take(BY_MAX).collect();
        state.as_object_mut().unwrap().insert(
            "archify_bo_qua".to_string(),
            json!({ "ly_do": truncated, "at": now_iso_offset(), "cong": "report" }),
        );
        warn_log("Archify report gate skipped via --bo-qua-archify on set phase=idle.");
        return 0;
    }
    let man_rel = format!("docs/tdq/reports/{}.manifest.json", slug);
    let (status, reasons) = verify_archify_gate_result(cwd, &rep_rel, &man_rel);
    if status == "current" {
        return 0;
    }
    eprintln!("Refusal: Report {} Archify diagram is missing or not current (status: {}).", rep_rel, status);
    for r in reasons {
        eprintln!("  - {}", r);
    }
    eprintln!("Render report command: tdq archify render --candidate <cand> --out docs/tdq/reports/{}.html --document {} --type drilldown", slug, rep_rel);
    warn_log(&format!("set phase=idle refused by Archify report gate ({}): {}", status, man_rel));
    1
}

pub(super) fn slug_at_least_r21(slug: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    re.is_match(slug) && slug.is_char_boundary(15) && &slug[..15] >= R21_MOC
}

pub(super) fn normalize_no_ask_reason(raw: &str) -> Result<String, i32> {
    let clean = raw.trim().to_ascii_lowercase();
    if matches!(clean.as_str(), "prd" | "deterministic" | "followup") {
        Ok(clean)
    } else {
        Err(fail_syntax("Invalid --no-ask-reason (expected prd|deterministic|followup)."))
    }
}


pub(super) fn normalize_lexical(p: &Path) -> PathBuf {
    use std::path::Component;
    let mut out = PathBuf::new();
    for comp in p.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => { out.pop(); }
            other => out.push(other.as_os_str()),
        }
    }
    out
}

pub(super) fn brief_matches_active_slug(cwd: &Path, slug: &str, brief_rel: &str) -> bool {
    let expected = cwd.join("docs").join("tdq").join("brief").join(format!("{}.md", slug));
    let actual = if Path::new(brief_rel).is_absolute() {
        PathBuf::from(brief_rel)
    } else {
        cwd.join(brief_rel)
    };
    if normalize_lexical(&actual) == normalize_lexical(&expected) {
        return true;
    }
    match (fs::canonicalize(&actual), fs::canonicalize(&expected)) {
        (Ok(a), Ok(e)) => a == e,
        _ => false,
    }
}

pub(super) fn check_brief_exists_for_set(cwd: &Path, state: &Value, brief_rel: &str) -> Result<(), i32> {
    let Some(slug) = active_req_str(state) else { return Ok(()); };
    if brief_rel.is_empty() || !slug_at_least_r21(slug) {
        return Ok(());
    }
    if !brief_matches_active_slug(cwd, slug, brief_rel) {
        return Err(refuse_gate(&format!(
            "brief_file must point to docs/tdq/brief/{}.md for active_request {} (got: {}).",
            slug, slug, brief_rel
        )));
    }
    let path = if Path::new(brief_rel).is_absolute() {
        PathBuf::from(brief_rel)
    } else {
        cwd.join(brief_rel)
    };
    if !path.is_file() {
        return Err(refuse_gate(&format!(
            "Brief file not found on disk: {}. Write docs/tdq/brief/{}.md before registering brief_file.",
            brief_rel, slug
        )));
    }
    Ok(())
}

pub(super) fn check_chat_turn_or_exemption(
    cwd: &Path,
    slug: &str,
    brief_rel: &str,
    text: &str,
    gate_name: &str,
    no_ask_reason: Option<&str>,
) -> i32 {
    let (turns, _) = crate::storage::sum_analyze_chat_stats(cwd, slug);
    if turns >= 1 {
        return 0;
    }
    let skip = crate::cli::doc_lint_cmd::parse_interview_skip(text);
    if let Some(reason_kind) = no_ask_reason {
        if skip.as_ref().is_some_and(|(k, _)| k == reason_kind) {
            info_log(&format!("{}: verified exemption --no-ask-reason {} matched {}.", gate_name, reason_kind, brief_rel));
            return 0;
        }
        return refuse_gate(&format!(
            "{} refused: --no-ask-reason {} requires a matching `<!-- interview-skip: {} — <reason >= 20 chars> -->` tag and >= 2 entries in `### Giả định & Bẫy` inside {}.", // i18n-allow
            gate_name, reason_kind, reason_kind, brief_rel
        ));
    }
    if let Some((skip_kind, _)) = skip {
        return refuse_gate(&format!(
            "{} refused: analyze_chat_turns == 0 for {}. Brief declares `<!-- interview-skip: {} -->` — rerun with `--no-ask-reason {}` or complete >= 1 plain-chat interview turn.",
            gate_name, slug, skip_kind, skip_kind
        ));
    }
    refuse_gate(&format!(
        "{} refused: analyze_chat_turns == 0 for {}. Conduct >= 1 plain-chat interview round with the user, OR record a Verified Exemption (`<!-- interview-skip: prd|deterministic|followup — <reason >= 20 chars> -->` + >= 2 risks in `### Giả định & Bẫy`) and pass `--no-ask-reason <type>`.", // i18n-allow
        gate_name, slug
    ))
}

pub(super) fn check_brief_interview_gate(cwd: &Path, state: &Value, gate_name: &str, no_ask_reason: Option<&str>) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0; };
    if !slug_at_least_r21(slug) {
        return 0;
    }
    let brief_rel = state.get("brief_file").and_then(|v| v.as_str()).map(str::trim).unwrap_or("");
    if brief_rel.is_empty() {
        return refuse_gate(&format!(
            "{} refused: brief_file is not registered for {}. Write docs/tdq/brief/{}.md and run: tdq state set brief_file=docs/tdq/brief/{}.md",
            gate_name, slug, slug, slug
        ));
    }
    if !brief_matches_active_slug(cwd, slug, brief_rel) {
        return refuse_gate(&format!(
            "{} refused: brief_file must point to docs/tdq/brief/{}.md for {} (got: {}).",
            gate_name, slug, slug, brief_rel
        ));
    }
    let brief_path = if Path::new(brief_rel).is_absolute() { PathBuf::from(brief_rel) } else { cwd.join(brief_rel) };
    if !brief_path.is_file() {
        return refuse_gate(&format!(
            "{} refused: Brief file not found on disk: {}. Write docs/tdq/brief/{}.md first.",
            gate_name, brief_rel, slug
        ));
    }
    let Ok(text) = fs::read_to_string(&brief_path) else {
        return refuse_gate(&format!("{} refused: Cannot read Brief file: {}.", gate_name, brief_rel));
    };
    let lines: Vec<String> = text.lines().map(str::to_string).collect();
    let errs = crate::cli::doc_lint_cmd::check_brief_r21_lines(&lines, brief_rel, true);
    if !errs.is_empty() {
        for (line_no, msg) in &errs {
            eprintln!("{}:{}: [R21] {}", brief_rel, line_no, msg);
        }
        return refuse_gate(&format!("{} refused by R21 Brief gate: fix the Brief findings above before continuing.", gate_name));
    }
    check_chat_turn_or_exemption(cwd, slug, brief_rel, &text, gate_name, no_ask_reason)
}

pub(super) fn plan_open_task_count(cwd: &Path, state: &Value) -> usize {
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    let has_explicit = typed.plan_file.as_deref().map(str::trim).is_some_and(|s| !s.is_empty());
    if !has_explicit && effective_lane(state, false) != Some("quick") {
        return 0;
    }
    let tick = crate::storage::read_plan_tick_state(cwd, &typed);
    if !tick.exists {
        return 0;
    }
    tick.total.saturating_sub(tick.done_count)
}

pub(super) fn has_nonempty_qc_report(cwd: &Path, slug: &str) -> bool {
    let qc_path = cwd.join("docs").join("tdq").join("qc").join(format!("{}.md", slug));
    qc_path.is_file()
        && fs::read_to_string(&qc_path)
            .map(|s| !s.trim().is_empty())
            .unwrap_or(false)
}

pub(super) fn is_exec_approved(state: &Value) -> bool {
    state.get("plan_approved").and_then(Value::as_bool) == Some(true)
        || state.get("quick_approved").and_then(Value::as_bool) == Some(true)
}

pub(super) fn is_disallowed_nhanh_goc_ref(s: &str) -> bool {
    crate::storage::is_disallowed_self_head_ref(s)
}

/// Compute SHA-256 over git status + diffs + untracked files, excluding `docs/tdq/` and `docs/workinglog/`.
pub fn compute_worktree_diff_sha256(cwd: &Path) -> Option<String> {
    crate::storage::capture_worktree_diff_snapshot(cwd).map(|s| s.global_diff_sha256)
}

fn entry_is_cone_eligible(entry: &crate::storage::SpecLedgerEntry) -> bool {
    !entry.kind.eq_ignore_ascii_case("Q") && !entry.id.to_ascii_uppercase().starts_with('Q')
}

fn trimmed_nonempty_str(val: Option<&Value>) -> Option<&str> {
    val.and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty())
}

fn entry_diff_valid(
    cwd: &Path,
    entry: &crate::storage::SpecLedgerEntry,
    rec: &Map<String, Value>,
    snap: Option<&crate::storage::WorktreeDiffSnapshot>,
) -> bool {
    let is_cone = entry_is_cone_eligible(entry);
    if !is_cone && rec.contains_key("cone_diff_sha256") {
        return false;
    }
    let Some(s) = snap else {
        return true;
    };
    let global = s.global_diff_sha256.as_str();
    if global.is_empty() {
        return false;
    }
    if !is_cone {
        return trimmed_nonempty_str(rec.get("worktree_diff_sha256")) == Some(global);
    }
    if rec.contains_key("cone_diff_sha256") {
        let Some(cone_exp) = crate::storage::compute_cone_diff_sha256_for_entry(
            cwd,
            &entry.allowed_files,
            &entry.related_tests,
            Some(s),
        ) else {
            return false;
        };
        return trimmed_nonempty_str(rec.get("cone_diff_sha256")) == Some(cone_exp.as_str());
    }
    if rec.contains_key("worktree_diff_sha256") {
        return trimmed_nonempty_str(rec.get("worktree_diff_sha256")) == Some(global);
    }
    false
}

fn entry_receipt_valid(
    cwd: &Path,
    entry: &crate::storage::SpecLedgerEntry,
    snap: Option<&crate::storage::WorktreeDiffSnapshot>,
) -> bool {
    let Some(rec) = entry.receipt.as_ref().and_then(Value::as_object) else {
        return false;
    };
    if rec.get("exit").and_then(Value::as_i64) != Some(0) || trimmed_nonempty_str(rec.get("output_sha256")).is_none() {
        return false;
    }
    let cur_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let rec_head = trimmed_nonempty_str(rec.get("git_head")).unwrap_or("");
    if snap.is_some() && !cur_head.is_empty() {
        if rec_head != cur_head {
            return false;
        }
    } else if !rec_head.is_empty() {
        return false;
    }
    entry_diff_valid(cwd, entry, rec, snap)
}

fn read_guard_allowed_base(
    cwd: &Path,
    state: &Value,
    lpath: &Path,
) -> Result<Option<Vec<String>>, i32> {
    if lpath.is_file() {
        let raw = fs::read_to_string(lpath)
            .map_err(|e| refuse_gate(&format!("Corrupt spec-ledger at {}: {e}", lpath.display())))?;
        let ledger: crate::storage::SpecLedger = serde_json::from_str(&raw)
            .map_err(|e| refuse_gate(&format!("Corrupt spec-ledger at {}: {e}", lpath.display())))?;
        return Ok(Some(ledger.allowed_files));
    }
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    crate::storage::read_plan_allowed_files_for_guard(cwd, &typed).map_err(|e| refuse_gate(&e))
}

fn read_qc_round_targets_for_gate(cwd: &Path, state: &Value, slug: &str, phase: &str) -> Vec<String> {
    if !matches!(phase, "qc" | "report") {
        return Vec::new();
    }
    let plan_rel = state
        .get("plan_file")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from)
        .unwrap_or_else(|| format!("docs/tdq/plan/{slug}.md"));
    let Some(rel) = crate::storage::resolve_rel_within_workspace(&plan_rel, cwd) else {
        return Vec::new();
    };
    let Ok(txt) = fs::read_to_string(cwd.join(rel)) else {
        return Vec::new();
    };
    crate::storage::extract_plan_qc_round_files(&txt, Some(cwd)).0
}

fn ssot_provenance_ok_for_gate(cwd: &Path, changed_paths: &[String]) -> bool {
    let lows: Vec<String> = changed_paths.iter().map(|p| p.trim().replace('\\', "/").to_ascii_lowercase()).collect();
    let need_arch = lows.iter().any(|p| p.starts_with("docs/architecture/"));
    let need_bgt = lows.iter().any(|p| matches!(p.as_str(), "scripts/defaults/token-budget.json" | "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json"));
    if !need_arch && !need_bgt {
        return false;
    }
    let exe = std::env::current_exe().ok();
    let root_s = cwd.to_string_lossy().into_owned();
    if need_arch {
        let ok_arch = exe.as_ref().is_some_and(|bin| {
            std::process::Command::new(bin)
                .args(["cli", "archify", "verify", "--project", &root_s, "--json"])
                .stdin(std::process::Stdio::null())
                .output()
                .is_ok_and(|o| o.status.success())
        });
        if !ok_arch {
            return false;
        }
    }
    if need_bgt {
        let ok_bgt = exe.as_ref().is_some_and(|bin| {
            std::process::Command::new(bin)
                .args(["cli", "token-budget", "--kiem", "--goc", &root_s])
                .stdin(std::process::Stdio::null())
                .output()
                .is_ok_and(|o| o.status.success())
        });
        let primary = fs::read_to_string(cwd.join("docs/tdq/token-budget.json")).ok().map(|s| s.replace("\r\n", "\n"));
        let mirror_ok = primary.as_ref().is_some_and(|base| {
            ["scripts/defaults/token-budget.json", "plugins/tdq-workflow-agy/scripts/defaults/token-budget.json"]
                .iter()
                .all(|m| !cwd.join(m).is_file() || fs::read_to_string(cwd.join(m)).unwrap_or_default().replace("\r\n", "\n") == *base)
        });
        if !ok_bgt || !mirror_ok {
            return false;
        }
    }
    true
}

fn append_scope_warnings_jsonl(cwd: &Path, slug: &str, warnings: &[crate::storage::ScopeWarningRecord]) {
    if warnings.is_empty() || slug.is_empty() {
        return;
    }
    let wpath = cwd.join("docs").join("tdq").join("artifacts").join(slug).join("scope-warnings.jsonl");
    if let Some(par) = wpath.parent() {
        let _ = fs::create_dir_all(par);
    }
    if let Ok(mut fh) = fs::OpenOptions::new().create(true).append(true).open(&wpath) {
        use std::io::Write;
        for w in warnings {
            if let Ok(line) = serde_json::to_string(w) {
                let _ = writeln!(fh, "{line}");
            }
        }
    }
}

pub(super) fn check_git_diff_scope_state(cwd: &Path, state: &Value) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0 };
    if effective_work_kind(state, false) != "build" || !cwd.join(".git").exists() { return 0; }
    let lpath = crate::storage::spec_ledger_path(cwd, slug);
    if !(crate::storage::is_sdd2_slug(Some(slug)) || lpath.is_file()) { return 0; }
    let base_ref = state.get("nhanh_goc").and_then(Value::as_str).map(str::trim).unwrap_or("");
    if !base_ref.is_empty() && (is_disallowed_nhanh_goc_ref(base_ref) || !crate::storage::is_valid_git_commit_ref(cwd, base_ref)) {
        return refuse_gate(&format!("Invalid or unresolved nhanh_goc '{base_ref}' in git repository; cannot verify git diff scope."));
    }
    let allowed = match read_guard_allowed_base(cwd, state, &lpath) { Ok(Some(list)) => list, Ok(None) => return 0, Err(rc) => return rc };
    if allowed.is_empty() && effective_lane(state, false) == Some("quick") && !lpath.is_file() { return 0; }
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    let phase = effective_phase(state, false);
    let ssot_ok = ssot_provenance_ok_for_gate(cwd, &crate::storage::collect_git_changed_paths(cwd, base_ref, "HEAD", true));
    let rep = crate::storage::evaluate_git_diff_scope(
        cwd, base_ref, "HEAD", true, phase, slug, &allowed,
        &crate::storage::extract_lech_scope_targets(&typed.lech_spec),
        &crate::storage::extract_lech_hub_scope_targets(&typed.lech_spec),
        &read_qc_round_targets_for_gate(cwd, state, slug, phase), ssot_ok,
    );
    append_scope_warnings_jsonl(cwd, slug, &rep.warnings);
    if !rep.hub_backup_required.is_empty() {
        let preview = rep.hub_backup_required.iter().take(5).cloned().collect::<Vec<_>>().join(", ");
        return refuse_gate(&format!("Undeclared CORE_HUB_FILES changed outside Chạm: ({preview}). Run: tdq state lech hub-backup --file {} --reason \"<reason>\"", rep.hub_backup_required[0]));
    }
    if rep.blocking.is_empty() { return 0; }
    let preview = rep.blocking.iter().take(5).cloned().collect::<Vec<_>>().join(", ");
    refuse_gate(&format!("Undeclared product file(s) changed outside Chạm:/Sinh ra: ({preview}). Run: tdq state lech add --kind scope --target {} --ly-do \"<reason>\"", rep.blocking[0]))
}

fn matching_waiver_item<'a>(state: &'a Value, eid: &str) -> Option<&'a Map<String, Value>> {
    let items = state.get("lech_spec").and_then(Value::as_array)?;
    for item in items {
        let Some(obj) = item.as_object() else { continue };
        if obj.get("trang_thai").and_then(Value::as_str) != Some("duyet") {
            continue;
        }
        let Some(wk) = obj.get("waiver_kind").and_then(Value::as_str) else { continue };
        if !matches!(wk, "threshold_delta" | "scope_filter") {
            continue;
        }
        let le_id = trimmed_nonempty_str(obj.get("ledger_entry_id"));
        let matches_id = le_id == Some(eid)
            || (le_id.is_none()
                && obj.get("kind").and_then(Value::as_str) == Some("metric")
                && trimmed_nonempty_str(obj.get("q")).is_some_and(|q| q.eq_ignore_ascii_case(eid)));
        if matches_id {
            return Some(obj);
        }
    }
    None
}

fn waiver_id_matches(rec: &Map<String, Value>, waiver: &Map<String, Value>) -> bool {
    let scalar = |val: Option<&Value>| -> Option<String> {
        let v = val?;
        let s = if let Some(n) = v.as_u64() {
            n.to_string()
        } else if let Some(n) = v.as_i64() {
            n.to_string()
        } else {
            v.as_str()?.trim().to_string()
        };
        (!s.is_empty()).then_some(s)
    };
    matches!((scalar(waiver.get("id")), scalar(rec.get("waiver_id"))), (Some(w), Some(r)) if w == r)
}

fn entry_waiver_receipt_valid(
    cwd: &Path,
    entry: &crate::storage::SpecLedgerEntry,
    state: &Value,
    snap: Option<&crate::storage::WorktreeDiffSnapshot>,
) -> bool {
    use sha2::{Digest, Sha256};

    let Some(waiver) = matching_waiver_item(state, &entry.id) else { return false };
    let (Some(fcmd), Some(fsha)) = (
        entry.fallback_cmd.as_deref().map(str::trim).filter(|s| !s.is_empty()),
        entry.fallback_cmd_sha256.as_deref().map(str::trim).filter(|s| !s.is_empty()),
    ) else {
        return false;
    };
    if format!("{:x}", Sha256::digest(fcmd.as_bytes())) != fsha {
        return false;
    }
    let Some(rec) = entry.fallback_receipt.as_ref().and_then(Value::as_object) else {
        return false;
    };
    if rec.get("exit").and_then(Value::as_i64) != Some(0)
        || trimmed_nonempty_str(rec.get("output_sha256")).is_none()
        || trimmed_nonempty_str(rec.get("cmd_sha256")) != Some(fsha)
        || !waiver_id_matches(rec, waiver)
    {
        return false;
    }
    let cur_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let rec_head = trimmed_nonempty_str(rec.get("git_head")).unwrap_or("");
    if snap.is_some() && !cur_head.is_empty() {
        if rec_head != cur_head {
            return false;
        }
    } else if !rec_head.is_empty() {
        return false;
    }
    entry_diff_valid(cwd, entry, rec, snap)
}

fn capture_report_diff_snapshot(cwd: &Path) -> Result<Option<crate::storage::WorktreeDiffSnapshot>, i32> {
    if !cwd.join(".git").exists() {
        return Ok(None);
    }
    match crate::storage::capture_worktree_diff_snapshot(cwd) {
        Some(s) => Ok(Some(s)),
        None => Err(refuse_gate(
            "Cannot enter phase=report: failed to compute git worktree diff snapshot (fail-closed SPE-6).",
        )),
    }
}

pub fn check_report_ledger_gate(cwd: &Path, state: &Value) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0 };
    if effective_work_kind(state, false) != "build" || !crate::storage::is_sdd2_slug(Some(slug)) {
        return 0;
    }
    let lpath = crate::storage::spec_ledger_path(cwd, slug);
    if effective_lane(state, false) == Some("quick") && !lpath.is_file() {
        return 0;
    }
    if !lpath.is_file() {
        return refuse_gate(&format!(
            "Cannot enter phase=report: missing authoritative spec-ledger {}; re-run `approve plan`.",
            lpath.display()
        ));
    }
    let ledger = match fs::read_to_string(&lpath).and_then(|r| serde_json::from_str::<crate::storage::SpecLedger>(&r).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))) {
        Ok(l) => l,
        Err(e) => return refuse_gate(&format!("Cannot enter phase=report: invalid spec-ledger ({e}).")),
    };
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    if let Err(err) = crate::storage::verify_ledger_against_state_and_plan(cwd, &typed, &ledger) {
        return refuse_gate(&format!("Cannot enter phase=report: {err}"));
    }
    let snap = match capture_report_diff_snapshot(cwd) {
        Ok(s) => s,
        Err(rc) => return rc,
    };
    let unverified: Vec<String> = ledger
        .entries
        .iter()
        .filter(|e| !entry_receipt_valid(cwd, e, snap.as_ref()) && !entry_waiver_receipt_valid(cwd, e, state, snap.as_ref()))
        .map(|e| e.id.clone())
        .collect();
    if unverified.is_empty() {
        0
    } else {
        refuse_gate(&format!(
            "Cannot enter phase=report: unverified or stale spec-ledger entry/entries (git_head/worktree_diff mismatch): {}. Run: tdq verify {}",
            unverified.join(", "),
            unverified[0]
        ))
    }
}

pub(super) fn check_qc_phase_gate(cwd: &Path, state: &Value, has_active: bool, work_kind: &str) -> i32 {
    let rc = check_worktree_open(cwd, state);
    if rc != 0 || !has_active || work_kind == "investigate" {
        return rc;
    }
    if !is_exec_approved(state) {
        return refuse_gate("Cannot enter phase=qc on build request: plan_approved or quick_approved is required.");
    }
    let open_tasks = plan_open_task_count(cwd, state);
    if open_tasks > 0 {
        return refuse_gate(&format!("Cannot enter phase=qc: {} open task(s) remain in plan_file.", open_tasks));
    }
    check_git_diff_scope_state(cwd, state)
}

pub(super) fn check_report_phase_gate(cwd: &Path, state: &Value, work_kind: &str) -> i32 {
    if work_kind != "investigate" && !is_exec_approved(state) {
        return refuse_gate("Cannot enter phase=report on build request: plan_approved or quick_approved is required.");
    }
    let slug = active_req_str(state).unwrap_or("");
    if !has_nonempty_qc_report(cwd, slug) {
        return refuse_gate(&format!("Cannot enter phase=report: QC report docs/tdq/qc/{}.md is missing or empty.", slug));
    }
    let rc_scope = check_git_diff_scope_state(cwd, state);
    if rc_scope != 0 {
        return rc_scope;
    }
    check_report_ledger_gate(cwd, state)
}

pub(super) fn check_phase_execution_gates(cwd: &Path, state: &Value, new_phase: &str) -> i32 {
    let has_active = active_req_str(state).is_some();
    let work_kind = effective_work_kind(state, false);
    if new_phase == "implement" && has_active {
        if !is_exec_approved(state) {
            let msg = if work_kind == "investigate" {
                "Cannot enter phase=implement without approved plan/quick (`approve plan` or `approve quick`); investigate workflows can move directly from analyze to phase=qc."
            } else {
                "Cannot enter phase=implement: plan_approved or quick_approved is required (`approve plan` or `approve quick`)."
            };
            return refuse_gate(msg);
        }
        if state.get("plan_approved").and_then(Value::as_bool) == Some(true)
            && effective_mode(state, false).is_none()
        {
            return refuse_gate("Cannot enter phase=implement: implement_mode must be set (`approve plan --mode <main|subagent|codex>`).");
        }
    } else if new_phase == "qc" {
        let rc = check_qc_phase_gate(cwd, state, has_active, work_kind);
        if rc != 0 { return rc; }
    } else if new_phase == "report" && has_active {
        let rc = check_report_phase_gate(cwd, state, work_kind);
        if rc != 0 { return rc; }
    }
    if matches!(new_phase, "implement" | "report") && is_truthy_json(state.get("eval_enabled")) {
        return DELEGATE_EXIT;
    }
    0
}

pub(super) fn check_phase_transition(
    cwd: &Path,
    state: &mut Value,
    new_phase: &str,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> i32 {
    if !matches!(new_phase, "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report") {
        if new_phase == "diagram" {
            return fail_syntax("Phase diagram was removed from the workflow on 2026-09-01 — use phase=spec instead.");
        }
        return fail_syntax("Invalid phase (idle|analyze|spec|plan|mode|implement|qc|report).");
    }
    if new_phase == "idle" {
        if active_req_str(state).is_some()
            && effective_lane(state, false) == Some("quick")
            && state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true)
            && effective_phase(state, false) == "implement"
        {
            return fail_syntax("Express must enter phase=report before closing to idle.");
        }
        let pend = all_pending_deviations(state).len();
        if pend > 0 {
            return refuse_gate(&format!("Cannot enter phase=idle: {} pending spec deviation(s) (`lech_spec` trang_thai='cho') must be resolved first.", pend));
        }
        return check_report_before_idle(cwd, state, bo_qua_archify);
    }
    if new_phase == "spec" {
        return check_brief_interview_gate(cwd, state, "set phase=spec", no_ask_reason);
    }
    if new_phase == "plan" && state.get("spec_approved").and_then(|v| v.as_bool()) != Some(true) {
        return fail_syntax("The spec has not been approved yet. The user approves it in chat, then record it with `approve spec --by \"...\"` before moving to phase=plan.");
    }
    check_phase_execution_gates(cwd, state, new_phase)
}

pub(super) fn is_truthy_json(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
        Some(Value::Number(n)) => n.as_f64().unwrap_or(0.0) != 0.0,
    }
}

pub(super) fn check_r15_plan_gate(cwd: &Path, plan_rel: &str, lane: Option<&str>) -> Result<(), i32> {
    if plan_rel.is_empty() {
        return Ok(());
    }
    let path = if Path::new(plan_rel).is_absolute() {
        PathBuf::from(plan_rel)
    } else {
        cwd.join(plan_rel)
    };
    if !path.is_file() {
        return Ok(());
    }
    if let Err(errs) = crate::cli::doc_lint_cmd::r15_check_plan_file(&path) {
        let detail = errs.iter().map(|e| format!("  - {}", e)).collect::<Vec<_>>().join("\n");
        eprintln!("R15 pre-approval check failed on {}:\n{}", plan_rel, detail);
        warn_log(&format!(
            "R15 pre-approval gate blocked {} (lane={}): {} finding(s).",
            plan_rel,
            lane.unwrap_or("None"),
            errs.len()
        ));
        return Err(1);
    }
    Ok(())
}

pub(super) fn effective_domain_for_transition(state: &Value) -> Option<String> {
    if let Some(cur) = opt_trimmed_str(state.get("domain_id")) {
        return Some(cur);
    }
    if active_req_str(state).is_none() || effective_work_kind(state, false) != "build" {
        return None;
    }
    let ph = effective_phase(state, false);
    if matches!(ph, "spec" | "plan" | "mode" | "implement" | "qc" | "report") || any_approved(state) {
        Some("code-build".to_string())
    } else {
        None
    }
}

pub(super) fn validate_domain_id_set(cwd: &Path, state: &Value, raw_val: &Value) -> Result<String, i32> {
    let Some(new_raw) = opt_trimmed_str(Some(raw_val)) else {
        return Err(fail_syntax("Invalid domain_id: expected a non-empty domain pack identifier."));
    };
    let packs = load_domain_packs_rs(root_or_cwd(cwd));
    let to_id = resolve_domain_alias_rs(&packs, &new_raw);
    let Some(to_pack) = packs.get(&to_id) else {
        return Err(fail_syntax(&format!("Unknown target domain: {:?}", new_raw)));
    };
    let to_non_code = pack_requires_escalation(to_pack);
    let from_raw = effective_domain_for_transition(state);
    let from_id = from_raw.as_deref().map(|f| resolve_domain_alias_rs(&packs, f)).unwrap_or_default();
    if from_id != to_id {
        if is_downgrade_locked(state) && to_non_code {
            return Err(fail_syntax(&format!("Zero-downgrade lock active: cannot switch to {:?}", to_id)));
        }
        if !from_id.is_empty() {
            let from_pack = packs.get(&from_id);
            let from_code = from_id == "code-build" || from_pack.is_some_and(|p| !pack_requires_escalation(p));
            let allow_down = from_pack.and_then(|p| p.get("allow_downgrade")).and_then(|v| v.as_bool()) == Some(true);
            if from_code && to_non_code && !allow_down {
                return Err(fail_syntax(&format!("Downgrade blocked: cannot move from {:?} to {:?}", from_id, to_id)));
            }
        }
    }
    if state.get("domain_id").and_then(|v| v.as_str()) != Some(new_raw.as_str()) {
        let prev = state.get("domain_id").and_then(|v| v.as_str()).unwrap_or("none");
        info_log(&format!("domain_id: {} -> {}", prev, new_raw));
    }
    Ok(new_raw)
}

pub(super) fn root_or_cwd(cwd: &Path) -> &Path {
    cwd
}

fn validate_secondary_lenses_set(cwd: &Path, val: &Value) -> Result<Value, i32> {
    if !val.is_null() && !val.is_string() && !val.is_array() {
        return Err(fail_syntax("Invalid secondary_lenses (expected comma-separated string or null)."));
    }
    let normalized = normalize_secondary_lenses(Some(val));
    let packs = load_domain_packs_rs(root_or_cwd(cwd));
    let mut out = Vec::new();
    for item_val in normalized {
        let Some(raw_item) = item_val.as_str() else { continue };
        let keep = if raw_item.starts_with("custom:") && raw_item.len() > "custom:".len() {
            raw_item.to_string()
        } else {
            let resolved = resolve_domain_alias_rs(&packs, raw_item);
            if packs.contains_key(&resolved) {
                resolved
            } else {
                warn_log(&format!("Unknown secondary_lens {:?} ignored (not a domain pack or custom:<id>).", raw_item));
                continue;
            }
        };
        if !out.iter().any(|s| s == &keep) {
            out.push(keep);
        }
    }
    Ok(Value::Array(out.into_iter().map(Value::String).collect()))
}

pub(super) fn validate_set_lens_field(cwd: &Path, state: &Value, key: &str, val: Value) -> Result<Value, i32> {
    match key {
        "domain_id" => Ok(json!(validate_domain_id_set(cwd, state, &val)?)),
        "active_persona" => {
            if !val.is_null() && !val.is_string() {
                return Err(fail_syntax("Invalid active_persona (expected string or null)."));
            }
            Ok(opt_trimmed_str(Some(&val))
                .map(|s| json!(s.chars().take(80).collect::<String>()))
                .unwrap_or(Value::Null))
        }
        "secondary_lenses" => validate_secondary_lenses_set(cwd, &val),
        _ => Ok(val),
    }
}

pub(super) fn check_post_approval_lock(state: &Value, key: &str) -> Result<(), i32> {
    let spec_ok = state.get("spec_approved").and_then(Value::as_bool) == Some(true);
    let plan_ok = state.get("plan_approved").and_then(Value::as_bool) == Some(true);
    let quick_ok = state.get("quick_approved").and_then(Value::as_bool) == Some(true);
    if key == "spec_file" && spec_ok {
        return Err(refuse_gate("Cannot change spec_file after spec_approved=true; re-open approval explicitly via `tdq state reopen-spec --by \"<reason>\"`."));
    }
    if key == "plan_file" && plan_ok {
        return Err(refuse_gate("Cannot change plan_file after plan_approved=true; re-open approval explicitly."));
    }
    if key == "lane" && (spec_ok || plan_ok || quick_ok) {
        return Err(refuse_gate("Cannot change lane after an approval has been recorded."));
    }
    if key == "nhanh_goc" && (spec_ok || plan_ok || quick_ok) && effective_phase(state, false) != "idle" {
        return Err(refuse_gate("Cannot change nhanh_goc after an approval has been recorded (except when phase=idle)."));
    }
    Ok(())
}

pub(super) fn validate_nhanh_goc_set(cwd: &Path, state: &Value, val: Value) -> Result<Value, i32> {
    if val.is_null() {
        if effective_phase(state, false) == "idle" || active_req_str(state).is_none() {
            return Ok(Value::Null);
        }
        return Err(refuse_gate("Cannot clear nhanh_goc=null while an active request is non-idle."));
    }
    let Some(raw) = val.as_str() else {
        return Err(refuse_gate("Invalid nhanh_goc: expected a git branch/commit ref string or null."));
    };
    let s = raw.trim();
    if is_disallowed_nhanh_goc_ref(s) {
        return Err(refuse_gate(&format!(
            "Invalid nhanh_goc {:?}: must be a concrete git ref (not empty, null, HEAD, HEAD~0, @{{0}}, or @).",
            s
        )));
    }
    if cwd.join(".git").exists() && !crate::storage::is_valid_git_commit_ref(cwd, s) {
        return Err(refuse_gate(&format!(
            "Invalid nhanh_goc {:?}: ref failed git rev-parse --verify --quiet <ref>^{{commit}}.",
            s
        )));
    }
    Ok(json!(s))
}

pub(super) fn is_protected_tdq_doc_rel(rel_low: &str) -> bool {
    let clean = rel_low.trim_end_matches('/');
    matches!(
        clean,
        "docs/tdq"
            | "docs/tdq/state.json"
            | "docs/tdq/state.md"
            | "docs/tdq/mcp-policy.json"
            | "docs/tdq/.tdq-runtime"
            | "docs/tdq/memory"
    ) || clean.starts_with("docs/tdq/.tdq-runtime/")
        || clean.starts_with("docs/tdq/memory/")
}

pub(super) fn validate_doc_path_set(cwd: &Path, state: &Value, key: &str, val: Value) -> Result<Value, i32> {
    if val.is_null() {
        return Ok(Value::Null);
    }
    let Some(raw) = val.as_str() else {
        return Err(fail_syntax(&format!("Invalid {} (expected path string or null).", key)));
    };
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Ok(json!(""));
    }
    let cleaned = trimmed.replace('\\', "/");
    if cleaned.contains('\0') || cleaned.split('/').any(|seg| seg == "..") {
        return Err(refuse_gate(&format!("{} must not contain '..' or NUL (got: {}).", key, raw)));
    }
    let rel = crate::storage::resolve_rel_within_workspace(&cleaned, cwd).ok_or_else(|| {
        refuse_gate(&format!("{} must resolve inside workspace docs/tdq/ (got: {}).", key, raw))
    })?;
    let rel_low = rel.to_ascii_lowercase();
    if !rel_low.starts_with("docs/tdq/") || is_protected_tdq_doc_rel(&rel_low) {
        return Err(refuse_gate(&format!("{} must point under docs/tdq/ (non-protected), got: {}.", key, raw)));
    }
    if key == "brief_file" {
        check_brief_exists_for_set(cwd, state, &rel)?;
    } else if key == "plan_file" {
        check_r15_plan_gate(cwd, &rel, effective_lane(state, false))?;
    }
    Ok(json!(rel))
}

pub(super) fn validate_muc_qc_value(state: &Value, val: &Value) -> Value {
    let new_m = normalize_muc_gat(Some(val));
    let old_m = normalize_muc_gat(state.get("muc_qc"));
    if new_m != old_m {
        info_log(&format!("muc_qc: {} → {} (QC depth for this request; the level table lives in skills/tdq-qc-report/references/qc.md)", old_m, new_m));
    }
    json!(new_m)
}

pub(super) fn validate_set_field(
    cwd: &Path,
    state: &mut Value,
    key: &str,
    mut val: Value,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> Result<Value, i32> {
    match key {
        "lane" if !val.is_null() && !matches!(val.as_str(), Some("quick" | "full")) => {
            return Err(fail_syntax("Invalid lane (quick|full|null)."));
        }
        "doc_lang" => {
            let ma = val.as_str().and_then(normalize_doc_lang).ok_or_else(|| {
                fail_syntax("Invalid doc_lang: expected a language code such as vi|en|ja|pt-br.")
            })?;
            val = json!(ma);
        }
        "muc_gat" => val = json!(normalize_muc_gat(Some(&val))),
        "muc_qc" => val = validate_muc_qc_value(state, &val),
        "work_kind" => val = json!(validate_work_kind_set(state, &val)?),
        "domain_id" | "active_persona" | "secondary_lenses" => val = validate_set_lens_field(cwd, state, key, val)?,
        "downgrade_locked" => {
            let Some(b) = val.as_bool() else {
                return Err(fail_syntax("Invalid downgrade_locked (expected true|false)."));
            };
            if !b && is_downgrade_locked(state) {
                return Err(fail_syntax("Cannot clear downgrade_locked once zero-downgrade lock is active."));
            }
        }
        "nhanh_goc" => val = validate_nhanh_goc_set(cwd, state, val)?,
        "brief_file" | "spec_file" | "plan_file" => val = validate_doc_path_set(cwd, state, key, val)?,
        "implement_mode" => {
            if !val.is_null() {
                let norm = val.as_str().and_then(normalize_mode_input).ok_or_else(|| {
                    fail_syntax("Invalid implement_mode (expected main|subagent|codex|null).")
                })?;
                val = json!(norm);
            }
        }
        "phase" => {
            let rc = check_phase_transition(cwd, state, val.as_str().unwrap_or(""), no_ask_reason, bo_qua_archify);
            if rc != 0 {
                return Err(rc);
            }
        }
        _ => {}
    }
    Ok(val)
}

pub(super) fn reset_analyze_chat_turns_on_back_edge(cwd: &Path, slug: &str) {
    let rt = crate::storage::runtime_dir_path(cwd);
    let Ok(rd) = fs::read_dir(&rt) else { return };
    for entry in rd.flatten() {
        let p = entry.path();
        let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if !(name.starts_with("turn-meta-") && name.ends_with(".json")) {
            continue;
        }
        let Ok(raw) = fs::read_to_string(&p) else { continue };
        let Ok(mut meta) = serde_json::from_str::<Value>(&raw) else { continue };
        let Some(obj) = meta.as_object_mut() else { continue };
        if obj.get("analyze_request_slug").and_then(Value::as_str) != Some(slug) {
            continue;
        }
        obj.insert("analyze_chat_turns".to_string(), json!(0));
        obj.remove("last_analyze_stop_ts");
        if let Ok(encoded) = serde_json::to_string(&Value::Object(obj.clone())) {
            let _ = crate::lock::atomic_write_file(&p, encoded.as_bytes());
        }
    }
}

fn on_phase_applied(cwd: &Path, state: &mut Value, prev_phase: &str) {
    let Some(ph) = state.get("phase").and_then(|v| v.as_str()).map(str::to_string) else {
        return;
    };
    ghi_moc_phase(state, &ph, None);
    if ph != "implement" {
        state.as_object_mut().unwrap().insert("implement_pause".to_string(), Value::Null);
    }
    if ph == "analyze" && prev_phase != "analyze" {
        if let Some(slug) = active_req_str(state).map(str::to_string) {
            reset_analyze_chat_turns_on_back_edge(cwd, &slug);
        }
    }
}

pub(super) fn apply_set_pair(
    cwd: &Path,
    state: &mut Value,
    pair: &str,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> Result<(), i32> {
    let Some((key, raw)) = pair.split_once('=') else {
        return Err(fail_syntax(&format!("Invalid argument: {} (expected the shape key=value)", pair)));
    };
    if key == "diagrams" {
        return Err(fail_syntax(LOI_SO_DO_DA_GO));
    }
    if default_state_value().get(key).is_none() {
        return Err(fail_syntax(&format!("Key does not exist in the schema: {}", key)));
    }
    if !WRITABLE_VIA_SET.contains(&key) {
        return Err(refuse_gate(&format!("Key '{}' cannot be modified via `set` (WRITABLE_VIA_SET allowlist).", key)));
    }
    check_post_approval_lock(state, key)?;
    let prev_phase = effective_phase(state, false).to_string();
    let val = validate_set_field(cwd, state, key, parse_set_value(raw), no_ask_reason, bo_qua_archify)?;
    let prev_pers = opt_trimmed_str(state.get("active_persona"));
    if let Some(obj) = state.as_object_mut() {
        obj.insert(key.to_string(), val.clone());
        if key == "domain_id" {
            obj.insert("domain_source".to_string(), json!("explicit_user"));
        }
    }
    if key == "active_persona" {
        if let Some(p) = val.as_str().filter(|p| prev_pers.as_deref() != Some(*p)) {
            append_persona_history_rs(state, p, "set", None);
        }
    }
    if key == "phase" {
        on_phase_applied(cwd, state, &prev_phase);
    }
    Ok(())
}

pub(super) fn pop_value_flag(args: &[String], flag: &str) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut val = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == flag {
            let v = args.get(i + 1).ok_or_else(|| fail_syntax(&format!("Missing value after {}.", flag)))?;
            val = Some(v.clone());
            i += 2;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, val))
}

pub(super) fn pop_bo_qua_archify_set(args: &[String]) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut val = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--bo-qua-archify" {
            let next = args.get(i + 1).ok_or_else(|| fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."))?;
            let reason = if next == "--ly-do" {
                i += 1;
                args.get(i + 1).ok_or_else(|| fail_syntax("--bo-qua-archify --ly-do needs a reason — an empty reason is refused."))?
            } else {
                next
            };
            if reason.trim().is_empty() || reason.starts_with("--") {
                return Err(fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."));
            }
            val = Some(reason.trim().to_string());
            i += 2;
        } else if let Some(rest) = args[i].strip_prefix("--bo-qua-archify=") {
            if rest.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."));
            }
            val = Some(rest.trim().to_string());
            i += 1;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, val))
}

#[cfg(test)]
mod t31_tests {
    use super::*;
    use crate::storage::{capture_worktree_diff_snapshot, compute_cone_diff_sha256};
    use std::sync::atomic::{AtomicUsize, Ordering};

    static TMP_SEQ: AtomicUsize = AtomicUsize::new(0);

    fn fresh_tmp(tag: &str) -> PathBuf {
        let id = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let p = std::env::temp_dir().join(format!("tdq_gates_{tag}_{}_{id}", std::process::id()));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        p
    }

    fn git_run(dir: &Path, args: &[&str]) {
        let st = std::process::Command::new("git").args(args).current_dir(dir).status().unwrap();
        assert!(st.success(), "git {:?} failed", args);
    }

    fn seed_cone_repo(tag: &str) -> (PathBuf, PathBuf, Value) {
        let tmp = fresh_tmp(tag);
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"demo\"\nversion = \"0.1.0\"\n").unwrap();
        fs::write(tmp.join("src/m1.rs"), "pub fn m1() -> i32 { 1 }\n").unwrap();
        fs::write(tmp.join("src/m2.rs"), "pub fn m2() -> i32 { 2 }\n").unwrap();
        git_run(&tmp, &["init", "-b", "main"]);
        git_run(&tmp, &["config", "user.name", "t"]);
        git_run(&tmp, &["config", "user.email", "t@t.local"]);
        git_run(&tmp, &["add", "."]);
        git_run(&tmp, &["commit", "-m", "base"]);

        let slug = "2026-12-15-0330-cone";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq/qc")).unwrap();
        let plan_body = concat!(
            "# PLAN\nMode thực thi: main\n\n## P1\n", // i18n-allow
            "- [x] **T1.1** M1 — Test: `echo m1`\n  - Req: M1\n  - Chạm: `src/m1.rs`\n", // i18n-allow
            "- [x] **T1.2** M2 — Test: `echo m2`\n  - Req: M2\n  - Chạm: `src/m2.rs`\n\n", // i18n-allow
            "## DoD\n- [ ] Q1 Pass — `echo q1`\n",
        );
        fs::write(tmp.join(&plan_rel), plan_body).unwrap();
        fs::write(tmp.join(format!("docs/tdq/qc/{slug}.md")), "# QC\nPASS\n").unwrap();
        let sha = crate::storage::canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (lpath, core_sha) = crate::storage::mint_spec_ledger(&tmp, slug, &plan_rel, &sha).unwrap();
        let st = json!({
            "schema_version": 6, "active_request": slug, "lane": "full", "work_kind": "build",
            "phase": "qc", "spec_approved": true, "plan_approved": true, "implement_mode": "main",
            "plan_file": plan_rel, "plan_sha256": sha,
            "plan_descriptor": {"spec_ledger_sha256": core_sha, "canonical_hash_version": 2}
        });
        fs::write(tmp.join("docs/tdq/state.json"), serde_json::to_string_pretty(&st).unwrap()).unwrap();
        (tmp, lpath, st)
    }

    fn set_ledger_receipts(lpath: &Path, r_m1: Value, r_m2: Value, r_q1: Value) {
        let mut ledger: Value = serde_json::from_str(&fs::read_to_string(lpath).unwrap()).unwrap();
        for e in ledger["entries"].as_array_mut().unwrap() {
            let id = e["id"].as_str().unwrap();
            e["receipt"] = match id {
                "M1" => r_m1.clone(),
                "M2" => r_m2.clone(),
                _ => r_q1.clone(),
            };
        }
        fs::write(lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();
    }

    #[test]
    fn test_t31_cone_isolation_hub_invalidation_q_forbids_cone_and_fail_closed() {
        let (tmp, lpath, st) = seed_cone_repo("cone_iso");
        let snap0 = capture_worktree_diff_snapshot(&tmp).unwrap();
        let head = snap0.git_head.clone();
        let c_m1 = compute_cone_diff_sha256(&tmp, &["src/m1.rs".into()], Some(&snap0)).unwrap();
        let c_m2 = compute_cone_diff_sha256(&tmp, &["src/m2.rs".into()], Some(&snap0)).unwrap();
        let g0 = snap0.global_diff_sha256.clone();

        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "cone_diff_sha256": c_m1}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "cone_diff_sha256": c_m2}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": g0}),
        );
        assert_eq!(check_report_ledger_gate(&tmp, &st), 0);

        // Editing M2 file keeps M1 cone valid, invalidates M2 and Q1
        fs::write(tmp.join("src/m2.rs"), "pub fn m2() -> i32 { 22 }\n").unwrap();
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);
        let snap1 = capture_worktree_diff_snapshot(&tmp).unwrap();
        let c_m2_new = compute_cone_diff_sha256(&tmp, &["src/m2.rs".into()], Some(&snap1)).unwrap();
        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "cone_diff_sha256": c_m1}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "cone_diff_sha256": c_m2_new}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": snap1.global_diff_sha256}),
        );
        assert_eq!(check_report_ledger_gate(&tmp, &st), 0);

        // Dirty CORE_HUB_FILES (Cargo.toml) invalidates ALL M1..Mn + Q1
        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"demo\"\nversion = \"0.2.0\"\n").unwrap();
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);

        // Legacy M1/M2 with only worktree_diff_sha256 passes against global_diff_sha256
        let snap_hub = capture_worktree_diff_snapshot(&tmp).unwrap();
        let gh = snap_hub.global_diff_sha256.clone();
        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": gh}),
        );
        assert_eq!(check_report_ledger_gate(&tmp, &st), 0);

        // Q1 with cone_diff_sha256 (even alongside worktree_diff_sha256) ALWAYS rejected!
        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head, "cone_diff_sha256": gh}),
        );
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);

        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": gh, "cone_diff_sha256": gh}),
        );
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);

        // Q1 missing worktree_diff_sha256 inside .git is rejected (SPE-6)
        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": gh}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head}),
        );
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);

        // Corrupt .git -> capture_worktree_diff_snapshot fails -> FAIL CLOSED even if receipts omit diff
        fs::remove_dir_all(tmp.join(".git")).unwrap();
        fs::create_dir_all(tmp.join(".git")).unwrap();
        set_ledger_receipts(
            &lpath,
            json!({"exit": 0, "output_sha256": "aaa", "git_head": head}),
            json!({"exit": 0, "output_sha256": "bbb", "git_head": head}),
            json!({"exit": 0, "output_sha256": "ccc", "git_head": head}),
        );
        assert_ne!(check_report_ledger_gate(&tmp, &st), 0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_qc1_explicit_related_tests_included_in_cone_diff() {
        let (tmp, _lpath, _st) = seed_cone_repo("qc1_reltest");
        fs::create_dir_all(tmp.join("tests")).unwrap();
        fs::write(tmp.join("tests/custom_suite.rs"), "#[test] fn t1() {}\n").unwrap();
        git_run(&tmp, &["add", "tests/custom_suite.rs"]);
        git_run(&tmp, &["commit", "-m", "add custom suite"]);

        let snap0 = capture_worktree_diff_snapshot(&tmp).unwrap();
        let rel = vec!["tests/custom_suite.rs".to_string()];
        let c_m1_0 = crate::storage::compute_cone_diff_sha256_for_entry(
            &tmp,
            &["src/m1.rs".into()],
            &rel,
            Some(&snap0),
        )
        .unwrap();
        let c_m2_0 = crate::storage::compute_cone_diff_sha256_for_entry(
            &tmp,
            &["src/m2.rs".into()],
            &[],
            Some(&snap0),
        )
        .unwrap();

        fs::write(tmp.join("tests/custom_suite.rs"), "#[test] fn t1() { assert_eq!(1, 1); }\n").unwrap();
        let snap1 = capture_worktree_diff_snapshot(&tmp).unwrap();
        let c_m1_1 = crate::storage::compute_cone_diff_sha256_for_entry(
            &tmp,
            &["src/m1.rs".into()],
            &rel,
            Some(&snap1),
        )
        .unwrap();
        let c_m2_1 = crate::storage::compute_cone_diff_sha256_for_entry(
            &tmp,
            &["src/m2.rs".into()],
            &[],
            Some(&snap1),
        )
        .unwrap();
        assert_ne!(c_m1_1, c_m1_0, "editing non-stem related_tests file must invalidate M1 cone");
        assert_eq!(c_m2_1, c_m2_0, "M2 cone must stay unchanged when M1 related test changes");
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_2lane_scope_warnings_hub_block_and_4guard_waiver_report_gate() {
        let (tmp, lpath, mut st) = seed_cone_repo("2lane_gate_rust");
        fs::create_dir_all(tmp.join("docs/tdq/logs")).unwrap();
        fs::create_dir_all(tmp.join("tests")).unwrap();
        fs::write(tmp.join("docs/tdq/logs/qc.log"), "INFO qc ok\n").unwrap();
        fs::write(tmp.join("tests/test_extra.py"), "assert True\n").unwrap();
        assert_eq!(check_git_diff_scope_state(&tmp, &st), 0);
        let slug = st["active_request"].as_str().unwrap();
        let warn_path = tmp.join(format!("docs/tdq/artifacts/{slug}/scope-warnings.jsonl"));
        assert!(warn_path.is_file(), "expected 9-key scope-warnings.jsonl");
        let rec: Value = serde_json::from_str(fs::read_to_string(&warn_path).unwrap().lines().next().unwrap()).unwrap();
        assert_eq!(rec["blocking"], json!(false));

        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"x\"\nversion = \"9.9.9\"\n").unwrap();
        assert_ne!(check_git_diff_scope_state(&tmp, &st), 0);

        // 4-guard waiver report gate (incl. non-git snap.is_none() and hub_scope reject)
        let ng = std::env::temp_dir().join(format!("tdq_nongit_waiver_{}", std::process::id()));
        let _ = fs::remove_dir_all(&ng);
        let ng_slug = "2026-12-15-9992-nongit";
        let plan_rel = format!("docs/tdq/plan/{ng_slug}.md");
        fs::create_dir_all(ng.join("docs/tdq/plan")).unwrap();
        fs::write(ng.join(&plan_rel), "- [x] **T1.1** A — Test: `pytest tests/a.py`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `pytest tests/fb.py`\n").unwrap();
        let psha = crate::storage::canonical_plan_sha256(&ng.join(&plan_rel)).unwrap();
        let (lp_ng, csha) = crate::storage::mint_spec_ledger(&ng, ng_slug, &plan_rel, &psha).unwrap();
        let mut lg: crate::storage::SpecLedger = serde_json::from_str(&fs::read_to_string(&lp_ng).unwrap()).unwrap();
        let fb_sha = lg.entries[0].fallback_cmd_sha256.clone().unwrap();
        lg.entries[0].fallback_receipt = Some(json!({
            "exit": 0, "output_sha256": "aaa", "cmd_sha256": fb_sha, "waiver_id": 1, "git_head": ""
        }));
        fs::write(&lp_ng, serde_json::to_string_pretty(&lg).unwrap()).unwrap();
        st = json!({
            "schema_version": 6, "active_request": ng_slug, "lane": "full", "work_kind": "build",
            "plan_approved": true, "plan_file": plan_rel, "plan_sha256": psha,
            "plan_descriptor": {"spec_ledger_sha256": csha},
            "lech_spec": [{"id": 1, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"}]
        });
        assert_eq!(check_report_ledger_gate(&ng, &st), 0);
        st["lech_spec"][0]["waiver_kind"] = json!("hub_scope");
        assert_ne!(check_report_ledger_gate(&ng, &st), 0);
        // Waiver Null/None/Bool/empty id must never match missing fallback_receipt waiver_id
        lg.entries[0].fallback_receipt = Some(json!({
            "exit": 0, "output_sha256": "aaa", "cmd_sha256": fb_sha, "waiver_id": null, "git_head": ""
        }));
        fs::write(&lp_ng, serde_json::to_string_pretty(&lg).unwrap()).unwrap();
        st["lech_spec"][0] = json!({"id": null, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"});
        assert_ne!(check_report_ledger_gate(&ng, &st), 0);
        st["lech_spec"][0]["id"] = json!("");
        lg.entries[0].fallback_receipt = Some(json!({
            "exit": 0, "output_sha256": "aaa", "cmd_sha256": fb_sha, "waiver_id": "", "git_head": ""
        }));
        fs::write(&lp_ng, serde_json::to_string_pretty(&lg).unwrap()).unwrap();
        assert_ne!(check_report_ledger_gate(&ng, &st), 0);
        let _ = fs::remove_dir_all(&ng);
        let _ = lpath;
        let _ = fs::remove_dir_all(&tmp);
    }
}

