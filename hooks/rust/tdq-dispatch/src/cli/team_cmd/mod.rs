//! Rust CLI implementation for `tdq team` (`tdq_team.py`).

use crate::anti_hang::{read_stdin_bounded, DEFAULT_STDIN_TIMEOUT_MS, EXIT_STDIN_TIMEOUT, MAX_STDIN_BYTES};
use crate::cli::config_cmd::load_team_config;
use crate::cli::worktree_registry::{
    self, check_writable, close_row, now_iso_naive, open_row, open_rows, write_md, BlockingItem,
    TRAN_TONG_MB, TRAN_TUOI_NGAY,
};
use crate::cli::resolve_cli_cwd;
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use crate::storage::parse_iso_utc_epoch;
use regex::Regex;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::Write;

mod assign;
mod packet;
mod plan;
mod runtime;
mod sweep;
mod tcas;
mod worktree;

#[cfg(test)]
mod tests;

#[allow(unused_imports)]
use assign::*;
#[allow(unused_imports)]
use packet::*;
#[allow(unused_imports)]
use plan::*;
#[allow(unused_imports)]
use runtime::*;
#[allow(unused_imports)]
use sweep::*;
#[allow(unused_imports)]
use tcas::*;
#[allow(unused_imports)]
use worktree::*;

#[allow(unused_imports)]
pub(crate) use assign::{canonicalize_luat_path, is_doc_only_luat_path, is_file_luat_path};
#[allow(unused_imports)]
pub(crate) use packet::{
    parse_py_nodes, parse_py_nodes_and_assigns, scan_py_triple_quote, CodeNode,
};
#[allow(unused_imports)]
pub(crate) use tcas::{
    extract_py_imported_symbols_for_modules, extract_task_mutated_symbols_from_lines,
    symbol_tcas_collision,
};
#[allow(unused_imports)]
pub(crate) use worktree::is_secret_blocked_path;

use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
pub(super) const CREATE_NO_WINDOW: u32 = 0x08000000;

pub(super) const CHECK_CACHE_TTL_SEC: u64 = 3600;
pub(super) const TEAM_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
pub(super) const MAX_PACKET_INLINE_FILES: usize = 2;
pub(super) const MAX_PACKET_SPAN_LINES: usize = 120;
pub(super) const PACKET_BOUNDARY_LINES: usize = 3;
pub(super) const HANDOFF_MAX_NOTES: usize = 1500;
pub(super) const FORBIDDEN_PREFIXES: &[&str] = &["claude", "antigravity", "gemini", "codex"];
pub(super) const ROOT_FILES: &[&str] = &[
    "CLAUDE.md",
    "AGENTS.md",
    "Cargo.toml",
    "pyproject.toml",
    "package.json",
    "pyrightconfig.json",
    "tdq-config.json",
];
pub(super) const RAC_SINH_LAI: &[&str] = &[
    "__pycache__",
    ".pytest_cache",
    ".DS_Store",
    ".venv",
    "node_modules",
    ".mypy_cache",
    ".ruff_cache",
];
pub(super) const IGNORED_PROJ_PREFIXES: &[&str] = &[
    "tiến độ:",
    "tiến độ inline:",
    "tiến độ hoàn tất:",
    "progress:",
    "progress inline:",
    "status:",
    "vị trí neo:",
    "neo & công cụ:",
    "tham chiếu:",
    "contract-delta:",
];
pub(super) const MINI_SPEC_OTHER_KEYS: &[&str] = &[
    "chạm:",
    "chạm / sinh ra:",
    "chạm/sinh ra:",
    "cham:",
    "cham / sinh ra:",
    "cham/sinh ra:",
    "cần:",
    "dùng:",
    "tham chiếu:",
    "giao tiếp:",
    "neo & công cụ:",
    "trước → sau:",
    "sinh ra:",
    "tiến độ inline:",
];

// ---------------------------------------------------------------------------
// Regex & logging helpers
// ---------------------------------------------------------------------------

