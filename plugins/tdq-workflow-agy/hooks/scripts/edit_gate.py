#!/usr/bin/env python3
"""PreToolUse (Edit|Write|MultiEdit|NotebookEdit) — observe + remind; denies only the cases below.

Denies: `TDQ:APPROVE` (project source edited while the lane's approval gate is open),
`TDQ:TICK` (source edit in implement/qc without a `[~]` task), `TDQ:TEAM` (team-map
breach, or a sub-agent editing outside docs/ before implement). Every other code only reminds.

Two jobs, in this order:
1. Write `observe` rows into the turn ledger: `edit:<path>` for every file edit,
   `log_written` when that file is today's working log. This is the evidence `stop_gate`
   uses at end of turn — no transcript, no self-reporting by the model.
2. Emit a reminder code when needed: TDQ:STATE (about to hand-edit state), TDQ:APPROVE
   (editing code while the lane gate is unapproved), TDQ:LOG (repo changed but today's
   log is missing).
"""
import os as _tdq_os, sys as _tdq_sys
_tdq_here = _tdq_os.path.dirname(_tdq_os.path.abspath(__file__))
_tdq_scripts = _tdq_os.path.normpath(_tdq_os.path.join(_tdq_here, '..', '..', 'scripts'))
for _p in (_tdq_scripts, _tdq_here):
    if _tdq_os.path.isdir(_p) and _p not in _tdq_sys.path:
        _tdq_sys.path.insert(0, _p)
import utf8_io  # noqa: E402,F401
import os

from _common import (already_reminded, block, detect_subagent, echo_line, is_agy,
                     observe, payload_cwd, read_payload, remind, turn_rows)
# Keep this AFTER `from _common`: `_common` is what injects `scripts/` into sys.path. Use a
# from-import (not module attribute access) so graphify can emit the cross-file `calls` edge.
# `today_log_rel` comes straight from tdq_state — one single source, shared with stop_gate.
from tdq_state import (MODE_ALIASES, VALID_MODES, cong_dang_cho,  # noqa: E402
                       effective_phase, load, plan_tick_state, state_md_path,
                       state_path, today_log_rel)

# Streak threshold (spec 2026-08-13-ra-soat-tick-che-do-sau §3): more than THRESHOLD source
# edits in a row without the plan (checksum) changing since → block the next one. Matches the
# "fix round" ceiling (3 rounds) already used across the system.
STREAK_NGUONG = 3

QUY_TAC_NGON_NGU = {
    ".py": [
        "Python: cyclomatic <= 10, cognitive <= 15; surgical edits only; no single-use abstraction.",
        "Run `ruff check <file>`; see rules/cookbooks/python-cookbook.md.",
    ],
    ".ts": [
        "TypeScript: cyclomatic <= 10, cognitive <= 15; surgical edits only; no single-use abstraction.",
        "Run `eslint <file>`; see rules/cookbooks/typescript-js-cookbook.md.",
    ],
    ".tsx": [
        "TypeScript: cyclomatic <= 10, cognitive <= 15; surgical edits only; no single-use abstraction.",
        "Run `eslint <file>`; see rules/cookbooks/typescript-js-cookbook.md.",
    ],
    ".js": [
        "JavaScript: cyclomatic <= 10, cognitive <= 15; surgical edits only; no single-use abstraction.",
        "Run `eslint <file>`; see rules/cookbooks/typescript-js-cookbook.md.",
    ],
    ".jsx": [
        "JavaScript: cyclomatic <= 10, cognitive <= 15; surgical edits only; no single-use abstraction.",
        "Run `eslint <file>`; see rules/cookbooks/typescript-js-cookbook.md.",
    ],
}


def goi_y_mode():
    """The mode string of the approval hint — generated from `MODE_ALIASES`, never typed.

    Which aliases get in: per mode, the ONE-WORD aliases without the `implement` suffix
    (`main|inline`, `subagent|sub-agent`, `codex`) — enough for a reader to recognise both
    the machine identifier and the label at the mode gate, while the hint stays under its
    200-character ceiling. Adding a mode costs one row in the alias table; nothing here
    knows in advance how many modes exist.
    """
    nhom = {}
    for alias, ma in MODE_ALIASES.items():
        if " " in alias or "implement" in alias:
            continue
        nhom.setdefault(ma, []).append(alias)
    return " | ".join("|".join(sorted(nhom[ma], key=len))
                      for ma in VALID_MODES if nhom.get(ma))


