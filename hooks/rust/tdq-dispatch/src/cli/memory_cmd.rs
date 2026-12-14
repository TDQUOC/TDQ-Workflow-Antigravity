//! Native `tdq memory` CLI handler (`show` fast path in < 3 ms; mutators delegate to `tdq_memory.py`).

use serde_json::{json, Map, Value};
use std::cmp::Ordering;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use super::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};

const DEFAULT_DIGEST_MAX_CHARS: usize = 400;

#[derive(Debug, Clone)]
pub struct MemoryConfig {
    pub enabled: bool,
    pub auto_harvest_on_finish: bool,
    pub digest_max_chars: usize,
}

impl Default for MemoryConfig {
    fn default() -> Self {
        Self { enabled: true, auto_harvest_on_finish: true, digest_max_chars: DEFAULT_DIGEST_MAX_CHARS }
    }
}

#[derive(Debug, Default)]
struct ShowArgs {
    scope: String,
    domain: Option<String>,
    digest: bool,
    chars: Option<usize>,
    touch: bool,
    as_json: bool,
    cwd: Option<String>,
}

struct RankedEntry {
    scope: &'static str,
    scope_rank: u8,
    exact_dom: u8,
    score: f64,
    obj: Map<String, Value>,
}

fn default_user_defaults() -> Value {
    json!({ "doc_lang": "vi", "preferred_personas": [], "working_style": [] })
}

fn parse_bool_val(val: &Value) -> Option<bool> {
    if let Some(b) = val.as_bool() {
        return Some(b);
    }
    if let Some(s) = val.as_str() {
        return match s.trim().to_ascii_lowercase().as_str() {
            "1" | "true" | "yes" | "on" => Some(true),
            "0" | "false" | "no" | "off" => Some(false),
            _ => None,
        };
    }
    val.as_i64().and_then(|n| match n {
        0 => Some(false),
        1 => Some(true),
        _ => None,
    })
}

fn apply_memory_layer(cfg: &mut MemoryConfig, layer: &Map<String, Value>) {
    let Some(mem) = layer.get("memory").and_then(Value::as_object) else { return };
    if let Some(b) = mem.get("enabled").and_then(parse_bool_val) {
        cfg.enabled = b;
    }
    if let Some(b) = mem.get("auto_harvest_on_finish").and_then(parse_bool_val) {
        cfg.auto_harvest_on_finish = b;
    }
    if let Some(n) = mem.get("digest_max_chars").and_then(Value::as_i64).filter(|&n| n > 0) {
        cfg.digest_max_chars = n as usize;
    }
}

