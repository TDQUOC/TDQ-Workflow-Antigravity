use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use super::approve::{doc_target_sha256, mint_sdd2_ledger_for_approve};
use super::gates::*;
use super::lsp_gate::cong_lsp_init_rs;
use super::render::{echo_state, pop_bool_flag, py_repr, py_val_or_none};
use super::schema::*;
use super::time_utils::{now_iso_offset, parse_slug};

pub(super) struct InitFlags {
    pub(super) want_json: bool,
    pub(super) doc_lang: String,
    pub(super) work_kind: &'static str,
    pub(super) kind_explicit: bool,
    pub(super) domain_raw: Option<String>,
    pub(super) persona_raw: Option<String>,
    pub(super) init_phase: &'static str,
    pub(super) bo_qua_lsp: Option<String>,
    pub(super) positional: Vec<String>,
}

pub(super) fn take_init_opt_flag(args: &[String], idx: &mut usize, flags: &mut InitFlags) -> Result<bool, i32> {
    match args[*idx].as_str() {
        "--json" => flags.want_json = true,
        "--lang" => {
            let val = args.get(*idx + 1).ok_or_else(|| fail_syntax("Missing the language code after --lang (example: --lang en)."))?;
            flags.doc_lang = normalize_doc_lang(val).ok_or_else(|| fail_syntax(&format!("Invalid language code: {} (expected the shape vi|en|ja|pt-br).", val)))?;
            *idx += 1;
        }
        "--kind" => {
            let val = args.get(*idx + 1).ok_or_else(|| fail_syntax("Missing work kind after --kind (expected build|investigate)."))?;
            let norm = val.split_whitespace().collect::<Vec<_>>().join(" ").to_ascii_lowercase();
            if !matches!(norm.as_str(), "build" | "code" | "dev" | "feature" | "investigate" | "research" | "analysis" | "audit" | "debug-rca" | "rca" | "report" | "phan-tich" | "dieu-tra" | "nghien-cuu") {
                return Err(fail_syntax(&format!("Invalid --kind: {:?} (expected build|investigate).", val)));
            }
            flags.work_kind = normalize_work_kind_val(Some(&json!(norm)), false);
            flags.kind_explicit = true;
            *idx += 1;
        }
        "--domain" | "--persona" => {
            let flag = args[*idx].as_str();
            let val = args.get(*idx + 1).map(|s| s.trim()).unwrap_or("");
            if val.is_empty() {
                return Err(fail_syntax(&format!("Missing value after {}.", flag)));
            }
            if flag == "--domain" { flags.domain_raw = Some(val.to_string()); } else { flags.persona_raw = Some(val.to_string()); }
            *idx += 1;
        }
        "--phase" => {
            let val = args.get(*idx + 1).map(|s| s.trim().to_ascii_lowercase()).unwrap_or_default();
            flags.init_phase = match val.as_str() {
                "analyze" => "analyze",
                "idle" => "idle",
                _ => return Err(fail_syntax("Invalid --phase for init (expected analyze|idle).")),
            };
            *idx += 1;
        }
        "--bo-qua-lsp" => {
            let val = args.get(*idx + 1).map(|s| s.trim()).unwrap_or("");
            if val.is_empty() || val.starts_with("--") {
                return Err(fail_syntax("--bo-qua-lsp needs a reason: --bo-qua-lsp \"<why this request runs without proven LSP>\""));
            }
            flags.bo_qua_lsp = Some(val.chars().take(BY_MAX).collect());
            *idx += 1;
        }
        _ => return Ok(false),
    }
    Ok(true)
}

pub(super) fn parse_init_flags(args: &[String]) -> Result<InitFlags, i32> {
    let mut flags = InitFlags {
        want_json: false,
        doc_lang: "vi".to_string(),
        work_kind: "build",
        kind_explicit: false,
        domain_raw: None,
        persona_raw: None,
        init_phase: "analyze",
        bo_qua_lsp: None,
        positional: Vec::new(),
    };
    let mut i = 0;
    while i < args.len() {
        if !take_init_opt_flag(args, &mut i, &mut flags)? {
            flags.positional.push(args[i].clone());
        }
        i += 1;
    }
    Ok(flags)
}

pub(super) fn muc_qc_rank(s: &str) -> u8 {
    match s {
        "off" => 0,
        "lite" => 1,
        "full" => 2,
        "ultra" => 3,
        _ => 2,
    }
}

pub(super) fn higher_muc_qc<'a>(cur: &'a str, cand: Option<&str>) -> &'a str {
    let Some(c) = cand else { return cur };
    match c {
        "off" if muc_qc_rank(c) > muc_qc_rank(cur) => "off",
        "lite" if muc_qc_rank(c) > muc_qc_rank(cur) => "lite",
        "full" if muc_qc_rank(c) > muc_qc_rank(cur) => "full",
        "ultra" if muc_qc_rank(c) > muc_qc_rank(cur) => "ultra",
        _ => cur,
    }
}

pub(super) struct InitDomainDefaults {
    pub(super) work_kind: &'static str,
    pub(super) domain_id: Option<String>,
    pub(super) domain_source: Option<&'static str>,
    pub(super) persona: Option<String>,
    pub(super) muc_qc: &'static str,
}

pub(super) fn resolve_init_domain_persona(root: &Path, flags: &InitFlags) -> Result<InitDomainDefaults, i32> {
    let mut out = InitDomainDefaults {
        work_kind: flags.work_kind,
        domain_id: None,
        domain_source: None,
        persona: flags.persona_raw.as_ref().map(|s| s.chars().take(80).collect::<String>()),
        muc_qc: "full",
    };
    if flags.domain_raw.is_none() && out.persona.is_none() {
        return Ok(out);
    }
    let packs = load_domain_packs_rs(root);
    if let Some(ref raw_dom) = flags.domain_raw {
        let canon = resolve_domain_alias_rs(&packs, raw_dom);
        let Some(pack) = packs.get(&canon) else {
            return Err(fail_syntax(&format!("Unknown domain_id '{}'.", raw_dom)));
        };
        out.domain_id = Some(canon);
        out.domain_source = Some("explicit_user");
        out.muc_qc = higher_muc_qc(out.muc_qc, pack.get("default_muc_qc").and_then(|v| v.as_str()));
        if !flags.kind_explicit {
            if let Some(dk) = pack.get("default_work_kind").and_then(|v| v.as_str()) {
                match dk.trim().to_ascii_lowercase().as_str() {
                    "build" => out.work_kind = "build",
                    "investigate" => out.work_kind = "investigate",
                    _ => {}
                }
            }
        }
    }
    if let Some(ref p_str) = out.persona {
        let p_canon = resolve_domain_alias_rs(&packs, p_str);
        if let Some(pack) = packs.get(&p_canon) {
            out.muc_qc = higher_muc_qc(out.muc_qc, pack.get("default_muc_qc").and_then(|v| v.as_str()));
        }
    }
    Ok(out)
}

pub(super) fn is_unfinished_state(old: &Value) -> bool {
    !matches!(effective_phase(old, false), "idle" | "report") || any_approved(old)
}

pub(super) fn warn_overwrite_unfinished(old: &Option<Value>, old_slug: &Option<String>, new_slug: &str) {
    if let (Some(ref os), Some(ref old_val)) = (old_slug, old) {
        if os != new_slug && is_unfinished_state(old_val) {
            warn_log(&format!(
                "Overwriting request '{}' (lane {}, phase {}) — every approval state of that request is erased.",
                os,
                py_val_or_none(old_val, "lane"),
                py_val_or_none(old_val, "phase")
            ));
        }
    }
}

