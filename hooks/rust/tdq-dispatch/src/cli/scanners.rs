//! Fast Rust CLI scanners: `mcp-policy`, `domains-route`, `i18n-check`, and `token-budget`.

use crate::cli::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};
use crate::events::pre_tool_use::{
    evaluate_mcp_policy_decision, merge_domain_pack_dir, merge_domain_pack_obj, read_json_object,
    read_p1_flag_from_json, v2_policy, EMBEDDED_DOMAIN_PACKS, EMBEDDED_MCP_POLICY_JSON,
};
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use crate::storage::now_iso_utc;
use ignore::WalkBuilder;
use memchr::memchr;
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

const LOCK_TIMEOUT: Duration = Duration::from_secs(5);
const TRAN_TOKEN: u64 = 3500;

fn mcp_log(msg: &str) {
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        let ts = now_iso_utc();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] mcp_policy: {}", ts, msg);
    }
}

const DESTRUCTIVE_VERBS: &[&str] = &[
    "delete", "remove", "drop", "destroy", "purge", "truncate", "wipe", "exec", "execute", "run",
    "push", "deploy", "reset",
];

const MCP_PRESETS: &[(&str, &[&str], &str)] = &[
    ("sonarqube", &["sonarqube"], "SonarQube read-only code quality and security analysis."),
    ("orca-security", &["orca-security", "orca"], "Orca Security read-only cloud alerts and CVE queries."),
    ("harness", &["harness"], "Harness read-only CI/CD pipeline inspection and diagnostics."),
    ("arize", &["arize", "arize-ax"], "Arize read-only tracing, datasets, and eval inspection."),
    ("figma", &["figma"], "Figma read-only design context and component inspection."),
    ("stripe", &["stripe"], "Stripe read-only billing and account lookup tools."),
];

fn normalize_server(raw: Option<&str>) -> String {
    let val = raw.unwrap_or("").trim();
    if val.is_empty() || val == "_" { String::new() } else { val.to_string() }
}

fn tool_key(server: &str, tool: &str) -> String {
    let srv = normalize_server(Some(server));
    let clean = tool.trim();
    if srv.is_empty() { clean.to_string() } else { format!("{}::{}", srv, clean) }
}

fn resolve_user_policy_path(override_path: Option<&Path>) -> Result<PathBuf, String> {
    if let Some(p) = override_path {
        return Ok(p.to_path_buf());
    }
    if let Some(ov) = std::env::var_os("TDQ_USER_MCP_POLICY").filter(|v| !v.is_empty()) {
        return Ok(PathBuf::from(ov));
    }
    let home = if cfg!(windows) {
        std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME"))
    } else {
        std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE"))
    };
    home.map(|h| PathBuf::from(h).join(".tdq").join("mcp-policy.json"))
        .ok_or_else(|| "cannot resolve user home directory for ~/.tdq/mcp-policy.json".to_string())
}

fn load_baseline_policy() -> Value {
    serde_json::from_str::<Value>(EMBEDDED_MCP_POLICY_JSON)
        .unwrap_or_else(|_| Value::Object(Map::new()))
}

fn json_str_vec(val: &Value, key: &str) -> Vec<String> {
    val.get(key)
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str())
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default()
}

fn json_lower_vec(val: &Value, key: &str) -> Vec<String> {
    json_str_vec(val, key).into_iter().map(|s| s.to_ascii_lowercase()).collect()
}

fn append_unique_ci(existing: &[String], additions: &[&str]) -> (Vec<String>, Vec<String>) {
    let mut out = existing.to_vec();
    let mut seen: HashSet<String> = out.iter().map(|s| s.trim().to_ascii_lowercase()).collect();
    let mut added = Vec::new();
    for raw in additions {
        let cleaned = raw.trim();
        let norm = cleaned.to_ascii_lowercase();
        if norm.is_empty() || !seen.insert(norm) {
            continue;
        }
        out.push(cleaned.to_string());
        added.push(cleaned.to_string());
    }
    (out, added)
}

fn read_user_policy_lenient(path: Option<&Path>) -> (Vec<String>, Map<String, Value>) {
    let Some(p) = path else { return (Vec::new(), Map::new()); };
    let Ok(Some(val)) = read_json_object(p) else { return (Vec::new(), Map::new()); };
    let servers = json_str_vec(&val, "trusted_servers");
    let approved = val.get("approved_tools").and_then(|v| v.as_object()).cloned().unwrap_or_default();
    (servers, approved)
}

fn read_user_doc_strict(path: &Path) -> Result<Map<String, Value>, String> {
    if !path.is_file() {
        let mut doc = Map::new();
        doc.insert("schema_version".into(), Value::from(1));
        doc.insert("trusted_servers".into(), Value::Array(Vec::new()));
        doc.insert("approved_tools".into(), Value::Object(Map::new()));
        return Ok(doc);
    }
    let raw = fs::read_to_string(path).map_err(|e| format!("Corrupt user policy file: {}", e))?;
    let val: Value = serde_json::from_str(&raw).map_err(|e| format!("Corrupt user policy file: {}", e))?;
    let mut doc = val.as_object().cloned().ok_or_else(|| "Corrupt user policy file".to_string())?;
    if !doc.contains_key("trusted_servers") {
        doc.insert("trusted_servers".into(), Value::Array(Vec::new()));
    } else if !doc["trusted_servers"].as_array().is_some_and(|a| a.iter().all(|x| x.is_string())) {
        return Err(format!("Invalid trusted_servers in user policy file: {}", path.display()));
    }
    if !doc.contains_key("approved_tools") {
        doc.insert("approved_tools".into(), Value::Object(Map::new()));
    } else if !doc["approved_tools"].is_object() {
        return Err(format!("Invalid approved_tools in user policy file: {}", path.display()));
    }
    Ok(doc)
}

fn write_user_doc_locked(path: &Path, doc: &Map<String, Value>) -> Result<(), String> {
    let mut text = serde_json::to_string_pretty(&Value::Object(doc.clone()))
        .map_err(|e| format!("Failed serializing user policy: {}", e))?;
    text.push('\n');
    atomic_write_file(path, text.as_bytes()).map_err(|e| format!("Failed writing user policy: {}", e))
}

fn merge_project_policy_for_check(root: &Path) -> (Value, bool) {
    let baseline = load_baseline_policy();
    let proj_path = root.join("docs").join("tdq").join("mcp-policy.json");
    let Ok(opt) = read_json_object(&proj_path) else {
        return (baseline, true);
    };
    let Some(ov) = opt.and_then(|v| v.as_object().cloned()) else {
        return (baseline, false);
    };
    let mut merged = baseline.as_object().cloned().unwrap_or_default();
    if let Some(m) = ov.get("mode") {
        let Some(ms) = m.as_str().map(str::trim).filter(|s| !s.is_empty()) else {
            return (baseline, true);
        };
        merged.insert("mode".into(), Value::String(ms.to_ascii_lowercase()));
    }
    for key in ["trusted_servers", "read_prefixes", "write_prefixes"] {
        if let Some(v) = ov.get(key) {
            if !v.is_array() {
                return (baseline, true);
            }
            merged.insert(key.into(), v.clone());
        }
    }
    if let Some(app) = ov.get("approved_tools") {
        let Some(app_obj) = app.as_object() else { return (baseline, true); };
        let mut base_app = merged.get("approved_tools").and_then(|v| v.as_object()).cloned().unwrap_or_default();
        for (k, v) in app_obj {
            base_app.insert(k.clone(), v.clone());
        }
        merged.insert("approved_tools".into(), Value::Object(base_app));
    }
    (Value::Object(merged), false)
}

