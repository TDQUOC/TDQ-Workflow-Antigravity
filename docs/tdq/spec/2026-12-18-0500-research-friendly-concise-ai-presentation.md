# SPEC — Nghiên cứu chuẩn trình bày súc tích, thân thiện và dễ hiểu cho Antigravity trong TDQ-Workflow

Ngày: 2026-12-18 · Bản: 1.1 · Brief: ../brief/2026-12-18-0500-research-friendly-concise-ai-presentation.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Domain: deep-research · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Đợt nghiên cứu này tìm tận gốc nguyên nhân trong quy trình hiện tại khiến câu trả lời của trợ lý AI trở nên khô cứng, khó hiểu hoặc quá nén chữ. Tiếp đó, nhóm tổng hợp các chuẩn quốc tế về ngôn ngữ rõ ràng cùng mẫu trình bày tiếng Việt cho cả người mới lẫn kỹ sư lâu năm. Kết quả được trình bày trực quan ngay trong chat mà chưa đụng sửa mã nguồn hệ thống.

## 1. Mục tiêu & phạm vi
- Mục tiêu: Thực hiện phân tích nguyên nhân gốc rễ (`RCA`) kèm bằng chứng mã nguồn về cảm giác khó hiểu, thiếu thân thiện và dài/cứng trong phản hồi của Antigravity khi chạy TDQ-Workflow; đối chiếu `>= 2` nguồn độc lập chuẩn mực ngoài kho cho từng nhóm chuẩn/luật; thiết kế khung trình bày ngắn gọn nhưng tự nhiên cho cả Newbie lẫn Master trên toàn bộ `5/5` bối cảnh chat (`1A`), kèm bộ Reference Templates Trước → Sau tiếng Việt (`2A`) và ma trận cải thiện kỳ vọng trình bày thẳng trong chat.
- Trong phạm vi: Kiểm toán đọc-chỉ mã nguồn, quy tắc, hook, công cụ nén (`rtk`, `caveman`), bộ kiểm định văn phong (`R16`/`R18`) và các báo cáo/hội thoại gần đây của TDQ-Workflow; nghiên cứu đa nguồn bên ngoài (`ISO 24495-1`, `Nielsen Norman Group`, `Google Conversation Design / UX Writing`, kỹ thuật kiểm soát giọng văn LLM); lưu kết quả nghiên cứu tại `docs/tdq/{research,artifacts,plan,qc,reports}/` và báo cáo đầy đủ trong chat.
- NGOÀI phạm vi: Tuyệt đối giữ `0` chỉnh sửa đối với mã nguồn, `rules/`, `skills/`, `hooks/`, `scripts/` hoặc template vận hành của TDQ-Workflow trong request này; chỉ đề xuất lộ trình nâng cấp để người dùng chọn thực thi ở request khác nếu muốn. Không bật `/swarm` và không render Archify preview cho spec điều tra này.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Cần đối chiếu đa nguồn chuẩn quốc tế (`ISO 24495-1`, NNg, UX Writing, AI Voice Design) để có căn cứ áp dụng |
| Interview | CÓ | Đã chốt qua Vòng 1 bảng Markdown thuần: toàn bộ luồng chat (`1A`), kèm mẫu Trước/Sau tiếng Việt (`2A`), đối tượng kép Newbie + Master, và truy rõ nguyên nhân TDQ/RTK |
| PRE-SPEC-UX-AUDIT | CÓ | `Bản 1.1` đã khắc phục đủ 3 MED và 2 LOW từ phản biện `tdq-reviewer` |
| QC độc lập (agent) | CÓ | Kích hoạt `tdq-qc-tester` và `tdq-reviewer` theo hồ sơ `QC-RES` (kiểm chứng trích dẫn, thẻ `[Verified/Inferred/Disputed]`, `0` link chết và `0` diff ngoài `docs/tdq/`) |

