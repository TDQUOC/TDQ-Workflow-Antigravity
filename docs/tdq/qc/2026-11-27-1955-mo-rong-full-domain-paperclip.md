# QC — Phân tích khả năng mở rộng nhiều nhánh và full 12 vai trò từ Paperclip cho TDQ Workflow

> **Tóm tắt dễ hiểu:** Toàn bộ năm cổng hoàn thành mức ultra và vòng phản biện độc lập từ subagent kiểm chứng đều đạt sạch không lỗi. Mười tám bằng chứng trích dẫn khớp tuyệt đối với mã nguồn trên đĩa, không có file mã nguồn nào bị thay đổi ở cả hai kho, báo cáo đạt chuẩn trình bày và bản đồ Archify HTML đã xác minh đồng bộ.

## Dev Behavior QC Card
- Auto Meta-Gate: PASS
- Luồng đổi: Từ tình trạng chưa rõ độ chín của 12 vai trò Paperclip và giới hạn của 4 Domain Pack TDQ, hoàn thành khảo sát đọc-chỉ 2 kho + tra cứu Marketplace (`3c`) + mô phỏng 12 pack trong RAM, chốt phân tầng 3 nhóm (6 mở sạch / 4 ghép Skill-MCP ngoài / 2 giữ ngoài qua Bridge) và lộ trình 3 pha an toàn.
- Chạy thử thật (Before → After + Bằng chứng tươi): `evidence.jsonl` `18/18` khớp biên dòng trên đĩa (`missing=0`); mô phỏng 12 pack (`11/12` câu chuẩn, `devops` thua `ops-checklist` `5` vs `6`; `1/6` câu giao thoa hòa điểm rơi `code-build`); `tdq-qc-tester` độc lập đạt `PASS` (`5/5` L2 checks, `RED_TEAM_FINDINGS: None`); `doc_lint.py` `0` vi phạm; `tdq_archify.py verify` trả `status=current`; `git diff` mã nguồn rỗng ở cả 2 kho.
- Rủi ro còn lại: Đây là nghiên cứu tĩnh và tra cứu catalog tại thời điểm hiện tại (`work_kind=investigate`), chưa cài đặt plugin Marketplace lên máy cá nhân và chưa sửa code thật.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | `QC-I1` Grounding tự động (`L1/L4`) | Script Python kiểm `evidence.jsonl` (`18` dòng), biên dòng đĩa và `cited` `[EV]` | `ev_total=18`, `cited=17`, `missing=0`, `0` placeholder | PASS |
| Q2 | `QC-I2` Đối chiếu nguyên văn (`L2`) | `tdq-qc-tester` độc lập (`887d6132`) kiểm 5 điểm nguồn cốt lõi | `5/5 verified` (`constants.ts`, `agent-permissions.ts`, `tdq_domains.py`, `pre_tool_use.rs`, `mcp_policy.py`) | PASS |
| Q3 | `QC-I3` Red-Team độc lập (`ultra`) | `tdq-qc-tester` độc lập phản biện `H1`–`H4`, phản ví dụ và ranh giới | `VERDICT: PASS`, `RED_TEAM_FINDINGS: None` | PASS |
| Q4 | `QC-I4` Độ phủ 12 vai trò, nhãn tin cậy & `doc_lint` | `py -3 -X utf8 scripts/doc_lint.py` trên report, matrix, QC | Phủ đủ `12/12` vai trò, rõ `Verified`/`Inferred`, `0 violation(s)` | PASS |
| Q5 | Bảo toàn mã nguồn & Archify HTML báo cáo | `git -C paperclip status --porcelain`, `git diff --name-only dev`, `tdq_archify.py verify` | `0` file mã nguồn sửa ở cả 2 repo; Archify HTML `status=current`, `valid=true` | PASS |

## Bằng chứng
### Q1 & Q5
```text
QC_I1_AND_SCOPE_PASS: ev_total=18 cited=17 missing=0 source_diff=0
status=current · valid=true · document_digest=8ffbb77733bab14aa9fd7dc16fe64b06dfb64f7de1675a546b8380fc53c9323c
```

### Q2 & Q3 (`tdq-qc-tester` 887d6132)
```text
VERDICT: PASS
L2_CHECKS: 5/5 verified
RED_TEAM_FINDINGS: None
```

## Lệch spec chờ duyệt
không có

## Kết luận
PASS toàn bộ (`5/5` DoD mức `ultra`, `tdq-qc-tester` độc lập xác nhận `PASS`).
