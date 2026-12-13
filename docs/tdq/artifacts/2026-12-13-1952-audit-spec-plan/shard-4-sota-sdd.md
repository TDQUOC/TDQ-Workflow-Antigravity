# Shard 4 — SOTA Spec-Driven Development (SDD) Standards, External Benchmark & TDQ SDD 2.0 Blueprint

- **Date:** 2026-12-13
- **Role:** `sota-sdd-architect` (Read-Only External Standards Research & Architecture Design)
- **Target System:** `TDQ-Workflow-Antigravity v2.6.1` (`skills/tdq-spec/`, `skills/tdq-plan/`, `skills/tdq-deep/`, `hooks/rust/tdq-dispatch/`, `scripts/`)
- **Verification Legend:** `[Verified]` = directly observed in primary web sources or TDQ repository files read in this session; `[Inferred]` = architectural synthesis grounded in verified evidence; `[Disputed]` = conflicting industry claims across independent sources.

---

## Executive Summary (BLUF)

1. **Industry SDD Convergence & Empirical Reality (2025–2026):** Pure **Spec-First** AI workflows (GitHub Spec Kit, early AWS Kiro) fail empirically from **"waterfall in Markdown"**, severe **review fatigue** (Colin Eberhardt, Nov 2025: 2,577 lines of Markdown for 689 lines of code, 3.5 hours of review), **false sense of control** (Birgitta Böckeler, Oct 2025: agents silently ignore verbose Markdown instructions), and **spec rot** after implementation. Pure **Spec-as-Source** (early Tessl) proved premature and pivoted in 2026 toward evaluated skill packages and file-ownership bindings (`targets:`). The emerging 2026 SOTA is **Risk-Tiered, Living Spec-Anchored SDD** combining:
   - **ISO/IEC/IEEE 29148** atomic/verifiable/traceable requirements + **EARS** 5–6 temporal patterns,
   - **OpenSpec-style Living Delta Specs** (`specs/` living truth + `changes/` `ADDED/MODIFIED/REMOVED` -> `archive` merge),
   - **Executable Oracles / Property-Based Testing (PBT)** (AWS Kiro GA, Nov 2025 + Adzic SBE/BDD),
   - **Machine-Verified Completion Ledgers** (Anthropic `feature_list.json` `"passes": false`, Nov 2025), and
   - **Lightweight Living Architecture Decisions** (MADR / Oxide RFD / C4 zoom levels).