## 1c. Hoàn chỉnh MVP
Archetype: non-code: deep-research
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Kiểm toán nguyên nhân gốc (`RCA`) trong TDQ-Workflow kèm truy vết Point-of-Commitment vs Manifestation | INCLUDED | KHI kiểm tra chỉ-đọc bộ luật nền, hook tiêm thông điệp, add-on `rtk`/`caveman` (`tdq_mcp_shrink.py`, `rtk.rs`), bộ kiểm định chữ (`R16`/`R18`) và ít nhất `3` báo cáo/mẫu hội thoại gần đây, HỆ THỐNG PHẢI tách bạch điểm khởi phát so với điểm biểu hiện kèm dẫn chứng `file:line` chính xác và gắn thẻ epistemic `100%` luận điểm; NẾU LỖI phát hiện `rtk` hoặc `caveman` không chạm văn phong chat, PHẢI khẳng định rõ ranh giới kỹ thuật thay vì quy kết nhầm | Metric | §2#1, §3c |
| M2 | Nghiên cứu đa nguồn chuẩn quốc tế, UX Writing & AI Tone Control | INCLUDED | Luôn trích xuất từ `>= 10` nguồn uy tín (`Tier 1/2`) vào sổ nguồn JSONL đủ trường (`title`, `url`, `origin`, `tier`, `date`, `version_cutoff`, `summary`), bảo đảm `>= 2` nguồn `Tier 1/2` độc lập cho **từng luận điểm ngoài kho**, đối chiếu tiêu chí bác bỏ/mốc phiên bản, `100%` gắn thẻ `[Verified/Inferred/Disputed]` và `0` link chết | Metric | §2#1, §2#2 |
| M3 | Thiết kế luật viết & kiến trúc đối tượng kép (Newbie + Master) + Bảng Mâu thuẫn 2 chiều | INCLUDED | KHI đối chiếu chuẩn mới với nhau (xung đột nguồn ngoài) lẫn với bộ luật TDQ hiện hành, HỆ THỐNG PHẢI lập Bảng Mâu thuẫn (cả nội bộ TDQ lẫn giữa các nguồn chuẩn ngoài) và bộ quy tắc giữ câu ngắn gọn, mở đầu Newbie dễ hiểu đồng thời giữ độ đậm thông tin chuẩn cho Master (không bị giảng giải dài dòng) | Example-GWT | §2#1, §3c |
| M4 | Bộ Reference Templates & ví dụ Trước → Sau tiếng Việt (`5/5` bối cảnh `1A`) | INCLUDED | KHI hoàn thiện tài liệu mẫu, HỆ THỐNG PHẢI cung cấp đủ `5` nhóm mẫu tham chiếu tiếng Việt kèm `5/5` cặp Trước → Sau lấy từ nguồn thật (`reports/*.md`, `gate_guidance.json`, mẫu `WRONG` trong `presentation-standards.md`) cho duyệt Spec/Plan, báo cáo và phỏng vấn, đồng thời gắn thẻ `[Inferred]` nếu bối cảnh `L0`/tiến độ không lưu bản ghi trong `docs/tdq/` | Example-GWT | §2#3, §3d |
| M5 | Ma trận tác động "Áp dụng gì → Cải thiện gì" & Báo cáo trong chat (`0` sửa đổi code) | INCLUDED | KHI tổng hợp kết quả cuối, HỆ THỐNG PHẢI lập Ma trận Tác động đầy đủ (áp dụng gì → giải quyết nút nào → cải thiện cụ thể cho Newbie & Master), xuất báo cáo trực tiếp trong chat và kiểm định trạng thái git bảo đảm `0` file sửa đổi hoặc mới phát sinh ngoài `docs/tdq/` | Metric | §2#5, §5 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Tài liệu nghiên cứu & RCA đầy đủ | `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md` | Đủ bảng RCA `file:line`, Point-of-Commitment vs Manifestation, chuẩn SOTA, Bảng Mâu thuẫn 2 chiều, Ma trận Tác động và `100%` thẻ epistemic |
| 2 | Sổ nguồn trích dẫn đối chiếu đa nguồn | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/sources.jsonl` | Hợp lệ JSONL, `>= 10` nguồn có đủ `title`, `url`, `origin`, `tier`, `date`, `version_cutoff`, `summary` và `0` link chết |
| 3 | Bộ Reference Templates & Trước/Sau tiếng Việt (`5/5`) | `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/reference-templates-vi.md` | Đủ `5` mẫu khung chat + `5/5` cặp Trước → Sau (mẫu thật `reports/`/`gate_guidance.json`/`WRONG`, gắn `[Inferred]` cho `L0`/tiến độ) |
| 4 | Hồ sơ QC `QC-RES` (`ultra`) | `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md` | Đạt `VERDICT: PASS` từ `tdq-qc-tester` và `tdq-reviewer`, `0` link chết |
| 5 | Báo cáo nghiệm thu & Archify Drilldown HTML + tóm tắt chat | `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.md` | Đủ `.html` + `report-drilldown.json` qua `tdq archify verify`, pass `tdq lint` (`R16`/`R18`), HTTP `200` Tailscale và báo cáo đầy đủ ra chat |

## 2b. Ranh giới module
| Vùng khảo sát / Tạo tác | Tài nguyên đọc / đích ghi | Vai trò trong nghiên cứu | Đầu ra §2 nào |
|---|---|---|---|
| Hệ thống luật & prompt TDQ | `plugins/tdq-workflow-agy/rules/` và `skills/` (chỉ đọc) | Kiểm chứng ngôn ngữ nén, cấu trúc hai tầng và các ràng buộc gây cứng giọng | §2#1, §2#3 |
| Hook tiêm ngữ cảnh & kiểm định văn xuôi | `hooks/rust/tdq-dispatch/src/` (gồm `events/pre_tool_use/rtk.rs`) và `tools/patches/gate_guidance.json` (chỉ đọc) | Phân tích lời nhắc buộc, rewrite `rtk`, cơ chế đếm từ/backtick và ngưỡng chặn | §2#1 |
| Add-on nén dữ liệu (`rtk` / `caveman`) | `plugins/tdq-workflow-agy/scripts/{rtk_integration,caveman_config,tdq_mcp_shrink}.py` (chỉ đọc) | Tách bạch tác động lên shell/MCP schema so với văn bản trả lời chat | §2#1 |
| Kho báo cáo & tài liệu nghiên cứu đích | `docs/tdq/reports/`, `research/`, `artifacts/` | Trích mẫu câu chữ thực tế Trước → Sau và lưu bộ sản phẩm nghiên cứu | §2#1..#5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    Audit["Kiểm toán TDQ hiện tại (chỉ đọc)"] --> Tri["Nghiên cứu chuẩn quốc tế & UX đa nguồn"]
    Tri --> AuditConflict["Đối chiếu Bảng Mâu thuẫn & Tác động"]
    AuditConflict --> Templates["Xây bộ luật kép (Newbie + Master) & Mẫu tiếng Việt"]
    Templates --> QC["Kiểm định QC-RES độc lập"]
    QC --> Chat["Báo cáo đầy đủ trong chat (0 sửa code)"]
```

