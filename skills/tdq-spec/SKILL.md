---
name: tdq-spec
description: Write the spec for a TDQ request in the user's document language, register it into state, present it then STOP and wait for approval; once approved, write the plan in the same turn. Use when the deep pipeline has finished analyze.
---

# TDQ Spec
<!-- muc-luc-dong:
  Steps=15
-->

Load [tdq-conventions](../tdq-conventions/SKILL.md). The spec text itself is written in the
user's document language `doc_lang` (deliberate repetition — the original is
`skills/tdq-conventions/SKILL.md`).

## Steps

1. **Write** `docs/tdq/spec/<slug>.md` out of `docs/tdq/brief/<slug>.md`.
   Full template: [references/spec-template.md](references/spec-template.md); the self-check is in the tier-1 sibling
[references/spec-template-huong-dan.md](references/spec-template-huong-dan.md).
   Before the approval gate, author and bind the HTML preview per
   [Archify BA](references/archify-ba.md); disclose any fallback instead of linking missing output.
   Sections that MUST be there: goal & scope (in/out) · **Lộ trình** (copied from the <!-- i18n-allow: canonical spec section names -->
   brief: which phase runs, dropped, skill used, why) · **Ranh giới module** (§2b — lane full) · <!-- i18n-allow -->
   a measurable output · **Luồng & Sơ đồ kiến trúc** (§2c — Mermaid, before/after and bound Archify preview when available) · <!-- i18n-allow -->
   approach + reason · **Năng lực & công cụ** (§3b — verdict table checked by R8) · <!-- i18n-allow -->
   **Giải thuật cốt lõi** (§3c — step-by-step logic, O(T), O(S), edge cases) · <!-- i18n-allow -->
   **Mental Model cho Fresher** (§3d — analogy + glossary) ·
   standing requirements (log service ON by default, no placeholder, a test per part) ·
   constraints & risks · QC scope + Definition of Done (visual checks per [vision-test-loop.md](../tdq-build/references/vision-test-loop.md)).
   When `Work kind: investigate`, keep scoping shallow (omit `§2b` module code boundaries & Archify preview) per [investigate-mode.md](../tdq-conventions/references/investigate-mode.md).
   The "open questions" section MUST be empty — a question left → back to phase `analyze`.

   **§2b is built from LSP semantics, not from directory names.** A module boundary comes from
   who really imports and calls whom — `mcp__lsp__find_references` on the module's entry symbols,
   `mcp__lsp__go_to_definition` on what it pulls in. Guessing the boundary from folder names is a
   defect. <!-- i18n-allow: canonical rule sentence in the default language -->
   The 3-layer search order is a MANDATORY rule (BẮT BUỘC) in every phase. Read sections 1 <!-- i18n-allow -->
   and 2 of `skills/tdq-setup/references/uu-tien-tim-kiem.md` — the line-index block at the
   top of that file gives the exact line range, so the whole file never has to be read.

Selected `deep_ultracode` spec review follows the [Ultracode contract](../tdq-conventions/references/ultracode.md): evidence only, no edit/gate.

2. **Self-review.** Re-read it for holes and contradictions. Run Fresher Accessibility
   Check in `references/spec-template-huong-dan.md` to ensure a fresher grasps the logic.
   Run the machine check (R8 inspects §3b, R14 inspects thresholds):
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/spec/<slug>.md`
   until it exits 0. Measure BEFORE presenting.
   A deeper review happens only when the user asks for it — that is the one case where
   agent `tdq-reviewer` gets called (optional).

3. **Register the file into state:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set spec_file=docs/tdq/spec/<slug>.md
   ```

4. **Present it, then STOP.** Write the spec block per
   [user-facing-block.md](../tdq-conventions/references/user-facing-block.md) — all
   components, in that order, the approval block at the end of the message:
   <!-- i18n-allow: chat block written in the user's document language -->
   ```
   Mình đã viết xong bản đặc tả cho yêu cầu của bạn. Tóm tắt dễ hiểu:

   **Mục tiêu:** <1–2 câu đời thường nêu rõ vấn đề cần giải quyết và lợi ích>.
   **Trước và sau nâng cấp:** <trước đây vướng gì → sau khi làm xong đổi gì>.
   **Luồng & Giải thuật:** <1–2 câu mô tả luồng xử lý tự nhiên, lồng số liệu ngắn>.
   **Đầu ra & Xem trước:** <đầu ra chính + link HTML Archify đã kiểm và tồn tại>.
   **Định nghĩa hoàn thành & Rủi ro:** <tiêu chí xong chính và rủi ro đáng chú ý>.

   Xem đầy đủ tại: `docs/tdq/spec/<slug>.md`

   ---

   **Bạn duyệt spec này chứ?**

   ➤ Duyệt: nhắn "duyệt spec" (duyệt xong mình viết plan ngay) · Góp ý: nhắn trực tiếp

   ---
   ```
   The body is ≤ 50 lines and must be a REAL summary; a bare status line like "written to the
   log, waiting for approval" is banned. A thin summary → write the missing part now.
   When the output of the spec IS a template (e.g. an A/B question template) and you have to
   quote that block as an example, label the quote right before it, in the user's document
   language: "(template — for later questions, not this turn's question)". The point: someone
   re-reading the transcript must not mistake it for a question being asked again.
   Then present the approval via `AskUserQuestion` native UI (fall back to ending the turn for chat reply on CLI hosts without popup UI). Do not write plan. The user comments
   instead of approving → fix the spec, bump the version number, present again, wait again.

5. **The user approves → record it IMMEDIATELY:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" approve spec --by "<the user's exact words>"
   ```
   Ambiguous wording → ASK. Full rule in
   [approval.md](../tdq-conventions/references/approval.md).

Done when: `spec_approved = true` and `spec_file` points at the file you presented.
Next step: phase `plan` — `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set phase=plan`
then on to [tdq-plan](../tdq-plan/SKILL.md) **in that very same turn** — the user is not
made to send one more message. An approved spec goes straight to the plan; nothing stands
between the two gates.