2. **Where TDQ v2.6.1 Already Leads the Industry `[Verified]`:** TDQ v2.6.1 **beats** GitHub Spec Kit, AWS Kiro, OpenSpec, and Cursor/Claude Plan Mode in five critical areas: (a) **O(1) deterministic Rust enforcement** (`hooks/rust/tdq-dispatch`, 3 events / 5 entries blocking premature code edits and UI bypasses), (b) **Two-Hat Product Discovery (`TDQ:CONSULT` vs `TDQ:GON`) + `R20` Archetype Isolation (`A1..A5`)** + `0ms` `L0` escape avoiding "sledgehammer" bloat, (c) **1-to-1 `§1c#M<k>` <-> Plan Traceability & Static Wave/Symbol-Arity Linting** (`tdq plan --check-all`), (d) **Dual-Layer Zone 1/Zone 2 Readability (`R16`/`R18`) + `Archify BA` C4-like visual previews**, and (e) an **incremental Master Architecture Registry** (`docs/kien-truc.md` + `docs/tdq/models/registry/`).
3. **Where TDQ v2.6.1 Falls Behind `[Verified]`:** (a) **No Living Behavioral Spec Layer** (TDQ's `docs/tdq/spec/*.md` are throwaway Spec-First documents; `lech_spec` only logs numeric `Q<n>` slips in `state.json`), (b) **Brief -> Spec -> Plan Triple Duplication & Token Ceiling Pressure** (`spec-template.md` = 3,201 tokens, `plan-template.md` = 3,056 tokens against a 3,500-token cap; Before/After, Scope, `B0`, and DoD are written 2–3x), (c) **Plan-Only Single-Pattern EARS & No Machine-Verified Oracle Ledger** (Spec `§1c`/`§6` lacks EARS `IF/WHILE/SHALL` invariants and PBT/GWT oracle typing; Plan `[x]` checkboxes have no execution receipt; `PreToolUse` does not check `Chạm:` file scope during `implement`), and (d) **Boilerplate Constitution Coupling** (`§4` and `Quy tắc thi hành` are copied into every Spec/Plan instead of inherited by ID).
4. **Target Architecture ("TDQ SDD 2.0"):** Upgrades TDQ to **Living Delta-Anchored SDD** in P0/P1/P2 while strictly preserving `AGENTS.md <= 2,500 B`, `hooks.json` (`3` events / `5` entries), `state.json` `schema_version = 6`, `<= 3,500` tokens/reference, and `vi`/`en` dual-layer readability.

---

## 1. Formal Requirements & Architecture Standards (Triangulated)

| Standard / Practice | Primary Sources & Dates | Core Mechanics & Attributes | Relevance to TDQ v2.6.1 `[Verified]` |
|---|---|---|---|
| **ISO/IEC/IEEE 29148:2018** | [ISO 29148:2018](https://www.iso.org/standard/72089.html) (Nov 2018); [IEEE/RE summaries](https://ieeexplore.ieee.org) (`Clause 5.2.5`, `5.2.6`) `[Verified]` | **9 individual requirement traits (`5.2.5`):** *Necessary, Appropriate, Unambiguous, Complete, Singular (atomic), Feasible, Verifiable, Correct, Conforming*. **Set traits (`5.2.6`):** *Complete, Consistent, Feasible, Comprehensible*. Requires **bidirectional traceability** (upward to stakeholder need, downward to design/code/test). | TDQ enforces downward `§1c -> Plan` (`doc_lint.py:3069-3099`), `R14` numeric verifiability (`doc_lint.py:1933-1940`), and `R19`/`R21` upward Brief checks (`doc_lint.py:3244-3284`). Gap: `§1c` rows often bundle multiple obligations (violating *Singular*) and lack bidirectional code/test diff trace back to `§1c`. |
| **EARS (Easy Approach to Requirements Syntax)** | Mavin, Wilkinson, Harwood & Novak, IEEE RE 2009 ([DOI 10.1109/RE.2009.9](https://doi.org/10.1109/RE.2009.9), [Semantic Scholar 34495464](https://api.semanticscholar.org/CorpusID:34495464)); `alistairmavin.com` `[Verified]` | Strict temporal clause order (`[Where feature] -> [While state] -> [When trigger] -> <system> SHALL <response>`) across **5 patterns + Complex**: **1. Ubiquitous** (`The <sys> shall...`), **2. Event-driven** (`When...`), **3. State-driven** (`While...`), **4. Optional feature** (`Where...`), **5. Unwanted behavior** (`If <error>, then...`), **6. Complex** (stacked order). | TDQ `plan-template.md:66` uses EARS **only in Plan tasks** and **only Event-driven** (`KHI <điều kiện>, HỆ THỐNG PHẢI <kết quả>`). Spec `§1c` and `§4` omit EARS altogether—missing *Unwanted (`If`)* and *State-driven (`While`)* invariants needed by `A2`/`A4`. |
| **ADR / MADR / Oxide RFD** | Michael Nygard ([Cognitect Blog](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions), Nov 15, 2011); [MADR](https://adr.github.io/madr/) v3.0 (late 2022) & v4.0 (late 2024); [Oxide RFD 1](https://rfd.shared.oxide.computer/rfd/0001) (Cantrill, Frazelle, Tuck) `[Verified]` | Docs-as-code architectural decisions stored in Git. **MADR** standardizes *Context, Decision Drivers, Considered Options, Decision Outcome, Consequences, Confirmation*. **Oxide RFD** enforces explicit lifecycle states (*Pre-discussion -> Discussion -> Published -> Committed -> Abandoned*) and *"timely over polished; transparency over hallway chats"*. | TDQ has `docs/kien-truc.md` `## Đã chốt` (`docs/kien-truc.md:38-53`) and `docs/tdq/knowledge/` (`candidate|reviewed|rejected|superseded`, `governance-addons.md:23-53`), plus `Spec §3` (`Cách tiếp cận & lý do`). Gap: `Spec §3` outcomes do not auto-promote to `## Đã chốt`, and Specs lack an explicit lifecycle state past `ĐÃ DUYỆT` (e.g., `MERGED`/`SUPERSEDED`). |
| **Specification by Example / BDD / Property Oracles** | Gojko Adzic, *Specification by Example* (Manning, 2011); AWS Kiro PBT ([kiro.dev/blog/does-your-code-match-your-spec](https://kiro.dev/blog/does-your-code-match-your-spec), Nov 17, 2025) `[Verified]` | Bridges business and engineering with concrete realistic examples (`Given-When-Then`) compiled into automated acceptance tests; **Property Oracles / Property-Based Testing (PBT)** verify universal invariants across hundreds/thousands of randomized inputs rather than single happy-path assertions. | TDQ Plan tasks require `Ca góc hiểm & Assert:` (`assert <thực_tế> == <kỳ_vọng>`, `plan-template.md:68`) and `Test:` (`R15`). Gap: Spec `§1c`/`§6` lacks structured `Example (GWT)` vs `Property (Invariant)` oracle typing, and `qc.md` does not scaffold PBT for `A2`/`A3`/`A4` invariants. |
| **C4 Model** | Simon Brown, [c4model.com](https://c4model.com) `[Verified]` | Hierarchical architectural zoom levels (**Context -> Containers -> Components -> Code**) separating structural boundaries (*where* things live) from dynamic workflows. | TDQ's `Archify BA` (`ba-preview` `L1–L2` `<= 6` nodes reusing `node_id`s into `report-drilldown` `L3–L4`, `archify-ba.md:7-95`) and `§2b Ranh giới module` implement a C4-aligned visual contract that surpasses pure-text SDD tools. |

---

## 2. 2025–2026 AI SDD Frameworks & Empirical Critiques (Triangulated)

### 2.1 SDD Taxonomy & Documented Failure Modes

| Source / Author | Publication Date & Exact URL | Core Taxonomy & Empirical Failure Evidence |
|---|---|---|
| **Birgitta Böckeler** (Thoughtworks / Martin Fowler) | Oct 15, 2025 — [martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html](https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html) `[Verified]` | Defines 3 SDD maturity levels: **Spec-First** (task-scoped throwaway), **Spec-Anchored** (retained & evolved with codebase), **Spec-as-Source** (spec is primary source; code regenerated). **Critiques:** Kiro turned a small bug fix into *4 user stories + 16 acceptance criteria* ("sledgehammer to crack a nut"); Spec Kit produced verbose repetitive Markdown (*"rather review code than all these markdown files"*); **false sense of control** when agents still ignore parts of their own specs or duplicate code. |
| **Thoughtworks Technology Radar (Vol. 33)** | Nov 5, 2025 — [thoughtworks.com/en-us/radar/techniques/spec-driven-development](https://www.thoughtworks.com/en-us/radar/techniques/spec-driven-development) `[Verified]` | Placed SDD in **Assess** ring. Explicitly warns against regressing into **"waterfall in Markdown"**, **Big Design Up Front (BDUF)**, and **big-bang releases** via heavy upfront phase gates. |
| **Colin Eberhardt** (CTO, Scott Logic) | Nov 26, 2025 — [blog.scottlogic.com/2025/11/26/spec-kit-spec-driven-development.html](https://blog.scottlogic.com/2025/11/26/spec-kit-spec-driven-development.html) `[Verified]` | Tested GitHub Spec Kit on a real feature increment: generated **2,577 lines of Markdown** (reaching **4,839 lines** across increments) for **689 lines of code** (~3.7:1 MD-to-code bloat). Required **~3.5 hours** of human Markdown review, yet an obvious bug still slipped through; concluded iterative prompting beat heavy SDD. |
| **Rachel Stephens & Al Harris** (RedMonk) + **Industry Critiques** | Jul 31, 2025 — [redmonk.com/rstephens/2025/07/31/vibe-coding-vs-spec-driven-development/](https://redmonk.com/rstephens/2025/07/31/vibe-coding-vs-spec-driven-development/) & [Al Harris on Kiro](https://redmonk.com/videos/al-harris-on-kiro-and-spec-driven-development/) + InfoQ/engineering analyses `[Verified]` | Documented **"markdown-as-theater"**, **"the third reconciliation problem"** (issue tracker vs stale `.md` spec vs actual code), and **agent over-engineering** (verbose specs driving higher cyclomatic complexity and unnecessary indirection). |

### 2.2 SOTA Tool & Harness Deep-Dive (2025–2026)

1. **GitHub Spec Kit (`github/spec-kit`)** — Announced Sep 2, 2025 ([github.blog/2025-09-02-spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/](https://github.blog/2025-09-02-spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/), Den Delimarsky & GitHub; [github.com/github/spec-kit](https://github.com/github/spec-kit)) `[Verified]`:
   - **Pipeline:** `/constitution` (`.specify/memory/constitution.md` persistent project rules) -> `/specify` (tech-neutral `spec.md` with `[NEEDS CLARIFICATION]` markers) -> `/clarify` -> `/plan` (architecture/contracts/data models) -> `/tasks` -> `/analyze` (cross-artifact consistency) -> `/implement` -> `/converge` (drift check).
   - **Takeaway for TDQ:** Separating project-wide **Constitution** from per-request **Spec** eliminates per-Spec boilerplate (`§4`/`§5` copy-paste). However, Spec Kit's weak deterministic enforcement and heavy greenfield prose cause the exact review-fatigue pathology Eberhardt measured.
2. **AWS Kiro (`kiro.dev`)** — Preview Jul 14, 2025; GA Nov 17, 2025 ([kiro.dev/blog/kiro-is-generally-available-build-with-your-team-in-the-ide-and-terminal](https://kiro.dev/blog/kiro-is-generally-available-build-with-your-team-in-the-ide-and-terminal); PBT post [kiro.dev/blog/does-your-code-match-your-spec](https://kiro.dev/blog/does-your-code-match-your-spec)) `[Verified]`:
   - **Pipeline:** `.kiro/specs/` (`requirements.md` in **EARS**, `bugfix.md` for bugs, `design.md` with architecture + **Correctness Properties**, `tasks.md` dependency waves) + `.kiro/steering/` (`product.md`, `tech.md`, `structure.md` with `always`/`fileMatch`/`manual`/`auto` scopes) + `.kiro/hooks/` (`PostFileSave`, `PreToolUse`, `PostToolUse`, `Stop`).
   - **Takeaway for TDQ:** **EARS at the Requirements/Spec layer** (not postponed to Plan) plus **GA Property-Based Testing (PBT)** translating specs into randomized invariant properties (`Hypothesis`, `fast-check`) are the strongest automated correctness upgrades in 2025–2026 SDD.
3. **OpenSpec (`Fission-AI/OpenSpec`)** — `v1.0.0` Jan 26, 2026 ([github.com/Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec); [openspec.dev](https://openspec.dev)) `[Verified]`:
   - **Pipeline:** Maintains **`openspec/specs/`** as the canonical living behavioral truth ("what IS") and isolates every new change under **`openspec/changes/<name>/`** (`proposal.md`, delta specs with **`ADDED / MODIFIED / REMOVED / RENAMED` Requirements** and **`#### Scenario:` Given-When-Then**, optional `design.md`, `tasks.md`). Closing via `/opsx:archive` validates scenarios, **merges deltas back into `specs/`** (cleaning evolutionary language into current-state truth), and moves the folder to `changes/archive/YYYY-MM-DD-<name>/`.
   - **Takeaway for TDQ:** OpenSpec cleanly bridges **Spec-First -> Spec-Anchored** for brownfield repos and prevents throwaway specs—the single biggest structural gap in TDQ v2.6.1.
4. **Tessl (`tessl.io`)** — Launched Sep 16, 2025 by Guy Podjarny ([tessl.io/blog/announcing-tessls-products-to-unlock-the-power-of-agents](https://tessl.io/blog/announcing-tessls-products-to-unlock-the-power-of-agents)) `[Verified]`:
   - **2025->2026 Pivot:** Started with **Spec-as-Source** ("compile specs to code") + Spec Registry; pivoted in 2026 to an **Agent Skills Registry & Evaluation Platform**, while `spec-as-source` OpenSpec extensions retained **`targets:` file-ownership metadata** and `[@test]` verification bindings to curb code-spec drift.
   - **Takeaway for TDQ:** Confirms Spec-as-Source is unviable today; winning systems anchor code via explicit `targets:` file ownership + `[@test]` bindings (which aligns with TDQ's `Ownership Map` + `Chạm:`).
5. **Anthropic Effective Harnesses for Long-Running Agents** — Justin Young, Nov 26, 2025 ([anthropic.com/engineering/effective-harnesses-for-long-running-agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)) `[Verified]`:
   - **Mechanics:** Initializer + Coding Agent bridging context windows via `app_spec.txt` -> structured **`feature_list.json`** (all items initialize `"passes": false`; JSON schema chosen so agents are less prone to corrupting/truncating requirements than Markdown checklists) + `init.sh` + `claude-progress.txt` + mandatory E2E verification before flipping `"passes": true`.
   - **Takeaway for TDQ:** TDQ's Plan/DoD `- [ ]` checkboxes are vulnerable to premature `[x]` ticking; a `.tdq-runtime/spec-ledger-<slug>.json` verification receipt closes that exact vulnerability.
6. **Cursor Plan Mode & Claude Code Plan Mode** — Cursor Oct 7, 2025 ([cursor.com/blog/plan-mode](https://cursor.com/blog/plan-mode)); Claude Code Docs ([code.claude.com/docs/en/common-workflows](https://code.claude.com/docs/en/common-workflows)) `[Verified]`:
   - **Mechanics:** Ephemeral read-only planning (`Shift+Tab` / `--permission-mode plan`), codebase survey, clarifying questions, editable Markdown plan before code writes. Good tactical context engineering, but lacks persistent Spec-Anchored memory, `§1c` safety invariants, or multi-wave symbol checks.

### 2.3 Contradiction Register Across SOTA Sources

| Tension | Competing SOTA Positions | Resolution for TDQ SDD 2.0 `[Inferred]` |
|---|---|---|
| **C1. Spec-as-Source vs Markdown Skepticism** | Tessl 2025 thesis (regenerate code from specs) vs Eberhardt/Böckeler/Tessl 2026 pivot (prose specs bloat 3.7x, agents ignore prose, bugs still leak) | Adopt **Spec-Anchored** for *compact behavioral invariants* (`docs/tdq/specs/`) + **ephemeral/tactical Plans**; never attempt full Spec-as-Source code regeneration. |
| **C2. Upfront Rigor vs Sledgehammer Bloat** | Kiro/Spec Kit (full multi-doc workflow for small tasks) vs Thoughtworks Radar / Scott Logic (waterfall relapse, 3.5h review fatigue) | Retain TDQ's **4-Tier Risk Router (`L0` `0ms` -> `L1` compact delta -> `L2/L3` full Spec)** (`AGENTS.md:6-9`) while shrinking `Brief/Spec/Plan` duplication. |
| **C3. Human Readability vs Machine Verification** | OpenSpec/Spec Kit pure Markdown (human-friendly, weak gating) vs Anthropic `feature_list.json` (machine-robust, dry JSON for humans) | **Dual-Surface Pairing:** Keep human Zone 1 (`R16/R18` + `Archify BA`) + compact Zone 2 Markdown, backed by a machine-verified `.tdq-runtime/spec-ledger-<slug>.json` receipt. |
| **C4. Living Spec Sync vs Maintenance Tax** | OpenSpec `archive` merge keeps truth fresh vs InfoQ/RedMonk warning that syncing prose docs on every commit creates a "third reconciliation tax" | Scope `docs/tdq/specs/<cap>.md` strictly to **externally observable EARS contracts & invariants** (never internal implementation details, which `tdq archify sync-master` already tracks via AST/Registry). |

---

## 3. Comparative Benchmark: TDQ v2.6.1 vs SOTA SDD Frameworks

| Dimension | GitHub Spec Kit | AWS Kiro (GA) | OpenSpec (Fission-AI) | Cursor / Claude Plan Mode | TDQ v2.6.1 (`Verified`) | TDQ Verdict & Root Evidence |
|---|---|---|---|---|---|---|
| **Runtime Enforcement** | Prompt / slash commands | IDE hooks + steering | CLI validate + prompt | Read-only Plan mode | **O(1) Rust `tdq-dispatch`** (`3` events, `5` entries; `PreToolUse` edit/shell/MCP, `hooks.json:1-52`, `pre_tool_use.rs:3331-3399`) | **TDQ LEADS** — hard blocks code edits pre-approval, hard-denies `ask_question` UI, locks `spec_sha256`/`plan_sha256` (`tdq_state.py:2992`). |
| **Requirement Discovery & Sizing** | `/specify` + `/clarify` (`[NEEDS CLARIFICATION]`) | `requirements.md` (rigid even on small bugs) | Light `proposal.md` | Quick inline clarifying Qs | **Two-Hat `CONSULT->GON` + `L0..L3` + `R20` (`A1..A5`)** + `R21` (`product-discovery.md:7-55`, `doc_lint.py:2759-3241`) | **TDQ LEADS** — `L0` (`<=2` files/`<=30` LOC) avoids waterfall; `A1..A5` prevents forcing CRUDL onto `A2`/`A3`/`A4`. |
| **Spec Lifecycle (First vs Anchored)** | Spec-First (per-feature folders) | Spec-First (`.kiro/specs/<feat>/`) | **Spec-Anchored** (`specs/` + `changes/` delta -> `archive` merge) | Ephemeral session plan | **Hybrid Split:** Code architecture is *Living* (`kien-truc.md` + `models/registry/`), but behavioral Specs (`docs/tdq/spec/*.md`) are **Spec-First**; `lech_spec` only logs numeric `Q<n>` (`tdq_state.py:3881-3956`) | **TDQ LAGS OpenSpec** — behavioral Specs rot after `report`; no `ADDED/MODIFIED/REMOVED` delta merge or behavioral deviation sync. |
| **Formal Requirement Syntax (EARS / ISO 29148)** | Prose user stories + AC | **EARS** in `requirements.md` | `ADDED/MODIFIED` + `Scenario:` GWT | Unstructured Markdown | **Partial:** EARS (`KHI..HỆ THỐNG PHẢI`) exists **only** inside Plan tasks (`plan-template.md:66`); Spec `§1c` uses loose prose | **TDQ LAGS Kiro & OpenSpec** — misses Mavin's `IF (Unwanted)` & `WHILE (State)` invariants at Spec `§1c`/`§4` gate. |
| **Executable Oracles & PBT** | Checklist tasks | **GA PBT Correctness Properties** in `design.md` | GWT `Scenario:` validation | Manual / ad-hoc tests | **Good Plan `Test:` (`R15`) + `R14` Baselines**, weak Spec oracles & Plan `[x]` checkboxes without execution receipt (`plan-template.md:59,68`, `doc_lint.py:1259,1933`) | **TDQ LAGS Kiro PBT & Anthropic `feature_list.json`** — no `Example vs Property` oracle typing or mandatory exit-0 verification ledger per `M<k>`. |
| **Constitution & ADR Separation** | **`.specify/memory/constitution.md`** | **`.kiro/steering/`** (`always`/`fileMatch`) | `config.yaml` context | Project rules (`CLAUDE.md`) | Partial: `kien-truc.md` + `AGENTS.md` + `tdq memory`, **but Spec `§4` & Plan `Quy tắc thi hành` copy boilerplate** (`spec-template.md:103-106`, `plan-template.md:40-44`) | **TDQ LAGS Spec Kit / Kiro** — boilerplate copied per doc; `Spec §3` choices not auto-promoted to `## Đã chốt` ADRs. |
| **Review Fatigue & Anti-Bloat** | Poor (2.5k–4.8kL MD) | Poor on small bugs | Good (delta-only diffs) | Good (concise file plan) | **Mixed:** `Zone 1` `R16/R18` + `Archify BA` (`<=6` nodes) are SOTA UX (`spec-template.md:3`, `archify-ba.md:7`), **but `Brief -> Spec -> Plan` duplicates Before/After, Scope, `B0`, Contracts, DoD 2–3x** (`spec-template.md` 3,201t / `plan-template.md` 3,056t) | **MIXED** — Best human UX layer (`Zone 1` + `Archify BA`), high Zone 2 cross-doc duplication near the `3,500`-token cap (`token_budget.py:44`). |
| **Execution Scope & Trace Enforcement** | Manual | Wave tasks + hooks | Manual | Plan checklist | **Strong Pre-Exec / Weak In-Exec:** `--check-all` checks `§1c<->Plan`, DAG, `CONTRACT-DELTA`, arity (`tdq_plan_scaffold.py:1670-1783`), **but `PreToolUse` ignores `Chạm:` during `implement`** (`pre_tool_use.rs:3355-3399`) | **TDQ LEADS pre-exec, LAGS in-exec** — `Chạm:`/`§2b` not checked against `edit_file` or final `git diff`. |

---

## 4. Target Architecture: **TDQ SDD 2.0 ("Living Delta-Anchored SDD")**

### 4.1 Hard Architectural Constraints Respected `[Verified]`
- `plugins/tdq-workflow-agy/rules/AGENTS.md <= 2,500 B` and total always-on prompt budget `<= 5,000 B` (`tests/test_agy_v2_budget.py:47-68`).
- `plugins/tdq-workflow-agy/hooks.json` strictly `<= 5` entries over exact 3 events `{"SessionStart", "PreToolUse", "Stop"}` (`tests/test_agy_v2_budget.py:80-87`).
- `docs/tdq/state.json` preserves **`schema_version = 6`** (`scripts/tdq_state.py:346`) and existing `VALID_PHASES` (new telemetry/receipts live in `.tdq-runtime/` or additive optional JSON fields).
- Every skill reference file in `skills/**/references/*.md` stays **`<= 3,500` tokens** (`scripts/token_budget.py:44`, `docs/tdq/token-budget.json`).
- **Dual-layer `vi`/`en` readability:** Zone 1 natural `doc_lang` (`R16`/`R18`) + Zone 2 English/technical contracts + `scripts/i18n_check.py`.

### 4.2 4-Layer TDQ SDD 2.0 Blueprint

```text
[Layer 1: Persistent Project Anchor]
  docs/kien-truc.md (Constitution K-1..Kn + Luật gọi + Hub + Đã chốt ADRs)
  docs/tdq/models/registry/ (Structural AST/C4 Registry — existing Archify)
  docs/tdq/specs/<capability>.md (NEW Living Behavioral Specs: EARS + GWT/Property Oracles)
         ▲                                                │
         │ (P2: tdq spec sync / archive merge)            │ (Read / Reference by ID; 0 copy-paste)
         │                                                ▼
[Layer 2: Per-Request Compact Delta]
  Brief (Discovery Receipt: Nguyên văn + B3 Mirror + Hỏi đáp + Giả định & Bẫy)
     └─► Spec (Zone 1 Plain + Archify BA | Zone 2 Delta [ADDED/MODIFIED/REMOVED] + §1c EARS/Oracle + §3 MADR-lite)
            └─► Plan (Tactical DAG: Ownership Map + Chạm: + Cần: + Test: + Req: §1c#M<k> — zero prose dupe)
                   │
                   ▼ (Generated by `tdq plan --check-all` / `approve plan`)
[Layer 3: Machine-Verified Sidecar]
  .tdq-runtime/spec-ledger-<slug>.json (M<k> & Q<n> -> allowed_files, test_cmd, exit_0_sha256: null)
         │
         ▼ (Checked in existing PreToolUse --edit-guard & `tdq state set phase=report`)
[Layer 4: Closed-Loop QC & Drift Reconciliation]
  `PreToolUse` Chạm: scope check + `tdq_qc` PBT/Example receipts + `lech add --kind <metric|scope|behavior>`
```

### 4.3 Concrete P0 / P1 / P2 Roadmap

| Tier & ID | Concrete Change & Target Files | Gap Solved | Expected Impact & Measurable KPI |
|---|---|---|---|
| **P0-1** `[Inferred]` | **Cross-Doc Deduplication & Constitution Inheritance:** Strip copied `§4` defaults and `Quy tắc thi hành` boilerplate from `spec-template.md` (`103-106`) and `plan-template.md` (`40-44`) into `docs/kien-truc.md` Constitution IDs (`K-1..Kn`); replace duplicate `Plan ## Thiết kế Trước vs Sau` (`45-48`) with a 1-line link to `Spec §2c` / `preview.html`; drop `Brief ### Năng lực dùng được` `NỀN/KHÔNG` bulk copy where already in Brief (`Spec §3b` keeps `DÙNG` + summary pointer). | Review fatigue & `3,500`-token ceiling (`spec-template.md` `3,201t`, `plan-template.md` `3,056t`) | Reduce Spec+Plan template footprint by **~20–30%** (`<= 2,500t` each); zero loss of `R16`/`R18`/`R20` signal. |
| **P0-2** `[Inferred]` | **Spec-Level 5-Pattern EARS + Oracle Matrix & MADR-lite `§3`:** Upgrade `spec-template.md` `§1c` & `§6` so each `M<k>` carries `EARS` (`Ubiquitous / When / While / If-Unwanted / Where`) + `Oracle` (`Example-GWT / Property / Metric`), and `§3` uses MADR-lite (`Drivers -> Options -> Outcome -> Consequences`) + `Delta:` tag (`NEW` vs `MODIFIES <capability>`). Align `tdq-spec/SKILL.md` and `tdq-plan/SKILL.md` (`quick` uses unified Delta Spec-Lite). | Plan-only single-pattern EARS; weak Spec contracts; `quick` vs `full` cliff | `100%` of `A2`/`A4` Specs declare explicit `IF-Unwanted` & `WHILE-State` invariants before `approve spec`. |
| **P1-1** `[Inferred]` | **Machine-Verified Spec Ledger (`.tdq-runtime/spec-ledger-<slug>.json`):** Have `tdq plan --check-all` (`plan_cmd.rs` / `tdq_plan_scaffold.py`) emit a sidecar JSON ledger (Anthropic `feature_list.json` pattern, preserving `schema_version=6`) mapping each `§1c#M<k>` and `§6#Q<n>` to `owner_task`, `allowed_files`, `test_cmd`, and `receipt: null`. Require `receipt.exit == 0` (written by `tdq test` / `tdq_qc`) before `tdq state set phase=report` (`state_cmd.rs` / `tdq_state.py`). | `[x]` checkbox theater without execution proof (`QC-F5`) | `0` unverified `[x]` `M<k>`/`Q<n>` items reaching `phase=report`; `0` schema bumps. |
| **P1-2** `[Inferred]` | **O(1) `Chạm:` Scope Guard & Git-Diff Check (`PreToolUse` + `qc`):** Inside existing `PreToolUse --edit-guard` (`pre_tool_use.rs:handle_edit_guard_v2`, 0 new hook entries), load `.tdq-runtime/spec-ledger-<slug>.json` during `phase=implement` and warn/gate product file edits outside declared `Chạm:`/`§2b`/`tests/` unless `lech add --kind scope` is logged. Cross-check `git diff --name-only` at `qc`. | `PreToolUse` ignores `Chạm:` during `implement` (`pre_tool_use.rs:3355-3399`) | Catch `100%` of undeclared product-file drift during `implement` at `< 2ms` Rust overhead. |
| **P1-3** `[Inferred]` | **EARS Unwanted/State Lint & Unified `lech_spec` Behavioral Kinds:** Extend `R20-6` (`doc_lint.py:2797-2818`, `doc_lint_cmd.rs`) to require `>= 1` `IF/NẾU` (Unwanted) or `WHILE/KHI ĐANG` (State-driven) invariant on `A2`/`A4` Specs; extend `tdq state lech add` (`tdq_state.py:3910`, `state_cmd.rs`) with optional `--kind <metric|scope|behavior>` & `--target <M<k>|Q<n>>` (backward-compatible inside `lech_spec[]`). | Spec-First drift on mid-implement pivots; missing failure specs | Zero silent behavioral drift between `Spec` and final `Report`. |
| **P2-1** `[Inferred]` | **Living Behavioral Specs (`docs/tdq/specs/<capability>.md`) + `tdq spec sync`:** Mirroring `tdq archify sync-master` and OpenSpec `archive`, add `tdq spec sync --from <spec>` at `tdq finish --phase report`: merges `ADDED/MODIFIED/REMOVED` `§1c` EARS+Oracle deltas into `docs/tdq/specs/<capability>.md`, promotes `§3` MADR outcome to `docs/kien-truc.md ## Đã chốt` (`candidate`), and marks the request Spec `MERGED` (`docs/tdq/spec/<slug>.md`). | Throwaway Spec-First docs (`Böckeler` Spec-Anchored gap) | Persistent behavioral truth across requests (`Spec-Anchored` maturity) with zero manual re-specifying. |
| **P2-2** `[Inferred]` | **PBT Oracle Scaffolding (`A2`/`A3`/`A4`) & Review-ROI Telemetry:** When `§1c` tags `Oracle: Property`, `tdq_plan_scaffold.py` scaffolds Hypothesis / `proptest` / `fast-check` property test stubs (`>= 100` runs in `qc.md`). Record `spec_lines`, `plan_lines`, `changed_code_lines`, and `md_to_code_ratio` in `timing.jsonl` / `tdq bench` to flag Eberhardt-style bloat (`> 2.5x` alert). | Lack of PBT spec verification (`Kiro GA`); blind Spec-to-Code ROI | Automated randomized invariant testing on `A2`/`A3`/`A4` + continuous anti-bloat telemetry. |

---

## 5. Primary Sources Cited (Exact URLs & Dates)

1. ISO/IEC/IEEE 29148:2018 (Nov 2018) — `https://www.iso.org/standard/72089.html`
2. Alistair Mavin et al., *Easy Approach to Requirements Syntax (EARS)*, IEEE RE 2009 — `https://doi.org/10.1109/RE.2009.9` · `https://api.semanticscholar.org/CorpusID:34495464`
3. Michael Nygard, *Documenting Architecture Decisions* (Nov 15, 2011) — `https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions`
4. MADR (Markdown Architectural Decision Records, v3.0 2022 / v4.0 2024) — `https://adr.github.io/madr/`
5. Oxide Computer Company, *RFD 1: Requests for Discussion* — `https://rfd.shared.oxide.computer/rfd/0001`
6. Gojko Adzic, *Specification by Example* (Manning, 2011) & Simon Brown, *The C4 Model* — `https://c4model.com`
7. Birgitta Böckeler, *Understanding Spec-Driven-Development: Kiro, spec-kit, and Tessl* (Oct 15, 2025) — `https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html`
8. Thoughtworks Technology Radar Vol. 33, *Spec-driven development* (Nov 5, 2025) — `https://www.thoughtworks.com/en-us/radar/techniques/spec-driven-development`
9. Colin Eberhardt (Scott Logic), *Putting Spec Kit Through Its Paces: Radical Idea or Reinvented Waterfall?* (Nov 26, 2025) — `https://blog.scottlogic.com/2025/11/26/spec-kit-spec-driven-development.html`
10. Rachel Stephens (RedMonk), *Vibe Coding vs. Spec-Driven Development* (Jul 31, 2025) — `https://redmonk.com/rstephens/2025/07/31/vibe-coding-vs-spec-driven-development/` & Al Harris video (`https://redmonk.com/videos/al-harris-on-kiro-and-spec-driven-development/`)
11. GitHub Blog (Den Delimarsky), *Spec-driven development with AI* (Sep 2, 2025) — `https://github.blog/2025-09-02-spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/` & `https://github.com/github/spec-kit`
12. AWS Kiro GA & Property-Based Testing (Nov 17, 2025) — `https://kiro.dev/blog/kiro-is-generally-available-build-with-your-team-in-the-ide-and-terminal` & `https://kiro.dev/blog/does-your-code-match-your-spec`
13. Fission-AI OpenSpec (v1.0.0 Jan 26, 2026) — `https://github.com/Fission-AI/OpenSpec` & `https://openspec.dev`
14. Guy Podjarny (Tessl), *Announcing Tessl's Products to Unlock the Power of Agents* (Sep 16, 2025) — `https://tessl.io/blog/announcing-tessls-products-to-unlock-the-power-of-agents`
15. Justin Young (Anthropic), *Effective harnesses for long-running agents* (Nov 26, 2025) — `https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents`
16. Cursor, *Introducing Plan Mode* (Oct 7, 2025) — `https://cursor.com/blog/plan-mode` & Claude Code Plan Mode — `https://code.claude.com/docs/en/common-workflows`
