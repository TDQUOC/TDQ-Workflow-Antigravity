use crate::cli::DELEGATE_EXIT;
use crate::lock::{acquire_sidecar_lock, atomic_write_file};
use regex::Regex;
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use super::render::{abs_clean_path, lenh_cho_project};
use super::time_utils::{now_iso_offset, parse_iso_epoch_tz_aware};

pub(super) const EXIT_SYNTAX: i32 = 2;
pub(super) const BY_MAX: usize = 200;
pub(super) const ARCHIFY_MOC: &str = "2026-11-09-0143";
pub(super) const OPT_V242_MOC: &str = "2026-12-08-2113";
pub(super) const R21_MOC: &str = crate::cli::doc_lint_cmd::R21_MOC;
pub(super) const SLUG_FORMULA: &str = "YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>";

pub(super) const LOI_SO_DO_DA_GO: &str = "The diagram phase was removed from the workflow on 2026-09-01 — there is no diagram to register or approve any more; go straight from spec to plan.";

pub(super) const USAGE: &str = concat!(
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
    "reset-breaker [--json] | record-p0-failure [--error \"<msg>\"] [--json] | ",
    "reopen-spec --by \"<reason>\" [--json] | ",
    "reset | phases-doc | modes [--json]"
);

pub(super) struct PhaseRow {
    pub(super) entry: &'static str,
    pub(super) action: &'static str,
    pub(super) cmd: &'static str,
    pub(super) checklist: &'static [&'static str],
    pub(super) done_when: &'static str,
    pub(super) forbidden: &'static str,
}

pub(super) const PHASE_ORDER: &[&str] = &[
    "no_state", "analyze", "spec", "plan", "mode", "implement", "qc", "report", "idle",
    "quick_analyze", "quick",
];

