# w4-consulting-ux Audit & v2.5 Consulting UX Design

> Investigation: `2026-12-10-2348-proactive-product-consulting-v25` · Role: `w4-consulting-ux` (Read-Only Audit)

## Executive Findings Summary

1. **`AGENTS.md` Byte Ceiling Trap (`2,484 / 2,500 B`):** `plugins/tdq-workflow-agy/rules/AGENTS.md:1-22` currently leaves only **16 bytes** under the `<= 2,500 B` test cap (`tests/test_agy_v2_budget.py:52`, `tests/test_core_behavior_recovery.py:152`, `tests/test_presentation_standards.py:66`, `tests/test_swarm_docs_opt_in.py:386`) and is overwritten by `tools/patches/agy_manifests.py:146-168,261`. Worse, `AGENTS.md:7` puts `"pure Q&A/read/status"` in Fast Path and `AGENTS.md:17` forbids `/plan` without handling user-invoked `/plan` or plain-chat feature/dev-plan prompts, while `session_start.rs:387-399` injects `empty_json()` on `idle`/`no_state`.
2. **Express `quick_analyze` Lacks L1 Archetype & Auto-Escalation Gate:** `analyze-research.md:75-87` and `state_cmd.rs:180-213` (`ROW_QUICK_ANALYZE`) only check `B1`/`B0`/`B2` and Tier-1 ambiguity; they have no L1 MVP lifecycle check and no `>= 2` missing-slice upgrade path to `full`. Notably, `tdq state set lane=full` is **already supported** in both Rust (`state_cmd.rs:1813`) and Python (`tdq_state.py:3882`) while `phase=analyze` (`quick_approved != true`).
3. **`archify-ba.md` & `archify_portal.py` 3-Bucket Visual Gap + `sub_flow.steps <= 6` Hard Cap:** `archify_portal.py:485,537,552,832-850,859-894` already renders step lanes (`main` green, `branch` amber dashed, `error` rose dashed), `tech_badge` (15-char SVG pill), `subtitle`, `edge_cases`, and clickable leaf steps (`selectLeafStep`), **ignoring** arbitrary custom node keys in the User drawer. Crucially, `archify_registry.py:698` enforces `1 <= len(sub_flow.steps) <= 6` on `flow-overview` — adding Deferred/Rabbit-Hole steps without capping `main` L2 steps or merging out-of-scope leaf steps crashes `validate_node_richness`.
4. **`presentation-standards.md` Token Ceiling (`3,196 / 3,500` tokens):** Only **304 tokens (~1,000 B)** remain under `docs/tdq/token-budget.json:30-33` (`TRAN_TOKEN = 3500` in `scripts/token_budget.py:48`). Plain-Chat 3-Bucket Pitch additions MUST stay ultra-compact (`<= 220` net tokens) and offload full archetype tables/few-shots to a new `product-discovery.md` sibling reference.
5. **No Pre-Spec Client/UX Audit & No End-to-End Spec `§1c` QC Check:** `agents/tdq-reviewer.md:10-21` only audits `R19`/RCA/security/clean-code post-draft or in QC, and `skills/tdq-qc-report/references/qc.md:28-35` stops at `QC-F1..F4` (unit tests, touched regression, `§5`/Archify Master, Clean Code/Accessibility), leaving end-to-end Spec `§1c` user journeys unverified (`1,529` tokens headroom in `qc.md`).

---

## Part 1 — Free-Chat & Express Escape Hatch (`AGENTS.md`, `domain-deep-workflow.md`, `tdq-deep`)

### 1.1 Verified Baseline & Gaps

