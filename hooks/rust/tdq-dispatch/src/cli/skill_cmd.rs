//! Rust CLI implementation for `tdq skill` (`skill_inventory.py`).

use crate::anti_hang::{resolve_timeout_from_env, run_command_with_timeout_pgid};
use crate::cli::scanners::fold_vietnamese_ascii;
use crate::cli::resolve_cli_cwd;
use crate::lock::atomic_write_file;
use crate::storage::now_iso_utc;
use regex::Regex;
use serde::Serialize;
use serde_json::{Map, Value};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{Duration, UNIX_EPOCH};

const DESC_MAX: usize = 60;
const TRIGGER_TAIL: usize = 50;
const TRIGGER_LOOKBACK: usize = 15;
const FRONTMATTER_MAX_LINES: usize = 120;
const WORKSPACE_DIRS: &[&str] = &[".agents", ".agent", "_agents", "_agent"];
const FRAMEWORK_SKILLS: &[&str] = &["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report", "tdq-setup"];
const KEEP_SOURCES: &[&str] = &["workspace", "project"];
const KEEP_SOURCE_PREFIX: &str = "plugin:tdq-workflow";

fn skill_log(msg: &str) {
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        let ts = now_iso_utc();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] skill_inventory: {}", ts, msg);
    }
}
const FULL_CMD: &str = "python3 scripts/skill_inventory.py --tat-ca";
const USAGE: &str = "Usage: skill_inventory.py [--project <dir>] [--loc <keyword>] [--tat-ca] \
[--json] [--match <query>] [--files <f1,f2>] [--top <N>] \
[--include-framework] [--no-agy-cli] [--claude-dir [<dir>]]";

const DESCRIPTION_STOPWORDS: &[&str] = &[
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "how",
    "i", "in", "is", "it", "its", "of", "on", "or", "that", "the", "this", "to", "use",
    "used", "using", "when", "whenever", "where", "which", "with", "user", "ban", "cho",
    "co", "cua", "de", "khi", "la", "mot", "nhu", "ta", "toi", "trong", "va", "voi",
];

