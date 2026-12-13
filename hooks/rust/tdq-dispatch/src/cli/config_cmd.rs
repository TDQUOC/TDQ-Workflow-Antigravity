//! Rust CLI implementations for `tdq config`, `tdq lease`, `tdq readiness`, and `tdq lsp`.

use crate::cli::DELEGATE_EXIT;
use crate::lock::{acquire_sidecar_lock, atomic_write_file, is_lease_expired};
use crate::storage::{now_iso_utc, parse_iso_utc_epoch};
use regex::Regex;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const DEFAULT_MAX_QC_SUBAGENTS: i64 = 5;
const DEFAULT_AUTO_ESCALATE_RETRIES: i64 = 2;
const DEFAULT_TEAM_MAX_PARALLEL: usize = 6;
const MIN_TEAM_MAX_PARALLEL: i64 = 1;
const MAX_TEAM_MAX_PARALLEL: i64 = 16;
const DEFAULT_TEAM_TCAS_MODE: &str = "symbol";
const EXIT_OK: i32 = 0;
const EXIT_THIEU: i32 = 3;
const NGUONG_FILE: usize = 3;
const HAN_GIAY: u64 = 24 * 3600;
const CHO_CHI_MUC_GIAY: u64 = 60;
const TRAN_DOC_FILE: u64 = 1_000_000;
const FILE_BANG: &str = "docs/tdq/.tdq-lsp-module.json";

const UNLIMITED_KEYWORDS: &[&str] = &["0", "unlimited", "none", "khong-gioi-han"];
const BOOL_ENV_OVERRIDES: &[(&str, &str, &str)] = &[
    ("TDQ_MCP_QUARANTINE_ENABLED", "p0", "mcp_quarantine_enabled"),
    ("TDQ_DOMAIN_ROUTER_ENABLED", "p1", "domain_router_enabled"),
    ("TDQ_ZERO_DOWNGRADE_ENABLED", "p1", "zero_downgrade_enabled"),
    ("TDQ_DISABLE_ASK_QUESTION_UI", "interview", "disable_ask_question_ui"),
    ("TDQ_SWARM_ASK_ON_OPEN", "swarm", "ask_on_open"),
    ("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "team", "allow_doc_only_file_luat"),
    ("TDQ_REUSE_CHECK_CACHE", "team", "reuse_check_cache"),
    ("TDQ_WORKTREE_POOL_DEFAULT", "team", "worktree_pool_default"),
    ("TDQ_MEMORY_ENABLED", "memory", "enabled"),
    ("PAPERCLIP_BRIDGE_ENABLED", "paperclip_bridge", "enabled"),
    ("TDQ_PAPERCLIP_BRIDGE_ENABLED", "paperclip_bridge", "enabled"),
];

/// Validated plain-chat interview and UI-disable settings.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InterviewConfig {
    pub disable_ask_question_ui: bool,
    pub channel: String,
    pub question_ui_mode: String,
    pub option_include_example: bool,
    pub max_questions_per_round: usize,
    pub auto_derive_muc_qc: bool,
}

impl Default for InterviewConfig {
    fn default() -> Self {
        Self {
            disable_ask_question_ui: true,
            channel: "plain_chat".to_string(),
            question_ui_mode: "markdown_table".to_string(),
            option_include_example: true,
            max_questions_per_round: 4,
            auto_derive_muc_qc: true,
        }
    }
}

/// Validated multi-agent team scheduler and pool settings.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TeamConfig {
    pub max_parallel_branches: usize,
    pub allow_doc_only_file_luat: bool,
    pub tcas_mode: String,
    pub reuse_check_cache: bool,
    pub worktree_pool_default: bool,
}

impl Default for TeamConfig {
    fn default() -> Self {
        Self {
            max_parallel_branches: DEFAULT_TEAM_MAX_PARALLEL,
            allow_doc_only_file_luat: true,
            tcas_mode: DEFAULT_TEAM_TCAS_MODE.to_string(),
            reuse_check_cache: true,
            worktree_pool_default: false,
        }
    }
}

fn log_enabled(silenced: bool) -> bool {
    !silenced && env::var("TDQ_LOG").as_deref() != Ok("0")
}

fn emit_log(tag: &str, msg: &str, silenced: bool) {
    if log_enabled(silenced) {
        eprintln!("[{}] {}: {}", now_iso_utc(), tag, msg);
    }
}

fn home_dir() -> Option<PathBuf> {
    if cfg!(windows) {
        env::var_os("USERPROFILE")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("HOME").filter(|v| !v.is_empty()))
            .map(PathBuf::from)
    } else {
        env::var_os("HOME")
            .filter(|v| !v.is_empty())
            .or_else(|| env::var_os("USERPROFILE").filter(|v| !v.is_empty()))
            .map(PathBuf::from)
    }
}

fn expand_user(raw: &str) -> PathBuf {
    if raw == "~" || raw.starts_with("~/") || raw.starts_with("~\\") {
        if let Some(h) = home_dir() {
            let tail = raw.trim_start_matches('~').trim_start_matches(['/', '\\']);
            return if tail.is_empty() { h } else { h.join(tail) };
        }
    }
    PathBuf::from(raw)
}

fn now_epoch_f64() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
}

// ---------------------------------------------------------------------------
// tdq config
// ---------------------------------------------------------------------------

fn default_agents_value() -> Value {
    json!({
        "default_model": "inherit",
        "auto_escalate_retries": DEFAULT_AUTO_ESCALATE_RETRIES,
        "model_ladder": [
            {"tier": 1, "family": "gemini-3.8-flash", "invoke_model": "flash", "swarm_models": ["gemini-3.8-flash-low", "gemini-3.8-flash-medium", "gemini-3.8-flash-high"], "use_for": "trinh-sat-don-gian"},
            {"tier": 2, "family": "gemini-4-hydrogen", "invoke_model": "inherit", "swarm_models": ["gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high", "gemini-4-hydrogen-xhigh"], "use_for": "code-chuan"},
            {"tier": 3, "family": "gemini-4-neon", "invoke_model": "inherit", "swarm_models": ["gemini-4-neon-low", "gemini-4-neon-medium", "gemini-4-neon-high", "gemini-4-neon-xhigh"], "use_for": "suy-luan-sau-qc-rust"},
            {"tier": 4, "family": "gemini-4-carbon", "invoke_model": "pro", "swarm_models": ["gemini-4-carbon-low", "gemini-4-carbon-medium", "gemini-4-carbon-high"], "use_for": "bao-mat-va-leo-thang"}
        ]
    })
}

fn default_config_value() -> Value {
    json!({
        "qc": {
            "ultra_max_subagents": DEFAULT_MAX_QC_SUBAGENTS,
            "full_light_qc": true,
            "allow_unlimited_keywords": ["0", "unlimited", "none", "khong-gioi-han"]
        },
        "agents": default_agents_value(),
        "p0": {
            "lease_enabled": true, "lease_ttl_sec": 300,
            "breaker_enabled": true, "breaker_consecutive_failures": 3,
            "mcp_quarantine_enabled": true, "mcp_mode": "balanced",
            "enforcement_profile": "guided", "oldest_dispatch_share": 4,
            "budget_caps": {"soft_warn_ratio": 0.8, "hard_stop_tokens": Value::Null, "hard_stop_usd": Value::Null}
        },
        "p1": {"domain_router_enabled": true, "zero_downgrade_enabled": true},
        "paperclip_bridge": {"enabled": false},
        "interview": {
            "disable_ask_question_ui": true,
            "channel": "plain_chat",
            "question_ui_mode": "markdown_table",
            "option_include_example": true,
            "max_questions_per_round": 4,
            "auto_derive_muc_qc": true
        },
        "swarm": {
            "ask_on_open": false, "ask_lanes": ["full"], "strict_opt_in": true,
            "role_models": {
                "worker": "gemini-4-hydrogen-xhigh", "worker_complex": "gemini-4-hydrogen-xhigh",
                "explorer": "gemini-4-hydrogen-high", "integrator": "gemini-4-hydrogen-xhigh",
                "monitor": "gemini-4-hydrogen-high", "planner": "inherit",
                "plan_verifier": "inherit", "qc_tester": "inherit", "redteam_reviewer": "inherit"
            },
            "workspace_policy": {"concurrent_writers": "branch", "readers_verifiers_integrator": "inherit"}
        },
        "team": {
            "max_parallel_branches": DEFAULT_TEAM_MAX_PARALLEL, "allow_doc_only_file_luat": true,
            "tcas_mode": DEFAULT_TEAM_TCAS_MODE, "reuse_check_cache": true, "worktree_pool_default": false
        },
        "memory": {
            "enabled": true, "auto_harvest_on_finish": true, "digest_max_chars": 400,
            "project_max_bytes": 2600, "project_max_entries": 40, "user_max_entries": 24, "ttl_days": 60
        }
    })
}

fn find_plugin_config_path(default_root: &Path) -> Option<PathBuf> {
    let mut cands = Vec::new();
    for var in ["TDQ_PLUGIN_ROOT", "PLUGIN_ROOT"] {
        if let Ok(val) = env::var(var) {
            if !val.trim().is_empty() {
                cands.push(PathBuf::from(val.trim()).join("tdq-config.json"));
            }
        }
    }
    if let Ok(exe) = env::current_exe() {
        if let Some(pkg) = exe.parent().and_then(|p| p.parent()) {
            cands.push(pkg.join("tdq-config.json"));
        }
    }
    cands.push(default_root.join("plugins").join("tdq-workflow-agy").join("tdq-config.json"));
    cands.push(default_root.join("tdq-config.json"));
    if let Some(h) = home_dir() {
        cands.push(h.join(".gemini").join("config").join("plugins").join("tdq-workflow-agy").join("tdq-config.json"));
    }
    cands.into_iter().find(|p| p.is_file())
}

fn read_json_obj_checked(path: &Path, label: &str) -> (Option<Map<String, Value>>, bool) {
    if !path.is_file() {
        return (None, true);
    }
    let Ok(raw) = fs::read_to_string(path) else {
        emit_log("tdq_config", &format!("WARN unreadable {} config at {}", label, path.display()), false);
        return (None, false);
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        emit_log("tdq_config", &format!("WARN unreadable {} config at {}", label, path.display()), false);
        return (None, false);
    };
    match val {
        Value::Object(map) => (Some(map), true),
        _ => {
            emit_log("tdq_config", &format!("WARN {} config at {} is not a JSON object; using defaults", label, path.display()), false);
            (None, false)
        }
    }
}