def within(child, parent):
    c = os.path.normcase(os.path.normpath(child))
    p = os.path.normcase(os.path.normpath(parent))
    return c == p or c.startswith(p + os.sep)


def _enforce_agy_readonly_subagent(payload, cwd):
    info = detect_subagent(payload, cwd)
    if not info.get("is_subagent"):
        return False
    role = (info.get("role") or "").lower()
    tool_input = payload.get("tool_input") or {}
    target = (
        tool_input.get("file_path")
        or tool_input.get("TargetFile")
        or tool_input.get("path")
        or tool_input.get("notebook_path")
        or ""
    )
    import _common
    if "qc-tester" in role:
        qc_check = getattr(_common, "is_qc_report_target", None)
        if callable(qc_check) and qc_check(target, cwd):
            return False
    scoped_check = getattr(_common, "is_investigation_artifact_target", None)
    if callable(scoped_check) and scoped_check(target, cwd, role):
        return False
    if any(r in role for r in ("reviewer", "qc-tester", "browser", "explorer", "debugger")):
        block(cwd, payload, "READONLY", [
            f"Subagent role `{role}` is read-only (artifacts/<slug>/ for explorer|debugger|reviewer; docs/tdq/qc/*.md for qc-tester).",
        ])
        return True
    return False


def _p0_breaker_enabled(cwd):
    """Return True when the P0 circuit breaker kill-switch is enabled."""
    from tdq_config import load_config

    cfg = load_config(cwd)
    return bool((cfg.get("p0") or {}).get("breaker_enabled", True))


def _kiem_p0_runtime_guard(cwd, payload, state):
    """Block source edits when P0 circuit breaker is open or budget hard-stopped."""
    p0_rt = (state or {}).get("p0_runtime") or {}
    breaker = p0_rt.get("breaker") or {}
    if _p0_breaker_enabled(cwd) and breaker.get("open"):
        reason = str(breaker.get("reason") or "circuit breaker is open")
        block(
            cwd,
            payload,
            "TDQ:READONLY",
            [
                f"P0 Circuit Breaker open ({reason}) — source edits blocked.",
                "How: py -3 scripts/tdq_state.py reset-breaker",
            ],
            day_du=True,
        )
        return True
    budget = p0_rt.get("budget") or {}
    hard_stopped = bool(budget.get("hard_stopped"))
    if not hard_stopped:
        from tdq_config import load_config
        from tdq_timing import check_budget_status

        hard_stopped = check_budget_status(cwd, config=load_config(cwd)).get("state") == "hard_stop"
    if hard_stopped:
        block(
            cwd,
            payload,
            "TDQ:READONLY",
            [
                "P0 Budget hard stop reached — source edits blocked.",
                "How: adjust budget caps or reset state before editing.",
            ],
            day_du=True,
        )
        return True
    return False


def _kiem_p1_zero_downgrade(cwd, payload, state):
    """Block source edits outside docs/ when active domain or work_kind requires escalation."""
    from tdq_domains import should_block_code_edit

    blocked, reason = should_block_code_edit(cwd, state)
    if not blocked:
        return False
    block(
        cwd,
        payload,
        "TDQ:APPROVE",
        [
            f"P1 Zero-Downgrade Lock: {reason}",
            'How: py -3 -X utf8 scripts/tdq_state.py escalate-to-build --by "<user request words>"',
        ],
        day_du=True,
    )
    return True


def _strip_worktree_rel_prefix(rel_path):
    """Strip .tdq-worktrees/<slug>/<task>/ prefix so inner docs/ and state paths match."""
    norm = str(rel_path or "").replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    prefix = ".tdq-worktrees/"
    if len(norm) > len(prefix) and norm[:len(prefix)].lower() == prefix:
        parts = norm[len(prefix):].split("/", 2)
        if len(parts) == 3 and parts[2]:
            return parts[2]
    return norm


