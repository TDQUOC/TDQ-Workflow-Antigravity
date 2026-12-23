//! tdq-dispatch: standalone Hybrid 2-tier hook router for Google Antigravity 2.0.

use std::env;
use std::path::{Component, Path, PathBuf};
use std::time::Instant;
use tdq_dispatch::anti_hang::{
    read_stdin_outcome, warn_log, DEFAULT_STDIN_TIMEOUT_MS, EXIT_STDIN_TIMEOUT, MAX_STDIN_BYTES,
};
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
use tdq_dispatch::events::stop_streak::handle_stop_streak_for_host;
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

fn canonical_event_name(raw: &str) -> Option<&'static str> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "pre-tool-use" | "pretooluse" => Some("PreToolUse"),
        "post-tool-use" | "posttooluse" => Some("PostToolUse"),
        "session-start" | "sessionstart" => Some("SessionStart"),
        "pre-invocation" | "preinvocation" => Some("PreInvocation"),
        "post-invocation" | "postinvocation" => Some("PostInvocation"),
        "subagent-stop" | "subagentstop" => Some("SubagentStop"),
        "stop-streak" | "stopstreak" | "stop" => Some("Stop"),
        "user-prompt-submit" | "userpromptsubmit" => Some("UserPromptSubmit"),
        "notification" => Some("Notification"),
        _ => None,
    }
}

fn normalize_event_name(raw: &str) -> String {
    canonical_event_name(raw)
        .map(str::to_string)
        .unwrap_or_else(|| raw.to_string())
}

fn set_checked_event(flags: &mut CliFlags, val: &str) -> Result<(), String> {
    let ev = canonical_event_name(val).ok_or_else(|| format!("unknown event '{}'", val))?;
    flags.event = Some(ev.to_string());
    Ok(())
}

fn apply_positional_arg(pos: &str, i: usize, flags: &mut CliFlags) -> Result<usize, String> {
    if flags.event.is_some() {
        return Err(format!("unexpected positional argument '{}'", pos));
    }
    let ev = canonical_event_name(pos).ok_or_else(|| {
        format!("unknown positional argument '{}' (expected event or 'tdq <group>')", pos)
    })?;
    flags.event = Some(ev.to_string());
    Ok(i + 1)
}

fn apply_flag_arg(vec: &[String], i: usize, flags: &mut CliFlags) -> Result<usize, String> {
    let arg = vec[i].as_str();
    match arg {
        "--event" | "-e" => {
            let val = vec.get(i + 1).ok_or_else(|| format!("missing value for {}", arg))?;
            set_checked_event(flags, val)?;
            Ok(i + 2)
        }
        s if s.starts_with("--event=") => {
            set_checked_event(flags, &s["--event=".len()..])?;
            Ok(i + 1)
        }
        "--host" => {
            let val = vec.get(i + 1).ok_or_else(|| "missing value for --host".to_string())?;
            flags.host = HostKind::from_arg(val);
            Ok(i + 2)
        }
        s if s.starts_with("--host=") => {
            flags.host = HostKind::from_arg(&s["--host=".len()..]);
            Ok(i + 1)
        }
        "--agy" => { flags.host = HostKind::Agy; Ok(i + 1) }
        "--profile" => {
            let val = vec.get(i + 1).ok_or_else(|| "missing value for --profile".to_string())?;
            flags.pre_tool.profile = EnforcementProfile::from_str_opt(val);
            Ok(i + 2)
        }
        s if s.starts_with("--profile=") => {
            flags.pre_tool.profile = EnforcementProfile::from_str_opt(&s["--profile=".len()..]);
            Ok(i + 1)
        }
        "--edit-guard" => { flags.pre_tool.edit_guard = true; Ok(i + 1) }
        "--mcp-guard" => { flags.pre_tool.mcp_guard = true; Ok(i + 1) }
        "--shell-guard" => { flags.pre_tool.shell_guard = true; Ok(i + 1) }
        "--silent-on-idle" => { flags.silent_on_idle = true; Ok(i + 1) }
        "--deep-only" => { flags.deep_only = true; Ok(i + 1) }
        s if s.starts_with('-') => Err(format!("unknown flag '{}'", s)),
        pos => apply_positional_arg(pos, i, flags),
    }
}

