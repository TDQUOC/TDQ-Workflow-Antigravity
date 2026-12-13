# Plain-Chat Interview 2.0 & Gate Boundaries

> Goal: resolve every outcome-changing ambiguity in plain chat with high visual clarity, zero meta noise, and deterministic gate verification before Spec or Plan drafting.

## 1. Plain-Chat Everywhere Contract (`ask_question` UI Disabled)

- **Hard-Disabled UI (`interview.disable_ask_question_ui = true`):** Rust `PreToolUse` denies `ask_question` globally across all workspaces and phases (overridable only via project `docs/tdq/config.json` or `TDQ_DISABLE_ASK_QUESTION_UI=0`).
- **One Unified Channel:** Conduct every discovery round, back-edge disambiguation (`spec §7`, `plan` unknowns), `/tdq-setup` consent prompt, pause blocker, and approval gate (`quick`, `spec`, `plan`, `commit`) directly in **Plain Chat** and STOP for the user's reply.

## 2. Three Sub-Stages Inside `phase=analyze`

Keep `phase = "analyze"` in `docs/tdq/state.json` (preserving schema v6) while executing three distinct rhythms:

1. **`analyze:recon` (Silent Codebase-First Grounding):**
   - Run `B0` (`tdq skill --match`), `B1` (`LSP -> Grep -> Graphify`), `tdq domains route` (which writes `<= 3` `diagnostic_probes` into `.tdq-runtime/domain-probes.json`), and `B3` inception ([product-discovery.md](product-discovery.md)).
   - Never ask the user facts readable from code, tests, configs, or git history; summarize repo-verified facts in 1 confirmation line.
2. **`analyze:discovery` (Pure Substantive Plain-Chat Rounds · 0% Meta):**
   - Exclude `muc_qc`, Swarm opt-in, and workflow config from discovery rounds (`swarm.ask_on_open` defaults to `false`; invoke Swarm only when the user explicitly requests `/swarm`).
   - Walk open decision branches by Information Gain (EVPI filter: ask ONLY questions whose answer changes Spec `§1c`, architecture `§3`, error handling `§4`, or DoD `§6`).
   - Incorporate the active domain's `diagnostic_probes` and B3 Bucket 2 / Pre-mortem traps directly into discovery questions. Never lock out security, failure-mode, or Day-2 ops probes just because the initial prompt was narrow.
3. **`analyze:settle` (Smart `muc_qc` & Brief `R21` Gate):**
   - Auto-derive `muc_qc` from risk: `A2`/`A4`/security/PII/core engine -> `ultra`, `L2 build` -> `full`, `L1 quick` -> `lite|full` (never suggest `off`). Print 1 overrideable line and run `tdq state set muc_qc=<level>`.
   - Record all settled decisions, verbatim user answers, and `### Giả định & Bẫy` <!-- i18n-allow --> in `docs/tdq/brief/<slug>.md`, then run `tdq state set brief_file=docs/tdq/brief/<slug>.md`.

## 3. Adaptive Depth Budget & Anti-Over-Interviewing

Replace the old hard `1-2 round` cap with risk-adaptive budgets:

| Depth Tier | Trigger | Round & Question Budget | Escalation / Exit |
|---|---|---|---|
| **L0 Fast Path** | `<= 2` files / `<= 30` LOC / `0` choices / `0` exclusions | `0` rounds | Direct execution |
| **L1 Express (`quick`)** | Bounded change with clear core behavior | Up to `1` round (`1–3` Delta/Trap probes) | Upgrade to `full` if `>= 2` open uncertainty branches |
| **L2 Standard (`full`)** | Multi-module `A1`/`A3` feature or refactor | `1–3` rounds (`<= 4` Qs/round, soft cap `<= 10`) | Stop immediately when `open_branches == 0` |
| **L3 High-Risk (`full`)** | `A2` realtime, `A4` auth/billing/PII, security, core harness | `2–4` rounds (`<= 4` Qs/round, soft cap `<= 14`) | Escape valve `chốt mặc định` from Round 2+ <!-- i18n-allow --> |

## 4. Visual Chat Card Standard (`1B + 2B`)

Every discovery round in plain chat MUST pair an **Interactive Inline Question Card Widget** (`<agent-embed>`) with **Compact Visual Markdown Cards** below it (so the round stays readable on any surface):

1. **Distinct Discovery Header (Never Confused With Approval Gates):**
   - Open with `### Phỏng vấn khám phá — Vòng <k> (chưa khóa Spec)` <!-- i18n-allow --> (English: `### Discovery Interview — Round <k> (Spec not locked)`).
   - Follow with a 3–5 line **B3 Mirror** (1 line repo facts + core ask + top 2 Pre-mortem risks; from Round 2 onward replace with 2–3 lines locked from the previous round).
2. **Interactive Inline `<agent-embed>` Widget (`generative_ui` contract):**
   - Save `<brain>/<conv-id>/interview-r<k>-widget.html` via native `write_file` (`UserFacing: true`, `RequestFeedback: false`) and embed via `<agent-embed src="file:///..."></agent-embed>`.
   - Constraints: keep height `<= 450px` (tabbed per question, zero nested scroll boxes) with `<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">` and zero `:root` fallbacks. Enforce WCAG 2.2 AA (`360px` wrap with `min-w-0`, `>= 44px` mobile tap targets, `>= 4.5:1` semantic contrast). Support clickable options with an explicit `Đề xuất` / `Recommended` pill (`recommended: true`), a compact 2-line recommendation callout (`rationale` + `switchIf`), an optional note input, a 1-click Copy button, and a selectable copy-box fallback. <!-- i18n-allow -->
