# BRIEF — Nghiên cứu chuẩn trình bày ngắn gọn, thân thiện và dễ hiểu cho Antigravity trong TDQ-Workflow

Ngày: 2026-12-18 · Slug: 2026-12-18-0500-research-friendly-concise-ai-presentation · Lane: full · Work kind: investigate · Domain: deep-research · Persona: Principal Research & Root-Cause Lead
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> Vậy bây giờ mỗi request nghiên cứu cái này cho tôi nhé. Tôi có cảm giác khi dùng TDQ-Workflow thì anti-gravity nó trình bày rất là khó hiểu và không thân thiện với người dùng. Đôi lúc nếu mà ép trình bày ngắn gọn thì ngôn từ vẫn rất khó hiểu và thậm chí nó cũng không ngắn gọn lắm. Nên là tôi muốn research những cái chuẩn và những phương thức hoặc là những cái luật hoặc là những cái reference template để cho AI có thể dựa theo để mà trình bày súc tích nhưng phải thân thiện với người dùng để mọi người có thể dễ hiểu được nội dung mà không bị quá nhiều từ, nghĩa là ngắn gọn nhưng không máy móc. Hãy research và report lại cho tôi trong chat xem bạn có gì mà bạn nghĩ có thể áp dụng vào và những thứ áp dụng đó có khả năng sẽ hỗ trợ cải thiện được những gì. Lưu ý: Chưa áp dụng thay đổi gì vào TDQ-Workflow ở request này.

- **Mục tiêu cốt lõi:** Xác định rõ nguyên nhân trong TDQ-Workflow hiện tại (gồm luật, hook, `rtk`, `caveman`, bộ mẫu và kiểm định chữ) khiến câu trả lời của Antigravity khó hiểu hoặc máy móc; đồng thời nghiên cứu đa nguồn các chuẩn quốc tế, nguyên tắc UX Writing, kỹ thuật điều khiển giọng văn AI và bộ mẫu tham chiếu tiếng Việt để trình bày vừa súc tích vừa thân thiện cho cả người mới (newbie) lẫn người rành kỹ thuật (master).
- **Ràng buộc cứng:** Chưa chỉnh sửa bất kỳ mã nguồn, rule, skill, hook hay template nào của TDQ-Workflow trong request này (`0` chỉnh sửa ngoài `docs/tdq/`, không mở `/swarm`).
- **Khoảng mờ cần làm rõ qua nghiên cứu:** Tác động thực tế của `rtk`/`caveman` so với prompt nền (`AGENTS.md`, hook, `presentation-standards.md`, `R16`/`R18`), cơ chế phân tầng thông tin cho đối tượng kép Newbie + Master, và mẫu viết lại Trước → Sau bằng tiếng Việt tự nhiên.

