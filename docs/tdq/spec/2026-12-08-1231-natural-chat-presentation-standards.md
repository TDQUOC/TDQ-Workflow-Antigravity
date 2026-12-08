# SPEC — Chuẩn Trình bày Tự nhiên Tự động & Mở rộng Theo Mục cho TDQ-Workflow

Ngày: 2026-12-08 · Bản: 1.0 · Brief: ../brief/2026-12-08-1231-natural-chat-presentation-standards.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại khi trình bày đặc tả, kế hoạch hoặc báo cáo trong khung chat, AI thường chép nguyên văn thuật ngữ lập trình và tên tệp. Việc này khiến người dùng phải nhắn nhờ giải thích lại. Đợt nâng cấp này bổ sung bộ sáu chuẩn trình bày tự nhiên và khuôn mở rộng theo mục vào luật, kỹ năng và mẫu tài liệu. Nhờ đó, mọi lượt trình bày chính sẽ tự động dễ hiểu ngay từ lần đầu và có sẵn các mục đánh số để hỏi sâu khi cần.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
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
- Mục tiêu: Xây dựng và tích hợp bộ chuẩn trình bày tự nhiên tự động kèm khối mở rộng theo mục vào TDQ-Workflow để người dùng hiểu ngay bức tranh tổng thể trong chat mà không cần yêu cầu giải thích lại.
- Trong phạm vi:
  - Tạo tài liệu chuẩn trình bày thống nhất chứa sáu quy chuẩn cốt lõi, quy trình chuyển đổi bốn bước, bảng dịch thuật ngữ và ví dụ đúng sai.
  - Gắn chuẩn mới vào hai tệp luật nền, bốn kỹ năng trình bày chính và ba mẫu tài liệu cho đủ năm ngữ cảnh gồm luồng nhanh, đặc tả, kế hoạch, báo cáo và điều tra.
  - Bổ sung khối gợi ý mở rộng từ ba đến năm mục đánh số ở cuối lượt trình bày cùng quy tắc giải thích hai lớp khi người dùng hỏi tiếp.
  - Cập nhật đồng bộ bản sao gói plugin, khóa ngân sách token, kiểm thử hợp đồng và Bản đồ Kiến trúc Tổng thể.
- NGOÀI phạm vi:
  - Không chỉnh sửa mã nguồn bộ kiểm lỗi Python hay Rust và không tạo thêm lệnh kiểm tra dòng lệnh mới.
  - Không áp dụng bắt buộc khối mở rộng cho các câu hỏi đáp ngắn thông thường ngoài luồng TDQ.
  - Không cài đè trực tiếp thư mục cấu hình cá nhân ngoài kho dự án trong lượt xây dựng này.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Tổng hợp chuẩn quốc tế ISO 24495-1, BLUF/Pyramid Principle và Progressive Disclosure UX qua Tavily tại `docs/tdq/research/2026-12-08-1231-natural-chat-presentation-standards.md` |
