//! Native `tdq verify <M<k>|Q<n>>|--all` CLI handler with authoritative spec-ledger verification.

use crate::anti_hang::{
    record_otel_span, resolve_timeout_from_env, run_command_with_timeout_pgid, OtelSpanRecord,
    DEFAULT_KILL_GRACE_MS, EXIT_STDIN_TIMEOUT,
};
use crate::cli::cli_log;
use crate::sandbox::wrap_sandbox_command;
use crate::storage::{
    capture_worktree_diff_snapshot, compute_cone_diff_sha256_for_entry, now_iso_utc,
    offload_verify_output_to_ccr, read_tdq_state, sha256_hex_bytes, sha256_hex_str,
    spec_ledger_path, verify_ledger_against_state_and_plan, write_spec_ledger_atomic,
    SpecLedger, SpecLedgerEntry, VerifyCcrOffload, WorktreeDiffSnapshot,
};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::env;
use std::fs;
use std::path::Path;
use std::process::Command;
use std::thread;
use std::time::Duration;

const DEFAULT_VERIFY_TIMEOUT_SECS: u64 = 300;
const VERIFY_USAGE: &str =
    "Usage: tdq verify (<M<k>|Q<n>> | --all) [--waiver <id>] [--json] [--cwd <dir>] [--sandbox|--no-sandbox] [--serial] [--no-cache] [--timeout <sec>]";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum SandboxOpt {
    Auto,
    On,
    Off,
}

struct VerifyArgs {
    target_id: Option<String>,
    run_all: bool,
    want_json: bool,
    cwd_arg: Option<String>,
    sandbox: SandboxOpt,
    serial: bool,
    no_cache: bool,
    timeout_secs: Option<u64>,
    waiver_id: Option<String>,
}

fn is_valid_verify_id(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() >= 2
        && matches!(b[0], b'M' | b'm' | b'Q' | b'q')
        && b[1..].iter().all(u8::is_ascii_digit)
}

fn take_kv_val(args: &[String], i: &mut usize, prefix: &str) -> Result<String, i32> {
    let a = args[*i].as_str();
    if a == prefix {
        let Some(v) = args.get(*i + 1) else { eprintln!("Missing value after {}.", prefix); return Err(2); };
        *i += 1;
        return Ok(v.clone());
    }
    Ok(a[prefix.len() + 1..].to_string())
}

fn apply_verify_kv_flag(
    args: &[String],
    i: &mut usize,
    parsed: &mut VerifyArgs,
) -> Result<bool, i32> {
    let a = args[*i].as_str();
    if a == "--cwd" || a.starts_with("--cwd=") {
        parsed.cwd_arg = Some(take_kv_val(args, i, "--cwd")?);
        return Ok(true);
    }
    if a == "--timeout" || a.starts_with("--timeout=") {
        let raw = take_kv_val(args, i, "--timeout")?;
        let Some(v) = raw.parse::<u64>().ok().filter(|&n| n > 0) else {
            eprintln!("Invalid positive integer for --timeout."); return Err(2);
        };
        parsed.timeout_secs = Some(v);
        return Ok(true);
    }
    if a == "--waiver" || a.starts_with("--waiver=") {
        let raw = take_kv_val(args, i, "--waiver")?;
        let trimmed = raw.trim();
        if trimmed.is_empty() { eprintln!("Missing waiver id for --waiver."); return Err(2); }
        parsed.waiver_id = Some(trimmed.to_string());
        return Ok(true);
    }
    Ok(false)
}

fn apply_verify_flag(
    args: &[String],
    i: &mut usize,
    parsed: &mut VerifyArgs,
) -> Result<bool, i32> {
    let a = args[*i].as_str();
    if a == "--cmd" || a.starts_with("--cmd=") {
        eprintln!("Security refusal: --cmd override is forbidden in tdq verify; test_cmd is bound to the approved spec-ledger.");
        return Err(1);
    }
    if matches!(a, "-h" | "--help") {
        println!("{}", VERIFY_USAGE);
        return Err(0);
    }
    match a {
        "--all" => { parsed.run_all = true; Ok(true) }
        "--json" => { parsed.want_json = true; Ok(true) }
        "--sandbox" => { parsed.sandbox = SandboxOpt::On; Ok(true) }
        "--no-sandbox" => { parsed.sandbox = SandboxOpt::Off; Ok(true) }
        "--serial" => { parsed.serial = true; Ok(true) }
        "--no-cache" => { parsed.no_cache = true; Ok(true) }
        _ => apply_verify_kv_flag(args, i, parsed),
    }
}

fn parse_verify_args(args: &[String]) -> Result<VerifyArgs, i32> {
    if args.iter().any(|a| a == "--cmd" || a.starts_with("--cmd=")) {
        eprintln!("Security refusal: --cmd override is forbidden in tdq verify; test_cmd is bound to the approved spec-ledger.");
        return Err(1);
    }
    let mut p = VerifyArgs {
        target_id: None, run_all: false, want_json: false,
        cwd_arg: None, sandbox: SandboxOpt::Auto, serial: false, no_cache: false,
        timeout_secs: None, waiver_id: None,
    };
    let mut i = 0usize;
    while i < args.len() {
        if apply_verify_flag(args, &mut i, &mut p)? {
            i += 1;
            continue;
        }
        let a = args[i].as_str();
        if a.starts_with('-') {
            eprintln!("Unknown flag: {}", a);
            return Err(2);
        }
        if p.target_id.is_some() {
            eprintln!("Unexpected argument: {}", a);
            return Err(2);
        }
        p.target_id = Some(a.trim().to_ascii_uppercase());
        i += 1;
    }
    let valid_combo = match (p.run_all, p.target_id.as_deref(), p.waiver_id.as_deref()) {
        (true, None, None) => true,
        (false, Some(tid), _) => is_valid_verify_id(tid),
        _ => false,
    };
    if !valid_combo {
        eprintln!("{}", VERIFY_USAGE);
        return Err(2);
    }
    Ok(p)
}

fn unwrap_quoted_single_arg(rest: &str) -> Option<String> {
    let t = rest.trim();
    let bytes = t.as_bytes();
    let q = *bytes.first()?;
    if q != b'"' && q != b'\'' {
        return None;
    }
    let mut i = 1usize;
    while i < bytes.len() {
        if q == b'"' && bytes[i] == b'\\' && i + 1 < bytes.len() {
            i += 2;
            continue;
        }
        if bytes[i] == q {
            if t[i + 1..].trim().is_empty() {
                return Some(t[1..i].to_string());
            }
            return None;
        }
        i += 1;
    }
    None
}

/// Normalize outer `sh -c` / `bash -c` / `cmd /C` / `cmd.exe /C` wrappers cleanly.
pub fn normalize_verify_shell_command(raw_cmd: &str) -> String {
    let trimmed = raw_cmd.trim();
    let low = trimmed.to_ascii_lowercase();
    for pfx in ["cmd.exe /c ", "cmd /c "] {
        if low.starts_with(pfx) {
            let rest = trimmed[pfx.len()..].trim();
            if let Some(inner) = unwrap_quoted_single_arg(rest) {
                return inner;
            }
            if !rest.is_empty() {
                return rest.to_string();
            }
        }
    }
    for pfx in ["sh -c ", "bash -c "] {
        if low.starts_with(pfx) {
            let rest = trimmed[pfx.len()..].trim();
            if let Some(inner) = unwrap_quoted_single_arg(rest) {
                return inner;
            }
        }
    }
    trimmed.to_string()
}

fn resolve_verify_timeout(explicit_secs: Option<u64>) -> Duration {
    if let Some(secs) = explicit_secs {
        return Duration::from_secs(secs.max(1));
    }
    resolve_timeout_from_env(
        Some("TDQ_VERIFY_TIMEOUT_MS"),
        Some("TDQ_VERIFY_TIMEOUT_SEC"),
        Duration::from_secs(DEFAULT_VERIFY_TIMEOUT_SECS),
    )
}

fn should_use_sandbox(opt: SandboxOpt) -> bool {
    match opt {
        SandboxOpt::On => true,
        SandboxOpt::Off => false,
        SandboxOpt::Auto => env::var("TDQ_VERIFY_SANDBOX")
            .ok()
            .or_else(|| env::var("TDQ_SANDBOX").ok())
            .is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "auto")),
    }
}