| File | Current Size / Cap | Line Citations | Verified Gap / Build Trap |
|---|---|---|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | `2,484 B / 2,500 B` (`16 B` left); always-on total `3,676 / 5,000 B` | `L6-17` | No trigger for plain-chat feature/dev-plan pitches or user `/plan`; `R17` regex bans positive `ask_question` near `approval/quick`; `test_swarm_docs_opt_in.py:387` bans word `"swarm"`; 14 test substrings mandatory; overwritten by `tools/patches/agy_manifests.py:146-168` |
| `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` | `4,124 B` | `L3`, `L9-12` | Frontmatter `description` triggers only on active Express/Deep TDQ requests (`model_decision`), missing idle plain-chat feature/plan asks; no Express -> Full escalation rule; overwritten by `tools/patches/agy_manifests.py:170-185,224-226` |
| `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md` | `4,056 B`, `30 L / 100 L` cap | `L3`, `L15-20` | Missing `B3` Product Discovery gate, L0..L3 depth routing, and Express `quick_analyze` escalation trigger; must match `skills/tdq-deep/SKILL.md` byte-for-byte LF |
| `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md` | `9,411 B`, `125 L`, `2,916 / 3,500` tokens (`584` headroom) | `L75-87` | `§5` Express `quick_analyze` has `B1`/`B0`/`B2` only; mentions `<= 60` lines (drifts from `state_cmd.rs:1739` `<= 40` lines); no L1 MVP lifecycle check or `>= 2` missing-slice escalation |
| `hooks/rust/tdq-dispatch/src/events/session_start.rs` & `cli/state_cmd.rs` | Rust O(1) | `session_start.rs:387-418`; `state_cmd.rs:53-65,180-213,1813` | `--silent-on-idle` returns `{}` when `idle`/`no_state`; `ROW_NO_STATE` & `ROW_QUICK_ANALYZE` omit Consultant check; `tdq state set lane=full` works pre-approval |

### 1.2 Exact Byte-Counted `AGENTS.md` Replacement (`2,477 B / 2,500 B`, `23 B` Headroom)

Verified in-memory against `len(raw) <= 2500`, `0` CRLF, `"swarm"` absent, all 14 required test substrings (`test_agy_v2_budget.py:72-77`, `test_core_behavior_recovery.py:155-164`, `test_presentation_standards.py:68`), `doc_lint.py` R17 (`_r17_has_gate_ask_question`), and `i18n_check.py`:

```markdown
# TDQ Workflow — AGY-Native v2.5

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Source: `skills/tdq-deep/references/soul.md`

## 1. Three Lanes & Proactive Consulting
- **Fast Path (`L0`, NO `tdq state init`, NO spec/plan/pitch):** Ops/CLI (`git`, `ssh`, `status`, `rename`), Q&A, or clear `<= 2` files / `<= 30` LOC fix needing zero choices.
  - **Exclusions & Escape:** Ambiguity/user choices, feature idea/dev plan, auth, billing, DB schema, public API, multi-module, or `investigate` MUST open Express/Deep (stop & escalate mid-edit).
- **Express (`quick`):** >2 files/>30 LOC -> `tdq state init <slug> quick` -> `analyze` (upgrade `full` if `>= 2` MVP gaps) -> mini-plan -> `[chat approve]` -> implement -> QC -> report.
- **Deep (`full`, `tdq-deep`):** `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.
- **Free-Chat & `/plan` Consultant:** On feature idea/design/dev plan in plain chat (no `/tdq-deep`) or `/plan`, run archetype check + **3-bucket** pitch (Core Ask / MVP Gaps / Defer P1-P2 & Rabbit Holes) + default option first. NEVER on `L0` ops/CLI/bug fixes.
- **RIGHT:** `"ssh restart"` / `"Fix 10-line bug"` -> `L0`; `"Add Record Session"` (plain chat/`/plan`) -> 3-bucket MVP pitch first.
- **WRONG:** `"Improve auth"` / `"Build billing"` -> `L0`, OR forcing Discovery on `"git push"` / `"10-line bug"`.

