# BRIEF — Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục cho TDQ-Workflow

Ngày: 2026-12-08 · Slug: `2026-12-08-1231-natural-chat-presentation-standards` · Lane: `full` · Work kind: `build`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> "note lại vào proejct và commit và mở request xử lí trước giúp tôi là thay vì tôi phải soạn tin 'giải thích lại cho tự nhiên hơn dễ hiểu hơn giúp tôi đi' thì có thể handle update tdq-workflow sẽ tự động xử lí từ report thuần thành như này thay vì để tôi phải nhắn, hãy resreach tạo ra những chuẩn để bổ sung cho các trình bày của tdq-workflow giúp tôi, và có mở rộng ở dưới là muốn hiểu thêm mục .. ,... thì nhắn Agent sẽ giải thích thêm"

- **Mục tiêu:** Nghiên cứu các chuẩn truyền đạt quốc tế (ISO 24495-1, BLUF/Pyramid Principle, Progressive Disclosure UX) và bổ sung bộ chuẩn trình bày vào hệ thống Luật, Skill và Template của TDQ-Workflow để Agent tự động chuyển đổi tài liệu kỹ thuật thành lời trình bày tự nhiên, dễ hiểu trong chat ở tất cả các pha chính, kèm khối 3–5 mục gợi ý mở rộng ở cuối tin nhắn.
- **Ràng buộc:** Không sửa mã nguồn linter Python/Rust (tập trung bổ sung bộ Luật, Skill, Template, khóa ngân sách token, test hợp đồng và đồng bộ Master Registry); giữ `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, mỗi file reference `<= 3,500` tokens, `0` lỗi `i18n_check.py`, và đồng bộ `0 drift` giữa `skills/` và `plugins/tdq-workflow-agy/skills/`.

## Hiểu & kiến thức
- **Nghiên cứu chuẩn hóa:** Đã lưu tổng hợp phân tích mã nguồn (B1) và 3 truy vấn nghiên cứu web chuyên sâu qua Tavily (B2) tại `docs/tdq/research/2026-12-08-1231-natural-chat-presentation-standards.md`.
- **Bảng vùng chạm:**

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `skills/tdq-qc-report/references/presentation-standards.md` (+ bản sao plugin) | Grep `skills/` & `docs/tdq/token-budget.json` | File chuẩn mới (Single Source of Truth theo `soul.md` Principle 3: 6 chuẩn trình bày, quy trình chuyển đổi 4 bước, bảng dịch thuật ngữ, khuôn mở rộng 3–5 mục, ví dụ Đúng/Sai) |
| `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md` | Grep `rules/` & `tests/test_agy_v2_budget.py` | Gắn chuẩn trình bày tự nhiên + khối mở rộng ở cấp luật nền (`AGENTS.md <= 2,500 B`) |
| `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/SKILL.md` (+ bản sao plugin) | Grep `skills/` & `diff -rq` | Gắn yêu cầu chuyển đổi tự nhiên & khối mở rộng vào cổng trình bày của cả 5 ngữ cảnh (`quick`, `spec`, `plan`, `report`, `investigate`) |
| `skills/{tdq-qc-report/references/report-template,tdq-spec/references/spec-template,tdq-plan/references/plan-template}.md` (+ bản sao plugin) | Grep `references/` | Cập nhật hướng dẫn bước trình bày chat để nạp `presentation-standards.md` |
| `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `scripts/defaults/token-budget.json` | Grep `token_budget.py` | Cập nhật khóa token & SHA-256 cho file reference mới và các template đã chỉnh |
| `tests/test_presentation_standards.py` | Grep `tests/test_agy_v2_budget.py` | Khóa hợp đồng cấu trúc `soul.md`, 6 chuẩn trình bày, đồng bộ 2 cây skill và giới hạn ngân sách |
| `docs/tdq/models/registry/nodes/{sys_skills_qc_setup,sys_rules_core}.json` + `docs/architecture/` | Grep `registry/nodes/` | Đồng bộ Master Architecture Portal (`0 coverage_gaps`, `0 spine_errors`) |

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Lý do / Vai trò |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | `NỀN` | Điều phối luồng Deep Path (`analyze` → `spec` → `plan` → `implement` → `qc` → `report`) |
| `tdq-spec` | `plugin:tdq-workflow-agy` | `NỀN` | Lập Spec kèm Archify BA Preview |
| `tdq-plan` | `plugin:tdq-workflow-agy` | `NỀN` | Lập kế hoạch thực thi và kiểm tra sóng |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Kiểm định QC và xuất báo cáo cuối |
| `agy-customizations`, `run-workflow`, `google-antigravity-sdk`, `migrate-workflows` | `builtin`/`plugin` | `KHÔNG` | `khác lĩnh vực` |

### Phạm vi đã chốt
- Mặt CHỌN: Chuẩn trình bày tự nhiên tự động và khối gợi ý mở rộng 3–5 mục đánh số áp dụng cho tất cả các lượt trình bày chính trong TDQ (luồng nhanh Express, đặc tả Spec, kế hoạch Plan, báo cáo Report và điều tra Investigate); cập nhật đồng bộ bộ Luật, Skill, Template, khóa ngân sách token, kiểm thử hợp đồng và Bản đồ Kiến trúc Tổng thể.
- Mặt LOẠI: Không chỉnh sửa mã nguồn bộ kiểm lỗi Python hay Rust và không tạo thêm lệnh kiểm tra dòng lệnh mới; không áp dụng bắt buộc khối mở rộng cho các câu hỏi đáp ngắn thông thường ngoài luồng TDQ; không cài đè trực tiếp thư mục cấu hình cá nhân ngoài kho dự án trong lượt xây dựng này.
- Bối cảnh: Kho nguồn TDQ-Workflow v2.4.0 trên macOS arm64; giữ ngân sách ngữ cảnh luôn nạp dưới 5.000 byte và mỗi tài liệu tham chiếu dưới 3.500 token; kiểm định chất lượng mức full.
- Mức đầu tư suy ra: `vừa` — tập trung hoàn thiện lớp Luật, Skill, Template, khóa token và kiểm thử hành vi để phát huy hiệu quả ngay mà không đụng lõi biên dịch đa hệ điều hành.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Tổng hợp chuẩn ISO 24495-1, BLUF/Pyramid Principle và Progressive Disclosure UX qua Tavily |
| Interview | CÓ | Đã chốt phạm vi 5 ngữ cảnh, mức độ chỉ cập nhật Luật/Skill/Template, kiểu mở rộng 3–5 mục và mức QC full |
| QC độc lập (agent) | BỎ | Người dùng chọn mức QC full (chạy đủ DoD, bộ test hồi quy và kiểm thử vùng chạm) |

## Hỏi đáp
- **2026-12-08T12:34:03+07:00 (`ask_question`):**
  - Phạm vi áp dụng: `Tất cả các lượt trình bày chính trong TDQ (Express quick, Spec, Plan, Report và Investigate)`
  - Mức độ tự động hóa: `Chỉ bổ sung vào bộ Luật, Skill và Template (không sửa code linter Python/Rust, triển khai nhanh nhất)`
  - Kiểu khối mở rộng: `3-5 mục đánh số (1, 2, 3...) gắn trực tiếp với nội dung vừa nói; nhắn số mục thì giải thích dễ hiểu trước, hỏi kỹ thuật mới mở tên tệp/hàm`
  - Mức QC (`muc_qc`): `full — kiểm đủ tiêu chí hoàn thành, toàn bộ kiểm thử hồi quy và kiểm thử luồng thay đổi`