fn sandbox_backend_name(use_sandbox: bool) -> &'static str {
    if !use_sandbox {
        return "none";
    }
    if cfg!(target_os = "macos") {
        return "sandbox-exec";
    }
    if cfg!(target_os = "linux") {
        let on_path = env::var_os("PATH").is_some_and(|pv| {
            env::split_paths(&pv).any(|d| d.join("bwrap").is_file())
        });
        if on_path || Path::new("/usr/bin/bwrap").is_file() {
            return "bwrap";
        }
    }
    "none"
}

fn collapse_unquoted_ws(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    let (mut in_sq, mut in_dq, mut escaped, mut pending_ws) = (false, false, false, false);
    for ch in raw.trim().chars() {
        if escaped {
            if pending_ws && !out.is_empty() { out.push(' '); }
            pending_ws = false;
            out.push(ch);
            escaped = false;
            continue;
        }
        if ch == '\\' && !in_sq {
            if pending_ws && !out.is_empty() { out.push(' '); }
            pending_ws = false;
            out.push(ch);
            escaped = true;
            continue;
        }
        if ch == '\'' && !in_dq { in_sq = !in_sq; }
        else if ch == '"' && !in_sq { in_dq = !in_dq; }
        if !in_sq && !in_dq && ch.is_ascii_whitespace() {
            pending_ws = true;
            continue;
        }
        if pending_ws && !out.is_empty() { out.push(' '); }
        pending_ws = false;
        out.push(ch);
    }
    out.trim().to_string()
}

fn has_stateful_shell_head(seg: &str) -> bool {
    let head = seg.split_whitespace().next().unwrap_or("");
    matches!(
        head,
        "cd" | "export" | "unset" | "set" | "source" | "." | "eval" | "exec"
            | "pushd" | "popd" | "if" | "for" | "while" | "until" | "case"
    )
}

fn scan_safe_and_splits(s: &str) -> Option<Vec<(usize, usize)>> {
    let bytes = s.as_bytes();
    let (mut in_sq, mut in_dq, mut escaped) = (false, false, false);
    let (mut cuts, mut start, mut i) = (Vec::new(), 0usize, 0usize);
    while i < bytes.len() {
        let b = bytes[i];
        if escaped { escaped = false; i += 1; continue; }
        if b == b'\\' && !in_sq { escaped = true; i += 1; continue; }
        if b == b'\'' && !in_dq { in_sq = !in_sq; i += 1; continue; }
        if b == b'"' && !in_sq { in_dq = !in_dq; i += 1; continue; }
        if in_dq && (b == b'`' || (b == b'$' && bytes.get(i + 1) == Some(&b'('))) { return None; }
        if in_sq || in_dq { i += 1; continue; }
        if matches!(b, b';' | b'|' | b'>' | b'<' | b'(' | b')' | b'{' | b'}' | b'`' | b'\n' | b'\r') {
            return None;
        }
        if b == b'$' && bytes.get(i + 1) == Some(&b'(') { return None; }
        if b == b'&' {
            if bytes.get(i + 1) == Some(&b'&') {
                cuts.push((start, i));
                i += 2;
                start = i;
                continue;
            }
            return None;
        }
        i += 1;
    }
    if in_sq || in_dq || escaped { return None; }
    cuts.push((start, bytes.len()));
    Some(cuts)
}

/// Split compound `A && B` command into normalized segments when shell-safe; otherwise return single item.
pub fn split_safe_and_subcommands(raw_cmd: &str) -> Vec<String> {
    let norm = normalize_verify_shell_command(raw_cmd);
    let collapsed = collapse_unquoted_ws(&norm);
    let Some(ranges) = scan_safe_and_splits(&norm) else {
        return vec![collapsed];
    };
    if ranges.len() <= 1 {
        return vec![collapsed];
    }
    let mut segs = Vec::with_capacity(ranges.len());
    for (s, e) in ranges {
        let seg = collapse_unquoted_ws(&norm[s..e]);
        if seg.is_empty() || has_stateful_shell_head(&seg) {
            return vec![collapsed];
        }
        segs.push(seg);
    }
    segs
}

/// Split shell tokens preserving quoted substrings.
pub fn split_shell_words(cmd: &str) -> Vec<String> {
    let (mut out, mut cur) = (Vec::new(), String::new());
    let (mut in_sq, mut in_dq, mut escaped, mut in_tok) = (false, false, false, false);
    for ch in cmd.chars() {
        if escaped { cur.push(ch); escaped = false; in_tok = true; continue; }
        if ch == '\\' && !in_sq { escaped = true; in_tok = true; continue; }
        if ch == '\'' && !in_dq { in_sq = !in_sq; in_tok = true; continue; }
        if ch == '"' && !in_sq { in_dq = !in_dq; in_tok = true; continue; }
        if !in_sq && !in_dq && ch.is_ascii_whitespace() {
            if in_tok { out.push(std::mem::take(&mut cur)); in_tok = false; }
            continue;
        }
        cur.push(ch);
        in_tok = true;
    }
    if in_tok { out.push(cur); }
    out
}

fn is_env_assign_token(tok: &str) -> bool {
    let Some((k, _)) = tok.split_once('=') else { return false };
    !k.is_empty() && k.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
}

/// Strip leading `VAR=val`, `env VAR=val`, and `uv run [flags]` prefixes cleanly.
pub fn strip_env_and_uv_prefix(tokens: &[String]) -> Vec<String> {
    let mut i = 0usize;
    while i < tokens.len() && is_env_assign_token(&tokens[i]) { i += 1; }
    if tokens.get(i).is_some_and(|t| t == "env") {
        i += 1;
        while i < tokens.len() && is_env_assign_token(&tokens[i]) { i += 1; }
    }
    if tokens.get(i).is_some_and(|t| t == "uv") && tokens.get(i + 1).is_some_and(|t| t == "run") {
        i += 2;
        while i < tokens.len() && tokens[i].starts_with('-') {
            if matches!(tokens[i].as_str(), "--with" | "--python" | "-p" | "--directory") {
                i = (i + 2).min(tokens.len());
            } else {
                i += 1;
            }
        }
    }
    tokens[i..].to_vec()
}

/// Skip Python interpreter flags (`-B`, `-X <opt>`, `-u`, `-E`, `-s`, `-O`, etc.) cleanly.
pub fn strip_python_interp_flags(rest: &[String]) -> Result<&[String], String> {
    let mut i = 0usize;
    while i < rest.len() && rest[i].starts_with('-') && !matches!(rest[i].as_str(), "-m" | "-c") {
        if matches!(rest[i].as_str(), "-X" | "-W") {
            if i + 1 >= rest.len() {
                return Err(format!("Python flag {} missing option value.", rest[i]));
            }
            i += 2;
        } else {
            i += 1;
        }
    }
    Ok(&rest[i..])
}

fn is_readonly_python_cmd(rest: &[String]) -> bool {
    let Ok(rest) = strip_python_interp_flags(rest) else { return false };
    let Some(arg) = rest.first().map(String::as_str) else { return false };
    if arg == "-m" {
        return rest.get(1).is_some_and(|m| matches!(m.as_str(), "pytest" | "unittest"));
    }
    let script = arg.replace('\\', "/");
    let fname = script.rsplit('/').next().unwrap_or("");
    match fname {
        "i18n_check.py" | "doc_lint.py" | "tdq_meta_gate.py" | "tdq_test.py" => true,
        "tdq_archify.py" => rest.get(1).is_some_and(|s| matches!(s.as_str(), "verify" | "status" | "--help")),
        "tdq_graphify.py" => rest.get(1).is_some_and(|s| matches!(s.as_str(), "status" | "query" | "--help")),
        "tdq_lsp.py" => rest.get(1).is_some_and(|s| matches!(s.as_str(), "check" | "doctor" | "--help")),
        _ => false,
    }
}

fn is_readonly_tdq_cmd(rest: &[String]) -> bool {
    let idx = usize::from(rest.first().is_some_and(|t| t == "cli"));
    let Some(grp) = rest.get(idx).map(String::as_str) else { return false };
    match grp {
        "lint" | "doc-lint" | "i18n-check" | "budget" | "token-budget" | "readiness" => true,
        "archify" => rest.get(idx + 1).is_some_and(|s| matches!(s.as_str(), "verify" | "status")),
        "graphify" => rest.get(idx + 1).is_some_and(|s| matches!(s.as_str(), "status" | "query")),
        "plan" => rest[idx + 1..].iter().any(|s| matches!(s.as_str(), "--check" | "--check-all")),
        _ => false,
    }
}

