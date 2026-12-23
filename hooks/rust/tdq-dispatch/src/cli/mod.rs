//! Multi-call Rust CLI subcommands (`tdq-dispatch cli <subcmd>` and unified `tdq <group> ...`).
//! Return exit code `20` to signal the Python shim (`tdq_rust_cli.py`) or `tdq` passthrough to run Python.

pub mod archify_status;
pub mod ccr_hash;
pub mod config_cmd;
pub mod doc_cmd;
pub mod doc_lint_cmd;
pub mod finish_cmd;
pub mod memory_cmd;
pub mod passthrough;
pub mod plan_cmd;
pub mod scanners;
pub mod skill_cmd;
pub mod spec_cmd;
pub mod state_cmd;
pub mod team_cmd;
pub mod timing_cmd;
pub mod verify_cmd;
pub mod worktree_registry;

use crate::storage::now_iso_utc;
use ignore::WalkBuilder;
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};

const GRAPHIFY_CODE_EXTS: &[&str] = &[
    "c", "cc", "cpp", "cs", "go", "h", "java", "js", "jsx", "kt", "php", "py", "rb", "rs",
    "sh", "swift", "ts", "tsx",
];
const GRAPHIFY_EXTRA_EXTS: &[&str] = &[
    "adoc", "html", "json", "md", "mdx", "org", "rst", "txt", "yaml", "yml",
];

/// Exit code meaning "unsupported or fallback required — let Python run".
pub const DELEGATE_EXIT: i32 = 20;

/// Emit an ISO-8601 stderr diagnostic line unless `TDQ_LOG=0`.
pub fn cli_log(subcmd: &str, msg: &str) {
    if std::env::var("TDQ_LOG").as_deref() != Ok("0") {
        let ts = now_iso_utc();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] tdq-dispatch cli {}: {}", ts, subcmd, msg);
    }
}