fn strip_tool_prefix(srv_lower: &str, tool_lower: &str) -> String {
    if !srv_lower.is_empty() {
        let exact = format!("mcp__{}__", srv_lower);
        if let Some(rest) = tool_lower.strip_prefix(&exact) {
            if !rest.is_empty() {
                return rest.to_string();
            }
        }
    }
    if let Some(rest) = tool_lower.strip_prefix("mcp__") {
        if let Some((_, tail)) = rest.split_once("__") {
            if !tail.is_empty() {
                return tail.to_string();
            }
        }
    }
    if let Some(tail) = tool_lower.strip_prefix("lsp.") {
        if !tail.is_empty() {
            return tail.to_string();
        }
    }
    tool_lower.to_string()
}

fn matches_prefix_list(short: &str, prefixes: &[String]) -> bool {
    prefixes.iter().any(|p| short == p || short.starts_with(p.as_str()))
}

fn is_destructive_verb(short: &str) -> bool {
    DESTRUCTIVE_VERBS.iter().any(|v| short == *v || short.starts_with(v))
}

fn effective_trusted_set(baseline: &Value, user_servers: &[String]) -> BTreeSet<String> {
    let mut set: BTreeSet<String> = json_lower_vec(baseline, "trusted_servers").into_iter().collect();
    for srv in user_servers {
        let low = srv.trim().to_ascii_lowercase();
        if !low.is_empty() {
            set.insert(low);
        }
    }
    set
}

fn classify_tool_tier(server: &str, tool: &str, policy: &Value, trusted: &BTreeSet<String>) -> &'static str {
    let srv = normalize_server(Some(server)).to_ascii_lowercase();
    let short = strip_tool_prefix(&srv, &tool.trim().to_ascii_lowercase());
    let write_prefixes = json_lower_vec(policy, "write_prefixes");
    if matches_prefix_list(&short, &write_prefixes) {
        return if is_destructive_verb(&short) { "destructive" } else { "write" };
    }
    if is_destructive_verb(&short) {
        return "destructive";
    }
    if trusted.contains(&srv) || srv.contains("lsp") {
        return "read";
    }
    let read_prefixes = json_lower_vec(policy, "read_prefixes");
    if matches_prefix_list(&short, &read_prefixes) { "read" } else { "write" }
}

fn escape_json_ascii(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    for ch in raw.chars() {
        let code = ch as u32;
        if code <= 0x7F {
            out.push(ch);
        } else if code <= 0xFFFF {
            out.push_str(&format!("\\u{:04x}", code));
        } else {
            let adj = code - 0x1_0000;
            out.push_str(&format!("\\u{:04x}\\u{:04x}", 0xD800 + (adj >> 10), 0xDC00 + (adj & 0x3FF)));
        }
    }
    out
}

fn canonical_schema_sha256(val: Option<&Value>) -> String {
    let empty = Value::Object(Map::new());
    let compact = serde_json::to_string(val.unwrap_or(&empty)).unwrap_or_else(|_| "{}".to_string());
    let ascii = escape_json_ascii(&compact);
    format!("{:x}", Sha256::digest(ascii.as_bytes()))
}

fn lookup_approved_sha_match(approved: &Map<String, Value>, server: &str, tool: &str, sha256: &str) -> bool {
    let srv = normalize_server(Some(server));
    let clean_tool = tool.trim();
    let mut cands = vec![tool_key(&srv, clean_tool)];
    if !srv.is_empty() {
        cands.push(clean_tool.to_string());
        let prefix = format!("mcp__{}__", srv.to_ascii_lowercase());
        let low = clean_tool.to_ascii_lowercase();
        if low.starts_with(&prefix) && clean_tool.len() > prefix.len() {
            cands.push(format!("{}::{}", srv, &clean_tool[prefix.len()..]));
        }
    }
    cands.iter().any(|k| {
        approved.get(k)
            .and_then(|e| e.as_object())
            .and_then(|o| o.get("sha256"))
            .and_then(|v| v.as_str())
            == Some(sha256)
    })
}

fn emit_mcp_json_or_text(payload: &Value, as_json: bool, summary: &str) {
    if as_json {
        println!("{}", serde_json::to_string_pretty(payload).unwrap_or_default());
    } else {
        println!("{}", summary);
    }
}

fn parse_profile_flag(raw: Option<&str>) -> Result<Option<v2_policy::EnforcementProfile>, String> {
    let Some(s) = raw else { return Ok(None); };
    v2_policy::EnforcementProfile::from_str_opt(s)
        .map(Some)
        .ok_or_else(|| format!("invalid --profile {:?}; expected guided or strict", s))
}

struct McpCommonFlags {
    cwd: Option<String>,
    server: Option<String>,
    tool: Option<String>,
    profile: Option<String>,
    sha256: Option<String>,
    schema_json: Option<String>,
    as_json: bool,
    pos: Vec<String>,
    project_flag: bool,
}

fn parse_mcp_flags(args: &[String]) -> Result<McpCommonFlags, i32> {
    let mut out = McpCommonFlags {
        cwd: None, server: None, tool: None, profile: None, sha256: None,
        schema_json: None, as_json: false, pos: Vec::new(), project_flag: false,
    };
    let mut parser = lexopt::Parser::from_args(args);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("cwd") => out.cwd = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("server") => out.server = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("tool") => out.tool = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("profile") => out.profile = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("sha256") => out.sha256 = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("schema-json") => out.schema_json = Some(read_lexopt_val(&mut parser)?),
            lexopt::Arg::Long("project") | lexopt::Arg::Long("project-policy") => out.project_flag = true,
            lexopt::Arg::Long("json") => out.as_json = true,
            lexopt::Arg::Value(v) => out.pos.push(v.to_string_lossy().into_owned()),
            _ => return Err(DELEGATE_EXIT),
        }
    }
    Ok(out)
}

fn read_lexopt_val(parser: &mut lexopt::Parser) -> Result<String, i32> {
    parser.value().map(|v| v.to_string_lossy().into_owned()).map_err(|_| DELEGATE_EXIT)
}

fn allow_payload(reason: &str, tier: &str, sha: &str) -> (Value, i32, &'static str, String) {
    let p = serde_json::json!({ "decision": "allow", "code": Value::Null, "reason": reason, "tier": tier, "sha256": sha });
    (p, 0, "allow", reason.to_string())
}

fn untrusted_check_payload(
    root: &Path,
    server: &str,
    tool: &str,
    tier: &str,
    sha: &str,
    cli_profile: Option<v2_policy::EnforcementProfile>,
) -> (Value, i32, &'static str, String) {
    let profile = v2_policy::EnforcementProfile::resolve(cli_profile, root);
    if tier == "write" && profile == v2_policy::EnforcementProfile::Guided {
        return allow_payload("guided_write_allowed", tier, sha);
    }
    let srv_norm = normalize_server(Some(server));
    let srv_arg = if srv_norm.is_empty() { "_" } else { srv_norm.as_str() };
    let key = tool_key(server, tool);
    let hint = format!("py -3 scripts/mcp_policy.py approve --server {}", srv_arg);
    let (dec, reason) = if tier == "write" {
        ("ask", format!("MCP write tool '{}' requires approval in strict profile. Run: {}", key, hint))
    } else if profile == v2_policy::EnforcementProfile::Strict {
        ("deny", format!("Destructive MCP tool '{}' from untrusted server '{}'. Trust via: {}", key, srv_arg, hint))
    } else {
        ("ask", format!("Destructive MCP tool '{}' from untrusted server '{}'. Trust via: {}", key, srv_arg, hint))
    };
    let p = serde_json::json!({ "decision": dec, "code": "MCP-POLICY", "reason": reason, "tier": tier, "sha256": sha, "hint": hint });
    (p, 1, dec, reason)
}

