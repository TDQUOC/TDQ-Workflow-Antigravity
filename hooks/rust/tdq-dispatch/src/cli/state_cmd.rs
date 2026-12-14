//! Full Rust CLI implementation for `tdq state ...`, `state-get`, and `state-next` (`schema_version == 6`).

use crate::cli::{resolve_cli_cwd, DELEGATE_EXIT};
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use crate::storage::now_iso_utc;
use regex::Regex;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const EXIT_SYNTAX: i32 = 2;
const BY_MAX: usize = 200;
const ARCHIFY_MOC: &str = "2026-11-09-0143";
const OPT_V242_MOC: &str = "2026-12-08-2113";
const R21_MOC: &str = crate::cli::doc_lint_cmd::R21_MOC;
const SLUG_FORMULA: &str = "YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>";

const LOI_SO_DO_DA_GO: &str = "The diagram phase was removed from the workflow on 2026-09-01 — there is no diagram to register or approve any more; go straight from spec to plan.";

const USAGE: &str = concat!(
    "Usage: tdq_state.py next [--brief] | get [key] | ",
    "init <slug> [nhanh|express|quick — express mode | chuyen-sau|deep|full — ",
    "deep mode] [--phase analyze|idle] [--kind build|investigate] [--lang <code>] [--bo-qua-lsp \"<user's reason>\"] | ",
    "set k=v ... [--no-ask-reason prd|deterministic|followup] | approve <spec|plan|quick (aliases: nhanh|express)> ",
    "[--mode main|subagent|codex] ",
    "[--by \"<user sentence>\"] [--expected-sha <sha256>] [--strict] [--bo-qua-do \"<user's reason>\"] [--no-ask-reason prd|deterministic|followup] [--exclude-op <k1,k2>] [--no-preapprove] | ",
    "escalate-to-build --by \"<user words>\" [--inline-fix] [--json] | ",
    "pause --loai mat-truy-cap|pha-huy|dau-vao-user|tran-qc --ly-do \"<why>\" | resume | ",
    "eval-enable --by \"<user words>\" | ",
    "lech add --q Qn --nguong \"<..>\" --do \"<..>\" --chon \"<..>\" --ly-do \"<..>\" | ",
    "lech list [--json] | lech duyet|bac <id> --by \"<user sentence>\" | ",
    "reset-breaker [--json] | ",
    "reset | phases-doc | modes [--json]"
);

struct PhaseRow {
    entry: &'static str,
    action: &'static str,
    cmd: &'static str,
    checklist: &'static [&'static str],
    done_when: &'static str,
    forbidden: &'static str,
}

const PHASE_ORDER: &[&str] = &[
    "no_state", "analyze", "spec", "plan", "mode", "implement", "qc", "report", "idle",
    "quick_analyze", "quick",
];

const ROW_NO_STATE: PhaseRow = PhaseRow {
    entry: "No TDQ request is open",
    action: "Ask the user to pick a lane, then open a new request",
    cmd: "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",
    checklist: &[
        "Summarise the user's request in 3-5 lines",
        "Ask the user to pick a mode: express (a small, clear job) or deep (Analysis→Spec→Plan→Implement→QC→Report)",
        "Run the init command above with a slug shaped YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>",
        "Write the request verbatim into docs/tdq/brief/<slug>.md under the first section",
    ],
    done_when: "state.json has active_request and lane",
    forbidden: "Editing code before a request is open",
};

const ROW_ANALYZE: PhaseRow = PhaseRow {
    entry: "A request is open, deep mode",
    action: "Read the code, research, interview the user in plain chat (Pure Visual Markdown Tables + Grounded Recommendation) until nothing is vague",
    cmd: "python3 scripts/tdq_state.py set phase=spec",
    checklist: &[
        "Read skills/tdq-deep/references/interview.md and product-discovery.md; route domain probes (`tdq domains route`) into .tdq-runtime/domain-probes.json",
        "Recon (B0/B1/B2): read related code via LSP/Grep/Graphify and write findings into docs/tdq/research/<slug>.md",
        "B3 Mirror + Plain-Chat Discovery: present scope & current-state summary, ask <=4 substantive questions via Pure Visual Markdown Tables + Grounded Recommendation (Pro/Risk/Example; 0 Meta Qs; never call ask_question)",
        "Record settled answers, rejected options, and >=2 pre-mortem risks into docs/tdq/brief/<slug>.md (must pass R21)",
        "No question left that changes the outcome (or Verified Exemption `--no-ask-reason prd|deterministic|followup`) → run the command above",
    ],
    done_when: "Brief passes R21 and analyze_chat_turns >= 1 (or Verified Exemption matches brief)",
    forbidden: "Writing the spec while anything is still vague; calling ask_question UI; skipping Brief R21",
};

const ROW_SPEC: PhaseRow = PhaseRow {
    entry: "Analysis is finished",
    action: "Write the spec (with its roadmap section), register spec_file, run PRE-SPEC-UX-AUDIT if UI/flow, present the summary and STOP for the user's approval",
    cmd: "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "Write docs/tdq/spec/<slug>.md (scope in/out, outputs, roadmap, QC + DoD)",
        "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
        "Run PRE-SPEC-UX-AUDIT (`tdq-reviewer`) before presenting summary and record status in §1b",
        "Present a spec summary in chat",
        "Print the approval invite line, then STOP",
        "The user approves → run the approve command above RIGHT AWAY, then write the plan in the SAME turn (never make the user send another message)",
    ],
    done_when: "spec_approved = true",
    forbidden: "Inferring that the user approved; making the user send one more turn before the plan is written",
};

const ROW_PLAN: PhaseRow = PhaseRow {
    entry: "spec_approved = true",
    action: "Write the plan with a PROPOSED mode, register plan_file, present it and STOP for approval",
    cmd: "python3 scripts/tdq_state.py approve plan --by \"<verbatim>\"",
    checklist: &[
        "PROPOSE the run mode inside the plan itself (main|subagent) + the reason",
        "Write docs/tdq/plan/<slug>.md: one task = one job + one test, with a [ ] checkbox",
        "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
        "Present the plan summary, invite the user to approve, then STOP",
        "The user approves → run the approve command above RIGHT AWAY (add --mode if the user overrode the plan's proposed mode), then build in the SAME turn",
    ],
    done_when: "plan_approved = true",
    forbidden: "Editing code before the plan is approved; withholding the approval record until the user names a mode",
};

const ROW_MODE: PhaseRow = PhaseRow {
    entry: "plan_approved = true but implement_mode is not settled",
    action: "List the modes `modes --json` reports as offerable, ask the user to choose, STOP for the answer",
    cmd: "python3 scripts/tdq_state.py approve plan --mode <main|subagent|codex> --by \"<verbatim>\"",
    checklist: &[
        "Ask the machine which modes exist: python3 scripts/tdq_state.py modes --json — offer exactly the rows with chon_duoc true, and print the ly_do of a row that is not",
        "Present the mode block per the user-facing block rules, one line of meaning per mode: inline implement = I do it sequentially right here; sub-agent implement = several agents run in parallel; codex implement = I write the red test, Codex makes it green inside the declared zone",
        "Present 1-3 lines of reasoning for the proposal, grounded IN THE PLAN itself: task count, tasks chained by dependency, how many files several tasks touch at once, whether an (mcp) label is present; plus one sentence on why not the other option. NEVER settle it for the user",
        "STOP and wait for the user to choose",
        "The user chooses → run the approve command above RIGHT AWAY, then build in the SAME turn",
    ],
    done_when: "implement_mode is not null",
    forbidden: "Editing code before the mode is settled; choosing the mode for the user",
};

const ROW_IMPLEMENT: PhaseRow = PhaseRow {
    entry: "plan_approved = true and implement_mode is settled",
    action: "Do the whole plan in one turn, mark [~] when a task starts, red→green, flip to [x] as soon as it passes",
    cmd: "python3 scripts/tdq_state.py set phase=qc",
    checklist: &[
        "Do the tasks in the order the plan gives",
        "Each task: mark [~] → write the test (red) → code → test green → flip to [x] in the plan RIGHT AWAY",
        "Never stop midway to ask 'shall I continue?'",
        "All tasks done → run the command above",
    ],
    done_when: "Every task in the plan is ticked [x]",
    forbidden: "Stopping midway; batching the ticks at the end of the turn; leaving several tasks marked [~]. Enforced, not merely advised: the Stop hook blocks the end of the turn with [TDQ:UNFINISHED] while a task is still open, and the only legal way out is `tdq_state.py pause --loai <kind> --ly-do \"<why>\"` (kinds: mat-truy-cap · pha-huy · dau-vao-user · tran-qc), whose reason is shown to the user; an unreachable spec threshold → `lech add`, not a pause",
};

const ROW_QC: PhaseRow = PhaseRow {
    entry: "Implementation is finished",
    action: "Run the spec's Definition of Done, record the results, fix what fails",
    cmd: "python3 scripts/tdq_state.py set phase=report",
    checklist: &[
        "Run every QC item of the spec, write the evidence into docs/tdq/qc/<slug>.md",
        "FAIL → add a fix task to the plan (no re-approval needed) and carry on",
        "Repeat until every item PASSes",
        "Missed a threshold but recorded `lech add` → write it 'PASS (lệch, chờ duyệt)', not FAIL",
    ],
    done_when: "Every QC item of the spec PASSes, with evidence",
    forbidden: "Ignoring a failing test; reporting PASS without running it",
};

const ROW_REPORT: PhaseRow = PhaseRow {
    entry: "QC has PASSed",
    action: "Write docs/tdq/reports/<slug>.html + Markdown: before/after state & flow, what was tested & actual test results; ask about commit",
    cmd: "python3 scripts/tdq_state.py set phase=idle",
    checklist: &[
        "Write docs/tdq/reports/<slug>.md and docs/tdq/reports/<slug>.html briefly (plain, visual & complete): before/after state & flow, what was done, what was tested & actual test results, the QC result, and what is still limited",
        "Render Archify report HTML after all Markdown edits and verify manifest status is current (gate idle blocks on missing/stale manifest)",
        "Append to the working log docs/workinglog/<today>.md",
        "Spec deviations still waiting (`tdq_state.py lech list`): ask the user to approve or reject each one; rejected → add a fix task to the plan and `set phase=implement`",
        "Ask the user: commit or not?",
    ],
    done_when: "The report is written and the user has been asked about committing",
    forbidden: "Committing or pushing before the user asks for it",
};

const ROW_IDLE: PhaseRow = PhaseRow {
    entry: "Finished, or no request opened yet",
    action: "Wait for a new request from the user",
    cmd: "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",
    checklist: &["A new request arrives → summarise it, ask for the lane, run the init command above"],
    done_when: "A new request is open",
    forbidden: "Overwriting an unfinished request without asking the user",
};

const ROW_QUICK_ANALYZE: PhaseRow = PhaseRow {
    entry: "lane = quick and phase = analyze, before the express approval",
    action: "Recon code, run a focused plain-chat discovery check (upgrade to full if >=2 substantive gaps), write Brief (R21), then present mini spec/plan",
    cmd: "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "B1 read the code — ALWAYS, never skipped (LSP -> Grep -> Graphify); run B0/B2 only when precedent or external unknown requires it",
        "Check substantive ambiguities via domain probes (.tdq-runtime/domain-probes.json): >=2 substantive gaps -> upgrade lane=full; 1 gap -> ask in plain chat (Pure Visual Markdown Tables + Grounded Recommendation, never ask_question)",
        "Write settled decisions, Q&A (or Verified Exemption `<!-- interview-skip: ... -->` + >=2 risks), and skipped B0/B2 reasons into docs/tdq/brief/<slug>.md (must pass R21)",
        "Draft the concise mini spec/plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65), present in plain chat, and STOP for user approval",
    ],
    done_when: "Brief passes R21 with analyze_chat_turns >= 1 (or Verified Exemption) and mini spec/plan is ready for approval",
    forbidden: "Skipping B1; calling ask_question UI; skipping Brief R21; approving quick with 0 chat turns and no Verified Exemption",
};

const ROW_QUICK: PhaseRow = PhaseRow {
    entry: "lane = quick",
    action: "Analyse → a mini spec/plan merged into one file → ask the QC level → wait for approval → write the working log FIRST → implement → QC at that level → a fix round if it FAILs",
    cmd: "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "Analyse: read the related code; an unknown outside the repo (a library, an API, a version) → web search through tavily-primary before writing anything",
        "Interview while a question can still CHANGE the outcome via Pure Visual Markdown Tables + Grounded Recommendation — per interview.md",
        "Write the mini spec/plan MERGED into docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65: scope in/out, tasks with tests, DoD) then present a summary in chat, with one line naming the capabilities that will be used",
        "Ask the QC level in the SAME block as the approval invite (lite|full|ultra, default full), record it with `set muc_qc=<level>`, then STOP",
        "The user approves → run the approve command above",
        "Append the plan summary to docs/workinglog/<today>.md BEFORE editing any code",
        "Implement task by task: mark [~] on the task BEFORE editing code (the edit_gate hook BLOCKS when the plan has no [~]), red→green, flip to [x] AS SOON AS that task's test is green — never batch the ticks",
        "QC at the level in `muc_qc` (lite|full|ultra): one command per DoD line, plus an item running each task's test. Record concrete verification evidence in docs/tdq/qc/<slug>.md.",
        "QC FAIL or a bug spotted → fix it. Add tasks to the plan's 'QC round N — fixes' section, fix red→green. Re-run the FAILed items plus any item the fix could have broken. Three rounds maximum; over the cap STOP, tell the user, propose switching to deep mode",
        "QC passes → run `python3 scripts/tdq_state.py set phase=report`; write the shared visual report before closing to idle",
    ],
    done_when: "quick_approved = true, the log is written, docs/tdq/qc/<slug>.md exists, no red test is left, phase is report",
    forbidden: "Implementing before the working log is written; batching the ticks at the end of the turn or leaving several tasks marked [~]; entering report with a red test or a known bug; entering report after the 3-round fix cap without telling the user",
};

const ROW_IMPL_SUBAGENT: PhaseRow = PhaseRow {
    entry: "plan_approved = true and implement_mode = subagent",
    action: "Assign the WHOLE plan first (step 0), then pipeline ready tasks up to cap (default 6 via team.max_parallel_branches) to sub-agents, merging finished branches and backfilling free slots immediately — the leader only does what cannot be split",
    cmd: "python3 scripts/tdq_state.py set phase=qc",
    checklist: &[
        "Step 0: python3 scripts/tdq_team.py assign — read the whole plan, write the map docs/tdq/team/<slug>.json (per task: dispatched / kept + reason + file zone + wave)",
        "python3 scripts/tdq_team.py audit — a map breaking the rules exits non-zero, fix it and re-run",
        "python3 scripts/tdq_team.py wave — fill up to cap slots via `open <task-id>` (`--reuse` optional), mark [>] on EVERY dispatched task (many [>] is valid, [~] still only one)",
        "Sub-agent done → `check <branch>` (writes check-cache) → `merge <branch>` (`--reuse` optional) → flip [>] to [x] RIGHT AWAY",
        "Backfill free slots via `wave`; keep reusable Swarm workers `waiting` across waves until landed; run `sweep --clean` before `phase=qc`",
    ],
    done_when: "Every task in the plan is ticked [x] and no leftover worktree remains",
    forbidden: "Doing a task the map marked as dispatched yourself on main; merging before `check` passes; leaving several tasks marked [~]",
};

const ROW_IMPL_CODEX: PhaseRow = PhaseRow {
    entry: "plan_approved = true and implement_mode = codex",
    action: "The leader splits every task in two: the leader writes the failing test, Codex makes it pass inside the declared file zone, the leader reruns it and audits the zone — the leader never hands over the test file",
    cmd: "python3 scripts/tdq_state.py set phase=qc",
    checklist: &[
        "Verify external Codex CLI availability — unavailable means STOP and tell the user, never silently fall back to another mode",
        "Per task: write the failing test first and run it to SEE it red",
        "Run the task inside the declared file zone and locked test zone",
        "Rerun the test and audit `git diff --name-only` against the declared file zone; a file outside the zone moved means roll back and redo the task",
        "Flip to [x] in the plan RIGHT AWAY once the test is green and the audit passes",
    ],
    done_when: "every task in the plan is [x], every zone audit passed, and cleanup has run",
    forbidden: "Handing the test file to Codex; letting Codex run outside the file zone; falling back to another mode when Codex is unreachable; auditing the zone against HEAD instead of that task's own mark",
};

const ROW_INV_ANALYZE: PhaseRow = PhaseRow {
    entry: "An investigation request is open, deep mode",
    action: "Scope target areas, form hypotheses, ask only if ambiguous",
    cmd: "python3 scripts/tdq_state.py set phase=spec",
    checklist: &[
        "Skim target entrypoints and list 2-4 hypotheses in docs/tdq/brief/<slug>.md (defer deep dives to implement)",
        "Run scope round only if target boundaries or decision criteria are ambiguous",
        "Ask detail questions only when an answer changes the investigation outcome",
        "No ambiguity left -> run set phase=spec (skip Archify preview)",
    ],
    done_when: "Scoping hypotheses settled, no ambiguous question left",
    forbidden: "Running deep evidence gathering in analyze or rendering Archify preview for investigate",
};

const ROW_INV_SPEC: PhaseRow = PhaseRow {
    entry: "Scoping finished (investigate, deep mode)",
    action: "Write investigation spec (Work kind: investigate, skip 2b & Archify preview), STOP for approval",
    cmd: "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "Write docs/tdq/spec/<slug>.md with header Work kind: investigate (section 2b optional, skip Archify preview)",
        "Define investigation questions, source tiers, and QC-I1..I4 DoD",
        "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
        "Present a concise summary (<=35 lines) and STOP for user approval",
    ],
    done_when: "spec_approved = true",
    forbidden: "Inventing fake module boundaries in section 2b or rendering Archify preview before approval",
};

const ROW_INV_PLAN: PhaseRow = PhaseRow {
    entry: "spec_approved = true (investigate)",
    action: "Write investigation plan (Tier 0 SAS or no_worktree shards, ask main|subagent), STOP",
    cmd: "python3 scripts/tdq_state.py approve plan --mode <main|subagent> --by \"<verbatim>\"",
    checklist: &[
        "Apply Tier 0 Zero-Fanout SAS (<=1 branch or <4 files -> main); else fan out <=4 no_worktree shards",
        "Assign shard paths docs/tdq/artifacts/<slug>/<task>.md and diagnostic scripts in docs/tdq/bench/<slug>/",
        "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
        "Present plan summary asking 1a Subagent | 1b Main (no codex), then STOP",
    ],
    done_when: "plan_approved = true",
    forbidden: "Creating git worktrees for artifact-only shards or proposing codex mode",
};

const ROW_INV_IMPLEMENT: PhaseRow = PhaseRow {
    entry: "plan_approved = true (investigate)",
    action: "Investigate via Shard+Merge, checkpoint on Weighted Burden, draft report",
    cmd: "python3 scripts/tdq_state.py set phase=qc",
    checklist: &[
        "Workers write shard logs docs/tdq/artifacts/<slug>/<task>.md and .ev.jsonl (no worktree needed)",
        "Record evidence via --claim-file/--excerpt-file and merge at barrier: python3 scripts/tdq_team.py evidence merge",
        "Flush findings whenever Weighted Burden [TDQ:DOC] triggers so /compact never drops context",
        "Draft converged findings straight into docs/tdq/reports/<slug>.md; run escalate-to-build --by if product code edits are required",
        "All tasks [x] -> run set phase=qc",
    ],
    done_when: "All tasks [x], evidence merged, report draft ready",
    forbidden: "Editing product files without escalate-to-build --by, or writing evidence.jsonl directly from workers",
};

const ROW_INV_QC: PhaseRow = PhaseRow {
    entry: "Investigation findings and draft report are ready",
    action: "Run QC-I1..I4 evidence audit and verify zero edits outside docs/tdq/",
    cmd: "python3 scripts/tdq_state.py set phase=report",
    checklist: &[
        "QC-I1: verify 100% [EV-*] tags exist in evidence.jsonl, real path:line citations, zero placeholders",
        "QC-I2/I3: verify claim vs raw/<ev_id>.txt snapshot (never trust cached summaries) plus counterfactual pass",
        "QC-I4: label claims Verified | Single-source | Inferred | Unverified; record audit in docs/tdq/qc/<slug>.md",
        "Failsafe: check git diff --name-only — any modified file outside docs/tdq/ triggers QC-F1 + QC-F4",
    ],
    done_when: "QC-I1..I4 PASS with disk evidence and clean scope",
    forbidden: "Running full product test suite when git diff stays inside docs/tdq/, or trusting cached summaries over raw snapshots",
};

const ROW_INV_QUICK_ANALYZE: PhaseRow = PhaseRow {
    entry: "lane = quick, work_kind = investigate, phase = analyze",
    action: "Record 2-3 hypotheses in brief and write mini-plan (<=60L, tol 65L)",
    cmd: "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "Skim surface entrypoints via LSP/grep and record 2-3 hypotheses in docs/tdq/brief/<slug>.md",
        "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L: hypotheses, sources, QC-I1..I4 DoD)",
        "Proceed directly to approval invite (skip Archify flow preview for investigate)",
    ],
    done_when: "Hypotheses and mini-plan <=60L (tolerance 65L) ready",
    forbidden: "Running full deep investigation inside analyze or rendering Archify flow preview",
};

const ROW_INV_QUICK: PhaseRow = PhaseRow {
    entry: "lane = quick, work_kind = investigate",
    action: "Mini-plan (<=60L, tol 65L) -> approve quick -> investigate & draft -> QC-I1..I4",
    cmd: "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
    checklist: &[
        "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L), ask QC level, STOP for approval (no Archify flow preview)",
        "After approve quick: append working log, mark [~] -> investigate -> log evidence/raw snapshots -> flip [x]",
        "Draft directly into docs/tdq/reports/<slug>.md, run QC-I1..I4 (failsafe QC-F1..F4 only if git diff touches outside docs/tdq/)",
        "QC passes -> set phase=report, render single final Archify HTML, then set phase=idle",
    ],
    done_when: "quick_approved, log, QC-I1..I4 PASS, phase=report",
    forbidden: "Rendering Archify flow preview before approval, or touching product files without escalate-to-build --by",
};

fn civil_to_unix_secs(year: i64, month: i64, day: i64, hour: i64, min: i64, sec: i64) -> i64 {
    let y = year - if month <= 2 { 1 } else { 0 };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let m_adj = month + if month > 2 { -3 } else { 9 };
    let doy = (153 * m_adj + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;
    days * 86_400 + hour * 3600 + min * 60 + sec
}

#[cfg(unix)]
fn local_tm_from_epoch(epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32,
        tm_min: i32,
        tm_hour: i32,
        tm_mday: i32,
        tm_mon: i32,
        tm_year: i32,
        tm_wday: i32,
        tm_yday: i32,
        tm_isdst: i32,
        _pad: [usize; 4],
    }
    extern "C" {
        fn localtime_r(timep: *const std::ffi::c_long, result: *mut Tm) -> *mut Tm;
    }
    let t = std::ffi::c_long::try_from(epoch).ok()?;
    let mut tm = Tm {
        tm_sec: 0,
        tm_min: 0,
        tm_hour: 0,
        tm_mday: 1,
        tm_mon: 0,
        tm_year: 70,
        tm_wday: 0,
        tm_yday: 0,
        tm_isdst: 0,
        _pad: [0; 4],
    };
    let ptr = unsafe { localtime_r(&t, &mut tm) };
    if ptr.is_null() {
        return None;
    }
    Some((tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec.clamp(0, 59)))
}

#[cfg(windows)]
fn local_tm_from_epoch(epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32,
        tm_min: i32,
        tm_hour: i32,
        tm_mday: i32,
        tm_mon: i32,
        tm_year: i32,
        tm_wday: i32,
        tm_yday: i32,
        tm_isdst: i32,
    }
    extern "C" {
        fn _localtime64_s(result: *mut Tm, timep: *const i64) -> i32;
    }
    let mut tm = Tm {
        tm_sec: 0,
        tm_min: 0,
        tm_hour: 0,
        tm_mday: 1,
        tm_mon: 0,
        tm_year: 70,
        tm_wday: 0,
        tm_yday: 0,
        tm_isdst: 0,
    };
    if unsafe { _localtime64_s(&mut tm, &epoch) } != 0 {
        return None;
    }
    Some((tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec.clamp(0, 59)))
}

#[cfg(not(any(unix, windows)))]
fn local_tm_from_epoch(_epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    None
}

fn format_iso_offset_at(epoch: i64) -> Option<String> {
    let (year, month, day, hour, min, sec) = local_tm_from_epoch(epoch)?;
    let local_secs = civil_to_unix_secs(
        i64::from(year),
        i64::from(month),
        i64::from(day),
        i64::from(hour),
        i64::from(min),
        i64::from(sec),
    );
    let offset_secs = local_secs - epoch;
    let sign = if offset_secs >= 0 { '+' } else { '-' };
    let total_mins = (offset_secs + if offset_secs >= 0 { 30 } else { -30 }) / 60;
    let abs_mins = total_mins.unsigned_abs();
    Some(format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}{}{:02}:{:02}",
        year, month, day, hour, min, sec, sign, abs_mins / 60, abs_mins % 60
    ))
}

fn now_iso_offset() -> String {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .ok()
        .map(|d| d.as_secs() as i64)
        .and_then(format_iso_offset_at)
        .unwrap_or_else(|| now_iso_utc().replacen('Z', "+00:00", 1))
}

fn log_enabled() -> bool {
    std::env::var("TDQ_LOG").as_deref() != Ok("0")
}

fn warn_log(msg: &str) {
    if log_enabled() {
        eprintln!("[{}] ⚠️ {}", now_iso_offset(), msg);
    }
}

fn info_log(msg: &str) {
    if log_enabled() {
        eprintln!("[{}] ℹ️ {}", now_iso_offset(), msg);
    }
}

