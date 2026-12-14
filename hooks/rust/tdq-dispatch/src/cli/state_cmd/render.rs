use crate::cli::{resolve_cli_cwd, DELEGATE_EXIT};
use regex::Regex;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::sync::OnceLock;

use super::schema::*;

pub(super) fn abs_clean_path(p: &Path) -> String {
    let joined = if p.is_absolute() {
        p.to_path_buf()
    } else {
        std::env::current_dir().map(|c| c.join(p)).unwrap_or_else(|_| p.to_path_buf())
    };
    let mut out = PathBuf::new();
    for comp in joined.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => {
                out.pop();
            }
            c => out.push(c.as_os_str()),
        }
    }
    let s = out.to_string_lossy();
    s.strip_prefix(r"\\?\").unwrap_or(&s).to_string()
}

pub(super) fn display_project_path(workspace_root: &Path) -> String {
    let clean = abs_clean_path(workspace_root);
    if clean.chars().count() <= 32 {
        return clean;
    }
    let clean_norm = clean.replace('\\', "/");
    let parts: Vec<&str> = clean_norm
        .trim_end_matches('/')
        .split('/')
        .filter(|p| !p.is_empty())
        .collect();
    let mut last_gon = clean_norm.clone();
    for take in [2usize, 1usize] {
        if parts.len() >= take {
            let short = format!("…/{}", parts[parts.len() - take..].join("/"));
            if short.chars().count() <= 32 {
                return short;
            }
            last_gon = short;
        }
    }
    let tail: String = last_gon.chars().rev().take(31).collect::<String>().chars().rev().collect();
    format!("…{}", tail)
}

pub(super) fn resolve_plugin_scripts_dir(cwd: &Path, default_root: &Path) -> Option<PathBuf> {
    if let Ok(pr) = std::env::var("TDQ_PLUGIN_ROOT") {
        let cand = PathBuf::from(pr.trim()).join("scripts");
        if cand.is_dir() {
            return Some(cand);
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(pkg) = exe.parent().and_then(|p| p.parent()) {
            let cand = pkg.join("scripts");
            if cand.is_dir() {
                return Some(cand);
            }
        }
    }
    for base in [cwd, default_root] {
        let cand = base.join("plugins").join("tdq-workflow-agy").join("scripts");
        if cand.is_dir() {
            return Some(cand);
        }
    }
    std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(|h| PathBuf::from(h).join(".gemini/config/plugins/tdq-workflow-agy/scripts"))
        .filter(|p| p.is_dir())
}

pub(super) fn lenh_cho_project(text: &str, cwd: &Path, default_root: &Path) -> String {
    if !text.contains("python3 scripts/") {
        return text.to_string();
    }
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"python3 scripts/([\w.-]+\.py)").unwrap());
    let scripts_dir = resolve_plugin_scripts_dir(cwd, default_root);
    re.replace_all(text, |caps: &regex::Captures<'_>| {
        let name = &caps[1];
        if cwd.join("scripts").join(name).is_file() {
            return caps[0].to_string();
        }
        if let Some(ref dir) = scripts_dir {
            let full = abs_clean_path(&dir.join(name)).replace('\\', "/");
            return format!("python3 \"{}\"", full);
        }
        caps[0].to_string()
    })
    .into_owned()
}


pub(super) fn py_val_or_none(state: &Value, key: &str) -> String {
    match state.get(key) {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => "None".to_string(),
        Some(v) => v.to_string(),
    }
}

pub(super) fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

pub(super) fn echo_state(cmd: &str, state: &Value, want_json: bool, root: &Path) -> i32 {
    if want_json {
        println!("{}", serde_json::to_string_pretty(state).unwrap_or_else(|_| "{}".to_string()));
    } else {
        let mut line = format!(
            "✅ {}: request={} lane={} phase={}",
            cmd,
            py_val_or_none(state, "active_request"),
            py_val_or_none(state, "lane"),
            py_val_or_none(state, "phase")
        );
        if active_req_str(state).is_some() {
            line.push_str(" · ");
            line.push_str(&two_hat_banner_rs(root, state));
        }
        println!("{}", line);
    }
    0
}

pub(super) fn pop_bool_flag(args: &[String], flag: &str) -> (Vec<String>, bool) {
    let mut out = Vec::with_capacity(args.len());
    let mut seen = false;
    for a in args {
        if a == flag {
            seen = true;
        } else {
            out.push(a.clone());
        }
    }
    (out, seen)
}


