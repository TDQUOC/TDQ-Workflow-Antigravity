"""P0 tests for T2.1: doc-only file-luat, wave cap wiring, and symbol-level TCAS."""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

tdq_team = importlib.import_module("tdq_team")

ISO_TS_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
GREEN_CMD = f'"{sys.executable}" -c "pass"'
SLUG = "2026-12-04-team-p0"
GIAO_TIEP_LABEL = "Giao ti\u1ebfp:"
TEAM_ENV_KEYS = (
    "TDQ_MAX_PARALLEL_BRANCHES",
    "TDQ_ALLOW_DOC_ONLY_FILE_LUAT",
    "TDQ_REUSE_CHECK_CACHE",
    "TDQ_TCAS_MODE",
    "TDQ_PROJECT_DIR",
)


def _scrub_team_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear team config env overrides and anchor TDQ_PROJECT_DIR cleanly."""
    for key in TEAM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _seed_project(root: Path, plan_text: str) -> Path:
    """Create minimal state and plan files under `root` for assign/wave tests."""
    plan_rel = Path("docs") / "tdq" / "plan" / f"{SLUG}.md"
    plan_path = root / plan_rel
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(plan_text, encoding="utf-8")

    state_path = root / "docs" / "tdq" / "state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_payload = {
        "active_request": SLUG,
        "lane": "full",
        "phase": "implement",
        "implement_mode": "subagent",
        "plan_approved": True,
        "plan_file": plan_rel.as_posix(),
    }
    state_path.write_text(json.dumps(state_payload, indent=2) + "\n", encoding="utf-8")
    return plan_path


def _read_map(root: Path) -> dict[str, Any]:
    """Read the generated assignment map JSON under `docs/tdq/team/`."""
    map_path = root / "docs" / "tdq" / "team" / f"{SLUG}.json"
    return json.loads(map_path.read_text(encoding="utf-8"))


def _build_n_task_plan(count: int, *, in_flight: int = 0) -> str:
    """Build a single-phase plan with `count` disjoint tasks and `in_flight` marked `[>]`."""
    lines = ["# PLAN - parallel cap", "", "## P1 - wave"]
    for idx in range(1, count + 1):
        mark = ">" if idx <= in_flight else " "
        lines.append(f"- [{mark}] **T1.{idx}** (n3 e5m) Task {idx} - Test: `{GREEN_CMD}`")
        lines.append(f"  - Cham: `src/mod_{idx}.py`")
    return "\n".join(lines) + "\n"


def test_tran_song_song_default_is_six() -> None:
    """Module default concurrency cap TRAN_SONG_SONG is raised to 6."""
    assert tdq_team.TRAN_SONG_SONG == 6


def test_is_doc_only_luat_path_rules() -> None:
    """_is_doc_only_luat_path allows safe .md/.txt paths and rejects hooks, root manifests, and code."""
    allowed = (
        "skills/tdq-build/SKILL.md",
        "./skills\\tdq-build\\README.txt",
        "agents/tdq-implementer.md",
        "rules/01-style.md",
        ".claude/commands/run.md",
        ".codex/notes.txt",
        ".agents/rules/r.md",
        "plugins/tdq-workflow-agy/skills/x/SKILL.md",
    )
    for rel in allowed:
        assert tdq_team._is_doc_only_luat_path(rel) is True, rel

    blocked = (
        "hooks/pre_tool.md",
        "./hooks\\post.py",
        "plugins/tdq-workflow-agy/hooks/guide.md",
        "plugins/tdq-workflow-agy/hooks/a.txt",
        "plugins/tdq-workflow-agy/hooks/evil.py",
        "plugins/tdq-workflow-agy/rules/AGENTS.md",
        "plugins/tdq-workflow-agy/skills/s.py",
        "docs/../hooks/foo.md",
        "docs/../AGENTS.md",
        "../escape.md",
        "Hooks/foo.md",
        "agents.md",
        "claude.md",
        "hooks.json",
        " hooks/foo.md",
        "skills\\s.py",
        "skills/foo/hooks/note.md",
        "AGENTS.md",
        "./CLAUDE.md",
        "docs/sub/AGENTS.md",
        "skills/tdq-build/helper.py",
        "scripts/tdq_team.py",
        "",
    )
    for rel in blocked:
        assert tdq_team._is_doc_only_luat_path(rel) is False, rel


def test_quyet_dinh_task_doc_only_and_assign_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Doc-only rule paths assign unless disabled by allow_doc_only or mixed with blocked paths."""
    _scrub_team_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "0")

    doc_task = tdq_team.Task("T1.1", " ", "P1")
    doc_task.vung_file = ["skills/tdq-build/SKILL.md", "rules/style.txt"]
    assert tdq_team.quyet_dinh_task(doc_task, [doc_task]) == ("giao", "")
    assert tdq_team.quyet_dinh_task(doc_task, [doc_task], allow_doc_only=False) == (
        "tu_lam",
        "file-luat",
    )

    for bad_files in (
        ["skills/tdq-build/SKILL.md", "scripts/helper.py"],
        ["hooks/hook_doc.md"],
        ["./hooks/foo.md"],
        ["hooks\\foo.md"],
        [" hooks/foo.md"],
        ["Hooks/foo.md"],
        ["AGENTS.md"],
        ["agents.md"],
        ["claude.md"],
        ["hooks.json"],
        ["docs/../hooks/foo.md"],
        ["docs/../AGENTS.md"],
        ["../escape.md"],
        ["plugins/tdq-workflow-agy/hooks/a.txt"],
        ["plugins/tdq-workflow-agy/hooks/evil.py"],
        ["plugins/tdq-workflow-agy/rules/AGENTS.md"],
        ["plugins/tdq-workflow-agy/skills/s.py"],
        ["skills\\s.py"],
        ["skills/a/hooks/note.md"],
        ["skills/a/tool.py"],
    ):
        t = tdq_team.Task("T1.2", " ", "P1")
        t.vung_file = bad_files
        assert tdq_team.quyet_dinh_task(t, [t]) == ("tu_lam", "file-luat"), bad_files

    plan = (
        "# PLAN - doc only\n\n## P1 - docs\n"
        f"- [ ] **T1.1** (n3 e5m) Doc skill - Test: `{GREEN_CMD}`\n"
        "  - Cham: `skills/tdq-build/SKILL.md`\n"
        f"- [ ] **T1.2** (n3 e5m) Hook doc - Test: `{GREEN_CMD}`\n"
        "  - Cham: `hooks/pre_tool.md`\n"
    )
    _seed_project(tmp_path, plan)
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    tasks_default = _read_map(tmp_path)["tasks"]
    assert tasks_default["T1.1"]["quyet_dinh"] == "giao"
    assert tasks_default["T1.2"]["quyet_dinh"] == "tu_lam"
    assert tasks_default["T1.2"]["ly_do"] == "file-luat"

    monkeypatch.setenv("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "0")
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    tasks_off = _read_map(tmp_path)["tasks"]
    assert tasks_off["T1.1"]["quyet_dinh"] == "tu_lam"
    assert tasks_off["T1.1"]["ly_do"] == "file-luat"


def test_lenh_cum_wires_dispatch_ready_waves_cap6_and_env4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """lenh_cum routes ready tasks through dispatch_ready_waves respecting cap=6 and TDQ_MAX_PARALLEL_BRANCHES=4."""
    _scrub_team_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "0")
    _seed_project(tmp_path, _build_n_task_plan(8))
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    capsys.readouterr()

    seen_calls: list[dict[str, Any]] = []
    orig_dispatch = tdq_team.dispatch_ready_waves

    def _spy_dispatch(*args: Any, **kwargs: Any) -> list[list[dict[str, Any]]]:
        seen_calls.append({"args": args, "kwargs": kwargs})
        return orig_dispatch(*args, **kwargs)

    monkeypatch.setattr(tdq_team, "dispatch_ready_waves", _spy_dispatch)

    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_cap6 = capsys.readouterr().out
    assert len(seen_calls) == 1
    assert seen_calls[0]["kwargs"].get("cap") == 6
    assert "Ready: 6 task(s)" in out_cap6
    assert "WAITING FOR A SLOT: 2 task(s) (cap 6 branches at once, 0 in flight): T1.7, T1.8" in out_cap6

    monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", "4")
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_cap4 = capsys.readouterr().out
    assert seen_calls[-1]["kwargs"].get("cap") == 4
    assert "Ready: 4 task(s)" in out_cap4
    assert "WAITING FOR A SLOT: 4 task(s) (cap 4 branches at once, 0 in flight): T1.5, T1.6, T1.7, T1.8" in out_cap4

    _seed_project(tmp_path, _build_n_task_plan(6, in_flight=2))
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    capsys.readouterr()
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_inflight = capsys.readouterr().out
    assert seen_calls[-1]["kwargs"].get("cap") == 2
    assert "Ready: 2 task(s)" in out_inflight
    assert "cap 4 branches at once, 2 in flight" in out_inflight


