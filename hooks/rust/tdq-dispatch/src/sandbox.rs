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
    for key in ["TMPDIR", "TDQ_TEST_JOB_ROOT", "SCCACHE_DIR"] {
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

fn cmd_effective_env(cmd: &Command, key: &str) -> Option<std::ffi::OsString> {
    for (k, v_opt) in cmd.get_envs() {
        let same = if cfg!(windows) {
            k.to_string_lossy().eq_ignore_ascii_case(key)
        } else {
            k == key
        };
        if same {
            return v_opt.filter(|v| !v.is_empty()).map(|v| v.to_os_string());
        }
    }
    env::var_os(key).filter(|v| !v.is_empty())
}

fn find_sccache_on_path(path_override: Option<&std::ffi::OsStr>) -> Option<PathBuf> {
    let exe = if cfg!(windows) { "sccache.exe" } else { "sccache" };
    let path_var = path_override.map(|p| p.to_os_string()).or_else(|| env::var_os("PATH"))?;
    for dir in env::split_paths(&path_var) {
        let cand = dir.join(exe);
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

fn linked_git_project_root(workspace_root: &Path) -> Option<PathBuf> {
    if let Some(env_dir) = env::var_os("TDQ_PROJECT_DIR").filter(|v| !v.is_empty()) {
        let p = PathBuf::from(env_dir);
        if p.is_dir() {
            return Some(p);
        }
    }
    let raw = std::fs::read_to_string(workspace_root.join(".git")).ok()?;
    let gd_raw = raw.lines().find_map(|ln| ln.trim().strip_prefix("gitdir:"))?.trim();
    let gd = Path::new(gd_raw);
    let abs_gd = if gd.is_absolute() { gd.to_path_buf() } else { workspace_root.join(gd) };
    let common_raw = std::fs::read_to_string(abs_gd.join("commondir")).ok()?;
    let cp = Path::new(common_raw.trim());
    let abs_common = if cp.is_absolute() { cp.to_path_buf() } else { abs_gd.join(cp) };
    abs_common.parent().map(Path::to_path_buf)
}

fn push_abs_basedir(dirs: &mut Vec<PathBuf>, candidate: &Path) {
    let abs = if candidate.is_absolute() {
        candidate.to_path_buf()
    } else if let Ok(cwd) = env::current_dir() {
        cwd.join(candidate)
    } else {
        return;
    };
    if !dirs.contains(&abs) {
        dirs.push(abs.clone());
    }
    if let Some(canon) = canonical_or_ancestor(&abs) {
        let cp = PathBuf::from(canon);
        if !dirs.contains(&cp) {
            dirs.push(cp);
        }
    }
}

fn resolve_sccache_basedirs(workspace_root: &Path, existing: Option<&std::ffi::OsStr>) -> Option<std::ffi::OsString> {
    let mut dirs = Vec::new();
    push_abs_basedir(&mut dirs, workspace_root);
    if let Some(proj) = linked_git_project_root(workspace_root) {
        push_abs_basedir(&mut dirs, &proj);
    }
    if let Some(raw) = existing {
        for p in env::split_paths(raw) {
            if p.is_absolute() && !dirs.contains(&p) {
                dirs.push(p);
            }
        }
    }
    env::join_paths(dirs).ok()
}

fn path_is_under_root(candidate: &Path, root: &Path) -> bool {
    let Some(c) = canonical_or_ancestor(candidate) else { return false };
    let Some(r) = canonical_or_ancestor(root) else { return false };
    let rt = r.trim_end_matches('/');
    if cfg!(windows) {
        c.eq_ignore_ascii_case(rt) || c.to_ascii_lowercase().starts_with(&format!("{}/", rt.to_ascii_lowercase()))
    } else {
        c == rt || c.starts_with(&format!("{}/", rt))
    }
}

fn configure_sandbox_build_env(
    cmd: &mut Command,
    workspace_root: &Path,
    extra_rw_dirs: &[PathBuf],
) -> Vec<PathBuf> {
    let mut rw_out = extra_rw_dirs.to_vec();
    let ws_target = canonical_or_ancestor(&workspace_root.join("target"))
        .map(PathBuf::from)
        .unwrap_or_else(|| workspace_root.join("target"));
    let keep_tgt = cmd_effective_env(cmd, "CARGO_TARGET_DIR").is_some_and(|cur| {
        let p = Path::new(&cur);
        path_is_under_root(p, &ws_target) || extra_rw_dirs.iter().any(|d| path_is_under_root(p, d))
    });
    if !keep_tgt {
        cmd.env("CARGO_TARGET_DIR", &ws_target);
    }
    let path_val = cmd_effective_env(cmd, "PATH");
    let sccache_exe = find_sccache_on_path(path_val.as_deref());
    let sccache_dir = cmd_effective_env(cmd, "SCCACHE_DIR")
        .map(PathBuf::from)
        .filter(|p| !p.as_os_str().is_empty() && !is_forbidden_rw_path(p));
    if let (Some(_), Some(sdir)) = (&sccache_exe, sccache_dir) {
        rw_out.push(sdir);
        cmd.env("RUSTC_WRAPPER", "sccache");
        cmd.env("SCCACHE_NO_DAEMON", "1");
        if let Some(bd) = resolve_sccache_basedirs(workspace_root, cmd_effective_env(cmd, "SCCACHE_BASEDIRS").as_deref()) {
            cmd.env("SCCACHE_BASEDIRS", bd);
        }
    } else {
        let had_wrapper = cmd_effective_env(cmd, "RUSTC_WRAPPER").is_some();
        cmd.env_remove("RUSTC_WRAPPER");
        if had_wrapper || sccache_exe.is_some() {
            warn_log("sandbox", "sccache disabled in sandbox (missing sccache or SCCACHE_DIR); omitted RUSTC_WRAPPER");
        }
    }
    rw_out
}

/// Wrap `cmd` in macOS `sandbox-exec` or Linux `bwrap` (when present) and inject RTK-disable env.
pub fn wrap_sandbox_command(
    mut cmd: Command,
    workspace_root: &Path,
    extra_rw_dirs: &[PathBuf],
) -> Result<Command, String> {
    inject_sandbox_env(&mut cmd);
    let effective_rw = configure_sandbox_build_env(&mut cmd, workspace_root, extra_rw_dirs);
    let prog = cmd.get_program().to_string_lossy().into_owned();
    let args: Vec<String> = cmd.get_args().map(|a| a.to_string_lossy().into_owned()).collect();
    if cfg!(target_os = "macos") {
        let sb = find_exe_on_path("sandbox-exec", Some("/usr/bin/sandbox-exec"))
            .ok_or_else(|| "sandbox-exec not found on macOS".to_string())?;
        let profile = build_seatbelt_profile(workspace_root, &effective_rw);
        let mut wrapped = Command::new(sb);
        wrapped.arg("-p").arg(profile).arg("--").arg(&prog).args(&args);
        copy_cmd_env_and_cwd(&cmd, &mut wrapped);
        return Ok(wrapped);
    }
    if cfg!(target_os = "linux") {
        if let Some(bwrap) = find_exe_on_path("bwrap", Some("/usr/bin/bwrap")) {
            let bargs = build_bwrap_args(&prog, &args, workspace_root, &effective_rw);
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
        assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), "0:1:0");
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

    #[test]
    fn test_sandbox_sccache_rw_env_in_process_and_graceful_fallback() {
        let tmp = env::temp_dir().join(format!("tdq_sb_scc_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let ws = tmp.join("ws");
        let scc_dir = tmp.join("scc_cache");
        let fake_bin = tmp.join("fake_bin");
        fs::create_dir_all(ws.join("target")).unwrap();
        fs::create_dir_all(&scc_dir).unwrap();
        fs::create_dir_all(&fake_bin).unwrap();
        let exe_name = if cfg!(windows) { "sccache.exe" } else { "sccache" };
        let fake_scc = fake_bin.join(exe_name);
        fs::write(&fake_scc, "#!/bin/sh\nexit 0\n").unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&fake_scc, fs::Permissions::from_mode(0o755)).unwrap();
        }
        let path_with_scc = env::join_paths([fake_bin.clone()]).unwrap();

        // 1. With sccache + SCCACHE_DIR: sets RUSTC_WRAPPER=sccache, SCCACHE_NO_DAEMON=1, SCCACHE_BASEDIRS,
        //    per-slot CARGO_TARGET_DIR, and allows SCCACHE_DIR RW in Seatbelt/bwrap.
        let mut cmd_ok = Command::new("sh");
        cmd_ok
            .env("PATH", &path_with_scc)
            .env("SCCACHE_DIR", &scc_dir)
            .env("CARGO_TARGET_DIR", tmp.join("global_shared_target"))
            .env("TDQ_LOG", "0");
        let wrapped_ok = wrap_sandbox_command(cmd_ok, &ws, &[]).unwrap();
        let envs_ok: std::collections::HashMap<String, Option<String>> = wrapped_ok
            .get_envs()
            .map(|(k, v)| (k.to_string_lossy().into_owned(), v.map(|x| x.to_string_lossy().into_owned())))
            .collect();
        assert_eq!(envs_ok.get("RUSTC_WRAPPER").and_then(|v| v.as_deref()), Some("sccache"));
        assert_eq!(envs_ok.get("SCCACHE_NO_DAEMON").and_then(|v| v.as_deref()), Some("1"));
        assert!(envs_ok.get("SCCACHE_BASEDIRS").and_then(|v| v.as_deref()).unwrap_or("").contains("ws"));
        let target_val = envs_ok.get("CARGO_TARGET_DIR").and_then(|v| v.as_deref()).unwrap_or("");
        assert!(target_val.ends_with("target") && !target_val.contains("global_shared_target"));
        if cfg!(target_os = "macos") {
            let prof = wrapped_ok.get_args().nth(1).unwrap().to_string_lossy();
            assert!(prof.contains(&scc_dir.file_name().unwrap().to_string_lossy().into_owned()));
        }

        // 2. Without SCCACHE_DIR: gracefully unsets RUSTC_WRAPPER even if inherited
        let mut cmd_no_dir = Command::new("sh");
        cmd_no_dir
            .env("PATH", &path_with_scc)
            .env("RUSTC_WRAPPER", "sccache")
            .env_remove("SCCACHE_DIR")
            .env("TDQ_LOG", "0");
        let wrapped_no_dir = wrap_sandbox_command(cmd_no_dir, &ws, &[]).unwrap();
        assert!(wrapped_no_dir.get_envs().any(|(k, v)| k == "RUSTC_WRAPPER" && v.is_none()));

        // 3. Without sccache binary on PATH: gracefully unsets RUSTC_WRAPPER
        let empty_bin = tmp.join("empty_bin");
        fs::create_dir_all(&empty_bin).unwrap();
        let mut cmd_no_bin = Command::new("sh");
        cmd_no_bin
            .env("PATH", &empty_bin)
            .env("SCCACHE_DIR", &scc_dir)
            .env("RUSTC_WRAPPER", "sccache")
            .env("TDQ_LOG", "0");
        let wrapped_no_bin = wrap_sandbox_command(cmd_no_bin, &ws, &[]).unwrap();
        assert!(wrapped_no_bin.get_envs().any(|(k, v)| k == "RUSTC_WRAPPER" && v.is_none()));

        let _ = fs::remove_dir_all(&tmp);
    }
}
