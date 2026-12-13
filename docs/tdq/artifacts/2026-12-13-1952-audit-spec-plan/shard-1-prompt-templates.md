# Shard 1 Audit: Prompt, Rules & Template Layer (`TDQ-Workflow-Antigravity v2.6.1`)

- **Auditor:** `prompt-spec-auditor` (Read-Only Research Shard)
- **Scope:** Prompt, Rules, Skills, Agent Contracts & Spec/Plan/Report/QC Templates (`v2.6.1`)
- **Evaluation Axes:** (1) Technical Quality & Rigor · (2) Conciseness & Review Friction · (3) Spec ↔ Plan ↔ Code Execution Fidelity
- **Evidence Tags:** `[Verified]` (directly observed in files/command output), `[Inferred]` (logical deduction from observed data), `[Disputed]` (conflicting definitions across repo files)

---

## Executive Summary (BLUF)

TDQ `v2.6.1` has built unusually strong SDD guardrails for an agent workflow (`R14` numeric baselines, `R15` mini-specs + `ANTI-2`, `R18` two-zone readability, `R19` §1b/§7 gate, `R20` archetype `§1c` + `1-1` Plan mapping, `R21` brief semantic lint, and Archify BA previews). However, auditing all 20 rule/skill/template files (`1,612` lines / `153,229` B) plus linter/state bindings reveals **three structural failures**:

1. **Silent Template-vs-Linter Breakage (`[Verified]`):** `skills/tdq-plan/references/plan-template.md:61` uses `- Chạm / Sinh ra:`, while every parser (`doc_lint.py:842`, `doc_lint_cmd.rs:1501`, `tdq_team.py`, `team_cmd.rs:264`, `plan_cmd.rs:367`, `tdq_state.py:3192`) only extracts paths from `Chạm:`/`Sinh ra:`. On the real `v2.6.0` plan (`2026-12-13-1633-interview-2-0-plain-chat.md`), all 10 main tasks `T1.1..T4.2` parsed **`0` target files**, silently disabling `R15-Full` (missing `- Logic cốt lõi:` passed with `0` errors) and `--check-all` (`exit 0`).
2. **Severe Multi-Artifact Duplication & Budget Saturation (`[Verified]`):** Core scope, files, contracts, and invariants are rewritten **3–6 times** across Brief -> Spec -> Archify JSON -> Plan -> QC -> Report. Meanwhile, `AGENTS.md` sits at **`2,452 / 2,500 B`** (`98.1%`), 9 of 14 `references/*.md` exceed `80%` of their `3,500`-token cap (up to `3,361 / 3,500`), and `domain-deep-workflow.md` (`5,621 B`) bypasses token budgets completely.
3. **Spec-First Throwaway Trap & Missing Executable Oracles (`[Verified]`):** Spec `§1c` lacks machine-checkable behavioral specs (EARS is deferred until Plan after Spec approval), `spec_drifted` (`tdq_state.py:1458`) freezes Spec as a read-only historical snapshot, `PRE-SPEC-UX-AUDIT` (`L3`/`ultra`) has zero enforcement/receipts, and no post-implement reconciliation updates Spec or links `§1c#M<k>` to `git diff` + test receipts.

---

## 0. Measured Prompt & Template Footprint `[Verified]`

