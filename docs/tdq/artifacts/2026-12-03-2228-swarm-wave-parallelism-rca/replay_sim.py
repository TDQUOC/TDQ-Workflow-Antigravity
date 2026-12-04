#!/usr/bin/env python3
"""Deterministic read-only discrete-event replay simulator for TDQ Wave/Swarm RCA.

Simulates 6 scheduling/execution models (M0, M1, M2_cap6, M2_cap8, M3_cap6, M4_cap6)
and a cap=2..12 directory-overlap conflict curve across all valid plans in
docs/tdq/plan/*.md using read-only tdq_team helpers and measured empirical constants.
"""

import argparse
import glob
import heapq
import json
import os
import statistics
import sys
from collections import Counter

sys.dont_write_bytecode = True

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import tdq_team  # noqa: E402

# Silence tdq_team stderr debug logging during batch simulation
tdq_team._log = lambda _msg: None

EXEC_EXTS = (".py", ".rs", ".sh", ".ps1", ".ts", ".js", ".exe", ".bat", ".cmd")

# Fallback measured constants from #154 (mbair) and #155 (Windows local)
FALLBACK_CONSTANTS = {
    "t_task_floor_s": 122.16,
    "sec_per_est_min": 22.0,
    "t_spawn_cold_s": 14.0,
    "t_dispatch_warm_s": 4.5,
    "t_kill_s": 3.0,
    "win_coord_gap_med_s": 67.0,
    "mbair_coord_gap_med_s": 105.0,
    "blended_coord_gap_med_s": 84.0,
    "t_route_warm_s": 15.0,
    "t_merge_serial_s": 45.0,
    "t_merge_pipelined_s": 25.0,
    "t_rebase_retry_s": 55.0,
    "win_worker_churn_rate": 78 / 98,
    "mbair_worker_churn_rate": 215 / 224,
}


