//! Legacy/v1 MCP policy merge and quarantine evaluation.

use crate::protocol::NormalizedToolCall;
use crate::storage::now_iso_utc;
use crate::RouteOutcome;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::path::Path;

use super::guards::{deny_with_block, read_json_object, read_p0_bool, read_p0_mcp_mode};
use super::tdq_log_enabled;

pub(crate) static EMBEDDED_MCP_POLICY_JSON: &str =
    include_str!("../../../../../../scripts/defaults/mcp-policy.default.json");


pub(super) const DESTRUCTIVE_VERBS: &[&str] = &[
    "delete", "remove", "drop", "destroy", "purge", "truncate", "wipe", "exec", "execute", "run",
    "push", "deploy", "reset",
];


pub(super) fn embedded_mcp_baseline() -> Value {
    serde_json::from_str::<Value>(EMBEDDED_MCP_POLICY_JSON)
        .unwrap_or_else(|_| Value::Object(Default::default()))
}

pub(super) fn load_mcp_baseline(_workspace_root: &Path) -> Value {
    embedded_mcp_baseline()
}

fn append_unique_json_strings(existing: &[Value], additions: &[Value]) -> Result<Vec<Value>, ()> {
    let mut out = existing.to_vec();
    let mut seen: std::collections::HashSet<String> = out
        .iter()
        .filter_map(|v| v.as_str().map(str::trim))
        .filter(|s| !s.is_empty())
        .map(str::to_ascii_lowercase)
        .collect();
    for item in additions {
        let Some(raw) = item.as_str() else {
            return Err(());
        };
        let cleaned = raw.trim();
        let norm = cleaned.to_ascii_lowercase();
        if norm.is_empty() || !seen.insert(norm) {
            continue;
        }
        out.push(Value::String(cleaned.to_string()));
    }
    Ok(out)
}

fn merge_append_overrides(
    merged: &mut serde_json::Map<String, Value>,
    ov: &serde_json::Map<String, Value>,
) -> Result<(), ()> {
    for (append_key, target_key) in [
        ("append_trusted_servers", "trusted_servers"),
        ("append_read_prefixes", "read_prefixes"),
        ("append_write_prefixes", "write_prefixes"),
    ] {
        let Some(raw_v) = ov.get(append_key) else {
            continue;
        };
        let Some(additions) = raw_v.as_array() else {
            return Err(());
        };
        let existing = merged
            .get(target_key)
            .and_then(|v| v.as_array())
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        let combined = append_unique_json_strings(existing, additions)?;
        merged.insert(target_key.to_string(), Value::Array(combined));
    }
    Ok(())
}

pub(super) fn merge_policy_override(baseline: &Value, override_val: &Value) -> Result<Value, ()> {
    let mut merged = baseline.as_object().cloned().unwrap_or_default();
    let Some(ov) = override_val.as_object() else {
        return Err(());
    };
    if let Some(mode_v) = ov.get("mode") {
        let Some(mode_s) = mode_v.as_str().map(str::trim).filter(|s| !s.is_empty()) else {
            return Err(());
        };
        merged.insert("mode".to_string(), Value::String(mode_s.to_ascii_lowercase()));
    }
    for key in ["trusted_servers", "read_prefixes", "write_prefixes"] {
        if let Some(v) = ov.get(key) {
            if !v.is_array() {
                return Err(());
            }
            merged.insert(key.to_string(), v.clone());
        }
    }
    merge_append_overrides(&mut merged, ov)?;
    if let Some(app_v) = ov.get("approved_tools") {
        let Some(app_obj) = app_v.as_object() else {
            return Err(());
        };
        let mut base_app = merged
            .get("approved_tools")
            .and_then(|v| v.as_object())
            .cloned()
            .unwrap_or_default();
        for (k, v) in app_obj {
            base_app.insert(k.clone(), v.clone());
        }
        merged.insert("approved_tools".to_string(), Value::Object(base_app));
    }
    Ok(Value::Object(merged))
}

