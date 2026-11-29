# Part B — Analysis (phase `analyze`, deep pipeline only)
<!-- muc-luc-dong:
  Table of contents=6
-->

## Table of contents

The file is one numbered run of steps, not sections — this index names them in order:

- 1. Capability inventory (B0)
- 2. Read the code
- 3. Research from several angles
- 4. Interview rounds
- 5. Settle the knowledge · 5b. Decide the route · 5c. Ask the QC level
- 6. Gate check

Play the expert of the exact field the request belongs to. Goal: leave this phase with
**ZERO guesswork**. Everything written in this phase lives in ONE file
`docs/tdq/brief/<slug>.md`, with exactly 3 sections: `## Nguyên văn` (the user's request, <!-- i18n-allow: canonical section name in the default language -->
already written in Part A), `## Hiểu & kiến thức`, `## Hỏi đáp`. <!-- i18n-allow: canonical section name in the default language -->

1. **Capability inventory (B0).** Run
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/skill_inventory.py" --loc "<keywords of the request>"`;
   the filtered view always keeps every skill from source `project` and
   `plugin:tdq-workflow`. Suspect something is missing → re-run with `--tat-ca` for the
   full table. Add the built-in skills you can see in context, then fill the verdict table
   per the template in [skill-inventory.md](skill-inventory.md) into the brief under
   `## Hiểu & kiến thức` → `### Năng lực dùng được`. In doubt → USE it. <!-- i18n-allow: canonical section name in the default language -->

2. **Read the code.** Find everything this request touches: entry point, data flow,
   config, tests. Write down the versions and frameworks in use.

   **LSP first, graphify for the concept, grep last.** <!-- i18n-allow: canonical rule sentence in the default language -->
   The 3-layer search order is a MANDATORY rule (BẮT BUỘC) in every phase. Read sections 1
   and 2 of `skills/tdq-setup/references/uu-tien-tim-kiem.md` — the line-index block at the
   top of that file gives the exact line range, so the whole file never has to be read.

   **Tam Giác Khảo Sát 3 Chiều (Triangulation Code Exploration — BẮT BUỘC):**
   Để không bỏ sót mã nguồn và phân tích đúng chủ đích người dùng khi Refactor hoặc bổ sung tính năng:
   - **Chiều 1 (Quét rộng - Grep/Text)**: Tự do grep diện rộng (route, endpoint, config, event, UI string, model) gom đủ candidate files. Phase analyze cho phép grep không giới hạn quota.
   - **Chiều 2 (Đào sâu cấu trúc - LSP)**: Gọi `mcp__lsp__find_references`, `go_to_definition` với symbol cốt lõi để bắt trúng caller ngầm, alias, re-export mà text grep dễ sót.
   - **Chiều 3 (Quét vỡ lan - Graphify)**: Gọi `graphify affected "<symbol>"` kiểm tra hiệu ứng domino 2 bước nhảy, nhận diện ranh giới module.
   - Lập bảng đối chiếu vùng chạm trong brief: `| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |`.

   **Architecture profile — generated once per project.** Open `docs/kien-truc.md`.
   Already there → read it fully before writing a single line of analysis. Not there →
   generate a draft in this phase, then have the user settle it; until settled every line
   in it is a suggestion, not a rule. The draft has exactly 4 sections. `## Tầng`: one <!-- i18n-allow: canonical section name in the default language -->
   line per layer with its responsibility. `## Luật gọi`: the "layer X must not call layer <!-- i18n-allow: canonical section name in the default language -->
   Y" lines with reasons. `## Hub`: the 5 most connected nodes with their degree, taken
   from `graphify god-nodes`; editing one of them is high risk and must be declared on the
   plan's `Chạm:` line. `## Đã chốt`: closed decisions with their date; changing one needs <!-- i18n-allow: canonical section name in the default language -->
   its own request. Sources: the directory tree + `graphify god-nodes` + build config.

   **When to READ the graphify graph** (conditional advice, NOT mandatory every analyze):
   - OPEN the graph when the question is about **links** or about the **overall map**.
     That means: "who calls X", "what breaks if I change X", "how are these two connected",
     "which clusters does the project have". Commands: `graphify query|path|explain|affected`.
   - USE grep/read when the question is finding a string, reading a file, or looking at
     specific content — faster, and it does not depend on how fresh the graph is.
   - The graph holds product source only (`scripts/`, `hooks/`); `tests/` and docs are
     excluded by `.graphifyignore`. Need a test or a doc → grep, don't wait for the graph.

