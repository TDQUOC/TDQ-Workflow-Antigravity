//! OS sandbox wrappers (macOS `sandbox-exec` Seatbelt + Linux `bwrap`) with RTK isolation.

use crate::anti_hang::warn_log;
use crate::storage::canonical_or_ancestor;
use std::collections::BTreeSet;
use std::env;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

const CHROME_MAC_SUFFIXES: &[&str] = &[
    "Library/Application Support/Google/Chrome",
    "Library/Application Support/Chromium",
    "Library/Application Support/Microsoft Edge",
    "Library/Application Support/BraveSoftware",
];

const CHROME_LINUX_SUFFIXES: &[&str] = &[
    ".config/google-chrome",
    ".config/chromium",
    ".config/microsoft-edge",
    ".config/BraveSoftware",
];

/// Inject RTK-disable and background-init-disable variables into sandboxed child commands.
pub fn inject_sandbox_env(cmd: &mut Command) {
    cmd.env("TDQ_RTK", "0");
    cmd.env("RTK_DISABLED", "1");
    cmd.env("TDQ_KHOI_TAO_NEN", "0");
}

fn home_dirs_for_sandbox() -> Vec<PathBuf> {
    let mut homes = Vec::new();
    for key in ["HOME", "USERPROFILE"] {
        if let Some(val) = env::var_os(key).filter(|v| !v.is_empty()) {
            let p = PathBuf::from(val);
            if !homes.contains(&p) {
                homes.push(p);
            }
        }
    }
    homes
}

/// Return forbidden Chrome profile directories (read+write denied inside sandbox).
pub fn forbidden_chrome_profile_dirs() -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    for home in home_dirs_for_sandbox() {
        for rel in CHROME_MAC_SUFFIXES.iter().chain(CHROME_LINUX_SUFFIXES.iter()) {
            dirs.push(home.join(rel));
        }
    }
    dirs
}

fn is_forbidden_rw_path(path: &Path) -> bool {
    let low = canonical_or_ancestor(path)
        .unwrap_or_else(|| path.to_string_lossy().replace('\\', "/"))
        .to_ascii_lowercase();
    let chrome_markers = [
        "/google/chrome",
        "/google-chrome",
        "/chromium",
        "/microsoft edge",
        "/microsoft-edge",
        "/bravesoftware",
    ];
    if chrome_markers.iter().any(|m| low.contains(m)) {
        return true;
    }
    for home in home_dirs_for_sandbox() {
        let tdq_home = canonical_or_ancestor(&home.join(".tdq"))
            .unwrap_or_else(|| home.join(".tdq").to_string_lossy().replace('\\', "/"))
            .to_ascii_lowercase();
        if low == tdq_home || low.starts_with(&format!("{}/", tdq_home)) {
            return true;
        }
    }
    false
}

fn push_rw_variants(set: &mut BTreeSet<PathBuf>, p: &Path) {
    if p.as_os_str().is_empty() || is_forbidden_rw_path(p) {
        return;
    }
    set.insert(p.to_path_buf());
    if let Some(canon) = canonical_or_ancestor(p) {
        let cp = PathBuf::from(&canon);
        if !is_forbidden_rw_path(&cp) {
            set.insert(cp);
        }
    }
}

/// Collect allowed read-write directories for the OS sandbox.
pub fn collect_sandbox_rw_dirs(workspace_root: &Path, extra_rw_dirs: &[PathBuf]) -> Vec<PathBuf> {
    let mut set = BTreeSet::new();
    for rel in ["target", "docs/tdq", ".pytest_cache"] {
        push_rw_variants(&mut set, &workspace_root.join(rel));
    }
    for key in ["TMPDIR", "TDQ_TEST_JOB_ROOT"] {
        if let Some(val) = env::var_os(key).filter(|v| !v.is_empty()) {
            push_rw_variants(&mut set, Path::new(&val));
        }
    }
    if cfg!(target_os = "macos") {
        push_rw_variants(&mut set, Path::new("/private/tmp"));
        push_rw_variants(&mut set, Path::new("/private/var/folders"));
    } else {
        push_rw_variants(&mut set, Path::new("/tmp"));
    }
    for extra in extra_rw_dirs {
        push_rw_variants(&mut set, extra);
    }
    set.into_iter().collect()
}

fn escape_sbpl(path: &Path) -> String {
    path.to_string_lossy()
        .replace('\\', "\\\\")
        .replace('"', "\\\"")
}