pub(super) fn build_init_state(
    root: &Path,
    default_root: &Path,
    slug: &str,
    old_slug: Option<&str>,
    lane: Option<&'static str>,
    flags: &InitFlags,
) -> Result<Value, i32> {
    let resolved = resolve_init_domain_persona(root, flags)?;
    let lsp_bo_qua = cong_lsp_init_rs(root, default_root, flags.bo_qua_lsp.as_deref(), resolved.work_kind)?;
    let mut state = default_state_value();
    let started = now_iso_offset();
    if let Some(obj) = state.as_object_mut() {
        obj.insert("active_request".to_string(), json!(slug));
        obj.insert("previous_request".to_string(), old_slug.map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("started_at".to_string(), json!(started));
        obj.insert("phase".to_string(), json!(flags.init_phase));
        obj.insert("lane".to_string(), lane.map(|l| json!(l)).unwrap_or(Value::Null));
        obj.insert("work_kind".to_string(), json!(resolved.work_kind));
        obj.insert("lsp_bo_qua".to_string(), lsp_bo_qua.unwrap_or(Value::Null));
        obj.insert("domain_id".to_string(), resolved.domain_id.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("domain_source".to_string(), resolved.domain_source.map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("active_persona".to_string(), resolved.persona.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("muc_qc".to_string(), json!(resolved.muc_qc));
        obj.insert("doc_lang".to_string(), json!(flags.doc_lang));
    }
    if let Some(ref p) = resolved.persona {
        append_persona_history_rs(&mut state, p, "init", Some(&started));
    }
    ghi_moc_phase(&mut state, flags.init_phase, Some(&started));
    Ok(state)
}

pub(super) fn cmd_init(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let flags = match parse_init_flags(args) {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let Some(slug) = flags.positional.first() else {
        return fail_syntax(&format!("Missing slug. Formula: {}", SLUG_FORMULA));
    };
    let Some((ngay, hhmm, tail)) = parse_slug(slug) else {
        return fail_syntax(&format!("Malformed slug: {}. Formula: {}", slug, SLUG_FORMULA));
    };
    if hhmm.is_none() {
        return fail_syntax(&format!("Slug missing the hour and minute: {}. Formula: {} (example {}-0000-{})", slug, SLUG_FORMULA, ngay, tail));
    }
    let lane = match flags.positional.get(1) {
        Some(raw) => match normalize_lane_input(raw) {
            Some(l) => Some(l),
            None => return fail_syntax("Invalid lane. Accepts: nhanh|express|quick (express mode) · chuyen-sau|deep|full (deep mode)."),
        },
        None => None,
    };
    let old = match load_state_v6_checked(root) {
        Ok(o) => o,
        Err(rc) => return rc,
    };
    let old_slug = old.as_ref().and_then(active_req_str).map(str::to_string);
    let mut state = match build_init_state(root, default_root, slug, old_slug.as_deref(), lane, &flags) {
        Ok(s) => s,
        Err(rc) => return rc,
    };
    if old_slug.is_some() {
        crate::cli::timing_cmd::close_request_quiet(root);
    }
    warn_overwrite_unfinished(&old, &old_slug, slug);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    record_init_timing_meta(root, slug);
    let rc = echo_state("init", &state, flags.want_json, root);
    if !flags.want_json {
        if let Some(mem_line) = memory_digest_for_state(root, &state) {
            println!("{}", mem_line);
        }
    }
    rc
}

fn record_init_timing_meta(root: &Path, slug: &str) {
    if !root.join(".git").exists() {
        return;
    }
    let head = crate::storage::read_git_head(root);
    if head.is_empty() {
        return;
    }
    let meta_path = crate::storage::runtime_dir_path(root).join(format!("timing-meta-{}.json", slug));
    let payload = json!({ "slug": slug, "start_head_sha": head, "recorded_at": now_iso_offset() });
    if let Ok(encoded) = serde_json::to_string_pretty(&payload) {
        let _ = crate::lock::atomic_write_file(&meta_path, format!("{}\n", encoded).as_bytes());
    }
}


pub(super) fn cmd_set(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (rest, no_ask_raw) = match pop_value_flag(&rest, "--no-ask-reason") {
        Ok(pair) => pair,
        Err(rc) => return rc,
    };
    let (rest, bo_qua_archify) = match pop_bo_qua_archify_set(&rest) {
        Ok(pair) => pair,
        Err(rc) => return rc,
    };
    let no_ask_reason = match no_ask_raw {
        Some(ref raw) => match normalize_no_ask_reason(raw) {
            Ok(v) => Some(v),
            Err(rc) => return rc,
        },
        None => None,
    };
    if rest.is_empty() {
        return fail_syntax("Missing the key=value pair.");
    }
    if bo_qua_archify.is_some() && !rest.iter().any(|p| p == "phase=idle") {
        return fail_syntax("--bo-qua-archify on `set` requires `phase=idle`.");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => {
            warn_log("No state yet — building the default state then applying the change. Run init first.");
            default_state_value()
        }
        Err(rc) => return rc,
    };
    let ordered_pairs = order_set_pairs(&rest, &state);
    for pair in &ordered_pairs {
        if let Err(rc) = apply_set_pair(root, &mut state, pair, no_ask_reason.as_deref(), bo_qua_archify.as_deref()) {
            return rc;
        }
    }
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("set", &state, want_json, root)
}

fn order_set_pairs(rest: &[String], state: &Value) -> Vec<String> {
    let has_idle = rest.iter().any(|p| p == "phase=idle");
    let has_nhanh = rest.iter().any(|p| p.starts_with("nhanh_goc="));
    if !has_idle || !has_nhanh || effective_phase(state, false) == "idle" {
        return rest.to_vec();
    }
    let mut out = vec!["phase=idle".to_string()];
    out.extend(rest.iter().filter(|p| *p != "phase=idle").cloned());
    out
}


pub(super) fn parse_flag_pairs(args: &[String], allowed: &[&str], cmd: &str) -> Result<BTreeMap<String, String>, i32> {
    let mut out = BTreeMap::new();
    let mut i = 0;
    while i < args.len() {
        let f = args[i].as_str();
        if !allowed.contains(&f) {
            return Err(fail_syntax(&format!("{}: unexpected argument {:?}.", cmd, f)));
        }
        let Some(val) = args.get(i + 1) else {
            return Err(fail_syntax(&format!("{}: missing a value after {}.", cmd, f)));
        };
        out.insert(f.to_string(), val.trim().to_string());
        i += 2;
    }
    Ok(out)
}

pub(super) fn cmd_pause_resume(cmd: &str, args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    if cmd == "resume" {
        if !rest.is_empty() {
            return fail_syntax("resume takes no argument.");
        }
        state.as_object_mut().unwrap().insert("implement_pause".to_string(), Value::Null);
        if let Err(rc) = save_state(root, default_root, &mut state) {
            return rc;
        }
        info_log("implement pause cleared — the Stop gate is armed again");
        return echo_state("resume", &state, want_json, root);
    }
    let flags = match parse_flag_pairs(&rest, &["--loai", "--ly-do", "--by"], "pause") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let kind = flags.get("--loai").map(String::as_str).unwrap_or("");
    let reason = flags.get("--ly-do").map(String::as_str).unwrap_or("");
    let by_raw = flags.get("--by").map(String::as_str).filter(|s| !s.is_empty()).unwrap_or("claude");
    let by_cut: String = by_raw.chars().take(80).collect();
    if !matches!(kind, "mat-truy-cap" | "pha-huy" | "dau-vao-user" | "tran-qc") {
        return fail_syntax(&format!("pause: invalid or missing --loai {:?}.", kind));
    }
    if reason.is_empty() {
        return fail_syntax("pause needs a reason: pause --loai <kind> --ly-do \"<why the run stopped>\".");
    }
    let reason_cut: String = reason.chars().take(400).collect();
    state.as_object_mut().unwrap().insert(
        "implement_pause".to_string(),
        json!({ "loai": kind, "ly_do": reason_cut, "at": now_iso_offset(), "by": by_cut }),
    );
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("pause", &state, want_json, root)
}

pub(super) fn cmd_lech_list(tail: &[String], items: &[Value], want_json: bool) -> i32 {
    if !tail.is_empty() {
        return fail_syntax("lech list takes no argument besides --json.");
    }
    if want_json {
        println!("{}", serde_json::to_string_pretty(items).unwrap_or_else(|_| "[]".to_string()));
    } else if items.is_empty() {
        println!("no spec deviation recorded");
    } else {
        for m in items {
            println!(
                "#{} [{}] {}: threshold {}, measured {} -> chose {} ({})",
                m.get("id").map(|v| v.to_string()).unwrap_or_default(),
                m.get("trang_thai").and_then(|v| v.as_str()).unwrap_or(""),
                m.get("q").and_then(|v| v.as_str()).unwrap_or(""),
                py_repr(m.get("nguong").and_then(|v| v.as_str()).unwrap_or("")),
                py_repr(m.get("do").and_then(|v| v.as_str()).unwrap_or("")),
                py_repr(m.get("chon").and_then(|v| v.as_str()).unwrap_or("")),
                m.get("ly_do").and_then(|v| v.as_str()).unwrap_or("")
            );
        }
    }
    0
}

fn normalize_waiver_fields(flags: &BTreeMap<String, String>, kind: &str, q_val: &str, obj: &mut Map<String, Value>) -> Result<(), i32> {
    let get = |k: &str| flags.get(k).map(String::as_str).unwrap_or("").trim();
    let wk = match get("--waiver-kind") {
        "" => match kind { "scope" => "scope_filter", "hub_scope" => "hub_scope", _ => "threshold_delta" },
        v if matches!(v, "threshold_delta" | "scope_filter" | "hub_scope") => v,
        bad => return Err(fail_syntax(&format!("lech add: invalid --waiver-kind {:?}.", bad))),
    };
    obj.insert("waiver_kind".into(), json!(wk));
    let le = get("--ledger-id");
    if !le.is_empty() {
        obj.insert("ledger_entry_id".into(), json!(le.chars().take(64).collect::<String>()));
    } else if kind == "metric" && !q_val.is_empty() {
        obj.insert("ledger_entry_id".into(), json!(q_val));
    }
    Ok(())
}

pub(super) fn build_lech_item(flags: &BTreeMap<String, String>, kind: &str, raw_target: &str) -> Result<(Map<String, Value>, String), i32> {
    let get = |k: &str| flags.get(k).map(String::as_str).unwrap_or("");
    let cut = |s: &str| s.chars().take(400).collect::<String>();
    let mut obj = Map::new();
    if kind == "metric" {
        for f in ["--q", "--nguong", "--do", "--chon", "--ly-do"] {
            if get(f).is_empty() { return Err(fail_syntax(&format!("lech add is missing: {}.", f))); }
        }
        let q = get("--q");
        if !q.starts_with('Q') || q.len() < 2 || !q[1..].bytes().all(|b| b.is_ascii_digit()) {
            return Err(fail_syntax(&format!("lech add: --q must look like Q3, got {:?}.", q)));
        }
        for (f, k) in [("--q", "q"), ("--nguong", "nguong"), ("--do", "do"), ("--chon", "chon"), ("--ly-do", "ly_do")] {
            obj.insert(k.into(), json!(cut(get(f))));
        }
        normalize_waiver_fields(flags, kind, q, &mut obj)?;
        return Ok((obj, raw_target.to_string()));
    }
    if kind == "scope" {
        let norm_t = crate::storage::validate_lech_scope_target(raw_target).map_err(|m| fail_syntax(&m))?;
        if get("--ly-do").is_empty() { return Err(fail_syntax("lech add --kind scope requires --ly-do \"<reason>\".")); }
        obj.insert("q".into(), json!(cut(if get("--q").is_empty() { "SCOPE" } else { get("--q") })));
        obj.insert("nguong".into(), json!(cut(if get("--nguong").is_empty() { "declared Chạm:" } else { get("--nguong") })));
        obj.insert("do".into(), json!(cut(if get("--do").is_empty() { &norm_t } else { get("--do") })));
        obj.insert("chon".into(), json!(cut(if get("--chon").is_empty() { &norm_t } else { get("--chon") })));
        obj.insert("ly_do".into(), json!(cut(get("--ly-do"))));
        normalize_waiver_fields(flags, kind, "", &mut obj)?;
        return Ok((obj, norm_t));
    }
    if raw_target.is_empty() && get("--q").is_empty() { return Err(fail_syntax("lech add --kind behavior requires --target <M<k>|Q<n>|path> or --q.")); }
    if get("--ly-do").is_empty() { return Err(fail_syntax("lech add --kind behavior requires --ly-do \"<reason>\".")); }
    obj.insert("q".into(), json!(cut(if get("--q").is_empty() { raw_target } else { get("--q") })));
    obj.insert("nguong".into(), json!(cut(if get("--nguong").is_empty() { "approved spec" } else { get("--nguong") })));
    obj.insert("do".into(), json!(cut(if get("--do").is_empty() { raw_target } else { get("--do") })));
    obj.insert("chon".into(), json!(cut(if get("--chon").is_empty() { get("--ly-do") } else { get("--chon") })));
    obj.insert("ly_do".into(), json!(cut(get("--ly-do"))));
    normalize_waiver_fields(flags, kind, "", &mut obj)?;
    Ok((obj, raw_target.to_string()))
}

pub(super) fn cmd_lech_add(
    tail: &[String],
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    mut items: Vec<Value>,
    want_json: bool,
) -> i32 {
    let allowed = ["--kind", "--target", "--q", "--nguong", "--do", "--chon", "--ly-do", "--ledger-id", "--waiver-kind"];
    let flags = match parse_flag_pairs(tail, &allowed, "lech") { Ok(f) => f, Err(rc) => return rc };
    let kind = flags.get("--kind").map(|s| s.trim().to_ascii_lowercase()).unwrap_or_else(|| "metric".into());
    if kind == "hub_scope" {
        return refuse_gate("Use `tdq state lech hub-backup --file <rel_path> --reason \"<why>\"` instead of `lech add --kind hub_scope`.");
    }
    if !matches!(kind.as_str(), "metric" | "scope" | "behavior") {
        return fail_syntax(&format!("lech add: invalid --kind {:?} (expected metric|scope|behavior).", kind));
    }
    let raw_target = flags.get("--target").map(|s| s.trim()).unwrap_or("");
    let (mut obj, target_val) = match build_lech_item(&flags, &kind, raw_target) { Ok(res) => res, Err(rc) => return rc };
    let new_id = items.iter().filter_map(|m| m.get("id").and_then(|v| v.as_i64())).max().unwrap_or(0) + 1;
    let q_str = obj.get("q").and_then(Value::as_str).unwrap_or("").to_string();
    obj.insert("id".into(), json!(new_id));
    obj.insert("kind".into(), json!(kind));
    obj.insert("trang_thai".into(), json!("cho"));
    obj.insert("at".into(), json!(now_iso_offset()));
    obj.insert("by".into(), json!("claude"));
    if !target_val.is_empty() { obj.insert("target".into(), json!(target_val.chars().take(400).collect::<String>())); }
    let item = Value::Object(obj);
    items.push(item.clone());
    state.as_object_mut().unwrap().insert("lech_spec".to_string(), Value::Array(items));
    if let Err(rc) = save_state(root, default_root, state) { return rc; }
    state_iso_log(&format!("spec deviation #{} recorded on {}: pending user decision", new_id, q_str));
    if want_json { println!("{}", serde_json::to_string_pretty(&item).unwrap_or_default()); } else { println!("✅ lech add: id={} q={} trang_thai=cho", new_id, q_str); }
    0
}

struct TempHubDir(PathBuf);
impl TempHubDir {
    fn create() -> Result<Self, String> {
        let dir = std::env::temp_dir().join(format!("tdq_hub_idx_{}_{}", std::process::id(), now_iso_offset().replace(':', "")));
        let _ = fs::remove_dir_all(&dir);
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            fs::DirBuilder::new().recursive(true).mode(0o700).create(&dir).map_err(|e| e.to_string())?;
        }
        #[cfg(not(unix))]
        fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        Ok(Self(dir))
    }
}
impl Drop for TempHubDir {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

fn git_hub_cmd(cwd: &Path, args: &[&str], idx: Option<&Path>) -> Result<Vec<u8>, String> {
    let mut cmd = Command::new("git");
    cmd.arg("-C").arg(cwd).args(args).stdin(Stdio::null());
    if let Some(p) = idx { cmd.env("GIT_INDEX_FILE", p); }
    let out = cmd.output().map_err(|e| format!("git spawn failed: {e}"))?;
    if out.status.success() { Ok(out.stdout) } else { Err(String::from_utf8_lossy(&out.stderr).trim().to_string()) }
}

fn check_hub_target_no_symlink(root: &Path, norm_rel: &str) -> Result<(), String> {
    let mut cur = root.to_path_buf();
    for seg in norm_rel.split('/').filter(|s| !s.is_empty()) {
        cur.push(seg);
        if let Ok(meta) = fs::symlink_metadata(&cur) {
            if meta.file_type().is_symlink() { return Err(format!("Symlink blocked in hub path: {norm_rel}")); }
        }
    }
    Ok(())
}

fn verify_hub_repo_clean_state(root: &Path) -> Result<String, i32> {
    let gdir_b = git_hub_cmd(root, &["rev-parse", "--git-dir"], None).map_err(|e| refuse_gate(&format!("hub-backup requires git repo: {e}")))?;
    let gdir_s = String::from_utf8_lossy(&gdir_b).trim().to_string();
    let gdir = if Path::new(&gdir_s).is_absolute() { PathBuf::from(gdir_s) } else { root.join(gdir_s) };
    for sentinel in ["MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD"] {
        if gdir.join(sentinel).exists() { return Err(refuse_gate(&format!("hub-backup blocked during git operation ({sentinel} exists)."))); }
    }
    let unmerged = git_hub_cmd(root, &["ls-files", "--unmerged"], None).unwrap_or_default();
    if !String::from_utf8_lossy(&unmerged).trim().is_empty() { return Err(refuse_gate("hub-backup blocked: unmerged index entries exist.")); }
    let head_b = git_hub_cmd(root, &["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], None).map_err(|_| refuse_gate("hub-backup requires HEAD commit."))?;
    git_hub_cmd(root, &["rev-parse", "--verify", "--quiet", "HEAD^{tree}"], None).map_err(|_| refuse_gate("hub-backup requires HEAD tree."))?;
    Ok(String::from_utf8_lossy(&head_b).trim().to_string())
}

fn detect_pre_edit_hub_mode(root: &Path, norm_rel: &str, #[allow(unused_variables)] abs_target: &Path) -> String {
    if let Ok(ls_out) = git_hub_cmd(root, &["ls-files", "-s", "--", norm_rel], None) {
        if let Some(m) = String::from_utf8_lossy(&ls_out).split_whitespace().next() {
            if m == "100755" { return "100755".to_string(); }
        }
    }
    #[cfg(unix)]
    if let Ok(meta) = fs::symlink_metadata(abs_target) {
        use std::os::unix::fs::PermissionsExt;
        if (meta.permissions().mode() & 0o111) != 0 { return "100755".to_string(); }
    }
    "100644".to_string()
}

fn plumb_isolated_hub_ref(root: &Path, slug: &str, norm_rel: &str, cur_head: &str, new_id: i64) -> Result<(bool, Option<String>, Option<String>, String), String> {
    let tmp_dir = TempHubDir::create()?;
    let idx = tmp_dir.0.join("hub.idx");
    let _ = git_hub_cmd(root, &["read-tree", "HEAD"], Some(&idx))?;
    let abs = root.join(norm_rel);
    let (existed, blob, mode) = if abs.is_file() {
        let m = detect_pre_edit_hub_mode(root, norm_rel, &abs);
        let path_arg = format!("--path={norm_rel}");
        let abs_s = abs.to_string_lossy().into_owned();
        let sha_b = git_hub_cmd(root, &["hash-object", "-w", &path_arg, "--", &abs_s], None)?;
        let sha = String::from_utf8_lossy(&sha_b).trim().to_string();
        let cache = format!("{m},{sha},{norm_rel}");
        git_hub_cmd(root, &["update-index", "--add", "--cacheinfo", &cache], Some(&idx))?;
        (true, Some(sha), Some(m))
    } else if abs.exists() {
        return Err(format!("hub-backup target is not a regular file: {norm_rel}"));
    } else {
        let lt = git_hub_cmd(root, &["ls-tree", "HEAD", "--", norm_rel], None).unwrap_or_default();
        let parts: Vec<&str> = std::str::from_utf8(&lt).unwrap_or("").split_whitespace().collect();
        if parts.len() >= 3 && parts[1] == "blob" { (true, Some(parts[2].to_string()), Some(parts[0].to_string())) } else { (false, None, None) }
    };
    let tree_b = git_hub_cmd(root, &["write-tree"], Some(&idx))?;
    let tree = String::from_utf8_lossy(&tree_b).trim().to_string();
    let msg = format!("tdq hub-backup: {new_id} {norm_rel}");
    let commit_b = git_hub_cmd(root, &["commit-tree", &tree, "-p", cur_head, "-m", &msg], None)?;
    let backup_ref = format!("refs/tdq-backups/{slug}/{new_id}");
    git_hub_cmd(root, &["update-ref", &backup_ref, String::from_utf8_lossy(&commit_b).trim(), ""], None)?;
    Ok((existed, blob, mode, backup_ref))
}

fn find_pending_hub_backup(items: &[Value], norm_rel: &str) -> Option<Value> {
    let want = if cfg!(any(target_os = "macos", target_os = "windows")) { norm_rel.to_ascii_lowercase() } else { norm_rel.to_string() };
    items.iter().find(|m| {
        m.get("kind").and_then(Value::as_str) == Some("hub_scope")
            && m.get("trang_thai").and_then(Value::as_str) == Some("cho")
            && m.get("backup_ref").and_then(Value::as_str).is_some_and(|s| !s.trim().is_empty())
            && m.get("target").and_then(Value::as_str).is_some_and(|t| {
                let cmp = if cfg!(any(target_os = "macos", target_os = "windows")) { t.to_ascii_lowercase() } else { t.to_string() };
                cmp == want
            })
    }).cloned()
}

pub(super) fn cmd_lech_hub_backup(
    tail: &[String],
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    mut items: Vec<Value>,
    want_json: bool,
) -> i32 {
    let flags = match parse_flag_pairs(tail, &["--file", "--target", "--reason", "--ly-do", "--ledger-id"], "lech") { Ok(f) => f, Err(rc) => return rc };
    let raw_file = flags.get("--file").or_else(|| flags.get("--target")).map(String::as_str).unwrap_or("").trim();
    let reason = flags.get("--reason").or_else(|| flags.get("--ly-do")).map(String::as_str).unwrap_or("").trim();
    if raw_file.is_empty() || reason.is_empty() { return fail_syntax("lech hub-backup requires --file <rel_path> and --reason \"<why>\"."); }
    let norm_rel = match crate::storage::resolve_scope_rel_strict(raw_file, Some(root)) { Ok(p) => p, Err(e) => return fail_syntax(&e) };
    if crate::cli::team_cmd::is_secret_blocked_path(&norm_rel) { return refuse_gate(&format!("Secret path blocked from hub-backup: {norm_rel}")); }
    if !crate::storage::is_core_hub_file(&norm_rel) { return fail_syntax(&format!("File `{norm_rel}` is not in CORE_HUB_FILES; use `lech add --kind scope`.")); }
    if let Err(e) = check_hub_target_no_symlink(root, &norm_rel) { return refuse_gate(&e); }
    let Some(slug) = active_req_str(state) else { return fail_syntax("hub-backup requires an active_request slug."); };
    if let Some(existing) = find_pending_hub_backup(&items, &norm_rel) {
        if want_json { println!("{}", serde_json::to_string_pretty(&existing).unwrap_or_default()); } else { println!("✅ lech hub-backup (existing): id={} backup_ref={}", existing["id"], existing["backup_ref"]); }
        return 0;
    }
    let cur_head = match verify_hub_repo_clean_state(root) { Ok(h) => h, Err(rc) => return rc };
    let new_id = items.iter().filter_map(|m| m.get("id").and_then(Value::as_i64)).max().unwrap_or(0) + 1;
    let (existed, blob, mode, backup_ref) = match plumb_isolated_hub_ref(root, slug, &norm_rel, &cur_head, new_id) { Ok(r) => r, Err(e) => return refuse_gate(&e) };
    let mut item_m = json!({
        "id": new_id, "kind": "hub_scope", "trang_thai": "cho", "target": norm_rel, "ly_do": reason.chars().take(400).collect::<String>(),
        "q": "HUB", "nguong": "CORE_HUB_FILES", "do": norm_rel, "chon": backup_ref, "existed_at_backup": existed,
        "pre_edit_blob_sha": blob, "pre_edit_mode": mode, "backup_ref": backup_ref, "git_head": cur_head,
        "waiver_kind": "hub_scope", "at": now_iso_offset(), "by": "claude"
    });
    if let Some(le) = flags.get("--ledger-id").map(String::as_str).map(str::trim).filter(|s| !s.is_empty()) { item_m["ledger_entry_id"] = json!(le); }
    items.push(item_m.clone());
    state.as_object_mut().unwrap().insert("lech_spec".to_string(), Value::Array(items));
    if let Err(rc) = save_state(root, default_root, state) { return rc; }
    if want_json { println!("{}", serde_json::to_string_pretty(&item_m).unwrap_or_default()); } else { println!("✅ lech hub-backup: id={} backup_ref={}", new_id, backup_ref); }
    0
}

fn sync_restored_git_exec_mode(
    #[allow(unused_variables)] root: &Path,
    #[allow(unused_variables)] target: &str,
    #[allow(unused_variables)] pre_edit_mode: &str,
) {
    #[cfg(not(unix))]
    if root.join(".git").exists()
        && git_hub_cmd(root, &["ls-files", "--error-unmatch", "--", target], None).is_ok()
    {
        let chmod = if pre_edit_mode == "100755" { "--chmod=+x" } else { "--chmod=-x" };
        let _ = git_hub_cmd(root, &["update-index", chmod, "--", target], None);
    }
}

fn restore_backed_up_target_1file(root: &Path, obj: &Map<String, Value>) -> Result<String, i32> {
    let raw_t = obj.get("target").and_then(Value::as_str).unwrap_or("").trim();
    let backup_ref = obj.get("backup_ref").and_then(Value::as_str).unwrap_or("").trim();
    let target = crate::storage::resolve_scope_rel_strict(raw_t, Some(root)).map_err(|e| refuse_gate(&e))?;
    check_hub_target_no_symlink(root, &target).map_err(|e| refuse_gate(&e))?;
    let abs = root.join(&target);
    if !obj.get("existed_at_backup").and_then(Value::as_bool).unwrap_or(false) {
        if let Err(e) = fs::remove_file(&abs) {
            if e.kind() != std::io::ErrorKind::NotFound { return Err(refuse_gate(&format!("Rollback remove failed: {e}"))); }
        }
        return Ok(target);
    }
    let exp_sha = obj.get("pre_edit_blob_sha").and_then(Value::as_str).unwrap_or("").trim();
    let tree_spec = format!("{backup_ref}^{{tree}}");
    let _ = git_hub_cmd(root, &["rev-parse", "--verify", "--quiet", &tree_spec], None).map_err(|e| refuse_gate(&format!("Missing backup tree: {e}")))?;
    let lt = git_hub_cmd(root, &["ls-tree", &tree_spec, "--", &target], None).map_err(|e| refuse_gate(&e))?;
    let blob_line = String::from_utf8_lossy(&lt);
    if !blob_line.split_whitespace().nth(2).is_some_and(|s| s == exp_sha) {
        return Err(refuse_gate(&format!("Backup tree blob mismatch for {target} at {backup_ref}")));
    }
    let bytes = git_hub_cmd(root, &["cat-file", "blob", exp_sha], None).map_err(|e| refuse_gate(&e))?;
    if let Some(par) = abs.parent() { fs::create_dir_all(par).map_err(|e| refuse_gate(&e.to_string()))?; }
    let tmp_f = abs.with_file_name(format!(".tdq-restore-{}.tmp", std::process::id()));
    fs::write(&tmp_f, &bytes).map_err(|e| refuse_gate(&e.to_string()))?;
    let pre_mode = obj.get("pre_edit_mode").and_then(Value::as_str).unwrap_or("100644");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let m = if pre_mode == "100755" { 0o755 } else { 0o644 };
        let _ = fs::set_permissions(&tmp_f, fs::Permissions::from_mode(m));
    }
    fs::rename(&tmp_f, &abs).map_err(|e| refuse_gate(&format!("Atomic rename failed: {e}")))?;
    sync_restored_git_exec_mode(root, &target, pre_mode);
    Ok(target)
}

pub(super) fn invalidate_ledger_on_lech_bac(root: &Path, slug: Option<&str>, target: &str) {
    let Some(s) = slug.filter(|v| !v.is_empty()) else { return };
    let Some(mut ledger) = crate::storage::read_spec_ledger(root, s) else { return };
    let wipe_all = crate::storage::is_core_hub_file(target);
    for e in &mut ledger.entries {
        if wipe_all
            || e.allowed_files.iter().any(|p| crate::storage::scope_pattern_matches(p, target))
            || e.related_tests.iter().any(|p| crate::storage::scope_pattern_matches(p, target))
        {
            e.receipt = None;
            e.fallback_receipt = None;
        }
    }
    let _ = crate::storage::write_spec_ledger_atomic(&crate::storage::spec_ledger_path(root, s), &ledger);
}

fn lech_item_id_eq(m: &Value, raw_clean: &str) -> bool {
    let Some(v) = m.get("id") else { return false };
    let s = if let Some(n) = v.as_u64() { n.to_string() }
        else if let Some(n) = v.as_i64() { n.to_string() }
        else if let Some(t) = v.as_str() { t.trim().to_string() }
        else { return false };
    !raw_clean.is_empty() && !s.is_empty() && s == raw_clean
}

pub(super) fn cmd_lech_decide(
    sub: &str,
    tail: &[String],
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    mut items: Vec<Value>,
    want_json: bool,
) -> i32 {
    let Some((raw_id, rest_flags)) = tail.split_first() else {
        return fail_syntax(&format!("lech {} needs an id: lech {} <id> --by \"<user sentence>\".", sub, sub));
    };
    let flags = match parse_flag_pairs(rest_flags, &["--by"], "lech") { Ok(f) => f, Err(rc) => return rc };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() { return fail_syntax(&format!("lech {} needs --by \"<the user's own words>\".", sub)); }
    let raw_clean = raw_id.trim();
    let Some(item) = items.iter_mut().find(|m| lech_item_id_eq(m, raw_clean)) else {
        return fail_syntax(&format!("lech {}: no spec deviation with id {:?}.", sub, raw_id));
    };
    let before = item.get("trang_thai").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if before != "cho" { state_iso_log(&format!("note: deviation #{} was already decided ({}); overriding.", raw_id, before)); }
    let mut rolled_target: Option<String> = None;
    let obj = item.as_object_mut().unwrap();
    if sub == "bac" && obj.get("backup_ref").and_then(Value::as_str).is_some_and(|s| !s.trim().is_empty()) {
        match restore_backed_up_target_1file(root, obj) {
            Ok(t) => rolled_target = Some(t),
            Err(rc) => return rc,
        }
    }
    obj.insert("trang_thai".to_string(), json!(sub));
    obj.insert("quyet_at".to_string(), json!(now_iso_offset()));
    obj.insert("quyet_by".to_string(), json!(by.chars().take(400).collect::<String>()));
    let out_item = item.clone();
    let slug_opt = active_req_str(state).map(str::to_string);
    if let Some(t) = rolled_target.as_deref() {
        invalidate_ledger_on_lech_bac(root, slug_opt.as_deref(), t);
        if matches!(effective_phase(state, false), "qc" | "report") {
            state.as_object_mut().unwrap().insert("phase".to_string(), json!("implement"));
            ghi_moc_phase(state, "implement", None);
        }
    }
    state.as_object_mut().unwrap().insert("lech_spec".to_string(), Value::Array(items));
    if let Err(rc) = save_state(root, default_root, state) { return rc; }
    state_iso_log(&format!("deviation #{} marked {}", raw_id, sub));
    if want_json { println!("{}", serde_json::to_string_pretty(&out_item).unwrap_or_default()); } else { println!("✅ lech {}: id={} trang_thai={}", sub, raw_id, sub); }
    0
}

pub(super) fn cmd_lech(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let Some((sub, tail)) = rest.split_first() else {
        return fail_syntax("lech needs a sub-command: add | list | duyet | bac | hub-backup.");
    };
    if !matches!(sub.as_str(), "add" | "list" | "duyet" | "bac" | "hub-backup") {
        return fail_syntax(&format!("lech: unknown sub-command {:?} (add | list | duyet | bac | hub-backup).", sub));
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    let items: Vec<Value> = state
        .get("lech_spec")
        .and_then(|v| v.as_array())
        .map(|arr| arr.iter().filter(|m| m.is_object()).cloned().collect())
        .unwrap_or_default();
    match sub.as_str() {
        "list" => cmd_lech_list(tail, &items, want_json),
        "add" => cmd_lech_add(tail, root, default_root, &mut state, items, want_json),
        "hub-backup" => cmd_lech_hub_backup(tail, root, default_root, &mut state, items, want_json),
        _ => cmd_lech_decide(sub, tail, root, default_root, &mut state, items, want_json),
    }
}

pub(super) fn escalate_preserve_lenses_rs(root: &Path, state: &mut Value, prev_domain: Option<&str>, esc_ts: &str) {
    let Some(raw) = prev_domain.map(str::trim).filter(|s| !s.is_empty()) else { return };
    let packs = load_domain_packs_rs(root);
    let canon = resolve_domain_alias_rs(&packs, raw);
    if canon == "code-build" {
        return;
    }
    if opt_trimmed_str(state.get("origin_domain_id")).is_none() {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("origin_domain_id".to_string(), json!(canon));
        }
    }
    if opt_trimmed_str(state.get("active_persona")).is_none() {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("active_persona".to_string(), json!(canon));
        }
        append_persona_history_rs(state, &canon, "escalate", Some(esc_ts));
    }
    let mut lenses = state
        .get("secondary_lenses")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();
    if !lenses.iter().any(|v| v.as_str() == Some(canon.as_str())) {
        lenses.push(json!(canon));
    }
    let norm = normalize_secondary_lenses(Some(&Value::Array(lenses)));
    if let Some(obj) = state.as_object_mut() {
        obj.insert("secondary_lenses".to_string(), Value::Array(norm));
    }
}

pub(super) fn escalate_reset_for_replan_rs(state: &mut Value) {
    let lane = effective_lane(state, false);
    let cur_phase = effective_phase(state, false).to_string();
    if lane == Some("full") {
        if state.get("plan_approved").and_then(|v| v.as_bool()) == Some(true) {
            state.as_object_mut().unwrap().insert("plan_approved".to_string(), json!(false));
        }
        if matches!(cur_phase.as_str(), "mode" | "implement" | "qc") {
            state.as_object_mut().unwrap().insert("phase".to_string(), json!("plan"));
            ghi_moc_phase(state, "plan", None);
        }
    } else if lane == Some("quick") {
        if state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true) {
            state.as_object_mut().unwrap().insert("quick_approved".to_string(), json!(false));
        }
        if matches!(cur_phase.as_str(), "mode" | "implement" | "qc") {
            state.as_object_mut().unwrap().insert("phase".to_string(), json!("analyze"));
            ghi_moc_phase(state, "analyze", None);
        }
    }
}

fn mint_ledger_for_inline_fix(root: &Path, state: &mut Value, slug: &str) -> Result<(), i32> {
    if !crate::storage::is_sdd2_slug(Some(slug))
        || effective_lane(state, false) != Some("full")
        || state.get("plan_approved").and_then(Value::as_bool) != Some(true)
    {
        return Ok(());
    }
    let rel = state
        .get("plan_file")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| format!("docs/tdq/plan/{}.md", slug));
    let plan_path = if Path::new(&rel).is_absolute() { PathBuf::from(&rel) } else { root.join(&rel) };
    if !plan_path.is_file() {
        return Err(refuse_gate(&format!("escalate-to-build --inline-fix refused: plan_file {} not found.", rel)));
    }
    let plan_sha = match doc_target_sha256(&plan_path, "plan") {
        Ok(sha) => sha,
        Err(e) => return Err(refuse_gate(&format!("escalate-to-build --inline-fix: cannot hash {}: {}", rel, e))),
    };
    let core_sha_opt = mint_sdd2_ledger_for_approve(root, state, slug, &rel, &plan_path, Some(&plan_sha))?;
    let obj = state.as_object_mut().unwrap();
    obj.insert("plan_sha256".to_string(), json!(plan_sha));
    if let Some(core_sha) = core_sha_opt {
        let mut desc = obj.get("plan_descriptor").and_then(Value::as_object).cloned().unwrap_or_default();
        desc.insert("spec_ledger_sha256".to_string(), json!(core_sha));
        desc.insert("canonical_hash_version".to_string(), json!(2));
        obj.insert("plan_descriptor".to_string(), Value::Object(desc));
    }
    Ok(())
}

pub(super) fn cmd_escalate_to_build(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (rest, inline_fix) = pop_bool_flag(&rest, "--inline-fix");
    let flags = match parse_flag_pairs(&rest, &["--by"], "escalate-to-build") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax("escalate-to-build requires --by \"<the user's own words>\".");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) if active_req_str(&s).is_some() => s,
        Ok(_) => return fail_syntax("No active TDQ request — run init first before escalate-to-build."),
        Err(rc) => return rc,
    };
    if inline_fix && !matches!(effective_phase(&state, false), "implement" | "qc") {
        return fail_syntax("escalate-to-build --inline-fix is only allowed when phase is implement or qc.");
    }
    let cu = effective_work_kind(&state, false);
    let domain_blocked = domain_requires_escalation(root, &state);
    if cu == "build" && !domain_blocked {
        warn_log("Request is already work_kind='build' — no escalation applied.");
        return echo_state("escalate-to-build", &state, want_json, root);
    }
    let prev_domain = opt_trimmed_str(state.get("domain_id"));
    let esc_ts = now_iso_offset();
    escalate_preserve_lenses_rs(root, &mut state, prev_domain.as_deref(), &esc_ts);
    let by_cut: String = by.chars().take(BY_MAX).collect();
    {
        let obj = state.as_object_mut().unwrap();
        obj.insert("work_kind".to_string(), json!("build"));
        obj.insert("domain_id".to_string(), json!("code-build"));
        obj.insert("downgrade_locked".to_string(), json!(true));
        obj.insert("escalated_from_investigate".to_string(), json!({ "by": by_cut, "at": esc_ts, "inline_fix": inline_fix }));
    }
    let slug_str = state.get("active_request").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if inline_fix {
        if let Err(rc) = mint_ledger_for_inline_fix(root, &mut state, &slug_str) {
            return rc;
        }
    } else {
        escalate_reset_for_replan_rs(&mut state);
    }
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    state_iso_log(&format!("escalate-to-build: slug={} inline_fix={}", slug_str, inline_fix));
    echo_state("escalate-to-build", &state, want_json, root)
}

pub(super) fn cmd_eval_enable(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let flags = match parse_flag_pairs(args, &["--by"], "eval-enable") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax("eval-enable needs --by \"<the user's own words>\"");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    let by_cut: String = by.chars().take(BY_MAX).collect();
    state.as_object_mut().unwrap().insert("eval_enabled".to_string(), json!({ "by": by_cut, "at": now_iso_offset() }));
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    println!("✅ eval-enable: by={}", py_repr(&by_cut));
    0
}

pub(super) fn cmd_hotfix(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (mut tier, mut by, mut pos) = ("nho".to_string(), String::new(), Vec::new());
    let mut i = 0;
    while i < rest.len() {
        if rest[i] == "--tier" && i + 1 < rest.len() {
            tier = rest[i + 1].trim().to_string();
            i += 2;
        } else if rest[i] == "--by" && i + 1 < rest.len() {
            by = rest[i + 1].trim().to_string();
            i += 2;
        } else {
            pos.push(rest[i].clone());
            i += 1;
        }
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    let slug = pos.first().cloned().or_else(|| active_req_str(&state).map(str::to_string)).unwrap_or_default();
    if slug.is_empty() {
        return fail_syntax("hotfix requires a slug or an active_request.");
    }
    if parse_slug(&slug).is_none() {
        return fail_syntax(&format!("Malformed slug: {}. Formula: {}", slug, SLUG_FORMULA));
    }
    let now = now_iso_offset();
    let by_val: String = if by.is_empty() { format!("hotfix tier={}", tier) } else { by }.chars().take(BY_MAX).collect();
    let mode = effective_mode(&state, false).unwrap_or("main");
    let started = state.get("started_at").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).map(str::to_string).unwrap_or_else(|| now.clone());
    let obj = state.as_object_mut().unwrap();
    obj.insert("active_request".to_string(), json!(slug));
    obj.insert("lane".to_string(), json!("quick"));
    obj.insert("loai_request".to_string(), json!("hotfix"));
    obj.insert("quick_approved".to_string(), json!(true));
    obj.insert("quick_approved_at".to_string(), json!(now));
    obj.insert("quick_approved_by".to_string(), json!(by_val));
    obj.insert("implement_mode".to_string(), json!(mode));
    obj.insert("phase".to_string(), json!("implement"));
    obj.insert("started_at".to_string(), json!(started));
    ghi_moc_phase(&mut state, "implement", None);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("hotfix", &state, want_json, root)
}

pub(super) fn cmd_reset(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (_rest, want_json) = pop_bool_flag(args, "--json");
    let mut state = default_state_value();
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("reset", &state, want_json, root)
}

fn p0_breaker_settings(root: &Path) -> (bool, i64) {
    let (mut enabled, mut threshold) = (true, 3i64);
    for rel in ["plugins/tdq-workflow-agy/tdq-config.json", "tdq-config.json", "docs/tdq/config.json"] {
        let Ok(raw) = fs::read_to_string(root.join(rel)) else { continue };
        let Ok(val) = serde_json::from_str::<Value>(&raw) else { continue };
        let Some(p0) = val.get("p0").and_then(Value::as_object) else { continue };
        if let Some(b) = p0.get("breaker_enabled").and_then(Value::as_bool) {
            enabled = b;
        }
        if let Some(n) = p0.get("breaker_consecutive_failures").and_then(Value::as_i64).filter(|&n| n >= 1) {
            threshold = n;
        }
    }
    (enabled, threshold)
}

/// Increment consecutive P0 failures and open the circuit breaker once threshold is reached.
pub fn record_p0_failure(root: &Path, default_root: &Path, error_msg: &str) -> Result<Value, i32> {
    let (enabled, threshold) = p0_breaker_settings(root);
    let mut state = load_state_v6_checked(root)?.unwrap_or_else(default_state_value);
    if !enabled {
        return Ok(state.get("p0_runtime").cloned().unwrap_or_else(default_p0_runtime));
    }
    let mut p0 = state.get("p0_runtime").cloned().unwrap_or_else(default_p0_runtime);
    let mut br = p0.get("breaker").and_then(Value::as_object).cloned().unwrap_or_default();
    let cur = br.get("consecutive_failures").and_then(Value::as_i64).unwrap_or(0).max(0);
    let count = cur + 1;
    let err_cut: String = error_msg.trim().chars().take(400).collect();
    br.insert("consecutive_failures".to_string(), json!(count));
    br.insert("last_error".to_string(), json!(err_cut));
    if count >= threshold {
        let opened = br.get("opened_at").and_then(Value::as_str).map(str::to_string).unwrap_or_else(now_iso_offset);
        br.insert("open".to_string(), json!(true));
        br.insert("opened_at".to_string(), json!(opened));
        warn_log(&format!("P0 circuit breaker opened at {} failure(s): {}", count, err_cut));
    } else {
        info_log(&format!("P0 failure {}/{}: {}", count, threshold, err_cut));
    }
    p0.as_object_mut().unwrap().insert("breaker".to_string(), Value::Object(br));
    state.as_object_mut().unwrap().insert("p0_runtime".to_string(), p0.clone());
    save_state(root, default_root, &mut state)?;
    Ok(p0)
}

/// Reset consecutive failure count to zero after a clean P0 check while breaker stays closed.
pub fn clear_p0_consecutive_failures(root: &Path, default_root: &Path) {
    let Ok(Some(mut state)) = load_state_v6_checked(root) else { return };
    let Some(p0) = state.get_mut("p0_runtime").and_then(Value::as_object_mut) else { return };
    let Some(br) = p0.get_mut("breaker").and_then(Value::as_object_mut) else { return };
    if br.get("open").and_then(Value::as_bool) == Some(true) {
        return;
    }
    if br.get("consecutive_failures").and_then(Value::as_i64).unwrap_or(0) > 0 {
        br.insert("consecutive_failures".to_string(), json!(0));
        br.insert("last_error".to_string(), Value::Null);
        let _ = save_state(root, default_root, &mut state);
    }
}

fn telemetry_row_belongs_to_active(row: &Map<String, Value>, active_slug: Option<&str>) -> bool {
    let row_slug = row.get("slug").or_else(|| row.get("request_slug")).or_else(|| row.get("request"))
        .and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty());
    match (active_slug.map(str::trim).filter(|s| !s.is_empty()), row_slug) {
        (Some(active), Some(rs)) => rs == active,
        (Some(_), None) | (None, None) => true,
        (None, Some(_)) => false,
    }
}

