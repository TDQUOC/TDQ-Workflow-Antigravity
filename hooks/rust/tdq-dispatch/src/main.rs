//! tdq-dispatch: standalone Hybrid 2-tier hook router for Google Antigravity 2.0.

use std::env;
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Instant;
use tdq_dispatch::cli::dispatch_cli;
use tdq_dispatch::events::notification::handle_notification;
use tdq_dispatch::events::post_invocation::handle_post_invocation;
use tdq_dispatch::events::post_tool_use::route_post_tool_use;
use tdq_dispatch::events::pre_invocation::handle_pre_invocation_for_host;
use tdq_dispatch::events::pre_tool_use::{
    handle_pre_tool_use_with_options,
    v2_policy::{EnforcementProfile, PreToolUseOptions},
};
use tdq_dispatch::events::session_start::handle_session_start_v2;
use tdq_dispatch::events::stop_streak::handle_stop_streak_v2;
use tdq_dispatch::events::user_prompt_submit::handle_user_prompt_submit;
use tdq_dispatch::protocol::{HookDecision, HookPayload, HostKind};
use tdq_dispatch::storage::now_iso_utc;
use tdq_dispatch::RouteOutcome;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Debug, Clone, PartialEq, Eq)]
struct CliFlags {
    event: Option<String>,
    host: HostKind,
    pre_tool: PreToolUseOptions,
    silent_on_idle: bool,
    deep_only: bool,
}

fn normalize_event_name(raw: &str) -> String {
    match raw.trim().to_ascii_lowercase().as_str() {
        "pre-tool-use" | "pretooluse" => "PreToolUse".to_string(),
        "post-tool-use" | "posttooluse" => "PostToolUse".to_string(),
        "session-start" | "sessionstart" => "SessionStart".to_string(),
        "pre-invocation" | "preinvocation" => "PreInvocation".to_string(),
        "post-invocation" | "postinvocation" => "PostInvocation".to_string(),
        "subagent-stop" | "subagentstop" => "SubagentStop".to_string(),
        "stop-streak" | "stopstreak" | "stop" => "Stop".to_string(),
        "user-prompt-submit" | "userpromptsubmit" => "UserPromptSubmit".to_string(),
        _ => raw.to_string(),
    }
}

fn parse_cli_flags_from<I: IntoIterator<Item = String>>(args: I) -> CliFlags {
    let vec: Vec<String> = args.into_iter().collect();
    let mut flags = CliFlags {
        event: None,
        host: env::var("TDQ_HOST")
            .map(|v| HostKind::from_arg(&v))
            .unwrap_or(HostKind::Agy),
        pre_tool: PreToolUseOptions::default(),
        silent_on_idle: false,
        deep_only: false,
    };
    let mut i = 1;
    while i < vec.len() {
        let arg = vec[i].as_str();
        if (arg == "--event" || arg == "-e") && i + 1 < vec.len() {
            flags.event = Some(normalize_event_name(&vec[i + 1]));
            i += 2;
        } else if arg == "--host" && i + 1 < vec.len() {
            flags.host = HostKind::from_arg(&vec[i + 1]);
            i += 2;
        } else if arg == "--agy" {
            flags.host = HostKind::Agy;
            i += 1;
        } else if arg == "--profile" && i + 1 < vec.len() {
            flags.pre_tool.profile = EnforcementProfile::from_str_opt(&vec[i + 1]);
            i += 2;
        } else if let Some(val) = arg.strip_prefix("--profile=") {
            flags.pre_tool.profile = EnforcementProfile::from_str_opt(val);
            i += 1;
        } else if arg == "--edit-guard" {
            flags.pre_tool.edit_guard = true;
            i += 1;
        } else if arg == "--mcp-guard" {
            flags.pre_tool.mcp_guard = true;
            i += 1;
        } else if arg == "--shell-guard" {
            flags.pre_tool.shell_guard = true;
            i += 1;
        } else if arg == "--silent-on-idle" {
            flags.silent_on_idle = true;
            i += 1;
        } else if arg == "--deep-only" {
            flags.deep_only = true;
            i += 1;
        } else {
            if flags.event.is_none() && !arg.starts_with('-') {
                flags.event = Some(normalize_event_name(arg));
            }
            i += 1;
        }
    }
    flags
}