fn push_sbpl_subpaths(lines: &mut Vec<String>, paths: &[PathBuf], action: &str) {
    let mut seen = BTreeSet::new();
    for p in paths {
        for cand in std::iter::once(p.to_path_buf())
            .chain(canonical_or_ancestor(p).map(PathBuf::from))
        {
            let esc = escape_sbpl(&cand);
            if seen.insert(esc.clone()) {
                lines.push(format!("({} (subpath \"{}\"))", action, esc));
            }
        }
    }
}

/// Build macOS Seatbelt SBPL profile allowing broad reads and restricted RW directories.
pub fn build_seatbelt_profile(workspace_root: &Path, extra_rw_dirs: &[PathBuf]) -> String {
    let mut lines = vec![
        "(version 1)".to_string(),
        "(deny default)".to_string(),
        "(allow process*)".to_string(),
        "(allow signal)".to_string(),
        "(allow sysctl-read)".to_string(),
        "(allow mach-lookup)".to_string(),
        "(allow ipc-posix*)".to_string(),
        "(allow file-read*)".to_string(),
    ];
    lines.push("(allow file-write* (literal \"/dev/null\") (literal \"/dev/zero\") (literal \"/dev/dtracehelper\"))".to_string());
    let rw_dirs = collect_sandbox_rw_dirs(workspace_root, extra_rw_dirs);
    push_sbpl_subpaths(&mut lines, &rw_dirs, "allow file-write*");
    // SBPL is last-match-wins: emit denies AFTER all allow rules so ancestor RW mounts cannot override them.
    let chrome_dirs = forbidden_chrome_profile_dirs();
    push_sbpl_subpaths(&mut lines, &chrome_dirs, "deny file-read* file-write*");
    let user_tdq: Vec<PathBuf> = home_dirs_for_sandbox().into_iter().map(|h| h.join(".tdq")).collect();
    push_sbpl_subpaths(&mut lines, &user_tdq, "deny file-write*");
    lines.join("\n")
}

/// Build Linux `bwrap` arguments mounting `/` read-only and binding allowed RW directories.
pub fn build_bwrap_args(
    prog: &str,
    prog_args: &[String],
    workspace_root: &Path,
    extra_rw_dirs: &[PathBuf],
) -> Vec<String> {
    let mut out = vec![
        "--ro-bind".into(), "/".into(), "/".into(),
        "--dev".into(), "/dev".into(),
        "--proc".into(), "/proc".into(),
    ];
    for rw in collect_sandbox_rw_dirs(workspace_root, extra_rw_dirs) {
        if rw.exists() {
            let s = rw.to_string_lossy().into_owned();
            out.push("--bind".into());
            out.push(s.clone());
            out.push(s);
        }
    }
    // Mount protective overlays AFTER RW binds so ancestor binds cannot expose Chrome or ~/.tdq.
    for cdir in forbidden_chrome_profile_dirs() {
        if cdir.is_dir() {
            out.push("--tmpfs".into());
            out.push(cdir.to_string_lossy().into_owned());
        }
    }
    for home in home_dirs_for_sandbox() {
        let tdq_dir = home.join(".tdq");
        if tdq_dir.is_dir() {
            let s = tdq_dir.to_string_lossy().into_owned();
            out.push("--ro-bind".into());
            out.push(s.clone());
            out.push(s);
        }
    }
    out.push("--".into());
    out.push(prog.to_string());
    out.extend(prog_args.iter().cloned());
    out
}

