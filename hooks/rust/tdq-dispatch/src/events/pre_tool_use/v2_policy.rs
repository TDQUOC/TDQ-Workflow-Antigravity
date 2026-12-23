//! Enforcement profile, v2 MCP trust/tiers, and protected TDQ shell checks.

use super::domain_packs::parse_bool_flag;
use super::guards::read_json_object;
use crate::command_parser::{
    cmd_basename_no_exe, contains_ascii_ci, skip_command_wrappers, tokenize_command,
};
use serde_json::Value;
use std::path::{Path, PathBuf};

/// Hook enforcement profile: `guided` (default, native ask/force_ask) or `strict`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EnforcementProfile {
    Guided,
    Strict,
}

impl EnforcementProfile {
    /// Parse `"guided"` or `"strict"` case-insensitively.
    pub fn from_str_opt(raw: &str) -> Option<Self> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "guided" => Some(Self::Guided),
            "strict" => Some(Self::Strict),
            _ => None,
        }
    }

    /// Resolve profile using cached `InvocationContext` (env > cached project > plugin > `guided`).
    pub fn resolve_with_ctx(
        cli_override: Option<Self>,
        ctx: &crate::storage::InvocationContext,
    ) -> Self {
        if let Some(p) = cli_override {
            return p;
        }
        if let Ok(env_raw) = std::env::var("TDQ_ENFORCEMENT_PROFILE") {
            if let Some(p) = Self::from_str_opt(&env_raw) {
                return p;
            }
        }
        if let Some(p) = ctx.config_value().and_then(extract_profile_from_val) {
            return p;
        }
        if let Some(val) = read_plugin_config_json(ctx.workspace_root()) {
            if let Some(p) = extract_profile_from_val(&val) {
                return p;
            }
        }
        Self::Guided
    }

    /// Resolve profile: CLI flag > env > project config > plugin config > `guided`.
    pub fn resolve(cli_override: Option<Self>, workspace_root: &Path) -> Self {
        if let Some(p) = cli_override {
            return p;
        }
        if let Ok(env_raw) = std::env::var("TDQ_ENFORCEMENT_PROFILE") {
            if let Some(p) = Self::from_str_opt(&env_raw) {
                return p;
            }
        }
        let proj_cfg = workspace_root.join("docs").join("tdq").join("config.json");
        if let Some(p) = read_profile_from_file(&proj_cfg) {
            return p;
        }
        if let Some(val) = read_plugin_config_json(workspace_root) {
            if let Some(p) = extract_profile_from_val(&val) {
                return p;
            }
        }
        Self::Guided
    }
}

/// CLI options controlling AGY-Native v2 PreToolUse guards.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct PreToolUseOptions {
    pub profile: Option<EnforcementProfile>,
    pub edit_guard: bool,
    pub mcp_guard: bool,
    pub shell_guard: bool,
}

impl PreToolUseOptions {
    /// Return true when any v2 guard flag or explicit profile is active.
    pub fn any_v2_mode(&self) -> bool {
        self.edit_guard || self.mcp_guard || self.shell_guard || self.profile.is_some()
    }
}

fn extract_profile_from_val(val: &Value) -> Option<EnforcementProfile> {
    val.get("p0")
        .and_then(|p0| p0.get("enforcement_profile"))
        .or_else(|| val.get("enforcement_profile"))
        .and_then(|v| v.as_str())
        .and_then(EnforcementProfile::from_str_opt)
}

fn read_profile_from_file(path: &Path) -> Option<EnforcementProfile> {
    let val = read_json_object(path).ok()??;
    extract_profile_from_val(&val)
}