def test_lenh_cum_cross_phase_slot_refill_and_legacy_phase_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Explicit dependency plans refill cross-phase slots while no-dep plans keep phase order."""
    _scrub_team_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "0")

    cross_plan = (
        "# PLAN - cross phase\n\n## P1 - base\n"
        f"- [x] **T1.1** (n3 e5m) Base - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n"
        f"- [ ] **T1.2** (n3 e5m) After base - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/b.py`\n"
        f"  - {tdq_team.NHAN_CAN} T1.1\n\n"
        "## P2 - upper\n"
        f"- [ ] **T2.1** (n3 e5m) Independent P2 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/c.py`\n"
        f"- [ ] **T2.2** (n3 e5m) P2 after T1.1 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/d.py`\n"
        f"  - {tdq_team.NHAN_CAN} T1.1\n"
    )
    _seed_project(tmp_path, cross_plan)
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    capsys.readouterr()
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_cross = capsys.readouterr().out
    assert "Ready: 3 task(s)" in out_cross
    for task_id in ("T1.2", "T2.1", "T2.2"):
        assert f"  {task_id}  " in out_cross

    legacy_plan = (
        "# PLAN - legacy\n\n## P1 - first\n"
        f"- [ ] **T1.1** (n3 e5m) Step 1 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n\n"
        "## P2 - second\n"
        f"- [ ] **T2.1** (n3 e5m) Step 2 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/b.py`\n"
    )
    _seed_project(tmp_path, legacy_plan)
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    capsys.readouterr()
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_legacy = capsys.readouterr().out
    assert "Ready: 1 task(s)" in out_legacy
    assert "  T1.1  " in out_legacy
    assert "HELD T2.1" in out_legacy
    assert "waiting on unfinished task(s): T1.1" in out_legacy


def _write_tcas_fixture_modules(root: Path) -> None:
    """Create `src/` producer and consumer Python modules for symbol vs import TCAS tests."""
    src = root / "src"
    src.mkdir(parents=True, exist_ok=True)
    (src / "__init__.py").write_text("", encoding="utf-8")
    (src / "producer.py").write_text(
        "def alpha():\n    return 1\n\ndef beta():\n    return 2\n",
        encoding="utf-8",
    )
    (src / "consumer_beta.py").write_text(
        "from src.producer import beta\n\ndef read_beta():\n    return beta()\n",
        encoding="utf-8",
    )
    (src / "consumer_alpha_alias.py").write_text(
        "import producer as prod\n\ndef read_alpha():\n    return prod.alpha()\n",
        encoding="utf-8",
    )
    (src / "consumer_dotted.py").write_text(
        "import src.producer\n\ndef read_dotted():\n    return src.producer.alpha()\n",
        encoding="utf-8",
    )
    (src / "consumer_star.py").write_text(
        "from producer import *\n",
        encoding="utf-8",
    )


def test_symbol_tcas_direct_ast_and_import_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Symbol TCAS splits direct overlap, matching symbol, dotted attr, `*`, and import mode."""
    _scrub_team_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "0")
    _write_tcas_fixture_modules(tmp_path)

    hit_direct, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/producer.py"], str(tmp_path), syms_a=set(), syms_b=set()
    )
    assert hit_direct is True

    hit_disjoint, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/consumer_beta.py"], str(tmp_path), syms_a={"alpha"}, syms_b=set()
    )
    assert hit_disjoint is False

    hit_alias, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/consumer_alpha_alias.py"], str(tmp_path), syms_a={"alpha"}, syms_b=set()
    )
    assert hit_alias is True

    hit_dotted, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/consumer_dotted.py"], str(tmp_path), syms_a={"alpha"}, syms_b=set()
    )
    assert hit_dotted is True

    hit_star, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/consumer_star.py"], str(tmp_path), syms_a=set(), syms_b=set()
    )
    assert hit_star is True

    hit_import_mode, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"],
        ["src/consumer_beta.py"],
        str(tmp_path),
        syms_a={"alpha"},
        syms_b=set(),
        tcas_mode="import",
    )
    assert hit_import_mode is True