/// Resolve CLI working directory from `--cwd`, `TDQ_PROJECT_DIR`, or fallback root.
pub fn resolve_cli_cwd(cwd_opt: Option<&str>, fallback: &Path) -> PathBuf {
    if let Some(raw) = cwd_opt.map(str::trim).filter(|s| !s.is_empty()) {
        return PathBuf::from(raw);
    }
    if let Ok(env_dir) = std::env::var("TDQ_PROJECT_DIR") {
        let trimmed = env_dir.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    fallback.to_path_buf()
}

fn frontdoor_help_text() -> String {
    format!(
        "{}\n\n\
Usage: tdq <group> [args...]\n\n\
Groups (Rust-first + transparent Python/Node passthrough for Group C):\n\
  state       Read/write workflow state, approvals, deviations\n\
  finish      End-of-turn lint, worklog, timing, phase, archify, URLs\n\
  lint        Markdown rules R1-R19 (--pair, skills)\n\
  mcp         User-level MCP trust policy (~/.tdq/mcp-policy.json)\n\
  budget      Skill reference token budget & lock\n\
  skill       Scan 4 Antigravity roots (--match, --loc)\n\
  doc | url   Tailscale/LAN doc server & preview URLs\n\
  archify     Verify/status (render/sync-master passthrough)\n\
  plan        Plan scaffold --verify-plan / --check-wave\n\
  spec        Sync living behavioral specs (tdq spec sync --from <spec>)\n\
  verify      Execute spec-ledger Test/DoD commands & record receipts\n\
  timing      Phase wall-clock & transcript telemetry\n\
  team        Multi-agent waves, worktrees, blackboard, evidence\n\
  domains     Route domain packs (UTF-8 Vietnamese)\n\
  memory      Working memory (show, remember, forget, compact)\n\
  config      Plugin config, lease, readiness, lsp checks\n\
  ccr         Lossless large-payload store\n\
  Group C     test, setup, vision-diff, simulate, bench, graphify (transparent Python/Node)\n\n\
Env:\n\
  TDQ_RUST_CLI=0   Bypass Rust CLI handlers and delegate directly to Python.\n\
  TDQ_LOG=0        Mute ISO-8601 stderr diagnostics.",
        crate::full_version()
    )
}

fn rust_cli_disabled() -> bool {
    env::var("TDQ_RUST_CLI").as_deref() == Ok("0")
        || env::var("TDQ_HOOK_ENGINE")
            .map(|v| v.eq_ignore_ascii_case("python"))
            .unwrap_or(false)
}

fn resolve_verify_cwd(args: &[String], fallback: &Path) -> PathBuf {
    let mut i = 0usize;
    while i < args.len() {
        if args[i] == "--cwd" {
            if let Some(v) = args.get(i + 1) {
                return resolve_cli_cwd(Some(v), fallback);
            }
        } else if let Some(v) = args[i].strip_prefix("--cwd=") {
            return resolve_cli_cwd(Some(v), fallback);
        }
        i += 1;
    }
    fallback.to_path_buf()
}

fn dispatch_verify_with_p0(rest: &[String], workspace_root: &Path) -> i32 {
    let rc = verify_cmd::run_verify_cmd(rest, workspace_root);
    let cwd = resolve_verify_cwd(rest, workspace_root);
    if cwd.join("docs/tdq/state.json").is_file() {
        if rc == 1 {
            let _ = state_cmd::record_p0_failure(&cwd, workspace_root, "tdq verify failed");
        } else if rc == 0 {
            state_cmd::clear_p0_consecutive_failures(&cwd, workspace_root);
        }
    }
    rc
}

fn parse_graphify_status_args(args: &[String]) -> Option<(Option<String>, bool)> {
    let (mut seen_status, mut project, mut as_json, mut i) = (false, None, false, 0usize);
    while i < args.len() {
        match args[i].as_str() {
            "status" if !seen_status => { seen_status = true; i += 1; }
            "--json" => { as_json = true; i += 1; }
            "--project" => {
                let val = args.get(i + 1)?.clone();
                project = Some(val);
                i += 2;
            }
            s if s.starts_with("--project=") => {
                project = Some(s["--project=".len()..].to_string());
                i += 1;
            }
            _ => return None,
        }
    }
    seen_status.then_some((project, as_json))
}

fn canonical_project_path(raw: &Path) -> PathBuf {
    let resolved = fs::canonicalize(raw).unwrap_or_else(|_| raw.to_path_buf());
    if !cfg!(windows) {
        return resolved;
    }
    let s = resolved.to_string_lossy();
    s.strip_prefix(r"\\?\")
        .map(PathBuf::from)
        .unwrap_or(resolved)
}

fn graphify_sha256(path: &Path) -> Option<String> {
    let bytes = fs::read(path).ok()?;
    Some(format!("{:x}", Sha256::digest(&bytes)))
}

#[derive(serde::Deserialize)]
struct GraphStatsRaw {
    #[serde(default)]
    nodes: Option<Vec<serde::de::IgnoredAny>>,
    #[serde(default)]
    links: Option<Vec<serde::de::IgnoredAny>>,
    #[serde(default)]
    edges: Option<Vec<serde::de::IgnoredAny>>,
    #[serde(default)]
    built_at_commit: Option<Value>,
}

fn read_graphify_stats(root: &Path) -> Value {
    let path = root.join("graphify-out").join("graph.json");
    let file_exists = path.is_file();
    if let Ok(file) = fs::File::open(&path) {
        if let Ok(raw) = serde_json::from_reader::<_, GraphStatsRaw>(std::io::BufReader::new(file)) {
            let nodes = raw.nodes.as_ref().map_or(0, Vec::len);
            let edges = raw.links.as_ref().or(raw.edges.as_ref()).map_or(0, Vec::len);
            let commit = raw.built_at_commit.unwrap_or(Value::Null);
            return serde_json::json!({ "exists": true, "nodes": nodes, "edges": edges, "built_at_commit": commit });
        }
    }
    let parsed = fs::read_to_string(&path).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok());
    let Some(obj) = parsed.as_ref().and_then(Value::as_object) else {
        return serde_json::json!({
            "exists": file_exists, "nodes": 0, "edges": 0, "built_at_commit": Value::Null
        });
    };
    let nodes = obj.get("nodes").and_then(Value::as_array).map_or(0, Vec::len);
    let edges = obj.get("links").and_then(Value::as_array).or_else(|| obj.get("edges").and_then(Value::as_array)).map_or(0, Vec::len);
    let commit = obj.get("built_at_commit").cloned().unwrap_or(Value::Null);
    serde_json::json!({ "exists": true, "nodes": nodes, "edges": edges, "built_at_commit": commit })
}

fn graphify_runtime_matches(saved: &Map<String, Value>) -> bool {
    let Some(rt) = saved.get("runtime").and_then(Value::as_object) else {
        return false;
    };
    let backend = env::var("GRAPHIFY_BACKEND")
        .ok()
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "auto".to_string());
    let model = env::var("GRAPHIFY_MODEL")
        .or_else(|_| env::var("OPENAI_MODEL"))
        .or_else(|_| env::var("ANTHROPIC_MODEL"))
        .ok()
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "auto".to_string());
    rt.len() == 2
        && rt.get("backend").and_then(Value::as_str) == Some(backend.as_str())
        && rt.get("model").and_then(Value::as_str) == Some(model.as_str())
}

