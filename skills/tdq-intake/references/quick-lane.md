# Express pipeline — detail
<!-- muc-luc-dong:
  How deep the analysis goes — B0, B1, B2=26-43 · The ten execution steps=44-115 ·
  Mini spec/plan template=116-120 · Ba phần tách sang file em=121
-->

Express differs from the deep pipeline by **merging the documents and merging the
gates**, not by dropping thought. Analysis, research and the interview are all KEPT; drop one
only on the thresholds in `## How deep the analysis goes` below — and say why.

| Step | Deep | Express |
|---|---|---|
| Analysis + reading the code | yes | yes — B1 always; B0/B2 on the thresholds below |
| Scope round | conditional, on the trigger signs | identical — the same set of signs |
| Interview | loops until nothing is vague | when a question can still change the outcome |
| Documents | brief + spec + plan | **1 file** `docs/tdq/plan/<slug>.md` |
| Approval gates | 2 (spec, plan) + 1 question on the run mode | **1** (the express approval) |
| QC | file `qc/<slug>.md`, depth per `muc_qc` | one check per DoD line, in the plan's `## QC` section, depth per `muc_qc` |
| Fix round on FAIL | 3-round cap, written into `qc/` | 3-round cap, written into the plan |
The scope round in express shares the rule in [scope-round.md](scope-round.md): one trigger
sign met → ask about areas + context first; none met → write one SKIP reason line into the
mini-plan under `## Phạm vi` and move on. <!-- i18n-allow: canonical name in the default language -->

**Direct (`_tdq_direct`):** skips pipeline question & interview; runs B1 code search, mini-plan ≤ 40 lines (`docs/tdq/plan/<slug>.md`), 1 gate (`quick_approved`), then implements.

## How deep the analysis goes — B0, B1, B2

Step 1 below is a real analysis phase (`phase = analyze`, table row `quick_analyze`), with
NO approval gate of its own — express keeps exactly one gate. How deep it goes is fixed:

| Step | Express rule |
|---|---|
| B1 read the code | **ALWAYS.** Khảo sát 3 chiều: Grep tự do diện rộng gom file (không giới hạn quota trong analyze) → LSP đào sâu cấu trúc symbol → Graphify quét vỡ lan; tránh sót mã nguồn. Đọc dải rộng trọn vẹn (100–300 dòng) thay vì xé vụn 30–50 dòng gây bẫy lặp tool; tự phản tư trước khi chuyển bước. |
| B0 capability inventory | ONLY when the request touches ground with no precedent — no earlier report under `docs/tdq/report/` touched the same directory |
| B2 research | ONLY when an unknown outside the repo exists (a library, an API, a version, third-party behaviour) — hand it to a sub-agent, digest ≤ 1,500 characters |

**Skipping B0 or B2 costs one line**: the reason goes under the mini-plan's `## Phạm vi` <!-- i18n-allow: canonical section name in the default language -->
section, shape `Bỏ B0: <lý do>`. A step dropped in silence is a QC defect; B1 is never skipped. <!-- i18n-allow: sample line in the default language -->

Why not "always all three": chạy cả 3 bước khiến express chậm hơn ~70% (median 533s vs 372s, đo trên 43 requests; xem `docs/tdq/report/2026-09-01-2122-lane-nhanh-kiem-ke-nang-luc.md`).

**`express_ultracode` policy.** Follow [the TDQ Ultracode contract](../../tdq-conventions/references/ultracode.md): auto-select finite analyze/QC routes, record route/fallback/accounting before the one gate, and fall back visibly when unavailable.

## The ten execution steps

This is the whole of Part C of [SKILL.md](../SKILL.md) — moved here so the skill body does
not load this branch on every call. Entering the express pipeline you **MUST** read all ten
steps below before doing step 1; working from memory is banned.

1. **Analyse** — run `... set phase=analyze` first, so the phase is visible in the table.
   Do B1 always, B0 and B2 on the thresholds in `## How deep the analysis goes` above. A
   question that can still CHANGE the outcome → interview per
   [interview.md](interview.md), with the **scope round** ahead of the detail round exactly
   as in the deep pipeline ([scope-round.md](scope-round.md)).
2. **Write what the analysis settled into `docs/tdq/brief/<slug>.md`** — the file Part A
   already created — under `## Hiểu & kiến thức`, then register it with <!-- i18n-allow: canonical section name in the default language -->
   `... set brief_file=docs/tdq/brief/<slug>.md`. Do NOT stop for approval here: this phase
   has no gate. Keep `phase=analyze` — `approve quick` at step 6 moves it to `implement`;
   setting implement yourself skips the express gate. Go straight on to step 3.
