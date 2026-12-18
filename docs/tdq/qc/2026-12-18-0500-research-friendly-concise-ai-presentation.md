# BIÊN BẢN KIỂM ĐỊNH ĐỘC LẬP (`QC-RES` · Mức `ultra`)

Ngày: 2026-12-18 · Yêu cầu: `2026-12-18-0500-research-friendly-concise-ai-presentation` · Spec: `../spec/2026-12-18-0500-research-friendly-concise-ai-presentation.md` (v1.1) · Plan: `../plan/2026-12-18-0500-research-friendly-concise-ai-presentation.md`

## 1. Kết luận Tổng quát (`VERDICT: PASS`)

- **Kiểm định viên kỹ thuật độc lập (`tdq-qc-tester`, `e9099541`):** `VERDICT: PASS` ở Vòng 2 (`0 CRIT / 0 HIGH / 0 MED / 0 LOW`).
- **Kiểm định viên phản biện Red-Team (`tdq-reviewer`, `475756fa`):** `VERDICT: PASS` ở Vòng 2 (`0 CRIT / 0 HIGH / 0 MED`, `1 LOW` tùy chọn thu hẹp `gate_guidance.json:62-237` -> `:68-237` đã được cập nhật ngay ở cả `shard-1`, `evidence.jsonl` và `research.md`).
- **Bảo toàn phạm vi chỉ-đọc:** `0` tệp bị sửa hoặc tạo mới ngoài `docs/tdq/` và `docs/workinglog/`, `0 .pyc`.

## 2. Lịch sử 2 Vòng Kiểm định (`Vòng 1 FAIL -> Vá -> Vòng 2 PASS`)

| Vòng | Tác nhân | Phát hiện | Hành động khắc phục | Kết quả |
|---|---|---|---|---|
| Vòng 1 | `tdq-qc-tester` | `3 MED`, `4 LOW` (`CARE` thiếu nguồn trong `sources.jsonl`, đảo kết luận `PMC12367772`, link GOV.UK `tone-of-voice/` chỉ là trang meta-refresh, lệch phiên bản `v2.1.237`, gán rộng link `plainlanguage.com`, tách thẻ `[Inferred]` ở `B2`/`B4`, gộp trích dẫn `brief/...2334...`) | Bổ sung `nngroup/careful-prompts` (#11), `dema-solutions` (#2), `Kalyuga & Renkl 2010` (#21), thay GOV.UK bằng `right-tone/` (#5), sửa tóm tắt `PMC12367772` (#22) + `arXiv:2501.11613v2` (#23) + `output-styles` `v2.1.251..269` (#16), chỉnh toàn bộ trích dẫn `file:line` | Đã vá hết `100%` |
| Vòng 1 | `tdq-reviewer` Red-Team | `2 CRIT`, `3 HIGH`, `1 MED` (`B2`/`B3`/`B4` trộn trích dẫn nguyên văn và tổng hợp, `PMC12367772` & `2501.11613v2`, sai dòng `rtk_integration.py`/`AGENTS.md`/`gate_guidance.json`, `B2` giấu tên tệp/lỗi, `B4` thiếu `--no-preapprove`, `B5` dùng `"0 còn"`, `"kho khóa giả lập"` và `3.4` backtick/100w, `B3` thiếu Câu 2, §5 thiếu `SKILL.md:19`/`mod.rs:272`) | Tách `[Verified]` vs `[Inferred]`, thêm tên tệp `tests/test_macos_chrome_keychain_guard.py` vào `B2`, bổ sung Câu 2 vào `B3`, thêm `--no-preapprove` vào `B4`, bỏ calque & bỏ toàn bộ backtick quanh số đếm thường ở `B5` (còn `1.26` bt/100w), bổ sung `SKILL.md:19`/`pre_tool_use/mod.rs:272-273` vào §5 | Đã vá hết `100%` |
| Vòng 2 | `tdq-qc-tester` + `tdq-reviewer` | Kiểm tra sống `24/24` URL `HTTP 200` (`0` meta-refresh) trên `16` `origin` độc lập, `22/22` bản ghi `evidence.jsonl` không trùng ID (`19 [Verified]`, `3 [Inferred]`), rà `5/5` mẫu tiếng Việt cho cả Newbie & Master | Tái kiểm toán toàn bộ sản phẩm | **`VERDICT: PASS`** (`0 CRIT/HIGH/MED`) |

## 3. Đối soát Tiêu chí `Q1..Q4` (`QC-RES`)

| Hạng mục | Bằng chứng đo thực tế (sau lượt sửa cuối) | Trạng thái |
|---|---|---|
| **Q1 — RCA Nội bộ TDQ-Workflow** | `evidence.jsonl` gồm `11` mục `RCA-01..11` (`10 [Verified]`, `1 [Inferred]`), tách rạch ròi `rtk` (`rtk_integration.py:549-636,810-865`, `rtk.rs:429-448,509-548`) & `caveman` (`caveman_config.py`, `tdq_mcp_shrink.py`, `tdq_mcp_launcher.mjs`) khỏi `AGENTS.md`, `presentation-standards.md`, hooks (`session_start.rs`, `pre_tool_use/mod.rs`, `storage.rs`, `gate_guidance.json`), `vi_prose.rs` và `interview.md`/`product-discovery.md` | **PASS** |
| **Q2 — Sổ nguồn & Đối chiếu Đa nguồn** | `sources.jsonl` có `24` nguồn `Tier 1/2` (`20` Tier 1, `4` Tier 2) qua `16` `origin` độc lập, đủ 8 trường bắt buộc, `24/24` trả `HTTP 200` không meta-refresh, `>= 2` nguồn/luận điểm ngoài kho (riêng `SOTA-08` `Opus 5` `effort` và `SOTA-11` gắn `[Inferred]` trung thực) | **PASS** |
| **Q3 — Bộ luật Kép, Mâu thuẫn 2 Chiều & `5/5` Mẫu Tiếng Việt** | `research.md` đủ Bảng Mâu thuẫn 2 chiều (`3` mâu thuẫn ngoài + `4` xung đột TDQ), Bộ `6` luật Newbie+Master không giảng giải thừa, Ma trận Tác động `6` dòng; `reference-templates-vi.md` phủ `5/5` bối cảnh `1A` kèm kiểm tra 2 đối tượng & `[Inferred]` rõ ràng | **PASS** |
| **Q4 — Ranh giới Chỉ đọc, `tdq lint` & Archify HTML** | `git status --porcelain -- hooks plugins scripts skills rules tests .github tools` trống `100%`; `0 .pyc`; `tdq lint` trên `spec`, `plan`, `research`, `qc`, `reports` đạt `0 violation(s), exit 0`; `report-drilldown.json` & `.html` qua `tdq archify verify` == `current` (tại pha hoàn tất `T3.2`) | **PASS** |