fn graphify_configs_match(root: &Path, saved: &Map<String, Value>) -> bool {
    let Some(expected) = saved.get("configs").and_then(Value::as_object) else {
        return false;
    };
    let mut actual = BTreeMap::new();
    for name in [".graphifyignore", "graphify.yaml", "graphify.yml"] {
        let p = root.join(name);
        if p.is_file() {
            let Some(sum) = graphify_sha256(&p) else { return false; };
            actual.insert(name, sum);
        }
    }
    actual.len() == expected.len()
        && actual
            .iter()
            .all(|(k, v)| expected.get(*k).and_then(Value::as_str) == Some(v.as_str()))
}

fn graphify_is_code_only(root: &Path, saved: &Map<String, Value>) -> bool {
    if let Some(b) = saved.get("code_only").and_then(Value::as_bool) {
        return b;
    }
    if saved.get("mode").and_then(Value::as_str) == Some("code-only") {
        return true;
    }
    let meta_path = root.join("graphify-out").join(".graphify_build.json");
    let Some(meta) = fs::read_to_string(meta_path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
    else {
        return false;
    };
    meta.get("code_only").and_then(Value::as_bool) == Some(true)
        || meta.get("mode").and_then(Value::as_str) == Some("code-only")
}

fn graphify_allowed_ext(path: &Path, code_only: bool) -> bool {
    let Some(ext) = path.extension().and_then(|e| e.to_str()) else {
        return false;
    };
    let low = ext.to_ascii_lowercase();
    GRAPHIFY_CODE_EXTS.contains(&low.as_str())
        || (!code_only && GRAPHIFY_EXTRA_EXTS.contains(&low.as_str()))
}

fn is_graphify_excluded_rel(rel: &Path) -> bool {
    rel.components().any(|c| {
        matches!(
            c.as_os_str().to_str(),
            Some(
                ".git"
                    | ".venv"
                    | "__pycache__"
                    | "graphify-out"
                    | "node_modules"
                    | "docs"
                    | "target"
                    | ".tdq-worktrees"
                    | "plugins"
                    | "claude-plugin"
                    | "codex-plugin"
            )
        )
    })
}

fn graphify_inputs_match(root: &Path, saved: &Map<String, Value>) -> bool {
    let Some(expected) = saved.get("inputs").and_then(Value::as_object) else {
        return false;
    };
    let code_only = graphify_is_code_only(root, saved);
    let walk_root = root.to_path_buf();
    let mut wb = WalkBuilder::new(root);
    wb.hidden(false)
        .git_ignore(false)
        .git_global(false)
        .git_exclude(false)
        .ignore(false)
        .parents(false)
        .filter_entry(move |e| {
            e.depth() == 0 || !is_graphify_excluded_rel(e.path().strip_prefix(&walk_root).unwrap_or(e.path()))
        });
    if root.join(".graphifyignore").is_file() {
        wb.add_custom_ignore_filename(".graphifyignore");
    }
    let mut count = 0usize;
    for dent in wb.build().flatten() {
        let p = dent.path();
        if !p.is_file() || !graphify_allowed_ext(p, code_only) {
            continue;
        }
        let Ok(rel) = p.strip_prefix(root) else { continue; };
        let key = rel.to_string_lossy().replace('\\', "/");
        let Some(exp_sha) = expected.get(&key).and_then(Value::as_str) else { return false; };
        if graphify_sha256(p).as_deref() != Some(exp_sha) {
            return false;
        }
        count += 1;
    }
    count == expected.len()
}

fn eval_graphify_freshness(
    root: &Path,
    graph_exists: bool,
) -> (bool, bool, &'static str, String, Value, bool) {
    let manifest_path = root.join("graphify-out").join("tdq-full-manifest.json");
    let default_wiki = root.join("graphify-out").join("wiki").join("index.md").is_file();
    if !manifest_path.is_file() {
        let st = if graph_exists { "graph-only" } else { "missing" };
        let msg = "Graphify full manifest is missing. Use LSP + grep until it is fresh.";
        return (false, true, st, msg.to_string(), Value::Null, default_wiki);
    }
    let parsed = fs::read_to_string(&manifest_path)
        .map_err(|e| e.to_string())
        .and_then(|s| serde_json::from_str::<Value>(&s).map_err(|e| e.to_string()));
    let saved_val = match parsed {
        Ok(Value::Object(map)) => map,
        Ok(_) => {
            let msg = "Graphify full manifest is unreadable: expected JSON object. Use LSP + grep until it is fresh.";
            return (false, true, "stale", msg.to_string(), Value::Null, default_wiki);
        }
        Err(err) => {
            let msg = format!("Graphify full manifest is unreadable: {}. Use LSP + grep until it is fresh.", err);
            return (false, true, "stale", msg, Value::Null, default_wiki);
        }
    };
    let gen_at = saved_val.get("generated_at").cloned().unwrap_or(Value::Null);
    let wiki_rel = saved_val.get("wiki").and_then(Value::as_str).unwrap_or("");
    let wiki_exists = if wiki_rel.is_empty() { default_wiki } else { root.join(wiki_rel).is_file() };
    if saved_val.get("status").and_then(Value::as_str) != Some("fresh")
        || !graphify_inputs_match(root, &saved_val)
    {
        return (false, true, "stale", "Graphify full inputs changed. Use LSP + grep until it is fresh.".into(), gen_at, wiki_exists);
    }
    if !graphify_configs_match(root, &saved_val) || !graphify_runtime_matches(&saved_val) {
        return (false, true, "stale", "Graphify full configuration changed. Use LSP + grep until it is fresh.".into(), gen_at, wiki_exists);
    }
    if wiki_rel.is_empty() || !wiki_exists {
        return (false, true, "stale", "Graphify wiki is missing. Use LSP + grep until it is fresh.".into(), gen_at, wiki_exists);
    }
    (true, false, "fresh", "Graphify full graph and wiki are fresh.".into(), gen_at, wiki_exists)
}

fn build_graphify_status_payload(root: &Path) -> Value {
    let graph = read_graphify_stats(root);
    let graph_exists = graph.get("exists").and_then(Value::as_bool).unwrap_or(false);
    let (ok, stale, status, message, generated_at, wiki_exists) =
        eval_graphify_freshness(root, graph_exists);
    let manifest_exists = root.join("graphify-out").join("tdq-full-manifest.json").is_file();
    serde_json::json!({
        "ok": ok,
        "stale": stale,
        "status": status,
        "message": message,
        "project": root.to_string_lossy(),
        "manifest": "graphify-out/tdq-full-manifest.json",
        "manifest_exists": manifest_exists,
        "generated_at": generated_at,
        "graph": graph,
        "wiki_exists": wiki_exists,
    })
}

fn run_graphify_cmd(args: &[String], workspace_root: &Path) -> i32 {
    let Some((proj_opt, as_json)) = parse_graphify_status_args(args) else {
        return DELEGATE_EXIT;
    };
    let root = canonical_project_path(&resolve_cli_cwd(proj_opt.as_deref(), workspace_root));
    let payload = build_graphify_status_payload(&root);
    let state = payload["status"].as_str().unwrap_or("missing");
    let stale = payload["stale"].as_bool().unwrap_or(true);
    cli_log("graphify", &format!("status={} stale={} project={}", state, stale, root.display()));
    if as_json {
        println!("{}", serde_json::to_string_pretty(&payload).unwrap_or_else(|_| "{}".into()));
        return 0;
    }
    let g = &payload["graph"];
    let py_bool = |b: bool| if b { "True" } else { "False" };
    println!(
        "status={} stale={} nodes={} edges={} wiki={}",
        state,
        py_bool(stale),
        g["nodes"].as_u64().unwrap_or(0),
        g["edges"].as_u64().unwrap_or(0),
        py_bool(payload["wiki_exists"].as_bool().unwrap_or(false))
    );
    println!("{}", payload["message"].as_str().unwrap_or(""));
    0
}

fn version_matches(actual: &str, expected: &str) -> bool {
    let exp = expected.trim();
    !exp.is_empty()
        && (actual == exp
            || actual.starts_with(&format!("{}.", exp))
            || actual.starts_with(&format!("{}-", exp))
            || actual.starts_with(&format!("{}+", exp)))
}

fn normalize_cli_target(first: &str, rest: &[String]) -> (String, Vec<String>) {
    let lowered = first.trim().to_ascii_lowercase();
    if lowered == "url" {
        let mut v = Vec::with_capacity(rest.len() + 1);
        v.push("url".to_string());
        v.extend(rest.iter().cloned());
        return ("doc".to_string(), v);
    }
    if lowered == "domains-route"
        && !rest.is_empty()
        && !matches!(rest[0].trim(), "route" | "synthesize" | "-h" | "--help" | "help")
    {
        let mut v = Vec::with_capacity(rest.len() + 1);
        v.push("route".to_string());
        v.extend(rest.iter().cloned());
        return (lowered, v);
    }
    (lowered, rest.to_vec())
}

fn dispatch_native_group(group: &str, rest: &[String], workspace_root: &Path) -> i32 {
    match group {
        "state" => state_cmd::run_state_cmd(rest, workspace_root),
        "state-get" => state_cmd::run_state_get(rest, workspace_root),
        "state-next" => state_cmd::run_state_next(rest, workspace_root),
        "memory" => memory_cmd::run_memory_cmd(rest, workspace_root),
        "finish" => finish_cmd::run_finish_cmd(rest, workspace_root),
        "lint" | "doc-lint" => doc_lint_cmd::run_doc_lint_cmd(rest, workspace_root),
        "mcp" | "mcp-policy" => scanners::run_mcp_cmd(rest, workspace_root),
        "budget" | "token-budget" => scanners::run_budget_cmd(rest, workspace_root),
        "domains" => scanners::run_domains_route(rest, workspace_root),
        "domains-route" => {
            let (_, norm) = normalize_cli_target("domains-route", rest);
            scanners::run_domains_route(&norm, workspace_root)
        }
        "i18n-check" => scanners::run_i18n_check(rest, workspace_root),
        "ccr" => ccr_hash::run_ccr(rest, workspace_root),
        "archify-hash" => ccr_hash::run_archify_hash(rest, workspace_root),
        "archify" => archify_status::verify_archify_docs(workspace_root, rest),
        "skill" => skill_cmd::run_skill_cmd(rest, workspace_root),
        "doc" => doc_cmd::run_doc_cmd(rest, workspace_root),
        "url" => {
            let (_, norm) = normalize_cli_target("url", rest);
            doc_cmd::run_doc_cmd(&norm, workspace_root)
        }
        "timing" => timing_cmd::run_timing_cmd(rest, workspace_root),
        "plan" => plan_cmd::run_plan_cmd(rest, workspace_root),
        "config" => config_cmd::run_config_cmd(rest, workspace_root),
        "lease" => crate::lock::run_lease_cmd(rest, workspace_root),
        "readiness" => config_cmd::run_readiness_cmd(rest, workspace_root),
        "lsp" => config_cmd::run_lsp_cmd(rest, workspace_root),
        "team" => team_cmd::run_team_cmd(rest, workspace_root),
        "spec" => spec_cmd::run_spec_cmd(rest, workspace_root),
        "verify" => dispatch_verify_with_p0(rest, workspace_root),
        "graphify" => run_graphify_cmd(rest, workspace_root),
        _ => DELEGATE_EXIT,
    }
}

fn passthrough_fallback(group: &str, owned_rest: &[String], raw_first: &str, workspace_root: &Path, err_fmt: &str) -> i32 {
    if group == "spec" {
        return passthrough::run_passthrough_group_c("tdq_spec_sync.py", owned_rest, workspace_root);
    }
    if group == "verify" {
        return passthrough::run_passthrough_group_c("tdq_verify.py", owned_rest, workspace_root);
    }
    if let Some(script) = passthrough::script_for_group(group) {
        return passthrough::run_passthrough_group_c(script, owned_rest, workspace_root);
    }
    eprintln!("{}", err_fmt.replace("{}", raw_first));
    2
}

/// Dispatch unified front-door `tdq <group> [args...]` with transparent Group C/20 passthrough.
pub fn dispatch_frontdoor(args: &[String], workspace_root: &Path) -> i32 {
    let Some(first) = args.first().map(String::as_str) else {
        println!("{}", frontdoor_help_text());
        return 0;
    };
    if matches!(first, "--version" | "-V") {
        println!("{}", crate::full_version());
        return 0;
    }
    if matches!(first, "--help" | "-h" | "help") {
        println!("{}", frontdoor_help_text());
        return 0;
    }
    let (group, owned_rest) = normalize_cli_target(first, &args[1..]);
    if rust_cli_disabled() {
        return passthrough_fallback(&group, &owned_rest, first, workspace_root, "tdq error: unknown command group '{}'");
    }
    let rc = dispatch_native_group(&group, &owned_rest, workspace_root);
    if rc != DELEGATE_EXIT {
        return rc;
    }
    if group == "doc"
        && owned_rest.first().map(String::as_str) == Some("url")
        && passthrough::resolve_script_path("tdq_doc_server.py", workspace_root).is_none()
    {
        let mut fallback_args = owned_rest.clone();
        fallback_args.push("--no-start".to_string());
        return doc_cmd::run_doc_cmd(&fallback_args, workspace_root);
    }
    passthrough_fallback(&group, &owned_rest, first, workspace_root, "tdq error: unknown command group '{}'. Run `tdq --help`.")
}

/// Dispatch `tdq-dispatch cli [--expect-version <v>] <subcmd> [args...]`, returning exit code (`20` = fallback).
pub fn dispatch_cli(args: &[String], workspace_root: &Path) -> i32 {
    if rust_cli_disabled() {
        cli_log("dispatch", "disabled by TDQ_RUST_CLI=0 -> delegate");
        return DELEGATE_EXIT;
    }
    let mut idx = 0usize;
    if let Some(first) = args.first().map(String::as_str) {
        if first == "--expect-version" {
            let Some(expected) = args.get(1).map(String::as_str) else {
                cli_log("dispatch", "missing --expect-version value -> delegate");
                return DELEGATE_EXIT;
            };
            if !version_matches(env!("CARGO_PKG_VERSION"), expected) {
                cli_log("dispatch", "version mismatch -> delegate");
                return DELEGATE_EXIT;
            }
            idx = 2;
        } else if let Some(expected) = first.strip_prefix("--expect-version=") {
            if !version_matches(env!("CARGO_PKG_VERSION"), expected) {
                cli_log("dispatch", "version mismatch -> delegate");
                return DELEGATE_EXIT;
            }
            idx = 1;
        }
    }
    let slice = &args[idx..];
    let Some(subcmd) = slice.first().map(String::as_str) else {
        cli_log("dispatch", "missing subcommand -> delegate");
        return DELEGATE_EXIT;
    };
    let (group, norm_rest) = normalize_cli_target(subcmd, &slice[1..]);
    let rc = dispatch_native_group(&group, &norm_rest, workspace_root);
    if rc == DELEGATE_EXIT {
        cli_log(&group, "delegating -> exit 20");
    }
    rc
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_unknown_cli_subcommand_returns_delegate_20() {
        let tmp = std::env::temp_dir();
        let code = dispatch_cli(&["unknown-subcmd".to_string()], &tmp);
        assert_eq!(code, DELEGATE_EXIT);
        assert_eq!(dispatch_cli(&[], &tmp), DELEGATE_EXIT);
    }

    #[test]
    fn test_expect_version_gate_returns_delegate_on_mismatch() {
        let tmp = std::env::temp_dir();
        let ver = env!("CARGO_PKG_VERSION").to_string();
        assert_eq!(
            dispatch_cli(&["--expect-version".to_string(), "0.111.0".to_string()], &tmp),
            DELEGATE_EXIT
        );
        assert_eq!(
            dispatch_cli(&["--expect-version=0.111.0".to_string(), "unknown-subcmd".to_string()], &tmp),
            DELEGATE_EXIT
        );
        assert_eq!(
            dispatch_cli(&["--expect-version".to_string(), ver, "unknown-subcmd".to_string()], &tmp),
            DELEGATE_EXIT
        );
    }

    #[test]
    fn test_frontdoor_help_version_and_unknown() {
        let tmp = std::env::temp_dir();
        let help = frontdoor_help_text();
        assert!(help.contains("bench"), "help missing bench: {}", help);
        assert!(help.contains("R1-R19"), "help missing R1-R19: {}", help);
        assert_eq!(dispatch_frontdoor(&[], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["--version".to_string()], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["--help".to_string()], &tmp), 0);
        assert_eq!(dispatch_frontdoor(&["nonexistent-group".to_string()], &tmp), 2);
    }

    #[test]
    fn test_native_graphify_status_static_doc_url_domains_and_fail_closed() {
        use sha2::{Digest, Sha256};

        let tmp = std::env::temp_dir().join(format!("tdq_cli_native_m2_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        std::fs::create_dir_all(tmp.join("scripts")).unwrap();
        std::fs::write(tmp.join("docs/sample.md"), "# Sample\n").unwrap();
        std::fs::write(tmp.join("scripts/app.py"), "def hi():\n    return 1\n").unwrap();
        std::fs::write(tmp.join(".graphifyignore"), "docs/\n").unwrap();
        let tmp_str = tmp.to_string_lossy().into_owned();

        // 1) graphify status works natively even without manifest, and fails closed on unsupported flags/subcmds
        let missing_payload = build_graphify_status_payload(&canonical_project_path(&tmp));
        assert_eq!(missing_payload["status"], "missing");
        assert_eq!(missing_payload["ok"], false);
        assert_eq!(missing_payload["stale"], true);
        assert_eq!(
            dispatch_cli(&["graphify".into(), "status".into(), "--project".into(), tmp_str.clone(), "--json".into()], &tmp),
            0
        );
        assert_eq!(
            dispatch_cli(&["graphify".into(), "status".into(), "--project".into(), tmp_str.clone(), "--bogus".into()], &tmp),
            DELEGATE_EXIT
        );
        assert_eq!(
            dispatch_cli(&["graphify".into(), "query".into(), "hi".into()], &tmp),
            DELEGATE_EXIT
        );

        // Fresh manifest ignoring docs/ remains fresh natively even when docs/ changes
        std::fs::create_dir_all(tmp.join("graphify-out/wiki")).unwrap();
        std::fs::write(tmp.join("graphify-out/wiki/index.md"), "# Wiki\n").unwrap();
        std::fs::write(tmp.join("graphify-out/graph.json"), r#"{"nodes":[{"id":"1"}],"links":[]}"#).unwrap();
        let py_sha = format!("{:x}", Sha256::digest(std::fs::read(tmp.join("scripts/app.py")).unwrap()));
        let ig_sha = format!("{:x}", Sha256::digest(std::fs::read(tmp.join(".graphifyignore")).unwrap()));
        let manifest = serde_json::json!({
            "status": "fresh",
            "mode": "code-only",
            "code_only": true,
            "generated_at": "2026-12-15T00:00:00+00:00",
            "inputs": { "scripts/app.py": py_sha },
            "configs": { ".graphifyignore": ig_sha },
            "runtime": { "backend": "auto", "model": "auto" },
            "wiki": "graphify-out/wiki/index.md"
        });
        std::fs::write(tmp.join("graphify-out/tdq-full-manifest.json"), manifest.to_string()).unwrap();
        std::fs::write(tmp.join("docs/tdq/spec.md"), "# Edited doc\n").unwrap();
        let fresh_payload = build_graphify_status_payload(&canonical_project_path(&tmp));
        assert_eq!(fresh_payload["status"], "fresh");
        assert_eq!(fresh_payload["ok"], true);
        assert_eq!(fresh_payload["stale"], false);
        assert_eq!(fresh_payload["graph"]["nodes"], 1);
        assert_eq!(
            dispatch_cli(&["graphify".into(), "status".into(), "--project".into(), tmp_str.clone()], &tmp),
            0
        );

        // Modifying tracked code input invalidates freshness to stale
        std::fs::write(tmp.join("scripts/app.py"), "def hi():\n    return 2\n").unwrap();
        let stale_payload = build_graphify_status_payload(&canonical_project_path(&tmp));
        assert_eq!(stale_payload["status"], "stale");
        assert_eq!(stale_payload["ok"], false);

        // 2) static `url` / `doc url --no-start` routes natively in dispatch_cli; bad flags fail closed
        assert_eq!(
            dispatch_cli(&["url".into(), "docs/sample.md".into(), "--root".into(), tmp_str.clone(), "--no-start".into(), "--json".into()], &tmp),
            0
        );
        assert_eq!(
            dispatch_cli(&["doc".into(), "url".into(), "docs/sample.md".into(), "--root".into(), tmp_str.clone(), "--no-start".into()], &tmp),
            0
        );
        assert_eq!(
            dispatch_cli(&["url".into(), "docs/sample.md".into(), "--root".into(), tmp_str.clone(), "--bogus".into()], &tmp),
            DELEGATE_EXIT
        );

        // 3) `domains-route` without explicit `route` prefix routes natively; unsupported flag fails closed
        assert_eq!(
            dispatch_cli(&["domains-route".into(), "--prompt".into(), "fix rust bug".into(), "--cwd".into(), tmp_str.clone(), "--json".into()], &tmp),
            0
        );
        assert_eq!(
            dispatch_cli(&["domains-route".into(), "--prompt".into(), "fix rust bug".into(), "--bogus".into()], &tmp),
            DELEGATE_EXIT
        );

        // 4) `--expect-version` accepts major.minor boundary-safe prefix (e.g. "2.8" for "2.8.1")
        let full_ver = env!("CARGO_PKG_VERSION");
        let minor_prefix: String = full_ver.split('.').take(2).collect::<Vec<_>>().join(".");
        assert_eq!(
            dispatch_cli(&["--expect-version".into(), minor_prefix, "graphify".into(), "status".into(), "--project".into(), tmp_str], &tmp),
            0
        );

        assert!(is_graphify_excluded_rel(Path::new("plugins/tdq-workflow-agy/scripts/a.py")));
        assert!(is_graphify_excluded_rel(Path::new("claude-plugin/scripts/a.py")));
        assert!(is_graphify_excluded_rel(Path::new("codex-plugin/scripts/a.py")));
        assert!(!is_graphify_excluded_rel(Path::new("scripts/a.py")));

        let _ = std::fs::remove_dir_all(&tmp);
    }
}
