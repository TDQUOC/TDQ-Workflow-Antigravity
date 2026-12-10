# QC — Kiểm toán Sâu & Tự Nâng cấp Kiến trúc Đa Miền TDQ-JARVIS (`2026-12-11-0022-tdq-jarvis-multidomain-v25`)

Ngày: 2026-12-11 · Lane: `full` · Work kind: `investigate` · Mức QC: `ultra`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## 1. Bảng đối chiếu DoD (`QC-I1..QC-I4`)

| Tiêu chí | Kết quả | Bằng chứng kiểm chứng |
|---|---|---|
| **QC-I1** Khảo sát mã nguồn thực chứng 4 mũi chuyên sâu (`j1`–`j4` trên `Gemini 4 Hydrogen (XHigh)`) | **PASS** | Hoàn tất `j1-domain-personas.md` (bắt 7 lỗi `B1`–`B7` + 3 lỗi toán học `R1`–`R3` làm rò âm tiết tiếng Việt trong `score_domain_pack`, thiết kế 12 gói chuẩn `schema_version: 2` + `custom-persona`), `j2-multidomain-ui.md` (quy trình chống ảo giác cho `data-analytics`, `finance-quant`, `ai-ml`, `hardware-iot`, `deep-research`, `designer` + kiến trúc `Dual-Surface Hologram`), `j3-rust-gates-qc.md` (bóc 7 bẫy `T1`–`T7` trong `pre_tool_use.rs`, `command_parser.rs`, `finish_cmd.rs`, `protocol.rs`, `doc_lint_cmd.rs` + 12 hồ sơ QC định sẵn), `j4-memory-budget-ux.md` (thiết kế `JARVIS Working Memory` `0 B` Always-On, đo ngân sách `AGENTS.md <= 2,485 B` / `R13 <= 3,500` tok, bản đồ 9 bề mặt đồng bộ 3 OS). |
| **QC-I2** Phản biện chéo Red-Team (`j5`) & Stress-test 6 kịch bản đa miền `S1`–`S6` | **PASS** | `j5-redteam-critic.md` kiểm chứng độc lập từng `file:line`, bắt và hợp nhất 11 mâu thuẫn/lỗi chéo giữa `j1`–`j4` (lệch mã domain ở `j3`, lỗi lookbehind `(?<!...)` không biên dịch được trong Rust `regex` ở `j1`, regex SĐT nuốt nhầm slug `2026-12-11-0022` ở `j4`, sai số đếm `10 B` trong nháp `AGENTS.md`, khóa cứng `test_tdq_domains.py:431`, thiếu đường dẫn `/Applications/Tailscale.app/Contents/MacOS/Tailscale` ở `tdq_doc_server.py:239`, và yêu cầu manifest 3 phần của `archify_status.rs:789` cho `--type hologram`), đồng thời chạy thông suốt 6 kịch bản `S1`–`S6`. |
| **QC-I3** Kiểm chứng độc lập bởi Coordinator trực tiếp trên máy thật | **PASS** | Chạy trực tiếp `tdq domains route` chứng minh lỗi rò âm tiết tiếng Việt (`"phân tích số liệu rồi code dashboard bảo mật"` bị `pm-ba-content` cướp điểm -> rơi về `code-build`; `"thiết kế kiến trúc hệ thống chịu tải cao"` -> `pm-ba-content: 3`, `cto: 0`); xác nhận `plugins/tdq-workflow-agy/scripts/defaults/domains` không tồn tại; chạy `token_budget.py --kiem` (`checked=12 findings=0`), `i18n_check.py` (`0 Vietnamese line(s) in 32 file(s)`), và `cargo test --locked` (`172 passed`, `0 failed`). |
| **QC-I4** Phạm vi sạch, cổng tài liệu, Archify HTML & Tailscale HTTPS | **PASS** | `git status --short` chỉ chứa tài liệu dưới `docs/tdq/`; `0` tệp mã nguồn bị sửa ngoài `docs/tdq/`; `0` tệp `.pyc`; `tdq lint` báo cáo đạt `exit 0`; Archify Drill-Down HTML đạt `status=current`; `tdq_meta_gate.py` đạt `PASS`; Tailscale Serve HTTPS trả `HTTP/2 200`. |

## 2. Kết quả kiểm tra tự động trên hệ thống

- `tdq domains route --prompt "phân tích số liệu rồi code dashboard bảo mật" --json` → xác nhận thực chứng lỗi `ambiguous_tie_fallback` (`pm-ba-content=2`, `research-rca=2`, `security=2`, `code-build=1`).
- `tdq domains route --prompt "thiết kế kiến trúc hệ thống chịu tải cao" --json` → xác nhận thực chứng lỗi định tuyến nhầm `pm-ba-content` (`cto=0`, `pm-ba-content=3`).
- `test ! -d plugins/tdq-workflow-agy/scripts/defaults/domains` → `PLUGIN_DOMAINS_MISSING=VERIFIED`.
- `python3 -B -X utf8 scripts/token_budget.py --kiem` → `checked=12 findings=0` (`exit 0`).
- `python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/` → `0 Vietnamese line(s) in 32 file(s)` (`exit 0`).
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet -- --test-threads=4` → `172 passed (3 suites, 5.38s)`.
- `tdq lint docs/tdq/reports/2026-12-11-0022-tdq-jarvis-multidomain-v25.md` → `exit 0`.
- `tdq archify verify --document docs/tdq/reports/2026-12-11-0022-tdq-jarvis-multidomain-v25.md --manifest docs/tdq/reports/2026-12-11-0022-tdq-jarvis-multidomain-v25.manifest.json` → `status=current`.
- `python3 -B -X utf8 scripts/tdq_meta_gate.py` + `find . -name "*.pyc" | wc -l` → `PASS` / `0 .pyc`.