/// Classify read-only test/lint/check subcommands safe to execute concurrently.
pub fn is_readonly_verify_subcommand(subcmd: &str) -> bool {
    if scan_safe_and_splits(subcmd).is_none_or(|r| r.len() != 1) {
        return false;
    }
    let raw_tokens = split_shell_words(subcmd);
    if raw_tokens.iter().any(|t| matches!(t.as_str(), "--fix" | "--write" | "--in-place" | "-i")) {
        return false;
    }
    let toks = strip_env_and_uv_prefix(&raw_tokens);
    let Some(prog_raw) = toks.first().map(String::as_str) else { return false };
    let prog = prog_raw.replace('\\', "/");
    let pname = prog.rsplit('/').next().unwrap_or(&prog).to_ascii_lowercase();
    let rest = &toks[1..];
    match pname.as_str() {
        "pytest" | "py.test" | "echo" | "true" | "printf" | "mypy" | "pyright" | "eslint" => true,
        "cargo" => rest.first().is_some_and(|s| matches!(s.as_str(), "test" | "check" | "clippy" | "metadata" | "tree" | "version")),
        "node" => rest.iter().any(|s| matches!(s.as_str(), "--check" | "-c")),
        "ruff" => rest.first().is_some_and(|s| s == "check"),
        "tsc" => rest.iter().any(|s| s == "--noEmit"),
        "python" | "python3" => is_readonly_python_cmd(rest),
        "py" => is_readonly_python_cmd(if rest.first().is_some_and(|s| s == "-3") { &rest[1..] } else { rest }),
        "tdq" | "tdq-dispatch" | "tdq-dispatch-darwin-arm64" | "tdq-dispatch-darwin-x64" | "tdq-dispatch-linux-x86_64" | "tdq-dispatch.exe" => {
            is_readonly_tdq_cmd(rest)
        }
        _ => false,
    }
}

fn run_shell_capture(
    entry_id: &str,
    cmd: &str,
    cwd: &Path,
    timeout: Duration,
    use_sandbox: bool,
) -> (i32, Vec<u8>, bool) {
    let normalized = normalize_verify_shell_command(cmd);
    #[cfg(windows)]
    let mut proc = {
        use std::os::windows::process::CommandExt;
        let mut p = Command::new("cmd");
        p.arg("/S").arg("/C").raw_arg(format!("\"{}\"", normalized));
        p
    };
    #[cfg(not(windows))]
    let mut proc = {
        let mut p = Command::new("sh");
        p.args(["-c", &normalized]);
        p
    };
    proc.current_dir(cwd);
    if use_sandbox {
        proc = match wrap_sandbox_command(proc, cwd, &[]) {
            Ok(w) => w,
            Err(err) => return (1, format!("sandbox setup failed: {err}").into_bytes(), false),
        };
    }
    let timeout_ms = u64::try_from(timeout.as_millis()).unwrap_or(u64::MAX);
    match run_command_with_timeout_pgid(proc, timeout, Duration::from_millis(DEFAULT_KILL_GRACE_MS)) {
        Ok(out) => {
            record_otel_span(cwd, &OtelSpanRecord {
                ts: now_iso_utc(), span: format!("verify:{}", entry_id),
                duration_ms: out.duration_ms, timeout_ms, timed_out: out.timed_out,
                pgid_killed: out.pgid_killed, exit_code: out.exit_code,
            });
            let rc = if out.timed_out { EXIT_STDIN_TIMEOUT } else { out.exit_code };
            (rc, out.combined_output(), out.timed_out)
        }
        Err(err) => (1, format!("failed to spawn shell: {err}").into_bytes(), false),
    }
}

fn verify_result_json(
    target_id: &str,
    rc: i32,
    timed_out: bool,
    sb_backend: &str,
    cached: bool,
    out_sha: &str,
    git_head: &str,
    receipt: Option<&Value>,
    ccr: Option<&VerifyCcrOffload>,
) -> Value {
    let mut obj = json!({
        "ok": rc == 0 && !timed_out,
        "id": target_id,
        "exit": rc,
        "timed_out": timed_out,
        "sandbox": sb_backend,
        "cached": cached,
        "receipt": receipt,
        "output_sha256": out_sha,
        "git_head": git_head,
    });
    if let Some(c) = ccr {
        obj["ccr_id"] = json!(c.id);
        obj["ccr_summary"] = json!(c.summary);
    }
    obj
}

fn emit_verify_output(
    target_id: &str,
    want_json: bool,
    res: &EntryOutcome,
    git_head: &str,
) {
    if want_json {
        let j = verify_result_json(
            target_id, res.rc, res.timed_out, &res.sb_backend, res.cached,
            &res.out_sha, git_head, res.receipt.as_ref(), res.ccr.as_ref(),
        );
        println!("{}", serde_json::to_string(&j).unwrap_or_default());
    } else if res.rc == 0 && !res.timed_out {
        let short_git = if git_head.is_empty() { "none" } else { &git_head[..git_head.len().min(8)] };
        let tag = if res.cached { " (cached)" } else { "" };
        println!("✅ verify {}: exit=0 sha256={} git={}{}", target_id, &res.out_sha[..12], short_git, tag);
    } else {
        eprintln!("❌ verify {}: exit={}{}", target_id, res.rc, if res.timed_out { " (timeout)" } else { "" });
        if let Some(c) = &res.ccr {
            eprintln!("{}", c.summary);
        } else if !res.out_bytes.is_empty() {
            let text = String::from_utf8_lossy(&res.out_bytes);
            let tail_start = text.len().saturating_sub(2000);
            let safe_start = (tail_start..=text.len()).find(|&idx| text.is_char_boundary(idx)).unwrap_or(0);
            eprint!("{}", &text[safe_start..]);
        }
    }
}

struct EntryOutcome {
    id: String,
    rc: i32,
    timed_out: bool,
    sb_backend: String,
    cached: bool,
    out_bytes: Vec<u8>,
    out_sha: String,
    receipt: Option<Value>,
    ccr: Option<VerifyCcrOffload>,
}

fn entry_is_cone_eligible(entry: &SpecLedgerEntry) -> bool {
    !entry.kind.eq_ignore_ascii_case("Q") && !entry.id.to_ascii_uppercase().starts_with('Q')
}

fn resolve_entry_diff_sha(
    cwd: &Path,
    entry: &SpecLedgerEntry,
    snap: Option<&WorktreeDiffSnapshot>,
) -> Result<(bool, Option<String>), String> {
    let is_cone = entry_is_cone_eligible(entry);
    let Some(s) = snap else {
        return Ok((is_cone, None));
    };
    if !is_cone {
        return Ok((false, Some(s.global_diff_sha256.clone())));
    }
    let cone = compute_cone_diff_sha256_for_entry(cwd, &entry.allowed_files, &entry.related_tests, Some(s))
        .ok_or_else(|| format!("Failed to compute cone diff SHA-256 for {}", entry.id))?;
    Ok((true, Some(cone)))
}

fn receipt_sandbox_matches(rec: &serde_json::Map<String, Value>, use_sandbox: bool, sb_backend: &str) -> bool {
    let has_flag = rec.contains_key("use_sandbox") || rec.contains_key("sandbox");
    if !has_flag {
        return false;
    }
    if let Some(v) = rec.get("use_sandbox") {
        if v.as_bool() != Some(use_sandbox) {
            return false;
        }
    }
    if let Some(sv) = rec.get("sandbox") {
        if let Some(b) = sv.as_bool() {
            if b != use_sandbox { return false; }
        } else if let Some(s) = sv.as_str() {
            let ok = if !use_sandbox { matches!(s, "none" | "off") } else { s == sb_backend };
            if !ok { return false; }
        } else {
            return false;
        }
    }
    true
}

fn receipt_core_fresh(
    rec: &serde_json::Map<String, Value>,
    exp_cmd_sha: &str,
    use_sandbox: bool,
    sb_backend: &str,
    in_git: bool,
    git_head: &str,
    is_cone: bool,
    expected_diff_sha: Option<&str>,
) -> bool {
    if !in_git { return false; }
    let Some(exp_diff) = expected_diff_sha.filter(|s| !s.is_empty()) else { return false };
    if rec.get("exit").and_then(Value::as_i64) != Some(0)
        || rec.get("output_sha256").and_then(Value::as_str).is_none_or(str::is_empty)
        || rec.get("cmd_sha256").and_then(Value::as_str) != Some(exp_cmd_sha)
        || !receipt_sandbox_matches(rec, use_sandbox, sb_backend)
        || rec.get("git_head").and_then(Value::as_str).map(str::trim) != Some(git_head)
    {
        return false;
    }
    if is_cone {
        return rec.get("cone_diff_sha256").and_then(Value::as_str).map(str::trim) == Some(exp_diff);
    }
    !rec.contains_key("cone_diff_sha256")
        && rec.get("worktree_diff_sha256").and_then(Value::as_str).map(str::trim) == Some(exp_diff)
}