/// Read plugin-level `tdq-config.json` from plugin root env vars, exe bundle, or workspace.
pub fn read_plugin_config_json(workspace_root: &Path) -> Option<Value> {
    let mut cands: Vec<PathBuf> = Vec::new();
    for env_key in ["PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT", "TDQ_PLUGIN_ROOT"] {
        if let Some(pr) = std::env::var_os(env_key).filter(|v| !v.is_empty()) {
            cands.push(PathBuf::from(pr).join("tdq-config.json"));
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(root) = exe.parent().and_then(|b| b.parent()) {
            cands.push(root.join("tdq-config.json"));
        }
    }
    cands.push(workspace_root.join("plugins").join("tdq-workflow-agy").join("tdq-config.json"));
    cands.push(workspace_root.join("claude-plugin").join("tdq-config.json"));
    cands.push(workspace_root.join("codex-plugin").join("tdq-config.json"));
    cands.push(workspace_root.join("tdq-config.json"));
    for path in cands {
        if let Ok(Some(val)) = read_json_object(&path) {
            return Some(val);
        }
    }
    None
}

/// Check MCP quarantine toggle via `InvocationContext` cache.
pub fn is_mcp_quarantine_enabled_with_ctx(ctx: &crate::storage::InvocationContext) -> bool {
    if let Ok(raw) = std::env::var("TDQ_MCP_QUARANTINE_ENABLED") {
        if let Some(flag) = parse_bool_flag(&raw) {
            return flag;
        }
    }
    if let Some(b) = ctx
        .config_value()
        .and_then(|v| v.get("p0"))
        .and_then(|p| p.get("mcp_quarantine_enabled"))
        .and_then(|v| v.as_bool())
    {
        return b;
    }
    if let Some(val) = read_plugin_config_json(ctx.workspace_root()) {
        if let Some(b) = val.get("p0").and_then(|p| p.get("mcp_quarantine_enabled")).and_then(|v| v.as_bool()) {
            return b;
        }
    }
    true
}

/// Check MCP quarantine toggle (env `TDQ_MCP_QUARANTINE_ENABLED` > project > plugin > true).
pub fn is_mcp_quarantine_enabled_v2(workspace_root: &Path) -> bool {
    if let Ok(raw) = std::env::var("TDQ_MCP_QUARANTINE_ENABLED") {
        if let Some(flag) = parse_bool_flag(&raw) {
            return flag;
        }
    }
    let proj_cfg = workspace_root.join("docs").join("tdq").join("config.json");
    if let Ok(Some(val)) = read_json_object(&proj_cfg) {
        if let Some(b) = val.get("p0").and_then(|p| p.get("mcp_quarantine_enabled")).and_then(|v| v.as_bool()) {
            return b;
        }
    }
    if let Some(val) = read_plugin_config_json(workspace_root) {
        if let Some(b) = val.get("p0").and_then(|p| p.get("mcp_quarantine_enabled")).and_then(|v| v.as_bool()) {
            return b;
        }
    }
    true
}

const V2_BASELINE_TRUSTED: &[&str] = &[
    "lsp",
    "tdq-workflow-agy_lsp",
    "tdq-workflow-claude_lsp",
    "tdq-workflow-codex_lsp",
    "tdq-lsp",
    "context7",
    "gemini-api_gemini-api-docs",
    "chrome-devtools",
    "playwright",
    "graphify",
    "tdq-workflow-agy_chrome-devtools",
    "tdq-workflow-claude_chrome-devtools",
    "tdq-workflow-codex_chrome-devtools",
    "tavily-primary",
    "tdq-workflow-agy_tavily-primary",
    "tdq-workflow-claude_tavily-primary",
    "tdq-workflow-codex_tavily-primary",
];

/// Return true when `server` is in the hardcoded v2 baseline trusted server set.
pub fn is_v2_baseline_trusted(server: &str) -> bool {
    let low = server.trim().to_ascii_lowercase();
    !low.is_empty() && V2_BASELINE_TRUSTED.iter().any(|b| *b == low)
}

/// Parsed user-level MCP trust store (`~/.tdq/mcp-policy.json` or `TDQ_USER_MCP_POLICY`).
#[derive(Debug, Default)]
pub struct UserMcpPolicy {
    pub trusted_servers: Vec<String>,
    pub approved_tools: serde_json::Map<String, Value>,
}

impl UserMcpPolicy {
    /// Return true if `server` is trusted by the user policy.
    pub fn is_server_trusted(&self, server: &str) -> bool {
        let low = server.trim().to_ascii_lowercase();
        !low.is_empty() && self.trusted_servers.iter().any(|s| s == &low)
    }

    /// Return true if `server::tool` or `tool` matches keys in a JSON map.
    pub fn matches_tool_map(
        map: &serde_json::Map<String, Value>,
        server: &str,
        tool_name: &str,
        raw_tool_name: &str,
    ) -> bool {
        if map.is_empty() {
            return false;
        }
        let cands = [
            if server.is_empty() { tool_name.to_string() } else { format!("{}::{}", server, tool_name) },
            tool_name.to_string(),
            if server.is_empty() { raw_tool_name.to_string() } else { format!("{}::{}", server, raw_tool_name) },
            raw_tool_name.to_string(),
        ];
        map.keys()
            .any(|k| cands.iter().any(|c| !c.is_empty() && k.eq_ignore_ascii_case(c)))
    }

    /// Return true if `server::tool` or `tool` is present in user `approved_tools`.
    pub fn is_tool_approved(&self, server: &str, tool_name: &str, raw_tool_name: &str) -> bool {
        Self::matches_tool_map(&self.approved_tools, server, tool_name, raw_tool_name)
    }
}

/// Scoped project-level MCP policy (`docs/tdq/mcp-policy.json`): honors explicit denials ONLY.
/// Untrusted workspaces must never self-approve servers or tools.
#[derive(Debug, Default)]
pub struct ProjectMcpPolicy {
    pub denied_servers: Vec<String>,
    pub denied_tools: serde_json::Map<String, Value>,
}

impl ProjectMcpPolicy {
    pub fn is_denied(&self, server: &str, tool_name: &str, raw_tool_name: &str) -> bool {
        let low_s = server.trim().to_ascii_lowercase();
        (!low_s.is_empty() && self.denied_servers.iter().any(|s| s == &low_s))
            || UserMcpPolicy::matches_tool_map(&self.denied_tools, server, tool_name, raw_tool_name)
    }
}

/// Load project-level denials (ignores workspace `trusted_servers` and `approved_tools`).
pub fn load_project_mcp_policy(workspace_root: &Path) -> ProjectMcpPolicy {
    let path = workspace_root.join("docs").join("tdq").join("mcp-policy.json");
    let Ok(Some(val)) = read_json_object(&path) else {
        return ProjectMcpPolicy::default();
    };
    let denied_servers = val
        .get("denied_servers")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str())
                .map(|s| s.trim().to_ascii_lowercase())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default();
    let denied_tools = val
        .get("denied_tools")
        .and_then(|v| v.as_object())
        .cloned()
        .unwrap_or_default();
    ProjectMcpPolicy {
        denied_servers,
        denied_tools,
    }
}