3. **Write the mini spec/plan MERGED into 1 file** `docs/tdq/plan/<slug>.md`, ≤ 40 lines:
   scope in/out, one checkbox task per test, DoD with every line checkable by a command.
   **Every task that edits source must carry a `Chạm:` line** listing the paths in <!-- i18n-allow: canonical name in the default language -->
   backticks — short does not mean the file map is optional. The checkbox has 4 states:
   `[ ]` not started · `[~]` in progress · `[>]` handed to a sub-agent · `[x]` done. At
   implement time (step 8) mark `[~]` when the task starts and switch to `[x]` the moment
   the test is green.
   Change to something that already exists: follow [Archify quick BA](archify-quick.md) (before/after page) before approval.
4. **Present a ≤ 10-line summary** in chat: what will be done, which files it touches, and
   how it is validated. Add exactly 1 line `Ước tính sẽ dùng skill: <the skills that will be <!-- i18n-allow: canonical name in the default language -->
   USED, or "không có">` (in doubt → USE). <!-- i18n-allow: label written in the default language -->
5. **Ask the QC level inside the SAME block as the approval invite** — express keeps exactly
   ONE stop, so this question never gets a turn of its own. Three options, default `full`, and
   `off` is never offered (full rule: step 5c of [analyze-full.md](analyze-full.md)). Print the
   chat summary first, open `AskUserQuestion` (or fall back to the block below on CLI), then **STOP**:
<!-- i18n-allow: sample of the approval block, written in doc_lang -->
```
<số>. Request này bạn muốn QC tới mức nào?
- A (đề xuất): `full` — DoD + test của từng task. Không chạy runtime test.
- B: `lite` — chỉ DoD. Nhanh nhất, đổi lại không ai chạy test của từng task.
- C: `ultra` — như `full`, thêm smoke test, runtime test và một agent QC độc lập soi lại.

➤ Duyệt: nhắn "duyệt nhanh" kèm mức (vd "duyệt nhanh, QC full"); "duyệt quick" vẫn chạy — duyệt xong implement ngay · Góp ý: nhắn trực tiếp
```
6. The user approves → record the level FIRST, then the approval:
   `... set muc_qc=<lite|full|ultra>`, then
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_state.py" approve quick --by "<the user's sentence verbatim>"`.
   Approved without naming a level → `full`, and never re-ask.
7. Append the mini-plan summary to `docs/workinglog/<today>.md` **BEFORE** touching code.
8. Implement end-to-end in 1 turn. **Before typing the first line of code, count the tasks
   whose `Chạm:` sets are disjoint** (no task sharing a path with another): <!-- i18n-allow: canonical name in the default language -->
   - **3 or more** → hand them to sub-agent `tdq-implementer`, one agent per task, issued in
     the same response so they run in parallel; the cap is **4 branches**, the same cap
     `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_team.py" wave` applies in deep mode (task 5 prints `CHỜ SLOT`). Build <!-- i18n-allow: canonical name in the default language -->
     a worktree only for an agent that ACTUALLY writes files. Mark `[>]` when handing over,
     switch to `[x]` as the report lands.
   - **fewer than 3** → run inline; an agent for 1–2 tasks costs more briefing than it saves.
   Each task: mark `[~]` BEFORE editing code (hook `edit_gate` BLOCKS when the plan has no
   `[~]`; `tests/**` is exempt), red→green, switch to
   `[x]` the moment the test is green — batching ticks at the end of the turn is banned.
   Then run **QC at the level in `muc_qc`**: one check per DoD line, evidence written into the
   plan's `## QC` section. `muc_qc=off` → section `## QC` holds a single line saying it was
   skipped at the user's request, quoting the user verbatim.
   (The full tick rule is in `## The tick rule` and the full QC rule in `## QC in the express
   pipeline`, both in this file.)
9. **Fix round when QC FAILs or a bug shows up**: add tasks to the plan under
   `## QC vòng N — fix`, fix red→green, then re-run the failed items plus the items the fix <!-- i18n-allow: canonical name in the default language -->
   could have broken. There is a 3-round cap — over the cap, STOP, tell the user, propose
   moving to the deep pipeline, and leave the phase as it is. (Full version in
   `## The fix round` in this file.)
10. QC passes → follow [report handoff](quick-lane-qc.md#report-handoff).

Done when: `quick_approved = true`, the log is written, section `## QC` exists, no red test,
and `phase=report`.
Next step: phase `report` — create the shared visual report, then `... set phase=idle`.

## Mini spec/plan template

Read [quick-lane-mini.md](quick-lane-mini.md) at step 3 for the full ≤ 40-line template and
[user-facing-block.md](../../tdq-conventions/references/user-facing-block.md) approval block.

## Ba phần tách sang file em

Luật tick, QC của lane này và vòng fix ở [quick-lane-qc.md](quick-lane-qc.md) — nạp khi tới bước
cần, không phải ở bước 1.