fn archive_active_telemetry_on_reset(root: &Path, active_slug: Option<&str>) {
    let tel_path = root.join("docs").join("tdq").join(".tdq-agent-telemetry.jsonl");
    let Ok(raw) = fs::read_to_string(&tel_path) else { return };
    let (mut archived, mut kept) = (Vec::new(), Vec::new());
    for line in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
        let belongs = serde_json::from_str::<Value>(line).ok()
            .and_then(|v| v.as_object().map(|obj| telemetry_row_belongs_to_active(obj, active_slug)))
            .unwrap_or(true);
        if belongs { archived.push(line.to_string()); } else { kept.push(line.to_string()); }
    }
    if archived.is_empty() {
        return;
    }
    let arch_path = crate::storage::runtime_dir_path(root).join("telemetry-reset-archive.jsonl");
    if let Some(parent) = arch_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&arch_path) {
        let _ = f.write_all(format!("{}\n", archived.join("\n")).as_bytes());
    }
    if kept.is_empty() {
        let _ = fs::remove_file(&tel_path);
    } else {
        let _ = crate::lock::atomic_write_file(&tel_path, format!("{}\n", kept.join("\n")).as_bytes());
    }
}

pub(super) fn cmd_record_p0_failure(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let flags = match parse_flag_pairs(&rest, &["--error"], "record-p0-failure") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let err_msg = flags.get("--error").map(String::as_str).unwrap_or("p0_failure");
    let p0 = match record_p0_failure(root, default_root, err_msg) {
        Ok(v) => v,
        Err(rc) => return rc,
    };
    if want_json {
        println!("{}", serde_json::to_string_pretty(&p0).unwrap_or_default());
    } else {
        let open = p0["breaker"]["open"].as_bool().unwrap_or(false);
        let cnt = p0["breaker"]["consecutive_failures"].as_i64().unwrap_or(0);
        println!("recorded P0 failure: open={} consecutive_failures={}", open, cnt);
    }
    0
}

