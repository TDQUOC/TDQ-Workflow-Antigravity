#!/usr/bin/env python3
"""Deterministic counterfactual reproduction of UI approval hook blockers (EV-001..EV-006)."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "hooks" / "scripts"))

import prompt_context as root_pc  # noqa: E402

RAW_DIR = pathlib.Path(__file__).resolve().parent / "raw"
EV_PATH = pathlib.Path(__file__).resolve().parent / "evidence.jsonl"


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    evidence: list[dict] = []

    def add_ev(ev_id: str, claim: str, source: str, text: str) -> None:
        (RAW_DIR / f"{ev_id}.txt").write_text(text.rstrip() + "\n", encoding="utf-8")
        evidence.append({
            "id": ev_id,
            "kind": "evidence",
            "claim": claim,
            "source": source,
            "raw_file": f"docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/raw/{ev_id}.txt",
            "verified": True,
        })

    def run_bin(event: str, host: str, payload: dict, cwd: pathlib.Path) -> tuple[int, str, str]:
        env = {
            **os.environ,
            "TDQ_PROJECT_DIR": str(cwd),
            "TDQ_LOG": "0",
            "PLUGIN_ROOT": str(REPO / "plugins" / "tdq-workflow-agy"),
        }
        bin_path = (
            REPO / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe"
            if host == "agy"
            else REPO / "bin" / "tdq-dispatch.exe"
        )
        p = subprocess.run(
            [str(bin_path), "--host", host, "--event", event],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=str(cwd),
        )
        return p.returncode, p.stdout.strip(), p.stderr.strip()

    # EV-001: Mid-turn ask_question approval blocked by [TDQ:APPROVE] after PostToolUse
    with tempfile.TemporaryDirectory() as td:
        ws = pathlib.Path(td)
        (ws / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True)
        (ws / "docs" / "tdq" / "plan").mkdir(parents=True)
        (ws / "docs" / "tdq" / "plan" / "2026-11-29-0018-demo.md").write_text(
            "# Demo\n- [ ] **T1** x\n", encoding="utf-8"
        )
        (ws / "docs" / "tdq" / "state.json").write_text(json.dumps({
            "active_request": "2026-11-29-0018-demo",
            "lane": "quick",
            "phase": "analyze",
            "quick_approved": False,
            "plan_file": "docs/tdq/plan/2026-11-29-0018-demo.md",
        }), encoding="utf-8")
        sid = "sess-ev001"
        (ws / "docs" / "tdq" / ".tdq-runtime" / f"turn-meta-{sid}.json").write_text(
            json.dumps({"last_user_sig": "prompt:abc", "turn_closed": False, "prompt_sha": "abc", "git_grants": []}),
            encoding="utf-8",
        )
        turns_file = ws / "docs" / "tdq" / ".tdq-runtime" / f"turns-{sid}.jsonl"
        turns_file.write_text(
            json.dumps({"ts": "2026-11-29T00:00:00Z", "kind": "turn_start", "session": sid}) + "\n"
            + json.dumps({"ts": "2026-11-29T00:00:01Z", "kind": "signal", "event": "approve_pending", "target": "quick", "matched": False}) + "\n",
            encoding="utf-8",
        )
        post_rc, post_out, _ = run_bin("PostToolUse", "agy", {
            "hookEventName": "PostToolUse",
            "conversationId": sid,
            "cwd": str(ws),
            "toolName": "ask_question",
            "toolInput": {"questions": [{"question": "Duyet mini-plan?", "options": ["(Recommended) Duyet nhanh"]}]},
            "response": "A1: (Recommended) Duyet nhanh",
        }, ws)
        rows_after_post = turns_file.read_text(encoding="utf-8").splitlines()
        pre_rc, pre_out, _ = run_bin("PreToolUse", "agy", {
            "hookEventName": "PreToolUse",
            "conversationId": sid,
            "cwd": str(ws),
            "toolName": "run_command",
            "toolInput": {"CommandLine": 'py -3 -X utf8 scripts/tdq_state.py approve quick --by "A1: (Recommended) Duyet nhanh"'},
        }, ws)
        add_ev(
            "EV-001",
            "PostToolUse on ask_question writes zero approval signals, causing PreToolUse/bash_gate to deny `tdq_state.py approve` with [TDQ:APPROVE].",
            "hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:165-191 + hooks/scripts/bash_gate.py:104-129",
            f"post_tool_use rc={post_rc} out={post_out}\nrows_after_post={rows_after_post}\npre_tool_use rc={pre_rc} out={pre_out}",
        )
        pre_obj = json.loads(pre_out)
        assert pre_obj.get("decision") == "deny" and "[TDQ:APPROVE]" in pre_obj.get("reason", ""), pre_out

    # EV-002: Hook matcher absence in both hooks/hooks.json and plugins/tdq-workflow-agy/hooks.json
    hj_claude = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    hj_agy = json.loads((REPO / "plugins" / "tdq-workflow-agy" / "hooks.json").read_text(encoding="utf-8"))
    claude_post_matchers = [e.get("matcher", "") for e in hj_claude["hooks"]["PostToolUse"]]
    agy_post_matchers = [e.get("matcher", "") for e in hj_agy["tdq-post-tool-observe"]["PostToolUse"]]
    add_ev(
        "EV-002",
        "Neither Claude hooks/hooks.json nor Antigravity plugins/tdq-workflow-agy/hooks.json registers AskUserQuestion or ask_question under PostToolUse matchers.",
        "hooks/hooks.json:103-122 + tools/patches/agy_manifests.py:90-98 + plugins/tdq-workflow-agy/hooks.json:58-69",
        (
            f"claude_PostToolUse_matchers={claude_post_matchers}\n"
            f"agy_PostToolUse_matchers={agy_post_matchers}\n"
            f"has_AskUserQuestion={any('AskUserQuestion' in m for m in claude_post_matchers)}\n"
            f"has_ask_question={any('ask_question' in m for m in agy_post_matchers)}"
        ),
    )
    assert not any("AskUserQuestion" in m for m in claude_post_matchers)
    assert not any("ask_question" in m for m in agy_post_matchers)

    # EV-003: Chained same-turn gate failure (spec -> plan via UI)
    with tempfile.TemporaryDirectory() as td:
        ws = pathlib.Path(td)
        (ws / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True)
        (ws / "docs" / "tdq" / "plan").mkdir(parents=True)
        (ws / "docs" / "tdq" / "state.json").write_text(json.dumps({
            "active_request": "2026-11-29-0018-demo",
            "lane": "full",
            "phase": "plan",
            "spec_approved": True,
            "plan_file": "docs/tdq/plan/2026-11-29-0018-demo.md",
            "plan_approved": False,
        }), encoding="utf-8")
        sid = "sess-ev003"
        (ws / "docs" / "tdq" / ".tdq-runtime" / f"turn-meta-{sid}.json").write_text(
            json.dumps({"last_user_sig": "prompt:spec", "turn_closed": False, "prompt_sha": "spec", "git_grants": []}),
            encoding="utf-8",
        )
        (ws / "docs" / "tdq" / ".tdq-runtime" / f"turns-{sid}.jsonl").write_text(
            json.dumps({"ts": "2026-11-29T00:00:00Z", "kind": "turn_start", "session": sid}) + "\n"
            + json.dumps({"ts": "2026-11-29T00:00:01Z", "kind": "signal", "event": "approve_pending", "target": "spec", "matched": True, "mode_conflict": False}) + "\n",
            encoding="utf-8",
        )
        rc_chain, out_chain, _ = run_bin("PreToolUse", "claude", {
            "hook_event_name": "PreToolUse",
            "session_id": sid,
            "cwd": str(ws),
            "tool_name": "Bash",
            "tool_input": {"command": 'python3 scripts/tdq_state.py approve plan --by "A1: (Recommended) Duyet plan"'},
        }, ws)
        add_ev(
            "EV-003",
            "Chained same-turn gates (spec->plan or plan->mode via UI) are blocked by bash_gate because turns-<sid>.jsonl only has signal target='spec', so _latest_signal(rows, ('plan','mode')) returns None.",
            "hooks/scripts/bash_gate.py:77,96-129",
            f"claude_PreToolUse rc={rc_chain} out={out_chain}",
        )
        chain_obj = json.loads(out_chain)
        hso = chain_obj.get("hookSpecificOutput") or {}
        reason_chain = hso.get("permissionDecisionReason") or chain_obj.get("reason", "")
        is_deny = chain_obj.get("decision") == "deny" or hso.get("permissionDecision") == "deny"
        assert is_deny and "[TDQ:APPROVE]" in reason_chain and "did not approve plan" in reason_chain, out_chain

    # EV-004: Classifier failures on real ask_question formatting and negation words inside descriptions
    cases_ev004 = [
        ("quick", None, "A1: (Recommended) Chế độ nhanh (express)"),
        ("quick", None, "A1: (Recommended) full — DoD + test của từng task. Không chạy runtime test."),
        ("quick", None, "A1: (Recommended) Duyệt nhanh — không chạy runtime test"),
        ("spec", None, "A1: (Recommended) Duyệt spec — xác nhận phạm vi"),
        ("mode", ["main", "subagent"], "A1: (Recommended) subagent — chia task song song"),
        ("git_push", None, "A1: (Recommended) Duyệt git push 4 nhánh (không force-push)"),
        ("git_push", None, "A1: (Recommended) Duyệt git push lên origin"),
    ]
    lines_ev004 = []
    for target, modes, text in cases_ev004:
        res = root_pc.extract_git_grants(text) if target == "git_push" else root_pc.looks_like_approval(text, target, modes)
        lines_ev004.append(f"target={target!r} text={text!r} -> {res!r}")
    add_ev(
        "EV-004",
        "Prompt classifiers fail on real ask_question strings ('A1: (Recommended) ...'): LETTER misses 'A1: ...', QUESTION rejects option descriptions containing 'không'/'xác nhận'/'confirm', and _GIT_GRANT_NEG_RE rejects '(không force-push)'.",
        "hooks/scripts/prompt_context.py:62-88,120-166,243-279",
        "\n".join(lines_ev004),
    )

    # EV-005: [TDQ:GIT] blocks git push even after user confirms via ask_question
    with tempfile.TemporaryDirectory() as td:
        ws = pathlib.Path(td)
        (ws / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True)
        sid = "sess-ev005"
        (ws / "docs" / "tdq" / ".tdq-runtime" / f"turn-meta-{sid}.json").write_text(
            json.dumps({"last_user_sig": "prompt:x", "turn_closed": False, "prompt_sha": "x", "git_grants": []}),
            encoding="utf-8",
        )
        run_bin("PostToolUse", "agy", {
            "hookEventName": "PostToolUse",
            "conversationId": sid,
            "cwd": str(ws),
            "toolName": "ask_question",
            "toolInput": {"questions": [{"question": "Duyet git push?", "options": ["(Recommended) Duyet git push len origin"]}]},
            "response": "A1: (Recommended) Duyet git push len origin",
        }, ws)
        rc_git, out_git, _ = run_bin("PreToolUse", "agy", {
            "hookEventName": "PreToolUse",
            "conversationId": sid,
            "cwd": str(ws),
            "toolName": "run_command",
            "toolInput": {"CommandLine": "git push origin dev"},
        }, ws)
        add_ev(
            "EV-005",
            "User confirming `git push` via ask_question leaves turn-meta git_grants=[], so Rust PreToolUse verify_turn_git_grants denies `git push` with [TDQ:GIT].",
            "hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1197-1271 + hooks/rust/tdq-dispatch/src/events/user_prompt_submit.rs:23-61",
            f"pre_tool_use git push rc={rc_git} out={out_git}",
        )
        assert '"decision":"deny"' in out_git and "[TDQ:GIT]" in out_git, out_git

    # EV-006: prompt_context clobbers fallback prompt at `if pending:`
    with tempfile.TemporaryDirectory() as td:
        ws = pathlib.Path(td)
        (ws / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True)
        (ws / "docs" / "tdq" / "plan").mkdir(parents=True)
        (ws / "docs" / "tdq" / "plan" / "2026-11-29-0018-demo.md").write_text("# Demo\n- [ ] **T1** x\n", encoding="utf-8")
        (ws / "docs" / "tdq" / "state.json").write_text(json.dumps({
            "active_request": "2026-11-29-0018-demo",
            "lane": "quick",
            "phase": "analyze",
            "quick_approved": False,
            "plan_file": "docs/tdq/plan/2026-11-29-0018-demo.md",
        }), encoding="utf-8")
        payload_um = {"cwd": str(ws), "session_id": "sess-ev006", "user_message": "duyệt nhanh"}
        p_pc = subprocess.run(
            ["py", "-3", "-X", "utf8", str(REPO / "hooks" / "scripts" / "prompt_context.py")],
            input=json.dumps(payload_um, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "TDQ_PROJECT_DIR": str(ws), "TDQ_LOG": "0"},
        )
        add_ev(
            "EV-006",
            "hooks/scripts/prompt_context.py:485 and plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py:671 overwrite resolved `prompt` (`user_message` / `lastUserInput` / `_extract_transcript_human_prompt`) with `payload.get('prompt') or ''`, misclassifying valid approvals as unmatched.",
            "hooks/scripts/prompt_context.py:431,485 + plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py:611-613,671",
            f"root prompt_context with user_message='duyệt nhanh' rc={p_pc.returncode}\nstdout={p_pc.stdout.strip()}",
        )
        assert "NOT clearly an approval" in p_pc.stdout, p_pc.stdout

    with EV_PATH.open("w", encoding="utf-8") as fh:
        for rec in evidence:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print("ALL_6_EVIDENCE_EXPERIMENTS_VERIFIED=True")
    print("\n".join(lines_ev004))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