pub(super) fn sha256_noi_dung(path: &Path) -> std::io::Result<String> {
    let raw = fs::read_to_string(path)?.replace("\r\n", "\n");
    let mut offset = 0usize;
    let mut found = false;
    for line in raw.split_inclusive('\n') {
        if line.starts_with("## ") {
            found = true;
            break;
        }
        offset += line.len();
    }
    let slice = if found { &raw.as_bytes()[offset..] } else { raw.as_bytes() };
    Ok(format!("{:x}", Sha256::digest(slice)))
}

/// Return true when `docs/tdq/.tdq-test.jsonl` has > 2 `tron-bo` runs for `active_req`.
pub(super) fn has_full_suite_overrun_candidate(workspace_root: &Path, active_req: &str) -> bool {
    tron_bo_vuot_counts(workspace_root, active_req).is_some()
}

pub(super) fn tron_bo_vuot_counts(workspace_root: &Path, active_req: &str) -> Option<(usize, usize)> {
    let test_log = workspace_root.join("docs").join("tdq").join(".tdq-test.jsonl");
    let raw = fs::read_to_string(&test_log).ok()?;
    let mut runs = 0usize;
    let mut red = false;
    for line in raw.lines() {
        let Ok(row) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        let action = row.get("action").and_then(|v| v.as_str()).unwrap_or("");
        if row.get("kind").and_then(|v| v.as_str()) == Some("tron-bo")
            && row.get("request").and_then(|v| v.as_str()) == Some(active_req)
            && !matches!(action, "reused" | "joined")
        {
            runs += 1;
            if row.get("ok").and_then(|v| v.as_bool()) == Some(false) {
                red = true;
            }
        }
    }
    let budget = if red { 3 } else { 2 };
    (runs > budget).then_some((runs, budget))
}


pub(super) fn cut_str(val: Option<&Value>, limit: usize) -> String {
    let raw = match val {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => String::new(),
        Some(v) => v.to_string(),
    };
    let text = raw.split_whitespace().collect::<Vec<_>>().join(" ");
    let count = text.chars().count();
    if count <= limit {
        text
    } else {
        let head: String = text.chars().take(limit.saturating_sub(1)).collect();
        format!("{}…", head)
    }
}

pub(super) fn build_next_headline(cwd: &Path, state: &Value, over: Option<(usize, usize)>) -> String {
    let mut head = match active_req_str(state) {
        None => format!("[TDQ:NEXT] no request · phase idle · Project: {}", display_project_path(cwd)),
        Some(r) => {
            let kind_sfx = if effective_work_kind(state, false) == "investigate" { " · kind:inv" } else { "" };
            format!(
                "[TDQ:NEXT] {} · lane {} · phase {} · Project: {}{}",
                r,
                effective_lane(state, false).unwrap_or("?"),
                phase_key(state),
                display_project_path(cwd),
                kind_sfx
            )
        }
    };
    if let Some((runs, budget)) = over {
        head = format!("{} · full suite {}/{}", head, runs, budget);
    }
    head
}

pub(super) fn append_pending_deviations(lines: &mut Vec<String>, pending: &[&Value]) {
    lines.push(format!("Pending spec deviations ({}) — ask the user to approve or reject each:", pending.len()));
    for m in pending.iter().take(3) {
        let id_s = m.get("id").map(|v| v.to_string()).unwrap_or_default();
        lines.push(format!(
            "  #{} {}: {} → measured {} · applied: {}",
            id_s, cut_str(m.get("q"), 8), cut_str(m.get("nguong"), 60),
            cut_str(m.get("do"), 60), cut_str(m.get("chon"), 60)
        ));
    }
    if pending.len() > 3 {
        lines.push(format!("  … +{} more: python3 scripts/tdq_state.py lech list", pending.len() - 3));
    }
    lines.push("  Decide: python3 scripts/tdq_state.py lech duyet|lech bac <id> --by \"<user words>\" · rejected → fix task + set phase=implement".to_string());
}