fn default_host_with_env(
    tdq_host: Option<&str>,
    codex_tid: Option<&str>,
    codex_cid: Option<&str>,
) -> HostKind {
    if let Some(raw) = tdq_host.map(str::trim).filter(|s| !s.is_empty()) {
        return HostKind::from_arg(raw);
    }
    if codex_tid.is_some_and(|s| !s.trim().is_empty())
        || codex_cid.is_some_and(|s| !s.trim().is_empty())
    {
        return HostKind::Codex;
    }
    HostKind::Agy
}

fn default_host_from_env() -> HostKind {
    default_host_with_env(
        env::var("TDQ_HOST").ok().as_deref(),
        env::var("CODEX_THREAD_ID").ok().as_deref(),
        env::var("CODEX_TOOL_CALL_ID").ok().as_deref(),
    )
}

fn parse_cli_flags_checked<I: IntoIterator<Item = String>>(args: I) -> Result<CliFlags, String> {
    let vec: Vec<String> = args.into_iter().collect();
    let mut flags = CliFlags {
        event: None,
        host: default_host_from_env(),
        pre_tool: PreToolUseOptions::default(),
        silent_on_idle: false,
        deep_only: false,
    };
    let mut i = 1;
    while i < vec.len() {
        i = apply_flag_arg(&vec, i, &mut flags)?;
    }
    Ok(flags)
}

#[cfg(test)]
fn parse_cli_flags_from<I: IntoIterator<Item = String>>(args: I) -> CliFlags {
    parse_cli_flags_checked(args).expect("valid test CLI flags")
}

#[cfg(test)]
fn parse_event_and_host_from<I: IntoIterator<Item = String>>(args: I) -> (Option<String>, HostKind) {
    let f = parse_cli_flags_from(args);
    (f.event, f.host)
}

#[cfg(test)]
fn parse_event_arg_from<I: IntoIterator<Item = String>>(args: I) -> Option<String> {
    parse_event_and_host_from(args).0
}

fn has_version_flag<I: IntoIterator<Item = String>>(args: I) -> bool {
    args.into_iter()
        .skip(1)
        .any(|arg| arg == "--version" || arg == "-V")
}

fn is_plugin_install_root(dir: &Path) -> bool {
    for env_key in ["TDQ_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT", "PLUGIN_ROOT"] {
        if let Ok(pr) = env::var(env_key) {
            let trimmed = pr.trim();
            if !trimmed.is_empty() {
                let p = Path::new(trimmed);
                if dir == p || std::fs::canonicalize(dir).ok() == std::fs::canonicalize(p).ok() {
                    return true;
                }
            }
        }
    }
    let tail_two: Vec<String> = dir
        .components()
        .filter_map(|c| match c {
            Component::Normal(s) => Some(s.to_string_lossy().to_ascii_lowercase()),
            _ => None,
        })
        .collect();
    if tail_two.ends_with(&["plugins".to_string(), "tdq-workflow-agy".to_string()])
        || matches!(tail_two.last().map(String::as_str), Some("claude-plugin" | "codex-plugin"))
    {
        return true;
    }
    if dir.join(".claude-plugin").join("plugin.json").is_file()
        || dir.join(".codex-plugin").join("plugin.json").is_file()
    {
        return true;
    }
    dir.join("plugin.json").is_file()
        && (dir.join("hooks.json").is_file()
            || dir.file_name().and_then(|n| n.to_str()).is_some_and(|n| {
                matches!(
                    n.to_ascii_lowercase().as_str(),
                    "tdq-workflow-agy" | "claude-plugin" | "codex-plugin"
                )
            }))
}

fn is_inside_plugin_root(path: &Path) -> bool {
    let mut cur = path;
    loop {
        if is_plugin_install_root(cur) {
            return true;
        }
        if cur.join(".git").exists() {
            return false;
        }
        match cur.parent() {
            Some(p) if p != cur => cur = p,
            _ => return false,
        }
    }
}

fn is_user_home_dir(dir: &Path) -> bool {
    env::var_os("HOME")
        .or_else(|| env::var_os("USERPROFILE"))
        .filter(|v| !v.is_empty())
        .is_some_and(|h| Path::new(&h) == dir)
}

