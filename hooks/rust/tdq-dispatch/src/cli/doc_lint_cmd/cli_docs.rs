//! CLI documentation and scenario flag validator (`rule_cli_docs`).

use super::{
    file_name_str, lexical_abs_path, re_inline_code, re_slot, report, vi_prose::r16_line_allowed,
    Doc, CLI_DOC_SCENARIO_MAX_LINES,
};
use crate::cli::passthrough::script_for_group;
use regex::Regex;
use std::collections::{HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::OnceLock;

fn cli_doc_scope(path: &str) -> Option<(&'static str, PathBuf)> {
    let norm = lexical_abs_path(Path::new(path)).to_string_lossy().replace('\\', "/");
    for kind in ["scenarios", "bugs"] {
        let marker = format!("/docs/tdq/{}/", kind);
        if let Some(pos) = norm.find(&marker) {
            let root = if pos == 0 {
                PathBuf::from(std::path::MAIN_SEPARATOR_STR)
            } else {
                PathBuf::from(&norm[..pos])
            };
            return Some((kind, root));
        }
    }
    None
}

fn resolve_cli_script(script_name: &str, repo_root: &Path) -> Option<PathBuf> {
    if script_name.contains("..") || script_name.contains('/') || script_name.contains('\\') {
        return None;
    }
    let scripts_dir = repo_root.join("scripts");
    if scripts_dir.is_dir() {
        let cand = scripts_dir.join(script_name);
        return cand.is_file().then_some(cand);
    }
    let plugin_cand = repo_root.join("plugins").join("tdq-workflow-agy").join("scripts").join(script_name);
    if plugin_cand.is_file() {
        return Some(plugin_cand);
    }
    env::current_dir().ok().and_then(|cwd| {
        let c1 = cwd.join("plugins").join("tdq-workflow-agy").join("scripts").join(script_name);
        if c1.is_file() {
            return Some(c1);
        }
        let c2 = cwd.join("scripts").join(script_name);
        c2.is_file().then_some(c2)
    })
}

fn shell_split_tokens(raw: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur = String::new();
    let (mut quote, mut esc) = (None::<char>, false);
    for ch in raw.chars() {
        if esc {
            cur.push(ch);
            esc = false;
            continue;
        }
        match quote {
            Some(q) if ch == q => quote = None,
            Some(_) => if ch == '\\' && quote == Some('"') { esc = true; } else { cur.push(ch); },
            None => match ch {
                '\'' | '"' => quote = Some(ch),
                '\\' => esc = true,
                c if c.is_whitespace() => if !cur.is_empty() { out.push(std::mem::take(&mut cur)); },
                c => cur.push(c),
            },
        }
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

fn tokenize_cli_tail(raw_tail: &str) -> (Option<String>, Vec<String>) {
    static RE_SPLIT: OnceLock<Regex> = OnceLock::new();
    static RE_FLAG: OnceLock<Regex> = OnceLock::new();
    static RE_SUB: OnceLock<Regex> = OnceLock::new();
    let cmd_part = re_slot(&RE_SPLIT, r"\s*(?:&&|\|\||[;|#])\s*").split(raw_tail).next().unwrap_or("");
    let flag_re = re_slot(&RE_FLAG, r"^(--[A-Za-z0-9][A-Za-z0-9-]*)(?:=.*)?$");
    let sub_re = re_slot(&RE_SUB, r"^[A-Za-z0-9][A-Za-z0-9_-]*$");
    let (mut subcommand, mut flags) = (None, Vec::new());
    for tok in shell_split_tokens(cmd_part) {
        if tok.contains("scripts/") && tok.ends_with(".py") {
            break;
        }
        if let Some(cap) = flag_re.captures(&tok) {
            flags.push(cap[1].to_string());
        } else if subcommand.is_none() && flags.is_empty() && sub_re.is_match(&tok) {
            subcommand = Some(tok);
        }
    }
    (subcommand, flags)
}

fn parse_py_flags_static(source: &str) -> (HashSet<String>, bool) {
    static RE_ADD_ARG: OnceLock<Regex> = OnceLock::new();
    static RE_STR_FLAG: OnceLock<Regex> = OnceLock::new();
    static RE_QFLAG: OnceLock<Regex> = OnceLock::new();
    let supports_help = source.contains("argparse") || source.contains("ArgumentParser") || source.contains("--help");
    let has_argparse = source.contains("argparse");
    let add_re = re_slot(&RE_ADD_ARG, r"\badd_argument\(([^)]*)\)");
    let qflag_re = re_slot(&RE_QFLAG, r#"['"](--[A-Za-z0-9][A-Za-z0-9-]*)['"]"#);
    let mut ap_flags = HashSet::new();
    for cap in add_re.captures_iter(source) {
        let mut local: Vec<String> = qflag_re.captures_iter(&cap[1]).map(|c| c[1].to_string()).collect();
        if cap[1].contains("BooleanOptionalAction") {
            for f in local.clone() {
                local.push(format!("--no-{}", &f[2..]));
            }
        }
        ap_flags.extend(local);
    }
    if !ap_flags.is_empty() {
        ap_flags.insert("--help".to_string());
        return (ap_flags, has_argparse);
    }
    let mut str_flags: HashSet<String> = re_slot(&RE_STR_FLAG, r"--[A-Za-z0-9][A-Za-z0-9-]*")
        .find_iter(source)
        .map(|m| m.as_str().to_string())
        .collect();
    if supports_help {
        str_flags.insert("--help".to_string());
    }
    (str_flags, has_argparse)
}

fn probe_help_flags(script_path: &Path, subcommand: Option<&str>) -> HashSet<String> {
    static RE_FLAG: OnceLock<Regex> = OnceLock::new();
    let flag_re = re_slot(&RE_FLAG, r"--[A-Za-z0-9][A-Za-z0-9-]*");
    let cands: &[(&str, &[&str])] = if cfg!(windows) {
        &[("py", &["-3", "-B"]), ("python", &["-B"])]
    } else {
        &[("python3", &["-B"]), ("python", &["-B"])]
    };
    for (prog, prefix) in cands {
        let mut cmd = Command::new(prog);
        cmd.args(*prefix).arg(script_path);
        if let Some(sub) = subcommand {
            cmd.arg(sub);
        }
        cmd.arg("--help").env("TDQ_LOG", "0").stdin(Stdio::null());
        if let Ok(out) = crate::anti_hang::run_command_with_timeout_pgid(
            cmd,
            std::time::Duration::from_secs(10),
            std::time::Duration::from_millis(crate::anti_hang::DEFAULT_KILL_GRACE_MS),
        ) {
            if !out.timed_out {
                let text = format!("{}\n{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
                return flag_re.find_iter(&text).map(|m| m.as_str().to_string()).collect();
            }
        }
    }
    HashSet::new()
}

fn valid_script_flags(
    script_path: &Path,
    subcommand: Option<&str>,
    cache: &mut HashMap<String, (HashSet<String>, bool)>,
) -> (HashSet<String>, bool) {
    let key = format!("{}::{}", script_path.to_string_lossy(), subcommand.unwrap_or(""));
    if let Some(cached) = cache.get(&key) {
        return cached.clone();
    }
    let Ok(source) = fs::read_to_string(script_path) else {
        return (HashSet::new(), false);
    };
    let res = parse_py_flags_static(&source);
    cache.insert(key, res.clone());
    res
}

pub(super) fn tdq_group_extra_flags(group: &str) -> &'static [&'static str] {
    match group {
        "lint" | "doc-lint" => &["--pair", "--help", "--version"],
        "state" | "state-get" | "state-next" => &["--cwd", "--json", "--expect-version", "--help", "--version"],
        "mcp" | "mcp-policy" => &["--cwd", "--json", "--schema-json", "--profile", "--help", "--version"],
        "budget" | "token-budget" => &["--kiem", "--phase1-jit", "--goc", "--help", "--version"],
        "domains" | "domains-route" => &["--prompt", "--explicit", "--json", "--persona", "--cwd", "--role", "--help", "--version"],
        "i18n-check" => &["--kind", "--json", "--help", "--version"],
        _ => &["--cwd", "--json", "--expect-version", "--help", "--version"],
    }
}

fn check_unknown_flags(
    doc: &Doc,
    idx: usize,
    flags: &[String],
    label: &str,
    script_path: &Path,
    subcmd: Option<&str>,
    valid: &mut HashSet<String>,
    has_ap: bool,
    out: &mut Vec<String>,
) {
    let mut probed = false;
    for flag in flags {
        if valid.contains(flag) {
            continue;
        }
        if has_ap && !probed {
            valid.extend(probe_help_flags(script_path, subcmd));
            probed = true;
        }
        if !valid.contains(flag) {
            report(out, doc, idx, "R16", &format!("unknown CLI flag `{}` for `{}`", flag, label));
        }
    }
}

fn validate_tdq_cli_segment(
    doc: &Doc,
    idx: usize,
    seg: &str,
    repo_root: &Path,
    cache: &mut HashMap<String, (HashSet<String>, bool)>,
    out: &mut Vec<String>,
) {
    static RE_TDQ: OnceLock<Regex> = OnceLock::new();
    let Some(cap) = re_slot(&RE_TDQ, r#"(?:^|[\s`"'(|\$])tdq\s+([A-Za-z][A-Za-z0-9_-]*)\b(.*)$"#).captures(seg) else {
        return;
    };
    let group = &cap[1];
    if group.eq_ignore_ascii_case("help") {
        return;
    }
    let Some(script_name) = script_for_group(group) else { return; };
    let (subcmd, flags) = tokenize_cli_tail(&cap[2]);
    let mut valid: HashSet<String> = tdq_group_extra_flags(group).iter().map(|s| (*s).to_string()).collect();
    let Some(script_path) = resolve_cli_script(script_name, repo_root) else {
        report(out, doc, idx, "R16", &format!("referenced script `scripts/{}` does not exist", script_name));
        return;
    };
    let (sflags, has_ap) = valid_script_flags(&script_path, subcmd.as_deref(), cache);
    valid.extend(sflags);
    check_unknown_flags(doc, idx, &flags, &format!("tdq {}", group), &script_path, subcmd.as_deref(), &mut valid, has_ap, out);
}

fn line_cli_segments(line: &str, in_fence: bool) -> Vec<String> {
    if in_fence {
        return vec![line.to_string()];
    }
    let inline_re = re_inline_code();
    let mut segs: Vec<String> = inline_re
        .find_iter(line)
        .map(|m| {
            let s = m.as_str();
            s[1..s.len() - 1].to_string()
        })
        .collect();
    segs.push(inline_re.replace_all(line, " ").into_owned());
    segs
}

fn validate_cli_flags(doc: &Doc, repo_root: &Path, out: &mut Vec<String>) {
    static RE_SCRIPT: OnceLock<Regex> = OnceLock::new();
    let script_re = re_slot(&RE_SCRIPT, r#"(?:^|[\s`"'(|])(?:\./)?scripts/([A-Za-z0-9_.-]+\.py)\b(.*)$"#);
    let mut cache = HashMap::new();
    for (idx, line) in doc.lines.iter().enumerate() {
        for seg in line_cli_segments(line, doc.in_fence[idx]) {
            if let Some(cap) = script_re.captures(&seg) {
                let script_name = &cap[1];
                let (subcmd, flags) = tokenize_cli_tail(&cap[2]);
                let Some(script_path) = resolve_cli_script(script_name, repo_root) else {
                    report(out, doc, idx, "R16", &format!("referenced script `scripts/{}` does not exist", script_name));
                    continue;
                };
                let (mut valid, has_ap) = valid_script_flags(&script_path, subcmd.as_deref(), &mut cache);
                check_unknown_flags(doc, idx, &flags, &format!("scripts/{}", script_name), &script_path, subcmd.as_deref(), &mut valid, has_ap, out);
            } else {
                validate_tdq_cli_segment(doc, idx, &seg, repo_root, &mut cache, out);
            }
        }
    }
}

pub(super) fn rule_cli_docs(doc: &Doc, out: &mut Vec<String>) {
    let Some((kind, repo_root)) = cli_doc_scope(&doc.path) else {
        return;
    };
    if doc.lines.iter().all(|l| l.trim().is_empty()) {
        return;
    }
    if kind == "scenarios" && !r16_line_allowed(&doc.lines, 0) {
        let base = file_name_str(Path::new(&doc.path)).to_lowercase();
        let low = doc.lines.join("\n").to_lowercase();
        let has_markers = low.contains("goal") || low.contains("act") || low.contains("assert");
        if (base != "readme.md" && base != "index.md" || has_markers) && doc.lines.len() > CLI_DOC_SCENARIO_MAX_LINES {
            out.push(format!("{}:1: [R16] scenario has {} lines (> {}) — keep E2E scenarios concise", doc.path, doc.lines.len(), CLI_DOC_SCENARIO_MAX_LINES));
        }
    }
    validate_cli_flags(doc, &repo_root, out);
}