pub(super) fn load_mcp_policy_merged(workspace_root: &Path) -> (Value, bool) {
    let baseline = load_mcp_baseline(workspace_root);
    let proj_path = workspace_root.join("docs").join("tdq").join("mcp-policy.json");
    match read_json_object(&proj_path) {
        Ok(None) => (baseline, false),
        Ok(Some(ov)) => match merge_policy_override(&baseline, &ov) {
            Ok(merged) => (merged, false),
            Err(()) => (baseline, true),
        },
        Err(()) => (baseline, true),
    }
}

fn strip_claude_plugin_server_prefix<'a>(raw_srv: &'a str, policy: &Value) -> &'a str {
    let Some(after_plugin) = raw_srv.strip_prefix("plugin_") else {
        return raw_srv;
    };
    let mut trusted = json_lower_list(policy, "trusted_servers");
    let raw_low = raw_srv.to_ascii_lowercase();
    if trusted.iter().any(|s| s == &raw_low) {
        return raw_srv;
    }
    for base in ["lsp", "chrome-devtools", "tavily-primary", "tdq-lsp", "context7", "playwright", "graphify"] {
        if !trusted.iter().any(|t| t == base) {
            trusted.push(base.to_string());
        }
    }
    trusted.sort_by_key(|s| std::cmp::Reverse(s.len()));
    let after_low = after_plugin.to_ascii_lowercase();
    for srv in &trusted {
        let suffix = format!("_{}", srv);
        if after_low.ends_with(&suffix) {
            let cut = after_plugin.len() - srv.len();
            if after_plugin.is_char_boundary(cut) {
                return &after_plugin[cut..];
            }
        }
    }
    if let Some((_, server_part)) = after_plugin.split_once('_') {
        if !server_part.is_empty() {
            return server_part;
        }
    }
    raw_srv
}

pub(super) fn extract_mcp_server_and_tool(norm: &NormalizedToolCall, policy: &Value) -> (String, String) {
    let srv_raw = norm
        .server_name
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty() && *s != "_");
    if let Some(srv) = srv_raw {
        return (strip_claude_plugin_server_prefix(srv, policy).to_string(), norm.tool_name.clone());
    }
    if let Some(rest) = norm.tool_name.strip_prefix("mcp__") {
        if let Some((srv, tool)) = rest.split_once("__") {
            return (strip_claude_plugin_server_prefix(srv, policy).to_string(), tool.to_string());
        }
    }
    if let Some(rest) = norm.tool_name.strip_prefix("mcp_") {
        if let Some((srv, tool)) = rest.split_once("__") {
            return (srv.to_string(), tool.to_string());
        }
        let mut trusted = json_lower_list(policy, "trusted_servers");
        trusted.sort_by_key(|s| std::cmp::Reverse(s.len()));
        let rest_low = rest.to_ascii_lowercase();
        for srv in trusted {
            let prefix_low = format!("{}_", srv);
            if rest_low.starts_with(&prefix_low)
                && rest.len() > prefix_low.len()
                && rest.is_char_boundary(srv.len())
                && rest.is_char_boundary(srv.len() + 1)
            {
                return (rest[..srv.len()].to_string(), rest[srv.len() + 1..].to_string());
            }
        }
        if let Some(idx) = rest_low.find("_lsp_") {
            if rest.is_char_boundary(idx)
                && rest.is_char_boundary(idx + 4)
                && rest.is_char_boundary(idx + 5)
                && !rest[..idx].contains('_')
                && idx + 5 < rest.len()
            {
                return (rest[..idx + 4].to_string(), rest[idx + 5..].to_string());
            }
        }
        if let Some((srv, tool)) = rest.split_once('_') {
            return (srv.to_string(), tool.to_string());
        }
    }
    (String::new(), norm.tool_name.clone())
}

pub(super) fn json_lower_list(policy: &Value, key: &str) -> Vec<String> {
    policy
        .get(key)
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str())
                .map(|s| s.trim().to_ascii_lowercase())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