fn deep_merge_map(base: &mut Map<String, Value>, layer: &Map<String, Value>) {
    for (key, value) in layer {
        match (base.get_mut(key), value) {
            (Some(Value::Object(bsub)), Value::Object(lsub)) => deep_merge_map(bsub, lsub),
            (Some(Value::Object(_)), _) => {
                emit_log("tdq_config", &format!("WARN ignoring non-object override for section {:?}", key), false);
            }
            _ => {
                base.insert(key.clone(), value.clone());
            }
        }
    }
}

fn parse_bool_val(raw: &Value, label: &str) -> Option<bool> {
    match raw {
        Value::Bool(b) => Some(*b),
        Value::Number(n) if n.as_i64() == Some(0) => Some(false),
        Value::Number(n) if n.as_i64() == Some(1) => Some(true),
        Value::String(s) => match s.trim().to_ascii_lowercase().as_str() {
            "1" | "true" | "yes" | "on" => Some(true),
            "0" | "false" | "no" | "off" => Some(false),
            _ => {
                emit_log("tdq_config", &format!("WARN invalid boolean {}={:?}; ignoring override", label, s), false);
                None
            }
        },
        _ => {
            emit_log("tdq_config", &format!("WARN invalid boolean {}={}; ignoring override", label, raw), false);
            None
        }
    }
}

fn parse_profile_val(raw: &Value, label: &str) -> Option<String> {
    if let Some(s) = raw.as_str() {
        let norm = s.trim().to_ascii_lowercase();
        if matches!(norm.as_str(), "guided" | "strict") {
            return Some(norm);
        }
    }
    emit_log("tdq_config", &format!("WARN invalid {}={}; ignoring override", label, raw), false);
    None
}

fn normalize_section_bools(
    cfg: &mut Map<String, Value>,
    prev: &Map<String, Value>,
    layer_sec: &Map<String, Value>,
    sec: &str,
    keys: &[&str],
) {
    let Some(Value::Object(target)) = cfg.get_mut(sec) else {
        return;
    };
    for &key in keys {
        let Some(val) = layer_sec.get(key) else {
            continue;
        };
        if let Some(parsed) = parse_bool_val(val, &format!("{}.{}", sec, key)) {
            target.insert(key.to_string(), Value::Bool(parsed));
        } else if let Some(prev_val) = prev.get(key) {
            target.insert(key.to_string(), prev_val.clone());
        }
    }
}

fn parse_team_parallel_val(raw: &Value, label: &str) -> Option<usize> {
    let n = match raw {
        Value::Number(num) => num.as_i64(),
        Value::String(s) => s.trim().parse::<i64>().ok(),
        _ => None,
    };
    let Some(val) = n else {
        emit_log("tdq_config", &format!("WARN invalid {}={}; ignoring override", label, raw), false);
        return None;
    };
    let clamped = val.clamp(MIN_TEAM_MAX_PARALLEL, MAX_TEAM_MAX_PARALLEL) as usize;
    if clamped as i64 != val {
        emit_log("tdq_config", &format!("WARN clamped {}={} to {}", label, val, clamped), false);
    }
    Some(clamped)
}

fn parse_tcas_mode_val(raw: &Value, label: &str) -> Option<String> {
    if let Some(s) = raw.as_str() {
        let norm = s.trim().to_ascii_lowercase();
        if matches!(norm.as_str(), "symbol" | "import") {
            return Some(norm);
        }
    }
    emit_log("tdq_config", &format!("WARN invalid {}={}; ignoring override", label, raw), false);
    None
}

fn normalize_team_layer(cfg: &mut Map<String, Value>, prev_team: &Map<String, Value>, layer: &Map<String, Value>) {
    let Some(Value::Object(lteam)) = layer.get("team") else {
        return;
    };
    let Some(Value::Object(team)) = cfg.get_mut("team") else {
        return;
    };
    if let Some(raw_cap) = lteam.get("max_parallel_branches") {
        if let Some(cap) = parse_team_parallel_val(raw_cap, "team.max_parallel_branches") {
            team.insert("max_parallel_branches".to_string(), Value::from(cap as u64));
        } else if let Some(prev) = prev_team.get("max_parallel_branches") {
            team.insert("max_parallel_branches".to_string(), prev.clone());
        }
    }
    if let Some(raw_mode) = lteam.get("tcas_mode") {
        if let Some(mode) = parse_tcas_mode_val(raw_mode, "team.tcas_mode") {
            team.insert("tcas_mode".to_string(), Value::String(mode));
        } else if let Some(prev) = prev_team.get("tcas_mode") {
            team.insert("tcas_mode".to_string(), prev.clone());
        }
    }
}

fn parse_positive_int_val(raw: &Value, label: &str) -> Option<i64> {
    let n = match raw {
        Value::Number(num) => num.as_i64(),
        Value::String(s) => s.trim().parse::<i64>().ok(),
        _ => None,
    };
    if let Some(val) = n {
        if val >= 1 {
            return Some(val);
        }
    }
    emit_log("tdq_config", &format!("WARN invalid positive int {}={}; ignoring override", label, raw), false);
    None
}

fn normalize_memory_layer(cfg: &mut Map<String, Value>, prev_mem: &Map<String, Value>, layer: &Map<String, Value>) {
    let Some(Value::Object(lmem)) = layer.get("memory") else { return };
    let Some(Value::Object(mem)) = cfg.get_mut("memory") else { return };
    for key in ["digest_max_chars", "project_max_bytes", "project_max_entries", "user_max_entries", "ttl_days"] {
        let Some(raw_val) = lmem.get(key) else { continue };
        if let Some(parsed) = parse_positive_int_val(raw_val, &format!("memory.{}", key)) {
            mem.insert(key.to_string(), Value::from(parsed));
        } else if let Some(prev) = prev_mem.get(key) {
            mem.insert(key.to_string(), prev.clone());
        }
    }
}

fn merge_config_layer(cfg: &mut Map<String, Value>, layer: &Map<String, Value>) {
    let sec_keys: [(&str, &[&str]); 7] = [
        ("p0", &["mcp_quarantine_enabled"]),
        ("p1", &["domain_router_enabled", "zero_downgrade_enabled"]),
        ("paperclip_bridge", &["enabled"]),
        ("interview", &["disable_ask_question_ui", "option_include_example", "auto_derive_muc_qc"]),
        ("swarm", &["ask_on_open", "strict_opt_in"]),
        ("team", &["allow_doc_only_file_luat", "reuse_check_cache", "worktree_pool_default"]),
        ("memory", &["enabled", "auto_harvest_on_finish"]),
    ];
    let prevs: HashMap<&str, Map<String, Value>> = sec_keys
        .iter()
        .map(|&(s, _)| {
            let m = cfg.get(s).and_then(|v| v.as_object()).cloned().unwrap_or_default();
            (s, m)
        })
        .collect();
    deep_merge_map(cfg, layer);
    for &(sec, keys) in &sec_keys {
        if let Some(Value::Object(lsec)) = layer.get(sec) {
            normalize_section_bools(cfg, &prevs[sec], lsec, sec, keys);
        }
    }
    if let Some(Value::Object(lp0)) = layer.get("p0") {
        if let Some(raw_p) = lp0.get("enforcement_profile") {
            if let Some(Value::Object(p0)) = cfg.get_mut("p0") {
                if let Some(parsed) = parse_profile_val(raw_p, "p0.enforcement_profile") {
                    p0.insert("enforcement_profile".to_string(), Value::String(parsed));
                } else if let Some(prev_p) = prevs["p0"].get("enforcement_profile") {
                    p0.insert("enforcement_profile".to_string(), prev_p.clone());
                }
            }
        }
    }
    normalize_team_layer(cfg, &prevs["team"], layer);
    normalize_memory_layer(cfg, &prevs["memory"], layer);
    apply_flat_p1_fallback(cfg, layer);
}

fn apply_flat_p1_fallback(cfg: &mut Map<String, Value>, layer: &Map<String, Value>) {
    let Some(raw) = layer.get("domain_router_enabled") else {
        return;
    };
    if layer.get("p1").and_then(|v| v.as_object()).map(|m| m.contains_key("domain_router_enabled")).unwrap_or(false) {
        return;
    }
    if let Some(parsed) = parse_bool_val(raw, "domain_router_enabled") {
        if let Some(Value::Object(p1)) = cfg.get_mut("p1") {
            p1.insert("domain_router_enabled".to_string(), Value::Bool(parsed));
        }
    }
}

fn apply_env_overrides(cfg: &mut Map<String, Value>) {
    if let Ok(raw) = env::var("TDQ_MAX_QC_SUBAGENTS") {
        let s = raw.trim();
        if !s.is_empty() {
            if let Some(Value::Object(qc)) = cfg.get_mut("qc") {
                let val = s.parse::<i64>().map(Value::from).unwrap_or_else(|_| Value::String(s.to_string()));
                qc.insert("ultra_max_subagents".to_string(), val);
            }
        }
    }
    for &(env_name, sec, key) in BOOL_ENV_OVERRIDES {
        if let Ok(raw) = env::var(env_name) {
            if !raw.trim().is_empty() {
                if let Some(parsed) = parse_bool_val(&Value::String(raw), env_name) {
                    if let Some(Value::Object(m)) = cfg.get_mut(sec) {
                        m.insert(key.to_string(), Value::Bool(parsed));
                    }
                }
            }
        }
    }
    if let Ok(raw) = env::var("TDQ_ENFORCEMENT_PROFILE") {
        if !raw.trim().is_empty() {
            if let Some(parsed) = parse_profile_val(&Value::String(raw), "TDQ_ENFORCEMENT_PROFILE") {
                if let Some(Value::Object(p0)) = cfg.get_mut("p0") {
                    p0.insert("enforcement_profile".to_string(), Value::String(parsed));
                }
            }
        }
    }
    if let Ok(raw) = env::var("TDQ_MAX_PARALLEL_BRANCHES") {
        if !raw.trim().is_empty() {
            if let Some(cap) = parse_team_parallel_val(&Value::String(raw), "TDQ_MAX_PARALLEL_BRANCHES") {
                if let Some(Value::Object(team)) = cfg.get_mut("team") {
                    team.insert("max_parallel_branches".to_string(), Value::from(cap as u64));
                }
            }
        }
    }
    if let Ok(raw) = env::var("TDQ_TCAS_MODE") {
        if !raw.trim().is_empty() {
            if let Some(mode) = parse_tcas_mode_val(&Value::String(raw), "TDQ_TCAS_MODE") {
                if let Some(Value::Object(team)) = cfg.get_mut("team") {
                    team.insert("tcas_mode".to_string(), Value::String(mode));
                }
            }
        }
    }
}