## 2. Core Invariants
1. Never self-invoke `/plan`; on user `/plan`, run Consultant first. Use `ask_question` for `analyze`/ambiguity; at `quick`/`spec`/`plan`/`commit` approval gates post summary + links in plain chat & STOP (never call `ask_question` for approval). Run `implement`/`qc` E2E 1-turn; pause only via 4 `pause --loai` kinds.
2. Mutate state ONLY via `tdq state` (`scripts/tdq_state.py`); never edit `state.json`, `STATE.md`, `.tdq-runtime/**`.
3. Never `--force` push, AI branches (`claude`/`gemini`/`antigravity`/`codex`), or `Co-Authored-By:`.
4. Clean code (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0`, real `red->green` tests); keep Clean Architecture.
5. **Research anytime (`analyze`/`spec`/`plan`):** `LSP -> Grep -> Graphify` + MCP (`tdq mcp approve --server <name>`); run `tdq skill --match` first.
6. Concurrent writers use `Workspace: branch` (never `share`). Chat & Zone-1 stay plain-language (BLUF, Before->After, Mermaid, 3-5 numbered expand topics, Tailscale/LAN URL beside `.html`/`.md`; `➤ · — → – …`, no emojis).
```

**Sync warning:** Must update `_AGENTS_MD_V2` in `tools/patches/agy_manifests.py:146-168` identically so `build_agy_plugin.py` does not revert it.

### 1.3 `domain-deep-workflow.md` & `tdq-deep/SKILL.md` Additions

- **`rules/domain-deep-workflow.md` (+ `tools/patches/agy_manifests.py:170-185,224-226`):**
  1. Update frontmatter `description:` to:
     `When opening, specifying, planning, implementing, or reporting any TDQ Express or Deep Path request, or when a user asks for a feature idea, product design, or dev plan in plain chat or /plan.`
  2. In `## 1`, add bullet **Free-Chat, `/plan` & Express Auto-Escalation (`L0..L3`)**:
     - `L0` ops/CLI (`git`, `ssh`, `status`) and clear `<= 2` files / `<= 30` LOC bug fixes incur **zero** Discovery ceremony.
     - Plain-chat feature/dev-plan prompts and user `/plan` run the **3-Bucket Consulting Pitch** (`product-discovery.md` + `presentation-standards.md`) before planning.
     - `quick_analyze` (`L1`) runs an **MVP Lifecycle Check** (`B1 -> L1 Archetype Check`): if `>= 2` essential MVP slices are missing or an excluded domain (`auth`, `billing`, `DB schema`, `public API`, `hardware safety`) appears, pause drafting `# QUICK`, pitch the gaps via `ask_question`, and upgrade via `tdq state set lane=full` before spec/plan.
- **`skills/tdq-deep/SKILL.md` (currently 30 L, cap 100 L — keeps all `test_core_behavior_recovery.py` & `test_swarm_docs_opt_in.py` strings):**
  - Update `description:` (143 B -> ~182 B, well inside `<= 5,000 B` always-on budget):
    `Orchestrate TDQ Express/Deep requests (discovery, research, interview, build, investigate, status) and free-chat/Express MVP gap consulting for >2 files or product features.`
  - In `## 2`, insert **Product Discovery (`B3` — `references/product-discovery.md`)** between Survey (`B0..B2`) and Interview:
    - Route by depth `L0` (ops/CLI/tiny fix -> skip `B3`), `L1` (`quick_analyze` -> 1-pass archetype check; if `>= 2` missing MVP lifecycle slices, ask via `ask_question` and upgrade via `tdq state set lane=full`), `L2` (`full` standard feature -> 3-bucket pitch + Spec `§1c`), `L3` (greenfield/high-risk -> full archetype blueprint + Pre-Spec `tdq-reviewer` UX audit).

### 1.4 Express (`quick_analyze`) L1 Check & Auto-Escalation Rules (`analyze-research.md §5`)

Replace/extend `skills/tdq-deep/references/analyze-research.md:75-87` (`~220` net tokens, keeping total `~3,136 / 3,500` tokens):

| Trigger / Signal in `quick_analyze` | Action | Escalation Rule |
|---|---|---|
| **L0-like Ops / Internal / Config Fix** (`0` new user-facing flows, `Config/Internal` archetype) | Run `B1` (+ `B0`/`B2` if needed). Write `MVP check: BỎ — internal/ops fix (0 user lifecycle gaps)` <!-- i18n-allow --> under `## Phạm vi` | Stay `quick` -> `# QUICK` (`<= 40` lines build / `<= 65` lines investigate) -> plain-chat approval |
| **Small User-Facing Change (`0–1` missing MVP lifecycle slice, `0` excluded domains)** | Fold the `0–1` gap (e.g. empty/error fallback) into `# QUICK` + note `3-Bucket Micro-Check` (`Core` / `Added <=1` / `Deferred`) under `## Phạm vi` | Stay `quick` -> 1 plain-chat gate |
| **Incomplete Feature (`>= 2` missing MVP lifecycle slices) OR Excluded Domain** (`auth`, `billing`, `DB schema`, `public API`, `real-time hardware safety`) | **STOP** drafting `# QUICK`. Disambiguate via `ask_question` (`Recommended: Option A — Upgrade to Deep (full)` listing the `>= 2` missing MVP slices; `Option B — Keep Express (quick)` ONLY if user explicitly waives those slices to `Mặt LOẠI`) | Option A -> `tdq state set lane=full` (while `phase=analyze`, `quick_approved=false`) -> enter `tdq-deep` L2/L3 + Spec `§1c`; Option B -> record explicit waiver in `## Phạm vi` |

*Cross-team note to `w3-rust-gates` & `w5-redteam-critic`:* `state_cmd.rs:1813` currently permits `tdq state set lane=quick` even after `downgrade_locked=true`, and `set lane=full` after `quick_approved=true` would bypass Spec. Recommend `state_cmd.rs` allow `quick -> full` cleanly in `phase=analyze` (`quick_approved != true`, clearing stale `plan_file`) and block `full -> quick` when `downgrade_locked == true` or `spec_approved == true`.

---

## Part 2 — Archify `ba-preview` & Plain-Chat 3-Bucket Pitch (`archify-ba.md`, `presentation-standards.md`)

### 2.1 Critical Constraints Verified in Code

1. **`archify_registry.py:698` Hard `1..6` Step Limit:** `_validate_sub_flow_steps` fails with `ValueError` if `flow-overview.sub_flow.steps` has `> 6` items (`_compact_module_groups` at `tdq_archify.py:2300` currently allows up to `5` L2 `mod-*` nodes!).
2. **`archify_portal.py` Native Visual Primitives (No Custom Field Bloat):**
   - `buildSubflowSvg` (`archify_portal.py:485,537,552-564`) maps `lane` directly to colored SVG rows: `main` (green `.c-backend`), `branch` (amber `.c-cloud`, dashed edge), `error` (rose `.c-security`, dashed edge).
   - `st.tech_badge` (`<= 15` chars on SVG pill, full pill in `selectLeafStep` drawer at `L873`) + `node.subtitle` (preserved by `_compact_index_entry` at `L1111`) + `natural_explanation.edge_cases` (`L850`) render automatically **without modifying `archify_portal.py`**.
   - Arbitrary unknown keys on node JSON are **not rendered** in `renderDrawer` (`L832-850`).
3. **32 KB Bloat Guard (`pre_tool_use.rs:2262`, `2026-12-08-1137` report `L31`):** Historic `preview-drilldown.json` hit `32.4 KB` (`715` lines). Our tested 4-node, 5-step 3-Bucket `ba-preview` JSON (`flow-overview` + `mod-capture` + `mod-storage` + `mod-playback` + `st-defer` + `st-guard`) measured **`6,790 B` (`6.6 KB`, `235` lines)**, passed `archify_registry.validate_node_richness(..., strict=True, evidence_kind="planned")` with **`0` errors**, and rendered `render_drilldown_standalone(..., strict=True)` in **`61,913 B`** with all 4 pills visible!
4. **R16 / R18 Zone-1 Limits (`doc_lint.py:1872-1875,2039-2041,2065`):** Zone 1 (`> **Tóm tắt dễ hiểu:**`, `§1`, `§2c`, `§3d`) enforces `<= 60` words/bullet, `<= 3` backticks/100w, `0` raw paths/flags/functions. (`## 1c` does NOT trigger `_R18_SPEC_ZONE1_H2_RE`, yet keeping `§1c` plain-prose protects client readability.)

### 2.2 3-Bucket Visual Design in `archify-ba.md` (`ba-preview`)

Add a concise **Section 1b: 3-Bucket Scope Visualization (`Core Ask` vs `MVP Added` vs `Defer P1/P2` vs `Rabbit Holes`)** to `skills/tdq-spec/references/archify-ba.md` (`1,614 -> ~1,950 / 3,500` tokens):

1. **Zero Extra Nodes for Out-of-Scope Items (`<= 6` Total Nodes, `<= 12 KB` Soft Target / `<= 24 KB` Hard Ceiling):**
   - **Never** allocate L2 `mod-*` nodes for Deferred `P1/P2` or Rabbit Holes — reserve L2 nodes exclusively for `IN SCOPE` architecture modules so `meta.reusable_node_ids` maps 1-to-1 into `report-drilldown.json`.
2. **Exact Step & Lane Mapping inside `flow-overview.sub_flow` (`1..6` steps total):**
   - **L2 Scope Allocation Rule:** Keep `<= 4` `mod-*` steps (`lane: "main"`) when including both `st-defer` (`lane: "branch"`) and `st-guard` (`lane: "error"`), OR if `5` `mod-*` steps exist, merge Deferred + Rabbit Holes into **1** combined leaf step (`step_id: "st-out"`, `lane: "branch"`, `tech_badge: "Out / No-Go"`) so `len(steps) <= 6` (`archify_registry.py:698`).
   - **Bucket 1 — Client Core Ask (`IN SCOPE`):** `lane: "main"`, `tech_badge: "Core Ask"`, L2 `subtitle: "Core Ask"`.
   - **Bucket 2 — Agency MVP Additions (`IN SCOPE`):** `lane: "main"`, `tech_badge: "MVP Added"`, L2 `subtitle: "MVP Added"`, and `natural_explanation.why_it_exists` prefixed with `"MVP Addition: <prevents which failure>"`.
   - **Bucket 3a — Deferred P1/P2 (`OUT OF SCOPE`):** 1 clickable leaf step (`no target_node_id`, `lane: "branch"`, `tech_badge: "Defer P1/P2"`, `summary` `>= 10` chars listing P1/P2 items) + edge from anchor step (`label: "Deferred"`).
   - **Bucket 3b — Rabbit Holes / No-Go (`OUT OF SCOPE`):** 1 clickable leaf step (`no target_node_id`, `lane: "error"`, `tech_badge: "Rabbit Hole"`, `summary` `>= 10` chars naming the avoided trap) + `flow-overview.natural_explanation.edge_cases` (`<= 4` crisp bullets).
3. **Spec Markdown R16/R18 Alignment:**
   - Spec `§1 Trong phạm vi`: plain-prose bullets tagged `[Yêu cầu gốc]` / `[Đề xuất MVP]` (`<= 60` words/bullet, `0` backticks/paths).
   - Spec `§1 NGOÀI phạm vi`: plain-prose bullets tagged `[Hẹn P1/P2]` / `[Tránh bẫy]` (`0` raw paths/flags/functions).

### 2.3 Plain-Chat 3-Bucket Pitch in `presentation-standards.md` (`<= 220` Net Tokens)

`presentation-standards.md` is at **`3,196 / 3,500` tokens (`304` headroom)**. Add two surgical, token-tight edits (plus point full archetype catalogs to `product-discovery.md`) so locked tokens stay `<= 3,420`:

1. **In `## When it applies` (`L8`) & `### 5. Per-Context Chat Structure` (`L69-75`):** Add context `0. **Product Pitch (`pitch`):** free-chat feature/dev-plan ask, `/plan`, or Express escalation.` and 1 table row:
   - `| **`pitch`** | BLUF verdict -> 3-Bucket Pitch (Core / MVP Added [Impact·Effort] / Defer & No-Go) + Mermaid MVP journey | Archetype gaps missed, cost/risk trade-off, deferred roadmap | Invite `A: Recommended MVP` / `B: Core only` / `C: Edit` or topic # |`
2. **Add compact `### 6. Proactive 3-Bucket Product Pitch` (`~140` tokens):**
   - **Opinionated Default First:** Lead with `Option A (Recommended)` bundling Client Core + `2–4` critical MVP lifecycle additions, each carrying plain-prose `[Impact · Effort]` and 1 concrete failure prevented (`0` raw code/paths per `TDQ-PRES-2`).
   - **Anti-Interrogation Rule:** Never dump a 10+ question form in chat; surface the 3 buckets concisely (`<= 60` words/bullet) with `3–5` numbered expansion topics (`TDQ-PRES-5`) and plain-chat choice.
   - **L0 Shield:** Never trigger `pitch` on `L0` ops/CLI/clear `<= 30`-LOC bug fixes.

---

## Part 3 — Pre-Spec Client/UX Skeptic Audit & QC E2E Journey Check (`tdq-reviewer.md`, `qc.md`)

### 3.1 Pre-Spec Client/UX Skeptic Audit (`agents/tdq-reviewer.md` + `tools/patches/skills_and_agents.py`)

**Hard Invariants Preserved:**
- Frontmatter `tools: [read_file, search_web, send_message]` unchanged (strictly read-only in `pre_tool_use.rs:33,196` & `test_agy_v2_budget.py:109-112`).
- Sync `agents/tdq-reviewer.md` <-> `plugins/tdq-workflow-agy/agents/tdq-reviewer.md` byte-for-byte LF, and keep `AGENT_FRONTMATTERS["tdq-reviewer.md"]["description"]` in `tools/patches/skills_and_agents.py:72-77` updated within `<= 5,000 B` always-on budget (`1,324 B` headroom today).

**Cost-Bounded Trigger Policy (Invoked Once in `tdq-spec` Before Presenting Spec Approval Gate):**
- **SKIP (`0` subagent call):** `L0` Fast Path, `L1` Express (`quick` unless upgraded), `work_kind=investigate`, or `Config/Internal` refactors (`0` new user UI/UX/API/billing/auth/safety surface).
- **INVOKE ONCE (`<= 1` round, `<= 4` `read_file` calls: brief + draft spec + `<= 2` source files):** Only when `lane == full` AND `work_kind == build` AND **`>= 1`** trigger fires:
  1. `muc_qc == ultra` OR Discovery Depth `== L3` (broad/greenfield multi-persona system);
  2. Touches **Money/Billing**, **Auth/Permissions/PII**, **Irreversible State Deletion**, or **Real-Time Hardware/Safety**;
  3. Draft Spec introduces `>= 3` user-facing flows/commands OR `>= 2` `MVP Added` additions in `§1c`.
- **Integration rule:** Main agent fixes valid `[BLOCK]` findings (`confidence >= 0.80`) inside Spec draft *before* presenting the plain-chat Spec gate — never re-loop `tdq-reviewer` multiple rounds pre-approval.

**5-Point Adversarial Client/UX Skeptic Rubric (Add `PRE-SPEC-UX-AUDIT` Mode to `tdq-reviewer.md`):**
1. **`R1` Cold-Start & Empty States:** Can a first-time user succeed with zero hidden flags/seed data? Are empty, loading, and permission-denied states specified?
2. **`R2` Error, Disconnect & Crash Recovery:** Are mid-action network/WS drops, duplicate/out-of-order webhooks, retries, rollbacks, and user-facing error actions defined?
3. **`R3` Lifecycle Completeness & Cleanup:** Does the domain archetype close `Create -> Use -> Manage -> Cancel/Delete/GC` with zero orphaned blobs, locks, or stuck states?
4. **`R4` 3-Bucket Calibration (`UNDER-SCOPE` vs `OVER-SCOPE`):** Flag unapproved `"KHÔNG ÁP DỤNG"` evasion on core archetype slices (`UNDER-SCOPE`) OR unrequested rabbit-hole gold-plating (`OVER-SCOPE`).
5. **`R5` Zone-1 Clarity & `§1c <-> §2/§6` Parity:** Flag jargon/vagueness in Zone 1 (`§1`/`§1c`/`§2c`) and any `§1c` journey step lacking a measurable `§2` deliverable or `§6` DoD check.

**Exact `<= 1,500`-Char Output Contract:**
```markdown
MODE: PRE-SPEC-UX-AUDIT · VERDICT: PASS | REVISE
SCORE: R1:<PASS|WARN|FAIL> R2:<PASS|WARN|FAIL> R3:<PASS|WARN|FAIL> R4:<PASS|WARN|FAIL> R5:<PASS|WARN|FAIL>
FINDINGS (max 5; fail-closed >=0.80):
1. [BLOCK|WARN] <R1..R5> · <spec §ref or file:line> — <client/UX failure> -> Fix: <1-line spec edit>
UNADDRESSED_ARCHETYPE_GAPS: <csv or "none">
OVER_SCOPE_ITEMS: <csv or "none">
CONCLUSION: <1-sentence verdict before Spec approval gate>
```
*(Worst-case 5 findings = ~1,365 chars `<= 1,500` chars; `REVISE` triggers only on `>= 1` `[BLOCK]` finding.)*

### 3.2 QC E2E User Journey Check Matching Spec `§1c` (`skills/tdq-qc-report/references/qc.md`)

`qc.md` sits at `1,971 / 3,500` tokens (`1,529` headroom). Add **`QC-F5` (E2E User Journey Check — Spec `§1c` Parity)** under `## Execution steps` (`L29-34`) and add a parity table to `## Recording the result` (`L44-68`):

- **Execution Rule (`QC-F5`):** Trace **every numbered user journey (`J1..Jm`) in Spec `§1c`** end-to-end (`Start/Empty -> Core Action -> Failure/Disconnect Recovery -> Cancel/Delete/Cleanup -> Persistence`) against the real built system (CLI replay, integration test without mocking core transitions, or `chrome-devtools` snapshot + click/network/console check):
  - **`lite`:** Primary Happy Path + `1` critical Failure/Recovery path (`J1` + edge).
  - **`full`:** **All** `§1c` journeys `J1..Jm` verified end-to-end with fresh command/DOM output pasted in `docs/tdq/qc/<slug>.md`.
  - **`ultra`:** `full` PLUS independent `tdq-qc-tester` probes adversarial negative journeys (double-submit/webhook replay, mid-stream disconnect, empty state, invalid boundary) within the `120s` cap.
- **Anti-Gaming Waiver Rule:** `KHÔNG ÁP DỤNG — <reason>` (`i18n-allow`) is valid **ONLY** for `work_kind=investigate` or `Config/Internal` refactors (`§1c` explicitly declares `0` user-facing journeys). Any skipped `§1c` journey on a user-facing build is **FAIL** (`QCn.1`).
- **Template Addition (`docs/tdq/qc/<slug>.md`):**
  ```markdown
  ## Kiểm thử hành trình người dùng (§1c — QC-F5) <!-- i18n-allow -->
  | # | Hành trình §1c | Lệnh / Luồng chạy thật | Kết quả kỳ vọng | Bằng chứng & PASS/FAIL |
  |---|---|---|---|---|
  | J1 | | | | |
  ```

---

## Verification Ledger & 6-Surface Sync Checklist

- Verified `AGENTS.md` draft via Python: `2,477 B` (`<= 2,500 B`), `0` CRLF, `"swarm"` absent, 14/14 test substrings intact, `doc_lint` R17 PASS, `i18n_check` PASS.
- Verified 3-Bucket `ba-preview` JSON (`S1` Record Session example): `6,790 B` (`6.6 KB`, `235` lines), `archify_registry.validate_node_richness(..., strict=True, evidence_kind="planned")` -> `0` errors, `archify_portal.render_drilldown_standalone(..., strict=True)` -> `61,913 B` HTML with all 4 badges rendered.
- Implementation sync targets (for later build): `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}`, `tools/patches/{agy_manifests.py,skills_and_agents.py}`, mirrored `skills/` <-> `plugins/tdq-workflow-agy/skills/`, mirrored `agents/tdq-reviewer.md` <-> `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `state_cmd.rs` / `tdq_state.py`, and all 3 `token-budget.json` lockfiles (`docs/tdq/`, `scripts/defaults/`, `plugins/.../scripts/defaults/`).