| Interview | CÓ | Đã chốt phạm vi 5 ngữ cảnh trình bày, phương án chỉ cập nhật Luật/Skill/Template, kiểu mở rộng 3–5 mục đánh số và mức QC `full` |
| QC độc lập (agent) | BỎ | Người dùng chọn `muc_qc = full` (chạy đủ DoD, bộ kiểm thử hợp đồng và hồi quy toàn dự án) |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Tài liệu chuẩn trình bày gốc (Single Source of Truth theo `soul.md` Principle 3) | `skills/tdq-qc-report/references/presentation-standards.md` (+ bản sao `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`) | Đủ 3 mục `When it applies` / `What to do` / `Self-check`, đủ 6 chuẩn `TDQ-PRES-1..6`, bảng dịch thuật ngữ, khuôn 5 ngữ cảnh, khối mở rộng 3–5 mục, ví dụ `RIGHT`/`WRONG`, `<= 3,500` tokens, `0` lỗi `i18n_check.py`, `0` drift |
| 2 | Cập nhật 2 tệp luật nền | `plugins/tdq-workflow-agy/rules/AGENTS.md` và `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` | Gắn chuẩn chuyển đổi tự nhiên + khối mở rộng 3–5 mục; `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, `0` lỗi `i18n_check.py` |
| 3 | Cập nhật 4 skill và 3 template trình bày (+ bản sao plugin) | `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/SKILL.md`, `skills/{tdq-qc-report/references/report-template,tdq-spec/references/spec-template,tdq-plan/references/plan-template}.md` (+ gương `plugins/tdq-workflow-agy/skills/**`) | Cả 5 ngữ cảnh (`quick`, `spec`, `plan`, `report`, `investigate`) đều trỏ về `presentation-standards.md` và yêu cầu khối mở rộng; mọi `SKILL.md <= 100` dòng, `0` drift giữa 2 cây |
| 4 | Khóa ngân sách token & đồng bộ script mặc định | `docs/tdq/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `scripts/defaults/token-budget.json` | `token_budget.py --kiem` đạt `0` findings (`12/12` file `<= 3,500` tokens); `sync_plugin_scripts.py --check` đạt `0` drift |
| 5 | Bộ kiểm thử hợp đồng chuẩn trình bày | Bộ kiểm thử mới trong thư mục `tests/` | Kiểm đủ cấu trúc `soul.md`, 6 chuẩn trình bày, liên kết 4 skill + 2 rule + 3 template, đồng bộ plugin, `i18n`, ngân sách token và `always-on`; chạy PASS `0` lỗi |
| 6 | Đồng bộ Bản đồ Kiến trúc Tổng thể | `docs/tdq/models/registry/nodes/sys_skills_qc_setup.json`, `sys_rules_core.json` và `docs/architecture/` | `tdq archify sync-master` + `tdq archify status --json` đạt `status=current`, `0` `coverage_gaps`, `0` `spine_errors` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Chuẩn trình bày (`presentation-standards`) | `skills/tdq-qc-report/references/presentation-standards.md` & `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md` | `skills/tdq-deep/references/soul.md` | 1 |
| Luật nền (`rules`) | `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` | Chuẩn trình bày | 2 |
| Kỹ năng & Mẫu trình bày (`skills` + `templates`) | `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report}/SKILL.md`, `references/{report,spec,plan}-template.md` (+ bản sao `plugins/tdq-workflow-agy/skills/**`) | Chuẩn trình bày, Luật nền | 3 |
| Khóa ngân sách & Kiểm thử (`budget` + `tests`) | `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, thư mục `tests/` | Chuẩn trình bày, Luật nền, Kỹ năng & Mẫu trình bày | 4, 5 |
| Master Architecture Registry (`registry`) | `docs/tdq/models/registry/nodes/sys_skills_qc_setup.json`, `sys_rules_core.json`, `docs/architecture/` | Toàn bộ module trên | 6 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    A["Tài liệu kỹ thuật đã kiểm định (Đặc tả, Kế hoạch, Báo cáo)"] --> B["Bước 1: Chốt kết luận chính ngay đầu câu"]
    B --> C["Bước 2: Dịch thuật ngữ mã nguồn sang tác động thực tế"]
    C --> D["Bước 3: Gom 3 đến 5 nhóm ý và vẽ sơ đồ tự nhiên"]
    D --> E["Bước 4: Gắn khối 3 đến 5 mục gợi ý mở rộng ở cuối"]
    E --> F["Khung chat dễ hiểu kèm đường dẫn hồ sơ chi tiết"]
    F -->|"Người dùng nhắn số mục"| G["Giải thích sâu bằng lời dễ hiểu trước, mở chi tiết kỹ thuật khi hỏi"]
```

HTML Trước/Sau theo [Archify BA](archify-ba.md) là nội dung chính; bảng dưới bổ trợ nhanh:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cách viết trong chat | Agent hay chép thẳng tên tệp, mã cờ, mã luật và số liệu dày đặc từ tài liệu kỹ thuật vào khung chat. | Agent tự chạy quy trình chuyển đổi bốn bước sang tiếng Việt hoặc tiếng Anh đời thường trước khi gửi. |
| Độ sâu thông tin | Dồn tất cả vào một tin nhắn dài hoặc buộc người dùng phải tự nhắn yêu cầu giải thích lại dễ hiểu hơn. | Chia ba tầng rõ ràng: tóm tắt tự nhiên ngay trên cùng, khối ba đến năm mục mở rộng ở cuối và đường dẫn hồ sơ đầy đủ. |
| Cách trả lời khi hỏi thêm | Không có quy ước nên dễ lặp lại toàn bộ báo cáo hoặc bung quá sâu mã nguồn ngay lập tức. | Người dùng chỉ cần nhắn số mục; Agent giải thích rõ ý nghĩa trước rồi mới mở chi tiết mã nguồn khi được hỏi thêm. |

## 3. Cách tiếp cận & lý do
- **Chọn:** Tập trung xây dựng 1 tài liệu Single Source of Truth (`skills/tdq-qc-report/references/presentation-standards.md`) thiết kế theo chuẩn 3 phần của `soul.md` Principle 3 kết hợp 4 chuẩn quốc tế (`ISO 24495-1`, `BLUF`, `Minto Pyramid`, `Progressive Disclosure UX`), rồi móc nối ngắn gọn vào 2 tệp `rules/`, 4 `SKILL.md` và 3 template; không sửa mã Python/Rust linter.
  - **Vì:** Đúng lựa chọn của người dùng để triển khai nhanh, an toàn, không phải biên dịch lại 3 binary OS; gom quy trình chuyển đổi 4 bước + bảng dịch thuật ngữ + ví dụ `RIGHT`/`WRONG` vào 1 file reference giúp giữ `AGENTS.md <= 2,500 B` và không đội chi phí ngữ cảnh luôn nạp (`always-on`), đồng thời vẫn buộc được cả model nhẹ làm đúng nhờ cấu trúc cơ học và bộ test hợp đồng.
- **Đã loại:** (1) Nâng cấp `doc_lint.py`/`doc_lint_cmd.rs` thêm rule chặn `snake_case`/mã nội bộ và lệnh `tdq lint --chat` — loại vì người dùng chọn phương án không sửa code linter để triển khai nhanh gọn; (2) Nhồi toàn bộ bảng dịch thuật ngữ trực tiếp vào `AGENTS.md` hoặc `domain-deep-workflow.md` — loại vì sẽ phá trần `2,500 B` của `AGENTS.md` và làm phình ngữ cảnh luôn nạp ở mọi pha không trình bày.

## 3b. Năng lực & công cụ
Phán quyết chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | NỀN | Điều phối vòng đời Deep Path (`analyze` → `report`) |
| `tdq-spec` | `plugin:tdq-workflow-agy` | NỀN | Lập Spec và Archify BA Preview |
| `tdq-plan` | `plugin:tdq-workflow-agy` | NỀN | Lập kế hoạch và kiểm tra sóng |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Kiểm định QC và xuất báo cáo cuối |
| Đã xét 4 skill khác (`agy-customizations`, `run-workflow`, `google-antigravity-sdk`, `migrate-workflows`) | `builtin`/`plugin` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Cấu trúc lõi của `skills/tdq-qc-report/references/presentation-standards.md` (`TDQ-PRES`):**
  1. **`## When it applies`:** Liệt kê 5 điểm kích hoạt rõ ràng (`quick` mini-plan gate, `spec` approval gate, `plan` approval gate, `report` final/commit gate, `investigate` findings delivery) + trạng thái theo dõi khi user trả lời số/tên mục để mở rộng.
  2. **`## What to do` — 6 Tiêu chuẩn Cốt lõi (`TDQ-PRES-1..6`) & Quy trình chuyển đổi 4 bước (Technical Artifact → Natural Chat):**
     - **Step 1 (`TDQ-PRES-1` BLUF Lead):** Viết 1–2 câu mở đầu chốt thẳng kết luận / câu trả lời / quyết định chính (`<= 35` từ/câu), đọc 30 giây nắm trọn ý.
     - **Step 2 (`TDQ-PRES-2` Technical-to-Impact Jargon Translation):** Quét và thay thế mọi token kỹ thuật thô bằng ngôn ngữ tác động thực tế theo **Jargon Translation Table** (cấm đường dẫn file thô, tên hàm/biến `snake_case`/`camelCase`, cờ `--flag`, mã lỗi `DELEGATE_EXIT`/`rc=3`, mã luật nội bộ `R8`–`R19`, ký hiệu mục `§2b`/`§3c` trong lời giải thích Tầng 1; giữ tên công nghệ phổ biến như Python, Rust, Git, Chrome, Tailscale, Mermaid và các con số đời thực như phút, giây, %, số lần).
     - **Step 3 (`TDQ-PRES-3` MECE Grouping + Visual + `TDQ-PRES-4` Zero Hidden Risks):** Gom toàn bộ phát hiện/thay đổi thành `3–5` nhóm không chồng chéo theo thứ tự ưu tiên giảm dần (`<= 60` từ/ý), vẽ 1 sơ đồ Mermaid lời tự nhiên (Trước → Sau hoặc luồng xử lý), và giữ nguyên các cảnh báo rủi ro/giới hạn quan trọng ngay tại Tầng 1.
     - **Step 4 (`TDQ-PRES-5` Progressive Expansion Footer + `TDQ-PRES-6` Two-Step Drill-Down & Layer 3 Links):** Đặt khối mở rộng ở cuối phần nội dung (ngay trên câu hỏi duyệt/commit và tách biệt với khối link hồ sơ):
       - Tiêu đề chuẩn (theo `doc_lang`, ví dụ tiếng Việt: `### Muốn hiểu sâu thêm?`, tiếng Anh: `### Want to dive deeper?`).
       - Đúng **3–5 mục đánh số (`1.`, `2.`, `3.`…)** bám sát nội dung vừa trình bày, mỗi mục 1 dòng gồm **Tên chủ đề cụ thể** + **mô tả ngắn xem thêm sẽ biết gì** (*information scent*).
       - 1 câu mời chuẩn: *"Muốn hiểu sâu thêm mục nào, chỉ cần nhắn số mục (ví dụ `1`, `2` hoặc `1 và 3`), mình sẽ giải thích rõ hơn."*
       - **Quy tắc trả lời 2 lớp khi user nhắn số mục:**
         - **Lớp 2a (Mặc định):** Giải thích sâu hơn nguyên nhân, ví dụ đời thực và tác động bằng ngôn ngữ tự nhiên (vẫn tránh xả log/code thô).
         - **Lớp 2b (Khi user hỏi kỹ thuật/mã nguồn/bằng chứng):** Mới mở tên file, số dòng, tên hàm, lệnh chạy và trích dẫn kỹ thuật đầy đủ từ tài liệu Zone 2.
       - **Tầng 3 (Hồ sơ kỹ thuật song song):** Khối liên kết `file:///` + URL Tailscale/LAN nằm gọn bên dưới khối mở rộng.
  3. **Khuôn mẫu ngắn cho 5 ngữ cảnh (`quick`, `spec`, `plan`, `report`, `investigate`):** Quy định thứ tự các khối để không lặp câu hỏi duyệt và giữ nguyên hợp đồng Plain-Chat Gate (không gọi `ask_question` ở 4 cổng duyệt).
  4. **`## Self-check` + Cặp `RIGHT / WRONG` thực tế:** 5 câu hỏi Có/Không kiểm trước khi gửi tin nhắn chat + ví dụ đối chiếu 1 đoạn báo cáo kỹ thuật thô (`WRONG`) với bản đã tự động chuyển đổi (`RIGHT`) kèm khối 3–5 mục mở rộng.
- **Độ phức tạp & chi phí:** Time $O(1)$ thao tác kiểm tra văn bản tĩnh cho từng file luật; không phát sinh tiến trình phụ lúc chạy; chi phí nạp ngữ cảnh tăng `0 B` cho `always-on` (chỉ nạp `presentation-standards.md` theo nhu cầu ở bước trình bày).
- **Ca góc hiểm:**
  - *Tệp `AGENTS.md` sát trần `2,500 B` (`2,463 B` hiện tại):* Rút gọn 1 cụm thừa trong Invariant 6 để nhúng quy tắc trình bày tự nhiên + khối mở rộng mà vẫn giữ `<= 2,500 B`.
  - *Xung đột `i18n_check.py`:* Viết toàn bộ thân `presentation-standards.md` và cập nhật skill/rule bằng tiếng Anh chuẩn Layer 1; gắn `<!-- i18n-allow -->` chỉ ở các dòng mẫu tiêu đề/ví dụ tiếng Việt chuẩn (`Muốn hiểu sâu thêm?`, ví dụ `RIGHT`/`WRONG`).
  - *Trùng lặp câu hỏi ở cuối tin nhắn (Expansion Footer vs Approval Gate):* Đặt khối `Muốn hiểu sâu thêm?` (1–5 mục) rõ ràng phía trên đường kẻ/câu hỏi chốt duyệt (`"duyệt"` / `"sửa"` / `"commit"` / `"chưa"`), để người dùng biết có thể *hoặc* hỏi sâu từng mục *hoặc* chốt duyệt ngay trong 1 tin nhắn.
  - *Ngân sách token reference (`<= 3,500` tokens):* Đo thực tế bằng `anthropic-tokenizer==0.1.0` qua `uv run` và khóa vào cả 3 bản `token-budget.json`.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Báo cáo kỹ thuật giống hồ sơ xét nghiệm chi tiết, còn tin nhắn chat là cuộc trao đổi của bác sĩ với bệnh nhân. Bác sĩ nói thẳng kết luận trước, giải thích ba đến năm điểm chính dễ hiểu rồi mời hỏi sâu từng mục thay vì đọc cả bảng chỉ số thô.
- **Thuật ngữ:**
  - Kết luận lên đầu: Đưa câu trả lời chính hoặc quyết định cần chốt lên ngay một đến hai câu đầu tiên để người đọc nắm ý sau vài giây.
  - Mở rộng lũy tiến: Chỉ hiển thị tầng thông tin thiết yếu nhất ở lượt đầu và đặt sẵn danh sách các chủ đề đánh số để mở sâu theo yêu cầu của người đọc.
  - Dịch thuật ngữ sang tác động: Biến mọi mã lỗi, tên hàm hay tên tệp thành mô tả sự việc đang xảy ra và ảnh hưởng đo được như mất thêm mấy phút hay bị chặn ở bước nào.

## 4. Yêu cầu bắt buộc
- Giữ nguyên tách lớp ngôn ngữ 3 tầng: toàn bộ luật trong `skills/` và `plugins/tdq-workflow-agy/rules/` viết bằng tiếng Anh, đạt `0` vi phạm `i18n_check.py` (chỉ dùng `i18n-allow` cho chuỗi mẫu tiếng Việt hiển thị cho người dùng).
- Bảo toàn nghiêm ngặt giới hạn ngân sách: `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, mọi `SKILL.md <= 100` dòng, mọi file `references/*.md <= 3,500` tokens trong khóa `token-budget.json`.
- Bảo toàn đồng bộ `0` drift giữa `skills/**` và `plugins/tdq-workflow-agy/skills/**`, giữa `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` và `scripts/defaults/token-budget.json` (`sync_plugin_scripts.py --check = 0` drift), `0 .pyc` phát sinh, `agy plugin validate --strict` đạt `0` findings.
- Không chỉnh sửa `scripts/doc_lint.py` hay mã nguồn Rust trong `hooks/rust/tdq-dispatch/` (theo phạm vi đã chốt); giữ nguyên `soul.md` gốc và toàn bộ hành vi cổng duyệt hiện hữu (không bật `ask_question` ở 4 cổng duyệt).
- Đồng bộ Master Architecture Registry (`tdq archify sync-master`) đạt `0` `coverage_gaps` và `0` `spine_errors` trước QC PASS.

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- `skills/` chỉ được nhắc tên lệnh của `scripts/`, cấm chép nội dung script vào skill — chạm ở `skills/tdq-qc-report/references/presentation-standards.md` và 4 tệp `SKILL.md`.
- `skills/tdq-deep/references/soul.md` là luật gốc đứng trên mọi luật; mọi luật mới viết đủ 3 phần theo Principle 3 và không sửa `soul.md` khi chưa có duyệt riêng.
- Ngôn ngữ chia 3 tầng (`i18n_check.py` gác tầng 1–2, `i18n-allow` chỉ dành cho chuỗi user thấy giữ nguyên từng chữ) — chạm ở toàn bộ các tệp rule/skill/reference được tạo và sửa.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| `AGENTS.md` vượt trần `2,500 B` (hiện đang ở `2,463 B`, chỉ dư `37 B`) | Gãy test ngân sách `always-on` | Rút gọn diễn đạt dư trong Invariant 6 của `AGENTS.md`, giữ tổng dung lượng `<= 2,500 B` và đặt toàn bộ chi tiết trong `presentation-standards.md` |
| File `presentation-standards.md` vượt `3,500` tokens hoặc quên cập nhật khóa `token-budget.json` | Gãy `token_budget.py --kiem` và CI | Giữ file gọn khoảng `1,500–2,400` tokens, chạy lại `token_budget.py` bằng `uv run --with anthropic-tokenizer==0.1.0` và đồng bộ 3 bản lockfile |
| Lệch giữa `skills/` ở gốc repo và bản sao `plugins/tdq-workflow-agy/skills/` | Plugin cài cho người dùng không nhận được chuẩn mới | Chép đồng bộ 1-1 mọi file sửa/mới giữa `skills/` và `plugins/tdq-workflow-agy/skills/` và khóa bằng test so sánh nội dung |
| Mâu thuẫn giữa ví dụ tiếng Việt với bộ kiểm `i18n_check.py` | Gãy kiểm tra `i18n` | Viết thân hướng dẫn 100% tiếng Anh và gắn `<!-- i18n-allow -->` chính xác cho từng dòng ví dụ/nhãn tiếng Việt chuẩn |
| Model yếu hiểu nhầm vẫn phải gộp 2 lần hỏi hoặc gọi `ask_question` cho khối mở rộng | Phá luật R17 Plain-Chat Gate | Ghi rõ cấm dùng `ask_question` cho khối mở rộng và đặt ví dụ `RIGHT`/`WRONG` minh họa thứ tự khối mở rộng → câu hỏi duyệt ngay trong 1 lượt chat |

## 6. QC & Definition of Done
| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Tài liệu chuẩn gốc `presentation-standards.md` (+ bản sao plugin) | Tồn tại ở cả 2 cây với `0` byte khác biệt (LF), đủ 3 phần `soul.md` (`When it applies`, `What to do`, `Self-check`), đủ 6 chuẩn `TDQ-PRES-1..6`, bảng dịch thuật ngữ, khuôn 5 ngữ cảnh, khối mở rộng `3–5` mục, ví dụ `RIGHT`/`WRONG`, dung lượng `<= 3,500` tokens | Hiện chưa có tệp `presentation-standards.md`; 11 tệp reference hiện tại đạt `1,087–3,198` tokens (`<= 3,500`) | Tách bảng ví dụ mở rộng sang tệp phụ lục cùng thư mục nếu chạm `> 3,200` tokens |
| Q2 | Tích hợp vào 2 tệp luật, 4 skill và 3 template (+ bản sao plugin) | Cả 5 ngữ cảnh (`quick`, `spec`, `plan`, `report`, `investigate`) đều tham chiếu `presentation-standards.md` và khối mở rộng `3–5` mục; `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, mọi `SKILL.md <= 100` dòng, `0` drift giữa `skills/` và `plugins/tdq-workflow-agy/skills/` | `AGENTS.md = 2,463 B`, `always-on = 3,538 B`, 5 `SKILL.md` dài `32–68` dòng, `diff -rq` giữa 2 cây skill hiện `0` khác biệt | Nén 1–2 cụm từ trong `AGENTS.md` và chuyển chi tiết vào `presentation-standards.md` |
| Q3 | Kiểm tra ngôn ngữ 3 tầng (`i18n_check.py`) | Đạt `0` vi phạm trên toàn bộ tệp rule, skill, template và reference được thêm/sửa | Đo trên 7 tệp hiện hữu đạt `0` dòng tiếng Việt lọt | Gắn `<!-- i18n-allow -->` đúng chuẩn cho dòng mẫu hiển thị tiếng Việt hoặc chuyển mô tả thừa sang tiếng Anh |
| Q4 | Khóa ngân sách token, đồng bộ plugin & validate plugin | `token_budget.py --kiem` đạt `0` findings (`12/12` tệp); `sync_plugin_scripts.py --check` đạt `0` drift; `agy plugin validate --strict` đạt `0` findings; `0 .pyc` trong plugin | `token_budget --kiem` hiện `11/11` tệp `0` findings; `agy plugin validate --strict` hiện `0` findings | Chạy lại `token_budget.py` qua `uv run --with anthropic-tokenizer==0.1.0` và đồng bộ 3 bản lockfile |
| Q5 | Bộ kiểm thử hợp đồng mới & hồi quy (`muc_qc = full`) | Bộ kiểm thử hợp đồng chuẩn trình bày mới đạt `100%` PASS (`0` failed); bộ test ngân sách và hồi quy liên quan đạt `0` failed; `tdq_meta_gate.py` đạt PASS | Bộ test ngân sách hiện đạt `5 passed in 0.02s` qua `uv run --with pytest`; chưa có bộ test hợp đồng chuẩn trình bày | Khoanh vùng test fail hạ tầng không liên quan (nếu có trên macOS) và kiểm định riêng với `uv run --with pytest` |
| Q6 | Master Architecture Registry (`tdq archify`) | Cập nhật node registry bao phủ `presentation-standards.md`, chạy `tdq archify sync-master`, `tdq archify status --json` đạt `status=current`, `0` `coverage_gaps`, `0` `spine_errors` | Hiện đạt `required=123`, `covered=123`, `gaps=0`, `spine_errors=0` (manifest cục bộ đang lệch CRLF trên Rust chờ `sync-master`) | Kiểm tra mục `sources` trong `sys_skills_qc_setup.json` và `sys_rules_core.json`, chạy lại `sync-master` |

DoD: Đạt trọn vẹn `Q1`–`Q6`, `tdq lint` trên Spec/Plan/Report đạt `0` vi phạm, `tdq archify verify` đạt `current`, không sửa mã linter Python/Rust và `0 .pyc` tồn đọng.

## 7. Câu hỏi còn mở
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-08-1231-natural-chat-presentation-standards-preview.manifest.json -->
<!-- manifest_digest: afa0af2295002416634c9997333284da40b49c6610f560e0924c43bbf668b0db -->
<!-- tdq-archify-binding:end -->