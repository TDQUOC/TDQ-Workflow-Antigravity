# 2026-11-29-1945-tai-thiet-ke-agy-nhanh

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> okay vậy mở thêm request bạn đóng vai trò là một chuyên gia AI và promt master và chuyên gia công nghệ, tôi muốn bạn phân tích tdq-workflow và cho đề xuaastt từ bản trên + với bạn nguyên cứu và tổng hợp thông tin để cho tôi đề xuất chỉnh sửa lại workflow để có thể hoạt động nhanh như lúc chưa có workflow, chỉ cần setup cho antigravity, ko cần quan tâm đến codex, claude code, ....

### Đọc hiểu bước đầu

- **Vai trò yêu cầu:** Chuyên gia AI + Prompt Master + Kiến trúc sư công nghệ (kết hợp kiến thức hiện đại về agent harness engineering, prompt/context caching, hook architecture, Antigravity 2.0 native primitives).
- **Mục tiêu:** Kế thừa kết quả báo cáo [2026-11-29-1912-chuyen-chan-sang-nhac-nho.md](../reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md) + tiến hành phân tích sâu toàn diện `tdq-workflow` (tốc độ/độ trễ, chi phí token/prompt bloat, số vòng hook/subprocess, quy trình gate/phase, kiến trúc đa-host dư thừa) + nghiên cứu bên ngoài các best practice mới nhất về agent workflow & prompt engineering → xuất **bản đề xuất tái thiết kế TDQ Workflow dành riêng cho Antigravity** sao cho **tốc độ phản hồi và độ mượt ngang lúc chưa cài workflow** nhưng vẫn giữ giá trị cốt lõi (chất lượng, kiểm chứng, cấu trúc gọn), bỏ toàn bộ gánh nặng tương thích Codex / Claude Code / OpenCode / Aider.
- **Đầu ra dự kiến:** Báo cáo phân tích gốc rễ độ trễ & phình prompt + nghiên cứu tổng hợp + bản thiết kế kiến trúc mới "TDQ-AGY Native Ultra-Fast" (đề xuất chi tiết, chưa chỉnh sửa mã nguồn cho tới khi bạn chốt).
- **Nhánh & trạng thái:** `lane=full`, `work_kind=investigate`, nhánh `docs/tai-thiet-ke-agy-nhanh` (từ `dev`). Không sửa mã nguồn trong request này — chỉ phân tích, nghiên cứu và xuất báo cáo đề xuất tái thiết kế cho riêng Antigravity.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: 42 skill trên đĩa (23 khớp bộ lọc, 19 ẩn), cộng skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `antigravity-guide`, `agy-customizations` | built-in | DÙNG | Tra cứu chính xác cơ chế native của Antigravity 2.0 (skills, rules, hooks, plugins, slash commands, subagents, KV-cache) để thiết kế kiến trúc AGY-only tối ưu |
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-lean` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành pipeline `full + investigate` và tiêu chuẩn cắt gọt over-engineering |
| Đã xét 35 skill khác (gồm 19 skill ẩn trên đĩa + các skill built-in khác lĩnh vực) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Khảo sát sơ bộ (shallow — số đo nền thực tế trên đĩa)

| Vùng thành phần | Số tệp | Dung lượng | Ghi chú nguồn gây chậm / phình |
|---|---:|---:|---|
| `scripts/` (toàn repo) | 181 | 6.11 MB | Rất nhiều script quản trị pha, lint, multi-host, team/codex/paperclip |
| `skills/` (toàn repo) | 80 | 466 KB | Hệ thống skill 2 tầng quá đồ sộ, nhiều chỉ dẫn chồng chéo giữa các pha |
| `hooks/scripts/` + `hooks/rust/tdq-dispatch/src/` | 58 | 1.23 MB | Hai bản thực thi song song (Rust + Python fallback), chạy trên mọi tool call |
| `plugins/tdq-workflow-agy/` (gói cài thực tế) | 278 | 14.50 MB | Gói cài AGY mang theo cả 81 tệp skill, 8 agent, binary Rust + script Python |
| Adapter host khác (`.claude-plugin`, `.codex*`, `.opencode`, `.agents`, `hooks/hooks.json`) | 10 | 21.2 KB (+ nhánh code đa-host rải trong `scripts/` & `hooks/`) | Gánh nặng duy trì tương thích Claude Code / Codex / OpenCode không cần thiết cho AGY-only |
| Ngữ cảnh tĩnh luôn nạp đầu phiên (`~/.gemini/GEMINI.md` + `AGENTS.md` + `hooks.json` + `agents/`) | 11 | 36.2 KB | Chi phí token đầu phiên và mật độ luật cưỡng chế cao khiến model phải tiêu tốn nhiều bước "tuân thủ thủ tục" |

- **4 giả thuyết trọng tâm cần kiểm chứng sâu + nghiên cứu web ở phase `implement`:**
  - **H1 (Độ trễ thực sự không chỉ ở mili-giây của hook, mà ở "thuế vòng lặp & thuế suy nghĩ"):** Việc ép mọi prompt mở `tdq-intake` → tạo brief → `tdq_lsp check` → `tdq_domains` → `tdq_finish` → `spec` → `plan` → `doc_lint` → `tick` → `qc` → `report` → `Archify` sinh ra 10–25 tool call thủ tục cộng thêm mỗi tác vụ so với Antigravity gốc (chậm hơn 3–10× theo cảm nhận thực tế).
  - **H2 (Prompt & Context Bloat làm suy giảm khả năng tuân thủ và tốc độ reasoning):** Nạp đồng thời `GEMINI.md` (8.7 KB) + `AGENTS.md` (4 KB) + 15+ mã `[TDQ:*]` + luật 80 tệp skill gây xung đột chú ý (*instruction dilution*) và phá vỡ KV-cache khi `PreInvocation`/`PostInvocation` bơm chuỗi động liên tục.
  - **H3 (Khởi động subprocess `node -> tdq-dispatch -> python` trên Windows + MCP wrapper `caveman` tạo độ trễ tích lũy trên từng tool call):** Với 7 nhóm matcher `PreToolUse` + `PostToolUse` + `PreInvocation` + `PostInvocation` + `Stop`, mỗi tool call chịu thêm vòng spawn tiến trình Node/Rust/Python trên Windows.
  - **H4 (Tận dụng đúng primitive native của Antigravity 2.0 + thiết kế Agent Harness 2025–2026 cho phép giữ ~90% chất lượng với <10% overhead):** Kết hợp native Antigravity rules (always-on gọn <2 KB + conditional glob rules), progressive disclosure skills, native `ask_question` / `update_steps` / `invoke_subagent` / `swarm`, bỏ sạch multi-host + state-machine cồng kềnh + chặn cứng quy trình sẽ đưa tốc độ về sát Antigravity nguyên bản.

### Tri thức & quyết định đã chốt

- **Giá trị cốt lõi bắt buộc giữ lại:** Giữ đủ khung chất lượng **Spec → Plan → QC → Archify HTML** cho việc lớn, nhưng làm cho trải nghiệm hằng ngày (câu hỏi, việc nhỏ/vừa và các bước thực thi) **nhanh tương đương lúc chưa cài workflow** bằng cách cắt sạch gánh nặng đa-host (Claude Code, Codex, OpenCode, Aider), gỡ bỏ mọi hook chặn thừa (kế thừa `PA2` từ báo cáo `2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`), nén triệt để prompt/context và tận dụng cơ chế native của Antigravity 2.0.
- **Hình thức đề xuất:** So sánh song song **2 phương án** — (1) **Cắt gọt tiến hóa trực tiếp trên `tdq-workflow-agy` hiện tại** vs (2) **Kiến trúc `AGY-Native v2` siêu nhẹ thiết kế sạch từ đầu** — chốt **1 khuyến nghị chính** kèm **bản thiết kế kiến trúc chi tiết + bộ prompt/rule mẫu sẵn dùng**.
- **Ranh giới request:** `work_kind=investigate` — **tuyệt đối không sửa mã nguồn** trong nhánh `docs/tai-thiet-ke-agy-nhanh`; chỉ xuất hồ sơ nghiên cứu, sổ bằng chứng `evidence.jsonl`, báo cáo đề xuất (Markdown + Archify HTML) và biên bản QC + Red-Team độc lập.
- **Mức QC đã chốt:** `ultra` (`QC-I1..I4` + vòng **Red-Team độc lập** phản biện từng đề xuất cắt bỏ để đảm bảo không làm tụt chất lượng code sinh ra).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web (subagent) | CÓ | Nghiên cứu các thực hành mới nhất 2025–2026 về Agent Harness Engineering, Prompt/KV-Cache optimization, Context Dilution, Progressive Disclosure Skills và thiết kế workflow ít ma sát |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt giữ khung `Spec → Plan → QC → Archify` cho việc lớn, so sánh 2 phương án + prompt mẫu, và mức QC `ultra` |
| Phân tách subagent khảo sát (`implement`) | CÓ | Tách 4 trục độc lập song song: (1) Mổ xẻ chi phí độ trễ & phình file/hook/script trong `tdq-workflow`, (2) Khai thác toàn bộ primitive native của Antigravity 2.0 (`antigravity-guide` + `agy-customizations`), (3) Nghiên cứu web chuẩn AI/Prompt/Harness Engineering, (4) Kế thừa báo cáo `1912` & kiểm toán phình prompt/skill (`skills/`, `GEMINI.md`, `AGENTS.md`, `agents/`) |
| QC bằng chứng + Red-Team độc lập (`ultra`) | CÓ | Người dùng chốt `muc_qc=ultra` — chạy kiểm cơ học `QC-I1`, đối chiếu nguồn `QC-I2`, cử 1 subagent Red-Team độc lập (`QC-I3`) phản biện mọi rủi ro tụt chất lượng khi cắt gọt, và kiểm nhãn `QC-I4` |
| Báo cáo + Archify HTML (`report`) | CÓ | Đầu ra cốt lõi: báo cáo tổng hợp đề xuất + prompt mẫu (`docs/tdq/reports/<slug>.md`) + bản trực quan Archify HTML (`docs/tdq/reports/<slug>.html`) |

## Hỏi đáp

1. **Giá trị cốt lõi giữ lại khi tối ưu tốc độ cho Antigravity:**
   - **Trả lời:** Giữ đủ quy trình `Spec -> Plan -> QC -> Archify HTML` cho việc lớn, nhưng cắt sạch multi-host, bỏ mọi hook chặn thừa và tối ưu tốc độ tối đa cho Antigravity.
2. **Hình thức đề xuất thiết kế lại:**
   - **Trả lời:** Đưa cả 2 phương án so sánh — (1) Cắt gọt trực tiếp trên `tdq-workflow-agy` hiện tại vs (2) Kiến trúc `AGY-Native v2` siêu nhẹ từ đầu, kèm 1 khuyến nghị chính và bản thiết kế kiến trúc + prompt mẫu chi tiết.
3. **Mức QC cho request nghiên cứu & đề xuất này:**
   - **Trả lời:** `ultra` — như `full`, thêm vòng Red-Team độc lập phản biện từng phần cắt bỏ để bảo đảm không tụt chất lượng code sinh ra.