/// Resolve validated plain-chat interview and UI-disable configuration (`env > docs/tdq/config.json > plugin > true`).
pub fn load_interview_config(cwd: &Path, default_root: &Path) -> InterviewConfig {
    let cfg = load_effective_config(cwd, default_root);
    let mut out = InterviewConfig::default();
    let Some(iv) = cfg.get("interview").and_then(Value::as_object) else {
        return out;
    };
    if let Some(b) = iv.get("disable_ask_question_ui").and_then(Value::as_bool) {
        out.disable_ask_question_ui = b;
    }
    if let Some(ch) = iv.get("channel").and_then(Value::as_str) {
        let norm = ch.trim().to_ascii_lowercase();
        if matches!(norm.as_str(), "plain_chat" | "ask_question") {
            out.channel = norm;
        }
    }
    if let Some(m) = iv.get("question_ui_mode").and_then(Value::as_str) {
        let norm = m.trim().to_ascii_lowercase();
        if matches!(norm.as_str(), "markdown_table" | "widget_plus_markdown" | "markdown_only" | "hybrid") {
            out.question_ui_mode = norm;
        }
    }
    if let Some(b) = iv.get("option_include_example").and_then(Value::as_bool) {
        out.option_include_example = b;
    }
    if let Some(n) = iv.get("max_questions_per_round").and_then(|v| parse_positive_int_val(v, "interview.max_questions_per_round")) {
        out.max_questions_per_round = n.clamp(1, 8) as usize;
    }
    if let Some(b) = iv.get("auto_derive_muc_qc").and_then(Value::as_bool) {
        out.auto_derive_muc_qc = b;
    }
    out
}

/// Resolve normalized team concurrency, doc-only delegation, TCAS, and pool settings.
pub fn load_team_config(cwd: &Path, default_root: &Path) -> TeamConfig {
    let cfg = load_effective_config(cwd, default_root);
    let mut out = TeamConfig::default();
    let Some(team) = cfg.get("team").and_then(Value::as_object) else {
        return out;
    };
    if let Some(cap) = team.get("max_parallel_branches").and_then(|v| parse_team_parallel_val(v, "team.max_parallel_branches")) {
        out.max_parallel_branches = cap;
    }
    if let Some(b) = team.get("allow_doc_only_file_luat").and_then(Value::as_bool) {
        out.allow_doc_only_file_luat = b;
    }
    if let Some(m) = team.get("tcas_mode").and_then(|v| parse_tcas_mode_val(v, "team.tcas_mode")) {
        out.tcas_mode = m;
    }
    if let Some(b) = team.get("reuse_check_cache").and_then(Value::as_bool) {
        out.reuse_check_cache = b;
    }
    if let Some(b) = team.get("worktree_pool_default").and_then(Value::as_bool) {
        out.worktree_pool_default = b;
    }
    out
}

fn load_effective_config(cwd: &Path, default_root: &Path) -> Value {
    let mut cfg = default_config_value().as_object().unwrap().clone();
    if let Some(ppath) = find_plugin_config_path(default_root) {
        let (pdata, pok) = read_json_obj_checked(&ppath, "plugin");
        if !pok {
            cfg = default_config_value().as_object().unwrap().clone();
        } else if let Some(m) = pdata {
            merge_config_layer(&mut cfg, &m);
        }
    }
    let proj_file = cwd.join("docs").join("tdq").join("config.json");
    let (jdata, jok) = read_json_obj_checked(&proj_file, "project");
    if !jok {
        cfg = default_config_value().as_object().unwrap().clone();
    } else if let Some(m) = jdata {
        merge_config_layer(&mut cfg, &m);
    }
    apply_env_overrides(&mut cfg);
    Value::Object(cfg)
}

fn max_qc_from_config(cfg: &Value) -> Option<i64> {
    let qc = cfg.get("qc").and_then(|v| v.as_object());
    let keywords: HashSet<String> = qc
        .and_then(|m| m.get("allow_unlimited_keywords"))
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str().map(|s| s.trim().to_ascii_lowercase()))
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_else(|| UNLIMITED_KEYWORDS.iter().map(|s| s.to_string()).collect());
    let raw = qc.and_then(|m| m.get("ultra_max_subagents"));
    match raw {
        None => Some(DEFAULT_MAX_QC_SUBAGENTS),
        Some(Value::Bool(_)) => Some(DEFAULT_MAX_QC_SUBAGENTS),
        Some(Value::Number(n)) => match n.as_i64() {
            Some(0) => None,
            Some(v) if v > 0 => Some(v),
            _ => Some(DEFAULT_MAX_QC_SUBAGENTS),
        },
        Some(Value::String(s)) => {
            let norm = s.trim().to_ascii_lowercase();
            if keywords.contains(&norm) {
                return None;
            }
            match norm.parse::<i64>() {
                Ok(0) => None,
                Ok(v) if v > 0 => Some(v),
                _ => Some(DEFAULT_MAX_QC_SUBAGENTS),
            }
        }
        _ => Some(DEFAULT_MAX_QC_SUBAGENTS),
    }
}

fn extract_ladder(cfg: &Value) -> Vec<Value> {
    let raw = cfg.get("agents").and_then(|a| a.get("model_ladder")).and_then(|v| v.as_array());
    let valid = raw.filter(|arr| !arr.is_empty() && arr.iter().all(|v| v.is_object()));
    let mut ladder = match valid {
        Some(arr) => arr.clone(),
        None => default_config_value()["agents"]["model_ladder"].as_array().unwrap().clone(),
    };
    ladder.sort_by_key(|e| e.get("tier").and_then(|t| t.as_i64()).unwrap_or(99));
    ladder
}

fn print_config_show_text(cfg: &Value) {
    let cap = max_qc_from_config(cfg);
    let cap_lbl = cap.map(|c| c.to_string()).unwrap_or_else(|| "unlimited".to_string());
    let agents = cfg.get("agents").and_then(|v| v.as_object());
    let def_model = agents.and_then(|a| a.get("default_model")).and_then(|v| v.as_str()).unwrap_or("inherit");
    let retries = agents.and_then(|a| a.get("auto_escalate_retries")).and_then(|v| v.as_i64()).unwrap_or(DEFAULT_AUTO_ESCALATE_RETRIES);
    println!("ultra_max_subagents: {}", cap_lbl);
    println!("default_model: {}", def_model);
    println!("auto_escalate_retries: {}", retries);
    for tier in extract_ladder(cfg) {
        let t = tier.get("tier").and_then(|v| v.as_i64()).map(|n| n.to_string()).unwrap_or_default();
        let fam = tier.get("family").and_then(|v| v.as_str()).unwrap_or("");
        let inv = tier.get("invoke_model").and_then(|v| v.as_str()).unwrap_or("");
        let use_for = tier.get("use_for").and_then(|v| v.as_str()).unwrap_or("");
        println!("tier {}: {} (invoke={}, use_for={})", t, fam, inv, use_for);
    }
}

fn parse_config_args(args: &[String]) -> Option<(String, bool, Option<String>)> {
    let cmd = args.first().map(String::as_str)?;
    if !matches!(cmd, "show" | "max-qc") {
        return None;
    }
    let (mut want_json, mut cwd) = (false, None);
    let mut i = 1;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "--json" {
            want_json = true;
        } else if a == "--cwd" {
            i += 1;
            cwd = Some(args.get(i)?.clone());
        } else {
            let v = a.strip_prefix("--cwd=")?;
            cwd = Some(v.to_string());
        }
        i += 1;
    }
    Some((cmd.to_string(), want_json, cwd))
}

/// Execute `tdq config ...`, mirroring `tdq_config.py`.
pub fn run_config_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some((cmd, want_json, cwd_opt)) = parse_config_args(args) else {
        return DELEGATE_EXIT;
    };
    let cwd = if let Some(c) = cwd_opt {
        PathBuf::from(c)
    } else if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        if !env_dir.trim().is_empty() { PathBuf::from(env_dir.trim()) } else { default_root.to_path_buf() }
    } else {
        default_root.to_path_buf()
    };
    emit_log("tdq_config", &format!("command={} cwd={}", cmd, cwd.display()), false);
    let cfg = load_effective_config(&cwd, default_root);
    if cmd == "show" {
        if want_json {
            println!("{}", serde_json::to_string_pretty(&cfg).unwrap_or_default());
        } else {
            print_config_show_text(&cfg);
        }
        return 0;
    }
    let cap = max_qc_from_config(&cfg);
    if want_json {
        println!("{}", json!({"ultra_max_subagents": cap, "unlimited": cap.is_none()}));
    } else {
        println!("{}", cap.map(|c| c.to_string()).unwrap_or_else(|| "unlimited".to_string()));
    }
    0
}

// ---------------------------------------------------------------------------
// tdq lease
// ---------------------------------------------------------------------------

fn sanitize_lease_id(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err("lease_id must be a non-empty string".to_string());
    }
    let mut cleaned: String = trimmed
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') { c } else { '_' })
        .collect();
    while cleaned.contains("..") {
        cleaned = cleaned.replace("..", "_");
    }
    let mut collapsed = String::with_capacity(cleaned.len());
    let mut prev_us = false;
    for ch in cleaned.chars() {
        if ch == '_' {
            if !prev_us {
                collapsed.push('_');
            }
            prev_us = true;
        } else {
            collapsed.push(ch);
            prev_us = false;
        }
    }
    let stripped = collapsed.trim_matches(['.', '_']);
    if stripped.is_empty() || !stripped.chars().any(|c| c.is_ascii_alphanumeric()) {
        return Err(format!("Invalid lease_id: {:?}", raw));
    }
    Ok(stripped.chars().take(128).collect())
}

fn list_lease_files(cwd: &Path) -> Vec<PathBuf> {
    let dir = cwd.join("docs").join("tdq").join("leases");
    let Ok(entries) = fs::read_dir(&dir) else {
        return Vec::new();
    };
    let mut files: Vec<PathBuf> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && p.extension().and_then(|e| e.to_str()) == Some("json")
                && !p.file_name().and_then(|n| n.to_str()).unwrap_or("").starts_with(".tmp.")
        })
        .collect();
    files.sort();
    files
}

fn inspect_lease_file(path: &Path, now: f64) -> Value {
    let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("");
    let Ok(raw) = fs::read_to_string(path) else {
        return json!({"lease_id": stem, "corrupt": true, "expired": false});
    };
    let Ok(Value::Object(mut map)) = serde_json::from_str::<Value>(&raw) else {
        return json!({"lease_id": stem, "corrupt": true, "expired": false});
    };
    let expired = is_lease_expired(&Value::Object(map.clone()), now);
    map.insert("expired".to_string(), Value::Bool(expired));
    Value::Object(map)
}

