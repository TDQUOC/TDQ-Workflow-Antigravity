# RESEARCH — TDQ Workflow v2.8.1 Performance Optimization & Invariant Self-Check

- **Request:** `2026-12-15-0330-tdq-perf-optimization` · **Date:** `2026-12-15` · **Work kind:** `investigate` · **Phase:** `analyze`
- **Swarm Team:** `res-verify-qc` (#104), `res-hooks-cli` (#105), `res-sota-check` (#103) (`gemini-4-hydrogen-xhigh`, read-only)

## Executive Digest (<= 1,500 chars)
Post-v2.6 requests show median active wall time rising from `49.8m` (`v2.5-v2.6`, `n=5`) to `184.6m` (`v2.7-v2.8`, `n=5`, `timing.jsonl`), driven by `implement` (`38.1m -> 99.3m`), `qc` (`10.1m -> 35.0m`, peak `110.7m`), and `api_request_seconds` (`17.9m -> 166.6m`). Static prompts (`161,051 B`) and Rust hot-path hooks (`< 4 ms`) are NOT the bottleneck. True bottlenecks verified in code: (1) `run_verify_all` (`verify_cmd.rs:333-366`) executes `M1..Mn`/`Q1..Qn` serially with zero command deduplication, skipping fresh-receipt reuse, and recomputes global `worktree_diff_sha256` (`gates.rs:455-503`) per passed entry so 1 edit voids every ledger receipt; (2) `tdq_test.py:1116-1126` defaults to `--workers 1`, and `ultra` QC loops re-run full suites across coordinator + `tdq-qc-tester` + `tdq-reviewer`; (3) `target/` (`7.9 GB`) lacks `sccache` + slot isolation (`CARGO_TARGET_DIR` shared across worktrees risks `.cargo-lock`/`.rlib` races; `sandbox.rs:95-115` omits `sccache` RW), and `check_tick_gates` (`guards.rs:507`) fails to exempt external `branch` worktrees; (4) `plugin.json` local (`2.8.0`) vs repo (`2.8.1`) drift + `_read_expected_version` (`tdq_rust_cli.py:120-137`) force `exit 20` Python fallbacks; (5) `mcp_config.json` nests `npx -y @latest` wrappers, `tdq_graphify.py:23-83` ignores `.graphifyignore` and hashes `docs/`, and `approve.rs:584` pauses at `phase="mode"`. Proposed `P0/P1/P2` patches target large speedups with zero weakening of `soul.md`, `K-1..K-5`, `spec-ledger`, `caveman`, `rtk`, `lsp`, `archify`, or `graphify`.

---

## 1. Verified Empirical Baseline & Bottleneck Evidence Ledger

| Area | Verified Evidence (`file:line` / CLI output) | Measured Impact | Status |
|---|---|---|---|
| **Request Telemetry** | `docs/tdq/timing.jsonl` (`v2.5_v2.6` `n=5` vs `v2.7_v2.8` `n=5`) | `api_m`: `17.9m -> 166.6m`; `tool_m`: `6.2m -> 19.0m`; `impl_m`: `38.1m -> 99.3m`; `qc_m`: `10.1m -> 35.0m` (peak `110.7m` in `0014`, `354.9m` impl in `1611`) | `[Verified]` |
| **Verify Serial & Duplicate Subcmds** | `hooks/rust/tdq-dispatch/src/storage.rs:2512-2544`; `cli/verify_cmd.rs:323-366` | `extract_plan_ledger_spec` joins per-task commands per `M<k>`; `run_verify_all` runs all entries sequentially without subcommand dedup or fresh-receipt skip; Swarm #104 measured `1611` = 23 entries/150 subcmds (41 uniq) & `0014` = 12 entries/39 subcmds (16 uniq) across 279 OTel spans (`7,860s`) | `[Verified]` |
| **Global Diff Invalidation** | `cli/state_cmd/gates.rs:455-503`; `verify_cmd.rs:323` | `compute_worktree_diff_sha256` runs full `git status` + `git diff HEAD` per passed entry (`12-23x`) excluding only `docs/tdq/` & `docs/workinglog/`, voiding all receipts on any 1-line code/test edit | `[Verified]` |
| **Single-Worker Pytest Default** | `scripts/tdq_test.py:66, 110, 1116-1126`; `docs/tdq/.tdq-test.jsonl` | `_worker_count` defaults to `workers=1`; `NGUONG_TRON_BO = 0.6` escalates `vung-cham` to full suite; `.tdq-test.jsonl` (`7.6 MB`) records separate `collection_seconds` pass (`2.11s`) & missing `PIL` env import failure | `[Verified]` |
| **QC Multiplication (`ultra`)** | `skills/tdq-qc-report/references/qc.md:18-37`; `events/stop_streak.rs:264` | Coordinator runs `tron-bo` + `smoke-e2e` + `verify`, then spawns `tdq-qc-tester` (`ultra_max_subagents=5`) + `tdq-reviewer` (`<= 3` rounds); `stop_streak` delegates `qc|report` (`exit 20`) | `[Verified]` |
| **Rust Target & Sandbox Cache** | `du -sh hooks/rust/tdq-dispatch/target` = `7.9G`; `Cargo.toml:17-23`; `team_cmd/worktree.rs:522-546`; `sandbox.rs:95-115` | Release `lto=true, codegen-units=1`; `create_ntfs_junctions` (Win-only) links only `node_modules`/`.venv`; `collect_sandbox_rw_dirs` only permits `target`, `docs/tdq`, `.pytest_cache` (no `sccache` cache path) | `[Verified]` |
| **External Worktree `[TDQ:TICK]`** | `events/pre_tool_use/guards.rs:477-532` (`L507`) | `check_tick_gates` only checks `rel_target.contains(".tdq-worktrees/")`, blocking parallel `[~]` tasks & hitting `streak >= 8` inside `~/.gemini/antigravity/worktrees/...` Swarm clones | `[Verified]` |
| **Version Drift & Exit-20 Fallbacks** | `plugins/tdq-workflow-agy/plugin.json` (`2.8.1`) vs `~/.gemini/config/plugins/.../plugin.json` (`2.8.0`); `scripts/tdq_rust_cli.py:120-137`; `cli/mod.rs:117-239`; `session_start.rs` | `_read_expected_version` checks `PLUGIN_ROOT/plugins/.../plugin.json` instead of `PLUGIN_ROOT/plugin.json`; `cli/mod.rs` falls back to Python (`exit 20`) on `graphify`, `domains` (`cli`), and mismatched `--expect-version` | `[Verified]` |
| **Graphify Full Hashing Stale Bug** | `scripts/tdq_graphify.py:19-30, 50-83, 124-141, 216-235` | `OUTPUT_DIRS` omits `docs`, `target`, `.tdq-worktrees`; `_fingerprint` hashes `.md/.json/.jsonl/.html` without applying `.graphifyignore`, immediately triggering `stale=True -> exit 1` on any request edit (Swarm #105 measured 8,196 files / 7,205 docs in `1,622 ms`) | `[Verified]` |
| **MCP Nested Wrapper & `@latest`** | `~/.gemini/config/plugins/tdq-workflow-agy/mcp_config.json:10-44`; `scripts/tdq_mcp_launcher.mjs:1067-1086` | Double-spawns `node tdq_mcp_launcher.mjs caveman -- node tdq_mcp_launcher.mjs npx -y ...@latest` on `chrome-devtools` & `tavily-primary` (~`436-603ms` vs ~`96-105ms` direct `.bin` per Swarm #105) | `[Verified]` |
| **RTK Compound Spawn & Parity** | `events/pre_tool_use/rtk.rs:142, 313-384`; `scripts/tdq_lsp.py:72, 564-592`; `cli/state_cmd/approve.rs:584` | `try_direct_rtk_rewrite` bails on `[;| &><\n\r$`"']` -> spawns `rtk rewrite` (50ms cap); `rtk.rs:142` skips test runners/diff ONLY for `audit_role`; `agent-lsp doctor` (~`6.0s` for 14 servers) lacks cross-run cache; omitted `Mode thực thi:` forces `phase="mode"` turn | `[Verified]` |

---

## 2. SOTA External Engineering Grounding (Track A)
- **`cargo-nextest` (process-per-test parallel runner):** `https://nexte.st/docs/design/why-process-per-test/` — parallel per-test scheduling & isolation (`cargo test --doc` kept for doctests).
- **Rust `sccache` + shared `CARGO_TARGET_DIR` Locking:** `https://github.com/mozilla/sccache/blob/main/docs/Rust.md` & `https://doc.rust-lang.org/cargo/reference/unstable.html` — concurrent `git worktree` checkouts pointing at ONE `CARGO_TARGET_DIR` hit `.cargo-lock` stalls & `.rlib` cross-branch races unless `-Z fine-grain-locking` is enabled; **SOTA safe solution is isolated per-worktree / per-slot `target/` + `RUSTC_WRAPPER=sccache` (`SCCACHE_BASEDIRS`)**.
- **Incremental Hashing & Test Impact Analysis:** Turborepo (`https://turborepo.dev/docs/crafting-your-repository/caching`), Bazel (`https://bazel.build/remote/caching`), `pytest-testmon` + `pytest-xdist` (`https://www.testmon.org/`) — content-hashed task outputs + scoped dependency cones (`--dist=loadgroup` + isolated `.testmondata` under `xdist`).
- **AI Agent Harness Turn & MCP Latency:** Anthropic Context Engineering & Advanced Tool Use (`https://www.anthropic.com/research/effective-context-engineering-for-ai-agents`, `https://www.anthropic.com/research/advanced-tool-use`), Claude Code Hooks/MCP (`https://code.claude.com/docs/en/hooks`, `https://code.claude.com/docs/en/mcp`) — keep deterministic checks zero-token in native hooks, batch tool/verification pipelines to cut extra LLM round-trips (`api_request_seconds`), and replace `npx -y @latest` cold lookups with pinned cached entrypoints.

---

## 3. Prioritized Patch Architecture (`P0` -> `P1` -> `P2`)

### Tier P0 — Immediate Wins (Zero Invariant Change, Highest ROI)
- **P0-1: `tdq verify` Subcommand Dedup, Fresh-Receipt Reuse & Safe Read-Only DAG (`verify_cmd.rs`, `storage.rs`)**
  - Compute `(git_head, global_diff)` **once** per `verify --all` invocation instead of `N` times.
  - Skip entries whose existing receipt passes strict validity (`exit==0`, non-empty `output_sha256`, matching `git_head`, matching diff hash, same `cmd_sha256` & `sandbox`).
  - Deduplicate identical subcommands across `M1..Mn`/`Q1..Qn` (`cargo test --locked`, `pytest`, `doc_lint`) within a `verify --all` run: execute each unique `cmd_sha256` once and bind verified output receipts to all matching `M<k>`/`Q<n>` entries, running independent read-only checks in bounded parallel (`--serial` fallback flag).
- **P0-2: Version Sync Fix & Native CLI Parity (`tdq_rust_cli.py`, `cli/mod.rs`, Release Sync)**
  - Fix `_read_expected_version` (`tdq_rust_cli.py:120-137`) to check `PLUGIN_ROOT / "plugin.json"` and auto-validate installed `~/.gemini/config/plugins/tdq-workflow-agy/` parity against repo version in release/doctor checks (`tdq setup` / `tdq finish`).
  - Move `graphify status`, `doc url` static path, and `domains` probe hot paths out of `exit 20` Python delegation when dependencies permit (`TDQ_RUST_CLI=0` fallback stays intact).
- **P0-3: Pin MCP Local Cached Binaries & Collapse Double Node Wrapper (`mcp_config.json`, `tdq_mcp_launcher.mjs`, `caveman`)**
  - Use single-process `caveman-bin` / `caveman-npx` in `tdq_mcp_launcher.mjs`: resolve cached `~/.npm/_npx/.../node_modules/.bin/<pkg>` (or global/local pinned path) directly with Node, keeping `npx -y @latest` only on `--upgrade-mcp` or cache miss. Keep Windows `!`/`&` sanitization (`npx-cli.js`) untouched.
- **P0-4: Fix `tdq_graphify.py` Exclusions & `.graphifyignore` (`tdq_graphify.py`)**
  - Respect `.graphifyignore` patterns inside `input_files()` and add `docs`, `target`, `.tdq-worktrees`, `plugins` to `OUTPUT_DIRS` (+ `(size, mtime_ns)` fast-stat pre-check before SHA-256). Warn cleanly on soft drift in `query` unless `--strict` / `--refresh` is passed, reserving full SHA-256 checks for `freshness`.

### Tier P1 — Pipeline, Test & Build Acceleration
- **P1-1: `tdq_test.py` Default `--workers auto` + Single-Pass Collect + Shared Venv (`tdq_test.py`)**
  - Default `_worker_count` to `min(6, cpu_count)` (override via `--workers 1` for stateful tests) while tagging any non-parallel-safe fixtures with `@pytest.mark.xdist_group`. Fold separate `--collect-only` overhead into a single deterministic runner invocation or cached inventory, and reuse active `.venv`/`pytest` directly instead of repeated `uv run` spawns.
- **P1-2: `sccache` Compiler Cache + Per-Worktree/Slot Target (`worktree.rs`, `sandbox.rs`, `tdq_team.py`)**
  - **Crucial conflict guard:** Never point concurrent Swarm `branch` worktrees at ONE global `CARGO_TARGET_DIR` (causes `.cargo-lock` contention & `.rlib` races). Instead: enable `RUSTC_WRAPPER=sccache` (+ `SCCACHE_BASEDIRS`) with dedicated `target/` per `_pool/slot-N` worktree (reused across waves via `team --reuse`) AND whitelist `SCCACHE_DIR` in `sandbox.rs:95-115` (`extra_rw_dirs`).
- **P1-3: Dependency-Cone Diff Scoping (`gates.rs`, `verify_cmd.rs`)**
  - Keep `Q<n>` DoD entries bound to full `worktree_diff_sha256` (`QC-F1` whole-tree guarantee), while allowing `M<k>` task receipts to invalidate on **dependency cone** (`allowed_files` + linked test files + transitive Rust/Py hub files like `Cargo.toml`, `tdq_state.py`, `hooks.json`, `storage.rs`) so editing `M3`'s doc/test file does not force `M1`'s passing Rust suite to rerun blindly.
- **P1-4: Batch Ultra QC & Auto-Settle Plan Mode (`qc.md`, `tdq-spec/SKILL.md`, `approve.rs`)**
  - Pass verified `verify --all` + `smoke-e2e` SHA-bound receipts directly into `tdq-qc-tester` (focusing independent QC on `ANTI-*` edge probes, untested boundary cases, and adversarial review alongside parallel `tdq-reviewer` — eliminating duplicate `tron-bo` runs unless files mutated).
  - Pre-fill sensible `Mode thực thi:` recommendation cleanly at `plan` draft (or infer from Swarm/workspace opt-in) so `approve plan` moves directly into `implement` without an idle `phase="mode"` turn.

### Tier P2 — Parallel Branch Throughput & Hook Ergonomics
- **P2-1: Disjoint-Branch Multi-`[~]` in Worktrees (`guards.rs:507`)**
  - Update `check_tick_gates` so when `workspace_root != state_root` (both `.tdq-worktrees/*` AND `~/.gemini/antigravity/worktrees/*` Swarm clones) AND `Chạm:` ownership is disjoint, concurrent branch workers do not collide on `doing_count > 1` or trip false main-workspace `streak >= 8` blocks (main-workspace single-agent execution retains strict `1` `[~]`).
- **P2-2: RTK Parity & Compound Fast-Path (`rtk.rs`, `rtk_integration.py`)**
  - Align `rtk_integration.py` and `rtk.rs` (`python -m pytest`, `uv run pytest`); skip `rtk` rewriting on failing-detail-sensitive test assertions even in `implement` (rely on `-q` + `tdq_ccr` for `>32 KB` logs + `rtk recall` intact), while letting `rtk` keep full compression for installs, builds, git log, and linters; extend `try_direct_rtk_rewrite` to simple `&&`-joined pairs to avoid 50ms `rtk rewrite` subprocess spawns.
- **P2-3: Tailscale `60s` Cache + Win-Only Guard + Scoped LSP Check (`tdq_doc_server.py`, `tdq_lsp.py`, `tdq_setup.py`)**
  - Guard `_detect_windows_tailscale_path_mounts` strictly behind `sys.platform == "win32"`, add a `60s` TTL cache on unchanged tailscale status/serve mounts, and dedupe redundant `agent-lsp doctor` calls via persistent scope/fingerprint check (fallback `--fresh`).

---

## 4. Adversarial Self-Check & Compatibility Conflict Matrix

| Candidate Optimization | What Could Break / Conflict | Hard Guardrail Preserved (`MUST NOT Relax`) | Compatibility Status (`caveman`, `rtk`, `lsp`, `archify`, `graphify`, OS) |
|---|---|---|---|
| **Shared Rust Cache** | Single global `CARGO_TARGET_DIR` -> `.cargo-lock` blocking + `.rlib` cross-branch corruption | Use per-worktree/`_pool` slot `target/` + `sccache` (`SCCACHE_BASEDIRS`) + RW allow in `sandbox.rs:95-115` | macOS/Linux/Win safe (`sccache` optional fallback) |
| **Verify Dedup / Cone Hash** | Cross-module breakage missed if cone under-approximates transitive deps | Global `worktree_diff_sha256` mandatory on `Q<n>` + hub files (`Cargo.toml`, `hooks.json`, `storage.rs`, `tdq_state.py`); `cmd_sha256 + git_head + sandbox` bound (`SPE-6`), `--no-cache` escape | Keeps `K-3` TDD & `QC-F1` intact |
| **`pytest -n auto` (`xdist`)** | Flaky race conditions on shared files/ports/env across workers | `@pytest.mark.xdist_group` for shared-state suites; `--workers 1` CLI fallback; keep `testmon` DB per-worker if ever enabled | Compatible w/ isolated `IsolatedJob` |
| **Multi-`[~]` in Worktrees** | Concurrent writers clobbering shared files or skipping `Chạm:` isolation | Exempt ONLY `workspace_root != state_root` + disjoint `Chạm:` (`check_cham_scope_guard` enforced); main workspace stays strict `doing_count == 1` | Swarm `branch` + `TDQ:TICK` safe |
| **Batched `ultra` QC** | Reduced coverage if QC skips fresh execution after `implement` edits | Fresh `tron-bo` + `smoke-e2e` mandatory AFTER final edit (`QC-F1`); `tdq-qc-tester` + `tdq-reviewer` remain independent roles; `muc_qc` escalation unchanged | Preserves `QCR-1..6`, `Archify current`, `TDQ-PRES` |
| **MCP Pinning + `rtk` + `graphify`** | Stale MCP npm version; giant uncompressed logs >32KB; missed graph edge | Opt-in `--upgrade-mcp`; keep `tdq_ccr` for `>32 KB` outputs + `rtk recall`; fix `.graphifyignore` only for non-code noise, fall back to `LSP -> Grep` if stale | Compatible w/ `caveman`, `rtk`, `lsp`, `archify`, `graphify`, Win `!`/`&` |