def main():
    payload = read_payload()
    cwd = payload_cwd(payload)
    if _enforce_agy_readonly_subagent(payload, cwd):
        return
    tool_input = payload.get("tool_input") or {}
    target = (
        tool_input.get("file_path")
        or tool_input.get("TargetFile")
        or tool_input.get("path")
        or tool_input.get("notebook_path")
        or ""
    )
    if not target or not isinstance(target, str):
        return
    abs_target = os.path.realpath(target if os.path.isabs(target) else os.path.join(cwd, target))
    try:
        rel_target = os.path.relpath(abs_target, os.path.realpath(cwd))
    except ValueError:
        rel_target = abs_target
    logical_low = _strip_worktree_rel_prefix(rel_target).lower()

    log_rel = today_log_rel()
    log_dir = os.path.realpath(os.path.join(cwd, "docs", "workinglog"))
    is_log = within(abs_target, log_dir)

    # (1) observe — always written for in-repo paths, even when no request is open
    if within(abs_target, os.path.realpath(cwd)):
        observe(cwd, payload, "edit", path=rel_target)
    if is_log:
        observe(cwd, payload, "log_written", path=rel_target)

    # (2) remind
    state_file = os.path.realpath(state_path(cwd))
    state_md = os.path.realpath(state_md_path(cwd))
    runtime_dir = os.path.realpath(os.path.join(cwd, "docs", "tdq", ".tdq-runtime"))
    abs_norm = os.path.normcase(os.path.normpath(abs_target))
    state_norm = os.path.normcase(os.path.normpath(state_file))
    state_md_norm = os.path.normcase(os.path.normpath(state_md))
    in_runtime = (
        within(abs_target, runtime_dir)
        or logical_low == "docs/tdq/.tdq-runtime"
        or logical_low.startswith("docs/tdq/.tdq-runtime/")
    )
    is_state_mirror = (
        abs_norm in (state_norm, state_md_norm)
        or logical_low in ("docs/tdq/state.json", "docs/tdq/state.md")
    )
    is_protected_state = is_state_mirror or in_runtime
    if is_protected_state and (payload.get("agent_id") or payload.get("agentId") or is_agy()):
        block(cwd, payload, "TDQ:STATE", [
            "A sub-agent may not write TDQ state, runtime files, or generated mirrors.",
            "Return structured output to the TDQ leader; only tdq_state.py writes state.",
        ])
        return
    if in_runtime:
        block(cwd, payload, "TDQ:STATE", [
            "Direct edit of docs/tdq/.tdq-runtime/ is prohibited.",
            "Only verified TDQ hooks manage single-turn runtime files.",
        ])
        return
    if is_state_mirror:
        remind(cwd, payload, "TDQ:STATE", [
            "Do not hand-edit the state file — write it through the CLI.",
            "How: python3 scripts/tdq_state.py set <key>=<value> (or approve/init/reset).",
            echo_line("TDQ:STATE", "wrote state through the CLI"),
        ])

    state = load(cwd)
    if state is None or not state.get("active_request"):
        return
    if within(abs_target, os.path.realpath(os.path.join(cwd, "docs"))) or logical_low == "docs" or logical_low.startswith("docs/"):
        return  # docs/** needs no reminder: brief/spec/plan/research/log
    if _kiem_p0_runtime_guard(cwd, payload, state):
        return
    if within(abs_target, os.path.realpath(cwd)) and _kiem_p1_zero_downgrade(cwd, payload, state):
        return

    # A sub-agent (Claude Code puts `agent_id` on hook input only inside one) is a reader until
    # implement: it reports into docs/, the main agent alone changes the project before then.
    # ponytail: Edit/Write only, a sub-agent writing through Bash/PowerShell slips past — widen to
    # bash_gate once a real case is measured.
    if ((isinstance(payload.get("agent_id"), str) and payload["agent_id"]) \
            or (isinstance(payload.get("agentId"), str) and payload["agentId"]) \
            or (is_agy() and detect_subagent(payload, cwd).get("is_subagent"))) \
            and within(abs_target, os.path.realpath(cwd)) \
            and effective_phase(state, warn=False) not in ("implement", "qc"):
        block(cwd, payload, "TDQ:TEAM", [
            "A sub-agent may not change the project before phase implement.",
            "Write findings/logs under docs/ (e.g. docs/tdq/research/) and report to the main agent.",
            "The main agent edits after the plan is approved.",
        ])

    # The gate-picking rule lives in `tdq_state.cong_dang_cho` — shared with `stop_gate`.
    # Copying the rule into both hooks is an open invitation for the two to drift: that exact
    # drift is what made stop_gate nag lane quick wrongly for quite a while.
    pending = cong_dang_cho(state)
    if pending:
        # Name both the machine value and the label the user sees at the mode gate — both accepted.
        mode = f" --mode <{goi_y_mode()}>" if pending == "plan" else ""
        # Command before advice: the 200-char ceiling must cut the least needed part.
        loi = [
            f"Editing a file outside docs/ while {pending} has no recorded approval.",
            f"User approved → python3 scripts/tdq_state.py approve {pending}{mode} "
            f"--by \"<the user's words>\".",
            f"Not approved yet → present the {pending}, END the turn and wait; never run approve yourself.",
        ]
        # A reminder here was an open door: play3clone 2026-11-08 — the edit ran, the agent read
        # the hint and approved on the user's behalf. Project source is now denied; a file outside
        # the project is not under this plan's authority, so it keeps the old reminder.
        # ponytail: Edit/Write only — a main-agent shell write (`node -e`, Set-Content) slips past;
        # widen to bash_gate once a real case is measured.
        if within(abs_target, os.path.realpath(cwd)):
            block(cwd, payload, "TDQ:APPROVE", loi, day_du=True)
        remind(cwd, payload, "TDQ:APPROVE", loi)

    # repo changed → remind about the working log now, do not save it up for Stop
    if not os.path.isfile(os.path.join(cwd, log_rel)):
        remind(cwd, payload, "TDQ:LOG", [
            f"This turn changed the repo — append an entry to {log_rel} before the turn ends.",
            "How: open the file, add a \"## HH:MM — <what>\" item at the END of the file.",
            echo_line("TDQ:LOG", f"appended {log_rel}"),
        ])

    # File OUTSIDE the state's project (a sub-agent building a scratch repo, a sandbox, an
    # outside tool) → the plan in state says nothing about that file, so blocking on the tick
    # mark blocks the wrong thing. Measured in the team-mode smoke test: the sub-agent had to
    # sneak through the shell to write at all.
    # This only drops the BLOCK (both TDQ:TEAM and TDQ:TICK) — observing and reminding still run.
    trong_project = within(abs_target, os.path.realpath(cwd))
    if not trong_project:
        # Written to the turn ledger instead of printed: this is a fact for later debugging,
        # not a reminder for the model.
        observe(cwd, payload, "bo_qua_chan_ngoai_project", path=abs_target)

    # (2b) team mode: the user picked "hand it to assistants" and the leader types the code of
    # a task it promised to delegate → BLOCK. Without this fence the promise to split the work
    # is only words: the model still does everything on main and nobody can prove otherwise.
    from tdq_team import canh_bao_lach_luat  # noqa: E402 — imported only when truly needed
    # Same reason as `trong_project` above: the assignment map only speaks about file areas
    # INSIDE the project, so a file outside it is not under its authority.
    canh_bao = canh_bao_lach_luat(cwd, rel_target) if trong_project else None
    if canh_bao:
        if canh_bao["kieu"] == "ban-do-hong":  # i18n-allow
            block(cwd, payload, "TDQ:TEAM", [
                "The assignment map is unreadable — nobody can prove this task was delegated "
                "or done by the leader.",
                "Run: python3 scripts/tdq_team.py assign (regenerate), then audit.",
                "Editing code with a broken map is banned: that is exactly the loophole the map guards.",
            ])
        elif canh_bao["kieu"] == "chua-phan-cong":  # i18n-allow
            block(cwd, payload, "TDQ:TEAM", [
                "Team mode with no assignment map — you may not edit code on main first.",
                "Run: python3 scripts/tdq_team.py assign (then audit, then wave).",
                "A task the leader must do itself is recorded as tu_lam with one closed reason.",
            ])
        elif canh_bao["kieu"] == "da-giao-thieu-nhanh":  # i18n-allow
            block(cwd, payload, "TDQ:TEAM", [
                f"{canh_bao['ma']} carries the [>] mark but branch "
                f"{canh_bao['nhanh']} is missing — the sub-agent died midway or never ran.",
                f"Run: python3 scripts/tdq_team.py open {canh_bao['ma']}",
                "Or put the task back to [ ] and assign it again.",
            ])
        else:
            block(cwd, payload, "TDQ:TEAM", [
                f"This file belongs to the area of {canh_bao['ma']} — the map says GIAO to a "
                f"sub-agent, the leader does not edit it.",
                f"Run: python3 scripts/tdq_team.py open {canh_bao['ma']} then hand it to "
                f"agent tdq-implementer.",
                "Really have to do it yourself → change the map to tu_lam with one closed "
                "reason, then run audit.",
            ])

    # (2c) H1: `Chạm:` used to be a declaration nobody checked. A sub-agent writing from its  # i18n-allow
    # own worktree to a file outside its declared area is exactly how two agents of one wave
    # end up on the same file and only find out at merge time.
    from tdq_team import ngoai_vung_khai  # noqa: E402 — imported only when truly needed
    ngoai_vung = ngoai_vung_khai(cwd, abs_target)
    if ngoai_vung:
        block(cwd, payload, "TDQ:TEAM", [
            f"{ngoai_vung['duong']} is outside the file area {ngoai_vung['ma']} declared.",
            f"Task {ngoai_vung['ma']} may write in: {', '.join(ngoai_vung['vung_file'])}.",
            "Really need this file → report it to the leader so the task's `Chạm:` is widened "  # i18n-allow
            "and the waves are cut again; do not write it from here.",
        ])

    # in implement/qc while the plan marks no task as in progress → BLOCK.
    # stop_gate only compares the plan fingerprint at start/end of turn, so it cannot catch a
    # bulk-tick inside a single turn (lane quick does the whole thing in 1 turn) — the real
    # fence has to be here. `tests/**` is exempt: red→green means writing a red test before
    # there is anything to tick.
    # Placed LAST because `remind()` exits right after the first reminder: TDQ:LOG leads to a
    # hard block at Stop, so it must come first.
    in_tests = within(rel_target, "tests") or rel_target.startswith("tests" + os.sep)
    # Team mode: each sub-agent works in its own worktree under `.tdq-worktrees/`, but the turn
    # ledger is shared by the session — N agents running in parallel eat each other's streak
    # budget and the whole team freezes after exactly 3 edits. Tick discipline is the LEADER's
    # discipline in the main worktree; the red→green loop inside a sub-agent's worktree is not
    # the place to enforce it. Exempted by path, not by agent identity.
    in_worktree_doi = (os.sep + ".tdq-worktrees" + os.sep) in (abs_target + os.sep)
    if not in_tests and not in_worktree_doi and trong_project \
            and effective_phase(state, warn=False) in ("implement", "qc"):
        tick = plan_tick_state(cwd)
        if tick["exists"] and tick["total"] > 0 \
                and not tick["has_doing"] and not tick["all_done"]:
            block(cwd, payload, "TDQ:TICK", [
                "The plan carries no task marked [~] — mark the task in progress BEFORE editing code.",
                "Open the plan, switch the next task to [~]; flip it to [x] the moment it is green.",
                "Request already finished → tdq_state.py set phase=idle.",
            ])
        # several tasks marked [~] at once is equally a checkbox that no longer reflects what is
        # being done — close the old task ([x]) before opening a new one.
        if tick["exists"] and tick["doing_count"] > 1:
            block(cwd, payload, "TDQ:TICK", [
                "The plan has several tasks marked [~] — close the old one ([x]) before opening a new one.",
                "Open the plan, tick [x] the finished task, keep exactly 1 task [~] at a time.",
                "Request already finished → tdq_state.py set phase=idle.",
            ])
        # exactly 1 task [~] left standing forever dodges both blocks above: the agent ticks T1
        # once, keeps it while quietly editing many files, then bulk-ticks at end of turn.
        # Count the source edits in a row since the plan last changed (checksum) — past the
        # THRESHOLD it blocks, forcing the task closed before editing further.
        if tick["exists"] and tick["doing_count"] == 1:
            rows = turn_rows(cwd, payload)
            streak = sum(
                1 for r in rows
                if r.get("kind") == "observe" and r.get("event") == "code_edit"
                and r.get("plan_sha") == tick["sha"]
            )
            streak_limit = 8 if is_agy() else STREAK_NGUONG
            if streak >= streak_limit:
                block(cwd, payload, "TDQ:TICK", [
                    f"{streak} edits in a row with no tick in the plan — close the task before editing on.",
                    "Task still in progress → update notes or tasks in the plan file to reset the streak.",
                    "Test green → flip to [x] now; a different task → tick it before coding.",
                    "Request already finished → tdq_state.py set phase=idle.",
                ])
            elif is_agy() and streak >= 4:
                remind(cwd, payload, "TICK", [
                    f"{streak}/8 source edits without a plan checkbox tick (blocks at 8).",
                ])
            observe(cwd, payload, "code_edit", path=rel_target, plan_sha=tick["sha"])

        # (3) JIT micro-rules injection: remind language rules once on first edit to source file
        if not is_agy() and tick["exists"] and tick["has_doing"]:
            _, ext = os.path.splitext(rel_target)
            ext = ext.lower()
            if ext in QUY_TAC_NGON_NGU:
                code_lang = "TS" if ext in (".ts", ".tsx") else ("JS" if ext in (".js", ".jsx") else "PY")
                ma_code = f"TDQ:RULE:{code_lang}"
                if not already_reminded(cwd, payload, ma_code):
                    remind(cwd, payload, ma_code, QUY_TAC_NGON_NGU[ext])


if __name__ == "__main__":
    main()