fn lease_status_cmd(cwd: &Path, lease_id: Option<&str>) -> i32 {
    let now = now_epoch_f64();
    let files = match lease_id {
        Some(id) => match sanitize_lease_id(id) {
            Ok(safe) => {
                let p = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
                if p.is_file() { vec![p] } else { Vec::new() }
            }
            Err(e) => {
                eprintln!("{}", e);
                return 2;
            }
        },
        None => list_lease_files(cwd),
    };
    let entries: Vec<Value> = files.iter().map(|p| inspect_lease_file(p, now)).collect();
    let count = entries.len();
    println!("{}", serde_json::to_string_pretty(&json!({"leases": entries, "count": count})).unwrap_or_default());
    emit_log("tdq_lease", &format!("status checked cwd={} count={}", cwd.display(), count), false);
    0
}

fn lease_reclaim_cmd(cwd: &Path) -> i32 {
    let mut reclaimed = Vec::new();
    let now = now_epoch_f64();
    for path in list_lease_files(cwd) {
        let Ok(raw) = fs::read_to_string(&path) else { continue };
        let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&raw) else { continue };
        let id = map
            .get("lease_id")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .map(str::to_string)
            .unwrap_or_else(|| path.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_string());
        let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { continue };
        let Ok(cur_raw) = fs::read_to_string(&path) else { continue };
        let Ok(cur_val) = serde_json::from_str::<Value>(&cur_raw) else { continue };
        if is_lease_expired(&cur_val, now) && fs::remove_file(&path).is_ok() {
            emit_log("tdq_lease", &format!("reclaimed lease_id={}", id), false);
            reclaimed.push(id);
        }
    }
    let count = reclaimed.len();
    println!("{}", serde_json::to_string_pretty(&json!({"reclaimed": reclaimed, "count": count})).unwrap_or_default());
    emit_log("tdq_lease", &format!("reclaim completed cwd={} reclaimed={}", cwd.display(), count), false);
    0
}

fn lease_acquire_cmd(cwd: &Path, lease_id: &str, owner: &str, ttl: f64) -> i32 {
    if owner.trim().is_empty() || !ttl.is_finite() {
        eprintln!("invalid owner or ttl");
        return 2;
    }
    let safe = match sanitize_lease_id(lease_id) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("{}", e);
            return 2;
        }
    };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let _ = path.parent().map(fs::create_dir_all);
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let now = now_epoch_f64();
    let payload = json!({
        "lease_id": lease_id,
        "owner": owner,
        "acquired_at": now,
        "expires_at": now + ttl,
        "expires_at_iso": now_iso_utc(),
        "ttl_sec": ttl,
    });
    let Ok(mut file) = OpenOptions::new().write(true).create_new(true).open(&path) else {
        eprintln!("Lease already exists: {:?}", lease_id);
        return 1;
    };
    let raw = format!("{}\n", serde_json::to_string_pretty(&payload).unwrap_or_default());
    if file.write_all(raw.as_bytes()).is_err() {
        let _ = fs::remove_file(&path);
        return 1;
    }
    emit_log("tdq_lease", &format!("acquired lease_id={} owner={} ttl_sec={}", lease_id, owner, ttl), false);
    println!("{}", raw.trim_end());
    0
}

fn lease_renew_cmd(cwd: &Path, lease_id: &str, owner: &str, ttl: f64) -> i32 {
    let Ok(safe) = sanitize_lease_id(lease_id) else { return 2 };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let Ok(raw) = fs::read_to_string(&path) else { return 1 };
    let Ok(Value::Object(mut map)) = serde_json::from_str::<Value>(&raw) else { return 1 };
    if map.get("owner").and_then(|v| v.as_str()) != Some(owner) {
        return 1;
    }
    let now = now_epoch_f64();
    if is_lease_expired(&Value::Object(map.clone()), now) {
        return 1;
    }
    map.insert("expires_at".to_string(), json!(now + ttl));
    map.insert("expires_at_iso".to_string(), json!(now_iso_utc()));
    map.insert("ttl_sec".to_string(), json!(ttl));
    let out = Value::Object(map);
    let bytes = format!("{}\n", serde_json::to_string_pretty(&out).unwrap_or_default());
    if atomic_write_file(&path, bytes.as_bytes()).is_err() {
        return 1;
    }
    emit_log("tdq_lease", &format!("renewed lease_id={} owner={} ttl_sec={}", lease_id, owner, ttl), false);
    println!("{}", bytes.trim_end());
    0
}

fn lease_release_cmd(cwd: &Path, lease_id: &str, owner: Option<&str>, force_expired: bool) -> i32 {
    let Ok(safe) = sanitize_lease_id(lease_id) else { return 2 };
    let path = cwd.join("docs").join("tdq").join("leases").join(format!("{}.json", safe));
    let Ok(_guard) = acquire_sidecar_lock(&path, Duration::from_secs(5)) else { return 1 };
    let Ok(raw) = fs::read_to_string(&path) else {
        println!("{}", json!({"released": false}));
        return 0;
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        println!("{}", json!({"released": false}));
        return 0;
    };
    let owner_ok = owner.map(|o| val.get("owner").and_then(|v| v.as_str()) == Some(o)).unwrap_or(false);
    let exp_ok = force_expired && is_lease_expired(&val, now_epoch_f64());
    let removed = (owner_ok || exp_ok) && fs::remove_file(&path).is_ok();
    println!("{}", json!({"released": removed}));
    0
}

struct LeaseCliArgs {
    cmd: String,
    cwd: PathBuf,
    lease_id: Option<String>,
    owner: Option<String>,
    ttl: f64,
    force_exp: bool,
}

fn parse_lease_args(args: &[String], default_root: &Path) -> Option<LeaseCliArgs> {
    let cmd = args.first().map(String::as_str)?;
    if !matches!(cmd, "status" | "reclaim" | "sweep" | "acquire" | "renew" | "release") {
        return None;
    }
    let mut out = LeaseCliArgs {
        cmd: cmd.to_string(),
        cwd: default_root.to_path_buf(),
        lease_id: None,
        owner: None,
        ttl: 300.0,
        force_exp: false,
    };
    let mut i = 1;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "--cwd" && i + 1 < args.len() {
            i += 1;
            out.cwd = PathBuf::from(&args[i]);
        } else if let Some(v) = a.strip_prefix("--cwd=") {
            out.cwd = PathBuf::from(v);
        } else if a == "--lease-id" && i + 1 < args.len() {
            i += 1;
            out.lease_id = Some(args[i].clone());
        } else if let Some(v) = a.strip_prefix("--lease-id=") {
            out.lease_id = Some(v.to_string());
        } else if a == "--owner" && i + 1 < args.len() {
            i += 1;
            out.owner = Some(args[i].clone());
        } else if a == "--ttl" && i + 1 < args.len() {
            i += 1;
            out.ttl = args[i].parse::<f64>().ok()?;
        } else if a == "--force-expired" {
            out.force_exp = true;
        } else {
            return None;
        }
        i += 1;
    }
    Some(out)
}

/// Execute `tdq lease ...`, mirroring `tdq_lease.py`.
pub fn run_lease_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(p) = parse_lease_args(args, default_root) else {
        return DELEGATE_EXIT;
    };
    match p.cmd.as_str() {
        "status" => lease_status_cmd(&p.cwd, p.lease_id.as_deref()),
        "reclaim" | "sweep" => lease_reclaim_cmd(&p.cwd),
        "acquire" => match (p.lease_id.as_deref(), p.owner.as_deref()) {
            (Some(id), Some(ow)) => lease_acquire_cmd(&p.cwd, id, ow, p.ttl),
            _ => 2,
        },
        "renew" => match (p.lease_id.as_deref(), p.owner.as_deref()) {
            (Some(id), Some(ow)) => lease_renew_cmd(&p.cwd, id, ow, p.ttl),
            _ => 2,
        },
        "release" => match p.lease_id.as_deref() {
            Some(id) => lease_release_cmd(&p.cwd, id, p.owner.as_deref(), p.force_exp),
            None => 2,
        },
        _ => DELEGATE_EXIT,
    }
}

// ---------------------------------------------------------------------------
// tdq readiness
// ---------------------------------------------------------------------------

/// Execute `tdq readiness ...`, mirroring `tdq_readiness.py` (library module: silent exit 0).
pub fn run_readiness_cmd(_args: &[String], _default_root: &Path) -> i32 {
    0
}

// ---------------------------------------------------------------------------
// tdq lsp
// ---------------------------------------------------------------------------

fn sha1_hex16(data: &[u8]) -> String {
    let mut h: [u32; 5] = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut buf = data.to_vec();
    buf.push(0x80);
    while buf.len() % 64 != 56 {
        buf.push(0);
    }
    buf.extend_from_slice(&bit_len.to_be_bytes());
    for chunk in buf.as_chunks::<64>().0 {
        let mut w = [0u32; 80];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([chunk[i * 4], chunk[i * 4 + 1], chunk[i * 4 + 2], chunk[i * 4 + 3]]);
        }
        for i in 16..80 {
            w[i] = (w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]).rotate_left(1);
        }
        let (mut a, mut b, mut c, mut d, mut e) = (h[0], h[1], h[2], h[3], h[4]);
        for (i, &wi) in w.iter().enumerate() {
            let (f, k) = match i {
                0..=19 => ((b & c) | ((!b) & d), 0x5A827999u32),
                20..=39 => (b ^ c ^ d, 0x6ED9EBA1u32),
                40..=59 => ((b & c) | (b & d) | (c & d), 0x8F1BBCDCu32),
                _ => (b ^ c ^ d, 0xCA62C1D6u32),
            };
            let temp = a.rotate_left(5).wrapping_add(f).wrapping_add(e).wrapping_add(k).wrapping_add(wi);
            e = d;
            d = c;
            c = b.rotate_left(30);
            b = a;
            a = temp;
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
    }
    format!("{:08x}{:08x}", h[0], h[1])
}

fn lsp_project_dir(default_root: &Path) -> PathBuf {
    if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        if !env_dir.is_empty() {
            return PathBuf::from(env_dir);
        }
    }
    let mut cur = default_root.to_path_buf();
    loop {
        if cur.join(".git").exists() {
            return cur;
        }
        let Some(p) = cur.parent() else {
            return default_root.to_path_buf();
        };
        if p == cur {
            return default_root.to_path_buf();
        }
        cur = p.to_path_buf();
    }
}