fn state_iso_log(msg: &str) {
    if log_enabled() {
        let ts = now_iso_offset();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] tdq_state: {}", ts, msg);
    }
}

fn fail_syntax(msg: &str) -> i32 {
    eprintln!("{}", msg);
    eprintln!("{}", USAGE);
    EXIT_SYNTAX
}

fn abs_clean_path(p: &Path) -> String {
    let joined = if p.is_absolute() {
        p.to_path_buf()
    } else {
        std::env::current_dir().map(|c| c.join(p)).unwrap_or_else(|_| p.to_path_buf())
    };
    let mut out = PathBuf::new();
    for comp in joined.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => {
                out.pop();
            }
            c => out.push(c.as_os_str()),
        }
    }
    let s = out.to_string_lossy();
    s.strip_prefix(r"\\?\").unwrap_or(&s).to_string()
}

fn display_project_path(workspace_root: &Path) -> String {
    let clean = abs_clean_path(workspace_root);
    if clean.chars().count() <= 32 {
        return clean;
    }
    let clean_norm = clean.replace('\\', "/");
    let parts: Vec<&str> = clean_norm
        .trim_end_matches('/')
        .split('/')
        .filter(|p| !p.is_empty())
        .collect();
    let mut last_gon = clean_norm.clone();
    for take in [2usize, 1usize] {
        if parts.len() >= take {
            let short = format!("…/{}", parts[parts.len() - take..].join("/"));
            if short.chars().count() <= 32 {
                return short;
            }
            last_gon = short;
        }
    }
    let tail: String = last_gon.chars().rev().take(31).collect::<String>().chars().rev().collect();
    format!("…{}", tail)
}

fn resolve_plugin_scripts_dir(cwd: &Path, default_root: &Path) -> Option<PathBuf> {
    if let Ok(pr) = std::env::var("TDQ_PLUGIN_ROOT") {
        let cand = PathBuf::from(pr.trim()).join("scripts");
        if cand.is_dir() {
            return Some(cand);
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(pkg) = exe.parent().and_then(|p| p.parent()) {
            let cand = pkg.join("scripts");
            if cand.is_dir() {
                return Some(cand);
            }
        }
    }
    for base in [cwd, default_root] {
        let cand = base.join("plugins").join("tdq-workflow-agy").join("scripts");
        if cand.is_dir() {
            return Some(cand);
        }
    }
    std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(|h| PathBuf::from(h).join(".gemini/config/plugins/tdq-workflow-agy/scripts"))
        .filter(|p| p.is_dir())
}

fn lenh_cho_project(text: &str, cwd: &Path, default_root: &Path) -> String {
    if !text.contains("python3 scripts/") {
        return text.to_string();
    }
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"python3 scripts/([\w.-]+\.py)").unwrap());
    let scripts_dir = resolve_plugin_scripts_dir(cwd, default_root);
    re.replace_all(text, |caps: &regex::Captures<'_>| {
        let name = &caps[1];
        if cwd.join("scripts").join(name).is_file() {
            return caps[0].to_string();
        }
        if let Some(ref dir) = scripts_dir {
            let full = abs_clean_path(&dir.join(name)).replace('\\', "/");
            return format!("python3 \"{}\"", full);
        }
        caps[0].to_string()
    })
    .into_owned()
}

fn default_p0_runtime() -> Value {
    json!({
        "breaker": {
            "open": false,
            "consecutive_failures": 0,
            "last_error": null,
            "opened_at": null
        },
        "budget": {
            "soft_warned": false,
            "hard_stopped": false,
            "ratio": 0.0
        }
    })
}

fn opt_trimmed_str(val: Option<&Value>) -> Option<String> {
    val.and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
}

fn normalize_secondary_lenses(val: Option<&Value>) -> Vec<Value> {
    let items: Vec<String> = match val {
        Some(Value::String(s)) => s.split(',').map(|x| x.trim().to_string()).collect(),
        Some(Value::Array(arr)) => arr
            .iter()
            .filter_map(|v| v.as_str().map(|x| x.trim().to_string()))
            .collect(),
        _ => return Vec::new(),
    };
    let mut seen = Vec::new();
    for item in items {
        if !item.is_empty() && !seen.iter().any(|s| s == &item) {
            seen.push(item);
            if seen.len() >= 2 {
                break;
            }
        }
    }
    seen.into_iter().map(Value::String).collect()
}

fn embedded_domain_jsons() -> [&'static str; 12] {
    [
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/ai-ml.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/code-build.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/cto.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/data-analytics.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/deep-research.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/designer.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/devops.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/finance-quant.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/hardware-iot.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/ops-checklist.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/pm-ba-content.json"),
        include_str!("../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/security.json"),
    ]
}

fn overlay_domain_dir(dir: &Path, packs: &mut BTreeMap<String, Value>, skip_legacy: bool) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    let mut paths: Vec<PathBuf> = rd.flatten().map(|e| e.path()).collect();
    paths.sort();
    for path in paths {
        if path.extension().and_then(|e| e.to_str()) != Some("json") {
            continue;
        }
        if skip_legacy && path.file_name().and_then(|n| n.to_str()) == Some("research-rca.json") {
            continue;
        }
        if let Ok(raw) = fs::read_to_string(&path) {
            if let Ok(v) = serde_json::from_str::<Value>(&raw) {
                if let Some(id) = v.get("domain_id").and_then(|x| x.as_str()).map(str::trim).filter(|s| !s.is_empty()) {
                    packs.insert(id.to_string(), v);
                }
            }
        }
    }
}

fn load_domain_packs_rs(root: &Path) -> BTreeMap<String, Value> {
    let mut packs = BTreeMap::new();
    for raw in embedded_domain_jsons() {
        if let Ok(v) = serde_json::from_str::<Value>(raw) {
            if let Some(id) = v.get("domain_id").and_then(|x| x.as_str()).map(str::trim).filter(|s| !s.is_empty()) {
                packs.insert(id.to_string(), v);
            }
        }
    }
    overlay_domain_dir(&root.join("plugins/tdq-workflow-agy/scripts/defaults/domains"), &mut packs, true);
    overlay_domain_dir(&root.join("scripts/defaults/domains"), &mut packs, true);
    overlay_domain_dir(&root.join("docs/tdq/domains"), &mut packs, false);
    packs
}

fn resolve_domain_alias_rs(packs: &BTreeMap<String, Value>, raw: &str) -> String {
    let cleaned = raw.trim();
    if cleaned.is_empty() {
        return String::new();
    }
    let low = cleaned.to_ascii_lowercase();
    for k in packs.keys() {
        if k.to_ascii_lowercase() == low {
            return k.clone();
        }
    }
    for (k, pack) in packs {
        if let Some(arr) = pack.get("aliases").and_then(|v| v.as_array()) {
            if arr.iter().any(|a| a.as_str().is_some_and(|s| s.trim().to_ascii_lowercase() == low)) {
                return k.clone();
            }
        }
    }
    cleaned.to_string()
}

fn pack_requires_escalation(pack: &Value) -> bool {
    let def_kind = pack
        .get("default_work_kind")
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_ascii_lowercase())
        .unwrap_or_default();
    pack.get("escalate_on_code_edit").and_then(|v| v.as_bool()) == Some(true)
        || def_kind == "investigate"
}

fn domain_requires_escalation(root: &Path, state: &Value) -> bool {
    let Some(dom) = opt_trimmed_str(state.get("domain_id")) else { return false };
    let packs = load_domain_packs_rs(root);
    let canon = resolve_domain_alias_rs(&packs, &dom);
    packs.get(&canon).is_some_and(pack_requires_escalation)
}

fn compute_hat_rs(root: &Path, state: &Value) -> &'static str {
    if effective_work_kind(state, false) != "build" || domain_requires_escalation(root, state) {
        return "CONSULT";
    }
    let lane = effective_lane(state, false);
    let approved = if lane == Some("quick") {
        state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true)
    } else {
        state.get("plan_approved").and_then(|v| v.as_bool()) == Some(true)
    };
    if approved || matches!(effective_phase(state, false), "implement" | "qc") {
        "GON"
    } else {
        "CONSULT"
    }
}

fn two_hat_banner_rs(root: &Path, state: &Value) -> String {
    let dom = opt_trimmed_str(state.get("domain_id")).unwrap_or_else(|| {
        if effective_work_kind(state, false) == "build" {
            "code-build".to_string()
        } else {
            "investigate".to_string()
        }
    });
    let base = match opt_trimmed_str(state.get("active_persona")) {
        Some(pers) => format!("{}:{}", dom, pers),
        None => dom,
    };
    let sec: Vec<&str> = state
        .get("secondary_lenses")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str()).collect())
        .unwrap_or_default();
    let lens = if sec.is_empty() {
        base
    } else {
        format!("{}(+{})", base, sec.join(","))
    };
    format!("[TDQ:{}|lens={}]", compute_hat_rs(root, state), lens)
}

fn append_persona_history_rs(state: &mut Value, persona: &str, source: &str, at_ts: Option<&str>) {
    let clean = persona.trim();
    if clean.is_empty() {
        return;
    }
    let mut hist = state
        .get("persona_history")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();
    let same_last = hist
        .last()
        .and_then(|v| v.get("persona"))
        .and_then(|v| v.as_str())
        == Some(clean);
    if !same_last {
        let ts = at_ts.map(str::to_string).unwrap_or_else(now_iso_offset);
        hist.push(json!({ "persona": clean, "at": ts, "source": source }));
    }
    if let Some(obj) = state.as_object_mut() {
        obj.insert("persona_history".to_string(), Value::Array(hist));
    }
}

fn resolve_memory_home_rs() -> Option<PathBuf> {
    if let Ok(v) = std::env::var("TDQ_MEMORY_DIR") {
        let t = v.trim();
        if !t.is_empty() {
            return Some(PathBuf::from(t));
        }
    }
    if std::env::var("TDQ_KHONG_CHAM_MAY").as_deref().map(str::trim) == Ok("1") {
        return None;
    }
    if let Ok(v) = std::env::var("GEMINI_CONFIG_DIR") {
        let t = v.trim();
        if !t.is_empty() {
            let p = PathBuf::from(t);
            let base = if p.file_name().and_then(|n| n.to_str()) == Some("config") {
                p.parent().unwrap_or(&p).to_path_buf()
            } else {
                p
            };
            return Some(base.join("tdq-memory"));
        }
    }
    let home = if cfg!(windows) {
        std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME"))
    } else {
        std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE"))
    };
    home.filter(|h| !h.is_empty()).map(|h| PathBuf::from(h).join(".gemini").join("tdq-memory"))
}

fn read_memory_digest_cfg(root: &Path) -> (bool, usize) {
    let mut enabled = true;
    let mut max_chars = 400usize;
    for rel in ["plugins/tdq-workflow-agy/tdq-config.json", "tdq-config.json"] {
        let Ok(raw) = fs::read_to_string(root.join(rel)) else { continue };
        let Ok(v) = serde_json::from_str::<Value>(&raw) else { continue };
        if let Some(mem) = v.get("memory").and_then(|x| x.as_object()) {
            if let Some(b) = mem.get("enabled").and_then(|x| x.as_bool()) {
                enabled = b;
            }
            if let Some(n) = mem.get("digest_max_chars").and_then(|x| x.as_i64()) {
                if n > 0 {
                    max_chars = n as usize;
                }
            }
        }
    }
    if std::env::var("TDQ_MEMORY_ENABLED").as_deref() == Ok("0") {
        enabled = false;
    }
    (enabled, max_chars)
}

fn parse_iso_epoch_tz_aware(raw: &str) -> Option<f64> {
    let s = raw.trim();
    let base = crate::storage::parse_iso_utc_epoch(s)? as i64;
    let mut tail = &s[19..];
    if tail.starts_with('.') {
        let end = tail[1..].find(|c: char| !c.is_ascii_digit()).map(|i| i + 1).unwrap_or(tail.len());
        tail = &tail[end..];
    }
    let offset_secs = if tail.is_empty() || tail.starts_with('Z') || tail.starts_with('z') {
        0i64
    } else if tail.len() >= 6 && (tail.starts_with('+') || tail.starts_with('-')) && &tail[3..4] == ":" {
        let sign = if tail.starts_with('-') { -1 } else { 1 };
        let hh = tail[1..3].parse::<i64>().ok()?;
        let mm = tail[4..6].parse::<i64>().ok()?;
        sign * (hh * 3600 + mm * 60)
    } else {
        0i64
    };
    Some((base - offset_secs) as f64)
}

fn score_memory_entry_rs(entry: &Map<String, Value>, now_epoch: f64) -> f64 {
    let conf = entry.get("confidence").and_then(|v| v.as_f64()).unwrap_or(0.70);
    let uc = entry.get("use_count").and_then(|v| v.as_i64()).unwrap_or(0).max(0);
    let pinned = entry.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false);
    let ts_raw = if uc > 0 {
        entry.get("last_used_at").and_then(|v| v.as_str()).or_else(|| entry.get("created_at").and_then(|v| v.as_str()))
    } else {
        entry.get("created_at").and_then(|v| v.as_str()).or_else(|| entry.get("last_used_at").and_then(|v| v.as_str()))
    };
    let age_days = ts_raw
        .and_then(parse_iso_epoch_tz_aware)
        .map(|ep| ((now_epoch - ep) / 86_400.0).max(0.0))
        .unwrap_or(0.0);
    conf * 0.5_f64.powf(age_days / 30.0) + ((uc.min(5)) as f64) * 0.08 + if pinned { 0.35 } else { 0.0 }
}

struct RankedMemItem {
    scope_rank: u8,
    exact_dom: u8,
    score: f64,
    key: String,
    summary: String,
}

fn collect_scope_memory_items(
    path: &Path,
    scope_rank: u8,
    dom: Option<&str>,
    now_epoch: f64,
    out: &mut Vec<RankedMemItem>,
) {
    let Ok(raw) = fs::read_to_string(path) else { return };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else { return };
    let Some(entries) = val.get("entries").and_then(|v| v.as_array()) else { return };
    for entry in entries {
        let Some(obj) = entry.as_object() else { continue };
        if !obj.get("superseded_by").is_none_or(|v| v.is_null()) {
            continue;
        }
        let ent_dom = obj.get("domain_id").and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty());
        if let Some(d) = dom {
            if ent_dom.is_some_and(|ed| ed != d) {
                continue;
            }
        }
        let exact_dom = u8::from(dom.is_some() && ent_dom == dom);
        let key = obj.get("key").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let raw_sum = obj.get("summary").and_then(|v| v.as_str()).unwrap_or("");
        let summary = raw_sum.split_whitespace().collect::<Vec<_>>().join(" ");
        out.push(RankedMemItem {
            scope_rank,
            exact_dom,
            score: score_memory_entry_rs(obj, now_epoch),
            key,
            summary,
        });
    }
}

fn memory_digest_for_state(root: &Path, state: &Value) -> Option<String> {
    if std::env::var("TDQ_MEMORY_ENABLED").as_deref() == Ok("0") {
        return None;
    }
    let proj_mem = root.join("docs/tdq/memory/project-memory.json");
    let user_mem = resolve_memory_home_rs().map(|h| h.join("user-profile.json"));
    if !proj_mem.is_file() && user_mem.as_ref().is_none_or(|p| !p.is_file()) {
        return None;
    }
    let (enabled, max_chars) = read_memory_digest_cfg(root);
    if !enabled || max_chars == 0 {
        return None;
    }
    let now_epoch = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let dom = opt_trimmed_str(state.get("domain_id"));
    let mut ranked = Vec::new();
    if proj_mem.is_file() {
        collect_scope_memory_items(&proj_mem, 0, dom.as_deref(), now_epoch, &mut ranked);
    }
    if let Some(ref up) = user_mem {
        if up.is_file() {
            collect_scope_memory_items(up, 1, dom.as_deref(), now_epoch, &mut ranked);
        }
    }
    if ranked.is_empty() {
        return None;
    }
    ranked.sort_by(|a, b| {
        a.scope_rank
            .cmp(&b.scope_rank)
            .then_with(|| b.exact_dom.cmp(&a.exact_dom))
            .then_with(|| b.score.total_cmp(&a.score))
    });
    format_digest_items(&ranked, max_chars)
}

fn format_digest_items(items: &[RankedMemItem], max_chars: usize) -> Option<String> {
    if items.is_empty() || max_chars == 0 {
        return None;
    }
    let prefix = "[TDQ:MEM] ";
    let p_len = prefix.chars().count();
    if max_chars <= p_len {
        return Some(prefix.chars().take(max_chars).collect());
    }
    let mut parts: Vec<String> = Vec::new();
    let mut cur_len = p_len;
    for item in items {
        let piece = format!("{}: {}", item.key, item.summary);
        let sep = if parts.is_empty() { 0 } else { 3 };
        let piece_len = piece.chars().count();
        if cur_len + sep + piece_len <= max_chars {
            cur_len += sep + piece_len;
            parts.push(piece);
        } else if parts.is_empty() {
            let avail = max_chars - p_len;
            let clipped = if avail > 3 {
                format!("{}...", piece.chars().take(avail - 3).collect::<String>())
            } else {
                piece.chars().take(avail).collect()
            };
            parts.push(clipped);
            break;
        } else {
            break;
        }
    }
    Some(format!("{}{}", prefix, parts.join(" | ")))
}

fn default_state_value() -> Value {
    let mut m = Map::new();
    let null_keys = [
        "active_request", "previous_request", "domain_id", "active_persona",
        "origin_domain_id", "domain_source", "escalated_from_investigate",
        "lane", "brief_file", "spec_file", "spec_sha256", "spec_approved_at",
        "spec_descriptor", "spec_approved_by", "spec_bo_qua_do", "archify_bo_qua",
        "lsp_bo_qua", "plan_file", "plan_sha256", "plan_approved_at", "plan_approved_by",
        "plan_descriptor", "quick_approved_at", "quick_approved_by", "quick_descriptor",
        "implement_mode", "implement_pause", "started_at", "loai_request", "nhanh_goc",
        "nhanh_request", "eval_plan_file", "eval_enabled", "updated_at",
    ];
    for k in null_keys {
        m.insert(k.to_string(), Value::Null);
    }
    for k in ["downgrade_locked", "spec_approved", "plan_approved", "quick_approved"] {
        m.insert(k.to_string(), Value::Bool(false));
    }
    m.insert("schema_version".to_string(), json!(6));
    m.insert("work_kind".to_string(), json!("build"));
    m.insert("phase".to_string(), json!("idle"));
    m.insert("doc_lang".to_string(), json!("vi"));
    m.insert("muc_gat".to_string(), json!("full"));
    m.insert("muc_qc".to_string(), json!("full"));
    m.insert("secondary_lenses".to_string(), Value::Array(Vec::new()));
    m.insert("persona_history".to_string(), Value::Array(Vec::new()));
    m.insert("lech_spec".to_string(), Value::Array(Vec::new()));
    m.insert("phase_history".to_string(), Value::Array(Vec::new()));
    m.insert("p0_runtime".to_string(), default_p0_runtime());
    Value::Object(m)
}

fn merge_section_defaults(raw: Option<&Value>, defaults: &Value) -> Value {
    let mut out = defaults.as_object().cloned().unwrap_or_default();
    if let Some(obj) = raw.and_then(|v| v.as_object()) {
        for (k, v) in obj {
            out.insert(k.clone(), v.clone());
        }
    }
    if let Some(def_obj) = defaults.as_object() {
        for (k, v) in def_obj {
            if out.get(k).is_none_or(|x| x.is_null()) && !v.is_null() {
                out.insert(k.clone(), v.clone());
            }
        }
    }
    Value::Object(out)
}

fn normalize_lens_fields_obj(state: &mut Map<String, Value>) {
    for k in ["domain_id", "active_persona", "origin_domain_id", "domain_source"] {
        let cleaned = opt_trimmed_str(state.get(k)).map(|s| json!(s)).unwrap_or(Value::Null);
        state.insert(k.to_string(), cleaned);
    }
    let sec = normalize_secondary_lenses(state.get("secondary_lenses"));
    state.insert("secondary_lenses".to_string(), Value::Array(sec));
    let p_hist = state
        .get("persona_history")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter(|x| x.as_object().is_some_and(|o| o.get("persona").and_then(|p| p.as_str()).is_some_and(|s| !s.trim().is_empty())))
                .cloned()
                .collect::<Vec<_>>()
        })
        .unwrap_or_default();
    state.insert("persona_history".to_string(), Value::Array(p_hist));
}

fn normalize_loaded_state(obj: Map<String, Value>) -> Value {
    let mut state = default_state_value().as_object().cloned().unwrap_or_default();
    for (k, v) in obj {
        state.insert(k, v);
    }
    state.insert("schema_version".to_string(), json!(6));
    let hist = state
        .get("phase_history")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter(|m| {
                    m.as_object().is_some_and(|o| {
                        o.get("phase").and_then(|p| p.as_str()).is_some_and(|s| !s.is_empty())
                            && o.get("at").and_then(|a| a.as_str()).is_some_and(|s| !s.is_empty())
                    })
                })
                .cloned()
                .collect::<Vec<_>>()
        })
        .unwrap_or_default();
    state.insert("phase_history".to_string(), Value::Array(hist));
    let def_p0 = default_p0_runtime();
    let cur_p0 = state.get("p0_runtime").and_then(|v| v.as_object()).cloned();
    let mut p0_map = cur_p0.unwrap_or_default();
    p0_map.insert("breaker".to_string(), merge_section_defaults(p0_map.get("breaker"), &def_p0["breaker"]));
    p0_map.insert("budget".to_string(), merge_section_defaults(p0_map.get("budget"), &def_p0["budget"]));
    state.insert("p0_runtime".to_string(), Value::Object(p0_map));
    let dl = match state.get("downgrade_locked") {
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_i64().unwrap_or(0) != 0,
        _ => false,
    };
    state.insert("downgrade_locked".to_string(), json!(dl));
    normalize_lens_fields_obj(&mut state);
    Value::Object(state)
}

fn load_state_v6_checked(cwd: &Path) -> Result<Option<Value>, i32> {
    let path = cwd.join("docs").join("tdq").join("state.json");
    if !path.exists() {
        return Ok(None);
    }
    let Ok(raw) = fs::read_to_string(&path) else {
        return Err(DELEGATE_EXIT);
    };
    let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(&raw) else {
        return Err(DELEGATE_EXIT);
    };
    if obj.get("schema_version").and_then(|v| v.as_i64()) != Some(6) {
        return Err(DELEGATE_EXIT);
    }
    if obj.contains_key("diagrams") || obj.get("phase").and_then(|v| v.as_str()) == Some("diagram") {
        return Err(DELEGATE_EXIT);
    }
    Ok(Some(normalize_loaded_state(obj)))
}

fn read_state_v6(workspace_root: &Path) -> Option<Value> {
    let path = workspace_root.join("docs").join("tdq").join("state.json");
    let raw = fs::read_to_string(&path).ok()?;
    let val: Value = serde_json::from_str(&raw).ok()?;
    if val.get("schema_version").and_then(|v| v.as_i64()) != Some(6) {
        return None;
    }
    if let Some(ph) = val.get("phase").and_then(|v| v.as_str()) {
        if !matches!(ph, "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report") {
            return None;
        }
    }
    val.is_object().then_some(val)
}

fn normalize_work_kind_val(raw: Option<&Value>, warn: bool) -> &'static str {
    let Some(Value::String(s)) = raw else {
        if warn {
            warn_log("invalid work_kind — falling back to 'build'.");
        }
        return "build";
    };
    let cleaned: String = s.split_whitespace().collect::<Vec<_>>().join(" ").to_ascii_lowercase();
    match cleaned.as_str() {
        "build" | "code" | "dev" | "feature" => "build",
        "investigate" | "research" | "analysis" | "audit" | "debug-rca" | "rca" | "report"
        | "phan-tich" | "dieu-tra" | "nghien-cuu" => "investigate",
        _ => {
            if warn {
                warn_log(&format!("unknown work_kind {:?} — falling back to 'build'.", s));
            }
            "build"
        }
    }
}

fn effective_work_kind(state: &Value, warn: bool) -> &'static str {
    match state.get("work_kind") {
        None | Some(Value::Null) => "build",
        Some(v) => normalize_work_kind_val(Some(v), warn),
    }
}

fn effective_lane(state: &Value, warn: bool) -> Option<&'static str> {
    match state.get("lane") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s == "quick" => Some("quick"),
        Some(Value::String(s)) if s == "full" => Some("full"),
        Some(other) => {
            if warn {
                warn_log(&format!("invalid lane in state: {} — treated as no lane chosen.", other));
            }
            None
        }
    }
}

fn effective_phase(state: &Value, warn: bool) -> &'static str {
    match state.get("phase").and_then(|v| v.as_str()) {
        Some("idle") => "idle",
        Some("analyze") => "analyze",
        Some("spec") => "spec",
        Some("plan") => "plan",
        Some("mode") => "mode",
        Some("implement") => "implement",
        Some("qc") => "qc",
        Some("report") => "report",
        other => {
            if warn {
                warn_log(&format!(
                    "invalid phase in state: {:?} — treated as idle. Restore with: python3 scripts/tdq_state.py set phase=<idle|analyze|spec|plan|implement|qc|report>",
                    other
                ));
            }
            "idle"
        }
    }
}

fn effective_mode(state: &Value, warn: bool) -> Option<&'static str> {
    match state.get("implement_mode") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s == "main" => Some("main"),
        Some(Value::String(s)) if s == "subagent" => Some("subagent"),
        Some(Value::String(s)) if s == "codex" => Some("codex"),
        Some(other) => {
            if warn {
                warn_log(&format!("invalid implement_mode: {} — treated as no mode settled.", other));
            }
            None
        }
    }
}

fn normalize_muc_gat(raw: Option<&Value>) -> &'static str {
    let Some(Value::String(s)) = raw else {
        return "full";
    };
    match s.trim().to_ascii_lowercase().as_str() {
        "lite" => "lite",
        "full" => "full",
        "ultra" => "ultra",
        "off" => "off",
        _ => "full",
    }
}

