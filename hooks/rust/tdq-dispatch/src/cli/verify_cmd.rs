//! Native `tdq verify <M<k>|Q<n>>|--all` CLI handler with authoritative spec-ledger verification.

use crate::anti_hang::{
    record_otel_span, resolve_timeout_from_env, run_command_with_timeout_pgid, OtelSpanRecord,
    DEFAULT_KILL_GRACE_MS, EXIT_STDIN_TIMEOUT,
};
use crate::cli::cli_log;
use crate::sandbox::wrap_sandbox_command;
use crate::storage::{
    now_iso_utc, read_git_head, read_tdq_state, sha256_hex_bytes, spec_ledger_path,
    verify_ledger_against_state_and_plan, write_spec_ledger_atomic, SpecLedger,
};
use serde_json::{json, Value};
use std::env;
use std::fs;
use std::path::Path;
use std::process::Command;
use std::time::Duration;

const DEFAULT_VERIFY_TIMEOUT_SECS: u64 = 300;
const VERIFY_USAGE: &str =
    "Usage: tdq verify (<M<k>|Q<n>> | --all) [--json] [--cwd <dir>] [--sandbox|--no-sandbox] [--timeout <sec>]";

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
    timeout_secs: Option<u64>,
}

fn is_valid_verify_id(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() >= 2
        && matches!(b[0], b'M' | b'm' | b'Q' | b'q')
        && b[1..].iter().all(u8::is_ascii_digit)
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
        "--all" => { parsed.run_all = true; return Ok(true); }
        "--json" => { parsed.want_json = true; return Ok(true); }
        "--sandbox" => { parsed.sandbox = SandboxOpt::On; return Ok(true); }
        "--no-sandbox" => { parsed.sandbox = SandboxOpt::Off; return Ok(true); }
        "--cwd" => {
            let Some(v) = args.get(*i + 1) else { eprintln!("Missing value after --cwd."); return Err(2); };
            parsed.cwd_arg = Some(v.clone());
            *i += 1;
            return Ok(true);
        }
        s if s.starts_with("--cwd=") => { parsed.cwd_arg = Some(s["--cwd=".len()..].to_string()); return Ok(true); }
        "--timeout" => {
            let Some(v) = args.get(*i + 1).and_then(|s| s.parse::<u64>().ok()).filter(|&n| n > 0) else {
                eprintln!("Invalid positive integer after --timeout."); return Err(2);
            };
            parsed.timeout_secs = Some(v);
            *i += 1;
            return Ok(true);
        }
        s if s.starts_with("--timeout=") => {
            let Some(v) = s["--timeout=".len()..].parse::<u64>().ok().filter(|&n| n > 0) else {
                eprintln!("Invalid positive integer for --timeout=."); return Err(2);
            };
            parsed.timeout_secs = Some(v);
            return Ok(true);
        }
        _ => Ok(false),
    }
}