fn evaluate_check_payload(
    root: &Path,
    server: &str,
    tool: &str,
    schema_val: Option<&Value>,
    cli_profile: Option<v2_policy::EnforcementProfile>,
    user_override: Option<&Path>,
) -> (Value, i32, &'static str, String) {
    let (policy, corrupt) = merge_project_policy_for_check(root);
    let user_path = resolve_user_policy_path(user_override).ok();
    let (user_servers, user_approved) = read_user_policy_lenient(user_path.as_deref());
    let trusted = effective_trusted_set(&load_baseline_policy(), &user_servers);
    let tier = classify_tool_tier(server, tool, &policy, &trusted);
    let sha = canonical_schema_sha256(schema_val);

    if policy.get("mode").and_then(|v| v.as_str()) == Some("strict") {
        let (dec, t, reason, s, _) = evaluate_mcp_policy_decision(root, server, tool, tool, schema_val);
        let code_v = if dec == "allow" { Value::Null } else { Value::String("MCP-POLICY".into()) };
        let payload = serde_json::json!({ "decision": dec, "code": code_v, "reason": reason, "tier": t, "sha256": s });
        return (payload, if dec == "allow" { 0 } else { 1 }, dec, reason);
    }
    if !v2_policy::is_mcp_quarantine_enabled_v2(root) {
        return allow_payload("mcp_quarantine_disabled", tier, &sha);
    }
    let srv_low = normalize_server(Some(server)).to_ascii_lowercase();
    if trusted.contains(&srv_low) || srv_low.contains("lsp") {
        return allow_payload("balanced_read_or_trusted", tier, &sha);
    }
    if tier == "read" {
        return allow_payload("untrusted_read_allowed", tier, &sha);
    }
    let proj_app = policy.get("approved_tools").and_then(|v| v.as_object());
    if lookup_approved_sha_match(&user_approved, server, tool, &sha)
        || (!corrupt && proj_app.is_some_and(|m| lookup_approved_sha_match(m, server, tool, &sha)))
    {
        return allow_payload("approved_baseline_match", tier, &sha);
    }
    untrusted_check_payload(root, server, tool, tier, &sha, cli_profile)
}

fn handle_mcp_check(args: &[String], default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return DELEGATE_EXIT; };
    let (server, tool) = match (f.pos.as_slice(), f.server.as_deref(), f.tool.as_deref()) {
        ([s, t], None, None) => (s.clone(), t.clone()),
        ([], Some(s), Some(t)) => (s.to_string(), t.to_string()),
        _ => return DELEGATE_EXIT,
    };
    let cli_profile = match parse_profile_flag(f.profile.as_deref()) {
        Ok(p) => p,
        Err(e) => {
            eprintln!("error: {}", e);
            return 2;
        }
    };
    let schema_val: Option<Value> = match f.schema_json {
        Some(ref raw) => match serde_json::from_str::<Value>(raw) {
            Ok(v) => Some(v),
            Err(_) => return DELEGATE_EXIT,
        },
        None => None,
    };
    let root = resolve_cli_cwd(f.cwd.as_deref(), default_root);
    let (payload, rc, dec, reason) = evaluate_check_payload(&root, &server, &tool, schema_val.as_ref(), cli_profile, user_override);
    let tier = payload.get("tier").and_then(|v| v.as_str()).unwrap_or("write");
    emit_mcp_json_or_text(&payload, f.as_json, &format!("{} tier={} reason={}", dec, tier, reason));
    mcp_log(&format!("{} {} -> {}", server, tool, dec));
    rc
}