| Khía cạnh | Trước nghiên cứu | Sau nghiên cứu |
|---|---|---|
| Nguyên nhân & giải pháp | Chỉ có cảm giác khó hiểu, chưa rõ do `rtk`, rule hay template | Có bản đồ nguyên nhân `file:line`, bộ chuẩn, luật và mẫu Trước → Sau sẵn sàng áp dụng hoặc điều chỉnh |

## 3. Cách tiếp cận & lý do
- **Delta:** `NEW presentation-ux-research-and-vi-templates` (`investigate`, read-only)
- **Drivers:** Người dùng thấy Antigravity phản hồi khó hiểu, thiếu thân thiện và khi bị ép ngắn lại vẫn khó nắm ý; cần hiểu đúng nguyên nhân trong TDQ-Workflow trước khi quyết định sửa đổi bất kỳ luật nào ở đợt sau.
- **Options & Outcome (MADR-lite):** Chọn hướng kết hợp RCA mã nguồn TDQ-Workflow + đối chiếu chuẩn SOTA đa nguồn + viết hẳn bộ Reference Templates tiếng Việt kèm ví dụ Trước → Sau (`2A`), thay vì chỉ tổng hợp lý thuyết chung (`2B`), để người dùng thẩm định trực quan ngay trong chat.
- **Consequences:** Tốn thêm bước viết và kiểm định 5 mẫu Trước → Sau, đổi lại tạo ra bộ tham chiếu dùng được ngay và nhìn rõ đánh đổi của từng luật.

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; ưu tiên MCP-First.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-explorer` | agent | DÙNG | Đọc sâu và tổng hợp bằng chứng chỉ-đọc từ rule, hook, `rtk`/`caveman`, `R16`/`R18` và mẫu báo cáo cũ |
| `tavily-primary` | mcp | DÙNG | Tìm và trích xuất trực tiếp nguồn chính thống quốc tế về Plain Language, UX Writing, Progressive Disclosure và giọng AI |
| `tdq-qc-tester` | agent | DÙNG | Kiểm định `QC-RES` (nguồn sống `0` link chết, thẻ epistemic, `0` diff ngoài `docs/tdq/`) |
| `tdq-reviewer` | agent | DÙNG | Chạy `PRE-SPEC-UX-AUDIT` và phản biện chất lượng/tính tự nhiên của bộ mẫu tiếng Việt |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin | NỀN | Khung điều phối các pha chuẩn của request |
| `27 skills khác` | built-in / plugin | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước thực thi nghiên cứu:**
  1. **Kiểm toán chỉ-đọc (TDQ RCA):** Soi toàn bộ chuỗi sinh giọng văn gồm `AGENTS.md`, `domain-deep-workflow.md`, `soul.md`, `presentation-standards.md`, `interview.md`, `product-discovery.md`, `hooks/rust/...` (`session_start.rs`, `pre_tool_use/mod.rs`, `pre_tool_use/rtk.rs`, `vi_prose.rs`), `gate_guidance.json`, `rtk_integration.py`, `caveman_config.py`, `tdq_mcp_shrink.py`, và 3–5 mẫu phản hồi gần đây; xác định rõ Point-of-Commitment vs Manifestation.
  2. **Nghiên cứu web đa nguồn:** Truy vấn qua `tavily-primary` (dự phòng `search_web`) tối thiểu 4 trục: (a) Plain Language quốc tế (`ISO 24495-1`, `plainlanguage.gov`, `gov.uk`), (b) Dual-audience & Progressive Disclosure (`NNg`, Docs-as-UX / Diátaxis), (c) Conversational UX & Voice/Tone Guidelines (`Google Material / Conversation Design`, `Mailchimp/Microsoft Style`), và (d) AI Prompt Engineering cho giọng văn súc tích nhưng ấm áp; bảo đảm mỗi luận điểm ngoài kho có `>= 2` nguồn `Tier 1/2` độc lập, ghi nhận mốc phiên bản và chứng cứ bác bỏ giả thuyết.
  3. **Đối chiếu mâu thuẫn & Thiết kế khung kép:** Lập Bảng Mâu thuẫn 2 chiều (giữa các nguồn chuẩn ngoài với nhau và giữa chuẩn mới với luật TDQ như nén telegraphic ở `AGENTS.md`, ngưỡng `<= 3` backtick/`<= 35` từ, cảnh báo hook); thiết kế bộ quy tắc giúp Newbie hiểu ngay còn Master vẫn nắm thông tin đậm không bị lê thê.
  4. **Biên soạn & Kiểm định `QC-RES`:** Viết 5 mẫu template tiếng Việt kèm ví dụ Trước → Sau (trích nguồn thật `reports/`, `gate_guidance.json`, `WRONG` và gắn `[Inferred]` cho `L0`/tiến độ), lưu `sources.jsonl` kiểm sống `100%` URL, lập Ma trận Tác động, dựng báo cáo + HTML drilldown qua `tdq archify verify`, chạy QC độc lập `ultra` và xuất kết quả đầy đủ ngay trong chat.
- **Hợp đồng bất biến:** Không sửa mã nguồn/rule/skill/hook ngoài `docs/tdq/`; **100% mọi luận điểm** (cả RCA nội bộ lẫn chuẩn ngoài kho) đều gắn thẻ `[Verified/Inferred/Disputed]`, mọi luận điểm ngoài kho có `>= 2` nguồn `Tier 1/2` độc lập.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Hãy tưởng tượng bác sĩ giải thích kết quả khám bệnh cho bạn. Nói kiểu điện tín y khoa thì vừa khó hiểu vừa lạnh lùng, còn trình bày thân thiện nghĩa là câu đầu nêu ngay kết luận chính rồi giải thích nhẹ nhàng bằng ngôn ngữ đời thường.
- **Thuật ngữ:** *Hé lộ theo lớp (Progressive Disclosure)*: nói ý cốt lõi thật dễ hiểu trước để người mới nắm ngay, đồng thời giữ sẵn đường mở chi tiết kỹ thuật cho chuyên gia khi cần.

## 4. Yêu cầu bắt buộc
- Giữ ranh giới chỉ-đọc: tuyệt đối không chạm mã nguồn vận hành ngoài `docs/tdq/`; mọi kết luận nội bộ phải có bằng chứng `file:line`, mọi kết luận bên ngoài phải có URL xác thực.

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md`:
- `K-1..K-4` — không chạm mã nguồn/schema/hook/rule (`work_kind=investigate`, `0` thay đổi ngoài `docs/tdq/`).
- `K-5` — áp dụng đầy đủ chuẩn Hai Vùng (`Zone 1` tiếng Việt dễ hiểu tách biệt `Zone 2`) cho Spec, tài liệu nghiên cứu và Report cuối.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Trộn lẫn nguyên nhân thật giữa `rtk`, hook và prompt nền | Đề xuất sửa nhầm chỗ, không hết bệnh khô cứng | Đọc và trích dẫn trực tiếp logic xử lý của từng tệp kèm kiểm chứng đầu ra |
| Chuẩn viết tiếng Anh ép sang tiếng Việt bị sượng hoặc cộc | Mẫu tham chiếu vẫn mang cảm giác máy móc | Thẩm định từng cặp Trước → Sau qua phản biện giọng tự nhiên tiếng Việt ở `tdq-reviewer` |
| Báo cáo chat quá dài khiến người dùng ngợp lại | Mất tác dụng minh họa sự ngắn gọn, súc tích | Tự áp dụng đúng khung `BLUF + Bảng gọn + Mẫu đối chiếu + Chủ đề mở rộng` ngay khi báo cáo |