pub(super) fn re_slot(slot: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    slot.get_or_init(|| Regex::new(pat).expect("valid static regex"))
}

pub(super) fn task_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(\s*)-\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*\s*(.*)$")
}
pub(super) fn phase_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^##\s*(P\d+)\b")
}
pub(super) fn fence_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^\s*(```|~~~)")
}
pub(super) fn backtick_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([^`]+)`")
}
pub(super) fn path_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)")
}
pub(super) fn ref_with_syms_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`\s*\(([^)]+)\)")
}
pub(super) fn task_ref_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"\b(?:T\d+[A-Za-z]*\.\d+[a-z]?|T\d+[A-Za-z]*|QC\d+(?:\.\d+)?)\b")
}
pub(super) fn estimate_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"\be(\d+)m\b")
}
pub(super) fn test_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?s)Test\s*:\s*(.*)$")
}
pub(super) fn sweep_label_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?:[\(\[]\s*sweep\s*[\)\]]|(?:loại|type|nhãn|nhan_loai)\s*:\s*[^.\n]*\bsweep\b)")
}
pub(super) fn line_hint_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?:\bL|:)(\d+)(?:-L?(\d+))?\b")
}
pub(super) fn backtick_ident_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"`([A-Za-z_][A-Za-z0-9_.]*(?:\(\))?)`")
}
pub(super) fn conflict_hdr_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^(?:changed in both|added in both)$")
}
pub(super) fn conflict_path_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^\s+(?:base|our|their)\s+\d+\s+[0-9a-f]+\s+(.+)$")
}
pub(super) fn conflict_fallback_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"(?m)^CONFLICT \(.+?\): (.+)$")
}
pub(super) fn non_py_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(
        &RE,
        concat!(
            r"^\s*(?:",
            r"(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_-]*)",
            r"|(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+)?(?:fn|struct|enum|trait|mod|impl(?:\s*<[^>]*>)?)\s+([A-Za-z_][A-Za-z0-9_]*)",
            r")"
        ),
    )
}

pub(super) fn log_team(msg: &str) {
    if env::var("TDQ_LOG").as_deref() != Ok("0") {
        eprintln!("[{}] {}", worktree_registry::now_iso_naive(), msg);
    }
}

pub(super) fn canonical_subcmd(raw: &str) -> Option<&'static str> {
    match raw {
        "phan-cong" | "assign" => Some("assign"),
        "kiem-ke" | "audit" => Some("audit"),
        "cum" | "wave" => Some("wave"),
        "mo" | "open" => Some("open"),
        "kiem" | "check" => Some("check"),
        "hop" | "merge" => Some("merge"),
        "soat" | "sweep" => Some("sweep"),
        "don" | "clean" => Some("clean"),
        "resolve" => Some("resolve"),
        "packet" => Some("packet"),
        "validate-handoff" => Some("validate-handoff"),
        "blackboard" => Some("blackboard"),
        "evidence" => Some("evidence"),
        _ => None,
    }
}

pub(super) fn is_forbidden_name(raw: &str) -> bool {
    let trimmed = raw.trim();
    let stripped = trimmed
        .strip_prefix("refs/heads/")
        .or_else(|| trimmed.strip_prefix("REFS/HEADS/"))
        .unwrap_or(trimmed);
    let low = stripped.to_ascii_lowercase();
    FORBIDDEN_PREFIXES.iter().any(|p| low.starts_with(p))
}

pub(super) fn reject_forbidden_name(raw: &str) -> Result<(), String> {
    if is_forbidden_name(raw) {
        return Err(format!(
            "Forbidden branch/worktree prefix '{}': names starting with claude, antigravity, gemini, or codex are banned.",
            raw
        ));
    }
    Ok(())
}


// ---------------------------------------------------------------------------
// CLI parsing & entry point
// ---------------------------------------------------------------------------