#[allow(dead_code)]
fn parse_event_and_host_from<I: IntoIterator<Item = String>>(args: I) -> (Option<String>, HostKind) {
    let f = parse_cli_flags_from(args);
    (f.event, f.host)
}

#[allow(dead_code)]
fn parse_event_arg_from<I: IntoIterator<Item = String>>(args: I) -> Option<String> {
    parse_event_and_host_from(args).0
}

fn has_version_flag<I: IntoIterator<Item = String>>(args: I) -> bool {
    args.into_iter()
        .skip(1)
        .any(|arg| arg == "--version" || arg == "-V")
}

fn find_project_ancestor(start: &Path) -> PathBuf {
    let mut current = start.to_path_buf();
    let mut git_root: Option<PathBuf> = None;
    let mut state_root: Option<PathBuf> = None;
    loop {
        if state_root.is_none()
            && current
                .join("docs")
                .join("tdq")
                .join("state.json")
                .is_file()
        {
            state_root = Some(current.clone());
        }
        if git_root.is_none() && current.join(".git").exists() {
            git_root = Some(current.clone());
            break;
        }
        match current.parent() {
            Some(parent) if parent != current => current = parent.to_path_buf(),
            _ => break,
        }
    }
    git_root
        .or(state_root)
        .unwrap_or_else(|| start.to_path_buf())
}

fn resolve_workspace_root(payload: &HookPayload) -> PathBuf {
    if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        let trimmed = env_dir.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    let start_candidates = [
        payload.cwd.clone(),
        payload.working_directory.clone(),
        payload.first_workspace_path(),
    ];
    for raw in start_candidates.into_iter().flatten() {
        let p = PathBuf::from(raw.trim());
        if !raw.trim().is_empty() && p.exists() {
            return find_project_ancestor(&p);
        }
    }
    let fallback = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    find_project_ancestor(&fallback)
}

fn resolve_dispatch_script_with(
    plugin_root: Option<&Path>,
    exe_path: Option<&Path>,
    workspace_root: &Path,
) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Some(root) = plugin_root {
        candidates.push(root.join("hooks").join("scripts").join("dispatch.py"));
    }
    if let Some(exe) = exe_path {
        if let Some(bin_dir) = exe.parent() {
            if let Some(bundle_root) = bin_dir.parent() {
                candidates.push(
                    bundle_root
                        .join("hooks")
                        .join("scripts")
                        .join("dispatch.py"),
                );
            }
        }
    }
    candidates.push(
        workspace_root
            .join("plugins")
            .join("tdq-workflow-agy")
            .join("hooks")
            .join("scripts")
            .join("dispatch.py"),
    );
    candidates.push(
        workspace_root
            .join("hooks")
            .join("scripts")
            .join("dispatch.py"),
    );
    candidates.into_iter().find(|p| p.is_file())
}

fn resolve_dispatch_script(workspace_root: &Path) -> Option<PathBuf> {
    let env_root = env::var_os("PLUGIN_ROOT")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from);
    let exe = env::current_exe().ok();
    resolve_dispatch_script_with(env_root.as_deref(), exe.as_deref(), workspace_root)
}

fn spawn_python_dispatch(
    program: &str,
    prefix_args: &[&str],
    dispatch_script: &Path,
    event_name: &str,
    host: HostKind,
    raw_stdin: &str,
) -> io::Result<std::process::Output> {
    let mut cmd = Command::new(program);
    cmd.args(prefix_args)
        .arg("-X")
        .arg("utf8")
        .arg(dispatch_script);
    if host == HostKind::Agy {
        cmd.arg("--event").arg(event_name);
    } else {
        cmd.env("TDQ_HOST", "claude");
    }
    cmd.stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);

    let mut child = cmd.spawn()?;
    if let Some(mut stdin) = child.stdin.take() {
        let _ = stdin.write_all(raw_stdin.as_bytes());
    }
    child.wait_with_output()
}