3. **Compact Visual Markdown Cards (`2B` Option Density — Zero Walls of Prose):**
   - Mix 3 question types across max `3–4` questions per round:
     - **Contrastive Trade-off (`A / B` + Grounded Recommendation):** Compact 3-column or structured card comparing options. Each option has **1 concise line Pro (`Được`) + 1 concise line Risk (`Vỡ nếu`) + 1 short concrete Example (`Ví dụ`, `<= 15` words/line)** <!-- i18n-allow -->.
       - **Grounded Recommendation (Anti-Blind-Bias):** On technical, architectural, or safety trade-offs where one option is clearly stronger, mark it with **`Đề xuất`** (English: `Recommended`). Always place a 2-line **`Góc nhìn đề xuất`** block right below: **`Vì sao đề xuất [X]:`** (1 line tied to project risk or maintainability) and **`Chỉ chọn [Y] nếu:`** (1 override condition). NEVER attach a bare `(Recommended)` badge without both lines. <!-- i18n-allow -->
       - **Neutral Preference Fallback:** Only on pure taste or equal-business-priority choices with no technical winner, leave options neutral AND add 1 line **`Mặc định an toàn nếu bạn chưa chắc:`** picking the lowest-risk or most reversible option with a 1-phrase reason. <!-- i18n-allow -->
     - **Assumption Challenge (`Giả định`):** State the highest-risk assumption upfront in a blockquote callout for instant confirm/reject. <!-- i18n-allow -->
     - **Open Pre-mortem Probe (`Kịch bản hỏng`):** Ask directly what must happen on failure/edge cases without inventing fake multiple-choice options. <!-- i18n-allow -->
4. **Quick-Reply Footer & High-Risk Echo Lock:**
   - Invite shorthand replies (`1A 2B 3...`) or free-form pushback; from Round 2+ include an explicit escape option (`chốt mặc định` <!-- i18n-allow -->).
   - **High-Risk Echo Lock:** When the user replies briefly (e.g., *"pick the safest option"*), immediately lock the safest default and record the explicit trade-off risk in Brief `### Giả định & Bẫy` <!-- i18n-allow --> instead of blocking for another round.

## 5. 7-Axis Checklist & Numeric Context (No Abstract Labels)

Use the 9 ISO/IEC 25010 dimensions and 7 technical axes (`Scope`, `Output`, `Data`, `Errors & edges`, `Performance & scale`, `Compatibility`, `Operations`) as a discovery radar — ask ONLY unresolved concrete numeric/milestone questions (environment, peak CCU/RPS, lifecycle stage, maintenance horizon, platform limits). Never ask abstract labels like *"minimal vs professional"*.

## 6. Deterministic Exit Gates & Verified Exemption (`slug >= 2026-12-13-0000`)

- **Stop-Turn Tracking:** Ending a chat turn in `phase=analyze` increments `analyze_chat_turns` in `.tdq-runtime/turn-meta-<sid>.json` via the Rust `Stop` hook (0 extra hook events).
- **Gated Transitions (`full` & `quick`):** Both `tdq state set phase=spec` (`full`) and `tdq state approve quick` (`quick`) require:
  1. `brief_file` exists on disk and passes `doc_lint` **`R21`** (non-empty `## Nguyên văn`, `### B3`/`### Phạm vi đã chốt`, `### Giả định & Bẫy`, and substantive `## Hỏi đáp` <!-- i18n-allow -->), AND
  2. `analyze_chat_turns >= 1`, **UNLESS** verified exemption applies (`--no-ask-reason <prd|deterministic|followup>` matching `<!-- interview-skip: <type> — <reason >= 20 chars> -->` and `>= 2` verified risk entries under `### Giả định & Bẫy` <!-- i18n-allow -->).
- **Back-edge from `spec` or `plan`:** If Spec `§7` or Plan grounding uncovers an outcome-changing unknown, stop drafting, ask directly in plain chat using Section 4's visual format, update Brief `## Hỏi đáp` <!-- i18n-allow -->, and empty Spec `§7`.

### Hidden `phase="mode"` & Hook-Enforced Transitions

- **Hidden `phase="mode"` fallback:** `tdq state approve plan --by "<choice>"` settles `implement_mode` from `--mode`, existing state, or Plan `Mode thực thi:`. Only when omitted everywhere does state enter `phase="mode"`; run `tdq state modes --json`, present modes in plain chat, STOP, then re-run `approve plan --mode <main|subagent> --by "<choice>"`. <!-- i18n-allow -->
- **`tdq state escalate-to-build --by "<user words>" [--inline-fix]`:** Required before editing source outside `docs/` on `investigate` or non-code domains.
- **`tdq state reset-breaker [--json]`:** Required after circuit-breaker trips once the root cause is fixed.

### RIGHT / WRONG Examples

- **RIGHT:** Enter `analyze`, run `recon`, present B3 Mirror + `<agent-embed>` Question Card Widget + compact Visual Markdown Cards (`1B+2B`, `0` Meta Qs) in plain chat, STOP, settle decisions across `1-3` rounds, derive `muc_qc`, write Brief (`R21` PASS), and advance to `spec`.
- **WRONG:** Never call `ask_question` UI (hard-blocked by `PreToolUse`); never collapse Meta config (`muc_qc`, Swarm) into Round 1; never dump dense walls of text without visual cards; never skip `analyze` into `spec` in a single turn without a verified exemption.