fn print_help() {
    println!(
        "usage: tdq_team.py [-h] {{assign,audit,wave,open,check,merge,sweep,clean,resolve,packet,validate-handoff,blackboard,evidence}} ...\n\n\
        Team-mode orchestration: the leader assigns, sub-agents run in parallel.\n\n\
        positional arguments:\n  \
        {{assign,audit,wave,open,check,merge,sweep,clean,resolve,packet,validate-handoff,blackboard,evidence}}\n    \
        assign              read the whole plan, write the assignment map\n    \
        audit               audit the map: a kept task must cite 1 closed reason\n    \
        wave                print the next wave, minus the locked file areas\n    \
        open                create a branch + worktree for one task\n    \
        check               probe for conflicts with the integration branch, repo untouched\n    \
        merge               merge the task's branch into the integration branch\n    \
        sweep               sweep every worktree of every request: age, size, clean, merged\n    \
        clean               remove the request's worktrees and prune\n    \
        resolve             show every stuck file with both sides, changing nothing\n    \
        packet              build a self-contained task dispatch packet\n    \
        validate-handoff    validate a handoff JSON or 7-line digest against the handoff contract\n    \
        blackboard          read or record shared runtime diagnostics in .tdq-runtime/blackboard\n    \
        evidence            add, merge, or render investigation evidence shards under docs/tdq/artifacts/<slug>/\n\n\
        options:\n  -h, --help            show this help message and exit"
    );
}

struct ParsedCliArgs {
    pos: Vec<String>,
    vals: HashMap<String, String>,
    bools: HashSet<String>,
}

fn parse_flags_and_pos(args: &[String]) -> Result<ParsedCliArgs, String> {
    let mut pos = Vec::new();
    let mut vals = HashMap::new();
    let mut bools = HashSet::new();
    let mut i = 0usize;
    while i < args.len() {
        let a = &args[i];
        if matches!(
            a.as_str(),
            "--json" | "--clean" | "--don" | "--force-clean" | "--don-manh" | "--reuse" | "--swarm" | "--all-roots" | "-h" | "--help"
        ) {
            bools.insert(a.clone());
            i += 1;
        } else if let Some(rest) = a.strip_prefix("--") {
            if let Some((k, v)) = rest.split_once('=') {
                vals.insert(k.to_string(), v.to_string());
                i += 1;
            } else {
                let v = args.get(i + 1).ok_or_else(|| format!("argument --{}: expected one argument", rest))?;
                vals.insert(rest.to_string(), v.clone());
                i += 2;
            }
        } else {
            pos.push(a.clone());
            i += 1;
        }
    }
    Ok(ParsedCliArgs { pos, vals, bools })
}

fn validate_allowed_flags(cmd: &str, vals: &HashMap<String, String>, bools: &HashSet<String>) -> Result<(), String> {
    let allowed_vals: &[&str] = match cmd {
        "assign" => &["plan"],
        "packet" => &["plan", "format"],
        "validate-handoff" => &["file", "text"],
        "blackboard" => &["slug", "task", "status", "summary", "role", "model", "error"],
        "evidence" => &["slug", "shard", "claim", "claim-file", "source", "excerpt", "excerpt-file", "confidence", "role", "status", "out"],
        _ => &[],
    };
    let allowed_bools: &[&str] = match cmd {
        "assign" => &["--swarm"],
        "sweep" => &["--clean", "--don", "--force-clean", "--don-manh", "--all-roots"],
        "open" | "merge" | "clean" => &["--reuse"],
        "validate-handoff" | "blackboard" | "evidence" => &["--json"],
        _ => &[],
    };
    for k in vals.keys() {
        if !allowed_vals.contains(&k.as_str()) { return Err(format!("unrecognized arguments: --{}", k)); }
    }
    for b in bools {
        if !allowed_bools.contains(&b.as_str()) { return Err(format!("unrecognized arguments: {}", b)); }
    }
    Ok(())
}