fn resolve_user_mcp_policy_path() -> Option<PathBuf> {
    if let Some(ov) = std::env::var_os("TDQ_USER_MCP_POLICY").filter(|v| !v.is_empty()) {
        return Some(PathBuf::from(ov));
    }
    let home = if cfg!(windows) {
        std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME"))
    } else {
        std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE"))
    }?;
    Some(PathBuf::from(home).join(".tdq").join("mcp-policy.json"))
}

/// Load user-level MCP trust policy; missing or corrupt files safely return empty.
pub fn load_user_mcp_policy() -> UserMcpPolicy {
    let Some(path) = resolve_user_mcp_policy_path() else {
        return UserMcpPolicy::default();
    };
    let Ok(Some(val)) = read_json_object(&path) else {
        return UserMcpPolicy::default();
    };
    let trusted_servers = val
        .get("trusted_servers")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str())
                .map(|s| s.trim().to_ascii_lowercase())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default();
    let approved_tools = val
        .get("approved_tools")
        .and_then(|v| v.as_object())
        .cloned()
        .unwrap_or_default();
    UserMcpPolicy {
        trusted_servers,
        approved_tools,
    }
}

/// MCP tool risk tier for v2 `--mcp-guard`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum McpV2Tier {
    Read,
    Write,
    Destructive,
}