fn find_plugin_cfg_file(cwd: &Path) -> Option<PathBuf> {
    for rel in ["plugins/tdq-workflow-agy/tdq-config.json", "tdq-config.json"] {
        let cand = cwd.join(rel);
        if cand.is_file() {
            return Some(cand);
        }
    }
    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    for anc in exe_dir.ancestors().take(4) {
        let cand = anc.join("tdq-config.json");
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

/// Load merged memory config from plugin layer, `docs/tdq/config.json`, and `TDQ_MEMORY_ENABLED`.
pub fn load_memory_config(cwd: &Path) -> MemoryConfig {
    let mut cfg = MemoryConfig::default();
    if let Some(p_path) = find_plugin_cfg_file(cwd) {
        if let Ok(raw) = fs::read_to_string(&p_path) {
            if let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(&raw) {
                apply_memory_layer(&mut cfg, &obj);
            }
        }
    }
    let proj_cfg = cwd.join("docs").join("tdq").join("config.json");
    if proj_cfg.is_file() {
        match fs::read_to_string(&proj_cfg)
            .ok()
            .and_then(|raw| serde_json::from_str::<Value>(&raw).ok())
        {
            Some(Value::Object(obj)) => apply_memory_layer(&mut cfg, &obj),
            _ => cfg = MemoryConfig::default(),
        }
    }
    if let Ok(env_raw) = std::env::var("TDQ_MEMORY_ENABLED") {
        if let Some(b) = parse_bool_val(&Value::String(env_raw)) {
            cfg.enabled = b;
        }
    }
    cfg
}

fn scope_file_path(scope: &str, cwd: &Path) -> Option<PathBuf> {
    match scope {
        "project" => Some(cwd.join("docs").join("tdq").join("memory").join("project-memory.json")),
        "user" => crate::storage::resolve_memory_home().map(|h| h.join("user-profile.json")),
        _ => None,
    }
}

fn read_store_entries(path: Option<&Path>, scope: &str) -> (Vec<Map<String, Value>>, Value) {
    let mut defaults = default_user_defaults();
    let Some(p) = path.filter(|p| p.is_file()) else {
        return (Vec::new(), defaults);
    };
    let Ok(raw) = fs::read_to_string(p) else { return (Vec::new(), defaults) };
    let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(&raw) else {
        cli_log("memory", &format!("corrupt or unreadable {} memory at {}", scope, p.display()));
        return (Vec::new(), defaults);
    };
    if scope == "user" {
        if let Some(Value::Object(d)) = obj.get("defaults") {
            let mut merged = default_user_defaults();
            if let Some(m) = merged.as_object_mut() {
                for (k, v) in d {
                    m.insert(k.clone(), v.clone());
                }
            }
            defaults = merged;
        }
    }
    let entries = obj
        .get("entries")
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(Value::as_object).cloned().collect())
        .unwrap_or_default();
    (entries, defaults)
}

fn parse_iso_epoch_tz_aware(raw: &str) -> Option<f64> {
    let s = raw.trim();
    let base = crate::storage::parse_iso_utc_epoch(s)? as i64;
    let mut tail = &s[19..];
    if tail.starts_with('.') {
        let end = tail[1..].find(|c: char| !c.is_ascii_digit()).map(|i| i + 1).unwrap_or(tail.len());
        tail = &tail[end..];
    }
    let offset = if tail.is_empty() || tail.starts_with(['Z', 'z']) {
        0i64
    } else if tail.len() >= 6 && tail.starts_with(['+', '-']) && &tail[3..4] == ":" {
        let sign = if tail.starts_with('-') { -1 } else { 1 };
        let hh = tail[1..3].parse::<i64>().ok()?;
        let mm = tail[4..6].parse::<i64>().ok()?;
        sign * (hh * 3600 + mm * 60)
    } else {
        return None;
    };
    Some((base - offset) as f64)
}

fn score_entry(entry: &Map<String, Value>, now_epoch: f64) -> f64 {
    let conf = entry.get("confidence").and_then(Value::as_f64).unwrap_or(0.70);
    let uc = entry.get("use_count").and_then(Value::as_i64).unwrap_or(0).max(0);
    let pinned = entry.get("pinned").and_then(Value::as_bool).unwrap_or(false);
    let ts_raw = if uc > 0 {
        entry.get("last_used_at").or_else(|| entry.get("created_at"))
    } else {
        entry.get("created_at").or_else(|| entry.get("last_used_at"))
    };
    let age_days = ts_raw
        .and_then(Value::as_str)
        .and_then(parse_iso_epoch_tz_aware)
        .map(|ep| ((now_epoch - ep) / 86_400.0).max(0.0))
        .unwrap_or(0.0);
    conf * 0.5_f64.powf(age_days / 30.0) + ((uc.min(5)) as f64) * 0.08 + if pinned { 0.35 } else { 0.0 }
}

fn filter_rank_entries(
    entries: Vec<Map<String, Value>>,
    scope: &'static str,
    domain: Option<&str>,
    now_epoch: f64,
) -> Vec<RankedEntry> {
    let scope_rank = u8::from(scope != "project");
    let dom = domain.map(str::trim).filter(|s| !s.is_empty());
    let mut out = Vec::new();
    for obj in entries {
        if !obj.get("superseded_by").is_none_or(Value::is_null) {
            continue;
        }
        let ent_dom = obj.get("domain_id").and_then(Value::as_str).filter(|s| !s.is_empty());
        if let Some(d) = dom {
            if ent_dom.is_some_and(|ed| ed != d) {
                continue;
            }
        }
        let exact_dom = u8::from(dom.is_some() && ent_dom == dom);
        let score = score_entry(&obj, now_epoch);
        out.push(RankedEntry { scope, scope_rank, exact_dom, score, obj });
    }
    sort_ranked(&mut out);
    out
}

fn sort_ranked(rows: &mut [RankedEntry]) {
    rows.sort_by(|a, b| {
        a.scope_rank
            .cmp(&b.scope_rank)
            .then_with(|| b.exact_dom.cmp(&a.exact_dom))
            .then_with(|| b.score.partial_cmp(&a.score).unwrap_or(Ordering::Equal))
    });
}

fn format_digest(entries: &[RankedEntry], max_chars: usize) -> String {
    if entries.is_empty() || max_chars == 0 {
        return String::new();
    }
    let prefix = "[TDQ:MEM] ";
    let p_len = prefix.chars().count();
    if max_chars <= p_len {
        return prefix.chars().take(max_chars).collect();
    }
    let (mut parts, mut cur_len) = (Vec::new(), p_len);
    for item in entries {
        let summary_raw = item.obj.get("summary").and_then(Value::as_str).unwrap_or("");
        let summary = summary_raw.split_whitespace().collect::<Vec<_>>().join(" ");
        let key = item.obj.get("key").and_then(Value::as_str).unwrap_or("");
        let piece = format!("{}: {}", key, summary);
        let piece_len = piece.chars().count();
        let sep_len = if parts.is_empty() { 0 } else { 3 };
        if cur_len + sep_len + piece_len <= max_chars {
            cur_len += sep_len + piece_len;
            parts.push(piece);
        } else if parts.is_empty() {
            let avail = max_chars - p_len;
            let clipped = if avail > 3 {
                let mut s: String = piece.chars().take(avail - 3).collect();
                s.push_str("...");
                s
            } else {
                piece.chars().take(avail).collect()
            };
            parts.push(clipped);
            break;
        } else {
            break;
        }
    }
    format!("{}{}", prefix, parts.join(" | "))
}

fn clean_public_entries(rows: &[RankedEntry]) -> Vec<Value> {
    rows.iter()
        .map(|row| {
            let mut item = Map::new();
            for (k, v) in &row.obj {
                if !k.starts_with('_') {
                    item.insert(k.clone(), v.clone());
                }
            }
            item.insert("scope".to_string(), Value::String(row.scope.to_string()));
            Value::Object(item)
        })
        .collect()
}

fn parse_show_flag_val<'a>(args: &'a [String], i: &mut usize, flag: &str) -> Result<&'a str, i32> {
    if *i + 1 >= args.len() {
        eprintln!("tdq memory show: missing value for {}", flag);
        return Err(2);
    }
    *i += 1;
    Ok(args[*i].as_str())
}