pub(super) fn strip_tool_prefix_lower(srv_lower: &str, tool_lower: &str) -> String {
    if !srv_lower.is_empty() {
        let exact_prefix = format!("mcp__{}__", srv_lower);
        if let Some(rest) = tool_lower.strip_prefix(&exact_prefix) {
            return rest.to_string();
        }
    }
    if let Some(rest) = tool_lower.strip_prefix("mcp__") {
        if let Some((_, tail)) = rest.split_once("__") {
            return tail.to_string();
        }
    }
    tool_lower.strip_prefix("lsp.").unwrap_or(tool_lower).to_string()
}

fn matches_any_prefix(short: &str, prefixes: &[String]) -> bool {
    prefixes
        .iter()
        .any(|p| short == p || short.starts_with(p.as_str()))
}

pub(super) fn is_destructive_short(short: &str) -> bool {
    DESTRUCTIVE_VERBS
        .iter()
        .any(|v| short == *v || short.starts_with(v))
}

pub(super) fn classify_mcp_tier_rust(server: &str, tool_name: &str, policy: &Value) -> &'static str {
    let srv = server.trim().to_ascii_lowercase();
    let short = strip_tool_prefix_lower(&srv, &tool_name.trim().to_ascii_lowercase());
    let write_prefixes = json_lower_list(policy, "write_prefixes");
    if matches_any_prefix(&short, &write_prefixes) {
        return if is_destructive_short(&short) {
            "destructive"
        } else {
            "write"
        };
    }
    if is_destructive_short(&short) {
        return "destructive";
    }
    let trusted = json_lower_list(policy, "trusted_servers");
    let baseline = embedded_mcp_baseline();
    let baseline_trusted = json_lower_list(&baseline, "trusted_servers");
    let is_full_trusted =
        trusted.iter().any(|t| t == &srv) && baseline_trusted.iter().any(|b| b == &srv);
    if is_full_trusted || srv.contains("lsp") {
        return "read";
    }
    let read_prefixes = json_lower_list(policy, "read_prefixes");
    if matches_any_prefix(&short, &read_prefixes) {
        return "read";
    }
    "write"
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

pub(super) fn canonical_schema_sha256(val: Option<&Value>) -> String {
    let empty = Value::Object(Default::default());
    let target = val.unwrap_or(&empty);
    let compact = serde_json::to_string(target).unwrap_or_else(|_| "{}".to_string());
    let ascii = escape_json_ascii(&compact);
    let mut hasher = Sha256::new();
    hasher.update(ascii.as_bytes());
    format!("{:x}", hasher.finalize())
}

pub(super) fn lookup_approved_sha<'a>(
    policy: &'a Value,
    server: &str,
    tool_name: &str,
    raw_tool_name: &str,
) -> Option<&'a str> {
    let approved = policy.get("approved_tools")?.as_object()?;
    let candidates = [
        if server.is_empty() {
            tool_name.to_string()
        } else {
            format!("{}::{}", server, tool_name)
        },
        tool_name.to_string(),
        if server.is_empty() {
            raw_tool_name.to_string()
        } else {
            format!("{}::{}", server, raw_tool_name)
        },
        raw_tool_name.to_string(),
    ];
    for k in candidates {
        if let Some(sha) = approved.get(&k).and_then(|e| e.get("sha256")).and_then(|v| v.as_str()) {
            return Some(sha);
        }
    }
    None
}

pub(super) fn effective_mcp_mode(workspace_root: &Path, policy: &Value) -> String {
    let pol_mode = policy
        .get("mode")
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "balanced".to_string());
    if pol_mode != "balanced" {
        pol_mode
    } else {
        read_p0_mcp_mode(workspace_root)
    }
}

