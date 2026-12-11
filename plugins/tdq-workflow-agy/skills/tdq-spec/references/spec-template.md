# The spec shape

Copy the block into `docs/tdq/spec/<slug>.md` and fill in every section (for `Work kind: investigate`, waive `§2b`, Archify BA preview, and R14 numeric baselines and state why). Keep **Zone 1** (`Tóm tắt dễ hiểu`, `§1`, `§2c`, `§3d`) in natural user-friendly prose (`R18`: `<= 60` words/bullet, `<= 3` backticks/100w, `0` raw file paths/flags/functions) and place all technical details in **Zone 2** (`§2`, `§2b`, `§3`, `§3b`, `§3c`, `§4`, `§5`, `§6`). <!-- i18n-allow: canonical Zone 1 heading -->

<!-- i18n-allow: spec template written in the default document language -->
````markdown
# SPEC — <tên việc>

Ngày: YYYY-MM-DD · Bản: 1.0 · Brief: ../brief/<slug>.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build | investigate · Domain: <id> · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** <2–3 câu (<= 120 từ, <= 35 từ/câu, 0 bọc code quanh số hay đường dẫn): trước vướng gì → nay sửa gì → kết quả thật>.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 1c. Hoàn chỉnh MVP
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi
- Mục tiêu: <1–3 câu, đo được>
- Trong phạm vi: <gạch đầu dòng>
- NGOÀI phạm vi: <gạch đầu dòng văn xuôi tự nhiên tóm tắt `Mặt LOẠI` của brief — 0 đường dẫn, tên hàm hay cờ lệnh thô; chi tiết kỹ thuật đặt ở §3>

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ/BỎ | <lý do> |
| Interview | CÓ/BỎ | <lý do> |
| QC độc lập (agent) | CÓ/BỎ | <lý do> |

## 1c. Hoàn chỉnh MVP
Archetype: <A1..A5 | non-code: domain-contract>
| ID | Hạng mục | Trạng thái | Lý do / Tiêu chí | Đối chiếu |
|---|---|---|---|---|
| M1 | <lõi + phục hồi/an toàn> | BẮT BUỘC | <tiêu chí> | §2#1 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | | | |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| <tên ngắn> | `<đường/dẫn | bảng/màn hình>` | <tên module khác, hoặc "không"> | <số ở §2> <!-- i18n-allow: canonical spec section names --> |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Core as Thành phần xử lý
    participant Store as Lưu trữ
    User->>Core: Gửi yêu cầu
    Core->>Store: Đọc/Ghi dữ liệu
    Store-->>Core: Kết quả
    Core-->>User: Phản hồi
```

HTML Trước/Sau theo [Archify BA](archify-ba.md) là nội dung chính (`Hiện trạng: chưa có` nếu dựng mới); bảng dưới chỉ bổ trợ:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng thực thi | <luồng cũ> | <luồng mới> |
| Thành phần chạm | <cũ> | <mới> |
| Điểm nghẽn | <vướng mắc> | <cải thiện đo được> |

## 3. Cách tiếp cận & lý do
- Chọn: <cách làm> — Vì: <lý do / nguồn>
- Đã loại: <phương án> — Vì: <lý do>

## 3b. Năng lực & công cụ
Phán quyết chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First (liệt kê các mục `DÙNG` + 1 dòng tóm tắt `NỀN/KHÔNG` dẫn về Brief).

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| <tên> | <user\|project\|plugin:x\|built-in> | DÙNG | <đầu ra hoặc task nào> |
| Đã xét <N> skill khác | user/plugin/built-in | NỀN/KHÔNG | khác lĩnh vực (chi tiết trong Brief `../brief/<slug>.md`) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Từng bước (Step-by-step):** 1) Khởi tạo & đọc đầu vào; 2) Xử lý chính & rẽ nhánh; 3) Tổng hợp & trả kết quả.
- **Độ phức tạp / Hợp đồng:** Time $O(\dots)$, Space $O(\dots)$ (phi code: Grain/JOIN | 5 UI states | FSM timing).
- **Ca góc hiểm:** <đầu vào rỗng/null, timeout/lỗi dữ liệu & phục hồi an toàn>.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** <1 ví von trực quan>.
- **Thuật ngữ:** <Khái niệm A>: <giải thích 1 câu>.

## 4. Yêu cầu bắt buộc
- Log service bật mặc định (ISO-8601 stderr), tắt qua `TDQ_LOG=0` (bỏ nếu không có runtime).
- Không placeholder/TODO stub; eval opt-in; mỗi thành phần có unit test chạy được bằng một lệnh; bám `rules/lang-*.md`.

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`, hoặc ghi `không chạm dòng nào — <lý do>`).
- <nguyên văn dòng luật> — chạm ở <file/hàm>

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|

## 6. QC & Definition of Done
Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | | | <số đo hoặc —> | <phương án hoặc —> |

DoD: <điều kiện đủ để tuyên bố xong; thêm `tdq_vision_diff.py` nếu đổi UI/HTML>.

## 7. Câu hỏi còn mở
(Phải RỖNG — còn câu hỏi thì quay lại `analyze`.)
````

## Mode Notes
- **Chat Presentation Gate:** When presenting the approved-ready spec in chat, follow `../../tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES-1..6`: BLUF lead, jargon-free Layer 1, Mermaid diagram, 3–5 numbered expansion topics above Layer 3 links, and two-layer drill-down on follow-up).
- `build` software specs (`>= 2026-12-12` or `## 1c.`): enforce `§1c` `R20` (`A1..A5`, safety row, never CRUDL on `A2..A4`) + `ba-preview` ([archify-ba.md](archify-ba.md)); `0 (greenfield)` counts as R14 baseline; non-code/`investigate` waives CRUDL & accepts domain `§1b`/`§2b`/`§1c`.
- Ground `§2b` via `LSP` / `Grep` / `Graphify` and measure R14 baselines first; `R19` requires `§1b` (`Research` and `Interview` rows with `CÓ`/`BỎ` <!-- i18n-allow --> + concrete reason) and empty `§7` (disambiguate open items in `analyze` before presenting).
- Present a natural Zone-1 summary + Mermaid diagram + clickable `file:///` AND live Tailscale/LAN HTTP URL (`tdq doc url`) side by side for every `.md`/`.html` file in a plain chat turn (zero `ask_question` popup).