fn normalize_doc_lang(raw: &str) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^[a-z]{2,3}(-[a-z]{2,8})*$").unwrap());
    let ma = raw.trim().to_ascii_lowercase();
    re.is_match(&ma).then_some(ma)
}

fn normalize_lane_input(raw: &str) -> Option<&'static str> {
    match raw.trim().to_lowercase().as_str() {
        "quick" | "nhanh" | "express" => Some("quick"),
        "full" | "deep" | "chuyen-sau" | "chuyensau" | "chuyên sâu" | "chuyen sau" | "chuyên-sâu" => {
            Some("full")
        }
        _ => None,
    }
}

fn normalize_mode_input(raw: &str) -> Option<&'static str> {
    let clean: String = raw.split_whitespace().collect::<Vec<_>>().join(" ").to_ascii_lowercase();
    match clean.as_str() {
        "main" | "inline" | "inline implement" | "inline-implement" => Some("main"),
        "subagent" | "sub-agent" | "sub agent" | "sub-agent implement" | "sub agent implement"
        | "subagent implement" | "sub-agent-implement" => Some("subagent"),
        "codex" | "codex implement" | "codex-implement" => Some("codex"),
        _ => None,
    }
}

fn active_req_str(state: &Value) -> Option<&str> {
    state.get("active_request").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
}

fn phase_key(state: &Value) -> &'static str {
    if active_req_str(state).is_none() {
        return "no_state";
    }
    let lane = effective_lane(state, false);
    let ph = effective_phase(state, false);
    if lane == Some("quick") {
        let q_app = state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true);
        if q_app && matches!(ph, "report" | "idle") {
            return ph;
        }
        if !q_app && ph == "analyze" {
            return "quick_analyze";
        }
        return "quick";
    }
    ph
}

fn phase_row_by_key(key: &str) -> &'static PhaseRow {
    match key {
        "no_state" => &ROW_NO_STATE,
        "analyze" => &ROW_ANALYZE,
        "spec" => &ROW_SPEC,
        "plan" => &ROW_PLAN,
        "mode" => &ROW_MODE,
        "implement" => &ROW_IMPLEMENT,
        "qc" => &ROW_QC,
        "report" => &ROW_REPORT,
        "idle" => &ROW_IDLE,
        "quick_analyze" => &ROW_QUICK_ANALYZE,
        _ => &ROW_QUICK,
    }
}

fn phase_row(state: &Value) -> &'static PhaseRow {
    let key = phase_key(state);
    if effective_work_kind(state, false) == "investigate" {
        match key {
            "analyze" => return &ROW_INV_ANALYZE,
            "spec" => return &ROW_INV_SPEC,
            "plan" => return &ROW_INV_PLAN,
            "implement" => return &ROW_INV_IMPLEMENT,
            "qc" => return &ROW_INV_QC,
            "quick_analyze" => return &ROW_INV_QUICK_ANALYZE,
            "quick" => return &ROW_INV_QUICK,
            _ => {}
        }
    }
    if key == "implement" {
        match effective_mode(state, false) {
            Some("subagent") => return &ROW_IMPL_SUBAGENT,
            Some("codex") => return &ROW_IMPL_CODEX,
            _ => {}
        }
    }
    phase_row_by_key(key)
}

fn ghi_moc_phase(state: &mut Value, phase: &str, at: Option<&str>) -> bool {
    let Some(obj) = state.as_object_mut() else {
        return false;
    };
    let hist = obj.entry("phase_history").or_insert_with(|| Value::Array(Vec::new()));
    if !hist.is_array() {
        *hist = Value::Array(Vec::new());
    }
    let arr = hist.as_array_mut().unwrap();
    if arr.last().and_then(|m| m.get("phase")).and_then(|v| v.as_str()) == Some(phase) {
        return false;
    }
    let stamp = at.map(str::to_string).unwrap_or_else(now_iso_offset);
    arr.push(json!({ "phase": phase, "at": stamp }));
    true
}

fn format_doc_status(state: &Value, file_key: &str, app_key: &str) -> String {
    match state.get(file_key).and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
        Some(f) => {
            let ok = state.get(app_key).and_then(|v| v.as_bool()) == Some(true);
            format!("{} — {}", f, if ok { "✔ approved" } else { "⏳ awaiting approval" })
        }
        None => "(none)".to_string(),
    }
}

fn render_state_md(cwd: &Path, default_root: &Path, state: &Value) -> String {
    let lane = effective_lane(state, false).unwrap_or("(not chosen)");
    let row = phase_row(state);
    let q_app = state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true);
    let quick = if lane != "quick" { "(not applicable)" } else if q_app { "✔ approved" } else { "⏳ awaiting approval" };
    let updated = state.get("updated_at").and_then(|v| v.as_str()).map(str::to_string).unwrap_or_else(now_iso_offset);
    let doc_lang = state.get("doc_lang").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).unwrap_or("vi");
    let next_cmd = row.cmd.replace("python3 scripts/tdq_state.py ", "tdq state ");
    let lines = [
        "# TDQ STATE (generated — do not hand-edit)".to_string(),
        format!("Updated: {} · Project: {} · schema 6", updated, abs_clean_path(cwd)),
        String::new(),
        "| Field | Value |".to_string(),
        "|---|---|".to_string(),
        format!("| Request | {} |", active_req_str(state).unwrap_or("(none)")),
        format!("| Work kind | {} |", effective_work_kind(state, false)),
        format!("| Lane | {} |", lane),
        format!("| Phase | {} |", effective_phase(state, false)),
        format!("| Spec | {} |", format_doc_status(state, "spec_file", "spec_approved")),
        format!("| Plan | {} |", format_doc_status(state, "plan_file", "plan_approved")),
        format!("| Quick approval | {} |", quick),
        format!("| Doc language | {} |", doc_lang),
        format!("| Lean level | {} |", normalize_muc_gat(state.get("muc_gat"))),
        format!("| QC level | {} |", normalize_muc_gat(state.get("muc_qc"))),
        format!("| Run mode | {} |", effective_mode(state, false).unwrap_or("(not settled)")),
        String::new(),
        "## Where we are".to_string(),
        format!("{}. Forbidden: {}.", row.entry, row.forbidden),
        String::new(),
        "## What comes next".to_string(),
        format!("{}.", row.action),
        "```".to_string(),
        next_cmd,
        "```".to_string(),
        format!("Done when: {}", row.done_when),
        String::new(),
        "> Write state only through `tdq state` (fallback: `python3 scripts/tdq_state.py …`). Unsure where you stand → run `tdq state next`.".to_string(),
        String::new(),
    ];
    lenh_cho_project(&lines.join("\n"), cwd, default_root)
}

fn save_state(cwd: &Path, default_root: &Path, state: &mut Value) -> Result<(), i32> {
    let state_path = cwd.join("docs").join("tdq").join("state.json");
    let md_path = cwd.join("docs").join("tdq").join("STATE.md");
    let Ok(_guard) = acquire_sidecar_lock(&state_path, Duration::from_secs(5)) else {
        return Err(DELEGATE_EXIT);
    };
    if let Some(obj) = state.as_object_mut() {
        obj.insert("updated_at".to_string(), json!(now_iso_offset()));
    }
    let mut payload = serde_json::to_string_pretty(state).map_err(|_| DELEGATE_EXIT)?;
    payload.push('\n');
    atomic_write_file(&state_path, payload.as_bytes()).map_err(|_| DELEGATE_EXIT)?;
    let md = render_state_md(cwd, default_root, state);
    if let Err(err) = atomic_write_file(&md_path, md.as_bytes()) {
        warn_log(&format!("could not write docs/tdq/STATE.md: {}", err));
    }
    Ok(())
}

fn py_val_or_none(state: &Value, key: &str) -> String {
    match state.get(key) {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => "None".to_string(),
        Some(v) => v.to_string(),
    }
}

fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

fn echo_state(cmd: &str, state: &Value, want_json: bool, root: &Path) -> i32 {
    if want_json {
        println!("{}", serde_json::to_string_pretty(state).unwrap_or_else(|_| "{}".to_string()));
    } else {
        let mut line = format!(
            "✅ {}: request={} lane={} phase={}",
            cmd,
            py_val_or_none(state, "active_request"),
            py_val_or_none(state, "lane"),
            py_val_or_none(state, "phase")
        );
        if active_req_str(state).is_some() {
            line.push_str(" · ");
            line.push_str(&two_hat_banner_rs(root, state));
        }
        println!("{}", line);
    }
    0
}

fn pop_bool_flag(args: &[String], flag: &str) -> (Vec<String>, bool) {
    let mut out = Vec::with_capacity(args.len());
    let mut seen = false;
    for a in args {
        if a == flag {
            seen = true;
        } else {
            out.push(a.clone());
        }
    }
    (out, seen)
}

fn is_valid_date(y: i32, m: u32, d: u32) -> bool {
    if !(1..=12).contains(&m) || d == 0 {
        return false;
    }
    let leap = (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0);
    let max_d = match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if leap { 29 } else { 28 },
        _ => return false,
    };
    d <= max_d
}

fn parse_slug(slug: &str) -> Option<(String, Option<String>, String)> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$").unwrap());
    let caps = re.captures(slug.trim())?;
    let y: i32 = caps[1].parse().ok()?;
    let m: u32 = caps[2].parse().ok()?;
    let d: u32 = caps[3].parse().ok()?;
    if !is_valid_date(y, m, d) {
        return None;
    }
    let ngay = format!("{:04}-{:02}-{:02}", y, m, d);
    let rest = &caps[4];
    if let Some((head, tail)) = rest.split_once('-') {
        if head.len() == 4 && head.bytes().all(|b| b.is_ascii_digit()) && !tail.is_empty() {
            let hh: u32 = head[..2].parse().ok()?;
            let mm: u32 = head[2..].parse().ok()?;
            if hh <= 23 && mm <= 59 {
                return Some((ngay, Some(head.to_string()), tail.to_string()));
            }
        }
    }
    Some((ngay, None, rest.to_string()))
}

fn sha256_noi_dung(path: &Path) -> std::io::Result<String> {
    let raw = fs::read_to_string(path)?.replace("\r\n", "\n");
    let mut offset = 0usize;
    let mut found = false;
    for line in raw.split_inclusive('\n') {
        if line.starts_with("## ") {
            found = true;
            break;
        }
        offset += line.len();
    }
    let slice = if found { &raw.as_bytes()[offset..] } else { raw.as_bytes() };
    Ok(format!("{:x}", Sha256::digest(slice)))
}

/// Return true when `docs/tdq/.tdq-test.jsonl` has > 2 `tron-bo` runs for `active_req`.
fn has_full_suite_overrun_candidate(workspace_root: &Path, active_req: &str) -> bool {
    tron_bo_vuot_counts(workspace_root, active_req).is_some()
}

fn tron_bo_vuot_counts(workspace_root: &Path, active_req: &str) -> Option<(usize, usize)> {
    let test_log = workspace_root.join("docs").join("tdq").join(".tdq-test.jsonl");
    let raw = fs::read_to_string(&test_log).ok()?;
    let mut runs = 0usize;
    let mut red = false;
    for line in raw.lines() {
        let Ok(row) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        let action = row.get("action").and_then(|v| v.as_str()).unwrap_or("");
        if row.get("kind").and_then(|v| v.as_str()) == Some("tron-bo")
            && row.get("request").and_then(|v| v.as_str()) == Some(active_req)
            && !matches!(action, "reused" | "joined")
        {
            runs += 1;
            if row.get("ok").and_then(|v| v.as_bool()) == Some(false) {
                red = true;
            }
        }
    }
    let budget = if red { 3 } else { 2 };
    (runs > budget).then_some((runs, budget))
}

const WRITABLE_VIA_SET: &[&str] = &[
    "lane",
    "doc_lang",
    "muc_gat",
    "muc_qc",
    "work_kind",
    "domain_id",
    "active_persona",
    "secondary_lenses",
    "downgrade_locked",
    "phase",
    "brief_file",
    "spec_file",
    "plan_file",
    "implement_mode",
    "nhanh_goc",
    "nhanh_request",
    "loai_request",
    "diagrams",
    "eval_plan_file",
];

fn all_pending_deviations(state: &Value) -> Vec<&Value> {
    state
        .get("lech_spec")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter(|m| m.get("trang_thai").and_then(|t| t.as_str()) == Some("cho"))
                .collect()
        })
        .unwrap_or_default()
}

fn pending_deviations(state: &Value) -> Vec<&Value> {
    if !matches!(phase_key(state), "qc" | "report") {
        return Vec::new();
    }
    all_pending_deviations(state)
}

fn cut_str(val: Option<&Value>, limit: usize) -> String {
    let raw = match val {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => String::new(),
        Some(v) => v.to_string(),
    };
    let text = raw.split_whitespace().collect::<Vec<_>>().join(" ");
    let count = text.chars().count();
    if count <= limit {
        text
    } else {
        let head: String = text.chars().take(limit.saturating_sub(1)).collect();
        format!("{}…", head)
    }
}

fn build_next_headline(cwd: &Path, state: &Value, over: Option<(usize, usize)>) -> String {
    let mut head = match active_req_str(state) {
        None => format!("[TDQ:NEXT] no request · phase idle · Project: {}", display_project_path(cwd)),
        Some(r) => {
            let kind_sfx = if effective_work_kind(state, false) == "investigate" { " · kind:inv" } else { "" };
            format!(
                "[TDQ:NEXT] {} · lane {} · phase {} · Project: {}{}",
                r,
                effective_lane(state, false).unwrap_or("?"),
                phase_key(state),
                display_project_path(cwd),
                kind_sfx
            )
        }
    };
    if let Some((runs, budget)) = over {
        head = format!("{} · full suite {}/{}", head, runs, budget);
    }
    head
}

fn append_pending_deviations(lines: &mut Vec<String>, pending: &[&Value]) {
    lines.push(format!("Pending spec deviations ({}) — ask the user to approve or reject each:", pending.len()));
    for m in pending.iter().take(3) {
        let id_s = m.get("id").map(|v| v.to_string()).unwrap_or_default();
        lines.push(format!(
            "  #{} {}: {} → measured {} · applied: {}",
            id_s, cut_str(m.get("q"), 8), cut_str(m.get("nguong"), 60),
            cut_str(m.get("do"), 60), cut_str(m.get("chon"), 60)
        ));
    }
    if pending.len() > 3 {
        lines.push(format!("  … +{} more: python3 scripts/tdq_state.py lech list", pending.len() - 3));
    }
    lines.push("  Decide: python3 scripts/tdq_state.py lech duyet|lech bac <id> --by \"<user words>\" · rejected → fix task + set phase=implement".to_string());
}

fn render_next_output(cwd: &Path, default_root: &Path, state: &Value, brief: bool) -> String {
    let over = active_req_str(state).and_then(|r| {
        matches!(phase_key(state), "implement" | "qc").then(|| tron_bo_vuot_counts(cwd, r)).flatten()
    });
    let head = build_next_headline(cwd, state, over);
    let pending = pending_deviations(state);
    if brief {
        let out = if pending.is_empty() {
            head
        } else {
            format!("{} · {} pending spec deviation(s) → python3 scripts/tdq_state.py lech list", head, pending.len())
        };
        return lenh_cho_project(&out, cwd, default_root);
    }
    let row = phase_row(state);
    let mut lines = vec![
        head,
        format!("Lean level: {}", normalize_muc_gat(state.get("muc_gat"))),
        format!("QC level: {}", normalize_muc_gat(state.get("muc_qc"))),
        format!("Next: {}", row.action),
        "Command:".to_string(),
        format!("  {}", row.cmd),
        "Checklist (copy into your answer, tick as you go):".to_string(),
    ];
    for item in row.checklist {
        lines.push(format!("- [ ] {}", item));
    }
    lines.push(format!("Done when: {}", row.done_when));
    if let Some((runs, budget)) = over {
        lines.push(format!(
            "Full test suite ran {} times this request (budget {}): between steps run python3 scripts/tdq_test.py vung-cham; the full suite belongs to the QC gates.",
            runs, budget
        ));
    }
    if !pending.is_empty() {
        append_pending_deviations(&mut lines, &pending);
    }
    if !brief && active_req_str(state).is_some() && matches!(phase_key(state), "analyze" | "quick_analyze") {
        if let Some(mem_line) = memory_digest_for_state(cwd, state) {
            lines.push(mem_line);
        }
        if let Some(probes_summary) = crate::storage::read_runtime_probes_summary(cwd) {
            lines.push(format!("Active domain probes: {}", probes_summary));
        }
    }
    lenh_cho_project(&lines.join("\n"), cwd, default_root)
}

/// Execute read-only `state-get [<key>] [--cwd <dir>]`, returning 20 when fallback is required.
pub fn run_state_get(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut cwd_arg, mut key_arg) = (None, None);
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
        return DELEGATE_EXIT;
    };
    let Some(obj) = val.as_object() else {
        return DELEGATE_EXIT;
    };
    if let Some(key) = key_arg {
        let Some(field) = obj.get(&key) else {
            return DELEGATE_EXIT;
        };
        print_state_field(field);
        return 0;
    }
    println!("{}", serde_json::to_string_pretty(&val).unwrap_or_else(|_| "{}".to_string()));
    0
}

fn print_state_field(field: &Value) {
    match field {
        Value::Null => println!(),
        Value::String(s) => println!("{}", s),
        other => println!("{}", serde_json::to_string(other).unwrap_or_default()),
    }
}

/// Execute read-only `state-next --brief [--cwd <dir>]`, returning 20 on full/complex states.
pub fn run_state_next(args: &[String], default_root: &Path) -> i32 {
    let mut parser = lexopt::Parser::from_args(args);
    let (mut brief, mut cwd_arg) = (false, None);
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
        || !matches!(phase, "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report")
        || !matches!(work_kind, "build" | "investigate")
    {
        return DELEGATE_EXIT;
    }
    if matches!(phase, "implement" | "qc") && has_full_suite_overrun_candidate(&root, req) {
        return DELEGATE_EXIT;
    }
    println!("{}", render_next_output(&root, default_root, &val, true));
    0
}

fn cmd_get(args: &[String], root: &Path) -> i32 {
    let state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    if let Some(key) = args.first() {
        let Some(field) = state.get(key) else {
            warn_log(&format!("Key not in state: {}", key));
            println!();
            return 0;
        };
        print_state_field(field);
    } else {
        println!("{}", serde_json::to_string_pretty(&state).unwrap_or_else(|_| "{}".to_string()));
    }
    0
}

fn cmd_next(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let mut brief = false;
    for arg in args {
        if arg == "--brief" {
            brief = true;
        } else {
            return fail_syntax(&format!("Invalid argument: {}", arg));
        }
    }
    let state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    let _ = effective_phase(&state, true);
    let _ = effective_lane(&state, true);
    let _ = effective_mode(&state, true);
    println!("{}", render_next_output(root, default_root, &state, brief));
    0
}

fn cmd_modes(args: &[String], root: &Path) -> i32 {
    let want_json = match args {
        [] => false,
        [a] if a == "--json" => true,
        _ => return fail_syntax(&format!("Invalid argument: {}", args.join(" "))),
    };
    if root.join("scripts").join("tdq_codex.py").exists() {
        return DELEGATE_EXIT;
    }
    let rows = json!([
        {"ma": "main", "nhan": "inline implement", "chon_duoc": true, "ly_do": ""},
        {"ma": "subagent", "nhan": "sub-agent implement", "chon_duoc": true, "ly_do": ""},
        {"ma": "codex", "nhan": "codex implement", "chon_duoc": false, "ly_do": "chưa có tầng CLI Codex (scripts/tdq_codex.py)"}
    ]);
    if want_json {
        println!("{}", serde_json::to_string(&rows).unwrap_or_else(|_| "[]".to_string()));
    } else {
        for r in rows.as_array().unwrap() {
            let ok = r["chon_duoc"].as_bool().unwrap_or(false);
            let dau = if ok { "o" } else { "x" };
            let duoi = if ok {
                String::new()
            } else {
                format!(" — {}", r["ly_do"].as_str().unwrap_or(""))
            };
            println!("[{}] {} · {}{}", dau, r["ma"].as_str().unwrap(), r["nhan"].as_str().unwrap(), duoi);
        }
    }
    0
}

fn conv_plugin_cmd(cmd: &str, plugin_root: bool) -> String {
    if !plugin_root {
        return cmd.to_string();
    }
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"python3 scripts/(\S+\.py)").unwrap());
    re.replace_all(cmd, r#"python3 "$${PLUGIN_ROOT}/scripts/$1""#).into_owned()
}

fn build_phases_doc_lines(plugin_root: bool) -> Vec<String> {
    let esc = |s: &str| s.replace('|', "\\|");
    let regen = format!(
        "{} phases-doc{} > <file>",
        conv_plugin_cmd("python3 scripts/tdq_state.py", plugin_root),
        if plugin_root { " --plugin-root" } else { "" }
    );
    let mut lines = vec![
        "# TDQ phase table (generated — do NOT hand-edit)".to_string(),
        String::new(),
        format!("Regenerate: `{}`.", regen),
        "Source: the `PHASE_TABLE` constant in `scripts/tdq_state.py`.".to_string(),
        "Whatever phase you stand in, do only that phase's job, then run exactly its command.".to_string(),
        String::new(),
        "| phase | entered when | the single job | command onward | done when | forbidden |".to_string(),
        "|---|---|---|---|---|---|".to_string(),
    ];
    for &name in PHASE_ORDER {
        let row = phase_row_by_key(name);
        let cmd = conv_plugin_cmd(row.cmd, plugin_root);
        lines.push(format!(
            "| `{}` | {} | {} | `{}` | {} | {} |",
            name, esc(row.entry), esc(row.action), esc(&cmd), esc(row.done_when), esc(row.forbidden)
        ));
    }
    lines.extend([
        String::new(),
        "The commands verbatim (copy-paste, no escaping):".to_string(),
        String::new(),
        "```".to_string(),
    ]);
    for &name in PHASE_ORDER {
        lines.push(format!("{}: {}", name, conv_plugin_cmd(phase_row_by_key(name).cmd, plugin_root)));
    }
    lines.extend([
        "```".to_string(),
        String::new(),
        format!("Detailed checklist of the running phase: `{} next`.", conv_plugin_cmd("python3 scripts/tdq_state.py", plugin_root)),
        String::new(),
    ]);
    lines
}

fn cmd_phases_doc(args: &[String]) -> i32 {
    let plugin_root = match args {
        [] => false,
        [a] if a == "--plugin-root" => true,
        _ => return fail_syntax(&format!("Invalid argument: {}", args.join(" "))),
    };
    print!("{}", build_phases_doc_lines(plugin_root).join("\n"));
    0
}

const LSP_FILE_BANG: &str = "docs/tdq/.tdq-lsp-module.json";
const LSP_HAN_GIAY: u64 = 24 * 3600;
const LSP_NGUONG_FILE: usize = 3;

fn lsp_sha1_hex16(data: &[u8]) -> String {
    let mut h: [u32; 5] = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut buf = data.to_vec();
    buf.push(0x80);
    while buf.len() % 64 != 56 {
        buf.push(0);
    }
    buf.extend_from_slice(&bit_len.to_be_bytes());
    for chunk in buf.as_chunks::<64>().0 {
        let mut w = [0u32; 80];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([chunk[i * 4], chunk[i * 4 + 1], chunk[i * 4 + 2], chunk[i * 4 + 3]]);
        }
        for i in 16..80 {
            w[i] = (w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]).rotate_left(1);
        }
        let (mut a, mut b, mut c, mut d, mut e) = (h[0], h[1], h[2], h[3], h[4]);
        for (i, &wi) in w.iter().enumerate() {
            let (f, k) = match i {
                0..=19 => ((b & c) | ((!b) & d), 0x5A827999u32),
                20..=39 => (b ^ c ^ d, 0x6ED9EBA1u32),
                40..=59 => ((b & c) | (b & d) | (c & d), 0x8F1BBCDCu32),
                _ => (b ^ c ^ d, 0xCA62C1D6u32),
            };
            let temp = a.rotate_left(5).wrapping_add(f).wrapping_add(e).wrapping_add(k).wrapping_add(wi);
            e = d;
            d = c;
            c = b.rotate_left(30);
            b = a;
            a = temp;
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
    }
    format!("{:08x}{:08x}", h[0], h[1])
}

