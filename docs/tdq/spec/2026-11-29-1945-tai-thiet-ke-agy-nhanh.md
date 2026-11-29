# SPEC — Phân tích TDQ Workflow và đề xuất tái thiết kế siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Bản: 1.0 · Brief: ../brief/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow mang nhiều phần dư cho Claude Code, Codex và OpenCode cùng hệ thống hook dày đặc khiến tốc độ phản hồi chậm hơn nhiều so với Antigravity gốc. Yêu cầu này không sửa mã nguồn mà kết hợp báo cáo chặn cứng vừa xong với đo đạc nội bộ và nghiên cứu AI/Prompt mới nhất để thiết kế lại workflow riêng cho Antigravity. Đích đến là giữ đủ Spec, Plan, QC và Archify HTML cho việc lớn nhưng chạy nhanh và mượt gần như lúc chưa cài workflow.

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

- **Mục tiêu:** Đứng ở góc nhìn Chuyên gia AI, Prompt Master và Kiến trúc sư công nghệ để phân tích tận gốc mọi nguồn gây chậm của `tdq-workflow` (độ trễ hook/subprocess, thuế vòng lặp thủ tục, phình prompt/KV-cache thrashing, gánh nặng đa-host), tổng hợp tri thức nghiên cứu hiện đại về Agent Harness Engineering + Antigravity 2.0 native primitives, và xuất bản đề xuất tái thiết kế **chỉ dành riêng cho Antigravity** (bỏ hoàn toàn Codex, Claude Code, OpenCode, Aider) giúp đạt tốc độ ngang lúc chưa cài workflow trong khi vẫn giữ trọn khung chất lượng `Spec → Plan → QC → Archify HTML` cho việc lớn.
- **Trong phạm vi:**
  - Kế thừa đầy đủ kết quả và đề xuất `PA2` từ báo cáo `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`.
  - Mổ xẻ định lượng toàn bộ chi phí của `tdq-workflow` hiện tại trên đĩa: `scripts/` (181 tệp), `skills/` (80 tệp), `hooks/` (Rust + Python), `plugins/tdq-workflow-agy/` (278 tệp), `GEMINI.md` + `AGENTS.md` + `agents/`, số lượng hook firing và số bước thủ tục trên 3 kịch bản (hỏi nhanh · việc nhỏ/vừa · việc lớn full).
  - Kiểm kê toàn bộ cơ chế native của Antigravity 2.0 qua skill `antigravity-guide` và `agy-customizations` (rules `always_on`/`glob`/model-decision, progressive skills, native `ask_question`, `update_steps`, `invoke_subagent`, `swarm`, `run_workflow`, plugin packaging, hook lifecycle).
  - Nghiên cứu tổng hợp nguồn chính thống bên ngoài về Agent Harness Engineering, Prompt Engineering (instruction dilution, attention budget), KV-Cache prefix stability, Progressive Disclosure cho Skills và định tuyến tác vụ thích ứng (zero-overhead fast path vs structured deep path).
  - So sánh chi tiết **2 phương án kiến trúc AGY-only**: (1) **Cắt gọt tiến hóa trên `tdq-workflow-agy` hiện tại** vs (2) **Kiến trúc `AGY-Native v2` thiết kế sạch từ đầu**, chọn **1 khuyến nghị chính**, kèm **bản vẽ kiến trúc mục tiêu + bộ prompt/rule mẫu sẵn dùng + bảng ngân sách tốc độ & token trước/sau + lộ trình triển khai**.
  - Vòng **Red-Team độc lập (`muc_qc=ultra`)** phản biện từng hạng mục cắt bỏ để đảm bảo tốc độ tăng mạnh nhưng chất lượng code và độ tin cậy kiểm chứng không bị tụt.
