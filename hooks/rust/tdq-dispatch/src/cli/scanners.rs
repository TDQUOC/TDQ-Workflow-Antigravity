//! Fast Rust CLI scanners: `mcp-policy`, `domains-route`, `i18n-check`, and `token-budget`.

use crate::cli::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};
use crate::events::pre_tool_use::{
    merge_domain_pack_dir, merge_domain_pack_obj, read_json_object, read_p0_bool,
    read_p1_flag_from_json, EMBEDDED_DOMAIN_PACKS, EMBEDDED_MCP_POLICY_JSON,
};
use ignore::WalkBuilder;
use memchr::memchr;
use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};

fn escape_ascii_json(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    for ch in raw.chars() {
        let c = ch as u32;
        if c <= 0x7F {
            out.push(ch);
        } else if c <= 0xFFFF {
            out.push_str(&format!("\\u{:04x}", c));
        } else {
            let adj = c - 0x1_0000;
            out.push_str(&format!("\\u{:04x}\\u{:04x}", 0xD800 + (adj >> 10), 0xDC00 + (adj & 0x3FF)));
        }
    }
    out
}

fn json_str_list(policy: &Value, key: &str) -> Vec<String> {
    policy
        .get(key)
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str().map(|s| s.trim().to_ascii_lowercase()))
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

fn load_merged_mcp_policy(root: &Path) -> (Value, Value, bool) {
    let baseline: Value = serde_json::from_str(EMBEDDED_MCP_POLICY_JSON)
        .unwrap_or_else(|_| Value::Object(Default::default()));
    let proj_path = root.join("docs").join("tdq").join("mcp-policy.json");
    let Ok(opt) = read_json_object(&proj_path) else {
        return (baseline.clone(), baseline, true);
    };
    let Some(ov) = opt else {
        return (baseline.clone(), baseline, false);
    };
    let Some(ov_obj) = ov.as_object() else {
        return (baseline.clone(), baseline, true);
    };
    let mut merged = baseline.as_object().cloned().unwrap_or_default();
    if let Some(m) = ov_obj.get("mode").and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()) {
        merged.insert("mode".to_string(), Value::String(m.to_ascii_lowercase()));
    }
    for k in ["trusted_servers", "read_prefixes", "write_prefixes"] {
        if let Some(v) = ov_obj.get(k) {
            if !v.is_array() {
                return (baseline.clone(), baseline, true);
            }
            merged.insert(k.to_string(), v.clone());
        }
    }
    for (ak, tk) in [
        ("append_trusted_servers", "trusted_servers"),
        ("append_read_prefixes", "read_prefixes"),
        ("append_write_prefixes", "write_prefixes"),
    ] {
        if let Some(arr) = ov_obj.get(ak).and_then(|v| v.as_array()) {
            let mut cur = merged.get(tk).and_then(|v| v.as_array()).cloned().unwrap_or_default();
            for item in arr {
                if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                    if !cur.iter().any(|e| e.as_str().is_some_and(|x| x.eq_ignore_ascii_case(s))) {
                        cur.push(Value::String(s.to_string()));
                    }
                }
            }
            merged.insert(tk.to_string(), Value::Array(cur));
        }
    }
    if let Some(app) = ov_obj.get("approved_tools").and_then(|v| v.as_object()) {
        let mut base_app = merged.get("approved_tools").and_then(|v| v.as_object()).cloned().unwrap_or_default();
        for (k, v) in app {
            base_app.insert(k.clone(), v.clone());
        }
        merged.insert("approved_tools".to_string(), Value::Object(base_app));
    }
    (Value::Object(merged), baseline, false)
}

