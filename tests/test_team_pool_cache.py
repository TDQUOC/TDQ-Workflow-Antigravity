"""TDD tests for T3.1: check-cache and opt-in --reuse worktree pool in tdq_team.py."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
from argparse import Namespace
from pathlib import Path
from typing import Any

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

tdq_team = importlib.import_module("tdq_team")
so_wt = importlib.import_module("tdq_worktree_registry")

SLUG = "2026-12-04-pool-cache"
GREEN_CMD = f'"{sys.executable}" -c "pass"'
TEAM_ENV_KEYS = (
    "TDQ_MAX_PARALLEL_BRANCHES",
    "TDQ_ALLOW_DOC_ONLY_FILE_LUAT",
    "TDQ_REUSE_CHECK_CACHE",
    "TDQ_WORKTREE_DIR",
    "TDQ_PROJECT_DIR",
)


def _scrub_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove TDQ overrides and silence logs unless overridden per test."""
    for key in TEAM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TDQ_LOG", "0")


def _git(cwd: Path, *args: str) -> str:
    """Run a git command in `cwd`, asserting zero exit code."""
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"git {' '.join(args)} failed:\n{proc.stderr}\n{proc.stdout}"
    return proc.stdout.strip()


def _init_repo_with_plan(root: Path, plan_text: str) -> None:
    """Initialize a clean git repo with base commit, state, plan, and assignment map."""
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test User")
    (root / ".gitignore").write_text(".env\n.tdq-runtime/\n", encoding="utf-8")
    (root / "base.txt").write_text("base\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")

    plan_rel = Path("docs") / "tdq" / "plan" / f"{SLUG}.md"
    plan_path = root / plan_rel
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(plan_text, encoding="utf-8")

    st_path = root / "docs" / "tdq" / "state.json"
    st_path.write_text(
        json.dumps(
            {
                "active_request": SLUG,
                "lane": "full",
                "phase": "implement",
                "implement_mode": "subagent",
                "plan_approved": True,
                "plan_file": plan_rel.as_posix(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    assert tdq_team.lenh_phan_cong(str(root), Namespace()) == 0


def _default_plan() -> str:
    """Return a minimal 2-task independent plan with runnable green tests."""
    return (
        "# PLAN - pool cache\n\n## P1 - work\n"
        f"- [ ] **T1.1** (n3 e5m) Task one - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n"
        f"- [ ] **T1.2** (n3 e5m) Task two - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/b.py`\n"
    )


def _commit_in_wt(wt_path: Path, rel: str, content: str, msg: str) -> None:
    """Write a file in `wt_path` and commit it."""
    target = wt_path / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(wt_path, "add", "-A")
    _git(wt_path, "commit", "-q", "-m", msg)


def _cache_path(root: Path) -> Path:
    return root / ".tdq-runtime" / "team-check-cache" / f"{SLUG}.json"


def _pool_path(root: Path) -> Path:
    return root / ".tdq-runtime" / "worktree-pool.json"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_parser_reuse_flag_on_open_merge_clean() -> None:
    """Parser exposes --reuse on open, merge, and clean subcommands defaulting to False."""
    parser = tdq_team.build_parser()
    for sub, extra in (("open", ["T1.1"]), ("merge", ["T1.1"]), ("clean", [])):
        ns_off = parser.parse_args([sub, *extra])
        ns_on = parser.parse_args([sub, *extra, "--reuse"])
        assert ns_off.reuse is False
        assert ns_on.reuse is True


def test_duong_worktree_active_lookup_and_packet_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_duong_worktree_active resolves existing open ledger paths and falls back when missing."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())

    fallback = tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1")
    expected_default = tdq_team._duong_worktree(str(tmp_path), SLUG, "t1.1")
    assert os.path.normpath(fallback) == os.path.normpath(expected_default)

    pool_dir = tmp_path / ".tdq-worktrees" / "_pool" / "slot-1"
    pool_dir.mkdir(parents=True, exist_ok=True)
    so_wt.mo_dong(str(tmp_path), SLUG, "T1.1", f"tdq/{SLUG}/t1.1", str(pool_dir))
    resolved = tdq_team._duong_worktree_active(str(tmp_path), SLUG, "t1.1")
    assert os.path.normpath(resolved) == os.path.normpath(str(pool_dir))

    tasks = tdq_team.doc_plan(str(tmp_path / "docs" / "tdq" / "plan" / f"{SLUG}.md"))
    payload = tdq_team._build_packet_payload(str(tmp_path), SLUG, tasks[0], tasks, None)
    assert os.path.normpath(payload["prompt_fields"]["WORKTREE"]) == os.path.normpath(str(pool_dir))


def test_check_cache_write_hit_and_evict_on_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Clean check writes exact cache schema; merge hits cache without re-running Test: and evicts."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    wt = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    _commit_in_wt(wt, "src/a.py", "x = 1\n", "T1.1 work")

    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    cache = _read_json(_cache_path(tmp_path))
    assert cache["schema_version"] == 1
    entry = cache["entries"]["T1.1"]
    assert entry["passed"] is True
    assert entry["ttl_sec"] == 3600
    assert entry["branch"] == f"tdq/{SLUG}/t1.1"
    assert isinstance(entry["verified_at"], int)
    assert len(entry["test_cmd_sha"]) == 64

    called: list[str] = []
    orig_run = tdq_team.chay_test_task

    def _spy_test(*args: Any, **kwargs: Any) -> Any:
        called.append("ran")
        return orig_run(*args, **kwargs)

    monkeypatch.setattr(tdq_team, "chay_test_task", _spy_test)
    monkeypatch.setenv("TDQ_LOG", "1")
    capsys.readouterr()
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    io_res = capsys.readouterr()
    assert called == []
    assert "Check-cache HIT for T1.1: skipped duplicate Test:" in io_res.out
    assert "check-cache HIT (skipping duplicate Test:)" in io_res.err
    assert "T1.1" not in _read_json(_cache_path(tmp_path))["entries"]


def test_check_cache_dirty_worktree_and_failed_check_evict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dirty worktrees and failing checks never populate cache and evict stale entries."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    wt = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    _commit_in_wt(wt, "src/a.py", "x = 1\n", "T1.1 work")
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    assert "T1.1" in _read_json(_cache_path(tmp_path))["entries"]

    (wt / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    assert "T1.1" not in _read_json(_cache_path(tmp_path))["entries"]

    (wt / "untracked.txt").unlink()
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    assert "T1.1" in _read_json(_cache_path(tmp_path))["entries"]

    bad_cmd = f'"{sys.executable}" -c "raise SystemExit(1)"'
    plan_path = tmp_path / "docs" / "tdq" / "plan" / f"{SLUG}.md"
    plan_path.write_text(_default_plan().replace(GREEN_CMD, bad_cmd, 1), encoding="utf-8")
    assert tdq_team.lenh_phan_cong(str(tmp_path), Namespace()) == 0
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 1
    assert "T1.1" not in _read_json(_cache_path(tmp_path))["entries"]


def test_check_cache_misses_on_ttl_corrupt_and_sha_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Expired TTL, corrupt JSON, task_head_sha change, and test_cmd_sha change fail closed."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    wt1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    _commit_in_wt(wt1, "src/a.py", "a = 1\n", "T1.1")
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0

    data = _read_json(_cache_path(tmp_path))
    data["entries"]["T1.1"]["verified_at"] = int(time.time()) - 4000
    _cache_path(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    assert tdq_team._check_cache_hit(str(tmp_path), SLUG, "T1.1", f"tdq/{SLUG}/t1.1", f"tdq/{SLUG}/tich-hop", str(wt1)) is False

    _cache_path(tmp_path).write_text("{corrupt", encoding="utf-8")
    assert tdq_team._check_cache_hit(str(tmp_path), SLUG, "T1.1", f"tdq/{SLUG}/t1.1", f"tdq/{SLUG}/tich-hop", str(wt1)) is False

    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    _commit_in_wt(wt1, "src/a.py", "a = 2\n", "T1.1 v2")
    assert tdq_team._check_cache_hit(str(tmp_path), SLUG, "T1.1", f"tdq/{SLUG}/t1.1", f"tdq/{SLUG}/tich-hop", str(wt1)) is False

    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    plan_path = tmp_path / "docs" / "tdq" / "plan" / f"{SLUG}.md"
    plan_path.write_text(_default_plan().replace('-c "pass"', '-c "assert True"', 1), encoding="utf-8")
    assert tdq_team.lenh_phan_cong(str(tmp_path), Namespace()) == 0
    assert tdq_team._check_cache_hit(str(tmp_path), SLUG, "T1.1", f"tdq/{SLUG}/t1.1", f"tdq/{SLUG}/tich-hop", str(wt1)) is False


def test_check_cache_misses_on_opt_out_and_integration_tip_advance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TDQ_REUSE_CHECK_CACHE=0 and prior merge advancing integration_tip_sha rerun Test:."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.2", reuse=False)) == 0
    wt1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    wt2 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.2"))
    _commit_in_wt(wt1, "src/a.py", "a = 1\n", "T1.1")
    _commit_in_wt(wt2, "src/b.py", "b = 1\n", "T1.2")
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.1")) == 0
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.2")) == 0

    runs = {"n": 0}
    orig_run = tdq_team.chay_test_task

    def _spy(*args: Any, **kwargs: Any) -> Any:
        runs["n"] += 1
        return orig_run(*args, **kwargs)

    monkeypatch.setattr(tdq_team, "chay_test_task", _spy)
    monkeypatch.setenv("TDQ_REUSE_CHECK_CACHE", "0")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    assert runs["n"] == 1

    monkeypatch.delenv("TDQ_REUSE_CHECK_CACHE", raising=False)
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.2", reuse=False)) == 0
    assert runs["n"] == 2


def test_pool_reuse_open_merge_open_and_ledger_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--reuse allocates pool slot, detaches/frees on merge --reuse, and reuses slot-1 for next task."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    slot1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    assert "_pool" in slot1.parts and slot1.name == "slot-1"
    ledger = so_wt.doc(str(tmp_path))["dong"]
    assert sorted(ledger[0].keys()) == sorted(so_wt.TRUONG)
    assert _read_json(_pool_path(tmp_path))["slots"][0]["status"] == "in_use"

    _commit_in_wt(slot1, "src/a.py", "a = 1\n", "T1.1 commit")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    pool_after_merge = _read_json(_pool_path(tmp_path))["slots"]
    assert len(pool_after_merge) == 1
    assert pool_after_merge[0]["status"] == "free"
    assert pool_after_merge[0]["slug"] == ""
    assert pool_after_merge[0]["ma_task"] == ""
    assert pool_after_merge[0]["nhanh"] == ""
    assert slot1.is_dir()

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0
    slot_for_t2 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.2"))
    assert os.path.normpath(str(slot_for_t2)) == os.path.normpath(str(slot1))
    assert _read_json(_pool_path(tmp_path))["slots"][0]["status"] == "in_use"
    assert _read_json(_pool_path(tmp_path))["slots"][0]["ma_task"] == "T1.2"

    _commit_in_wt(slot_for_t2, "src/b.py", "b = 2\n", "T1.2 commit")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.2", reuse=False)) == 0
    assert not slot1.is_dir()
    assert _read_json(_pool_path(tmp_path))["slots"] == []


def test_pool_quarantines_env_and_dirty_slots_without_resetting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Blocked free or in-use slots (.env/dirty) become quarantined untouched; clean slot-2 opens."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    slot1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    _commit_in_wt(slot1, "src/a.py", "a = 1\n", "T1.1 commit")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0

    (slot1 / ".env").write_text("SECRET=keep\n", encoding="utf-8")
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0
    slot2 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.2"))
    assert slot2.name == "slot-2"
    assert (slot1 / ".env").read_text(encoding="utf-8") == "SECRET=keep\n"
    slots = {s["slot_id"]: s for s in _read_json(_pool_path(tmp_path))["slots"]}
    assert slots["slot-1"]["status"] == "quarantined"
    assert slots["slot-2"]["status"] == "in_use"

    _commit_in_wt(slot2, "src/b.py", "b = 2\n", "T1.2 commit")
    (slot2 / ".env").write_text("SECRET=t2\n", encoding="utf-8")
    capsys.readouterr()
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0
    assert "NOT CLEANED UP YET" in capsys.readouterr().out
    assert (slot2 / ".env").read_text(encoding="utf-8") == "SECRET=t2\n"
    slots_after = {s["slot_id"]: s for s in _read_json(_pool_path(tmp_path))["slots"]}
    assert slots_after["slot-2"]["status"] == "quarantined"


def test_sweep_clean_and_clean_reclaim_free_slots_and_preserve_quarantined(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """sweep --clean and clean reclaim clean/missing pool slots while preserving .env slots."""
    _scrub_env(monkeypatch)
    plan = (
        "# PLAN - pool sweep\n\n## P1 - work\n"
        f"- [ ] **T1.1** (n3 e5m) Task 1 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n"
        f"- [ ] **T1.2** (n3 e5m) Task 2 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/b.py`\n"
        f"- [ ] **T1.3** (n3 e5m) Task 3 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/c.py`\n"
    )
    _init_repo_with_plan(tmp_path, plan)

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    slot1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    _commit_in_wt(slot1, "src/a.py", "a = 1\n", "T1.1")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    (slot1 / ".env").write_text("KEEP=1\n", encoding="utf-8")

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0
    slot2 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.2"))
    _commit_in_wt(slot2, "src/b.py", "b = 1\n", "T1.2")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.3", reuse=True)) == 0
    slot3 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.3"))
    _commit_in_wt(slot3, "src/c.py", "c = 1\n", "T1.3")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.3", reuse=True)) == 0

    assert tdq_team.lenh_soat(str(tmp_path), Namespace(don=False)) == 0
    assert slot2.is_dir()

    capsys.readouterr()
    assert tdq_team.lenh_soat(str(tmp_path), Namespace(don=True)) == 1
    out = capsys.readouterr().out
    assert "NOT CLEANED UP YET" in out
    assert not slot2.is_dir() and not slot3.is_dir()
    assert (slot1 / ".env").read_text(encoding="utf-8") == "KEEP=1\n"
    rem = _read_json(_pool_path(tmp_path))["slots"]
    assert [s["slot_id"] for s in rem] == ["slot-1"]
    assert rem[0]["status"] == "quarantined"

    (slot1 / ".env").unlink()
    assert tdq_team.lenh_don(str(tmp_path), Namespace(task=None, reuse=True)) == 0
    assert not slot1.is_dir()
    assert _read_json(_pool_path(tmp_path))["slots"] == []


def test_worktree_pool_default_config_enables_pooling_without_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """team.worktree_pool_default=true activates pool reuse even when --reuse flag is omitted."""
    _scrub_env(monkeypatch)
    _init_repo_with_plan(tmp_path, _default_plan())
    cfg_path = tmp_path / "docs" / "tdq" / "config.json"
    cfg_path.write_text(json.dumps({"team": {"worktree_pool_default": True}}), encoding="utf-8")

    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    slot1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    assert "_pool" in slot1.parts
    _commit_in_wt(slot1, "src/a.py", "a = 1\n", "T1.1")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=False)) == 0
    assert _read_json(_pool_path(tmp_path))["slots"][0]["status"] == "free"


def test_pool_fail_closed_out_of_bounds_and_kiem_conflict_evict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pool rejects corrupt JSON & outside-_pool slots untouched; lenh_kiem evicts cache on CONFLICT."""
    _scrub_env(monkeypatch)
    plan = (
        "# PLAN - pool security\n\n## P1 - work\n"
        f"- [ ] **T1.1** (e5m) Task 1 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n"
        f"- [ ] **T1.2** (e5m) Task 2 - Test: `{GREEN_CMD}`\n"
        "  - Cham: `src/a.py`\n"
    )
    _init_repo_with_plan(tmp_path, plan)

    # 1. Corrupt worktree-pool.json must fail closed and preserve file contents
    pool_file = _pool_path(tmp_path)
    pool_file.parent.mkdir(parents=True, exist_ok=True)
    pool_file.write_text("{corrupt-json", encoding="utf-8")
    with pytest.raises(tdq_team.LoiLuat):
        tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=True))
    assert pool_file.read_text(encoding="utf-8") == "{corrupt-json"

    # 2. Clean victim worktree outside _pool must never be reset/checked out as a pool slot
    victim = tmp_path.parent / f"{tmp_path.name}_victim_wt"
    subprocess.run(["git", "-C", str(tmp_path), "branch", "victim-branch", "HEAD"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "worktree", "add", str(victim), "victim-branch"], check=True)
    pool_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "slots": [
                    {
                        "slot_id": "slot-victim",
                        "path": str(victim),
                        "status": "free",
                        "slug": "",
                        "ma_task": "",
                        "nhanh": "",
                        "updated_at": "2026-12-04T00:00:00",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    wt_t1 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.1"))
    assert wt_t1.name == "slot-1"
    victim_head = subprocess.check_output(
        ["git", "-C", str(victim), "rev-parse", "--abbrev-ref", "HEAD"],
        text=True,
        encoding="utf-8",
    ).strip()
    assert victim_head == "victim-branch"
    slots = {s["slot_id"]: s for s in _read_json(pool_file)["slots"]}
    assert slots["slot-victim"]["status"] == "quarantined"

    # 3. Clean merge via T1.1? Actually seed T1.2 check cache, create integration conflict, verify lenh_kiem evicts cache
    assert tdq_team.lenh_mo(str(tmp_path), Namespace(task="T1.2", reuse=True)) == 0
    wt_t2 = Path(tdq_team._duong_worktree_active(str(tmp_path), SLUG, "T1.2"))
    _commit_in_wt(wt_t2, "src/a.py", "line = 't2'\n", "T1.2 commit")
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.2")) == 0
    cache_file = tmp_path / ".tdq-runtime" / "team-check-cache" / f"{SLUG}.json"
    assert "T1.2" in _read_json(cache_file)["entries"]
    # Land conflicting change via T1.1 onto integration branch
    _commit_in_wt(wt_t1, "src/a.py", "line = 't1'\n", "T1.1 commit")
    assert tdq_team.lenh_hop(str(tmp_path), Namespace(task="T1.1", reuse=True)) == 0
    assert tdq_team.lenh_kiem(str(tmp_path), Namespace(task="T1.2")) == 1
    assert "T1.2" not in _read_json(cache_file)["entries"]


def test_sweep_force_clean_parser_flags_and_registry_recommendation() -> None:
    """sweep exposes --force-clean/--don-manh flags and LY_DO_CHAN suggests safe sweep."""
    parser = tdq_team.build_parser()
    ns_off = parser.parse_args(["sweep", "--clean"])
    ns_fc = parser.parse_args(["sweep", "--clean", "--force-clean"])
    ns_dm = parser.parse_args(["sweep", "--don", "--don-manh"])
    assert getattr(ns_off, "don_manh", True) is False
    assert ns_fc.don_manh is True
    assert ns_dm.don_manh is True
    opts = so_wt.LY_DO_CHAN["bo-qua"]["phuong_an"]
    assert "sweep --clean --force-clean" in opts[0]["lenh"]
    assert len(opts) >= 2


def test_run_shell_test_command_windows_cmd_quotes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows shell test helper must pass raw `cmd /d /s /c "..."` with shell=False for >=2 quoted tokens."""
    seen: list[tuple[object, dict]] = []

    def _fake_sub(cmd, **kw):
        seen.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(tdq_team.os, "name", "nt")
    monkeypatch.setattr(tdq_team.tdq_ten_lenh, "chay_subprocess", _fake_sub)
    cmd = '"C:\\Program Files\\Python312\\python.exe" -c "print(1)"'
    tdq_team._run_shell_test_command(cmd, str(tmp_path), {"COMSPEC": "C:\\Program Files\\cmd.exe"}, 10)
    assert len(seen) == 1
    passed_cmd, passed_kw = seen[0]
    assert passed_kw.get("shell") is False
    assert isinstance(passed_cmd, str)
    assert passed_cmd == f'"C:\\Program Files\\cmd.exe" /d /s /c "{cmd}"'

