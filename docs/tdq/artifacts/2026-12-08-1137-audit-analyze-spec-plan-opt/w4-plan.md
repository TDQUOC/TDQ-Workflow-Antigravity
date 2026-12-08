# Phase `plan` Quality & Speed Audit (`w4-plan`)

Scope: Read-only code, config, CLI telemetry, and timing audit of TDQ Phase `plan` (plus overlap with `spec` and `quick` mini-plan).

---

## 1. Executive Summary

Phase `plan` enforces strong static & safety invariants—notably AST/§3c symbol grounding (`--verify-plan`), Symbol-TCAS & signature arity checks (`--check-wave`), skill-contract pairing (`tdq lint --pair`), and a 7-layer fail-closed Pre-Approval mechanism (`## Quyền lệnh bảo vệ`). However, it suffers from **redundant CLI/lint loops**, **two unported Python bottlenecks (`--emit-cards`, `tdq bench`)**, **silent gaps in DAG/ownership/oracle verification**, **cross-phase duplication (`spec` -> `plan`)**, **hidden `quick` lane gate bugs**, and a **legacy `phase="mode"` prompt contradiction** that caused 59s–1,649s stalls in 15/15 pre-R17 requests.

### Empirical CLI Benchmarks (Observed on `bin/tdq-dispatch-darwin-arm64`, `TDQ_LOG=0`, 2026-12-05 plan)

| Command | Engine | Wall-Clock | Output Size | Notes |
|---|---|---:|---:|---|
| `tdq plan --verify-plan <plan> --from-spec <spec>` | Native Rust | `57.4 ms` | `93 B` | `plan_cmd.rs:2026-2072` |
| `tdq plan --check-wave <plan>` | Native Rust | `12.6 ms` | `92 B` | `plan_cmd.rs:2363-2399` |
| `tdq lint <plan>` | Native Rust | `15.8 ms` | `0 B` | `doc_lint_cmd.rs:2999-3023` |
| `tdq lint --pair <spec> <plan>` | Native Rust | `12.6 ms` | `0 B` | `doc_lint_cmd.rs:2910-2931` |
| `tdq doc url --no-start <plan> <spec>` | Native Rust (warm) | `3.5 ms` | `~440 B` | `doc_cmd.rs:632-656` (delegates `20` on cold daemon) |
| `tdq finish --dry-run --files <plan> --phase plan` | Native Rust | `2.7 ms` | `102 B` | Real run invokes `step_lint` + `step_phase` + `step_archify` |
| `tdq bench mo-phong --plan <plan> --thuc-do <json>` | Python passthrough (`rc=20`) | `513.0 ms` | `663 B` | `passthrough.rs:38`, `tdq_bench.py:677-713` |
| `tdq plan --files <1 py file> --from-spec <spec>` | Python passthrough (`rc=20`) | `70.1 ms` | `10,561 B` | Context bloat (~2.6k tokens for 1 file) |
| `tdq plan --emit-cards <16-task plan> --from-spec <spec>` | Python passthrough (`rc=20`) | `633.2 ms` | `24,859 B` | Context bloat (~6.2k tokens); `plan_cmd.rs:2455-2495` |

---

## 2. Evaluation 1: Two-Pass Draft, Gates, Team & Bench (Automated vs Manual & Bottlenecks)