fn classify_mcp_tier(server: &str, tool_name: &str, policy: &Value, baseline: &Value) -> &'static str {
    let srv = server.trim().to_ascii_lowercase();
    let tl = tool_name.trim().to_ascii_lowercase();
    let short = tl.strip_prefix(&format!("{}_", srv)).unwrap_or(&tl);
    let writes = json_str_list(policy, "write_prefixes");
    let destr = ["delete", "remove", "drop", "destroy", "exec", "execute", "run", "push", "deploy", "reset"];
    let is_destr = destr.iter().any(|v| short == *v || short.starts_with(v));
    if writes.iter().any(|p| short == p || short.starts_with(p.as_str())) {
        return if is_destr { "destructive" } else { "write" };
    }
    if is_destr {
        return "destructive";
    }
    let trusted = json_str_list(policy, "trusted_servers");
    let base_trusted = json_str_list(baseline, "trusted_servers");
    if (trusted.iter().any(|t| t == &srv) && base_trusted.iter().any(|b| b == &srv)) || srv.contains("lsp") {
        return "read";
    }
    let reads = json_str_list(policy, "read_prefixes");
    if reads.iter().any(|p| short == p || short.starts_with(p.as_str())) {
        return "read";
    }
    "write"
}

/// Evaluate `tdq-dispatch cli mcp-policy check <server> <tool> [--cwd] [--schema-json] [--json]`.
pub fn run_mcp_policy(args: &[String], default_root: &Path) -> i32 {
    if args.first().map(String::as_str) != Some("check") {
        return DELEGATE_EXIT;
    }
    let mut parser = lexopt::Parser::from_args(&args[1..]);
    let (mut pos, mut cwd_arg, mut schema_json, mut as_json) = (Vec::new(), None, None, false);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("cwd") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                cwd_arg = v.to_str().map(str::to_string);
            }
            lexopt::Arg::Long("schema-json") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                schema_json = v.to_str().map(str::to_string);
            }
            lexopt::Arg::Long("json") => as_json = true,
            lexopt::Arg::Value(v) => {
                if let Some(s) = v.to_str() {
                    pos.push(s.to_string());
                }
            }
            _ => return DELEGATE_EXIT,
        }
    }
    if pos.len() != 2 {
        return DELEGATE_EXIT;
    }
    let root = resolve_cli_cwd(cwd_arg.as_deref(), default_root);
    let schema_val: Value = match schema_json {
        Some(ref raw) => serde_json::from_str(raw).unwrap_or_else(|_| Value::Object(Default::default())),
        None => Value::Object(Default::default()),
    };
    let compact = serde_json::to_string(&schema_val).unwrap_or_else(|_| "{}".to_string());
    let sha = format!("{:x}", Sha256::digest(escape_ascii_json(&compact).as_bytes()));
    let (server, tool) = (&pos[0], &pos[1]);
    let (policy, baseline, corrupt) = load_merged_mcp_policy(&root);
    let tier = classify_mcp_tier(server, tool, &policy, &baseline);
    let enabled = read_p0_bool(&root, "mcp_quarantine_enabled", true);
    let pol_mode = policy.get("mode").and_then(|v| v.as_str()).unwrap_or("balanced");
    let srv_low = server.trim().to_ascii_lowercase();
    let trusted = json_str_list(&policy, "trusted_servers");
    let base_trusted = json_str_list(&baseline, "trusted_servers");
    let balanced_ok = pol_mode == "balanced"
        && ((trusted.iter().any(|t| t == &srv_low) && base_trusted.iter().any(|b| b == &srv_low))
            || srv_low.contains("lsp")
            || tier == "read");

    let (decision, reason) = if !enabled {
        ("allow", "mcp_quarantine_disabled".to_string())
    } else if balanced_ok {
        ("allow", "balanced_read_or_trusted".to_string())
    } else if corrupt {
        ("deny", "Project mcp-policy.json is corrupt; write/destructive MCP tool blocked".to_string())
    } else {
        let key = if server == "_" || server.is_empty() { tool.clone() } else { format!("{}::{}", server, tool) };
        let app = policy.get("approved_tools").and_then(|v| v.as_object());
        let matched = app.and_then(|m| m.get(&key).or_else(|| m.get(tool))).and_then(|e| e.get("sha256")).and_then(|v| v.as_str()) == Some(sha.as_str());
        if matched {
            ("allow", "approved_sha256_match".to_string())
        } else {
            ("deny", format!("MCP tool '{}' requires policy approval or schema hash mismatch", key))
        }
    };
    if as_json {
        println!("{}", serde_json::json!({ "decision": decision, "tier": tier, "reason": reason, "sha256": sha }));
    } else {
        println!("{} tier={} reason={}", decision, tier, reason);
    }
    cli_log("mcp-policy", &format!("{} {} -> {}", server, tool, decision));
    if decision == "allow" { 0 } else { 1 }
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
    let mut spaced = String::with_capacity(text.len() + 8);
    let chars: Vec<char> = text.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        let prev = i.checked_sub(1).map(|k| chars[k]);
        let next = chars.get(i + 1).copied();
        if let Some(p) = prev {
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
    if !cur.is_empty() {
        toks.push(cur);
    }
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
                if words.len() > 1 {
                    if !phrases.contains(&words) {
                        phrases.push(words);
                    }
                } else if words.len() == 1 {
                    singles.insert(words[0].clone());
                }
            }
        }
    }
    let mut score = 0;
    let mut matched_pt = HashSet::new();
    let mut unmatched_pt = HashSet::new();
    for pw in &phrases {
        if padded.contains(&format!(" {} ", pw.join(" "))) {
            score += 2;
            for w in pw {
                matched_pt.insert(w.clone());
            }
        } else {
            for w in pw {
                unmatched_pt.insert(w.clone());
            }
        }
    }
    score += singles.iter().filter(|t| raw_set.contains(*t)).count() as i32;
    score += unmatched_pt.iter().filter(|t| !singles.contains(*t) && !matched_pt.contains(*t) && filtered.contains(*t)).count() as i32;
    score
}