## Hiểu & kiến thức
| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` & `domain-deep-workflow.md` | `Grep` + đọc trực tiếp | Nạp trực tiếp vào mỗi phiên, viết nén mật độ cao kiểu "telegraphic", có thể kéo giọng AI theo hướng máy móc |
| `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md` | `Grep` + đọc trực tiếp | Định nghĩa `TDQ-PRES-1..6` (BLUF, dịch thuật ngữ, 3–5 mục mở rộng, 2 tầng), mới bám chủ yếu các cổng lớn |
| `plugins/tdq-workflow-agy/skills/tdq-deep/references/{soul.md,interview.md,product-discovery.md}` | Đọc trực tiếp | Quy định ngôn từ phỏng vấn 2B, `B3 Mirror` và nguyên tắc đơn giản, dễ hiểu, ngắn gọn |
| `plugins/tdq-workflow-agy/scripts/{rtk_integration.py,caveman_config.py}` | `Grep` + đọc trực tiếp | Cần kiểm chứng xem `rtk` và `caveman` có nén văn bản chat hay chỉ nén đầu ra shell / schema MCP |
| `hooks/rust/tdq-dispatch/src/events/{session_start.rs,pre_tool_use/mod.rs}` & `tools/patches/gate_guidance.json` | `Grep` | Nguồn tiêm thông điệp nhắc/chặn vào ngữ cảnh chạy của AI ở mỗi lượt |
| `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/vi_prose.rs` | `Grep` + đọc trực tiếp | Bộ kiểm định cơ học `R16`/`R18` (đếm từ `<= 35`, `<= 120`, mật độ backtick `<= 3/100w`) |
| `docs/tdq/reports/*.md` (3–5 báo cáo gần đây) | `Grep` + `ls` | Mẫu thực tế để đối chứng điểm mạnh và điểm còn khô cứng/dài dòng |

- **Hướng nghiên cứu đã chốt:**
  1. Kiểm toán chỉ-đọc toàn bộ các điểm chi phối giọng văn trong TDQ-Workflow (`rtk`, `caveman`, `AGENTS.md`, hook, `presentation-standards.md`, `vi_prose.rs` `R16`/`R18`, và các báo cáo thật gần đây).
  2. Nghiên cứu đa nguồn chuẩn SOTA bên ngoài (`>= 2` nguồn độc lập/luận điểm) về Plain Language (`ISO 24495-1`, `plainlanguage.gov`), Progressive Disclosure & Dual-Audience Writing (Newbie + Master, Nielsen Norman Group), Conversational AI UX & Persona/Voice Guidelines (Google Material/Conversation Design, Anthropic/Google prompting guides), và Kỹ thuật viết súc tích không máy móc.
  3. Tổng hợp bộ chuẩn/nguyên tắc, luật viết, Bảng Mâu thuẫn với luật TDQ hiện tại, và bộ Reference Templates Trước → Sau tiếng Việt cho đủ `5/5` bối cảnh chat (`1A`).
  4. Lập ma trận tác động "áp dụng gì → cải thiện cụ thể điều gì" và trình bày gọn đẹp trong chat (kèm báo cáo lưu trữ tại `docs/tdq/reports/`).

### Năng lực dùng được
| Năng lực / Công cụ | Nguồn | Phán quyết | Ghi chú sử dụng |
|---|---|---|---|
| `tdq-explorer` / `research` | agents | `DÙNG` | Phân tích đọc-chỉ mã nguồn TDQ-Workflow (`rtk`, `caveman`, hook, rules, `R16`/`R18`, các báo cáo gần đây) |
| `tavily-primary` + `search_web` | mcp / built-in | `DÙNG` | Tìm và trích xuất chuẩn quốc tế, UX Writing, Plain Language và kỹ thuật giọng văn AI (`>= 2` nguồn/luận điểm) |
| `tdq-qc-tester` & `tdq-reviewer` | agents | `DÙNG` | Chạy `PRE-SPEC-UX-AUDIT` và kiểm định độc lập mức `ultra` (`QC-RES`) |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin | `NỀN` | Khung điều phối các pha chuẩn của request |
| `27 skills khác` (`generative_ui`, `document_deliverables`, `chrome-devtools`, v.v.) | built-in / plugin | `KHÔNG` | khác lĩnh vực |

### Phạm vi đã chốt
- **B3 & Archetype (`L2/L3`, `non-code: deep-research`):**
  - *Core Ask (`Now`):* Truy rõ nguyên nhân từ TDQ-Workflow (kể cả `rtk`/rules), nghiên cứu chuẩn/phương thức/luật/template giúp trình bày súc tích nhưng thân thiện cho cả Newbie lẫn Master trên toàn bộ luồng chat (`1A`), kèm ví dụ Trước → Sau tiếng Việt (`2A`) và báo cáo trong chat.
  - *MVP+ Recommended (`Now`):* Cơ chế phân tầng 2 đối tượng `Newbie-first Hook + Master Depth On-Demand` `[H|M|L]`; Bảng Mâu thuẫn giữa luật nén/đếm từ hiện tại với giọng thân thiện `[H|S|L]`; Kiểm chứng bằng chứng thực tế `rtk`/`caveman`/`AGENTS.md`/`R16-R18` kèm `file:line` `[H|S|L]`.
  - *Deferred & Rabbit Holes:* Hoãn mọi sửa đổi mã nguồn, rule, skill hoặc template TDQ-Workflow sang một request `build` riêng nếu người dùng đồng ý sau khi đọc báo cáo. Tránh rơi vào hố thỏ chọn chuẩn viết tài liệu dài không hợp nhịp chat hoặc đặt ngưỡng cắt từ cơ học làm cụt ý.
- **Mặt CHỌN:** Toàn bộ các loại tin nhắn chat (`1A`: hỏi nhanh, tiến độ/lỗi kỹ thuật, phỏng vấn, duyệt Spec/Plan, báo cáo); chuẩn + luật + ví dụ Trước → Sau tiếng Việt (`2A`); tối ưu cho cả Newbie lẫn Master (`3`); chỉ rõ nguyên nhân bên trong TDQ-Workflow gồm `rtk`/rules (`4`).
- **Mặt LOẠI:** Tuyệt đối không sửa bất kỳ file code, rule, skill, hook hay template nào ngoài `docs/tdq/`; không bật `/swarm`; không render Archify BA preview HTML cho spec `investigate`.
- **Mức QC suy ra:** `ultra` (`QC-RES` mặc định của miền `deep-research`, user có thể chỉnh lại nếu muốn).

### Giả định & Bẫy
- *Giả định về `rtk` và `caveman`:* Cảm giác khô cứng, nén chữ có thể KHÔNG đến trực tiếp từ `rtk` hay `caveman` (vốn xử lý lệnh shell và rút gọn schema công cụ MCP), mà đến từ phong cách viết nén của `AGENTS.md`, thông điệp hook hoặc việc hiểu nhầm luật đếm chữ `R16`/`R18` thành "cắt bỏ từ nối tự nhiên". Cần xác minh bằng mã nguồn `file:line` chứ không đoán.
- *Bẫy đối tượng kép Newbie + Master:* Nếu giải thích quá sơ đẳng ngay từ dòng đầu sẽ làm Master thấy dài và mất thời gian; nếu nhồi toàn thuật ngữ nén gọn sẽ làm Newbie không hiểu chuyện gì đang xảy ra. Cần kiến trúc mở đầu 1 chạm thật dễ hiểu + tách lớp chi tiết theo yêu cầu.
- *Bẫy dịch máy từ chuẩn tiếng Anh:* Các chuẩn viết tiếng Anh (như viết kiểu câu mệnh lệnh siêu ngắn) khi dịch thẳng sang tiếng Việt dễ bị cộc lốc, thiếu chủ ngữ/tân ngữ và tạo cảm giác hành chính. Mẫu tham chiếu bắt buộc phải viết bằng văn phong tiếng Việt tự nhiên.

## Hỏi đáp
- **Vòng 1 (Phỏng vấn khám phá):**
  - *Câu 1 (Phạm vi loại tin nhắn):* Chọn **1A — Toàn bộ luồng chat** (hỏi nhanh, phỏng vấn, duyệt và báo cáo).
  - *Câu 2 (Mức độ chi tiết mẫu tham chiếu):* Chọn **2A — Chuẩn + nguyên tắc + mẫu viết lại Trước/Sau bằng tiếng Việt thật**.
  - *Câu 3 (Giả định đối tượng đọc):* User xác nhận đúng nhưng **bổ sung yêu cầu phải thân thiện hơn để phòng khi cả newbie lẫn master đều hiểu được**.
  - *Câu 4 (Điểm đau / Kịch bản hỏng):* User phản hồi `"tôi cảm giác nó cứ thế nào á, ko biết có phải do rtk hoặc các rule gì đó trong tdq-workflow không, nếu được hãy chỉ luôn nguyên nhân giúp tôi"`.