fn approve_user_server(clean_server: &str, as_json: bool, user_override: Option<&Path>) -> i32 {
    let user_path = match resolve_user_policy_path(user_override) {
        Ok(p) => p,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let _guard = match acquire_sidecar_lock(&user_path, LOCK_TIMEOUT) {
        Ok(g) => g,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let mut doc = match read_user_doc_strict(&user_path) {
        Ok(d) => d,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let existing = json_str_vec(&Value::Object(doc.clone()), "trusted_servers");
    let (after, added_vec) = append_unique_ci(&existing, &[clean_server]);
    let added = !added_vec.is_empty();
    doc.entry("schema_version").or_insert_with(|| Value::from(1));
    doc.insert("trusted_servers".into(), Value::Array(after.iter().cloned().map(Value::String).collect()));
    if let Err(e) = write_user_doc_locked(&user_path, &doc) {
        eprintln!("error: {}", e);
        return 2;
    }
    let path_str = user_path.to_string_lossy().into_owned();
    let payload = serde_json::json!({
        "ok": true, "server": clean_server, "added": added,
        "trusted_servers": after, "policy_path": path_str
    });
    emit_mcp_json_or_text(&payload, as_json, &format!("approved server {} policy={}", clean_server, path_str));
    mcp_log(&format!("approved user_server={} added={}", clean_server, added));
    0
}

fn resolve_approve_digest(schema_raw: Option<&str>, sha_override: Option<&str>) -> Result<String, String> {
    if let Some(raw_sha) = sha_override {
        let cleaned = raw_sha.trim().to_ascii_lowercase();
        if cleaned.is_empty() || cleaned.chars().any(char::is_whitespace) {
            return Err("sha256_override must be a non-empty digest string".into());
        }
        return Ok(cleaned);
    }
    let schema_val = match schema_raw {
        Some(raw) => Some(serde_json::from_str::<Value>(raw).map_err(|e| format!("Invalid --schema-json payload: {}", e))?),
        None => None,
    };
    Ok(canonical_schema_sha256(schema_val.as_ref()))
}

fn approve_user_tool(root: &Path, server: &str, tool: &str, digest: &str, as_json: bool, user_override: Option<&Path>) -> i32 {
    let clean_tool = tool.trim();
    if clean_tool.is_empty() {
        eprintln!("error: tool_name must be a non-empty string");
        return 2;
    }
    let user_path = match resolve_user_policy_path(user_override) {
        Ok(p) => p,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let _guard = match acquire_sidecar_lock(&user_path, LOCK_TIMEOUT) {
        Ok(g) => g,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let mut doc = match read_user_doc_strict(&user_path) {
        Ok(d) => d,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let (policy, _) = merge_project_policy_for_check(root);
    let user_servers = json_str_vec(&Value::Object(doc.clone()), "trusted_servers");
    let trusted = effective_trusted_set(&load_baseline_policy(), &user_servers);
    let tier = classify_tool_tier(server, clean_tool, &policy, &trusted);
    let key = tool_key(server, clean_tool);
    let entry = serde_json::json!({ "sha256": digest, "tier": tier, "approved_at": now_iso_utc() });
    doc.entry("schema_version").or_insert_with(|| Value::from(1));
    if let Some(map) = doc.get_mut("approved_tools").and_then(|v| v.as_object_mut()) {
        map.insert(key.clone(), entry.clone());
    }
    if let Err(e) = write_user_doc_locked(&user_path, &doc) {
        eprintln!("error: {}", e);
        return 2;
    }
    let path_str = user_path.to_string_lossy().into_owned();
    let payload = serde_json::json!({
        "ok": true, "tool_key": key, "sha256": digest, "tier": tier, "entry": entry, "policy_path": path_str
    });
    emit_mcp_json_or_text(&payload, as_json, &format!("approved {} tier={} sha256={}", key, tier, digest));
    mcp_log(&format!("approved tool_key={} tier={}", key, tier));
    0
}

fn handle_mcp_approve(args: &[String], default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return 2; };
    if f.project_flag {
        eprintln!("error: untrusted project policy writes are rejected; approvals are stored only in user-level policy");
        return 2;
    }
    if f.server.is_some() && !f.pos.is_empty() {
        eprintln!("error: Cannot combine --server with positional <server> <tool> arguments");
        return 2;
    }
    if f.pos.is_empty() && f.tool.is_none() {
        let Some(ref srv) = f.server else {
            eprintln!("error: Provide either '--server <name>' or '<server> <tool>'");
            return 2;
        };
        let clean = normalize_server(Some(srv));
        if clean.is_empty() {
            eprintln!("error: server must be a non-empty string");
            return 2;
        }
        return approve_user_server(&clean, f.as_json, user_override);
    }
    let (srv, tool) = match (f.pos.as_slice(), f.server.as_deref(), f.tool.as_deref()) {
        ([s, t], None, None) => (s.clone(), t.clone()),
        ([], Some(s), Some(t)) => (s.to_string(), t.to_string()),
        _ => {
            eprintln!("error: Provide either '--server <name>' or '<server> <tool>'");
            return 2;
        }
    };
    let digest = match resolve_approve_digest(f.schema_json.as_deref(), f.sha256.as_deref()) {
        Ok(d) => d,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let root = resolve_cli_cwd(f.cwd.as_deref(), default_root);
    approve_user_tool(&root, &srv, &tool, &digest, f.as_json, user_override)
}

fn handle_mcp_reset(args: &[String], _default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return 2; };
    if f.project_flag {
        eprintln!("error: untrusted project policy writes are rejected");
        return 2;
    }
    if f.server.is_some() != f.tool.is_some() {
        eprintln!("error: Provide both server and tool_name, or neither to reset all");
        return 2;
    }
    let user_path = match resolve_user_policy_path(user_override) {
        Ok(p) => p,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let _guard = match acquire_sidecar_lock(&user_path, LOCK_TIMEOUT) {
        Ok(g) => g,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let mut cleared: Vec<String> = Vec::new();
    if user_path.is_file() {
        let mut doc = match read_user_doc_strict(&user_path) {
            Ok(d) => d,
            Err(e) => { eprintln!("error: {}", e); return 2; }
        };
        if let Some(map) = doc.get_mut("approved_tools").and_then(|v| v.as_object_mut()) {
            if let (Some(srv), Some(tl)) = (f.server.as_deref(), f.tool.as_deref()) {
                let k = tool_key(srv, tl);
                if map.remove(&k).is_some() {
                    cleared.push(k);
                }
            } else {
                cleared = map.keys().cloned().collect();
                cleared.sort();
                map.clear();
            }
        }
        if let Err(e) = write_user_doc_locked(&user_path, &doc) {
            eprintln!("error: {}", e);
            return 2;
        }
    }
    let path_str = user_path.to_string_lossy().into_owned();
    let payload = serde_json::json!({ "ok": true, "cleared": cleared, "count": cleared.len(), "policy_path": path_str });
    emit_mcp_json_or_text(&payload, f.as_json, &format!("reset cleared={}", cleared.len()));
    mcp_log(&format!("reset cleared={}", cleared.len()));
    0
}

fn presets_json_map() -> Map<String, Value> {
    let mut map = Map::new();
    for &(name, servers, desc) in MCP_PRESETS {
        let arr: Vec<Value> = servers.iter().map(|s| Value::String((*s).to_string())).collect();
        map.insert(name.into(), serde_json::json!({ "servers": arr, "description": desc }));
    }
    map
}

fn handle_mcp_preset_list(as_json: bool) -> i32 {
    let presets = presets_json_map();
    let lines: Vec<String> = MCP_PRESETS.iter().map(|(n, s, d)| format!("{}: {} - {}", n, s.join(", "), d)).collect();
    let payload = serde_json::json!({ "ok": true, "count": presets.len(), "presets": presets });
    emit_mcp_json_or_text(&payload, as_json, &lines.join("\n"));
    mcp_log(&format!("preset list count={}", MCP_PRESETS.len()));
    0
}

fn handle_mcp_apply_preset(args: &[String], user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return 2; };
    if f.project_flag {
        eprintln!("error: untrusted project policy writes are rejected; approvals are stored only in user-level policy");
        return 2;
    }
    let Some(raw_name) = f.pos.first().map(String::as_str) else {
        eprintln!("error: preset apply requires <name>");
        return 2;
    };
    let key = raw_name.trim().to_ascii_lowercase();
    let Some(&(_, servers, _)) = MCP_PRESETS.iter().find(|(n, _, _)| *n == key) else {
        let avail: Vec<&str> = MCP_PRESETS.iter().map(|(n, _, _)| *n).collect();
        eprintln!("error: Unknown MCP preset {:?}; available: {}", raw_name, avail.join(", "));
        return 2;
    };
    let user_path = match resolve_user_policy_path(user_override) {
        Ok(p) => p,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let _guard = match acquire_sidecar_lock(&user_path, LOCK_TIMEOUT) {
        Ok(g) => g,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let mut doc = match read_user_doc_strict(&user_path) {
        Ok(d) => d,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let existing = json_str_vec(&Value::Object(doc.clone()), "trusted_servers");
    let (after, added) = append_unique_ci(&existing, servers);
    doc.entry("schema_version").or_insert_with(|| Value::from(1));
    doc.insert("trusted_servers".into(), Value::Array(after.iter().cloned().map(Value::String).collect()));
    if let Err(e) = write_user_doc_locked(&user_path, &doc) {
        eprintln!("error: {}", e);
        return 2;
    }
    let path_str = user_path.to_string_lossy().into_owned();
    let payload = serde_json::json!({
        "ok": true, "preset": key, "servers": servers, "added": added,
        "trusted_servers": after, "policy_path": path_str
    });
    let summary = format!("preset {} applied servers={} added={}", key, servers.join(","), added.len());
    emit_mcp_json_or_text(&payload, f.as_json, &summary);
    mcp_log(&format!("preset applied={}", key));
    0
}

fn handle_mcp_preset(args: &[String], user_override: Option<&Path>) -> i32 {
    let Some(action) = args.first().map(String::as_str) else {
        return DELEGATE_EXIT;
    };
    match action {
        "list" => {
            let Ok(f) = parse_mcp_flags(&args[1..]) else { return 2; };
            handle_mcp_preset_list(f.as_json)
        }
        "apply" => handle_mcp_apply_preset(&args[1..], user_override),
        _ => DELEGATE_EXIT,
    }
}

fn handle_mcp_policy_status(args: &[String], default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return 2; };
    let cli_profile = match parse_profile_flag(f.profile.as_deref()) {
        Ok(p) => p,
        Err(e) => { eprintln!("error: {}", e); return 2; }
    };
    let root = resolve_cli_cwd(f.cwd.as_deref(), default_root);
    let enabled = v2_policy::is_mcp_quarantine_enabled_v2(&root);
    let prof = match v2_policy::EnforcementProfile::resolve(cli_profile, &root) {
        v2_policy::EnforcementProfile::Guided => "guided",
        v2_policy::EnforcementProfile::Strict => "strict",
    };
    let user_path = resolve_user_policy_path(user_override).unwrap_or_else(|_| PathBuf::from("~/.tdq/mcp-policy.json"));
    let (user_servers, _) = read_user_policy_lenient(Some(&user_path));
    let effective: Vec<String> = effective_trusted_set(&load_baseline_policy(), &user_servers).into_iter().collect();
    let payload = serde_json::json!({
        "ok": true, "quarantine_enabled": enabled, "enforcement_profile": prof,
        "user_policy_path": user_path.to_string_lossy(),
        "user_trusted_servers": user_servers, "effective_trusted_servers": effective
    });
    let py_bool = if enabled { "True" } else { "False" };
    let trusted_csv = if user_servers.is_empty() { "none".to_string() } else { user_servers.join(",") };
    emit_mcp_json_or_text(&payload, f.as_json, &format!("profile={} quarantine={} user_trusted={}", prof, py_bool, trusted_csv));
    0
}

fn handle_mcp_list(args: &[String], _default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Ok(f) = parse_mcp_flags(args) else { return 2; };
    let user_path = resolve_user_policy_path(user_override).unwrap_or_else(|_| PathBuf::from("~/.tdq/mcp-policy.json"));
    let (user_servers, user_approved) = read_user_policy_lenient(Some(&user_path));
    let effective: Vec<String> = effective_trusted_set(&load_baseline_policy(), &user_servers).into_iter().collect();
    let presets = presets_json_map();
    let payload = serde_json::json!({
        "ok": true, "user_policy_path": user_path.to_string_lossy(),
        "trusted_servers": user_servers, "approved_tools": user_approved,
        "effective_trusted_servers": effective, "presets": presets, "count": presets.len()
    });
    let summary = format!(
        "trusted={} approved_tools={} presets={}",
        if effective.is_empty() { "none".to_string() } else { effective.join(",") },
        user_approved.len(),
        presets.len()
    );
    emit_mcp_json_or_text(&payload, f.as_json, &summary);
    0
}

fn run_mcp_policy_with_user(args: &[String], default_root: &Path, user_override: Option<&Path>) -> i32 {
    let Some(subcmd) = args.first().map(String::as_str) else {
        return DELEGATE_EXIT;
    };
    let rest = &args[1..];
    match subcmd {
        "check" => handle_mcp_check(rest, default_root, user_override),
        "approve" => handle_mcp_approve(rest, default_root, user_override),
        "reset" => handle_mcp_reset(rest, default_root, user_override),
        "preset" => handle_mcp_preset(rest, user_override),
        "apply" => handle_mcp_apply_preset(rest, user_override),
        "policy" | "status" => handle_mcp_policy_status(rest, default_root, user_override),
        "list" => handle_mcp_list(rest, default_root, user_override),
        _ => DELEGATE_EXIT,
    }
}

/// Execute `tdq mcp <check|list|approve|reset|preset|apply|policy|status> ...`.
pub fn run_mcp_policy(args: &[String], default_root: &Path) -> i32 {
    run_mcp_policy_with_user(args, default_root, None)
}

/// Fold Vietnamese Unicode characters (NFC precomposed and NFD combining marks) to ASCII.
pub fn fold_vietnamese_ascii(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for ch in text.chars() {
        if matches!(ch, '\u{0300}'..='\u{036F}' | '\u{1AB0}'..='\u{1AFF}' | '\u{1DC0}'..='\u{1DFF}' | '\u{20D0}'..='\u{20FF}' | '\u{FE20}'..='\u{FE2F}') {
            continue;
        }
        let mapped = match ch {
            'à' | 'á' | 'ả' | 'ã' | 'ạ' | 'ă' | 'ằ' | 'ắ' | 'ẳ' | 'ẵ' | 'ặ' | 'â' | 'ầ' | 'ấ' | 'ẩ' | 'ẫ' | 'ậ' => 'a',
            'À' | 'Á' | 'Ả' | 'Ã' | 'Ạ' | 'Ă' | 'Ằ' | 'Ắ' | 'Ẳ' | 'Ẵ' | 'Ặ' | 'Â' | 'Ầ' | 'Ấ' | 'Ẩ' | 'Ẫ' | 'Ậ' => 'A',
            'đ' => 'd',
            'Đ' => 'D',
            'è' | 'é' | 'ẻ' | 'ẽ' | 'ẹ' | 'ê' | 'ề' | 'ế' | 'ể' | 'ễ' | 'ệ' => 'e',
            'È' | 'É' | 'Ẻ' | 'Ẽ' | 'Ẹ' | 'Ê' | 'Ề' | 'Ế' | 'Ể' | 'Ễ' | 'Ệ' => 'E',
            'ì' | 'í' | 'ỉ' | 'ĩ' | 'ị' => 'i',
            'Ì' | 'Í' | 'Ỉ' | 'Ĩ' | 'Ị' => 'I',
            'ò' | 'ó' | 'ỏ' | 'õ' | 'ọ' | 'ô' | 'ồ' | 'ố' | 'ổ' | 'ỗ' | 'ộ' | 'ơ' | 'ờ' | 'ớ' | 'ở' | 'ỡ' | 'ợ' => 'o',
            'Ò' | 'Ó' | 'Ỏ' | 'Õ' | 'Ọ' | 'Ô' | 'Ồ' | 'Ố' | 'Ổ' | 'Ỗ' | 'Ộ' | 'Ơ' | 'Ờ' | 'Ớ' | 'Ở' | 'Ỡ' | 'Ợ' => 'O',
            'ù' | 'ú' | 'ủ' | 'ũ' | 'ụ' | 'ư' | 'ừ' | 'ứ' | 'ử' | 'ữ' | 'ự' => 'u',
            'Ù' | 'Ú' | 'Ủ' | 'Ũ' | 'Ụ' | 'Ư' | 'Ừ' | 'Ứ' | 'Ử' | 'Ữ' | 'Ự' => 'U',
            'ỳ' | 'ý' | 'ỷ' | 'ỹ' | 'ỵ' => 'y',
            'Ỳ' | 'Ý' | 'Ỷ' | 'Ỹ' | 'Ỵ' => 'Y',
            other => other,
        };
        out.push(mapped);
    }
    out
}

const STOP_WORDS: &[&str] = &[
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "how",
    "i", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "what",
    "when", "where", "which", "who", "will", "with", "you", "your", "this", "these",
    "those", "do", "does", "can", "could", "should", "would", "if", "then", "than",
    "there", "here", "s", "bi", "boi", "ca", "cac", "cai", "cho", "chua", "chuc", "co",
    "con", "cua", "cung", "da", "dang", "de", "den", "di", "do", "doi", "duoc", "dung",
    "gi", "gia", "giup", "hay", "hoac", "khi", "khong", "la", "lai", "lam", "len", "luc",
    "ma", "moi", "mot", "muon", "nao", "nay", "nen", "ngay", "nhu", "nhung", "no",
    "o", "phai", "qua", "ra", "rang", "rat", "roi", "sau", "se", "so", "ta", "thi",
    "tren", "tu", "tuy", "va", "vao", "ve", "vi", "voi", "vua", "xong", "y", "toi",
    "ban", "minh", "chung", "ho", "nhieu", "it", "hon", "nua", "lan", "cach", "kieu", "duoi",
];

fn tokenize_ascii_routing(text: &str) -> Vec<String> {
    let folded = fold_vietnamese_ascii(text);
    let mut spaced = String::with_capacity(folded.len() + 8);
    let chars: Vec<char> = folded.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        if let Some(p) = i.checked_sub(1).map(|k| chars[k]) {
            let next = chars.get(i + 1).copied();
            if ((p.is_ascii_lowercase() || p.is_ascii_digit()) && c.is_ascii_uppercase())
                || (p.is_ascii_uppercase() && c.is_ascii_uppercase() && next.is_some_and(|n| n.is_ascii_lowercase()))
            {
                spaced.push(' ');
            }
        }
        spaced.push(c.to_ascii_lowercase());
    }
    let mut toks = Vec::new();
    let mut cur = String::new();
    for b in spaced.bytes() {
        if b.is_ascii_lowercase() || b.is_ascii_digit() {
            cur.push(b as char);
        } else if !cur.is_empty() {
            toks.push(std::mem::take(&mut cur));
        }
    }
    if !cur.is_empty() { toks.push(cur); }
    toks
}

fn load_all_domain_packs(root: &Path) -> HashMap<String, Map<String, Value>> {
    let mut packs = HashMap::new();
    for raw in EMBEDDED_DOMAIN_PACKS {
        if let Ok(v) = serde_json::from_str::<Value>(raw) {
            merge_domain_pack_obj(&mut packs, &v);
        }
    }
    merge_domain_pack_dir(&root.join("scripts").join("defaults").join("domains"), &mut packs);
    merge_domain_pack_dir(&root.join("docs").join("tdq").join("domains"), &mut packs);
    packs
}

fn score_domain_pack(pack: &Map<String, Value>, padded: &str, raw_set: &HashSet<String>, filtered: &HashSet<String>) -> i32 {
    let mut phrases: Vec<Vec<String>> = Vec::new();
    let mut singles: HashSet<String> = HashSet::new();
    for field in ["keywords_en", "keywords_vi_ascii"] {
        if let Some(arr) = pack.get(field).and_then(|v| v.as_array()) {
            for kw in arr.iter().filter_map(|v| v.as_str()) {
                let words = tokenize_ascii_routing(kw);
                if words.len() > 1 && !phrases.contains(&words) {
                    phrases.push(words);
                } else if words.len() == 1 {
                    singles.insert(words[0].clone());
                }
            }
        }
    }
    let (mut score, mut matched_pt, mut unmatched_pt) = (0, HashSet::new(), HashSet::new());
    for pw in &phrases {
        let target = if padded.contains(&format!(" {} ", pw.join(" "))) { score += 2; &mut matched_pt } else { &mut unmatched_pt };
        for w in pw { target.insert(w.clone()); }
    }
    score += singles.iter().filter(|t| raw_set.contains(*t)).count() as i32;
    score += unmatched_pt.iter().filter(|t| !singles.contains(*t) && !matched_pt.contains(*t) && filtered.contains(*t)).count() as i32;
    score
}

fn domain_router_enabled(root: &Path) -> bool {
    if let Ok(raw) = std::env::var("TDQ_DOMAIN_ROUTER_ENABLED") {
        let low = raw.trim().to_ascii_lowercase();
        if matches!(low.as_str(), "1" | "true" | "yes" | "on") { return true; }
        if matches!(low.as_str(), "0" | "false" | "no" | "off") { return false; }
    }
    if let Some(b) = read_json_object(&root.join("docs").join("tdq").join("config.json"))
        .ok().flatten().and_then(|v| read_p1_flag_from_json(&v, "domain_router_enabled"))
    {
        return b;
    }
    v2_policy::read_plugin_config_json(root)
        .and_then(|v| read_p1_flag_from_json(&v, "domain_router_enabled"))
        .unwrap_or(true)
}

fn select_domain_route(
    packs: &HashMap<String, Map<String, Value>>,
    prompt: &str,
    explicit: Option<&str>,
    enabled: bool,
) -> (String, String, BTreeMap<String, i32>) {
    if !enabled {
        return ("code-build".into(), "router_disabled".into(), BTreeMap::new());
    }
    if let Some(exp) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
        return if packs.contains_key(exp) {
            (exp.to_string(), "explicit".into(), BTreeMap::new())
        } else {
            ("code-build".into(), "unknown_explicit_fallback".into(), BTreeMap::new())
        };
    }
    let raw_tokens = tokenize_ascii_routing(prompt);
    if raw_tokens.is_empty() {
        return ("code-build".into(), "empty_prompt_fallback".into(), BTreeMap::new());
    }
    let padded = format!(" {} ", raw_tokens.join(" "));
    let raw_set: HashSet<String> = raw_tokens.iter().cloned().collect();
    let filtered: HashSet<String> = raw_tokens.iter().filter(|t| !STOP_WORDS.contains(&t.as_str())).cloned().collect();
    let scores: BTreeMap<String, i32> = packs.iter().map(|(id, p)| (id.clone(), score_domain_pack(p, &padded, &raw_set, &filtered))).collect();
    let top = scores.values().copied().max().unwrap_or(0);
    if top <= 0 {
        return ("code-build".into(), "no_keyword_match_fallback".into(), scores);
    }
    let leaders: Vec<&String> = scores.iter().filter(|(_, &v)| v == top).map(|(k, _)| k).collect();
    if leaders.len() == 1 {
        return (leaders[0].clone(), format!("keyword_score={}", top), scores);
    }
    let prio = |id: &str| packs.get(id).and_then(|p| p.get("priority")).and_then(|v| v.as_i64()).unwrap_or(0);
    let max_p = leaders.iter().map(|id| prio(id)).max().unwrap_or(0);
    let p_leaders: Vec<&String> = leaders.iter().copied().filter(|id| prio(id) == max_p).collect();
    if p_leaders.len() == 1 {
        (p_leaders[0].clone(), "priority_tie_break".into(), scores)
    } else {
        ("code-build".into(), "ambiguous_tie_fallback".into(), scores)
    }
}

/// Execute `domains route ...` with full Vietnamese Unicode accent-folding.
pub fn run_domains_route(args: &[String], default_root: &Path) -> i32 {
    if args.first().map(String::as_str) != Some("route") {
        return DELEGATE_EXIT;
    }
    let mut parser = lexopt::Parser::from_args(&args[1..]);
    let (mut prompt_val, mut cwd_arg, mut explicit, mut as_json) = (None, None, None, false);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("prompt") => { let Ok(v) = read_lexopt_val(&mut parser) else { return DELEGATE_EXIT; }; prompt_val = Some(v); }
            lexopt::Arg::Long("cwd") => { let Ok(v) = read_lexopt_val(&mut parser) else { return DELEGATE_EXIT; }; cwd_arg = Some(v); }
            lexopt::Arg::Long("explicit") => { let Ok(v) = read_lexopt_val(&mut parser) else { return DELEGATE_EXIT; }; explicit = Some(v); }
            lexopt::Arg::Long("json") => as_json = true,
            lexopt::Arg::Value(v) if prompt_val.is_none() => prompt_val = Some(v.to_string_lossy().into_owned()),
            _ => return DELEGATE_EXIT,
        }
    }
    if prompt_val.is_none() && explicit.is_none() {
        eprintln!("error: route requires --prompt <text>, positional prompt, or --explicit");
        return 2;
    }
    let root = resolve_cli_cwd(cwd_arg.as_deref(), default_root);
    let packs = load_all_domain_packs(&root);
    let enabled = domain_router_enabled(&root);
    let (selected_id, reason, scores) = select_domain_route(&packs, prompt_val.as_deref().unwrap_or(""), explicit.as_deref(), enabled);
    let Some(pack) = packs.get(&selected_id) else { return DELEGATE_EXIT; };
    cli_log("domains-route", &format!("domain={} reason={}", selected_id, reason));
    if as_json {
        let mut obj = pack.clone();
        obj.insert("route_reason".into(), Value::String(reason));
        obj.insert("router_enabled".into(), Value::Bool(enabled));
        obj.insert("scores".into(), serde_json::json!(scores));
        println!("{}", serde_json::to_string_pretty(&Value::Object(obj)).unwrap_or_default());
    } else {
        let wk = pack.get("default_work_kind").and_then(|v| v.as_str()).unwrap_or("build");
        println!("{} (work_kind={}, reason={})", selected_id, wk, reason);
    }
    0
}

fn is_vietnamese_char(ch: char) -> bool {
    const VI_CHARS: &str = "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ";
    VI_CHARS.contains(ch)
}

fn allowed_md_fence_lines(lines: &[&str]) -> HashSet<usize> {
    let (mut allowed, mut marked, mut open_len, mut exempt) = (HashSet::new(), false, 0usize, false);
    for (idx, line) in lines.iter().enumerate() {
        let n = idx + 1;
        let trimmed = line.trim();
        let tick_len = trimmed.bytes().take_while(|&b| b == b'`').count();
        if open_len == 0 && tick_len >= 3 {
            open_len = tick_len;
            exempt = marked;
            if exempt { allowed.insert(n); }
            marked = false;
            continue;
        }
        if open_len > 0 {
            if tick_len >= open_len && trimmed[tick_len..].trim().is_empty() {
                open_len = 0;
                exempt = false;
                marked = false;
                continue;
            }
            if exempt { allowed.insert(n); }
            continue;
        }
        if trimmed.starts_with("<!--") && trimmed.contains("i18n-allow") { marked = true; }
        else if !trimmed.is_empty() { marked = false; }
    }
    allowed
}

fn collect_i18n_files(paths: &[String]) -> Vec<PathBuf> {
    let mut files: Vec<PathBuf> = Vec::new();
    let skip_dirs = [".git", "__pycache__", ".venv", "node_modules", "portable_claude", "portable_codex"];
    for root in paths {
        let mut wb = WalkBuilder::new(root);
        wb.hidden(false).git_ignore(false).git_global(false).git_exclude(false);
        wb.filter_entry(move |ent| {
            !ent.file_type().is_some_and(|ft| ft.is_dir())
                || !skip_dirs.contains(&ent.file_name().to_str().unwrap_or(""))
        });
        for dent in wb.build().flatten() {
            let p = dent.path();
            if p.is_file() && matches!(p.extension().and_then(|s| s.to_str()), Some("py" | "md" | "json" | "txt")) {
                files.push(p.to_path_buf());
            }
        }
    }
    files.sort();
    files.dedup();
    files
}

fn scan_file_i18n(path: &Path, findings: &mut Vec<(String, usize, String)>) -> Result<(), i32> {
    let Ok(raw_bytes) = fs::read(path) else { return Ok(()); };
    if raw_bytes.iter().all(|&b| b < 128) {
        return Ok(());
    }
    let text = String::from_utf8_lossy(&raw_bytes);
    let lines: Vec<&str> = text.lines().collect();
    let is_md = path.extension().and_then(|s| s.to_str()) == Some("md");
    let is_py = path.extension().and_then(|s| s.to_str()) == Some("py");
    let fenced = if is_md { allowed_md_fence_lines(&lines) } else { HashSet::new() };
    for (idx, line) in lines.iter().enumerate() {
        let ln = idx + 1;
        if line.contains("i18n-allow") || fenced.contains(&ln) {
            continue;
        }
        let b = line.as_bytes();
        let has_vn_lead = memchr(b'\xc3', b).is_some() || memchr(b'\xc4', b).is_some()
            || memchr(b'\xc5', b).is_some() || memchr(b'\xe1', b).is_some();
        if has_vn_lead && line.chars().any(is_vietnamese_char) {
            if is_py {
                cli_log("i18n-check", "python finding needs tokenizer -> delegate 20");
                return Err(DELEGATE_EXIT);
            }
            findings.push((path.to_string_lossy().into_owned(), ln, line.trim().to_string()));
        }
    }
    Ok(())
}

/// Execute `i18n-check [--json] <path>...` using `ignore` + fast ASCII byte check.
pub fn run_i18n_check(args: &[String], _default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut as_json, mut paths) = (false, Vec::new());
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("json") => as_json = true,
            lexopt::Arg::Long("kind") => return DELEGATE_EXIT,
            lexopt::Arg::Value(v) => paths.push(v.to_string_lossy().into_owned()),
            _ => return DELEGATE_EXIT,
        }
    }
    if paths.is_empty() { return 2; }
    for p in &paths {
        if !Path::new(p).exists() { eprintln!("not found: {}", p); return 2; }
    }
    let files = collect_i18n_files(&paths);
    let mut findings: Vec<(String, usize, String)> = Vec::new();
    for path in &files {
        if let Err(rc) = scan_file_i18n(path, &mut findings) { return rc; }
    }
    if as_json {
        let jf: Vec<Value> = findings.iter().map(|(f, l, t)| serde_json::json!({ "file": f, "line": l, "kind": "body", "text": t })).collect();
        println!("{}", serde_json::to_string_pretty(&serde_json::json!({ "scanned": files.len(), "findings": jf })).unwrap_or_default());
    } else {
        for (f, l, t) in &findings { println!("{}:{}: [body] {}", f, l, t); }
        println!("{} Vietnamese line(s) in {} file(s)", findings.len(), files.len());
    }
    if findings.is_empty() { 0 } else { 1 }
}

fn collect_rule_md_files(root: &Path) -> Vec<String> {
    let mut md_files = Vec::new();
    let skills_dir = root.join("skills");
    if !skills_dir.is_dir() { return md_files; }
    let mut wb = WalkBuilder::new(&skills_dir);
    wb.hidden(false).git_ignore(false).git_global(false).git_exclude(false);
    for dent in wb.build().flatten() {
        let p = dent.path();
        if p.is_file() && p.extension().and_then(|s| s.to_str()) == Some("md") {
            if let Ok(rel) = p.strip_prefix(root) {
                let posix = rel.to_string_lossy().replace('\\', "/");
                let parts: Vec<&str> = posix.split('/').collect();
                if parts.len() >= 4 && parts[0] == "skills" && parts[2] == "references" {
                    md_files.push(posix);
                }
            }
        }
    }
    md_files.sort();
    md_files
}

fn resolve_budget_lock_path(root: &Path) -> Option<PathBuf> {
    let primary = root.join("docs").join("tdq").join("token-budget.json");
    if primary.is_file() { return Some(primary); }
    let bundled = root.join("scripts").join("defaults").join("token-budget.json");
    if bundled.is_file() { return Some(bundled); }
    None
}

fn verify_budget_entries(root: &Path, lock_val: &Map<String, Value>, md_files: &[String]) -> Vec<String> {
    let mut errors = Vec::new();
    for rel in md_files {
        let full = root.join(rel.replace('/', std::path::MAIN_SEPARATOR_STR));
        let Some(rec) = lock_val.get(rel).and_then(|v| v.as_object()) else {
            errors.push(format!("{}: no record in the token lock — run `token_budget.py`", rel));
            continue;
        };
        let Ok(raw) = fs::read_to_string(&full) else { continue; };
        let norm = raw.replace("\r\n", "\n");
        let digest = format!("{:x}", Sha256::digest(norm.as_bytes()));
        if rec.get("sha256").and_then(|v| v.as_str()) != Some(digest.as_str()) {
            errors.push(format!("{}: the token measurement is stale (sha256 differs) — run `token_budget.py`", rel));
            continue;
        }
        let tokens = rec.get("token").and_then(|v| v.as_u64()).unwrap_or(0);
        if tokens > TRAN_TOKEN {
            errors.push(format!("{}: {} tokens > the cap of {} — move the CONDITIONAL part to a sibling file, do not squeeze the law", rel, tokens, TRAN_TOKEN));
        }
    }
    errors
}

/// Execute `token-budget --kiem [--goc <dir>]` in pure Rust; delegate generation (`!kiem`) to Python `anthropic_tokenizer`.
pub fn run_token_budget(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut kiem, mut goc_arg) = (false, None);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("kiem") => kiem = true,
            lexopt::Arg::Long("goc") => {
                let Ok(v) = read_lexopt_val(&mut parser) else { return DELEGATE_EXIT; };
                goc_arg = Some(v);
            }
            _ => return DELEGATE_EXIT,
        }
    }
    if !kiem {
        return DELEGATE_EXIT;
    }
    let root = resolve_cli_cwd(goc_arg.as_deref(), default_root);
    let md_files = collect_rule_md_files(&root);
    let Some(lock_path) = resolve_budget_lock_path(&root) else {
        if !md_files.is_empty() {
            let rel_lock = Path::new("docs").join("tdq").join("token-budget.json");
            eprintln!("token_budget.py: missing lockfile ({}) for {} rule file(s) — run `token_budget.py`", rel_lock.display(), md_files.len());
            return 1;
        }
        return 0;
    };
    let lock_val = fs::read_to_string(&lock_path)
        .ok().and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.as_object().cloned()).unwrap_or_default();
    let errors = verify_budget_entries(&root, &lock_val, &md_files);
    for err in &errors { println!("{}", err); }
    cli_log("token-budget", &format!("kiem checked={} findings={}", md_files.len(), errors.len()));
    if errors.is_empty() { 0 } else { 1 }
}

