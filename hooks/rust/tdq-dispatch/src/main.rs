//! tdq-dispatch: standalone Hybrid 2-tier hook router for Google Antigravity 2.0.

use std::env;
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use std::time::Instant;
use tdq_dispatch::cli::{dispatch_cli, dispatch_frontdoor};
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

fn invoked_as_tdq(arg0: Option<&str>) -> bool {
    let Some(raw) = arg0 else {
        return false;
    };
    Path::new(raw)
        .file_stem()
        .and_then(|s| s.to_str())
        .is_some_and(|stem| stem.eq_ignore_ascii_case("tdq"))
}

fn main() {
    let argv: Vec<String> = env::args().collect();
    let fallback_root = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    if invoked_as_tdq(argv.first().map(String::as_str)) {
        let root = find_project_ancestor(&fallback_root);
        std::process::exit(dispatch_frontdoor(&argv[1..], &root));
    }
    if argv.get(1).map(String::as_str) == Some("tdq") {
        let root = find_project_ancestor(&fallback_root);
        std::process::exit(dispatch_frontdoor(&argv[2..], &root));
    }
    if argv.get(1).map(String::as_str) == Some("cli") {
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
            println!("{}", HookDecision::empty_json().to_json_for_host(host, &event_name));
            emit_log(
                &event_name,
                "v2-noop",
                start.elapsed().as_secs_f64() * 1000.0,
                &sid,
            );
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
    fn test_v2_noop_without_legacy_dispatch_probe() {
        let ws = std::env::temp_dir().join(format!("tdq_v2_noop_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&ws);
        fs::create_dir_all(&ws).unwrap();
        let ss_flags = parse_cli_flags_from(["tdq-dispatch", "SessionStart"].into_iter().map(String::from));
        assert_eq!(
            route_event_with_flags("SessionStart", &HookPayload::default(), &ws, &ss_flags),
            RouteOutcome::DelegatePython
        );
        let ptu_flags = parse_cli_flags_from(["tdq-dispatch", "PreToolUse"].into_iter().map(String::from));
        assert_eq!(
            route_event_with_flags("PreToolUse", &HookPayload::default(), &ws, &ptu_flags),
            RouteOutcome::Decided(HookDecision::allow())
        );
        assert_eq!(
            HookDecision::empty_json().to_json_for_host(HostKind::Agy, "SessionStart"),
            "{}"
        );
        let _ = fs::remove_dir_all(&ws);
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