- **NGOÀI phạm vi:**
  - Tuyệt đối **không chỉnh sửa bất kỳ tệp mã nguồn, skill, hook, script hay binary nào** ngoài thư mục `docs/`.
  - Không duy trì hay thiết kế phương án tương thích ngược cho Claude Code, Codex CLI, OpenCode, Aider hay portable bundle cho host khác.
  - Không build binary hay cài lại plugin cục bộ / máy `haolt` trong request này.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web (subagent) | CÓ | Nghiên cứu các thực hành mới nhất 2025–2026 về Agent Harness Engineering, Prompt/KV-Cache optimization, Context Dilution, Progressive Disclosure Skills và thiết kế workflow ít ma sát |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt giữ khung `Spec → Plan → QC → Archify` cho việc lớn, so sánh 2 phương án + prompt mẫu, và mức QC `ultra` |
| Phân tách subagent khảo sát (`implement`) | CÓ | Tách 4 trục độc lập song song: (1) Mổ xẻ độ trễ & phình file/hook/script/đa-host trong `tdq-workflow`, (2) Kiểm kê primitive native Antigravity 2.0 (`antigravity-guide` + `agy-customizations`), (3) Nghiên cứu web chuẩn AI/Prompt/Harness Engineering, (4) Kiểm toán Prompt/Token bloat (`skills/`, `GEMINI.md`, `AGENTS.md`, `agents/`) + kế thừa `PA2` từ báo cáo `1912` |
| QC bằng chứng + Red-Team độc lập (`ultra`) | CÓ | Người dùng chốt `muc_qc=ultra` — chạy kiểm cơ học `QC-I1`, đối chiếu nguồn `QC-I2`, cử 1 subagent Red-Team độc lập (`QC-I3`) phản biện mọi rủi ro tụt chất lượng khi cắt gọt, và kiểm nhãn `QC-I4` |
| Báo cáo + Archify HTML (`report`) | CÓ | Đầu ra cốt lõi: báo cáo tổng hợp đề xuất + prompt mẫu (`docs/tdq/reports/<slug>.md`) + bản trực quan Archify HTML (`docs/tdq/reports/<slug>.html`) |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Hồ sơ nghiên cứu bên ngoài (AI/Prompt/Harness Engineering 2025–2026, đủ URL + ngày + hàm ý cho TDQ) | `docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` | Có >= 4 nguồn chính thống (Anthropic, Google/DeepMind, OpenAI, papers/engineering blogs) kèm URL và kết luận áp dụng cụ thể |
| 2 | Sổ bằng chứng hợp nhất (`evidence.jsonl` + 4 shard khảo sát) | `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl` | 100% mã `[EV-xxx]` trích dẫn trong báo cáo đều tồn tại, 100% đường dẫn nội bộ khớp đĩa và mọi nguồn ngoài có URL hợp lệ |
| 3 | Báo cáo phân tích & đề xuất tái thiết kế `TDQ-AGY Ultra-Fast` (đủ 4 phần chuẩn, kiểm toán overhead, so sánh 2 phương án, 1 khuyến nghị chính, kiến trúc đích + bộ prompt/rule mẫu sẵn dùng + lộ trình) | `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` | Đủ 2 phương án + 1 khuyến nghị + prompt mẫu, giữ đủ `Spec → Plan → QC → Archify` cho việc lớn, vượt qua `doc_lint.py` exit 0 |
| 4 | Bản báo cáo trực quan Archify HTML (render 1 lần ở phase `report`) | `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.html` | Tệp tồn tại, dung lượng > 0, manifest `current` gắn với báo cáo Markdown |
| 5 | Biên bản QC `ultra` (`QC-I1..I4` + báo cáo phản biện Red-Team độc lập) | `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` | Pass đủ `Q1`–`Q4`, kèm biên bản phản biện của subagent Red-Team độc lập và `git diff --name-only dev` chỉ chứa file dưới `docs/` |

## 2b. Ranh giới module

BỎ — `Work kind: investigate` (theo `skills/tdq-conventions/references/investigate-mode.md`, request khảo sát & đề xuất không chỉnh sửa mã nguồn; phạm vi đọc được tách thành 4 trục khảo sát độc lập trong plan).

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Miễn bản xem trước HTML Archify trước khi duyệt spec theo `investigate-mode.md`; bản Archify HTML sẽ được xuất một lần duy nhất ở phase `report`.