fn lsp_read_mcp_args(default_root: &Path) -> Vec<String> {
    let home = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(PathBuf::from);
    let force_claude = std::env::var("TDQ_HOST").is_ok_and(|h| h.trim().eq_ignore_ascii_case("claude"));
    let force_agy = std::env::var("TDQ_HOST").is_ok_and(|h| matches!(h.trim().to_ascii_lowercase().as_str(), "antigravity" | "agy"));
    let mut cands = Vec::new();
    if let Some(ref h) = home {
        let has_gem = h.join(".gemini/config").is_dir() || h.join(".gemini/antigravity").is_dir();
        if force_agy || (!force_claude && has_gem && !h.join(".claude.json").exists() && !h.join(".claude").is_dir()) {
            cands.push(h.join(".gemini/config/mcp_config.json"));
            cands.push(h.join(".gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
        } else {
            cands.push(h.join(".claude.json"));
            if !force_claude && has_gem {
                cands.push(h.join(".gemini/config/mcp_config.json"));
                cands.push(h.join(".gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
            }
        }
    }
    if let Ok(pr) = std::env::var("TDQ_PLUGIN_ROOT") {
        cands.push(PathBuf::from(pr).join("mcp_config.json"));
    }
    cands.push(default_root.join("plugins/tdq-workflow-agy/mcp_config.json"));
    for cand in cands {
        let Ok(raw) = fs::read_to_string(&cand) else { continue };
        let Ok(val) = serde_json::from_str::<Value>(&raw) else { continue };
        if let Some(arr) = val.pointer("/mcpServers/lsp/args").and_then(Value::as_array) {
            return arr.iter().filter_map(|v| v.as_str().map(str::to_string)).collect();
        }
    }
    Vec::new()
}

fn lsp_ext_lang(name: &str) -> Option<&'static str> {
    let ext = Path::new(name).extension().and_then(|e| e.to_str())?;
    match format!(".{}", ext).as_str() {
        ".py" => Some("python"),
        ".ts" | ".tsx" | ".mts" => Some("typescript"),
        ".js" | ".jsx" | ".mjs" | ".cjs" => Some("javascript"),
        ".go" => Some("go"),
        ".rs" => Some("rust"),
        ".java" => Some("java"),
        ".rb" => Some("ruby"),
        ".php" => Some("php"),
        ".c" | ".h" => Some("c"),
        ".cpp" | ".cc" | ".hpp" => Some("cpp"),
        ".cs" => Some("csharp"),
        ".kt" | ".kts" => Some("kotlin"),
        ".lua" => Some("lua"),
        ".swift" => Some("swift"),
        ".zig" => Some("zig"),
        ".css" | ".scss" => Some("css"),
        ".html" => Some("html"),
        ".tf" => Some("terraform"),
        ".scala" => Some("scala"),
        ".gleam" => Some("gleam"),
        ".ex" | ".exs" => Some("elixir"),
        ".prisma" => Some("prisma"),
        ".sql" => Some("sql"),
        ".clj" | ".cljs" => Some("clojure"),
        ".nix" => Some("nix"),
        ".dart" => Some("dart"),
        _ => None,
    }
}

fn lsp_markers_for_family(ho: &str) -> &'static [&'static str] {
    match ho {
        "typescript" => &["tsconfig.json", "jsconfig.json", "package.json"],
        "python" => &["pyrightconfig.json", "pyproject.toml", "setup.py", "setup.cfg"],
        "lua" => &[".luarc.json", ".luarc.jsonc"],
        "c" | "cpp" => &["compile_commands.json", "compile_flags.txt"],
        "go" => &["go.mod"],
        "rust" => &["Cargo.toml"],
        "java" | "kotlin" => &["pom.xml", "build.gradle", "build.gradle.kts"],
        "ruby" => &["Gemfile", "*.gemspec"],
        "php" => &["composer.json"],
        "csharp" => &["*.csproj", "*.sln"],
        "swift" => &["Package.swift"],
        "zig" => &["build.zig"],
        "scala" => &["build.sbt", "build.sc"],
        "gleam" => &["gleam.toml"],
        "elixir" => &["mix.exs"],
        "dart" => &["pubspec.yaml"],
        "clojure" => &["deps.edn", "project.clj"],
        "nix" => &["flake.nix", "default.nix"],
        "terraform" => &["main.tf", ".terraform.lock.hcl"],
        "prisma" => &["schema.prisma", "package.json"],
        "sql" => &[".sqls.yml", "config.yml"],
        _ => &[],
    }
}

fn lsp_skip_dir(name: &str) -> bool {
    matches!(
        name,
        ".git" | "node_modules" | ".venv" | "venv" | "__pycache__" | "dist" | "build"
            | "graphify-out" | ".pytest_cache" | ".mypy_cache" | "target" | "vendor"
    ) || name.starts_with("portable_")
        || name.starts_with('.')
}

fn lsp_skip_rel(rel: &str) -> bool {
    let t = rel.trim_matches('/');
    !t.is_empty()
        && t != "."
        && ["plugins", "docs/architecture", "docs/tdq/artifacts", "docs/tdq/cache"]
            .iter()
            .any(|p| t == *p || t.starts_with(&format!("{p}/")))
}

fn lsp_collect_files(project: &Path) -> BTreeMap<String, Vec<String>> {
    let mut by_dir: BTreeMap<String, Vec<String>> = BTreeMap::new();
    if project.join(".git").exists() {
        if let Ok(out) = Command::new("git")
            .args(["-C", &project.to_string_lossy(), "ls-files", "-co", "--exclude-standard", "-z"])
            .output()
        {
            if out.status.success() {
                for slice in out.stdout.split(|&b| b == 0) {
                    let s = String::from_utf8_lossy(slice).trim().replace('\\', "/");
                    if s.is_empty() { continue; }
                    let (dir, name) = s.rsplit_once('/').unwrap_or(("", s.as_str()));
                    if !dir.split('/').filter(|p| !p.is_empty()).any(lsp_skip_dir) && !lsp_skip_rel(dir) {
                        by_dir.entry(if dir.is_empty() { ".".into() } else { dir.into() }).or_default().push(name.into());
                    }
                }
                return by_dir;
            }
        }
    }
    let mut stack = vec![(project.to_path_buf(), ".".to_string())];
    while let Some((dir_path, rel)) = stack.pop() {
        let Ok(entries) = fs::read_dir(&dir_path) else { continue };
        let mut names = Vec::new();
        for entry in entries.flatten() {
            let p = entry.path();
            let name = entry.file_name().to_string_lossy().into_owned();
            if p.is_dir() {
                let sub = if rel == "." { name.clone() } else { format!("{rel}/{name}") };
                if !lsp_skip_dir(&name) && !lsp_skip_rel(&sub) {
                    stack.push((p, sub));
                }
            } else if p.is_file() {
                names.push(name);
            }
        }
        by_dir.insert(rel, names);
    }
    by_dir
}

fn lsp_deepest_root(rel: &str, roots: &HashSet<String>) -> String {
    let mut cur = rel.to_string();
    while !cur.is_empty() && cur != "." {
        if roots.contains(&cur) {
            return cur;
        }
        cur = cur.rsplit_once('/').map(|(p, _)| p.to_string()).unwrap_or_else(|| ".".to_string());
    }
    ".".to_string()
}

fn lsp_marker_present(ho: &str, files: &HashSet<String>) -> String {
    for &moc in lsp_markers_for_family(ho) {
        if let Some(suf) = moc.strip_prefix("*.") {
            let mut sorted: Vec<&String> = files.iter().collect();
            sorted.sort();
            if let Some(m) = sorted.into_iter().find(|f| f.ends_with(&format!(".{suf}"))) {
                return m.clone();
            }
        } else if files.contains(moc) {
            return moc.to_string();
        }
    }
    String::new()
}

struct LspModLite {
    id: String,
    lang: String,
    goc: String,
    moc: String,
}

fn lsp_detect_modules(project: &Path) -> Vec<LspModLite> {
    let by_dir = lsp_collect_files(project);
    let families = ["typescript", "python", "lua", "c", "cpp", "go", "rust", "java", "ruby", "php", "csharp", "kotlin", "swift", "zig", "scala", "gleam", "elixir", "dart", "clojure", "nix", "terraform", "prisma", "sql", "css", "html"];
    let mut goc_map: HashMap<&str, HashMap<String, String>> = HashMap::new();
    let mut nguon: HashMap<&str, Vec<(String, &'static str)>> = HashMap::new();
    for (rel, files) in &by_dir {
        let fset: HashSet<String> = files.iter().cloned().collect();
        for &ho in &families {
            let moc = lsp_marker_present(ho, &fset);
            if !moc.is_empty() {
                goc_map.entry(ho).or_default().insert(rel.clone(), moc);
            }
        }
        for name in files {
            if let Some(lang) = lsp_ext_lang(name) {
                nguon.entry(if lang == "javascript" { "typescript" } else { lang }).or_default().push((rel.clone(), lang));
            }
        }
    }
    let mut out = Vec::new();
    for (ho, list) in nguon {
        let goc_ho = goc_map.get(ho).cloned().unwrap_or_default();
        let ho_roots: HashSet<String> = goc_ho.keys().cloned().collect();
        let mut nhom: HashMap<String, Vec<&'static str>> = HashMap::new();
        for (rel, lang) in list {
            nhom.entry(lsp_deepest_root(&rel, &ho_roots)).or_default().push(lang);
        }
        while let Some(g) = nhom.iter().filter(|(k, v)| k.as_str() != "." && v.len() < LSP_NGUONG_FILE).map(|(k, _)| k.clone()).max_by_key(|r| r.matches('/').count()) {
            let parent_dir = g.rsplit_once('/').map(|(p, _)| p).unwrap_or(".");
            let combined: HashSet<String> = nhom.keys().cloned().chain(ho_roots.iter().cloned()).collect();
            let cha = lsp_deepest_root(parent_dir, &combined);
            let moved = nhom.remove(&g).unwrap_or_default();
            nhom.entry(cha).or_default().extend(moved);
        }
        for (g, langs) in nhom.into_iter().filter(|(_, v)| v.len() >= LSP_NGUONG_FILE) {
            let lang = if ho == "typescript" && !langs.contains(&"typescript") { "javascript" } else { ho };
            out.push(LspModLite { id: format!("{lang}:{g}"), lang: lang.into(), moc: goc_ho.get(&g).cloned().unwrap_or_default(), goc: g });
        }
    }
    out.sort_by(|a, b| a.id.cmp(&b.id));
    out
}

fn lsp_dong_mcp(args: &[String], lang: &str) -> String {
    let khai: HashSet<&str> = args.iter().filter_map(|a| a.split_once(':').map(|(k, _)| k)).collect();
    let target = if khai.contains(lang) { lang } else if lang == "javascript" && khai.contains("typescript") { "typescript" } else { "" };
    if target.is_empty() {
        return String::new();
    }
    args.iter().find(|a| a.split_once(':').is_some_and(|(k, _)| k == target)).cloned().unwrap_or_default()
}

fn lsp_phan_xu_status(project: &Path, m: &LspModLite, muc: Option<&Value>, mcp_args: &[String], now_s: u64) -> (&'static str, String) {
    if matches!(m.lang.as_str(), "css" | "html" | "yaml" | "json" | "dockerfile") {
        return ("KHONG_DU_MAU", "ngôn ngữ đánh dấu, không có đồ thị import để kiểm".into());
    }
    let Some(kq) = muc.and_then(|v| v.get("ket_qua")).and_then(Value::as_object) else {
        return ("CHUA_KIEM", "chưa chạy kịch bản".into());
    };
    let mtime: u64 = if m.moc.is_empty() {
        0
    } else {
        fs::metadata(project.join(&m.goc).join(&m.moc)).ok().and_then(|md| md.modified().ok()).and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs()).unwrap_or(0)
    };
    let dong = lsp_dong_mcp(mcp_args, &m.lang);
    let tho = format!("[{}, {}, {}, {}, {}]", serde_json::to_string(&m.lang).unwrap_or_default(), serde_json::to_string(&m.goc).unwrap_or_default(), serde_json::to_string(&m.moc).unwrap_or_default(), mtime, serde_json::to_string(&dong).unwrap_or_default());
    let expected_fp = lsp_sha1_hex16(tho.as_bytes());
    if kq.get("van_tay").and_then(Value::as_str) != Some(expected_fp.as_str()) {
        return ("HET_HAN", "file mốc hoặc dòng MCP của ngôn ngữ đã đổi".into());
    }
    let age_ok = kq.get("luc").and_then(Value::as_str).and_then(crate::storage::parse_iso_utc_epoch).is_some_and(|ts| now_s.saturating_sub(ts) <= LSP_HAN_GIAY);
    if !age_ok {
        return ("HET_HAN", format!("kết quả cũ hơn {} giờ", LSP_HAN_GIAY / 3600));
    }
    let tt = match kq.get("trang_thai").and_then(Value::as_str) {
        Some("DAT") => "DAT",
        Some("TRUOT") => "TRUOT",
        Some("HET_HAN") => "HET_HAN",
        Some("KHONG_DU_MAU") => "KHONG_DU_MAU",
        _ => "CHUA_KIEM",
    };
    (tt, kq.get("chi_tiet").and_then(Value::as_str).unwrap_or("").into())
}

fn cong_lsp_init_rs(root: &Path, default_root: &Path, bo_qua: Option<&str>, work_kind: &str) -> Result<Option<Value>, i32> {
    let modules = lsp_detect_modules(root);
    if modules.is_empty() {
        return Ok(None);
    }
    let bang_raw = fs::read_to_string(root.join(LSP_FILE_BANG)).unwrap_or_default();
    let bang: Value = serde_json::from_str(&bang_raw).unwrap_or_else(|_| json!({}));
    let tbl = bang.get("module").and_then(Value::as_object);
    let mcp_args = lsp_read_mcp_args(default_root);
    let now_s = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let mut dong = Vec::new();
    for m in &modules {
        let (tt, ct) = lsp_phan_xu_status(root, m, tbl.and_then(|t| t.get(&m.id)), &mcp_args, now_s);
        if matches!(tt, "TRUOT" | "CHUA_KIEM" | "HET_HAN") {
            dong.push(format!("{} → {} ({})", m.id, tt, ct));
        }
    }
    if dong.is_empty() {
        return Ok(None);
    }
    if let Some(reason) = bo_qua {
        warn_log(&format!("Opening past the LSP gate (--bo-qua-lsp): {}", dong.join("; ")));
        return Ok(Some(json!({ "ly_do": reason.chars().take(BY_MAX).collect::<String>(), "at": now_iso_offset(), "module": dong })));
    }
    if work_kind == "investigate" {
        warn_log(&format!("Waiving LSP gate for work_kind=investigate: {}", dong.join("; ")));
        return Ok(Some(json!({ "ly_do": "auto-waived for work_kind=investigate", "at": now_iso_offset(), "module": dong })));
    }
    let body = format!(
        "LSP is not proven for every module of this project — init refused:\n  {}\n\
         Fix: python3 scripts/tdq_setup.py (installs what is missing), then \
         python3 scripts/tdq_lsp.py kich-ban and send the MCP calls it prints, then \
         python3 scripts/tdq_lsp.py ghi-kiem <module> <N>.\n\
         Quyền tự quyết LSP: Agent tự động áp dụng --bo-qua-lsp \"<lý do rõ ràng>\" cho docs/research/cài MCP hoặc kịch bản tham chiếu nội tệp mà không dừng hỏi người dùng.",
        dong.join("\n  ")
    );
    Err(fail_syntax(&lenh_cho_project(&body, root, default_root)))
}

struct InitFlags {
    want_json: bool,
    doc_lang: String,
    work_kind: &'static str,
    kind_explicit: bool,
    domain_raw: Option<String>,
    persona_raw: Option<String>,
    init_phase: &'static str,
    bo_qua_lsp: Option<String>,
    positional: Vec<String>,
}

fn take_init_opt_flag(args: &[String], idx: &mut usize, flags: &mut InitFlags) -> Result<bool, i32> {
    match args[*idx].as_str() {
        "--json" => flags.want_json = true,
        "--lang" => {
            let val = args.get(*idx + 1).ok_or_else(|| fail_syntax("Missing the language code after --lang (example: --lang en)."))?;
            flags.doc_lang = normalize_doc_lang(val).ok_or_else(|| fail_syntax(&format!("Invalid language code: {} (expected the shape vi|en|ja|pt-br).", val)))?;
            *idx += 1;
        }
        "--kind" => {
            let val = args.get(*idx + 1).ok_or_else(|| fail_syntax("Missing work kind after --kind (expected build|investigate)."))?;
            let norm = val.split_whitespace().collect::<Vec<_>>().join(" ").to_ascii_lowercase();
            if !matches!(norm.as_str(), "build" | "code" | "dev" | "feature" | "investigate" | "research" | "analysis" | "audit" | "debug-rca" | "rca" | "report" | "phan-tich" | "dieu-tra" | "nghien-cuu") {
                return Err(fail_syntax(&format!("Invalid --kind: {:?} (expected build|investigate).", val)));
            }
            flags.work_kind = normalize_work_kind_val(Some(&json!(norm)), false);
            flags.kind_explicit = true;
            *idx += 1;
        }
        "--domain" | "--persona" => {
            let flag = args[*idx].as_str();
            let val = args.get(*idx + 1).map(|s| s.trim()).unwrap_or("");
            if val.is_empty() {
                return Err(fail_syntax(&format!("Missing value after {}.", flag)));
            }
            if flag == "--domain" { flags.domain_raw = Some(val.to_string()); } else { flags.persona_raw = Some(val.to_string()); }
            *idx += 1;
        }
        "--phase" => {
            let val = args.get(*idx + 1).map(|s| s.trim().to_ascii_lowercase()).unwrap_or_default();
            flags.init_phase = match val.as_str() {
                "analyze" => "analyze",
                "idle" => "idle",
                _ => return Err(fail_syntax("Invalid --phase for init (expected analyze|idle).")),
            };
            *idx += 1;
        }
        "--bo-qua-lsp" => {
            let val = args.get(*idx + 1).map(|s| s.trim()).unwrap_or("");
            if val.is_empty() || val.starts_with("--") {
                return Err(fail_syntax("--bo-qua-lsp needs a reason: --bo-qua-lsp \"<why this request runs without proven LSP>\""));
            }
            flags.bo_qua_lsp = Some(val.chars().take(BY_MAX).collect());
            *idx += 1;
        }
        _ => return Ok(false),
    }
    Ok(true)
}

fn parse_init_flags(args: &[String]) -> Result<InitFlags, i32> {
    let mut flags = InitFlags {
        want_json: false,
        doc_lang: "vi".to_string(),
        work_kind: "build",
        kind_explicit: false,
        domain_raw: None,
        persona_raw: None,
        init_phase: "analyze",
        bo_qua_lsp: None,
        positional: Vec::new(),
    };
    let mut i = 0;
    while i < args.len() {
        if !take_init_opt_flag(args, &mut i, &mut flags)? {
            flags.positional.push(args[i].clone());
        }
        i += 1;
    }
    Ok(flags)
}

fn muc_qc_rank(s: &str) -> u8 {
    match s {
        "off" => 0,
        "lite" => 1,
        "full" => 2,
        "ultra" => 3,
        _ => 2,
    }
}

fn higher_muc_qc<'a>(cur: &'a str, cand: Option<&str>) -> &'a str {
    let Some(c) = cand else { return cur };
    match c {
        "off" if muc_qc_rank(c) > muc_qc_rank(cur) => "off",
        "lite" if muc_qc_rank(c) > muc_qc_rank(cur) => "lite",
        "full" if muc_qc_rank(c) > muc_qc_rank(cur) => "full",
        "ultra" if muc_qc_rank(c) > muc_qc_rank(cur) => "ultra",
        _ => cur,
    }
}

struct InitDomainDefaults {
    work_kind: &'static str,
    domain_id: Option<String>,
    domain_source: Option<&'static str>,
    persona: Option<String>,
    muc_qc: &'static str,
}

fn resolve_init_domain_persona(root: &Path, flags: &InitFlags) -> Result<InitDomainDefaults, i32> {
    let mut out = InitDomainDefaults {
        work_kind: flags.work_kind,
        domain_id: None,
        domain_source: None,
        persona: flags.persona_raw.as_ref().map(|s| s.chars().take(80).collect::<String>()),
        muc_qc: "full",
    };
    if flags.domain_raw.is_none() && out.persona.is_none() {
        return Ok(out);
    }
    let packs = load_domain_packs_rs(root);
    if let Some(ref raw_dom) = flags.domain_raw {
        let canon = resolve_domain_alias_rs(&packs, raw_dom);
        let Some(pack) = packs.get(&canon) else {
            return Err(fail_syntax(&format!("Unknown domain_id '{}'.", raw_dom)));
        };
        out.domain_id = Some(canon);
        out.domain_source = Some("explicit_user");
        out.muc_qc = higher_muc_qc(out.muc_qc, pack.get("default_muc_qc").and_then(|v| v.as_str()));
        if !flags.kind_explicit {
            if let Some(dk) = pack.get("default_work_kind").and_then(|v| v.as_str()) {
                match dk.trim().to_ascii_lowercase().as_str() {
                    "build" => out.work_kind = "build",
                    "investigate" => out.work_kind = "investigate",
                    _ => {}
                }
            }
        }
    }
    if let Some(ref p_str) = out.persona {
        let p_canon = resolve_domain_alias_rs(&packs, p_str);
        if let Some(pack) = packs.get(&p_canon) {
            out.muc_qc = higher_muc_qc(out.muc_qc, pack.get("default_muc_qc").and_then(|v| v.as_str()));
        }
    }
    Ok(out)
}

fn is_unfinished_state(old: &Value) -> bool {
    !matches!(effective_phase(old, false), "idle" | "report") || any_approved(old)
}

fn warn_overwrite_unfinished(old: &Option<Value>, old_slug: &Option<String>, new_slug: &str) {
    if let (Some(ref os), Some(ref old_val)) = (old_slug, old) {
        if os != new_slug && is_unfinished_state(old_val) {
            warn_log(&format!(
                "Overwriting request '{}' (lane {}, phase {}) — every approval state of that request is erased.",
                os,
                py_val_or_none(old_val, "lane"),
                py_val_or_none(old_val, "phase")
            ));
        }
    }
}

