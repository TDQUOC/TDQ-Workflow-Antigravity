# QC — Kiểm toán & Cải tiến Kiến trúc Tư vấn Sản phẩm Chủ động (`2026-12-10-2348-proactive-product-consulting-v25`)

Ngày: 2026-12-10 · Lane: `full` · Work kind: `investigate` · Mức QC: `ultra`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## 1. Bảng đối chiếu DoD (`QC-I1..QC-I4`)

| Tiêu chí | Kết quả | Bằng chứng kiểm chứng |
|---|---|---|
| **QC-I1** Nguồn & khảo sát thực tế 4 mũi (`w1`–`w4`) | **PASS** | Hoàn tất `w1-product-methodology.md` (12 nguồn web + 5 Archetypes + Discovery UX), `w2-codebase-token-audit.md` (đo `R13` `31,415 tok / 12 refs`, `AGENTS.md 2,484/2,500 B`, 12 bẫy `build_agy_plugin.py`, `228` dòng `timing.jsonl`), `w3-rust-gates.md` (phân tích `session_start.rs`, `protocol.rs`, `doc_lint_cmd.rs`, `plan_cmd.rs`, `state_cmd.rs`), `w4-consulting-ux.md` (nháp `AGENTS.md 2,477 B`, `ba-preview 6,790 B` strict PASS, `QC-F5`, `tdq-reviewer`). |
| **QC-I2** Phản biện chéo Red-Team & 4 kịch bản `S1`–`S4` (`w5`) | **PASS** | `w5-redteam-critic.md` kiểm chứng chéo toàn bộ trích dẫn `file:line`, bắt được 6 lỗi/mâu thuẫn nội bộ (`SessionStart --silent-on-idle`, `product-discovery.md` vượt trần `R13`, `protocol.rs:314` rớt `overwrite`, lỗ hổng quên dòng `R20-6`, nhầm `domain_id` vs `Archetype`, bẫy `tdq-reviewer` phình độ trễ ASP `28.4m`) và chạy thông suốt 4 kịch bản `S1`–`S4`. |
| **QC-I3** Kiểm chứng độc lập bởi Coordinator trên mã nguồn thật | **PASS** | Đã đọc trực tiếp `session_start.rs:350-490`, `protocol.rs:310-365`, `plugins/tdq-workflow-agy/hooks.json:1-52`, `soul.md`; chạy trực tiếp `wc -c` (`AGENTS.md=2,484 B`), `token_budget.py --kiem` (`checked=12 findings=0`), `i18n_check.py` (`0 Vietnamese line(s) in 32 file(s)`), `cargo test session_start` (`5 passed`). |
| **QC-I4** Phạm vi sạch & cổng tài liệu | **PASS** | `git status --short` chỉ chứa thay đổi dưới `docs/tdq/`; `0` tệp mã nguồn bị sửa; `0 .pyc`; `tdq lint` báo cáo đạt `exit 0`; Archify Drill-Down HTML đạt `status=current`; `tdq_meta_gate.py` đạt `PASS`. |

## 2. Kết quả kiểm tra tự động sau chỉnh sửa cuối

- `wc -c plugins/tdq-workflow-agy/rules/AGENTS.md plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` → `2,484 B` / `4,124 B` (`Σ 6,608 B`, `exit 0`).
- `python3 -B -X utf8 scripts/token_budget.py --kiem` → `checked=12 findings=0` (`exit 0`).
- `python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/` → `0 Vietnamese line(s) in 32 file(s)` (`exit 0`).
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml session_start --quiet` → `5 passed, 167 filtered out (2 suites, 0.01s)`.
- `tdq lint docs/tdq/reports/2026-12-10-2348-proactive-product-consulting-v25.md` → `exit 0`.
- `tdq archify verify --document docs/tdq/reports/2026-12-10-2348-proactive-product-consulting-v25.md --manifest docs/tdq/reports/2026-12-10-2348-proactive-product-consulting-v25.manifest.json` → `status=current`.
- `python3 -B -X utf8 scripts/tdq_meta_gate.py` + `find . -name "*.pyc" | wc -l` → `PASS` / `0 .pyc`.