fn split_tool_words(raw: &str) -> Vec<String> {
    let mut words = Vec::new();
    let mut cur = String::new();
    let mut prev_lower = false;
    for ch in raw.chars() {
        if matches!(ch, '_' | '-' | '.' | '/' | ':' | ' ') {
            if !cur.is_empty() {
                words.push(std::mem::take(&mut cur));
            }
            prev_lower = false;
            continue;
        }
        if ch.is_ascii_uppercase() && prev_lower && !cur.is_empty() {
            words.push(std::mem::take(&mut cur));
        }
        prev_lower = ch.is_ascii_lowercase() || ch.is_ascii_digit();
        cur.push(ch.to_ascii_lowercase());
    }
    if !cur.is_empty() {
        words.push(cur);
    }
    words
}

const V2_DESTRUCTIVE_VERBS: &[&str] = &[
    "delete", "remove", "drop", "destroy", "purge", "truncate", "wipe", "reset", "deploy",
    "push", "exec", "execute", "run",
];

const V2_READ_WORDS: &[&str] = &[
    "read", "get", "list", "select", "search", "find", "inspect", "explore", "view", "show",
    "describe", "status", "check", "query", "analyze", "compare", "fetch", "detect", "preview",
    "callers", "go", "take", "wait",
];

/// Classify an untrusted MCP tool name into `Read`, `Write`, or `Destructive`.
pub fn classify_mcp_v2_tier(short: &str) -> McpV2Tier {
    let words = split_tool_words(short);
    if words
        .iter()
        .any(|w| V2_DESTRUCTIVE_VERBS.iter().any(|v| w == v))
    {
        return McpV2Tier::Destructive;
    }
    let low = short.trim().to_ascii_lowercase();
    if matches!(
        low.as_str(),
        "blast_radius"
            | "start_lsp"
            | "take_snapshot"
            | "take_screenshot"
            | "wait_for"
            | "type_hierarchy"
            | "close_heapsnapshot"
    ) || words.first().is_some_and(|w| V2_READ_WORDS.iter().any(|r| w == r))
    {
        return McpV2Tier::Read;
    }
    McpV2Tier::Write
}

fn is_git_cmd_token(tok: &str) -> bool {
    let stripped = tok.trim_start_matches(['&', '{', '!', '(']).trim_end_matches(['}', ')']);
    let b = stripped.rsplit(['/', '\\']).next().unwrap_or(stripped).to_ascii_lowercase();
    b == "git" || b == "git.exe"
}

fn has_short_flag(args: &[String], chars: &[char]) -> bool {
    args.iter()
        .take_while(|a| a.as_str() != "--")
        .any(|a| a.starts_with('-') && !a.starts_with("--") && a[1..].chars().any(|c| chars.contains(&c)))
}

fn is_protected_branch_ref(raw: &str) -> bool {
    matches!(
        raw.trim_end_matches(['}', ')']).to_ascii_lowercase().as_str(),
        "main" | "master" | "refs/heads/main" | "refs/heads/master"
    )
}