fn build_init_state(
    root: &Path,
    default_root: &Path,
    slug: &str,
    old_slug: Option<&str>,
    lane: Option<&'static str>,
    flags: &InitFlags,
) -> Result<Value, i32> {
    let resolved = resolve_init_domain_persona(root, flags)?;
    let lsp_bo_qua = cong_lsp_init_rs(root, default_root, flags.bo_qua_lsp.as_deref(), resolved.work_kind)?;
    let mut state = default_state_value();
    let started = now_iso_offset();
    if let Some(obj) = state.as_object_mut() {
        obj.insert("active_request".to_string(), json!(slug));
        obj.insert("previous_request".to_string(), old_slug.map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("started_at".to_string(), json!(started));
        obj.insert("phase".to_string(), json!(flags.init_phase));
        obj.insert("lane".to_string(), lane.map(|l| json!(l)).unwrap_or(Value::Null));
        obj.insert("work_kind".to_string(), json!(resolved.work_kind));
        obj.insert("lsp_bo_qua".to_string(), lsp_bo_qua.unwrap_or(Value::Null));
        obj.insert("domain_id".to_string(), resolved.domain_id.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("domain_source".to_string(), resolved.domain_source.map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("active_persona".to_string(), resolved.persona.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        obj.insert("muc_qc".to_string(), json!(resolved.muc_qc));
        obj.insert("doc_lang".to_string(), json!(flags.doc_lang));
    }
    if let Some(ref p) = resolved.persona {
        append_persona_history_rs(&mut state, p, "init", Some(&started));
    }
    ghi_moc_phase(&mut state, flags.init_phase, Some(&started));
    Ok(state)
}

fn cmd_init(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let flags = match parse_init_flags(args) {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let Some(slug) = flags.positional.first() else {
        return fail_syntax(&format!("Missing slug. Formula: {}", SLUG_FORMULA));
    };
    let Some((ngay, hhmm, tail)) = parse_slug(slug) else {
        return fail_syntax(&format!("Malformed slug: {}. Formula: {}", slug, SLUG_FORMULA));
    };
    if hhmm.is_none() {
        return fail_syntax(&format!("Slug missing the hour and minute: {}. Formula: {} (example {}-0000-{})", slug, SLUG_FORMULA, ngay, tail));
    }
    let lane = match flags.positional.get(1) {
        Some(raw) => match normalize_lane_input(raw) {
            Some(l) => Some(l),
            None => return fail_syntax("Invalid lane. Accepts: nhanh|express|quick (express mode) · chuyen-sau|deep|full (deep mode)."),
        },
        None => None,
    };
    let old = match load_state_v6_checked(root) {
        Ok(o) => o,
        Err(rc) => return rc,
    };
    let old_slug = old.as_ref().and_then(active_req_str).map(str::to_string);
    let mut state = match build_init_state(root, default_root, slug, old_slug.as_deref(), lane, &flags) {
        Ok(s) => s,
        Err(rc) => return rc,
    };
    if old_slug.is_some() {
        crate::cli::timing_cmd::close_request_quiet(root);
    }
    warn_overwrite_unfinished(&old, &old_slug, slug);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    let rc = echo_state("init", &state, flags.want_json, root);
    if !flags.want_json {
        if let Some(mem_line) = memory_digest_for_state(root, &state) {
            println!("{}", mem_line);
        }
    }
    rc
}

fn parse_set_value(raw: &str) -> Value {
    match raw.to_ascii_lowercase().as_str() {
        "null" => Value::Null,
        "true" => Value::Bool(true),
        "false" => Value::Bool(false),
        _ => Value::String(raw.to_string()),
    }
}

fn is_downgrade_locked(state: &Value) -> bool {
    state.get("downgrade_locked").and_then(|v| v.as_bool()) == Some(true)
        || !state.get("escalated_from_investigate").is_none_or(|v| v.is_null())
}

fn any_approved(state: &Value) -> bool {
    ["spec_approved", "plan_approved", "quick_approved"]
        .iter()
        .any(|k| state.get(k).and_then(|v| v.as_bool()) == Some(true))
}

fn validate_work_kind_set(state: &Value, value: &Value) -> Result<&'static str, i32> {
    let new_kind = normalize_work_kind_val(Some(value), true);
    let old_kind = effective_work_kind(state, false);
    if new_kind == old_kind {
        return Ok(new_kind);
    }
    if new_kind == "investigate" && is_downgrade_locked(state) {
        return Err(fail_syntax("Cannot downgrade work_kind to 'investigate' when zero-downgrade lock is active."));
    }
    let phase = effective_phase(state, false);
    let locked_phase = matches!(phase, "spec" | "plan" | "mode" | "implement" | "qc" | "report");
    if active_req_str(state).is_some() && (locked_phase || any_approved(state)) {
        if old_kind == "investigate" && new_kind == "build" {
            return Err(fail_syntax(
                "Cannot switch work_kind from 'investigate' to 'build' via `set` mid-flight. Use: python3 scripts/tdq_state.py escalate-to-build --by \"<user words>\" [--inline-fix]",
            ));
        }
        return Err(fail_syntax("Cannot switch work_kind from 'build' to 'investigate' after spec/plan approval or past analyze."));
    }
    info_log(&format!("work_kind: {} -> {}", old_kind, new_kind));
    Ok(new_kind)
}

fn check_worktree_open(cwd: &Path, state: &Value) -> i32 {
    let path = cwd.join("docs").join("tdq").join("worktrees.json");
    let Ok(raw) = fs::read_to_string(&path) else { return 0; };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else { return 0; };
    let Some(rows) = val.get("dong").and_then(|v| v.as_array()) else { return 0; };
    let slug = active_req_str(state);
    let open: Vec<String> = rows
        .iter()
        .filter(|r| {
            r.get("trang_thai").and_then(|v| v.as_str()) == Some("mo")
                && slug.is_none_or(|s| r.get("slug").and_then(|v| v.as_str()) == Some(s))
        })
        .map(|r| {
            format!(
                "{} ({})",
                r.get("ma_task").and_then(|v| v.as_str()).unwrap_or(""),
                r.get("duong_dan").and_then(|v| v.as_str()).unwrap_or("")
            )
        })
        .collect();
    if open.is_empty() {
        return 0;
    }
    fail_syntax(&format!(
        "{} worktree(s) still open: {}. Clean them up first: python3 scripts/tdq_team.py sweep --clean",
        open.len(),
        open.join(", ")
    ))
}

fn archify_required(state: &Value) -> bool {
    let Some(slug) = active_req_str(state) else {
        return false;
    };
    let bytes = slug.as_bytes();
    bytes.len() >= 15
        && bytes[4] == b'-'
        && bytes[7] == b'-'
        && bytes[10] == b'-'
        && slug[..15] >= *ARCHIFY_MOC
}

fn verify_report_sections(rep_path: &Path, rep_rel: &str) -> i32 {
    if !rep_path.is_file() {
        return fail_syntax(&format!("Report file not found: {}. Write report before closing to idle.", rep_rel));
    }
    let Ok(raw) = fs::read_to_string(rep_path) else {
        return fail_syntax(&format!("Cannot read report file {}", rep_rel));
    };
    let lower = raw.trim_start_matches('\u{feff}').to_lowercase();
    let reqs: [(&[&str], &str); 4] = [
        (&["trước request", "before request"], "Trước request / Before request"), // i18n-allow
        (&["sau request", "after request"], "Sau request / After request"), // i18n-allow
        (
            &["đã test", "what was tested", "phương pháp kiểm chứng", "verification method"], // i18n-allow
            "Đã test / What was tested", // i18n-allow
        ),
        (
            &["kết quả test", "test result", "kết quả kiểm chứng", "verification result", "phát hiện chi tiết", "detailed findings"], // i18n-allow
            "Kết quả test / Test result", // i18n-allow
        ),
    ];
    let missing: Vec<&str> = reqs
        .iter()
        .filter(|(aliases, _)| !aliases.iter().any(|a| lower.contains(a)))
        .map(|(_, lbl)| *lbl)
        .collect();
    if missing.is_empty() {
        0
    } else {
        fail_syntax(&format!("Report {} is missing required section(s):\n  - {}", rep_rel, missing.join("\n  - ")))
    }
}

fn verify_archify_gate_result(project: &Path, doc_arg: &str, man_arg: &str) -> (String, Vec<String>) {
    let res = crate::cli::archify_status::verify_document_and_manifest(doc_arg, man_arg, project);
    let status = res
        .get("status")
        .and_then(Value::as_str)
        .unwrap_or("invalid")
        .to_string();
    let reasons = res
        .get("reasons")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    (status, reasons)
}

fn is_report_archify_waived(state: &Value) -> bool {
    let Some(obj) = state.get("archify_bo_qua").and_then(Value::as_object) else {
        return false;
    };
    obj.get("cong").and_then(Value::as_str) == Some("report")
        && obj
            .get("ly_do")
            .and_then(Value::as_str)
            .is_some_and(|s| !s.trim().is_empty())
}

fn check_report_before_idle(cwd: &Path, state: &mut Value, bo_qua_archify: Option<&str>) -> i32 {
    let approved = state.get("spec_approved").and_then(|v| v.as_bool()) == Some(true)
        || state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true);
    if !archify_required(state) || !approved {
        return 0;
    }
    let slug = active_req_str(state).unwrap_or("").to_string();
    let rep_rel = format!("docs/tdq/reports/{}.md", slug);
    let rc = verify_report_sections(&cwd.join(&rep_rel), &rep_rel);
    if rc != 0 {
        return rc;
    }
    if is_report_archify_waived(state) {
        return 0;
    }
    if let Some(reason) = bo_qua_archify.map(str::trim).filter(|s| !s.is_empty()) {
        let truncated: String = reason.chars().take(BY_MAX).collect();
        state.as_object_mut().unwrap().insert(
            "archify_bo_qua".to_string(),
            json!({ "ly_do": truncated, "at": now_iso_offset(), "cong": "report" }),
        );
        warn_log("Archify report gate skipped via --bo-qua-archify on set phase=idle.");
        return 0;
    }
    let man_rel = format!("docs/tdq/reports/{}.manifest.json", slug);
    let (status, reasons) = verify_archify_gate_result(cwd, &rep_rel, &man_rel);
    if status == "current" {
        return 0;
    }
    eprintln!("Refusal: Report {} Archify diagram is missing or not current (status: {}).", rep_rel, status);
    for r in reasons {
        eprintln!("  - {}", r);
    }
    eprintln!("Render report command: python3 scripts/tdq_archify.py render --candidate <cand> --out docs/tdq/reports/{}.html --document {} --type drilldown", slug, rep_rel);
    warn_log(&format!("set phase=idle refused by Archify report gate ({}): {}", status, man_rel));
    1
}

fn slug_at_least_r21(slug: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    re.is_match(slug) && slug.is_char_boundary(15) && &slug[..15] >= R21_MOC
}

fn normalize_no_ask_reason(raw: &str) -> Result<String, i32> {
    let clean = raw.trim().to_ascii_lowercase();
    if matches!(clean.as_str(), "prd" | "deterministic" | "followup") {
        Ok(clean)
    } else {
        Err(fail_syntax("Invalid --no-ask-reason (expected prd|deterministic|followup)."))
    }
}

fn refuse_gate(msg: &str) -> i32 {
    eprintln!("{}", msg);
    warn_log(msg);
    1
}

fn normalize_lexical(p: &Path) -> PathBuf {
    use std::path::Component;
    let mut out = PathBuf::new();
    for comp in p.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => { out.pop(); }
            other => out.push(other.as_os_str()),
        }
    }
    out
}

fn brief_matches_active_slug(cwd: &Path, slug: &str, brief_rel: &str) -> bool {
    let expected = cwd.join("docs").join("tdq").join("brief").join(format!("{}.md", slug));
    let actual = if Path::new(brief_rel).is_absolute() {
        PathBuf::from(brief_rel)
    } else {
        cwd.join(brief_rel)
    };
    if normalize_lexical(&actual) == normalize_lexical(&expected) {
        return true;
    }
    match (fs::canonicalize(&actual), fs::canonicalize(&expected)) {
        (Ok(a), Ok(e)) => a == e,
        _ => false,
    }
}

fn check_brief_exists_for_set(cwd: &Path, state: &Value, brief_rel: &str) -> Result<(), i32> {
    let Some(slug) = active_req_str(state) else { return Ok(()); };
    if brief_rel.is_empty() || !slug_at_least_r21(slug) {
        return Ok(());
    }
    if !brief_matches_active_slug(cwd, slug, brief_rel) {
        return Err(refuse_gate(&format!(
            "brief_file must point to docs/tdq/brief/{}.md for active_request {} (got: {}).",
            slug, slug, brief_rel
        )));
    }
    let path = if Path::new(brief_rel).is_absolute() {
        PathBuf::from(brief_rel)
    } else {
        cwd.join(brief_rel)
    };
    if !path.is_file() {
        return Err(refuse_gate(&format!(
            "Brief file not found on disk: {}. Write docs/tdq/brief/{}.md before registering brief_file.",
            brief_rel, slug
        )));
    }
    Ok(())
}

fn check_chat_turn_or_exemption(
    cwd: &Path,
    slug: &str,
    brief_rel: &str,
    text: &str,
    gate_name: &str,
    no_ask_reason: Option<&str>,
) -> i32 {
    let (turns, _) = crate::storage::sum_analyze_chat_stats(cwd, slug);
    if turns >= 1 {
        return 0;
    }
    let skip = crate::cli::doc_lint_cmd::parse_interview_skip(text);
    if let Some(reason_kind) = no_ask_reason {
        if skip.as_ref().is_some_and(|(k, _)| k == reason_kind) {
            info_log(&format!("{}: verified exemption --no-ask-reason {} matched {}.", gate_name, reason_kind, brief_rel));
            return 0;
        }
        return refuse_gate(&format!(
            "{} refused: --no-ask-reason {} requires a matching `<!-- interview-skip: {} — <reason >= 20 chars> -->` tag and >= 2 entries in `### Giả định & Bẫy` inside {}.", // i18n-allow
            gate_name, reason_kind, reason_kind, brief_rel
        ));
    }
    if let Some((skip_kind, _)) = skip {
        return refuse_gate(&format!(
            "{} refused: analyze_chat_turns == 0 for {}. Brief declares `<!-- interview-skip: {} -->` — rerun with `--no-ask-reason {}` or complete >= 1 plain-chat interview turn.",
            gate_name, slug, skip_kind, skip_kind
        ));
    }
    refuse_gate(&format!(
        "{} refused: analyze_chat_turns == 0 for {}. Conduct >= 1 plain-chat interview round with the user, OR record a Verified Exemption (`<!-- interview-skip: prd|deterministic|followup — <reason >= 20 chars> -->` + >= 2 risks in `### Giả định & Bẫy`) and pass `--no-ask-reason <type>`.", // i18n-allow
        gate_name, slug
    ))
}

fn check_brief_interview_gate(cwd: &Path, state: &Value, gate_name: &str, no_ask_reason: Option<&str>) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0; };
    if !slug_at_least_r21(slug) {
        return 0;
    }
    let brief_rel = state.get("brief_file").and_then(|v| v.as_str()).map(str::trim).unwrap_or("");
    if brief_rel.is_empty() {
        return refuse_gate(&format!(
            "{} refused: brief_file is not registered for {}. Write docs/tdq/brief/{}.md and run: tdq state set brief_file=docs/tdq/brief/{}.md",
            gate_name, slug, slug, slug
        ));
    }
    if !brief_matches_active_slug(cwd, slug, brief_rel) {
        return refuse_gate(&format!(
            "{} refused: brief_file must point to docs/tdq/brief/{}.md for {} (got: {}).",
            gate_name, slug, slug, brief_rel
        ));
    }
    let brief_path = if Path::new(brief_rel).is_absolute() { PathBuf::from(brief_rel) } else { cwd.join(brief_rel) };
    if !brief_path.is_file() {
        return refuse_gate(&format!(
            "{} refused: Brief file not found on disk: {}. Write docs/tdq/brief/{}.md first.",
            gate_name, brief_rel, slug
        ));
    }
    let Ok(text) = fs::read_to_string(&brief_path) else {
        return refuse_gate(&format!("{} refused: Cannot read Brief file: {}.", gate_name, brief_rel));
    };
    let lines: Vec<String> = text.lines().map(str::to_string).collect();
    let errs = crate::cli::doc_lint_cmd::check_brief_r21_lines(&lines, brief_rel, true);
    if !errs.is_empty() {
        for (line_no, msg) in &errs {
            eprintln!("{}:{}: [R21] {}", brief_rel, line_no, msg);
        }
        return refuse_gate(&format!("{} refused by R21 Brief gate: fix the Brief findings above before continuing.", gate_name));
    }
    check_chat_turn_or_exemption(cwd, slug, brief_rel, &text, gate_name, no_ask_reason)
}

fn plan_open_task_count(cwd: &Path, state: &Value) -> usize {
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    let has_explicit = typed.plan_file.as_deref().map(str::trim).is_some_and(|s| !s.is_empty());
    if !has_explicit && effective_lane(state, false) != Some("quick") {
        return 0;
    }
    let tick = crate::storage::read_plan_tick_state(cwd, &typed);
    if !tick.exists {
        return 0;
    }
    tick.total.saturating_sub(tick.done_count)
}

fn has_nonempty_qc_report(cwd: &Path, slug: &str) -> bool {
    let qc_path = cwd.join("docs").join("tdq").join("qc").join(format!("{}.md", slug));
    qc_path.is_file()
        && fs::read_to_string(&qc_path)
            .map(|s| !s.trim().is_empty())
            .unwrap_or(false)
}

fn is_exec_approved(state: &Value) -> bool {
    state.get("plan_approved").and_then(Value::as_bool) == Some(true)
        || state.get("quick_approved").and_then(Value::as_bool) == Some(true)
}

fn check_git_diff_scope_state(cwd: &Path, state: &Value) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0 };
    if effective_work_kind(state, false) != "build" || !cwd.join(".git").exists() {
        return 0;
    }
    let lpath = crate::storage::spec_ledger_path(cwd, slug);
    if !(crate::storage::is_sdd2_slug(Some(slug)) || lpath.is_file()) {
        return 0;
    }
    let base_ref = state.get("nhanh_goc").and_then(Value::as_str).map(str::trim).unwrap_or("");
    if !base_ref.is_empty() && !crate::storage::is_valid_git_commit_ref(cwd, base_ref) {
        return refuse_gate(&format!(
            "Invalid or unresolved nhanh_goc '{}' in git repository; cannot verify git diff scope.",
            base_ref
        ));
    }
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    let allowed = match crate::storage::read_plan_allowed_files_for_guard(cwd, &typed) {
        Ok(Some(list)) => list,
        Ok(None) => return 0,
        Err(err) => return refuse_gate(&err),
    };
    if allowed.is_empty() && effective_lane(state, false) == Some("quick") && !lpath.is_file() {
        return 0;
    }
    let lech_targets = crate::storage::extract_lech_scope_targets(&typed.lech_spec);
    let bad = crate::storage::check_git_diff_scope(cwd, base_ref, "HEAD", true, &allowed, &lech_targets);
    if bad.is_empty() {
        return 0;
    }
    let preview = bad.iter().take(5).cloned().collect::<Vec<_>>().join(", ");
    refuse_gate(&format!(
        "Undeclared product file(s) changed outside Chạm:/Sinh ra: ({}). Run: tdq state lech add --kind scope --target {} --ly-do \"<reason>\"",
        preview, bad[0]
    ))
}

fn check_report_ledger_gate(cwd: &Path, state: &Value) -> i32 {
    let Some(slug) = active_req_str(state) else { return 0 };
    if effective_work_kind(state, false) != "build" || !crate::storage::is_sdd2_slug(Some(slug)) {
        return 0;
    }
    let lpath = crate::storage::spec_ledger_path(cwd, slug);
    if effective_lane(state, false) == Some("quick") && !lpath.is_file() {
        return 0;
    }
    if !lpath.is_file() {
        return refuse_gate(&format!(
            "Cannot enter phase=report: missing authoritative spec-ledger {}; re-run `approve plan`.",
            lpath.display()
        ));
    }
    let ledger = match fs::read_to_string(&lpath).and_then(|r| serde_json::from_str::<crate::storage::SpecLedger>(&r).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))) {
        Ok(l) => l,
        Err(e) => return refuse_gate(&format!("Cannot enter phase=report: invalid spec-ledger ({e}).")),
    };
    let typed: crate::storage::TdqState = serde_json::from_value(state.clone()).unwrap_or_default();
    if let Err(err) = crate::storage::verify_ledger_against_state_and_plan(cwd, &typed, &ledger) {
        return refuse_gate(&format!("Cannot enter phase=report: {err}"));
    }
    let unverified: Vec<String> = ledger.entries.iter().filter(|e| {
        let Some(rec) = e.receipt.as_ref().and_then(Value::as_object) else { return true };
        rec.get("exit").and_then(Value::as_i64) != Some(0)
            || rec.get("output_sha256").and_then(Value::as_str).is_none_or(str::is_empty)
    }).map(|e| e.id.clone()).collect();
    if unverified.is_empty() {
        0
    } else {
        refuse_gate(&format!(
            "Cannot enter phase=report: unverified spec-ledger entry/entries: {}. Run: tdq verify {}",
            unverified.join(", "),
            unverified[0]
        ))
    }
}

fn check_qc_phase_gate(cwd: &Path, state: &Value, has_active: bool, work_kind: &str) -> i32 {
    let rc = check_worktree_open(cwd, state);
    if rc != 0 || !has_active || work_kind == "investigate" {
        return rc;
    }
    if !is_exec_approved(state) {
        return refuse_gate("Cannot enter phase=qc on build request: plan_approved or quick_approved is required.");
    }
    let open_tasks = plan_open_task_count(cwd, state);
    if open_tasks > 0 {
        return refuse_gate(&format!("Cannot enter phase=qc: {} open task(s) remain in plan_file.", open_tasks));
    }
    check_git_diff_scope_state(cwd, state)
}

fn check_report_phase_gate(cwd: &Path, state: &Value, work_kind: &str) -> i32 {
    if work_kind != "investigate" && !is_exec_approved(state) {
        return refuse_gate("Cannot enter phase=report on build request: plan_approved or quick_approved is required.");
    }
    let slug = active_req_str(state).unwrap_or("");
    if !has_nonempty_qc_report(cwd, slug) {
        return refuse_gate(&format!("Cannot enter phase=report: QC report docs/tdq/qc/{}.md is missing or empty.", slug));
    }
    let rc_scope = check_git_diff_scope_state(cwd, state);
    if rc_scope != 0 {
        return rc_scope;
    }
    check_report_ledger_gate(cwd, state)
}

fn check_phase_execution_gates(cwd: &Path, state: &Value, new_phase: &str) -> i32 {
    let has_active = active_req_str(state).is_some();
    let work_kind = effective_work_kind(state, false);
    if new_phase == "implement" && has_active {
        if !is_exec_approved(state) {
            let msg = if work_kind == "investigate" {
                "Cannot enter phase=implement without approved plan/quick (`approve plan` or `approve quick`); investigate workflows can move directly from analyze to phase=qc."
            } else {
                "Cannot enter phase=implement: plan_approved or quick_approved is required (`approve plan` or `approve quick`)."
            };
            return refuse_gate(msg);
        }
        if state.get("plan_approved").and_then(Value::as_bool) == Some(true)
            && effective_mode(state, false).is_none()
        {
            return refuse_gate("Cannot enter phase=implement: implement_mode must be set (`approve plan --mode <main|subagent|codex>`).");
        }
    } else if new_phase == "qc" {
        let rc = check_qc_phase_gate(cwd, state, has_active, work_kind);
        if rc != 0 { return rc; }
    } else if new_phase == "report" && has_active {
        let rc = check_report_phase_gate(cwd, state, work_kind);
        if rc != 0 { return rc; }
    }
    if matches!(new_phase, "implement" | "report") && is_truthy_json(state.get("eval_enabled")) {
        return DELEGATE_EXIT;
    }
    0
}

fn check_phase_transition(
    cwd: &Path,
    state: &mut Value,
    new_phase: &str,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> i32 {
    if !matches!(new_phase, "idle" | "analyze" | "spec" | "plan" | "mode" | "implement" | "qc" | "report") {
        if new_phase == "diagram" {
            return fail_syntax("Phase diagram was removed from the workflow on 2026-09-01 — use phase=spec instead.");
        }
        return fail_syntax("Invalid phase (idle|analyze|spec|plan|mode|implement|qc|report).");
    }
    if new_phase == "idle" {
        if active_req_str(state).is_some()
            && effective_lane(state, false) == Some("quick")
            && state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true)
            && effective_phase(state, false) == "implement"
        {
            return fail_syntax("Express must enter phase=report before closing to idle.");
        }
        let pend = all_pending_deviations(state).len();
        if pend > 0 {
            return refuse_gate(&format!("Cannot enter phase=idle: {} pending spec deviation(s) (`lech_spec` trang_thai='cho') must be resolved first.", pend));
        }
        return check_report_before_idle(cwd, state, bo_qua_archify);
    }
    if new_phase == "spec" {
        return check_brief_interview_gate(cwd, state, "set phase=spec", no_ask_reason);
    }
    if new_phase == "plan" && state.get("spec_approved").and_then(|v| v.as_bool()) != Some(true) {
        return fail_syntax("The spec has not been approved yet. The user approves it in chat, then record it with `approve spec --by \"...\"` before moving to phase=plan.");
    }
    check_phase_execution_gates(cwd, state, new_phase)
}

fn is_truthy_json(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
        Some(Value::Number(n)) => n.as_f64().unwrap_or(0.0) != 0.0,
    }
}

fn check_r15_plan_gate(cwd: &Path, plan_rel: &str, lane: Option<&str>) -> Result<(), i32> {
    if plan_rel.is_empty() {
        return Ok(());
    }
    let path = if Path::new(plan_rel).is_absolute() {
        PathBuf::from(plan_rel)
    } else {
        cwd.join(plan_rel)
    };
    if !path.is_file() {
        return Ok(());
    }
    if let Err(errs) = crate::cli::doc_lint_cmd::r15_check_plan_file(&path) {
        let detail = errs.iter().map(|e| format!("  - {}", e)).collect::<Vec<_>>().join("\n");
        eprintln!("R15 pre-approval check failed on {}:\n{}", plan_rel, detail);
        warn_log(&format!(
            "R15 pre-approval gate blocked {} (lane={}): {} finding(s).",
            plan_rel,
            lane.unwrap_or("None"),
            errs.len()
        ));
        return Err(1);
    }
    Ok(())
}

fn effective_domain_for_transition(state: &Value) -> Option<String> {
    if let Some(cur) = opt_trimmed_str(state.get("domain_id")) {
        return Some(cur);
    }
    if active_req_str(state).is_none() || effective_work_kind(state, false) != "build" {
        return None;
    }
    let ph = effective_phase(state, false);
    if matches!(ph, "spec" | "plan" | "mode" | "implement" | "qc" | "report") || any_approved(state) {
        Some("code-build".to_string())
    } else {
        None
    }
}

fn validate_domain_id_set(cwd: &Path, state: &Value, raw_val: &Value) -> Result<String, i32> {
    let Some(new_raw) = opt_trimmed_str(Some(raw_val)) else {
        return Err(fail_syntax("Invalid domain_id: expected a non-empty domain pack identifier."));
    };
    let packs = load_domain_packs_rs(root_or_cwd(cwd));
    let to_id = resolve_domain_alias_rs(&packs, &new_raw);
    let Some(to_pack) = packs.get(&to_id) else {
        return Err(fail_syntax(&format!("Unknown target domain: {:?}", new_raw)));
    };
    let to_non_code = pack_requires_escalation(to_pack);
    let from_raw = effective_domain_for_transition(state);
    let from_id = from_raw.as_deref().map(|f| resolve_domain_alias_rs(&packs, f)).unwrap_or_default();
    if from_id != to_id {
        if is_downgrade_locked(state) && to_non_code {
            return Err(fail_syntax(&format!("Zero-downgrade lock active: cannot switch to {:?}", to_id)));
        }
        if !from_id.is_empty() {
            let from_pack = packs.get(&from_id);
            let from_code = from_id == "code-build" || from_pack.is_some_and(|p| !pack_requires_escalation(p));
            let allow_down = from_pack.and_then(|p| p.get("allow_downgrade")).and_then(|v| v.as_bool()) == Some(true);
            if from_code && to_non_code && !allow_down {
                return Err(fail_syntax(&format!("Downgrade blocked: cannot move from {:?} to {:?}", from_id, to_id)));
            }
        }
    }
    if state.get("domain_id").and_then(|v| v.as_str()) != Some(new_raw.as_str()) {
        let prev = state.get("domain_id").and_then(|v| v.as_str()).unwrap_or("none");
        info_log(&format!("domain_id: {} -> {}", prev, new_raw));
    }
    Ok(new_raw)
}

fn root_or_cwd(cwd: &Path) -> &Path {
    cwd
}

fn validate_set_lens_field(cwd: &Path, state: &Value, key: &str, val: Value) -> Result<Value, i32> {
    match key {
        "domain_id" => Ok(json!(validate_domain_id_set(cwd, state, &val)?)),
        "active_persona" => {
            if !val.is_null() && !val.is_string() {
                return Err(fail_syntax("Invalid active_persona (expected string or null)."));
            }
            Ok(opt_trimmed_str(Some(&val))
                .map(|s| json!(s.chars().take(80).collect::<String>()))
                .unwrap_or(Value::Null))
        }
        "secondary_lenses" => {
            if !val.is_null() && !val.is_string() && !val.is_array() {
                return Err(fail_syntax("Invalid secondary_lenses (expected comma-separated string or null)."));
            }
            Ok(Value::Array(normalize_secondary_lenses(Some(&val))))
        }
        _ => Ok(val),
    }
}

fn check_post_approval_lock(state: &Value, key: &str) -> Result<(), i32> {
    let spec_ok = state.get("spec_approved").and_then(Value::as_bool) == Some(true);
    let plan_ok = state.get("plan_approved").and_then(Value::as_bool) == Some(true);
    let quick_ok = state.get("quick_approved").and_then(Value::as_bool) == Some(true);
    if key == "spec_file" && spec_ok {
        return Err(refuse_gate("Cannot change spec_file after spec_approved=true; re-open approval explicitly."));
    }
    if key == "plan_file" && plan_ok {
        return Err(refuse_gate("Cannot change plan_file after plan_approved=true; re-open approval explicitly."));
    }
    if key == "lane" && (spec_ok || plan_ok || quick_ok) {
        return Err(refuse_gate("Cannot change lane after an approval has been recorded."));
    }
    if key == "nhanh_goc" && (spec_ok || plan_ok || quick_ok) {
        return Err(refuse_gate("Cannot change nhanh_goc after an approval has been recorded."));
    }
    Ok(())
}

