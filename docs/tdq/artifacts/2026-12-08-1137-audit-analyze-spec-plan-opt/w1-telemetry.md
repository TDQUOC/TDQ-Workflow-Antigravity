# W1 Telemetry & Runtime Benchmark Audit — TDQ `analyze` / `spec` / `plan`

- **Auditor:** `w1-telemetry` · **Date:** `2026-12-08` · **Host:** macOS arm64 (`tdq-dispatch 2.4.0 (65f986baa9b41887ba09481cebaf10118f111708)`)
- **Scope:** Read-only empirical audit of `docs/tdq/timing.jsonl` (85 v2 records, lines 141–225), live CLI/tool microbenchmarks (`TDQ_LOG=0`), `scripts/tdq_timing.py`, `scripts/tdq_bench.py`, and recent reports (`2026-11-29`..`2026-12-08`).

---

## 1. Empirical Phase Timing Analysis (`docs/tdq/timing.jsonl`)

`docs/tdq/timing.jsonl` contains **225** total records: **140** legacy `schema_version=1` (`2026-08-15`..`2026-10-27`) and **85** `schema_version=2` (`2026-10-27`..`2026-12-08`, lines 141–225: **73 `full`**, **12 `quick`**).

> **Note on completeness:** `docs/tdq/reports/2026-12-05-2236-plan-preapprove-protected-ops.md:82-93` exists in `docs/tdq/reports/` (pre-close live snapshot: `analyze=6m` / `52s` tool, `spec=2h 23m` / `19s` tool, `plan=7m` / `26s` tool, `implement=42m` / `8m` tool, `qc=45h 46m` / `19h 10m` tool, `report=8s` / `1s` tool, `total=49h 04m`), but is not yet closed into `docs/tdq/timing.jsonl` (which jumps from `2026-12-04-1041` at line 224 to `2026-12-08-0046` at line 225).

### 1.1. Phase Wall-Clock Distributions Across Cohorts

To prevent `quick` lane tasks and legacy pre-Antigravity records from masking modern `full`-lane behavior, metrics are reported across three cohorts:
- **Cohort A (`ALL_V2_FULL`, N=73, `2026-10-27`..`2026-12-04`):** Total request wall median `18,865.8s` (`314.4m`), non-idle median `16,082.0s` (`268.0m`).
- **Cohort B (`RECENT_V2X_FULL`, N=18, `2026-11-29`..`2026-12-04`):** Total wall median `23,248.8s` (`387.5m`), non-idle median `14,314.9s` (`238.6m`). *(All `RECENT_V2X` including 3 `quick` requests, N=21: total median `16,058.3s`, non-idle median `13,356.7s`.)*
- **Cohort C (`AGY_INSTR_FULL`, N=15, `2026-11-29-1339`..`2026-12-04`):** Full-lane Antigravity runs after AGY `GENERIC` tool-span parsing landed (`tool_call_seconds != null`). Total median `30,439.3s` (`507.3m`), non-idle median `15,273.1s` (`254.6m`).

#### Table 1A — Recent v2.x Full Lane (`2026-11-29`..`2026-12-04`, N=18)

| Phase | n | Median (s / min) | p90 (s / min) | Max (s / min) | Share of Total (med / agg) | Share of Non-Idle (med / agg) |
|---|---:|---:|---:|---:|---:|---:|
| `analyze` | 16 | `460.5s` (`7.7m`) | `921.5s` (`15.4m`) | `2,057.0s` (`34.3m`) | `1.9%` / `1.6%` | `4.3%` / `2.8%` |
| `spec` | 18 | `758.0s` (`12.6m`) | `4,263.9s` (`71.1m`) | `8,230.0s` (`137.2m`) | `5.6%` / `4.5%` | `6.5%` / `7.7%` |
| `plan` | 18 | `381.5s` (`6.4m`) | `6,756.3s` (`112.6m`) | `25,166.0s` (`419.4m`) | `4.4%` / `9.0%` | `4.9%` / `15.3%` |
| `mode` | 4 | `458.5s` (`7.6m`) | `919.4s` (`15.3m`) | `1,064.0s` (`17.7m`) | `4.4%` / `0.4%` | `4.4%` / `0.6%` |
| **`ASP` (`a+s+p`)** | **18** | **`1,796.0s` (`29.9m`)** | — | — | **`18.4%` / `15.2%`** | **`21.6%` / `25.8%`** |
| `implement` | 18 | `2,629.5s` (`43.8m`) | `7,736.2s` (`128.9m`) | `33,485.0s` (`558.1m`) | `21.0%` / `14.9%` | `30.3%` / `25.3%` |
| `qc` | 18 | `1,099.0s` (`18.3m`) | `2,622.2s` (`43.7m`) | `3,533.0s` (`58.9m`) | `4.9%` / `4.1%` | `6.6%` / `7.0%` |
| `report` | 18 | `2,032.0s` (`33.9m`) | `24,781.8s` (`413.0m`) | `32,215.0s` (`536.9m`) | `18.2%` / `24.3%` | `22.1%` / `41.3%` |
| `idle` | 18 | `167.7s` (`2.8m`) | `35,547.8s` (`592.5m`) | `106,652.4s` (`1,777.5m`) | `2.3%` / `41.1%` | — |