pub(super) fn cmd_reset_breaker(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    if let Some(bad) = rest.first() {
        return fail_syntax(&format!("reset-breaker: unexpected argument {:?}.", bad));
    }
    let mut active_slug: Option<String> = None;
    let p0_rt = match load_state_v6_checked(root) {
        Ok(None) => default_p0_runtime(),
        Ok(Some(mut state)) => {
            active_slug = active_req_str(&state).map(str::to_string);
            let mut p0 = state.get("p0_runtime").cloned().unwrap_or_else(default_p0_runtime);
            p0.as_object_mut().unwrap().insert("breaker".to_string(), default_p0_runtime()["breaker"].clone());
            if let Some(b) = p0.get_mut("budget").and_then(|v| v.as_object_mut()) {
                b.insert("hard_stopped".to_string(), json!(false));
            }
            state.as_object_mut().unwrap().insert("p0_runtime".to_string(), p0.clone());
            if let Err(rc) = save_state(root, default_root, &mut state) {
                return rc;
            }
            p0
        }
        Err(rc) => return rc,
    };
    archive_active_telemetry_on_reset(root, active_slug.as_deref());
    if want_json {
        println!("{}", serde_json::to_string_pretty(&p0_rt).unwrap_or_default());
    } else {
        println!("✅ reset-breaker: open=False hard_stopped=False");
    }
    0
}

