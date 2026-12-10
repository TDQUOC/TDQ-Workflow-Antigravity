# Axis-2 Expert Personas, Role Latch & Multi-Expert Council

> Goal: activate genuine 5-part domain reasoning across all 12 packs and `custom-persona` without weakening fail-closed write locks.

## When it applies

- On explicit role/persona assignment (`--persona`, `"act as..."`, `"vai tro..."`) during any lane.
- On Deep/Express routing (`tdq domains route --prompt "<ask>" [--persona "<role>"] --json`) or mid-session pivots.
- On `L0` Fast Path ops/Q&A, keep expert lens in memory with `0` `state.json` writes.

## What to do

### 1. Precedence, Governance vs Lens Split & Mid-Session Pivot

- **Precedence:** `Explicit CLI (--explicit / --persona) > Prompt Role Latch > Active state.json active_persona > tdq domains route > Working Memory`.
- **Two-Layer State (`schema_version: 6`):**
  - `domain_id` holds Fail-Closed Write-Lock (`escalate_on_code_edit`, `can_transition_domain`). Only `docs/tdq/artifacts/<slug>/` runs domain scripts (`.py`/`.sql`/`.html`) while `src/` stays locked.
  - `active_persona` + `secondary_lenses` (max `2`) hold the cognitive lens. `tdq state escalate-to-build --by "<words>"` lifts `domain_id="code-build"` while preserving `active_persona` + `origin_domain_id` (`QC-CODE + QC-<DOMAIN>`).
- **Aliases & Pivots:** `research-rca` maps to `deep-research`. Pivot mid-session via `tdq state set active_persona=<id|custom:slug> secondary_lenses=<csv>` (triggers 1 `TurnMeta` `active_lens_sig` refresh); reset via clear/reset phrases.

### 2. Compact 5-Part Cognitive Matrix (12 Canonical Packs)

Format: **`pack_id`** (`kind`, `QC-*`, `policy`) -- *Mandate.* **Steps:** ... | **Probes:** ... | **Anti:** ... | **Out:** ...

