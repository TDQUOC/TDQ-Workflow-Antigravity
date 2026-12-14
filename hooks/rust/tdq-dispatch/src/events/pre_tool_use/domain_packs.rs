//! P1 Zero-Downgrade Guard and embedded 12-domain packs.

use crate::storage::{now_iso_utc, TdqState};
use crate::RouteOutcome;
use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};

use super::guards::{deny_with_block, read_json_object};
use super::tdq_log_enabled;

pub(crate) static EMBEDDED_DOMAIN_PACKS: &[&str] = &[
    include_str!("../../../../../../scripts/defaults/domains/code-build.json"),
    include_str!("../../../../../../scripts/defaults/domains/data-analytics.json"),
    include_str!("../../../../../../scripts/defaults/domains/deep-research.json"),
    include_str!("../../../../../../scripts/defaults/domains/designer.json"),
    include_str!("../../../../../../scripts/defaults/domains/security.json"),
    include_str!("../../../../../../scripts/defaults/domains/cto.json"),
    include_str!("../../../../../../scripts/defaults/domains/devops.json"),
    include_str!("../../../../../../scripts/defaults/domains/pm-ba-content.json"),
    include_str!("../../../../../../scripts/defaults/domains/ops-checklist.json"),
    include_str!("../../../../../../scripts/defaults/domains/ai-ml.json"),
    include_str!("../../../../../../scripts/defaults/domains/finance-quant.json"),
    include_str!("../../../../../../scripts/defaults/domains/hardware-iot.json"),
];


pub(super) fn parse_bool_flag(raw: &str) -> Option<bool> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "1" | "true" | "yes" | "on" => Some(true),
        "0" | "false" | "no" | "off" => Some(false),
        _ => None,
    }
}

pub(super) fn parse_json_bool(val: &Value) -> Option<bool> {
    val.as_bool()
        .or_else(|| val.as_str().and_then(parse_bool_flag))
        .or_else(|| {
            val.as_i64().and_then(|n| match n {
                0 => Some(false),
                1 => Some(true),
                _ => None,
            })
        })
}

pub(crate) fn read_p1_flag_from_json(val: &Value, key: &str) -> Option<bool> {
    if let Some(b) = val
        .get("p1")
        .and_then(|p| p.get(key))
        .and_then(parse_json_bool)
    {
        return Some(b);
    }
    val.get(key).and_then(parse_json_bool)
}

pub(super) fn read_p1_zero_downgrade_enabled(workspace_root: &Path) -> bool {
    if let Ok(raw) = std::env::var("TDQ_ZERO_DOWNGRADE_ENABLED") {
        if !raw.trim().is_empty() {
            if let Some(flag) = parse_bool_flag(&raw) {
                return flag;
            }
        }
    }
    for cfg_path in [
        workspace_root.join("docs").join("tdq").join("config.json"),
        workspace_root.join("tdq-config.json"),
    ] {
        if let Ok(Some(val)) = read_json_object(&cfg_path) {
            if let Some(flag) = read_p1_flag_from_json(&val, "zero_downgrade_enabled") {
                return flag;
            }
        }
    }
    true
}

fn is_valid_pack_field(key: &str, v: &Value) -> bool {
    let is_str_list = |x: &Value| x.as_array().is_some_and(|a| a.iter().all(Value::is_string));
    let is_nonempty_str = |x: &Value| x.as_str().is_some_and(|s| !s.trim().is_empty());
    let is_enum = |x: &Value, allowed: &[&str]| {
        x.as_str()
            .map(str::trim)
            .is_some_and(|s| allowed.iter().any(|a| s.eq_ignore_ascii_case(a)))
    };
    match key {
        "schema_version" => v.as_i64().is_some_and(|n| n >= 1),
        "domain_id" | "persona_title" | "mandate" => is_nonempty_str(v),
        "title" => v.is_string(),
        "default_work_kind" => is_enum(v, &["build", "investigate"]),
        "allow_downgrade" | "escalate_on_code_edit" => v.is_boolean(),
        "preferred_lane" => is_enum(v, &["quick", "full"]),
        "default_muc_qc" => is_enum(v, &["lite", "standard", "full", "ultra", "off"]),
        "preferred_skills"
        | "keywords_en"
        | "keywords_vi_ascii"
        | "aliases"
        | "methodology"
        | "diagnostic_probes"
        | "anti_shortcuts" => is_str_list(v),
        "priority" => v.as_i64().is_some(),
        "deliverable_shape" | "qc_profile" | "artifact_exec_policy" => v.is_object(),
        _ => true,
    }
}

