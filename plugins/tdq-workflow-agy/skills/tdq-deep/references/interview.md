# 2-Tier Structured Interview & Gate Boundaries

> Goal: resolve every outcome-changing ambiguity before Spec or Plan drafting without guesses.

## 1. Tier 1 — Conditional Scope Round

Run Tier 1 before Tier 2 on both `full` and `quick` lanes whenever **at least one** of the 4 triggers holds:

1. The prompt names an entire system or multi-part feature instead of one file or behavior.
2. Sweeping the 9 ISO/IEC 25010 dimensions (`functionality`, `performance`, `compatibility`, `UX`, `reliability`, `security`, `maintainability`, `flexibility`, `safety`) uncovers `>= 2` unmentioned relevant areas.
3. The prompt uses unquantified scale or quality adjectives (`fast`, `safe`, `many users`, `professional`).
4. The change touches user data, billing/money, auth/permissions, or a public API contract.

### How to Execute Tier 1

- **Scope & Opinionated B3 Pitch:** Infer context from repo (`Cargo.toml`, `package.json`, `docs/kien-truc.md`) and memory (`Prompt > kien-truc > Spec > project-memory > user-profile`) in 1 confirmation line. Run silent `B3` ([product-discovery.md](product-discovery.md)) + active persona probes ([expert-personas.md](expert-personas.md)), pitching **3–5 concrete Bucket 2 MVP additions** with `[Impact|Effort|Risk]` defaults first in `ask_question` plus a "core flow only" exit choice.
- **Numeric context (abstract labels BANNED):** Never ask whether the user wants "minimal, just enough, or fully professional". Ask ONLY unresolved concrete context questions from 5 groups:

| Group | Concrete question focus | Example numeric/milestone options |
|---|---|---|
| Environment | Deployment target & runtime | Local CLI · single-node VPS · multi-node cluster |
| Concurrency & volume | Peak CCU, RPS, record count | `< 100` · `100–10,000` · `> 10,000` |
| Lifecycle stage | Prototype vs live product | R&D prototype · internal beta · live users |
| Maintenance horizon | Lifespan & maintainers | One-off · single owner · multi-dev team |
| Platform limits | OS, browser, engine, runtime | Single OS · cross-platform Win/Linux/macOS |

- **Infer investment level:** Derive `core`, `medium`, or `full` from those answers (money, user data, or public API always forces `full` security DoD). State 1 inference line (`Tôi hiểu là: <mức đầu tư> vì <bối cảnh>` <!-- i18n-allow -->) so the user can correct it immediately.
- **If skipped (0 triggers met):** Record 1 explicit line in Brief `### Phạm vi đã chốt` <!-- i18n-allow --> or quick `## Phạm vi` <!-- i18n-allow -->:
  `Vòng scope: BỎ — <reason explaining how code determines all aspects>` <!-- i18n-allow -->.
- **If executed:** Record the 4 settled scope lines (`Mặt CHỌN`, `Mặt LOẠI`, `Bối cảnh`, `Mức đầu tư suy ra` <!-- i18n-allow -->) and **summarize `Mặt LOẠI` in Spec `§1` (`NGOÀI phạm vi` <!-- i18n-allow -->) in natural jargon-free prose (`R18`), moving technical paths/flags into Zone 2 (`§3`)**.

## 2. Tier 2 — 7-Axis Detail Round

Ask ONLY inside the dimensions picked in Tier 1 (unless Tier 1 was skipped). Never expand into dimensions the user excluded.

Walk the **7 axes** and ask only questions whose answers change the resulting behavior or deliverable:

1. **Scope:** Exact in-scope boundaries and explicit exclusions.
2. **Output:** Target file, screen, API, CLI command, and measurable Done criteria.
3. **Data:** Sources, volume, schema/format, and sensitive/PII boundaries.
4. **Errors & edges:** Failure modes, fallbacks, retry limits, and caller-visible error shape.
5. **Performance & scale:** Latency, throughput, memory, or size ceiling.
6. **Compatibility:** Language versions, OS parity, backward compatibility, and existing contracts.
7. **Operations:** Runtime host, `TDQ_LOG` diagnostics, monitoring, and maintenance ownership.

**Never ask:** Anything answered by reading the codebase, already settled in Brief `## Nguyên văn` <!-- i18n-allow -->, or purely cosmetic preference.

## 3. Karpathy Push-Back & Zero-Guessing Loop

- **Karpathy Push-back:** State technical assumptions upfront. Propose the leanest safe default Option A for over-engineered requests, without stripping `B3` Bucket 2 lifecycle or safety slices.
- **Zero-Guessing Loop:** Repeat 1 or more `ask_question` rounds until **0 outcome-changing questions remain**. Never fill a missing product decision with an assumption. Record every round in Brief `## Hỏi đáp` <!-- i18n-allow --> with timestamp and verbatim user choice.
- **Exit Gate (`analyze -> spec`):** Confirm final scope, required installs/dependencies, and `muc_qc` (`ultra` auto-set for `security`/money/PII and triggers `tdq-reviewer` `PRE-SPEC-UX-AUDIT` before Spec approval on `L3`), then `tdq state set phase=spec`.
- **Back-edge from `spec` or `plan`:** If drafting Spec `§7` (`Câu hỏi còn mở` <!-- i18n-allow -->) or Plan `Chạm:`/`Cần:` <!-- i18n-allow --> uncovers a new product ambiguity, stop drafting, disambiguate via `ask_question`, update Brief `## Hỏi đáp` <!-- i18n-allow -->, and empty Spec `§7` before presenting.