type DomainRule = (&'static str, &'static [&'static str], &'static [&'static str]);

const DOMAIN_TRIGGERS: &[DomainRule] = &[
    ("debug-optimize-lcp", &["lcp", "cwv", "speed", "perf", "performance", "web", "page", "load", "hero"], &["toi uu", "largest contentful paint", "page load", "toc do", "trang web"]),
    ("chrome-devtools", &["chrome", "devtools", "browser", "dom", "network", "console", "web", "perf"], &["trang web", "kiem tra web"]),
    ("a11y-debugging", &["a11y", "accessibility", "aria", "contrast", "wcag", "keyboard", "focus"], &["do tuong phan", "tro nang"]),
    ("cookie-debugging", &["cookie", "cookies", "401", "403", "samesite", "auth", "session", "partitioned"], &["xac thuc", "phien dang nhap"]),
    ("memory-leak-debugging", &["heap", "oom", "leak", "memory", "snapshot", "gc", "ram"], &["memory leak", "tran bo nho", "ro ri bo nho"]),
    ("troubleshooting", &["troubleshoot", "troubleshooting", "connect", "connection", "target"], &["mat ket noi"]),
    ("gemini-api-dev", &["gemini", "genai", "sdk", "multimodal", "tts", "speech", "image", "chat"], &["gemini api", "goi api"]),
    ("gemini-live-api-dev", &["gemini", "live", "realtime", "websocket", "vad", "streaming", "bidirectional"], &["live api", "thoi gian thuc"]),
    ("gemini-omni-flash-api", &["gemini", "omni", "video", "ffmpeg", "flash"], &["tao video", "chinh sua video"]),
    ("gemini-api-cli", &["gemini", "cli", "shell", "tts", "music", "media", "video"], &["gemini cli", "dong lenh"]),
    ("gdocs", &["gdocs", "doc", "docs", "docx", "document", "writer"], &["docs.google.com", "google docs", "van ban", "soan thao"]),
    ("gsheets", &["gsheets", "sheet", "sheets", "spreadsheet", "excel", "xlsx", "csv", "pivot"], &["sheets.google.com", "google sheets", "bang tinh"]),
    ("gslides", &["gslides", "slide", "slides", "deck", "presentation", "pptx"], &["slides.google.com", "google slides", "trinh chieu"]),
    ("gdrive", &["gdrive", "drive", "folder", "folders", "sharing", "permissions"], &["drive.google.com", "google drive", "thu muc"]),
    ("run-workflow", &["workflow", "workflows", "parallel", "fanout", "pipeline", "steps"], &["fan out", "song song", "quy trinh"]),
    ("plugin", &["plugin", "plugins", "bundle", "marketplace"], &["tao plugin", "cai plugin"]),
    ("agy-customizations", &["customization", "customizations", "skill", "skills", "rule", "rules", "hook"], &["tao skill", "tuy chinh"]),
    ("mcp-app-development", &["mcp", "server", "app", "widget"], &["mcp app", "mcp server"]),
    ("generative_ui", &["chart", "diagram", "widget", "html", "svg", "canvas", "dashboard"], &["bieu do", "so do", "giao dien"]),
    ("automation", &["schedule", "scheduled", "cron", "automation", "timer", "recurring", "daemon"], &["dinh ky", "lich trinh", "tu dong"]),
    ("google-antigravity-sdk", &["sdk", "agent", "agents", "multiagent", "orchestrate"], &["antigravity sdk", "tao agent"]),
    ("permissioned-github", &["github", "gh", "pr", "pull", "issue", "repo"], &["tao pr", "push code"]),
    ("tdq-deep", &["deep", "express", "feature", "refactor", "investigate", "request", "slug"], &["deep path", "express lane", "tinh nang moi", "mo request", "chuyen sau", "them tinh nang"]),
    ("tdq-spec", &["spec", "specification", "archify", "ear", "architecture"], &["viet spec", "dac ta", "before after"]),
    ("tdq-plan", &["plan", "milestone", "checkbox", "wave", "benchmark"], &["viet plan", "lap ke hoach", "ke hoach"]),
    ("tdq-qc-report", &["qc", "report", "audit", "verify", "timing"], &["bao cao", "nghiem thu", "kiem thu"]),
    ("tdq-setup", &["setup", "install", "caveman", "rtk", "mcp", "lsp", "graphify"], &["cai dat", "kiem tra moi truong", "cau hinh"]),
];

const EXTENSION_BONUSES: &[(&str, &[&str], i32)] = &[
    (".html", &["debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui", "mcp-app-development"], 2),
    (".htm", &["debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui"], 2),
    (".css", &["debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui"], 2),
    (".scss", &["debug-optimize-lcp", "a11y-debugging"], 2),
    (".jsx", &["debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "mcp-app-development"], 2),
    (".tsx", &["debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "mcp-app-development"], 2),
    (".js", &["memory-leak-debugging", "chrome-devtools", "cookie-debugging"], 2),
    (".ts", &["memory-leak-debugging", "chrome-devtools", "cookie-debugging"], 2),
    (".xlsx", &["gsheets"], 3),
    (".xls", &["gsheets"], 3),
    (".csv", &["gsheets"], 3),
    (".pptx", &["gslides"], 3),
    (".ppt", &["gslides"], 3),
    (".docx", &["gdocs"], 3),
    (".doc", &["gdocs"], 3),
    (".mp4", &["gemini-omni-flash-api", "gemini-api-cli", "gemini-live-api-dev"], 2),
    (".mp3", &["gemini-api-cli", "gemini-live-api-dev"], 2),
    (".wav", &["gemini-api-cli", "gemini-live-api-dev"], 2),
];

#[derive(Debug, Clone, Serialize)]
struct SkillRecord {
    name: String,
    desc: String,
    condensed: String,
    source: String,
    path: String,
    enabled: bool,
    trigger: String,
    globs: Vec<String>,
}

#[derive(Debug, Clone)]
struct FrontmatterMeta {
    name: String,
    description: String,
    trigger: String,
    globs: Vec<String>,
    path: String,
}

#[derive(Debug, Clone, Serialize)]
struct SkillMatch {
    name: String,
    source: String,
    path: String,
    score: i32,
    matched_terms: Vec<String>,
    activation_hint: String,
}

#[derive(Debug, Serialize)]
struct MatchPayload<'a> {
    query: &'a str,
    matches: Vec<SkillMatch>,
}

#[derive(Debug)]
struct SkillOpts {
    project: PathBuf,
    keyword: String,
    show_all: bool,
    as_json: bool,
    match_query: Option<String>,
    files: Vec<String>,
    top: i64,
    include_framework: bool,
    use_agy_cli: bool,
    include_claude: bool,
    claude_dir: Option<String>,
}

fn trigger_regex() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(
            r"(?i)use when|use this|whenever|when the user|trigger|dùng khi|dùng cho|gọi khi|áp dụng khi|khi cần|khi user",
        )
        .expect("valid trigger regex")
    })
}

fn clean_ctrl(text: &str) -> String {
    text.chars().filter(|&ch| ch >= ' ' || ch == '\t').collect()
}

fn unquote_yaml(text: &str) -> String {
    let val = text.trim();
    if val.len() >= 2 {
        let bytes = val.as_bytes();
        if bytes[0] == bytes[bytes.len() - 1] && (bytes[0] == b'"' || bytes[0] == b'\'') {
            let inner = &val[1..val.len() - 1];
            if bytes[0] == b'"' {
                return inner.replace("\\\"", "\"").replace("\\\\", "\\");
            }
            return inner.replace("''", "'");
        }
    }
    val.to_string()
}

fn parse_inline_list(text: &str) -> Vec<String> {
    let mut val = text.trim();
    if val.starts_with('[') && val.ends_with(']') && val.len() >= 2 {
        val = &val[1..val.len() - 1];
    }
    val.split(',')
        .map(|part| clean_ctrl(&unquote_yaml(part)))
        .filter(|item| !item.is_empty())
        .collect()
}

fn read_frontmatter_lines(path: &Path) -> Option<Vec<String>> {
    let raw_bytes = match fs::read(path) {
        Ok(b) => b,
        Err(_) => {
            skill_log(&format!("cannot read {}", path.display()));
            return None;
        }
    };
    let slice = &raw_bytes[..raw_bytes.len().min(32768)];
    let raw = String::from_utf8_lossy(slice);
    let trimmed = raw.trim_start_matches('\u{FEFF}');
    let mut lines: Vec<String> = trimmed
        .lines()
        .take(FRONTMATTER_MAX_LINES)
        .map(String::from)
        .collect();
    if lines.first().is_some_and(|l| l.trim() == "---") {
        lines.remove(0);
    }
    let mut block = Vec::new();
    for line in lines {
        if line.trim() == "---" {
            break;
        }
        block.push(line);
    }
    Some(block)
}

enum YamlVal {
    Scalar(String),
    List(Vec<String>),
}

fn collect_yaml_value(lines: &[String], start_idx: usize, rest: &str) -> (YamlVal, usize) {
    if rest.starts_with('[') && rest.ends_with(']') {
        return (YamlVal::List(parse_inline_list(rest)), start_idx + 1);
    }
    let is_block = matches!(rest, "|" | "|-" | "|+" | ">" | ">-" | ">+");
    let mut parts: Vec<String> = if is_block || rest.is_empty() {
        Vec::new()
    } else {
        vec![rest.to_string()]
    };
    let mut bullets: Vec<String> = Vec::new();
    let mut idx = start_idx + 1;
    while idx < lines.len() {
        let line = &lines[idx];
        let stripped = line.trim();
        if !stripped.is_empty() && !line.starts_with([' ', '\t']) {
            break;
        }
        if let Some(after) = stripped.strip_prefix("- ") {
            bullets.push(clean_ctrl(&unquote_yaml(after)));
        } else if !stripped.is_empty() {
            parts.push(stripped.to_string());
        }
        idx += 1;
    }
    if !bullets.is_empty() {
        return (YamlVal::List(bullets), idx);
    }
    let joined = clean_ctrl(&unquote_yaml(parts.join(" ").trim()));
    (YamlVal::Scalar(joined), idx)
}

fn parse_frontmatter(path: &Path) -> Option<FrontmatterMeta> {
    let lines = read_frontmatter_lines(path)?;
    let mut meta = FrontmatterMeta {
        name: String::new(),
        description: String::new(),
        trigger: String::new(),
        globs: Vec::new(),
        path: String::new(),
    };
    let mut idx = 0;
    while idx < lines.len() {
        let line = &lines[idx];
        if line.starts_with([' ', '\t']) || !line.contains(':') {
            idx += 1;
            continue;
        }
        let (raw_k, raw_v) = line.split_once(':').expect("checked contains :");
        let key = raw_k.trim().to_ascii_lowercase();
        let (val, next_idx) = collect_yaml_value(&lines, idx, raw_v.trim());
        idx = next_idx;
        apply_frontmatter_field(&mut meta, &key, val);
    }
    if meta.name.is_empty() {
        let fallback = path.parent().and_then(|p| p.file_name()).and_then(|n| n.to_str()).unwrap_or("");
        meta.name = clean_ctrl(fallback);
    }
    Some(meta)
}

fn apply_frontmatter_field(meta: &mut FrontmatterMeta, key: &str, val: YamlVal) {
    match (key, val) {
        ("name", YamlVal::Scalar(s)) => meta.name = s,
        ("name", YamlVal::List(v)) => meta.name = v.join(" "),
        ("description", YamlVal::Scalar(s)) => meta.description = s,
        ("description", YamlVal::List(v)) => meta.description = v.join(" "),
        ("trigger", YamlVal::Scalar(s)) => meta.trigger = s,
        ("trigger", YamlVal::List(v)) => meta.trigger = v.join(" "),
        ("globs", YamlVal::List(v)) => meta.globs = v,
        ("globs", YamlVal::Scalar(s)) => meta.globs = parse_inline_list(&s),
        _ => {}
    }
}

fn condense_desc(desc: &str) -> String {
    let text = desc.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    let char_count = text.chars().count();
    if char_count <= DESC_MAX {
        return text;
    }
    let byte_offset = text
        .char_indices()
        .nth(DESC_MAX - TRIGGER_LOOKBACK)
        .map(|(idx, _)| idx)
        .unwrap_or(text.len());
    let Some(found) = trigger_regex().find_at(&text, byte_offset) else {
        return text.chars().take(DESC_MAX).collect();
    };
    let start_chars = text[..found.start()].chars().count();
    let head: String = text.chars().take(DESC_MAX.min(start_chars)).collect();
    let tail: String = text[found.start()..].chars().take(TRIGGER_TAIL).collect();
    format!("{} \u{2026} {}", head.trim_end(), tail)
}

fn is_visible_component(comp: Component<'_>) -> Option<&str> {
    let s = comp.as_os_str().to_str()?;
    if s.starts_with('.') { None } else { Some(s) }
}

fn scan_skill_dir_records(root: &Path) -> Vec<FrontmatterMeta> {
    if !root.is_dir() {
        return Vec::new();
    }
    let mut direct: Vec<PathBuf> = Vec::new();
    let mut synced: Vec<PathBuf> = Vec::new();
    let walker = ignore::WalkBuilder::new(root)
        .hidden(false)
        .git_ignore(false)
        .git_global(false)
        .git_exclude(false)
        .ignore(false)
        .parents(false)
        .max_depth(Some(4))
        .build();
    for entry in walker.flatten() {
        let p = entry.path();
        if !p.is_file() || p.file_name().and_then(|n| n.to_str()) != Some("SKILL.md") {
            continue;
        }
        let Ok(rel) = p.strip_prefix(root) else { continue };
        let comps: Vec<Component<'_>> = rel.components().collect();
        if comps.len() == 2 && is_visible_component(comps[0]).is_some() {
            direct.push(p.to_path_buf());
        } else if comps.len() == 4
            && is_visible_component(comps[0]) == Some("synced")
            && is_visible_component(comps[1]).is_some()
            && is_visible_component(comps[2]).is_some()
        {
            synced.push(p.to_path_buf());
        }
    }
    direct.sort();
    synced.sort();
    collect_unique_frontmatter(direct.into_iter().chain(synced))
}

fn collect_unique_frontmatter(paths: impl Iterator<Item = PathBuf>) -> Vec<FrontmatterMeta> {
    let mut rows = Vec::new();
    let mut seen = HashSet::new();
    for path in paths {
        let Some(mut meta) = parse_frontmatter(&path) else { continue };
        if !seen.insert(meta.name.clone()) {
            continue;
        }
        meta.path = path.to_string_lossy().into_owned();
        rows.push(meta);
    }
    rows
}

fn resolve_home_dir() -> PathBuf {
    let var = if cfg!(windows) {
        env::var_os("USERPROFILE").or_else(|| env::var_os("HOME"))
    } else {
        env::var_os("HOME").or_else(|| env::var_os("USERPROFILE"))
    };
    var.filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}

fn env_path_override(key: &str) -> Option<PathBuf> {
    env::var_os(key)
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
}

fn read_json_value(path: &Path) -> Option<Value> {
    let raw = fs::read_to_string(path).ok()?;
    serde_json::from_str(&raw).ok()
}

fn extract_plugin_map(raw_map: &Map<String, Value>) -> HashMap<String, bool> {
    let mut out = HashMap::new();
    for (pid, val) in raw_map {
        if let Some(b) = val.as_bool() {
            out.insert(pid.clone(), b);
        } else if let Some(obj) = val.as_object() {
            if let Some(en) = obj.get("enabled").and_then(|v| v.as_bool()) {
                out.insert(pid.clone(), en);
            } else if let Some(dis) = obj.get("disabled").and_then(|v| v.as_bool()) {
                out.insert(pid.clone(), !dis);
            }
        }
    }
    out
}

fn config_plugin_overrides(cfg_dir: &Path, plugins_root: &Path) -> HashMap<String, bool> {
    let mut overrides = HashMap::new();
    let candidates = [
        plugins_root.join("state.json"),
        cfg_dir.join("plugins.json"),
        cfg_dir.join("config.json"),
    ];
    for path in candidates {
        let Some(Value::Object(obj)) = read_json_value(&path) else { continue };
        let raw = obj
            .get("plugins")
            .and_then(|v| v.as_object())
            .unwrap_or(&obj);
        overrides.extend(extract_plugin_map(raw));
    }
    overrides
}

fn plugin_manifest_enabled(plugin_dir: &Path) -> bool {
    let manifests = [
        plugin_dir.join("plugin.json"),
        plugin_dir.join(".antigravity-plugin").join("plugin.json"),
        plugin_dir.join(".gemini-plugin").join("plugin.json"),
    ];
    for mpath in manifests {
        let Some(Value::Object(obj)) = read_json_value(&mpath) else { continue };
        if obj.get("disabled").and_then(|v| v.as_bool()) == Some(true)
            || obj.get("enabled").and_then(|v| v.as_bool()) == Some(false)
        {
            return false;
        }
        if obj.get("enabled").and_then(|v| v.as_bool()) == Some(true) {
            return true;
        }
    }
    true
}

fn find_agy_binary() -> Option<PathBuf> {
    let path_var = env::var_os("PATH")?;
    let names: &[&str] = if cfg!(windows) {
        &["agy.exe", "agy.cmd", "agy.bat", "agy"]
    } else {
        &["agy"]
    };
    for dir in env::split_paths(&path_var) {
        for name in names {
            let cand = dir.join(name);
            if cand.is_file() {
                return Some(cand);
            }
        }
    }
    None
}

fn mtime_ns(path: &Path) -> u128 {
    fs::metadata(path)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_nanos())
        .unwrap_or(0)
}

fn plugin_config_signature(cfg_dir: &Path, plugins_root: &Path) -> String {
    let mut parts = vec![
        format!("pr:{}", mtime_ns(plugins_root)),
        format!("st:{}", mtime_ns(&plugins_root.join("state.json"))),
        format!("pj:{}", mtime_ns(&cfg_dir.join("plugins.json"))),
        format!("cj:{}", mtime_ns(&cfg_dir.join("config.json"))),
    ];
    if let Ok(entries) = fs::read_dir(plugins_root) {
        let mut names: Vec<String> = entries
            .flatten()
            .filter_map(|e| e.file_name().into_string().ok())
            .collect();
        names.sort();
        for pid in names {
            parts.push(format!("{}:{}", pid, mtime_ns(&plugins_root.join(&pid).join("plugin.json"))));
        }
    }
    parts.join("|")
}

fn canonical_lossy(path: &Path) -> String {
    let resolved = fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    let s = resolved.to_string_lossy();
    if cfg!(windows) {
        s.strip_prefix(r"\\?\").unwrap_or(&s).to_string()
    } else {
        s.into_owned()
    }
}

fn filter_agy_entries(items: &[Value], home: &Path) -> HashMap<String, bool> {
    let home_real = canonical_lossy(home);
    let prefix = format!("{}{}", home_real.trim_end_matches(['/', '\\']), std::path::MAIN_SEPARATOR);
    let mut status = HashMap::new();
    for entry in items {
        let Some(obj) = entry.as_object() else { continue };
        let Some(name) = obj.get("name").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) else {
            continue;
        };
        if let Some(p_raw) = obj.get("path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
            let p_real = canonical_lossy(Path::new(p_raw));
            let same_or_child = if cfg!(windows) {
                p_real.eq_ignore_ascii_case(&home_real)
                    || p_real.to_ascii_lowercase().starts_with(&prefix.to_ascii_lowercase())
            } else {
                p_real == home_real || p_real.starts_with(&prefix)
            };
            if !same_or_child {
                continue;
            }
        }
        let enabled = obj.get("enabled").and_then(|v| v.as_bool()).unwrap_or(true);
        status.insert(name.to_string(), enabled);
    }
    status
}

fn read_agy_cache(cache_path: &Path, home_real: &str, agy_str: &str, sig: &str) -> Option<HashMap<String, bool>> {
    let Value::Object(obj) = read_json_value(cache_path)? else { return None };
    if obj.get("home").and_then(|v| v.as_str()) != Some(home_real)
        || obj.get("agy_bin").and_then(|v| v.as_str()) != Some(agy_str)
        || obj.get("sig").and_then(|v| v.as_str()) != Some(sig)
    {
        return None;
    }
    let status_obj = obj.get("status")?.as_object()?;
    let mut out = HashMap::new();
    for (k, v) in status_obj {
        if let Some(b) = v.as_bool() {
            out.insert(k.clone(), b);
        }
    }
    Some(out)
}

fn write_agy_cache(cache_path: &Path, home_real: &str, agy_str: &str, sig: &str, status: &HashMap<String, bool>) {
    let status_val: Map<String, Value> = status.iter().map(|(k, v)| (k.clone(), Value::Bool(*v))).collect();
    let payload = serde_json::json!({
        "home": home_real,
        "agy_bin": agy_str,
        "sig": sig,
        "status": status_val,
    });
    if let Ok(text) = serde_json::to_string_pretty(&payload) {
        let _ = atomic_write_file(cache_path, format!("{}\n", text).as_bytes());
    }
}

fn agy_cli_timeout() -> Duration {
    resolve_timeout_from_env(Some("TDQ_AGY_CLI_TIMEOUT_MS"), None, Duration::from_secs(5))
}

fn query_agy_plugins(home: &Path, cfg_dir: &Path, plugins_root: &Path, project: &Path, use_agy_cli: bool) -> HashMap<String, bool> {
    if !use_agy_cli
        || env::var("TDQ_KHONG_CHAM_MAY").as_deref() == Ok("1")
        || env::var("TDQ_NO_AGY_CLI").as_deref() == Ok("1")
    {
        return HashMap::new();
    }
    let Some(agy_bin) = find_agy_binary() else {
        return HashMap::new();
    };
    let home_real = canonical_lossy(home);
    let agy_str = agy_bin.to_string_lossy().into_owned();
    let sig = plugin_config_signature(cfg_dir, plugins_root);
    let cache_path = project.join(".tdq-runtime").join("agy-plugins-cache.json");
    if let Some(cached) = read_agy_cache(&cache_path, &home_real, &agy_str, &sig) {
        return cached;
    }
    let mut cmd = Command::new(&agy_bin);
    cmd.args(["plugin", "list", "--json"]);
    let Ok(out) = run_command_with_timeout_pgid(cmd, agy_cli_timeout(), Duration::from_millis(200)) else {
        skill_log("agy plugin list spawn failed");
        return HashMap::new();
    };
    if out.timed_out || out.exit_code != 0 {
        skill_log(&format!("agy plugin list failed (exit={}, timed_out={})", out.exit_code, out.timed_out));
        return HashMap::new();
    }
    let Ok(Value::Array(items)) = serde_json::from_slice::<Value>(&out.stdout) else {
        return HashMap::new();
    };
    let status = filter_agy_entries(&items, home);
    write_agy_cache(&cache_path, &home_real, &agy_str, &sig, &status);
    status
}

fn agy_plugin_skill_dirs(
    home: &Path,
    cfg_dir: &Path,
    plugins_root: &Path,
    project: &Path,
    use_agy_cli: bool,
) -> Vec<(String, PathBuf)> {
    if !plugins_root.is_dir() {
        return Vec::new();
    }
    let overrides = config_plugin_overrides(cfg_dir, plugins_root);
    let agy_status = query_agy_plugins(home, cfg_dir, plugins_root, project, use_agy_cli);
    let Ok(entries) = fs::read_dir(plugins_root) else {
        return Vec::new();
    };
    let mut pids: Vec<String> = entries
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .collect();
    pids.sort();
    let mut dirs = Vec::new();
    for pid in pids {
        let pdir = plugins_root.join(&pid);
        let sdir = pdir.join("skills");
        if !sdir.is_dir() {
            continue;
        }
        let mut enabled = plugin_manifest_enabled(&pdir);
        if let Some(&ov) = overrides.get(&pid) {
            enabled = ov;
        }
        if let Some(&st) = agy_status.get(&pid) {
            enabled = st;
        }
        if enabled {
            dirs.push((pid, sdir));
        }
    }
    dirs
}

fn legacy_enabled_plugins(home: &Path, project: &Path) -> HashMap<String, bool> {
    let mut merged = HashMap::new();
    let layers = [
        home.join(".claude").join("settings.json"),
        project.join(".claude").join("settings.json"),
        project.join(".claude").join("settings.local.json"),
    ];
    for path in layers {
        let Some(Value::Object(obj)) = read_json_value(&path) else { continue };
        let Some(ep) = obj.get("enabledPlugins").and_then(|v| v.as_object()) else { continue };
        for (k, v) in ep {
            if let Some(b) = v.as_bool() {
                merged.insert(k.clone(), b);
            }
        }
    }
    merged
}

fn legacy_claude_plugin_records(home: &Path, project: &Path, add: &mut dyn FnMut(FrontmatterMeta, &str)) {
    let enabled = legacy_enabled_plugins(home, project);
    let inst_path = home.join(".claude").join("plugins").join("installed_plugins.json");
    let entries = read_json_value(&inst_path)
        .and_then(|v| v.get("plugins").cloned())
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();
    let proj_real = canonical_lossy(project);
    let mut active_keys: Vec<String> = enabled.into_iter().filter(|(_, on)| *on).map(|(k, _)| k).collect();
    active_keys.sort();
    for key in active_keys {
        let Some(Value::Array(list)) = entries.get(&key) else { continue };
        let src = format!("plugin:{}", key.split('@').next().unwrap_or(&key));
        for entry in list {
            let Some(obj) = entry.as_object() else { continue };
            if obj.get("scope").and_then(|v| v.as_str()) == Some("project") {
                let p = obj.get("projectPath").and_then(|v| v.as_str()).unwrap_or("");
                if canonical_lossy(Path::new(p)) != proj_real { continue; }
            }
            let root = obj.get("installPath").and_then(|v| v.as_str()).unwrap_or("");
            for sub in [PathBuf::from(root).join("skills"), PathBuf::from(root).join(".claude").join("skills")] {
                if sub.is_dir() {
                    scan_skill_dir_records(&sub).into_iter().for_each(|m| add(m, &src));
                    break;
                }
            }
        }
    }
}

fn legacy_claude_records(home: &Path, project: &Path, claude_dir: Option<&str>, add: &mut dyn FnMut(FrontmatterMeta, &str)) {
    scan_skill_dir_records(&project.join(".claude").join("skills")).into_iter().for_each(|m| add(m, "project"));
    legacy_claude_plugin_records(home, project, add);
    scan_skill_dir_records(&home.join(".claude").join("skills")).into_iter().for_each(|m| add(m, "user"));
    if let Some(cd) = claude_dir.filter(|s| !s.is_empty()) {
        let sdir = Path::new(cd).join("skills");
        if sdir.is_dir() {
            scan_skill_dir_records(&sdir).into_iter().for_each(|m| add(m, "user"));
        }
    }
}

fn inventory_records(opts: &SkillOpts) -> Vec<SkillRecord> {
    let home = resolve_home_dir();
    let cfg_dir = env_path_override("TDQ_AGY_CONFIG_DIR").unwrap_or_else(|| home.join(".gemini").join("config"));
    let user_skills = env_path_override("TDQ_AGY_USER_SKILLS").unwrap_or_else(|| cfg_dir.join("skills"));
    let plugins_root = env_path_override("TDQ_AGY_PLUGINS_DIR").unwrap_or_else(|| cfg_dir.join("plugins"));
    let builtin_root = env_path_override("TDQ_AGY_BUILTIN_SKILLS")
        .unwrap_or_else(|| home.join(".gemini").join("antigravity").join("builtin").join("skills"));
    let (mut records, mut seen) = (Vec::new(), HashSet::new());
    let mut add = |meta: FrontmatterMeta, source: &str| {
        if !seen.insert((meta.name.clone(), source.to_string())) { return; }
        records.push(SkillRecord {
            name: meta.name,
            condensed: condense_desc(&meta.description),
            desc: meta.description,
            source: source.to_string(),
            path: meta.path,
            enabled: true,
            trigger: meta.trigger,
            globs: meta.globs,
        });
    };
    for ws_dir in WORKSPACE_DIRS {
        scan_skill_dir_records(&opts.project.join(ws_dir).join("skills")).into_iter().for_each(|m| add(m, "workspace"));
    }
    scan_skill_dir_records(&user_skills).into_iter().for_each(|m| add(m, "user"));
    for (pid, sdir) in agy_plugin_skill_dirs(&home, &cfg_dir, &plugins_root, &opts.project, opts.use_agy_cli) {
        let src = format!("plugin:{}", pid);
        scan_skill_dir_records(&sdir).into_iter().for_each(|m| add(m, &src));
    }
    scan_skill_dir_records(&builtin_root).into_iter().for_each(|m| add(m, "builtin"));
    if opts.include_claude || opts.claude_dir.is_some() {
        legacy_claude_records(&home, &opts.project, opts.claude_dir.as_deref(), &mut add);
    }
    records
}

fn normalize_text(text: &str) -> String {
    let folded = fold_vietnamese_ascii(text).to_lowercase();
    folded.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn tokenize_text(text: &str, drop_stopwords: bool) -> Vec<String> {
    let mut spaced = String::with_capacity(text.len() + 8);
    let chars: Vec<char> = text.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        if let Some(p) = i.checked_sub(1).map(|k| chars[k]) {
            let next = chars.get(i + 1).copied();
            let camel = (p.is_ascii_lowercase() || p.is_ascii_digit()) && c.is_ascii_uppercase();
            let acronym = p.is_ascii_uppercase() && c.is_ascii_uppercase() && next.is_some_and(|n| n.is_ascii_lowercase());
            if camel || acronym {
                spaced.push(' ');
            }
        }
        spaced.push(c);
    }
    let folded = fold_vietnamese_ascii(&spaced).to_lowercase();
    let mut toks = Vec::new();
    let mut cur = String::new();
    for b in folded.bytes() {
        if b.is_ascii_lowercase() || b.is_ascii_digit() {
            cur.push(b as char);
        } else if !cur.is_empty() {
            if !drop_stopwords || !DESCRIPTION_STOPWORDS.contains(&cur.as_str()) {
                toks.push(std::mem::take(&mut cur));
            } else {
                cur.clear();
            }
        }
    }
    if !cur.is_empty() && (!drop_stopwords || !DESCRIPTION_STOPWORDS.contains(&cur.as_str())) {
        toks.push(cur);
    }
    toks
}

fn exact_name_requested(name: &str, norm_query: &str) -> bool {
    let target = normalize_text(name);
    if target.is_empty() || norm_query.is_empty() {
        return false;
    }
    let is_ident = |b: u8| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_' || b == b'-';
    let q_bytes = norm_query.as_bytes();
    let mut start = 0;
    while let Some(pos) = norm_query[start..].find(&target) {
        let abs = start + pos;
        let end = abs + target.len();
        let left_ok = abs == 0 || !is_ident(q_bytes[abs - 1]);
        let right_ok = end >= q_bytes.len() || !is_ident(q_bytes[end]);
        if left_ok && right_ok {
            return true;
        }
        start = abs + 1;
    }
    false
}

fn glob_match(pattern: &str, text: &str) -> bool {
    let (p, t): (Vec<char>, Vec<char>) = if cfg!(windows) {
        (pattern.to_lowercase().chars().collect(), text.to_lowercase().chars().collect())
    } else {
        (pattern.chars().collect(), text.chars().collect())
    };
    let (mut pi, mut ti, mut star_p, mut star_t) = (0usize, 0usize, None::<usize>, 0usize);
    while ti < t.len() {
        if pi < p.len() && (p[pi] == '?' || p[pi] == t[ti]) {
            pi += 1;
            ti += 1;
        } else if pi < p.len() && p[pi] == '*' {
            star_p = Some(pi);
            star_t = ti;
            pi += 1;
        } else if let Some(sp) = star_p {
            pi = sp + 1;
            star_t += 1;
            ti = star_t;
        } else {
            return false;
        }
    }
    while pi < p.len() && p[pi] == '*' {
        pi += 1;
    }
    pi == p.len()
}

fn file_bonus(record: &SkillRecord, files: &[String]) -> (i32, Vec<String>) {
    if files.is_empty() {
        return (0, Vec::new());
    }
    let (mut bonus, mut matched, mut seen_ext) = (0, Vec::new(), HashSet::new());
    for raw_path in files {
        let norm_p = raw_path.replace('\\', "/");
        let base = norm_p.rsplit('/').next().unwrap_or(&norm_p);
        if let Some(dot) = base.rfind('.') {
            let ext = base[dot..].to_ascii_lowercase();
            if seen_ext.insert(ext.clone()) {
                if let Some((_, skills, pts)) = EXTENSION_BONUSES.iter().find(|(e, _, _)| *e == ext) {
                    if skills.contains(&record.name.as_str()) {
                        bonus += *pts;
                        matched.push(format!("ext:{}", ext));
                    }
                }
            }
        }
        for pat in &record.globs {
            if glob_match(pat, &norm_p) || glob_match(pat, base) {
                bonus += 3;
                matched.push(format!("glob:{}", pat));
                break;
            }
        }
    }
    (bonus, matched)
}

fn score_record(record: &SkillRecord, q_tokens: &HashSet<String>, norm_query: &str, files: &[String]) -> (i32, Vec<String>) {
    let name_tokens: HashSet<String> = tokenize_text(&record.name, false).into_iter().collect();
    let name_hits: HashSet<String> = q_tokens.intersection(&name_tokens).cloned().collect();

    let (dom_toks, dom_phrases) = DOMAIN_TRIGGERS
        .iter()
        .find(|(n, _, _)| *n == record.name)
        .map(|(_, t, p)| (*t, *p))
        .unwrap_or((&[], &[]));

    let mut trig_tokens: HashSet<String> = tokenize_text(&record.trigger, false).into_iter().collect();
    for &t in dom_toks {
        trig_tokens.insert(t.to_string());
    }
    let mut trig_hits: HashSet<String> = q_tokens.intersection(&trig_tokens).cloned().collect();
    for &phrase in dom_phrases {
        if norm_query.contains(phrase) {
            trig_hits.insert(phrase.to_string());
        }
    }

    let desc_tokens: HashSet<String> = tokenize_text(&record.desc, true).into_iter().collect();
    let desc_hits: HashSet<String> = q_tokens.intersection(&desc_tokens).cloned().collect();

    let (ext_bonus, ext_terms) = file_bonus(record, files);
    let score = 3 * name_hits.len() as i32 + 2 * trig_hits.len() as i32 + desc_hits.len() as i32 + ext_bonus;
    let mut terms: BTreeSet<String> = BTreeSet::new();
    terms.extend(name_hits);
    terms.extend(trig_hits);
    terms.extend(desc_hits);
    terms.extend(ext_terms);
    (score, terms.into_iter().collect())
}

fn source_priority(source: &str) -> i32 {
    match source {
        "workspace" => 0,
        "user" => 1,
        "project" => 2,
        "builtin" => 4,
        _ => 3,
    }
}

fn match_skills<'a>(records: &[SkillRecord], query: &'a str, files: &[String], top: i64, include_framework: bool) -> MatchPayload<'a> {
    let norm_query = normalize_text(query);
    let q_tokens: HashSet<String> = tokenize_text(query, false).into_iter().collect();
    let mut matches = Vec::new();
    for rec in records {
        if !rec.enabled {
            continue;
        }
        if FRAMEWORK_SKILLS.contains(&rec.name.as_str())
            && !include_framework
            && !exact_name_requested(&rec.name, &norm_query)
        {
            continue;
        }
        let (score, terms) = score_record(rec, &q_tokens, &norm_query, files);
        if score <= 0 {
            continue;
        }
        let hint = if rec.path.is_empty() {
            format!("Activate skill {}", rec.name)
        } else {
            format!("Read {} before executing this skill", rec.path)
        };
        matches.push(SkillMatch {
            name: rec.name.clone(),
            source: rec.source.clone(),
            path: rec.path.clone(),
            score,
            matched_terms: terms,
            activation_hint: hint,
        });
    }
    matches.sort_by(|a, b| {
        b.score
            .cmp(&a.score)
            .then_with(|| source_priority(&a.source).cmp(&source_priority(&b.source)))
            .then_with(|| a.name.cmp(&b.name))
    });
    matches.truncate(top.max(1) as usize);
    MatchPayload { query, matches }
}