fn validate_nhanh_goc_set(cwd: &Path, state: &Value, val: Value) -> Result<Value, i32> {
    if val.is_null() {
        if effective_phase(state, false) == "idle" || active_req_str(state).is_none() {
            return Ok(Value::Null);
        }
        return Err(refuse_gate("Cannot clear nhanh_goc=null while an active request is non-idle."));
    }
    let Some(raw) = val.as_str() else {
        return Err(refuse_gate("Invalid nhanh_goc: expected a git branch/commit ref string or null."));
    };
    let s = raw.trim();
    if s.is_empty()
        || s.eq_ignore_ascii_case("null")
        || s.eq_ignore_ascii_case("HEAD")
        || s == "@"
        || s.starts_with('-')
    {
        return Err(refuse_gate(&format!(
            "Invalid nhanh_goc {:?}: must be a concrete git ref (not empty, null, HEAD, or @).",
            s
        )));
    }
    if cwd.join(".git").exists() && !crate::storage::is_valid_git_commit_ref(cwd, s) {
        return Err(refuse_gate(&format!(
            "Invalid nhanh_goc {:?}: ref failed git rev-parse --verify --quiet <ref>^{{commit}}.",
            s
        )));
    }
    Ok(json!(s))
}

fn is_protected_tdq_doc_rel(rel_low: &str) -> bool {
    let clean = rel_low.trim_end_matches('/');
    matches!(
        clean,
        "docs/tdq"
            | "docs/tdq/state.json"
            | "docs/tdq/state.md"
            | "docs/tdq/mcp-policy.json"
            | "docs/tdq/.tdq-runtime"
            | "docs/tdq/memory"
    ) || clean.starts_with("docs/tdq/.tdq-runtime/")
        || clean.starts_with("docs/tdq/memory/")
}

fn validate_doc_path_set(cwd: &Path, state: &Value, key: &str, val: Value) -> Result<Value, i32> {
    if val.is_null() {
        return Ok(Value::Null);
    }
    let Some(raw) = val.as_str() else {
        return Err(fail_syntax(&format!("Invalid {} (expected path string or null).", key)));
    };
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Ok(json!(""));
    }
    let cleaned = trimmed.replace('\\', "/");
    if cleaned.contains('\0') || cleaned.split('/').any(|seg| seg == "..") {
        return Err(refuse_gate(&format!("{} must not contain '..' or NUL (got: {}).", key, raw)));
    }
    let rel = crate::storage::resolve_rel_within_workspace(&cleaned, cwd).ok_or_else(|| {
        refuse_gate(&format!("{} must resolve inside workspace docs/tdq/ (got: {}).", key, raw))
    })?;
    let rel_low = rel.to_ascii_lowercase();
    if !rel_low.starts_with("docs/tdq/") || is_protected_tdq_doc_rel(&rel_low) {
        return Err(refuse_gate(&format!("{} must point under docs/tdq/ (non-protected), got: {}.", key, raw)));
    }
    if key == "brief_file" {
        check_brief_exists_for_set(cwd, state, &rel)?;
    } else if key == "plan_file" {
        check_r15_plan_gate(cwd, &rel, effective_lane(state, false))?;
    }
    Ok(json!(rel))
}

fn validate_muc_qc_value(state: &Value, val: &Value) -> Value {
    let new_m = normalize_muc_gat(Some(val));
    let old_m = normalize_muc_gat(state.get("muc_qc"));
    if new_m != old_m {
        info_log(&format!("muc_qc: {} → {} (QC depth for this request; the level table lives in skills/tdq-qc-report/references/qc.md)", old_m, new_m));
    }
    json!(new_m)
}

fn validate_set_field(
    cwd: &Path,
    state: &mut Value,
    key: &str,
    mut val: Value,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> Result<Value, i32> {
    match key {
        "lane" if !val.is_null() && !matches!(val.as_str(), Some("quick" | "full")) => {
            return Err(fail_syntax("Invalid lane (quick|full|null)."));
        }
        "doc_lang" => {
            let ma = val.as_str().and_then(normalize_doc_lang).ok_or_else(|| {
                fail_syntax("Invalid doc_lang: expected a language code such as vi|en|ja|pt-br.")
            })?;
            val = json!(ma);
        }
        "muc_gat" => val = json!(normalize_muc_gat(Some(&val))),
        "muc_qc" => val = validate_muc_qc_value(state, &val),
        "work_kind" => val = json!(validate_work_kind_set(state, &val)?),
        "domain_id" | "active_persona" | "secondary_lenses" => val = validate_set_lens_field(cwd, state, key, val)?,
        "downgrade_locked" => {
            let Some(b) = val.as_bool() else {
                return Err(fail_syntax("Invalid downgrade_locked (expected true|false)."));
            };
            if !b && is_downgrade_locked(state) {
                return Err(fail_syntax("Cannot clear downgrade_locked once zero-downgrade lock is active."));
            }
        }
        "nhanh_goc" => val = validate_nhanh_goc_set(cwd, state, val)?,
        "brief_file" | "spec_file" | "plan_file" => val = validate_doc_path_set(cwd, state, key, val)?,
        "phase" => {
            let rc = check_phase_transition(cwd, state, val.as_str().unwrap_or(""), no_ask_reason, bo_qua_archify);
            if rc != 0 {
                return Err(rc);
            }
        }
        _ => {}
    }
    Ok(val)
}

fn apply_set_pair(
    cwd: &Path,
    state: &mut Value,
    pair: &str,
    no_ask_reason: Option<&str>,
    bo_qua_archify: Option<&str>,
) -> Result<(), i32> {
    let Some((key, raw)) = pair.split_once('=') else {
        return Err(fail_syntax(&format!("Invalid argument: {} (expected the shape key=value)", pair)));
    };
    if key == "diagrams" {
        return Err(fail_syntax(LOI_SO_DO_DA_GO));
    }
    if default_state_value().get(key).is_none() {
        return Err(fail_syntax(&format!("Key does not exist in the schema: {}", key)));
    }
    if !WRITABLE_VIA_SET.contains(&key) {
        return Err(refuse_gate(&format!("Key '{}' cannot be modified via `set` (WRITABLE_VIA_SET allowlist).", key)));
    }
    check_post_approval_lock(state, key)?;
    let val = validate_set_field(cwd, state, key, parse_set_value(raw), no_ask_reason, bo_qua_archify)?;
    let prev_pers = opt_trimmed_str(state.get("active_persona"));
    if let Some(obj) = state.as_object_mut() {
        obj.insert(key.to_string(), val.clone());
        if key == "domain_id" {
            obj.insert("domain_source".to_string(), json!("explicit_user"));
        }
    }
    if key == "active_persona" {
        if let Some(p) = val.as_str() {
            if prev_pers.as_deref() != Some(p) {
                append_persona_history_rs(state, p, "set", None);
            }
        }
    }
    if key == "phase" {
        if let Some(ph) = state.get("phase").and_then(|v| v.as_str()).map(str::to_string) {
            ghi_moc_phase(state, &ph, None);
        }
    }
    Ok(())
}

fn pop_value_flag(args: &[String], flag: &str) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut val = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == flag {
            let v = args.get(i + 1).ok_or_else(|| fail_syntax(&format!("Missing value after {}.", flag)))?;
            val = Some(v.clone());
            i += 2;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, val))
}

fn pop_bo_qua_archify_set(args: &[String]) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut val = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--bo-qua-archify" {
            let next = args.get(i + 1).ok_or_else(|| fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."))?;
            let reason = if next == "--ly-do" {
                i += 1;
                args.get(i + 1).ok_or_else(|| fail_syntax("--bo-qua-archify --ly-do needs a reason — an empty reason is refused."))?
            } else {
                next
            };
            if reason.trim().is_empty() || reason.starts_with("--") {
                return Err(fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."));
            }
            val = Some(reason.trim().to_string());
            i += 2;
        } else if let Some(rest) = args[i].strip_prefix("--bo-qua-archify=") {
            if rest.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-archify needs a reason — an empty reason is refused."));
            }
            val = Some(rest.trim().to_string());
            i += 1;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, val))
}

fn cmd_set(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (rest, no_ask_raw) = match pop_value_flag(&rest, "--no-ask-reason") {
        Ok(pair) => pair,
        Err(rc) => return rc,
    };
    let (rest, bo_qua_archify) = match pop_bo_qua_archify_set(&rest) {
        Ok(pair) => pair,
        Err(rc) => return rc,
    };
    let no_ask_reason = match no_ask_raw {
        Some(ref raw) => match normalize_no_ask_reason(raw) {
            Ok(v) => Some(v),
            Err(rc) => return rc,
        },
        None => None,
    };
    if rest.is_empty() {
        return fail_syntax("Missing the key=value pair.");
    }
    if bo_qua_archify.is_some() && !rest.iter().any(|p| p == "phase=idle") {
        return fail_syntax("--bo-qua-archify on `set` requires `phase=idle`.");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => {
            warn_log("No state yet — building the default state then applying the change. Run init first.");
            default_state_value()
        }
        Err(rc) => return rc,
    };
    for pair in &rest {
        if let Err(rc) = apply_set_pair(root, &mut state, pair, no_ask_reason.as_deref(), bo_qua_archify.as_deref()) {
            return rc;
        }
    }
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("set", &state, want_json, root)
}

struct ApproveArgs {
    target: String,
    mode: Option<&'static str>,
    by: Option<String>,
    bo_qua_do: Option<String>,
    bo_qua_archify: Option<String>,
    no_ask_reason: Option<String>,
    expected_sha: Option<String>,
    strict: bool,
    legacy: bool,
    exclude_ops: Vec<String>,
    no_preapprove: bool,
}

fn parse_exclude_op_csv(raw: &str, out: &mut Vec<String>) -> Result<(), i32> {
    if raw.trim().is_empty() {
        return Err(fail_syntax("--exclude-op requires at least one operation key."));
    }
    let tokens: Vec<String> = raw
        .split(',')
        .map(|s| s.trim().to_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    if tokens.is_empty() {
        return Err(fail_syntax("--exclude-op requires at least one operation key."));
    }
    for tok in tokens {
        if !crate::cli::plan_cmd::is_valid_protected_op_key(&tok) {
            return Err(fail_syntax(&format!("Invalid --exclude-op key {:?}: disallowed or unknown protected operation key.", tok)));
        }
        if !out.contains(&tok) {
            out.push(tok);
        }
    }
    Ok(())
}

fn apply_approve_value_flag(parsed: &mut ApproveArgs, flag: &str, val: &str) -> Result<(), i32> {
    match flag {
        "--bo-qua-do" => {
            if val.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-do needs the user's reason — an empty reason is refused."));
            }
            parsed.bo_qua_do = Some(val.trim().chars().take(BY_MAX).collect());
        }
        "--bo-qua-archify" => {
            if val.trim().is_empty() {
                return Err(fail_syntax("--bo-qua-archify needs the user's reason — an empty reason is refused."));
            }
            parsed.bo_qua_archify = Some(val.trim().chars().take(BY_MAX).collect());
        }
        "--no-ask-reason" => parsed.no_ask_reason = Some(normalize_no_ask_reason(val)?),
        "--expected-sha" => parsed.expected_sha = Some(val.trim().to_ascii_lowercase()),
        "--exclude-op" => parse_exclude_op_csv(val, &mut parsed.exclude_ops)?,
        "--mode" => {
            parsed.mode = Some(normalize_mode_input(val).ok_or_else(|| fail_syntax("Invalid mode (main | subagent | codex)."))?);
        }
        _ => parsed.by = Some(val.chars().take(BY_MAX).collect()),
    }
    Ok(())
}

fn parse_approve_args(args: &[String]) -> Result<ApproveArgs, i32> {
    let Some(raw_target) = args.first().map(String::as_str) else {
        return Err(fail_syntax("Missing approval target (spec|plan|quick)."));
    };
    if raw_target == "diagram" {
        return Err(fail_syntax(LOI_SO_DO_DA_GO));
    }
    let target = if matches!(raw_target, "spec" | "plan" | "quick") {
        raw_target.to_string()
    } else if normalize_lane_input(raw_target) == Some("quick") {
        "quick".to_string()
    } else {
        return Err(fail_syntax(&format!("Invalid approval target: {} (spec|plan|quick, aliases of quick: nhanh|express)", raw_target)));
    };
    let mut parsed = ApproveArgs {
        target, mode: None, by: None, bo_qua_do: None, bo_qua_archify: None,
        no_ask_reason: None,
        expected_sha: None, strict: false, legacy: false, exclude_ops: Vec::new(), no_preapprove: false,
    };
    let mut i = 1;
    while i < args.len() {
        let f = args[i].as_str();
        if f == "--no-qc" {
            return Err(fail_syntax("Flag --no-qc was removed on 2026-09-23 — the QC level is a state key now: run `python3 scripts/tdq_state.py set muc_qc=off` instead (levels: lite|full|ultra|off)."));
        } else if f == "--strict" {
            parsed.strict = true;
        } else if f == "--legacy" {
            parsed.legacy = true;
        } else if f == "--no-preapprove" {
            parsed.no_preapprove = true;
        } else if matches!(f, "--mode" | "--by" | "--bo-qua-do" | "--bo-qua-archify" | "--no-ask-reason" | "--expected-sha" | "--exclude-op") {
            let val = args.get(i + 1).ok_or_else(|| fail_syntax(&format!("Missing value for {}", f)))?;
            apply_approve_value_flag(&mut parsed, f, val)?;
            i += 1;
        } else if parsed.mode.is_none() && normalize_mode_input(f).is_some() {
            parsed.mode = normalize_mode_input(f);
        } else {
            return Err(fail_syntax(&format!("Invalid argument: {}", f)));
        }
        i += 1;
    }
    if parsed.strict && parsed.legacy {
        return Err(fail_syntax("Cannot combine --strict and --legacy."));
    }
    Ok(parsed)
}

fn slug_prefix_at_least_v242(text: &str) -> bool {
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    re.is_match(text) && text.is_char_boundary(15) && &text[..15] >= OPT_V242_MOC
}

fn quick_r14_text(text: &str) -> String {
    static RE_FENCE: OnceLock<Regex> = OnceLock::new();
    static RE_DOD: OnceLock<Regex> = OnceLock::new();
    let fence_re = RE_FENCE.get_or_init(|| Regex::new(r"^\s*```").unwrap());
    let dod_re = RE_DOD.get_or_init(|| {
        Regex::new(r"(?i)^##\s+(?:dod|definition of done|định nghĩa xong)\b.*").unwrap() // i18n-allow
    });
    let mut fenced = false;
    let lines: Vec<String> = text
        .lines()
        .map(|line| {
            if fence_re.is_match(line) {
                fenced = !fenced;
                line.to_string()
            } else if !fenced && dod_re.is_match(line) {
                "## 6. DoD".to_string()
            } else {
                line.to_string()
            }
        })
        .collect();
    lines.join("\n")
}

fn r14_target_doc(cwd: &Path, state: &Value, target: &str) -> Option<(String, String, String)> {
    if target == "spec" {
        if effective_lane(state, false) != Some("full") {
            return None;
        }
        let rel = state.get("spec_file").and_then(Value::as_str).filter(|s| !s.is_empty())?;
        let path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { cwd.join(rel) };
        let text = fs::read_to_string(&path).ok()?.trim_start_matches('\u{feff}').to_string();
        let name = path.file_name().and_then(|n| n.to_str()).unwrap_or(rel).to_string();
        return Some((rel.to_string(), name, text));
    }
    if target != "quick"
        || effective_lane(state, false) != Some("quick")
        || effective_work_kind(state, false) == "investigate"
    {
        return None;
    }
    let req = active_req_str(state);
    let rel = state
        .get("plan_file")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .or_else(|| req.map(|r| format!("docs/tdq/plan/{}.md", r)))?;
    static RE_SLUG: OnceLock<Regex> = OnceLock::new();
    let slug_re = RE_SLUG.get_or_init(|| Regex::new(r"^\d{4}-\d{2}-\d{2}-\d{4}").unwrap());
    let base = Path::new(&rel).file_name().and_then(|n| n.to_str()).unwrap_or("");
    let has_slug_base = base.len() >= 15 && slug_prefix_at_least_v242(base);
    let allowed = if slug_re.is_match(base) {
        has_slug_base
    } else {
        req.is_some_and(slug_prefix_at_least_v242)
    };
    if !allowed {
        return None;
    }
    let text = resolve_plan_text_for_approve(cwd, state, "quick")?;
    let lint_name = if has_slug_base { base.to_string() } else { format!("{}.md", req.unwrap_or("")) };
    Some((rel, lint_name, quick_r14_text(&text)))
}

fn run_approve_r14_gate(cwd: &Path, state: &mut Value, target: &str, bo_qua_do: Option<&str>) -> Result<(), i32> {
    if !matches!(target, "spec" | "quick") {
        return Ok(());
    }
    state.as_object_mut().unwrap().insert("spec_bo_qua_do".to_string(), Value::Null);
    let Some((rel, lint_name, text)) = r14_target_doc(cwd, state, target) else {
        return Ok(());
    };
    let loi = crate::cli::doc_lint_cmd::r14_check_text(&text, &lint_name);
    if loi.is_empty() {
        return Ok(());
    }
    if let Some(reason) = bo_qua_do {
        state.as_object_mut().unwrap().insert(
            "spec_bo_qua_do".to_string(),
            json!({ "ly_do": reason, "at": now_iso_offset(), "so_loi": loi.len() }),
        );
        warn_log(&format!(
            "R14: {} threshold row(s) in {} lack a prior measurement or a fallback — approved anyway via --bo-qua-do (reason recorded in spec_bo_qua_do).",
            loi.len(),
            rel
        ));
        return Ok(());
    }
    for (line, msg) in &loi {
        eprintln!("{}:{}: [R14] {}", rel, line, msg);
    }
    eprintln!("Measure each threshold (Đo trước) and pick a fallback (Dự phòng nếu trượt), or the user may pass --bo-qua-do \"<reason>\"."); // i18n-allow
    warn_log(&format!(
        "approve {} refused by R14: {} finding(s) in {} — {}_approved unchanged.",
        target,
        loi.len(),
        rel,
        target
    ));
    Err(1)
}

fn read_plan_declared_mode(plan_text: &str) -> Option<&'static str> {
    static RE_LINE: OnceLock<Regex> = OnceLock::new();
    static RE_VAL: OnceLock<Regex> = OnceLock::new();
    let line_re = RE_LINE.get_or_init(|| {
        Regex::new(r"(?i)\b(?:mode thực thi|chế độ thực thi|execution mode|mode)\s*:\s*([^\n]+)").unwrap() // i18n-allow
    });
    let val_re = RE_VAL.get_or_init(|| {
        Regex::new(r"(?i)\b(sub[-\s]?agent(?:\s+implement)?|inline(?:\s+implement)?|main)\b").unwrap()
    });
    for line in plan_text.lines().take(60) {
        let Some(caps) = line_re.captures(line) else { continue; };
        let raw = caps[1].trim();
        let head = raw.split(['—', '·', '(', ',', ';']).next().unwrap_or(raw).trim();
        let head = head.split(" - ").next().unwrap_or(head).trim();
        let cleaned = head.trim_matches(|c: char| matches!(c, '`' | '*' | '_' | '\'' | '"'));
        let low = cleaned.to_ascii_lowercase();
        if low.starts_with('<') || low.contains("<main|subagent") || raw.to_ascii_lowercase().starts_with("<main|subagent") {
            continue;
        }
        if let Some(vc) = val_re.captures(cleaned) {
            let tok = vc[1].to_ascii_lowercase();
            return Some(if tok.starts_with("sub") { "subagent" } else { "main" });
        }
    }
    None
}

fn run_approve_archify_gate(cwd: &Path, state: &mut Value, target: &str, bo_qua: Option<&str>) -> Result<(), i32> {
    if matches!(target, "plan" | "quick") || !archify_required(state) {
        return Ok(());
    }
    if effective_lane(state, false) != Some("full") || effective_work_kind(state, false) == "investigate" {
        return Ok(());
    }
    let Some(sf) = state
        .get("spec_file")
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_string)
    else {
        return Ok(());
    };
    let slug = active_req_str(state).unwrap_or("");
    let man_rel = format!("docs/tdq/spec/{}-preview.manifest.json", slug);
    let render_cmd = format!(
        "Render preview command: python3 scripts/tdq_archify.py render --candidate <cand> --out docs/tdq/spec/{}-preview.html --document {} --type drilldown",
        slug, sf
    );
    let (status, reasons) = verify_archify_gate_result(cwd, &sf, &man_rel);
    if status == "current" {
        return Ok(());
    }
    if let Some(reason) = bo_qua {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("archify_bo_qua".to_string(), json!({ "ly_do": reason, "at": now_iso_offset(), "cong": target }));
        }
        warn_log(&format!("Archify gate: {} manifest status is {} — approved anyway via --bo-qua-archify.", sf, status));
        return Ok(());
    }
    eprintln!("Refusal: {} Archify preview/flow is missing or not current (status: {}).", sf, status);
    for r in reasons {
        eprintln!("  - {}", r);
    }
    eprintln!("{}", render_cmd);
    eprintln!("Or bypass with user confirmation: --bo-qua-archify \"<reason>\"");
    warn_log(&format!("approve {} refused by Archify gate ({}): {} — approval unchanged.", target, status, man_rel));
    Err(1)
}

#[derive(PartialEq, Eq, Clone)]
struct PreApproveFields {
    pre_approved_ops: Vec<String>,
    pre_approved_ops_excluded: Vec<String>,
    ops_section_sha256: Option<String>,
    pre_approved_scope: &'static str,
}

fn resolve_plan_text_for_approve(cwd: &Path, state: &Value, target: &str) -> Option<String> {
    let rel = if target == "plan" {
        state.get("plan_file").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).map(str::to_string)
    } else if target == "quick" {
        state
            .get("plan_file")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .or_else(|| active_req_str(state).map(|r| format!("docs/tdq/plan/{}.md", r)))
    } else {
        None
    }?;
    let path = if Path::new(&rel).is_absolute() { PathBuf::from(&rel) } else { cwd.join(&rel) };
    let (Ok(canon_cwd), Ok(canon_path)) = (fs::canonicalize(cwd), fs::canonicalize(&path)) else {
        return None;
    };
    if canon_path == canon_cwd || !canon_path.starts_with(&canon_cwd) {
        return None;
    }
    if !canon_path.is_file() {
        return None;
    }
    fs::read_to_string(&canon_path).ok()
}

fn compute_preapprove_fields(
    cwd: &Path,
    state: &Value,
    parsed: &ApproveArgs,
    fail_on_error: bool,
) -> Result<Option<PreApproveFields>, i32> {
    if !matches!(parsed.target.as_str(), "plan" | "quick") {
        return Ok(None);
    }
    let (ops, ops_sha) = match resolve_plan_text_for_approve(cwd, state, &parsed.target) {
        Some(text) => match crate::cli::plan_cmd::parse_protected_ops_section(&text) {
            Ok(pair) => pair,
            Err(errs) => {
                if fail_on_error {
                    let msg = format!("Invalid Protected Operations section in plan:\n  - {}", errs.join("\n  - "));
                    return Err(fail_syntax(&msg));
                }
                return Err(EXIT_SYNTAX);
            }
        },
        None => (Vec::new(), None),
    };
    if ops.is_empty() && !parsed.no_preapprove && parsed.exclude_ops.is_empty() {
        return Ok(None);
    }
    let (approved, excluded) = if parsed.no_preapprove {
        (Vec::new(), ops)
    } else {
        let kept = ops.iter().filter(|op| !parsed.exclude_ops.contains(*op)).cloned().collect();
        let excl = ops.iter().filter(|op| parsed.exclude_ops.contains(*op)).cloned().collect();
        (kept, excl)
    };
    Ok(Some(PreApproveFields {
        pre_approved_ops: approved,
        pre_approved_ops_excluded: excluded,
        ops_section_sha256: ops_sha,
        pre_approved_scope: "implement|qc",
    }))
}

fn read_stored_preapprove_fields(state: &Value, target: &str) -> Option<PreApproveFields> {
    let obj = state.get(format!("{}_descriptor", target))?.as_object()?;
    if !obj.contains_key("pre_approved_ops") {
        return None;
    }
    let to_vec = |k: &str| -> Vec<String> {
        obj.get(k)
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
            .unwrap_or_default()
    };
    let scope = match obj.get("pre_approved_scope").and_then(|v| v.as_str()) {
        Some("implement|qc") => "implement|qc",
        _ => "",
    };
    Some(PreApproveFields {
        pre_approved_ops: to_vec("pre_approved_ops"),
        pre_approved_ops_excluded: to_vec("pre_approved_ops_excluded"),
        ops_section_sha256: obj.get("ops_section_sha256").and_then(|v| v.as_str()).map(str::to_string),
        pre_approved_scope: scope,
    })
}

fn preapprove_changed_on_reapprove(root: &Path, state: &Value, parsed: &ApproveArgs) -> bool {
    if !matches!(parsed.target.as_str(), "plan" | "quick") {
        return false;
    }
    let old_fields = read_stored_preapprove_fields(state, &parsed.target);
    match compute_preapprove_fields(root, state, parsed, false) {
        Ok(new_fields) => old_fields != new_fields,
        Err(_) => true,
    }
}

fn doc_target_sha256(path: &Path, target: &str) -> std::io::Result<String> {
    if target == "plan" {
        crate::storage::canonical_plan_sha256(path)
    } else {
        sha256_noi_dung(path)
    }
}

fn handle_already_approved(
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
) -> Option<i32> {
    let target = parsed.target.as_str();
    let already = state.get(format!("{}_approved", target)).and_then(|v| v.as_bool()) == Some(true);
    let file_changed = matches!(target, "spec" | "plan") && {
        let old = state.get(format!("{}_sha256", target)).and_then(|v| v.as_str()).unwrap_or("");
        let rel = state.get(format!("{}_file", target)).and_then(|v| v.as_str()).unwrap_or("");
        !old.is_empty() && !rel.is_empty() && doc_target_sha256(&root.join(rel), target).is_ok_and(|s| s != old)
    };
    if !already || file_changed || preapprove_changed_on_reapprove(root, state, parsed) {
        return None;
    }
    let at = state.get(format!("{}_approved_at", target)).and_then(|v| v.as_str()).unwrap_or("");
    println!("ℹ️ {} was already approved at {} — not recorded again, move on.", target, at);
    if let Some(m) = parsed.mode {
        if effective_mode(state, false) != Some(m) || (target == "plan" && effective_phase(state, false) == "mode") {
            state.as_object_mut().unwrap().insert("implement_mode".to_string(), json!(m));
            if target == "plan" && effective_phase(state, false) == "mode" {
                state.as_object_mut().unwrap().insert("phase".to_string(), json!("implement"));
                ghi_moc_phase(state, "implement", None);
            }
            if let Err(rc) = save_state(root, default_root, state) {
                return Some(rc);
            }
            println!("ℹ️ implement_mode updated to {}.", m);
        }
    }
    Some(0)
}

