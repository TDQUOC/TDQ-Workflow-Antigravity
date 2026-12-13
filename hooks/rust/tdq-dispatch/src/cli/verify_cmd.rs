//! Native `tdq verify <M<k>|Q<n>>` CLI handler with authoritative spec-ledger verification.

use crate::cli::cli_log;
use crate::storage::{
    now_iso_utc, read_git_head, read_tdq_state, sha256_hex_bytes, spec_ledger_path,
    verify_ledger_against_state_and_plan, write_spec_ledger_atomic, SpecLedger,
};
use serde_json::{json, Value};
use std::fs;
use std::path::Path;
use std::process::{Command, Stdio};

struct VerifyArgs {
    target_id: String,
    want_json: bool,
    cwd_arg: Option<String>,
}

fn is_valid_verify_id(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() >= 2
        && matches!(b[0], b'M' | b'm' | b'Q' | b'q')
        && b[1..].iter().all(u8::is_ascii_digit)
}

fn parse_verify_args(args: &[String]) -> Result<VerifyArgs, i32> {
    let (mut target_id, mut want_json, mut cwd_arg) = (None::<String>, false, None::<String>);
    let mut i = 0usize;
    while i < args.len() {
        let a = args[i].as_str();
        if a == "--cmd" || a.starts_with("--cmd=") {
            eprintln!("Security refusal: --cmd override is forbidden in tdq verify; test_cmd is bound to the approved spec-ledger.");
            return Err(1);
        }
        if matches!(a, "-h" | "--help") {
            println!("Usage: tdq verify <M<k>|Q<n>> [--json] [--cwd <dir>]");
            return Err(0);
        }
        if a == "--json" {
            want_json = true;
        } else if a == "--cwd" {
            let Some(val) = args.get(i + 1) else {
                eprintln!("Missing value after --cwd.");
                return Err(2);
            };
            cwd_arg = Some(val.clone());
            i += 1;
        } else if let Some(val) = a.strip_prefix("--cwd=") {
            cwd_arg = Some(val.to_string());
        } else if a.starts_with('-') {
            eprintln!("Unknown flag: {}", a);
            return Err(2);
        } else if target_id.is_none() {
            target_id = Some(a.trim().to_ascii_uppercase());
        } else {
            eprintln!("Unexpected argument: {}", a);
            return Err(2);
        }
        i += 1;
    }
    let Some(tid) = target_id.filter(|s| is_valid_verify_id(s)) else {
        eprintln!("Usage: tdq verify <M<k>|Q<n>> [--json] [--cwd <dir>]");
        return Err(2);
    };
    Ok(VerifyArgs { target_id: tid, want_json, cwd_arg })
}

fn run_shell_capture(cmd: &str, cwd: &Path) -> (i32, Vec<u8>) {
    let mut c = if cfg!(windows) {
        let mut p = Command::new("cmd");
        p.args(["/C", cmd]);
        p
    } else {
        let mut p = Command::new("sh");
        p.args(["-c", cmd]);
        p
    };
    c.current_dir(cwd).stdin(Stdio::null());
    match c.output() {
        Ok(out) => {
            let mut combined = out.stdout;
            combined.extend_from_slice(&out.stderr);
            (out.status.code().unwrap_or(1), combined)
        }
        Err(err) => (1, format!("failed to spawn shell: {err}").into_bytes()),
    }
}

fn emit_verify_output(
    target_id: &str,
    want_json: bool,
    rc: i32,
    out_bytes: &[u8],
    out_sha: &str,
    git_head: &str,
    receipt: Option<&Value>,
) {
    if want_json {
        let payload = json!({
            "ok": rc == 0,
            "id": target_id,
            "exit": rc,
            "receipt": receipt,
            "output_sha256": out_sha,
            "git_head": git_head,
        });
        println!("{}", serde_json::to_string(&payload).unwrap_or_default());
    } else if rc == 0 {
        let short_git = if git_head.is_empty() { "none" } else { &git_head[..git_head.len().min(8)] };
        println!("✅ verify {}: exit=0 sha256={} git={}", target_id, &out_sha[..12], short_git);
    } else {
        eprintln!("❌ verify {}: exit={}", target_id, rc);
        if !out_bytes.is_empty() {
            let text = String::from_utf8_lossy(out_bytes);
            let tail_start = text.len().saturating_sub(2000);
            let safe_start = (tail_start..=text.len())
                .find(|&idx| text.is_char_boundary(idx))
                .unwrap_or(0);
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
    let raw = match fs::read_to_string(&lpath) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("Failed to read spec-ledger: {e}");
            return Err(1);
        }
    };
    let ledger: SpecLedger = match serde_json::from_str(&raw) {
        Ok(l) => l,
        Err(e) => {
            eprintln!("Failed to read spec-ledger: {e}");
            return Err(1);
        }
    };
    if let Err(err) = verify_ledger_against_state_and_plan(cwd, &state, &ledger) {
        eprintln!("Spec ledger verification failed: {err}");
        return Err(1);
    }
    Ok((slug.to_string(), lpath, ledger))
}

/// Execute `tdq verify <M<k>|Q<n>> [--json] [--cwd <dir>]`.
pub fn run_verify_cmd(args: &[String], default_root: &Path) -> i32 {
    let parsed = match parse_verify_args(args) {
        Ok(a) => a,
        Err(rc) => return rc,
    };
    let cwd = crate::cli::resolve_cli_cwd(parsed.cwd_arg.as_deref(), default_root);
    let (slug, lpath, mut ledger) = match load_verified_ledger(&cwd) {
        Ok(ok) => ok,
        Err(rc) => return rc,
    };
    let Some(pos) = ledger.entries.iter().position(|e| e.id == parsed.target_id) else {
        eprintln!("Entry {} not found in spec-ledger-{}.json.", parsed.target_id, slug);
        return 1;
    };
    let cmd = ledger.entries[pos].test_cmd.clone();
    let (rc, out_bytes) = run_shell_capture(&cmd, &cwd);
    let out_sha = sha256_hex_bytes(&out_bytes);
    let git_head = read_git_head(&cwd);
    let mut receipt = None;
    if rc == 0 {
        let rec = json!({
            "exit": 0,
            "at": now_iso_utc(),
            "output_sha256": out_sha,
            "git_head": git_head,
        });
        ledger.entries[pos].receipt = Some(rec.clone());
        receipt = Some(rec);
        if let Err(err) = write_spec_ledger_atomic(&lpath, &ledger) {
            eprintln!("Failed to persist verification receipt: {err}");
            return 1;
        }
    }
    cli_log("verify", &format!("verify {} rc={} output_sha256={}", parsed.target_id, rc, &out_sha[..12]));
    emit_verify_output(&parsed.target_id, parsed.want_json, rc, &out_bytes, &out_sha, &git_head, receipt.as_ref());
    if rc == 0 { 0 } else { 1 }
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
}