fn is_entry_receipt_fresh(
    entry: &SpecLedgerEntry,
    use_sandbox: bool,
    sb_backend: &str,
    in_git: bool,
    git_head: &str,
    is_cone: bool,
    expected_diff_sha: Option<&str>,
) -> bool {
    entry.receipt.as_ref().and_then(Value::as_object).is_some_and(|rec| {
        receipt_core_fresh(rec, &entry.cmd_sha256, use_sandbox, sb_backend, in_git, git_head, is_cone, expected_diff_sha)
    })
}

fn is_waiver_receipt_fresh(
    entry: &SpecLedgerEntry,
    fsha: &str,
    waiver_val: &Value,
    use_sandbox: bool,
    sb_backend: &str,
    in_git: bool,
    git_head: &str,
    is_cone: bool,
    expected_diff_sha: Option<&str>,
) -> bool {
    entry.fallback_receipt.as_ref().and_then(Value::as_object).is_some_and(|rec| {
        rec.get("waiver_id").is_some_and(|rv| json_id_eq(rv, waiver_val))
            && receipt_core_fresh(rec, fsha, use_sandbox, sb_backend, in_git, git_head, is_cone, expected_diff_sha)
    })
}

fn scalar_json_id_str(val: &Value) -> Option<String> {
    let s = if let Some(n) = val.as_u64() {
        n.to_string()
    } else if let Some(n) = val.as_i64() {
        n.to_string()
    } else {
        val.as_str()?.trim().to_string()
    };
    (!s.is_empty()).then_some(s)
}

fn json_id_eq(a: &Value, b: &Value) -> bool {
    matches!((scalar_json_id_str(a), scalar_json_id_str(b)), (Some(x), Some(y)) if x == y)
}

fn build_verified_receipt(
    cmd_sha: &str,
    use_sandbox: bool,
    sb_backend: &str,
    out_sha: &str,
    git_head: &str,
    is_cone: bool,
    diff_sha: Option<&str>,
    ccr: Option<&VerifyCcrOffload>,
) -> Value {
    let mut rec = json!({
        "exit": 0,
        "at": now_iso_utc(),
        "cmd_sha256": cmd_sha,
        "use_sandbox": use_sandbox,
        "sandbox": sb_backend,
        "output_sha256": out_sha,
        "git_head": git_head,
    });
    if let Some(d) = diff_sha {
        let key = if is_cone { "cone_diff_sha256" } else { "worktree_diff_sha256" };
        rec[key] = json!(d);
    }
    if let Some(c) = ccr {
        rec["ccr_id"] = json!(c.id);
    }
    rec
}