| Layer / File | Lines | Size / Tokens | Cap | Headroom | Source |
|---|---:|---:|---:|---:|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | 19 | 2,452 B | 2,500 B | **48 B (1.9%)** | `tests/test_agy_v2_budget.py:52` |
| Always-on total (`AGENTS` + 5 skill + 4 agent desc) | — | 3,543 B | 5,000 B | 1,457 B | `tests/test_agy_v2_budget.py:65` |
| `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` | 20 | **5,621 B** | *Uncapped* | **Unmonitored** | `token_budget.py:52` skips `rules/` |
| `skills/tdq-deep/references/analyze-research.md` | 132 | 3,361 tok | 3,500 tok | **139 tok (4.0%)** | `docs/tdq/token-budget.json:2-5` |
| `skills/tdq-qc-report/references/presentation-standards.md` | 95 | 3,301 tok | 3,500 tok | **199 tok (5.7%)** | `docs/tdq/token-budget.json:38-41` |
| `skills/tdq-spec/references/spec-template.md` | 131 | 3,201 tok | 3,500 tok | 299 tok (8.5%) | `docs/tdq/token-budget.json:54-57` |
| `skills/tdq-deep/references/soul.md` | 188 | 3,178 tok | 3,500 tok | 322 tok (9.2%) | `docs/tdq/token-budget.json:26-29` |
| `skills/tdq-deep/references/swarm-orchestration.md` | 139 | 3,133 tok | 3,500 tok | 367 tok (10.5%) | `docs/tdq/token-budget.json:30-33` |
| `skills/tdq-qc-report/references/qc.md` | 92 | 3,094 tok | 3,500 tok | 406 tok (11.6%) | `docs/tdq/token-budget.json:42-45` |
| `skills/tdq-plan/references/plan-template.md` | 106 | 3,056 tok | 3,500 tok | 444 tok (12.7%) | `docs/tdq/token-budget.json:34-37` |
| `skills/tdq-deep/references/interview.md` | 78 | 2,935 tok | 3,500 tok | 565 tok (16.1%) | `docs/tdq/token-budget.json:18-21` |
| `skills/tdq-deep/references/build-quality.md` | 85 | 2,865 tok | 3,500 tok | 635 tok (18.1%) | `docs/tdq/token-budget.json:6-9` |
| `skills/tdq-deep/SKILL.md` | 54 | 8,578 B | 100 L | 46 L | `scripts/doc_lint.py:131` |
| `skills/tdq-spec/SKILL.md` / `tdq-plan/SKILL.md` / `tdq-qc-report/SKILL.md` | 31 / 29 / 27 | ~4.2 KB ea | 100 / 132 / 100 L | 69–103 L | `scripts/doc_lint.py:64,70,132` |

---

## 1. Duplication & Ceremony Audit

### 1A. Concept Duplication Map Across Brief → Spec → Plan → Report `[Verified]`