```mermaid
flowchart TD
    Prompt["Yêu cầu người dùng trên Antigravity"] --> Router["Phân loại siêu nhẹ 0-hook / 0-script"]
    Router -->|"Hỏi đáp / Sửa nhỏ (70% lưu lượng)"| Fast["Zero-Overhead Fast Path (chạy thẳng như AGY gốc)"]
    Router -->|"Tính năng vừa (20%)"| Quick["Express Path (1 kế hoạch ngắn + test thật)"]
    Router -->|"Kiến trúc / Việc lớn (10%)"| Deep["Deep Quality Path (Spec -> Plan -> QC -> Archify HTML)"]
    Fast --> Done["Xong ngay, 0 vòng thủ tục"]
    Quick --> Done
    Deep --> Done
```

| Khía cạnh | Hiện trạng TDQ Workflow (Trước) | Đích thiết kế AGY-Only Ultra-Fast (Sau) |
|---|---|---|
| Chi phí đầu phiên & mỗi lượt | ~36 KB rule/config tĩnh + 7 matcher `PreToolUse` + `PreInvocation`/`PostInvocation` bơm chuỗi động | Rule always-on siêu gọn (<2–3 KB) ổn định KV-cache; progressive skills chỉ nạp khi kích hoạt; bỏ hầu hết hook trên đường nóng |
| Đường đi cho hỏi đáp & việc nhỏ | Vẫn bắt đi qua `tdq-intake`, `tdq_lsp check`, `tdq_finish`, hook `Stop`/`Search` | Zero-Overhead Fast Path: trả lời/sửa thẳng như Antigravity nguyên bản, 0 file thủ tục, 0 hook chặn |
| Đường đi cho việc lớn | Đủ `Spec → Plan → QC → Archify`, nhưng nặng ~15–25 tool call thủ tục phụ và nhiều chặn cứng | Giữ nguyên cột sống `Spec → Plan → QC → Archify HTML`, nhưng vận hành bằng primitive native của Antigravity + nhắc nhở mềm `PA2` |
| Bề mặt mã nguồn & bảo trì | 278 file plugin + 181 script + 4–5 host adapter (Claude/Codex/OpenCode/Aider) | 100% Antigravity-only: bỏ toàn bộ adapter/code đa-host, tinh gọn tối đa số file script & skill |

## 3. Cách tiếp cận & lý do

- **Chọn:** Chạy khảo sát song song **Tier 2/3 (`4` trục độc lập `no_worktree`, `scoped-write` vào `docs/tdq/artifacts/<slug>/` và `docs/tdq/research/<slug>.md`)** trong `implement`, sau đó chạy **1 subagent Red-Team độc lập (`tdq-reviewer`, mức `ultra`)** phản biện toàn bộ đề xuất cắt gọt trước khi chốt báo cáo:
  - **Trục 1 (Nội bộ — Kiến trúc, Độ trễ & Gánh nặng đa-host):** Đo và liệt kê chính xác những thành phần nào trong `scripts/` (181 tệp), `hooks/` (Rust + Python) và `plugins/tdq-workflow-agy/` (278 tệp) đang phục vụ Claude Code / Codex / OpenCode / Paperclip / legacy, cùng chi phí số vòng tool call & subprocess trên 3 kịch bản (hỏi nhanh, việc nhỏ, việc lớn).
  - **Trục 2 (Nền tảng — Antigravity 2.0 Native Primitives):** Đọc đầy đủ `antigravity-guide` và `agy-customizations` để lập bản đồ cái gì Antigravity 2.0 **đã làm sẵn tốt hơn TDQ** (`update_steps`, `ask_question`, `invoke_subagent`, `swarm`, `run_workflow`, conditional glob rules, progressive skills, native sandbox/permissions, `PreToolUse` `ask`/`overwrite`).
  - **Trục 3 (Nghiên cứu ngoài — AI / Prompt Master / Agent Harness 2025–2026):** Tìm kiếm web qua `search_web` / nguồn chính thống về Context Engineering, KV-Cache stability, Instruction Dilution (ngưỡng bao nhiêu chỉ dẫn thì model suy giảm), Skill Progressive Disclosure và Minimal-Harness Agent Architecture → viết `docs/tdq/research/<slug>.md`.
  - **Trục 4 (Prompt Audit & Kế thừa `PA2`):** Kiểm toán trực tiếp token/mật độ chỉ dẫn trong `GEMINI.md`, `AGENTS.md`, `skills/*/SKILL.md`, `agents/*.md` và tích hợp toàn bộ kết quả chuyển "chặn → nhắc nhở" (`PA2`) từ báo cáo `2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`.
