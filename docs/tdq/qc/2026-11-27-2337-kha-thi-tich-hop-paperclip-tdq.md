# QC — Nghiên cứu khả thi mở request tích hợp phần tương thích từ Paperclip vào TDQ Workflow

Ngày: 2026-11-28 · Plan: ../plan/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Toàn bộ năm hạng mục nghiệm thu mức đầy đủ đã đạt sạch không có ngoại lệ. Mười chín bằng chứng kiểm tra khớp tuyệt đối với mã nguồn thật và nguồn web. Không có tệp mã nguồn nào bị chỉnh sửa ở cả hai kho. Báo cáo vượt qua kiểm tra lỗi và bản đồ trực quan đã xác minh đồng bộ.

## Dev Behavior QC Card
- Auto Meta-Gate: PASS (2/2 checks, 0.21s)
- Luồng đổi: Từ yêu cầu đánh giá khả thi tích hợp các phân hệ còn lại của Paperclip cùng lộ trình Domain Pack `Pha A–C` vào TDQ `v0.108.0`, hoàn tất khảo sát đọc-chỉ hai kho + tra web GitHub/Antigravity/Marketplace tới `2026-11-28`, hợp nhất `19` bằng chứng vào `evidence.jsonl`, phân loại `12` ứng viên theo ràng buộc `2a` (`5` tích hợp ngay bằng Python stdlib / `3` tách đợt / `4` loại bỏ) và đề xuất Wave 1 tách rời `4` task không đụng file nóng.
- Chạy thử thật (Before → After + Bằng chứng tươi): `QC_I1_I2_PASS` xác nhận `19/19` `[EV]` tồn tại trong `evidence.jsonl`, `19/19` trích dẫn khớp chính xác biên dòng và token trích dẫn trên đĩa (`missing=0`, `0` placeholder); sửa kịp `2` độ lệch biên dòng do `L2` phát hiện (`d7bb159f2635` ở `prompt-injection-prevention.ts:79-132` và `938c1c11b2bc` ở `evals.md:1-60`); `doc_lint.py` qua `7/7` tệp với `0 violation(s)`; `tdq_archify.py verify` trả `status=current`, `valid=true`; `git diff` mã nguồn rỗng ở cả `TDQ-Workflow-Antigravity` lẫn `paperclip`.
- Rủi ro còn lại: Đây là nghiên cứu tĩnh và tra cứu Marketplace mức `muc_qc=full` (`4a`, không chạy `tdq-qc-tester` độc lập), chưa cài plugin lên máy cá nhân và hiệu lực runtime của `5` hạng mục đề xuất cần xác nhận bằng bộ test thật khi mở request `feature`.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | `QC-I1` Grounding tự động (`L1/L4`) | Script Python kiểm `evidence.jsonl` (`19` dòng), biên dòng đĩa và `[12-hex]` trên `report.md`, `s4.md`, `integration-candidate-matrix.md` | `ev_total=19`, `cited=19`, `missing=0`, `0` placeholder | PASS |
| Q2 | `QC-I2` Đối chiếu nguyên văn (`L2`) | Script + đọc nguyên văn kiểm `19/19` đoạn mã nguồn TDQ/Paperclip & web research | `l2_verified=19/19` (đã sửa `d7bb159f2635` và `938c1c11b2bc` khớp biên dòng) | PASS |
| Q3 | `QC-I3` Kiểm chứng `H1`–`H4` & phản chứng | Kiểm tra phản chứng `test_tdq_domains.py`, `test_tdq_ccr.py` (`.raw` lossless), `test_rust_dispatch_parity.py` (`23` mã) + `tdq_meta_gate.py` | Đủ `4` kết luận rõ ranh giới giữ/tách/loại; `Auto Meta-Gate: PASS` | PASS |
| Q4 | `QC-I4` Ma trận 3 nhóm, tin cậy & `doc_lint` | `py -3 -X utf8 scripts/doc_lint.py` trên báo cáo, ma trận, `research` và `s1`–`s4` | Đủ `12` ứng viên `3` nhóm, gắn nhãn `Verified`, `0 violation(s)` | PASS |
| Q5 | Bảo toàn mã nguồn & Archify HTML | `git diff --name-only dev`, `git -C paperclip status --porcelain`, `tdq_archify.py verify` | `0` file mã nguồn sửa ở cả 2 kho; Archify HTML `status=current`, `valid=true` | PASS |

## Bằng chứng
### Q1 & Q2 (`QC-I1` + `QC-I2`)
```text
QC_I1_I2_PASS: ev_total=19 cited=19 l2_verified=19/19 missing=0 placeholders=0 non_docs_diff=0 paperclip_dirty=0
```

### Q3, Q4 & Q5 (`tdq_meta_gate`, `doc_lint`, `tdq_archify`)
```text
Auto Meta-Gate: PASS (2/2 checks, 0.21s)
doc_lint: lint 7 file -> done — 0 violation(s) total, exit 0
status=current · valid=true · document_digest=f502f2a9b11bd91698ccd3fe54d996568316b6e85879b94543fb208edf6f3f8f · manifest_digest=c792700e87fc8371a6a14519f92412c3f3e6bef37f0606953901f585d187fae5
```

## Lệch spec chờ duyệt
không có

## Kết luận
PASS toàn bộ (`5/5` DoD mức `full`, `19/19` bằng chứng khớp đĩa).