pub(super) fn render_next_output(cwd: &Path, default_root: &Path, state: &Value, brief: bool) -> String {
    let over = active_req_str(state).and_then(|r| {
        matches!(phase_key(state), "implement" | "qc").then(|| tron_bo_vuot_counts(cwd, r)).flatten()
    });
    let head = build_next_headline(cwd, state, over);
    let pending = pending_deviations(state);
    if brief {
        let out = if pending.is_empty() {
            head
        } else {
            format!("{} · {} pending spec deviation(s) → python3 scripts/tdq_state.py lech list", head, pending.len())
        };
        return lenh_cho_project(&out, cwd, default_root);
    }
    let row = phase_row(state);
    let mut lines = vec![
        head,
        format!("Lean level: {}", normalize_muc_gat(state.get("muc_gat"))),
        format!("QC level: {}", normalize_muc_gat(state.get("muc_qc"))),
        format!("Next: {}", row.action),
        "Command:".to_string(),
        format!("  {}", row.cmd),
        "Checklist (copy into your answer, tick as you go):".to_string(),
    ];
    for item in row.checklist {
        lines.push(format!("- [ ] {}", item));
    }
    lines.push(format!("Done when: {}", row.done_when));
    if let Some((runs, budget)) = over {
        lines.push(format!(
            "Full test suite ran {} times this request (budget {}): between steps run python3 scripts/tdq_test.py vung-cham; the full suite belongs to the QC gates.",
            runs, budget
        ));
    }
    if !pending.is_empty() {
        append_pending_deviations(&mut lines, &pending);
    }
    if !brief && active_req_str(state).is_some() && matches!(phase_key(state), "analyze" | "quick_analyze") {
        if let Some(mem_line) = memory_digest_for_state(cwd, state) {
            lines.push(mem_line);
        }
        if let Some(probes_summary) = crate::storage::read_runtime_probes_summary(cwd) {
            lines.push(format!("Active domain probes: {}", probes_summary));
        }
    }
    lenh_cho_project(&lines.join("\n"), cwd, default_root)
}

/// Execute read-only `state-get [<key>] [--cwd <dir>]`, returning 20 when fallback is required.
pub fn run_state_get(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut cwd_arg, mut key_arg) = (None, None);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("cwd") => {
                let Ok(val) = parser.value() else { return DELEGATE_EXIT; };
                cwd_arg = val.to_str().map(str::to_string);
            }
            lexopt::Arg::Value(v) if key_arg.is_none() => {
                key_arg = v.to_str().map(str::to_string);
            }
            _ => return DELEGATE_EXIT,
        }
    }
    let root = resolve_cli_cwd(cwd_arg.as_deref(), default_root);
    let Some(val) = read_state_v6(&root) else {
        return DELEGATE_EXIT;
    };
    let Some(obj) = val.as_object() else {
        return DELEGATE_EXIT;
    };
    if let Some(key) = key_arg {
        let Some(field) = obj.get(&key) else {
            return DELEGATE_EXIT;
        };
        print_state_field(field);
        return 0;
    }
    println!("{}", serde_json::to_string_pretty(&val).unwrap_or_else(|_| "{}".to_string()));
    0
}

pub(super) fn print_state_field(field: &Value) {
    match field {
        Value::Null => println!(),
        Value::String(s) => println!("{}", s),
        other => println!("{}", serde_json::to_string(other).unwrap_or_default()),
    }
}

/// Execute read-only `state-next --brief [--cwd <dir>]`, returning 20 on full/complex states.
pub fn run_state_next(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut brief, mut cwd_arg) = (false, None);
    while let Ok(Some(arg)) = parser.next() {
        match arg {
            lexopt::Arg::Long("brief") => brief = true,
            lexopt::Arg::Long("cwd") => {
                let Ok(val) = parser.value() else { return DELEGATE_EXIT; };
                cwd_arg = val.to_str().map(str::to_string);
            }
            _ => return DELEGATE_EXIT,
        }
    }
    if !brief {
        return DELEGATE_EXIT;
    }
    let root = resolve_cli_cwd(cwd_arg.as_deref(), default_root);
    let Some(val) = read_state_v6(&root) else {
        return DELEGATE_EXIT;
    };
    let req = val.get("active_request").and_then(|v| v.as_str()).unwrap_or("").trim();
    if req.is_empty() {
        println!("[TDQ:NEXT] no request · phase idle · Project: {}", display_project_path(&root));
        return 0;
    }
    let lane = val.get("lane").and_then(|v| v.as_str()).unwrap_or("");
    let phase = val.get("phase").and_then(|v| v.as_str()).unwrap_or("");
    let work_kind = val.get("work_kind").and_then(|v| v.as_str()).unwrap_or("build");
    if !matches!(lane, "full" | "quick")
        || !matches!(phase, "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report")
        || !matches!(work_kind, "build" | "investigate")
    {
        return DELEGATE_EXIT;
    }
    if matches!(phase, "implement" | "qc") && has_full_suite_overrun_candidate(&root, req) {
        return DELEGATE_EXIT;
    }
    println!("{}", render_next_output(&root, default_root, &val, true));
    0
}

pub(super) fn cmd_get(args: &[String], root: &Path) -> i32 {
    let state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    if let Some(key) = args.first() {
        let Some(field) = state.get(key) else {
            warn_log(&format!("Key not in state: {}", key));
            println!();
            return 0;
        };
        print_state_field(field);
    } else {
        println!("{}", serde_json::to_string_pretty(&state).unwrap_or_else(|_| "{}".to_string()));
    }
    0
}

