# The spec shape

Copy into `docs/tdq/spec/<slug>.md` (waive `§2b`, Archify BA, and R14 baselines for `investigate`). Keep **Zone 1** (`Tóm tắt dễ hiểu`, `§2c`, `§3d`) in plain prose (`R18`) and **Zone 2** (`§1` scope boundaries, `§2..§6`) for technical specs. <!-- i18n-allow: canonical Zone 1 heading -->

<!-- i18n-allow: spec template written in the default document language -->
````markdown
# SPEC — <tên việc>

Ngày: YYYY-MM-DD · Bản: 1.0 · Brief: ../brief/<slug>.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build | investigate · Domain: <id> · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, <= 3/100w backtick, 0 đường dẫn/hàm/cờ thô): trước → sửa → kết quả>.

## 1. Mục tiêu & phạm vi
- Mục tiêu: <1–3 câu, đo được>
- Trong phạm vi: <phạm vi & vùng chạm kỹ thuật>
- NGOÀI phạm vi: <tóm tắt `Mặt LOẠI` & ranh giới loại trừ>

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ/BỎ | <lý do> |
| Interview | CÓ/BỎ | <lý do> |
| PRE-SPEC-UX-AUDIT | CÓ/BỎ | <verdict> |
| QC độc lập (agent) | CÓ/BỎ | <lý do> |

## 1c. Hoàn chỉnh MVP
Archetype: <A1..A5 | non-code: domain-contract>
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | <lõi + an toàn> | INCLUDED | <Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI> <điều kiện>, PHẢI <kết quả> | Example-GWT / Property / Metric | §2#1 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | | | |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| <tên> | `<đường/dẫn>` | <module / không> | <số §2> |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    User["Người dùng"] --> Core["Xử lý chính"] --> Store["Lưu trữ"]
    Core --> User
```
HTML [Archify BA](archify-ba.md) là chính (tùy chọn bảng 1 dòng Trước/Sau):
| Khía cạnh | Trước | Sau |
|---|---|---|
| Luồng chính | <cũ> | <mới> |

## 3. Cách tiếp cận & lý do
- **Delta:** `NEW <cap>` | `MODIFIES <cap>`
- **Drivers:** <bối cảnh & ràng buộc>
- **Options & Outcome (MADR-lite):** Chọn `<A>` (loại `<B>` vì `<lý do>`) — `<cơ sở>`
- **Consequences:** <đánh đổi & điểm cập nhật>

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; ưu tiên MCP-First.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| <tên> | <plugin:x\|user\|built-in> | DÙNG | <task/đầu ra> |
| Khác (<N>) | user/plugin/built-in | NỀN/KHÔNG | khác lĩnh vực (xem Brief) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước:** 1) Đọc đầu vào; 2) Xử lý & rẽ nhánh; 3) Trả kết quả.
- **Hợp đồng:** Time $O(\dots)$, Space $O(\dots)$ · **Ca góc hiểm:** <biên lỗi & phục hồi>.

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| `<state/input>` | `<guard>` | `<output>` | `<safe-fail>` |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** <1 ví von trực quan>. · **Thuật ngữ:** <Khái niệm>: <1 câu>.

## 4. Yêu cầu bắt buộc
- Tuân thủ `K-3` (`<= 50` LOC/fn, `TDQ_LOG=0`, fail-closed, red→green TDD); bổ sung delta riêng nếu có.

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md` (hoặc `không chạm K-x — <lý do>`):
- `K-1..K-5` — chạm ở `<file/module>`

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|

## 6. QC & Definition of Done
Ngưỡng số có đơn vị (`ms/%/MB/B/s/tok/lines`) phải có `Đo trước` & `Dự phòng` (R14; miễn `INV`).
| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | | | <số đo> | <phương án> |

DoD: <điều kiện đủ; `tdq_vision_diff.py` nếu đổi UI/HTML>.

## 7. Câu hỏi còn mở
(RỖNG — còn câu hỏi thì quay lại `analyze`.)
````

## Mode Notes
- **Chat Gate:** Present per `../../tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES-1..6`) with side-by-side `file:///` and `tdq doc url` links (`0` `ask_question`).
- **SDD2 (`>= SDD2_MOC`):** `build` `A2`/`A4` specs require `>= 1` `INCLUDED` row (`IF/NẾU` or `WHILE/KHI ĐANG` + Oracle) and `PRE-SPEC-UX-AUDIT` in `§1b`; render via [archify-ba.md](archify-ba.md). <!-- i18n-allow -->
- Ground `§2b` via `LSP`/`Grep`/`Graphify`, measure R14 baselines first, and keep `§7` empty (`R19`).