fn merge_domain_pack_obj_with_aliases(
    packs: &mut std::collections::HashMap<String, serde_json::Map<String, Value>>,
    val: &Value,
    aliases: Option<&std::collections::HashMap<String, String>>,
) {
    let Some(obj) = val.as_object() else {
        return;
    };
    let Some(raw_did) = obj
        .get("domain_id")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
    else {
        return;
    };
    if !obj.iter().all(|(k, v)| is_valid_pack_field(k, v)) {
        return;
    }
    let did = aliases
        .and_then(|m| m.get(&raw_did.to_ascii_lowercase()))
        .map(String::as_str)
        .unwrap_or(raw_did);
    let entry = packs.entry(did.to_string()).or_default();
    for (k, v) in obj {
        entry.insert(k.clone(), v.clone());
    }
    entry.insert("domain_id".to_string(), Value::String(did.to_string()));
}

pub(crate) fn merge_domain_pack_obj(
    packs: &mut std::collections::HashMap<String, serde_json::Map<String, Value>>,
    val: &Value,
) {
    merge_domain_pack_obj_with_aliases(packs, val, None);
}

fn merge_domain_pack_dir_with_aliases(
    dir: &Path,
    packs: &mut std::collections::HashMap<String, serde_json::Map<String, Value>>,
    aliases: Option<&std::collections::HashMap<String, String>>,
) {
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    let mut paths: Vec<PathBuf> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.extension().and_then(|s| s.to_str()) == Some("json") && p.is_file())
        .collect();
    paths.sort();
    for path in paths {
        if let Ok(Some(val)) = read_json_object(&path) {
            merge_domain_pack_obj_with_aliases(packs, &val, aliases);
        }
    }
}

pub(crate) fn merge_domain_pack_dir(
    dir: &Path,
    packs: &mut std::collections::HashMap<String, serde_json::Map<String, Value>>,
) {
    merge_domain_pack_dir_with_aliases(dir, packs, None);
}

pub(super) fn embedded_domain_packs_cache() -> &'static std::collections::HashMap<String, serde_json::Map<String, Value>> {
    static CACHE: std::sync::OnceLock<std::collections::HashMap<String, serde_json::Map<String, Value>>> =
        std::sync::OnceLock::new();
    CACHE.get_or_init(|| {
        let mut packs = std::collections::HashMap::new();
        for raw in EMBEDDED_DOMAIN_PACKS {
            if let Ok(val) = serde_json::from_str::<Value>(raw) {
                merge_domain_pack_obj(&mut packs, &val);
            }
        }
        packs
    })
}

fn build_domain_alias_map(
    packs: &std::collections::HashMap<String, serde_json::Map<String, Value>>,
) -> std::collections::HashMap<String, String> {
    let mut out = std::collections::HashMap::new();
    let mut keys: Vec<&String> = packs.keys().collect();
    keys.sort();
    for did in keys {
        if let Some(arr) = packs.get(did).and_then(|p| p.get("aliases")).and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(a) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                    let low = a.to_ascii_lowercase();
                    if !packs.contains_key(&low) {
                        out.entry(low).or_insert_with(|| did.clone());
                    }
                }
            }
        }
    }
    if packs.contains_key("deep-research") && !packs.contains_key("research-rca") {
        out.entry("research-rca".to_string()).or_insert_with(|| "deep-research".to_string());
    }
    for did in packs.keys() {
        out.insert(did.to_ascii_lowercase(), did.clone());
    }
    out
}

pub(super) fn load_merged_domain_packs(
    workspace_root: &Path,
) -> (
    std::collections::HashMap<String, serde_json::Map<String, Value>>,
    std::collections::HashMap<String, String>,
) {
    let mut packs = embedded_domain_packs_cache().clone();
    if std::env::var("TDQ_DEV_REPO").as_deref() == Ok("1") {
        merge_domain_pack_dir(&workspace_root.join("scripts").join("defaults").join("domains"), &mut packs);
        if packs.get("deep-research").and_then(|p| p.get("aliases")).and_then(|v| v.as_array()).is_some_and(|a| {
            a.iter().any(|x| x.as_str().is_some_and(|s| s.trim().eq_ignore_ascii_case("research-rca")))
        }) {
            packs.remove("research-rca");
        }
    }
    let aliases = build_domain_alias_map(&packs);
    merge_domain_pack_dir_with_aliases(
        &workspace_root.join("docs").join("tdq").join("domains"),
        &mut packs,
        Some(&aliases),
    );
    (packs, aliases)
}

