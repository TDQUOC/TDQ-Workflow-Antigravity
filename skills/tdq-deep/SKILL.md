---
name: tdq-deep
description: Orchestrate TDQ Express/Deep requests across 12 expert packs, custom-persona, Two-Hat Plain-Chat Interview 2.0, lazy memory, and E2E execution.
---

# TDQ Deep Path & Express Orchestrator (v2.6.1)

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Route (2-Axis), Memory & Pause
- Check `tdq state next` first (fallback: `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/<script>.py"`). On drift (`D1`), follow `references/governance-addons.md`.
- Open when `> 2` files / `> 30` LOC or excluded/non-code domain:
  1. Route Axis-2 via `tdq domains route --prompt "<ask>" [--explicit <id>] [--persona "<role>"] --json` across 12 packs (or `tdq domains synthesize --role "<role>"` for `custom-persona`; `references/expert-personas.md`). This persists `<= 3` domain `diagnostic_probes` into `.tdq-runtime/domain-probes.json`.
  2. Run `tdq state init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> [--domain <id>] [--persona <role>] --lang <vi|en>` (opens directly in `phase=analyze`, or pass `--phase idle` then `tdq state set phase=analyze` when deferring; open branch immediately).
- **Lazy Working Memory (`tdq memory`):** Keep `0 B` idle. Load `[TDQ:MEM]` (`<= 400` chars) on `init`/`analyze` via `tdq memory show --digest`; enforce `Prompt > kien-truc > Spec > project-memory > user-profile`. Never hand-edit `memory/*.json`.
- Pause ONLY via `tdq state pause --loai <kind> --ly-do "<why>"` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`); resume via `tdq state resume`.

## 2. Two-Hat Discovery (`TDQ:CONSULT`) & Plain-Chat Interview 2.0
**MANDATORY READS:** On every `L1`/`L2`/`L3` request in `phase=analyze`, you MUST read `references/interview.md` and `references/product-discovery.md` before interviewing (never rely on memory).

**NEVER call `ask_question` UI** (hard-denied globally by Rust `PreToolUse` under `interview.disable_ask_question_ui=true`). Conduct ALL discovery rounds, follow-ups, and approval gates directly in **Plain Chat** across 3 crisp sub-stages (keeping `phase="analyze"` in `state.json`):

### Stage 2A — `analyze:recon` (Codebase-First Silent Grounding)
- Read prompt and `docs/kien-truc.md`, run `tdq skill --match "<task>" --files <paths> --json` (`B0`), and survey `LSP -> Grep -> Graphify` (`B1`; `references/analyze-research.md`). Offload `tdq-explorer` / `tavily-primary` / `search_web` / `chrome-devtools` notes to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- Run `B3` inception (`L0..L3` depth, Software Archetypes `A1..A5`, Story Map + Service Blueprint + Breadboard, SVPG 4 Risks, Pre-mortem Rabbit Holes, 3-Bucket Pitch) and pull the active domain's `diagnostic_probes` (`.tdq-runtime/domain-probes.json`).
- **Codebase-First Pruning:** Never ask the user anything answerable by reading code or git; confirm repo facts in 1 summary line.

### Stage 2B — `analyze:discovery` (Pure Substantive Plain-Chat Rounds · 0% Meta)
- **Zero Meta in Discovery:** NEVER mix `muc_qc`, Swarm opt-in, or workflow config into discovery rounds (`swarm.ask_on_open` defaults to `false`; invoke Swarm only when the user explicitly requests `/swarm`).
- **Adaptive Frontier Budget (replaces hard 1-2 round cap):**
  - `L0`: `0` rounds. `L1 (quick)`: up to `1` round (`1-3` Delta/Trap questions; upgrade `full` if `>= 2` open uncertainty branches).
  - `L2 (full)`: `1-3` rounds (`<= 4` questions/round, soft cap `<= 10`). `L3 (A2/A4/security/multi-module)`: `2-4` rounds (`<= 4` questions/round, soft cap `<= 14`). Stop immediately when `0` outcome-changing branches remain.
- **Visual Chat Card Standard (`1B + 2B`):** Every discovery round in chat MUST include:
  1. Distinct header separating discovery from approval gates (`### Phỏng vấn khám phá — Vòng <k> (chưa khóa Spec)` <!-- i18n-allow -->) + concise 3-5 line **B3 Mirror** (repo facts + core ask + top 2 pre-mortem risks).
  2. **Interactive Inline `<agent-embed>` Question Card Widget** (`<brain>/<conv-id>/*-widget.html`, `<= 450px` tall, `bg-transparent`, `0` `:root`, `360px` wrap, `>= 44px` mobile tap targets, `>= 4.5:1` semantic contrast, tabbed per question, clickable options with a visible `Đề xuất` / `Recommended` badge and concise rationale callout, note box, 1-click Copy + selectable copy-box fallback). <!-- i18n-allow -->
  3. **Compact Visual Markdown Cards** right below as instant-read fallback: max `3-4` questions mixing **Contrastive Trade-off (`A/B` + Grounded Recommendation)**, **Assumption Challenge**, and **Open Pre-mortem Probe**. Every option carries **1 line Pro + 1 line Con/Risk + 1 short concrete Example (`2B`)** — zero dense paragraphs. On technical/architectural trade-offs, mark one option with `Đề xuất` / `Recommended` AND include 2 lines below (`Vì sao đề xuất` + `Chỉ chọn phương án kia nếu...`; NEVER emit a bare badge without rationale); on pure taste/equal-priority choices, stay neutral and add 1 line `Mặc định an toàn` if the user is unsure. <!-- i18n-allow -->
  4. **Quick-Reply Footer:** Shorthand reply syntax (`1A 2B 3...`) plus from Round 2 onward a safe-default escape option (`chốt mặc định` <!-- i18n-allow -->).
