#!/usr/bin/env python3
"""Phase tables, tick/QC state readers, and markdown/CLI renderers for TDQ state."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tdq_state_io import (
    DEFAULT_DOC_LANG,
    MODE_LABELS,
    _EXCLUDE,
    _facade_attr,
    _git,
    _opt_trimmed_str,
    default_state,
    effective_lane,
    effective_mode,
    effective_phase,
    load,
    muc_gat_hieu_luc,
    muc_qc_hieu_luc,
    now_iso,
    repo_status_digest,
    repo_status_paths,
    resolve_project_dir,
    resolve_runtime_read_path,
    sha256_file,
    today_log_rel,
    work_kind_hieu_luc,
)

PHASE_TABLE = {
    "no_state": {
        "entry": "No TDQ request is open",
        "action": "Ask the user to pick a lane, then open a new request",
        "cmd": "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",  # i18n-allow
        "checklist": [
            "Summarise the user's request in 3-5 lines",
            "Ask the user to pick a mode: express (a small, clear job) or "
            "deep (Analysis→Spec→Plan→Implement→QC→Report)",
            "Run the init command above with a slug shaped YYYY-MM-DD-HHMM-<kebab, <=5 words, no accents>",
            "Write the request verbatim into docs/tdq/brief/<slug>.md under the first section",
        ],
        "done_when": "state.json has active_request and lane",
        "forbidden": "Editing code before a request is open",
    },
    "analyze": {
        "entry": "A request is open, deep mode",
        "action": "Read the code, research, interview the user in plain chat (Pure Visual Markdown Tables + Grounded Recommendation) until nothing is vague",
        "cmd": "python3 scripts/tdq_state.py set phase=spec",
        "checklist": [
            "Read skills/tdq-deep/references/interview.md and product-discovery.md; route domain probes (`tdq domains route`) into .tdq-runtime/domain-probes.json",
            "Recon (B0/B1/B2): read related code via LSP/Grep/Graphify and write findings into docs/tdq/research/<slug>.md",
            "B3 Mirror + Plain-Chat Discovery: present scope & current-state summary, ask <=4 substantive questions via Pure Visual Markdown Tables + Grounded Recommendation (Pro/Risk/Example; 0 Meta Qs; never call ask_question)",
            "Record settled answers, rejected options, and >=2 pre-mortem risks into docs/tdq/brief/<slug>.md (must pass R21)",
            "No question left that changes the outcome (or Verified Exemption `--no-ask-reason prd|deterministic|followup`) → run the command above",
        ],
        "done_when": "Brief passes R21 and analyze_chat_turns >= 1 (or Verified Exemption matches brief)",
        "forbidden": "Writing the spec while anything is still vague; calling ask_question UI; skipping Brief R21",
    },
    "spec": {
        "entry": "Analysis is finished",
        "action": "Write the spec (with its roadmap section), register spec_file, run PRE-SPEC-UX-AUDIT if UI/flow, present the summary and STOP for the user's approval",
        "cmd": "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write docs/tdq/spec/<slug>.md (scope in/out, outputs, roadmap, QC + DoD)",
            "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
            "Run PRE-SPEC-UX-AUDIT (`tdq-reviewer`) before presenting summary and record status in §1b",
            "Present a spec summary in chat",
            "Print the approval invite line, then STOP",
            "The user approves → run the approve command above RIGHT AWAY, then write the "
            "plan in the SAME turn (never make the user send another message)",
        ],
        "done_when": "spec_approved = true",
        "forbidden": "Inferring that the user approved; making the user send one more turn before the plan is written",
    },
    "plan": {
        "entry": "spec_approved = true",
        "action": "Write the plan with a PROPOSED mode, register plan_file, present it and STOP for approval",
        "cmd": "python3 scripts/tdq_state.py approve plan --by \"<verbatim>\"",
        "checklist": [
            "PROPOSE the run mode inside the plan itself (main|subagent) + the reason",
            "Write docs/tdq/plan/<slug>.md: one task = one job + one test, with a [ ] checkbox",
            "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
            "Present the plan summary, invite the user to approve, then STOP",
            "The user approves → run the approve command above RIGHT AWAY (add --mode if the "
            "user overrode the plan's proposed mode), then build in the SAME turn",
        ],
        "done_when": "plan_approved = true",
        "forbidden": "Editing code before the plan is approved; withholding the approval record until the user names a mode",
    },
    "mode": {
        "entry": "plan_approved = true but implement_mode is not settled",
        "action": "List the modes `modes --json` reports as offerable, ask the user to choose, "
                  "STOP for the answer",
        "cmd": "python3 scripts/tdq_state.py approve plan --mode <"
               + "|".join(("main", "subagent", "codex")) + "> --by \"<verbatim>\"",
        "checklist": [
            "Ask the machine which modes exist: python3 scripts/tdq_state.py modes --json — offer "
            "exactly the rows with chon_duoc true, and print the ly_do of a row that is not",
            "Present the mode block per the user-facing block rules, one line of meaning per mode: "
            "inline implement = I do it sequentially right here; "
            "sub-agent implement = several agents run in parallel; "
            "codex implement = I write the red test, Codex makes it green inside the declared zone",
            "Present 1-3 lines of reasoning for the proposal, grounded IN THE PLAN itself: task "
            "count, tasks chained by dependency, how many files several tasks touch at once, "
            "whether an (mcp) label is present; plus one sentence on why not the other option. "
            "NEVER settle it for the user",
            "STOP and wait for the user to choose",
            "The user chooses → run the approve command above RIGHT AWAY, then build in the SAME turn",
        ],
        "done_when": "implement_mode is not null",
        "forbidden": "Editing code before the mode is settled; choosing the mode for the user",
    },
    "implement": {
        "entry": "plan_approved = true and implement_mode is settled",
        "action": "Do the whole plan in one turn, mark [~] when a task starts, red→green, flip to [x] as soon as it passes",
        "cmd": "python3 scripts/tdq_state.py set phase=qc",
        "checklist": [
            "Do the tasks in the order the plan gives",
            "Each task: mark [~] → write the test (red) → code → test green → flip to [x] in the plan RIGHT AWAY",
            "Never stop midway to ask 'shall I continue?'",
            "All tasks done → run the command above",
        ],
        "done_when": "Every task in the plan is ticked [x]",
        "forbidden": "Stopping midway; batching the ticks at the end of the turn; leaving several tasks marked [~]. Enforced, not merely advised: the Stop hook blocks the end of the turn with [TDQ:UNFINISHED] while a task is still open, and the only legal way out is `tdq_state.py pause --loai <kind> --ly-do \"<why>\"` (kinds: mat-truy-cap · pha-huy · dau-vao-user · tran-qc), whose reason is shown to the user; an unreachable spec threshold → `lech add`, not a pause",
    },
    "qc": {
        "entry": "Implementation is finished",
        "action": "Run the spec's Definition of Done, record the results, fix what fails",
        "cmd": "python3 scripts/tdq_state.py set phase=report",
        "checklist": [
            "Run every QC item of the spec, write the evidence into docs/tdq/qc/<slug>.md",
            "FAIL → add a fix task to the plan (no re-approval needed) and carry on",
            "Repeat until every item PASSes",
            "Missed a threshold but recorded `lech add` → write it 'PASS (lệch, chờ duyệt)', not FAIL",  # i18n-allow: canonical QC label
        ],
        "done_when": "Every QC item of the spec PASSes, with evidence",
        "forbidden": "Ignoring a failing test; reporting PASS without running it",
    },
    "report": {
        "entry": "QC has PASSed",
        "action": "Write docs/tdq/reports/<slug>.html + Markdown: before/after state & flow, what was tested & actual test results; ask about commit",
        "cmd": "python3 scripts/tdq_state.py set phase=idle",
        "checklist": [
            "Write docs/tdq/reports/<slug>.md and docs/tdq/reports/<slug>.html briefly (plain, visual & complete): before/after state & flow, what was done, what was tested & actual test results, the QC result, and what is still limited",
            "Render Archify report HTML after all Markdown edits and verify manifest status is current (gate idle blocks on missing/stale manifest)",
            "Append to the working log docs/workinglog/<today>.md",
            "Spec deviations still waiting (`tdq_state.py lech list`): ask the user to approve or reject "
            "each one; rejected → add a fix task to the plan and `set phase=implement`",
            "Ask the user: commit or not?",
        ],
        "done_when": "The report is written and the user has been asked about committing",
        "forbidden": "Committing or pushing before the user asks for it",
    },
    "idle": {
        "entry": "Finished, or no request opened yet",
        "action": "Wait for a new request from the user",
        "cmd": "python3 scripts/tdq_state.py init <YYYY-MM-DD-HHMM-slug> <nhanh|chuyen-sau> [--lang <code>]",  # i18n-allow
        "checklist": [
            "A new request arrives → summarise it, ask for the lane, run the init command above",
        ],
        "done_when": "A new request is open",
        "forbidden": "Overwriting an unfinished request without asking the user",
    },
    "quick_analyze": {
        "entry": "lane = quick and phase = analyze, before the express approval",
        "action": "Recon code, run a focused plain-chat discovery check (upgrade to full if >=2 substantive gaps), write Brief (R21), then present mini spec/plan",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "B1 read the code — ALWAYS, never skipped (LSP -> Grep -> Graphify); run B0/B2 only when precedent or external unknown requires it",
            "Check substantive ambiguities via domain probes (.tdq-runtime/domain-probes.json): >=2 substantive gaps -> upgrade lane=full; 1 gap -> ask in plain chat (Pure Visual Markdown Tables + Grounded Recommendation, never ask_question)",
            "Write settled decisions, Q&A (or Verified Exemption `<!-- interview-skip: ... -->` + >=2 risks), and skipped B0/B2 reasons into docs/tdq/brief/<slug>.md (must pass R21)",
            "Draft the concise mini spec/plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65), present in plain chat, and STOP for user approval",
        ],
        "done_when": "Brief passes R21 with analyze_chat_turns >= 1 (or Verified Exemption) and mini spec/plan is ready for approval",
        "forbidden": "Skipping B1; calling ask_question UI; skipping Brief R21; approving quick with 0 chat turns and no Verified Exemption",
    },
    "quick": {
        "entry": "lane = quick",
        "action": "Analyse → a mini spec/plan merged into one file → ask the QC level → wait for approval → write the working log FIRST → implement → QC at that level → a fix round if it FAILs",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Analyse: read the related code; an unknown outside the repo (a library, an API, a "
            "version) → web search through tavily-primary before writing anything",
            "Interview while a question can still CHANGE the outcome via Pure Visual Markdown Tables "
            "+ Grounded Recommendation — per interview.md",
            "Write the mini spec/plan MERGED into docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65: "
            "scope in/out, tasks with tests, DoD) then present a summary in chat, "
            "with one line naming the capabilities that will be used",
            "Ask the QC level in the SAME block as the approval invite (lite|full|ultra, "
            "default full), record it with `set muc_qc=<level>`, then STOP",
            "The user approves → run the approve command above",
            "Append the plan summary to docs/workinglog/<today>.md BEFORE editing any code",
            "Implement task by task: mark [~] on the task BEFORE editing code "
            "(the edit_gate hook BLOCKS when the plan has no [~]), red→green, "
            "flip to [x] AS SOON AS that task's test is green — never batch the ticks",
            "QC at the level in `muc_qc` (lite|full|ultra): one command per DoD line, plus an item running each "
            "task's test. Record concrete verification evidence in docs/tdq/qc/<slug>.md.",
            "QC FAIL or a bug spotted → fix it. "
            "Add tasks to the plan's 'QC round N — fixes' section, fix red→green. "
            "Re-run the FAILed items plus any item the fix could have broken. "
            "Three rounds maximum; over the cap STOP, tell the user, propose switching to deep mode",
            "QC passes → run `python3 scripts/tdq_state.py set phase=report`; write the shared visual report before closing to idle",
        ],
        "done_when": "quick_approved = true, the log is written, docs/tdq/qc/<slug>.md exists, no red test is left, phase is report",
        "forbidden": "Implementing before the working log is written; batching the ticks at the end of the turn or leaving several tasks marked [~]; entering report with a red test or a known bug; entering report after the 3-round fix cap without telling the user",
    },
}

IMPLEMENT_SUBAGENT_ROW = {
    "entry": "plan_approved = true and implement_mode = subagent",
    "action": "Assign the WHOLE plan first (step 0), then pipeline ready tasks up to cap "
              "(default 6 via team.max_parallel_branches) to sub-agents, merging finished branches "
              "and backfilling free slots immediately — the leader only does what cannot be split",
    "cmd": "python3 scripts/tdq_state.py set phase=qc",
    "checklist": [
        "Step 0: python3 scripts/tdq_team.py assign — read the whole plan, write the map "
        "docs/tdq/team/<slug>.json (per task: dispatched / kept + reason + file zone + wave)",
        "python3 scripts/tdq_team.py audit — a map breaking the rules exits non-zero, fix it and re-run",
        "python3 scripts/tdq_team.py wave — fill up to cap slots via `open <task-id>` (`--reuse` optional), "
        "mark [>] on EVERY dispatched task (many [>] is valid, [~] still only one)",
        "Sub-agent done → `check <branch>` (writes check-cache) → `merge <branch>` (`--reuse` optional) → flip [>] to [x] RIGHT AWAY",
        "Backfill free slots via `wave`; keep reusable Swarm workers `waiting` across waves until landed; run `sweep --clean` before `phase=qc`",
    ],
    "done_when": "Every task in the plan is ticked [x] and no leftover worktree remains",
    "forbidden": "Doing a task the map marked as dispatched yourself on main; merging before `check` passes; "
                 "leaving several tasks marked [~]",
}

IMPLEMENT_CODEX_ROW = {
    "entry": "plan_approved = true and implement_mode = codex",
    "action": "The leader splits every task in two: the leader writes the failing test, "
              "Codex makes it pass inside the declared file zone, the leader reruns it "
              "and audits the zone — the leader never hands over the test file",
    "cmd": "python3 scripts/tdq_state.py set phase=qc",
    "checklist": [
        "Verify external Codex CLI availability — unavailable means STOP and "
        "tell the user, never silently fall back to another mode",
        "Per task: write the failing test first and run it to SEE it red",
        "Run the task inside the declared file zone and locked test zone",
        "Rerun the test and audit `git diff --name-only` against the declared file zone; "
        "a file outside the zone moved means roll back and redo the task",
        "Flip to [x] in the plan RIGHT AWAY once the test is green and the audit passes",
    ],
    "done_when": "every task in the plan is [x], every zone audit passed, and cleanup has run",
    "forbidden": "Handing the test file to Codex; letting Codex run outside the file zone; "
                 "falling back to another mode when Codex is unreachable; auditing the zone "
                 "against HEAD instead of that task's own mark",
}

MODE_ROWS = {
    "main": None,
    "subagent": IMPLEMENT_SUBAGENT_ROW,
    "codex": IMPLEMENT_CODEX_ROW,
}

INVESTIGATE_PHASE_ROWS = {
    "analyze": {
        "entry": "An investigation request is open, deep mode",
        "action": "Scope target areas, form hypotheses, ask only if ambiguous",
        "cmd": "python3 scripts/tdq_state.py set phase=spec",
        "checklist": [
            "Skim target entrypoints and list 2-4 hypotheses in docs/tdq/brief/<slug>.md (defer deep dives to implement)",
            "Run scope round only if target boundaries or decision criteria are ambiguous",
            "Ask detail questions only when an answer changes the investigation outcome",
            "No ambiguity left -> run set phase=spec (skip Archify preview)",
        ],
        "done_when": "Scoping hypotheses settled, no ambiguous question left",
        "forbidden": "Running deep evidence gathering in analyze or rendering Archify preview for investigate",
    },
    "spec": {
        "entry": "Scoping finished (investigate, deep mode)",
        "action": "Write investigation spec (Work kind: investigate, skip 2b & Archify preview), STOP for approval",
        "cmd": "python3 scripts/tdq_state.py approve spec --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write docs/tdq/spec/<slug>.md with header Work kind: investigate (section 2b optional, skip Archify preview)",
            "Define investigation questions, source tiers, and QC-I1..I4 DoD",
            "Run: python3 scripts/tdq_state.py set spec_file=docs/tdq/spec/<slug>.md",
            "Present a concise summary (<=35 lines) and STOP for user approval",
        ],
        "done_when": "spec_approved = true",
        "forbidden": "Inventing fake module boundaries in section 2b or rendering Archify preview before approval",
    },
    "plan": {
        "entry": "spec_approved = true (investigate)",
        "action": "Write investigation plan (Tier 0 SAS or no_worktree shards, ask main|subagent), STOP",
        "cmd": "python3 scripts/tdq_state.py approve plan --mode <main|subagent> --by \"<verbatim>\"",
        "checklist": [
            "Apply Tier 0 Zero-Fanout SAS (<=1 branch or <4 files -> main); else fan out <=4 no_worktree shards",
            "Assign shard paths docs/tdq/artifacts/<slug>/<task>.md and diagnostic scripts in docs/tdq/bench/<slug>/",
            "Run: python3 scripts/tdq_state.py set plan_file=docs/tdq/plan/<slug>.md",
            "Present plan summary asking 1a Subagent | 1b Main (no codex), then STOP",
        ],
        "done_when": "plan_approved = true",
        "forbidden": "Creating git worktrees for artifact-only shards or proposing codex mode",
    },
    "implement": {
        "entry": "plan_approved = true (investigate)",
        "action": "Investigate via Shard+Merge, checkpoint on Weighted Burden, draft report",
        "cmd": "python3 scripts/tdq_state.py set phase=qc",
        "checklist": [
            "Workers write shard logs docs/tdq/artifacts/<slug>/<task>.md and .ev.jsonl (no worktree needed)",
            "Record evidence via --claim-file/--excerpt-file and merge at barrier: python3 scripts/tdq_team.py evidence merge",
            "Flush findings whenever Weighted Burden [TDQ:DOC] triggers so /compact never drops context",
            "Draft converged findings straight into docs/tdq/reports/<slug>.md; run escalate-to-build --by if product code edits are required",
            "All tasks [x] -> run set phase=qc",
        ],
        "done_when": "All tasks [x], evidence merged, report draft ready",
        "forbidden": "Editing product files without escalate-to-build --by, or writing evidence.jsonl directly from workers",
    },
    "qc": {
        "entry": "Investigation findings and draft report are ready",
        "action": "Run QC-I1..I4 evidence audit and verify zero edits outside docs/tdq/",
        "cmd": "python3 scripts/tdq_state.py set phase=report",
        "checklist": [
            "QC-I1: verify 100% [EV-*] tags exist in evidence.jsonl, real path:line citations, zero placeholders",
            "QC-I2/I3: verify claim vs raw/<ev_id>.txt snapshot (never trust cached summaries) plus counterfactual pass",
            "QC-I4: label claims Verified | Single-source | Inferred | Unverified; record audit in docs/tdq/qc/<slug>.md",
            "Failsafe: check git diff --name-only — any modified file outside docs/tdq/ triggers QC-F1 + QC-F4",
        ],
        "done_when": "QC-I1..I4 PASS with disk evidence and clean scope",
        "forbidden": "Running full product test suite when git diff stays inside docs/tdq/, or trusting cached summaries over raw snapshots",
    },
    "quick_analyze": {
        "entry": "lane = quick, work_kind = investigate, phase = analyze",
        "action": "Record 2-3 hypotheses in brief and write mini-plan (<=60L, tol 65L)",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Skim surface entrypoints via LSP/grep and record 2-3 hypotheses in docs/tdq/brief/<slug>.md",
            "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L: hypotheses, sources, QC-I1..I4 DoD)",
            "Proceed directly to approval invite (skip Archify flow preview for investigate)",
        ],
        "done_when": "Hypotheses and mini-plan <=60L (tolerance 65L) ready",
        "forbidden": "Running full deep investigation inside analyze or rendering Archify flow preview",
    },
    "quick": {
        "entry": "lane = quick, work_kind = investigate",
        "action": "Mini-plan (<=60L, tol 65L) -> approve quick -> investigate & draft -> QC-I1..I4",
        "cmd": "python3 scripts/tdq_state.py approve quick --by \"<the user's sentence verbatim>\"",
        "checklist": [
            "Write mini-plan in docs/tdq/plan/<slug>.md (<=60 lines, tolerance 65L), ask QC level, STOP for approval (no Archify flow preview)",
            "After approve quick: append working log, mark [~] -> investigate -> log evidence/raw snapshots -> flip [x]",
            "Draft directly into docs/tdq/reports/<slug>.md, run QC-I1..I4 (failsafe QC-F1..F4 only if git diff touches outside docs/tdq/)",
            "QC passes -> set phase=report, render single final Archify HTML, then set phase=idle",
        ],
        "done_when": "quick_approved, log, QC-I1..I4 PASS, phase=report",
        "forbidden": "Rendering Archify flow preview before approval, or touching product files without escalate-to-build --by",
    },
}

PHASE_ORDER = [
    "no_state", "analyze", "spec", "plan", "mode", "implement",
    "qc", "report", "idle", "quick_analyze", "quick",
]

_TASK_LINE = re.compile(r"^\s*[-*]\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*")
_DOD_HEADING = "## definition of done"
_DOD_LINE = re.compile(r"^\s*[-*]\s*\[( |~|x|>)\]\s+")
_FENCE = re.compile(r"^\s*(```|~~~)")
_QC_ROW = re.compile(r"^\s*\|.*\|\s*(PASS|FAIL|SKIP|TODO|PENDING|N/A)\s*\|\s*$")

_SCRIPT_PATH = re.compile(r"python3 scripts/(\S+\.py)")
GOC_PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LENH_SCRIPT = re.compile(r"python3 scripts/([\w.-]+\.py)")

CODEX_CHECK_REL = os.path.join("scripts", "tdq_codex.py")
CODEX_CHECK_TIMEOUT = 60
TRAN_DUONG_HIEN_THI = 32
LECH_PHASES = ("qc", "report")
LECH_SHOW_MAX = 3
TRON_BO_PHASES = ("implement", "qc")


def kiem_bang_mode(valid_modes: tuple[str, ...], mode_rows: dict[str, Any]) -> bool:
    """Fail at load time when any VALID_MODES entry lacks a MODE_ROWS definition."""
    thieu = [m for m in valid_modes if m not in mode_rows]
    if thieu:
        raise RuntimeError(
            "MODE_ROWS thiếu khai hàng phase `implement` cho mode: "  # i18n-allow
            + ", ".join(thieu)
            + " — mỗi mode trong VALID_MODES phải khai đúng một hàng."  # i18n-allow
        )
    return True


kiem_bang_mode(("main", "subagent", "codex"), MODE_ROWS)


def lech_cho(state: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Pending spec deviations (`trang_thai == 'cho'`) in recording order."""
    return [
        m for m in (state or {}).get("lech_spec") or []
        if isinstance(m, dict) and m.get("trang_thai") == "cho"
    ]