| Concept | Brief (`analyze-research.md`) | Spec (`spec-template.md`) | Plan (`plan-template.md`) | Downstream (`qc.md`, `report-template.md`, `archify-ba.md`) | Overlap Count |
|---|---|---|---|---|---|
| **Metadata & `Soul:` banner** | L96-100 (`# BRIEF`, Date, Slug, Lane, Work kind, Domain, Persona, `Soul:`) | L7-11 (`# SPEC`, Date, Version, Brief link, `Soul:`, Lane, Work kind, Domain, Status) | L10-15 (`# PLAN`, Date, Spec link, `Soul:`, Mode, Status) | `qc.md:67-69`, `report-template.md:30-33` | **5×** |
| **Manual Table of Contents** | None | `## Mục lục` (L15-30: **16 lines**) | `## Mục lục` (L19-30: **12 lines**) | None | **28L pure TOC** |
| **Plain-Language Summary** | `### Phạm vi đã chốt` (L111-116) | `> **Tóm tắt dễ hiểu:**` (L13) | `> **Tóm tắt dễ hiểu:**` (L17) | `report-template.md:35` + Chat BLUF (`presentation-standards.md:24`) | **4–5×** |
| **Scope & Exclusions (`Mặt CHỌN` / `Mặt LOẠI`)** | `### Phạm vi đã chốt` (`B3` Core/MVP+/Deferred, `Mặt CHỌN`, `Mặt LOẠI`, L111-116) | `§1` (`Trong phạm vi`, `NGOÀI phạm vi`, L32-35) + `§1c` (`M1..Mn` `INCLUDED/DEFERRED/N/A`, L44-48) + `§3` technical exclusions (`tdq-spec/SKILL.md:10`) | Every task `- Ngoài phạm vi: GIỮ NGUYÊN <invariant>` (L60) | `report-template.md:44` (`Giới hạn`) | **5–6×** |
| **Files & Module Boundaries** | Touch Table (`Vùng file chạm | Lớp | Tác động`, L50-54, L105) | `§2` (`Đầu ra | Đường dẫn | Đo xong bằng`, L50-53) + `§2b` (`Module | Vùng file | Phụ thuộc | §2`, L55-58) | `Ownership Map` (`File & Task sở hữu | Consumers`, L53-55) + Task `- Chạm / Sinh ra:` (L61) + `- Neo & Công cụ:` (L64) | `archify-ba.md:21-90` (`preview-drilldown.json` `sources`) + `report-drilldown.json` | **6–7×** |
| **Before → After Architecture** | `## Hiểu & kiến thức` (L106) | `§2c` Mermaid `sequenceDiagram` + Archify BA HTML + `Hiện trạng (Trước) | Thiết kế mới (Sau)` table (L60-80) | `## Thiết kế Trước vs Sau` (L45-48) + Task `- Trước → Sau:` (L65) | `report-template.md:37-40` + Chat Mermaid (`presentation-standards.md:26`) | **5×** |
| **Skill / MCP Inventory** | `### Năng lực dùng được` full `B0` table (`DÙNG/NỀN/KHÔNG`, L108-109) | `§3b` (`DÙNG` rows + 1 summary `NỀN/KHÔNG` pointing back to Brief, L86-92) | Task 5-line block `- Dùng / Để / Ra / Kiểm / Không dùng cho` (L69-73) | `qc.md:33` (`QC-F4` checks Skill `Kiểm` & `Ra`) | **3–4×** |
| **Core Logic & Contracts** | `Settled design` (L106) + `### Giả định & Bẫy` (L119-120) | `§3` (`Chọn/Loại`, L82-85) + `§3c` (`Từng bước`, `Hợp đồng`, `Ca góc hiểm`, L94-97) | `Ownership Map` (L53-55) + Task `Giao tiếp`, `EARS`, `Logic cốt lõi`, `Ca góc hiểm & Assert` (L63, L66-68) | `qc.md:30-35` | **3–4×** |
| **Engineering Invariants (`TDQ_LOG=0`, `<=50` LOC, TDD)** | `domain-deep-workflow.md:18` | `§4. Yêu cầu bắt buộc` (L103-105) + `§5` (`docs/kien-truc.md` verbatim copy, L107-109) | `## Quy tắc thi hành` (L40-43) + `## Ràng buộc toàn cục` (L51) + `Px` (`Tx.1` `TDQ_LOG=0`, `Tx.2` Unit test, L83-87) | `soul.md:122-162`, `build-quality.md:44-62`, `AGENTS.md:17`, `qc.md:33` | **6+×** |
| **QC & Definition of Done** | `### Lộ trình` (`QC độc lập`, L122-127) | `§1b` (`QC độc lập`, L37-42) + `§2` col 4 (`Đo "xong" bằng`, L51) + `§6` (`Q1..Qn` + `DoD`, L114-121) | `## Definition of Done` (`- [ ] Q1..Qn — <cmd>`, L95-98) | `qc.md:67-90` (`Q1..Qn` table + evidence) | **4–5×** |

### 1B. Spec Zone 1 vs Zone 2 & Instruction Corpus Redundancy `[Verified]`