/// Dispatch `tdq mcp <subcmd> ...`.
pub fn run_mcp_cmd(args: &[String], default_root: &Path) -> i32 {
    run_mcp_policy(args, default_root)
}

/// Dispatch `tdq budget ...`.
pub fn run_budget_cmd(args: &[String], default_root: &Path) -> i32 {
    run_token_budget(args, default_root)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_scanners_mcp_domains_i18n_and_token_budget() {
        let tmp = std::env::temp_dir().join(format!("tdq_cli_scan_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("skills").join("tdq-demo").join("references")).unwrap();
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        let iso_user = tmp.join("isolated-user.json");

        assert_eq!(run_mcp_policy_with_user(&["check".into(), "tdq-workflow-agy_lsp".into(), "find_symbol".into(), "--json".into()], &tmp, Some(&iso_user)), 0);
        assert_eq!(run_domains_route(&["route".into(), "fix react bug".into(), "--json".into()], &tmp), 0);

        let clean_py = tmp.join("clean.py");
        fs::write(&clean_py, "def ok():\n    return 1\n").unwrap();
        assert_eq!(run_i18n_check(&[clean_py.to_string_lossy().into_owned()], &tmp), 0);
        let nested_md = tmp.join("nested.md");
        fs::write(
            &nested_md,
            "<!-- i18n-allow -->\n````markdown\n# Mục tiêu\n```mermaid\nA-->B\n```\nPhần sau\n````\n",
        )
        .unwrap();
        assert_eq!(run_i18n_check(&[nested_md.to_string_lossy().into_owned()], &tmp), 0);
        assert_eq!(run_token_budget(&["--kiem".into(), "--goc".into(), tmp.to_string_lossy().into_owned()], &tmp), 0);

        // Security check: <srv>_get_* must NOT falsely strip <srv>_ into read (tier=write -> 0 guided, 1 strict)
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "untrusted_get_secret".into()], &tmp, Some(&iso_user)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "untrusted_get_secret".into(), "--profile".into(), "strict".into()], &tmp, Some(&iso_user)), 1);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "delete_secret".into()], &tmp, Some(&iso_user)), 1);
        assert_eq!(
            run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "get_item".into(), "--schema-json".into(), "{bad".into()], &tmp, Some(&iso_user)),
            DELEGATE_EXIT
        );
        fs::write(tmp.join("docs").join("tdq").join("mcp-policy.json"), r#"{"mode":"strict"}"#).unwrap();
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "tdq-workflow-agy_lsp".into(), "find_symbol".into()], &tmp, Some(&iso_user)), 1);
        fs::write(tmp.join("docs").join("tdq").join("mcp-policy.json"), "{corrupt").unwrap();
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "write_file".into()], &tmp, Some(&iso_user)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "untrusted".into(), "delete_file".into()], &tmp, Some(&iso_user)), 1);

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_fold_vietnamese_ascii_and_accented_routing() {
        assert_eq!(fold_vietnamese_ascii("tối ưu hiệu năng rust"), "toi uu hieu nang rust");
        assert_eq!(fold_vietnamese_ascii("thiết kế giao diện web"), "thiet ke giao dien web");
        assert_eq!(fold_vietnamese_ascii("Đặng Ánh ĂÂÊÔƠƯÝ"), "Dang Anh AAEOOUY");
        assert_eq!(fold_vietnamese_ascii("a\u{0301} d\u{0309}"), "a d");

        let tmp = std::env::temp_dir().join(format!("tdq_vi_route_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        assert_eq!(run_domains_route(&["route".into(), "tối ưu hiệu năng rust".into(), "--json".into()], &tmp), 0);
        assert_eq!(run_domains_route(&["route".into(), "thiết kế giao diện web".into(), "--json".into()], &tmp), 0);
        let packs = load_all_domain_packs(&tmp);
        let (did, reason, _) = select_domain_route(&packs, "thiết kế giao diện web", None, true);
        assert_eq!(did, "designer");
        assert!(reason.starts_with("keyword_score="));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_mcp_subcommands_user_policy_and_reject_project_write() {
        let tmp = std::env::temp_dir().join(format!("tdq_mcp_subcmds_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();
        let user_pol = tmp.join("user-mcp.json");

        assert_eq!(run_mcp_policy_with_user(&["list".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["policy".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["status".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["preset".into(), "list".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["apply".into(), "figma".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "figma".into(), "delete_frame".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["approve".into(), "--server".into(), "demo_srv".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "demo_srv".into(), "drop_all".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["approve".into(), "db".into(), "drop_table".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "db".into(), "drop_table".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["approve".into(), "db".into(), "drop_table".into(), "--project".into()], &tmp, Some(&user_pol)), 2);
        assert!(!tmp.join("docs").join("tdq").join("mcp-policy.json").exists());
        assert_eq!(run_mcp_policy_with_user(&["reset".into(), "--json".into()], &tmp, Some(&user_pol)), 0);
        assert_eq!(run_mcp_policy_with_user(&["check".into(), "db".into(), "drop_table".into()], &tmp, Some(&user_pol)), 1);

        let _ = fs::remove_dir_all(&tmp);
    }
}