/// Execute `domains-route route ...` for ASCII prompts, delegating accented prompts with exit 20.
pub fn run_domains_route(args: &[String], default_root: &Path) -> i32 {
    if args.first().map(String::as_str) != Some("route") {
        return DELEGATE_EXIT;
    }
    let mut parser = lexopt::Parser::from_args(&args[1..]);
    let (mut prompt_val, mut cwd_arg, mut explicit, mut as_json) = (None, None, None, false);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("prompt") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                prompt_val = v.to_str().map(str::to_string);
            }
            lexopt::Arg::Long("cwd") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                cwd_arg = v.to_str().map(str::to_string);
            }
            lexopt::Arg::Long("explicit") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                explicit = v.to_str().map(str::to_string);
            }
            lexopt::Arg::Long("json") => as_json = true,
            lexopt::Arg::Value(v) if prompt_val.is_none() => {
                prompt_val = v.to_str().map(str::to_string);
            }
            _ => return DELEGATE_EXIT,
        }
    }
    let prompt = prompt_val.unwrap_or_default();
    if !prompt.is_ascii() {
        return DELEGATE_EXIT;
    }
    let root = resolve_cli_cwd(cwd_arg.as_deref(), default_root);
    let packs = load_all_domain_packs(&root);
    let cfg_enabled = read_json_object(&root.join("docs").join("tdq").join("config.json"))
        .ok()
        .flatten()
        .and_then(|v| read_p1_flag_from_json(&v, "domain_router_enabled"))
        .unwrap_or(true);
    let (selected_id, reason, scores): (String, String, HashMap<String, i32>) = if !cfg_enabled {
        ("code-build".to_string(), "router_disabled".to_string(), HashMap::new())
    } else if let Some(exp) = explicit.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        if packs.contains_key(exp) {
            (exp.to_string(), "explicit".to_string(), HashMap::new())
        } else {
            ("code-build".to_string(), "unknown_explicit_fallback".to_string(), HashMap::new())
        }
    } else {
        let raw_tokens = tokenize_ascii_routing(&prompt);
        if raw_tokens.is_empty() {
            ("code-build".to_string(), "empty_prompt_fallback".to_string(), HashMap::new())
        } else {
            let padded = format!(" {} ", raw_tokens.join(" "));
            let raw_set: HashSet<String> = raw_tokens.iter().cloned().collect();
            let filtered: HashSet<String> = raw_tokens.iter().filter(|t| !STOP_WORDS.contains(&t.as_str())).cloned().collect();
            let sc: HashMap<String, i32> = packs.iter().map(|(id, p)| (id.clone(), score_domain_pack(p, &padded, &raw_set, &filtered))).collect();
            let top = sc.values().copied().max().unwrap_or(0);
            if top <= 0 {
                ("code-build".to_string(), "no_keyword_match_fallback".to_string(), sc)
            } else {
                let leaders: Vec<&String> = sc.iter().filter(|(_, &v)| v == top).map(|(k, _)| k).collect();
                if leaders.len() == 1 {
                    (leaders[0].clone(), format!("keyword_score={}", top), sc)
                } else {
                    let prio = |id: &str| packs.get(id).and_then(|p| p.get("priority")).and_then(|v| v.as_i64()).unwrap_or(0);
                    let max_p = leaders.iter().map(|id| prio(id)).max().unwrap_or(0);
                    let p_leaders: Vec<&String> = leaders.iter().copied().filter(|id| prio(id) == max_p).collect();
                    if p_leaders.len() == 1 {
                        (p_leaders[0].clone(), "priority_tie_break".to_string(), sc)
                    } else {
                        ("code-build".to_string(), "ambiguous_tie_fallback".to_string(), sc)
                    }
                }
            }
        }
    };
    let Some(pack) = packs.get(&selected_id) else {
        return DELEGATE_EXIT;
    };
    if as_json {
        let mut obj = pack.clone();
        obj.insert("route_reason".to_string(), Value::String(reason));
        obj.insert("router_enabled".to_string(), Value::Bool(cfg_enabled));
        obj.insert("scores".to_string(), serde_json::json!(scores));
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
    let (mut allowed, mut marked, mut inside) = (HashSet::new(), false, false);
    for (idx, line) in lines.iter().enumerate() {
        let n = idx + 1;
        let trimmed = line.trim();
        if trimmed.starts_with("```") {
            inside = if inside { false } else { marked };
            if inside {
                allowed.insert(n);
            }
            marked = false;
            continue;
        }
        if inside {
            allowed.insert(n);
        } else if trimmed.starts_with("<!--") && trimmed.contains("i18n-allow") {
            marked = true;
        } else if !trimmed.is_empty() {
            marked = false;
        }
    }
    allowed
}

