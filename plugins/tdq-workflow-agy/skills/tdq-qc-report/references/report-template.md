# Report template
<!-- muc-luc-dong:
  The execution steps=6-25 · The report shape=26-56 · Check before presenting=57
-->

## The execution steps

1. Write `docs/tdq/reports/<slug>.md` in `doc_lang`, separating **Zone 1** from **Zone 2**. Keep Zone 1 (`> **Tóm tắt dễ hiểu:**`, **Trước request**, **Sau request**, Mermaid flow) natural (`R16` + `R18`: `<= 60` words/bullet, `<= 3` backticks/100w, `0` raw paths/flags/functions). **Never wrap numbers, currencies (`$1.42M`), percentages, metrics (`Sharpe 1.42`), or `[Verified]` tags in backticks in Zone 1** (`R18` allows unbackticked metrics and non-code statistical labels like `p_value(...)` / `sharpe_ratio(...)` when `Domain:`/`Work kind: investigate` matches). Include `Domain:`, `Persona:`, `Secondary lenses:`, `Dataset:`, `Confidence:` metadata as needed, and use **Phương pháp kiểm chứng:** / **Verification Method** and **Kết quả kiểm chứng:** / **Verification Result** for non-code investigations (`R18` Zone-2 boundary + `verify_report_sections`). <!-- i18n-allow: canonical report section names -->
2. Render and verify the paired HTML report (`Richness Gate` / Hologram validation) from real QC evidence (`--evidence-kind working-tree` or `committed`):
   - **Code/Architecture Drill-Down:** `tdq archify render --type drilldown --candidate docs/tdq/artifacts/<slug>/report-drilldown.json --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
   - **Dual-Surface Hologram (Data/Quant/AI-ML/IoT/Design):** `tdq archify render --type hologram --candidate docs/tdq/artifacts/<slug>/hologram-data.json --out docs/tdq/reports/<slug>.html [--widget-out <brain>/<conv-id>/<slug>-widget.html] --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
   - Surface 1 inline `<agent-embed>` (`<= 450px`, `bg-transparent`, `0` `:root`, `ArtifactMetadata: true`) complements Surface 2 standalone `docs/tdq/reports/<slug>.html` (`:where(:root)` light/dark bridge, `360px` responsive, embedded JSON, 3-part `manifest.json` verified via `tdq archify verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`; `set phase=idle` blocks if missing/stale unless `--bo-qua-archify`).
3. Close the books cleanly: tick ALL task boxes and ALL `Q1..Qn` DoD boxes in the plan (`[x]`), set the plan header to `HOÀN THÀNH` <!-- i18n-allow -->, and run `tdq lint docs/tdq/reports/<slug>.md` (`exit 0`). Compute live web URLs (including Tailscale Serve HTTPS) via `tdq doc url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/qc/<slug>.md`, then run `tdq finish --files <edited files> --log "<summary>" --phase report` (auto-harvests user-settled state/brief decisions into working memory, never `[Disputed]` claims).
4. **Present Report & Ask to Commit in a Plain Chat Turn (`0` popup):** Follow [presentation-standards.md](presentation-standards.md) (`TDQ-PRES-1..6`) to auto-transform the technical report into plain everyday language. Open with a BLUF summary, show Before -> After -> Result plus a Mermaid diagram, keep 0 raw code paths/flags/rule IDs in Layer 1, and state real limits plainly. Place a **3–5 numbered expansion footer** right above Layer 3 links (`file:///` AND live Tailscale/LAN HTTP URLs for Report `.md`, Archify `.html`, and QC `.md`). Include any pending `tdq state lech list` items, then ask directly in chat whether to `"commit"` or `"chưa"` (or reply with a topic number to expand). Wait for the user's reply and never call `ask_question`. Never add `Co-Authored-By:` or AI trailers. <!-- i18n-allow -->
5. **Resolve `lech_spec`, commit/merge, and close to `idle`:**
   - Resolve any pending deviations in chat first: `tdq state lech duyet <id> --by "<user choice>"` or `tdq state lech bac <id> --by "<user choice>"` (any `lech bac` re-enters `tdq state set phase=implement`).
   - `"commit"` (when `nhanh_request` is set): commit clean changes on `<nhanh_request>` (auto-carry clean `docs/**`, `*.md`, `logs/**`, `graphify-out/**`; never add `Co-Authored-By:`), then merge back, clear branch keys, and close to `idle`:
     ```sh
     git switch <nhanh_goc> && git merge --no-ff <nhanh_request> && git branch -d <nhanh_request>
     tdq finish --phase idle --log "Closed request cleanly"
     tdq state set loai_request=null nhanh_goc=null nhanh_request=null
     ```
   - `"chưa"`: inspect `git status --porcelain` and leave edits uncommitted cleanly on `<nhanh_request>` without running `git merge` or `git branch -d`; run `tdq state set phase=idle` only if the user explicitly closes uncommitted (otherwise keep branch state keys intact). <!-- i18n-allow -->
   - Never `--force` on merge conflict; if dirty files outside docs/logs/graphify or a merge conflict occur, STOP and ask the user in plain chat.