pub(super) fn cmd_reopen_spec(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let flags = match parse_flag_pairs(&rest, &["--by"], "reopen-spec") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax("reopen-spec requires --by \"<user reason>\".");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) if active_req_str(&s).is_some() => s,
        Ok(_) => return fail_syntax("No active TDQ request — run init first before reopen-spec."),
        Err(rc) => return rc,
    };
    let prev_phase = effective_phase(&state, false).to_string();
    let now = now_iso_offset();
    let by_cut: String = by.chars().take(BY_MAX).collect();
    clear_spec_and_downstream_approvals(&mut state, &by_cut, &now, &prev_phase);
    ghi_moc_phase(&mut state, "spec", Some(&now));
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    state_iso_log(&format!("reopen-spec: from_phase={} by={}", prev_phase, by_cut));
    echo_state("reopen-spec", &state, want_json, root)
}

fn clear_spec_and_downstream_approvals(state: &mut Value, by_cut: &str, now: &str, prev_phase: &str) {
    let obj = state.as_object_mut().unwrap();
    for k in ["spec_approved", "plan_approved"] {
        obj.insert(k.to_string(), json!(false));
    }
    for k in [
        "spec_approved_at", "spec_approved_by", "spec_sha256", "spec_descriptor",
        "plan_approved_at", "plan_approved_by", "plan_sha256", "plan_descriptor",
        "implement_mode", "implement_pause",
    ] {
        obj.insert(k.to_string(), Value::Null);
    }
    obj.insert("phase".to_string(), json!("spec"));
    obj.insert("spec_reopened".to_string(), json!({ "by": by_cut, "at": now, "from_phase": prev_phase }));
}