- **Spec Zone 1 vs Zone 2 self-overlap (`spec-template.md:3,13,32-35,60-80,99-101`):** Zone 1 comprises `Tóm tắt dễ hiểu`, `§1`, `§2c`, and `§3d`. Because `R18` forbids paths/flags/`snake_case()` in Zone 1, the author writes abstract plain-language descriptions of the scope and flow in `§1` + `§2c` + `§3d`, then immediately re-writes the exact same deliverables, exclusions, and flows with real paths/symbols in Zone 2 (`§2`, `§2b`, `§3`, `§3c`, `§5`).
- **Instruction file duplication:**
  - `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` (`5,621 B`, 20 mega-lines) duplicates `AGENTS.md` (`2,452 B`), `tdq-deep/SKILL.md` (`54L`), `tdq-spec/SKILL.md` (`31L`), `tdq-plan/SKILL.md` (`29L`), and `tdq-qc-report/SKILL.md` (`27L`).
  - `skills/tdq-deep/SKILL.md:18-45` and `skills/tdq-deep/references/interview.md:10-70` restate the exact same `3` sub-stages (`Recon -> Discovery -> Settle`), `1B+2B` widget/markdown spec, Grounded Recommendation rule, and `R21` / `--no-ask-reason` rules.
  - Plain-Chat / `TDQ-PRES-1..6` / `0 ask_question` / side-by-side `file:///` + Tailscale URL rules are repeated across **14 separate markdown files** (`AGENTS.md`, `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `interview.md`, `product-discovery.md`, `tdq-spec/SKILL.md`, `spec-template.md`, `archify-ba.md`, `tdq-plan/SKILL.md`, `plan-template.md`, `tdq-qc-report/SKILL.md`, `report-template.md`, `presentation-standards.md`, `tdq-setup/SKILL.md`).

### 1C. Wasted Tokens & Review Friction Estimate `[Inferred]`

- **Observed Recent Triplet Footprint (`[Verified]`):** `2026-12-13-1633-interview-2-0-plain-chat` spans Brief (`72L`, `10,205 B`) + Spec (`222L`, `38,608 B`) + Plan (`227L`, `33,906 B`) = **`521` lines / `82,719` bytes (~20,000+ tokens)** plus `preview-drilldown.json` + HTML before writing line 1 of code.
- **Ceremony Waste (`[Inferred]`):**
  - Pure structural boilerplate (`Mục lục` 28L, `§4` static rules 3L, `§5` verbatim `kien-truc.md` re-copy ~5–10L, `§7` empty 2L, Plan `Quy tắc thi hành` 4L, Plan `Ràng buộc` prose 2L, Plan `Trước vs Sau` 5L, Plan `Px` 5L, `§1b`/`§3b` pointer rows) accounts for **~65–85 lines (~15%)** of every Spec+Plan pair.
  - Conceptual restatement across Brief/Spec/Plan (`Scope` 5–6×, `Files/Boundaries` 6–7×, `Before->After` 5×, `Contracts/Logic` 3–4×, `DoD` 4–5×) inflates total pre-code reading surface by **~35–45%**.
  - **Review Friction:** Because Spec `§1` (prose) and `§2..§6` (technical) + Plan `Ownership Map` + Plan `P1..Pn` + Archify BA HTML are all manually authored separately, reviewers face both **wall-of-text fatigue** (1,100–1,500 char single-line task bullets in `2026-12-13-1633:215` and `2026-12-13-1817:29` packed to beat the `35`-line task cap!) and **cross-document verification burden** across 4 plain-chat stop gates (`analyze` -> `spec` -> `plan` -> `report`).

---

## 2. Contradictions & Rule Conflicts

| # | Conflict / Contradiction | Exact Locations (`file:line`) | Impact & Verification Status |
|---|---|---|---|
| **C1** | **`plan-template.md` `Chạm / Sinh ra:` vs ALL Plan Parsers** | Template: `skills/tdq-plan/references/plan-template.md:61` (`- Chạm / Sinh ra:`)<br>Parsers: `scripts/doc_lint.py:740,842,1062`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:1501,1805,1853`; `team_cmd.rs:264,268`; `plan_cmd.rs:367,371`; `tdq_state.py:3192` | **`[Verified]` CRITICAL.** Only `R15-Compact` matches `"sinh ra:"`; `cham_paths()` requires prefix `chạm:`/`cham:`. Using `- Chạm / Sinh ra:` yields `[]`, sets `has_code=False`, **silently skipping `R15-Full` & `Ownership Map`** and yielding `0` files in `tdq_team.doc_plan()`. Tested on `docs/tdq/plan/2026-12-13-1633-interview-2-0-plain-chat.md`: all 10 tasks `T1.1..T4.2` returned `0` files, missing `- Logic cốt lõi:` on all 10 tasks passed `doc_lint` (`0` violations) and `tdq plan --check-all` (`rc=0`). |
| **C2** | **`# QUICK` Line Cap Trilemma (`40` vs `60` vs `65`) + Missing Template + EARS Mismatch** | `40L`: `scripts/tdq_state.py:1682`, `state_cmd.rs:201` (`ROW_QUICK`)<br>`60L`: `tdq-deep/SKILL.md:45`, `analyze-research.md:78`, `domain-deep-workflow.md:12`<br>`65L`: `tdq_state.py:1961..1976`, `state_cmd.rs:317..333`, `session_start.rs:212-213`<br>Linter: `doc_lint.py:1033`, `doc_lint_cmd.rs:1821` (`R15-Compact`, no EARS) | **`[Verified]` HIGH.** Three conflicting line limits (`40`/`60`/`65`). Neither `tdq-plan/SKILL.md` nor `plan-template.md` provides a `# QUICK` template, so `2026-12-13-1817-grounded-rec-v261.md` (`# QUICK`) copied full 14-field EARS tasks (`49L` — violating `40L`!). Meanwhile `ROW_QUICK` (`state_cmd.rs:200,206`) still references obsolete `"anything to add?"` and `muc_qc=off` `"SKIPPED"` while `tdq-deep/SKILL.md:42` and `qc.md:12` forbid offering `off`. |
| **C3** | **Token/Byte Caps vs Dense Rule Loading & Uncapped `domain-deep-workflow.md`** | `AGENTS.md`: `2,452 / 2,500 B` (`test_agy_v2_budget.py:52`)<br>`references/*.md`: `3,361` & `3,301` / `3,500` tok (`token_budget.py:48`, `docs/tdq/token-budget.json`)<br>`domain-deep-workflow.md`: `5,621 B` (uncapped: `token_budget.py:52`)<br>`soul.md:117-120` vs `SKILL_LINE_LIMITS` (`doc_lint.py:41-133`) & `plan-template.md:6,58` (`30/35L` task cap) | **`[Verified]` HIGH.** `soul.md:117-120` forbids compressing Tier 1–2 laws to meet Tier-3 line caps, yet `AGENTS.md` has 48 B left, `analyze-research.md` has 139 tok left, `SKILL.md` files pack 96-word bullets (`tdq-deep/SKILL.md:36`) and abuse `;`/`·` to pass `R5` (`MAX_SENTENCE_WORDS=40`), while `plan-template.md` puts 14–24 skeleton lines inside a `30/35L` task cap, causing 1,100–1,500 char single-line cramming. Meanwhile `domain-deep-workflow.md` (`5,621 B`) escapes all token/byte caps. |
| **C4** | **Zone 1 Bans (`R16`/`R18`) vs Spec `§1` Accuracy, Table Blind Spots & `ROW_REPORT`** | `R16` `6/100w` (`doc_lint.py:1949`) vs `R18` `3/100w` (`doc_lint.py:2133,2490`)<br>`§1` in Zone 1 (`doc_lint.py:2165`, `tdq-spec/SKILL.md:10,14`, `spec-template.md:3,35`)<br>Table skip (`doc_lint.py:2353`)<br>`report-template.md:8,58` vs `state_cmd.rs:161` | **`[Verified]` HIGH.** (a) `R18` counts callout backticks at `3/100w`, silently overriding `R16`'s `6/100w`. (b) Placing Spec `§1` (`Trong/NGOÀI phạm vi`) inside Zone 1 bans file paths/flags/`snake_case()`, forcing technical exclusions into `§3` and causing duplicate scope authoring. (c) `spec-template.md:35` puts `` `Mặt LOẠI` `` in backticks inside `§1`; `_r18_sanitize_line` skips all `|` table lines (`§2c`, `Trước vs Sau`), creating a blind spot where Zone-1 tables carry raw paths. (d) `report-template.md:58` bans `"8-16 line cap"`, while `state_cmd.rs:161` (`ROW_REPORT`) still instructs `"10-20 lines recommended"`. |
| **C5** | **Archify Preview for `Data/Quant/Design` vs `investigate` Ban & Lossy `§2b` Drift** | `tdq-spec/SKILL.md:21` (`--type hologram` for Data/Quant/Design)<br>`expert-personas.md:26,28,35` (all `kind = investigate`)<br>`state_cmd.rs:209,255,269` (`ROW_INV_*` forbids Archify preview for `investigate`)<br>`tdq_archify.py:3114-3133` (`& Peers` merge) & `:2149-2178` (`verify`) | **`[Verified]` MEDIUM-HIGH.** `tdq-spec/SKILL.md:21` instructs rendering Hologram previews for Data/Quant/Design in `spec`, contradicting `state_cmd.rs:255,269` (`forbidden: "rendering Archify preview for investigate"`) and `spec-template.md:3`. Additionally, `_compact_module_groups` silently collapses `>5` `§2b` modules (e.g., 7 modules in `2026-12-13-1633`) into `<mod5> & Peers`, and `tdq archify verify` only checks SHA-256 hashes — zero check that `preview-drilldown.json` matches `§2b` or that `report-drilldown.json` actually reused `meta.reusable_node_ids` (`archify-ba.md:94`). |
| **C6** | **`L2` vs `L3`/`ultra` `PRE-SPEC-UX-AUDIT`: Prompt Theater & Unbound Trigger** | `tdq-spec/SKILL.md:20,30`; `product-discovery.md:9-10`; `tdq-reviewer.md:13`; absent from `domain-deep-workflow.md`, `state_cmd.rs`, `spec-template.md:37-43`, `hooks/`, `scripts/` | **`[Verified]` MEDIUM-HIGH.** `L3` tier is not stored in `state.json`, `PRE-SPEC-UX-AUDIT` is absent from `domain-deep-workflow.md`, `ROW_SPEC` (`state_cmd.rs:83-96`), and `§1b` table (`spec-template.md:37-43`), and `approve spec` performs **zero verification** that `tdq-reviewer` ran. `L2` features (`A1`/`A3`) get zero pre-spec UX audit regardless of Breadboard/state complexity. |
| **C7** | **`§1c` Status Vocabulary & Swarm `share` Prompt Drift** | `spec-template.md:48` (`BẮT BUỘC`) vs `tdq-spec/SKILL.md:16`, `product-discovery.md:46`, `doc_lint.py:2988`, `doc_lint_cmd.rs:3478` (`INCLUDED/CÓ`)<br>`AGENTS.md:19` / `swarm-orchestration.md:76` (`never share`) vs system `<swarm_worker>` prompt | **`[Verified]` LOW-MEDIUM.** `r20_status_kind` accepts `bắt buộc` (`doc_lint_cmd.rs:3329`), yet the template uses `BẮT BUỘC` while all skills/docs/lint error messages say `INCLUDED`/`CÓ`. Meanwhile `<swarm_worker>` advertises `workspace:"share"`, which TDQ hooks block (`AGENTS.md:19`), creating avoidable tool-retry friction. |

---

## 3. Missing SDD Primitives in Current Templates

1. **Executable Spec-Level Acceptance Criteria (`Given-When-Then` / EARS in Spec `§1c`, Not Deferred to Plan) `[Verified]`:**
   - Currently, Spec `§1c` (`spec-template.md:45-48`) only captures `ID | Hạng mục | Trạng thái | Lý do / Tiêu chí | Đối chiếu`, while Spec `§6` (`spec-template.md:117-121`) captures coarse suite-level thresholds (`Q1..Qn`). Behavioral EARS (`KHI ... HỆ THỐNG PHẢI ...`) only appears in Plan tasks (`plan-template.md:66`) **after** `approve spec`, and `doc_lint.py:743` only checks if the word `"ears"` or `"tiêu chí chấp nhận"` exists in a task block — never validating trigger/action grammar or linking Spec scenarios to concrete test oracles.
2. **First-Class State-Machine, Boundary Schema & Invariant Primitive `[Verified]`:**
   - `spec-template.md:96` reduces formal contracts to a single parenthetical line (`Time O(...), Space O(...) (phi code: Grain/JOIN | 5 UI states | FSM timing)`), and `§5` (`spec-template.md:107-110`) asks authors to copy-paste lines from `docs/kien-truc.md` every request. There is no canonical **Invariant / FSM / Boundary Contract table** (`State/Input | Precondition | Expected Output/Next State | Failure/Safe-Clamp`) that Plan `Ownership Map` and `QC-F5` can validate mechanically.
3. **Spec-as-Living-Contract & Post-Implement Spec Reconciliation `[Verified]`:**
   - `spec_drifted()` (`tdq_state.py:1458-1494`) compares `sha256_noi_dung` against `spec_sha256` and blocks edits until user re-approval. As a result, agents **never update Spec** when `implement` or `QCn.1` fix loops discover new files, adjusted thresholds (`lech_spec`), or changed module boundaries — those facts scatter into `state.json` `lech_spec`, Plan `## QC vòng N`, and `docs/tdq/reports/<slug>.md`, while `tdq archify sync-master` syncs Code -> Master Registry directly. The spec becomes a **dead Spec-First snapshot**, lacking an OpenSpec-style post-implement reconciliation/delta-merge phase.
4. **End-to-End `§1c#M<k>` → `git diff` → `QC` Evidence Traceability `[Verified]`:**
   - `doc_lint --pair` (`doc_lint.py:3069-3099`) stops at `Spec §1c#M<k> <-> Plan task Req:`. Neither `plan-template.md:95-98` (`Definition of Done` lists `Q1..Qn` only) nor `qc.md:77-80` (`Q1..Qn` table only) nor any pre-`report` check verifies that every `INCLUDED` `M<k>` actually maps to modified files in `git diff` and fresh passing test evidence in `docs/tdq/qc/<slug>.md`.
5. **Single-Source Projection (Ending Manual Zone-1 vs Zone-2 Rewriting) & `PRE-SPEC-UX-AUDIT` Artifact `[Verified]`:**
   - No `quick-template.md` exists (`plan-template.md` only covers `full`).
   - `PRE-SPEC-UX-AUDIT` (`L3`/`ultra`) has no structured receipt or `§1b` row.
   - Zone-1 summaries (`§1`, `§2c`, `Plan Trước vs Sau`) and `preview-drilldown.json` are authored manually alongside Zone-2 tables instead of projected from one canonical structured Spec.

---

## 4. Concrete Upgrade Proposals (`P0` / `P1` / `P2`)

**Budget Guardrails Respected:** `AGENTS.md <= 2,500 B` · `always_on <= 5,000 B` · `references/*.md <= 3,500 tokens` · `hooks.json` (`3` events / `<= 5` entries) · `schema_version = 6`.

### `P0` — Immediate Fixes, De-Confliction & Headroom Recovery (Low Effort, Zero Breaking Changes)
- **P0.1 Fix `plan-template.md:61` & Parser Parity (`[CRITICAL]`):** Change `plan-template.md:61` from `- Chạm / Sinh ra:` to `- Chạm:` (note `Sinh ra:` only for artifact-only tasks; recommend Shard-2 also allow `Chạm / Sinh ra:` in `cham_paths()`/`doc_plan()`/`plan_cmd.rs` for backward compatibility). Immediately restores `R15-Full`, `Ownership Map`, and `tdq team` file extraction.
- **P0.2 Unify `# QUICK` Cap & Ship `quick-template.md`:** Standardize `# QUICK` across `ROW_QUICK`, `ROW_INV_QUICK*`, `session_start.rs`, `tdq-deep/SKILL.md`, `analyze-research.md`, and `domain-deep-workflow.md` to **`<= 60` lines** (`<= 65` tolerance); remove obsolete `ROW_QUICK` wording (`"anything to add?"`, `muc_qc=off`). Add a 25-line `# QUICK` (`R15-Compact`) template block to `tdq-plan/references/` (5 fields, no EARS/`Ownership Map`/`Model & Effort`).
- **P0.3 De-Duplicate `domain-deep-workflow.md` & Reclaim `AGENTS.md` Headroom:** Trim `domain-deep-workflow.md` from `5,621 B` down to `<= 2,200 B` by removing redundant restatements of `tdq-deep`/`tdq-spec`/`tdq-plan`/`tdq-qc-report` steps (keep routing invariants + anti-patterns only) and bring `rules/*.md` into budget checks (`tests/test_agy_v2_budget.py`). Trim `AGENTS.md` from `2,452 B` to `<= 2,150 B` by moving verbose inline lists into `tdq-spec`/`tdq-plan`/`tdq-qc-report` `SKILL.md` bodies (currently only 27–31 lines out of 100–132 cap!).
- **P0.4 Fix Spec/Report Contradictions:** Align `tdq-spec/SKILL.md:21` with `ROW_INV_SPEC` (clarify `--type hologram` preview is only for `report` or explicit `build` UI prototypes, not `investigate` pre-spec); unify `spec-template.md:48` to `INCLUDED` (or `CÓ`); remove `"10-20 lines recommended"` from `ROW_REPORT` (`state_cmd.rs:161`) to match `report-template.md:58`; add `PRE-SPEC-UX-AUDIT` reminder to `ROW_SPEC` (`state_cmd.rs:83-96`) and `§1b` table (`spec-template.md:37-43`).

### `P1` — Lean Living-Contract Templates & Executable Spec Oracles (`<= 3,500` tok refs)
- **P1.1 Deduplicate Brief → Spec → Plan (`-35%` Ceremony, `0` Lost Rigor):**
  - **Spec (`spec-template.md` target `~95L / <= 2,400 tok`):** Drop manual `## Mục lục` (16L); replace verbatim copy-pasting of `docs/kien-truc.md` in `§5` with rule citations (`KT-1..KT-N — chạm <file>`); replace static `§4` boilerplate with delta-only project rules; keep `§2c` to Mermaid + Archify BA HTML link (drop duplicate 3-row Markdown Before/After table when HTML preview exists).
  - **Plan (`plan-template.md` target `~75L / <= 2,200 tok`):** Drop manual `## Mục lục` (12L), static `## Quy tắc thi hành` (4L), duplicate `## Thiết kế Trước vs Sau` (4L — link Spec `§2c` + Archify HTML), and global boilerplate lines already enforced by `AGENTS.md`/`build-quality.md`. Compress single-output `Dùng:` contracts to a compact 2-line format (`Dùng: <skill> — Để: <purpose> | Ra: <out> | Kiểm: <cmd> | Không: <oob>`) when `R15` allows, cutting per-task minimum from ~19–24L to ~10–13L so real logic & edge assertions fit comfortably below the `30/35L` ceiling without 1,200-char run-on lines!
- **P1.2 Lift EARS & Invariant Contracts Upstream into Spec (`§1c` & `§3c`):**
  - Upgrade Spec `§1c` from vague rationale to **Executable Acceptance Slices**: `| ID | Hạng mục | Trạng thái | KHI <trigger>, PHẢI <measurable outcome> (EARS) | Đối chiếu §2 |`. Plan tasks then cite `Req: §1c#M<k>` and only specify **implementation-level assertions** (`Assert:` / unit cmd), eliminating Spec->Plan behavioral drift.
  - Add a compact 4-column **State/Contract Invariants** mini-table in `§3c` (`State/Input | Guard/Precondition | Output/Next State | Safe-Fail`) for `A1..A4` build specs (optional for `A5`/`investigate`).
- **P1.3 Resolve Zone-1 vs `§1` Precision Conflict:**
  - Unify `R16` (`6/100w`) and `R18` (`3/100w`) into one consistent threshold (`<= 3/100w` on Zone-1 prose, exempting inline tables or applying `R18` strictly to `> **Tóm tắt dễ hiểu:**`, `§2c` flow narrative, and `§3d` Mental Model). Move `§1. Phạm vi kỹ thuật (Trong/Ngoài)` boundary paths out of Zone 1 into Zone 2 (or add a clean Zone-1 `Tóm tắt phạm vi` + Zone-2 `§1b/§2` technical boundary), eliminating double-authoring `Mặt LOẠI` in `§1` and `§3`.
- **P1.4 Gate `PRE-SPEC-UX-AUDIT` with a Disk Receipt:**
  - Require `§1b` row `PRE-SPEC-UX-AUDIT | CÓ/BỎ | <tdq-reviewer verdict/reason>` on `L3`/`ultra` (and `L2` with `>= 2` UI/state surfaces), keeping `schema_version=6` intact.

### `P2` — Spec-as-Living-Contract & Full `M<k>` Traceability (`OpenSpec`-Aligned)
- **P2.1 Post-Implement Spec Reconciliation (`Spec Delta` without Blocking Re-Approval):**
  - During `qc`/`report` (`tdq-qc-report`), auto-diff `§2b` + `§1c` + `§6` against actual `git diff --name-only`, `QCn.1` fix tasks, and `lech_spec` decisions, appending a concise `## 8. Thực chứng & Delta sau triển khai` (or updating living domain specs / `docs/kien-truc.md` alongside `tdq archify sync-master`) so Spec stays truthful post-delivery without triggering mid-`implement` `spec_drifted` locks.
- **P2.2 End-to-End `§1c#M<k>` → `Diff` → `QC` Coverage Table:**
  - Extend `qc.md` template (`docs/tdq/qc/<slug>.md`) with a mandatory `M1..Mn` traceability table (`M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result`) checked by `QC-F5`, closing the gap between Plan checkbox ticks and actual Spec slice verification.
- **P2.3 Single-Source `§2b`/`§1c` Projection to Archify & Plan:**
  - Upgrade `tdq archify scaffold --from-spec` to preserve all `§2b` modules grouped by layer rather than lossy `<mod5> & Peers` truncation, and let `report` verify `meta.reusable_node_ids` continuity from `preview-drilldown.json` -> `report-drilldown.json`.