def _plan_path(cwd: str, state: dict[str, Any]) -> str | None:
    """Return absolute path of the active request's plan file, or None."""
    rel = state.get("plan_file")
    if not rel:
        req = state.get("active_request")
        if not req:
            return None
        rel = os.path.join("docs", "tdq", "plan", f"{req}.md")
    return rel if os.path.isabs(rel) else os.path.join(cwd, rel)


def plan_tick_state(cwd: str) -> dict[str, Any]:
    """Checkbox state of the current plan. Never raises."""
    trong: dict[str, Any] = {
        "path": None, "exists": False, "sha": "",
        "has_doing": False, "all_done": False, "total": 0, "doing_count": 0,
        "dispatched_count": 0, "dispatched_ids": [],
    }
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return trong
    path = _plan_path(cwd, state)
    if path is None:
        return trong
    trong["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
        sha = sha256_file(path)
    except OSError:
        return trong
    tong, xong, dang, da_giao = _count_plan_tasks(noi_dung)
    trong.update(
        exists=True, sha=sha, total=tong, doing_count=dang,
        dispatched_count=len(da_giao), dispatched_ids=da_giao,
        has_doing=dang > 0 or bool(da_giao),
        all_done=tong > 0 and xong == tong,
    )
    return trong


def _count_plan_tasks(noi_dung: str) -> tuple[int, int, int, list[str]]:
    tong = xong = dang = 0
    da_giao: list[str] = []
    for line in noi_dung.splitlines():
        m = _TASK_LINE.match(line)
        if not m:
            continue
        tong += 1
        mark = m.group(1)
        if mark == "x":
            xong += 1
        elif mark == "~":
            dang += 1
        elif mark == ">":
            da_giao.append(m.group(2))
    return tong, xong, dang, da_giao


def _dod_section(noi_dung: str) -> list[str]:
    """Collect non-fenced lines under all `## Definition of Done` headings."""
    phan: list[str] = []
    trong_muc = False
    trong_rao = False
    for line in noi_dung.splitlines():
        if _FENCE.match(line):
            trong_rao = not trong_rao
            continue
        if trong_rao:
            continue
        if line.startswith("## "):
            trong_muc = line.strip().lower().startswith(_DOD_HEADING)
            continue
        if trong_muc:
            phan.append(line)
    return phan


def dod_tick_state(cwd: str) -> dict[str, Any]:
    """Checkbox state of the plan's Definition of Done section. Never raises."""
    trong: dict[str, Any] = {"path": None, "exists": False, "total": 0, "done": 0, "all_done": False}
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return trong
    path = _plan_path(cwd, state)
    if path is None:
        return trong
    trong["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
    except (OSError, UnicodeDecodeError):
        return trong
    tong = xong = 0
    for line in _dod_section(noi_dung):
        m = _DOD_LINE.match(line)
        if not m:
            continue
        tong += 1
        if m.group(1) == "x":
            xong += 1
    trong.update(exists=True, total=tong, done=xong, all_done=tong > 0 and xong == tong)
    return trong


def _empty_qc_result() -> dict[str, Any]:
    return {
        "path": None, "exists": False, "passed": 0, "failed": 0,
        "pending": 0, "timeout": 0, "missing": 0, "unknown": 0,
        "total": 0, "all_pass": False,
    }


def _read_qc_text(cwd: str) -> tuple[str | None, str | None]:
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return None, None
    req = state.get("active_request")
    if not req:
        return None, None
    path = os.path.join(cwd, "docs", "tdq", "qc", f"{req}.md")
    try:
        with open(path, encoding="utf-8") as f:
            return path, f.read()
    except (OSError, UnicodeDecodeError):
        return path, None


def _detect_qc_header(lower_cells: list[str]) -> tuple[int, int | None] | None:
    hdr_verdict = hdr_result = hdr_evidence = hdr_cmd = None
    for idx, c in enumerate(lower_cells):
        if "pass/fail" in c or c in ("verdict", "trạng thái", "trang thai", "đánh giá", "danh gia"):  # i18n-allow
            hdr_verdict = idx
        elif c in ("kết quả", "ket qua", "outcome", "result"):  # i18n-allow
            hdr_result = idx
        elif c in ("lệnh", "lenh", "command", "lệnh đã chạy", "lenh da chay"):  # i18n-allow
            hdr_cmd = idx
        elif c in ("bằng chứng", "bang chung", "evidence", "log", "chi tiết", "chi tiet", "ghi chú", "ghi chu"):  # i18n-allow
            hdr_evidence = idx
    if hdr_verdict is not None:
        return hdr_verdict, hdr_result if hdr_result is not None else (hdr_evidence if hdr_evidence is not None else hdr_cmd)
    if hdr_result is not None:
        return hdr_result, hdr_evidence if hdr_evidence is not None else hdr_cmd
    return None


def _extract_qc_verdict_exec(
    raw_cells: list[str], verdict_col: int | None, exec_col: int | None
) -> tuple[str, str]:
    verdict_text = raw_cells[verdict_col] if (verdict_col is not None and verdict_col < len(raw_cells)) else raw_cells[-1]
    exec_text = ""
    if exec_col is not None and exec_col < len(raw_cells):
        exec_text = raw_cells[exec_col]
    elif len(raw_cells) >= 3 and (verdict_col is None or verdict_col == len(raw_cells) - 1):
        exec_text = raw_cells[-2]
    return verdict_text, exec_text


def _classify_qc_outcome(verdict_text: str, exec_text: str, counts: dict[str, int]) -> None:
    v_upper = re.sub(r"[*_`]", "", verdict_text).strip().upper()
    exec_lower = exec_text.lower()
    exec_timeout = bool(re.search(r"\b(timeout|timed out|quá giờ|het gio|hết giờ)\b", exec_lower))  # i18n-allow
    exec_error = bool(re.search(
        r"\b(traceback|syntaxerror|nameerror|command not found|crash|killed)\b"
        r"|\bexit (?:code )?[1-9]\d*\b"
        r"|\b[1-9]\d*\s*(?:failed|errors?|lỗi)\b"  # i18n-allow
        r"|\b(?:failures?|errors?)=[1-9]\d*\b",
        exec_lower,
    ))
    exec_missing = bool(re.search(r"\b(missing|not found|không tìm thấy|chưa có)\b", exec_lower))  # i18n-allow
    if v_upper.startswith("TIMEOUT") or exec_timeout:
        counts["timeout"] += 1
    elif v_upper.startswith("MISSING") or exec_missing:
        counts["missing"] += 1
    elif v_upper.startswith("FAIL") or v_upper.startswith("ERROR") or v_upper.startswith("HỎNG") or exec_error:  # i18n-allow
        counts["failed"] += 1
    elif v_upper.startswith("PASS"):
        counts["passed"] += 1
    elif (
        v_upper in ("SKIP", "TODO", "PENDING", "N/A", "HOLD", "CHỜ", "CHO")  # i18n-allow
        or v_upper.startswith("CHỜ") or v_upper.startswith("BỊ CHẶN")  # i18n-allow
        or v_upper.startswith("PARTIAL")
    ):
        counts["pending"] += 1
    else:
        counts["unknown"] += 1


def _tally_qc_markdown(noi_dung: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "pending": 0, "timeout": 0, "missing": 0, "unknown": 0}
    trong_rao, v_col, e_col = False, None, None
    for line in noi_dung.splitlines():
        if _FENCE.match(line):
            trong_rao = not trong_rao
            continue
        if trong_rao:
            continue
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            v_col = e_col = None
            continue
        raw_cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(raw_cells) < 2 or all(re.match(r"^:?-+:?$", c) for c in raw_cells if c):
            continue
        if v_col is None:
            hdr = _detect_qc_header([c.lower() for c in raw_cells])
            if hdr is not None:
                v_col, e_col = hdr
                continue
        verdict_text, exec_text = _extract_qc_verdict_exec(raw_cells, v_col, e_col)
        _classify_qc_outcome(verdict_text, exec_text, counts)
    return counts


def qc_result_state(cwd: str) -> dict[str, Any]:
    """PASS/FAIL tally of the qc file of the active request. Never raises."""
    trong = _empty_qc_result()
    path, noi_dung = _read_qc_text(cwd)
    trong["path"] = path
    if noi_dung is None:
        return trong
    counts = _tally_qc_markdown(noi_dung)
    total = sum(counts.values())
    all_pass = counts["passed"] > 0 and total == counts["passed"]
    trong.update(exists=True, total=total, all_pass=all_pass, **counts)
    return trong


def task_open_count(cwd: str) -> int:
    """Count main plan task boxes not yet marked `[x]`. Never raises."""
    try:
        state = load(cwd, heal=False) or {}
    except Exception:
        return 0
    path = _plan_path(cwd, state)
    if path is None:
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            noi_dung = f.read()
    except (OSError, UnicodeDecodeError):
        return 0
    return sum(1 for line in noi_dung.splitlines() if (m := _TASK_LINE.match(line)) and m.group(1) != "x")


def turn_snapshot(cwd: str) -> dict[str, Any]:
    """Turn-start state: today's log, repo fingerprint/paths, and plan sha."""
    log_rel = today_log_rel()
    try:
        log_sha = sha256_file(os.path.join(cwd, log_rel))
    except OSError:
        log_sha = None
    status = _git(cwd, "status", "--porcelain", "--untracked-files=all", "--", ":(top)", *_EXCLUDE)
    return {
        "log_rel": log_rel,
        "log_sha": log_sha,
        "repo_sha": repo_status_digest(cwd, status=status),
        "repo_paths": repo_status_paths(cwd, status=status),
        "plan_sha": plan_tick_state(cwd)["sha"],
    }


def lenh_cho_project(text: str, cwd: str) -> str:
    """Rewrite `python3 scripts/X.py` to plugin path when project has no `scripts/X.py`."""
    if not text or "python3 scripts/" not in text:
        return text

    def _thay(m: re.Match[str]) -> str:
        ten = m.group(1)
        if os.path.isfile(os.path.join(cwd or ".", "scripts", ten)):
            return m.group(0)
        duong = os.path.join(GOC_PLUGIN, "scripts", ten).replace(os.sep, "/")
        return f'python3 "{duong}"'

    return _LENH_SCRIPT.sub(_thay, text)


def plugin_root_cmd(cmd: str) -> str:
    """Format script commands using `${PLUGIN_ROOT}` for plugin docs."""
    return _SCRIPT_PATH.sub(r'python3 "${PLUGIN_ROOT}/scripts/\1"', cmd)


def render_phases_md(plugin_root: bool = False) -> str:
    """Generate the phase-table markdown doc from PHASE_TABLE."""
    conv = plugin_root_cmd if plugin_root else (lambda c: c)
    cell = lambda text: str(text).replace("|", "\\|")
    lines = [
        "# TDQ phase table (generated — do NOT hand-edit)",
        "",
        "Regenerate: `" + conv("python3 scripts/tdq_state.py") + " phases-doc"
        + (" --plugin-root" if plugin_root else "") + " > <file>`.",
        "Source: the `PHASE_TABLE` constant in `scripts/tdq_state.py`.",
        "Whatever phase you stand in, do only that phase's job, then run exactly its command.",
        "",
        "| phase | entered when | the single job | command onward | done when | forbidden |",
        "|---|---|---|---|---|---|",
    ]
    for name in PHASE_ORDER:
        row = PHASE_TABLE[name]
        lines.append("| `{}` | {} | {} | `{}` | {} | {} |".format(
            name, cell(row["entry"]), cell(row["action"]), cell(conv(row["cmd"])),
            cell(row["done_when"]), cell(row["forbidden"]),
        ))
    lines.extend(["", "The commands verbatim (copy-paste, no escaping):", "", "```"])
    lines.extend(f"{name}: {conv(PHASE_TABLE[name]['cmd'])}" for name in PHASE_ORDER)
    lines.extend([
        "```", "",
        "Detailed checklist of the running phase: `" + conv("python3 scripts/tdq_state.py") + " next`.",
        "",
    ])
    return "\n".join(lines).rstrip() + "\n"


def _probe_codex(cwd: str | None = None) -> tuple[bool, str]:
    """Query optional external Codex availability with explicit bounded timeout."""
    root = cwd or resolve_project_dir(os.getcwd())
    rel = _facade_attr("CODEX_CHECK_REL", CODEX_CHECK_REL)
    script = os.path.join(root, rel)
    if not os.path.exists(script):
        return False, "chưa có tầng CLI Codex (scripts/tdq_codex.py)"  # i18n-allow
    try:
        kw: dict[str, Any] = {
            "capture_output": True, "text": True, "encoding": "utf-8", "stdin": subprocess.DEVNULL,
        }
        if sys.platform == "win32":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        proc = subprocess.run([sys.executable, script, "check", "--json"], timeout=CODEX_CHECK_TIMEOUT, **kw)
        data = json.loads(proc.stdout or "{}")
    except Exception as exc:  # noqa: BLE001 — unreachable codex layer is a clean False
        return False, f"không hỏi được tầng Codex: {type(exc).__name__}"  # i18n-allow
    if data.get("chay_duoc"):
        return True, ""
    return False, data.get("ly_do") or "Codex không chạy được trên máy này"  # i18n-allow


def liet_ke_modes(kiem_codex: Any = None, cwd: str | None = None) -> list[dict[str, Any]]:
    """Return selectable run modes and availability reasons."""
    probe = kiem_codex if kiem_codex is not None else (lambda: _probe_codex(cwd))
    rows: list[dict[str, Any]] = []
    for ma in ("main", "subagent", "codex"):
        chon_duoc, ly_do = probe() if ma == "codex" else (True, "")
        rows.append({"ma": ma, "nhan": MODE_LABELS[ma], "chon_duoc": bool(chon_duoc), "ly_do": ly_do or ""})
    return rows


def phase_key(state: dict[str, Any] | None) -> str:
    """Return the PHASE_TABLE lookup key for the current state."""
    if not state or not state.get("active_request"):
        return "no_state"
    lane = effective_lane(state, warn=False)
    if lane == "quick":
        phase = effective_phase(state, warn=False)
        if state.get("quick_approved") and phase in ("report", "idle"):
            return phase
        if not state.get("quick_approved") and phase == "analyze":
            return "quick_analyze"
        return "quick"
    return effective_phase(state, warn=False)


def phase_row(state: dict[str, Any] | None) -> dict[str, Any]:
    """Return the PHASE_TABLE row to display for current state, work_kind, and mode."""
    key = phase_key(state)
    if work_kind_hieu_luc(state, warn=False) == "investigate":
        inv_row = INVESTIGATE_PHASE_ROWS.get(key)
        if inv_row is not None:
            return inv_row
    if key == "implement":
        row = MODE_ROWS.get(effective_mode(state or {}, warn=False))
        if row is not None:
            return row
    return PHASE_TABLE[key]


def _mark(approved: bool, registered: bool) -> str:
    if approved:
        return "✔"
    return "⏳ awaiting approval" if registered else "—"


def duong_hien_thi(duong: str, tran: int = TRAN_DUONG_HIEN_THI) -> str:
    """Return a compact display path capped at `tran` chars."""
    day_du = os.path.abspath(duong)
    if len(day_du) <= tran:
        return day_du
    phan = day_du.replace("\\", "/").rstrip("/").split("/")
    gon = ""
    for so_doan in (2, 1):
        gon = "…/" + "/".join(phan[-so_doan:])
        if len(gon) <= tran:
            return gon
    return "…" + gon[-(tran - 1):]


def next_headline(cwd: str, state: dict[str, Any] | None) -> str:
    """Line 1 of `next` — also the entire output of `next --brief`."""
    if not state or not state.get("active_request"):
        return f"[TDQ:NEXT] no request · phase idle · Project: {duong_hien_thi(cwd)}"
    kind_suffix = " · kind:inv" if work_kind_hieu_luc(state, warn=False) == "investigate" else ""
    return (
        f"[TDQ:NEXT] {state.get('active_request')} · lane {effective_lane(state, warn=False) or '?'} "
        f"· phase {phase_key(state)} · Project: {duong_hien_thi(cwd)}{kind_suffix}"
    )


def _cut(value: Any, limit: int = 60) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _lech_block(pending: list[dict[str, Any]]) -> list[str]:
    out = [f"Pending spec deviations ({len(pending)}) — ask the user to approve or reject each:"]
    for m in pending[:LECH_SHOW_MAX]:
        out.append(
            f"  #{m.get('id')} {_cut(m.get('q'), 8)}: {_cut(m.get('nguong'))} "
            f"→ measured {_cut(m.get('do'))} · applied: {_cut(m.get('chon'))}"
        )
    if len(pending) > LECH_SHOW_MAX:
        out.append(f"  … +{len(pending) - LECH_SHOW_MAX} more: python3 scripts/tdq_state.py lech list")
    out.append(
        '  Decide: python3 scripts/tdq_state.py lech duyet|lech bac <id> --by "<user words>"'
        " · rejected → fix task + set phase=implement"
    )
    return out


def _tron_bo_vuot(cwd: str, state: dict[str, Any]) -> tuple[int, int] | None:
    if phase_key(state) not in TRON_BO_PHASES:
        return None
    req = state.get("active_request")
    if not isinstance(req, str) or not req:
        return None
    tdq_test_mod = sys.modules.get("tdq_test")
    if tdq_test_mod is not None:
        try:
            counts = tdq_test_mod.dem_repo(cwd, req)
            runs, budget = counts["tron_bo"], counts["ngan_sach"]
            return (runs, budget) if runs > budget else None
        except Exception:
            return None
    return _count_tron_bo_jsonl(os.path.join(cwd, "docs", "tdq", ".tdq-test.jsonl"), req)


def _count_tron_bo_jsonl(path: str, req: str) -> tuple[int, int] | None:
    if not os.path.isfile(path):
        return None
    runs, red = 0, False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "tron-bo" not in line or req not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if (
                    isinstance(row, dict)
                    and row.get("request") == req
                    and row.get("kind") == "tron-bo"
                    and row.get("action") not in {"reused", "joined"}
                ):
                    runs += 1
                    red = red or row.get("ok") is False
    except OSError:
        return None
    budget = 3 if red else 2
    return (runs, budget) if runs > budget else None


def _domain_requires_escalation(cwd: str, state: dict[str, Any] | None) -> bool:
    """Return True when state's domain_id belongs to a pack blocking code edits."""
    domain_id = (state or {}).get("domain_id")
    if not isinstance(domain_id, str) or not domain_id.strip():
        return False
    import tdq_domains

    packs = tdq_domains.load_domain_packs(cwd)
    canon = tdq_domains.resolve_domain_alias(packs, domain_id.strip())
    pack = packs.get(canon)
    if not isinstance(pack, dict):
        return False
    default_kind = str(pack.get("default_work_kind", "")).strip().lower()
    return bool(pack.get("escalate_on_code_edit", False)) or default_kind == "investigate"


def _compute_hat(cwd: str, state: dict[str, Any] | None) -> str:
    """Return 'GON' only when build-ready and approved/active, else 'CONSULT'."""
    if work_kind_hieu_luc(state, warn=False) != "build" or _domain_requires_escalation(cwd, state):
        return "CONSULT"
    lane = effective_lane(state, warn=False)
    approved = bool((state or {}).get("quick_approved")) if lane == "quick" else bool((state or {}).get("plan_approved"))
    if approved or effective_phase(state, warn=False) in ("implement", "qc"):
        return "GON"
    return "CONSULT"


def _format_lens_label(state: dict[str, Any] | None) -> str:
    dom = _opt_trimmed_str((state or {}).get("domain_id")) or (
        "code-build" if work_kind_hieu_luc(state, warn=False) == "build" else "investigate"
    )
    pers = _opt_trimmed_str((state or {}).get("active_persona"))
    base = f"{dom}:{pers}" if pers else dom
    sec = (state or {}).get("secondary_lenses") or []
    return f"{base}(+{','.join(sec)})" if sec else base


def _two_hat_banner(cwd: str, state: dict[str, Any] | None) -> str:
    """Format single-line `[TDQ:<HAT>|lens=...]` indicator."""
    return f"[TDQ:{_compute_hat(cwd, state)}|lens={_format_lens_label(state)}]"


def _memory_digest_for_state(cwd: str, state: dict[str, Any] | None) -> str:
    """Return `[TDQ:MEM] ...` line when active memory exists, else ''."""
    if os.environ.get("TDQ_MEMORY_ENABLED") == "0":
        return ""
    root = Path(cwd)
    proj_mem = root / "docs" / "tdq" / "memory" / "project-memory.json"
    try:
        import tdq_memory

        user_home = tdq_memory.resolve_memory_home()
        user_mem = (user_home / "user-profile.json") if user_home is not None else None
        if not proj_mem.is_file() and (user_mem is None or not user_mem.is_file()):
            return ""
        cfg = tdq_memory._load_memory_cfg(root)
        if not cfg.get("enabled", True):
            return ""
        now = datetime.now(timezone.utc)
        dom = _opt_trimmed_str((state or {}).get("domain_id"))
        ranked: list[dict[str, Any]] = []
        for sc, path in (("project", proj_mem), ("user", user_mem)):
            if path is not None and path.is_file():
                store, _ = tdq_memory._read_store(path, sc)
                ranked.extend(tdq_memory._active_filtered_entries(store, sc, dom, now))
        ranked.sort(key=lambda r: (0 if r["_scope"] == "project" else 1, -r["_exact_dom"], -r["_score"]))
        digest, _ = tdq_memory._format_digest(ranked, int(cfg.get("digest_max_chars", 400)))
        return digest
    except Exception:
        return ""


def _runtime_probes_summary(cwd: str) -> str:
    """Read up to 3 domain probes from unified `docs/tdq/.tdq-runtime/domain-probes.json`."""
    path = resolve_runtime_read_path(cwd, "domain-probes.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return ""
    probes = data.get("probes") if isinstance(data, dict) else None
    if not isinstance(probes, list):
        return ""
    items = [p.strip() for p in probes if isinstance(p, str) and p.strip()][:3]
    if not items:
        return ""
    return _truncate_utf8("; ".join(items), 277)


def _truncate_utf8(text: str, limit_bytes: int) -> str:
    out: list[str] = []
    used = 0
    for ch in text:
        ch_b = len(ch.encode("utf-8"))
        if used + ch_b > limit_bytes:
            out.append("...")
            break
        out.append(ch)
        used += ch_b
    return "".join(out)


def _append_analyze_extras(cwd: str, state: dict[str, Any], lines: list[str]) -> None:
    if state.get("active_request") and phase_key(state) in ("analyze", "quick_analyze"):
        mem_line = _memory_digest_for_state(cwd, state)
        if mem_line:
            lines.append(mem_line)
        probes_summary = _runtime_probes_summary(cwd)
        if probes_summary:
            lines.append(f"Active domain probes: {probes_summary}")


def render_next(
    cwd: str, state: dict[str, Any] | None, brief: bool = False, compact: bool = False
) -> str:
    """Render the 5-part `next` status block (or single-line headline with brief=True)."""
    if state and state.get("active_request"):
        effective_lane(state)
        effective_phase(state)
        work_kind_hieu_luc(state)
    head = next_headline(cwd, state)
    pending = lech_cho(state) if phase_key(state) in LECH_PHASES else []
    short = f"{len(pending)} pending spec deviation(s) → python3 scripts/tdq_state.py lech list" if pending else ""
    over = _tron_bo_vuot(cwd, state) if state and state.get("active_request") else None
    if over:
        head = f"{head} · full suite {over[0]}/{over[1]}"
    if brief:
        return f"{head} · {short}" if short else head
    row = phase_row(state)
    lines = [
        head, f"Lean level: {muc_gat_hieu_luc(state)}", f"QC level: {muc_qc_hieu_luc(state)}",
        f"Next: {row['action']}", "Command:", f"  {row['cmd']}",
    ]
    if compact:
        lines.append("Full checklist: python3 scripts/tdq_state.py next")
    else:
        lines.append("Checklist (copy into your answer, tick as you go):")
        lines += [f"- [ ] {item}" for item in row["checklist"]]
    lines.append(f"Done when: {row['done_when']}")
    if over and not compact:
        lines.append(
            f"Full test suite ran {over[0]} times this request (budget {over[1]}): "
            "between steps run python3 scripts/tdq_test.py vung-cham; the full suite belongs to the QC gates."
        )
    if pending and compact:
        lines.append(short)
    elif pending:
        lines += _lech_block(pending)
    if not compact and state:
        _append_analyze_extras(cwd, state, lines)
    return "\n".join(lines)


def _state_md_doc_status(state: dict[str, Any], key_prefix: str) -> str:
    val = state.get(f"{key_prefix}_file") or "(none)"
    if state.get(f"{key_prefix}_file"):
        val += " — " + ("✔ approved" if state.get(f"{key_prefix}_approved") else "⏳ awaiting approval")
    return str(val)


def render_state_md(cwd: str, state: dict[str, Any] | None) -> str:
    """Render the generated markdown mirror `docs/tdq/STATE.md`."""
    st = state or default_state()
    lane = effective_lane(st, warn=False)
    row = phase_row(st)
    quick = "✔ approved" if st.get("quick_approved") else "⏳ awaiting approval"
    next_cmd = row["cmd"].replace("python3 scripts/tdq_state.py ", "tdq state ")
    lines = [
        "# TDQ STATE (generated — do not hand-edit)",
        f"Updated: {st.get('updated_at') or now_iso()} · Project: {os.path.abspath(cwd)} · schema 6",
        "", "| Field | Value |", "|---|---|",
        f"| Request | {st.get('active_request') or '(none)'} |",
        f"| Work kind | {work_kind_hieu_luc(st, warn=False)} |",
        f"| Lane | {lane or '(not chosen)'} |",
        f"| Phase | {effective_phase(st, warn=False)} |",
        f"| Spec | {_state_md_doc_status(st, 'spec')} |",
        f"| Plan | {_state_md_doc_status(st, 'plan')} |",
        f"| Quick approval | {quick if lane == 'quick' else '(not applicable)'} |",
        f"| Doc language | {st.get('doc_lang') or DEFAULT_DOC_LANG} |",
        f"| Lean level | {muc_gat_hieu_luc(st)} |",
        f"| QC level | {muc_qc_hieu_luc(st)} |",
        f"| Run mode | {effective_mode(st, warn=False) or '(not settled)'} |",
        "", "## Where we are", f"{row['entry']}. Forbidden: {row['forbidden']}.",
        "", "## What comes next", row["action"] + ".", "```", next_cmd, "```",
        f"Done when: {row['done_when']}", "",
        "> Write state only through `tdq state` (fallback: `python3 scripts/tdq_state.py …`). Unsure where you stand → run `tdq state next`.",
        "",
    ]
    return lenh_cho_project("\n".join(lines), cwd)


_TICK_PROGRESS_LINE_RE = re.compile(r"^\s*[-*]\s*\[( |~|x|>)\]\s*\*\*([A-Za-z][A-Za-z0-9.]*)\*\*")
_TICK_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def parse_plan_tick_marks(plan_text: str) -> list[tuple[str, str]]:
    """Extract ordered (task_id, mark) pairs from non-fenced task checkboxes, excluding Q<N>."""
    out: list[tuple[str, str]] = []
    fence: str | None = None
    for ln in plan_text.splitlines():
        fm = _TICK_FENCE_RE.match(ln)
        if fm:
            tok = fm.group(1)
            fence = None if fence == tok else (fence or tok)
            continue
        if fence is not None:
            continue
        m = _TICK_PROGRESS_LINE_RE.match(ln)
        if m:
            tid = m.group(2)
            if not re.match(r"^Q\d+$", tid):
                out.append((tid, m.group(1)))
    return out


def format_plan_tick_progress_note(before_text: str, after_text: str, doc_lang: str = "vi") -> str | None:
    """Compare before/after task checkboxes and return a [TDQ:PROGRESS] pulse string when changed."""
    before = parse_plan_tick_marks(before_text)
    after = parse_plan_tick_marks(after_text)
    if not after or before == after:
        return None
    bmap = dict(before)
    done = sum(1 for _, mark in after if mark == "x")
    total = len(after)
    rem = max(0, total - done)
    newly_done = [tid for tid, mark in after if mark == "x" and bmap.get(tid) != "x"]
    started = [tid for tid, mark in after if mark in ("~", ">") and bmap.get(tid) != mark]
    added = [tid for tid, _ in after if tid not in bmap]
    if str(doc_lang or "vi").strip().lower() == "en":
        parts = [f"[TDQ:PROGRESS] Plan: {done}/{total} done"]
        if newly_done:
            parts.append(f"finished {', '.join(newly_done)}")
        if started:
            parts.append(f"started {', '.join(started)}")
        if added:
            parts.append(f"added {len(added)} tasks ({', '.join(added)})")
        parts.append(f"{rem} remaining (share naturally in chat without raw tags).")
        return ", ".join(parts)
    parts = [f"[TDQ:PROGRESS] Tiến độ plan: đã xong {done}/{total} task"]  # i18n-allow
    if newly_done:
        parts.append(f"vừa xong {', '.join(newly_done)}")  # i18n-allow
    if started:
        parts.append(f"đang làm {', '.join(started)}")  # i18n-allow
    if added:
        parts.append(f"đợt này phân/mở thêm {len(added)} task ({', '.join(added)})")  # i18n-allow
    parts.append(f"còn lại {rem} task (kể tự nhiên trong chat, không chép nhãn máy).")  # i18n-allow
    return ", ".join(parts)