fn pack_allows_artifact_ext(pack: &serde_json::Map<String, Value>, ext_dot: &str) -> bool {
    let Some(exts) = pack
        .get("artifact_exec_policy")
        .and_then(|v| v.get("allowed_extensions"))
        .and_then(|v| v.as_array())
    else {
        return matches!(ext_dot, ".md" | ".json" | ".jsonl" | ".txt");
    };
    let has = |e: &str| exts.iter().any(|x| x.as_str().is_some_and(|s| s.trim().eq_ignore_ascii_case(e)));
    has(ext_dot)
        || (ext_dot == ".css" && has(".html"))
        || (ext_dot == ".tsv" && has(".csv"))
        || (ext_dot == ".png" && has(".svg"))
}

pub(super) fn domain_allows_subagent_artifact_ext(workspace_root: &Path, state: &TdqState, fname_low: &str) -> bool {
    let Some((_, ext)) = fname_low.rsplit_once('.') else {
        return false;
    };
    let ext_dot = format!(".{}", ext);
    let raw_did = state.domain_id.as_deref().map(str::trim).unwrap_or("");
    if raw_did.is_empty() {
        return matches!(ext_dot.as_str(), ".md" | ".json" | ".jsonl" | ".txt");
    }
    let (packs, aliases) = load_merged_domain_packs(workspace_root);
    let mut lookup = aliases.get(&raw_did.to_ascii_lowercase()).map(String::as_str).unwrap_or(raw_did);
    if !packs.contains_key(lookup) {
        if let Some(orig) = state.origin_domain_id.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            lookup = aliases.get(&orig.to_ascii_lowercase()).map(String::as_str).unwrap_or(orig);
        }
    }
    if let Some(pack) = packs.get(lookup) {
        return pack_allows_artifact_ext(pack, &ext_dot);
    }
    if raw_did.starts_with("custom:") {
        return matches!(
            ext_dot.as_str(),
            ".md" | ".json" | ".jsonl" | ".txt" | ".py" | ".sql" | ".html" | ".css" | ".csv" | ".tsv" | ".svg" | ".png"
        );
    }
    matches!(ext_dot.as_str(), ".md" | ".json" | ".jsonl" | ".txt")
}

pub(super) fn domain_requires_code_escalation(workspace_root: &Path, domain_id: &str) -> bool {
    let did = domain_id.trim();
    if did.is_empty() {
        return false;
    }
    let (packs, aliases) = load_merged_domain_packs(workspace_root);
    let resolved = aliases.get(&did.to_ascii_lowercase()).map(String::as_str).unwrap_or(did);
    let Some(pack) = packs.get(resolved) else {
        return false;
    };
    if pack.get("escalate_on_code_edit").and_then(|v| v.as_bool()).unwrap_or(false) {
        return true;
    }
    pack.get("default_work_kind")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .is_some_and(|wk| wk.eq_ignore_ascii_case("investigate"))
}

/// Block edits outside `docs/` when active `domain_id` or `work_kind` requires code escalation.
pub(crate) fn check_p1_zero_downgrade_guard(
    workspace_root: &Path,
    sid: &str,
    state: &TdqState,
) -> Option<RouteOutcome> {
    if !read_p1_zero_downgrade_enabled(workspace_root) {
        return None;
    }
    let is_investigate = state
        .work_kind
        .as_deref()
        .map(str::trim)
        .is_some_and(|wk| wk.eq_ignore_ascii_case("investigate"));
    let did = state
        .domain_id
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let domain_blocked = did.is_some_and(|d| domain_requires_code_escalation(workspace_root, d));
    if !is_investigate && !domain_blocked {
        return None;
    }
    let trigger = if domain_blocked {
        format!("domain_id={}", did.unwrap_or(""))
    } else {
        "work_kind=investigate".to_string()
    };
    if tdq_log_enabled() {
        eprintln!(
            "[{}] tdq-dispatch: deny APPROVE p1_zero_downgrade {}",
            now_iso_utc(),
            trigger
        );
    }
    Some(deny_with_block(
        workspace_root,
        sid,
        "APPROVE",
        &format!(
            "P1 Zero-Downgrade Lock ({} requires escalate-to-build before editing source). Run: tdq state escalate-to-build --by \"<user request words>\"",
            trigger
        ),
    ))
}