fn filter_records<'a>(records: &'a [SkillRecord], keyword: &str) -> (Vec<&'a SkillRecord>, usize) {
    let needle = keyword.to_lowercase();
    let needle_kodau = fold_vietnamese_ascii(&needle);
    let mut kept = Vec::new();
    let mut hidden = 0usize;
    for rec in records {
        let protected = KEEP_SOURCES.contains(&rec.source.as_str()) || rec.source.starts_with(KEEP_SOURCE_PREFIX);
        let haystack = format!("{} {}", rec.name, rec.desc).to_lowercase();
        let hay_kodau = fold_vietnamese_ascii(&haystack);
        if protected || haystack.contains(&needle) || (!needle_kodau.is_empty() && hay_kodau.contains(&needle_kodau)) {
            kept.push(rec);
        } else {
            hidden += 1;
        }
    }
    (kept, hidden)
}

fn render_match(result: &MatchPayload<'_>, as_json: bool) {
    if as_json {
        println!("{}", serde_json::to_string_pretty(result).unwrap_or_else(|_| "{}".into()));
        return;
    }
    if result.matches.is_empty() {
        println!("(no matching skills)");
        return;
    }
    for item in &result.matches {
        println!("{} | {} | {} | {} | {}", item.name, item.source, item.score, item.matched_terms.join(", "), item.path);
    }
}