3. **Research from several angles — hand it to a subagent.** 2–4 queries from different
   angles through `tavily-primary` (failover rule in
   [tavily.md](../../tdq-conventions/references/tavily.md)). By default hand it to one
   `general-purpose` sub-agent: the agent runs the queries itself, writes
   `docs/tdq/research/<slug>.md` itself (query → source → what follows), and returns a
   **digest of at most 1,500 characters** to the main conversation.
   Raw tavily results left sitting in context cost ~14M tokens per 2 sessions — that is
   why this is mandatory.
   Exception, do it yourself: a single query, or a URL you already know (use `WebFetch`).
   Skip the step only when the work is purely internal, with no external unknown.

4. **Interview rounds — general first, detail after.** Run the **scope round** first per
   [scope-round.md](scope-round.md): which areas the request spans, what the context looks
   like in numbers, and from that infer the investment level. The scope round is
   conditional; skip it and the reason goes into the brief. Only then the detail round:
   list EVERY question that changes the outcome (scope, UX, data, errors, performance,
   compatibility) but only inside the areas the user chose. How to ask:
   [interview.md](interview.md).
   Write question–answer pairs into the brief under `## Hỏi đáp`. **Repeat** until no <!-- i18n-allow: canonical section name in the default language -->
   question left can change the outcome — several rounds is normal. Never fill a gap with
   a guess.

5. **Settle the knowledge.** Write into the brief under `## Hiểu & kiến thức`: settled <!-- i18n-allow: canonical section name in the default language -->
   decisions, constraints, the chosen approach + why, the rejected options + why, sources.

5b. **Decide the route.** For `deep_ultracode`, Workflow analyze and DoD-bound QC are the base route; optional `spec review`, `plan review`, and `Workflow implement` add no new gate/state and keep TDQ team ownership. Add `### Lộ trình` to that section: a table `Bước/phase | CÓ-BỎ | <!-- i18n-allow: canonical section name in the default language -->
   Vì sao` for each remaining step (extra research, independent QC by an agent, deep <!-- i18n-allow: canonical section name in the default language -->
   review, splitting across subagents…). The invariant frame that can never be dropped:
   analysis → spec/plan → implement → report. Cut only the steps that are REDUNDANT for
   this particular task, and say why; in doubt → KEEP. This route is copied verbatim into
   spec §1b, and approving the spec approves it too.

5c. **Ask the QC level — the last thing before the spec.** The level decides how much phase
   `qc` runs, so it has to be settled BEFORE §6 of the spec is written; asking after that means
   rewriting a section the user already approved. Prefer `AskUserQuestion` native UI (fall back
   to the numbered chat block below on CLI hosts), options per [interview.md](interview.md):

<!-- i18n-allow: question block written in the default document language -->
```
<số>. Request này bạn muốn QC tới mức nào?
- A (đề xuất): `full` — DoD + trọn unit test + hồi quy vùng chạm + ràng buộc kiến trúc + clean code. Không chạy runtime test.
- B: `lite` — DoD + unit test của riêng vùng chạm. Nhanh nhất, đổi lại không ai chạy trọn suite.
- C: `ultra` — như `full`, thêm smoke test, runtime test và một agent QC độc lập soi lại.
```

   Rules of this question:

   - The default is `full`: the user says nothing, or says something that is not one of the
     three, and the level is `full`. Never read silence as `lite`.
   - **Never offer `off`.** It is a valid value of the key and the user may type
     `set muc_qc=off` themselves, but a workflow that offers to skip its own QC in a list of
     options is inviting it. Asked directly for it, record it — do not talk them out of it.
   - The moment the user answers, write it down — the level lives in state, not in your memory:
     `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set muc_qc=<lite|full|ultra|off>`.
   - What each level actually runs is one table, owned by
     [qc.md](../../tdq-build/references/qc.md). Do not restate the table here; it would drift.

6. **Gate check** before moving on:
   - Is the final scope clear: what gets built, what is new, what exactly is the output?
   - Is any model / download / installation needed?
   - Is the QC/test/validate scope defined?
   Any item missing → back to step 4.

Done when: `brief/<slug>.md` has all 3 sections (including `### Lộ trình`) and all 3 gate <!-- i18n-allow: canonical section name in the default language -->
questions can be answered.
Next step: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" set phase=spec`
then on to [tdq-spec](../../tdq-spec/SKILL.md) — same turn if the interview is finished;
if questions remain, present them and stop.