def test_symbol_tcas_chia_dot_and_assign_env_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """assign/chia_dot keep disjoint symbol consumers in wave 1 under symbol mode and split in import mode."""
    _scrub_team_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "0")
    _write_tcas_fixture_modules(tmp_path)

    plan = (
        "# PLAN - symbol tcas\n\n## P1 - code\n"
        f"- [ ] **T1.1** (n3 e5m) Update alpha - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/producer.py`\n"
        "  - CONTRACT-DELTA: - alpha(x), gamma\n"
        f"- [ ] **T1.2** (n3 e5m) Read beta - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/consumer_beta.py`\n"
        "  - CONTRACT-DELTA: none\n"
        f"- [ ] **T1.3** (n3 e5m) Use alpha via alias - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/consumer_alpha_alias.py`\n"
        f"  - {GIAO_TIEP_LABEL} Consumes: `alpha()` | Produces: `read_alpha()`\n"
    )
    _seed_project(tmp_path, plan)
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    sym_waves = _read_map(tmp_path)["tasks"]
    assert sym_waves["T1.1"]["dot"] == sym_waves["T1.2"]["dot"] == 1
    assert sym_waves["T1.3"]["dot"] == 2

    monkeypatch.setenv("TDQ_TCAS_MODE", "import")
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    imp_waves = _read_map(tmp_path)["tasks"]
    assert imp_waves["T1.1"]["dot"] == 1
    assert imp_waves["T1.2"]["dot"] > 1