fn render_inventory(records: &[SkillRecord], opts: &SkillOpts) {
    let use_filter = !opts.keyword.is_empty() && !opts.show_all;
    let (kept, hidden): (Vec<&SkillRecord>, usize) = if use_filter {
        let (rows, hid) = filter_records(records, &opts.keyword);
        skill_log(&format!("filtered on {:?} — kept {}, hid {}", opts.keyword, rows.len(), hid));
        (rows, hid)
    } else {
        (records.iter().collect(), 0)
    };
    if opts.as_json {
        let mut obj = Map::new();
        obj.insert("count".into(), Value::from(kept.len()));
        obj.insert("skills".into(), serde_json::to_value(&kept).unwrap_or(Value::Array(Vec::new())));
        if use_filter {
            obj.insert("hidden".into(), Value::from(hidden));
        }
        println!("{}", serde_json::to_string_pretty(&Value::Object(obj)).unwrap_or_else(|_| "{}".into()));
        return;
    }
    if kept.is_empty() {
        println!("(no skill on disk)");
    } else {
        for r in &kept {
            println!("{} | {} | {}", r.name, r.condensed, r.source);
        }
    }
    println!("— The table above holds the active Antigravity skills on disk.");
    println!("— Use `--match \"<query>\" --json` for weighted auto-skill detection.");
    if use_filter {
        println!("— Hid {} skill(s) not matching \"{}\"; see them all: {}", hidden, opts.keyword, FULL_CMD);
    }
}