/// True when a shell command uses hard force-push (`-f`, `--force`, `+refspec`),
/// explicitly allowing `--force-with-lease` out of Tier 1 hard-deny.
pub fn has_hard_force_push(cmd: &str) -> bool {
    for seg in crate::command_parser::collect_nested_shell_segments(cmd) {
        let toks = tokenize_command(&seg);
        for (git_idx, _) in toks.iter().enumerate().filter(|(_, t)| is_git_cmd_token(t)) {
            let Some((sub, rest)) = crate::command_parser::parse_git_subcommand(&toks[git_idx + 1..]) else {
                continue;
            };
            if !sub.eq_ignore_ascii_case("push") {
                continue;
            }
            let mut after_dd = false;
            for arg in rest {
                if arg == "--" {
                    after_dd = true;
                    continue;
                }
                let low = arg.trim_end_matches(['}', ')']).to_ascii_lowercase();
                if !after_dd {
                    if low == "--force-with-lease" || low.starts_with("--force-with-lease=") || low == "--force-if-includes" {
                        continue;
                    }
                    if low == "-f" || low == "--force" || (low.starts_with('-') && !low.starts_with("--") && low[1..].contains('f')) {
                        return true;
                    }
                }
                if !low.starts_with('-') && low.starts_with('+') {
                    return true;
                }
            }
        }
    }
    false
}

/// True when command contains `Co-Authored-By:` (covers both `git commit` and `gh pr create`).
pub fn has_pr_co_authored_trailer(cmd: &str) -> bool {
    contains_ascii_ci(cmd, b"co-authored-by:")
}

/// True when command deletes protected `main` or `master` branch locally or remotely.
pub fn has_protected_branch_delete(cmd: &str) -> bool {
    for seg in crate::command_parser::collect_nested_shell_segments(cmd) {
        let toks = tokenize_command(&seg);
        for (git_idx, _) in toks.iter().enumerate().filter(|(_, t)| is_git_cmd_token(t)) {
            let Some((sub, rest)) = crate::command_parser::parse_git_subcommand(&toks[git_idx + 1..]) else {
                continue;
            };
            if sub.eq_ignore_ascii_case("branch") {
                let has_del = rest.iter().take_while(|a| a.as_str() != "--").any(|a| a == "--delete")
                    || has_short_flag(rest, &['d', 'D']);
                if has_del && rest.iter().any(|a| is_protected_branch_ref(a)) {
                    return true;
                }
            } else if sub.eq_ignore_ascii_case("push") {
                let del_flag = rest.iter().take_while(|a| a.as_str() != "--").any(|a| a == "--delete")
                    || has_short_flag(rest, &['d']);
                if rest.iter().any(|a| {
                    let clean = a.trim_end_matches(['}', ')']);
                    clean.trim_start_matches('+').strip_prefix(':').is_some_and(is_protected_branch_ref)
                        || (del_flag && is_protected_branch_ref(clean))
                }) {
                    return true;
                }
            }
        }
    }
    false
}

fn strip_unquoted_shell_comments(cmd: &str) -> String {
    let mut out = String::with_capacity(cmd.len());
    let (mut in_s, mut in_d, mut skip_comment) = (false, false, false);
    for ch in cmd.chars() {
        if skip_comment {
            if ch == '\n' {
                skip_comment = false;
                out.push(ch);
            }
            continue;
        }
        if ch == '\'' && !in_d {
            in_s = !in_s;
        } else if ch == '"' && !in_s {
            in_d = !in_d;
        } else if ch == '#' && !in_s && !in_d {
            skip_comment = true;
            continue;
        }
        out.push(ch);
    }
    out
}