fn parse_verify_args(args: &[String]) -> Result<VerifyArgs, i32> {
    let mut p = VerifyArgs {
        target_id: None, run_all: false, want_json: false,
        cwd_arg: None, sandbox: SandboxOpt::Auto, timeout_secs: None,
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
    let valid_combo = match (p.run_all, p.target_id.as_deref()) {
        (true, None) => true,
        (false, Some(tid)) => is_valid_verify_id(tid),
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

fn run_shell_capture(
    entry_id: &str,
    cmd: &str,
    cwd: &Path,
    timeout: Duration,
    use_sandbox: bool,
) -> (i32, Vec<u8>, bool) {
    let normalized = normalize_verify_shell_command(cmd);
    let mut proc = if cfg!(windows) {
        let mut p = Command::new("cmd");
        p.args(["/C", &normalized]);
        p
    } else {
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
    out_sha: &str,
    git_head: &str,
    receipt: Option<&Value>,
) -> Value {
    json!({
        "ok": rc == 0 && !timed_out,
        "id": target_id,
        "exit": rc,
        "timed_out": timed_out,
        "receipt": receipt,
        "output_sha256": out_sha,
        "git_head": git_head,
    })
}

fn emit_verify_output(
    target_id: &str,
    want_json: bool,
    rc: i32,
    timed_out: bool,
    out_bytes: &[u8],
    out_sha: &str,
    git_head: &str,
    receipt: Option<&Value>,
) {
    if want_json {
        println!("{}", serde_json::to_string(&verify_result_json(target_id, rc, timed_out, out_sha, git_head, receipt)).unwrap_or_default());
    } else if rc == 0 {
        let short_git = if git_head.is_empty() { "none" } else { &git_head[..git_head.len().min(8)] };
        println!("✅ verify {}: exit=0 sha256={} git={}", target_id, &out_sha[..12], short_git);
    } else {
        eprintln!("❌ verify {}: exit={}{}", target_id, rc, if timed_out { " (timeout)" } else { "" });
        if !out_bytes.is_empty() {
            let text = String::from_utf8_lossy(out_bytes);
            let tail_start = text.len().saturating_sub(2000);
            let safe_start = (tail_start..=text.len()).find(|&idx| text.is_char_boundary(idx)).unwrap_or(0);
            eprint!("{}", &text[safe_start..]);
        }
    }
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

fn run_single_entry(
    ledger: &mut SpecLedger,
    pos: usize,
    cwd: &Path,
    timeout: Duration,
    use_sandbox: bool,
    git_head: &str,
) -> (i32, bool, Vec<u8>, String, Option<Value>) {
    let id = ledger.entries[pos].id.clone();
    let cmd = ledger.entries[pos].test_cmd.clone();
    let (rc, out_bytes, timed_out) = run_shell_capture(&id, &cmd, cwd, timeout, use_sandbox);
    let out_sha = sha256_hex_bytes(&out_bytes);
    let mut receipt = None;
    if rc == 0 && !timed_out {
        let mut rec = json!({
            "exit": 0, "at": now_iso_utc(), "output_sha256": out_sha, "git_head": git_head,
        });
        if let Some(wd_sha) = crate::cli::state_cmd::compute_worktree_diff_sha256(cwd) {
            rec["worktree_diff_sha256"] = json!(wd_sha);
        }
        ledger.entries[pos].receipt = Some(rec.clone());
        receipt = Some(rec);
    }
    cli_log("verify", &format!("verify {} rc={} timed_out={} output_sha256={}", id, rc, timed_out, &out_sha[..12]));
    (rc, timed_out, out_bytes, out_sha, receipt)
}

fn run_verify_all(
    lpath: &Path,
    ledger: &mut SpecLedger,
    cwd: &Path,
    parsed: &VerifyArgs,
    timeout: Duration,
    use_sandbox: bool,
) -> i32 {
    let git_head = read_git_head(cwd);
    let (mut results, mut passed, mut failed) = (Vec::new(), 0usize, 0usize);
    for pos in 0..ledger.entries.len() {
        let id = ledger.entries[pos].id.clone();
        let (rc, timed_out, out_bytes, out_sha, receipt) =
            run_single_entry(ledger, pos, cwd, timeout, use_sandbox, &git_head);
        if rc == 0 && !timed_out { passed += 1; } else { failed += 1; }
        if parsed.want_json {
            results.push(verify_result_json(&id, rc, timed_out, &out_sha, &git_head, receipt.as_ref()));
        } else {
            emit_verify_output(&id, false, rc, timed_out, &out_bytes, &out_sha, &git_head, receipt.as_ref());
        }
    }
    if passed > 0 {
        if let Err(err) = write_spec_ledger_atomic(lpath, ledger) {
            eprintln!("Failed to persist verification receipts: {err}");
            return 1;
        }
    }
    if parsed.want_json {
        println!("{}", json!({ "ok": failed == 0, "all": true, "total": passed + failed, "passed": passed, "failed": failed, "git_head": git_head, "results": results }));
    } else if passed + failed == 0 {
        println!("ℹ️ verify --all: 0 entries in spec-ledger");
    }
    if failed == 0 { 0 } else { 1 }
}

/// Execute `tdq verify (<M<k>|Q<n>> | --all) [--json] [--cwd <dir>] [--sandbox]`.
pub fn run_verify_cmd(args: &[String], default_root: &Path) -> i32 {
    let parsed = match parse_verify_args(args) { Ok(a) => a, Err(rc) => return rc };
    let cwd = crate::cli::resolve_cli_cwd(parsed.cwd_arg.as_deref(), default_root);
    let (slug, lpath, mut ledger) = match load_verified_ledger(&cwd) { Ok(ok) => ok, Err(rc) => return rc };
    let timeout = resolve_verify_timeout(parsed.timeout_secs);
    let use_sandbox = should_use_sandbox(parsed.sandbox);
    if parsed.run_all {
        return run_verify_all(&lpath, &mut ledger, &cwd, &parsed, timeout, use_sandbox);
    }
    let target_id = parsed.target_id.as_deref().unwrap_or("");
    let Some(pos) = ledger.entries.iter().position(|e| e.id == target_id) else {
        eprintln!("Entry {} not found in spec-ledger-{}.json.", target_id, slug);
        return 1;
    };
    let git_head = read_git_head(&cwd);
    let (rc, timed_out, out_bytes, out_sha, receipt) =
        run_single_entry(&mut ledger, pos, &cwd, timeout, use_sandbox, &git_head);
    if receipt.is_some() {
        if let Err(err) = write_spec_ledger_atomic(&lpath, &ledger) {
            eprintln!("Failed to persist verification receipt: {err}");
            return 1;
        }
    }
    emit_verify_output(target_id, parsed.want_json, rc, timed_out, &out_bytes, &out_sha, &git_head, receipt.as_ref());
    if rc == 0 && !timed_out { 0 } else { 1 }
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
        let ledger = read_spec_ledger(&tmp, slug).unwrap();
        assert_eq!(ledger.entries.iter().find(|e| e.id == "M1").unwrap().receipt.as_ref().unwrap()["exit"], 0);
        assert!(ledger.entries.iter().find(|e| e.id == "Q1").unwrap().receipt.is_none());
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
}
