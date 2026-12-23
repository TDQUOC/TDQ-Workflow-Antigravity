#!/usr/bin/env python3
"""Weigh mode `main` against team mode (subagent) in numbers, not in feelings.

Four sub-commands:
    dung-plan  — generate a sample TDQ plan: N tasks, adjustable file overlap and dependencies
    thuc-do    — build a temp git repo, run a full `tdq_team.py` round, time it, write JSON
    mo-phong   — compute T_main and T_team for one plan, print the comparison table
    quet       — sweep the splittable ratio 0→100%, point out where the winner flips

Why it is separate from `tdq_team.py`: this is a MEASURING tool, not a tool doing real work.
It may only read the wave-splitting rule of `tdq_team.py`, never copy it — a copy measures
a model different from the thing actually running.

Formula (§3 of the spec of request 2026-08-17-2001-smoke-test-main-vs-doi):

        T_main = Σ(every task) t_task + n_task × t_tick
        T_team = Σ(each wave) [ t_phat + max(t_task in the wave) + t_kiem + t_hop ] + t_don
                          + max(0, Σ t_task(tu_lam) − Σ_wave max(t_task))

Every constant must come from a real measurement file. A missing file or missing constant
is an ERROR — no defaults, because one invented constant makes the whole table meaningless.

Exit code: 0 = fine · 1 = missing facts / rule broken · 2 = wrong usage.
Env: TDQ_LOG=0 mutes the log.
"""
from __future__ import annotations

import argparse
import inspect
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS_DIR)
import tdq_config  # noqa: E402
import tdq_state  # noqa: E402
import tdq_team  # noqa: E402
import tdq_ten_lenh  # noqa: E402

GIT_TIMEOUT = 120
# The six constants of the formula. One missing means no computation unless `--mac-dinh` is passed.
HANG_SO = ("t_task", "t_tick", "t_phat", "t_kiem", "t_hop", "t_don")
# Built-in calibrated defaults from docs/tdq/bench/2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json;
# used ONLY when the user explicitly passes `--mac-dinh`.
MAC_DINH_HANG_SO = {
    "t_task": 122.16,
    "t_tick": 0.000277,
    "t_phat": 0.448494,
    "t_kiem": 0.097,
    "t_hop": 0.171,
    "t_don": 0.110825,
}
# The two OPTIONAL keys of mode `codex`. Optional on purpose: every measurement file written
# before this mode existed lacks them, and an old measurement must not expire merely because a
# new mode arrived. Key missing → drop the `codex` column with a reason, never guess the number.
# `t_codex_khoi_dong` is the FIXED startup cost of each `codex exec` turn, measured at ~5s; it
# has to live in the measurement file rather than be hardcoded, per the no-invented-constants law.
HANG_SO_CODEX = ("t_codex", "t_codex_khoi_dong")
HANG_SO_SWARM = ("t_swarm_spawn", "t_bg_wait", "t_swarm_land")
MAC_DINH_SWARM_HANG_SO = {
    "t_swarm_spawn": 0.45,
    "t_bg_wait": 0.08,
    "t_swarm_land": 0.25,
}
NGUON_HOP_LE = ("that", "stub")
SO_MAU_TOI_THIEU = 3


class LoiThieuSo(Exception):
    """Missing a real number to compute with — exit 1, with the command that measures it."""


# --------------------------------------------------------------- log service
def _log_enabled():
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message):
    """Log service: one ISO-timestamped line on stderr. Muted with TDQ_LOG=0."""
    if _log_enabled():
        print(f"[{datetime.now().isoformat(timespec='seconds')}] {message}",
              file=sys.stderr)


def _loi(message):
    print(message, file=sys.stderr)


# --------------------------------------------------- generate a sample plan
FILE_CHUNG = "src/chung.py"


def sinh_plan(so_task, chong=0.0, phu_thuoc=0, ngay=None, phase=1):
    """Returns (the plan text, the number of file-overlapping task pairs).

    `chong` is the share of tasks crowded into the SAME file `src/chung.py`. That is the real
    shape of a plan that is hard to split: tasks editing one module have to queue up. The
    number of overlapping pairs is therefore 2-combinations of the crowded task count.
    """
    if so_task < 1:
        raise LoiThieuSo("--task must be ≥ 1.")
    if not 0.0 <= chong <= 1.0:
        raise LoiThieuSo("--chong must lie in [0, 1].")
    if phu_thuoc < 0 or phu_thuoc >= so_task:
        raise LoiThieuSo("--phu-thuoc must be ≥ 0 and smaller than the task count.")
    so_chong = round(chong * so_task)
    so_cap = so_chong * (so_chong - 1) // 2
    ngay = ngay or date.today().isoformat()
    dong = [
        f"# PLAN — Plan mẫu đo benchmark ({so_task} task)",  # i18n-allow
        "",
        f"Ngày: {ngay} · Sinh bằng lệnh `dung-plan` của `scripts/tdq_bench.py`. "  # i18n-allow
        "Đây là bài thi, không phải việc thật.",  # i18n-allow
        "Soul: chất lượng > runtime > context cost · luật gốc: "  # i18n-allow
        "skills/tdq-deep/references/soul.md",
        f"Mode thực thi: subagent — plan mẫu dựng để đo, không thi hành. "  # i18n-allow
        f"Tham số: chồng {chong}, phụ thuộc {phu_thuoc}.",  # i18n-allow
        "Trạng thái plan: MẪU (không duyệt, không thi hành)",  # i18n-allow
        "",
        f"## P{phase} — Việc mẫu",  # i18n-allow
        "",
    ]
    for i in range(1, so_task + 1):
        ma = f"T{phase}.{i}"
        duong = FILE_CHUNG if i <= so_chong else f"src/mo_dun_{i:02d}.py"
        viec = f"Việc mẫu số {i}"  # i18n-allow
        if i > so_task - phu_thuoc and i > 1:
            viec += f", nối tiếp T{phase}.{i - 1}"  # i18n-allow
        dong.append(f"- [ ] **{ma}** (n3 e10m) {viec} — Test: `true`")  # i18n-allow
        dong.append(f"  - Chạm: `{duong}`")  # i18n-allow
    dong += [
        "",
        f"**Xong P{phase} khi**: mọi task mẫu tick xong.",  # i18n-allow
        "",
        "## Definition of Done",
        "",
        f"1. {so_task} task đều tick `[x]`.",  # i18n-allow
        f"2. Số cặp task chồng file đúng bằng {so_cap}.",  # i18n-allow
        "",
    ]
    return "\n".join(dong), so_cap


def _tasks_tu_van_ban(van_ban):
    """Read the plan from a string with tdq_team's OWN reader (never copy the rule)."""
    with tempfile.TemporaryDirectory() as tmp:
        duong = os.path.join(tmp, "plan.md")
        with open(duong, "w", encoding="utf-8") as f:
            f.write(van_ban)
        return tdq_team.doc_plan(duong)


def dem_cap_chong(tasks):
    """The number of (unordered) task pairs sharing at least one file."""
    cap = 0
    for i, a in enumerate(tasks):
        for b in tasks[i + 1:]:
            if set(a.vung_file) & set(b.vung_file):
                cap += 1
    return cap


