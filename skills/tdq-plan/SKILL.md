---
name: tdq-plan
description: Turn an approved spec into a checkbox plan, one test per task: STOP and wait for the user to approve the plan, then ask how to run it and build in the same turn. Use when a deep-pipeline spec has been approved.
---

# TDQ Plan
<!-- muc-luc-dong:
  Steps=17
-->

Load [tdq-conventions](../tdq-conventions/SKILL.md). The plan text is written in the user's
document language `doc_lang` (deliberate repetition — the original is
`skills/tdq-conventions/SKILL.md`). Requires `spec_approved = true` — the approved spec is the
outline the tasks are written against, and a task tracing back to nothing in it is out of
scope. Spec approved → plan NOW.

## Steps

1. **Pick the mode to PROPOSE.** Which modes exist depends on the machine: read them with
   `tdq_state.py modes --json`, never from memory. The user settles it at gate `mode` (step 6).
   - `main` (label: inline implement): sequential, right inside this conversation (small plan,
     tightly dependent tasks, shared files).
   - `subagent` (label: sub-agent implement): agents run in parallel, you cut the plan into waves,
     one worktree each, keeping the unsplittable part. Rule: `tdq-build/references/team-mode.md`.
   - `codex` (label: codex implement): you write the failing test, Codex makes it green inside the
     declared file zone, then re-run and audit. NOT the fast mode. Rule: `tdq-build/references/codex-mode.md`.
   The detailed rule of a mode is read only when that mode has been CHOSEN, in phase `implement`.
   Never while writing the plan. A request runs exactly ONE mode, so loading all three rule files
   here is paying for two that will not be used.
   The proposal is **never eyeballed**: once the plan is written (step 2), MEASURE on that very plan:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_bench.py" simulate --plan docs/tdq/plan/<slug>.md \
     --thuc-do docs/tdq/bench/2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json --he-so-agent 1.5
   ```
   The `Winner:` line of that command IS the proposal; copy the minute gap into the reason.
   `--he-so-agent 1.5` assumes a sub-agent 1.5× slower than the leader, so a team winning at that conservative factor wins for real.
   Command errors (the plan has no `Chạm:` line) → fix the plan and measure again, guessing is banned. <!-- i18n-allow: canonical name kept verbatim -->

2. **Two-Pass Draft** `docs/tdq/plan/<slug>.md` out of the APPROVED spec via [references/plan-template.md](references/plan-template.md)
   following [references/planner-rules.md](references/planner-rules.md) (`<= 30` invariants) and [references/plan-examples.md](references/plan-examples.md) (contrastive pairs).
   Other TIER-1 siblings, read when their case applies:
   [references/plan-template-co-che.md](references/plan-template-co-che.md) (conditional sections) and
   [references/plan-template-huong-dan.md](references/plan-template-huong-dan.md) (`eNm`, Adaptive 3-Tier, `Mode thực thi` (`main|subagent|codex`)). <!-- i18n-allow -->
   Pass 1 writes `Ràng buộc toàn cục`, `Ownership Map`, and the task DAG (`Chạm:`/`Cần:`/`Test:`), then runs <!-- i18n-allow -->
   `tdq_plan_scaffold.py --files <spec>` / `--from-spec <spec>` + `--emit-cards` to emit grounded Per-Task Mini-Spec skeletons; Pass 2 fills exact symbols, `Req:`, `Ngoài phạm vi:`, `Giao tiếp:`, and `EARS` criteria (`<= 30` lines/task). <!-- i18n-allow -->
   Must be there: the status header + source spec · **a line of its own**
   `Mode thực thi: <main|subagent|codex> — <reason>` · **`## Phân bổ Model & Effort`** table covering `implement`, `qc`, and `report` (following `subagent-tuning.md` ladder) · phases with checkbox tasks · <!-- i18n-allow: canonical name kept verbatim -->
   the log service and for unit tests · a Definition of Done pointing back at §6 of the spec, **every
   DoD line checkable by one command** (QC counts its items off that exact number of lines).
   One task = one piece of work + one measurable check, carrying the minute estimate `(eNm)`:
   ```
   - [ ] **T1.1** (e6m) <the concrete work> — Test: <command or pass criterion>
   ```
   **Every task that creates or edits a source file needs a `Chạm:` line right under it**, listing <!-- i18n-allow: canonical name kept verbatim -->
   the paths in backticks: it is the blast-radius map and what `tdq_team.py assign` reads to cut
   waves. Template: the 2 sections `Chạm:`/`Cụm song song` of plan-template. <!-- i18n-allow: canonical name kept verbatim -->
   **Build `Chạm:` from "who calls this", never by eye:** `mcp__lsp__find_references` on every <!-- i18n-allow: canonical name kept verbatim -->
   symbol the task changes, so a caller outside the obvious folder still lands on the line. <!-- i18n-allow: canonical rule sentence in the default language -->
   The 3-layer search order is a MANDATORY rule (BẮT BUỘC) in every phase. Read sections 1 <!-- i18n-allow: canonical keyword locked by test_tdq_setup_skill -->
   and 2 of `skills/tdq-setup/references/uu-tien-tim-kiem.md` — the line-index block at the
   top of that file gives the exact line range, so the whole file never has to be read.
   **Score `eNm` as you write the task**, never later and never padded: minutes the agent SPENDS
   EXECUTING it (approval waits do not count). Plan ETA = the sum over unfinished tasks; the full
   scoring rule is the last section of plan-template.
   **The `(mcp)` label rule:** a task with a `Dùng:` block whose skill needs an MCP tool at runtime → <!-- i18n-allow: canonical name kept verbatim -->
   that `Dùng:` line ends with ` (mcp)` OUTSIDE the backticks: that task must be done by Claude. <!-- i18n-allow: canonical name kept verbatim -->