### 2.1 Two-Pass Draft (`--files` + `--emit-cards` -> Pass 2)
- **Dual-Command Redundancy & Token Bloat:** `skills/tdq-plan/SKILL.md:13` and `skills/tdq-plan/references/plan-template.md:108` instruct running **both** `tdq plan --files <targets> --from-spec <spec>` and `tdq plan --emit-cards --files <targets> --from-spec <spec>`. Both subcommands return `DELEGATE_EXIT` (`20`) in Rust (`hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs:2455-2495`), spawning Python (`scripts/tdq_plan_scaffold.py:607-640`). Running `--files` prints every symbol/signature in target files (`10,561 B` for a single file `tdq_plan_scaffold.py`), and `--emit-cards` outputs `24,859 B` (`633.2 ms`) for a 16-task plan.
- **Pass-1 Chicken-and-Egg Defect:** When `--emit-cards` is run without an existing `<plan.md>` path (as written in `SKILL.md:13`), `_collect_cards_tasks` (`scripts/tdq_plan_scaffold.py:591-604`) collapses **all** `--files` into a single synthetic `T1.1` card (`_make_synthetic_task` at `tdq_plan_scaffold.py:584-588`). Thus, multi-task drafting requires writing a Pass-1 skeleton plan first, calling `--emit-cards <plan>`, and rewriting the plan again in Pass 2.
- **Hard-Fail Asymmetry on Prose/Config Specs:** `_load_contracts_or_fail` (`scripts/tdq_plan_scaffold.py:455-464`) raises `ScaffoldError` (`exit 1`) if `--from-spec` §3c yields zero parsed AST signatures/table symbols—even when all target files exist on disk (`mode == "Edit"`). By contrast, `verify_plan` (`load_plan_spec_syms` at `tdq_plan_scaffold.py:1001-1022` and `plan_cmd.rs:1024-1051`) accepts specs with empty parsed §3c contracts.
- **Incomplete Card Scaffolding:** `_render_task_card` (`scripts/tdq_plan_scaffold.py:517-561`) emits 17–19 lines containing English placeholders (`WHEN <condition>, SYSTEM MUST <measurable outcome>`, `<spec §req>`) regardless of `doc_lang`, splits `Ca góc hiểm & Assert` across 3 lines (template uses 1 line at `plan-template.md:72`), and **never extracts §3b `DÙNG` skills** to pre-populate the 5-line `Dùng/Để/Ra/Kiểm/Không dùng cho` blocks required by `tdq lint --pair`.

### 2.2 Task Line Caps (`<= 30` / `35`) & 5-Question Semantic Self-Review
- **Soft Cap (`<= 30`) Unchecked; Compact/QC/Quick Unchecked:** `SKILL.md:14` and `plan-template.md:6` mandate `<= 30` lines/task (hard cap `35`). `scripts/doc_lint.py:647,873-875` and `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:1548-1551` **only** fail when `line_count > 35` on `R15-Full` product code tasks (`has_code && !is_compact`). Lines `31..35` emit zero warning, and `R15-Compact` (`QC*`, `quick`, `sweep`, `dong-bo-chu-ky`) and `config` tasks skip line-count checks entirely (`doc_lint.py:861-881`, `doc_lint_cmd.rs:1554-1571`). Note: `--emit-cards` (19 lines) + two 5-line `Dùng:` blocks (`2026-12-05-2236` `T1.4` = 20 lines; `T1.1..T4.1` up to 24+ lines) pushes authors close to the 30/35 cap.
- **Automated vs Manual Matrix for 5-Question Self-Review (`SKILL.md:19`, `plan-template.md:108`):**