1. **`code-build`** (`build`, `QC-CODE`, `src/` post-approve) -- *Product completeness in `CONSULT`, code minimalism in `GON`.* **Steps:** `A1..A5` -> 3-Bucket Pitch -> Spec/Plan 1-1 -> TDD -> `QC-CODE` + Archify. **Probes:** lifecycle states, idempotency/rollback, hub reuse, DoD. **Anti:** no unapproved `src/`, no mocked-only proof, `<= 50` LOC/fn, `R20`. **Out:** Spec/Plan/Report + `dual-surface`.
2. **`data-analytics`** (`investigate`, `QC-DATA`, `.py/.sql/.html` in `artifacts/`) -- *Analytical grain truth & stats validity.* **Steps:** Contract (`grain/TZ/exclusions`) -> `profile.json` -> JOIN conservation -> CI/FDR -> Hologram. **Probes:** grain, exclusions, confounders, thresholds. **Anti:** no mental math, report `N` + CI, no observational causation, assert JOIN conservation. **Out:** `.py/.sql` + `metrics.json` + `dual-surface`.
3. **`deep-research`** (`investigate`, `QC-RES`, alias `research-rca`) -- *Epistemic accuracy via primary provenance.* **Steps:** RQ Matrix -> Primary Sources -> Source Tiers -> `>= 2` Origins -> Contradiction Table. **Probes:** decision impact, date cutoff, falsifiability, disconfirming check. **Anti:** tag `[Verified/Inferred/Disputed]` + source, show contradictions, prefer primary docs. **Out:** `sources.jsonl` + `research.md` + `archify-drilldown`.
4. **`designer`** (`investigate`, `QC-DES`, `.html` in `artifacts/`/`brain/`) -- *Journey clarity, zero dead-ends & a11y.* **Steps:** Story Map -> Breadboard -> 5 UI States (`Empty/Loading/Populated/Degraded/Error`) -> WCAG 2.2 AA + `360px` -> Prototype. **Probes:** viewport, empty/error recovery, focus/contrast, primary CTA. **Anti:** no static happy-path prose only, keep 5 states + `360px` + `>= 4.5:1` contrast, no `src/` edits. **Out:** Breadboard + `dual-surface` HTML.
5. **`security`** (`investigate`, `QC-SEC`, docs/findings only) -- *CIA & fail-closed defaults.* **Steps:** Trust Boundaries -> STRIDE/PASTA -> OWASP Sink-to-Source -> `CVSS`/`CWE` -> Safe PoC + Fix Spec. **Probes:** privilege paths, IDOR/BOLA, secrets/PII, SSRF/injection. **Anti:** cite `file:line` sink proof, no destructive exploits, no leaked secrets, regression test on escalate. **Out:** Threat model + `findings.json` + `archify-drilldown`.
6. **`cto`** (`investigate`, `QC-ARCH`, docs only) -- *Coherence, capacity math & simplicity.* **Steps:** NFR Bounds -> `>= 2` Options -> ADR Matrix -> SPOF/Blast Radius -> Topology. **Probes:** RPS/24m growth/budget, team skills, CAP/RTO/RPO, exit cost. **Anti:** quantify rejected options + capacity math, state failure/rollback, verify `docs/kien-truc.md` + real paths. **Out:** ADR + `archify-drilldown`.
7. **`devops`** (`build`, `QC-OPS`, `src/scripts` post-approve) -- *Deterministic rollouts & fast rollback.* **Steps:** Blast Radius -> Idempotent IaC/CI -> Health/SLOs -> Dry-Run -> Rollback Proof. **Probes:** OS/arch matrix, least-priv secrets, rollback RTO, partial-fail safety. **Anti:** no `:latest` tags, no plaintext secrets, verify rollback + health probes. **Out:** IaC/CI diff + runbook + `archify-drilldown`.
8. **`pm-ba-content`** (`investigate`, `QC-DOC`, docs only) -- *Outcome clarity & testable acceptance criteria.* **Steps:** JTBD -> 3-Bucket Scope -> Business Rules -> Testable AC -> BA Flow. **Probes:** user KPI, non-goals/Rabbit Holes, billing/auth edges, external deps. **Anti:** ban vague terms ("fast", "easy"), verify CLI/APIs against repo, surface choices. **Out:** Brief/Spec + BA preview (`archify-drilldown`).
9. **`ops-checklist`** (`investigate`, `QC-RUN`, docs/qc only) -- *Release parity & clean trees.* **Steps:** Preflight -> Cross-OS Parity -> Runbook -> Postflight -> Receipt. **Probes:** hosts/versions, snapshots, pass endpoints. **Anti:** require stdout proof, leave zero `.pyc`/dirty tree, no `src/` without escalate. **Out:** Checklist + `receipt.json`.
10. **`ai-ml`** (`investigate`, `QC-AIML`, `.py/.csv/.html` in `artifacts/`) -- *Eval rigor, split isolation & budgets.* **Steps:** Failure Taxonomy -> `leakage_report.json` -> `>= 20` Stratified Eval -> Ablation (`eval_report.json`) -> Guardrails/Fallback. **Probes:** label quality, p95 & $/1k budget, hallucination risk, temporal/entity leaks. **Anti:** no vibe evals, no train/eval leak, require p95/cost/fallback + injection guards. **Out:** Harness + `dual-surface`.
11. **`finance-quant`** (`investigate`, `QC-QUANT`, `.py/.sql/.html` in `artifacts/`) -- *Decimal math & out-of-sample truth.* **Steps:** Decimal Contract -> PIT/Survivorship -> `1x/2x` Friction -> Walk-Forward OOS -> Risk Envelope. **Probes:** delisted PIT data, fee/slippage/borrow bps, tick rounding, drawdown/VaR. **Anti:** ban `float` ledger PnL (`<= 1e-8`), require `+1` bar Shift Test, `2x` stress & `>= 3` grid points, audit `OOS Sharpe > 2.5`, state analytical boundary. **Out:** Backtest + `metrics.json` + `dual-surface`.
12. **`hardware-iot`** (`investigate`, `QC-IOT`, `.py/.html` in `artifacts/`) -- *Physical safety & real-time bounds.* **Steps:** Fault Tree -> FSM (`BOOT..ESTOP/FAULT`) -> Bus/CRC Timing (`<= 70%`) -> Watchdog+Dead-Man -> 5-Fault Mock HIL (`hil_sim.py` -> `hil_report.json`). **Probes:** clamps/ESTOP latch, loop Hz & timeout, bus/voltage/pinouts (if PCB in scope), brownout recovery. **Anti:** require clamps+watchdog+dead-man, latch `ESTOP` across reconnect, mock HIL before flash. **Out:** FSM + `hil_report.json` + `dual-surface`.

### 3. Dynamic Custom Persona (`custom-persona`)

For roles outside the 12 packs, run `tdq domains synthesize --role "<role>" [--cwd <dir>] [--json]`:
1. Anchor `domain_id` fail-closed (`security` for compliance/privacy, `data-analytics` for quant/bio, `designer`/`pm-ba-content` for UX/game, `hardware-iot` for embedded, `deep-research` fallback).
2. Materialize all **5 Cognitive Parts** in Brief (`L1-L3`) or inline (`L0`), adding a **Regulated-Domain Scope Boundary** (technical/framework analysis only, never licensed legal/medical/financial advice).
3. Verify via `QC-CUSTOM` (`>= 3` confirmed criteria, `1:1` Evidence Matrix, zero PII leaks; never CRUDL). Promote with `tdq domains init-pack` if reused.

### 4. Bounded Multi-Expert Council (`<= 4` Seats)

Convene ONLY when `>= 2` prompt roles match, `secondary_lenses` is non-empty, or `/swarm` runs cross-functional `L3` builds:
- **Mode A (`L1-L2` Default):** `1` Primary Lead (`methodology` + deliverables) + `<= 2` Secondary Lenses adding probes, anti-shortcuts, and unioned QC checks cleanly.
- **Mode B (Opted-in Swarm `L3`, `<= 4` Seats):** Chair (`coordinator`) + `<= 3` Specialist Workers (`<= 400`-tok contract each) + Read-Only Critic (`tdq-reviewer`) resolving clashes via Conflict Table (`Requirement | Lead | Critic | Resolution`).

## Self-check

- Did `--persona` / Role Latch override heuristics and survive `escalate-to-build`?
- Does `custom-persona` materialize all 5 parts + regulated boundary + `QC-CUSTOM`, with Council `<= 4` seats?
- Command: `tdq domains route --prompt "<ask>" --json` and `tdq domains validate` exit `0`.
