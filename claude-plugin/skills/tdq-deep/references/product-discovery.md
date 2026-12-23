# Proactive Product Discovery & Completeness (Step B3)

> Goal: diagnose complete end-to-end MVPs under `TDQ:CONSULT` (`analyze`, `spec`, `/plan`), while keeping `TDQ:GON` code minimalism strictly for `plan`, `implement`, and `qc`.

## When it applies

- **L0 Zero Discovery (`<= 2` files / `<= 30` LOC or `A5` surgical fix):** Bypass `B3` (`0 ms` overhead). Run `LSP -> Grep -> Graphify` and regression tests only unless `find_references` shows a broken public contract.
- **L1 Express (`quick`):** Run a 1-pass Archetype sanity check. Ask `1-3` focused Delta/Trap probes in plain chat if ambiguities exist, and auto-escalate `full` (`L2`) if `>= 2` missing safety/lifecycle slices or money/auth/realtime hazards appear.
- **L2 Standard (`full`, `A1`/`A3` features):** Run full `B3` internally after `B0`/`B1`, share a warm 2–3 line plain summary in chat (never leak internal `B3 Mirror` tags), and walk open decision branches over `1-3` adaptive discovery rounds (`<= 4` Qs/round).
- **L3 High-Risk (`full`, `A2` realtime/hardware, `A4` auth/billing/PII, prod `A3` AI agents):** Run `B3` + `B2` web verification + failure FSM + `2-4` adaptive plain-chat discovery rounds + pre-Spec skeptic check (`tdq-reviewer`).

## What to do

### 1. Two-Hat Law (`CONSULT -> GON`)

- **`TDQ:CONSULT` (`idle` feature asks, `/plan`, `analyze`, `spec`):** Challenge thin happy-path prompts. Surface lifecycle gaps, recovery paths, Day-2 ops, and Rabbit Holes before locking Spec Section 1c (`## 1c.`).
- **`TDQ:GON` (`plan`, `mode`, `implement`, `qc`):** Implement only approved `M1..Mn` rows with minimal clean code (`<= 50` LOC/fn). Never shrink required product safety under the guise of simplicity.

### 2. Step B3 -- 4-Step Inception & Plain-Chat B3 Mirror

1. Classify **1 Primary Archetype** (+ max `1` Secondary for hybrids) from `A1..A5` below.
2. Trace **User Story Backbone** (`Entry -> Core -> Manage -> Recover -> Ops`), **Service Blueprint** (Frontstage UI vs Backstage queues/WAL/watchdogs vs Support systems), and **Breadboard** (`Places -> Affordances -> Connections`, `0` dead ends).
3. Probe **SVPG 4 Big Risks** (Value, Usability, Feasibility, Viability), **Rabbit Holes** (hidden failure traps and default patches), and **Day-2 Ops** (logging, retention GC, alerts, rollback).
4. Score additions with `[Impact: H/M/L | Effort: S/M/L | Risk: H/M/L]` and triage into the **3-Bucket Pitch** internally. **Never leak internal `B3 Mirror`, `Bucket 1/2/3`, `Mặt CHỌN`, or `A1..A5` labels into user-facing chat**; present clear trade-offs in **100% Pure Visual Markdown Tables (`2B` Only — `0` `<agent-embed>` interview widgets; never call `ask_question`)**. <!-- i18n-allow -->

### 3. Five Software Archetypes (`A1..A5`) & Core Safety Dimensions (`R20-6`)

Never force CRUDL screens onto real-time robotics, AI pipelines, CLI tools, or payment webhooks. Validate completeness per Archetype:

| Archetype (`Section 1c` tag) | Trigger Signals | Required Completeness Dimensions | `R20-6` Mandatory Core (`>= 1` `INCLUDED`) |
|---|---|---|---|
| **A1 `stateful-crudl`** (`CRUDL+`) | Persistent user records, recordings, workspaces, CRUD UI/API | Create/Capture, List/Search/Filter, Edit, Delete+Cascade GC, Quota, 5 UI States, RBAC, Audit | `manage \| list \| edit \| delete \| cascade \| recover \| quota \| retention \| empty \| error` |
| **A2 `realtime-control`** (`RT-FSM`) | WebRTC, WebSockets, live audio/video, robotics, motors, telemetry | Deterministic FSM (`BOOT/STANDBY/ACTIVE/DEGRADED/ESTOP/FAULT`), Heartbeat+Watchdog, Dead-Man+Bounds Clamp, Local WAL+Reconnect Latch | `watchdog \| heartbeat \| e-stop \| safe-zero \| dead-man \| lease \| disconnect \| reconnect \| clamp \| wal \| recover` |
| **A3 `pipeline-cli`** (`PIPE-CLI`) | LLM agents, RAG, ETL batch jobs, CLIs, developer SDKs, workers | Strict stdout/stderr streams, TTY-safe stdin, `--dry-run`, step/token/cost breaker, idempotency keys, golden evals, fallback | `idempotency \| retry \| backoff \| eval \| dry-run \| budget \| timeout \| cost \| rollback \| leakage \| guardrail` |
| **A4 `transactional-auth`** (`TXN-SEC`) | Checkout, Stripe/webhooks, subscriptions, auth/OAuth/JWT, RBAC | Full entitlement FSM (never `paid: bool`), raw-body sig verify + `<500ms` Ack + ACID `event_id` dedup, server RBAC, immutable audit log | `webhook \| idempotency \| auth \| rbac \| permission \| tenant \| audit \| signature \| reconcil \| ledger \| lock` |
| **A5 `internal-refactor`** (`INT-MAINT`) | `L0` fixes, helper extraction, lint/CI tweaks keeping contract clean | Caller contract verification (`find_references`), boundary input check, `red -> green` regression test | Anti-spoof `R20-5`: blocked if `>= 2` UI/API/AUTH/REALTIME signals exist without `<!-- r20-allow-a5: <why> -->` |

### 4. Consulting Pitch UX & Section 1c (`M1..Mn`) Contract

- **3-Bucket Pitch (Internal & Brief only):** Organize findings cleanly inside Brief (`### B3`) — never dump `Bucket 1/2/3` or `Mặt CHỌN` headings verbatim into plain chat: <!-- i18n-allow -->
  1. **Bucket 1 -- Core Ask (`Now`):** Minimum behavior the user asked for.
  2. **Bucket 2 -- MVP+ Recommended (`Now`):** Top `3-5` missing lifecycle, recovery, or safety slices annotated `[Impact | Effort | Risk]` with an Opinionated Default.
  3. **Bucket 3 -- Deferred & Rabbit Holes (`Next/Later`):** Explicit No-Gos and named traps mitigated upfront.
- **Anti-Fatigue:** Confirm repo-inferred runtime/scale in 1 line. Never ask blind 20-question surveys, dump raw paths into discovery cards, or call `ask_question` UI (disabled globally).
- **Section 1c (`## 1c.`) Contract & `R20-1..6`:** Applies when `Work kind: build` software Specs (`Domain` unset or in `code-build|devops|ai-ml|hardware-iot`) have `slug >= 2026-12-12` OR explicitly declare `## 1c.`. Non-software/investigate Specs use domain-native Section 1c tables and never run CRUDL gates.
  - Require valid `Archetype: A1..A5`, unique `M1..Mn` rows (`>= 3` rows on `A1..A4`; `< 40%` `N/A`; zero `100% N/A`), concrete rationale + Section 2 ref on `INCLUDED`, deferral target on `DEFERRED`, `>= 20`-char non-boilerplate reason on `N/A`, and `>= 1` `INCLUDED` row hitting the Archetype `R20-6` core.
  - Every `INCLUDED` `M<k>` row MUST map 1-to-1 to at least one Plan task `Req:` line (`doc_lint --pair` / `tdq plan --check-all`).

### 5. Compact Industrial Few-Shots

- **FS-1 Hybrid (`A1 + A2`):** *"Record live calls"* -> Core: Start/Stop capture. MVP+ Recommended: Session Library + Cascade Delete `[H|M|L]`; IndexedDB WAL + cached fMP4/WebM init header on ICE drop `[H|M|M]`; Workspace Quota + Orphan GC `[M|S|L]`. Deferred: AI transcript, video trimmer.
- **FS-2 Robotics (`A2`):** *"WebSocket robot teleop"* -> Core: Joystick stream. MVP+ Recommended: `150ms` Heartbeat Watchdog -> latched `ESTOP` (`velocity=0`, explicit operator re-arm) `[H|S|H]`; Dead-Man Switch + torque clamp `[H|S|H]`; Latency HUD + Black-box telemetry ring `[M|S|L]`. Deferred: Autonomous SLAM.
- **FS-3 Agent CLI (`A3`):** *"AI issue triage CLI"* -> Core: Issue -> LLM -> ticket. MVP+ Recommended: Deterministic `hash(repo+id)` idempotency + `--dry-run` `[H|S|M]`; Max-step/cost breaker + deterministic rule fallback `[H|S|M]`; 20-case golden eval + clean JSON `stdout` `[H|M|L]`. Deferred: Auto PR comments.
- **FS-4 (`A4`) & `A5` Note:** `A4` Stripe checkout always adds raw `Stripe-Signature` verify -> `<500ms` Ack -> ACID PK `event_id` dedup + dispute lock. `A5` fits a 15-line CLI flag rename with zero UI/Auth signals.

## Self-check

- Did `B3` skip `L0`/`A5`, keep internal labels out of user chat, and resolve open branches adaptively (`<= 4` Qs/round, `0` Meta Qs, `0` `ask_question` popups)?
- Does Spec `## 1c.` declare `Archetype: A1..A5`, keep `<= 40%` `N/A`, include the `R20-6` core safety/recovery row, and map every `INCLUDED` `M<k>` to Plan?
- Verify via `tdq lint docs/tdq/spec/<slug>.md` and `tdq plan --check-all docs/tdq/plan/<slug>.md --from-spec docs/tdq/spec/<slug>.md`.
