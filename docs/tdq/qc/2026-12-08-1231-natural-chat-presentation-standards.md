# QC — Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục (`2026-12-08-1231-natural-chat-presentation-standards`)

Ngày: 2026-12-08 · Lane: `full` · Work kind: `build` · Mức QC: `full` · Mode: `main`

## 1. Bảng đối chiếu DoD (`Q1`–`Q6`)

| # | Tiêu chí | Kết quả | Bằng chứng đo thực tế sau chỉnh sửa cuối |
|---|---|---|---|
| **Q1** | Tài liệu chuẩn gốc `presentation-standards.md` (+ bản sao plugin) | **PASS** | `diff -u` trả `0` khác biệt (LF), đủ 3 mục `soul.md` (`When it applies`, `What to do`, `Self-check`), đủ `TDQ-PRES-1..6`, bảng dịch thuật ngữ, 5 ngữ cảnh, khối mở rộng `3–5` mục, giao thức `Layer 2a/2b`, ví dụ `RIGHT`/`WRONG`; khóa token đạt `3,196 <= 3,500` tokens. |
| **Q2** | Tích hợp 2 luật nền, 4 skill, 3 template (+ bản sao plugin) | **PASS** | `diff -rq skills plugins/tdq-workflow-agy/skills` = `0` drift; `AGENTS.md = 2,484 B <= 2,500 B`; tổng `always-on = 3,559 B <= 5,000 B`; 5 `SKILL.md` dài `32–68` dòng (`<= 100` dòng); cả 5 ngữ cảnh đều trỏ về `presentation-standards.md`. |
| **Q3** | Kiểm tra ngôn ngữ 3 tầng (`i18n_check.py`) | **PASS** | `0 Vietnamese line(s)` trên toàn bộ `10` tệp thêm/sửa (`tdq_meta_gate` kiểm `18` tệp đạt `0` lỗi). |
| **Q4** | Khóa ngân sách token, đồng bộ plugin & validate plugin | **PASS** | `token_budget.py --kiem` đạt `checked=12 findings=0` (gồm `presentation-standards.md = 3,196`, `report-template = 2,005`, `spec-template = 2,864`, `plan-template = 3,282` tokens); `sync_plugin_scripts.py --check` đạt `0 drift`; `agy plugin validate --strict` đạt `findings: []`; `PYC_COUNT=0`. |
| **Q5** | Kiểm thử hợp đồng mới & hồi quy (`muc_qc = full`) + Meta-Gate | **PASS** | TDD Red (`4 failed`) → Green (`4/4` PASS trong `tests/test_presentation_standards.py`); 9 module hợp đồng & hồi quy (`test_presentation_standards`, `test_agy_v2_budget`, `test_doc_lint_r16/r18/r19`, `test_i18n_check`, `test_tdq_log_v21_trinh_bay`, `test_tdq_timing_budget`, `test_token_budget_lock`) đạt **`101 passed, 5 skipped, 0 failed` trong `3.06s`**; `tdq_meta_gate.py` đạt **`PASS (4/4 checks, 0.06s)`** sau vòng sửa `QC1.1`. |
| **Q6** | Master Architecture Registry (`tdq archify`) | **PASS** | Cập nhật `sys_skills_qc_setup.json` & `sys_rules_core.json`, chạy `tdq archify sync-master`; `tdq archify status --json` đạt `status="current"`, `required=123`, `covered=123`, `coverage_gaps=[]`, `spine_errors=[]`. |

## 2. Nhật ký vòng sửa QC (`QC1.1`)
- **Phát hiện ở vòng QC 1:** `tdq_meta_gate.py` báo 3 lỗi `[R5]` câu dài `> 40` từ tại `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md:28` (`45` từ) và `skills/tdq-qc-report/references/report-template.md:14` (`57` từ + bản sao plugin).
- **Xử lý:** Tách câu dài thành các câu `<= 35` từ, đồng bộ gương plugin, chạy lại `token_budget.py` + `sync_plugin_scripts.py` + `tdq archify sync-master`, chạy lại toàn bộ 9 module pytest (`101 passed, 5 skipped`) và `tdq_meta_gate.py` (`PASS 4/4 checks, 0 errors`).
- **Ghi chú ngoài phạm vi:** Chạy thử `tests/test_rust_parity_mcp_budget.py` ghi nhận lỗi hạ tầng có sẵn do tệp binary cục bộ cũ từ 24/11 tại `hooks/rust/tdq-dispatch/target/release/tdq-dispatch` (đã ghi nhận tại backlog `P0-1` của báo cáo kiểm toán trước; request này không sửa mã nguồn Rust hay linter).