/// Execute `i18n-check [--json] <path>...` using `ignore` + fast ASCII byte check.
pub fn run_i18n_check(args: &[String], _default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut as_json, mut paths) = (false, Vec::new());
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("json") => as_json = true,
            lexopt::Arg::Long("kind") => return DELEGATE_EXIT,
            lexopt::Arg::Value(v) => {
                if let Some(s) = v.to_str() {
                    paths.push(s.to_string());
                }
            }
            _ => return DELEGATE_EXIT,
        }
    }
    if paths.is_empty() {
        return 2;
    }
    for p in &paths {
        if !Path::new(p).exists() {
            eprintln!("not found: {}", p);
            return 2;
        }
    }
    let mut files: Vec<PathBuf> = Vec::new();
    let skip_dirs = [".git", "__pycache__", ".venv", "node_modules", "portable_claude", "portable_codex"];
    for root in &paths {
        let mut wb = WalkBuilder::new(root);
        wb.hidden(false).git_ignore(false).git_global(false).git_exclude(false);
        wb.filter_entry(move |ent| {
            if ent.file_type().is_some_and(|ft| ft.is_dir()) {
                let name = ent.file_name().to_str().unwrap_or("");
                return !skip_dirs.contains(&name);
            }
            true
        });
        for dent in wb.build().flatten() {
            let p = dent.path();
            if p.is_file()
                && matches!(
                    p.extension().and_then(|s| s.to_str()),
                    Some("py" | "md" | "json" | "txt")
                )
            {
                files.push(p.to_path_buf());
            }
        }
    }
    files.sort();
    files.dedup();
    let mut findings: Vec<(String, usize, String)> = Vec::new();
    for path in &files {
        let Ok(raw_bytes) = fs::read(path) else { continue; };
        if raw_bytes.iter().all(|&b| b < 128) {
            continue;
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
            let bytes = line.as_bytes();
            let has_vn_lead = memchr(b'\xc3', bytes).is_some()
                || memchr(b'\xc4', bytes).is_some()
                || memchr(b'\xc5', bytes).is_some()
                || memchr(b'\xe1', bytes).is_some();
            if has_vn_lead && line.chars().any(is_vietnamese_char) {
                if is_py {
                    cli_log("i18n-check", "python finding needs tokenizer -> delegate 20");
                    return DELEGATE_EXIT;
                }
                findings.push((path.to_string_lossy().into_owned(), ln, line.trim().to_string()));
            }
        }
    }
    if as_json {
        let json_findings: Vec<Value> = findings
            .iter()
            .map(|(f, l, t)| serde_json::json!({ "file": f, "line": l, "kind": "body", "text": t }))
            .collect();
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({ "scanned": files.len(), "findings": json_findings }))
                .unwrap_or_default()
        );
    } else {
        for (f, l, t) in &findings {
            println!("{}:{}: [body] {}", f, l, t);
        }
        println!("{} Vietnamese line(s) in {} file(s)", findings.len(), files.len());
    }
    if findings.is_empty() { 0 } else { 1 }
}