fn parse_show_args(args: &[String]) -> Result<ShowArgs, i32> {
    let mut parsed = ShowArgs { scope: "all".to_string(), ..Default::default() };
    let mut i = 0usize;
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => return Err(DELEGATE_EXIT),
            "--digest" => parsed.digest = true,
            "--touch" => parsed.touch = true,
            "--json" => parsed.as_json = true,
            "--scope" => {
                let sc = parse_show_flag_val(args, &mut i, "--scope")?;
                if !matches!(sc, "project" | "user" | "all") {
                    eprintln!("tdq memory show: invalid --scope '{}'", sc);
                    return Err(2);
                }
                parsed.scope = sc.to_string();
            }
            "--domain" => parsed.domain = Some(parse_show_flag_val(args, &mut i, "--domain")?.to_string()),
            "--chars" => {
                let raw = parse_show_flag_val(args, &mut i, "--chars")?;
                parsed.chars = Some(raw.parse::<usize>().map_err(|_| {
                    eprintln!("tdq memory show: invalid --chars '{}'", raw);
                    2
                })?);
            }
            "--cwd" => parsed.cwd = Some(parse_show_flag_val(args, &mut i, "--cwd")?.to_string()),
            other => {
                eprintln!("tdq memory show: unrecognized argument '{}'", other);
                return Err(2);
            }
        }
        i += 1;
    }
    Ok(parsed)
}

fn print_show_disabled(as_json: bool) -> i32 {
    if as_json {
        println!("{}", serde_json::to_string_pretty(&json!({"enabled": false, "entries": [], "digest": ""})).unwrap());
    }
    0
}

fn run_show(args: &[String], workspace_root: &Path) -> i32 {
    let parsed = match parse_show_args(args) {
        Ok(p) => p,
        Err(rc) => return rc,
    };
    if parsed.touch {
        return DELEGATE_EXIT;
    }
    let cwd = resolve_cli_cwd(parsed.cwd.as_deref(), workspace_root);
    let cfg = load_memory_config(&cwd);
    if !cfg.enabled {
        return print_show_disabled(parsed.as_json);
    }
    let now_epoch = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let scopes: &[&'static str] = match parsed.scope.as_str() {
        "project" => &["project"],
        "user" => &["user"],
        _ => &["project", "user"],
    };
    let (mut ranked, mut user_defaults) = (Vec::new(), None);
    for &sc in scopes {
        let path = scope_file_path(sc, &cwd);
        let (entries, defs) = read_store_entries(path.as_deref(), sc);
        if sc == "user" {
            user_defaults = Some(defs);
        }
        ranked.extend(filter_rank_entries(entries, sc, parsed.domain.as_deref(), now_epoch));
    }
    if scopes.len() > 1 {
        sort_ranked(&mut ranked);
    }
    let max_chars = parsed.chars.unwrap_or(cfg.digest_max_chars);
    let digest = format_digest(&ranked, max_chars);
    emit_show_output(&parsed, &ranked, &digest, user_defaults)
}