fn is_agy_host() -> bool {
    if let Ok(h) = env::var("TDQ_HOST") {
        let low = h.trim().to_ascii_lowercase();
        if matches!(low.as_str(), "antigravity" | "agy") {
            return true;
        }
        if low == "claude" {
            return false;
        }
    }
    if env::var("TDQ_PLUGIN_ROOT").map(|s| s.to_ascii_lowercase().contains("tdq-workflow-agy")).unwrap_or(false) {
        return true;
    }
    if let Ok(exe) = env::current_exe() {
        let norm = exe.to_string_lossy().replace('\\', "/").to_ascii_lowercase();
        if norm.contains("/.gemini/config/plugins/") || norm.contains("/plugins/tdq-workflow-agy/") {
            return true;
        }
    }
    if env::var("TDQ_KHONG_CHAM_MAY").as_deref() != Ok("1")
        && env::var("PLUGIN_DATA").map(|s| s.to_ascii_lowercase().contains(".gemini")).unwrap_or(false)
    {
        return true;
    }
    if let Some(h) = home_dir() {
        let gem = h.join(".gemini");
        let has_gem = gem.join("config").is_dir() || gem.join("antigravity").is_dir();
        let has_claude = h.join(".claude.json").exists() || h.join(".claude").is_dir();
        return has_gem && !has_claude;
    }
    false
}

fn has_gemini_home() -> bool {
    if let Some(h) = home_dir() {
        let gem = h.join(".gemini");
        return gem.join("config").is_dir() || gem.join("antigravity").is_dir();
    }
    false
}