#### Table 1B — All v2 Full Lane (`2026-10-27`..`2026-12-04`, N=73) & All v2 Combined (N=85)

| Phase | Full N=73 Med | Full N=73 p90 | Full N=73 Max | Full Share Total (med / agg) | Full Share Non-Idle (med / agg) | All N=85 Med / p90 |
|---|---:|---:|---:|---:|---:|---:|
| `analyze` (n=70 / 81) | `630.5s` (`10.5m`) | `3,064.3s` (`51.1m`) | `68,594.0s` | `4.9%` / `8.6%` | `5.5%` / `11.0%` | `578.0s` / `2,831.0s` |
| `spec` (n=72 / 72) | `583.0s` (`9.7m`) | `3,838.4s` (`64.0m`) | `29,617.0s` | `3.7%` / `5.3%` | `4.7%` / `6.8%` | `583.0s` / `3,838.4s` |
| `plan` (n=72 / 72) | `588.0s` (`9.8m`) | `7,181.8s` (`119.7m`) | `115,258.0s` | `5.4%` / `11.7%` | `5.8%` / `15.0%` | `588.0s` / `7,181.8s` |
| `mode` (n=31 / 31) | `261.0s` (`4.3m`) | `1,064.0s` (`17.7m`) | `36,066.0s` | `2.1%` / `2.0%` | `2.1%` / `2.6%` | `261.0s` / `1,064.0s` |
| **`ASP` (`a+s+p`)** | **`2,498.0s` (`41.6m`)** | **`21,227.2s`** | **`123,781.0s`** | **`26.4%` / `25.7%`** | **`29.2%` / `32.9%`** | — |
| `implement` (n=62 / 72) | `2,699.5s` (`45.0m`) | `7,975.1s` | `356,094.0s` | `17.1%` / `24.6%` | `19.0%` / `31.5%` | `1,907.5s` / `7,811.7s` |
| `qc` (n=69 / 70) | `1,191.0s` (`19.9m`) | `5,149.4s` | `11,399.0s` | `4.9%` / `4.8%` | `8.0%` / `6.2%` | `1,173.5s` / `5,144.7s` |
| `report` (n=71 / 83) | `1,855.0s` (`30.9m`) | `22,492.0s` | `67,347.0s` | `17.2%` / `20.9%` | `19.0%` / `26.8%` | `1,262.0s` / `21,836.6s` |
| `idle` (n=73 / 85) | `169.5s` (`2.8m`) | `30,772.8s` | `106,652.4s` | `1.2%` / `21.9%` | — | `175.7s` / `19,658.3s` |

- Across `ALL_V2_FULL` (N=73), `analyze+spec+plan` consume **`29.2%` median (`32.9%` aggregate) of all non-idle time** (`41.6m` median) — slightly *exceeding* `implement+qc` combined (`29.6%` median, `3,046.0s` / `50.8m` median)! Including `mode+diagram`, front-end planning accounts for **`32.2%` median (`35.5%` aggregate)** of non-idle time.
- In `RECENT_V2X_FULL` (N=18), `analyze+spec+plan` consume **`21.6%` median (`25.8%` aggregate)** of non-idle time (`29.9m` median), and **`spec` became the slowest front-end phase** (`758.0s` / `12.6m` median vs `583.0s` historically, `+30.0%`), coinciding with `2026-11-30` Archify 4-layer drilldown + `R18`/`R19` authoring gates.
- In `ALL_V2_QUICK` (N=12), `analyze` alone takes median `346.0s` (`n=11`, `31.0%` of non-idle time) vs `implement` median `469.5s` (`n=10`).