| Self-Review Check | Automated Coverage | Manual / Blind Spots |
|---|---|---|
| **Q1 Isolation** (self-contained cards) | `R15` checks field presence (`doc_lint.py:658-667`); `--verify-plan` checks `Chạm:` file existence & `Neo:`/`Tham chiếu:` AST symbols (`plan_cmd.rs:1853-1890`) | Semantic sufficiency (whether an isolated branch worker lacking `docs/tdq/` has full context) is **100% manual**; `Q1..Q5` is never recorded or verified by CLI. |
| **Q2 Contracts** (`Ownership Map` + `Consumes`/`Produces`) | `check_wave` checks `CONTRACT-DELTA`/`Produces` vs `Consumes` arity & upstream `Cần:` (`plan_cmd.rs:2334-2361`); `tdq lint --pair` checks §3b `DÙNG` blocks (`doc_lint.py:1385-1422`) | **Loophole:** `R15` requires `Ownership Map` only when `contract_tasks >= 2` (`doc_lint.py:986`, `doc_lint_cmd.rs:1674`) and `_has_ownership_map` (`doc_lint.py:924-934`) only substring-matches `"sở hữu hợp đồng"` / `"ownership map"` without verifying §3c symbol coverage or `Chạm:` owners. |
| **Q3 DAG & Waves** (acyclic `Cần:`, disjoint waves) | `chia_dot` + Symbol-TCAS prevents same-wave file/mutated-symbol collisions (`tdq_team.py:979-1009`, `plan_cmd.rs:2076-2166`) | **Cycle Blind Spot:** Neither `--check-wave` nor `tdq team assign` fails on cyclic `Cần:` edges! `_ready_graph_tasks` (`tdq_team.py:1018-1025`) and `chia_dot_with_mode` (`plan_cmd.rs:2150`) silently break cycles instead of returning `exit 1`. |
| **Q4 Oracles** (`Test:` rejects dummy stubs) | `ANTI-2` regex (`doc_lint.py:618-624`) + Python `ast.parse` (`tdq_plan_scaffold.py:944-998`) catches `assert True`, `1==1`, `len>=0`, bare `os.path.exists` in `Ca góc hiểm & Assert` | Header `— Test: \`true\`` (even generated by `tdq_bench.py:119`) and non-Python assertions (`cargo test`, JS `expect`) pass unchecked; `verify_plan` skips header `Test:` commands. |
| **Q5 Shape & Budget** (`<= 30` lines, 0 placeholders) | `BANNED_PLACEHOLDERS` + `...` (`doc_lint.py:600-615`), `> 35` line cap (`R15-Full`), `R16`/`R18` Zone-1 prose rules | `<= 30` soft cap, `> 300` LOC task-split rule (`SKILL.md:13`), and `<= 50` LOC/fn rule (`plan-template.md:55`) are manual. |

### 2.3 Redundant Verification, State R15 Delegation & `team` / `bench` Loops
- **5x Redundant R15 / Plan Linting:**
  1. Step 3 (`SKILL.md:18`) runs `tdq lint <plan>` (`15.8 ms` Rust) AND `tdq lint --pair <spec> <plan>` (`12.6 ms` Rust)—note `run_pair` (`doc_lint_cmd.rs:2906`, `doc_lint.py:1419`) **already calls `r15_loi(plan_doc, false)` internally**, so `tdq lint` + `tdq lint --pair` runs R15 twice.
  2. Step 4 (`SKILL.md:21`) runs `tdq state set plan_file=<plan>`: Rust `state_cmd.rs:1713-1715` calls `plan_needs_r15_delegate` (true for every plan `>= 2026-11-20` at `state_cmd.rs:1661-1675`) and **delegates (`rc=20`) to Python `tdq_state.py:3875-3876`**, spawning Python just to re-run R15!
  3. Step 5 (`SKILL.md:24`) runs `tdq finish --files <plan> --phase plan`: `finish_cmd.rs:591-609` runs `lint_files_in_memory` on `<plan>` **again** (4th lint).
  4. Step 7 (`SKILL.md:29`) runs `tdq state approve plan ...`: Rust `state_cmd.rs:2319-2324` delegates (`rc=20`) to Python `tdq_state.py:2978-2986` **again** for `_kiem_r15_plan` (5th lint), despite Rust `doc_lint_cmd.rs` already having full R15 parity!