## The report shape

<!-- i18n-allow: report template written in the default document language -->
```markdown
# BÁO CÁO — <tên việc>

Ngày: YYYY-MM-DD · Mã yêu cầu: <slug> (<n> task tick đủ) · Domain: <id> · Persona: <title> · Confidence: <High|Medium>
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, 0 bọc backtick quanh số, tiền, %, [Verified] hay đường dẫn): trước vướng gì → sau sửa gì → kết quả thật>.

**Trước request (trạng thái/flow):** <trạng thái và luồng trước khi sửa, dễ hiểu>
**Sau request (trạng thái/flow):** <luồng mới ngắn gọn, tách ý con nếu cần>
- **<Ý chính 1>:** <tác dụng và số liệu>
- **<Ý chính 2>:** <tác dụng>
**Đã test gì / Phương pháp kiểm chứng:** <kịch bản, tập dữ liệu/mô phỏng, vùng chạm và lệnh kiểm>
**Kết quả test / Kết quả kiểm chứng:** <số pass/skip/fail, đo thực tế trước → sau, QC PASS x/y DoD>
**Đầu ra:** <file chính> · **Tạo tác:** `docs/tdq/artifacts/<slug>/` · **Archify / Hologram HTML:** `docs/tdq/reports/<slug>.html`
**Giới hạn:** <việc chưa làm hoặc "không có">
**Lệch spec chờ duyệt:** <Qn: ngưỡng → đo (phương án) hoặc "không có">
**Git:** <chưa commit / commit đã tạo>

## Thời gian
<dán nguyên output của `tdq timing show`>

## Thân PR (soạn sẵn — bỏ hoặc ghi "KHÔNG ÁP DỤNG (phi lập trình)" nếu không đổi code)
**Tóm tắt:** <1–2 câu> · **Trước/Sau:** <link HTML> · **Đã kiểm:** <lệnh + kết quả> · **Rủi ro hồi quy:** <test bảo vệ>
```

**Notes on Timing & Deviations:** `Wall clock` covers approval waits; V2 columns overlap (never add API request + Tool wait + Background job). `PR body` is drafted only (never pushed automatically). Rejected deviations (`lech bac`) re-enter `set phase=implement`.

## Check before presenting
- Write naturally in plain everyday language (no artificial 8–16 line cap, `<= 60` words/bullet, `0` raw paths/flags in Zone 1, Mermaid diagram for flows, live Tailscale/LAN URL beside every `.html`/`.md`); never omit known limits or `lsp_bo_qua` reason (`Giới hạn`). <!-- i18n-allow -->
- Next step: ask commit/merge in plain chat turn, then `tdq state set phase=idle`.