fn should_retry_python_fallback(output: &std::process::Output) -> bool {
    !output.status.success() && output.stdout.is_empty()
}

fn is_windowsapps_stub(path: &Path) -> bool {
    path.to_string_lossy()
        .to_ascii_lowercase()
        .contains("windowsapps")
}

fn resolve_non_stub_windows_python(env_path: Option<&std::ffi::OsStr>) -> Option<PathBuf> {
    let raw = env_path?;
    for dir in env::split_paths(raw) {
        if is_windowsapps_stub(&dir) {
            continue;
        }
        let cand = dir.join("python.exe");
        if cand.is_file() && !is_windowsapps_stub(&cand) {
            return Some(cand);
        }
    }
    None
}

fn execute_python_fallback(
    event_name: &str,
    host: HostKind,
    raw_stdin: &str,
    workspace_root: &Path,
) -> io::Result<i32> {
    let dispatch_script = resolve_dispatch_script(workspace_root).ok_or_else(|| {
        io::Error::new(
            io::ErrorKind::NotFound,
            "hooks/scripts/dispatch.py not found via PLUGIN_ROOT, current_exe, or workspace",
        )
    })?;
    let output = if cfg!(windows) {
        if let Some(real_py) = resolve_non_stub_windows_python(env::var_os("PATH").as_deref()) {
            let prog = real_py.to_string_lossy().into_owned();
            match spawn_python_dispatch(&prog, &[], &dispatch_script, event_name, host, raw_stdin) {
                Ok(out) if !should_retry_python_fallback(&out) => out,
                _ => spawn_python_dispatch("py", &["-3"], &dispatch_script, event_name, host, raw_stdin)?,
            }
        } else {
            spawn_python_dispatch("py", &["-3"], &dispatch_script, event_name, host, raw_stdin)?
        }
    } else {
        spawn_python_dispatch("python3", &[], &dispatch_script, event_name, host, raw_stdin)?
    };
    let _ = io::stdout().write_all(&output.stdout);
    let _ = io::stdout().flush();
    Ok(output.status.code().unwrap_or(0))
}

fn route_event_with_flags(
    event_name: &str,
    payload: &HookPayload,
    workspace_root: &Path,
    flags: &CliFlags,
) -> RouteOutcome {
    match event_name {
        "SessionStart" => handle_session_start_v2(payload, workspace_root, flags.host, flags.silent_on_idle),
        "PreInvocation" => handle_pre_invocation_for_host(payload, workspace_root, flags.host),
        "PostInvocation" => RouteOutcome::Decided(handle_post_invocation(payload, workspace_root)),
        "PreToolUse" => handle_pre_tool_use_with_options(payload, workspace_root, flags.host, flags.pre_tool),
        "PostToolUse" => route_post_tool_use(payload, workspace_root, flags.host),
        "SubagentStop" => RouteOutcome::DelegatePython,
        "StopStreak" | "Stop" => handle_stop_streak_v2(payload, workspace_root, flags.deep_only),
        "UserPromptSubmit" => {
            RouteOutcome::Decided(handle_user_prompt_submit(payload, workspace_root))
        }
        "Notification" => RouteOutcome::Decided(handle_notification(payload, workspace_root)),
        _ => RouteOutcome::Decided(HookDecision::empty_json()),
    }
}

#[allow(dead_code)]
fn route_event(
    event_name: &str,
    payload: &HookPayload,
    workspace_root: &Path,
    host: HostKind,
) -> RouteOutcome {
    let flags = CliFlags {
        event: Some(event_name.to_string()),
        host,
        pre_tool: PreToolUseOptions::default(),
        silent_on_idle: false,
        deep_only: false,
    };
    route_event_with_flags(event_name, payload, workspace_root, &flags)
}