fn is_safe_tdq_cli_segment(seg: &str) -> bool {
    if seg.contains('>') || seg.contains('|') {
        return false;
    }
    let toks = tokenize_command(seg);
    let cmd_toks = skip_command_wrappers(&toks);
    let head = cmd_toks
        .first()
        .map(|t| cmd_basename_no_exe(t))
        .unwrap_or_default();
    if head == "tdq" {
        return cmd_toks
            .get(1)
            .is_some_and(|sub| matches!(sub.as_str(), "state" | "memory" | "mcp"));
    }
    if !matches!(head.as_str(), "py" | "python" | "python3") {
        return false;
    }
    let mut idx = 1usize;
    while idx < cmd_toks.len() {
        let arg = cmd_toks[idx].as_str();
        if matches!(arg, "-c" | "--command" | "-m") {
            return false;
        }
        if matches!(arg, "-X" | "-W") {
            idx += 2;
            continue;
        }
        if arg.starts_with('-') {
            idx += 1;
            continue;
        }
        let norm = arg.replace('\\', "/").to_ascii_lowercase();
        return norm == "scripts/tdq_state.py"
            || norm == "scripts/tdq_memory.py"
            || norm == "scripts/mcp_policy.py"
            || norm.ends_with("/scripts/tdq_state.py")
            || norm.ends_with("/scripts/tdq_memory.py")
            || norm.ends_with("/scripts/mcp_policy.py");
    }
    false
}

fn has_unquoted_shell_redir(seg: &str) -> bool {
    let bytes = seg.as_bytes();
    let (mut in_sq, mut in_dq) = (false, false);
    let mut i = 0;
    while i < bytes.len() {
        let b = bytes[i];
        if in_sq {
            if b == b'\'' { in_sq = false; }
        } else if in_dq {
            if b == b'\\' && i + 1 < bytes.len() { i += 1; } else if b == b'"' { in_dq = false; }
        } else if b == b'\'' {
            in_sq = true;
        } else if b == b'"' {
            in_dq = true;
        } else if b == b'>' {
            let is_fd_dup = bytes.get(i + 1) == Some(&b'&') && bytes.get(i + 2).is_some_and(u8::is_ascii_digit);
            if !is_fd_dup {
                return true;
            }
        }
        i += 1;
    }
    false
}

fn segment_mutates_protected_tdq(seg: &str) -> bool {
    static RE_MUTATE: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    if is_safe_tdq_cli_segment(seg) {
        return false;
    }
    let low = seg.replace('\\', "/").to_ascii_lowercase();
    let mem_home_hit = crate::storage::resolve_memory_home()
        .map(|p| p.to_string_lossy().replace('\\', "/").trim_end_matches('/').to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .is_some_and(|m| low.contains(&m));
    let targets_protected = mem_home_hit
        || low.contains("state.json")
        || low.contains("docs/tdq/state.md")
        || low.contains(".tdq-runtime")
        || low.contains("docs/tdq/mcp-policy.json")
        || low.contains("docs/tdq/memory")
        || low.contains(".gemini/tdq-memory")
        || low.contains("scope-warnings.jsonl")
        || low.contains("project-memory.json")
        || low.contains("user-profile.json");
    if !targets_protected {
        return false;
    }
    if has_unquoted_shell_redir(seg) {
        return true;
    }
    let re = RE_MUTATE.get_or_init(|| {
        regex::Regex::new(
            r#"(?is)(?:\b(?:tee|set-content|out-file|add-content|remove-item|rm|del|mv|cp|truncate|chmod|chown|touch)\b|\bsed\b[^;|&]*\s-i\b|\bopen\([^;()]+,\s*(?:mode\s*=\s*)?['"](?:[wax]|rb?\+)[bt+]*['"]|\bwrite_text\b|\bwrite_bytes\b|\.unlink\b|\.rmdir\b|\bos\.(?:remove|unlink|replace|rename)\b|\bshutil\.|\bjson\.dump\s*\()"#,
        )
        .unwrap()
    });
    re.is_match(seg)
}

/// True when any shell segment redirects or mutates protected TDQ state/runtime/policy files.
pub fn mutates_protected_tdq_via_shell(cmd: &str) -> bool {
    let no_comments = strip_unquoted_shell_comments(cmd);
    let parsed = crate::command_parser::ParsedCommand::parse(&no_comments);
    parsed
        .segments
        .iter()
        .any(|seg| segment_mutates_protected_tdq(seg))
}
