# BRIEF — Khôi phục Bộ lõi Hành vi TDQ Workflow (5 Trụ cột) Giữ Hiệu năng Cao

Ngày: 2026-12-01 · Mã yêu cầu: `2026-12-01-1546-restore-tdq-core-behavior` · Nhánh: `feat/restore-tdq-core-behavior` (`nhanh_goc`: `dev`)

## Nguyên văn

1. *"hiện nay tdq-workflow bị mất bộ core ban đầu rồi thì phải, đáng lí khi nhận yêu cầu nên anaylisis câu hỏi và resource hiện có, và resreach (đc quyền resreach mọi lúc trong spec/plan/analysis) và luôn interview để clear rõ ràng người dùng muốn gì nhưng tôi thấy sau khi optimize mất luôn cái đó r, hãy check giúp tôi liệu có đúng không và cho tôi phương án fix để đảm bảo quality, vì cần interview để làm rõ người dùng muốn gì, vì ko phải lcus nào promt ban đầu cũng đầy đủ thông tin"*
2. *"okay note phương án 1 đi (note vào proejct chưa làm ở turn này gom lại làm luôn lượt) và tôi cũng muốn resreach thêm là đáng lí ở pha implement là ko hỏi nữa sẽ làm e2e plan nhưng gần đây thấy có hỏi ở pha implement? check xem tại sao và tiện thể check xem còn đi đúng basic tunr ban đầu không? và sreach xem còn mất gì so với tổng bộ tính năng của tdq-workflow không? và report lại 1 lượt"*
3. *"vậy tổng bạn có đè xuất gì để xử lí kéo lại behavior nhưng vãn keep high performance không? show full đề xuất ra chat giúp tôi nha"*
4. *"okay ổn á, hãy phân tích và handle cả 5 trụ cột trong 1 đợt được không? nếu được thì phân tích và lên dev plan/spec chi tiết giúp tôi đi"*

## Hiểu & kiến thức