# --------------------------------------------------------------- constants
def _thong_ke(mau, nguon, cach_do="may", mau_may=None):
    """cach_do: "may" = this script timed it · "nhap-tay" = a human number via --mau-that.

    Keep `mau_may` even when a hand-entered number OVERRIDES the machine one: losing the
    machine sample leaves no way to judge whether the hand-entered number is sane.
    """
    rec = {
        "giay": round(statistics.fmean(mau), 6),
        "so_mau": len(mau),
        "do_tan": round(statistics.pstdev(mau), 6) if len(mau) > 1 else 0.0,
        "nguon": nguon,
        "cach_do": cach_do,
        "mau": [round(x, 6) for x in mau],
    }
    if mau_may:
        rec["mau_may"] = [round(x, 6) for x in mau_may]
    return rec


def nap_hang_so(duong):
    """dict name → seconds. A missing file or a missing constant raises LoiThieuSo."""
    if not duong:
        raise LoiThieuSo(
            "No measurement file given. Add --thuc-do <file.json>, or measure first: "
            "python3 scripts/tdq_bench.py calibrate --ra docs/tdq/bench/<slug>-thuc-do.json")
    if not os.path.isfile(duong):
        raise LoiThieuSo(
            f"Measurement file missing: {duong}. No real numbers means NO simulation — "
            f"run: python3 scripts/tdq_bench.py calibrate --ra {duong}")
    try:
        with open(duong, encoding="utf-8") as f:
            du_lieu = json.load(f)
    except (ValueError, UnicodeDecodeError) as loi:
        raise LoiThieuSo(f"Measurement file broken ({duong}): {loi}. Measure again with thuc-do.")
    bang = du_lieu.get("hang_so")
    if not isinstance(bang, dict):
        raise LoiThieuSo(f"Measurement file {duong} has no \"hang_so\" section.")
    thieu = [ten for ten in HANG_SO if ten not in bang]
    if thieu:
        raise LoiThieuSo(
            f"Measurement file {duong} is missing constant(s): {', '.join(thieu)}. "
            f"Measure again: python3 scripts/tdq_bench.py calibrate --ra {duong}")
    return {ten: _doc_mot_hang_so(bang[ten], ten, duong) for ten in HANG_SO}


def _doc_mot_hang_so(rec, ten, duong):
    """One constant -> seconds. Every failure mode is a LoiThieuSo carrying the re-measure command."""
    if not isinstance(rec, dict) or "giay" not in rec:
        raise LoiThieuSo(f"Constant {ten} in {duong} has no \"giay\" field.")
    try:
        giay = float(rec["giay"])
    except (TypeError, ValueError):
        raise LoiThieuSo(
            f"Constant {ten} in {duong} has giay = {rec['giay']!r}, which is not a number. "
            f"Measure again: python3 scripts/tdq_bench.py calibrate --ra {duong}")
    if not giay > 0 or giay != giay or giay == float("inf"):
        raise LoiThieuSo(
            f"Constant {ten} in {duong} is {giay} — a duration must be a positive finite "
            f"number. Measure again: python3 scripts/tdq_bench.py calibrate --ra {duong}")
    # This gate must lock at the READING end, not only at the writing end: the file can be
    # hand-edited after it was written, and the simulation would believe it on sight.
    so_mau = rec.get("so_mau")
    if not isinstance(so_mau, int) or so_mau < SO_MAU_TOI_THIEU:
        raise LoiThieuSo(
            f"Constant {ten} in {duong} only carries so_mau = {so_mau!r}, at least "
            f"{SO_MAU_TOI_THIEU} are needed. Measure again: python3 scripts/tdq_bench.py calibrate "
            f"--ra {duong}")
    return giay


def nap_hang_so_codex(duong):
    """-> (dict of both keys, "") when fully declared · (None, reason) when not declared.

    The two exits are different things and must never be blended: NOT declaring is normal
    (return None plus the sentence saying why the column is dropped), while declaring it
    WRONG — a negative number, too few samples, half a declaration — is a loud error.
    Swallowing a broken key as "not declared" means the user edited the wrong file and
    never finds out.
    """
    try:
        with open(duong, encoding="utf-8") as f:
            bang = (json.load(f) or {}).get("hang_so") or {}
    except (OSError, ValueError, UnicodeDecodeError):
        return None, f"cannot read the Codex constants from {duong}"
    co = [ten for ten in HANG_SO_CODEX if ten in bang]
    if not co:
        return None, (f"{duong} carries no Codex constant ({', '.join(HANG_SO_CODEX)}) — "
                      f"measure them first: python3 scripts/tdq_bench.py calibrate --ra {duong}")
    thieu = [ten for ten in HANG_SO_CODEX if ten not in bang]
    if thieu:
        return None, (f"{duong} declares Codex only halfway: missing {', '.join(thieu)}. "
                      f"A half-declared mode is not simulated — no number is invented for it.")
    return {ten: _doc_mot_hang_so(bang[ten], ten, duong) for ten in HANG_SO_CODEX}, ""


def nap_hang_so_swarm(duong):
    """-> (dict of swarm/bg keys, "") when fully declared · (None, reason) when absent."""
    try:
        with open(duong, encoding="utf-8") as f:
            bang = (json.load(f) or {}).get("hang_so") or {}
    except (OSError, ValueError, UnicodeDecodeError):
        return None, f"cannot read the Swarm constants from {duong}"
    co = [ten for ten in HANG_SO_SWARM if ten in bang]
    if not co:
        return None, (
            f"{duong} carries no Swarm/bg constant ({', '.join(HANG_SO_SWARM)}) — "
            f"measure them first: python3 scripts/tdq_bench.py calibrate --swarm --ra {duong}"
        )
    thieu = [ten for ten in HANG_SO_SWARM if ten not in bang]
    if thieu:
        return None, (
            f"{duong} declares Swarm constants only halfway: missing {', '.join(thieu)}."
        )
    return {ten: _doc_mot_hang_so(bang[ten], ten, duong) for ten in HANG_SO_SWARM}, ""