#[derive(Clone)]
struct SubcmdResult {
    rc: i32,
    out_bytes: Vec<u8>,
    timed_out: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum NodeState {
    Pending,
    Done,
    Skipped,
}

struct DagNode {
    label: String,
    cmd: String,
    readonly: bool,
    state: NodeState,
    result: Option<SubcmdResult>,
}

struct PendingEntryPlan {
    pos: usize,
    id: String,
    is_cone: bool,
    diff_sha: Option<String>,
    steps: Vec<usize>,
    next_step: usize,
    failed: bool,
}

fn intern_dag_node(
    nodes: &mut Vec<DagNode>,
    key_map: &mut HashMap<String, usize>,
    cmd: &str,
    label: &str,
) -> usize {
    let key = sha256_hex_str(cmd);
    if let Some(&idx) = key_map.get(&key) {
        return idx;
    }
    let idx = nodes.len();
    nodes.push(DagNode {
        label: label.to_string(),
        cmd: cmd.to_string(),
        readonly: is_readonly_verify_subcommand(cmd),
        state: NodeState::Pending,
        result: None,
    });
    key_map.insert(key, idx);
    idx
}

fn advance_completed_steps(ep: &mut PendingEntryPlan, nodes: &[DagNode]) {
    while ep.next_step < ep.steps.len() && !ep.failed {
        let u = ep.steps[ep.next_step];
        if nodes[u].state != NodeState::Done {
            break;
        }
        if nodes[u].result.as_ref().is_some_and(|r| r.rc != 0 || r.timed_out) {
            ep.failed = true;
            break;
        }
        ep.next_step += 1;
    }
}

fn collect_ready_nodes(plans: &[PendingEntryPlan], nodes: &[DagNode]) -> (Vec<usize>, Vec<usize>, Vec<usize>) {
    let mut ro_ready = Vec::new();
    let mut ser_ready = Vec::new();
    let mut needed = vec![false; nodes.len()];
    for ep in plans {
        if ep.failed || ep.next_step >= ep.steps.len() {
            continue;
        }
        for pos in ep.next_step..ep.steps.len() {
            let u = ep.steps[pos];
            needed[u] = true;
            if pos == ep.next_step && nodes[u].state == NodeState::Pending {
                if nodes[u].readonly {
                    if !ro_ready.contains(&u) { ro_ready.push(u); }
                } else if !ser_ready.contains(&u) {
                    ser_ready.push(u);
                }
            }
        }
    }
    let orphaned = (0..nodes.len())
        .filter(|&u| nodes[u].state == NodeState::Pending && !needed[u])
        .collect();
    (ro_ready, ser_ready, orphaned)
}

fn run_node_batch(
    nodes: &mut [DagNode],
    batch: &[usize],
    cwd: &Path,
    timeout: Duration,
    use_sandbox: bool,
) {
    if batch.len() <= 1 {
        for &u in batch {
            let (rc, out_bytes, timed_out) = run_shell_capture(&nodes[u].label, &nodes[u].cmd, cwd, timeout, use_sandbox);
            nodes[u].result = Some(SubcmdResult { rc, out_bytes, timed_out });
            nodes[u].state = NodeState::Done;
        }
        return;
    }
    let max_workers = thread::available_parallelism().map(|n| n.get()).unwrap_or(2).clamp(2, 6);
    for chunk in batch.chunks(max_workers) {
        let pairs: Vec<(usize, SubcmdResult)> = thread::scope(|scope| {
            let handles: Vec<_> = chunk
                .iter()
                .map(|&u| {
                    let lbl = nodes[u].label.as_str();
                    let cmd = nodes[u].cmd.as_str();
                    scope.spawn(move || {
                        let (rc, out_bytes, timed_out) = run_shell_capture(lbl, cmd, cwd, timeout, use_sandbox);
                        (u, SubcmdResult { rc, out_bytes, timed_out })
                    })
                })
                .collect();
            handles.into_iter().filter_map(|h| h.join().ok()).collect()
        });
        for (u, res) in pairs {
            nodes[u].result = Some(res);
            nodes[u].state = NodeState::Done;
        }
    }
}

fn execute_dag_nodes(
    plans: &mut [PendingEntryPlan],
    nodes: &mut [DagNode],
    cwd: &Path,
    timeout: Duration,
    use_sandbox: bool,
    serial: bool,
) -> usize {
    let mut executed = 0usize;
    loop {
        for ep in plans.iter_mut() {
            advance_completed_steps(ep, nodes);
        }
        let (ro_ready, ser_ready, orphaned) = collect_ready_nodes(plans, nodes);
        for u in orphaned {
            nodes[u].state = NodeState::Skipped;
        }
        if serial {
            let first = plans.iter()
                .filter(|ep| !ep.failed && ep.next_step < ep.steps.len())
                .map(|ep| ep.steps[ep.next_step])
                .find(|&u| nodes[u].state == NodeState::Pending);
            let Some(u) = first else { break };
            run_node_batch(nodes, &[u], cwd, timeout, use_sandbox);
            executed += 1;
            continue;
        }
        if !ro_ready.is_empty() {
            executed += ro_ready.len();
            run_node_batch(nodes, &ro_ready, cwd, timeout, use_sandbox);
        } else if let Some(&u) = ser_ready.first() {
            run_node_batch(nodes, &[u], cwd, timeout, use_sandbox);
            executed += 1;
        } else {
            break;
        }
    }
    executed
}

fn assemble_entry_outcome(
    ledger: &mut SpecLedger,
    ep: &PendingEntryPlan,
    nodes: &[DagNode],
    cwd: &Path,
    use_sandbox: bool,
    sb_backend: &str,
    git_head: &str,
) -> EntryOutcome {
    let (mut out_bytes, mut rc, mut timed_out) = (Vec::new(), 0i32, false);
    for &u in &ep.steps {
        let Some(res) = nodes[u].result.as_ref() else {
            if rc == 0 { rc = 1; }
            break;
        };
        out_bytes.extend_from_slice(&res.out_bytes);
        if res.rc != 0 || res.timed_out {
            rc = res.rc;
            timed_out = res.timed_out;
            break;
        }
    }
    let out_sha = sha256_hex_bytes(&out_bytes);
    let ccr = offload_verify_output_to_ccr(cwd, &ep.id, &out_bytes);
    let receipt = if rc == 0 && !timed_out {
        let rec = build_verified_receipt(
            &ledger.entries[ep.pos].cmd_sha256, use_sandbox, sb_backend, &out_sha,
            git_head, ep.is_cone, ep.diff_sha.as_deref(), ccr.as_ref(),
        );
        ledger.entries[ep.pos].receipt = Some(rec.clone());
        Some(rec)
    } else {
        None
    };
    cli_log("verify", &format!("verify {} rc={} timed_out={} cached=false output_sha256={}", ep.id, rc, timed_out, &out_sha[..12]));
    EntryOutcome {
        id: ep.id.clone(), rc, timed_out, sb_backend: sb_backend.to_string(),
        cached: false, out_bytes, out_sha, receipt, ccr,
    }
}

fn prepare_verify_plans(
    ledger: &SpecLedger,
    positions: &[usize],
    cwd: &Path,
    snap: Option<&WorktreeDiffSnapshot>,
    use_sandbox: bool,
    sb_backend: &str,
    no_cache: bool,
) -> Result<(BTreeMap<usize, EntryOutcome>, Vec<PendingEntryPlan>, Vec<DagNode>, usize), String> {
    let in_git = snap.is_some();
    let git_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let (mut outcomes, mut plans, mut nodes, mut key_map) = (BTreeMap::new(), Vec::new(), Vec::new(), HashMap::new());
    let mut raw_subcmd_count = 0usize;
    for &pos in positions {
        let entry = &ledger.entries[pos];
        let (is_cone, diff_sha) = resolve_entry_diff_sha(cwd, entry, snap)?;
        if !no_cache && is_entry_receipt_fresh(entry, use_sandbox, sb_backend, in_git, git_head, is_cone, diff_sha.as_deref()) {
            let rec = entry.receipt.clone().unwrap();
            let out_sha = rec.get("output_sha256").and_then(Value::as_str).unwrap_or("").to_string();
            cli_log("verify", &format!("verify {} rc=0 timed_out=false cached=true output_sha256={}", entry.id, &out_sha[..out_sha.len().min(12)]));
            outcomes.insert(pos, EntryOutcome {
                id: entry.id.clone(), rc: 0, timed_out: false, sb_backend: sb_backend.to_string(),
                cached: true, out_bytes: Vec::new(), out_sha, receipt: Some(rec), ccr: None,
            });
            continue;
        }
        let subcmds = split_safe_and_subcommands(&entry.test_cmd);
        raw_subcmd_count += subcmds.len();
        let steps = subcmds.iter().map(|c| intern_dag_node(&mut nodes, &mut key_map, c, &entry.id)).collect();
        plans.push(PendingEntryPlan { pos, id: entry.id.clone(), is_cone, diff_sha, steps, next_step: 0, failed: false });
    }
    Ok((outcomes, plans, nodes, raw_subcmd_count))
}

fn run_verify_positions(
    ledger: &mut SpecLedger,
    positions: &[usize],
    cwd: &Path,
    snap: Option<&WorktreeDiffSnapshot>,
    parsed: &VerifyArgs,
    timeout: Duration,
    use_sandbox: bool,
) -> Result<(Vec<EntryOutcome>, usize, usize, usize), String> {
    let sb_backend = sandbox_backend_name(use_sandbox);
    let git_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let (mut outcomes, mut plans, mut nodes, raw_subcmds) = prepare_verify_plans(
        ledger, positions, cwd, snap, use_sandbox, sb_backend, parsed.no_cache,
    )?;
    let reused = outcomes.len();
    let executed = execute_dag_nodes(&mut plans, &mut nodes, cwd, timeout, use_sandbox, parsed.serial);
    for ep in &plans {
        outcomes.insert(
            ep.pos,
            assemble_entry_outcome(ledger, ep, &nodes, cwd, use_sandbox, sb_backend, git_head),
        );
    }
    let ordered = positions.iter().filter_map(|p| outcomes.remove(p)).collect();
    let deduped = raw_subcmds.saturating_sub(executed);
    Ok((ordered, reused, executed, deduped))
}

fn capture_git_snapshot_fail_closed(cwd: &Path, want_json: bool) -> Result<Option<WorktreeDiffSnapshot>, i32> {
    if !cwd.join(".git").exists() {
        return Ok(None);
    }
    if let Some(snap) = capture_worktree_diff_snapshot(cwd) {
        return Ok(Some(snap));
    }
    let msg = "Failed to compute git worktree diff SHA-256 inside .git repository (fail-closed SPE-6).";
    eprintln!("{msg}");
    if want_json {
        println!("{}", json!({ "ok": false, "exit": 1, "error": msg }));
    }
    Err(1)
}

fn load_verified_ledger(cwd: &Path) -> Result<(String, std::path::PathBuf, SpecLedger), i32> {
    let Some(state) = read_tdq_state(cwd) else {
        eprintln!("No active TDQ request in state.json.");
        return Err(1);
    };
    let Some(slug) = state.active_request.as_deref().map(str::trim).filter(|s| !s.is_empty()) else {
        eprintln!("No active TDQ request in state.json.");
        return Err(1);
    };
    let lpath = spec_ledger_path(cwd, slug);
    if !lpath.is_file() {
        eprintln!("Authoritative spec-ledger not found: {}", lpath.display());
        return Err(1);
    }
    let raw = fs::read_to_string(&lpath).map_err(|e| { eprintln!("Failed to read spec-ledger: {e}"); 1 })?;
    let ledger: SpecLedger = serde_json::from_str(&raw).map_err(|e| { eprintln!("Failed to read spec-ledger: {e}"); 1 })?;
    if let Err(err) = verify_ledger_against_state_and_plan(cwd, &state, &ledger) {
        eprintln!("Spec ledger verification failed: {err}");
        return Err(1);
    }
    Ok((slug.to_string(), lpath, ledger))
}

fn run_verify_all(
    lpath: &Path,
    ledger: &mut SpecLedger,
    cwd: &Path,
    snap: Option<&WorktreeDiffSnapshot>,
    parsed: &VerifyArgs,
    timeout: Duration,
    use_sandbox: bool,
) -> i32 {
    let git_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let positions: Vec<usize> = (0..ledger.entries.len()).collect();
    let (outcomes, reused, executed, deduped) = match run_verify_positions(ledger, &positions, cwd, snap, parsed, timeout, use_sandbox) {
        Ok(ok) => ok,
        Err(err) => {
            eprintln!("{err}");
            if parsed.want_json { println!("{}", json!({ "ok": false, "exit": 1, "error": err })); }
            return 1;
        }
    };
    let passed = outcomes.iter().filter(|o| o.rc == 0 && !o.timed_out).count();
    let failed = outcomes.len().saturating_sub(passed);
    if outcomes.iter().any(|o| !o.cached && o.receipt.is_some()) {
        if let Err(err) = write_spec_ledger_atomic(lpath, ledger) {
            eprintln!("Failed to persist verification receipts: {err}");
            return 1;
        }
    }
    if parsed.want_json {
        let results: Vec<Value> = outcomes.iter().map(|o| {
            verify_result_json(&o.id, o.rc, o.timed_out, &o.sb_backend, o.cached, &o.out_sha, git_head, o.receipt.as_ref(), o.ccr.as_ref())
        }).collect();
        println!("{}", json!({
            "ok": failed == 0, "all": true, "total": outcomes.len(), "passed": passed,
            "failed": failed, "git_head": git_head, "reused_entries": reused,
            "executed_subcommands": executed, "deduped_subcommands": deduped, "results": results,
        }));
    } else if outcomes.is_empty() {
        println!("ℹ️ verify --all: 0 entries in spec-ledger");
    } else {
        for o in &outcomes {
            emit_verify_output(&o.id, false, o, git_head);
        }
    }
    if failed == 0 { 0 } else { 1 }
}

fn find_approved_waiver_id(cwd: &Path, entry_id: &str, wid: &str) -> Result<Value, String> {
    let wid_clean = wid.trim();
    if wid_clean.is_empty() {
        return Err("Missing --waiver id.".to_string());
    }
    let raw = fs::read_to_string(cwd.join("docs/tdq/state.json"))
        .map_err(|e| format!("Failed to read state.json read-only for waiver lookup: {e}"))?;
    let state: Value = serde_json::from_str(&raw).map_err(|e| format!("Invalid state.json: {e}"))?;
    let items = state.get("lech_spec").and_then(Value::as_array)
        .ok_or_else(|| format!("Waiver {} not found in state.json lech_spec.", wid_clean))?;
    let Some(item) = items.iter().find(|it| {
        it.get("id").and_then(scalar_json_id_str).as_deref() == Some(wid_clean)
    }) else {
        return Err(format!("Waiver {} not found in lech_spec.", wid_clean));
    };
    if item.get("trang_thai").and_then(Value::as_str) != Some("duyet") {
        return Err(format!("Waiver {} is not approved (`duyet`).", wid));
    }
    let wk = item.get("waiver_kind").and_then(Value::as_str).unwrap_or("");
    if !matches!(wk, "threshold_delta" | "scope_filter") {
        return Err(format!("Waiver {} has invalid waiver_kind {:?} for verify --waiver.", wid, wk));
    }
    let le = item.get("ledger_entry_id").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty());
    let bound = le == Some(entry_id) || (le.is_none()
        && item.get("kind").and_then(Value::as_str) == Some("metric")
        && item.get("q").and_then(Value::as_str).is_some_and(|q| q.trim().eq_ignore_ascii_case(entry_id)));
    if !bound {
        return Err(format!("Waiver {} is not bound to ledger entry {}.", wid, entry_id));
    }
    Ok(item.get("id").cloned().unwrap_or_else(|| json!(wid)))
}