fn find_exe_on_path(name: &str, fallback: Option<&str>) -> Option<PathBuf> {
    if let Some(fb) = fallback {
        let p = Path::new(fb);
        if p.is_file() {
            return Some(p.to_path_buf());
        }
    }
    let path_var = env::var_os("PATH")?;
    for dir in env::split_paths(&path_var) {
        let cand = dir.join(name);
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

fn copy_cmd_env_and_cwd(src: &Command, dst: &mut Command) {
    if let Some(cwd) = src.get_current_dir() {
        dst.current_dir(cwd);
    }
    for (k, v_opt) in src.get_envs() {
        match v_opt {
            Some(v) => {
                dst.env(k, v);
            }
            None => {
                dst.env_remove(k);
            }
        }
    }
    dst.stdin(Stdio::null());
    inject_sandbox_env(dst);
}

/// Wrap `cmd` in macOS `sandbox-exec` or Linux `bwrap` (when present) and inject RTK-disable env.
pub fn wrap_sandbox_command(
    mut cmd: Command,
    workspace_root: &Path,
    extra_rw_dirs: &[PathBuf],
) -> Result<Command, String> {
    inject_sandbox_env(&mut cmd);
    let prog = cmd.get_program().to_string_lossy().into_owned();
    let args: Vec<String> = cmd.get_args().map(|a| a.to_string_lossy().into_owned()).collect();
    if cfg!(target_os = "macos") {
        let sb = find_exe_on_path("sandbox-exec", Some("/usr/bin/sandbox-exec"))
            .ok_or_else(|| "sandbox-exec not found on macOS".to_string())?;
        let profile = build_seatbelt_profile(workspace_root, extra_rw_dirs);
        let mut wrapped = Command::new(sb);
        wrapped.arg("-p").arg(profile).arg("--").arg(&prog).args(&args);
        copy_cmd_env_and_cwd(&cmd, &mut wrapped);
        return Ok(wrapped);
    }
    if cfg!(target_os = "linux") {
        if let Some(bwrap) = find_exe_on_path("bwrap", Some("/usr/bin/bwrap")) {
            let bargs = build_bwrap_args(&prog, &args, workspace_root, extra_rw_dirs);
            let mut wrapped = Command::new(bwrap);
            wrapped.args(&bargs);
            copy_cmd_env_and_cwd(&cmd, &mut wrapped);
            return Ok(wrapped);
        }
        warn_log("sandbox", "bwrap not found on Linux; continuing with RTK disabled env only");
    }
    Ok(cmd)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::anti_hang::run_command_with_timeout_pgid;
    use std::fs;
    use std::time::Duration;

    #[test]
    fn test_sandbox_profile_and_bwrap_args_isolate_chrome_and_rw_dirs() {
        let tmp = env::temp_dir().join(format!("tdq_sb_unit_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("target")).unwrap();
        let chrome_extra = tmp.join("Google/Chrome/Default");
        let safe_extra = tmp.join("custom_out");
        let prof = build_seatbelt_profile(&tmp, &[chrome_extra.clone(), safe_extra.clone()]);
        assert!(prof.contains("(allow file-read*)"));
        assert!(prof.contains("deny file-read* file-write*"));
        assert!(prof.contains("custom_out"));
        assert!(!prof.contains("(allow file-write* (subpath \"/private/tmp/tdq_sb_unit"));

        let bargs = build_bwrap_args("echo", &["hi".into()], &tmp, &[safe_extra]);
        assert!(bargs.contains(&"--ro-bind".to_string()));
        assert!(bargs.contains(&"--".to_string()));
        assert!(bargs.contains(&"echo".to_string()));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_wrap_sandbox_command_injects_rtk_env_and_runs_safely() {
        let tmp = env::temp_dir().join(format!("tdq_sb_run_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq")).unwrap();
        let mut cmd = if cfg!(windows) {
            let mut c = Command::new("cmd");
            c.args(["/C", "echo %TDQ_RTK%:%RTK_DISABLED%:%TDQ_KHOI_TAO_NEN%"]);
            c
        } else {
            let mut c = Command::new("sh");
            c.args([
                "-c",
                "printf '%s:%s:%s' \"$TDQ_RTK\" \"$RTK_DISABLED\" \"$TDQ_KHOI_TAO_NEN\" && touch docs/tdq/ok.txt",
            ]);
            c
        };
        cmd.current_dir(&tmp);
        let wrapped = wrap_sandbox_command(cmd, &tmp, &[]).unwrap();
        let out = run_command_with_timeout_pgid(
            wrapped,
            Duration::from_secs(5),
            Duration::from_millis(200),
        )
        .unwrap();
        assert_eq!(out.exit_code, 0, "stderr={}", String::from_utf8_lossy(&out.stderr));
        assert_eq!(String::from_utf8_lossy(&out.stdout), "0:1:0");
        if cfg!(target_os = "macos") {
            assert!(tmp.join("docs/tdq/ok.txt").is_file());
            // Verify non-RW home dir is NOT writable inside Seatbelt sandbox (zero disk mutation).
            if let Some(home) = env::var_os("HOME").filter(|v| !v.is_empty()) {
                let home_canon = canonical_or_ancestor(Path::new(&home)).unwrap_or_default();
                if !home_canon.starts_with("/private/var/folders") && !home_canon.starts_with("/private/tmp") {
                    let mut bad = Command::new("sh");
                    bad.args(["-c", "test ! -w \"$HOME\""]);
                    bad.current_dir(&tmp);
                    let wrapped_bad = wrap_sandbox_command(bad, &tmp, &[]).unwrap();
                    let bad_out = run_command_with_timeout_pgid(
                        wrapped_bad,
                        Duration::from_secs(5),
                        Duration::from_millis(200),
                    )
                    .unwrap();
                    assert_eq!(bad_out.exit_code, 0, "HOME should not be writable under Seatbelt");
                }
            }
        }
        let _ = fs::remove_dir_all(&tmp);
    }
}