fn emit_show_output(
    parsed: &ShowArgs,
    ranked: &[RankedEntry],
    digest: &str,
    user_defaults: Option<Value>,
) -> i32 {
    if parsed.as_json {
        let mut payload = Map::new();
        payload.insert("enabled".to_string(), json!(true));
        payload.insert("scope".to_string(), json!(parsed.scope));
        payload.insert("digest".to_string(), json!(digest));
        payload.insert("count".to_string(), json!(ranked.len()));
        payload.insert("entries".to_string(), Value::Array(clean_public_entries(ranked)));
        if let Some(defs) = user_defaults {
            payload.insert("user_defaults".to_string(), defs);
        }
        println!("{}", serde_json::to_string_pretty(&Value::Object(payload)).unwrap());
        return 0;
    }
    if parsed.digest {
        if !digest.is_empty() {
            println!("{}", digest);
        }
        return 0;
    }
    for row in ranked {
        let kind = row.obj.get("kind").and_then(Value::as_str).unwrap_or("");
        let key = row.obj.get("key").and_then(Value::as_str).unwrap_or("");
        let summary = row.obj.get("summary").and_then(Value::as_str).unwrap_or("");
        println!("[{}:{}] {}: {}", row.scope, kind, key, summary);
    }
    0
}

/// Dispatch `tdq memory ...`: `show` executes natively (< 3 ms), mutators delegate to `tdq_memory.py`.
pub fn run_memory_cmd(args: &[String], workspace_root: &Path) -> i32 {
    match args.first().map(String::as_str) {
        Some("show") => run_show(&args[1..], workspace_root),
        Some("remember" | "forget" | "compact") | None => DELEGATE_EXIT,
        Some(_) => DELEGATE_EXIT,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn show_json_and_digest_native_under_3ms() {
        let dir = std::env::temp_dir().join(format!("tdq_mem_cmd_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let mem_dir = dir.join("docs/tdq/memory");
        fs::create_dir_all(&mem_dir).unwrap();
        fs::write(
            mem_dir.join("project-memory.json"),
            r#"{"schema_version":1,"scope":"project","entries":[{"id":"m1","key":"arch","kind":"decision","summary":"Split monolith cleanly","domain_id":"code-build","confidence":0.9,"use_count":1,"pinned":true,"created_at":"2026-12-14T10:00:00+00:00"}]}"#,
        )
        .unwrap();
        let args = vec![
            "show".into(),
            "--scope".into(),
            "project".into(),
            "--domain".into(),
            "code-build".into(),
            "--digest".into(),
            "--json".into(),
        ];
        let t0 = Instant::now();
        let rc = run_memory_cmd(&args, &dir);
        let elapsed_ms = t0.elapsed().as_secs_f64() * 1000.0;
        let _ = fs::remove_dir_all(&dir);
        assert_eq!(rc, 0);
        assert!(elapsed_ms < 3.0, "memory show took {:.3} ms (>= 3 ms)", elapsed_ms);
    }

    #[test]
    fn mutators_and_touch_delegate_to_python() {
        let dir = Path::new(".");
        for sub in ["remember", "forget", "compact"] {
            assert_eq!(run_memory_cmd(&[sub.into()], dir), DELEGATE_EXIT);
        }
        assert_eq!(run_memory_cmd(&["show".into(), "--touch".into()], dir), DELEGATE_EXIT);
    }

    #[test]
    fn disabled_via_project_config() {
        let dir = std::env::temp_dir().join(format!("tdq_mem_cfg_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("docs/tdq")).unwrap();
        fs::write(dir.join("docs/tdq/config.json"), r#"{"memory":{"enabled":false,"auto_harvest_on_finish":false,"digest_max_chars":200}}"#).unwrap();
        let cfg = load_memory_config(&dir);
        let _ = fs::remove_dir_all(&dir);
        assert!(!cfg.enabled);
        assert!(!cfg.auto_harvest_on_finish);
        assert_eq!(cfg.digest_max_chars, 200);
    }
}
