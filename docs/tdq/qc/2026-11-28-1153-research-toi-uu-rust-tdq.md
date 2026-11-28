# QC — Phân tích và nghiên cứu tích hợp thêm vào Rust cho TDQ-Workflow

Ngày: 2026-11-28 · Plan: ../plan/2026-11-28-1153-research-toi-uu-rust-tdq.md (Vòng 1 · `muc_qc=full` · `work_kind=investigate`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Dev Behavior QC Card

- Auto Meta-Gate: PASS (2/2 checks, 0.21s)
- Luồng đổi: Request nghiên cứu chỉ đọc (`work_kind=investigate`); không thay đổi hành vi runtime sản phẩm, xuất bộ bằng chứng 4 trục (`evidence.jsonl`, `bench-cli.json`), báo cáo đề xuất phân Giỏ 0/1/2/3 và sơ đồ tương tác Archify HTML.
- Chạy thử thật (Before → After + Bằng chứng tươi): Đối chiếu 52/52 mã `[EV-A1-01]`..`[EV-A4-13]` tồn tại thực trên đĩa và khớp trích dẫn L2 (5/5 spot-check trực tiếp); 26/26 kịch bản CLI benchmark đo trên Windows x64 + `cProfile` (`76,44M` calls); `doc_lint.py --pair` exit 0; `doc_lint.py` báo cáo exit 0 (`R16 -> 0`); `tdq_archify.py verify` `status=current`, `valid=true` (exit 0); `tdq_meta_gate.py` `PASS (2/2 checks, 0.21s)`; `git status --porcelain` xác nhận 0 tệp sửa ngoài `docs/`.
- Rủi ro còn lại: Số đo độ trễ thực hiện trên 1 máy Windows x64 (tỷ lệ tăng tốc trên macOS/Linux và tần suất gọi/request mang nhãn `Inferred`); các đề xuất mở rộng Rust chỉ là kế hoạch khuyến nghị, chưa biên dịch hay thay đổi mã nguồn.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Bằng chứng 4 giả thuyết H1–H4 có mã `[EV-xxx]` hợp lệ (`QC-I1`) | Kiểm tự động tập ID trích dẫn trong báo cáo đối chiếu `evidence.jsonl` + quét placeholder `TBD/TODO/FIXME` | `cited=52/52`, `orphan=0`, `placeholders=0` | PASS |
| Q2 | 100% đường dẫn `file:line` tồn tại và khớp nguồn (`QC-I2`) | Kiểm tồn tại tệp + biên dòng `1 <= start <= end <= nlines` trên 52/52 bản ghi + 5 spot-check L2 trực tiếp | `disk_verified=52/52`, `L2_spot_checks=5/5` | PASS |
| Q3 | Benchmark chuẩn hóa (>= 12 lệnh) + Giỏ 1/2/3 + 2 hướng đóng gói + danh sách giữ Python | Kiểm `bench-cli.json` và đối chiếu đủ 6 mục bắt buộc trong báo cáo | `benchmarks=26` (`>= 12`), đủ Giỏ 1/2/3, Phương án A/B và 13 script giữ lại ở Python | PASS |
| Q4 | Phản biện rủi ro (`QC-I3`) & gắn nhãn tin cậy chuẩn (`QC-I4`) | Kiểm §6 phản biện (5 phản ví dụ/rủi ro) và nhãn `Verified`/`Inferred` trong báo cáo | `Verified=28`, `Inferred=11`, `Unverified=0`; 5 phản biện rõ biện pháp khóa cứng | PASS |
| Q5 | Chuẩn tài liệu `doc_lint` & khóa chỉ đọc ngoài `docs/` | `py -3 -X utf8 scripts/doc_lint.py --pair ...`, `doc_lint.py` báo cáo, `git status --porcelain` | `PAIR_RC=0`, `REP_RC=0` (`0` vi phạm), 100% tệp thay đổi nằm trong `docs/` | PASS |
| Q6 | Archify HTML hợp lệ & cổng chất lượng tự động (`Auto Meta-Gate`) | `py -3 -X utf8 scripts/tdq_archify.py verify ...` và `py -3 -X utf8 scripts/tdq_meta_gate.py` | `status=current`, `valid=true` (`exit 0`); `Auto Meta-Gate: PASS (2/2 checks, 0.21s)` | PASS |
| QC-I1 | Bằng chứng & không có placeholder (`L1/L4`) | Script kiểm `evidence.jsonl` và báo cáo | 52/52 mã hợp lệ, 0 mồ côi, 0 placeholder | PASS |
| QC-I2 | Đối chiếu trích dẫn nguồn trực tiếp trên đĩa (`L2`) | Kiểm biên dòng 52/52 tệp + đọc kiểm 5 đoạn neo chính (`tdq_hook_launcher.mjs`, `command_parser.rs`, `tdq_state.py`, `tdq_transcript.py`, `test_build_portable.py`) | 52/52 hợp lệ biên dòng, 5/5 khớp chính xác hàm/hằng mục tiêu | PASS |
| QC-I3 | Phản biện rủi ro & ngoại lệ | Rà soát §6 báo cáo và phản biện ở cả 4 shard `axis1`–`axis4` | Đủ 5 phản biện phản ví dụ (sàn Windows 7,5 ms, bẫy lỗi Python, cross-OS skew, trần `161/161`, false-negative guard) | PASS |
| QC-I4 | Gán nhãn tin cậy chuẩn | Kiểm phân bổ nhãn trên toàn báo cáo và 4 shard | Mọi phát hiện lớn đều gắn `Verified` (số đo/đĩa) hoặc `Inferred` (ước tính đa OS/tần suất) | PASS |
| QC-F1 | Auto Meta-Gate (chế độ `investigate`, 0 tệp ngoài `docs/`) | `py -3 -X utf8 scripts/tdq_meta_gate.py` | `Auto Meta-Gate: PASS (2/2 checks, 0.21s)` (miễn `tron-bo` code theo `investigate-mode.md` vì 0 tệp ngoài `docs/`) | PASS |
| QC-F2 | Hồi quy vùng chạm | `git status --porcelain` | `KHÔNG ÁP DỤNG — không sửa file code` (chỉ thêm tài liệu dưới `docs/tdq/`) | PASS |
| QC-F3 | Ràng buộc kiến trúc Spec §5 (`docs/kien-truc.md`) | Đối chiếu 3 bất biến (`hooks->scripts`, đơn chủ ghi `tdq_state.py`, `skills/` chỉ gọi lệnh) + tương thích 2 host + Python fallback | 100% đề xuất tôn trọng đủ bất biến (tách đọc `state-get` khỏi nhánh ghi; Python shim fallback `TDQ_RUST_CLI=0`) | PASS |
| QC-F4 | Clean code | Kiểm phạm vi chỉnh sửa `git status --porcelain` | `KHÔNG ÁP DỤNG — không sửa file code` | PASS |

## Bằng chứng

### Q1–Q4 (`QC-I1`, `QC-I2`, `QC-I3`, `QC-I4`)

```text
Q1 PASS: cited=52/52 orphan=0 placeholders=0
Q2 PASS: disk_verified=52/52 L2_spot_checks=5/5
Q3 PASS: benchmarks=26 all_required_sections=True
Q4-report PASS: tags={'Verified': 28, 'Single-source': 0, 'Inferred': 11, 'Unverified': 0}
```

### Q5 (`doc_lint` & khóa chỉ đọc ngoài `docs/`)

```text
[2026-11-28T12:33:43] doc_lint: pairing 2026-11-28-1153-research-toi-uu-rust-tdq.md ↔ 2026-11-28-1153-research-toi-uu-rust-tdq.md
PAIR_RC=0
[2026-11-28T12:33:43] doc_lint: lint 1 file: 2026-11-28-1153-research-toi-uu-rust-tdq.md
[2026-11-28T12:33:43] doc_lint: R16 2026-11-28-1153-research-toi-uu-rust-tdq.md → 0 finding(s)
[2026-11-28T12:33:43] doc_lint: done — 0 violation(s) total, exit 0
REP_RC=0
git status --porcelain: 0 file ngoài docs/
```

### Q6 (`tdq_archify.py verify` & `Auto Meta-Gate`)

```text
[2026-11-28T12:33:44] archify_artifacts: checked manifest status=current reasons=0
binding.status=current, binding.valid=true, manifest.status=current
ARCHIFY_RC=0
[2026-11-28T12:33:56+07:00] tdq_meta_gate: doc_lint: checked 10 file(s), errors=0
[2026-11-28T12:33:56+07:00] tdq_meta_gate: git_co_author: errors=0
Auto Meta-Gate: PASS (2/2 checks, 0.21s)
META_RC=0
```

## Lệch spec chờ duyệt

không có

## Kết luận

PASS toàn bộ — 6/6 hạng mục DoD (Q1–Q6), 4/4 cổng bằng chứng nghiên cứu (`QC-I1`–`QC-I4`) và các kiểm tra nền (`QC-F1`–`QC-F4` theo chế độ chỉ đọc `investigate`) đều đạt PASS ở Vòng 1 với 0 lỗi.