fn parse_args(args: &[String], default_root: &Path) -> Result<SkillOpts, String> {
    let mut opts = SkillOpts {
        project: resolve_cli_cwd(None, default_root),
        keyword: String::new(),
        show_all: false,
        as_json: false,
        match_query: None,
        files: Vec::new(),
        top: 5,
        include_framework: false,
        use_agy_cli: true,
        include_claude: false,
        claude_dir: None,
    };
    let mut i = 0;
    while i < args.len() {
        let arg = args[i].as_str();
        match arg {
            "--project" if i + 1 < args.len() => { opts.project = PathBuf::from(&args[i + 1]); i += 2; }
            "--loc" if i + 1 < args.len() => { opts.keyword = args[i + 1].clone(); i += 2; }
            "--tat-ca" => { opts.show_all = true; i += 1; }
            "--json" => { opts.as_json = true; i += 1; }
            "--match" if i + 1 < args.len() => { opts.match_query = Some(args[i + 1].clone()); i += 2; }
            "--files" if i + 1 < args.len() => {
                opts.files.extend(args[i + 1].split(',').map(str::trim).filter(|s| !s.is_empty()).map(String::from));
                i += 2;
            }
            "--top" if i + 1 < args.len() => {
                opts.top = args[i + 1].parse::<i64>().map_err(|_| "invalid integer for --top".to_string())?;
                i += 2;
            }
            "--include-framework" => { opts.include_framework = true; i += 1; }
            "--no-agy-cli" => { opts.use_agy_cli = false; i += 1; }
            "--claude-dir" => {
                opts.include_claude = true;
                if i + 1 < args.len() && !args[i + 1].starts_with('-') {
                    opts.claude_dir = Some(args[i + 1].clone());
                    i += 2;
                } else {
                    i += 1;
                }
            }
            _ => return Err(format!("unknown argument: {}", arg)),
        }
    }
    Ok(opts)
}

