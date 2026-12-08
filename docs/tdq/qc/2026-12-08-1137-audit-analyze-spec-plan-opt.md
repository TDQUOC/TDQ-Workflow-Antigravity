# QC — Đánh giá & Tối ưu Phase Analyze, Spec và Plan (`2026-12-08-1137-audit-analyze-spec-plan-opt`)

Ngày: 2026-12-08 · Lane: `full` · Work kind: `investigate` · Mức QC: `full`

## 1. Bảng đối chiếu DoD (`QC-I1..QC-I4`)

| Tiêu chí | Kết quả | Bằng chứng kiểm chứng |
|---|---|---|
| **QC-I1** Nguồn dữ liệu & phân tích thực nghiệm (`w1-telemetry`) | **PASS** | Đo trực tiếp `225` bản ghi `docs/tdq/timing.jsonl` (`85` bản ghi v2: `73 full`, `12 quick`; `18` bản ghi `>= 2026-11-29`); benchmark trực tiếp `tdq-dispatch 2.4.0` vs `TDQ_RUST_CLI=0` (`5` lượt + `1` warmup) tại `docs/tdq/artifacts/2026-12-08-1137-audit-analyze-spec-plan-opt/w1-telemetry.md`. |
| **QC-I2** Rà soát 3 pha (`w2-analyze`, `w3-spec`, `w4-plan`) | **PASS** | Kiểm toán chi tiết `analyze`/`quick_analyze`, `spec`, và `plan` kèm trích dẫn `file:line` và phép thử live (`tdq_state.py init` fallthrough `{}`, `tdq_lsp.py check rc=3`, `tdq skill --match --files` leak, `tdq archify verify 149,377 B`). |
| **QC-I3** Kiểm chứng chéo & xếp hạng phản biện (`w5-critic`) | **PASS** | `w5-critic` đối chiếu toàn bộ số liệu `w1`–`w4` với mã nguồn & tập dữ liệu thật; bắt được sai lệch nhỏ `335s` -> `305.0s` (median `mode` pre-R17 `15` request) và hợp nhất thành 11 hạng mục P0/P1/P2 tại `w5-critic.md`. |
| **QC-I4** Phạm vi sạch & cổng tài liệu | **PASS** | `git status --short` chỉ chứa thay đổi trong `docs/tdq/`; `0` tệp mã nguồn bị sửa; `0 .pyc` phát sinh; `tdq lint` trên báo cáo đạt `exit 0`; Archify Drill-Down HTML verified `current`. |

## 2. Kết quả kiểm tra tự động sau chỉnh sửa cuối

- `tdq lint docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.md` -> `exit 0` (`R16`, `R18`, Zone 1/Zone 2 sạch).
- `tdq archify render` + `tdq archify verify` -> `status=current` (`Richness Gate` PASS).
- `py -3 -B -X utf8 scripts/tdq_meta_gate.py --files docs/tdq/brief/2026-12-08-1137-audit-analyze-spec-plan-opt.md docs/tdq/qc/2026-12-08-1137-audit-analyze-spec-plan-opt.md docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.md` -> `PASS`.
- `TDQ_LOG=0` vs `TDQ_LOG=1` kiểm chứng `tdq state get --json` (`0 B` stderr khi `TDQ_LOG=0`).