fn find_project_ancestor(start: &Path) -> PathBuf {
    let mut current = start.to_path_buf();
    let (mut git_root, mut state_root) = (None, None);
    loop {
        if !is_inside_plugin_root(&current) {
            if state_root.is_none() && current.join("docs").join("tdq").join("state.json").is_file() {
                state_root = Some(current.clone());
            }
            if git_root.is_none() && !is_user_home_dir(&current) && current.join(".git").exists() {
                git_root = Some(current.clone());
                break;
            }
        }
        match current.parent() {
            Some(parent) if parent != current => current = parent.to_path_buf(),
            _ => break,
        }
    }
    git_root.or(state_root).unwrap_or_else(|| {
        if is_inside_plugin_root(start) {
            env::temp_dir().join("tdq-detached-ws")
        } else {
            start.to_path_buf()
        }
    })
}

fn resolve_workspace_root(payload: &HookPayload) -> PathBuf {
    for raw in [payload.cwd.clone(), payload.working_directory.clone(), payload.first_workspace_path()]
        .into_iter()
        .flatten()
    {
        let p = PathBuf::from(raw.trim());
        if !raw.trim().is_empty() && p.exists() && !is_inside_plugin_root(&p) {
            return find_project_ancestor(&p);
        }
    }
    if let Ok(env_dir) = env::var("TDQ_PROJECT_DIR") {
        let trimmed = env_dir.trim();
        if !trimmed.is_empty() {
            let p = PathBuf::from(trimmed);
            return if is_inside_plugin_root(&p) { find_project_ancestor(&p) } else { p };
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
        "SubagentStop" => {
            if flags.host == HostKind::Agy {
                RouteOutcome::DelegatePython
            } else {
                RouteOutcome::Decided(HookDecision::empty_json())
            }
        }
        "StopStreak" | "Stop" => handle_stop_streak_for_host(
            payload,
            workspace_root,
            flags.host,
            flags.deep_only,
        ),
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

fn event_allows_fail_open_stdin(event: Option<&str>) -> bool {
    matches!(
        event,
        Some(
            "SessionStart"
                | "Stop"
                | "StopStreak"
                | "Notification"
                | "PostToolUse"
                | "PreInvocation"
                | "PostInvocation"
                | "SubagentStop"
                | "UserPromptSubmit"
        )
    )
}

fn emit_hook_outcome(
    event_name: &str,
    host: HostKind,
    sid: &str,
    outcome: RouteOutcome,
    start: Instant,
) -> i32 {
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    match outcome {
        RouteOutcome::Decided(decision) => {
            println!("{}", decision.to_json_for_host(host, event_name));
            emit_log(event_name, "hot", ms, sid);
            0
        }
        RouteOutcome::DelegatePython => {
            if env::var("TDQ_DELEGATE_ON_COLD").as_deref() == Ok("1") {
                emit_log(event_name, "delegate-20", ms, sid);
                return tdq_dispatch::cli::DELEGATE_EXIT;
            }
            println!("{}", HookDecision::empty_json().to_json_for_host(host, event_name));
            emit_log(event_name, "v2-noop", ms, sid);
            0
        }
    }
}

fn run_hook_mode(argv: Vec<String>) -> i32 {
    let start = Instant::now();
    let flags = match parse_cli_flags_checked(argv) {
        Ok(f) => f,
        Err(msg) => {
            warn_log("dispatch", &msg);
            return 2;
        }
    };
    let host = flags.host;
    let fail_open = event_allows_fail_open_stdin(flags.event.as_deref());
    let Ok(stdin_res) = read_stdin_outcome(MAX_STDIN_BYTES, DEFAULT_STDIN_TIMEOUT_MS, fail_open) else {
        return EXIT_STDIN_TIMEOUT;
    };
    if stdin_res.fell_back_empty {
        let ev = flags.event.as_deref().unwrap_or("SessionStart");
        println!("{}", HookDecision::empty_json().to_json_for_host(host, ev));
        return 0;
    }
    let raw_stdin = String::from_utf8_lossy(&stdin_res.bytes);
    let trimmed = raw_stdin.trim();
    let payload = if trimmed.is_empty() { HookPayload::default() } else { HookPayload::from_json_str(trimmed) };
    let event_name = flags.event.clone()
        .or_else(|| payload.hook_event_name.as_deref().map(normalize_event_name))
        .unwrap_or_else(|| "SessionStart".to_string());
    let workspace_root = resolve_workspace_root(&payload);
    if is_inside_plugin_root(&workspace_root) {
        warn_log("dispatch", "refusing to use plugin installation directory as project root");
        println!("{}", HookDecision::empty_json().to_json_for_host(host, &event_name));
        return 0;
    }
    let sid = payload.canonical_session_id();
    let outcome = route_event_with_flags(&event_name, &payload, &workspace_root, &flags);
    emit_hook_outcome(&event_name, host, &sid, outcome, start)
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
    std::process::exit(run_hook_mode(argv));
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
        assert!(matches!(
            route_event("SubagentStop", &payload, &ws, HostKind::Claude),
            RouteOutcome::Decided(ref d) if d.to_json_for_host(HostKind::Claude, "SubagentStop") == "{}"
        ));
        assert!(matches!(
            route_event("SubagentStop", &payload, &ws, HostKind::Codex),
            RouteOutcome::Decided(ref d) if d.to_json_for_host(HostKind::Codex, "SubagentStop") == "{}"
        ));
        assert!(matches!(
            route_event("Stop", &payload, &ws, HostKind::Codex),
            RouteOutcome::Decided(ref d) if d.to_json_for_host(HostKind::Codex, "Stop") == "{}"
        ));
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

    #[test]
    fn test_rejects_unknown_positional_and_skips_plugin_root() {
        assert!(parse_cli_flags_checked(["tdq-dispatch".into(), "lint".into()]).is_err());
        assert!(parse_cli_flags_checked([
            "tdq-dispatch".into(),
            "SessionStart".into(),
            "extra".into()
        ])
        .is_err());
        assert!(parse_cli_flags_checked(["tdq-dispatch".into(), "--bogus".into()]).is_err());

        let tmp = std::env::temp_dir().join(format!("tdq_plugin_root_skip_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let plugin_in_repo = tmp.join("repo").join("plugins").join("tdq-workflow-agy");
        fs::create_dir_all(tmp.join("repo").join(".git")).unwrap();
        fs::create_dir_all(plugin_in_repo.join("scripts")).unwrap();
        fs::write(plugin_in_repo.join("plugin.json"), r#"{"name":"tdq-workflow-agy"}"#).unwrap();
        assert_eq!(find_project_ancestor(&plugin_in_repo), tmp.join("repo"));

        let standalone_plugin = tmp.join("user_cfg").join("plugins").join("tdq-workflow-agy");
        fs::create_dir_all(standalone_plugin.join("scripts")).unwrap();
        fs::write(standalone_plugin.join("plugin.json"), r#"{"name":"tdq-workflow-agy"}"#).unwrap();
        let resolved = find_project_ancestor(&standalone_plugin.join("scripts"));
        assert!(!is_inside_plugin_root(&resolved), "resolved={:?}", resolved);
        assert_ne!(resolved, standalone_plugin);

        // Fail-open vs fail-closed policy mapping by event
        assert!(event_allows_fail_open_stdin(Some("SessionStart")));
        assert!(event_allows_fail_open_stdin(Some("Stop")));
        assert!(event_allows_fail_open_stdin(Some("Notification")));
        assert!(!event_allows_fail_open_stdin(Some("PreToolUse")));
        assert!(!event_allows_fail_open_stdin(None));

        assert_eq!(default_host_with_env(Some("codex"), None, None), HostKind::Codex);
        assert_eq!(default_host_with_env(None, Some("th_123"), None), HostKind::Codex);
        assert_eq!(default_host_with_env(Some("claude"), Some("th_123"), None), HostKind::Claude);
        let (_, codex_h) = parse_event_and_host_from([
            "tdq-dispatch".to_string(),
            "--host".to_string(),
            "codex".to_string(),
            "--event".to_string(),
            "PreToolUse".to_string(),
        ]);
        assert_eq!(codex_h, HostKind::Codex);

        let claude_root = tmp.join("ext").join("custom-claude");
        let codex_root = tmp.join("ext").join("custom-codex");
        fs::create_dir_all(claude_root.join(".claude-plugin")).unwrap();
        fs::write(claude_root.join(".claude-plugin").join("plugin.json"), r#"{"name":"tdq"}"#).unwrap();
        fs::create_dir_all(codex_root.join(".codex-plugin")).unwrap();
        fs::write(codex_root.join(".codex-plugin").join("plugin.json"), r#"{"name":"tdq"}"#).unwrap();
        assert!(is_plugin_install_root(&claude_root));
        assert!(is_plugin_install_root(&codex_root));
        assert!(is_inside_plugin_root(&claude_root.join("scripts")));

        let _ = fs::remove_dir_all(&tmp);
    }
}