/// Execute `tdq skill ...` for 4-root skill discovery and weighted auto-detection.
pub fn run_skill_cmd(args: &[String], default_root: &Path) -> i32 {
    let opts = match parse_args(args, default_root) {
        Ok(o) => o,
        Err(err) => {
            eprintln!("{}", err);
            eprintln!("{}", USAGE);
            return 2;
        }
    };
    let records = inventory_records(&opts);
    skill_log(&format!("discovered {} active skill(s)", records.len()));
    if let Some(ref query) = opts.match_query {
        let result = match_skills(&records, query, &opts.files, opts.top, opts.include_framework);
        skill_log(&format!("matched {}/{} skill(s)", result.matches.len(), records.len()));
        render_match(&result, opts.as_json);
        return 0;
    }
    render_inventory(&records, &opts);
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_frontmatter_and_condense_match_python() {
        let tmp = env::temp_dir().join(format!("tdq_skill_fm_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let sdir = tmp.join("complex-skill");
        fs::create_dir_all(&sdir).unwrap();
        let md = sdir.join("SKILL.md");
        fs::write(
            &md,
            "---\nname: \"complex-skill\"\ndescription: >-\n  First line.\n  Second line.\n\
             trigger: |\n  when analyzing\n  custom logs\nglobs:\n  - \"*.log\"\n  - \"logs/*.txt\"\n---\n",
        )
        .unwrap();
        let meta = parse_frontmatter(&md).unwrap();
        assert_eq!(meta.name, "complex-skill");
        assert_eq!(meta.description, "First line. Second line.");
        assert!(meta.trigger.contains("when analyzing"));
        assert_eq!(meta.globs, vec!["*.log", "logs/*.txt"]);
        let long_desc = "A".repeat(55) + " use when debugging LCP on web pages for users";
        let condensed = condense_desc(&long_desc);
        assert!(condensed.contains("\u{2026}"));
        assert!(condensed.contains("use when debugging"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_exact_name_and_glob_matching() {
        assert!(exact_name_requested("tdq-spec", "run tdq-spec for auth"));
        assert!(!exact_name_requested("tdq-spec", "run tdq-spec-extra"));
        assert!(glob_match("*.py", "app/main.py"));
        assert!(!glob_match("*.rs", "app/main.py"));
    }

    #[test]
    fn test_files_do_not_leak_into_query_or_trigger_framework_skill() {
        let records = vec![
            SkillRecord {
                name: "tdq-deep".to_string(),
                desc: "Orchestrate TDQ Express/Deep Path tasks.".to_string(),
                condensed: "Orchestrate TDQ".to_string(),
                source: "plugin:tdq-workflow-agy".to_string(),
                path: "skills/tdq-deep/SKILL.md".to_string(),
                enabled: true,
                trigger: String::new(),
                globs: Vec::new(),
            },
            SkillRecord {
                name: "ws-checker".to_string(),
                desc: "Workspace markdown checker.".to_string(),
                condensed: "Workspace markdown checker.".to_string(),
                source: "workspace".to_string(),
                path: ".agents/skills/ws-checker/SKILL.md".to_string(),
                enabled: true,
                trigger: String::new(),
                globs: vec!["*.md".to_string()],
            },
        ];
        let files = vec!["skills/tdq-deep/SKILL.md".to_string()];
        let res = match_skills(&records, "check markdown docs", &files, 5, false);
        assert!(res.matches.iter().all(|m| m.name != "tdq-deep"));
        assert_eq!(res.matches[0].name, "ws-checker");
        assert!(res.matches[0].matched_terms.contains(&"glob:*.md".to_string()));
    }
}