- **Nguồn khảo sát & kiểm chứng (`/swarm` 4 worker + Red-Team):** Đã kiểm chứng toàn diện trong [2026-12-01-tdq-v2-core-recovery-audit.md](../research/2026-12-01-tdq-v2-core-recovery-audit.md). Xác nhận từ mốc tái cấu trúc `6ce03f5e` (v2.0.0) tới `HEAD` v2.1.0, bộ lõi tiền kỳ (phân tích tài nguyên, Research Anytime, phỏng vấn 2 tầng), kỷ luật chạy E2E 1 mạch ở `implement -> qc -> report`, thang 7 bậc `TDQ:GON` / SOLID, Accessibility-first UI check và nhiều phanh hook Rust (`[TDQ:ASK]`, `reset_stop_streak`, `Stop --deep-only`, `phase=analyze`, `phase=mode`) bị mất hoặc đứt dây nối.
- **Kết quả B0 (`tdq skill --match`):** Chọn `DÙNG` đối với `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, và `NỀN` đối với `plugin`, `agy-customizations` (phần còn lại `KHÔNG — khác lĩnh vực`).
- **Ràng buộc trích từ `docs/kien-truc.md`:**
  - Chỉ `tdq_state.py` ghi `docs/tdq/state.json`.
  - Kiến trúc thuần `AGY-Native v2.1.0`: `AGENTS.md <= 2,500 B` raw LF, tổng always-on `<= 5,000 B`, đúng `5` skills, `4` agents (`tdq-reviewer` chỉ đọc), `<= 5` hook entries trên `3` events (`SessionStart`, `PreToolUse`, `Stop`), `0 .pyc` trong plugin.
  - 3 tầng ngôn ngữ + `i18n-allow`; `vung-cham` khi thi công và `tron-bo` ở QC; R14 bắt buộc đo trước mọi ngưỡng số; `dev` làm `nhanh_goc`.
- **Số liệu nền hiện trạng trước thi công:**
  - `plugins/tdq-workflow-agy/rules/AGENTS.md`: `2,437 B` raw LF (`<= 2,500 B`, dư `63 B`); tổng always-on khoảng `3,503 B` / `5,000 B`; `hooks.json` gồm `5` entries / `3` events.
  - `docs/architecture/index.html`: `246,969 B` (`< 260,000 B`), `123/123` tệp lõi không thiếu hụt (`status = current`, Rust CLI đo cuối phiên trước `42 ms`).
  - Lỗi tồn đọng phát hiện sẵn: `domain-deep-workflow.md:25-26` (R5 48 từ & thiếu `i18n-allow`), `report-template.md:16-21` (thụt nhầm lệnh merge xuống nhánh `"chưa"`), `tdq-plan/SKILL.md:19` (`tdq_bench.py` thiếu trong plugin), `soul.md:65` (đường dẫn cũ `tdq-conventions`), `plugin.json:6` thiếu `analyze`.
  - Môi trường build Rust 3 hệ điều hành sẵn sàng trên Windows (local), Linux (`ubuntu-100-95`) và macOS (`mbair` — `Darwin arm64`, `cargo 1.100.0`).

### Phạm vi đã chốt

- **Trong phạm vi (gồm trọn 5 trụ cột + mở rộng P2 đã duyệt ở A2):**
  1. **Trụ cột 1 — Nạp phân tầng giữ Always-on mỏng:** Vi chỉnh `AGENTS.md` trong trần `<= 2,500 B` raw LF (chốt Ambiguity Gate + Escape rule cho Fast Path, tách rạch ròi Interview `ask_question` vs 4 cổng Approval & cấm hỏi giữa `implement`/`qc`, quyền Research Anytime); thêm **4 tệp reference gọn** dưới `skills/tdq-deep/references/` (`analyze-research.md`, `interview.md`, `build-quality.md`, `governance-addons.md` gồm `tdq-lean`/Debt Ledger, vòng đời tri thức `knowledge-template.md`, `eval-enable`, thang Model/Effort AGY 2.0), mỗi file `<= 3,500` token.
  2. **Trụ cột 2 — Khôi phục đúng đường ray Basic Turn:** Sửa `domain-deep-workflow.md` (kèm L25–L26), `domain-mcp-first.md`, `tdq-deep/SKILL.md` (thêm `set phase=analyze`, đảo thứ tự viết `brief`, Express `quick_analyze`, bug triage gọn, xử lý `phase="mode"`, `escalate-to-build`, `reset-breaker`, `STATUS: blocked`, E2E 1 mạch `implement -> qc -> report`), `tdq-spec/SKILL.md` (Grounding + R14 + back-edge `§7`), `tdq-plan/SKILL.md` (Ground Before Drafting + Pass-1 scaffolder + 5-Question Self-Review), `tdq-qc-report/SKILL.md` + `qc.md` (Master Registry Gate, `lech_spec`, `tdq_meta_gate.py`, `tdq test vung-cham`/`smoke-e2e --changed`, Accessibility-first UI audit) + `report-template.md:16-21`, `tdq-explorer.md` (`search_web` + Debug-RCA) + `tdq-reviewer.md`, `soul.md:65`, `plugin.json:6` ↔ `agy_manifests.py:20`.
  3. **Trụ cột 3 — Giữ tốc độ cao:** Offload research vào `docs/tdq/research/` với digest `<= 1,500` ký tự; One-Batch read-only vs Anti-Batch TDD; tách `vung-cham` vs `tron-bo`; Accessibility-first trước `tdq_vision_diff.py`; ship `plugins/tdq-workflow-agy/scripts/tdq_bench.py` + nối passthrough `tdq bench` trong Rust (`passthrough.rs`, `cli/mod.rs`) và map node vào `docs/tdq/models/registry/`.
  4. **Trụ cột 4 — Khóa cơ học O(1) & `doc_lint` R19 (Rust + Python + build 3 OS):** Vá bug `reset_stop_streak()` ngay trong `PreToolUse --edit-guard` & `SessionStart` (`0` entry mới); siết `Stop --deep-only` (`continuation_active`, `streak <= 2`, checkbox `Q` ở `qc`, `subagent` chỉ miễn khi `dispatched_count > 0`); gộp `|ask_question` vào 1 matcher `PreToolUse` để kích hoạt cảnh báo mềm `[TDQ:ASK]` qua `handle_ask_tool` (vẫn giữ `5` entries / `3` events ở `hooks.json` & `agy_manifests.py`); thêm `doc_lint` **R19** (`R19_MOC = "2026-12-01-1546"`) đồng bộ 1:1 giữa Python `doc_lint.py` và Rust `doc_lint_cmd.rs` kiểm tra `§1b` (`Research`/`Interview` `CÓ|BỎ` + lý do) và `§7 Câu hỏi còn mở` rỗng; biên dịch & đồng bộ binary 3 OS.
  5. **Trụ cột 5 — Chống tái phình & Kiểm chuẩn QC `ultra`:** Giữ đúng `5` skills, `4` agents, `version: "2.1.0"`, đồng bộ LF dual-tree, 3 bản `token-budget.json`, Master Architecture Portal `status=current` (`100%` tệp lõi), `agy plugin validate --strict`, trọn bộ pytest + cargo test 3 OS + subagent độc lập `tdq-qc-tester` & `tdq-reviewer`.
- **NGOÀI phạm vi:** Không nâng phiên bản (`"2.1.0"`), không thêm skill thứ 6 (`tdq-intake`) hay agent thứ 5, không bật lại event `PostToolUse`/`UserPromptSubmit` hoặc vượt `5` hook entries, không khôi phục lớp đa-host cũ (`codex-mode`, `ultracode`, `CLAUDE_PLUGIN_ROOT`, `user-facing-block`, `lane-decision` cho việc nhỏ), không tự `git push` lên remote.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web & mã nguồn | CÓ | Đã hoàn tất kiểm toán `/swarm` 4 worker đối chiếu pre-v2.0.0 (`3812f6ae`) vs `HEAD` v2.1.0 và ghi tại `docs/tdq/research/2026-12-01-tdq-v2-core-recovery-audit.md` |
| Interview | CÓ | Người dùng đã trả lời đủ 4 câu hỏi chốt thiết kế (A1–A4), không còn điểm mơ hồ |
| QC độc lập (agent) | CÓ | Người dùng chọn `muc_qc = ultra` (`tdq-qc-tester` + Red-Team `tdq-reviewer` + test 3 OS) |

## Hỏi đáp

- **Câu 1 (Cơ chế phanh `[TDQ:ASK]` khi agent gọi `ask_question` giữa pha `implement` hoặc `qc` — Trụ cột 4):**
  - *Đáp án người dùng chọn:* `(Recommended)` **Cảnh báo mềm (`remind` qua `handle_ask_tool` có sẵn) + gộp `|ask_question` vào 1 matcher `PreToolUse` (giữ nguyên `5` entries, tốn ~1 ms khi gọi `ask_question`)**.
- **Câu 2 (Phạm vi các hạng mục tùy chọn ở P2 có gom chung vào đợt này không?):**
  - *Đáp án người dùng chọn:* **Gộp toàn bộ gồm cả `doc_lint` R19 lẫn các ref phụ trợ (`tdq-lean`, `knowledge-template`, `eval-enable`)**.
- **Câu 3 (Cách xử lý lỗi gãy link `tdq_bench.py` cho `tdq-plan`):**
  - *Đáp án người dùng chọn:* `(Recommended)` **Ship `tdq_bench.py` vào `plugins/tdq-workflow-agy/scripts/` + nối passthrough `tdq bench` trong Rust CLI để dự án ngoài và nội bộ gọi đồng nhất**.
- **Câu 4 (Mức kiểm thử chất lượng `muc_qc` cho đợt gộp cả 5 trụ cột):**
  - *Đáp án người dùng chọn:* `(Recommended)` **`ultra`** — full test 3 OS + trọn bộ pytest + `doc_lint` + `token_budget` + `agy plugin validate` + cặp subagent độc lập `tdq-qc-tester` và Red-Team `tdq-reviewer`.
