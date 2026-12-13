# Express Quick Plan Shape (`# QUICK`)

Copy into `docs/tdq/plan/<slug>.md` for `L1` (`quick`) requests (`<= 60` lines total, zero EARS, zero `Ownership Map`, zero `Model & Effort` table). Present summary + links via [presentation-standards.md](../../tdq-qc-report/references/presentation-standards.md) in plain chat and STOP (never call `ask_question`). Escalate to `full` using [plan-template.md](plan-template.md) if `>= 2` open uncertainty branches appear.

<!-- i18n-allow: quick plan template written in default document language -->
```markdown
# QUICK — <tên việc>

Ngày: YYYY-MM-DD · Lane: quick · Brief: ../brief/<slug>.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** <1–2 câu ngắn (0 bọc code quanh đường dẫn/số): đổi gì → đạt kết quả gì>.

## Nhiệm vụ
- [ ] **T1.1** (e10m) <việc cụ thể> — Test: `<lệnh kiểm thật, cấm true/:/echo/exit 0>`
  - Chạm: `<src/file.py>` (chỉ thêm `- Sinh ra:` ở dòng riêng nếu tạo tệp mới)
  - Vị trí neo: `<file:hàm() hoặc ký hiệu đã xác nhận>`
  - Trước → Sau: `<hiện trạng> → <hành vi mới>`
  - Logic: <1–2 ý súc tích luồng xử lý và ca biên>
  - Tiêu chí: `assert <thực_tế> == <kỳ_vọng>`

## Definition of Done
- [ ] Q1 <điều kiện PASS> — `<lệnh kiểm>`
```