3. **Optimise & Verify.** Selected `deep_ultracode` plan review follows the [Ultracode contract](../tdq-conventions/references/ultracode.md). Cut redundancy, check the dependency order, run the 5-Question Semantic Self-Review from [references/planner-rules.md](references/planner-rules.md), and cross-check the 2 mapping rules: every
   output in spec §2 → ≥ 1 task; every `DÙNG` row in spec §3b → ≥ 1 contract block with all 5 fields <!-- i18n-allow: canonical name kept verbatim -->
   (`Dùng/Để/Ra/Kiểm/Không dùng cho`). Machine check: `tdq_plan_scaffold.py --verify-plan <plan> --from-spec <spec>`, `tdq_plan_scaffold.py --check-wave <plan>`, and `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/doc_lint.py" --pair <spec> <plan>` must exit 0; a deeper review only when the user asks (`tdq-reviewer`). <!-- i18n-allow: canonical name kept verbatim -->

4. **Register the file into state:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set plan_file=docs/tdq/plan/<slug>.md
   ```
   Do **NOT** set `implement_mode` here — that field is written only when approval is recorded.

5. **Present it, then STOP.** Write the plan block per
   [user-facing-block.md](../tdq-conventions/references/user-facing-block.md) — all 5
   components, the approval block at the end of the message, and **no** mode question here:
   <!-- i18n-allow: chat block written in the user's document language -->
   ```
   Mình đã lập xong kế hoạch thực hiện yêu cầu của bạn theo từng đợt rõ ràng:

   **Làm được gì:** <1–2 câu đời thường nêu rõ Trước → Sau → Kết quả chính từng đợt mang lại>.
   **Khối lượng & Tiến độ:** <số phase>, <số task>, ước tính <tổng phút> (kèm lý do chia đợt gọn).
   **Model & Effort (được phép đổi khi duyệt):** <implement / qc / report model & effort>.
   **Kiểm thế nào:** <số dòng DoD>, mỗi hạng mục có lệnh kiểm chứng thực tế.

   Xem đầy đủ tại: `docs/tdq/plan/<slug>.md`

   ---

   **Bạn duyệt plan này chứ?**

   ➤ Duyệt: nhắn "duyệt plan" (duyệt xong mình hỏi bạn một câu về cách chạy) · Góp ý hoặc đổi model/effort: nhắn trực tiếp

   ---
   ```
   The body is ≤ 14 lines and a REAL summary; a bare status line ("written to the log, waiting for
   approval") is banned. Quoting a template as an example → label it right before the excerpt, in the
   user's language: "(template — not this turn's question)". Then present the approval via `AskUserQuestion` native UI (fall back to ending the turn for chat reply on CLI hosts without UI); comments → fix,
   present again, wait.

6. **The user approves → record it IMMEDIATELY, then ask about the run mode in the SAME turn:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" approve plan --by "<the user's exact words>"
   ```
   Approval sentence already names a mode (`main`, `subagent`, `codex`, or a label such as
   `inline`)? Add `--mode <that value>`, **skip** the gate below, build now; re-asking is banned.
   No mode named → state stops at phase `mode`; present the mode choices via `AskUserQuestion` native UI (proposal always at A) then STOP, or fall back to printing the chat question block on CLI hosts. Never type the
   options from memory: `modes --json` says which exist on this machine, and the block lives
   verbatim in [references/mode-gate.md](references/mode-gate.md), proposal always at A.
   Right under the options: a **"Vì sao đề xuất"** paragraph, 1–3 lines, no generalities. <!-- i18n-allow: canonical name of the block -->
   Give all 4 grounds read off the plan: task count, dependency chain, how many files several
   tasks touch at once, whether an `(mcp)` label is present. Close with one sentence on why not
   the others. The names shown are **display labels**; state records the identifier
   (`MODE_LABELS`/`MODE_ALIASES` in `scripts/tdq_state.py`). The user answers → re-run with
   `--mode <the chosen identifier>` and build RIGHT AWAY, same turn. The mode is the USER's.

Done when: `plan_approved = true` and `implement_mode` is not empty.
Next step: phase `implement` — flip the plan header to `ĐÃ DUYỆT`, run <!-- i18n-allow: canonical name kept verbatim -->
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set phase=implement`; then on to [tdq-build](../tdq-build/SKILL.md) **in that very same turn**.
