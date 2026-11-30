//! Strictly read-only `state-get` and `state-next` CLI subcommands (`schema_version == 6`).

use crate::cli::{cli_log, resolve_cli_cwd, DELEGATE_EXIT};
use serde_json::Value;
use std::fs;
use std::path::Path;

fn read_state_v6(workspace_root: &Path) -> Option<Value> {
    let path = workspace_root.join("docs").join("tdq").join("state.json");
    let raw = fs::read_to_string(&path).ok()?;
    let val: Value = serde_json::from_str(&raw).ok()?;
    if val.get("schema_version").and_then(|v| v.as_i64()) != Some(6) {
        return None;
    }
    if let Some(ph) = val.get("phase").and_then(|v| v.as_str()) {
        if !matches!(
            ph,
            "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report"
        ) {
            return None;
        }
    }
    val.is_object().then_some(val)
}

fn display_project_path(workspace_root: &Path) -> String {
    let abs = fs::canonicalize(workspace_root).unwrap_or_else(|_| workspace_root.to_path_buf());
    let s = abs.to_string_lossy();
    let clean = s.strip_prefix(r"\\?\").unwrap_or(&s);
    if clean.chars().count() <= 32 {
        return clean.to_string();
    }
    let clean_norm = clean.replace('\\', "/");
    let parts: Vec<&str> = clean_norm.trim_end_matches('/').split('/').filter(|p| !p.is_empty()).collect();
    for take in [2usize, 1usize] {
        if parts.len() >= take {
            let short = format!("…/{}", parts[parts.len() - take..].join("/"));
            if short.chars().count() <= 32 {
                return short;
            }
        }
    }
    let tail: String = clean.chars().rev().take(31).collect::<String>().chars().rev().collect();
    format!("…{}", tail)
}

/// Execute read-only `state-get [<key>] [--cwd <dir>]`, returning 20 when fallback is required.
pub fn run_state_get(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let mut cwd_arg: Option<String> = None;
    let mut key_arg: Option<String> = None;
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
        cli_log("state-get", "missing or schema_version != 6 -> delegate 20");
        return DELEGATE_EXIT;
    };
    let Some(obj) = val.as_object() else {
        return DELEGATE_EXIT;
    };
    if let Some(key) = key_arg {
        let Some(field) = obj.get(&key) else {
            cli_log("state-get", "missing key -> delegate 20");
            return DELEGATE_EXIT;
        };
        match field {
            Value::Null => println!(),
            Value::String(s) => println!("{}", s),
            other => {
                let out = serde_json::to_string(other).unwrap_or_default();
                println!("{}", out);
            }
        }
        return 0;
    }
    let pretty = serde_json::to_string_pretty(&val).unwrap_or_else(|_| "{}".to_string());
    println!("{}", pretty);
    0
}

/// Return true when `docs/tdq/.tdq-test.jsonl` has > 2 `tron-bo` runs for `active_req`.
fn has_full_suite_overrun_candidate(workspace_root: &Path, active_req: &str) -> bool {
    let test_log = workspace_root.join("docs").join("tdq").join(".tdq-test.jsonl");
    let Ok(raw) = fs::read_to_string(&test_log) else {
        return false;
    };
    let mut full_runs = 0usize;
    for line in raw.lines() {
        let Ok(row) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        if row.get("kind").and_then(|v| v.as_str()) == Some("tron-bo")
            && row.get("request").and_then(|v| v.as_str()) == Some(active_req)
        {
            full_runs += 1;
            if full_runs > 2 {
                return true;
            }
        }
    }
    false
}

/// Execute read-only `state-next --brief [--cwd <dir>]`, returning 20 on full/complex states.
pub fn run_state_next(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let mut brief = false;
    let mut cwd_arg: Option<String> = None;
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
        || !matches!(phase, "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report")
        || !matches!(work_kind, "build" | "investigate")
    {
        return DELEGATE_EXIT;
    }
    if matches!(phase, "implement" | "qc") && has_full_suite_overrun_candidate(&root, req) {
        return DELEGATE_EXIT;
    }
    println!(
        "[TDQ:NEXT] {} · lane {} · phase {} · Project: {}",
        req, lane, phase, display_project_path(&root)
    );
    0
}

/// Dispatch `tdq state <subcmd> ...`, mapping `get`/`next` to native handlers and returning 20 otherwise.
pub fn run_state_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(first) = args.first().map(String::as_str) else {
        return DELEGATE_EXIT;
    };
    let rest = &args[1..];
    match first {
        "get" => run_state_get(rest, default_root),
        "next" => run_state_next(rest, default_root),
        _ => DELEGATE_EXIT,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn test_state_get_and_schema_guard() {
        let tmp = std::env::temp_dir().join(format!("tdq_cli_state_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();

        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            json!({ "schema_version": 5, "phase": "idle" }).to_string(),
        )
        .unwrap();
        assert_eq!(run_state_get(&["phase".to_string()], &tmp), DELEGATE_EXIT);

        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "spec" }).to_string(),
        )
        .unwrap();
        assert_eq!(run_state_get(&["phase".to_string()], &tmp), 0);
        assert_eq!(run_state_get(&["missing_key".to_string()], &tmp), DELEGATE_EXIT);
        assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
        assert_eq!(run_state_next(&[], &tmp), DELEGATE_EXIT);

        // Legacy removed phase (`diagram`) must delegate to Python for auto-upgrade to `spec`
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "diagram" }).to_string(),
        )
        .unwrap();
        assert_eq!(run_state_get(&["phase".to_string()], &tmp), DELEGATE_EXIT);

        // Quick + investigate + implement phases avoid rc=20 roundtrip on --brief
        for (lane, wk, phase) in [
            ("quick", "build", "implement"),
            ("full", "investigate", "implement"),
            ("full", "build", "qc"),
        ] {
            fs::write(
                tmp.join("docs").join("tdq").join("state.json"),
                json!({
                    "schema_version": 6,
                    "active_request": "req-fast",
                    "lane": lane,
                    "work_kind": wk,
                    "phase": phase
                })
                .to_string(),
            )
            .unwrap();
            assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
        }
        let long_path = tmp.join("very_long_folder_name_segment_alpha").join("nested_folder_beta");
        assert!(display_project_path(&long_path).chars().count() <= 32);

        // Full-suite overrun (> 2 tron-bo entries in implement/qc) must delegate to Python
        let row = json!({ "kind": "tron-bo", "request": "req-fast", "ok": true }).to_string();
        fs::write(tmp.join("docs").join("tdq").join(".tdq-test.jsonl"), format!("{0}\n{0}\n", row)).unwrap();
        assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
        fs::write(tmp.join("docs").join("tdq").join(".tdq-test.jsonl"), format!("{0}\n{0}\n{0}\n", row)).unwrap();
        assert_eq!(run_state_next(&["--brief".to_string()], &tmp), DELEGATE_EXIT);

        let _ = fs::remove_dir_all(&tmp);
    }
}