- **Pre-Approval `tdq team assign/wave` Waste:** Step 4 (`SKILL.md:22`) runs `tdq team assign` (writes `docs/tdq/team/<slug>.json`) and `tdq team wave` **before** knowing whether the user will choose `main` or `subagent`. If `main` is chosen, `docs/tdq/team/<slug>.json` is discarded; if `subagent` is chosen, `ROW_IMPL_SUBAGENT` (`state_cmd.rs:223-225`) runs `assign`, `audit`, and `wave` **all over again** at `implement` Step 0 (`--check-wave` already ran `chia_dot` in Step 3!).
- **`tdq bench mo-phong` Modeling Flaws & Fragility:**
  - **Missing Measurement Files:** `tdq_bench.py:173-196` hard-fails (`exit 1`) without `--thuc-do <json>`. Only one 2026-08-17 macOS file exists in `docs/tdq/bench/2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json`; new repos fail unless calibrated, while `tdq bench calibrate` without `--mau-that` measures a 30ms `_agent_stub` (`tdq_bench.py:382-396`), skewing simulation results.
  - **Ignores `(eNm)` Estimates:** `plan-template.md:6` instructs writing `(eNm)` *"for `tdq bench mo-phong`"*, yet `mo_phong_tasks` (`tdq_bench.py:288-289`) ignores `(eNm)` completely, assuming uniform `t_task * he_so_agent` per wave (`tong_max = sum(t_task_agent for _ in dot)`).
  - **Config & Swarm Misalignment:** `tdq_bench.py:275` calls `tdq_team.chia_dot(tasks, quyet)` without passing `project_root` or `team_cfg["tcas_mode"]`, bills `t_phat` (which includes `assign+audit+wave+N*open` at `tdq_bench.py:429-441`) on **every wave** (`tdq_bench.py:290-293`) rather than once, and marks `hooks/` tasks as `tu_lam` (`file-luat` at `tdq_team.py:629`, `team_cmd.rs:737`)—causing `bench` on `2026-12-05-2236` to classify `8/16` tasks as leader-kept even though Swarm ran Rust hook tasks on branch workers (`2026-12-05-2236` plan:33).

---

## 3. Evaluation 2: Quality & Safety (`Protected Operations`, Contracts, Swarm Caveats)