- **High-Risk Echo Lock:** If the user replies briefly (e.g., *"pick the safest option"*), lock the safest default immediately and record the explicit trade-off risk under Brief `### Giả định & Bẫy` <!-- i18n-allow --> without forcing an extra blocking round.
- **Stop-Turn Gate:** End your chat turn cleanly after posting each discovery round so the Rust `Stop` hook increments `analyze_chat_turns` and records chat wait timing.

### Stage 2C — `analyze:settle` (Smart `muc_qc`, Brief `R21` & Verified Exemption)
- **Smart `muc_qc` Auto-Derivation:** Derive `muc_qc` from risk (`A2`/`A4`/security/PII/core hooks -> `ultra`, `L2 build` -> `full`, `L1 quick` -> `lite|full`; never `off`), state it in 1 overrideable line, and set `tdq state set muc_qc=<level>`.
- Write Brief `docs/tdq/brief/<slug>.md` with `## Nguyên văn`, `### B3` / `### Phạm vi đã chốt`, `### Giả định & Bẫy`, and substantive `## Hỏi đáp` <!-- i18n-allow -->, then set `tdq state set brief_file=docs/tdq/brief/<slug>.md`.
- **Gate Enforcement (`slug >= 2026-12-13-0000`):** Both `tdq state set phase=spec` (`full`) and `tdq state approve quick` (`quick`) require Brief passing `R21` AND `analyze_chat_turns >= 1`, unless passing `--no-ask-reason <prd|deterministic|followup>` matching `<!-- interview-skip: <type> — <reason >= 20 chars> -->` and `>= 2` verified risk entries under `### Giả định & Bẫy` <!-- i18n-allow -->.
- **Express (`quick`), Build & Investigate:** On `quick`, draft Brief + `<= 60`-line `# QUICK` plan, run `tdq doc url`, present per `../tdq-qc-report/references/presentation-standards.md`, STOP, then `tdq state approve quick --by "<choice>"`. On `full` `build`, run `tdq state set phase=spec` -> `tdq-spec`. On `investigate`, non-code scripts run inside `docs/tdq/artifacts/<slug>/` (`src/` locked until `tdq state escalate-to-build --by "<user words>"`).

## 3. Lean Execution (`TDQ:GON`) & Closing (`references/build-quality.md`)
- **Mode settlement:** Run `tdq state approve plan --by "<choice>"` (`--mode <main|subagent>`, `--exclude-op <csv>`, `--no-preapprove`). If omitted across flags, state, and Plan `Mode thực thi:`, state enters `phase="mode"`: run `tdq state modes`, ask in plain chat, STOP, then re-run `approve plan --mode <mode>` (never call `set phase=implement` manually). <!-- i18n-allow -->
- **One-Turn E2E:** Run `implement` (`TDQ:GON` ladder, Anti-Batch TDD, `<= 50` LOC/fn, `tdq test vung-cham`) -> `qc` (`<= 3` rounds) -> `report` continuously. Run `tdq state lech add` on unreachable metrics, resolve worker `STATUS: blocked`, and run `tdq state reset-breaker` after root fixes.
- **Subagent & Finish:** Run `tdq team` (`assign`, `audit`, `wave`, `open`, `packet` with `Workspace: branch` for writers, `no_worktree + evidence` for read-only investigation shards), `tdq team check` -> `merge`, and `tdq team sweep --clean` before `phase=qc`. `tdq finish` auto-harvests settled decisions only on `--phase report|idle` (skipping `interview-skip` briefs); verify clean tree.
- Status: `tdq timing status` (`tdq timing show` full). See `references/governance-addons.md` for recovery/add-ons.

Done when: active phase deliverables are verified on disk and `tdq finish` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