/// Execute `token-budget --kiem [--goc <dir>]` in pure Rust without spawning Python.
pub fn run_token_budget(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut kiem, mut goc_arg) = (false, None);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("kiem") => kiem = true,
            lexopt::Arg::Long("goc") => {
                let Ok(v) = parser.value() else { return DELEGATE_EXIT; };
                goc_arg = v.to_str().map(str::to_string);
            }
            _ => return DELEGATE_EXIT,
        }
    }
    if !kiem {
        return DELEGATE_EXIT;
    }
    let root = resolve_cli_cwd(goc_arg.as_deref(), default_root);
    let lock_path = root.join("docs").join("tdq").join("token-budget.json");
    if !lock_path.is_file() {
        return 0;
    }
    let lock_val: Map<String, Value> = fs::read_to_string(&lock_path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();

    let mut md_files: Vec<String> = Vec::new();
    let skills_dir = root.join("skills");
    if skills_dir.is_dir() {
        for dent in WalkBuilder::new(&skills_dir).hidden(false).build().flatten() {
            let p = dent.path();
            if p.is_file() && p.extension().and_then(|s| s.to_str()) == Some("md") {
                if let Ok(rel) = p.strip_prefix(&root) {
                    let posix = rel.to_string_lossy().replace('\\', "/");
                    let parts: Vec<&str> = posix.split('/').collect();
                    if parts.len() >= 4 && parts[0] == "skills" && parts[2] == "references" {
                        md_files.push(posix);
                    }
                }
            }
        }
    }
    md_files.sort();
    let mut errors = Vec::new();
    for rel in md_files {
        let full = root.join(rel.replace('/', std::path::MAIN_SEPARATOR_STR));
        let Some(rec) = lock_val.get(&rel).and_then(|v| v.as_object()) else {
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
        if tokens > 3500 {
            errors.push(format!("{}: {} tokens > the cap of 3500 — move the CONDITIONAL part to a sibling file, do not squeeze the law", rel, tokens));
        }
    }
    for err in &errors {
        println!("{}", err);
    }
    if errors.is_empty() { 0 } else { 1 }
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

        assert_eq!(run_mcp_policy(&["check".into(), "tdq-workflow-agy_lsp".into(), "find_symbol".into(), "--json".into()], &tmp), 0);
        assert_eq!(run_domains_route(&["route".into(), "fix react bug".into(), "--json".into()], &tmp), 0);

        let clean_py = tmp.join("clean.py");
        fs::write(&clean_py, "def ok():\n    return 1\n").unwrap();
        assert_eq!(run_i18n_check(&[clean_py.to_string_lossy().into_owned()], &tmp), 0);

        assert_eq!(run_token_budget(&["--kiem".into(), "--goc".into(), tmp.to_string_lossy().into_owned()], &tmp), 0);

        let _ = fs::remove_dir_all(&tmp);
    }
}