### 1.2. Root-Cause Attribution: API Wait vs Tool Wait vs Unattributed User-Gate Stops

Comparing **Cohort D (`CLAUDE_API_FULL`, N=11, `2026-11-01`..`2026-11-11`, where both `api_request_seconds` and `tool_call_seconds` are observed)** against **Cohort C (`AGY_INSTR_FULL`, N=15, `2026-11-29-1339`..`2026-12-04`)** reveals why `analyze`/`spec`/`plan` take so long:

| Phase | Claude Code (`CLAUDE_API_FULL`, N=11) API med (% wall) | Claude Code Tool med (% wall) | Claude Code Unattr med (% wall) | AGY (`AGY_INSTR_FULL`, N=15) API | AGY Tool med (% wall) | AGY Unattr med (% wall) |
|---|---:|---:|---:|---:|---:|---:|
| `analyze` | `231.0s` (`18.9%`) | `22.5s` (`1.1%`) | `1,688.1s` (`84.9%`) | `null` | `107.0s` (`22.5%`) | `310.0s` (`77.5%`) |
| `spec` | `151.3s` (`36.0%`) | `21.6s` (`3.4%`) | `328.3s` (`54.2%`) | `null` | `112.0s` (`21.6%`) | `563.0s` (`78.4%`) |
| `plan` | `283.7s` (`38.9%`) | `70.6s` (`5.4%`) | `1,146.2s` (`56.6%`) | `null` | `121.0s` (`32.2%`) | `277.0s` (`67.8%`) |
| `implement` | `913.8s` (`75.6%`) | `222.8s` (`29.5%`) | **`6.3s` (`0.6%`)** | `null` | `736.0s` (`35.7%`) | `1,637.0s` (`64.3%`) |
| `qc` | `214.1s` (`49.9%`) | `81.6s` (`21.2%`) | `270.6s` (`23.3%`) | `null` | `202.0s` (`23.8%`) | `1,364.0s` (`76.2%`) |
| `report` | `99.4s` (`8.0%`) | `26.7s` (`2.6%`) | `1,420.9s` (`87.2%`) | `null` | `155.0s` (`4.9%`) | `1,807.0s` (`95.1%`) |

1. **User-gate stops dominate wall-clock extremes (`54%–99%` of phase wall):**
   - Look at `CLAUDE_API_FULL` `implement`: when there are NO user gates, `observed_union_seconds` covers **`99.4%`** of wall clock (`unattributed = 6.3s` / `0.6%`). By contrast, `analyze` (`84.9%` unattributed), `spec` (`54.2%`), `plan` (`56.6%`), and `report` (`87.2%`) all pause at human gates while `cua_so_phase` (`scripts/tdq_timing.py:165-179`) keeps the phase clock running.
   - In `AGY_INSTR_FULL` (`N=15`), extreme outliers have negligible tool wait: `2026-12-01-1546` (`plan` `18,216s` / `5.1h` with `38s` tool wait = `99.8%` unattributed; `spec` `4,385s` with `262s` tool wait), `2026-12-02-0129` (`plan` `25,166s` / `7.0h` with `105s` tool wait = `99.6%` unattributed), `2026-12-03-2228` (`spec` `8,230s` / `2.3h` with `53s` tool wait = `99.4%` unattributed).
   - Multi-gate overhead compounds: `mode` gate (`phase="mode"`, entered when `approve plan` omits `--mode`) adds `458.5s` median (`7.6m`, max `1,064s`) in recent runs (`261.0s` across all 31 `mode` entries).
2. **AGY API telemetry blindspot masks LLM thinking/API latency (`100%` `null` on AGY):**
   - On Antigravity, `api_request_seconds` is `null` on all **17/17** instrumented AGY runs (`2026-11-29-1339`..`2026-12-08-0046`), reporting `missing_pairs` (`15,709`–`16,199` unpaired events in `2026-12-03-2228` and `2026-12-04-1041`).
   - Verified in live `transcript.jsonl`: `PLANNER_RESPONSE` has `completed_at=None` and a different `step_index` (e.g. `2`) than `USER_INPUT` (`0` or `1`). Both `scripts/tdq_transcript.py:853-893` and `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs:1123-1182` emit `api start` with `id=step:{user_step}` and `api end` with `id=step:{planner_step}`, so 0 pairs ever match — dumping 100% of API/thinking wait into `unattributed_seconds`.
   - From `docs/tdq/bench/2026-11-18-1346-hook-runtime/model_latency.json:51-87`, API call latency scales non-linearly with uncached context (`6.0s` med / `30.0s` p90 at `0-50k` tokens -> `19.0s` at `50-100k` -> `35.0s` at `300-400k` -> `53.0s` med / `217.0s` p90 at `400k+`, plus `439.85m` lost to `118` API retries/timeouts). Thus long multi-round `analyze` -> `spec` -> `plan` sessions pay escalating per-turn API wait.