### 3.1 Protected Operations (`## Quyền lệnh bảo vệ`)
- **Implementation Strength:** Closed allowlist (`_ALLOWED_GIT_PROTECTED_OPS` = `git:{worktree-clean,worktree-reset,repo-clean,repo-reset,push}` + `mcp:<server>[::<tool>]`) validated identically in `scripts/tdq_plan_scaffold.py:645-752` and `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs:1894-2024` (rejects `*`, `?`, `/`, `\`, `all`/`any`, Tier-1 terms). Stored with `ops_section_sha256` and `pre_approved_scope="implement|qc"` via `state_cmd.rs:2080-2150` / `tdq_state.py:2720-2748`, and verified fail-closed across 7 layers in `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3155-3333,3640-3900`.
- **Minor Ergonomic Gaps:** `--emit-cards` neither reads Spec `§3b` `(mcp)` rows nor emits a `## Quyền lệnh bảo vệ` stub with matched `mcp:<server>` keys. Also, `pre_tool_use.rs:3322` validates the exact SHA of both keys and reason text (`ops_section_sha256`), so even cosmetic edits to a reason in `## Quyền lệnh bảo vệ` during `implement` silently revoke pre-approval until `approve plan` is re-run.

### 3.2 `Giao tiếp:` Contracts, `Ownership Map`, and `Test:` Assertions
- **Language-Coupled Parser:** `check_wave` only parses lines starting with `Giao tiếp:` (`tdq_plan_scaffold.py:1166`, `plan_cmd.rs:2276`)—an English plan using `Interface: Consumes: ... | Produces: ...` silently bypasses wave contract checking. Additionally, signature extraction (`_extract_sigs_from_text`, `tdq_plan_scaffold.py:1104-1114`) matches `sym(args)` patterns; schema/key/type changes without `()` skip arity checking unless explicit in `CONTRACT-DELTA:`.
- **Non-Dummy `Test:` Gap:** Header `Test:` commands (`— Test: \`...\``) are only checked against `ANTI2_PATTERNS` regexes (`doc_lint.py:825-829`), not AST/command semantic quality (`true`, `echo ok`, or unrelated smoke test commands pass `R15` and `--verify-plan`).

### 3.3 Swarm `plan` Caveats (`docs/tdq/` Untracked + `plan.json` Hook Block)
- **Untracked `docs/tdq/` in Branch Worktrees:** `.gitignore:5-38,79-83` ignores `docs/tdq/state.json` and runtime files, and active `docs/tdq/{brief,spec,plan}/<slug>.md` files are untracked on the active branch (`git status --short docs/tdq/`). Because `swarm{workspace:"branch"}` clones tracked git state, **active `state.json` and `docs/tdq/{brief,spec,plan}/` files do not exist inside branch worktrees** (`swarm-orchestration.md:81,85`).
  - *Mitigation gap:* `tdq team packet` (`tdq_team.py:4104-4170`) builds self-contained cards, and `pre_tool_use.rs:1782-1786` auto-rewrites `workspace:"branch"` -> `"inherit"` when a real `WORKTREE:` path is present. However, direct Swarm planning without `tdq team packet` relies purely on prompt discipline (`SKILL.md` / `swarm-orchestration.md:85`) not to tell branch workers to read `docs/tdq/spec/...`.
- **Swarm `plan.json` Write Blocked by `handle_edit_guard_v2`:** `swarm-orchestration.md:92,113` tells the coordinator to write `<appData>/brain/.../.system_generated/swarm/plan.json` after spawning initial workers, acknowledging hook `[TDQ:APPROVE]` may block it. Indeed, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3062-3068` checks `!in_docs` (`docs/`) and blocks **any** file write outside `<repo>/docs/` during `phase` in `("analyze", "spec", "plan", "mode")`! Thus, writing Swarm UI `plan.json` during `analyze` or `plan` is **always blocked** by `[TDQ:APPROVE]` unless exempted for `.system_generated/swarm/plan.json`.

---

## 4. Evaluation 3: Approval-Gate Latency & Cross-Phase Overlap

### 4.1 Hidden `phase="mode"` Gate & Prompt Contradiction
- **Root Cause:** `state_cmd.rs:2307` and `tdq_state.py:2891` transition `approve plan` to `phase="mode"` whenever `implement_mode` is unset and `--mode` is omitted. Worse, `ROW_PLAN` (`state_cmd.rs:106`) explicitly tells the model: *"do not ask about the mode here; the mode gate is its own phase right after"*, **directly contradicting** `skills/tdq-plan/SKILL.md:26` and `plan-template.md:14` (which present the `main` vs `subagent` recommendation and `tdq bench` comparison at Step 6!).
- **Empirical Timing Impact (`docs/tdq/timing.jsonl`):**
  - Across **15/15** full requests from `2026-11-25` to `2026-11-29-1339`, `phase="mode"` fired every time, adding **`59s` to `1,649s` (median `335s` = ~5.6 min)** of pure user wait latency per request (e.g., `2026-11-28-1537`: `plan=422s`, `mode=1,649s`).
  - Across **14/14** full requests from `2026-11-29-1912` to `2026-12-04-1041` (after R17 plain-chat UX consolidated mode selection into Step 6), `phase="mode"` dropped to **0 occurrences**. Yet `ROW_PLAN`, `ROW_MODE` (`state_cmd.rs:116-129`), `interview.md:87`, and `SKILL.md:30` still retain the split-gate logic, so any user reply like `"OK duyệt"` without an explicit mode token still triggers the extra turn!

### 4.2 `tdq doc url` & `tdq finish` in `plan` Step 5
- **`tdq doc url <plan> <spec>` (`SKILL.md:24`):**
  1. Omits `docs/tdq/spec/<slug>-preview.html`, even though Step 6 (`SKILL.md:26`) requires paired `file:///` and HTTP URLs for every `.md`/`.html` file.
  2. In Rust (`doc_cmd.rs:605-608`), `tdq doc url` returns `DELEGATE_EXIT (20)` whenever the preview server daemon isn't already running, spawning Python to boot `_DocPreviewHTTPServer` (`tdq_doc_server.py:1089-1108`).
- **`tdq finish --files <plan> --log "Completed plan" --phase plan` (`SKILL.md:24`):**
  - Runs 7 pipeline steps (`finish_cmd.rs:969-977`) where 3 are pure waste in `phase=plan`:
    - `step_lint` (`finish_cmd.rs:591-609`): re-lints `<plan>` (already passed Step 3).
    - `step_phase` (`finish_cmd.rs:660-680`): calls `state set phase=plan` while already in `phase=plan`, re-writing `state.json`.
    - `step_archify` (`finish_cmd.rs:722-741` -> `state_cmd.rs:1810-1916`): walks and SHA-256 hashes the entire repo source tree (`docs/architecture/manifest.json` exists) even though `docs/tdq/plan/` is excluded by `is_archify_excluded` (`state_cmd.rs:1797`)!
  - Meanwhile, `tdq finish` already has `--urls` (`finish_cmd.rs:248,908-938`) and `bound_archify_html` (`finish_cmd.rs:852-905`), though `--urls` passes `--no-start` (cold daemon requires `tdq doc ensure` once).

### 4.3 Cross-Phase Overlap (`spec` vs `plan`, and `quick` Mini-Plan)
- **`spec` <-> `plan` Duplication:**
  - `Tóm tắt dễ hiểu` + Before/After table (`spec-template.md:13,67-73` vs `plan-template.md:17,47-50`).
  - `§3b` `DÙNG` capability table copied into 5-line per-task `Dùng/Để/Ra/Kiểm/Không dùng cho` blocks (`tdq lint --pair`).
  - `§6` `Q1..Qn` DoD copied verbatim into `## Definition of Done` (`SKILL.md:14`).
  - 3x `LSP` (`find_references`) / `Grep` / `Graphify` grounding passes across `analyze`, `spec` (`tdq-spec/SKILL.md:11`), and `plan` (`tdq-plan/SKILL.md:10`).
- **`quick` Mini-Plan Contradictions & Bugs:**
  1. **Line-limit drift:** `tdq-deep/SKILL.md:28`, `analyze-research.md:77`, and `ROW_QUICK` (`state_cmd.rs:205`) specify `<= 40` lines, while `ROW_INV_QUICK` (`state_cmd.rs:325,337`) specifies `<= 65` lines. Fitting `R16`/`R18` callouts + Scope + B0/B2 skip lines + 2 `R15-Compact` tasks (`>= 6` lines each) + DoD inside `<= 40` lines is frequently infeasible.
  2. **Hidden Archify Block on `approve quick` (`build`):** `state_cmd.rs:2028-2055` (`run_approve_archify_gate`) and `tdq_state.py:2640-2690` (`_archify_gate`) **refuse** `approve quick` (`work_kind=build`, `exit 1`) unless `docs/tdq/plan/<slug>-flow.manifest.json` (`--type flow`) exists and is `current`—even though `tdq-deep/SKILL.md:28` and `analyze-research.md:75-87` never mention rendering Archify flow for `quick`!
  3. **Swarm `quick` Mode Trap:** `approve quick` transitions straight to `phase="implement"` (`state_cmd.rs:2303-2305`) leaving `implement_mode=null`, while `pre_tool_use.rs:1752-1763` blocks `swarm{action:"add"}` unless `implement_mode=="subagent"`. `tdq-deep/SKILL.md:28` omits passing `--mode subagent` on `approve quick`.

---

## 5. Prioritized Optimization Proposals

| Priority | Proposal | Target Files | Expected Impact | Risk |
|---|---|---|---|---|
| **P0** | **Collapse `phase="mode"` into Plan Gate by Default** — Update `ROW_PLAN` (`state_cmd.rs:106`, `tdq_state.py`) to explicitly ask mode + pre-approval exclusions in the Step 6 plain-chat gate; default `--mode` to the plan's proposed `Mode thực thi:` when user approves without overriding, keeping `--mode` flag / `phase="mode"` only if ambiguous. | `state_cmd.rs`, `tdq_state.py`, `tdq-plan/SKILL.md`, `interview.md` | Eliminates 1 extra user turn (`~335s` median latency saved whenever user omits mode word); removes `ROW_PLAN` vs `SKILL.md` contradiction. | Low (explicit user override via chat/flag preserved) |
| **P0** | **Fix `quick` Archify Gate & Swarm `--mode` Doc Drift** — Either waive `--type flow` pre-approval for `quick` (`_archify_gate` / `run_approve_archify_gate`, keeping final Report gate) or explicitly document `tdq archify render` in `tdq-deep/SKILL.md:28`; align `quick` mini-plan cap (`<= 65` lines) and add `--mode subagent` for Swarm `quick`. | `state_cmd.rs`, `tdq_state.py`, `tdq-deep/SKILL.md`, `analyze-research.md` | Prevents `exit 1` refusals on `approve quick` and Swarm `add` blocks in `quick`. | Low |
| **P0** | **Run R15 In-Process in Rust `state_cmd.rs`** — Replace `plan_needs_r15_delegate` (`state_cmd.rs:1713,2321`) with direct call to `doc_lint_cmd::r15_loi` (`doc_lint_cmd.rs:1680`), eliminating Python process spawns on every `set plan_file` and `approve plan/quick`. | `state_cmd.rs`, `doc_lint_cmd.rs` | Removes 2 redundant Python cold starts per plan; achieves 100% Rust fast-path for `plan` state transitions. | Low (Rust R15 already has parity) |
| **P1** | **Unify Step 3–5 into Single Verification + Finish Pipeline** — Make `tdq plan --verify-plan` optionally run `--check-wave` + `lint --pair` (or a single `tdq plan --check-all <plan> --from-spec <spec>`), skip `tdq team assign/wave` until `implement_mode=subagent`, and add `--skip-lint --skip-archify` (or smart phase-aware skip + `--urls`) in `tdq finish` when `phase=plan`. | `plan_cmd.rs`, `finish_cmd.rs`, `tdq-plan/SKILL.md` | Cuts ~6 sequential CLI tool calls (`verify-plan`, `check-wave`, `lint`, `lint --pair`, `team assign`, `team wave`, `doc url`, `finish`) down to 2–3 calls; avoids full-repo SHA walk on `finish --phase plan`. | Low–Med |
| **P1** | **Port `--files` / `--emit-cards` to Rust + Fix `--from-spec` & Token Bloat** — Port AST anchor/card emission to `plan_cmd.rs`; output compact signatures (`--summary` / top-N) instead of `10–25 KB` dumps; don't hard-fail `--from-spec` when `§3c` has 0 AST sigs for existing files; auto-emit `Dùng:` blocks from `§3b` and `## Quyền lệnh bảo vệ` stub for `(mcp)` rows; respect `doc_lang`. | `plan_cmd.rs`, `tdq_plan_scaffold.py`, `tdq-plan/SKILL.md` | Cuts `633ms` Python startup to `<30ms`, eliminates 2x (`--files` + `--emit-cards`) call, reduces Pass-1 token burn by ~60–70%. | Med |
| **P1** | **Harden `check_wave`, `Ownership Map` & `R15` Quality** — Make `check_wave` fail (`exit 1`) on `Cần:` cycles instead of silent cut; accept English `Interface:` alongside `Giao tiếp:`; cross-check `Ownership Map` against `Produces:`/`CONTRACT-DELTA:` owners; warn on `31..35` lines and flag trivial `Test:` stubs (`true`, `echo`). | `plan_cmd.rs`, `tdq_plan_scaffold.py`, `doc_lint.py`, `doc_lint_cmd.rs` | Closes real safety/DAG blind spots without adding manual steps. | Med (check existing test fixtures for cycles) |
| **P2** | **Upgrade `tdq_bench` & Exempt Swarm `plan.json` in `pre_tool_use.rs`** — Parse `(eNm)` durations in `tdq_bench.py`, read `team.tcas_mode`, charge `t_phat` per branch rather than per wave, allow Swarm-capable `hooks/` estimation flag, and port `simulate` to Rust; allow `.system_generated/swarm/plan.json` writes in `handle_edit_guard_v2` during `analyze`/`plan`. | `tdq_bench.py`, `pre_tool_use.rs`, `plan-template.md` | Makes `tdq bench` predictions realistic (uses `(eNm)` as documented!) and removes `513ms` Python cost + Swarm `plan.json` hook errors. | Med |