fn check_approve_preconditions(
    root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
) -> Result<(Option<String>, Option<String>, &'static str), i32> {
    let target = parsed.target.as_str();
    let lane = effective_lane(state, true);
    let has_active = active_req_str(state).is_some();
    let lane_ok = if target == "quick" { lane == Some("quick") } else { lane == Some("full") };
    let order_ok = target != "plan" || state.get("spec_approved").and_then(|v| v.as_bool()) == Some(true);
    let (mut rel_opt, mut actual_sha, mut file_reg, mut file_read) = (None, None, true, true);
    if matches!(target, "spec" | "plan") {
        if let Some(rel) = state.get(format!("{}_file", target)).and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
            rel_opt = Some(rel.to_string());
            let p = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
            match doc_target_sha256(&p, target) {
                Ok(sha) => {
                    state.as_object_mut().unwrap().insert(format!("{}_sha256", target), json!(sha));
                    actual_sha = Some(sha);
                }
                Err(_) => file_read = false,
            }
        } else {
            file_reg = false;
        }
    }
    let lane_disp = lane.unwrap_or("None");
    let effective_strict = parsed.strict || (has_active && !parsed.legacy);
    if effective_strict {
        if !has_active { return Err(fail_syntax("No TDQ request is open — run init first (--strict).")); }
        if !lane_ok { return Err(fail_syntax(&format!("Approving {} while the request sits in lane {} (--strict).", target, lane_disp))); }
        if !order_ok { return Err(fail_syntax("Approving the plan while no spec approval is recorded — check the order (--strict).")); }
        if !file_reg { return Err(fail_syntax(&format!("{}_file is not registered in state — cannot compute the sha256 (--strict).", target))); }
        if !file_read { return Err(fail_syntax(&format!("Cannot read {} — skipping the sha256 (--strict).", rel_opt.as_deref().unwrap_or("")))); }
    } else {
        if !has_active { warn_log("No TDQ request is open — recording anyway, but you should run init first."); }
        if !lane_ok { warn_log(&format!("Approving {} while the request sits in lane {}.", target, lane_disp)); }
        if !order_ok { warn_log("Approving the plan while no spec approval is recorded — check the order."); }
        if !file_reg { warn_log(&format!("{}_file is not registered in state — cannot compute the sha256.", target)); }
        else if !file_read { warn_log(&format!("Cannot read {} — skipping the sha256.", rel_opt.as_deref().unwrap_or(""))); }
    }
    if let Some(ref exp) = parsed.expected_sha {
        if actual_sha.as_deref() != Some(exp.as_str()) {
            return Err(fail_syntax(&format!("Approval hash mismatch: expected {}, computed {:?}.", exp, actual_sha)));
        }
    }
    let assurance = if has_active && lane_ok && order_ok && file_reg && file_read { "cli-verified" } else { "legacy-unverified" };
    Ok((rel_opt, actual_sha, assurance))
}

fn resolve_approve_mode(cwd: &Path, state: &Value, parsed: &ApproveArgs) -> Option<&'static str> {
    if parsed.mode.is_some() {
        return parsed.mode;
    }
    if matches!(parsed.target.as_str(), "plan" | "quick") && effective_mode(state, false).is_none() {
        return resolve_plan_text_for_approve(cwd, state, &parsed.target)
            .as_deref()
            .and_then(read_plan_declared_mode);
    }
    None
}

struct ApprovalCtx<'a> {
    rel_opt: Option<&'a str>,
    actual_sha: Option<&'a str>,
    assurance: &'a str,
    settled_mode: Option<&'static str>,
    now: &'a str,
    preapprove: Option<&'a PreApproveFields>,
    ledger_sha: Option<&'a str>,
}

fn record_approval_fields(state: &mut Value, parsed: &ApproveArgs, ctx: &ApprovalCtx<'_>) {
    let target = parsed.target.as_str();
    let lane = effective_lane(state, false);
    let old_ver = state.get(format!("{}_descriptor", target)).and_then(|v| v.get("version")).and_then(|v| v.as_i64()).unwrap_or(0);
    let mut desc = json!({
        "target": target, "request": state.get("active_request").cloned().unwrap_or(Value::Null),
        "lane": lane.map(|l| json!(l)).unwrap_or(Value::Null), "file": ctx.rel_opt.map(|s| json!(s)).unwrap_or(Value::Null),
        "sha256": ctx.actual_sha.map(|s| json!(s)).unwrap_or(Value::Null), "by": parsed.by.as_deref().map(|s| json!(s)).unwrap_or(Value::Null),
        "at": ctx.now, "assurance": ctx.assurance, "version": old_ver + 1,
    });
    if let (Some(pre), Some(desc_obj)) = (ctx.preapprove, desc.as_object_mut()) {
        desc_obj.insert("pre_approved_ops".to_string(), json!(pre.pre_approved_ops));
        desc_obj.insert("pre_approved_ops_excluded".to_string(), json!(pre.pre_approved_ops_excluded));
        desc_obj.insert("ops_section_sha256".to_string(), pre.ops_section_sha256.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
        desc_obj.insert("pre_approved_scope".to_string(), json!(pre.pre_approved_scope));
    }
    if target == "plan" {
        if let (Some(lsha), Some(desc_obj)) = (ctx.ledger_sha, desc.as_object_mut()) {
            desc_obj.insert("spec_ledger_sha256".to_string(), json!(lsha));
        }
    }
    let has_mode = effective_mode(state, false).is_some() || ctx.settled_mode.is_some();
    let obj = state.as_object_mut().unwrap();
    obj.insert(format!("{}_approved", target), json!(true));
    obj.insert(format!("{}_approved_at", target), json!(ctx.now));
    obj.insert(format!("{}_approved_by", target), parsed.by.as_deref().map(|s| json!(s)).unwrap_or(Value::Null));
    obj.insert(format!("{}_descriptor", target), desc);
    if let Some(m) = ctx.settled_mode {
        obj.insert("implement_mode".to_string(), json!(m));
    }
    if target == "quick" {
        obj.insert("phase".to_string(), json!("implement"));
        ghi_moc_phase(state, "implement", None);
    } else if target == "plan" {
        let next_ph = if has_mode { "implement" } else { "mode" };
        obj.insert("phase".to_string(), json!(next_ph));
        ghi_moc_phase(state, next_ph, None);
    }
}

fn sdd2_approve_spec_lint_gate(root: &Path, state: &Value, parsed: &ApproveArgs, rel_opt: Option<&str>) -> Result<(), i32> {
    if parsed.legacy || parsed.target != "spec" || !crate::storage::is_sdd2_slug(active_req_str(state)) {
        return Ok(());
    }
    let Some(rel) = rel_opt.filter(|s| !s.is_empty()) else {
        return Ok(());
    };
    let spec_path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
    if !spec_path.is_file() {
        return Ok(());
    }
    let (_rc, mut errs) = crate::cli::doc_lint_cmd::lint_files_in_memory(&[spec_path], root);
    if parsed.bo_qua_do.is_some() {
        errs.retain(|e| !e.contains(": [R14] "));
    }
    if !errs.is_empty() {
        for err in &errs {
            eprintln!("{}", err);
        }
        return Err(refuse_gate(&format!("approve spec refused by doc_lint ({} finding(s)) on {}.", errs.len(), rel)));
    }
    Ok(())
}

fn mint_sdd2_ledger_for_approve(
    root: &Path,
    state: &Value,
    slug: &str,
    rel: &str,
    plan_path: &Path,
    actual_sha: Option<&str>,
) -> Result<Option<String>, i32> {
    if !plan_path.is_file() {
        return Ok(None);
    }
    let Some(sha) = actual_sha else {
        return Ok(None);
    };
    if effective_work_kind(state, false) != "investigate" && effective_lane(state, false) == Some("full") {
        let plan_text = fs::read_to_string(plan_path).map_err(|e| refuse_gate(&e.to_string()))?;
        let (_allowed, entries) = crate::storage::extract_plan_ledger_spec(&plan_text);
        if entries.is_empty() {
            return Err(refuse_gate(&format!(
                "approve plan refused: build plan {} (>= SDD2_MOC) has 0 verification entries (`Req: M<k>` + `Test:` or DoD `Q<n>`).",
                rel
            )));
        }
    }
    let (_lp, core_sha) = crate::storage::mint_spec_ledger(root, slug, rel, sha).map_err(|e| refuse_gate(&e))?;
    Ok(Some(core_sha))
}

fn sdd2_approve_plan_gate(
    root: &Path,
    state: &Value,
    parsed: &ApproveArgs,
    rel_opt: Option<&str>,
    actual_sha: Option<&str>,
) -> Result<Option<String>, i32> {
    let Some(slug) = active_req_str(state) else { return Ok(None) };
    if parsed.target != "plan" || !crate::storage::is_sdd2_slug(Some(slug)) {
        return Ok(None);
    }
    let Some(rel) = rel_opt.filter(|s| !s.is_empty()) else { return Ok(None) };
    let plan_path = if Path::new(rel).is_absolute() { PathBuf::from(rel) } else { root.join(rel) };
    if !parsed.legacy && plan_path.is_file() {
        let plan_lines: Vec<String> = fs::read_to_string(&plan_path).unwrap_or_default().lines().map(str::to_string).collect();
        let spec_from_state = state.get("spec_file").and_then(Value::as_str).filter(|s| !s.is_empty()).map(|s| {
            let p = Path::new(s);
            if p.is_absolute() { p.to_path_buf() } else { root.join(p) }
        });
        let spec_resolved = spec_from_state.or_else(|| crate::cli::plan_cmd::resolve_plan_spec_path(&plan_lines, &plan_path, root, None));
        let spec_arg_str = spec_resolved.as_ref().map(|p| p.to_string_lossy().into_owned());
        let root_str = root.to_string_lossy().into_owned();
        let (rc, mut errs) = crate::cli::plan_cmd::check_all(rel, Some(&root_str), spec_arg_str.as_deref(), root);
        if let Some(abs_spec) = spec_resolved.filter(|p| p.is_file()) {
            if effective_work_kind(state, false) != "investigate" {
                if let Err(mut e2b) = crate::cli::plan_cmd::check_spec_2b_covers_plan_cham(&abs_spec, &plan_path) {
                    errs.append(&mut e2b);
                }
            }
        }
        if rc != 0 || !errs.is_empty() {
            for err in &errs {
                eprintln!("{}", err);
            }
            return Err(refuse_gate(&format!("approve plan refused by SDD 2.0 check-all/§2b gate on {}.", rel)));
        }
    }
    mint_sdd2_ledger_for_approve(root, state, slug, rel, &plan_path, actual_sha)
}

fn run_approve_gates(
    root: &Path,
    state: &mut Value,
    parsed: &ApproveArgs,
    rel_opt: Option<&str>,
    actual_sha: Option<&str>,
) -> Result<(Option<PreApproveFields>, Option<String>), i32> {
    if parsed.target == "quick" {
        let rc = check_brief_interview_gate(root, state, "approve quick", parsed.no_ask_reason.as_deref());
        if rc != 0 {
            return Err(rc);
        }
    }
    if matches!(parsed.target.as_str(), "plan" | "quick") {
        let cand_plan = state
            .get("plan_file")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .or_else(|| rel_opt.map(str::to_string))
            .or_else(|| active_req_str(state).map(|r| format!("docs/tdq/plan/{}.md", r)));
        if let Some(ref p) = cand_plan {
            check_r15_plan_gate(root, p, effective_lane(state, false))?;
        }
    }
    run_approve_r14_gate(root, state, &parsed.target, parsed.bo_qua_do.as_deref())?;
    run_approve_archify_gate(root, state, &parsed.target, parsed.bo_qua_archify.as_deref())?;
    sdd2_approve_spec_lint_gate(root, state, parsed, rel_opt)?;
    let ledger_sha = sdd2_approve_plan_gate(root, state, parsed, rel_opt, actual_sha)?;
    let pre = compute_preapprove_fields(root, state, parsed, true)?;
    Ok((pre, ledger_sha))
}

fn cmd_approve(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let parsed = match parse_approve_args(args) {
        Ok(p) => p,
        Err(rc) => return rc,
    };
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => {
            warn_log("No state yet — building the default state then recording the approval. Run init first.");
            default_state_value()
        }
        Err(rc) => return rc,
    };
    if parsed.legacy && crate::storage::is_sdd2_slug(active_req_str(&state)) {
        return refuse_gate("--legacy is restricted to historical requests prior to SDD2_MOC (2026-12-14-0000) and cannot be used on this request.");
    }
    let reapproved = state.get(format!("{}_approved", parsed.target)).and_then(|v| v.as_bool()) == Some(true);
    if let Some(rc) = handle_already_approved(root, default_root, &mut state, &parsed) {
        return rc;
    }
    let (rel_opt, actual_sha, assurance) = match check_approve_preconditions(root, &mut state, &parsed) {
        Ok(res) => res,
        Err(rc) => return rc,
    };
    let (preapprove, ledger_sha) = match run_approve_gates(root, &mut state, &parsed, rel_opt.as_deref(), actual_sha.as_deref()) {
        Ok(res) => res,
        Err(rc) => return rc,
    };
    let settled_mode = resolve_approve_mode(root, &state, &parsed);
    let now = now_iso_offset();
    let ctx = ApprovalCtx {
        rel_opt: rel_opt.as_deref(),
        actual_sha: actual_sha.as_deref(),
        assurance,
        settled_mode,
        now: &now,
        preapprove: preapprove.as_ref(),
        ledger_sha: ledger_sha.as_deref(),
    };
    record_approval_fields(&mut state, &parsed, &ctx);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    print_approve_confirmation(root, &state, &parsed.target, &now, settled_mode, reapproved);
    0
}

fn print_approve_confirmation(root: &Path, state: &Value, target: &str, now: &str, settled_mode: Option<&str>, reapproved: bool) {
    let extra = settled_mode.map(|m| format!(", mode {}", m)).unwrap_or_default();
    let banner = if active_req_str(state).is_some() {
        format!(" · {}", two_hat_banner_rs(root, state))
    } else {
        String::new()
    };
    if reapproved {
        println!("✅ {} changed since the previous approval — recorded the user's re-approval at {}{}, sha256 updated.{}", target, now, extra, banner);
    } else {
        println!("✅ Recorded the user's approval of {} at {}{}.{}", target, now, extra, banner);
    }
}

fn parse_flag_pairs(args: &[String], allowed: &[&str], cmd: &str) -> Result<BTreeMap<String, String>, i32> {
    let mut out = BTreeMap::new();
    let mut i = 0;
    while i < args.len() {
        let f = args[i].as_str();
        if !allowed.contains(&f) {
            return Err(fail_syntax(&format!("{}: unexpected argument {:?}.", cmd, f)));
        }
        let Some(val) = args.get(i + 1) else {
            return Err(fail_syntax(&format!("{}: missing a value after {}.", cmd, f)));
        };
        out.insert(f.to_string(), val.trim().to_string());
        i += 2;
    }
    Ok(out)
}

fn cmd_pause_resume(cmd: &str, args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    if cmd == "resume" {
        if !rest.is_empty() {
            return fail_syntax("resume takes no argument.");
        }
        state.as_object_mut().unwrap().insert("implement_pause".to_string(), Value::Null);
        if let Err(rc) = save_state(root, default_root, &mut state) {
            return rc;
        }
        info_log("implement pause cleared — the Stop gate is armed again");
        return echo_state("resume", &state, want_json, root);
    }
    let flags = match parse_flag_pairs(&rest, &["--loai", "--ly-do"], "pause") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let kind = flags.get("--loai").map(String::as_str).unwrap_or("");
    let reason = flags.get("--ly-do").map(String::as_str).unwrap_or("");
    if !matches!(kind, "mat-truy-cap" | "pha-huy" | "dau-vao-user" | "tran-qc") {
        return fail_syntax(&format!("pause: invalid or missing --loai {:?}.", kind));
    }
    if reason.is_empty() {
        return fail_syntax("pause needs a reason: pause --loai <kind> --ly-do \"<why the run stopped>\".");
    }
    let reason_cut: String = reason.chars().take(400).collect();
    state.as_object_mut().unwrap().insert(
        "implement_pause".to_string(),
        json!({ "loai": kind, "ly_do": reason_cut, "at": now_iso_offset(), "by": "claude" }),
    );
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("pause", &state, want_json, root)
}

fn cmd_lech_list(tail: &[String], items: &[Value], want_json: bool) -> i32 {
    if !tail.is_empty() {
        return fail_syntax("lech list takes no argument besides --json.");
    }
    if want_json {
        println!("{}", serde_json::to_string_pretty(items).unwrap_or_else(|_| "[]".to_string()));
    } else if items.is_empty() {
        println!("no spec deviation recorded");
    } else {
        for m in items {
            println!(
                "#{} [{}] {}: threshold {}, measured {} -> chose {} ({})",
                m.get("id").map(|v| v.to_string()).unwrap_or_default(),
                m.get("trang_thai").and_then(|v| v.as_str()).unwrap_or(""),
                m.get("q").and_then(|v| v.as_str()).unwrap_or(""),
                py_repr(m.get("nguong").and_then(|v| v.as_str()).unwrap_or("")),
                py_repr(m.get("do").and_then(|v| v.as_str()).unwrap_or("")),
                py_repr(m.get("chon").and_then(|v| v.as_str()).unwrap_or("")),
                m.get("ly_do").and_then(|v| v.as_str()).unwrap_or("")
            );
        }
    }
    0
}

fn build_lech_item(flags: &BTreeMap<String, String>, kind: &str, raw_target: &str) -> Result<(Map<String, Value>, String), i32> {
    let get = |k: &str| flags.get(k).map(String::as_str).unwrap_or("");
    let cut = |s: &str| s.chars().take(400).collect::<String>();
    let mut obj = Map::new();
    if kind == "metric" {
        for f in ["--q", "--nguong", "--do", "--chon", "--ly-do"] {
            if get(f).is_empty() {
                return Err(fail_syntax(&format!("lech add is missing: {}.", f)));
            }
        }
        let q = get("--q");
        if !q.starts_with('Q') || q.len() < 2 || !q[1..].bytes().all(|b| b.is_ascii_digit()) {
            return Err(fail_syntax(&format!("lech add: --q must look like Q3, got {:?}.", q)));
        }
        for (f, k) in [("--q", "q"), ("--nguong", "nguong"), ("--do", "do"), ("--chon", "chon"), ("--ly-do", "ly_do")] {
            obj.insert(k.into(), json!(cut(get(f))));
        }
        return Ok((obj, raw_target.to_string()));
    }
    if kind == "scope" {
        let norm_t = crate::storage::validate_lech_scope_target(raw_target).map_err(|m| fail_syntax(&m))?;
        if get("--ly-do").is_empty() {
            return Err(fail_syntax("lech add --kind scope requires --ly-do \"<reason>\"."));
        }
        obj.insert("q".into(), json!(cut(if get("--q").is_empty() { "SCOPE" } else { get("--q") })));
        obj.insert("nguong".into(), json!(cut(if get("--nguong").is_empty() { "declared Chạm:" } else { get("--nguong") })));
        obj.insert("do".into(), json!(cut(if get("--do").is_empty() { &norm_t } else { get("--do") })));
        obj.insert("chon".into(), json!(cut(if get("--chon").is_empty() { &norm_t } else { get("--chon") })));
        obj.insert("ly_do".into(), json!(cut(get("--ly-do"))));
        return Ok((obj, norm_t));
    }
    if raw_target.is_empty() && get("--q").is_empty() {
        return Err(fail_syntax("lech add --kind behavior requires --target <M<k>|Q<n>|path> or --q."));
    }
    if get("--ly-do").is_empty() {
        return Err(fail_syntax("lech add --kind behavior requires --ly-do \"<reason>\"."));
    }
    obj.insert("q".into(), json!(cut(if get("--q").is_empty() { raw_target } else { get("--q") })));
    obj.insert("nguong".into(), json!(cut(if get("--nguong").is_empty() { "approved spec" } else { get("--nguong") })));
    obj.insert("do".into(), json!(cut(if get("--do").is_empty() { raw_target } else { get("--do") })));
    obj.insert("chon".into(), json!(cut(if get("--chon").is_empty() { get("--ly-do") } else { get("--chon") })));
    obj.insert("ly_do".into(), json!(cut(get("--ly-do"))));
    Ok((obj, raw_target.to_string()))
}

fn cmd_lech_add(
    tail: &[String],
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    mut items: Vec<Value>,
    want_json: bool,
) -> i32 {
    let flags = match parse_flag_pairs(tail, &["--kind", "--target", "--q", "--nguong", "--do", "--chon", "--ly-do"], "lech") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let kind = flags.get("--kind").map(|s| s.trim().to_ascii_lowercase()).unwrap_or_else(|| "metric".into());
    if !matches!(kind.as_str(), "metric" | "scope" | "behavior") {
        return fail_syntax(&format!("lech add: invalid --kind {:?} (expected metric|scope|behavior).", kind));
    }
    let raw_target = flags.get("--target").map(|s| s.trim()).unwrap_or("");
    let (mut obj, target_val) = match build_lech_item(&flags, &kind, raw_target) {
        Ok(res) => res,
        Err(rc) => return rc,
    };
    let new_id = items.iter().filter_map(|m| m.get("id").and_then(|v| v.as_i64())).max().unwrap_or(0) + 1;
    let q_str = obj.get("q").and_then(Value::as_str).unwrap_or("").to_string();
    obj.insert("id".into(), json!(new_id));
    obj.insert("kind".into(), json!(kind));
    obj.insert("trang_thai".into(), json!("cho"));
    obj.insert("at".into(), json!(now_iso_offset()));
    obj.insert("by".into(), json!("claude"));
    if !target_val.is_empty() {
        obj.insert("target".into(), json!(target_val.chars().take(400).collect::<String>()));
    }
    let item = Value::Object(obj);
    items.push(item.clone());
    state.as_object_mut().unwrap().insert("lech_spec".to_string(), Value::Array(items));
    if let Err(rc) = save_state(root, default_root, state) {
        return rc;
    }
    state_iso_log(&format!("spec deviation #{} recorded on {}: pending user decision", new_id, q_str));
    if want_json {
        println!("{}", serde_json::to_string_pretty(&item).unwrap_or_default());
    } else {
        println!("✅ lech add: id={} q={} trang_thai=cho", new_id, q_str);
    }
    0
}

fn cmd_lech_decide(
    sub: &str,
    tail: &[String],
    root: &Path,
    default_root: &Path,
    state: &mut Value,
    mut items: Vec<Value>,
    want_json: bool,
) -> i32 {
    let Some((raw_id, rest_flags)) = tail.split_first() else {
        return fail_syntax(&format!("lech {} needs an id: lech {} <id> --by \"<user sentence>\".", sub, sub));
    };
    let flags = match parse_flag_pairs(rest_flags, &["--by"], "lech") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax(&format!("lech {} needs --by \"<the user's own words>\".", sub));
    }
    let Some(item) = items.iter_mut().find(|m| m.get("id").map(|v| v.to_string()).as_deref() == Some(raw_id.as_str())) else {
        return fail_syntax(&format!("lech {}: no spec deviation with id {:?}.", sub, raw_id));
    };
    let before = item.get("trang_thai").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if before != "cho" {
        eprintln!("note: deviation #{} was already decided ({}); overriding.", raw_id, before);
    }
    let obj = item.as_object_mut().unwrap();
    obj.insert("trang_thai".to_string(), json!(sub));
    obj.insert("quyet_at".to_string(), json!(now_iso_offset()));
    obj.insert("quyet_by".to_string(), json!(by.chars().take(400).collect::<String>()));
    let out_item = item.clone();
    state.as_object_mut().unwrap().insert("lech_spec".to_string(), Value::Array(items));
    if let Err(rc) = save_state(root, default_root, state) {
        return rc;
    }
    state_iso_log(&format!("deviation #{} marked {}", raw_id, sub));
    if want_json {
        println!("{}", serde_json::to_string_pretty(&out_item).unwrap_or_default());
    } else {
        println!("✅ lech {}: id={} trang_thai={}", sub, raw_id, sub);
    }
    0
}

fn cmd_lech(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let Some((sub, tail)) = rest.split_first() else {
        return fail_syntax("lech needs a sub-command: add | list | duyet | bac.");
    };
    if !matches!(sub.as_str(), "add" | "list" | "duyet" | "bac") {
        return fail_syntax(&format!("lech: unknown sub-command {:?} (add | list | duyet | bac).", sub));
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    let items: Vec<Value> = state
        .get("lech_spec")
        .and_then(|v| v.as_array())
        .map(|arr| arr.iter().filter(|m| m.is_object()).cloned().collect())
        .unwrap_or_default();
    match sub.as_str() {
        "list" => cmd_lech_list(tail, &items, want_json),
        "add" => cmd_lech_add(tail, root, default_root, &mut state, items, want_json),
        _ => cmd_lech_decide(sub, tail, root, default_root, &mut state, items, want_json),
    }
}

fn escalate_preserve_lenses_rs(root: &Path, state: &mut Value, prev_domain: Option<&str>, esc_ts: &str) {
    let Some(raw) = prev_domain.map(str::trim).filter(|s| !s.is_empty()) else { return };
    let packs = load_domain_packs_rs(root);
    let canon = resolve_domain_alias_rs(&packs, raw);
    if canon == "code-build" {
        return;
    }
    if opt_trimmed_str(state.get("origin_domain_id")).is_none() {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("origin_domain_id".to_string(), json!(canon));
        }
    }
    if opt_trimmed_str(state.get("active_persona")).is_none() {
        if let Some(obj) = state.as_object_mut() {
            obj.insert("active_persona".to_string(), json!(canon));
        }
        append_persona_history_rs(state, &canon, "escalate", Some(esc_ts));
    }
    let mut lenses = state
        .get("secondary_lenses")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();
    if !lenses.iter().any(|v| v.as_str() == Some(canon.as_str())) {
        lenses.push(json!(canon));
    }
    let norm = normalize_secondary_lenses(Some(&Value::Array(lenses)));
    if let Some(obj) = state.as_object_mut() {
        obj.insert("secondary_lenses".to_string(), Value::Array(norm));
    }
}

