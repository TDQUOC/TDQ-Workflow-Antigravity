# BRIEF — Rà soát chất lượng và tối ưu TDQ-Workflow-Antigravity v2.0.0

Ngày: 2026-11-29 · Mã yêu cầu: `2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2`
Loại: `investigate` · Nhánh: `docs/kiem-tra-chat-luong-va-toi-uu-v2` (từ `dev`) · QC: `ultra`

## Mục tiêu

Đứng ở góc nhìn chuyên gia Công nghệ & AI thực hiện 1 vòng kiểm toán toàn diện `TDQ-Workflow-Antigravity v2.0.0` trên cả 3 lớp (mã nguồn repo gốc, gói đóng gói `plugins/tdq-workflow-agy`, và bản cài local tại `~/.gemini/config/plugins/tdq-workflow-agy`) nhằm phát hiện mọi vấn đề ảnh hưởng chất lượng và cơ hội tối ưu (hiệu năng, ngữ cảnh AI, kiến trúc, trải nghiệm), lập báo cáo xếp hạng ưu tiên (chưa chỉnh sửa mã nguồn).

## 4 Giả thuyết khoanh vùng (Scoping Hypotheses)

1. **H1 — Lệch đồng bộ 3 lớp (Repo Root ↔ Plugin Bundle ↔ Local Install):**
   - Trong lúc kiểm tra đầu vào đã ghi nhận `bin/tdq-dispatch.exe` ở repo root vẫn là bản `0.111.0 (e1341f32)` trong khi plugin và bản local đã là `2.0.0 (a73c91a4)` (gây cảnh báo `version mismatch` và fallback khi chạy script từ repo root).
   - Cần rà soát toàn bộ drift giữa `bin/`, `scripts/`, `skills/`, `rules/`, `agents/`, `tdq-config.json`, `mcp_config.json`, và quy trình `install.py` (nguy cơ ghi đè cấu hình Caveman khi nâng cấp).
2. **H2 — Tham chiếu chết, mã dư đa-host & sai lệch hợp đồng CLI/Tài liệu:**
   - Sau đợt chuyển đổi `v2.0.0` xóa hàng trăm tệp cũ, nhiều tài liệu, rule, hoặc script vẫn có thể còn tham chiếu trỏ tới đường dẫn cũ (`CLAUDE_PLUGIN_ROOT`, `tdq-conventions`, `tdq-build`, `codex`, `user-facing-block.md`, `archify-lifecycle.md`) hoặc chênh lệch giữa script ở `scripts/` so với `plugins/tdq-workflow-agy/scripts/`.
3. **H3 — Chất lượng Runtime, Bảo mật & Edge-case Hook/MCP/Installer:**
   - Rà soát `hooks/rust/tdq-dispatch` (selective RTK rewrite, lệnh ghép PowerShell, profile `guided`/`strict`, MCP guard, `SessionStart`/`Stop`), `tdq_setup.py` / `tdq_setup_probe.mjs` (điều tra vì sao `tdq_setup_probe.mjs` báo `archify: not_found` dù T5 render được 110 KB HTML), `tdq_mcp_launcher.mjs`, `mcp_policy.py`, `tdq_state.py`, `tdq_archify.py`.
4. **H4 — Tối ưu AI Harness, Prompt Engineering, Context & Hiệu năng (kèm UX Cổng Duyệt):**
   - Đánh giá cấu trúc `AGENTS.md`, `domain-*.md`, 7 `lang-*.md`, 5 `SKILL.md`, 6 `references/*.md` (nhiều tệp tham chiếu sát trần `3,500` token như `plan-template.md` 3,465 / `report-template.md` 3,433 / `spec-template.md` 3,370), 4 `agents/*.md`, tốc độ CLI/test/verify và mức độ tuân thủ chuẩn Antigravity 2.0 native.
   - Kiểm toán lỗi UX thực tế được người dùng phản ánh (ảnh chụp `media_1795968975554_a4651d7f.jpg`): agent gọi `ask_question` kèm câu dẫn trống hoặc câu rào `"Let me present..."` mà chưa in nội dung Spec/Plan trực tiếp ra chat để user đọc trước khi bấm duyệt. Cần rà soát `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `domain-deep-workflow.md`, và `AGENTS.md` để bổ sung **Approval UX Contract** bắt buộc show nội dung Spec/Plan ra chat trước khi mở giao diện duyệt.

### Phạm vi đã chốt

- **Trong phạm vi:** Đọc, chạy lệnh đo/kiểm chứng chỉ-đọc, thu thập bằng chứng `[EV-*]` + `raw/*.txt`, đối chiếu Red-Team và xuất báo cáo + Archify HTML trong `docs/tdq/`.
- **NGOÀI phạm vi:** Không sửa bất kỳ tệp mã nguồn, skill, hook, script, config hay binary nào ngoài `docs/tdq/`; không đụng máy `haolt`; không push lên `origin`.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Chỉ kiểm toán hệ thống nội bộ; chỉ dùng `antigravity-guide` / `agy-customizations` cục bộ nếu cần đối chiếu |
| Interview | BỎ | Yêu cầu rõ ràng; chỉ xác nhận mức QC tại cổng Spec |
| QC độc lập (`tdq-reviewer` Red-Team) | CÓ | Mức `ultra`: rà chéo các phát hiện `P0`/`P1` và tối ưu chính để loại bỏ false positive |

### Năng lực dùng được

| Skill / Agent | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | plugin:tdq-workflow-agy | NỀN | Điều phối request `investigate` |
| `tdq-spec` | plugin:tdq-workflow-agy | NỀN | Viết spec điều tra |
| `tdq-plan` | plugin:tdq-workflow-agy | NỀN | Lập kế hoạch shard kiểm toán |
| `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Kiểm chứng QC-I1..I4 và xuất báo cáo |
| `tdq-explorer` | plugin:tdq-workflow-agy | DÙNG | Quét mã nguồn & thu thập bằng chứng theo shard |
| `tdq-reviewer` | plugin:tdq-workflow-agy | DÙNG | Phản biện Red-Team độc lập ở pha QC |
| `antigravity-guide` | built-in | DÙNG | Đối chiếu thực hành chuẩn Antigravity 2.0 khi kiểm H4 |
| `agy-customizations` | built-in | DÙNG | Đối chiếu cấu trúc rules/skills/agents/plugins AGY 2.0 |
| Các skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |
