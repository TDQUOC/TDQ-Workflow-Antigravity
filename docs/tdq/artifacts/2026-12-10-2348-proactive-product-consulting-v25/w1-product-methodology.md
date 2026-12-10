# W1 — Product Discovery Methodology, Non-CRUD Completeness Matrix & Consulting UX Audit (TDQ-Workflow v2.5)

> Author: `w1-product-methodology` · Request: `2026-12-10-2348-proactive-product-consulting-v25`  
> Scope: Read-only audit of `skills/tdq-deep/references/{interview,analyze-research,soul}.md`, `skills/tdq-spec/references/{spec-template,archify-ba}.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-spec/SKILL.md`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `tools/build_agy_plugin.py`, `scripts/i18n_check.py`, plus external product-consulting & systems-engineering research.

---

## Executive Summary (BLUF)

1. **Why v2.4.2 behaves passively:** `interview.md`, `analyze-research.md`, and `session_start.rs` optimize for *scope reduction* (`TDQ:GON` "Build Less Than Asked" in `soul.md:141-167`, Karpathy Push-back in `interview.md:50`, ISO/IEC 25010 technical audit in `interview.md:10`) rather than *product completeness*. Even in `analyze`/`idle`, `session_start.rs:365-369` primes the agent with `"Build Less Than Asked"`, causing it to treat ambiguous client ideas as minimalist tickets.
2. **Why naive `CRUDL` in the initial v2.5 sketch fails:** Treating `Create-Read-Update-Delete-List` as a universal yardstick breaks on real-time streaming/WebRTC, robotics/hardware (`Tron2_Control`), AI/agent pipelines, CLI/SDK tools, and transactional state machines — producing either absurd questions ("add a Delete Robot screen") or catastrophic misses (missing E-stop watchdogs, chunk WAL recovery, idempotent webhook locks, or LLM cost circuit breakers).
3. **The v2.5 Fix:** Split TDQ's mindset cleanly into **"Consult Broadly & Complete (`B3` Discovery Hat) → Build Lean & Clean (`TDQ:GON` Execution Hat)"**. Replace universal `CRUDL` with a **5-Archetype Domain Completeness Matrix** (`CRUDL+`, `RT-FSM`, `PIPE-CLI`, `TXN-SEC`, `INT-MAINT`) routed by **Discovery Depth `L0`–`L3`**, and replace 20-question technical forms with an **Opinionated Agency Inception Flow** (User Story Map + Service Blueprint Frontstage/Backstage + Breadboarding + SVPG 4 Risks + Rabbit Holes/No-Gos + `[Impact|Effort|Risk]` 3-Bucket Pitch) packaged into **1 collapsed `ask_question` round** (`<= 2` max on `L3`).

---

## 1. Audit & Critique of Current TDQ v2.4.2 & Initial v2.5 Proposal

### 1.1 Exact Gaps Verified in Codebase (`file:line`)

| File & Lines | Observed Mechanism | Concrete Failure Mode for Proactive Consulting |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/events/session_start.rs:359-369` | Injects `[TDQ:GON] The build-less-than-asked law` even when `pkey != "implement"` (`L368` injects teaser in `idle`/`analyze`/`spec`). | Primes the LLM toward defensive minimalism *before* product discovery finishes; reinforces literal compliance with half-baked prompts. |
| `skills/tdq-deep/references/soul.md:35-36, 141-167` | Tier 1 quality says code `"must be a real MVP"` (`L35`), yet `TDQ:GON` (`L141`) opens with `"Build Less Than Asked"` without scoping that rule strictly to *code/abstraction* (`plan`/`implement`), not *product discovery*. | Weak models (Haiku-tier, `soul.md:47-54`) conflate "build less code" with "ask fewer product questions / skip missing user journeys". |
| `skills/tdq-deep/references/analyze-research.md:15-64, 75-86` | Defines `B0` (skill inventory), `B1` (code survey triangle), and `B2` (web research), including Express `quick_analyze` (`L80-86`). Zero `B3` Product Discovery step; Brief template (`L93-125`) has no Archetype, Service Blueprint, or 3-Bucket Gap section. | Agent inspects files and external docs accurately, yet never asks *"What lifecycle stages, failure recoveries, or Day-2 ops are missing from the client's idea?"* |
| `skills/tdq-deep/references/interview.md:5-47` | Tier 1 triggers on 9 ISO/IEC 25010 technical attributes (`L10`) + up to 4 numeric context questions (`L17-25`); Tier 2 walks 7 engineering axes (`L36-44`); `L50` Karpathy Push-back only argues for *less* scope. | Triggers **Questionnaire Fatigue** (abstract non-functional grilling instead of concrete product guidance) and never recommends *missing MVP capabilities* proactively. |
| `skills/tdq-spec/references/spec-template.md:15-106` | `§1` (`L31-35`) lacks Client Ask vs Recommended Additions vs Deferred No-Gos; `§2c` (`L55-65`) uses a trivial 3-box `User -> Core -> Store` diagram; `§5` (`L100-105`) lists code rules without SVPG 4 Risks or Rabbit Holes. | Happy-path specs pass `tdq lint` while omitting delete/cancel flows, disconnect recovery, idempotency, safety watchdogs, and Day-2 observability. |
| `skills/tdq-spec/SKILL.md:15-16` & `archify-ba.md:7, 91` | Zone 1 (`R18`) vs Zone 2 boundary is hardcoded (`Tóm tắt dễ hiểu`, `§1`, `§2c`, `§3d`); `ba-preview` caps at `<= 6` nodes (`max_depth <= 2`). | Any new Spec `§1c` must declare its Zone (`Zone 1` plain prose vs `Zone 2` structured table) explicitly so `R18` lint and `Archify` node budgets do not break. |
| `tools/build_agy_plugin.py:463-473` & `scripts/i18n_check.py:4-20` | `check_reference_md_budgets` enforces `< 24,000` bytes on every `skills/*/references/**/*.md`; `i18n_check.py` forbids raw Vietnamese in rule prose without `i18n-allow`. | `product-discovery.md` must stay well below `24 KB` (target `9–12 KB`) and be authored in English per `soul.md:47-54` 3-section standard (`When it applies`, `What to do`, `Self-check`). |

### 1.2 Critique of the Initial v2.5 Sketch

1. **CRUDL Monoculture:** Using `Create-Read-Update-Delete-List` as the universal completeness check fails across 4 major non-CRUD engineering domains (detailed in §2).
2. **Risk of "20-Question Interrogation":** Simply adding a 10-row completeness checklist onto `interview.md`'s existing 4 context questions + 7 axes creates massive client friction and explodes pre-code latency.
3. **Missing L0/L1 Anti-Bureaucracy Escape:** Applying proactive product consulting to a 15-line bugfix, flag rename, or internal refactor violates `soul.md` Tier 2 (step count/latency) and annoys experienced developers.
4. **Compliance Gaming Hazard:** Without archetype-bound criteria and concrete examples, models bypass new checklists by writing `"N/A"` across every row or bloating MVP scope with unrequested P2 features (violating Shape Up appetite control).

---

## 2. Solving the Non-CRUD Gap: 5-Archetype Domain Completeness Matrix

### 2.1 Why Naive `CRUDL` Breaks on Non-CRUD Systems

| Non-CRUD Domain | Why `CRUDL` Fails / Misleads | Real Production Failure Modes Missed by `CRUDL` (with Web Sources) |
|---|---|---|
| **Real-Time Streaming & WebRTC** (e.g., live audio/video capture, remote recording) | Streams are continuous temporal state machines, not static DB rows; "Update" makes no sense on an active media track. | 1) **Silent `MediaRecorder` freeze** (`dataavailable` stops firing without error); 2) **Missing init segment** (EBML/WebM or `ftyp/moov` fMP4 header only exists in chunk #0, corrupting chunks uploaded after reconnect); 3) **ICE `disconnected -> failed`** dropping capture instead of falling back to **IndexedDB Write-Ahead Log (WAL)** + `restartIce()` + sync-resume handshake; 4) **Browser crash orphan chunks** needing recovery prompt on reload ([giacomovacca.com](https://www.giacomovacca.com/2026/02/understanding-webrtc-state-machines.html)). |
| **Hardware & Robotics Control** (e.g., `Tron2_Control` teleoperation) | Physical actuators have irreversible kinetic consequences; there is no "Delete Joint" or "List Command" screen that makes a robot safe. | 1) **Missing Watchdog Timer & Heartbeat** (`20–50 Hz` heartbeat; `>100–250 ms` stall must transition `TELEOP -> ESTOP`); 2) **Missing Dead-Man Switch** (operator presence release cuts torque); 3) **Unclamped Safety Envelope** (joint/velocity/torque limits & command arbitration between human and onboard autonomy); 4) **Glass-to-glass latency (`>150 ms`)** causing operator over-correction; 5) **Ambiguous Fault Recovery** (`ESTOP -> FAULT` requiring explicit clear before re-arming) ([oaepublish.com](https://www.oaepublish.com/articles/ces.2026.07)). |
| **AI / Agent Pipelines** (e.g., multi-step LLM triage, RAG workflows) | Pipelines are non-deterministic control loops wrapped around deterministic tools; unit assertions on exact output strings fail. | 1) **No Offline Golden Evals / Trajectory Checks** (task completion + tool schema accuracy in CI); 2) **Runaway Token/Loop Cost** (infinite retry loops lacking max-step & per-tenant budget circuit breakers); 3) **Prompt-only Guardrails** instead of code-enforced pre/post validation (PII redaction, injection defense, strict Pydantic/JSON schema, HITL gate for writes); 4) **No Model/Deterministic Fallback**; 5) **Duplicate side-effects** without hash idempotency keys ([huggingface.co](https://huggingface.co/blog/prismberry-technologies/architecture-behind-production-ready-ai-agents)). |
| **CLI / SDK Tools** (e.g., `tdq`, developer automation CLIs) | CLIs operate in headless Unix pipes, CI runners, and TTYs; UI screen checklists are irrelevant. | 1) **Stream Pollution** (logs/spinners printed to `stdout` instead of `stderr`, breaking `--json \| jq`); 2) **TTY `stdin` Hang** (hanging indefinitely when expecting piped input from an interactive terminal); 3) **Non-standard Exit Codes & Flags** (missing `--dry-run`, `--json`, `-h/--help` exiting `0` on `stdout`, distinct exit codes for config/auth/transient faults); 4) **Actionless Stack Traces** instead of human recovery guidance ([clig.dev](https://clig.dev/)). |
| **Transactional / Auth / Billing FSMs** (e.g., Stripe Pro subscriptions, RBAC) | Modeling payments as `paid: bool` CRUD creates double-charges, race conditions, and unpaid privilege leaks. | 1) **Out-of-order / At-least-once Webhooks** (retried up to 3 days; synchronous HTTP processing timing out `>500 ms`); 2) **Missing DB Unique `event_id` Constraint** inside an ACID transaction (`SELECT`-then-`INSERT` races); 3) **Skipped `requires_action` (3DS/SCA), `past_due` dunning, partial refunds, & `charge.dispute.created` immediate entitlement lock**; 4) **Missing `Stripe-Signature` raw-body verification** ([stripe.dev](https://stripe.dev/blog/building-resilient-webhook-handlers-aws-dlqs-stripe-events)). |

### 2.2 The 5-Archetype Domain Completeness Matrix (Core v2.5 Engine)

Instead of a single `CRUDL` check, `B3` classifies every request into **1 Primary Archetype** (+ **at most 1 Secondary Archetype** for hybrids, deduplicating shared dimensions) and evaluates ONLY that archetype's 5–6 tailored dimensions:

| ID & Archetype | Trigger Signals (Code / Prompt) | Tailored Completeness Dimensions (The Real MVP Yardstick) | Mandatory Non-Negotiables / Default Guardrails |
|---|---|---|---|
| **A1 — Stateful Entity & Workspace (`CRUDL+`)** | User manages persistent items, recordings, files, workspaces, projects, or settings in UI/API. | 1. **Full Lifecycle:** Create/Capture → View/Search/Filter → Edit/Rename → Soft/Hard Delete (confirm + cascade).<br>2. **Storage & Quota:** Retention, orphan blob cleanup, export/download.<br>3. **5-State UI:** Empty CTA, loading/progress, partial/offline, error recovery.<br>4. **Ownership/RBAC:** View/edit/delete permissions.<br>5. **Day-2 Ops:** Audit trail for destructive ops, usage telemetry. | Never ship Create without List + View + Delete + Empty/Error states; destructive delete requires cascade cleanup (DB + blob/files). |
| **A2 — Real-Time Control, Streaming & Hardware (`RT-FSM`)** | WebRTC, WebSockets, audio/video capture, robotics (`Tron2`), motor/PLC control, live telemetry, games. | 1. **Deterministic FSM:** Explicit states & transitions (`INIT → STANDBY → ACTIVE → DEGRADED → SAFE_STOP/ESTOP → FAULT`).<br>2. **Heartbeat & Watchdog:** Keepalive cadence + hard expiry timeout (`100–250 ms` robotics; `3×` timeslice media).<br>3. **Safety Envelope / Arbitration:** Clamped bounds (velocity/torque/bitrate), dead-man switch, human vs auto priority.<br>4. **Disconnect & Buffer Recovery:** Local WAL (IndexedDB/ring buffer), init-header cache, reconnect/ICE restart + sync-resume.<br>5. **Latency & Black-Box Ops:** Target RTT/glass-to-glass budget, degraded link HUD, replayable fault log. | Must fail safe (`ESTOP` or local flush) on disconnect/freeze; `FAULT` requires explicit clear; never drop active capture without local buffer fallback. |
| **A3 — Pipeline, AI Agent & CLI/SDK (`PIPE-CLI`)** | LLM agents, RAG, ETL batch jobs, CLI commands, developer SDKs, webhooks/workers without primary CRUD UI. | 1. **I/O & Stream Contract:** Strict schemas, `stdout` (data/`--json`) vs `stderr` (logs), TTY-safe `stdin`, standard flags (`--dry-run`, `--help` rc=0), semantic exit codes.<br>2. **Programmatic Guardrails & Caps:** Max iterations/steps, token/cost circuit breaker, PII/injection filter, schema validation.<br>3. **Idempotency & HITL:** Deterministic retry keys on writes, `--dry-run`, human approval before destructive side effects.<br>4. **Evals & Fallback:** Offline golden regression suite, model/provider or deterministic rule fallback.<br>5. **Observability & Compat:** Trace/span IDs (prompt/tool/cost/latency), flag/schema deprecation path. | No unbounded `while` agent loops; machine JSON never polluted by logs; retries on write tools must carry idempotency keys. |
| **A4 — Transactional, Auth & Billing (`TXN-SEC`)** | Payments, Stripe/checkout, subscriptions, invoices, auth/OAuth/JWT, RBAC, multi-tenant data isolation. | 1. **Transaction/Entitlement FSM:** Full lifecycle (`pending → requires_action → succeeded → past_due → canceled → refunded → disputed`), never `is_paid: bool`.<br>2. **Async Verified Ingress & Idempotency:** Raw-body signature verify → queue + fast `<500 ms` `200 OK` → DB PK `event_id` dedup inside ACID txn.<br>3. **AuthZ & Tenant Isolation:** Server-side RBAC/tenant checks, fail-closed defaults, secret/PCI boundary.<br>4. **Edge Cases:** Double-submit, out-of-order fetch reconciliation, dunning grace, immediate dispute lock.<br>5. **Immutable Audit Ledger:** Append-only financial/auth transitions (`who`, `before→after`, `provider_ref`). | Zero trust on client state; DB uniqueness constraint required for webhook dedup; security DoD forced to `full` (`interview.md:27`). |
| **A5 — Internal Config, Refactor & Surgical Fix (`INT-MAINT`)** | `<= 2` files / `<= 30` LOC (`L0`), internal helper extraction, lint/CI tweak, bugfix preserving public contract. | 1. **Caller Contract Check (`LSP find_references`):** Verify zero unintended breakage across existing callers/flags/schemas.<br>2. **Boundary Edge:** Null/empty/malformed input + clear error.<br>3. **Regression Test:** Failing-then-passing unit test (`red → green`). | **Bypass Product Pitch (`L0`):** Zero `ask_question` consulting matrix, zero 3-Bucket Pitch, zero CRUDL audit unless a public contract breaks. |

**Hybrid Composition Rule:** When a request spans two domains (e.g., *"Add Record Session"* = **`A1 CRUDL+`** primary + **`A2 RT-FSM`** secondary for live capture/chunk buffering; *"SaaS Pro Checkout + Billing Portal"* = **`A4 TXN-SEC`** primary + **`A1 CRUDL+`** secondary), merge their dimensions, deduplicate overlap, and surface only the **top 3–5 highest Impact/Risk gaps** in Bucket 2.

---

## 3. Solving Consulting UX Without Questionnaire Fatigue

### 3.1 What Real Software Consultancies Do (Synthesized Evidence)

1. **Shift from Inquiry to Opinionated Validation ("Validate, Don't Quiz"):** Clients hire consultants for an informed point of view, not a 20-field intake survey ([zoye.io](https://www.aakashg.com/now-next-later-roadmap/) / [aakashg.com](https://www.aakashg.com/now-next-later-roadmap/)). An agency drafts the baseline end-to-end solution silently first, then asks the client: *"Here is our recommended Day-1 MVP and why — tell us what to adjust."*
2. **User Story Mapping + Walking Skeleton (Patton / Cockburn):** Arrange the user's journey horizontally (*Trigger → Core Action → Manage → Recover → Ops*) and draw a horizontal cut-line for the **Walking Skeleton** — the thinnest end-to-end working slice across Frontstage and Backstage ([martinfowler.com](https://martinfowler.com/articles/lean-inception/), [martinfowler.com/dependency-composition](https://martinfowler.com/articles/dependency-composition.html)).
3. **Service Blueprint Frontstage / Backstage Split (NN/g):** Separate what the user sees *above the Line of Visibility* (**Frontstage**: UI controls, status indicators, error recovery banners) from what must run *below the Line of Visibility* (**Backstage**: chunk WAL, webhook queue, hardware watchdog, audit ledger) and **Support Systems** (external APIs, storage buckets, safety interlocks) ([nngroup.com](https://www.nngroup.com/articles/service-blueprints-definition/)).
4. **Shape Up Triad — Breadboarding + Rabbit Holes + No-Gos (Basecamp):**
   - **Breadboard** (`Places → Affordances → Connections`) proves workflow completeness in plain text/Mermaid before debating pixels or classes ([basecamp.com/shapeup](https://basecamp.com/shapeup)).
   - **Rabbit Holes** name the 1–3 hidden technical/UX traps that could derail the build (e.g., WebM missing init header, Stripe out-of-order webhooks) and state how the default architecture patches them upfront ([basecamp.com/shapeup/1.5-chapter-06](https://basecamp.com/shapeup/1.5-chapter-06)).
   - **No-Gos** (ThoughtWorks **Not List**, [thoughtworks.com](https://www.thoughtworks.com/insights/blog/7-tips-effective-inceptions)) explicitly document good ideas intentionally excluded from this cycle to protect timeline and budget.
5. **SVPG 4 Big Risks + Day-2 Operations (Cagan / Production Readiness):** Triage every proposed addition against **Value**, **Usability**, **Feasibility**, and **Business Viability** ([svpg.com](https://www.svpg.com/four-big-risks/)), plus **Day-2 Ops** (monitoring/alerting, retention cleanup, fault runbooks, safe rollback — [octopus.com](https://octopus.com/blog/difference-between-day-0-1-2-operations)).
6. **Minto Pyramid + Impact/Effort/Risk 3-Bucket Pitch (`Now / Next / Later`):** Lead with the bottom-line recommendation (BLUF, matching `TDQ-PRES-1` in `presentation-standards.md:24`), organize findings into **3 crisp buckets** (*Core Ask [Now]*, *Agency Recommended MVP Additions [Now]*, *Deferred No-Gos [Next/Later]*), and annotate each addition with `[Impact: H/M/L | Effort: S/M/L | Risk: H/M/L]` so low-effort "quick wins" that carry high architectural risk are flagged rather than rushed ([aakashg.com](https://www.aakashg.com/now-next-later-roadmap/)).

### 3.2 Anti-Fatigue Rules for TDQ `interview.md` Integration

| Anti-Pattern (Current v2.4.2 Risk) | v2.5 Consulting UX Replacement |
|---|---|
| Asking user to pick 3–5 abstract ISO/IEC 25010 quality attributes (`interview.md:10, 16`) | Agent silently runs the **Archetype Matrix (`B3`)** + **Service Blueprint** and surfaces **3–5 concrete product gaps** in plain language. |
| Asking 4 context/scale/OS questions blindly (`interview.md:17-25`) | Infer context from repo (`Cargo.toml`, `package.json`, `docs/kien-truc.md`, OS) and confirm in **1 concise assumption line** (only ask a context question if unknown *and* outcome-changing). |
| Open-ended 7-axis interrogation (`interview.md:36-44`) | **Opinionated Default Bundle:** Propose a concrete default architecture (`Option A — Recommended`) with tradeoff notes; ask the user only to *approve/uncheck* Bucket 2 additions and resolve *genuine* trade-offs (`<= 1` `ask_question` round on `L2`, `<= 2` max on `L3`). |
| Dumping raw file paths / technical jargon in discovery questions | Apply `TDQ-PRES-2` plain language to all `ask_question` options and chat pitches; keep Zone-2 mechanics inside `docs/tdq/brief/` & Spec `§3`/`§3c`. |

### 3.3 Discovery Depth Routing (`L0`–`L3`) — Protecting Velocity

| Depth | When Assigned | What Runs in `analyze` / `quick_analyze` | Client Friction Target |
|---|---|---|---|
| **L0 — Zero Discovery** | `<= 2` files / `<= 30` LOC Fast Path, OR `A5 INT-MAINT` (localized bugfix, flag rename, internal refactor with intact contract). | **Bypass `B3` completely** (`0` ms, `0` tokens). Run `B1` (`LSP -> Grep -> Graphify`) + regression test only. | `0` `ask_question` calls. |
| **L1 — Express Guardrail** | `quick` lane single-flow enhancement or localized feature. | Silent **1-pass Archetype sanity check** (`<= 30s`). If `< 2` critical gaps and `0` Rabbit Holes -> log 1-line check in `# QUICK` mini-plan and proceed. If `>= 2` missing lifecycle/safety slices or `A4 TXN-SEC` / `A2 RT-FSM` risk -> **auto-escalate to `full` (`L2`)**. | `0` extra rounds if clean; `1` round if escalated. |
| **L2 — Standard Consulting** | `full` lane feature touching `A1`/`A3` or multi-module flow without high physical/financial hazard. | Full `B3`: Archetype Matrix -> Story Map Backbone + Frontstage/Backstage -> SVPG 4-Risk + Rabbit Holes -> 3-Bucket Pitch with `[Impact|Effort|Risk]` badges + Opinionated Defaults. | **1 collapsed `ask_question` round** (Bucket 2 opt-in + 1–2 real trade-offs + `muc_qc` + Swarm). |
| **L3 — Deep High-Risk Inception** | `full` lane touching `A2` (hardware/robotics/live media), `A4` (payments/auth/PII), `A3` non-deterministic AI agents in production, or greenfield system architecture. | Full `B3` + **Mandatory `B2` domain verification** (protocol/failure modes) + explicit Failure/Recovery FSM + **Pre-Spec Client Skeptic check (`tdq-reviewer`)**. | `1` main `ask_question` round (+ `1` focused follow-up ONLY if unresolved trade-off remains). |

---

## 4. Exact Content Structure for `product-discovery.md`, Step `B3`, Spec `§1c`, & 3 Industrial Few-Shots

### 4.1 Proposed Structure for `skills/tdq-deep/references/product-discovery.md`

Target size: **~10,500–12,500 bytes** (`< 24,000 B` hard ceiling in `tools/build_agy_plugin.py:463`), **100% English rule prose** (`scripts/i18n_check.py:4-19` compliant, using `<!-- i18n-allow -->` only for Vietnamese canonical Brief/Spec markers), structured in `soul.md:47-54` 3-section format:

```markdown
# Proactive Product Discovery & Domain Completeness (`B3`)

> Goal: act as an expert product consultant in `analyze` so every user-facing or high-risk MVP ships complete end-to-end — while keeping `TDQ:GON` ("build less code") strictly for implementation.

## When it applies
- Routing table `L0`..`L3` (explicit signs for `L0` bypass vs `L1` Express check vs `L2` Standard vs `L3` High-Risk).
- Never apply `B3` to `L0` Fast-Path / `A5 INT-MAINT` tasks unless `LSP find_references` reveals a breaking caller/public contract.

## What to do
### 1. The Two Hats Rule (Discovery vs Execution)
- Discovery Hat (`idle`, `analyze`, `spec`): "Consult Broadly & Complete" — uncover missing lifecycle slices, failure recovery, and Day-2 ops.
- Execution Hat (`plan`, `implement`, `qc`): "Build Less Than Asked (`TDQ:GON`)" — implement the settled Spec `§1c` Walking Skeleton with minimal code (`<= 50` LOC/fn).

### 2. Step B3 — 4-Step Silent Discovery Synthesis (Run after B0/B1, BEFORE `ask_question`)
1. Classify **Primary (+ max 1 Secondary) Domain Archetype** (`A1..A5`) from the 5-Archetype Completeness Matrix.
2. Trace **User Story Backbone** + **Service Blueprint (Frontstage / Backstage / Support)** + **Breadboard (`Places -> Affordances -> Connections`)** to spot missing MVP slices.
3. Hunt **SVPG 4 Big Risks** (`Value`, `Usability`, `Feasibility`, `Business Viability`), **Rabbit Holes**, and **Day-2 Ops** (`TDQ_LOG`, telemetry, cleanup/retention, fault recovery).
4. Triage findings with `[Impact: H/M/L | Effort: S/M/L | Risk: H/M/L]` into the **3-Bucket Pitch** (`Core Ask [Now]`, `Agency Recommended MVP Additions [Now]`, `Deferred No-Gos [Next/Later]`) + **Opinionated Default Recommendations**; hand off to `interview.md` collapsed `ask_question`.

### 3. The 5-Archetype Domain Completeness Matrix
- Full table for `A1 CRUDL+`, `A2 RT-FSM`, `A3 PIPE-CLI`, `A4 TXN-SEC`, `A5 INT-MAINT` + Hybrid Deduplication Rule + Anti-Gaming rule (cannot write `"N/A"` on `A1`–`A4` without concrete architectural justification; `A5` only exempts `L0`/internal refactors).

### 4. Consulting Pitch UX & Anti-Fatigue Contract
- Validate-don't-quiz rules, single-line context assumption confirmation, `<= 5` Bucket 2 recommendations, plain-language `TDQ-PRES-2` options, `L1 -> L2` auto-escalation trigger (`>= 2` missing critical slices or `A2`/`A4` safety/money hazard).

### 5. Brief & Spec `§1c` Output Contract
- Canonical Brief `### B3 — Product Discovery & 3-Bucket Pitch` block + Spec `§1c` Zone-1 prose summary (`Core Ask`, `MVP Additions`, `Deferred No-Gos` — `0` raw paths/flags per `R18`) & Zone-2 `Walking Skeleton / FSM / Rabbit Holes` table (1-to-1 mapped into Plan tasks per `R20`).

### 6. Compact Industrial Few-Shot Gap Examples (`FS-1`, `FS-2`, `FS-3`)
- Three concise worked examples covering Hybrid `CRUDL++RT-FSM`, Pure Non-CRUD `RT-FSM`, and `PIPE-CLI` (plus explicit `TXN-SEC` & `L0 INT-MAINT` RIGHT/WRONG blocks).

## Self-check
- 5 binary yes/no checks + `tdq lint` / `i18n_check.py` commands + RIGHT / WRONG anti-gaming examples.
```

### 4.2 Exact Step `B3` Placement & Delta Across Existing Docs

1. **`skills/tdq-deep/SKILL.md` (`L15-19`):** Add 2 lines under `## 2. Analyze, Research Anytime & Interview`:
   - Run `B3` (`references/product-discovery.md`) after `B0`/`B1` and **before** `ask_question` on `L2`/`L3` (run `L1` sanity check on `quick`; skip completely on `L0`).
2. **`skills/tdq-deep/references/analyze-research.md` (`L75-125`):**
   - Add `**B3 (Product Discovery)**` row to `## 5. Express quick_analyze Contract` table (`L80-85`): runs lightweight Archetype check; auto-escalates to `full` (`L2`) if `>= 2` missing critical lifecycle/safety slices or money/auth/hardware risk.
   - Add `### B3 — Product Discovery & 3-Bucket Pitch` <!-- i18n-allow --> subsection inside `## 6. Canonical 3-Section Brief Template` (`L102-122`), recording: `Archetype (L0-L3)`, `Bucket 1 Core Ask`, `Bucket 2 Recommended MVP Additions [Impact|Effort|Risk]`, `Bucket 3 Deferred No-Gos`, and `Rabbit Holes & Opinionated Defaults`.
3. **`skills/tdq-deep/references/interview.md` (`L5-54`):**
   - Replace blind ISO/IEC 25010 sweep (`L10, L16`) + 4-question numeric quiz (`L17-25`) on `L2`/`L3` with **`B3`-First Opinionated Pitch**: confirm inferred context in 1 line, present Bucket 2 additions as pre-recommended multi-select choices, and ask only unresolved trade-offs + `muc_qc` + Swarm in 1 collapsed `ask_question` round. Keep `L50` Karpathy Push-back scoped explicitly to *preventing over-engineering and Bucket 3 scope creep*, never stripping Bucket 2 MVP safety/completeness.
4. **`skills/tdq-spec/references/spec-template.md` (`L17-35`) & `skills/tdq-spec/SKILL.md` (`L15`):**
   - Add `§1c. Bản đồ Sản phẩm & Lỗ hổng MVP` <!-- i18n-allow --> right after `§1b`:
     - **Zone 1** (`R18`-checked plain prose): `Core Ask` (`Yêu cầu gốc`), `Confirmed MVP Additions` (`Bổ sung MVP đã chốt` with user benefit, no raw paths/flags), `Deferred No-Gos` (`Hoãn sang sau`).
     - **Zone 2** (`R20`-checked structured contract): `Archetype & Depth`, `Frontstage / Backstage / Recovery Slice` table, `Rabbit Holes & Mitigations` — each Bucket 2 item carries a stable `MVP-1..MVP-n` ID traced 1-to-1 into Plan `Req: §1c (MVP-k)` and QC E2E Journey!

### 4.3 Three Compact Industrial Few-Shot Gap Examples (Ready for `product-discovery.md`)

> Note: Designed to be copy-pastable into `product-discovery.md` (~2.6 KB total) so weak models see exact Archetype routing, non-CRUD thinking, Service Blueprint Frontstage/Backstage splits, `[Impact|Effort|Risk]` badges, Opinionated Defaults, and No-Go boundaries.

```markdown
#### FS-1 — Hybrid `A1 (CRUDL+) + A2 (RT-FSM)`: "Add a feature to record live calls/sessions" (`L2 -> L3` if WebRTC)
- **Why naive prompt fails:** Client specifies only "Start/Stop Record"; naive build creates one `POST /recordings` endpoint and a Record button, leaving users unable to find, replay, delete, or survive a browser refresh mid-call.
- **Blueprint & Gap Audit (`A1 + A2`):**
  - *Frontstage gaps:* Recording library list + playback seek + confirm-delete (`A1`); active timer + degraded-network warning (`A2`).
  - *Backstage & Rabbit Holes:* Browser `MediaRecorder` only emits the container init header in chunk #0; WebRTC `ICE failed` or tab crash loses the whole recording unless chunks write to an IndexedDB WAL with cached init segment + idempotent `sessionId+chunkIndex` resume (`A2`). Orphan S3 blobs leak storage if DB delete does not cascade (`A1`).
- **3-Bucket Opinionated Pitch (1 `ask_question` round):**
  - **Bucket 1 (Core Ask):** Live audio/video capture + stop & save recording.
  - **Bucket 2 (Recommended MVP):** (1) **Session Library, Playback & Cascade Delete** `[H | M | L]` *(Recommended: include)*; (2) **Chunked WAL Crash/Disconnect Recovery** `[H | M | M]` *(Opinionated default: fMP4/cached header + IndexedDB WAL over fragile single-blob upload)*; (3) **Per-Workspace Quota & Orphan GC** `[M | S | L]`.
  - **Bucket 3 (Deferred No-Gos):** AI speaker transcription, multi-user collaborative timestamps, video trimming editor.

#### FS-2 — Pure Non-CRUD `A2 (RT-FSM)`: "Control our bipedal robot remotely over WebSocket/joystick" (`L3`)
- **Why CRUDL breaks:** Asking for Create/Read/Update/Delete robot records misses every lethal hardware failure mode.
- **Blueprint & Gap Audit (`A2`):**
  - *Deterministic Safety FSM:* `BOOT -> STANDBY -> TELEOP -> ESTOP -> FAULT` (cannot re-enter `TELEOP` from `FAULT` without explicit diagnostic clear).
  - *Backstage & Rabbit Holes:* (1) Wi-Fi/WS drop > `150 ms` without a **Bidirectional Heartbeat + Watchdog** leaves the last velocity vector latched (robot walks into a wall); (2) Missing **Dead-Man Switch** (operator drops controller -> immediate brake); (3) Raw joystick spikes exceeding **Kinematic/Torque Safety Envelope**; (4) Video/control **latency > 150 ms** causing oscillation; (5) **Black-box telemetry ring buffer** needed to debug falls (Day-2 ops).
- **3-Bucket Opinionated Pitch (`L3`):**
  - **Bucket 1 (Core Ask):** WebSocket joystick command stream + live camera view.
  - **Bucket 2 (Recommended MVP):** (1) **150 ms Watchdog + Hardware/UI E-Stop FSM** `[H | S | H]` *(Non-negotiable safety)*; (2) **Dead-Man Trigger & Velocity/Torque Clamper** `[H | S | H]` *(Opinionated default: hold-to-move trigger + joint rate limiter)*; (3) **Latency HUD + Black-Box Fault Log** `[M | S | L]`.
  - **Bucket 3 (Deferred No-Gos):** Autonomous SLAM waypoint navigation, multi-operator handoff, fleet cloud replay dashboard.

#### FS-3 — Non-CRUD `A3 (PIPE-CLI)`: "Build an AI agent CLI that auto-triages GitHub issues into Jira" (`L2/L3`)
- **Why CRUDL breaks:** There is no UI table; failure happens silently via prompt injection, duplicate Jira tickets on retry, broken Unix pipes, or overnight API cost spikes.
- **Blueprint & Gap Audit (`A3`):**
  - *Contract & Guardrails:* `stdout` reserved for `--json` summary, `stderr` for logs, non-hanging TTY check on `stdin`, `--dry-run` default preview (`clig.dev`); strict JSON schema output + max `5` tool steps + token budget cap (`Cost Circuit Breaker`).
  - *Idempotency & Evals:* Deterministic `hash(repo+issue_id)` idempotency key prevents duplicate Jira issues on CI retries; offline 20-case golden eval suite + rule-based fallback if LLM API returns 429/5xx.
- **3-Bucket Opinionated Pitch:**
  - **Bucket 1 (Core Ask):** CLI reads GitHub issue, classifies with LLM, creates Jira ticket.
  - **Bucket 2 (Recommended MVP):** (1) **Idempotent Issue-to-Ticket Key + `--dry-run`** `[H | S | M]` *(Prevents duplicate ticket spam)*; (2) **Step/Token Budget Cap + Deterministic Fallback** `[H | S | M]`; (3) **CI Golden Eval Set (20 real issues) + Clean `stdout`/`stderr` Exit Codes** `[H | M | L]`.
  - **Bucket 3 (Deferred No-Gos):** Auto-commenting back onto customer PRs, Slack interactive approval bot, fine-tuned local model hosting.
```

*(Note: Inside `product-discovery.md`, complement these 3 full few-shots with a compact `A4 TXN-SEC` Stripe-webhook reference note in the Matrix — raw-body `Stripe-Signature`, queue + `<500 ms` `200 OK`, DB PK `event_id` idempotency, `requires_action`/`dispute` FSM — and a `RIGHT / WRONG` block demonstrating `A5 INT-MAINT` L0 bypass on a 15-line CLI flag rename so all 5 archetypes have explicit grounding within ~11 KB.)*

---

## 5. Verification & Source Ledger

### 5.1 Local Codebase Citations Verified
- `skills/tdq-deep/SKILL.md:15-24`
- `skills/tdq-deep/references/soul.md:25-54, 113-116, 140-167`
- `skills/tdq-deep/references/analyze-research.md:7-64, 75-125`
- `skills/tdq-deep/references/interview.md:5-90`
- `skills/tdq-spec/SKILL.md:15-17`
- `skills/tdq-spec/references/spec-template.md:3, 15-118`
- `skills/tdq-spec/references/archify-ba.md:7, 91`
- `skills/tdq-qc-report/references/presentation-standards.md:22-66`
- `plugins/tdq-workflow-agy/rules/AGENTS.md:6-17`
- `hooks/rust/tdq-dispatch/src/events/session_start.rs:359-369`
- `tools/build_agy_plugin.py:463-473`
- `tools/patches/common_utils.py:226-238`
- `scripts/i18n_check.py:4-20`

### 5.2 External Web Sources (Resolved Primary URLs)
1. Basecamp *Shape Up* — Breadboarding, Rabbit Holes, No-Gos: https://basecamp.com/shapeup and https://basecamp.com/shapeup/1.5-chapter-06
2. Nielsen Norman Group — *Service Blueprints: Definition* (Frontstage / Backstage / Line of Visibility): https://www.nngroup.com/articles/service-blueprints-definition/
3. Silicon Valley Product Group (Marty Cagan) — *The Four Big Risks*: https://www.svpg.com/four-big-risks/
4. Martin Fowler — *Lean Inception* (User Story Mapping / Paulo Caroli & Jeff Patton) & *Walking Skeleton*: https://martinfowler.com/articles/lean-inception/ and https://martinfowler.com/articles/dependency-composition.html
5. ThoughtWorks — *7 Tips for Effective Inceptions* (Not List, Trade-off Sliders): https://www.thoughtworks.com/insights/blog/7-tips-effective-inceptions
6. *Now-Next-Later Roadmap* & Consulting Prioritization: https://www.aakashg.com/now-next-later-roadmap/
7. Octopus Deploy — *Day 0, Day 1, and Day 2 Operations*: https://octopus.com/blog/difference-between-day-0-1-2-operations
8. *Command Line Interface Guidelines* (`clig.dev`): https://clig.dev/
9. Stripe Engineering — *Building Resilient Webhook Handlers* (Idempotency, Queueing, FSM): https://stripe.dev/blog/building-resilient-webhook-handlers-aws-dlqs-stripe-events
10. Robotics Teleoperation Safety & Watchdog/Envelope Architecture (2026): https://www.oaepublish.com/articles/ces.2026.07
11. WebRTC Media Recording & State Machines (2026): https://www.giacomovacca.com/2026/02/understanding-webrtc-state-machines.html
12. Production-Ready AI Agent Architecture (Evals, Cost Circuit Breakers, Guardrails, Idempotency): https://huggingface.co/blog/prismberry-technologies/architecture-behind-production-ready-ai-agents