### Opt-In Antigravity Swarm Trigger

- **Config check:** Inspect `tdq config show --json` (`swarm.ask_on_open` default `true`, `swarm.ask_lanes` `["full"]` — no Swarm prompt on `quick`).
- **Trigger condition:** Ask during the first `ask_question` clarifying interview on `full` (`analyze`) only. ZERO trigger on Fast Path (`<= 2` files / `<= 30` LOC) or `quick`, and skip the duplicate prompt if `/swarm` was already invoked or a Swarm session is already active.
- **Concrete `ask_question` options:**
  - **Option A `(Recommended for multi-module/complex builds)`:** Enable Antigravity Swarm end-to-end (`analyze -> implement -> qc -> report`), following `references/swarm-orchestration.md` with `swarm.role_models` and recording `implement_mode = "subagent"` at the Plan gate.
  - **Option B:** Standard TDQ workflow without `swarm` tools (NEVER call any `swarm` action unprompted).
- **Record response:** Log the verbatim user choice in Brief `## Hỏi đáp` <!-- i18n-allow -->.

## 4. Single-Round Collapse & `muc_qc` User Selection

On `full`, prefer collapsing **Tier-1 scope + `muc_qc` (`lite|full|ultra`) + Swarm opt-in** into a single `ask_question` round when ambiguities are bounded (run extra Tier-2 rounds only if open questions remain). On `quick`, include `muc_qc` options inside the single plain-chat invitation (never call `ask_question` for that gate).

| Option | Level | What runs in `phase=qc` |
|---|---|---|
| **A (Recommended)** | `full` | DoD + full unit/regression suite + changed-flow `smoke-e2e` (`< 60s`), no live runtime test |
| **B** | `lite` | DoD + touched-zone (`vung-cham`) unit tests only |
| **C** | `ultra` | `full` + live runtime checks (`<= 120s` cap) + independent `tdq-qc-tester` + `tdq-reviewer` |

- **Never offer `off`:** `off` is a valid state key, never a suggested option. Only set `muc_qc=off` if the user requests it unprompted.
- **Default & persistence:** Unspecified selection defaults to `full`. Write immediately: `tdq state set muc_qc=<lite|full|ultra>`.

## 5. `ask_question` vs Plain Chat Gates & State Transitions

Keep tool boundaries strict across the lifecycle:

- **Use `ask_question`** ONLY to clarify scope, interview on the 7 axes, disambiguate `quick` unknowns during `quick_analyze`, or select `muc_qc` before Spec drafting (recommended Option A first).
- **Use Plain Chat Turn ONLY (never call `ask_question`)** at the **4 approval gates** (`quick`, `spec`, `plan`, `commit`). Present a natural Zone-1 Before->After summary, Mermaid diagram, clickable `file:///` links, and live `tdq doc url` HTTP links side by side, then STOP.
- **Never call `ask_question` mid-execution (`implement`, `qc`)** unless a valid `tdq state pause --loai <kind>` blocker applies; Rust `PreToolUse` emits `[TDQ:ASK]` soft reminders on stray mid-build questions.

### Hidden `phase="mode"` & Hook-Enforced Transitions

- **Hidden `phase="mode"` fallback:** `tdq state approve plan --by "<choice>"` settles `implement_mode` from `--mode`, existing state, or Plan `Mode thực thi:`. Only when all three omit a mode does state enter `phase="mode"`, where `edit_guard_v2` blocks every code edit. Run `tdq state modes --json`, present offerable modes (`chon_duoc: true`, listing `ly_do` for unavailable ones) grounded in `tdq bench simulate`, STOP, then record `tdq state approve plan --mode <main|subagent> --by "<choice>"` (never call `set phase=implement` while `implement_mode` is unset). <!-- i18n-allow -->
- **`tdq state escalate-to-build --by "<user words>" [--inline-fix]`:** Required by the Rust P1 Zero-Downgrade Lock before editing source outside `docs/` on `work_kind=investigate` or non-code `domain_id` (`escalate_on_code_edit: true`). On `full` lane without `--inline-fix`, it resets `phase=plan` so edits are planned properly.
- **`tdq state reset-breaker [--json]`:** Required by the Rust P0 Circuit Breaker after consecutive execution failures or budget `hard_stopped`, only after fixing the root failure or adjusting `docs/tdq/config.json`.

### RIGHT / WRONG Examples

- **RIGHT:** Ambiguous prompt "Build auth dashboard" -> enter `analyze`, call `ask_question` for Tier-1 scope + numeric scale + Tier-2 details + `muc_qc`, write Brief, draft Spec, then present Spec in plain chat and STOP.
- **WRONG:** Never call `ask_question` for `spec`, `plan`, `quick`, or `commit` gate sign-off; never ask "continue?" mid-`implement`; never skip ambiguity clarification on `quick`.