3. **AGY tool wait (`21.6%–32.2%` of phase time) jumped vs Claude Code (`1.1%–5.4%`):**
   - In `AGY_INSTR_FULL`, tool wait median is **`107.0s` (`analyze`)**, **`112.0s` (`spec`)**, **`121.0s` (`plan`)** — **`340.0s` (`5.7m`)** of pure tool wait across the three phases (`1.7x–5.2x` higher than Claude Code's `22.5s` / `21.6s` / `70.6s`). Key drivers: `tdq_lsp.py check` (~5s), Python-delegated plan/bench/archify commands, Graphify/LSP MCP startup, and `spec`/`plan` lint+preview verification loops.

---

## 2. Live CLI & Tool Latency Benchmarks (macOS arm64, `tdq-dispatch 2.4.0`)

Measured on `2026-12-08` under `TDQ_LOG=0` and `PYTHONDONTWRITEBYTECODE=1` (**1 warmup + 5 timed runs**, `N=3` for >1s commands; write-capable commands isolated in `/tmp` temp git repos). Targets: `SPEC = docs/tdq/spec/2026-12-05-2236-plan-preapprove-protected-ops.md` (`183` lines, `27.6 KB`), `PLAN = docs/tdq/plan/2026-12-05-2236-plan-preapprove-protected-ops.md` (`287` lines, `42.7 KB`, `16` tasks).

| Command / Phase Role | Rust `tdq` (med / p90 / max) | Python `TDQ_RUST_CLI=0` (med / p90 / max) | Speedup / Penalty | rc / Stdout | Routing Path |
|---|---:|---:|---:|---|---|
| `tdq skill --match "<q>" --json` (`analyze` B0) | **4.79 ms** (5.57 / 5.73) | 94.06 ms (95.09 / 95.69) | **19.6x faster** | `rc=0` / 1,225 B | Native Rust |
| `tdq lsp check` / `tdq_lsp.py check` (`analyze` B1) | **5,174.05 ms** (min 5,148 / max 5,551) | **4,941.76 ms** (min 4,891 / max 5,010) | **+232.3 ms penalty** | `rc=3` / 1.9 KB | Rust `DELEGATE_EXIT=20` -> PY |
| `tdq lint <spec>` (`spec`) | **9.87 ms** (9.91 / 9.92) | 38.43 ms (38.71 / 38.73) | **3.9x faster** | `rc=0` / 0 B | Native Rust |
| `tdq lint --pair <spec> <plan>` (`plan`) | **8.84 ms** (8.99 / 9.05) | 54.15 ms (54.69 / 55.01) | **6.1x faster** | `rc=0` / 0 B | Native Rust |
| `tdq plan --files ... --from-spec <spec>` (`plan` P1) | **99.76 ms** (min 97.5 / max 102.1) | **79.31 ms** (min 77.9 / max 80.3) | **+20.5 ms penalty** | `rc=0` / 23.0 KB | Rust `DELEGATE_EXIT=20` -> PY |
| `tdq plan --emit-cards <plan> --from-spec <spec>` (`plan` P1) | **687.90 ms** (881.4 / 988.0) | **616.75 ms** (733.6 / 778.6) | **+71.2 ms penalty** | `rc=0` / 25.6 KB | Rust `DELEGATE_EXIT=20` -> PY |
| `tdq plan --verify-plan <plan> --from-spec <spec>` (`plan` P2) | **44.90 ms** (45.17 / 45.31) | 571.72 ms (576.1 / 576.4) | **12.7x faster** | `rc=0` / 93 B | Native Rust |
| `tdq plan --check-wave <plan>` (`plan` P2) | **9.46 ms** (9.50 / 9.51) | 452.04 ms (469.5 / 478.4) | **47.8x faster** | `rc=0` / 92 B | Native Rust |
| `tdq bench gen-plan --task 12` (`plan`) | **76.00 ms** (77.51 / 78.51) | **57.33 ms** (57.74 / 57.94) | **+18.7 ms penalty** | `rc=0` / 1.8 KB | Group C passthrough -> PY |
| `tdq bench simulate --plan <plan> --thuc-do ...` (`plan`) | **461.70 ms** (466.4 / 469.1) | **438.97 ms** (449.8 / 456.3) | **+22.7 ms penalty** | `rc=0` / 678 B | Group C passthrough -> PY |
| `tdq bench scan --task 12 --buoc 20` (`plan`) | **79.80 ms** (84.20 / 87.02) | — | — | `rc=0` / 444 B | Group C passthrough -> PY |
| `tdq archify status --json` (`plan`/`qc`) | **9.94 ms** (10.31 / 10.33) | 124.16 ms (`status` w/o `--json`; `--json` `rc=2` in 52.3ms) | **12.5x faster** | `rc=1` / 4.7 KB | Native Rust (`stale` CRLF) |
| `tdq archify verify` (report + manifest) (`spec`/`report`) | **12.62 ms** (12.65 / 12.65) | 171.39 ms (172.0 / 172.0) | **13.6x faster** | `rc=1` / **146.6 KB** | Native Rust (`stale` CRLF) |
| `tdq archify verify` (spec preview) (`spec`) | **15.10 ms** (min 14.3 / max 15.9) | 182.05 ms (min 178.2 / max 185.4) | **12.1x faster** | `rc=1` / **149.4 KB** | Native Rust (`stale` CRLF) |
| `tdq archify check` (`spec`) | **90.54 ms** (91.00 / 91.23) | — | — | `rc=0` / 139 B | Rust `DELEGATE_EXIT=20` -> PY |
| `tdq archify render --type drilldown` (`/tmp` out) (`spec`) | **87.34 ms** (min 87.1 / max 93.9) | **59.99 ms** (min 59.5 / max 65.0) | **+27.4 ms penalty** | `rc=0` / 501 B (`128 KB` HTML) | Rust `DELEGATE_EXIT=20` -> PY |
| `tdq doc url --no-start --json <spec>` (`spec`/`plan`) | **2.74 ms** (3.01 / 3.12) | 42.91 ms (44.83 / 44.88) | **15.7x faster** | `rc=0` / 829 B | Native Rust |
| `tdq doc url --json` (`/tmp` cold-start / warm-running) | **109.93 ms** cold / **48.14 ms** warm | — | — | `rc=0` | Cold `DELEGATE_EXIT=20` -> PY; Warm RS TCP probe |
| `tdq doc status --json` | **2.79 ms** (3.06 / 3.22) | — | — | `rc=0` / 297 B | Native Rust |
| `tdq finish --dry-run` (all phases) | **32.68 ms** (32.75 / 32.75) | 55.44 ms (55.83 / 55.93) | **1.7x faster** | `rc=0` / 122 B | Native Rust |
| `tdq finish` (`/tmp` clean / `1 .md` dirty) | **18.58 ms** / **20.68 ms** | 126.67 ms / 128.93 ms | **6.8x / 6.2x faster** | `rc=0` / 1-line | Native Rust (no code/graphify) |
| `tdq state get --json` / `next --brief` / `next` (full) | **2.91 / 2.44 / 3.46 ms** | 37.58 / 37.20 / 38.75 ms | **11.2x–15.2x faster** | `rc=0` | Native Rust (all 3) |
| `tdq timing status` / `show --json` (cache `incremental`) | **3.45 / 4.26 ms** | 34.65 / 37.06 ms | **8.7x–10.0x faster** | `rc=0` | Native Rust |
| `tdq timing show --json --transcript-cache off` / `auto` | **35.93 / 4.83 ms** | 168.16 / 145.24 ms | **4.7x / 30.1x faster** | `rc=0` / 3.3–3.5 KB | Native Rust |

### 2.1. `tdq_lsp.py check` Sub-Step Profiling (`4,942–5,174 ms` Total)

In-process timing of `scripts/tdq_lsp.py` (`probe_context(mode="off")`):
- **`bac3_language_server` (`agent-lsp doctor`):** **`2,504.83 ms`**
- **`smoke_lsp` (`tdq_setup.smoke_lsp` -> `agent-lsp doctor` AGAIN):** **`2,232.44 ms`**
- `smoke_graphify`: `186.93 ms` · `bac8_module`: `45.41 ms` · `bac7_graphify`: `21.30 ms` · `bac6`: `18.87 ms` · `smoke_grep`: `15.47 ms` · `bac1_binary`: `10.62 ms` · `bac2/4/5/bo_tro`: `<= 1.02 ms` each.
- **Finding:** **`94.1%` (`4,737.27 ms` / `~4.74s`) of `tdq_lsp.py check` is spent running `agent-lsp doctor` twice** (`tdq_lsp.py:824,840`, `smoke_lsp` re-runs `agent-lsp doctor`, which also failed smoke while Bậc 3 passed!). Furthermore, Bậc 2 checks `~/.claude.json` (fails on AGY-only hosts) and Bậc 6 checks root `Cargo.toml` (fails when Rust lives in `hooks/rust/tdq-dispatch/`).

---

## 3. Prior Benchmarks, Regressions & Script Findings (`tdq_timing.py`, `tdq_bench.py`, `2026-11-29`..`2026-12-08` Reports)

### 3.1. Chronological Benchmark Baseline vs Current (`2026-12-08`)

1. **`2026-11-29` v0.111.0 -> v2.0.0 (`t1-3-latency.json`, `bench-after.json`, `bench-v2.json` on Windows):**
   - `archify_rust_cli_hash` fixed from `3,006.05 ms` -> `247.08 ms` (`-91.8%` via `WalkBuilder::filter_entry`).
   - `graphify_query_readonly` `1,135.40 ms (14.98 MB)` -> `915.74 ms (8.65 MB)` (`-42.3%` graph size via `.graphifyignore`).
   - `SessionStart` idle `271.77 ms` -> `6.72 ms`; `PreToolUse` `72.71 ms` -> `6.89 ms`; always-on prompt `19,160 B` -> `3,128 B`.
2. **`2026-11-29-2353` (`2026-11-29-2312` -> `2353` on Windows):**
   - Warm `tdq_timing.py status` dropped `11.7x` (`1,379.59 ms` -> `118.12 ms`) via Snapshot Result Cache (`_snap_context` + `_LazyTdqState`); warm `tdq_state.py next` dropped `2.3x` (`270.78 ms` -> `115.15 ms`).
3. **`2026-12-01-0029` (`bench-rust-cli.json` on Windows, `tdq-dispatch 2.1.0`):**
   - Rust CLI medians: `state_get=7.31 ms`, `state_next_brief=14.57 ms`, `skill_match=23.90 ms`, `archify_status=34.49 ms` (vs PY `312.9 ms`), `doc_url=9.35 ms`, `lint_changelog=12.20 ms`, `timing_status=24.45 ms`, `finish=14.47 ms`.
   - **2026-12-08 (`2.4.0` macOS arm64) status:** **Zero regressions on native Rust commands** — in fact `state next` full (`3.46 ms`) no longer falls back via `DELEGATE_EXIT=20` as reported in `2026-11-29-2312` `OPT-07`, and `archify status` runs in `9.94 ms`.

### 3.2. Active Bugs, Regressions & Bottlenecks Identified in Scripts & Reports

1. **`api_request_seconds` permanently `null` on Antigravity (`tdq_transcript.py:853-893`, `timing_cmd.rs:1123-1182`):**
   - `USER_INPUT` emits `api start` with `id=step:{step_id}`, while `PLANNER_RESPONSE` (lacking `completed_at`/`ended_at`) emits `api end` with `id=step:{other_step_id}`. Every request yields `15,709–16,199` `missing_pairs` and `api_request_seconds=null`.
2. **`role_telemetry` unscoped leak (`tdq_timing.py:290-293`, `timing_cmd.rs:1603-1606`):**
   - `_matches_slug` returns `True` when a line in `docs/tdq/.tdq-agent-telemetry.jsonl` has an empty/missing `"slug"`. Because `.tdq-agent-telemetry.jsonl` holds 15 legacy rows from `2026-11-20..21` with no `slug`, **every report from `2026-11-29`..`2026-12-05` (`reports/*.md`) prints identical stale numbers (`self: 7, tdq-qc-tester: 6, tdq-implementer: 2`)**.
3. **Snap-cache invalidation under concurrent Swarm (`tdq_timing.py:645-649`):**
   - `_snap_context` fingerprints **all** AGY brain transcripts modified after `started_at`. When parallel swarm workers write to their own brain logs during the same request, Python `--transcript-cache auto` invalidates repeatedly (`145.24 ms` vs `4.83 ms` Rust).
4. **Python `DELEGATE_EXIT=20` & heavy Python-only tools in `plan` / `spec` / `analyze`:**
   - `tdq lsp check` (`5,174 ms`, `+232 ms` delegation tax + duplicate `agent-lsp doctor`), `tdq plan --emit-cards` (`688 ms`, `+71 ms` tax), `tdq bench simulate` (`462 ms`, `+23 ms` tax), `tdq plan --files` (`100 ms`), `tdq archify render` (`87 ms`).
   - Meanwhile `tdq_bench.py:287-296` still charges per-wave barrier fees (`t_phat + t_kiem + t_hop`) rather than modeling `Ready-Queue cap=6` (`2026-12-03-2228` `H7`), and `docs/tdq/bench/2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json` has `2026-08-17` Claude Code constants (`t_task=122.16s`) with no `t_codex` or calibrated `he_so_agent`.
5. **Cross-OS `archify` false-stale & `146–149 KB` stdout context bloat (`archify_status.rs`, `archify_artifacts.py`):**
   - `docs/architecture/manifest.json` (`260` `source_files`) and `2026-12-05-2236` manifests store raw Windows `CRLF` SHA-256 digests (plus ephemeral `.venv-tokens/` & `.tdq-runtime/` paths in `2026-12-05-2236`), causing `tdq archify verify` on macOS (`LF` checkout) to exit `1` and dump **`146,637–149,377 B` (~37k tokens!)** into tool output if invoked in `spec`/`report`.
6. **`tdq_archify.py status --json` CLI parity gap:**
   - Rust `tdq archify status --json` succeeds (`9.94 ms`), whereas Python `tdq_archify.py status --json` fails with `rc=2` (`unrecognized arguments: --json`).

---

## 4. Top Ranked Optimization Levers (Telemetry & Runtime)

| Rank | Lever | Evidence & Target | Expected Gain |
|---:|---|---|---|
| **1** | **Deduplicate `agent-lsp doctor` in `tdq_lsp.py check` + host-aware Bậc 2/6** | `tdq_lsp.py:824,840` runs `doctor` twice (`2.50s + 2.23s = 4.74s` of `4.94s`). Skip duplicate `smoke_lsp` doctor call & check AGY `mcp_config.json` / nested `Cargo.toml`. | **-45% to -85% runtime** (`5.17s -> ~0.3–2.6s`); eliminates false failures on AGY. |
| **2** | **Eliminate hidden `mode` gate + consolidate human gates** | `mode` median `458.5s` (`7.6m`) in recent runs; `spec` + `plan` + `mode` unattributed gate pauses drive `54–78%` of phase wall (`p90` 71–113m). | **Saves 1 full chat round-trip (~7.6m median)** and slashes tail gate stops. |
| **3** | **Fix AGY `USER_INPUT`->`PLANNER_RESPONSE` API pairing + `user_gate` span + `slug` scope** | `tdq_transcript.py:853-893`, `timing_cmd.rs:1123-1182`; `tdq_timing.py:290-293`. Pair sequential `USER_INPUT`->`PLANNER_RESPONSE` timestamps, exclude `ask_question` wait into `user_gate_seconds`, require `slug` match when `slug` is given. | Unlocks true **API vs thinking vs user-gate attribution** on AGY; stops stale role telemetry leaks. |
| **4** | **Normalize `\r\n -> \n` in Archify hashing + exclude `.venv*`/`.tdq-runtime` + cap `verify` stdout** | `manifest.json` CRLF mismatch + `146–149 KB` stdout on `tdq archify verify`. Normalize line endings in `archify_status.rs` / `archify_artifacts.py`, exclude runtime/venv dirs, cap `reasons` preview to `<= 20` items (`--full` for all). | Prevents **~37k-token stdout bursts** & false `stale` across Win/macOS/Linux. |
| **5** | **Port `--emit-cards` & `--files` to Rust (or fast-path `--files` AST) + skip Rust shim double-spawn on Group C** | `tdq plan --emit-cards` (`688 ms`), `--files` (`100 ms`), `tdq bench simulate` (`462 ms`). Porting card emission removes `617–688 ms`; updating `tdq_bench.py` to model `cap=6` Ready-Queue & recalibrating `2026-08-17` constants fixes mode advice. | **-500 to -650 ms per `plan` invocation** & accurate `main` vs `subagent` decisions. |