pub(super) const ROW_NO_STATE: PhaseRow = PhaseRow {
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

pub(super) const ROW_ANALYZE: PhaseRow = PhaseRow {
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

pub(super) const ROW_SPEC: PhaseRow = PhaseRow {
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

pub(super) const ROW_PLAN: PhaseRow = PhaseRow {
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

pub(super) const ROW_MODE: PhaseRow = PhaseRow {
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

pub(super) const ROW_IMPLEMENT: PhaseRow = PhaseRow {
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

pub(super) const ROW_QC: PhaseRow = PhaseRow {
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

pub(super) const ROW_REPORT: PhaseRow = PhaseRow {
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

pub(super) const ROW_IDLE: PhaseRow = PhaseRow {
    entry: "Finished, or no request opened yet",
    action: "Wait for a new request from the user",
    cmd: "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",
    checklist: &["A new request arrives → summarise it, ask for the lane, run the init command above"],
    done_when: "A new request is open",
    forbidden: "Overwriting an unfinished request without asking the user",
};

pub(super) const ROW_QUICK_ANALYZE: PhaseRow = PhaseRow {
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

pub(super) const ROW_QUICK: PhaseRow = PhaseRow {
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

pub(super) const ROW_IMPL_SUBAGENT: PhaseRow = PhaseRow {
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

pub(super) const ROW_IMPL_CODEX: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_ANALYZE: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_SPEC: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_PLAN: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_IMPLEMENT: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_QC: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_QUICK_ANALYZE: PhaseRow = PhaseRow {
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

pub(super) const ROW_INV_QUICK: PhaseRow = PhaseRow {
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


pub(super) fn log_enabled() -> bool {
    std::env::var("TDQ_LOG").as_deref() != Ok("0")
}

pub(super) fn warn_log(msg: &str) {
    if log_enabled() {
        eprintln!("[{}] ⚠️ {}", now_iso_offset(), msg);
    }
}

pub(super) fn info_log(msg: &str) {
    if log_enabled() {
        eprintln!("[{}] ℹ️ {}", now_iso_offset(), msg);
    }
}

pub(super) fn state_iso_log(msg: &str) {
    if log_enabled() {
        let ts = now_iso_offset();
        let ts = ts.strip_suffix('Z').unwrap_or(&ts);
        eprintln!("[{}] tdq_state: {}", ts, msg);
    }
}

pub(super) fn fail_syntax(msg: &str) -> i32 {
    eprintln!("{}", msg);
    eprintln!("{}", USAGE);
    EXIT_SYNTAX
}


pub(super) fn refuse_gate(msg: &str) -> i32 {
    eprintln!("{}", msg);
    warn_log(msg);
    1
}


pub(super) fn default_p0_runtime() -> Value {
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

pub(super) fn opt_trimmed_str(val: Option<&Value>) -> Option<String> {
    val.and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
}

pub(super) fn normalize_secondary_lenses(val: Option<&Value>) -> Vec<Value> {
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
        }
    }
    seen.into_iter().map(Value::String).collect()
}

pub(super) fn embedded_domain_jsons() -> [&'static str; 12] {
    [
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/ai-ml.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/code-build.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/cto.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/data-analytics.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/deep-research.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/designer.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/devops.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/finance-quant.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/hardware-iot.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/ops-checklist.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/pm-ba-content.json"),
        include_str!("../../../../../../plugins/tdq-workflow-agy/scripts/defaults/domains/security.json"),
    ]
}

pub(super) fn overlay_domain_dir(dir: &Path, packs: &mut BTreeMap<String, Value>, skip_legacy: bool) {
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

pub(super) fn load_domain_packs_rs(root: &Path) -> BTreeMap<String, Value> {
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

pub(super) fn resolve_domain_alias_rs(packs: &BTreeMap<String, Value>, raw: &str) -> String {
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

pub(super) fn pack_requires_escalation(pack: &Value) -> bool {
    let def_kind = pack
        .get("default_work_kind")
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_ascii_lowercase())
        .unwrap_or_default();
    pack.get("escalate_on_code_edit").and_then(|v| v.as_bool()) == Some(true)
        || def_kind == "investigate"
}

pub(super) fn domain_requires_escalation(root: &Path, state: &Value) -> bool {
    let Some(dom) = opt_trimmed_str(state.get("domain_id")) else { return false };
    let packs = load_domain_packs_rs(root);
    let canon = resolve_domain_alias_rs(&packs, &dom);
    packs.get(&canon).is_some_and(pack_requires_escalation)
}

pub(super) fn compute_hat_rs(root: &Path, state: &Value) -> &'static str {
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

pub(super) fn two_hat_banner_rs(root: &Path, state: &Value) -> String {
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

pub(super) fn append_persona_history_rs(state: &mut Value, persona: &str, source: &str, at_ts: Option<&str>) {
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

pub(super) fn resolve_memory_home_rs() -> Option<PathBuf> {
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

pub(super) fn read_memory_digest_cfg(root: &Path) -> (bool, usize) {
    let cfg = crate::cli::memory_cmd::load_memory_config(root);
    (cfg.enabled, cfg.digest_max_chars)
}


pub(super) fn score_memory_entry_rs(entry: &Map<String, Value>, now_epoch: f64) -> f64 {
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

pub(super) struct RankedMemItem {
    pub(super) scope_rank: u8,
    pub(super) exact_dom: u8,
    pub(super) score: f64,
    pub(super) key: String,
    pub(super) summary: String,
}

pub(super) fn collect_scope_memory_items(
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

pub(super) fn memory_digest_for_state(root: &Path, state: &Value) -> Option<String> {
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

pub(super) fn format_digest_items(items: &[RankedMemItem], max_chars: usize) -> Option<String> {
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

pub(super) fn default_state_value() -> Value {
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

pub(super) fn merge_section_defaults(raw: Option<&Value>, defaults: &Value) -> Value {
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

pub(super) fn normalize_lens_fields_obj(state: &mut Map<String, Value>) {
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

pub(super) fn normalize_loaded_state(obj: Map<String, Value>) -> Value {
    let mut state = default_state_value().as_object().cloned().unwrap_or_default();
    for (k, v) in obj {
        state.insert(k, v);
    }
    state.insert("schema_version".to_string(), json!(6));
    if let Some(w_val) = state.get("scope_audit_warnings_count").cloned() {
        match w_val.as_u64() {
            Some(n) => { state.insert("scope_audit_warnings_count".to_string(), json!(n)); }
            None => { state.remove("scope_audit_warnings_count"); }
        }
    }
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

pub(super) fn load_state_v6_checked(cwd: &Path) -> Result<Option<Value>, i32> {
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

pub(super) fn read_state_v6(workspace_root: &Path) -> Option<Value> {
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

pub(super) fn normalize_work_kind_val(raw: Option<&Value>, warn: bool) -> &'static str {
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

pub(super) fn effective_work_kind(state: &Value, warn: bool) -> &'static str {
    match state.get("work_kind") {
        None | Some(Value::Null) => "build",
        Some(v) => normalize_work_kind_val(Some(v), warn),
    }
}

pub(super) fn effective_lane(state: &Value, warn: bool) -> Option<&'static str> {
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

pub(super) fn effective_phase(state: &Value, warn: bool) -> &'static str {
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

pub(super) fn effective_mode(state: &Value, warn: bool) -> Option<&'static str> {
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

pub(super) fn normalize_muc_gat(raw: Option<&Value>) -> &'static str {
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

pub(super) fn normalize_doc_lang(raw: &str) -> Option<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^[a-z]{2,3}(-[a-z]{2,8})*$").unwrap());
    let ma = raw.trim().to_ascii_lowercase();
    re.is_match(&ma).then_some(ma)
}

pub(super) fn normalize_lane_input(raw: &str) -> Option<&'static str> {
    match raw.trim().to_lowercase().as_str() {
        "quick" | "nhanh" | "express" => Some("quick"),
        "full" | "deep" | "chuyen-sau" | "chuyensau" | "chuyên sâu" | "chuyen sau" | "chuyên-sâu" => {
            Some("full")
        }
        _ => None,
    }
}

pub(super) fn normalize_mode_input(raw: &str) -> Option<&'static str> {
    let clean: String = raw.split_whitespace().collect::<Vec<_>>().join(" ").to_ascii_lowercase();
    match clean.as_str() {
        "main" | "inline" | "inline implement" | "inline-implement" => Some("main"),
        "subagent" | "sub-agent" | "sub agent" | "sub-agent implement" | "sub agent implement"
        | "subagent implement" | "sub-agent-implement" => Some("subagent"),
        "codex" | "codex implement" | "codex-implement" => Some("codex"),
        _ => None,
    }
}

pub(super) fn active_req_str(state: &Value) -> Option<&str> {
    state.get("active_request").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
}

pub(super) fn phase_key(state: &Value) -> &'static str {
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

pub(super) fn phase_row_by_key(key: &str) -> &'static PhaseRow {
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

pub(super) fn phase_row(state: &Value) -> &'static PhaseRow {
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

pub(super) fn ghi_moc_phase(state: &mut Value, phase: &str, at: Option<&str>) -> bool {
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

pub(super) fn format_doc_status(state: &Value, file_key: &str, app_key: &str) -> String {
    match state.get(file_key).and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
        Some(f) => {
            let ok = state.get(app_key).and_then(|v| v.as_bool()) == Some(true);
            format!("{} — {}", f, if ok { "✔ approved" } else { "⏳ awaiting approval" })
        }
        None => "(none)".to_string(),
    }
}

pub(super) fn render_state_md(cwd: &Path, default_root: &Path, state: &Value) -> String {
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

pub(super) fn save_state(cwd: &Path, default_root: &Path, state: &mut Value) -> Result<(), i32> {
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


pub(super) const WRITABLE_VIA_SET: &[&str] = &[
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

pub(super) fn all_pending_deviations(state: &Value) -> Vec<&Value> {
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

pub(super) fn pending_deviations(state: &Value) -> Vec<&Value> {
    if !matches!(phase_key(state), "qc" | "report") {
        return Vec::new();
    }
    all_pending_deviations(state)
}