fn emit_log(event_name: &str, route: &str, elapsed_ms: f64, sid: &str) {
    if env::var("TDQ_LOG").as_deref() == Ok("0") {
        return;
    }
    eprintln!(
        "[{}] tdq-dispatch: event={} route={} sid={} ms={:.2}",
        now_iso_utc(),
        event_name,
        route,
        sid,
        elapsed_ms
    );
}

fn main() {
    let argv: Vec<String> = env::args().collect();
    if argv.get(1).map(String::as_str) == Some("cli") {
        let fallback_root = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
        let root = find_project_ancestor(&fallback_root);
        std::process::exit(dispatch_cli(&argv[2..], &root));
    }
    if has_version_flag(argv.iter().cloned()) {
        println!("{}", tdq_dispatch::full_version());
        return;
    }
    let start = Instant::now();
    let flags = parse_cli_flags_from(argv);
    let host = flags.host;

    let mut raw_stdin = String::new();
    let _ = io::stdin().read_to_string(&mut raw_stdin);
    let trimmed_stdin = raw_stdin.trim();
    let payload = if trimmed_stdin.is_empty() {
        HookPayload::default()
    } else {
        HookPayload::from_json_str(trimmed_stdin)
    };

    let event_name = flags
        .event
        .clone()
        .or_else(|| payload.hook_event_name.as_deref().map(normalize_event_name))
        .unwrap_or_else(|| "SessionStart".to_string());
    let workspace_root = resolve_workspace_root(&payload);
    let sid = payload.canonical_session_id();

    if env::var("TDQ_HOOK_ENGINE").as_deref() == Ok("python") {
        if let Ok(exit_code) = execute_python_fallback(&event_name, host, &raw_stdin, &workspace_root) {
            emit_log(
                &event_name,
                "cold-forced",
                start.elapsed().as_secs_f64() * 1000.0,
                &sid,
            );
            std::process::exit(exit_code);
        }
    }

    match route_event_with_flags(&event_name, &payload, &workspace_root, &flags) {
        RouteOutcome::Decided(decision) => {
            println!("{}", decision.to_json_for_host(host, &event_name));
            emit_log(
                &event_name,
                "hot",
                start.elapsed().as_secs_f64() * 1000.0,
                &sid,
            );
        }
        RouteOutcome::DelegatePython => {
            if env::var("TDQ_DELEGATE_ON_COLD").as_deref() == Ok("1") {
                emit_log(
                    &event_name,
                    "delegate-20",
                    start.elapsed().as_secs_f64() * 1000.0,
                    &sid,
                );
                std::process::exit(tdq_dispatch::cli::DELEGATE_EXIT);
            }
            match execute_python_fallback(&event_name, host, &raw_stdin, &workspace_root) {
                Ok(code) => {
                    emit_log(
                        &event_name,
                        "cold",
                        start.elapsed().as_secs_f64() * 1000.0,
                        &sid,
                    );
                    std::process::exit(code);
                }
                Err(err) => {
                    emit_log(
                        &event_name,
                        &format!("cold-err:{}", err),
                        start.elapsed().as_secs_f64() * 1000.0,
                        &sid,
                    );
                    println!("{}", HookDecision::empty_json().to_json_for_host(host, &event_name));
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn test_parse_v2_cli_flags_and_aliases() {
        let f1 = parse_cli_flags_from(
            ["tdq-dispatch", "pre-tool-use", "--agy", "--profile", "strict", "--mcp-guard"]
                .into_iter()
                .map(String::from),
        );
        assert_eq!(f1.event.as_deref(), Some("PreToolUse"));
        assert_eq!(f1.host, HostKind::Agy);
        assert_eq!(f1.pre_tool.profile, Some(EnforcementProfile::Strict));
        assert!(f1.pre_tool.mcp_guard);
        assert!(!f1.pre_tool.edit_guard);

        let f2 = parse_cli_flags_from(
            ["tdq-dispatch", "session-start", "--silent-on-idle"]
                .into_iter()
                .map(String::from),
        );
        assert_eq!(f2.event.as_deref(), Some("SessionStart"));
        assert!(f2.silent_on_idle);

        let f3 = parse_cli_flags_from(
            ["tdq-dispatch", "stop-streak", "--deep-only"]
                .into_iter()
                .map(String::from),
        );
        assert_eq!(f3.event.as_deref(), Some("Stop"));
        assert!(f3.deep_only);

        let f4 = parse_cli_flags_from(
            ["tdq-dispatch", "--event", "PreToolUse", "--profile=guided", "--edit-guard", "--shell-guard"]
                .into_iter()
                .map(String::from),
        );
        assert_eq!(f4.pre_tool.profile, Some(EnforcementProfile::Guided));
        assert!(f4.pre_tool.edit_guard);
        assert!(f4.pre_tool.shell_guard);
    }

    #[test]
    fn test_parse_event_arg() {
        assert_eq!(
            parse_event_arg_from([
                "tdq-dispatch".to_string(),
                "--event".to_string(),
                "PreInvocation".to_string()
            ]),
            Some("PreInvocation".to_string())
        );
        assert_eq!(parse_event_arg_from(["tdq-dispatch".to_string()]), None);
    }

    #[test]
    fn test_resolve_workspace_from_workspace_paths() {
        let tmp = std::env::temp_dir().join(format!("tdq_ws_uri_test_{}", std::process::id()));
        let _ = fs::create_dir_all(&tmp);
        let uri = format!(
            "file:///{}",
            tmp.to_string_lossy()
                .replace('\\', "/")
                .trim_start_matches('/')
        );
        let payload = HookPayload::from_json_str(&format!(r#"{{"workspacePaths": ["{}"]}}"#, uri));
        assert_eq!(resolve_workspace_root(&payload), tmp);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_resolve_dispatch_script_prefers_plugin_root_and_exe() {
        let tmp = std::env::temp_dir().join(format!("tdq_plugin_root_test_{}", std::process::id()));
        let plugin = tmp.join("ext-plugin");
        let other_proj = tmp.join("external-proj");
        let dispatch_rel = plugin.join("hooks").join("scripts").join("dispatch.py");
        let _ = fs::create_dir_all(dispatch_rel.parent().unwrap());
        let _ = fs::create_dir_all(&other_proj);
        fs::write(&dispatch_rel, "# stub").unwrap();

        let via_plugin = resolve_dispatch_script_with(Some(&plugin), None, &other_proj);
        assert_eq!(via_plugin, Some(dispatch_rel.clone()));

        let fake_exe = plugin.join("bin").join("tdq-dispatch.exe");
        let via_exe = resolve_dispatch_script_with(None, Some(&fake_exe), &other_proj);
        assert_eq!(via_exe, Some(dispatch_rel));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_route_event_handles_pre_and_post_invocation() {
        let payload = HookPayload::default();
        let ws = std::env::temp_dir().join(format!("tdq_main_route_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&ws);
        let _ = fs::create_dir_all(&ws);
        assert_eq!(
            route_event("PreInvocation", &payload, &ws, HostKind::Agy),
            RouteOutcome::DelegatePython
        );
        assert_eq!(
            route_event("PostInvocation", &payload, &ws, HostKind::Agy),
            RouteOutcome::Decided(HookDecision::empty_json())
        );
        assert_eq!(
            route_event("SessionStart", &payload, &ws, HostKind::Agy),
            RouteOutcome::DelegatePython
        );
        assert_eq!(
            route_event("SubagentStop", &payload, &ws, HostKind::Agy),
            RouteOutcome::DelegatePython
        );
        let (_, claude_h) = parse_event_and_host_from([
            "tdq-dispatch".to_string(),
            "--host".to_string(),
            "claude".to_string(),
            "--event".to_string(),
            "PreToolUse".to_string(),
        ]);
        assert_eq!(claude_h, HostKind::Claude);
        assert_eq!(
            dispatch_cli(&["unknown-cmd".to_string()], &ws),
            tdq_dispatch::cli::DELEGATE_EXIT
        );
        let _ = fs::remove_dir_all(&ws);
    }
}
