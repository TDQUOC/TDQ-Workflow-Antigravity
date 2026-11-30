# Report template
<!-- muc-luc-dong:
  Execution steps=6-46 · Report shape=47-98 · Check before presenting=99
-->

## The execution steps

1. Write `docs/tdq/reports/<slug>.md` in `doc_lang`, separating **Zone 1** from **Zone 2**. Keep Zone 1 (`> **Tóm tắt dễ hiểu:**`, **Trước request**, **Sau request**, Mermaid flow) natural (`R16` + `R18`: `<= 60` words/bullet, `<= 3` backticks/100w, `0` raw paths/flags/functions). Place **Đã test gì**, **Kết quả test**, outputs/limits, verbatim `tdq_timing.py show`, and PR body in Zone 2.
2. Render and verify the paired 4-level interactive Archify Drill-Down report `docs/tdq/reports/<slug>.html` (`Richness Gate` enforced) from real QC/task evidence (`--evidence-kind working-tree` for uncommitted sources or `committed` on clean revision):
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type drilldown --candidate docs/tdq/artifacts/<slug>/report-drilldown.json --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`
   `set phase=idle` blocks if report manifest is missing/stale (unless `--bo-qua-archify`).
3. Close the books: tick ALL task boxes AND ALL `Q1..Qn` DoD boxes in the plan (`[x]`), set plan header to `HOÀN THÀNH` <!-- i18n-allow -->, run `doc_lint.py docs/tdq/reports/<slug>.md` (`exit 0`), compute live web URLs via `tdq_doc_server.py url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/qc/<slug>.md`, and run `tdq_finish.py --files <edited files> --log "<summary>" --phase report`.
4. **Present Report & Ask to Commit in a Plain Chat Turn (`0` popup):** Present a User-First natural Before -> After -> Result summary + Mermaid flow diagram (no artificial 8–16 line cap; avoid raw code paths/flags in main prose) with clickable `file:///` AND live Tailscale/LAN HTTP URL side by side for Report `.md`, Archify `.html`, and QC `.md`. Include any pending `tdq_state.py lech list` items, then ask directly in chat whether to `"commit"` or `"chưa"`. Wait for the user's reply and never call `ask_question`. Never add `Co-Authored-By:` or AI trailers.
5. **Merge request branch back** when `nhanh_request` is set:
   - `"commit"`: commit clean changes on `<nhanh_request>` (auto-carry clean `docs/**`, `*.md`, `logs/**`, `graphify-out/**`).
   - `"chưa"`: inspect `git status --porcelain`; if dirty files exist outside docs/logs/graphify, STOP and ask user; otherwise run:
     ```sh
     git switch <nhanh_goc> && git merge --no-ff <nhanh_request> && git branch -d <nhanh_request>
     py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set loai_request=null nhanh_goc=null nhanh_request=null
     ```
   - Never `--force` on merge conflict; set `phase=idle` only after commit/merge choice closes cleanly.

## The report shape

<!-- i18n-allow: report template written in the default document language -->
```markdown
# BÁO CÁO — <tên việc>

Ngày: YYYY-MM-DD · Mã yêu cầu: <slug> (<n> task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, 0 bọc code quanh số hay đường dẫn): trước vướng gì → sau sửa gì → kết quả thật>.

**Trước request (trạng thái/flow):** <trạng thái và luồng trước khi sửa, dễ hiểu>
**Sau request (trạng thái/flow):** <luồng mới ngắn gọn, tách ý con nếu cần>
- **<Ý chính 1>:** <tác dụng và số liệu>
- **<Ý chính 2>:** <tác dụng>
**Đã test gì:** <kịch bản, vùng chạm và lệnh kiểm>
**Kết quả test:** <số pass/skip/fail, đo thực tế trước → sau, QC PASS x/y DoD>
**Đầu ra:** <file chính> · **Archify HTML:** `docs/tdq/reports/<slug>.html`
**Giới hạn:** <việc chưa làm hoặc "không có">
**Lệch spec chờ duyệt:** <Qn: ngưỡng → đo (phương án) hoặc "không có">
**Git:** <chưa commit / commit đã tạo>

## Thời gian
<dán nguyên output của `tdq_timing.py show`>

## Thân PR (soạn sẵn)
**Tóm tắt:** <1–2 câu> · **Trước/Sau:** <link HTML> · **Đã kiểm:** <lệnh + kết quả> · **Rủi ro hồi quy:** <test bảo vệ>
```

**Notes on Timing & Deviations:** `Wall clock` covers approval waits; V2 columns overlap (never add API request + Tool wait + Background job). `PR body` is drafted only (never pushed automatically). Rejected deviations (`lech bac`) re-enter `set phase=implement`.

## Check before presenting
- Write naturally in plain everyday language (no artificial 8–16 line cap, `<= 60` words/bullet, `0` raw paths/flags in Zone 1, Mermaid diagram for flows, live Tailscale/LAN URL beside every `.html`/`.md`); never omit known limits or `lsp_bo_qua` reason (`Giới hạn`).
- Next step: ask commit/merge in plain chat turn, then `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=idle`.