fn dispatch_parsed_cmd(project: &Path, cmd: &str, pos: &[String], vals: &HashMap<String, String>, bools: &HashSet<String>) -> Result<i32, String> {
    match cmd {
        "assign" => cmd_assign_with(project, vals.get("plan").map(String::as_str), bools.contains("--swarm")),
        "audit" => cmd_audit(project),
        "wave" => cmd_wave(project),
        "open" => cmd_open_with(project, pos.first().ok_or("missing task")?.as_str(), bools.contains("--reuse")),
        "check" => cmd_check(project, pos.first().ok_or("missing task")?.as_str()),
        "merge" => cmd_merge_with(project, pos.first().ok_or("missing task")?.as_str(), bools.contains("--reuse")),
        "resolve" => cmd_resolve(project, pos.first().ok_or("missing task")?.as_str()),
        "clean" => cmd_clean_with(project, pos.first().map(String::as_str), bools.contains("--reuse")),
        "sweep" => cmd_sweep_with(
            project,
            bools.contains("--clean") || bools.contains("--don"),
            bools.contains("--force-clean") || bools.contains("--don-manh"),
            bools.contains("--all-roots"),
        ),
        "packet" => {
            let fmt = vals.get("format").map(String::as_str).unwrap_or("md");
            if !matches!(fmt, "md" | "json") { return Err(format!("invalid --format '{}'", fmt)); }
            cmd_packet(project, pos.first().ok_or("missing task")?.as_str(), vals.get("plan").map(String::as_str), fmt)
        }
        "validate-handoff" => cmd_validate_handoff(vals.get("file").map(String::as_str), vals.get("text").map(String::as_str), bools.contains("--json")),
        "blackboard" => {
            let action = pos.first().map(String::as_str).unwrap_or("read");
            if !matches!(action, "read" | "record" | "clear") { return Err(format!("invalid action '{}'", action)); }
            cmd_blackboard(project, action, vals, bools.contains("--json"))
        }
        "evidence" => {
            let action = pos.first().map(String::as_str).ok_or("missing evidence action")?;
            if !matches!(action, "add" | "merge" | "render") { return Err(format!("invalid action '{}'", action)); }
            cmd_evidence(project, action, vals, bools.contains("--json"))
        }
        _ => Err(format!("unknown command '{}'", cmd)),
    }
}

/// Execute `tdq team ...`.
pub fn run_team_cmd(args: &[String], default_root: &Path) -> i32 {
    let Some(first) = args.first().map(String::as_str) else {
        eprintln!("Missing sub-command. Available: assign · audit · wave · open · check · merge · sweep · clean · resolve · packet · validate-handoff · blackboard · evidence");
        return 2;
    };
    if first == "-h" || first == "--help" {
        print_help();
        return 0;
    }
    let Some(cmd) = canonical_subcmd(first) else {
        eprintln!("tdq_team.py: error: argument lenh: invalid choice: '{}'", first);
        return 2;
    };
    let rest = &args[1..];
    if rest.iter().any(|a| a == "-h" || a == "--help") {
        println!("usage: tdq_team.py {} [-h]", cmd);
        return 0;
    }
    let parsed = match parse_flags_and_pos(rest) {
        Ok(p) => p,
        Err(e) => { eprintln!("{}", e); return 2; }
    };
    if let Err(e) = validate_allowed_flags(cmd, &parsed.vals, &parsed.bools) {
        eprintln!("{}", e);
        return 2;
    }
    if matches!(cmd, "open" | "check" | "merge" | "resolve" | "packet" | "evidence") && parsed.pos.is_empty() {
        eprintln!("tdq_team.py {}: error: missing required positional argument", cmd);
        return 2;
    }
    let project = resolve_cli_cwd(None, default_root);
    log_team(&format!("{} · project={}", cmd, project.display()));
    match dispatch_parsed_cmd(&project, cmd, &parsed.pos, &parsed.vals, &parsed.bools) {
        Ok(rc) => rc,
        Err(e) => { eprintln!("{}", e); 1 }
    }
}