fn validate_entry_fallback_cmd(entry: &SpecLedgerEntry) -> Result<(String, String), String> {
    let fcmd = entry.fallback_cmd.as_deref().map(str::trim).filter(|s| !s.is_empty())
        .ok_or_else(|| format!("Entry {} has no sealed fallback_cmd in spec-ledger.", entry.id))?;
    let fsha = entry.fallback_cmd_sha256.as_deref().map(str::trim).filter(|s| !s.is_empty())
        .ok_or_else(|| format!("Entry {} has no fallback_cmd_sha256 in spec-ledger.", entry.id))?;
    if sha256_hex_str(fcmd) != fsha {
        return Err(format!("Tampered fallback_cmd_sha256 on entry {}.", entry.id));
    }
    Ok((fcmd.to_string(), fsha.to_string()))
}

fn exec_fallback_subcmds(id: &str, fcmd: &str, cwd: &Path, timeout: Duration, use_sandbox: bool) -> (i32, bool, Vec<u8>) {
    let (mut out_bytes, mut rc, mut timed_out) = (Vec::new(), 0, false);
    for seg in split_safe_and_subcommands(fcmd) {
        let (crc, cob, cto) = run_shell_capture(id, &seg, cwd, timeout, use_sandbox);
        out_bytes.extend_from_slice(&cob);
        if crc != 0 || cto { rc = crc; timed_out = cto; break; }
    }
    (rc, timed_out, out_bytes)
}

fn run_single_waiver(
    ledger: &mut SpecLedger,
    pos: usize,
    wid: &str,
    cwd: &Path,
    snap: Option<&WorktreeDiffSnapshot>,
    parsed: &VerifyArgs,
    timeout: Duration,
    use_sandbox: bool,
) -> Result<(EntryOutcome, bool), String> {
    let sb_backend = sandbox_backend_name(use_sandbox);
    let git_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let entry = &ledger.entries[pos];
    let waiver_val = find_approved_waiver_id(cwd, &entry.id, wid)?;
    let (fcmd, fsha) = validate_entry_fallback_cmd(entry)?;
    let (is_cone, diff_sha) = resolve_entry_diff_sha(cwd, entry, snap)?;
    if !parsed.no_cache && is_waiver_receipt_fresh(entry, &fsha, &waiver_val, use_sandbox, sb_backend, snap.is_some(), git_head, is_cone, diff_sha.as_deref()) {
        let rec = entry.fallback_receipt.clone().unwrap();
        let out_sha = rec.get("output_sha256").and_then(Value::as_str).unwrap_or("").to_string();
        return Ok((EntryOutcome {
            id: entry.id.clone(), rc: 0, timed_out: false, sb_backend: sb_backend.to_string(),
            cached: true, out_bytes: Vec::new(), out_sha, receipt: Some(rec), ccr: None,
        }, false));
    }
    let (rc, timed_out, out_bytes) = exec_fallback_subcmds(&entry.id, &fcmd, cwd, timeout, use_sandbox);
    let out_sha = sha256_hex_bytes(&out_bytes);
    let ccr = offload_verify_output_to_ccr(cwd, &entry.id, &out_bytes);
    let mut receipt = None;
    if rc == 0 && !timed_out {
        let mut rec = build_verified_receipt(&fsha, use_sandbox, sb_backend, &out_sha, git_head, is_cone, diff_sha.as_deref(), ccr.as_ref());
        rec["waiver_id"] = waiver_val;
        ledger.entries[pos].fallback_receipt = Some(rec.clone());
        receipt = Some(rec);
    }
    cli_log("verify", &format!("verify {} --waiver {} rc={} timed_out={} output_sha256={}", ledger.entries[pos].id, wid, rc, timed_out, &out_sha[..12]));
    Ok((EntryOutcome {
        id: ledger.entries[pos].id.clone(), rc, timed_out, sb_backend: sb_backend.to_string(),
        cached: false, out_bytes, out_sha, receipt: receipt.clone(), ccr,
    }, receipt.is_some()))
}

fn execute_waiver_cmd(
    lpath: &Path,
    ledger: &mut SpecLedger,
    pos: usize,
    wid: &str,
    cwd: &Path,
    snap: Option<&WorktreeDiffSnapshot>,
    parsed: &VerifyArgs,
    timeout: Duration,
    use_sandbox: bool,
) -> i32 {
    let git_head = snap.map(|s| s.git_head.as_str()).unwrap_or("");
    let tid = ledger.entries[pos].id.clone();
    let (outcome, persist) = match run_single_waiver(ledger, pos, wid, cwd, snap, parsed, timeout, use_sandbox) {
        Ok(res) => res,
        Err(err) => {
            eprintln!("{err}");
            if parsed.want_json { println!("{}", json!({ "ok": false, "exit": 1, "error": err })); }
            return 1;
        }
    };
    if persist {
        if let Err(err) = write_spec_ledger_atomic(lpath, ledger) {
            eprintln!("Failed to persist fallback receipt: {err}");
            return 1;
        }
    }
    emit_verify_output(&tid, parsed.want_json, &outcome, git_head);
    if outcome.rc == 0 && !outcome.timed_out { 0 } else { 1 }
}