def test_symbol_tcas_3arg_compat_and_tdq_log_silence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """3-arg detect_tcas_collision stays backward compatible and TDQ_LOG=0 silences stderr."""
    _scrub_team_env(monkeypatch)
    _write_tcas_fixture_modules(tmp_path)

    hit_3arg, _ = tdq_team.detect_tcas_collision(
        ["src/producer.py"], ["src/consumer_alpha_alias.py"], str(tmp_path)
    )
    assert hit_3arg is True

    _seed_project(tmp_path, _build_n_task_plan(7))
    monkeypatch.setenv("TDQ_LOG", "0")
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    assert capsys.readouterr().err == ""

    monkeypatch.setenv("TDQ_LOG", "1")
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    err = capsys.readouterr().err
    assert ISO_TS_RE.match(err.strip())

    _seed_project(tmp_path, _build_n_task_plan(6, in_flight=4))
    monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", "4")
    monkeypatch.setenv("TDQ_LOG", "0")
    assert tdq_team.lenh_phan_cong(str(tmp_path), None) == 0
    capsys.readouterr()
    assert tdq_team.lenh_cum(str(tmp_path), None) == 0
    out_full = capsys.readouterr().out
    assert "Ready: 0 task(s)" in out_full
    assert "WAITING FOR A SLOT: 2 task(s) (cap 4 branches at once, 4 in flight): T1.5, T1.6" in out_full