## 6. QC & Definition of Done
Ngưỡng điều tra áp dụng chuẩn `QC-RES` (`INV`: miễn ngưỡng số học baseline trước sửa code theo R14).
| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Kiểm toán nguyên nhân gốc (`RCA`) kèm bằng chứng | Có đủ dẫn chứng `file:line`, Point-of-Commitment vs Manifestation tách bạch rõ `rtk`/`tdq_mcp_shrink`, `caveman`, `AGENTS.md`, hook, `presentation-standards.md`, `R16`/`R18`, và `100%` thẻ epistemic | `INV` | Chạy bổ sung đọc trực tiếp file thiếu dẫn chứng |
| Q2 | Sổ nguồn, đối chiếu đa nguồn & Bảng Mâu thuẫn ngoài | `sources.jsonl` có `>= 10` nguồn `Tier 1/2` đủ schema (`title/url/origin/tier/date/version_cutoff/summary`), `>= 2` nguồn độc lập cho **từng luận điểm ngoài kho**, có đối chiếu mâu thuẫn giữa các nguồn ngoài + kiểm chứng bác bỏ, `100%` thẻ `[Verified/Inferred/Disputed]` và `0` link chết | `INV` | Loại hoặc thay nguồn chết, bổ sung nguồn chính thống |
| Q3 | Bộ luật kép, Bảng Mâu thuẫn nội bộ & 5/5 mẫu Trước/Sau + Ma trận Tác động | Đủ `5/5` bối cảnh `1A` kèm mẫu Trước/Sau tự nhiên (gắn `[Inferred]` cho `L0`/tiến độ), đạt độ súc tích cho Master lẫn thân thiện cho Newbie, có Bảng Mâu thuẫn với luật TDQ và Ma trận Tác động (`M5`) | `INV` | Viết lại mẫu bị `tdq-reviewer` chấm máy móc, cụt ý hoặc rườm với Master |
| Q4 | Bảo toàn ranh giới chỉ-đọc, Archify HTML & kiểm định `QC-RES` | `git diff` và `git status --porcelain` ngoài `docs/tdq/` có `0` thay đổi mới, báo cáo + `report-drilldown.json`/`.html` qua `tdq archify verify`, `tdq lint` báo `0` lỗi và cả `tdq-qc-tester` + `tdq-reviewer` đều `PASS` | `INV` | Hoàn tác ngay nếu phát sinh sửa đổi ngoài vùng `docs/tdq/` |

DoD: Hoàn tất đầy đủ `M1..M5`, đạt `VERDICT: PASS` ở `QC-RES` vòng độc lập, giữ `0` chỉnh sửa ngoài `docs/tdq/` và trình bày kết quả rõ ràng trong chat.

## 7. Câu hỏi còn mở
(RỖNG — toàn bộ câu hỏi đã được chốt qua Vòng 1 phỏng vấn.)