/// Execute `tdq verify (<M<k>|Q<n>> | --all) [--waiver <id>] [--json] [--cwd <dir>] [--sandbox|--no-sandbox] [--serial] [--no-cache]`.
pub fn run_verify_cmd(args: &[String], default_root: &Path) -> i32 {
    let parsed = match parse_verify_args(args) { Ok(a) => a, Err(rc) => return rc };
    let cwd = crate::cli::resolve_cli_cwd(parsed.cwd_arg.as_deref(), default_root);
    let (slug, lpath, mut ledger) = match load_verified_ledger(&cwd) { Ok(ok) => ok, Err(rc) => return rc };
    let snap = match capture_git_snapshot_fail_closed(&cwd, parsed.want_json) { Ok(s) => s, Err(rc) => return rc };
    let timeout = resolve_verify_timeout(parsed.timeout_secs);
    let use_sandbox = should_use_sandbox(parsed.sandbox);
    if parsed.run_all {
        return run_verify_all(&lpath, &mut ledger, &cwd, snap.as_ref(), &parsed, timeout, use_sandbox);
    }
    let target_id = parsed.target_id.as_deref().unwrap_or("");
    let Some(pos) = ledger.entries.iter().position(|e| e.id == target_id) else {
        eprintln!("Entry {} not found in spec-ledger-{}.json.", target_id, slug);
        return 1;
    };
    if let Some(wid) = parsed.waiver_id.as_deref() {
        return execute_waiver_cmd(&lpath, &mut ledger, pos, wid, &cwd, snap.as_ref(), &parsed, timeout, use_sandbox);
    }
    let git_head = snap.as_ref().map(|s| s.git_head.as_str()).unwrap_or("");
    let (mut outcomes, _, _, _) = match run_verify_positions(&mut ledger, &[pos], &cwd, snap.as_ref(), &parsed, timeout, use_sandbox) {
        Ok(ok) => ok,
        Err(err) => {
            eprintln!("{err}");
            if parsed.want_json { println!("{}", json!({ "ok": false, "exit": 1, "error": err })); }
            return 1;
        }
    };
    let outcome = outcomes.remove(0);
    if !outcome.cached && outcome.receipt.is_some() {
        if let Err(err) = write_spec_ledger_atomic(&lpath, &ledger) {
            eprintln!("Failed to persist verification receipt: {err}");
            return 1;
        }
    }
    emit_verify_output(target_id, parsed.want_json, &outcome, git_head);
    if outcome.rc == 0 && !outcome.timed_out { 0 } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::storage::{canonical_plan_sha256, mint_spec_ledger, read_spec_ledger};

    #[test]
    fn test_verify_rejects_cmd_override_and_records_receipt() {
        assert_eq!(parse_verify_args(&["M1".into(), "--cmd".into(), "true".into()]).err(), Some(1));
        assert_eq!(parse_verify_args(&["M1".into(), "--cmd=true".into()]).err(), Some(1));

        let tmp = std::env::temp_dir().join(format!("tdq_verify_cmd_t_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let slug = "2026-12-14-0200-v";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(
            tmp.join(&plan_rel),
            "- [ ] **T1.1** pass\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `echo ok`\n\n## Definition of Done\n- [ ] Q1 fail — `exit 1`\n",
        )
        .unwrap();
        let plan_sha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core_sha) = mint_spec_ledger(&tmp, slug, &plan_rel, &plan_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6,
                "active_request": slug,
                "plan_approved": true,
                "plan_file": plan_rel,
                "plan_sha256": plan_sha,
                "plan_descriptor": {"spec_ledger_sha256": core_sha}
            })
            .to_string(),
        )
        .unwrap();

        assert_eq!(run_verify_cmd(&["M1".into(), "--json".into()], &tmp), 0);
        assert_eq!(run_verify_cmd(&["Q1".into(), "--json".into()], &tmp), 1);
        assert!(strip_python_interp_flags(&["-B".into(), "-X".into(), "utf8".into(), "-u".into(), "-E".into(), "-s".into(), "-O".into(), "s.py".into()]).is_ok());
        assert!(strip_python_interp_flags(&["-X".into()]).is_err());
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert_eq!(ledger.entries.iter().find(|e| e.id == "M1").unwrap().receipt.as_ref().unwrap()["exit"], 0);
        assert!(ledger.entries.iter().find(|e| e.id == "Q1").unwrap().receipt.is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_verify_waiver_runs_sealed_fallback_read_only_state() {
        assert_eq!(parse_verify_args(&["M1".into(), "--waiver".into(), "1".into(), "--cmd".into(), "echo ok".into()]).err(), Some(1));
        assert_eq!(parse_verify_args(&["--all".into(), "--waiver".into(), "1".into()]).err(), Some(2));
        let tmp = std::env::temp_dir().join(format!("tdq_verify_waiver_t_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let slug = "2026-12-15-2100-vw";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(tmp.join(&plan_rel), "- [ ] **T1.1** fail\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `exit 1`\n  - Dự phòng: `echo fallback-ok`\n").unwrap(); // i18n-allow
        let plan_sha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core_sha) = mint_spec_ledger(&tmp, slug, &plan_rel, &plan_sha).unwrap();
        let state_obj = json!({
            "schema_version": 6, "active_request": slug, "plan_approved": true, "plan_file": plan_rel, "plan_sha256": plan_sha,
            "plan_descriptor": {"spec_ledger_sha256": core_sha},
            "lech_spec": [{"id": 1, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"}]
        });
        let st_bytes = state_obj.to_string().into_bytes();
        fs::write(tmp.join("docs/tdq/state.json"), &st_bytes).unwrap();
        assert_eq!(run_verify_cmd(&["M1".into(), "--waiver".into(), "1".into(), "--json".into()], &tmp), 0);
        assert_eq!(fs::read(tmp.join("docs/tdq/state.json")).unwrap(), st_bytes);
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert_eq!(ledger.entries[0].fallback_receipt.as_ref().unwrap()["exit"], 0);
        assert_eq!(ledger.entries[0].fallback_receipt.as_ref().unwrap()["waiver_id"], 1);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_verify_all_shell_normalization_sandbox_and_timeout() {
        assert_eq!(normalize_verify_shell_command("sh -c \"echo ok\""), "echo ok");
        assert_eq!(normalize_verify_shell_command("cmd /C \"echo ok\""), "echo ok");
        assert_eq!(normalize_verify_shell_command("cmd.exe /c echo a && echo b"), "echo a && echo b");
        assert_eq!(normalize_verify_shell_command("sh -c \"echo 1\" && echo 2"), "sh -c \"echo 1\" && echo 2");
        assert_eq!(parse_verify_args(&["--all".into(), "M1".into()]).err(), Some(2));

        let tmp = std::env::temp_dir().join(format!("tdq_verify_all_t_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let slug = "2026-12-14-0400-va";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(
            tmp.join(&plan_rel),
            "- [ ] **T1.1** p1\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `sh -c \"echo m1\"`\n\n## Definition of Done\n- [ ] Q1 check — `cmd /C \"echo q1\"`\n",
        )
        .unwrap();
        let plan_sha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core_sha) = mint_spec_ledger(&tmp, slug, &plan_rel, &plan_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6,
                "active_request": slug,
                "plan_approved": true,
                "plan_file": plan_rel,
                "plan_sha256": plan_sha,
                "plan_descriptor": {"spec_ledger_sha256": core_sha}
            })
            .to_string(),
        )
        .unwrap();

        assert_eq!(run_verify_cmd(&["--all".into(), "--sandbox".into(), "--json".into()], &tmp), 0);
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert_eq!(ledger.entries.len(), 2);
        assert!(ledger.entries.iter().all(|e| e.receipt.as_ref().is_some_and(|r| r["exit"] == 0)));

        // Timeout + PGID tree kill test: hanging command must abort quickly without writing receipt
        let slow_plan_rel = format!("docs/tdq/plan/{slug}-slow.md");
        let slow_slug = "2026-12-14-0401-vt";
        let slow_cmd = if cfg!(windows) { "ping -n 6 127.0.0.1 >nul" } else { "sleep 5 & wait" };
        fs::write(
            tmp.join(&slow_plan_rel),
            format!("- [ ] **T1.1** hang\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `{slow_cmd}`\n"),
        )
        .unwrap();
        let slow_sha = canonical_plan_sha256(&tmp.join(&slow_plan_rel)).unwrap();
        let (_slp, slow_core) = mint_spec_ledger(&tmp, slow_slug, &slow_plan_rel, &slow_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6, "active_request": slow_slug, "plan_approved": true,
                "plan_file": slow_plan_rel, "plan_sha256": slow_sha,
                "plan_descriptor": {"spec_ledger_sha256": slow_core}
            }).to_string(),
        ).unwrap();
        let prev_ms = env::var_os("TDQ_VERIFY_TIMEOUT_MS");
        env::set_var("TDQ_VERIFY_TIMEOUT_MS", "80");
        let t0 = std::time::Instant::now();
        let rc = run_verify_cmd(&["M1".into(), "--json".into()], &tmp);
        if let Some(v) = prev_ms { env::set_var("TDQ_VERIFY_TIMEOUT_MS", v); } else { env::remove_var("TDQ_VERIFY_TIMEOUT_MS"); }
        assert_eq!(rc, 1);
        assert!(t0.elapsed() < Duration::from_secs(2));
        let slow_ledger = read_spec_ledger(&tmp, slow_slug).unwrap();
        assert!(slow_ledger.entries[0].receipt.is_none());
        let otel_raw = fs::read_to_string(crate::anti_hang::otel_telemetry_path(&tmp)).unwrap();
        assert!(otel_raw.contains("\"timed_out\":true") && otel_raw.contains("\"pgid_killed\":true"));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_verify_split_classifier_dedup_dag_and_fail_closed() {
        assert_eq!(
            split_safe_and_subcommands("cargo test --locked && pytest tests/test_a.py"),
            vec!["cargo test --locked", "pytest tests/test_a.py"]
        );
        assert_eq!(
            split_safe_and_subcommands("sh -c \"echo a && echo b\""),
            vec!["echo a", "echo b"]
        );
        // Unsafe shell control/redirects/pipes stay unsplit and serial.
        assert_eq!(split_safe_and_subcommands("echo hi > out.txt && cat out.txt").len(), 1);
        assert_eq!(split_safe_and_subcommands("cd sub && pytest").len(), 1);
        assert_eq!(split_safe_and_subcommands("sleep 5 & wait").len(), 1);

        assert!(is_readonly_verify_subcommand("cargo test --locked"));
        assert!(is_readonly_verify_subcommand("PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest pytest -q"));
        assert!(is_readonly_verify_subcommand("python3 -B -m unittest tests/test_a.py"));
        assert!(is_readonly_verify_subcommand("node --check scripts/tdq_mcp_launcher.mjs"));
        assert!(is_readonly_verify_subcommand("python3 -B -X utf8 scripts/i18n_check.py"));
        assert!(is_readonly_verify_subcommand("tdq cli lint docs/tdq/spec/x.md"));
        assert!(is_readonly_verify_subcommand("echo ok"));
        assert!(!is_readonly_verify_subcommand("echo hi > out.txt"));
        assert!(!is_readonly_verify_subcommand("cargo build"));
        assert!(!is_readonly_verify_subcommand("touch a.txt"));

        // Corrupt .git repo must fail closed (rc = 1, zero receipts written).
        let tmp = std::env::temp_dir().join(format!("tdq_verify_spe6_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        fs::create_dir_all(tmp.join(".git")).unwrap();
        let slug = "2026-12-15-0330-fc";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(
            tmp.join(&plan_rel),
            "- [x] **T1.1** p\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `echo ok`\n",
        ).unwrap();
        let plan_sha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core_sha) = mint_spec_ledger(&tmp, slug, &plan_rel, &plan_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6, "active_request": slug, "plan_approved": true,
                "plan_file": plan_rel, "plan_sha256": plan_sha,
                "plan_descriptor": {"spec_ledger_sha256": core_sha}
            }).to_string(),
        ).unwrap();
        assert_eq!(run_verify_cmd(&["--all".into(), "--json".into()], &tmp), 1);
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert!(ledger.entries[0].receipt.is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_verify_non_readonly_and_chain_does_not_orphan_following_steps() {
        let tmp = std::env::temp_dir().join(format!("tdq_verify_nonro_chain_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        let slug = "2026-12-15-0330-nrc";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::write(
            tmp.join(&plan_rel),
            concat!(
                "- [x] **T1.1** nonro_then_ro\n",
                "  - Req: M1\n",
                "  - Chạm: `src/a.rs`\n",
                "  - Test: `mkdir probe_m1_a && echo m1_ro_step`\n",
                "- [x] **T1.2** nonro_then_nonro\n",
                "  - Req: M2\n",
                "  - Chạm: `src/b.rs`\n",
                "  - Test: `mkdir probe_m2_a && mkdir probe_m2_b`\n",
            ),
        )
        .unwrap();
        let plan_sha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core_sha) = mint_spec_ledger(&tmp, slug, &plan_rel, &plan_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6,
                "active_request": slug,
                "plan_approved": true,
                "plan_file": plan_rel,
                "plan_sha256": plan_sha,
                "plan_descriptor": {"spec_ledger_sha256": core_sha}
            })
            .to_string(),
        )
        .unwrap();

        assert_eq!(run_verify_cmd(&["--all".into(), "--json".into()], &tmp), 0);
        assert!(tmp.join("probe_m1_a").is_dir());
        assert!(tmp.join("probe_m2_a").is_dir());
        assert!(tmp.join("probe_m2_b").is_dir());
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert_eq!(ledger.entries.len(), 2);
        assert!(ledger.entries.iter().all(|e| e.receipt.as_ref().is_some_and(|r| r["exit"] == 0)));

        // Re-verify --serial with --no-cache also runs every post-mutator step.
        let _ = fs::remove_dir_all(tmp.join("probe_m1_a"));
        let _ = fs::remove_dir_all(tmp.join("probe_m2_a"));
        let _ = fs::remove_dir_all(tmp.join("probe_m2_b"));
        assert_eq!(
            run_verify_cmd(&["--all".into(), "--no-cache".into(), "--serial".into(), "--json".into()], &tmp),
            0
        );
        assert!(tmp.join("probe_m1_a").is_dir());
        assert!(tmp.join("probe_m2_a").is_dir());
        assert!(tmp.join("probe_m2_b").is_dir());

        // Short-circuit failure: when non-readonly step 0 fails, step 1 must NOT run and receipt stays None.
        let fail_slug = "2026-12-15-0330-nrf";
        let fail_plan_rel = format!("docs/tdq/plan/{fail_slug}.md");
        fs::write(
            tmp.join(&fail_plan_rel),
            concat!(
                "- [x] **T1.1** fail_first\n",
                "  - Req: M1\n",
                "  - Chạm: `src/a.rs`\n",
                "  - Test: `rmdir missing_step0_dir && mkdir should_not_exist`\n",
            ),
        )
        .unwrap();
        let fail_sha = canonical_plan_sha256(&tmp.join(&fail_plan_rel)).unwrap();
        let (_flp, fail_core) = mint_spec_ledger(&tmp, fail_slug, &fail_plan_rel, &fail_sha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6,
                "active_request": fail_slug,
                "plan_approved": true,
                "plan_file": fail_plan_rel,
                "plan_sha256": fail_sha,
                "plan_descriptor": {"spec_ledger_sha256": fail_core}
            })
            .to_string(),
        )
        .unwrap();
        assert_eq!(run_verify_cmd(&["--all".into(), "--json".into()], &tmp), 1);
        assert!(!tmp.join("should_not_exist").exists());
        let fail_ledger = read_spec_ledger(&tmp, fail_slug).unwrap();
        assert!(fail_ledger.entries[0].receipt.is_none());

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_verify_waiver_rejects_null_and_empty_ids() {
        let tmp = std::env::temp_dir().join(format!("tdq_verify_null_wid_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let slug = "2026-12-15-0331-nwid";
        let plan_rel = format!("docs/tdq/plan/{slug}.md");
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        fs::write(
            tmp.join(&plan_rel),
            "- [x] **T1.1** W\n  - Req: M1\n  - Chạm: `src/a.rs`\n  - Test: `echo ok`\n  - Dự phòng: `echo fb`\n",
        ).unwrap();
        let psha = canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
        let (_lp, core) = mint_spec_ledger(&tmp, slug, &plan_rel, &psha).unwrap();
        fs::write(
            tmp.join("docs/tdq/state.json"),
            json!({
                "schema_version": 6, "active_request": slug, "plan_approved": true,
                "plan_file": plan_rel, "plan_sha256": psha, "plan_descriptor": {"spec_ledger_sha256": core},
                "lech_spec": [{"id": null, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"}]
            }).to_string(),
        ).unwrap();
        assert_eq!(run_verify_cmd(&["M1".into(), "--waiver".into(), "null".into(), "--json".into()], &tmp), 1);
        assert!(find_approved_waiver_id(&tmp, "M1", "null").is_err());
        assert!(find_approved_waiver_id(&tmp, "M1", " ").is_err());
        assert_ne!(run_verify_cmd(&["M1".into(), "--waiver".into(), " ".into(), "--json".into()], &tmp), 0);
        assert!(!json_id_eq(&json!(null), &json!("null")));
        assert!(!json_id_eq(&json!(true), &json!("true")));
        assert!(!json_id_eq(&json!([]), &json!("[]")));
        assert!(!json_id_eq(&json!(1.5), &json!("1.5")));
        assert!(json_id_eq(&json!(1), &json!("1")));
        let _ = fs::remove_dir_all(&tmp);
    }
}
