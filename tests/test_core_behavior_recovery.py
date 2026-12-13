"""End-to-end behavioral tests verifying recovery of the 5 TDQ Workflow core pillars."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
PLUGIN = ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SCRIPTS = PLUGIN / "scripts"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from helper import resolve_dispatch_bin, write_file, write_state  # noqa: E402

FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", re.DOTALL)


def _extract_description(path: Path) -> str:
    """Return single-line YAML frontmatter description value."""
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    assert match, f"Missing YAML frontmatter in {path}"
    for line in match.group(1).splitlines():
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip()
    return ""


def _require_dispatch_bin() -> str:
    """Return host `tdq-dispatch` binary path, failing loudly if missing."""
    binary = resolve_dispatch_bin()
    assert binary and os.path.isfile(binary), "Compiled tdq-dispatch binary missing"
    return binary


def _run_dispatch_cli(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Invoke `tdq-dispatch tdq ...` directly against `cwd`."""
    binary = _require_dispatch_bin()
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env["TDQ_LOG"] = "0"
    env["TDQ_RUST_CLI"] = "1"
    return subprocess.run(
        [binary, "tdq", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=20,
        check=False,
    )


def _run_hook(event: str, flags: list[str], payload: dict, cwd: Path) -> dict:
    """Invoke native `tdq-dispatch` hook event with JSON stdin and parse JSON stdout."""
    binary = _require_dispatch_bin()
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env["TDQ_LOG"] = "0"
    env["TDQ_KHOI_TAO_NEN"] = "0"
    proc = subprocess.run(
        [binary, event, *flags],
        input=json.dumps(payload),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=20,
        check=False,
    )
    assert proc.returncode == 0, f"{event} {flags} failed rc={proc.returncode}: {proc.stderr}"
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def _run_py_plugin(script_name: str, args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Invoke a plugin Python script with `TDQ_RUST_CLI=0` and zero bytecode writes."""
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env["TDQ_RUST_CLI"] = "0"
    env["TDQ_LOG"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(PLUGIN_SCRIPTS / script_name), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=20,
        check=False,
    )


def _r19_spec_doc(*, sec_1b: bool = True, open_q7: bool = False, header_allow: bool = False) -> str:
    """Create a realistic spec body for Rust/Python R19 parity assertions."""
    prefix = "<!-- doc-lint: allow R19 -->\n" if header_allow else ""
    roadmap = (
        "## 1b. L\u1ed9 tr\u00ecnh\n\n"
        "| B\u01b0\u1edbc/phase | Ch\u1ea1y? | V\u00ec sao |\n|---|---|---|\n"
        "| Research | C\u00d3 | Inspected codebase and Rust hooks |\n"
        "| Interview | B\u1ece | Scope settled before drafting |\n\n"
        if sec_1b
        else ""
    )
    q7 = (
        "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf\n\n- Which fallback format should be chosen?\n"
        if open_q7
        else "## 7. C\u00e2u h\u1ecfi c\u00f2n m\u1edf\n\n(Kh\u00f4ng c\u00f3 \u2014 all choices closed.)\n"
    )
    return (
        f"{prefix}# SPEC \u2014 Core Recovery Parity\n\n"
        "Ng\u00e0y: 2026-12-01 \u00b7 B\u1ea3n: 1.0 \u00b7 Lane: full\n"
        "Work kind: build\n"
        "Soul: ch\u1ea5t l\u01b0\u1ee3ng > runtime > context cost \u00b7 "
        "lu\u1eadt g\u1ed1c: skills/tdq-deep/references/soul.md\n\n"
        "> **T\u00f3m t\u1eaft d\u1ec5 hi\u1ec3u:** Ki\u1ec3m \u0111\u1ed1i chi\u1ebfu R19.\n\n"
        "## 1. M\u1ee5c ti\u00eau\n\n- Parity check.\n\n"
        f"{roadmap}"
        "## 2b. Ranh gi\u1edbi module\n\n"
        "| Module | V\u00f9ng file | Ph\u1ee5 thu\u1ed9c | \u0110\u1ea7u ra |\n"
        "|---|---|---|---|\n| lint | `scripts/doc_lint.py` | none | 1 |\n\n"
        "## 2c. Lu\u1ed3ng ho\u1ea1t \u0111\u1ed9ng\n\nFlow note.\n\n"
        "## 3b. N\u0103ng l\u1ef1c\n\n"
        "| Skill | Ngu\u1ed3n | Ph\u00e1n quy\u1ebft | D\u00f9ng |\n"
        "|---|---|---|---|\n| `tdq-spec` | plugin | N\u1ec0N | R19 |\n\n"
        "## 3d. Mental Model\n\n- Gate.\n\n"
        "## 6. QC\n\n"
        "| # | H\u1ea1ng m\u1ee5c | PASS | \u0110o tr\u01b0\u1edbc | D\u1ef1 ph\u00f2ng |\n"
        "|---|---|---|---|---|\n| Q1 | R19 | exit 0 | 0 | fix |\n\n"
        f"{q7}"
    )


def test_agents_md_and_always_on_budget_restore_pillars() -> None:
    """AGENTS.md stays <= 2,500 B LF, always-on <= 5,000 B, and keeps restored gates."""
    agents_path = PLUGIN / "rules" / "AGENTS.md"
    raw = agents_path.read_bytes()
    assert b"\r\n" not in raw, "AGENTS.md must use LF endings only"
    assert len(raw) <= 2500, f"AGENTS.md exceeded 2,500 B: {len(raw)}"

    text = raw.decode("utf-8")
    for snippet in (
        "Exclusions & Escape",
        "Ambiguity/user choices",
        "ask_question",
        "plain chat",
        "E2E 1-turn",
        "pause --loai",
        "Research anytime",
    ):
        assert snippet in text, f"Missing pillar phrase in AGENTS.md: {snippet!r}"

    skill_desc_bytes = sum(
        len(_extract_description(d / "SKILL.md").encode("utf-8"))
        for d in sorted((PLUGIN / "skills").iterdir())
        if d.is_dir()
    )
    agent_desc_bytes = sum(
        len(_extract_description(f).encode("utf-8"))
        for f in sorted((PLUGIN / "agents").glob("*.md"))
    )
    total_always_on = len(raw) + skill_desc_bytes + agent_desc_bytes
    assert total_always_on <= 5000, f"Always-on budget exceeded: {total_always_on} B"


def test_four_new_refs_lf_mirror_and_token_budget_locked() -> None:
    """4 new phase references match byte-for-byte LF and stay locked <= 3,500 tokens."""
    lock_paths = [
        ROOT / "docs" / "tdq" / "token-budget.json",
        ROOT / "scripts" / "defaults" / "token-budget.json",
        PLUGIN / "scripts" / "defaults" / "token-budget.json",
    ]
    raw_locks = [p.read_bytes() for p in lock_paths]
    assert all(b"\r\n" not in b for b in raw_locks), "token-budget.json copies must use LF"
    assert raw_locks[0] == raw_locks[1] == raw_locks[2], "All 3 token-budget.json copies must match"
    lock_data = json.loads(raw_locks[0].decode("utf-8"))

    for name in (
        "analyze-research.md",
        "interview.md",
        "build-quality.md",
        "governance-addons.md",
    ):
        rel = f"skills/tdq-deep/references/{name}"
        plugin_file = PLUGIN / rel
        root_file = ROOT / rel
        assert plugin_file.is_file() and root_file.is_file(), f"Missing ref pair: {rel}"
        pb, rb = plugin_file.read_bytes(), root_file.read_bytes()
        assert b"\r\n" not in pb and pb == rb, f"LF mirror mismatch for {rel}"
        rec = lock_data.get(rel)
        assert rec is not None, f"Missing lock record for {rel}"
        assert rec["token"] <= 3500, f"{rel} exceeded 3,500 tokens: {rec['token']}"
        assert rec["sha256"] == hashlib.sha256(pb).hexdigest(), f"Stale sha256 for {rel}"


def test_skills_and_report_template_core_workflow_fixes() -> None:
    """tdq-deep/SKILL.md and report-template.md preserve restored E2E & merge fixes."""
    deep_plugin = PLUGIN / "skills" / "tdq-deep" / "SKILL.md"
    deep_root = ROOT / "skills" / "tdq-deep" / "SKILL.md"
    assert deep_plugin.read_bytes() == deep_root.read_bytes()
    deep_text = deep_plugin.read_text(encoding="utf-8")
    assert len(deep_text.splitlines()) <= 100
    for required in (
        "set phase=analyze",
        "mat-truy-cap",
        "pha-huy",
        "dau-vao-user",
        "tran-qc",
        'phase="mode"',
        "tdq state modes",
        "escalate-to-build",
        "reset-breaker",
    ):
        assert required in deep_text, f"Missing {required!r} in tdq-deep/SKILL.md"

    rep_plugin = PLUGIN / "skills" / "tdq-qc-report" / "references" / "report-template.md"
    rep_root = ROOT / "skills" / "tdq-qc-report" / "references" / "report-template.md"
    assert rep_plugin.read_bytes() == rep_root.read_bytes()
    rep_text = rep_plugin.read_text(encoding="utf-8")
    commit_idx = rep_text.index('- `"commit"`')
    chua_idx = rep_text.index('- `"ch\u01b0a"`')
    assert commit_idx < chua_idx
    commit_block = rep_text[commit_idx:chua_idx]
    chua_block = rep_text[chua_idx : rep_text.index("## The report shape")]
    assert "git merge --no-ff" in commit_block and "git branch -d" in commit_block
    assert "without running `git merge` or `git branch -d`" in chua_block


def test_r19_rust_and_python_parity_and_standalone_bench(tmp_path: Path) -> None:
    """Rust `tdq lint` and Python `doc_lint.py` match on R19, and `tdq bench` runs standalone."""
    cases = [
        ("2026-12-01-1116-old.md", _r19_spec_doc(sec_1b=False, open_q7=True), 0),
        ("2026-12-01-1546-valid.md", _r19_spec_doc(sec_1b=True, open_q7=False), 0),
        ("2026-12-01-1546-no1b.md", _r19_spec_doc(sec_1b=False, open_q7=False), 1),
        ("2026-12-01-1546-open7.md", _r19_spec_doc(sec_1b=True, open_q7=True), 1),
        ("2026-12-01-1546-allow.md", _r19_spec_doc(sec_1b=False, open_q7=True, header_allow=True), 0),
    ]
    spec_dir = tmp_path / "docs" / "tdq" / "spec"
    spec_dir.mkdir(parents=True)
    for name, body, exp_rc in cases:
        f = spec_dir / name
        f.write_text(body, encoding="utf-8")
        rs = _run_dispatch_cli(["lint", str(f)], tmp_path)
        py = _run_py_plugin("doc_lint.py", [str(f)], tmp_path)
        assert rs.returncode == py.returncode == exp_rc, (name, rs.stdout, py.stdout)
        rs_r19 = [line for line in rs.stdout.splitlines() if "[R19]" in line]
        py_r19 = [line for line in py.stdout.splitlines() if "[R19]" in line]
        assert rs_r19 == py_r19, f"R19 parity drift on {name}: rust={rs_r19} py={py_r19}"

    help_proc = _run_dispatch_cli(["bench", "--help"], tmp_path)
    assert help_proc.returncode == 0 and "tdq_bench.py" in help_proc.stdout

    gen_proc = _run_py_plugin("tdq_bench.py", ["gen-plan", "--task", "4"], tmp_path)
    assert gen_proc.returncode == 0 and "# PLAN" in gen_proc.stdout
    plan_file = tmp_path / "demo_plan.md"
    plan_file.write_text(gen_proc.stdout, encoding="utf-8")
    cal_file = tmp_path / "bench_cal.json"
    cal_file.write_text(
        json.dumps(
            {
                "hang_so": {
                    k: {"giay": v, "so_mau": 3, "nguon": "stub"}
                    for k, v in (
                        ("t_task", 4.0),
                        ("t_tick", 0.2),
                        ("t_phat", 0.5),
                        ("t_kiem", 0.5),
                        ("t_hop", 0.5),
                        ("t_don", 0.5),
                    )
                }
            }
        ),
        encoding="utf-8",
    )
    sim_proc = _run_py_plugin(
        "tdq_bench.py",
        ["mo-phong", "--plan", str(plan_file), "--thuc-do", str(cal_file)],
        tmp_path,
    )
    assert sim_proc.returncode == 0 and "Winner" in sim_proc.stdout


def test_rust_pre_tool_use_ask_and_reset_stop_streak(tmp_path: Path) -> None:
    """Real binary hard-denies ask_question by default (v2.6.0), routes legacy override by phase/pause, and resets stop_streak on edit."""
    slug = "2026-12-01-1546-ask-hook"
    write_file(str(tmp_path), f"docs/tdq/plan/{slug}.md", "- [~] **T1.1** Work\n")
    write_file(str(tmp_path), "src/app.py", "def ok():\n    return 1\n")

    # v2.6.0 default: ask_question UI is hard-denied globally in PreToolUse
    default_deny = _run_hook(
        "PreToolUse",
        ["--profile", "guided", "--edit-guard"],
        {
            "cwd": str(tmp_path),
            "conversationId": "ask-default-deny",
            "toolCall": {"name": "ask_question", "args": {"questions": []}},
        },
        tmp_path,
    )
    assert default_deny.get("decision") == "deny" and "[TDQ:CHAT-INTERVIEW]" in default_deny.get("reason", ""), default_deny

    # Explicit opt-out config preserves phase/pause [TDQ:ASK] routing behavior
    write_file(str(tmp_path), "docs/tdq/config.json", '{"interview": {"disable_ask_question_ui": false}}\n')

    for idx, (phase, paused, expects_ask) in enumerate(
        [
            ("implement", False, True),
            ("qc", False, True),
            ("analyze", False, False),
            ("spec", False, False),
            ("plan", False, False),
            ("implement", True, False),
        ]
    ):
        write_state(
            str(tmp_path),
            active_request=slug,
            lane="full",
            phase=phase,
            spec_approved=phase in ("plan", "implement", "qc"),
            plan_approved=phase in ("implement", "qc"),
            plan_file=f"docs/tdq/plan/{slug}.md",
            implement_pause={"loai": "dau-vao-user", "ly_do": "wait"} if paused else None,
        )
        agy_out = _run_hook(
            "PreToolUse",
            ["--profile", "guided", "--edit-guard"],
            {
                "cwd": str(tmp_path),
                "conversationId": f"ask-agy-{idx}",
                "toolCall": {"name": "ask_question", "args": {"questions": []}},
            },
            tmp_path,
        )
        assert agy_out.get("decision") == "allow", (phase, paused, agy_out)
        claude_out = _run_hook(
            "PreToolUse",
            ["--host", "claude", "--profile", "guided", "--edit-guard"],
            {
                "cwd": str(tmp_path),
                "session_id": f"ask-claude-{idx}",
                "tool_name": "AskUserQuestion",
                "tool_input": {"questions": []},
            },
            tmp_path,
        )
        if expects_ask:
            assert "[TDQ:ASK]" in json.dumps(agy_out) and "injectSteps" in agy_out, (phase, paused, agy_out)
            assert "[TDQ:ASK]" in json.dumps(claude_out), (phase, paused, claude_out)
            agy_repeat = _run_hook(
                "PreToolUse",
                ["--profile", "guided", "--edit-guard"],
                {
                    "cwd": str(tmp_path),
                    "conversationId": f"ask-agy-{idx}",
                    "toolCall": {"name": "ask_question", "args": {"questions": []}},
                },
                tmp_path,
            )
            assert agy_repeat == {"decision": "allow"}, agy_repeat
        else:
            assert agy_out == {"decision": "allow"}, (phase, paused, agy_out)
            assert claude_out == {}, (phase, paused, claude_out)

    # Duplicate agent_type + agent_role keys must not fail-open on read-only edit or force-push
    for role_keys in (
        {"agent_type": "tdq-implementer", "agent_role": "tdq-reviewer"},
        {"agentType": "tdq-reviewer", "agentRole": "tdq-implementer"},
    ):
        ro_deny = _run_hook(
            "PreToolUse",
            ["--profile", "guided", "--edit-guard"],
            {
                "cwd": str(tmp_path),
                "conversationId": "dup-ro",
                **role_keys,
                "toolCall": {"name": "edit_file", "args": {"TargetFile": str(tmp_path / "src" / "app.py")}},
            },
            tmp_path,
        )
        assert ro_deny.get("decision") == "deny" and "SCOPED-WRITE" in ro_deny.get("reason", ""), ro_deny

    git_deny = _run_hook(
        "PreToolUse",
        ["--profile", "guided", "--shell-guard"],
        {
            "cwd": str(tmp_path),
            "conversationId": "dup-git",
            "agent_type": "tdq-implementer",
            "agent_role": "tdq-implementer",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "git push --force origin dev"}},
        },
        tmp_path,
    )
    assert git_deny.get("decision") == "deny" and "GIT" in git_deny.get("reason", ""), git_deny

    write_state(
        str(tmp_path),
        active_request=slug,
        lane="full",
        phase="implement",
        spec_approved=True,
        plan_approved=True,
        plan_file=f"docs/tdq/plan/{slug}.md",
    )
    streak_file = tmp_path / "docs" / "tdq" / "stop_streak.json"
    streak_file.write_text('{"sha":"deadbeef","count":2}', encoding="utf-8")
    edit_out = _run_hook(
        "PreToolUse",
        ["--profile", "guided", "--edit-guard"],
        {
            "cwd": str(tmp_path),
            "conversationId": "edit-reset-1",
            "toolCall": {"name": "edit_file", "args": {"TargetFile": str(tmp_path / "src" / "app.py")}},
        },
        tmp_path,
    )
    assert edit_out.get("decision") == "allow"
    assert json.loads(streak_file.read_text(encoding="utf-8")) == {"sha": "", "count": 0}


def test_rust_session_start_reset_and_stop_deep_only_hardening(tmp_path: Path) -> None:
    """Real binary resets streak on SessionStart and enforces continuation/subagent/qc Stop."""
    slug = "2026-12-01-1546-stop-hard"
    plan_rel = f"docs/tdq/plan/{slug}.md"
    write_state(
        str(tmp_path),
        active_request=slug,
        lane="full",
        phase="implement",
        implement_mode="subagent",
        spec_approved=True,
        plan_approved=True,
        plan_file=plan_rel,
    )
    write_file(str(tmp_path), plan_rel, "- [ ] **T1.1** Open task\n- [ ] Q1 DoD\n")

    streak_file = tmp_path / "docs" / "tdq" / "stop_streak.json"
    streak_file.write_text('{"sha":"deadbeef","count":2}', encoding="utf-8")
    ss_out = _run_hook("SessionStart", ["--silent-on-idle"], {"cwd": str(tmp_path)}, tmp_path)
    assert "[TDQ:NEXT]" in json.dumps(ss_out), ss_out
    assert json.loads(streak_file.read_text(encoding="utf-8")) == {"sha": "", "count": 0}

    cont_payload = {"cwd": str(tmp_path), "conversationId": "stop-cont", "continuationActive": True}
    for attempt in (1, 2):
        out = _run_hook("Stop", ["--deep-only"], cont_payload, tmp_path)
        assert out.get("decision") == "continue" and "[TDQ:UNFINISHED]" in out.get("reason", ""), (
            attempt,
            out,
        )
    assert _run_hook("Stop", ["--deep-only"], cont_payload, tmp_path) == {}

    streak_file.write_text('{"sha":"","count":0}', encoding="utf-8")
    write_file(str(tmp_path), plan_rel, "- [~] **T1.1** Local doing\n")
    doing_out = _run_hook("Stop", ["--deep-only"], {"cwd": str(tmp_path), "conversationId": "sub-1"}, tmp_path)
    assert doing_out.get("decision") == "continue"

    write_file(str(tmp_path), plan_rel, "- [>] **T1.1** Dispatched worker\n")
    dispatched_out = _run_hook("Stop", ["--deep-only"], {"cwd": str(tmp_path), "conversationId": "sub-2"}, tmp_path)
    assert dispatched_out == {}

    write_state(
        str(tmp_path),
        active_request=slug,
        lane="full",
        phase="qc",
        spec_approved=True,
        plan_approved=True,
        plan_file=plan_rel,
    )
    write_file(str(tmp_path), plan_rel, "- [x] **T1.1** Done\n- [ ] Q1 Verify\n")
    qc_open = _run_hook("Stop", ["--deep-only"], {"cwd": str(tmp_path), "conversationId": "qc-1"}, tmp_path)
    assert qc_open.get("decision") == "continue" and "1 open task(s)" in qc_open.get("reason", "")

    write_file(str(tmp_path), plan_rel, "- [x] **T1.1** Done\n- [x] Q1 Verify\n")
    assert _run_hook("Stop", ["--deep-only"], {"cwd": str(tmp_path), "conversationId": "qc-2"}, tmp_path) == {}