pub(super) fn cmd_next(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let mut brief = false;
    for arg in args {
        if arg == "--brief" {
            brief = true;
        } else {
            return fail_syntax(&format!("Invalid argument: {}", arg));
        }
    }
    let state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    let _ = effective_phase(&state, true);
    let _ = effective_lane(&state, true);
    let _ = effective_mode(&state, true);
    println!("{}", render_next_output(root, default_root, &state, brief));
    0
}

pub(super) fn cmd_modes(args: &[String], root: &Path) -> i32 {
    let want_json = match args {
        [] => false,
        [a] if a == "--json" => true,
        _ => return fail_syntax(&format!("Invalid argument: {}", args.join(" "))),
    };
    if root.join("scripts").join("tdq_codex.py").exists() {
        return DELEGATE_EXIT;
    }
    let rows = json!([
        {"ma": "main", "nhan": "inline implement", "chon_duoc": true, "ly_do": ""},
        {"ma": "subagent", "nhan": "sub-agent implement", "chon_duoc": true, "ly_do": ""},
        {"ma": "codex", "nhan": "codex implement", "chon_duoc": false, "ly_do": "chưa có tầng CLI Codex (scripts/tdq_codex.py)"}
    ]);
    if want_json {
        println!("{}", serde_json::to_string(&rows).unwrap_or_else(|_| "[]".to_string()));
    } else {
        for r in rows.as_array().unwrap() {
            let ok = r["chon_duoc"].as_bool().unwrap_or(false);
            let dau = if ok { "o" } else { "x" };
            let duoi = if ok {
                String::new()
            } else {
                format!(" — {}", r["ly_do"].as_str().unwrap_or(""))
            };
            println!("[{}] {} · {}{}", dau, r["ma"].as_str().unwrap(), r["nhan"].as_str().unwrap(), duoi);
        }
    }
    0
}

pub(super) fn conv_plugin_cmd(cmd: &str, plugin_root: bool) -> String {
    if !plugin_root {
        return cmd.to_string();
    }
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"python3 scripts/(\S+\.py)").unwrap());
    re.replace_all(cmd, r#"python3 "$${PLUGIN_ROOT}/scripts/$1""#).into_owned()
}

pub(super) fn build_phases_doc_lines(plugin_root: bool) -> Vec<String> {
    let esc = |s: &str| s.replace('|', "\\|");
    let regen = format!(
        "{} phases-doc{} > <file>",
        conv_plugin_cmd("python3 scripts/tdq_state.py", plugin_root),
        if plugin_root { " --plugin-root" } else { "" }
    );
    let mut lines = vec![
        "# TDQ phase table (generated — do NOT hand-edit)".to_string(),
        String::new(),
        format!("Regenerate: `{}`.", regen),
        "Source: the `PHASE_TABLE` constant in `scripts/tdq_state.py`.".to_string(),
        "Whatever phase you stand in, do only that phase's job, then run exactly its command.".to_string(),
        String::new(),
        "| phase | entered when | the single job | command onward | done when | forbidden |".to_string(),
        "|---|---|---|---|---|---|".to_string(),
    ];
    for &name in PHASE_ORDER {
        let row = phase_row_by_key(name);
        let cmd = conv_plugin_cmd(row.cmd, plugin_root);
        lines.push(format!(
            "| `{}` | {} | {} | `{}` | {} | {} |",
            name, esc(row.entry), esc(row.action), esc(&cmd), esc(row.done_when), esc(row.forbidden)
        ));
    }
    lines.extend([
        String::new(),
        "The commands verbatim (copy-paste, no escaping):".to_string(),
        String::new(),
        "```".to_string(),
    ]);
    for &name in PHASE_ORDER {
        lines.push(format!("{}: {}", name, conv_plugin_cmd(phase_row_by_key(name).cmd, plugin_root)));
    }
    lines.extend([
        "```".to_string(),
        String::new(),
        format!("Detailed checklist of the running phase: `{} next`.", conv_plugin_cmd("python3 scripts/tdq_state.py", plugin_root)),
        String::new(),
    ]);
    lines
}

pub(super) fn cmd_phases_doc(args: &[String]) -> i32 {
    let plugin_root = match args {
        [] => false,
        [a] if a == "--plugin-root" => true,
        _ => return fail_syntax(&format!("Invalid argument: {}", args.join(" "))),
    };
    print!("{}", build_phases_doc_lines(plugin_root).join("\n"));
    0
}