fn read_mcp_args(default_root: &Path) -> Vec<String> {
    let mut cands = Vec::new();
    let force_claude = env::var("TDQ_HOST")
        .map(|h| h.trim().eq_ignore_ascii_case("claude"))
        .unwrap_or(false);
    if is_agy_host() {
        cands.push(expand_user("~/.gemini/config/mcp_config.json"));
        cands.push(expand_user("~/.gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
    } else {
        cands.push(expand_user("~/.claude.json"));
        if !force_claude && has_gemini_home() {
            cands.push(expand_user("~/.gemini/config/mcp_config.json"));
            cands.push(expand_user("~/.gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
        }
    }
    if let Ok(pr) = env::var("TDQ_PLUGIN_ROOT") {
        cands.push(PathBuf::from(pr).join("mcp_config.json"));
    }
    cands.push(default_root.join("plugins").join("tdq-workflow-agy").join("mcp_config.json"));
    for cand in cands {
        let Ok(raw) = fs::read_to_string(&cand) else { continue };
        let Ok(val) = serde_json::from_str::<Value>(&raw) else { continue };
        if let Some(args) = val.get("mcpServers").and_then(|s| s.get("lsp")).and_then(|l| l.get("args")).and_then(|a| a.as_array()) {
            return args.iter().filter_map(|v| v.as_str().map(str::to_string)).collect();
        }
    }
    Vec::new()
}

fn lang_mcp(args: &[String], lang: &str) -> String {
    let khai: HashSet<&str> = args.iter().filter_map(|a| a.split_once(':').map(|(k, _)| k)).collect();
    if khai.contains(lang) {
        return lang.to_string();
    }
    if lang == "javascript" && khai.contains("typescript") {
        return "typescript".to_string();
    }
    String::new()
}

fn dong_mcp(args: &[String], lang: &str) -> String {
    let khai = lang_mcp(args, lang);
    if khai.is_empty() {
        return String::new();
    }
    args.iter()
        .find(|a| a.split_once(':').map(|(k, _)| k == khai).unwrap_or(false))
        .cloned()
        .unwrap_or_default()
}

fn ext_lang(name: &str) -> Option<&'static str> {
    let ext = Path::new(name).extension().and_then(|e| e.to_str())?;
    match format!(".{}", ext).as_str() {
        ".py" => Some("python"),
        ".ts" | ".tsx" | ".mts" => Some("typescript"),
        ".js" | ".jsx" | ".mjs" | ".cjs" => Some("javascript"),
        ".go" => Some("go"),
        ".rs" => Some("rust"),
        ".java" => Some("java"),
        ".rb" => Some("ruby"),
        ".php" => Some("php"),
        ".c" | ".h" => Some("c"),
        ".cpp" | ".cc" | ".hpp" => Some("cpp"),
        ".cs" => Some("csharp"),
        ".kt" | ".kts" => Some("kotlin"),
        ".lua" => Some("lua"),
        ".swift" => Some("swift"),
        ".zig" => Some("zig"),
        ".css" | ".scss" => Some("css"),
        ".html" => Some("html"),
        ".tf" => Some("terraform"),
        ".scala" => Some("scala"),
        ".gleam" => Some("gleam"),
        ".ex" | ".exs" => Some("elixir"),
        ".prisma" => Some("prisma"),
        ".sql" => Some("sql"),
        ".clj" | ".cljs" => Some("clojure"),
        ".nix" => Some("nix"),
        ".dart" => Some("dart"),
        _ => None,
    }
}

fn markers_for_family(ho: &str) -> &'static [&'static str] {
    match ho {
        "typescript" => &["tsconfig.json", "jsconfig.json", "package.json"],
        "python" => &["pyrightconfig.json", "pyproject.toml", "setup.py", "setup.cfg"],
        "lua" => &[".luarc.json", ".luarc.jsonc"],
        "c" | "cpp" => &["compile_commands.json", "compile_flags.txt"],
        "go" => &["go.mod"],
        "rust" => &["Cargo.toml"],
        "java" => &["pom.xml", "build.gradle", "build.gradle.kts"],
        "ruby" => &["Gemfile", "*.gemspec"],
        "php" => &["composer.json"],
        "csharp" => &["*.csproj", "*.sln"],
        "kotlin" => &["build.gradle", "build.gradle.kts", "pom.xml"],
        "swift" => &["Package.swift"],
        "zig" => &["build.zig"],
        "scala" => &["build.sbt", "build.sc"],
        "gleam" => &["gleam.toml"],
        "elixir" => &["mix.exs"],
        "dart" => &["pubspec.yaml"],
        "clojure" => &["deps.edn", "project.clj"],
        "nix" => &["flake.nix", "default.nix"],
        "terraform" => &["main.tf", ".terraform.lock.hcl"],
        "prisma" => &["schema.prisma", "package.json"],
        "sql" => &[".sqls.yml", "config.yml"],
        _ => &[],
    }
}

fn is_markup_lang(lang: &str) -> bool {
    matches!(lang, "css" | "html" | "yaml" | "json" | "dockerfile")
}

fn skip_dir_name(name: &str) -> bool {
    matches!(
        name,
        ".git" | "node_modules" | ".venv" | "venv" | "__pycache__" | "dist" | "build"
            | "graphify-out" | ".pytest_cache" | ".mypy_cache" | "target" | "vendor"
    ) || name.starts_with("portable_")
        || name.starts_with('.')
}

fn run_git_cmd(project: &Path, git_args: &[&str]) -> Option<Vec<u8>> {
    let mut cmd = Command::new("git");
    cmd.arg("-C").arg(project).args(git_args);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().ok()?;
    if out.status.success() { Some(out.stdout) } else { None }
}

const SKIP_REL_PREFIXES: &[&str] = &[
    "plugins",
    "docs/architecture",
    "docs/tdq/artifacts",
    "docs/tdq/cache",
];

fn is_skipped_rel_path(rel_path: &str) -> bool {
    let norm = rel_path.replace('\\', "/");
    let trimmed = norm.trim_matches('/');
    if trimmed.is_empty() || trimmed == "." {
        return false;
    }
    SKIP_REL_PREFIXES.iter().any(|pref| {
        trimmed == *pref
            || (trimmed.starts_with(pref) && trimmed.as_bytes().get(pref.len()) == Some(&b'/'))
    })
}

fn collect_project_files(project: &Path) -> BTreeMap<String, Vec<String>> {
    let mut by_dir: BTreeMap<String, Vec<String>> = BTreeMap::new();
    if project.join(".git").exists() {
        if let Some(raw) = run_git_cmd(project, &["ls-files", "-co", "--exclude-standard", "-z"]) {
            for slice in raw.split(|&b| b == 0) {
                let s = String::from_utf8_lossy(slice).trim().replace('\\', "/");
                if s.is_empty() {
                    continue;
                }
                let (dir, name) = match s.rsplit_once('/') {
                    Some((d, f)) => (d, f),
                    None => ("", s.as_str()),
                };
                if dir.split('/').filter(|p| !p.is_empty()).any(skip_dir_name)
                    || is_skipped_rel_path(dir)
                {
                    continue;
                }
                let key = if dir.is_empty() { ".".to_string() } else { dir.to_string() };
                by_dir.entry(key).or_default().push(name.to_string());
            }
            return by_dir;
        }
    }
    let mut stack = vec![(project.to_path_buf(), ".".to_string())];
    while let Some((dir_path, rel)) = stack.pop() {
        let Ok(entries) = fs::read_dir(&dir_path) else { continue };
        let mut names = Vec::new();
        for entry in entries.flatten() {
            let p = entry.path();
            let name = entry.file_name().to_string_lossy().into_owned();
            if p.is_dir() {
                let sub_rel = if rel == "." { name.clone() } else { format!("{}/{}", rel, name) };
                if !skip_dir_name(&name) && !is_skipped_rel_path(&sub_rel) {
                    stack.push((p, sub_rel));
                }
            } else if p.is_file() {
                names.push(name);
            }
        }
        by_dir.insert(rel, names);
    }
    by_dir
}

fn marker_present(ho: &str, files: &HashSet<String>) -> String {
    for &moc in markers_for_family(ho) {
        if let Some(suf) = moc.strip_prefix("*.") {
            let mut sorted: Vec<&String> = files.iter().collect();
            sorted.sort();
            if let Some(m) = sorted.into_iter().find(|f| f.ends_with(&format!(".{}", suf))) {
                return m.clone();
            }
        } else if files.contains(moc) {
            return moc.to_string();
        }
    }
    String::new()
}

fn deepest_root(rel: &str, roots: &HashSet<String>) -> String {
    let mut cur = rel.to_string();
    while !cur.is_empty() && cur != "." {
        if roots.contains(&cur) {
            return cur;
        }
        cur = match cur.rsplit_once('/') {
            Some((parent, _)) => parent.to_string(),
            None => ".".to_string(),
        };
    }
    ".".to_string()
}

#[derive(Debug, Clone)]
struct LspModule {
    id: String,
    lang: String,
    goc: String,
    so_file: usize,
    moc: String,
    files: Vec<String>,
}

fn fold_small_groups(
    nhom: &mut HashMap<String, Vec<(String, &'static str)>>,
    ho_roots: &HashSet<String>,
) {
    loop {
        let small: Vec<String> = nhom
            .iter()
            .filter(|(g, v)| g.as_str() != "." && v.len() < NGUONG_FILE)
            .map(|(g, _)| g.clone())
            .collect();
        if small.is_empty() {
            break;
        }
        let g = small.into_iter().max_by_key(|r| r.matches('/').count()).unwrap();
        let parent_dir = g.rsplit_once('/').map(|(p, _)| p).unwrap_or(".");
        let mut combined: HashSet<String> = nhom.keys().cloned().collect();
        combined.extend(ho_roots.iter().cloned());
        let cha = deepest_root(parent_dir, &combined);
        let moved = nhom.remove(&g).unwrap_or_default();
        nhom.entry(cha).or_default().extend(moved);
    }
}

fn do_module(project: &Path) -> Vec<LspModule> {
    let by_dir = collect_project_files(project);
    let families = [
        "typescript", "python", "lua", "c", "cpp", "go", "rust", "java", "ruby", "php",
        "csharp", "kotlin", "swift", "zig", "scala", "gleam", "elixir", "dart", "clojure",
        "nix", "terraform", "prisma", "sql", "css", "html",
    ];
    let mut goc_map: HashMap<&str, HashMap<String, String>> = HashMap::new();
    let mut nguon: HashMap<&str, Vec<(String, String, &str)>> = HashMap::new();
    for (rel, files) in &by_dir {
        let fset: HashSet<String> = files.iter().cloned().collect();
        for &ho in &families {
            let moc = marker_present(ho, &fset);
            if !moc.is_empty() {
                goc_map.entry(ho).or_default().insert(rel.clone(), moc);
            }
        }
        for name in files {
            if let Some(lang) = ext_lang(name) {
                let ho = if lang == "javascript" { "typescript" } else { lang };
                nguon.entry(ho).or_default().push((rel.clone(), name.clone(), lang));
            }
        }
    }
    let mut out = Vec::new();
    for (ho, list) in nguon {
        let goc_ho = goc_map.get(ho).cloned().unwrap_or_default();
        let ho_roots: HashSet<String> = goc_ho.keys().cloned().collect();
        let mut nhom: HashMap<String, Vec<(String, &str)>> = HashMap::new();
        for (rel, name, lang) in list {
            let path = if rel == "." { name } else { format!("{}/{}", rel, name) };
            nhom.entry(deepest_root(&rel, &ho_roots)).or_default().push((path, lang));
        }
        fold_small_groups(&mut nhom, &ho_roots);
        for (g, files) in nhom.into_iter().filter(|(_, f)| f.len() >= NGUONG_FILE) {
            let lang = if ho == "typescript" && files.iter().all(|(_, l)| *l != "typescript") { "javascript" } else { ho };
            let mut fpaths: Vec<String> = files.into_iter().map(|(p, _)| p).collect();
            fpaths.sort();
            out.push(LspModule { id: format!("{}:{}", lang, g), lang: lang.to_string(), moc: goc_ho.get(&g).cloned().unwrap_or_default(), goc: g, so_file: fpaths.len(), files: fpaths });
        }
    }
    out.sort_by(|a, b| a.id.cmp(&b.id));
    out
}

fn van_tay(project: &Path, lang: &str, goc: &str, moc: &str, mcp_args: &[String]) -> String {
    let mtime: u64 = if moc.is_empty() {
        0
    } else {
        fs::metadata(project.join(goc).join(moc))
            .ok()
            .and_then(|m| m.modified().ok())
            .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
            .map(|d| d.as_secs())
            .unwrap_or(0)
    };
    let dong = dong_mcp(mcp_args, lang);
    let tho = format!(
        "[{}, {}, {}, {}, {}]",
        serde_json::to_string(lang).unwrap_or_default(),
        serde_json::to_string(goc).unwrap_or_default(),
        serde_json::to_string(moc).unwrap_or_default(),
        mtime,
        serde_json::to_string(&dong).unwrap_or_default(),
    );
    sha1_hex16(tho.as_bytes())
}

fn doc_bang(project: &Path) -> Value {
    let path = project.join(FILE_BANG);
    let Ok(raw) = fs::read_to_string(path) else {
        return json!({"module": {}});
    };
    let Ok(mut val) = serde_json::from_str::<Value>(&raw) else {
        return json!({"module": {}});
    };
    if !val.is_object() || !val.get("module").map(|m| m.is_object()).unwrap_or(false) {
        return json!({"module": {}});
    }
    if val.get("module").is_none() {
        val["module"] = json!({});
    }
    val
}

fn bo_qua_trong_git(project: &Path) {
    let Some(prefix_b) = run_git_cmd(project, &["rev-parse", "--show-prefix"]) else { return };
    let Some(excl_b) = run_git_cmd(project, &["rev-parse", "--git-path", "info/exclude"]) else { return };
    let excl_str = String::from_utf8_lossy(&excl_b).trim().lines().last().unwrap_or("").to_string();
    if excl_str.is_empty() {
        return;
    }
    let excl_path = {
        let p = PathBuf::from(&excl_str);
        if p.is_absolute() { p } else { project.join(p) }
    };
    let prefix = String::from_utf8_lossy(&prefix_b).trim().lines().last().unwrap_or("").to_string();
    let mau = format!("/{}{}", prefix, FILE_BANG);
    if let Ok(existing) = fs::read_to_string(&excl_path) {
        if existing.lines().any(|l| l == mau) {
            return;
        }
    }
    if let Some(parent) = excl_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Ok(mut fh) = OpenOptions::new().create(true).append(true).open(&excl_path) {
        let _ = writeln!(fh, "\n# TDQ: LSP module table, machine data (0.59.0)\n{}", mau);
    }
}

fn ghi_bang(project: &Path, bang: &Value) -> bool {
    let path = project.join(FILE_BANG);
    let Ok(raw) = serde_json::to_string_pretty(bang) else { return false };
    if atomic_write_file(&path, raw.as_bytes()).is_err() {
        return false;
    }
    bo_qua_trong_git(project);
    true
}

fn phan_xu(project: &Path, m: &LspModule, muc: Option<&Value>, mcp_args: &[String], now_s: u64) -> (&'static str, String) {
    if is_markup_lang(&m.lang) {
        return ("KHONG_DU_MAU", "ngôn ngữ đánh dấu, không có đồ thị import để kiểm".to_string());
    }
    let Some(kq) = muc.and_then(|v| v.get("ket_qua")).and_then(|v| v.as_object()) else {
        return ("CHUA_KIEM", "chưa chạy kịch bản".to_string());
    };
    let expected_fp = van_tay(project, &m.lang, &m.goc, &m.moc, mcp_args);
    if kq.get("van_tay").and_then(|v| v.as_str()) != Some(expected_fp.as_str()) {
        return ("HET_HAN", "file mốc hoặc dòng MCP của ngôn ngữ đã đổi".to_string());
    }
    let age_ok = kq
        .get("luc")
        .and_then(|v| v.as_str())
        .and_then(parse_iso_utc_epoch)
        .map(|ts| now_s.saturating_sub(ts) <= HAN_GIAY)
        .unwrap_or(false);
    if !age_ok {
        return ("HET_HAN", format!("kết quả cũ hơn {} giờ", HAN_GIAY / 3600));
    }
    let tt = match kq.get("trang_thai").and_then(|v| v.as_str()) {
        Some("DAT") => "DAT",
        Some("TRUOT") => "TRUOT",
        Some("HET_HAN") => "HET_HAN",
        Some("KHONG_DU_MAU") => "KHONG_DU_MAU",
        _ => "CHUA_KIEM",
    };
    let ct = kq.get("chi_tiet").and_then(|v| v.as_str()).unwrap_or("").to_string();
    (tt, ct)
}

fn strip_strings_comments(text: &str, lang: &str) -> String {
    let re_str = Regex::new(r#""""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`]*`"#).unwrap();
    let s1 = re_str.replace_all(text, " ");
    let re_com = if lang == "python" {
        Regex::new(r"#[^\n]*").unwrap()
    } else {
        Regex::new(r"//[^\n]*|/\*[\s\S]*?\*/").unwrap()
    };
    re_com.replace_all(&s1, " ").into_owned()
}

fn def_regex_for(lang: &str) -> Regex {
    let pat = match lang {
        "python" => r"(?m)^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w{3,})",
        "typescript" | "javascript" => {
            r"(?m)^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|interface|type|enum)\s+([A-Za-z_$][\w$]{3,})"
        }
        "go" => r"(?m)^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w{3,})",
        "rust" => r"(?m)^\s*pub\s+(?:async\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_]\w{3,})",
        _ => r"(?m)^\s*(?:def|function|func|fn|class)\s+([A-Za-z_]\w{3,})",
    };
    Regex::new(pat).unwrap()
}

struct SymCand {
    key: (usize, isize, String),
    name: String,
    rel: String,
    line: usize,
    col: usize,
}

struct ModuleScanData {
    defs: HashMap<String, (String, usize, usize)>,
    def_counts: HashMap<String, usize>,
    words_by_file: HashMap<String, HashMap<String, usize>>,
}

fn collect_module_candidates(project: &Path, m: &LspModule) -> ModuleScanData {
    let def_re = def_regex_for(&m.lang);
    let word_re = Regex::new(r"[A-Za-z_$][\w$]*").unwrap();
    let (mut defs, mut def_counts, mut words_by_file) = (HashMap::new(), HashMap::new(), HashMap::new());
    for rel in &m.files {
        let full = project.join(rel);
        let Ok(meta) = fs::metadata(&full) else { continue };
        if meta.len() > TRAN_DOC_FILE { continue; }
        let Ok(bytes) = fs::read(&full) else { continue };
        let text = String::from_utf8_lossy(&bytes);
        let mut counts = HashMap::new();
        for mat in word_re.find_iter(&strip_strings_comments(&text, &m.lang)) {
            *counts.entry(mat.as_str().to_string()).or_insert(0) += 1;
        }
        words_by_file.insert(rel.clone(), counts);
        for cap in def_re.captures_iter(&text) {
            let Some(m1) = cap.get(1) else { continue };
            let name = m1.as_str().to_string();
            if name.starts_with("__") || name.starts_with("test") { continue; }
            *def_counts.entry(name.clone()).or_insert(0) += 1;
            let prefix = &text[..m1.start()];
            let line = prefix.bytes().filter(|&b| b == b'\n').count() + 1;
            let col = prefix.rfind('\n').map(|p| m1.start() - p).unwrap_or(m1.start() + 1);
            defs.insert(name, (rel.clone(), line, col));
        }
    }
    ModuleScanData { defs, def_counts, words_by_file }
}

fn pick_kich_ban(project: &Path, m: &LspModule) -> Option<Value> {
    let scan = collect_module_candidates(project, m);
    let mut best: Option<SymCand> = None;
    for (name, (rel, line, col)) in scan.defs {
        if scan.def_counts.get(&name).copied().unwrap_or(0) != 1 {
            continue;
        }
        let n_files = best_file_count(&scan.words_by_file, &name);
        if n_files < 2 {
            continue;
        }
        let key = (n_files, -(name.len() as isize), name.clone());
        if best.as_ref().map(|b| key < b.key).unwrap_or(true) {
            best = Some(SymCand { key, name, rel, line, col });
        }
    }
    let cand = best?;
    let def_occ = scan.words_by_file.get(&cand.rel).and_then(|w| w.get(&cand.name)).copied().unwrap_or(1);
    let abs_file = project.join(&cand.rel).to_string_lossy().into_owned();
    let abs_goc = if m.goc == "." { project.to_string_lossy().into_owned() } else { project.join(&m.goc).to_string_lossy().into_owned() };
    Some(json!({
        "symbol": cand.name,
        "file": abs_file,
        "line": cand.line,
        "column": cand.col,
        "so_file_grep": cand.key.0,
        "so_lan_file_dinh_nghia": def_occ,
        "goc_tuyet_doi": abs_goc,
    }))
}

fn best_file_count(words_by_file: &HashMap<String, HashMap<String, usize>>, sym: &str) -> usize {
    words_by_file.values().filter(|w| w.contains_key(sym)).count()
}

fn lsp_cmd_module(project: &Path, mcp_args: &[String]) -> i32 {
    let modules = do_module(project);
    let bang = doc_bang(project);
    let tbl = bang["module"].as_object();
    let now_s = now_epoch_f64() as u64;
    if modules.is_empty() {
        println!("Project không có module nào cần LSP.");
        return EXIT_OK;
    }
    let mut blocked = false;
    for m in &modules {
        let muc = tbl.and_then(|t| t.get(&m.id));
        let (tt, ct) = phan_xu(project, m, muc, mcp_args, now_s);
        if matches!(tt, "TRUOT" | "CHUA_KIEM" | "HET_HAN") {
            blocked = true;
        }
        let moc = if m.moc.is_empty() { "không có file mốc" } else { &m.moc };
        let tail = if ct.is_empty() { String::new() } else { format!(" · {}", ct) };
        println!("{:<40} {:>5} file · {:<18} · {}{}", m.id, m.so_file, moc, tt, tail);
    }
    if blocked { EXIT_THIEU } else { EXIT_OK }
}

fn print_module_kich_ban(m: &LspModule, kb: &Value, lid: &str) {
    println!("\n{} — symbol `{}` ({}:{})", m.id, kb["symbol"].as_str().unwrap_or(""), kb["file"].as_str().unwrap_or(""), kb["line"]);
    println!("  1. mcp__lsp__start_lsp {{\"root_dir\": {}, \"language_id\": \"{}\", \"ready_timeout_seconds\": {}}}", serde_json::to_string(&kb["goc_tuyet_doi"]).unwrap(), lid, CHO_CHI_MUC_GIAY);
    println!("  2. mcp__lsp__open_document {{\"file_path\": {}, \"language_id\": \"{}\"}}", serde_json::to_string(&kb["file"]).unwrap(), lid);
    println!("  3. mcp__lsp__find_references {{\"file_path\": {}, \"line\": {}, \"column\": {}, \"language_id\": \"{}\", \"include_declaration\": true}}", serde_json::to_string(&kb["file"]).unwrap(), kb["line"], kb["column"], lid);
    println!("  4. python3 scripts/tdq_lsp.py ghi-kiem {} <N>   (N = số `symbols=` của find_references; ĐẠT khi N > {})", m.id, kb["so_lan_file_dinh_nghia"]);
}

fn lsp_cmd_kich_ban(project: &Path, mcp_args: &[String], chi_module: Option<&str>) -> i32 {
    let modules = do_module(project);
    let cu = doc_bang(project)["module"].as_object().cloned().unwrap_or_default();
    let now_s = now_epoch_f64() as u64;
    let langs: BTreeSet<String> = modules.iter().map(|m| m.lang.clone()).collect();
    let mut mod_map = Map::new();
    for m in &modules {
        let mut entry = cu.get(&m.id).and_then(|v| v.as_object()).cloned().unwrap_or_default();
        entry.insert("lang".to_string(), json!(m.lang));
        entry.insert("goc".to_string(), json!(m.goc));
        entry.insert("so_file".to_string(), json!(m.so_file));
        entry.insert("moc".to_string(), json!(m.moc));
        mod_map.insert(m.id.clone(), Value::Object(entry));
    }
    let mut printed = 0usize;
    for m in &modules {
        let (tt, _) = phan_xu(project, m, cu.get(&m.id), mcp_args, now_s);
        if !matches!(tt, "TRUOT" | "CHUA_KIEM" | "HET_HAN") || chi_module.map(|f| f != m.id).unwrap_or(false) {
            continue;
        }
        printed += 1;
        let mut muc = json!({"lang": m.lang, "goc": m.goc, "so_file": m.so_file, "moc": m.moc});
        if let Some(kb) = pick_kich_ban(project, m) {
            let lang = lang_mcp(mcp_args, &m.lang);
            let lid = if lang.is_empty() { m.lang.as_str() } else { lang.as_str() };
            print_module_kich_ban(m, &kb, lid);
            muc["kich_ban"] = kb;
        } else {
            muc["ket_qua"] = json!({"trang_thai": "KHONG_DU_MAU", "luc": now_iso_utc(), "van_tay": van_tay(project, &m.lang, &m.goc, &m.moc, mcp_args), "chi_tiet": "không symbol nào được dùng từ file thứ hai"});
            println!("\n{} → KHONG_DU_MAU (không symbol nào được dùng từ file thứ hai) — không chặn.", m.id);
        }
        mod_map.insert(m.id.clone(), muc);
    }
    ghi_bang(project, &json!({"ngon_ngu": langs.into_iter().collect::<Vec<_>>(), "module": mod_map}));
    if printed == 0 { println!("Không module nào cần kiểm: mọi module đã ĐẠT và còn hạn."); }
    EXIT_OK
}

fn lsp_cmd_ghi_kiem(project: &Path, mcp_args: &[String], module_id: &str, count: i64, silenced: bool) -> i32 {
    let mut bang = doc_bang(project);
    let Some(muc) = bang.get_mut("module").and_then(|m| m.get_mut(module_id)) else {
        eprintln!("Lỗi: module {} chưa có kịch bản — chạy `tdq_lsp.py kich-ban` trước", module_id);
        return 2;
    };
    let Some(kb) = muc.get("kich_ban").cloned() else {
        eprintln!("Lỗi: module {} chưa có kịch bản — chạy `tdq_lsp.py kich-ban` trước", module_id);
        return 2;
    };
    let nguong = kb["so_lan_file_dinh_nghia"].as_i64().unwrap_or(1);
    let dat = count > nguong;
    let lang = muc["lang"].as_str().unwrap_or("");
    let goc = muc["goc"].as_str().unwrap_or(".");
    let moc = muc["moc"].as_str().unwrap_or("");
    let sym = kb["symbol"].as_str().unwrap_or("");
    let tt = if dat { "DAT" } else { "TRUOT" };
    let chi_tiet = format!(
        "`{}`: {} tham chiếu LSP so với {} lần trong file định nghĩa{}",
        sym,
        count,
        nguong,
        if dat { "" } else { " — LSP không thấy tham chiếu từ file khác" }
    );
    muc["ket_qua"] = json!({
        "trang_thai": tt,
        "luc": now_iso_utc(),
        "van_tay": van_tay(project, lang, goc, moc, mcp_args),
        "so_tham_chieu": count,
        "chi_tiet": chi_tiet,
    });
    ghi_bang(project, &bang);
    emit_log("tdq_lsp", &format!("ghi_ket_qua {} → {}", module_id, tt), silenced);
    println!("{} → {} · {}", module_id, tt, chi_tiet);
    if dat { EXIT_OK } else { EXIT_THIEU }
}

/// Execute `tdq lsp ...`, mirroring `tdq_lsp.py` (`module`, `kich-ban`, `ghi-kiem`; `check` delegates).
pub fn run_lsp_cmd(args: &[String], default_root: &Path) -> i32 {
    let mut silenced = false;
    let mut pos: Vec<&str> = Vec::new();
    let mut chi_module: Option<&str> = None;
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "--khong-log" {
            silenced = true;
        } else if a == "--module" && i + 1 < args.len() {
            i += 1;
            chi_module = Some(args[i].as_str());
        } else if let Some(v) = a.strip_prefix("--module=") {
            chi_module = Some(v);
        } else if a.starts_with('-') {
            return DELEGATE_EXIT;
        } else {
            pos.push(a);
        }
        i += 1;
    }
    let Some(&sub) = pos.first() else {
        return DELEGATE_EXIT;
    };
    let sub = if sub == "kiem" { "check" } else { sub };
    let project = lsp_project_dir(default_root);
    let mcp_args = read_mcp_args(default_root);
    match sub {
        "check" => DELEGATE_EXIT,
        "module" if pos.len() == 1 => lsp_cmd_module(&project, &mcp_args),
        "kich-ban" if pos.len() == 1 => lsp_cmd_kich_ban(&project, &mcp_args, chi_module),
        "ghi-kiem" if pos.len() == 3 => match pos[2].parse::<i64>() {
            Ok(n) => lsp_cmd_ghi_kiem(&project, &mcp_args, pos[1], n, silenced),
            Err(_) => DELEGATE_EXIT,
        },
        _ => DELEGATE_EXIT,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_config_and_lease_roundtrip() {
        let tmp = env::temp_dir().join(format!("tdq_cfg_lease_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(tmp.join("docs").join("tdq").join("config.json"), r#"{"qc":{"ultra_max_subagents":9}}"#).unwrap();
        let cfg = load_effective_config(&tmp, &tmp);
        assert_eq!(max_qc_from_config(&cfg), Some(9));
        assert_eq!(run_config_cmd(&["max-qc".into(), "--json".into(), "--cwd".into(), tmp.to_string_lossy().into()], &tmp), 0);
        assert_eq!(run_readiness_cmd(&[], &tmp), 0);
        assert_eq!(lease_acquire_cmd(&tmp, "t1", "w1", 60.0), 0);
        assert_eq!(lease_renew_cmd(&tmp, "t1", "w1", 120.0), 0);
        assert_eq!(lease_release_cmd(&tmp, "t1", Some("w1"), false), 0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_lsp_ghi_kiem_and_sha1() {
        assert_eq!(sha1_hex16(b"abc"), "a9993e364706816a");
        let tmp = env::temp_dir().join(format!("tdq_lsp_rust_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let tdq_dir = tmp.join("docs").join("tdq");
        fs::create_dir_all(&tdq_dir).unwrap();
        let table = json!({
            "module": {
                "python:.": {
                    "lang": "python", "goc": ".", "so_file": 3, "moc": "",
                    "kich_ban": {"symbol": "demo_fn", "so_lan_file_dinh_nghia": 2}
                }
            }
        });
        fs::write(tdq_dir.join(".tdq-lsp-module.json"), table.to_string()).unwrap();
        assert_eq!(lsp_cmd_ghi_kiem(&tmp, &[], "python:.", 5, true), 0);
        let updated = doc_bang(&tmp);
        assert_eq!(updated["module"]["python:."]["ket_qua"]["trang_thai"], "DAT");
        assert_eq!(lsp_cmd_ghi_kiem(&tmp, &[], "python:.", 1, true), EXIT_THIEU);
        assert_eq!(run_lsp_cmd(&["check".into()], &tmp), DELEGATE_EXIT);
        let _ = fs::remove_dir_all(&tmp);
    }

    struct EnvVarGuard(&'static str, Option<std::ffi::OsString>);
    impl EnvVarGuard {
        fn set(key: &'static str, val: Option<&str>) -> Self {
            let prev = env::var_os(key);
            match val {
                Some(v) => env::set_var(key, v),
                None => env::remove_var(key),
            }
            Self(key, prev)
        }
    }
    impl Drop for EnvVarGuard {
        fn drop(&mut self) {
            match &self.1 {
                Some(v) => env::set_var(self.0, v),
                None => env::remove_var(self.0),
            }
        }
    }

    #[test]
    fn test_swarm_config_defaults_override_and_env() {
        let _guard = EnvVarGuard::set("TDQ_SWARM_ASK_ON_OPEN", None);
        let tmp = env::temp_dir().join(format!("tdq_swarm_cfg_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(tmp.join("tdq-config.json"), "{}").unwrap();
        let def = default_config_value();
        assert_eq!(def["swarm"]["ask_on_open"], false);
        assert_eq!(def["swarm"]["strict_opt_in"], true);
        assert_eq!(def["swarm"]["ask_lanes"], json!(["full"]));
        assert_eq!(def["swarm"]["role_models"]["worker"], "gemini-4-hydrogen-xhigh");
        assert_eq!(def["swarm"]["role_models"]["worker_complex"], "gemini-4-hydrogen-xhigh");
        assert_eq!(def["swarm"]["role_models"]["explorer"], "gemini-4-hydrogen-high");
        assert_eq!(def["swarm"]["role_models"]["integrator"], "gemini-4-hydrogen-xhigh");
        assert_eq!(def["swarm"]["role_models"]["monitor"], "gemini-4-hydrogen-high");
        for role in ["planner", "plan_verifier", "qc_tester", "redteam_reviewer"] {
            assert_eq!(def["swarm"]["role_models"][role], "inherit");
        }
        assert_eq!(def["swarm"]["workspace_policy"], json!({"concurrent_writers": "branch", "readers_verifiers_integrator": "inherit"}));

        let proj_cfg = tmp.join("docs").join("tdq").join("config.json");
        fs::write(&proj_cfg, r#"{"swarm":{"ask_on_open":true,"role_models":{"worker":"gemini-4-neon-high"}}}"#).unwrap();
        let over = load_effective_config(&tmp, &tmp);
        assert_eq!(over["swarm"]["ask_on_open"], true);
        assert_eq!(over["swarm"]["strict_opt_in"], true);
        assert_eq!(over["swarm"]["role_models"]["worker"], "gemini-4-neon-high");
        assert_eq!(over["swarm"]["role_models"]["planner"], "inherit");

        fs::write(&proj_cfg, r#"{"swarm":{"ask_on_open":"maybe","strict_opt_in":"0"}}"#).unwrap();
        let fallback = load_effective_config(&tmp, &tmp);
        assert_eq!(fallback["swarm"]["ask_on_open"], false);
        assert_eq!(fallback["swarm"]["strict_opt_in"], false);

        fs::write(&proj_cfg, r#"{"swarm":{"ask_on_open":true}}"#).unwrap();
        env::set_var("TDQ_SWARM_ASK_ON_OPEN", "0");
        assert_eq!(load_effective_config(&tmp, &tmp)["swarm"]["ask_on_open"], false);
        env::set_var("TDQ_SWARM_ASK_ON_OPEN", "maybe");
        assert_eq!(load_effective_config(&tmp, &tmp)["swarm"]["ask_on_open"], true);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_interview_config_defaults_override_and_env() {
        let _guard = EnvVarGuard::set("TDQ_DISABLE_ASK_QUESTION_UI", None);
        let tmp = env::temp_dir().join(format!("tdq_interview_cfg_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(tmp.join("tdq-config.json"), "{}").unwrap();
        let def = load_interview_config(&tmp, &tmp);
        assert!(def.disable_ask_question_ui);
        assert_eq!(def.channel, "plain_chat");
        assert_eq!(def.question_ui_mode, "markdown_table");
        assert!(def.option_include_example);
        assert_eq!(def.max_questions_per_round, 4);
        assert!(def.auto_derive_muc_qc);

        let proj_cfg = tmp.join("docs").join("tdq").join("config.json");
        fs::write(&proj_cfg, r#"{"interview":{"disable_ask_question_ui":false,"max_questions_per_round":3}}"#).unwrap();
        let over = load_interview_config(&tmp, &tmp);
        assert!(!over.disable_ask_question_ui);
        assert_eq!(over.max_questions_per_round, 3);

        env::set_var("TDQ_DISABLE_ASK_QUESTION_UI", "1");
        assert!(load_interview_config(&tmp, &tmp).disable_ask_question_ui);
        env::set_var("TDQ_DISABLE_ASK_QUESTION_UI", "0");
        assert!(!load_interview_config(&tmp, &tmp).disable_ask_question_ui);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_team_config_defaults_override_clamp_and_env() {
        let _g1 = EnvVarGuard::set("TDQ_MAX_PARALLEL_BRANCHES", None);
        let _g2 = EnvVarGuard::set("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", None);
        let _g3 = EnvVarGuard::set("TDQ_TCAS_MODE", None);
        let _g4 = EnvVarGuard::set("TDQ_REUSE_CHECK_CACHE", None);
        let tmp = env::temp_dir().join(format!("tdq_team_cfg_rs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(tmp.join("tdq-config.json"), "{}").unwrap();

        let tc = load_team_config(&tmp, &tmp);
        assert_eq!(tc.max_parallel_branches, 6);
        assert!(tc.allow_doc_only_file_luat);
        assert_eq!(tc.tcas_mode, "symbol");
        assert!(tc.reuse_check_cache);
        assert!(!tc.worktree_pool_default);

        let proj_cfg = tmp.join("docs").join("tdq").join("config.json");
        fs::write(
            &proj_cfg,
            r#"{"team":{"max_parallel_branches":99,"allow_doc_only_file_luat":false,"tcas_mode":"import","reuse_check_cache":false,"worktree_pool_default":true}}"#,
        )
        .unwrap();
        let clamped = load_team_config(&tmp, &tmp);
        assert_eq!(clamped.max_parallel_branches, 16);
        assert!(!clamped.allow_doc_only_file_luat);
        assert_eq!(clamped.tcas_mode, "import");
        assert!(!clamped.reuse_check_cache);
        assert!(clamped.worktree_pool_default);

        fs::write(&proj_cfg, r#"{"team":{"max_parallel_branches":true,"tcas_mode":"bogus","allow_doc_only_file_luat":"nope"}}"#).unwrap();
        let safe = load_team_config(&tmp, &tmp);
        assert_eq!(safe.max_parallel_branches, 6);
        assert!(safe.allow_doc_only_file_luat);
        assert_eq!(safe.tcas_mode, "symbol");

        env::set_var("TDQ_MAX_PARALLEL_BRANCHES", "0");
        env::set_var("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "0");
        env::set_var("TDQ_TCAS_MODE", "IMPORT");
        env::set_var("TDQ_REUSE_CHECK_CACHE", "off");
        let by_env = load_team_config(&tmp, &tmp);
        assert_eq!(by_env.max_parallel_branches, 1);
        assert!(!by_env.allow_doc_only_file_luat);
        assert_eq!(by_env.tcas_mode, "import");
        assert!(!by_env.reuse_check_cache);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_collect_project_files_excludes_plugin_and_doc_artifacts() {
        let tmp = env::temp_dir().join(format!("tdq_lsp_skip_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        for rel in [
            "plugins/tdq-workflow-agy/scripts/a.mjs",
            "docs/architecture/bundle.js",
            "docs/tdq/artifacts/demo/c.js",
            "docs/tdq/cache/req/d.ts",
            "src/app.py",
        ] {
            let p = tmp.join(rel);
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            fs::write(p, "x\n").unwrap();
        }
        let files = collect_project_files(&tmp);
        assert!(files.contains_key("src"));
        assert!(!files.keys().any(|k| k.starts_with("plugins") || k.starts_with("docs/architecture") || k.starts_with("docs/tdq/artifacts") || k.starts_with("docs/tdq/cache")));
        assert!(is_skipped_rel_path("plugins/tdq-workflow-agy"));
        assert!(!is_skipped_rel_path("plugins_extra/foo"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_memory_config_defaults_override_and_env() {
        let _g = EnvVarGuard::set("TDQ_MEMORY_ENABLED", None);
        let tmp = env::temp_dir().join(format!("tdq_mem_cfg_rs_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        fs::write(tmp.join("tdq-config.json"), "{}").unwrap();
        let def = default_config_value();
        assert_eq!(def["memory"], json!({"enabled": true, "auto_harvest_on_finish": true, "digest_max_chars": 400, "project_max_bytes": 2600, "project_max_entries": 40, "user_max_entries": 24, "ttl_days": 60}));
        let proj_cfg = tmp.join("docs").join("tdq").join("config.json");
        fs::write(&proj_cfg, r#"{"memory":{"enabled":true,"ttl_days":90,"digest_max_chars":0}}"#).unwrap();
        let ov = load_effective_config(&tmp, &tmp);
        assert_eq!(ov["memory"]["ttl_days"], 90);
        assert_eq!(ov["memory"]["digest_max_chars"], 400);
        env::set_var("TDQ_MEMORY_ENABLED", "0");
        assert_eq!(load_effective_config(&tmp, &tmp)["memory"]["enabled"], false);
        let _ = fs::remove_dir_all(&tmp);
    }
}