def load_empirical_constants(cache_path):
    """Load real constants from bench json, timing.jsonl, and mbair cache if present."""
    consts = dict(FALLBACK_CONSTANTS)
    bench_path = os.path.join(
        REPO_ROOT, "docs", "tdq", "bench", "2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json"
    )
    if os.path.isfile(bench_path):
        with open(bench_path, encoding="utf-8") as f:
            b = json.load(f)
        consts["t_task_floor_s"] = float(b["hang_so"]["t_task"]["giay"])

    timing_path = os.path.join(REPO_ROOT, "docs", "tdq", "timing.jsonl")
    timing_stats = {"total_rows": 0, "impl_med_s": None}
    if os.path.isfile(timing_path):
        impl_vals = []
        with open(timing_path, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
        timing_stats["total_rows"] = len(rows)
        for r in rows:
            for p in r.get("phases", []):
                if p.get("phase") == "implement" and isinstance(p.get("treo_tuong_giay"), (int, float)):
                    impl_vals.append(float(p["treo_tuong_giay"]))
        if impl_vals:
            timing_stats["impl_med_s"] = round(statistics.median(impl_vals), 1)

    if cache_path and os.path.isfile(cache_path):
        try:
            with open(cache_path, encoding="utf-8") as f:
                mc = json.load(f)
            gc = mc.get("gap_constants", {})
            for k in ("win_coord_gap_med_s", "mbair_coord_gap_med_s", "blended_coord_gap_med_s"):
                if isinstance(gc.get(k), (int, float)):
                    consts[k] = float(gc[k])
            consts["mbair_cache_loaded"] = True
        except Exception:
            consts["mbair_cache_loaded"] = False
    else:
        consts["mbair_cache_loaded"] = False

    consts["timing_summary"] = timing_stats
    return consts


class TcasCache:
    """Read-only cache for Python AST imports and file->module mappings."""

    def __init__(self, project_root):
        self.project_root = project_root
        self.imports_cache = {}
        self.mod_cache = {}

    def get_imports(self, rel_path):
        if rel_path not in self.imports_cache:
            full = os.path.join(self.project_root, rel_path)
            self.imports_cache[rel_path] = tdq_team.extract_ast_imports(full)
        return self.imports_cache[rel_path]

    def get_mods(self, rel_path):
        if rel_path not in self.mod_cache:
            self.mod_cache[rel_path] = tdq_team.file_to_module_names(rel_path)
        return self.mod_cache[rel_path]

    def collides(self, files_a, files_b, include_ast=True):
        if not files_a or not files_b:
            return False, "none"
        if set(files_a) & set(files_b):
            return True, "direct"
        if not include_ast:
            return False, "none"
        mods_a = set()
        for f in files_a:
            mods_a.update(self.get_mods(f))
        for fb in files_b:
            if self.get_imports(fb) & mods_a:
                return True, "ast"
        mods_b = set()
        for f in files_b:
            mods_b.update(self.get_mods(f))
        for fa in files_a:
            if self.get_imports(fa) & mods_b:
                return True, "ast"
        return False, "none"


def is_doc_only_files(files):
    if not files:
        return False
    return not any(f.lower().endswith(EXEC_EXTS) for f in files)


def parent_dirs(files):
    dirs = set()
    for f in files:
        d = os.path.dirname(f.replace("\\", "/"))
        if d:
            dirs.add(d)
    return dirs


def build_plan_records(tcas):
    """Parse all valid plans in docs/tdq/plan/*.md using read-only tdq_team helpers."""
    plan_paths = sorted(glob.glob(os.path.join(REPO_ROOT, "docs", "tdq", "plan", "*.md")))
    records = []
    for pp in plan_paths:
        tasks = tdq_team.doc_plan(pp)
        if not tasks:
            continue
        slug = os.path.basename(pp)[:-3]
        deps = tdq_team.doc_phu_thuoc(tasks)
        has_explicit_can = any(deps.values())
        qd_map = {t.ma: tdq_team.quyet_dinh_task(t, tasks) for t in tasks}

        # Effective DAG prerequisites: explicit Cần: or phase-chain fallback
        eff_deps = {t.ma: set(deps[t.ma]) for t in tasks}
        if not has_explicit_can:
            phases_ordered = sorted({t.phase for t in tasks}, key=tdq_team._khoa_phase)
            prev_phase_tasks = []
            for ph in phases_ordered:
                cur_tasks = [t for t in tasks if t.phase == ph]
                if prev_phase_tasks:
                    prev_ids = {pt.ma for pt in prev_phase_tasks}
                    for ct in cur_tasks:
                        eff_deps[ct.ma] = set(prev_ids)
                prev_phase_tasks = cur_tasks

        # Compute baseline wave assignment using cached TCAS matching tdq_team.chia_dot
        wave_map = compute_waves_cached(tasks, deps, tcas, include_ast=True)
        has_team_json = os.path.isfile(os.path.join(REPO_ROOT, "docs", "tdq", "team", f"{slug}.json"))

        records.append(
            {
                "slug": slug,
                "tasks": tasks,
                "deps": deps,
                "eff_deps": eff_deps,
                "has_explicit_can": has_explicit_can,
                "qd_map": qd_map,
                "wave_map": wave_map,
                "has_team_json": has_team_json,
            }
        )
    return records


def compute_waves_cached(tasks, deps, tcas, include_ast=True):
    """Exact replica of tdq_team.chia_dot using cached TCAS checks."""
    tasks_by_wave = {}
    dot_map = {}

    def earliest_wave(task, min_dot):
        dot = min_dot
        while True:
            hit = False
            for other in tasks_by_wave.get(dot, []):
                col, _ = tcas.collides(other.vung_file, task.vung_file, include_ast=include_ast)
                if col:
                    hit = True
                    break
            if not hit:
                break
            dot += 1
        tasks_by_wave.setdefault(dot, []).append(task)
        return dot

    if not any(deps.values()):
        base = 0
        for ph in sorted({t.phase for t in tasks}, key=tdq_team._khoa_phase):
            local_waves = {}
            for t in [x for x in tasks if x.phase == ph]:
                dot = 1
                while True:
                    hit = any(
                        tcas.collides(o.vung_file, t.vung_file, include_ast=include_ast)[0]
                        for o in local_waves.get(dot, [])
                    )
                    if not hit:
                        break
                    dot += 1
                local_waves.setdefault(dot, []).append(t)
                dot_map[t.ma] = base + dot
            base += max(local_waves.keys(), default=0)
        return dot_map

    remaining = {t.ma: t for t in tasks}
    while remaining:
        ready = [t for t in remaining.values() if all(c in dot_map for c in deps[t.ma])]
        if not ready:
            ready = list(remaining.values())
        for t in ready:
            min_dot = max((dot_map.get(c, 0) for c in deps[t.ma]), default=0) + 1
            dot_map[t.ma] = earliest_wave(t, min_dot)
            del remaining[t.ma]
    return dot_map


def task_duration_s(task, consts):
    e_min = tdq_team._phut_uoc_luong(task)
    if e_min <= 1:
        return consts["t_task_floor_s"]
    return max(consts["t_task_floor_s"], float(e_min) * consts["sec_per_est_min"])


def dir_overlap_penalty(
    active_dir_sets,
    my_dirs,
    consts,
    *,
    active_count=0,
    cap=4,
    conflict_prob_mult=1.0,
    penalty_mult=1.0,
):
    # Worktree/board I/O contention tax only activates when >= 6 workers are actually active simultaneously
    cap_tax = 6.0 * max(0, min(active_count, cap) - 5) if cap > 6 and active_count >= 6 else 0.0
    if not my_dirs:
        return cap_tax, 0
    neighbors = sum(1 for ds in active_dir_sets if ds & my_dirs)
    if neighbors == 0:
        return cap_tax, 0
    p_conflict = min(0.45, 0.08 * neighbors * conflict_prob_mult)
    pen = p_conflict * consts["t_rebase_retry_s"] * penalty_mult + cap_tax
    return pen, neighbors


def simulate_wave_barrier(plan_rec, consts, tcas, cap=4):
    """M0: Wave-barrier scheduling with cap=4, serial merge/kill, current tu_lam & AST TCAS."""
    tasks = plan_rec["tasks"]
    qd_map = plan_rec["qd_map"]
    wave_map = plan_rec["wave_map"]

    waves = {}
    for t in tasks:
        waves.setdefault(wave_map[t.ma], []).append(t)

    now = 0.0
    worker_busy_integral = 0.0
    eff_waves = 0
    total_dir_overlaps = 0
    total_conflict_s = 0.0
    cold_spawns = 0
    kills = 0

    for w_num in sorted(waves.keys()):
        w_tasks = waves[w_num]
        giao_tasks = [t for t in w_tasks if qd_map[t.ma][0] == "giao"]
        tu_lam_tasks = [t for t in w_tasks if qd_map[t.ma][0] != "giao"]

        # Sub-batch giao_tasks at cap=4 (TRAN_SONG_SONG=4)
        for i in range(0, len(giao_tasks), cap):
            batch = giao_tasks[i : i + cap]
            eff_waves += 1
            batch_start = now
            max_end = now
            active_dirs = [parent_dirs(t.vung_file) for t in batch]
            for idx, t in enumerate(batch):
                spawn_t = consts["t_spawn_cold_s"] * (idx + 1)
                cold_spawns += 1
                kills += 1
                dur = task_duration_s(t, consts)
                other_dirs = [active_dirs[j] for j in range(len(batch)) if j != idx]
                pen, ov = dir_overlap_penalty(other_dirs, active_dirs[idx], consts)
                total_dir_overlaps += ov
                total_conflict_s += pen
                worker_busy_integral += dur
                end_t = batch_start + spawn_t + dur + pen
                if end_t > max_end:
                    max_end = end_t
            # Wave barrier: coordinator gap + serial merge + kill
            now = (
                max_end
                + consts["blended_coord_gap_med_s"]
                + len(batch) * consts["t_merge_serial_s"]
                + len(batch) * consts["t_kill_s"]
            )

        # Coordinator executes tu_lam tasks serially
        for t in tu_lam_tasks:
            eff_waves += 1
            dur = task_duration_s(t, consts)
            now += dur + 5.0  # minor local transition

    avg_conc = worker_busy_integral / now if now > 0 else 0.0
    return {
        "wall_s": round(now, 2),
        "avg_concurrency": round(avg_conc, 3),
        "effective_waves": eff_waves,
        "dir_overlap_events": total_dir_overlaps,
        "conflict_penalty_s": round(total_conflict_s, 2),
        "cold_spawns": cold_spawns,
        "kills": kills,
    }


def simulate_ready_queue(
    plan_rec,
    consts,
    tcas,
    *,
    cap=4,
    warm_reuse=False,
    pipelined_integrator=False,
    doc_only_delegate=False,
    symbol_tcas=False,
    contract_first=False,
):
    """Discrete-event Ready-Queue simulator for M1, M2_cap6, M2_cap8, M3_cap6, M4_cap6 (and cap curves)."""
    tasks = plan_rec["tasks"]
    t_by_id = {t.ma: t for t in tasks}
    orig_qd = plan_rec["qd_map"]

    # Determine delegation per task
    is_giao = {}
    for t in tasks:
        qd, ld = orig_qd[t.ma]
        if qd == "giao":
            is_giao[t.ma] = True
        elif doc_only_delegate and ld == "file-luat" and is_doc_only_files(t.vung_file):
            is_giao[t.ma] = True
        else:
            is_giao[t.ma] = False

    # Build dependency graph
    deps = {k: set(v) for k, v in plan_rec["eff_deps"].items()}
    if contract_first:
        for t in tasks:
            if t.ma.startswith("QC") or not t.vung_file:
                continue
            new_d = set()
            for c in deps[t.ma]:
                ct = t_by_id.get(c)
                if (
                    ct is not None
                    and ct.phase == t.phase
                    and not ct.ma.startswith("QC")
                    and ct.vung_file
                    and not (set(ct.vung_file) & set(t.vung_file))
                ):
                    continue
                new_d.add(c)
            deps[t.ma] = new_d

    include_ast = not symbol_tcas
    conflict_prob_mult = 0.5 if contract_first else 1.0
    penalty_mult = 0.7 if pipelined_integrator else 1.0

    done = set()
    active_workers = {}  # task_id -> end_time
    coord_busy_until = 0.0
    integrator_busy_until = 0.0
    warm_pool = 0
    cold_spawns = 0
    kills = 0
    worker_busy_integral = 0.0
    total_dir_overlaps = 0
    total_conflict_s = 0.0
    dispatch_batches = 0

    # Priority order preserves original plan order
    order_idx = {t.ma: idx for idx, t in enumerate(tasks)}
    now = 0.0
    events = []  # (time, kind, task_id)

    def can_coexist_with_active(task):
        for act_id in active_workers:
            act_t = t_by_id[act_id]
            col, _ = tcas.collides(act_t.vung_file, task.vung_file, include_ast=include_ast)
            if col:
                return False
        return True

    def try_dispatch(cur_t):
        nonlocal coord_busy_until, warm_pool, cold_spawns, kills
        nonlocal worker_busy_integral, total_dir_overlaps, total_conflict_s, dispatch_batches

        # Find ready tasks
        ready = [
            t
            for t in tasks
            if t.ma not in done
            and t.ma not in active_workers
            and all(c in done for c in deps[t.ma])
        ]
        ready.sort(key=lambda t: order_idx[t.ma])

        dispatched_any = False
        # 1. Dispatch giao tasks if slots available and coordinator free to route
        if cur_t >= coord_busy_until:
            giao_ready = [t for t in ready if is_giao[t.ma]]
            for t in giao_ready:
                if len(active_workers) >= cap:
                    break
                if not can_coexist_with_active(t):
                    continue
                if warm_reuse and warm_pool > 0:
                    warm_pool -= 1
                    d_cost = consts["t_dispatch_warm_s"]
                else:
                    cold_spawns += 1
                    d_cost = consts["t_spawn_cold_s"]
                coord_busy_until = max(coord_busy_until, cur_t) + d_cost
                dur = task_duration_s(t, consts)
                active_dir_sets = [parent_dirs(t_by_id[aid].vung_file) for aid in active_workers]
                pen, ov = dir_overlap_penalty(
                    active_dir_sets,
                    parent_dirs(t.vung_file),
                    consts,
                    active_count=len(active_workers),
                    cap=cap,
                    conflict_prob_mult=conflict_prob_mult,
                    penalty_mult=penalty_mult,
                )
                total_dir_overlaps += ov
                total_conflict_s += pen
                worker_busy_integral += dur
                end_t = coord_busy_until + dur + pen
                active_workers[t.ma] = end_t
                heapq.heappush(events, (end_t, "worker_done", t.ma))
                dispatched_any = True

            # 2. If coordinator is still free or after dispatching workers, execute a ready tu_lam task
            if not active_workers or cur_t >= coord_busy_until:
                tu_ready = [t for t in ready if not is_giao[t.ma]]
                for t in tu_ready:
                    if not can_coexist_with_active(t):
                        continue
                    dur = task_duration_s(t, consts)
                    start_c = max(cur_t, coord_busy_until)
                    end_c = start_c + dur
                    coord_busy_until = end_c
                    active_workers[t.ma] = end_c  # reserve file lock while coord edits
                    heapq.heappush(events, (end_c, "coord_done", t.ma))
                    dispatched_any = True
                    break

        if dispatched_any:
            dispatch_batches += 1

    try_dispatch(0.0)

    while len(done) < len(tasks):
        if not events:
            # Coordinator was busy; advance to coord_busy_until or break cycle if malformed
            if coord_busy_until > now:
                now = coord_busy_until
                try_dispatch(now)
                continue
            # Cycle safeguard
            remaining = [t for t in tasks if t.ma not in done]
            for t in remaining:
                deps[t.ma].clear()
            try_dispatch(now)
            if not events:
                break

        ev_t, kind, tid = heapq.heappop(events)
        now = max(now, ev_t)

        if kind == "worker_done":
            active_workers.pop(tid, None)
            if warm_reuse:
                warm_pool += 1
            else:
                kills += 1

            if pipelined_integrator:
                # Dedicated integrator merges asynchronously; coordinator pays small route gap
                m_start = max(now, integrator_busy_until)
                m_end = m_start + consts["t_merge_pipelined_s"]
                integrator_busy_until = m_end
                coord_busy_until = max(coord_busy_until, now + consts["t_route_warm_s"])
                heapq.heappush(events, (m_end, "merge_done", tid))
            else:
                # Coordinator handles gap + serial merge + kill
                g_start = max(now, coord_busy_until)
                g_end = (
                    g_start
                    + consts["blended_coord_gap_med_s"] * 0.5
                    + consts["t_merge_serial_s"]
                    + consts["t_kill_s"]
                )
                coord_busy_until = g_end
                heapq.heappush(events, (g_end, "merge_done", tid))

        elif kind == "merge_done":
            done.add(tid)
        elif kind == "coord_done":
            active_workers.pop(tid, None)
            done.add(tid)

        # Dispatch whenever no imminent events at exact same timestamp
        if not events or events[0][0] > now:
            if coord_busy_until > now and not events:
                now = coord_busy_until
            try_dispatch(now)
            if not events and len(done) < len(tasks) and coord_busy_until > now:
                now = coord_busy_until
                try_dispatch(now)

    total_wall = max(now, coord_busy_until, integrator_busy_until)
    avg_conc = worker_busy_integral / total_wall if total_wall > 0 else 0.0
    return {
        "wall_s": round(total_wall, 2),
        "avg_concurrency": round(avg_conc, 3),
        "effective_waves": dispatch_batches,
        "dir_overlap_events": total_dir_overlaps,
        "conflict_penalty_s": round(total_conflict_s, 2),
        "cold_spawns": cold_spawns,
        "kills": kills,
    }


def summarize_scenario(results, m0_results):
    walls = [r["wall_s"] for r in results]
    m0_walls = [r["wall_s"] for r in m0_results]
    speedups = [m0 / r for m0, r in zip(m0_walls, walls) if r > 0]
    concs = [r["avg_concurrency"] for r in results]
    waves = [r["effective_waves"] for r in results]
    ov_events = sum(r["dir_overlap_events"] for r in results)
    conf_s = sum(r["conflict_penalty_s"] for r in results)
    tot_wall = sum(walls)
    m0_tot = sum(m0_walls)
    return {
        "total_wall_s": round(tot_wall, 1),
        "median_wall_s": round(statistics.median(walls), 1),
        "mean_wall_s": round(statistics.mean(walls), 1),
        "total_speedup_vs_M0": round(m0_tot / tot_wall, 3) if tot_wall > 0 else 1.0,
        "median_plan_speedup_vs_M0": round(statistics.median(speedups), 3) if speedups else 1.0,
        "mean_avg_concurrency": round(statistics.mean(concs), 3),
        "median_effective_waves": round(statistics.median(waves), 1),
        "mean_effective_waves": round(statistics.mean(waves), 2),
        "total_dir_overlap_events": ov_events,
        "total_conflict_penalty_s": round(conf_s, 1),
        "total_cold_spawns": sum(r["cold_spawns"] for r in results),
        "total_kills": sum(r["kills"] for r in results),
    }


def run_simulation(out_path, cache_path=None):
    consts = load_empirical_constants(cache_path)
    tcas = TcasCache(REPO_ROOT)
    records = build_plan_records(tcas)

    scenarios_cfg = {
        "M0": ("wave_barrier", {"cap": 4}),
        "M1": ("ready_queue", {"cap": 4}),
        "M2_cap6": ("ready_queue", {"cap": 6}),
        "M2_cap8": ("ready_queue", {"cap": 8}),
        "M3_cap6": ("ready_queue", {"cap": 6, "warm_reuse": True, "pipelined_integrator": True}),
        "M4_cap6": (
            "ready_queue",
            {
                "cap": 6,
                "warm_reuse": True,
                "pipelined_integrator": True,
                "doc_only_delegate": True,
                "symbol_tcas": True,
                "contract_first": True,
            },
        ),
    }

    per_scenario = {name: [] for name in scenarios_cfg}
    team_subset_idx = [i for i, rec in enumerate(records) if rec["has_team_json"]]

    for rec in records:
        for name, (mode, kwargs) in scenarios_cfg.items():
            if mode == "wave_barrier":
                res = simulate_wave_barrier(rec, consts, tcas, **kwargs)
            else:
                res = simulate_ready_queue(rec, consts, tcas, **kwargs)
            per_scenario[name].append(res)

    m0_all = per_scenario["M0"]
    m0_team = [m0_all[i] for i in team_subset_idx]

    scenarios_summary = {}
    team_subset_summary = {}
    for name in scenarios_cfg:
        scenarios_summary[name] = summarize_scenario(per_scenario[name], m0_all)
        team_subset_summary[name] = summarize_scenario([per_scenario[name][i] for i in team_subset_idx], m0_team)

    # Directory-overlap & rebase/conflict penalty curve across caps 2, 4, 6, 8, 10, 12
    cap_curve = {}
    for c in (2, 4, 6, 8, 10, 12):
        res_c = [simulate_ready_queue(rec, consts, tcas, cap=c) for rec in records]
        res_m3_c = [
            simulate_ready_queue(rec, consts, tcas, cap=c, warm_reuse=True, pipelined_integrator=True)
            for rec in records
        ]
        res_m4_c = [
            simulate_ready_queue(
                rec,
                consts,
                tcas,
                cap=c,
                warm_reuse=True,
                pipelined_integrator=True,
                doc_only_delegate=True,
                symbol_tcas=True,
                contract_first=True,
            )
            for rec in records
        ]
        cap_curve[str(c)] = {
            "ready_queue_cold": summarize_scenario(res_c, m0_all),
            "M3_warm_pipelined": summarize_scenario(res_m3_c, m0_all),
            "M4_contract_first": summarize_scenario(res_m4_c, m0_all),
        }

    # Plan classification stats
    qd_counts = Counter()
    doc_only_luat = 0
    code_luat = 0
    for rec in records:
        for t in rec["tasks"]:
            qd, ld = rec["qd_map"][t.ma]
            qd_counts[(qd, ld)] += 1
            if qd == "tu_lam" and ld == "file-luat":
                if is_doc_only_files(t.vung_file):
                    doc_only_luat += 1
                else:
                    code_luat += 1

    # Spot-check recent 5 plans for report traceability
    spot_slugs = {
        "2026-12-03-1818-tdq-swarm-integration",
        "2026-12-02-1329-tdq-desktop-multi-mcp",
        "2026-12-01-1546-restore-tdq-core-behavior",
        "2026-12-01-0029-chuyen-lenh-sang-rust",
        "2026-11-28-1257-toi-uu-rust-va-he-thong-tdq",
    }
    spot_checks = {}
    for idx, rec in enumerate(records):
        if rec["slug"] in spot_slugs:
            spot_checks[rec["slug"]] = {name: per_scenario[name][idx] for name in scenarios_cfg}

    payload = {
        "plans_simulated": len(records),
        "plans_with_team_json": len(team_subset_idx),
        "total_tasks": sum(len(r["tasks"]) for r in records),
        "task_classification": {
            "counts": {f"{k[0]}:{k[1] or 'none'}": v for k, v in qd_counts.items()},
            "file_luat_doc_only": doc_only_luat,
            "file_luat_code": code_luat,
        },
        "constants": consts,
        "scenarios": scenarios_summary,
        "team_subset_scenarios": team_subset_summary,
        "cap_curve": cap_curve,
        "spot_checks": spot_checks,
    }

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def main():
    default_dir = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="TDQ Wave/Swarm Replay Simulator")
    parser.add_argument(
        "--out",
        default=os.path.join(default_dir, "replay_results.json"),
        help="Output JSON path",
    )
    parser.add_argument(
        "--cache",
        default=os.path.join(default_dir, "mbair-history-cache.json"),
        help="Optional mbair history cache JSON path",
    )
    args = parser.parse_args()
    res = run_simulation(args.out, args.cache)
    print(
        json.dumps(
            {
                "plans_simulated": res["plans_simulated"],
                "total_tasks": res["total_tasks"],
                "scenarios": {
                    k: {
                        "speedup": v["total_speedup_vs_M0"],
                        "avg_conc": v["mean_avg_concurrency"],
                        "med_waves": v["median_effective_waves"],
                        "dir_overlaps": v["total_dir_overlap_events"],
                        "conflict_s": v["total_conflict_penalty_s"],
                    }
                    for k, v in res["scenarios"].items()
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