# --------------------------------------------------------------- simulation
class KetQua:
    """Result of simulating one plan: every number needed to print and hand-check the table."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


def _wave_t_hop(wave_tasks, hs):
    """Return 0.0 merge cost when all tasks in a wave skip worktrees (`worktree_required is False`)."""
    if wave_tasks and all(getattr(t, "worktree_required", True) is False for t in wave_tasks):
        return 0.0
    return hs["t_hop"]


def _resolve_project_root(plan_path=None, project_root=None):
    """Resolve nearest project root from explicit root, plan path ancestors, or tdq_team."""
    if project_root:
        return str(project_root)
    if plan_path:
        start = Path(plan_path).resolve().parent
        for anc in (start, *start.parents):
            if (anc / "docs" / "tdq" / "config.json").is_file() or (anc / "tdq-config.json").is_file() or (anc / ".git").exists():
                return str(anc)
    return tdq_team._project_dir()


def _resolve_team_settings(project_root=None):
    """Read team.max_parallel_branches, team.tcas_mode, and allow_doc_only_file_luat."""
    cfg = tdq_config.resolve_team_config(project_root)
    cap = max(1, int(cfg.get("max_parallel_branches", tdq_team.TRAN_SONG_SONG)))
    tcas_mode = str(cfg.get("tcas_mode", "symbol") or "symbol")
    allow_doc_only = bool(cfg.get("allow_doc_only_file_luat", True))
    return cap, tcas_mode, allow_doc_only


def _is_hooks_luat_path(duong):
    """True when `duong` targets `hooks/` or `hooks.json`."""
    norm, escaped = tdq_team._canonicalize_luat_path(duong)
    if escaped or not norm:
        return False
    parts = norm.split("/")
    return "hooks" in parts or parts[-1] == "hooks.json"


def _decide_task_for_bench(task, tasks, allow_doc_only=True, swarm_hooks=False, swarm=False):
    """Wrap `tdq_team.quyet_dinh_task`, optionally enabling Swarm branch isolation."""
    if swarm:
        return tdq_team.quyet_dinh_task(
            task, tasks, allow_doc_only=allow_doc_only, swarm_mode=True
        )
    dec = tdq_team.quyet_dinh_task(task, tasks, allow_doc_only=allow_doc_only)
    if not swarm_hooks or dec != ("tu_lam", "file-luat"):
        return dec
    only_hooks_or_doc = all(
        (not tdq_team._la_file_luat(d))
        or _is_hooks_luat_path(d)
        or (allow_doc_only and tdq_team._is_doc_only_luat_path(d))
        for d in task.vung_file
    )
    if not only_hooks_or_doc:
        return dec
    if not any(tdq_team.doc_phu_thuoc(tasks).values()) and tdq_team._has_unfinished_prose_ref(task, tasks):
        return "tu_lam", "phu-thuoc"
    return "giao", ""


def _task_duration_seconds(task, default_seconds):
    """Use per-task `(eNm)` via `tdq_team._phut_uoc_luong` when present, else `t_task`."""
    lines = getattr(task, "text", ()) or ()
    if any(tdq_team._UOC_LUONG.search(dong) for dong in lines):
        return float(tdq_team._phut_uoc_luong(task)) * 60.0
    return float(default_seconds)


def _call_chia_dot(tasks, quyet, project_root, tcas_mode):
    """Invoke `tdq_team.chia_dot`, forwarding `project_root` and `tcas_mode` when supported."""
    params = inspect.signature(tdq_team.chia_dot).parameters
    has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    kw = {}
    if has_kw or "project_root" in params:
        kw["project_root"] = project_root
    if has_kw or "tcas_mode" in params:
        kw["tcas_mode"] = tcas_mode
    return tdq_team.chia_dot(tasks, quyet, **kw)


def _build_queue_prereqs(tasks, quyet, task_durs, phu_thuoc):
    """Split assigned vs leader tasks and compute dependency prerequisites for Ready-Queue."""
    giao = [t for t in tasks if quyet[t.ma][0] == "giao"]
    tu_lam = [t for t in tasks if quyet[t.ma][0] == "tu_lam"]
    giao_ids = {t.ma for t in giao}
    tu_lam_done, t_cur = {}, 0.0
    for t in tu_lam:
        t_cur += task_durs[t.ma]
        tu_lam_done[t.ma] = t_cur
    has_deps = any(phu_thuoc.values())
    giao_prereqs, tu_lam_wait = {}, {}
    if has_deps:
        for t in giao:
            deps = phu_thuoc.get(t.ma, ())
            giao_prereqs[t.ma] = {d for d in deps if d in giao_ids}
            tu_lam_wait[t.ma] = max((tu_lam_done.get(d, 0.0) for d in deps if d not in giao_ids), default=0.0)
    else:
        ranks = {t.ma: tdq_team._khoa_phase(t.phase) for t in giao}
        for t in giao:
            r = ranks[t.ma]
            giao_prereqs[t.ma] = {o.ma for o in giao if ranks[o.ma] < r}
            tu_lam_wait[t.ma] = 0.0
    return giao, tu_lam, giao_prereqs, tu_lam_wait


def _collides_any(task, peers, project_root, task_syms, tcas_mode):
    """True when `task` collides with any peer via file overlap or TCAS."""
    syms_b = task_syms.get(task.ma)
    for peer in peers:
        hit, _ = tdq_team.detect_tcas_collision(
            peer.vung_file, task.vung_file, project_root,
            syms_a=task_syms.get(peer.ma), syms_b=syms_b, tcas_mode=tcas_mode,
        )
        if hit:
            return True
    return False


def _schedule_ready_queue(tasks, quyet, task_durs, he_so_agent, project_root, cap, tcas_mode):
    """Simulate Ready-Queue slot backfill up to `cap`, honoring dependencies and TCAS."""
    phu_thuoc = tdq_team.doc_phu_thuoc(tasks)
    giao, tu_lam, giao_prereqs, tu_lam_wait = _build_queue_prereqs(tasks, quyet, task_durs, phu_thuoc)
    if not giao:
        return [], 0.0, tu_lam
    b_levels = tdq_team.b_level(tasks, phu_thuoc)
    task_syms = {t.ma: tdq_team._extract_task_mutated_symbols(t) for t in tasks}
    order_idx = {t.ma: idx for idx, t in enumerate(giao)}
    pending, running, done_at, batches, clock = list(giao), [], {}, [], 0.0
    while pending or running:
        still = []
        for end_t, t in running:
            if end_t <= clock + 1e-9:
                done_at[t.ma] = end_t
            else:
                still.append((end_t, t))
        running = still
        slots = max(0, cap - len(running))
        ready = [t for t in pending if all(d in done_at for d in giao_prereqs[t.ma]) and tu_lam_wait[t.ma] <= clock + 1e-9]
        ready.sort(key=lambda t: (-b_levels.get(t.ma, 0), order_idx[t.ma]))
        launched = []
        for t in ready:
            if len(launched) >= slots:
                break
            if not _collides_any(t, [r[1] for r in running] + launched, project_root, task_syms, tcas_mode):
                launched.append(t)
                running.append((clock + task_durs[t.ma] * he_so_agent, t))
                pending.remove(t)
        if launched:
            batches.append(launched)
        ready_future = [tu_lam_wait[t.ma] for t in pending if tu_lam_wait[t.ma] > clock + 1e-9 and all(d in done_at for d in giao_prereqs[t.ma])]
        next_events = [end_t for end_t, _ in running] + (ready_future if len(running) < cap else [])
        if next_events:
            clock = min(next_events)
        elif pending:
            giao_prereqs[pending[0].ma].clear()
    return batches, max(done_at.values(), default=0.0), tu_lam


def _compute_swarm_bg_metrics(so_giao, batches, hs, hs_swarm, tong_max, chen):
    """Compute Swarm branch-worker & non-blocking background lifecycle latencies."""
    if not hs_swarm:
        return {
            "t_swarm": None,
            "swarm_spawn_s": None,
            "bg_wait_s": None,
            "swarm_land_s": None,
            "swarm_overhead": None,
            "bg_tasks": so_giao,
            "bg_waves": len(batches),
        }
    spawn_s = so_giao * hs_swarm["t_swarm_spawn"]
    bg_wait_s = len(batches) * hs_swarm["t_bg_wait"]
    land_s = (
        sum(hs["t_kiem"] + _wave_t_hop(w, hs) for w in batches)
        + so_giao * hs_swarm["t_swarm_land"]
        + (hs["t_don"] if batches else 0.0)
    )
    overhead = spawn_s + bg_wait_s + land_s
    return {
        "t_swarm": overhead + tong_max + chen,
        "swarm_spawn_s": spawn_s,
        "bg_wait_s": bg_wait_s,
        "swarm_land_s": land_s,
        "swarm_overhead": overhead,
        "bg_tasks": so_giao,
        "bg_waves": len(batches),
    }


def mo_phong_tasks(
    tasks, hs, he_so_agent=1.0, hs_codex=None,
    *, project_root=None, cap=None, tcas_mode=None, swarm_hooks=False,
    hs_swarm=None, swarm=False,
):
    """Simulate main vs team/swarm execution using `(eNm)`, Ready-Queue `cap`, and 1x setup fee."""
    if not tasks:
        raise LoiThieuSo("The plan holds no readable task.")
    if not he_so_agent > 0:
        raise LoiThieuSo("--he-so-agent must be a positive number (1.0 = as fast as the leader).")
    root = _resolve_project_root(project_root=project_root)
    cfg_cap, cfg_tcas, allow_doc_only = _resolve_team_settings(root)
    eff_cap = max(1, int(cap)) if cap is not None else cfg_cap
    eff_tcas = str(tcas_mode or cfg_tcas)
    quyet = {
        t.ma: _decide_task_for_bench(
            t, tasks, allow_doc_only=allow_doc_only, swarm_hooks=swarm_hooks, swarm=swarm
        )
        for t in tasks
    }
    _call_chia_dot(tasks, quyet, root, eff_tcas)
    task_durs = {t.ma: _task_duration_seconds(t, hs["t_task"]) for t in tasks}
    batches, tong_max, tu_lam = _schedule_ready_queue(
        tasks, quyet, task_durs, he_so_agent, root, eff_cap, eff_tcas
    )
    n = len(tasks)
    so_giao = n - len(tu_lam)
    t_main = sum(task_durs.values()) + n * hs["t_tick"]
    phi_dot = (hs["t_phat"] if batches else 0.0) + sum(
        hs["t_kiem"] + _wave_t_hop(wave_tasks, hs) for wave_tasks in batches
    )
    chen = max(0.0, sum(task_durs[t.ma] for t in tu_lam) - tong_max)
    t_doi = phi_dot + tong_max + (hs["t_don"] if batches else 0.0) + chen
    t_doi_kem_tick = t_doi + n * hs["t_tick"]
    t_codex = None
    if hs_codex:
        t_codex = n * (hs_codex["t_codex"] + hs_codex["t_codex_khoi_dong"]) + n * hs["t_tick"]
    swarm_stats = _compute_swarm_bg_metrics(so_giao, batches, hs, hs_swarm, tong_max, chen)
    thang = "đội" if t_doi < t_main else ("main" if t_doi > t_main else "hoà")  # i18n-allow
    if t_codex is not None and t_codex < min(t_main, t_doi):
        thang = "codex"
    if swarm_stats["t_swarm"] is not None:
        best_other = min([v for v in (t_main, t_doi, t_codex) if v is not None])
        if swarm_stats["t_swarm"] < best_other:
            thang = "swarm"
    return KetQua(
        so_task=n, so_giao=so_giao, so_tu_lam=len(tu_lam), so_dot=len(batches),
        t_main=t_main, t_doi=t_doi, t_doi_kem_tick=t_doi_kem_tick, t_codex=t_codex,
        chen=chen, phi_dot=phi_dot, tong_max=tong_max, he_so_agent=he_so_agent,
        cap=eff_cap, tcas_mode=eff_tcas, thang=thang, **swarm_stats,
    )


def mo_phong_van_ban(
    van_ban, hs, he_so_agent=1.0, hs_codex=None,
    *, project_root=None, cap=None, tcas_mode=None, swarm_hooks=False,
    hs_swarm=None, swarm=False,
):
    return mo_phong_tasks(
        _tasks_tu_van_ban(van_ban), hs, he_so_agent, hs_codex,
        project_root=project_root, cap=cap, tcas_mode=tcas_mode,
        swarm_hooks=swarm_hooks, hs_swarm=hs_swarm, swarm=swarm,
    )


def _phut(giay):
    return f"{giay / 60:.1f}"


# --------------------------------------------------- real measurement (temp repo)
def _git(cwd, *args, check=True):
    proc = subprocess.run(["git", "-C", cwd, *args], capture_output=True,
                          encoding="utf-8", text=True, errors="replace", timeout=GIT_TIMEOUT)
    if check and proc.returncode != 0:
        raise LoiThieuSo(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def _team(repo, *args, wt=None):
    """Run tdq_team.py on the temp repo. Returns (seconds, returncode, stdout)."""
    env = dict(os.environ, TDQ_PROJECT_DIR=repo, TDQ_LOG="0", PYTHONDONTWRITEBYTECODE="1")
    if wt:
        env["TDQ_WORKTREE_DIR"] = wt
    bat_dau = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", os.path.join(SCRIPTS_DIR, "tdq_team.py"), *args],
        capture_output=True,
        encoding="utf-8", errors="replace", text=True, timeout=GIT_TIMEOUT, env=env)
    return time.perf_counter() - bat_dau, proc.returncode, proc.stdout + proc.stderr


def _dung_repo_tam(goc, slug, so_task):
    """Temp git repo + sample plan + state — enough for tdq_team.py to really run on it."""
    repo = os.path.join(goc, "repo")
    os.makedirs(os.path.join(repo, "docs", "tdq", "plan"))
    os.makedirs(os.path.join(repo, "src"))
    _git_init(repo)
    van_ban, _ = sinh_plan(so_task, chong=0.0)
    rel = os.path.join("docs", "tdq", "plan", f"{slug}.md")
    with open(os.path.join(repo, rel), "w", encoding="utf-8") as f:
        f.write(van_ban)
    for i in range(1, so_task + 1):
        with open(os.path.join(repo, "src", f"mo_dun_{i:02d}.py"), "w",
                  encoding="utf-8") as f:
            f.write("gia_tri = 0\n")
    state = tdq_state.default_state()
    state["active_request"] = slug
    state["lane"] = "full"
    state["phase"] = "implement"
    state["plan_file"] = rel
    state["plan_approved"] = True
    state["implement_mode"] = "subagent"
    tdq_state.save(repo, state)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.email=bench@tdq", "-c", "user.name=bench",
         "commit", "-m", "plan mau")
    return repo, rel


def _git_init(repo):
    subprocess.run(["git", "init", "-q", "-b", "main", repo],
                   capture_output=True,
                   encoding="utf-8", errors="replace", text=True, timeout=GIT_TIMEOUT, check=True)
    _git(repo, "config", "user.email", "bench@tdq")
    _git(repo, "config", "user.name", "bench")


def _agent_stub(worktree, ma):
    """Play the sub-agent: edit a file in its worktree, then commit. Returns seconds.

    The stub measures only the MECHANICAL part (write file + commit). It is the floor of
    `t_task`, not the real number — the real one comes from an agent round, via --mau-that.
    """
    bat_dau = time.perf_counter()
    ten = os.path.join(worktree, "src", f"mo_dun_{int(ma.split('.')[1]):02d}.py")
    os.makedirs(os.path.dirname(ten), exist_ok=True)
    with open(ten, "w", encoding="utf-8") as f:
        f.write(f"gia_tri = {ma!r}\n")
    _git(worktree, "add", "-A")
    _git(worktree, "-c", "user.email=bench@tdq", "-c", "user.name=bench",
         "commit", "-m", f"{ma} xong")
    return time.perf_counter() - bat_dau


def _chay_task_mau(repo, wt, slug, plan_sao, so_task, mau):
    """Run stubbed tasks, check, merge, and tick in the temp bench repo."""
    for i in range(1, so_task + 1):
        ma = f"T1.{i}"
        worktree = os.path.join(wt, slug, ma.lower())
        mau["t_task"].append(_agent_stub(worktree, ma))
        for buoc, khoa, err_msg in (
            ("kiem", "t_kiem", f"kiem {ma} reported an unexpected conflict"),
            ("hop", "t_hop", f"hop {ma} failed"),
        ):
            giay, rc, ra = _team(repo, buoc, ma, wt=wt)
            if rc != 0:
                raise LoiThieuSo(f"{err_msg}: {ra.strip()}")
            mau[khoa].append(giay)
        mau["t_tick"].append(_do_tick(plan_sao, ma))


def _do_mot_luot(so_task):
    """One full measuring round in the temp repo. Returns dict constant name → samples."""
    mau = {ten: [] for ten in HANG_SO}
    goc = tempfile.mkdtemp(prefix="tdq-bench-")
    repo = None
    try:
        slug = "2026-01-01-0000-plan-mau-bench"
        repo, rel = _dung_repo_tam(goc, slug, so_task)
        wt = os.path.join(goc, "worktrees")
        # Tick is measured on a copy: `tdq_team.py` locks the map to plan sha.
        plan_sao = os.path.join(goc, "plan-tick.md")
        shutil.copyfile(os.path.join(repo, rel), plan_sao)
        chuan_bi = 0.0
        for step in ("phan-cong", "kiem-ke"):
            giay, rc, ra = _team(repo, step, wt=wt)
            if rc != 0:
                raise LoiThieuSo(f"{step} failed in the temp repo: {ra.strip()}")
            chuan_bi += giay
        phat = chuan_bi + _team(repo, "cum", wt=wt)[0]
        for i in range(1, so_task + 1):
            ma = f"T1.{i}"
            giay, rc, ra = _team(repo, "mo", ma, wt=wt)
            if rc != 0:
                raise LoiThieuSo(f"mo {ma} failed: {ra.strip()}")
            phat += giay
        mau["t_phat"].append(phat)
        _chay_task_mau(repo, wt, slug, plan_sao, so_task, mau)
        mau["t_don"].append(_team(repo, "don", wt=wt)[0])
        return mau
    finally:
        if repo:
            _team(repo, "don", wt=os.path.join(goc, "worktrees"))
        tdq_state.xoa_cay(goc, bo_qua_loi=True)


def measure_swarm_bg_round(so_task: int = 3) -> dict[str, list[float]]:
    """Measure Swarm branch spawn, real async background-task wait/collect, and landing latency."""
    mau: dict[str, list[float]] = {ten: [] for ten in HANG_SO_SWARM}
    goc = tempfile.mkdtemp(prefix="tdq-bench-swarm-")
    repo = None
    try:
        slug = "2026-01-01-0000-swarm-bg-bench"
        repo, _rel = _dung_repo_tam(goc, slug, so_task)
        wt = os.path.join(goc, "worktrees")
        _team(repo, "phan-cong", wt=wt)
        procs = []
        for i in range(1, so_task + 1):
            ma = f"T1.{i}"
            t0 = time.perf_counter()
            giay_mo, rc_mo, ra_mo = _team(repo, "mo", ma, wt=wt)
            if rc_mo != 0:
                raise LoiThieuSo(f"swarm mo {ma} failed: {ra_mo.strip()}")
            p = subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(0.01)"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            mau["t_swarm_spawn"].append(max(1e-6, time.perf_counter() - t0))
            procs.append((ma, p, os.path.join(wt, slug, ma.lower())))
        t_wait_start = time.perf_counter()
        for _ma, p, _wdir in procs:
            p.communicate(timeout=15)
        mau["t_bg_wait"].append(max(1e-6, time.perf_counter() - t_wait_start))
        for ma, _p, wdir in procs:
            _agent_stub(wdir, ma)
            t_land0 = time.perf_counter()
            for buoc in ("kiem", "hop"):
                _, rc_b, ra_b = _team(repo, buoc, ma, wt=wt)
                if rc_b != 0:
                    raise LoiThieuSo(f"swarm {buoc} {ma} failed: {ra_b.strip()}")
            mau["t_swarm_land"].append(max(1e-6, time.perf_counter() - t_land0))
        _team(repo, "don", wt=wt)
        return mau
    finally:
        if repo:
            _team(repo, "don", wt=os.path.join(goc, "worktrees"))
        tdq_state.xoa_cay(goc, bo_qua_loi=True)


def _do_tick(duong_plan, ma):
    """Measure what the leader does per task: read the plan, flip the tick, write it back."""
    bat_dau = time.perf_counter()
    with open(duong_plan, encoding="utf-8") as f:
        noi_dung = f.read()
    noi_dung = noi_dung.replace(f"- [ ] **{ma}**", f"- [x] **{ma}**", 1)
    with open(duong_plan, "w", encoding="utf-8") as f:
        f.write(noi_dung)
    return time.perf_counter() - bat_dau


# The log line of one Codex turn, produced by `dong_log_luot` in scripts/tdq_codex.py:
#   [<iso>] luot <ma_task> · model=… · home=… · <giay>s · <trang_thai> · sha256=… · dau="…"
# Read that line back instead of running another benchmark round: the synthetic round measures
# Codex on a fake plan, while the log line is the number of real work already done — already paid for.
MAU_LOG_LUOT = re.compile(
    r"\bluot\s+(\S+)\s+·.*?·\s+([0-9]+(?:\.[0-9]+)?)s\s+·\s+(\S+)\s+·")
# Only a `xong` turn is a sample of task time. A `timeout` turn measures the clock running out
# and a `deny` turn measures the fence stopping it — counting those in is inventing numbers.
TRANG_THAI_TINH = "xong"


def doc_log_codex(van_ban):
    """Log text → [(task_id, seconds)] of the `xong` turns, in the order met.

    Unknown lines are skipped silently: the log file also holds lines from other commands, and a
    log reader that falls over on an unfamiliar line is one nobody dares point at a real log.
    """
    ra = []
    for dong in (van_ban or "").splitlines():
        khop = MAU_LOG_LUOT.search(dong)
        if khop and khop.group(3) == TRANG_THAI_TINH:
            ra.append((khop.group(1), float(khop.group(2))))
    return ra


def nap_log_codex(duong):
    """Log file path → the list of seconds of its `xong` turns."""
    try:
        with open(duong, encoding="utf-8") as f:
            van_ban = f.read()
    except OSError as loi:
        raise LoiThieuSo(
            f"Cannot read the Codex log {duong}: {loi}. Point --log-codex at the file "
            f"the implement turn wrote, or drop the flag to skip the Codex constants.")
    mau = [giay for _ma, giay in doc_log_codex(van_ban)]
    if not mau:
        raise LoiThieuSo(
            f"{duong} carries no finished Codex turn (`· {TRANG_THAI_TINH} ·`). "
            f"Nothing to take samples from — measure during a real implement turn.")
    return mau


def _doc_mau_that(chuoi):
    """"t_task=91.2,t_task=104.7" → {"t_task": [91.2, 104.7]}."""
    ra = {}
    for phan in (chuoi or "").split(","):
        phan = phan.strip()
        if not phan:
            continue
        if "=" not in phan:
            raise LoiThieuSo(f"--mau-that is malformed at \"{phan}\" — use name=seconds.")
        ten, gia_tri = phan.split("=", 1)
        ten = ten.strip()
        if ten not in HANG_SO and ten not in HANG_SO_CODEX and ten not in HANG_SO_SWARM:
            raise LoiThieuSo(f"--mau-that: no constant named \"{ten}\". "
                             f"Accepted: {', '.join(HANG_SO + HANG_SO_CODEX + HANG_SO_SWARM)}")
        try:
            ra.setdefault(ten, []).append(float(gia_tri))
        except ValueError:
            raise LoiThieuSo(f"--mau-that: \"{gia_tri}\" is not a number of seconds.")
    return ra


# --------------------------------------------------------------- sub-commands
def lenh_dung_plan(args):
    van_ban, so_cap = sinh_plan(args.task, args.chong, args.phu_thuoc, args.ngay)
    tasks = _tasks_tu_van_ban(van_ban)
    that = dem_cap_chong(tasks)
    if that != so_cap:
        raise LoiThieuSo(f"Bad generation: computed {so_cap} overlapping pairs, read back {that}.")
    _log(f"dung-plan → {args.task} task(s) · {so_cap} overlapping file pair(s)")
    if args.ra:
        try:
            with open(args.ra, "w", encoding="utf-8") as f:
                f.write(van_ban)
        except OSError as loi:
            raise LoiThieuSo(
                f"Cannot write {args.ra}: {loi}. Create the directory first "
                f"(mkdir -p {os.path.dirname(args.ra) or '.'}), or drop --ra: "
                f"python3 scripts/tdq_bench.py gen-plan --task {args.task}")
        print(f"Sample plan: {args.ra}")
        print(f"{len(tasks)} task(s) · {so_cap} overlapping file pair(s)")
    else:
        sys.stdout.write(van_ban)
    return 0


def _gom_mau_codex(args, that):
    """-> (dict name → samples, dict name → how measured). Empty when there is no Codex source.

    Two sources, different enough to carry different `cach_do` values: `doc-log` is the number the
    machine wrote itself during a real run, `nhap-tay` is one a human typed. Merging them under one
    label means nobody can later tell which number deserves more trust.
    """
    mau = {ten: [] for ten in HANG_SO_CODEX}
    cach = {ten: "doc-log" for ten in HANG_SO_CODEX}
    co_nguon = False
    if getattr(args, "log_codex", None):
        mau["t_codex"] = nap_log_codex(args.log_codex)
        co_nguon = True
    for ten in HANG_SO_CODEX:
        if that.get(ten):
            mau[ten] = that[ten]
            cach[ten] = "nhap-tay"
            co_nguon = True
    return (mau if co_nguon else {}), cach


def _kiem_gia_tri_mau(mau):
    """Reject known invalid samples before any machine measurement."""
    for ten, gia_tri in mau.items():
        if any(not math.isfinite(giay) or giay <= 0 for giay in gia_tri):
            raise LoiThieuSo(f"Sample {ten} must contain positive, finite seconds. "
                             "Fix --mau-that or --log-codex, then run again.")


def _kiem_so_mau_may(so_mau, cho_it_mau):
    """Check declared counts before measuring and observed counts afterwards."""
    thieu = [ten for ten in HANG_SO if so_mau[ten] < SO_MAU_TOI_THIEU]
    if thieu and not cho_it_mau:
        raise LoiThieuSo(
            f"Not yet {SO_MAU_TOI_THIEU} samples for: {', '.join(thieu)}. "
            f"Raise --lap or --task, or feed real numbers with --mau-that.")


def _kiem_so_mau_codex(mau_codex, cho_it_mau):
    """Codex sources are independent of the mechanical measuring rounds."""
    if not mau_codex or cho_it_mau:
        return
    thieu = [(ten, SO_MAU_TOI_THIEU - len(mau_codex[ten])) for ten in HANG_SO_CODEX
             if len(mau_codex[ten]) < SO_MAU_TOI_THIEU]
    if thieu:
        raise LoiThieuSo(
            "Not yet {n} samples for the Codex constant(s): {ds}. Run more tasks in mode "
            "`codex` and point --log-codex at the log again, or feed the missing ones with "
            "--mau-that.".format(
                n=SO_MAU_TOI_THIEU,
                ds=", ".join(f"{ten} ({SO_MAU_TOI_THIEU - missing} of {SO_MAU_TOI_THIEU}, "
                             f"{missing} more)" for ten, missing in thieu)))


def _gom_mau_swarm(args, that):
    """-> (dict name -> samples, dict name -> method) when --swarm or Swarm --mau-that is passed."""
    co_swarm_that = any(that.get(ten) for ten in HANG_SO_SWARM)
    if not getattr(args, "swarm", False) and not co_swarm_that:
        return {}, {}
    mau = {ten: [] for ten in HANG_SO_SWARM}
    cach = {ten: "may" for ten in HANG_SO_SWARM}
    if getattr(args, "swarm", False):
        for _lan in range(args.lap):
            for ten, vals in measure_swarm_bg_round(args.task).items():
                mau[ten].extend(vals)
    for ten in HANG_SO_SWARM:
        if that.get(ten):
            mau[ten] = that[ten]
            cach[ten] = "nhap-tay"
    return mau, cach


def _kiem_so_mau_swarm(mau_swarm, cho_it_mau):
    if not mau_swarm or cho_it_mau:
        return
    thieu = [(ten, SO_MAU_TOI_THIEU - len(mau_swarm[ten])) for ten in HANG_SO_SWARM
             if len(mau_swarm[ten]) < SO_MAU_TOI_THIEU]
    if thieu:
        raise LoiThieuSo(
            "Not yet {n} samples for the Swarm/bg constant(s): {ds}. Raise --lap or pass --cho-it-mau.".format(
                n=SO_MAU_TOI_THIEU,
                ds=", ".join(f"{ten} ({SO_MAU_TOI_THIEU - m} of {SO_MAU_TOI_THIEU})" for ten, m in thieu),
            )
        )


def _chuan_bi_thuc_do(args):
    """Parse once and reject input/count failures that do not need machine work."""
    # --lap 0 + --mau-that = all 6 constants invented while the file still says nguon=that.
    # Blocked here, and cach_do is written per constant so machine and hand stay apart.
    if args.lap < 1:
        raise LoiThieuSo(
            f"--lap = {args.lap} — at least 1 machine round is required. "
            f"Run: python3 scripts/tdq_bench.py calibrate --lap 3 --ra {args.ra}")
    if args.task < 1:
        raise LoiThieuSo("--task must be at least 1. Run calibrate --task 3 --lap 3.")
    that = _doc_mau_that(args.mau_that)
    _kiem_gia_tri_mau(that)
    so_mau = {ten: len(that[ten]) if ten in that else
              args.lap * (1 if ten in ("t_phat", "t_don") else args.task)
              for ten in HANG_SO}
    _kiem_so_mau_may(so_mau, args.cho_it_mau)
    mau_codex, cach_codex = _gom_mau_codex(args, that)
    _kiem_gia_tri_mau(mau_codex)
    _kiem_so_mau_codex(mau_codex, args.cho_it_mau)
    return that, mau_codex, cach_codex


def lenh_thuc_do(args):
    that, mau_codex, cach_codex = _chuan_bi_thuc_do(args)
    mau = {ten: [] for ten in HANG_SO}
    nguon = {ten: "stub" for ten in HANG_SO}
    cach_do = {ten: "may" for ten in HANG_SO}
    for lan in range(args.lap):
        _log(f"thuc-do → round {lan + 1}/{args.lap} in a temp git repo")
        for ten, gia_tri in _do_mot_luot(args.task).items():
            mau[ten].extend(gia_tri)
    mau_swarm, cach_swarm = _gom_mau_swarm(args, that)
    _kiem_gia_tri_mau(mau_swarm)
    _kiem_so_mau_swarm(mau_swarm, args.cho_it_mau)
    mau_may = {ten: list(gia_tri) for ten, gia_tri in mau.items()}
    for ten, gia_tri in that.items():
        if ten in HANG_SO_CODEX or ten in HANG_SO_SWARM:
            continue                  # Codex/Swarm constants take their own paths
        mau[ten] = gia_tri            # a real number replaces the stub outright, never mixed
        nguon[ten] = "that"
        cach_do[ten] = "nhap-tay"
    _kiem_so_mau_may({ten: len(gia_tri) for ten, gia_tri in mau.items()}, args.cho_it_mau)
    du_lieu = {
        "slug": args.slug,
        "ngay": args.ngay or date.today().isoformat(),
        "may": {"python": platform.python_version(), "he_dieu_hanh": platform.platform()},
        "ghi_chu": "nguon=stub is the mechanical floor; nguon=that is timed from a real agent "
                   "round. cach_do=nhap-tay means a human entered it, the machine sample stays in mau_may",
        "hang_so": {
            ten: _thong_ke(mau[ten], nguon[ten], cach_do[ten],
                           mau_may[ten] if cach_do[ten] == "nhap-tay" else None)
            for ten in HANG_SO
        },
    }
    for ten in HANG_SO_CODEX:
        if mau_codex.get(ten):
            du_lieu["hang_so"][ten] = _thong_ke(mau_codex[ten], "that", cach_codex[ten])
    for ten in HANG_SO_SWARM:
        if mau_swarm.get(ten):
            du_lieu["hang_so"][ten] = _thong_ke(
                mau_swarm[ten], "that" if cach_swarm.get(ten) == "nhap-tay" else "stub", cach_swarm[ten]
            )
    if mau_swarm:
        du_lieu["swarm_bg"] = {
            "rounds": args.lap,
            "tasks_per_round": args.task,
            "workspace_policy": "branch",
        }
    try:
        os.makedirs(os.path.dirname(os.path.abspath(args.ra)), exist_ok=True)
        with open(args.ra, "w", encoding="utf-8") as f:
            json.dump(du_lieu, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except OSError as loi:
        raise LoiThieuSo(f"Cannot write {args.ra}: {loi}. "
                         f"Create the parent directory first, then run again.")
    print(f"Measurement: {args.ra}")
    for ten in HANG_SO + HANG_SO_CODEX + HANG_SO_SWARM:
        rec = du_lieu["hang_so"].get(ten)
        if rec is None:
            continue
        print(f"  {ten:8s} {rec['giay']:9.3f}s  ±{rec['do_tan']:.3f}  "
              f"n={rec['so_mau']}  source={rec['nguon']}  method={rec['cach_do']}")
    return 0


def _chon_hang_so(args):
    """Load constants from `--thuc-do`, or built-in defaults only when `--mac-dinh` is passed."""
    if args.thuc_do:
        hs = nap_hang_so(args.thuc_do)
        hs_codex, ly_do_codex = nap_hang_so_codex(args.thuc_do)
        return hs, hs_codex, ly_do_codex, False
    if getattr(args, "mac_dinh", False):
        return (
            dict(MAC_DINH_HANG_SO),
            None,
            "--mac-dinh uses built-in calibrated defaults (no Codex samples)",
            True,
        )
    return nap_hang_so(None), None, "", False


def _chon_hang_so_swarm(args):
    if args.thuc_do:
        return nap_hang_so_swarm(args.thuc_do)
    if getattr(args, "mac_dinh", False) and getattr(args, "swarm", False):
        return dict(MAC_DINH_SWARM_HANG_SO), ""
    return None, "pass --swarm --mac-dinh or calibrate --swarm --ra <file.json>"


def lenh_mo_phong(args):
    hs, hs_codex, ly_do_codex, used_default = _chon_hang_so(args)
    swarm_flag = bool(getattr(args, "swarm", False))
    hs_swarm, ly_do_swarm = _chon_hang_so_swarm(args)
    if args.plan:
        try:
            with open(args.plan, encoding="utf-8") as f:
                van_ban = f.read()
        except OSError as loi:
            raise LoiThieuSo(
                f"Cannot read the plan {args.plan}: {loi}. Check the path, or drop "
                f"--plan to use a sample plan: python3 scripts/tdq_bench.py simulate "
                f"--thuc-do {args.thuc_do or '<file.json>'} --task 12")
    else:
        van_ban, _ = sinh_plan(args.task, args.chong, args.phu_thuoc)
    project_root = _resolve_project_root(plan_path=args.plan)
    kq = mo_phong_van_ban(
        van_ban, hs, args.he_so_agent, hs_codex,
        project_root=project_root, swarm_hooks=getattr(args, "swarm_hooks", False),
        hs_swarm=hs_swarm if (swarm_flag or hs_swarm is not None) else None,
        swarm=swarm_flag,
    )
    _log(f"simulate → {kq.so_task} task(s) · {kq.so_dot} wave(s) · winner: {kq.thang}")
    print(f"Plan: {kq.so_task} task(s) · assigned {kq.so_giao} · leader keeps {kq.so_tu_lam} "
          f"· {kq.so_dot} wave(s) · cap {kq.cap} · tcas {kq.tcas_mode} · agent factor {kq.he_so_agent}")
    if used_default:
        print("Constants: built-in calibrated defaults (--mac-dinh)")
    # The third column grows only when real numbers exist. A "—" cell on every row reads as measured-and-zero.
    co = kq.t_codex is not None
    co_sw = kq.t_swarm is not None
    dau_cols = ["Metric", "main", "team"] + (["codex"] if co else []) + (["swarm"] if co_sw else [])
    dau = "| " + " | ".join(dau_cols) + " |"
    ngan = "|" + "|".join(["---"] * len(dau_cols)) + "|"
    def _opt_cells(val_c, val_s):
        return (f" {val_c} |" if co else "") + (f" {val_s} |" if co_sw else "")
    print(dau)
    print(ngan)
    print(f"| Model time (minutes) | {_phut(kq.t_main)} | {_phut(kq.t_doi)} |"
          + _opt_cells(_phut(kq.t_codex) if co else "", _phut(kq.t_swarm) if co_sw else ""))
    print(f"| Fixed fee per wave (minutes) | 0.0 | {_phut(kq.phi_dot)} |" + _opt_cells("—", _phut(kq.swarm_overhead) if co_sw else ""))
    print(f"| Waiting on the slowest task (minutes) | — | {_phut(kq.tong_max)} |" + _opt_cells("—", _phut(kq.tong_max) if co_sw else ""))
    print(f"| Leader working in between (minutes) | — | {_phut(kq.chen)} |" + _opt_cells("—", _phut(kq.chen) if co_sw else ""))
    print(f"| Including t_tick (minutes) | {_phut(kq.t_main)} | {_phut(kq.t_doi_kem_tick)} |"
          + _opt_cells(_phut(kq.t_codex) if co else "", _phut(kq.t_swarm) if co_sw else ""))
    if co_sw:
        print(
            f"Swarm / bg lifecycle: tasks={kq.bg_tasks} · waves={kq.bg_waves} · "
            f"spawn={kq.swarm_spawn_s:.2f}s · bg_wait={kq.bg_wait_s:.2f}s · land={kq.swarm_land_s:.2f}s"
        )
    elif swarm_flag:
        print(f"Mode swarm: not simulated — {ly_do_swarm}")
    print(f"Winner: {kq.thang} (gap {_phut(abs(kq.t_main - kq.t_doi))} minutes)")
    if not co:
        print(f"Mode codex: not simulated — {ly_do_codex}")
    return 0


def lenh_quet(args):
    # --buoc 0 makes range() blow up, a negative --buoc gives an EMPTY table and still prints
    # a conclusion — an empty table with a conclusion is worse than an error, so block it here.
    if not 1 <= args.buoc <= 100:
        raise LoiThieuSo(
            f"--buoc = {args.buoc} — must lie in 1–100. "
            f"Run: python3 scripts/tdq_bench.py scan --buoc 10 --thuc-do {args.thuc_do or '<file.json>'}")
    hs, _, _, used_default = _chon_hang_so(args)
    swarm_flag = bool(getattr(args, "swarm", False))
    hs_swarm, _ = _chon_hang_so_swarm(args)
    swarm_hooks = getattr(args, "swarm_hooks", False)
    print(f"Sweep {args.task} task(s) · splittable ratio 0→100% · step {args.buoc}% "
          f"· agent factor {args.he_so_agent}")
    if used_default:
        print("Constants: built-in calibrated defaults (--mac-dinh)")
    print("| Splittable | Waves | T_main (min) | T_team (min) | Winner |")
    print("|---|---|---|---|---|")
    truoc = None
    nguong = []
    for phan_tram in range(0, 101, args.buoc):
        chong = round(1 - phan_tram / 100, 4)
        van_ban, _ = sinh_plan(args.task, chong)
        kq = mo_phong_van_ban(
            van_ban, hs, args.he_so_agent,
            swarm_hooks=swarm_hooks, hs_swarm=hs_swarm if swarm_flag else None, swarm=swarm_flag,
        )
        print(f"| {phan_tram}% | {kq.so_dot} | {_phut(kq.t_main)} | "
              f"{_phut(kq.t_doi)} | {kq.thang} |")
        if truoc is not None and kq.thang != truoc:
            nguong.append((phan_tram, truoc, kq.thang))
        truoc = kq.thang
    if not nguong:
        print(f"No flip in this range: {truoc} wins at every ratio.")
        _log("quet → no flip point")
        return 0
    for phan_tram, cu, moi in nguong:
        print(f"THRESHOLD: at a splittable ratio of {phan_tram}% the winner flips "
              f"{cu} → {moi}.")
    _log(f"scan → {len(nguong)} flip point(s)")
    return 0


BANG_TEN = tdq_ten_lenh.BANG_DOI_TEN["tdq_bench.py"]
LENH = {
    "gen-plan": (lenh_dung_plan, "generate a sample N-task plan with adjustable file overlap"),
    "calibrate": (lenh_thuc_do, "run a real team round in a temp repo, write constants to JSON"),
    "simulate": (lenh_mo_phong, "compute T_main and T_team for one plan"),
    "scan": (lenh_quet, "sweep the splittable ratio, find the flip point"),
}


def _add_sim_flags(subparser):
    """Attach shared simulation constant/mode flags to `simulate` and `scan` subparsers."""
    subparser.add_argument("--thuc-do", dest="thuc_do", help="JSON file of constants")
    subparser.add_argument("--mac-dinh", action="store_true", dest="mac_dinh",
                           help="use built-in calibrated defaults when no --thuc-do JSON exists")
    subparser.add_argument("--swarm-hooks", action="store_true", dest="swarm_hooks",
                           help="allow simulating hooks/ tasks on Swarm branch workers")
    subparser.add_argument("--swarm", action="store_true", dest="swarm",
                           help="include Swarm branch-worker & background-task lifecycle latency")
    subparser.add_argument("--task", type=int, default=12)
    subparser.add_argument("--he-so-agent", type=float, default=1.0, dest="he_so_agent",
                           help="how many times slower a sub-agent is than the leader (1.0 = equal)")


def build_parser():
    p = argparse.ArgumentParser(
        prog="tdq_bench.py",
        description="Weigh mode main against team mode in measured numbers.")
    sub = p.add_subparsers(dest="lenh")

    dp = sub.add_parser("gen-plan", help=LENH["gen-plan"][1])
    dp.add_argument("--task", type=int, default=12, help="task count of the sample plan")
    dp.add_argument("--chong", type=float, default=0.0,
                    help="share of tasks crowded into one file (0→1)")
    dp.add_argument("--phu-thuoc", type=int, default=0, dest="phu_thuoc",
                    help="how many tasks name an earlier task code")
    dp.add_argument("--ngay", help="date written into the plan (default: today)")
    dp.add_argument("--ra", help="write to a file; without it, print to stdout")

    td = sub.add_parser("calibrate", help=LENH["calibrate"][1])
    td.add_argument("--ra", required=True, help="JSON file of constants")
    td.add_argument("--task", type=int, default=3, help="tasks per measuring round")
    td.add_argument("--lap", type=int, default=3, help="how many rounds")
    td.add_argument("--slug", default="", help="request slug written into the file")
    td.add_argument("--ngay", help="date written into the file")
    td.add_argument("--mau-that", dest="mau_that",
                    help="samples from a real agent round, shape \"t_task=91.2,t_task=104.7\"")
    td.add_argument("--log-codex", dest="log_codex",
                    help="log file of a real implement turn; the `xong` turns in it become "
                         "the t_codex samples (no separate benchmark round)")
    td.add_argument("--cho-it-mau", action="store_true", dest="cho_it_mau",
                    help="allow writing with fewer than 3 samples (debugging only)")
    td.add_argument("--swarm", action="store_true", dest="swarm",
                    help="also measure Swarm spawn, background-task wait, and branch-land latencies")

    mp = sub.add_parser("simulate", help=LENH["simulate"][1])
    _add_sim_flags(mp)
    mp.add_argument("--plan", help="plan file; without it, a sample plan is generated")
    mp.add_argument("--chong", type=float, default=0.0)
    mp.add_argument("--phu-thuoc", type=int, default=0, dest="phu_thuoc")

    qt = sub.add_parser("scan", help=LENH["scan"][1])
    _add_sim_flags(qt)
    qt.add_argument("--buoc", type=int, default=10, help="sweep step in percent")
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Hidden alias (`mo-phong` → `simulate`), resolved before argparse sees it.
    if argv and not argv[0].startswith("-"):
        chinh_thuc = tdq_ten_lenh.giai_ten(argv[0], BANG_TEN)
        if chinh_thuc is not None:
            argv[0] = chinh_thuc
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.lenh:
        parser.print_usage(sys.stderr)
        _loi("Missing sub-command. Available: " + " · ".join(LENH))
        return 2
    _log(f"{args.lenh} · {' '.join(argv[1:]) or '(no arguments)'}")
    try:
        return LENH[args.lenh][0](args)
    except LoiThieuSo as exc:
        _loi(str(exc))
        return 1
    except subprocess.TimeoutExpired:
        _loi("git took too long — aborted, nothing else touched.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