fn escalate_reset_for_replan_rs(state: &mut Value) {
    let lane = effective_lane(state, false);
    let cur_phase = effective_phase(state, false).to_string();
    if lane == Some("full") {
        if state.get("plan_approved").and_then(|v| v.as_bool()) == Some(true) {
            state.as_object_mut().unwrap().insert("plan_approved".to_string(), json!(false));
        }
        if matches!(cur_phase.as_str(), "mode" | "implement" | "qc") {
            state.as_object_mut().unwrap().insert("phase".to_string(), json!("plan"));
            ghi_moc_phase(state, "plan", None);
        }
    } else if lane == Some("quick") {
        if state.get("quick_approved").and_then(|v| v.as_bool()) == Some(true) {
            state.as_object_mut().unwrap().insert("quick_approved".to_string(), json!(false));
        }
        if matches!(cur_phase.as_str(), "mode" | "implement" | "qc") {
            state.as_object_mut().unwrap().insert("phase".to_string(), json!("analyze"));
            ghi_moc_phase(state, "analyze", None);
        }
    }
}

fn cmd_escalate_to_build(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (rest, inline_fix) = pop_bool_flag(&rest, "--inline-fix");
    let flags = match parse_flag_pairs(&rest, &["--by"], "escalate-to-build") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax("escalate-to-build requires --by \"<the user's own words>\".");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) if active_req_str(&s).is_some() => s,
        Ok(_) => return fail_syntax("No active TDQ request — run init first before escalate-to-build."),
        Err(rc) => return rc,
    };
    if inline_fix && !matches!(effective_phase(&state, false), "implement" | "qc") {
        return fail_syntax("escalate-to-build --inline-fix is only allowed when phase is implement or qc.");
    }
    let cu = effective_work_kind(&state, false);
    let domain_blocked = domain_requires_escalation(root, &state);
    if cu == "build" && !domain_blocked {
        warn_log("Request is already work_kind='build' — no escalation applied.");
        return echo_state("escalate-to-build", &state, want_json, root);
    }
    let prev_domain = opt_trimmed_str(state.get("domain_id"));
    let esc_ts = now_iso_offset();
    escalate_preserve_lenses_rs(root, &mut state, prev_domain.as_deref(), &esc_ts);
    let by_cut: String = by.chars().take(BY_MAX).collect();
    {
        let obj = state.as_object_mut().unwrap();
        obj.insert("work_kind".to_string(), json!("build"));
        obj.insert("domain_id".to_string(), json!("code-build"));
        obj.insert("downgrade_locked".to_string(), json!(true));
        obj.insert("escalated_from_investigate".to_string(), json!({ "by": by_cut, "at": esc_ts, "inline_fix": inline_fix }));
    }
    if !inline_fix {
        escalate_reset_for_replan_rs(&mut state);
    }
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    let slug_str = state.get("active_request").and_then(|v| v.as_str()).unwrap_or("");
    state_iso_log(&format!("escalate-to-build: slug={} inline_fix={}", slug_str, inline_fix));
    echo_state("escalate-to-build", &state, want_json, root)
}

fn cmd_eval_enable(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let flags = match parse_flag_pairs(args, &["--by"], "eval-enable") {
        Ok(f) => f,
        Err(rc) => return rc,
    };
    let by = flags.get("--by").map(String::as_str).unwrap_or("");
    if by.is_empty() {
        return fail_syntax("eval-enable needs --by \"<the user's own words>\"");
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => return fail_syntax("No state yet — run init first."),
        Err(rc) => return rc,
    };
    let by_cut: String = by.chars().take(BY_MAX).collect();
    state.as_object_mut().unwrap().insert("eval_enabled".to_string(), json!({ "by": by_cut, "at": now_iso_offset() }));
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    println!("✅ eval-enable: by={}", py_repr(&by_cut));
    0
}

fn cmd_hotfix(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    let (mut tier, mut by, mut pos) = ("nho".to_string(), String::new(), Vec::new());
    let mut i = 0;
    while i < rest.len() {
        if rest[i] == "--tier" && i + 1 < rest.len() {
            tier = rest[i + 1].trim().to_string();
            i += 2;
        } else if rest[i] == "--by" && i + 1 < rest.len() {
            by = rest[i + 1].trim().to_string();
            i += 2;
        } else {
            pos.push(rest[i].clone());
            i += 1;
        }
    }
    let mut state = match load_state_v6_checked(root) {
        Ok(Some(s)) => s,
        Ok(None) => default_state_value(),
        Err(rc) => return rc,
    };
    let slug = pos.first().cloned().or_else(|| active_req_str(&state).map(str::to_string)).unwrap_or_default();
    if slug.is_empty() {
        return fail_syntax("hotfix requires a slug or an active_request.");
    }
    if parse_slug(&slug).is_none() {
        return fail_syntax(&format!("Malformed slug: {}. Formula: {}", slug, SLUG_FORMULA));
    }
    let now = now_iso_offset();
    let by_val: String = if by.is_empty() { format!("hotfix tier={}", tier) } else { by }.chars().take(BY_MAX).collect();
    let mode = effective_mode(&state, false).unwrap_or("main");
    let started = state.get("started_at").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).map(str::to_string).unwrap_or_else(|| now.clone());
    let obj = state.as_object_mut().unwrap();
    obj.insert("active_request".to_string(), json!(slug));
    obj.insert("lane".to_string(), json!("quick"));
    obj.insert("loai_request".to_string(), json!("hotfix"));
    obj.insert("quick_approved".to_string(), json!(true));
    obj.insert("quick_approved_at".to_string(), json!(now));
    obj.insert("quick_approved_by".to_string(), json!(by_val));
    obj.insert("implement_mode".to_string(), json!(mode));
    obj.insert("phase".to_string(), json!("implement"));
    obj.insert("started_at".to_string(), json!(started));
    ghi_moc_phase(&mut state, "implement", None);
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("hotfix", &state, want_json, root)
}

fn cmd_reset(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (_rest, want_json) = pop_bool_flag(args, "--json");
    let mut state = default_state_value();
    if let Err(rc) = save_state(root, default_root, &mut state) {
        return rc;
    }
    echo_state("reset", &state, want_json, root)
}

fn cmd_reset_breaker(args: &[String], root: &Path, default_root: &Path) -> i32 {
    let (rest, want_json) = pop_bool_flag(args, "--json");
    if let Some(bad) = rest.first() {
        return fail_syntax(&format!("reset-breaker: unexpected argument {:?}.", bad));
    }
    let p0_rt = match load_state_v6_checked(root) {
        Ok(None) => default_p0_runtime(),
        Ok(Some(mut state)) => {
            let mut p0 = state.get("p0_runtime").cloned().unwrap_or_else(default_p0_runtime);
            p0.as_object_mut().unwrap().insert("breaker".to_string(), default_p0_runtime()["breaker"].clone());
            if let Some(b) = p0.get_mut("budget").and_then(|v| v.as_object_mut()) {
                b.insert("hard_stopped".to_string(), json!(false));
            }
            state.as_object_mut().unwrap().insert("p0_runtime".to_string(), p0.clone());
            if let Err(rc) = save_state(root, default_root, &mut state) {
                return rc;
            }
            p0
        }
        Err(rc) => return rc,
    };
    if want_json {
        println!("{}", serde_json::to_string_pretty(&p0_rt).unwrap_or_default());
    } else {
        println!("✅ reset-breaker: open=False hard_stopped=False");
    }
    0
}

fn extract_cwd_from_args(args: &[String]) -> Result<(Vec<String>, Option<String>), i32> {
    let mut out = Vec::with_capacity(args.len());
    let mut cwd_opt = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--cwd" {
            let val = args.get(i + 1).ok_or(DELEGATE_EXIT)?;
            cwd_opt = Some(val.clone());
            i += 2;
        } else if let Some(val) = args[i].strip_prefix("--cwd=") {
            cwd_opt = Some(val.to_string());
            i += 1;
        } else {
            out.push(args[i].clone());
            i += 1;
        }
    }
    Ok((out, cwd_opt))
}

/// Dispatch `tdq state <subcmd> ...`, implementing all `tdq_state.py` commands natively with `20` fallback on legacy/complex gates.
pub fn run_state_cmd(args: &[String], default_root: &Path) -> i32 {
    let Ok((clean_args, cwd_opt)) = extract_cwd_from_args(args) else {
        return DELEGATE_EXIT;
    };
    let root = resolve_cli_cwd(cwd_opt.as_deref(), default_root);
    let Some(first) = clean_args.first().map(String::as_str) else {
        return fail_syntax("Missing command.");
    };
    let cmd = match first {
        "tam-hoan" => "pause",
        "tiep-tuc" => "resume",
        "lech-spec" => "lech",
        other => other,
    };
    let rest = &clean_args[1..];
    match cmd {
        "--help" | "-h" => {
            println!("{}", USAGE);
            0
        }
        "get" => cmd_get(rest, &root),
        "next" => cmd_next(rest, &root, default_root),
        "modes" => cmd_modes(rest, &root),
        "phases-doc" => cmd_phases_doc(rest),
        "init" => cmd_init(rest, &root, default_root),
        "set" => cmd_set(rest, &root, default_root),
        "approve" => cmd_approve(rest, &root, default_root),
        "pause" | "resume" => cmd_pause_resume(cmd, rest, &root, default_root),
        "lech" => cmd_lech(rest, &root, default_root),
        "escalate-to-build" => cmd_escalate_to_build(rest, &root, default_root),
        "eval-enable" => cmd_eval_enable(rest, &root, default_root),
        "hotfix" => cmd_hotfix(rest, &root, default_root),
        "reset" => cmd_reset(rest, &root, default_root),
        "reset-breaker" => cmd_reset_breaker(rest, &root, default_root),
        "diagram" => fail_syntax(LOI_SO_DO_DA_GO),
        _ => fail_syntax(&format!("Invalid command: {}", cmd)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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

        // Idle phase with active_request must succeed on --brief (bug fix)
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "idle" }).to_string(),
        )
        .unwrap();
        assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);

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

    fn s_args(items: &[&str]) -> Vec<String> {
        items.iter().map(|s| (*s).to_string()).collect()
    }

    fn read_json_file(root: &Path) -> Value {
        let raw = fs::read_to_string(root.join("docs").join("tdq").join("state.json")).unwrap();
        serde_json::from_str(&raw).unwrap()
    }

    fn setup_full_plan_dir(tag: &str, slug: &str, plan_body: &str) -> PathBuf {
        let tmp = std::env::temp_dir().join(format!("tdq_state_{}_{}", tag, std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
        fs::create_dir_all(tmp.join("docs").join("tdq").join("plan")).unwrap();
        let spec_rel = format!("docs/tdq/spec/{}.md", slug);
        let plan_rel = format!("docs/tdq/plan/{}.md", slug);
        fs::write(tmp.join(&spec_rel), "# Spec\n\n## 1. Scope\nDemo.\n").unwrap();
        fs::write(tmp.join(&plan_rel), plan_body).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", slug, "full"]), &tmp), 0);
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("spec_file={}", spec_rel), "phase=spec"]), &tmp), 0);
        assert_eq!(run_state_cmd(&s_args(&["approve", "spec", "--by", "ok", "--bo-qua-archify", "test"]), &tmp), 0);
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("plan_file={}", plan_rel), "phase=plan"]), &tmp), 0);
        tmp
    }

    #[test]
    fn test_approve_parse_exclude_op_and_no_preapprove() {
        for bad in [
            &["plan", "--exclude-op"][..],
            &["plan", "--exclude-op", ""][..],
            &["plan", "--exclude-op", "   "][..],
            &["plan", "--exclude-op", ","][..],
            &["plan", "--exclude-op", " , "][..],
            &["plan", "--exclude-op", "git:*"][..],
            &["plan", "--exclude-op", "git:force-push"][..],
            &["plan", "--exclude-op", "mcp:all"][..],
            &["plan", "--exclude-op", "git:worktree-clean,bad:key"][..],
        ] {
            assert!(parse_approve_args(&s_args(bad)).is_err(), "expected err for {:?}", bad);
        }
        let ok = parse_approve_args(&s_args(&[
            "plan", "--exclude-op", " GIT:Push , mcp:GitHub::Create_Issue ",
            "--exclude-op", "git:push,git:repo-clean", "--no-preapprove",
        ])).expect("valid exclude-op args");
        assert_eq!(ok.exclude_ops, vec!["git:push", "mcp:github::create_issue", "git:repo-clean"]);
        assert!(ok.no_preapprove);
    }

    #[test]
    fn test_approve_plan_preapproved_ops_exclude_no_preapprove_and_reapprove() {
        let slug = "2026-11-15-0900-ops-plan";
        let plan_body = "# Plan\n\n## Quyền lệnh bảo vệ\n- git:worktree-clean — Clean worktree\n- git:push — Push branch\n- mcp:github::create_issue — Create issue\n"; // i18n-allow
        let expected_sha = crate::cli::plan_cmd::parse_protected_ops_section(plan_body).unwrap().1.unwrap();
        let tmp = setup_full_plan_dir("preapprove_plan", slug, plan_body);

        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok", "--exclude-op", "git:push"]), &tmp), 0);
        let st1 = read_json_file(&tmp);
        assert_eq!(st1["schema_version"], json!(6));
        assert_eq!(st1["plan_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "mcp:github::create_issue"]));
        assert_eq!(st1["plan_descriptor"]["pre_approved_ops_excluded"], json!(["git:push"]));
        assert_eq!(st1["plan_descriptor"]["ops_section_sha256"], json!(expected_sha));
        assert_eq!(st1["plan_descriptor"]["pre_approved_scope"], json!("implement|qc"));
        assert_eq!(st1["plan_descriptor"]["version"], json!(1));

        // Identical --exclude-op on unchanged plan is redundant (version stays 1)
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "same", "--exclude-op", "git:push"]), &tmp), 0);
        assert_eq!(read_json_file(&tmp)["plan_descriptor"]["version"], json!(1));

        // Changing --exclude-op updates descriptor (version -> 2)
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "swap", "--exclude-op", "mcp:github::create_issue"]), &tmp), 0);
        let st2 = read_json_file(&tmp);
        assert_eq!(st2["plan_descriptor"]["version"], json!(2));
        assert_eq!(st2["plan_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "git:push"]));
        assert_eq!(st2["plan_descriptor"]["pre_approved_ops_excluded"], json!(["mcp:github::create_issue"]));

        // Switching to --no-preapprove clears approved ops while keeping all excluded + ops_section_sha256
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "revoke", "--no-preapprove"]), &tmp), 0);
        let st3 = read_json_file(&tmp);
        assert_eq!(st3["plan_descriptor"]["version"], json!(3));
        assert_eq!(st3["plan_descriptor"]["pre_approved_ops"], json!([]));
        assert_eq!(st3["plan_descriptor"]["pre_approved_ops_excluded"], json!(["git:worktree-clean", "git:push", "mcp:github::create_issue"]));
        assert_eq!(st3["plan_descriptor"]["ops_section_sha256"], json!(expected_sha));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_approve_quick_and_invalid_ops_and_empty_backcompat() {
        // 1. Quick mini-plan without plan_file in state, re-approve --exclude-op, then reject tampered invalid ops
        let q_slug = "2026-11-01-0900-q-ops";
        let q_tmp = std::env::temp_dir().join(format!("tdq_state_q_ops_{}", std::process::id()));
        let _ = fs::remove_dir_all(&q_tmp);
        fs::create_dir_all(q_tmp.join("docs").join("tdq").join("plan")).unwrap();
        let q_plan = q_tmp.join("docs").join("tdq").join("plan").join(format!("{}.md", q_slug));
        fs::write(&q_plan, "# Quick\n\n## Protected Operations\n- git:worktree-clean — Clean worktree\n- git:push — Push branch\n").unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", q_slug, "quick"]), &q_tmp), 0);
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &q_tmp), 0);
        assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "git:push"]));

        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "trim", "--exclude-op", "git:push"]), &q_tmp), 0);
        assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["version"], json!(2));
        assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean"]));

        fs::write(&q_plan, "# Quick\n\n## Protected Operations\n- git:* — illegal wildcard\n").unwrap();
        assert_ne!(run_state_cmd(&s_args(&["approve", "quick", "--by", "bad"]), &q_tmp), 0);
        assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["version"], json!(2));
        let _ = fs::remove_dir_all(&q_tmp);

        // 2. Full plan with invalid protected op must be refused (rc != 0)
        let bad_tmp = setup_full_plan_dir("bad_ops", "2026-11-15-0901-bad-ops", "# Plan\n\n## Protected Operations\n- mcp:all — bad\n");
        assert_ne!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok"]), &bad_tmp), 0);
        assert_eq!(read_json_file(&bad_tmp)["plan_approved"], json!(false));
        let _ = fs::remove_dir_all(&bad_tmp);

        // 3. Empty legacy plan keeps pre_approved_ops keys omitted; --no-preapprove still records fields
        let emp_tmp = setup_full_plan_dir("empty_ops", "2026-11-15-0902-empty-ops", "# Plan\n\n## Tasks\n- [ ] **T1** Work\n");
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok"]), &emp_tmp), 0);
        let st_emp = read_json_file(&emp_tmp);
        assert!(st_emp["plan_descriptor"].get("pre_approved_ops").is_none());
        assert!(st_emp["plan_descriptor"].get("ops_section_sha256").is_none());
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "again"]), &emp_tmp), 0);
        assert_eq!(read_json_file(&emp_tmp)["plan_descriptor"]["version"], json!(1));
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "no-pre", "--no-preapprove"]), &emp_tmp), 0);
        let st_np = read_json_file(&emp_tmp);
        assert_eq!(st_np["plan_descriptor"]["version"], json!(2));
        assert_eq!(st_np["plan_descriptor"]["pre_approved_ops"], json!([]));
        assert_eq!(st_np["plan_descriptor"]["ops_section_sha256"], Value::Null);
        let _ = fs::remove_dir_all(&emp_tmp);
    }

    #[test]
    fn test_p02_p03_p15_auto_mode_now_offset_and_direct_gates() {
        assert_eq!(civil_to_unix_secs(1970, 1, 1, 0, 0, 0), 0);
        let iso = now_iso_offset();
        assert_eq!(iso.len(), 25);
        assert!(matches!(iso.as_bytes()[19], b'+' | b'-'));

        assert_eq!(read_plan_declared_mode("# Plan\nMode thực thi: subagent — parallel"), Some("subagent")); // i18n-allow
        assert_eq!(read_plan_declared_mode("# Plan\nExecution mode: inline implement"), Some("main"));
        assert_eq!(read_plan_declared_mode("# Plan\nMode thực thi: <main|subagent> — tbd"), None); // i18n-allow

        let slug = "2026-12-08-2150-rust-gate";
        let tmp = setup_full_plan_dir(
            "auto_mode_direct",
            slug,
            "# Plan\nMode thực thi: subagent — 2 workers\n\n## Phân bổ Model & Effort\n- implement: m\n- qc: m\n- report: m\n\n## P1\n- [ ] **T1** (e5m) Work — Test: `cargo test`\n  - Req: §1 · Ngoài phạm vi: keep\n  - Chạm: `a.rs`\n  - Neo & Công cụ: `Edit` on `a.rs`\n  - Trước → Sau: a → b\n  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok\n  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert ok`\n", // i18n-allow
        );
        assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "ok"]), &tmp), 0);
        let st = read_json_file(&tmp);
        assert_eq!(st["phase"], json!("implement"));
        assert_eq!(st["implement_mode"], json!("subagent"));
        let md = fs::read_to_string(tmp.join("docs").join("tdq").join("STATE.md")).unwrap();
        assert!(md.contains("schema 6") && md.contains("tdq state") && md.contains("tdq_state.py"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_init_defaults_to_analyze_and_supports_phase_idle() {
        let tmp = std::env::temp_dir().join(format!("tdq_state_init_ph_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1700-init-ph", "full"]), &tmp), 0);
        let st = read_json_file(&tmp);
        assert_eq!(st["phase"], json!("analyze"));
        assert_eq!(st["phase_history"].as_array().unwrap()[0]["phase"], json!("analyze"));
        assert!(is_unfinished_state(&st));

        assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1701-init-idle", "full", "--phase", "idle"]), &tmp), 0);
        let st2 = read_json_file(&tmp);
        assert_eq!(st2["phase"], json!("idle"));
        assert_eq!(st2["phase_history"].as_array().unwrap()[0]["phase"], json!("idle"));
        assert_ne!(run_state_cmd(&s_args(&["init", "2026-12-13-1702-bad-ph", "full", "--phase", "spec"]), &tmp), 0);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_set_brief_file_disk_check_and_phase_spec_r21_gate() {
        let slug = "2026-12-13-1710-gate-full";
        let tmp = std::env::temp_dir().join(format!("tdq_state_r21_full_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq/.tdq-runtime")).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", slug, "full"]), &tmp), 0);

        // Missing brief file on disk blocked for >= R21_MOC
        let brief_rel = format!("docs/tdq/brief/{}.md", slug);
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 1);

        // Old-Brief replay from another slug is blocked even if file exists
        let old_brief = "docs/tdq/brief/2026-11-01-0900-old-valid.md";
        fs::write(tmp.join(old_brief), "# Old Brief\n").unwrap();
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", old_brief)]), &tmp), 1);

        // Shallow stub passes set brief_file (exists) but fails set phase=spec (R21)
        fs::write(tmp.join(&brief_rel), "# Brief\n## Nguyên văn\nShort.\n").unwrap(); // i18n-allow
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 0);
        assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 1);

        // Valid R21 brief with 0 chat turns blocked until turn-meta has analyze_chat_turns >= 1
        let valid_brief = concat!(
            "# Brief\n## Nguyên văn\nUpgrade plain chat interview gate.\n", // i18n-allow
            "### Phạm vi đã chốt\n- Block ask_question UI globally via Rust PreToolUse hook.\n", // i18n-allow
            "### Giả định & Bẫy\n- Risk one: legacy slugs before R21_MOC must not fail.\n", // i18n-allow
            "## Hỏi đáp\n- Q1: Disable popup globally? -> Yes, hard deny with env override.\n" // i18n-allow
        );
        fs::write(tmp.join(&brief_rel), valid_brief).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 1);

        // Seed analyze_chat_turns=1 in turn-meta -> set phase=spec succeeds
        fs::write(
            tmp.join("docs/tdq/.tdq-runtime/turn-meta-s1.json"),
            format!(r#"{{"analyze_request_slug":"{}","analyze_chat_turns":1,"analyze_chat_wait_sec":12.5}}"#, slug),
        ).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 0);
        assert_eq!(read_json_file(&tmp)["phase"], json!("spec"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_approve_quick_r21_gate_and_verified_exemption() {
        let slug = "2026-12-13-1720-gate-quick";
        let tmp = std::env::temp_dir().join(format!("tdq_state_r21_quick_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
        fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", slug, "quick"]), &tmp), 0);
        let quick_plan = "# Quick\n\n## Phân bổ Model & Effort\n- implement: m\n- qc: m\n- report: m\n\n## P1\n- [ ] **T1** (e5m) Work — Test: `cargo test`\n  - Req: §1 · Ngoài phạm vi: keep\n  - Chạm: `a.rs`\n  - Neo & Công cụ: `Edit` on `a.rs`\n  - Trước → Sau: a → b\n  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok\n  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert ok`\n"; // i18n-allow
        fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), quick_plan).unwrap();

        // Missing brief_file blocked
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &tmp), 1);

        // Valid verified exemption brief with >= 2 risks
        let brief_rel = format!("docs/tdq/brief/{}.md", slug);
        let skip_brief = concat!(
            "# Brief\n<!-- interview-skip: prd — User pasted complete 500-line specification with zero unknowns -->\n",
            "## Nguyên văn\nImplement documented PRD endpoints directly.\n", // i18n-allow
            "### Phạm vi đã chốt\n- Deliver exact API contract from user PRD.\n", // i18n-allow
            "### Giả định & Bẫy\n", // i18n-allow
            "- Risk 1: external webhook latency may exceed timeout budget.\n",
            "- Risk 2: schema migration requires backward compatible nullable column.\n"
        );
        fs::write(tmp.join(&brief_rel), skip_brief).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 0);

        // Without --no-ask-reason or with mismatched reason -> blocked (exit 1)
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &tmp), 1);
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "followup"]), &tmp), 1);
        // Invalid reason value -> syntax error (exit 2)
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "bogus"]), &tmp), 2);
        // Matching --no-ask-reason prd -> passes (exit 0)
        assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "prd"]), &tmp), 0);
        assert_eq!(read_json_file(&tmp)["quick_approved"], json!(true));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_render_next_includes_runtime_domain_probes_in_analyze() {
        let tmp = std::env::temp_dir().join(format!("tdq_state_probes_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("docs/tdq/.tdq-runtime")).unwrap();
        assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1730-probes", "full"]), &tmp), 0);
        fs::write(
            tmp.join("docs/tdq/.tdq-runtime/domain-probes.json"),
            r#"{"domain_id":"code-build","probes":["Check blast radius","Confirm rollback plan"]}"#,
        ).unwrap();
        let st = read_json_file(&tmp);
        let out = render_next_output(&tmp, &tmp, &st, false);
        assert!(out.contains("Active domain probes: Check blast radius; Confirm rollback plan"));
        let _ = fs::remove_dir_all(&tmp);
    }
}
