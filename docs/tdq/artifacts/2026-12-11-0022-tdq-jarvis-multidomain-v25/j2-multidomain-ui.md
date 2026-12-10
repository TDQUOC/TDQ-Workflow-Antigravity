# J2 — Non-Coding Execution Pipelines, Dual-Surface Hologram UI & Multi-Domain Template Audit (`TDQ-JARVIS v2.5`)

> **Author:** `j2-multidomain-ui` · **Request:** `2026-12-11-0022-tdq-jarvis-multidomain-v25`  
> **Scope:** Read-only audit of `generative_ui/SKILL.md`, `scripts/{tdq_archify,archify_portal,archify_registry,archify_delivery,tdq_doc_server,doc_lint,tdq_state,tdq_vision_diff,tdq_devtool_mcp}.py`, `hooks/rust/tdq-dispatch/src/{events/pre_tool_use.rs,command_parser.rs,cli/{doc_cmd,doc_lint_cmd,state_cmd,plan_cmd,finish_cmd,archify_status}.rs}`, `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/references/*`, `scripts/defaults/token-budget.json`, and local `tailscale serve` runtime state.

---

## Executive Summary (BLUF)

1. **First-Class Non-Coding Pipelines (`§1`):** Current TDQ treats every non-code task as passive markdown investigation (`work_kind=investigate`) without executable analytical contracts, anti-bias/leakage assertions, mock hardware HIL harnesses, multi-source triangulation tables, or WCAG 2.2 AA prototype gates. Section 1 defines end-to-end execution workflows, directory contracts under `docs/tdq/artifacts/<slug>/`, and anti-hallucination invariants for **`data-analytics`**, **`finance-quant`**, **`ai-ml`**, **`hardware-iot`**, **`deep-research`**, and **`designer`**, aligned with the `2026-12-10-2348` 5-Archetype matrix (`A1..A5`).
2. **The `generative_ui` × `Tailscale Serve` × `TDQ Hook` Collision (`§2`):** Directly inspecting `pre_tool_use.rs`, `doc_cmd.rs`, `tdq_doc_server.py`, and `generative_ui/SKILL.md` exposes **three silent hard-breaks**:
   - **Hook Hard-Deny:** `handle_edit_guard_v2` (`pre_tool_use.rs:3136-3144`) treats `<appData>/brain/<conv-id>/*.html` as `!in_docs && !allow_swarm_plan` and **hard-denies** `generative_ui` widget creation during `investigate` (`check_p1_zero_downgrade_guard` `:884-927`) and during `analyze|spec|plan` (`:3093-3101`). Meanwhile `is_investigation_artifact_target` (`:234-237`) blocks subagents from writing `.py`, `.sql`, `.csv`, `.html` into `docs/tdq/artifacts/<slug>/`.
   - **HTTP Root & Tailscale Serve Disconnect:** `tdq doc url` (`doc_cmd.rs:482-498`; `tdq_doc_server.py:1177-1186`) rejects files outside `<repo>/docs/`, and live `tailscale serve` proxies `/tdq-workflow-reports -> http://192.168.1.92:18470/docs/tdq/reports` (missing `docs/tdq/artifacts/` and mismatched with `tdq doc ensure`'s Tailscale CGNAT `100.x` IP).
   - **CSS Variable & Theme Collapse:** `generative_ui/SKILL.md:50-55, 65` bans `:root` fallbacks and mandates `bg-transparent` + host-injected `--card`/`--foreground`/`--chart-1..6`. Opening that same HTML standalone via Tailscale HTTPS renders undefined CSS variables, transparent backgrounds, broken dark mode, and dead `themechange` listeners.
   - **Solution:** The **Dual-Surface Hologram Pattern** — one canonical data/model artifact generating (a) a strict inline `<agent-embed>` micro-widget (`<= 450px`, zero `:root` fallbacks) in `<appData>/brain/<conv-id>/` unlocked by a scoped hook rule, and (b) a self-contained standalone HTML Hologram in `docs/tdq/reports/` (or `docs/tdq/artifacts/<slug>/`) with `:where()`/attribute-scoped dual light/dark theme tokens, `360px` responsive layout, and unified Tailscale Serve proxy routing.
3. **Template & Lint Mismatches (`§3`):** `spec-template.md` (`2,995 / 3,500` tok), `plan-template.md` (`3,039 / 3,500` tok), and `report-template.md` (`1,995 / 3,500` tok) force code-only fields (`Time O(...)`, `TDQ_LOG=0`, `Chạm: <src/file.py>`, `Thân PR`, hardcoded 4 report strings in `state_cmd.rs:1676-1681`, and mandatory `check_report_before_idle` Archify manifest `:1714-1739`), while `spec-template` and `plan-template` only have **505** and **461** tokens left under `R13 <= 3,500`. Section 3 gives minimal-token, non-breaking multi-domain adaptations.

---

## 1. Non-Coding First-Class Execution Workflows & Anti-Hallucination Contracts

### 1.1 Alignment with `2026-12-10-2348` Archetypes (`A1..A5`) & TDQ Hooks

To prevent cross-track divergence with `2026-12-10-2348` (`w1-product-methodology.md:53-63`, `docs/tdq/reports/2026-12-10-2348-proactive-product-consulting-v25.md:42-48`), every domain maps to an existing Primary/Secondary Archetype and declares an explicit **Artifact Execution Policy** (`artifact_exec_policy` coordinated with Track J1 & J3):

| Domain ID | Primary (+ Secondary) Archetype | Default `work_kind` | Why Current `investigate`/`build` Binary Breaks | Target QC Gate |
|---|---|---|---|---|
| `data-analytics` | `A3 (PIPE-CLI)` (+ `A1` if BI UI) | `investigate` (computational) | Needs `.py`/`.sql` profiling + assertions inside `docs/tdq/artifacts/<slug>/` without triggering `escalate-to-build` on product source, while blocking silent unverified numbers. | `QC-DATA` |
| `finance-quant` | `A3 (PIPE-CLI)` + `A4 (TXN-SEC)` | `investigate` (or `build` if prod engine) | Same script execution need as `data-analytics`, plus strict `Decimal` math, Point-in-Time anti-lookahead, survivorship & slippage/fee gates. | `QC-QUANT` |
| `ai-ml` | `A3 (PIPE-CLI)` (+ `A1` if app) | `build` (or `investigate` for eval spike) | `CRUDL` ignores train/val/test leakage, golden eval regression (`>= N` stratified cases), and token/latency circuit breakers. | `QC-AIML` |
| `hardware-iot` | `A2 (RT-FSM)` (+ `A3` telemetry) | `build` (firmware/sim) or `investigate` (protocol audit) | Needs deterministic Safety FSM, watchdog/heartbeat (`100-250ms`), dead-man switch, bus framing, and mock HIL fault-injection without physical hardware. | `QC-IOT` |
| `deep-research` | Investigative Synthesis (Non-Code) | `investigate` | `research-rca.json` (`:1-32`) only covers codebase RCA; external/market/technical research lacks triangulation (`>= 2` origins), contradiction tables, and `[Verified/Inferred/Disputed]` tags. | `QC-RES` |
| `designer` | `A1 (CRUDL+)` UI / Prototype | `investigate` (prototype) or `build` (app UI) | `designer.json:5-8` sets `work_kind=investigate, preferred_lane=quick` and blocks writing `.html` prototypes in `<appData>/brain/` via `pre_tool_use.rs:3140`; lacks 5 UI states, breadboarding, and WCAG 2.2 AA checks. | `QC-DES` |

---

### 1.2 End-to-End Domain Workflows & Anti-Hallucination Contracts

#### A. `data-analytics` — Reproducible Analytical Pipeline (`CRISP-DM + Data Gates`)

**Problem solved:** LLMs frequently compute summary numbers mentally, join dirty tables blindly (silent 1:N fan-out doubling revenue), mix UTC and local day cutoffs, or assert causation from noisy correlation.

```
[1. Analytical Contract] -> [2. Automated Data Profiling] -> [3. Pre/Post-JOIN & Transform Script]
        -> [4. Statistical Rigor & Confounder Check] -> [5. Dual-Surface Hologram + Report]
```

1. **Stage 1 — Analytical Contract (`docs/tdq/artifacts/<slug>/analytical-contract.json` + Spec `§1c`):**
   - Must lock before touching analysis code:
     - `grain`: exact unit of observation (e.g., `order_id`, `user_id x utc_day`).
     - `time_window` & `timezone`: canonical TZ (e.g., `UTC`), cutoff boundary (`[start, end)`), handling of late-arriving/null timestamps.
     - `population_exclusions`: explicit rules for test accounts, bots, refunded/canceled rows, negative/zero denominators.
     - `metric_definitions`: exact numerator, denominator, zero-denominator rule (`NULL` vs `0.0`), aggregation order (ratio of sums vs average of ratios).
2. **Stage 2 — Automated Data Profiling (`docs/tdq/artifacts/<slug>/profile.py` -> `profile.json`):**
   - Mandatory deterministic stdout/JSON artifact capturing per source table/file:
     - `row_count`, `pk_distinct_count`, `duplicate_key_rows`, `null_rates` per column, `min/p50/p95/max` for numeric columns, `min_ts/max_ts`.
     - **Schema Drift Fingerprint:** expected column names + dtypes + encoding (`utf-8` / BOM check) vs observed; fails closed on missing required columns or silent type coercion (e.g., numeric ID parsed as `float` losing precision or `str` sorting lexicographically).
3. **Stage 3 — Reproducible Python/SQL Execution + Pre/Post-JOIN Assertions (`analyze.py` / `queries.sql` -> `metrics.json`):**
   - **Zero Mental Math Invariant:** Every number cited in Spec/Report MUST trace to an exported JSON field produced by running `analyze.py` / SQL inside `docs/tdq/artifacts/<slug>/`.
   - **Pre-JOIN Checks:** Assert join-key null rate `< threshold` and check right-side uniqueness (`assert right_df[key].is_unique` before `LEFT JOIN` enrichment; if 1:N intended, declare expected cardinality bound).
   - **Post-JOIN & Transform Conservation Assertions:**
     - `LEFT JOIN` row-preservation: `assert len(joined) == len(left)` (catches silent Cartesian fan-out).
     - `INNER JOIN` loss accounting: compute & log `dropped_rows` and `dropped_pct` (fail if unexpected `> max_drop_pct`).
     - Numeric conservation check: `abs(sum_after - sum_before) <= tolerance` for monetary/volume totals across transformations.
4. **Stage 4 — Statistical Rigor & Anti-Hallucination Gate (`QC-DATA`):**
   - **Sample Size + Uncertainty:** Never report bare percentages (`"Conversion rose 12%"`) without `N` and Confidence Interval (95% Wilson CI for proportions; bootstrap/t-CI for skewed continuous metrics).
   - **Multiple-Testing Guard:** When slicing across `k >= 2` segments/hypotheses, apply Benjamini-Hochberg FDR or Bonferroni adjustment (`p_adj`) and distinguish exploratory slices from pre-registered hypotheses.
   - **Correlation != Causation + Simpson's Paradox Check:** Observational correlations MUST be labeled `[Observational/Correlational]`, checked across primary stratifiers (device, cohort, geo) for Simpson's reversal, and forbidden from causal phrasing (`"causes"`, `"drives"`) unless backed by randomization/quasi-experimental evidence.
5. **Stage 5 — Deliverable & Dual-Surface Hologram (`§2`):**
   - Inline `<agent-embed>` summary chart (`<= 450px`) + standalone interactive HTML report/dashboard (`docs/tdq/reports/<slug>-hologram.html`) + Archify Drill-Down (`docs/tdq/reports/<slug>.html`).

---

#### B. `finance-quant` — Anti-Bias Backtest & Exact Ledger Precision

Inherits all 5 stages of `data-analytics` (`profile.json`, pre/post-join assertions, zero mental math) and layers **5 mandatory financial & quant anti-hallucination contracts** (`QC-QUANT`):

1. **Look-Ahead Bias & Point-in-Time (PIT) Gate:**
   - All signals/features computed at bar `t` MUST be lagged (`shift(1)`) before execution at `t+1` (or explicit next-open/VWAP fill window); fundamental/macro inputs MUST index by `release_timestamp` (PIT vintage), never period-end date.
   - **Automated Shift-Test Assertion (`backtest_checks.py`):** Shift signal inputs `+1` bar forward artificially; verify whether performance matches raw (exposes silent indexing at bar `t` close using bar `t` execution) and verify zero future-window peeking (`center=False` rolling windows, scaler fit walk-forward only).
2. **Survivorship Bias & Universe Contract:**
   - Universe manifest in `analytical-contract.json` MUST declare whether delisted, bankrupt, merged, or ticker-changed instruments are included (`pit_universe: true|false`). If absent from dataset, `QC-QUANT` marks `survivorship_warning: true` and forces prominent disclosure in **Report Zone 1** (`Giới hạn`, `TDQ-PRES-4`).
3. **Friction, Slippage & Capacity Realism (+ 2× Stress Test):**
   - Backtest MUST apply explicit: (a) commission/exchange/regulatory fees (bps or per-unit), (b) volume-dependent slippage (e.g., bps + square-root market impact capped against % of Average Daily Volume / bar volume; flag illiquid fills `> 5%` bar volume), and (c) short borrow / funding / financing cost where applicable.
   - **2× Friction Stress Run:** Automatically re-run strategy with `2.0 × (fees + slippage)` and record survival delta (`metrics.json` -> `stress_2x_sharpe`, `stress_2x_cagr`) to prove alpha is not turnover noise.
4. **Fixed-Point / `Decimal` Arithmetic Invariant:**
   - **Ban `float64` in portfolio ledgers:** Cash balances, order fills, fees, tick rounding, and realized PnL MUST use Python `decimal.Decimal` (with explicit asset `tick_size` / `lot_size` `quantize(..., ROUND_DOWN/HALF_EVEN)`) or integer minor units (cents/satoshis).
   - **Ledger Conservation Assertion:** Every bar/trade step MUST assert:
     `abs(cash_t - (cash_{t-1} - notional_traded - fees + realized_pnl + dividends_funding)) <= Decimal("1e-8")`.
5. **Overfitting & "Too Good to Be True" Smoke Alarms:**
   - Report In-Sample vs Walk-Forward Out-of-Sample (`OOS`) Sharpe, Sortino, Calmar, Max Drawdown, Win Rate, Turnover, and Parameter Count (`N_trials` / Deflated Sharpe adjustment).
   - Automatic flag in `metrics.json` + Report Zone 1 if `OOS Sharpe > 2.5` or `Calmar > 5.0` or zero losing months (triggers mandatory look-ahead/survivorship audit before PASS).

---

#### C. `ai-ml` — Leakage-Free Evaluation & Cost/Latency Circuit Breakers

**Problem solved:** Models train/tune on leaked test features, judge LLM quality by vibes ("looks good on 2 prompts"), or ship agent loops with unbounded token spend and fragile JSON parsing.

1. **Stage 1 — Task & Eval Contract (`eval-contract.json` + Spec `§1c`):**
   - Define task type (`predictive-ml` vs `llm-agent-rag`), target metric + baseline floor (e.g., heuristic/majority baseline), latency SLA (`p50/p95`), and per-run/per-tenant token/USD hard cap.
2. **Stage 2 — Split & Leakage Isolation Gate (`leakage_check.py` -> `leakage_report.json`):**
   - For classical/deep ML: assert `set(train_entities) & set(val_entities) == empty` and `set(train_entities) & set(test_entities) == empty` (entity/group split); for temporal data, assert `max(train.ts) < min(val.ts) < min(test.ts)`; verify `fit()` on imputers/scalers/encoders runs ONLY inside `train` (no full-dataset normalization).
   - For LLM/RAG evals: assert `0` exact/near-duplicate prompt overlap between few-shot examples / tuning set and held-out golden eval set.
3. **Stage 3 — Offline Golden Eval Harness (`docs/tdq/artifacts/<slug>/eval_harness.py` -> `eval_report.json`):**
   - Versioned golden dataset (`>= 20` stratified cases covering happy path, empty/malformed inputs, adversarial/prompt-injection inputs, and abstention/"I don't know" cases).
   - Evaluates deterministic invariants first (schema validity `100%`, tool-call arg accuracy, citation grounding) alongside quality metrics (`F1`, `calibration/ECE`, or pairwise/rubric score with fixed judge seed/version).
   - Compares against a non-LLM or previous baseline (`delta_vs_baseline`).
4. **Stage 4 — Guardrails, Fallback & Cost Budget Verification (`QC-AIML`):**
   - Enforce code-level (not prompt-only) pre/post validators: max iteration/retry cap, token/USD circuit breaker (`hard_stop`), PII/injection sanitizer, idempotency keys on side-effecting tool calls, and verified deterministic/graceful fallback on HTTP 429/5xx or timeout.

---

#### D. `hardware-iot` — Safety FSM, Timing Budget & Mock Hardware HIL Simulation

**Problem solved:** Treating hardware/robotics/IoT like CRUD web apps skips catastrophic physical/kinetic failure modes (runaway motors, dropped telemetry holding last velocity, thermal/torque violations, unverified register timings) and stalls QC whenever physical hardware is offline.

1. **Stage 1 — Physical Safety Envelope & Deterministic FSM (`safety-contract.json` + Spec `§1c`/`§3c`):**
   - Mandatory state machine: `BOOT -> STANDBY -> ARMED/TELEOP -> DEGRADED -> ESTOP -> FAULT`.
   - **Latching Fault Rule:** Transitions into `ESTOP`/`FAULT` MUST immediately command safe zero-state (`velocity=0, torque=0, relay=OPEN`); recovery to `ARMED` CANNOT happen automatically on reconnect — requires explicit operator diagnostic clear (`FAULT -> STANDBY -> ARMED`).
   - **Hard Safety Bounds:** Explicit `[min, max]` clamp tables for velocity, acceleration/jerk, torque/current, voltage, temperature, and actuator travel limits.
2. **Stage 2 — Watchdog, Heartbeat & Dead-Man Switch Contract:**
   - Specify exact heartbeat period (`e.g. 20–50 Hz`), watchdog timeout (`e.g. 100–250 ms` for teleoperation/motion; explicit `N × frame_interval` for telemetry sensors), and hold-to-enable dead-man switch release action (`< 1` watchdog tick to brake).
3. **Stage 3 — Register / Bus / Frame Timing Budget (`bus-spec.md|json`):**
   - Document bus protocol (`CAN / UART / SPI / I2C / BLE / WebSocket`), frame layout (header, `seq_id`, payload endianness, CRC-16/32 checksum), bandwidth utilization (`<= 70%` bus headroom), and end-to-end latency budget (`sensor/input -> transport -> arbitration -> actuator <= SLA`).
4. **Stage 4 — Mock Hardware SIL/HIL Fault-Injection Harness (`docs/tdq/artifacts/<slug>/hil_sim.py` -> `hil_report.json`, `QC-IOT`):**
   - Runs deterministically in CI/local host without physical hardware attached by mocking transport/registers and injecting 5 mandatory fault scenarios:
     1. **Link Drop / Heartbeat Stall:** pause heartbeat `> watchdog_ms` -> assert transition to `ESTOP` within bound and output clamped to `0`.
     2. **Dead-Man Release:** release hold flag mid-motion -> assert immediate zero-command.
     3. **Out-of-Bounds Command / Corrupt CRC:** inject NaN / `> max_torque` / bad CRC -> assert rejected/clamped + fault counter incremented.
     4. **Jitter / Out-of-Order Frame:** inject delayed/reordered `seq_id` -> assert stale frame dropped, never regresses actuator position.
     5. **Reconnect After `ESTOP`:** restore link -> assert system stays in `ESTOP/FAULT` until explicit reset sequence (zero silent auto-restart).

---

#### E. `deep-research` — Multi-Source Triangulation & Epistemic Hygiene

**Problem solved:** Single-source echo chambers, cherry-picked quotes, hidden source contradictions, and mixing directly observed facts with model speculation. Note backward compatibility: `research-rca` remains valid as an alias or internal-RCA profile while `deep-research` adds external & market/technical synthesis (`QC-RES`).

1. **Stage 1 — Research Questions & Source Tier Policy (`research-plan` in Brief):**
   - Break prompt into explicit sub-questions (`RQ1..RQk`).
   - Rank sources: **Tier 1** (official docs, RFCs/specs, peer-reviewed papers, primary source code/benchmarks), **Tier 2** (reputable engineering blogs, recognized standards bodies), **Tier 3** (forums/community/aggregator summaries — insufficient alone for `[Verified]`).
2. **Stage 2 — Multi-Source Triangulation (`docs/tdq/research/<slug>.md` + `sources.jsonl`):**
   - **Rule of `>= 2` Independent Origins:** Every load-bearing factual claim (outside direct local repo `file:line` observations) requires `>= 2` independent primary/Tier-1–2 sources (two articles syndicating the same press release count as **1** origin).
   - **Mandatory Temporal Anchor:** Every external source entry records `title`, `url`, `origin_type`, `published_or_updated_date`, and `retrieved_date` (to catch stale 2021 docs vs 2026 behavior).
3. **Stage 3 — Explicit Contradiction Resolution Table:**
   - Required whenever sources disagree, versions diverge, or benchmarks conflict:
     `| Claim / Question | Source A (Date, Tier) | Source B (Date, Tier) | Root Reason for Divergence | Resolution Verdict & Confidence |`
4. **Stage 4 — Epistemic Status Tagging & Anti-Hallucination Audit (`QC-RES`):**
   - Every key claim in `docs/tdq/reports/<slug>.md` and `docs/tdq/research/<slug>.md` carries one of 3 closed tags:
     - `[Verified]` — directly observed in primary file (`file:line`), tool output, or `>= 2` Tier-1/2 independent web origins.
     - `[Inferred]` — logical deduction/extrapolation from verified evidence (explicitly separates premise from inference).
     - `[Disputed]` — unresolved conflict across credible sources or missing authoritative confirmation (surfaced in Report Zone 1).
   - **Zero Dead/Fabricated Citations:** Every cited URL/file path must appear in session tool outputs or disk checks; `QC-RES` verifies no ungrounded URLs or `[Verified]` tags backed by `< 2` external origins.

---

#### F. `designer` — Story Map -> Breadboard -> 5 UI States -> WCAG 2.2 AA -> Live Prototype

**Problem solved:** Generating pretty static mockups with dead-end buttons, missing error/empty states, invisible dark/light contrast failures, microscopic mobile targets (`< 24px`), or `edit_guard_v2` blocking HTML prototype writes.

1. **Stage 1 — User Story Map + Breadboard (`0` Dead-Ends):**
   - Map user journey horizontally (`Entry -> Core Flow -> Manage -> Recover -> Settings`).
   - Author a Shape Up **Breadboard** (`Places -> Affordances -> Connections`) in Spec `§2c`/`§3c` and verify graph completeness: every modal, drawer, error banner, and secondary screen has a reachable entry affordance AND explicit exit/back/cancel/escape route (**`0` dead-end nodes**).
2. **Stage 2 — Mandatory 5-State UI Matrix (`Spec §4` / Design Matrix):**
   - Every primary screen/component MUST specify all **5 states**:
     1. **Empty:** Clear explanation + primary CTA (no blank canvas).
     2. **Loading / Pending:** Skeleton/progress indicator + disabled duplicate-submit protection.
     3. **Populated / Happy + Overflow:** Long strings (`truncate` / `break-words` / `min-w-0`), large counts, numeric tabular alignment (`tabular-nums`).
     4. **Partial / Degraded / Offline:** Stale badge, partial render, retry trigger.
     5. **Error:** Plain-language cause + actionable recovery keeping user's form/input intact.
3. **Stage 3 — WCAG 2.2 AA Compliance Checklist (`QC-DES`):**
   - **1.4.3 Contrast (Minimum):** Normal text `>= 4.5:1`, large text (`>= 18pt` or `>= 14pt` bold) `>= 3:1` in BOTH Light and Dark themes.
   - **1.4.11 Non-Text Contrast:** Form input borders, toggle tracks, icons, focus rings, and chart elements `>= 3:1` against adjacent surface.
   - **2.4.7 & 2.4.11 Focus Visible & Focus Not Obscured:** Every interactive element has clear `:focus-visible` ring (`>= 2px`) and sticky headers/toolbars never fully obscure focused items on Tab navigation.
   - **2.1.1 & 2.4.3 Keyboard Tree:** Full `Tab / Shift+Tab / Enter / Space / Escape` reachability in logical visual order.
   - **2.5.8 Target Size (Minimum) & 2.5.7 Dragging Alternatives:** Every interactive target `>= 24 × 24` CSS px (recommended `44 × 44` on mobile touch) + single-pointer button alternatives for any drag/slider interaction + clean responsive layout at **`360px`** mobile width (`0` horizontal page overflow).
4. **Stage 4 — Interactive Dual-Surface HTML Prototype + Chrome DevTools Verification (`QC-DES`):**
   - Build interactive clickable prototype covering all 5 states (with state-switcher bar in standalone Hologram view so reviewers can inspect Empty/Loading/Populated/Degraded/Error directly!).
   - Verify via `chrome-devtools` (`tdq devtool-mcp`):
     - `take_snapshot` (semantic accessibility roles, labels, landmarks, `uid` tree).
     - `list_console_messages` (`0` JS/CSP errors), `list_network_requests` (`0` 4xx/5xx).
     - Viewport check at **`360×800`** (mobile) and **`1280×800`** (desktop) + optional `tdq_vision_diff.py` (`scripts/tdq_vision_diff.py:1-19`) if visual PNG/Figma reference was supplied.

---

## 2. Solving the `generative_ui` × `Tailscale Serve` × `TDQ Hooks` Collision (Dual-Surface Hologram Architecture)

### 2.1 Root-Cause Anatomy of the Three-Way Collision (`file:line` Verified)

Inspecting the actual Antigravity skill and TDQ Rust/Python stack reveals **five concrete defects** if you try to treat a `generative_ui` widget as a Tailscale-served report (or vice versa):

| # | Collision Point | Exact Source Evidence (`file:line`) | Concrete Runtime Failure |
|---|---|---|---|
| **C1** | **Rust `edit_guard_v2` hard-blocks `<appData>/brain/`** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:359-400, 884-927, 3081-3149`; `plugins/tdq-workflow-agy/hooks.json:19` | `generative_ui/SKILL.md:15-19` requires writing `.html` directly into `<appData>/brain/<conv-id>/` via native `write_file` (so `ArtifactMetadata` attaches). In `handle_edit_guard_v2` (`:3136-3144`), `resolve_rel_in_project` returns `None` (`in_docs = false`), and `is_swarm_plan_json_target` (`:359-400`) ONLY whitelists `<brain>/<conv-id>/.system_generated/swarm/plan.json`. Thus **every `generative_ui` write during an active TDQ request is hard-denied** by `check_p1_zero_downgrade_guard` (`:884-927`) in `investigate` domains (`data-analytics`, `finance-quant`, `designer`, `deep-research`, `security`, `cto`) AND denied in `analyze|spec|plan` phases even in `build` mode (`:3093-3101`)! |
| **C2** | **Subagent Scoped-Write blocks `.py`/`.sql`/`.html` in `artifacts/`** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:233-249, 3061-3070` vs `doc_lint_cmd.rs:1255-1274` | `doc_lint_cmd.rs:1255-1274` explicitly treats `docs/tdq/artifacts/` as non-product diagnostic space. Yet `is_investigation_artifact_target` (`pre_tool_use.rs:234-237`) ONLY permits `.md`, `.json`, `.jsonl`, `.txt`! If an explorer/analyst subagent writes `docs/tdq/artifacts/<slug>/profile.py`, `queries.sql`, or `hologram.html`, `[TDQ:SCOPED-WRITE]` blocks it. (Main-agent shell writes also trigger `mutates_outside_docs_any` `command_parser.rs:1637-1651` if redirecting outside `docs/`.) |
| **C3** | **`tdq doc url` confines HTTP serving strictly to `<repo>/docs/`** | `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs:24, 466-499`; `scripts/tdq_doc_server.py:64-94, 1167-1186` | `validate_doc_url_target` strips `repo_root` and rejects anything outside `docs/` (except root `README.md`/`CHANGELOG.md`). Thus `<appData>/brain/<conv-id>/widget.html` CANNOT be served by `tdq doc url`! Furthermore, `_ALLOWED_EXTENSIONS` (`tdq_doc_server.py:65-79`) lacks `.csv`/`.webp` for raw data downloads if linked directly. |
| **C4** | **`Tailscale Serve` path mounts & IP drift vs `tdq doc url`** | `doc_cmd.rs:152-159, 611-630`; `tdq_doc_server.py:359-375`; host `tailscale serve status` | `tdq doc url` emits plain HTTP `http://100.x.y.z:18470/docs/...` using Tailscale CGNAT IPv4 (`doc_cmd.rs:152-153`), while `tailscale serve` provides **HTTPS** (`https://<DNSName>/<mount>/...`). Live host `tailscale serve status` proxies separate mounts (`/tdq-workflow-reports -> http://192.168.1.92:18470/docs/tdq/reports`, `/tdq-workflow-spec`, `/tdq-workflow-plan`, `/tdq-workflow-qc`): (1) **no `/tdq-workflow-artifacts` mount exists**, (2) mounting `/docs/tdq/reports` directly breaks relative links like `../artifacts/<slug>/...`, and (3) hardcoding LAN IP `192.168.1.92` breaks when `tdq doc ensure` binds to Tailscale IP `100.78.55.36` or when DHCP IP changes! |
| **C5** | **CSS Token, `:root`, Theme & Viewport Collision** | `generative_ui/SKILL.md:29-84, 116-155` vs `scripts/archify_portal.py:130-155, 316-331` | `generative_ui` **forbids `:root` fallback declarations** (`SKILL.md:54-55`), uses `<body class="bg-transparent text-[var(--foreground)]">`, relies on host-injected `--card`/`--border`/`--primary`/`--chart-1..6`, and syncs `<canvas>` via host `themechange` event. When that HTML opens standalone in Safari/Chrome over Tailscale HTTPS: **every `var(--*)` is undefined**, `bg-transparent` falls back to unstyled browser white (breaking dark mode & contrast), borders/charts vanish, and `themechange` never fires. Conversely, declaring `:root` colors inside an inline `<agent-embed>` breaks Antigravity's live host theme! Also `archify_portal.py:130-155` uses a totally separate token set (`--bg`, `--panel`, `--text`) and zero external CDNs, whereas `generative_ui` relies on `https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js`. |

---

### 2.2 The Dual-Surface Hologram Architecture (Complete Solution)

Instead of forcing one HTML file to violate either `generative_ui` CSP/theming OR standalone Tailscale rendering, separate **data/logic** from **surface rendering** via a clean **One-Source, Two-Surface** pipeline:

```
   [Data Script / Design Spec / Eval Output]
                      │
                      ▼
   docs/tdq/artifacts/<slug>/hologram-data.json   (Single Source of Truth, git-tracked)
             ┌────────┴────────┐
             │                 │
             ▼                 ▼
  SURFACE 1: Inline Widget    SURFACE 2: Standalone Hologram (Repo-Persisted)
  <appData>/brain/<conv-id>/  docs/tdq/reports/<slug>-hologram.html
  <slug>-widget.html          (or docs/tdq/artifacts/<slug>/hologram.html)
  - ArtifactMetadata:true     - Validated by tdq doc url + Tailscale Serve HTTPS 200
  - <agent-embed> in chat     - Host-safe Token Bridge + OS dark/light + manual toggle
  - NO :root overrides        - Full multi-tab explorer, tables, 5-state switcher, CSV export
  - <= 450px tall, 1 control  - Self-contained CSS fallback (works even if gstatic offline)
```

#### Concrete Engineering Specifications for Both Surfaces:

##### 1. Surface 1 — Antigravity Inline `<agent-embed>` Micro-Widget
- **Location:** `<appDataDir>/brain/<conversation-id>/<slug>-widget.html` (created via native `write_file` with `ArtifactMetadata: { UserFacing: true, RequestFeedback: false }`).
- **Strict `generative_ui/SKILL.md` Compliance:**
  - Head includes ONLY `<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>`.
  - `<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">` — **ZERO `:root` declarations**, ZERO `var(--vscode-*)` / `var(--app-*)`.
  - Uses ONLY host tokens: `bg-[var(--card)]`, `border-[var(--card-border)]`, `text-[var(--foreground)]`, `text-[var(--muted-foreground)]`, `accent-[var(--primary)]`, `var(--chart-1..6)`.
  - Compact height **`<= 450px`** (safe on mobile `360px` and desktop `800px` cap), **at most 1 control row** (e.g., metric selector or scenario slider), NO nested `overflow-y-auto` scroll lists, NO `h-screen` / `100vh` / `height: 100%`.
  - `<canvas>` redraws on `window.addEventListener('themechange', draw)` reading `getComputedStyle(document.documentElement)`.
  - Includes a crisp footer caption noting `"Full interactive view available in standalone Hologram link below"` (no fake links inside iframe).
- **Hook Unlock (`pre_tool_use.rs`, coordinated with J3):**
  - Add `is_generative_ui_artifact_target(raw_target)` parallel to `is_swarm_plan_json_target` (`pre_tool_use.rs:359-400`):
    - Strictly validates: `abs_path` resolves inside `resolve_brain_root()` (`<brain>/<conv-id>/<name>.html` or `<brain>/<conv-id>/artifacts/*.html`), NO symlinks anywhere in ancestors, NO `..`, NOT inside `.system_generated/`, extension strictly `.html` (or `.htm`), and `role_opt.is_none()` (main coordinator/agent only, never unprivileged read-only subagent).
    - When `is_generative_ui_artifact_target` is `true`, allow write across `analyze|spec|plan|implement|qc|report` AND `work_kind=investigate` (bypassing `check_code_edit_gates`), while preserving `is_state_target` protection!

##### 2. Surface 2 — Standalone Repo-Persisted Hologram HTML (`Tailscale Serve` + `tdq doc url` Ready)
- **Location & Binding:**
  - Generated into **`docs/tdq/reports/<slug>-hologram.html`** (for `report` / `data-analytics` / `finance-quant` / `designer`) or **`docs/tdq/spec/<slug>-preview.html`** (when custom non-code preview is used), with source scripts/data under `docs/tdq/artifacts/<slug>/`.
  - **Self-Contained Invariant:** Embeds `hologram-data.json` inline via `<script id="tdq-hologram-data" type="application/json">` (escaped with `< -> \u003c`, identical to `archify_portal.py:1072-1083`) so the standalone HTML **never breaks with 404 relative fetches** regardless of whether it is opened via `file:///`, `http://100.x:18470/docs/tdq/reports/...`, or `https://<tailnet>/tdq-workflow-reports/...`!
- **Dual-Theme CSS Variable Bridge (Works Standalone AND in Antigravity Side-Pane):**
  - Why it doesn't break `generative_ui` rules: Surface 2 is NOT an inline `<agent-embed>` widget (`generative_ui/SKILL.md:121-124` explicitly distinguishes standalone artifacts!). Even better, using `:where(:root)` (zero CSS specificity!) ensures that **if** Antigravity ever injects host variables into a side-pane iframe, host `:root`/inline tokens win automatically, while in standalone Chrome/Safari over Tailscale HTTPS, `:where(:root)` + `[data-theme="dark"|"light"]` + `@media (prefers-color-scheme: dark)` provide complete WCAG 2.2 AA palettes:
    ```css
    :where(:root) {
      --background: #f8fafc; --content: #ffffff; --card: #ffffff; --sidebar: #f1f5f9;
      --border: #cbd5e1; --card-border: #e2e8f0;
      --foreground: #0f172a; --muted-foreground: #475569; --placeholder: #64748b; --code-foreground: #1e293b;
      --primary: #1d4ed8; --primary-foreground: #ffffff; --secondary: #e2e8f0; --secondary-foreground: #0f172a;
      --accent: #0284c7; --link: #1d4ed8; --success: #15803d; --warning: #b45309; --error: #b91c1c;
      --chart-1: #2563eb; --chart-2: #0d9488; --chart-3: #d97706; --chart-4: #7c3aed; --chart-5: #e11d48; --chart-6: #475569;
    }
    @media (prefers-color-scheme: dark) {
      :where(:root:not([data-theme="light"])) {
        --background: #060c18; --content: #0f172a; --card: #0f172a; --sidebar: #162035;
        --border: #24324b; --card-border: #24324b;
        --foreground: #f1f5f9; --muted-foreground: #94a3b8; --placeholder: #64748b; --code-foreground: #e2e8f0;
        --primary: #38bdf8; --primary-foreground: #060c18; --secondary: #1e293b; --secondary-foreground: #f1f5f9;
        --accent: #38bdf8; --link: #7dd3fc; --success: #34d399; --warning: #fbbf24; --error: #fb7185;
        --chart-1: #38bdf8; --chart-2: #34d399; --chart-3: #fbbf24; --chart-4: #a78bfa; --chart-5: #fb7185; --chart-6: #94a3b8;
      }
    }
    :root[data-theme="dark"] { /* same dark tokens so explicit button toggle overrides OS */ }
    :root[data-theme="light"] { /* same light tokens */ }
    ```
  - **Offline / No-CDN Resilience:** Include `<script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>` for Antigravity CSP compatibility **PLUS** a compact `~2 KB` inline `<style>` baseline for `.holo-shell`, `.holo-grid`, `.holo-card`, `.holo-table`, `.holo-btn`, `.holo-badge`, `body { margin: 0; background: var(--background); color: var(--foreground); font: 14px/1.6 system-ui, -apple-system, sans-serif; }` so the page renders cleanly even offline on an isolated tailnet or mobile phone if `gstatic` fails!
  - **Mobile `360px` & WCAG 2.2 AA Built-In:**
    - Viewport meta `<meta name="viewport" content="width=device-width, initial-scale=1">`, fluid `min-w-0`, 1-col below `640px` expanding to 2–3 cols at `sm:`/`lg:`, `overflow-x-auto` table wrappers, `>= 44×44px` touch buttons on mobile (`>= 24×24px` desktop per WCAG 2.2 `2.5.8`), `:focus-visible` `2px` outline, Light/Dark toggle persisted in `localStorage`, and dual event listener (`window.addEventListener('themechange', ...)` + button toggle + `matchMedia` change).

##### 3. Tailscale Serve + `tdq doc url` + Archify Gate Integration
1. **Fix `tdq_doc_server.py` & `tailscale serve` Proxy Hygiene:**
   - **Recommended Tailscale Serve Route:** Instead of proxying hardcoded LAN IP `192.168.1.92:18470/docs/tdq/reports` (which breaks on DHCP change or when `tdq doc ensure` binds Tailscale IP `100.78.55.36`), expose a **unified project docs root** or bind `tdq doc ensure` with deterministic loopback fallback when behind `tailscale serve`:
     - E.g. `tailscale serve --bg --set-path /<project>-docs http://127.0.0.1:18470/docs` (plus keeping `/<project>-reports -> .../docs/tdq/reports` if already configured, or better: `tdq doc url` checks active `tailscale serve status --json` when `TDQ_DOC_USE_TAILSCALE_SERVE=1` or emits side-by-side `file:///`, `http://<tailscale-ip>:18470/docs/...`, and `https://<DNSName>/<mount>/...`!).
     - Note `tdq_doc_server.py:986, 1256` binds to a *single* validated IPv4 (`100.64.0.0/10` OR `RFC 1918` OR `127.0.0.1`). If `tdq_doc_server.py` binds to `100.78.55.36:18470`, a `tailscale serve` rule pointing to `http://127.0.0.1:18470` returns `502 Bad Gateway`! **Critical design note for P0/P1:** Either (a) `tailscale serve` proxies `http://<tailscale-ip>:18470` (or `tdq_doc_server` supports optional `--also-loopback` / reads `TDQ_PREVIEW_HOST=127.0.0.1` when `tailscale serve` is active and maps `http_url` to `https://<DNSName>/<mount>/...`), OR (b) `tdq doc url` probes `tailscale serve status --json` to match active mounts and surface the live HTTPS URL automatically alongside `file:///`!
   - **Expand `_ALLOWED_EXTENSIONS` safely (`tdq_doc_server.py:65-79`):** Add `.csv`, `.webp` (strict `text/csv; charset=utf-8` / `image/webp` with existing `X-Content-Type-Options: nosniff` `:733`) so standalone `data-analytics` Hologram portals can offer verified raw-data table downloads under `docs/tdq/artifacts/<slug>/`.
2. **How Standalone Hologram Interoperates with `check_report_before_idle` (`state_cmd.rs:1714-1739`):**
   - Today `set phase=idle` refuses to close unless `docs/tdq/reports/<slug>.manifest.json` (`docs/tdq/reports/<slug>.html`) is `"current"`.
   - **Clean Integration (Zero Gate Bypass):** Keep `docs/tdq/reports/<slug>.html` as the canonical bound report artifact (`manifest.json` `"current"`), AND support two seamless modes:
     - **Mode A (Paired Hologram — 0 change to `archify_portal.py`):** Render standard `docs/tdq/reports/<slug>.html` (`tdq archify render --type drilldown`), generate `docs/tdq/reports/<slug>-hologram.html` (`Dual-Surface Hologram`), link it prominently in `docs/tdq/reports/<slug>.md` + chat Layer 3 (`tdq doc url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/reports/<slug>-hologram.html docs/tdq/qc/<slug>.md`).
     - **Mode B (`tdq archify render --type hologram` — Recommended v2.5 upgrade):** Allow `tdq archify render` (`scripts/tdq_archify.py:1924-1958`) to accept `--type hologram` with a validated standalone Hologram HTML (`0` missing vars, `:where(:root)` theme bridge, `<slug>-hologram` or directly `--out docs/tdq/reports/<slug>.html`), running deterministic HTML hygiene checks (`no bare var(--*) without fallback`, `viewport meta`, `no script src outside allowlist/self-contained`, `json payload escaped`) and generating the standard `manifest.json` + `bind_document`! That way non-coding `data-analytics`/`designer` reports get **one unified interactive HTML** at `docs/tdq/reports/<slug>.html` that satisfies `state_cmd.rs:1727` natively!
3. **Subagent Artifact Write Fix (`pre_tool_use.rs:233-249`):**
   - Extend `is_investigation_artifact_target` (`pre_tool_use.rs:234-237`) ONLY inside `docs/tdq/artifacts/<active_slug>/` (NOT `docs/tdq/research/`) to allow `.py`, `.sql`, `.csv`, `.tsv`, `.html`, `.svg`, `.png` alongside `.md`, `.json`, `.jsonl`, `.txt` — **gated on** `domain.artifact_exec_policy` (`allow_artifact_scripts: true` for `data-analytics`, `finance-quant`, `ai-ml`, `hardware-iot`, `designer`). Still keep `evidence*`, `trial_*.json`, `rec_*.json` blocked (`:239-240`) and block any `..` or symlink traversal (`:212-216, 127-147`).

---

## 3. Template & Lint Mismatch Audit (`spec-template`, `plan-template`, `report-template`, `qc.md`)

### 3.1 Token Budget Reality Check (`R13 <= 3,500` tokens)

From `scripts/defaults/token-budget.json` (and `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:18`):

| Template / Reference File | Current Tokens | `R13` Cap (`3,500`) | Remaining Headroom | Implication for v2.5 Multi-Domain Adaptation |
|---|---|---|---|---|
| `skills/tdq-spec/references/spec-template.md` | **2,995** | 3,500 | **505 tok** | Cannot paste 6 domain templates inline! Must replace rigid code-only phrasing with **domain-neutral slot labels + 1 compact pointer** (`<= +200` tok). |
| `skills/tdq-plan/references/plan-template.md` | **3,039** | 3,500 | **461 tok** | Nearly full! Must use a **polymorphic task card** (`Chạm:/Sinh ra:`, `Neo/Công cụ:`, `Test:/Kiểm:`) + short pointer (`<= +180` tok) to lazy domain guide. |
| `skills/tdq-qc-report/references/report-template.md` | **1,995** | 3,500 | **1,505 tok** | Plenty of headroom (`+1,505` tok) for Hologram slot + optional PR body rule + non-code summary guidance. |
| `skills/tdq-qc-report/references/qc.md` | **1,971** | 3,500 | **1,529 tok** | Plenty of headroom to add domain QC gates (`QC-DATA/QUANT/AIML/IOT/RES/DES`) or point cleanly to shared matrix. |
| `skills/tdq-spec/references/archify-ba.md` | **1,614** | 3,500 | **1,886 tok** | Plenty of headroom for `Dual-Surface Hologram` + non-code `ba-preview` examples. |
| `skills/tdq-qc-report/references/presentation-standards.md` | **3,196** | 3,500 | **304 tok** | Tightest file! Only add compact inline-widget/Hologram link rule (`<= +80` tok). |

*(Note: Any verbose per-domain contract examples belong in a new lazy reference such as `skills/tdq-deep/references/domain-workflows.md` or `expert-personas.md` budgeted `<= 2,800–3,000` tok, never dumped inside `spec-template.md` or `plan-template.md`!)*

---

### 3.2 Exact Code-Centric Mismatches & Multi-Domain Fixes

#### 1. `skills/tdq-spec/references/spec-template.md` (`124` lines, `2,995` tok)

| Location (`file:line`) | Current Code-Only Assumption | How It Breaks Non-Coding Domains | Clean Multi-Domain Adaptation |
|---|---|---|---|
| **`§2b. Ranh giới module`** (`:48-51`) & **`R10`** (`doc_lint_cmd.rs:721-755`) & **`tdq_archify.py:2264-2297`** | Requires `Module | Vùng file (<đường/dẫn>) | Phụ thuộc | Đầu ra §2`; `scaffold --from-spec` scans file extensions (`_TECH_BY_EXT`, `:2120-2130` lacks `.sql`, `.html`, `.ipynb`). | Forces `data-analytics` / `designer` / `deep-research` to invent fake `<src/foo.py>` paths; in `build` mode (`ai-ml`, `hardware-iot`, `designer` app), `R10` fails if `## 2b.` is renamed! | Keep heading `## 2b. Ranh giới module` <!-- i18n-allow --> (or add alias `## 2b. Ranh giới thành phần / dữ liệu` in `R10`!), widen column 2 hint to `<đường/dẫn | bảng/nguồn dữ liệu | màn hình/flow | câu hỏi nghiên cứu>`, and extend `_TECH_BY_EXT` in `tdq_archify.py:2120` with `.sql`, `.html`, `.css`, `.ipynb`, `.c`, `.cpp`, `.sv`. |
| **`§2c. Luồng hoạt động`** (`:53-73`) & **`archify-ba.md`** | Hardcodes `User -> Core -> Store` `sequenceDiagram` and `["Python", "Rust"]` `tech_stack`. | Doesn't fit Data Lineage (`Raw -> Profile -> Join -> Stats -> Hologram`), UX Breadboard (`Places -> Affordances`), Research Triangulation, or Robot Safety FSM. | Note 4 canonical `§2c` diagram patterns by domain (`Sequence/System` for Code/Billing, `Flowchart Data Lineage` for Data/Quant/ML, `StateDiagram FSM` for Hardware/IoT, `Flowchart Breadboard` for Design) + `allow-shallow`/Hologram preview support. |
| **`§3c. Giải thuật & Xử lý cốt lõi`** (`:87-90`) | Forces `Độ phức tạp: Time O(...), Space O(...)`. | Nonsensical on UX design, multi-source research, or SQL cohort contracts. | Make complexity line **polymorphic**: `Code/ML: Time/Space O(...) | Data/Quant: Grain, TZ & Join invariants | Research: Triangulation & contradiction rule | Design: 5 UI States & zero-dead-end rule | IoT: Watchdog & bus timing SLA`. |
| **`§4. Yêu cầu bắt buộc`** (`:96-98`) | Forces `TDQ_LOG=0`, unit test per component, `rules/lang-*.md`. | Irrelevant for `designer` prototypes or `deep-research`; omits WCAG 2.2, `Decimal` precision, and `>= 2` origins! | Split into **Software Baseline** (`TDQ_LOG=0`, unit tests — `KHÔNG ÁP DỤNG` if no product code) + **Domain Mandatory Contracts** (1-line selector per domain pointing to `domain-workflows` / `expert-personas`). |
| **`§5. Ràng buộc & rủi ro`** (`:100-105`) | Assumes `docs/kien-truc.md` exists (`chép từ docs/kien-truc.md`). | Standalone data/research/design workspaces often have no `docs/kien-truc.md`. | Allow `docs/kien-truc.md` **OR** upstream domain contract (`Analytical Contract`, `Hardware Datasheet/Safety Envelope`, `Brand/WCAG 2.2 Baseline`, `Source Tier Policy`). |
| **`§6. QC & DoD`** (`:107-115`) & **`R14`** (`doc_lint_cmd.rs:1170-1201`) | Only mentions `tdq_vision_diff.py` for UI/HTML; `build` thresholds require numeric `Đo trước`. | Misses Accessibility Tree (`chrome-devtools`), `QC-DATA/QUANT/AIML/IOT/RES/DES`; greenfield `ai-ml`/`hardware-iot` thresholds like `> 90% accuracy` or `<= 150 ms` fail `R14` if author writes `—` for `Đo trước`. | Clarify `Đo trước`: for greenfield `build` targets with no prior code, record baseline benchmark or `0 (greenfield — đo bằng baseline/mock trong QC)` (contains digit `0` + context, satisfies `doc_lint_cmd.rs:1140` cleanly!), and cite domain QC gate (`QC-*`) + Accessibility Tree before `tdq_vision_diff.py`. |

---

#### 2. `skills/tdq-plan/references/plan-template.md` (`106` lines, `3,039` tok)

| Location (`file:line`) | Current Code-Only Assumption | How It Breaks Non-Coding Domains | Clean Multi-Domain Adaptation |
|---|---|---|---|
| **`Quy tắc thi hành`** (`:40-43`) | Item 2 demands `tdq test vung-cham` per task; Item 3 demands `tdq archify sync-master`. | Non-code scripts in `docs/tdq/artifacts/<slug>/` or HTML prototypes don't live in product test suites or `master.model.json`. | Scope `tdq test vung-cham` and `sync-master` explicitly to product source/core edits (`if has_code`), and state: *"Artifact/Design/Research tasks run self-contained script or browser/citation checks (`Test:`)."* |
| **`Ràng buộc toàn cục & Bản đồ Sở hữu`** (`:50-55`) | Hardcodes `<= 50 LOC, cyc <= 10, cog <= 15, giữ nguyên chữ ký public`, `<symbol_or_schema>`. | Fails to capture analytical contract ownership, dataset schema ownership, or prototype screen-state ownership; note `doc_lint_cmd.rs:1965` ONLY requires Ownership Map when `contract_tasks >= 2` (i.e. `has_code || has_config`). | Generalize Ownership Map column 1 to `<symbol | dataset/contract | screen/state | RQ cluster>` when multi-task handoffs exist, and scope `LOC/cyc/cog` to product code. |
| **`P1` Task Card** (`:58-74`) & **`Px — Log & test bắt buộc`** (`:83-88`) | Hardcodes `Chạm: <src/file.py>`, `Neo & Công cụ: Edit trên <file> tại <hàm()>`, `assert <a == b>`, plus `Tx.1 Log service` & `Tx.2 Unit test`. | Note `doc_lint_cmd.rs:1255-1274, 1731-1748` ALREADY exempts `docs/tdq/artifacts/` and non-`EXT_CODE` files from `check_r15_full`! Yet the template pushes models to hallucinate `Edit trên ...` or add meaningless `Tx.1`/`Tx.2` tasks! | Add 2 concise inline alternatives in template comments (`<= 6` lines): (1) **`Chạm / Sinh ra:`** accepts `docs/tdq/artifacts/<slug>/...`, `docs/tdq/research/...`, or `docs/tdq/reports/...`; (2) **`Neo & Công cụ:`** accepts `Write/Run python3` (Data/ML/HIL), `search_web/tavily` (Research), or `write_file + chrome-devtools` (Design); (3) **`Px`:** generalize `(Không có runtime code sản phẩm → ghi Log & Unit test: BỎ — <domain reason>)` <!-- i18n-allow -->. |
| **`Cụm song song`** (`:77-78`) | Mandates `Workspace: branch` for parallel subagents. | For `work_kind=investigate` non-code domains (`deep-research`, `data-analytics` read-only shards), `build-quality.md:79` uses `no_worktree` + `tdq team evidence add|merge`. | Add 1 clause: `Workspace: branch` for concurrent code/artifact writers; `no_worktree + evidence add|merge` for read-only investigation shards. |

---

#### 3. `skills/tdq-qc-report/references/report-template.md` (`59` lines, `1,995` tok) & Hardcoded Gates (`state_cmd.rs`, `doc_lint_cmd.rs`)

| Location (`file:line`) | Current Code-Only Assumption | How It Breaks Non-Coding Domains | Clean Multi-Domain Adaptation |
|---|---|---|---|
| **`verify_report_sections`** (`state_cmd.rs:1668-1692`; `tdq_state.py:3215-3229`) | Requires exact 4 strings (`trước request`/`before request`, `sau request`/`after request`, `đã test`/`what was tested`, `kết quả test`/`test result`) before `set phase=idle`. | Awkward on `deep-research` or `data-analytics` where user expects "Phạm vi/Giả định ban đầu", "Phương pháp kiểm chứng", "Phát hiện & Số liệu". | Keep backward compat with the 4 existing pairs **AND** extend `verify_report_sections` aliases (`("đã test", "what was tested", "phương pháp kiểm chứng", "verification method")`, `("kết quả test", "test result", "kết quả kiểm chứng", "findings & verification")`), while updating `report-template.md` with clear non-code usage guidance. |
| **`check_report_before_idle`** (`state_cmd.rs:1714-1739`; `tdq_state.py:3230-3253`) | Blocks `set phase=idle` if `docs/tdq/reports/<slug>.manifest.json` (`<slug>.html`) is missing/stale. | Forces `data-analytics`, `finance-quant`, and `designer` to either build a redundant `archify_portal` diagram OR run `--bo-qua-archify`, even when they built a richer interactive HTML Hologram! | Support `tdq archify render --type hologram` (producing a verified `.manifest.json` + binding for `docs/tdq/reports/<slug>.html`) OR paired `<slug>-hologram.html` linked from bound `<slug>.html` (`§2.2`). |
| **`R18` Zone-1 Scope & Backtick Density** (`doc_lint_cmd.rs:2641-2701, 2809-2847`; `doc_lint.py:2058-2404`) | Scans everything between `# BÁO CÁO` and `Đã test gì` as Zone 1 (`<= 60` words/item, `<= 3` backticks/100w, `0` raw paths/snake_case calls/`--flags`). | (1) If Zone 1 uses `"Phương pháp kiểm chứng"` instead of `"Đã test gì"`, `_R18_REPORT_L2_RE` (`doc_lint.py:2058-2063`, `doc_lint_cmd.rs:2642`) WON'T stop scanning Zone 1, so Zone-2 SQL/file paths get flagged by `R18`! (2) `data-analytics` / `finance-quant` Zone-1 summaries wrapping field names like `` `net_revenue` ``, `` `Sharpe=1.42` ``, or `[Verified]` in backticks breach `3/100w`! | 1. Add `"phương pháp kiểm chứng" / "verification method"` to `_R18_REPORT_L2_RE` in Rust & Python (`doc_lint_cmd.rs:2642`, `doc_lint.py:2059`)! <br>2. Rule in `report-template.md` & `presentation-standards.md`: **Never wrap numbers, currencies (`$1.42M`), metrics, or epistemic tags (`[Verified]`) in backticks in Zone 1** (`$1.42M` and `[Verified]` without backticks pass `R18` cleanly; `12/45` ratios pass `_R18_RAW_PATH_RE` because no file extension or trailing `/`!). |
| **`Đầu ra` & `Archify HTML` line** (`report-template.md:43`) | Only lists `**Đầu ra:** <file chính> · **Archify HTML:** docs/tdq/reports/<slug>.html`. | No slot for inline/standalone Hologram dashboard, prototype URL, Tailscale Serve HTTPS link, or reproducible artifact script directory. | Add explicit slots: `**Hologram HTML:** <link or không có> · **Tạo tác dữ liệu/kiểm chứng:** docs/tdq/artifacts/<slug>/` + side-by-side `tdq doc url` + Tailscale Serve HTTPS URLs in Layer 3. |
| **`## Thân PR (soạn sẵn)`** (`report-template.md:51-53`) | Unconditionally included in template. | Forces fake PR boilerplate on pure `data-analytics`, `deep-research`, or `designer` studies with no code PR. | Mark **`## Thân PR`** as `chỉ bắt buộc khi work_kind == "build" có thay đổi nhánh code; bỏ hoặc ghi "KHÔNG ÁP DỤNG (phi lập trình)" cho investigate/phân tích`. <!-- i18n-allow --> |
| **`qc.md`** (`:28-39`) | `QC-F1..F4` checks tests/Archify/LOC/`TDQ_LOG`; `investigate` only lists generic `QC-I1..I4`. | Missing deterministic pass/fail criteria for Data, Quant, AI/ML, IoT, Research, and Design. | Extend `qc.md` with **Domain QC Gate Table (`QC-DATA`, `QC-QUANT`, `QC-AIML`, `QC-IOT`, `QC-RES`, `QC-DES`)** mapping each domain to its required machine-verifiable JSON artifact (`profile.json`, `metrics.json`, `eval_report.json`, `hil_report.json`, `sources.jsonl`, `a11y_snapshot` + `360px` layout check). |

---

## 4. Prioritized Implementation Delta & Cross-Track Coordination

| Priority | Target Files | Exact Change Summary | Coordination Dependency |
|---|---|---|---|
| **P0** | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` | (1) Add `is_generative_ui_artifact_target` (`<brain>/<conv-id>/*.html`, no symlinks, no `.system_generated/`) bypassing `check_code_edit_gates` for main agent; (2) Expand `is_investigation_artifact_target` (`:234-237`) inside `docs/tdq/artifacts/<slug>/` to allow `.py`, `.sql`, `.csv`, `.html`, `.svg`, `.png` when domain `allow_artifact_scripts: true`. | Coordinate exact `artifact_exec_policy` field names with **J1** & **J3**; add Rust unit tests in `pre_tool_use.rs`. |
| **P0** | `scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs` | Add `.csv`, `.webp` to `_ALLOWED_EXTENSIONS`; integrate `tailscale serve status --json` detection (or unified `/<project>-docs` mount guidance + `TDQ_PREVIEW_HOST` alignment) so `tdq doc url` prints live Tailscale Serve HTTPS links cleanly alongside `http://` & `file:///`. | Coordinate with **J4** on Tailscale Serve rule compatibility & cross-OS `build_agy_plugin.py` parity. |
| **P1** | `scripts/tdq_archify.py`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-qc-report/references/presentation-standards.md` | Add `--type hologram` (or standardized Dual-Surface Hologram template wrapper with `:where(:root)` dual light/dark token bridge, `360px` mobile CSS, `themechange` + toggle sync, offline fallback CSS) + extend `_TECH_BY_EXT` (`:2120`) for `.sql`, `.html`, `.css`, `.ipynb`, `.c`, `.cpp`, `.sv`. | Keep `presentation-standards.md` delta `<= +80` tok (under `3,500` `R13` cap); add `test_hologram_dual_surface.py`. |
| **P1** | `hooks/rust/tdq-dispatch/src/cli/{state_cmd,doc_lint_cmd}.rs`, `scripts/{tdq_state,doc_lint}.py` | Add non-code aliases to `verify_report_sections` (`state_cmd.rs:1676-1681`, `tdq_state.py:3215-3220`) AND matching stop markers in `_R18_REPORT_L2_RE` (`doc_lint_cmd.rs:2642`, `doc_lint.py:2059`) so Zone 1 / Zone 2 boundary never breaks on Data/Research/Design reports. | Coordinate with **J3** (`R20` & Domain QC gates) so Rust and Python stay 100% in parity. |
| **P1** | `skills/{tdq-spec,tdq-plan,tdq-qc-report}/references/*` + new lazy `domain-workflows.md` (or section in `expert-personas.md`) | Apply minimal-token multi-domain adaptations to `spec-template.md` (`<= +200` tok), `plan-template.md` (`<= +180` tok), `report-template.md`, and `qc.md` (`QC-DATA/QUANT/AIML/IOT/RES/DES`), placing verbose domain checklists inside `<= 2,800`-tok lazy reference. | Coordinate exact `R13` token budget & `scripts/defaults/token-budget.json` lock sync with **J4**. |

---

## 5. Verification & Source Ledger

### Directly Inspected Local Files (`file:line` Verified)
- `/Users/tdq/.gemini/antigravity/builtin/skills/generative_ui/SKILL.md:15-155`
- `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:127-418, 847-927, 2006-2112, 3043-3149, 3796-3864, 4034-4148`
- `hooks/rust/tdq-dispatch/src/command_parser.rs:1540-1651`
- `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs:21-24, 119-159, 466-499, 611-656`
- `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:1656-1755, 2137-2177`
- `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:18, 69-73, 721-755, 1130-1201, 1255-1274, 1695-1789, 2544-2860`
- `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs:16-38, 170-192`
- `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs:920-995`
- `scripts/tdq_doc_server.py:48-94, 329-375, 440-481, 720-738, 1167-1237`
- `scripts/tdq_archify.py:1600-1718, 1885-2048, 2120-2130, 2264-2297, 2415-2460`
- `scripts/archify_portal.py:129-158, 316-331, 1072-1083, 1330-1568`
- `scripts/archify_registry.py:61-108, 604-727, 893-1064`
- `scripts/archify_delivery.py:1-15, 296-315, 453-535`
- `scripts/tdq_vision_diff.py:1-55` & `scripts/tdq_devtool_mcp.py:138-292`
- `scripts/doc_lint.py:601-633, 1752-2415`
- `scripts/tdq_state.py:2659-2729, 3200-3253`
- `scripts/defaults/token-budget.json:1-50` & `scripts/defaults/domains/*.json` (all 8 packs)
- `plugins/tdq-workflow-agy/hooks.json:1-52` & `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md:1-21`
- `skills/tdq-spec/references/{spec-template,archify-ba}.md`
- `skills/tdq-plan/references/plan-template.md`
- `skills/tdq-qc-report/references/{qc,report-template,presentation-standards}.md`
- `tests/test_presentation_standards.py:1-117`
- Runtime verification: `tailscale status --json` & `tailscale serve status` (observed active Tailnet `tdqs-macbook-air.tail99896.ts.net` and `/tdq-workflow-*` proxy mounts).

### External Engineering Standards Referenced (`search_web` Verified)
1. **Quant Backtest Anti-Bias & Decimal Precision:** Point-in-Time vintage alignment & +1 bar Shift Test, delisted universe survivorship guard, volume-dependent slippage & 2× cost stress test, Python `decimal.Decimal` ledger reconciliation, and Sharpe > 2.5 smoke alarm.
2. **Data Pipeline Validation:** Staging data profiling (null rates, PK duplicates, schema fingerprinting/drift halt), tolerance-based volume checks, and pre/post-join cardinality & row-preservation assertions.
3. **WCAG 2.2 AA Interactive Standards:** `1.4.3` text contrast (`4.5:1` / `3:1`), `1.4.11` non-text/UI state contrast (`3:1`), `2.4.7` / `2.4.11` Focus Visible & Focus Not Obscured, `2.5.8` Target Size Minimum (`24×24 CSS px`), `2.5.7` single-pointer alternatives, `2.1.1`/`2.4.3` keyboard tree.