pub(super) fn deny_quarantined_mcp(
    workspace_root: &Path,
    sid: &str,
    server: &str,
    tool_name: &str,
    tier: &str,
    corrupt: bool,
) -> RouteOutcome {
    if corrupt {
        if tdq_log_enabled() {
            eprintln!("[{}] tdq-dispatch: deny READONLY corrupt mcp-policy.json tool={}::{}", now_iso_utc(), server, tool_name);
        }
        return deny_with_block(
            workspace_root,
            sid,
            "READONLY",
            "Project mcp-policy.json is corrupt; write/destructive MCP tool blocked",
        );
    }
    let srv_arg = if server.is_empty() { "_" } else { server };
    let key = if server.is_empty() {
        tool_name.to_string()
    } else {
        format!("{}::{}", server, tool_name)
    };
    if tdq_log_enabled() {
        eprintln!("[{}] tdq-dispatch: deny READONLY quarantined tool={} tier={}", now_iso_utc(), key, tier);
    }
    deny_with_block(
        workspace_root,
        sid,
        "READONLY",
        &format!(
            "MCP tool '{}' requires policy approval or schema hash changed. Run: py -3 scripts/mcp_policy.py approve {} {}",
            key, srv_arg, tool_name
        ),
    )
}

fn is_balanced_trusted_or_read(
    workspace_root: &Path,
    srv_norm: &str,
    tier: &str,
    policy: &Value,
) -> bool {
    if effective_mcp_mode(workspace_root, policy) != "balanced" {
        return false;
    }
    let srv_low = srv_norm.to_ascii_lowercase();
    let trusted = json_lower_list(policy, "trusted_servers");
    let baseline = load_mcp_baseline(workspace_root);
    let baseline_trusted = json_lower_list(&baseline, "trusted_servers");
    let is_full_trusted =
        trusted.iter().any(|t| t == &srv_low) && baseline_trusted.iter().any(|b| b == &srv_low);
    is_full_trusted || srv_low.contains("lsp") || tier == "read"
}

/// Single source of truth for MCP quarantine policy evaluation (hook + `cli mcp-policy`).
pub(crate) fn evaluate_mcp_policy_decision(
    workspace_root: &Path,
    server: &str,
    tool_name: &str,
    raw_tool_name: &str,
    schema_val: Option<&Value>,
) -> (&'static str, &'static str, String, String, bool) {
    let srv_norm = match server.trim() {
        "" | "_" => "",
        other => other,
    };
    let (policy, corrupt) = load_mcp_policy_merged(workspace_root);
    let tier = classify_mcp_tier_rust(srv_norm, tool_name, &policy);
    let sha = canonical_schema_sha256(schema_val);
    if !read_p0_bool(workspace_root, "mcp_quarantine_enabled", true) {
        return ("allow", tier, "mcp_quarantine_disabled".to_string(), sha, corrupt);
    }
    if is_balanced_trusted_or_read(workspace_root, srv_norm, tier, &policy) {
        return ("allow", tier, "balanced_read_or_trusted".to_string(), sha, corrupt);
    }
    if corrupt {
        return (
            "deny",
            tier,
            "Project mcp-policy.json is corrupt; write/destructive MCP tool blocked".to_string(),
            sha,
            true,
        );
    }
    if lookup_approved_sha(&policy, srv_norm, tool_name, raw_tool_name) == Some(sha.as_str()) {
        return ("allow", tier, "approved_sha256_match".to_string(), sha, false);
    }
    let key = if srv_norm.is_empty() { tool_name.to_string() } else { format!("{}::{}", srv_norm, tool_name) };
    ("deny", tier, format!("MCP tool '{}' requires policy approval or schema hash mismatch", key), sha, false)
}

/// Evaluate balanced/strict MCP quarantine policy matching `scripts/mcp_policy.py`.
pub(crate) fn evaluate_non_lsp_mcp_rust(
    workspace_root: &Path,
    norm: &NormalizedToolCall,
    sid: &str,
) -> Option<RouteOutcome> {
    if !read_p0_bool(workspace_root, "mcp_quarantine_enabled", true) {
        return None;
    }
    let (policy, _) = load_mcp_policy_merged(workspace_root);
    let (server, tool_name) = extract_mcp_server_and_tool(norm, &policy);
    let (decision, tier, _reason, _sha, corrupt) = evaluate_mcp_policy_decision(
        workspace_root,
        &server,
        &tool_name,
        &norm.tool_name,
        norm.args.get("_mcp_schema"),
    );
    if decision == "allow" {
        return None;
    }
    Some(deny_quarantined_mcp(workspace_root, sid, &server, &tool_name, tier, corrupt))
}