- **Vì:** Tốc độ chậm của workflow đến từ 3 nguồn cộng hưởng (*thuế thủ tục* + *phình prompt/KV-cache* + *độ trễ hook/subprocess*); phải đo cả 3 và đối chiếu với năng lực native của Antigravity 2.0 + nghiên cứu AI hiện đại mới thiết kế được giải pháp nhanh thật mà không làm tụt chất lượng.
- **Đã loại:**
  - *Chỉ tối ưu vi mô mili-giây trong Rust* — loại vì tiết kiệm 20 ms/hook không giải quyết được việc phải chạy thêm 15 tool call thủ tục (`tdq-intake`, `tdq_lsp`, `tdq_finish`, `doc_lint`…).
  - *Xóa trắng toàn bộ quy trình `Spec → Plan → QC → Archify`* — loại vì người dùng đã chốt giữ đủ cột sống chất lượng này cho việc lớn.

## 3b. Năng lực & công cụ

Phán quyết chép nguyên văn từ brief `### Năng lực dùng được`:

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `antigravity-guide`, `agy-customizations` | built-in | DÙNG | Tra cứu chính xác cơ chế native của Antigravity 2.0 (skills, rules, hooks, plugins, slash commands, subagents, KV-cache) để thiết kế kiến trúc AGY-only tối ưu |
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-lean` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành pipeline `full + investigate` và tiêu chuẩn cắt gọt over-engineering |
| Đã xét 35 skill khác (gồm 19 skill ẩn trên đĩa + các skill built-in khác lĩnh vực) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình phân tích, tổng hợp và kiểm định đề xuất kiến trúc `TDQ-AGY Ultra-Fast`:

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 (Thu thập 4 trục song song):** Tách 4 nhánh đọc/nghiên cứu độc lập (`t1-1-overhead-multihost`, `t1-2-agy-native`, `t1-3-ai-prompt-research`, `t1-4-prompt-audit-pa2`), mỗi phát hiện gắn `path:line` thực hoặc `URL + ngày` vào tệp `.ev.jsonl` riêng.
  2. **Bước 2 (Phân rã ngân sách tốc độ — Latency & Token Budget Decomposition):** Lập bảng phân rã 4 thành phần gây chậm của một tác vụ điển hình: (a) Token đầu phiên & KV-cache miss, (b) Số vòng tool call thủ tục bắt buộc, (c) Độ trễ spawn hook/MCP/subprocess, (d) Thời gian bị chặn lặp bởi gate cứng.
  3. **Bước 3 (Thiết kế 2 phương án AGY-only & Bộ Prompt/Rule mẫu):**
     - **Phương án A (Evolutionary Trim trên `tdq-workflow-agy`):** Cắt bỏ toàn bộ đa-host, hợp nhất script, hạ hook theo `PA2`, nén `GEMINI.md`/`AGENTS.md`/skills và mở cửa Fast Path cho việc nhỏ/vừa.
     - **Phương án B (Clean-Slate `AGY-Native v2`):** Xây lại kiến trúc gọn xoay quanh Antigravity 2.0 native primitives (rule <2 KB luôn bật + conditional rules + 4–6 progressive skills + 1–2 hook an toàn tối thiểu + bộ lệnh CLI gọn cho `Spec → Plan → QC → Archify` chỉ kích hoạt ở việc lớn).
     - Soạn **bộ prompt/rule mẫu hoàn chỉnh** cho phương án khuyến nghị (file rule always-on mẫu, khung skill routing siêu nhẹ, và mẫu prompt chuyển đổi fast/deep).
  4. **Bước 4 (Red-Team độc lập `QC-I3` ở mức `ultra`):** Cử 1 subagent độc lập tấn công từng đề xuất cắt bỏ (ví dụ: bỏ working log bắt buộc hay giảm hook `PreToolUse` có làm tăng lỗi bỏ sót test, lén sửa code chưa duyệt, hoặc suy giảm chất lượng trên model Flash không?), sau đó bổ sung biện pháp bù trừ vào báo cáo cuối.
- **Độ phức tạp tính toán:**
  - Thời gian: $O(F + Q)$ với $F$ là các tập file cốt lõi đo thống kê tự động bằng Python script (~300 tệp, đo trong <2 giây) và $Q$ là 4–6 truy vấn nghiên cứu web song song.
  - Không gian: $O(E)$ — lưu trữ sổ bằng chứng `evidence.jsonl`, 4 shard phân tích, hồ sơ research và 1 báo cáo tổng hợp.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *Tài liệu Antigravity nội bộ (`antigravity-guide`/`agy-customizations`) khác với hành vi thực tế đã đo ở báo cáo `1912` (vd `PreToolUse` không có sync `additionalContext`):* Ưu tiên bằng chứng thực nghiệm + tài liệu chính thức mới nhất, ghi rõ điểm khác biệt.
  - *Bỏ quá nhiều chốt để lấy tốc độ làm tụt chất lượng code:* Bắt buộc phải qua vòng phản biện Red-Team độc lập (`QC-I3` mức `ultra`) trước khi chốt khuyến nghị.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** TDQ Workflow hiện tại giống một **chiếc xe tải chở hàng đa năng** gắn đủ bộ chuyển đổi để chạy được trên 5 loại đường khác nhau (Antigravity, Claude Code, Codex, OpenCode, Aider), lại gắn thêm 30 trạm kiểm soát nội bộ — nên kể cả khi chỉ cần chạy ra đầu ngõ mua ly cà phê (hỏi một câu ngắn) bạn cũng phải nổ máy xe tải và qua 5 trạm gác. Thiết kế `AGY-Only Ultra-Fast` biến nó thành **hệ thống 2 chế độ riêng cho đường Antigravity**: đi gần thì bước thẳng ra (0 trạm gác, nhanh y như không có workflow), còn khi chở công trình lớn mới bật chế độ đoàn xe có bản vẽ `Spec → Plan → QC → Archify`.
- **Thuật ngữ dự án (Glossary):**
  - `KV-Cache Prefix Stability`: Giữ phần mở đầu system prompt/rules cố định giữa các lượt để mô hình tái sử dụng bộ nhớ đệm suy luận, giảm mạnh độ trễ Time-To-First-Token (TTFT).
  - `Instruction Dilution`: Hiện tượng nhồi quá nhiều luật dài và chồng chéo khiến mô hình mất tập trung, vừa suy luận chậm hơn vừa dễ quên luật quan trọng nhất.
  - `Progressive Disclosure`: Chỉ nạp phần mô tả ngắn (tên + 1 câu) của skill ở đầu phiên; chỉ đọc thân hướng dẫn chi tiết đúng lúc tác vụ thực sự cần.
  - `Zero-Overhead Fast Path`: Đường chạy mặc định cho hỏi đáp và tác vụ nhỏ không sinh file trạng thái, không chạy script thủ tục và không có hook chặn.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định: **BỎ** — request loại `investigate` (chỉ nghiên cứu, phân tích và đề xuất kiến trúc; không tạo/sửa mã nguồn chạy được).
- Không placeholder, không TODO stub, không bịa số đo hay nguồn nghiên cứu; mọi nguồn bên ngoài phải có URL thật và thời điểm truy cập; eval là opt-in (không chạy).
- Mọi thay đổi trên nhánh `docs/tai-thiet-ke-agy-nhanh` chỉ được phép nằm trong `docs/`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `2026-08-14: skills/tdq-conventions/references/soul.md là luật gốc đứng trên mọi luật; đổi soul phải có user duyệt` — mọi đề xuất cắt giảm thủ tục đều phải chứng minh không phá vỡ bậc 1 (`chất lượng > runtime > context cost`) và đánh dấu rõ chỗ nào cần user duyệt đổi luật.
- `2026-10-14: mô hình 2 nhánh dev và main` — nhánh hiện tại mở từ `dev`, không chạm `main` và không sửa mã nguồn.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Đề xuất cắt gọt quá mạnh làm mất ranh giới chất lượng ở việc lớn (nhảy cóc test, sửa code chưa duyệt, hỏng báo cáo) | Tốc độ nhanh nhưng chất lượng tụt, đi ngược `soul.md` | Bắt buộc giữ nguyên cột sống `Spec → Plan → QC → Archify` cho việc lớn + chạy vòng Red-Team độc lập (`muc_qc=ultra`) soi từng mục cắt bỏ |
| Đánh giá sai năng lực native của Antigravity 2.0 do đoán từ trí nhớ | Thiết kế kiến trúc dùng tính năng không tồn tại trên Antigravity | Bắt buộc đọc trực tiếp 2 skill built-in `antigravity-guide` và `agy-customizations` trong `T1.2` và đối chiếu với bằng chứng thực tế từ báo cáo `1912` |
| Báo cáo dài lan man, khó áp dụng thực tế | Người dùng đọc mệt, khó quyết định chọn phương án nào | Bắt buộc mở đầu bằng tóm tắt dễ hiểu + bảng so sánh trực diện 2 phương án + bộ prompt/rule mẫu copy-dùng-được + trình bày gọn ngay trong chat |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`ultra`** (chạy đầy đủ `QC-I1..I4` kèm **vòng Red-Team độc lập** phản biện rủi ro chất lượng theo `investigate-mode.md`).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | `QC-I1` — Toàn vẹn bằng chứng, nguồn web & ranh giới không chạm code | 100% `[EV-xxx]` trong báo cáo tồn tại trong `evidence.jsonl`; 100% `path:line` nội bộ khớp đĩa; 100% nguồn web trong `docs/tdq/research/<slug>.md` có URL thật; 0 placeholder; `git diff --name-only dev` chỉ chứa file dưới `docs/` | — | Sửa trích dẫn lệch biên, bổ sung URL thiếu, hoàn tác ngay nếu có file ngoài `docs/` |
| Q2 | `QC-I2` — Đối chiếu nguồn trực tiếp (`Claim <-> Disk / Research`) | 100% các số đo định lượng (file count, byte size, token estimate, hook count) và tính năng native Antigravity khớp chính xác với đĩa và tài liệu `antigravity-guide`/`agy-customizations` | — | Chạy lại script đo đạc và đọc đối chiếu lại tài liệu native |
| Q3 | `QC-I3` (Red-Team độc lập — `ultra`) | Subagent `tdq-reviewer` độc lập phản biện >= 5 rủi ro tụt chất lượng khi cắt gọt; mọi phản biện hợp lệ đều có biện pháp bù trừ cụ thể trong báo cáo cuối | — | Bổ sung cơ chế bù trừ chất lượng vào phương án khuyến nghị rồi kiểm lại |
| Q4 | `QC-I4`, hợp đồng skill & `doc_lint` + Archify HTML | Mọi phát hiện lớn gắn nhãn độ tin cậy (`Verified`/`Single-source`/`Inferred`); 2 skill `DÙNG` (`antigravity-guide`, `agy-customizations`) có bằng chứng thực thi theo hợp đồng; `doc_lint.py` exit 0 cho toàn bộ tài liệu và Archify HTML > 0 byte ở phase `report` | — | Chỉnh lỗi lint/nhãn và render lại HTML tới khi pass hoàn toàn |

**DoD:** Hoàn thành đủ 5 đầu ra ở §2 (hồ sơ research web, `evidence.jsonl` + 4 shard, báo cáo phân tích & đề xuất gồm 2 phương án + 1 khuyến nghị + prompt/rule mẫu, Archify HTML, biên bản QC `ultra` kèm Red-Team độc lập), toàn bộ Q1–Q4 đạt PASS, và 0 tệp mã nguồn ngoài `docs/` bị thay đổi.

## 7. Câu hỏi còn mở

_(Trống — mọi yêu cầu về giữ khung chất lượng cho việc lớn, so sánh 2 phương án + prompt mẫu và mức QC `ultra` đã được chốt với người dùng.)_
