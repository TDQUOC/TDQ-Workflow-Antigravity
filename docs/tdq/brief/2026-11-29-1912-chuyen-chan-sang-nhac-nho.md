# 2026-11-29-1912-chuyen-chan-sang-nhac-nho

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> hiện tại tôi thấy tdq workflow block rất nhiều thứ liệu có thể mở request update đưa từ việc cố gắng chặn thì đi về reminder và intruct không?

### Đọc hiểu bước đầu

- **Mục tiêu:** Chuyển các cơ chế chặn cứng (`deny` / `block`) quá gắt trong TDQ Workflow (các hook `PreToolUse`, `Stop`, `mcp_policy` / `lsp_gate` / `bash_gate` trong cả Rust `tdq-dispatch` và Python fallback) sang hướng **nhắc nhở (`reminder`) và hướng dẫn (`instruct`)** để không gây tắc nghẽn trải nghiệm làm việc thực tế (ví dụ bị chặn liên tục các tool MCP ngoài như `robloxstudio`, chặn search/shell quá tay…).
- **Phạm vi dự kiến:** Kiểm kê toàn bộ các điểm `block`/`deny` hiện có trong `hooks/rust/tdq-dispatch`, `hooks/scripts/`, `scripts/mcp_policy.py`, cấu hình `tdq_config.py`, đồng bộ sang `plugins/tdq-workflow-agy` và bộ test.
- **Yêu cầu bổ sung đã chốt khi chọn pipeline:** Chạy `lane=full`, `work_kind=investigate`, nhánh `docs/chuyen-chan-sang-nhac-nho` (từ `dev`). Request này **chỉ khảo sát, kiểm kê, xuất báo cáo và đề xuất kiến trúc**, **chưa thay đổi mã nguồn**.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: 42 skill trên đĩa (23 khớp bộ lọc, 19 ẩn), cộng skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-setup`, `tdq-status`, `tdq-lean` | `plugin:tdq-workflow-agy` / `plugin:tdq-workflow` | NỀN | Khung vận hành pipeline TDQ (`full + investigate`) và phân tích độ gọn |
| Đã xét 34 skill khác (gồm 19 skill ẩn trên đĩa + built-in như `gdocs`, `gdrive`, `chrome-devtools`, `gemini-api-*`, …) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Khảo sát sơ bộ (shallow — `work_kind=investigate`)

- **Kiến trúc hiện tại (`docs/kien-truc.md`):**
  - Đã có tiền lệ thiết kế ngày `2026-07-29` ("hook chỉ nhắc và kiểm bằng hiệu ứng thật, không trả `deny` vì lý do chưa duyệt"), nhưng sau đó phát sinh thêm các lớp chặn mới: `search_gate` (`TDQ:SEARCH`, `2026-10-03`), `lsp_gate` (`TDQ:LSP`, `2026-10-08`), `mcp_policy` quarantine (P0), `edit_gate`/`bash_gate`/`stop_gate` và bản cổng hóa Rust `hooks/rust/tdq-dispatch`.
- **Điểm vào (entry points) phát hiện qua Grep + Graphify:**

| Vùng file chạm (đọc khảo sát) | Phát hiện qua lớp nào | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (79 khớp `deny`/`TDQ:`), `stop_streak.rs`, `pre_invocation.rs`, `protocol.rs` | Grep + Graphify | Đường chạy chính (`hot path`) của mọi hook trên Antigravity và Claude Code (`tdq-dispatch.exe`) |
| `hooks/scripts/edit_gate.py` (27), `stop_gate.py` (24), `bash_gate.py` (20), `agy_pretooluse_gate.py` (5), `agy_stop_gate.py` (7), `codex_edit_gate.py` (5), `lsp_gate.py` (2), `search_gate.py` (1), `read_gate.py` (3), `ask_gate.py` (3), `_common.py` (21) | Grep + Graphify (`affected block`) | Các hook Python fallback và định nghĩa `block()` / `deny()` cho Claude Code, Antigravity, Codex |
| `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `scripts/tdq_config.py` | Grep | Chính sách cách ly MCP ngoài (`mcp_quarantine_enabled=true`, giao `baseline_trusted & trusted`), gây chặn cứng hàng loạt tool MCP bên thứ ba (như `robloxstudio`) |
| `scripts/tdq_state.py`, `scripts/doc_lint.py` | Grep + `docs/kien-truc.md` | Các cổng chặn ở tầng CLI (`init` LSP gate, `approve spec` R14, bảo vệ `state.json`) |
| `hooks/hooks.json`, `plugins/tdq-workflow-agy/hooks.json` | Đọc trực tiếp | Bảng nối sự kiện `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop` |

- **4 giả thuyết cần kiểm chứng sâu ở phase `implement`:**
  - **H1 (Phân mảnh chặn cứng):** Số điểm chặn cứng (`deny`/`block`) thực tế đã phình to vượt xa triết lý `2026-07-29`, phân tán giữa Rust (`pre_tool_use.rs`), Python fallback (`hooks/scripts/*.py`) và CLI (`scripts/*.py`), tạo nhiều điểm ma sát không tương xứng rủi ro.
  - **H2 (MCP Quarantine P0 là nguồn ma sát lớn nhất với MCP bên thứ ba):** `mcp_quarantine_enabled=true` kết hợp phép giao `baseline_trusted & trusted` và duyệt lẻ từng `server::tool` khiến mọi MCP ngoài (Roblox, Unity, Figma…) bị chặn liên hoàn mà agent không thể tự xử lý.
  - **H3 (Khả năng chuyển đổi theo cơ chế host):** Trên Antigravity và Claude Code, `PreToolUse` và `Stop` hỗ trợ bơm lời nhắc/chỉ dẫn (`additionalContext` / `systemMessage` / `allow` + reminder) thay vì `deny`/`block`; tuy nhiên cần kiểm chứng giới hạn cụ thể trên từng host (ví dụ Codex `PreToolUse` chỉ có `deny` theo ghi chú `2026-10-03` trong `docs/kien-truc.md`).
  - **H4 (Ranh giới an toàn tối thiểu):** Phần lớn cổng quy trình (search quota, đọc/sửa file theo phase, MCP write trên server người dùng chủ động gắn, `stop_gate` worklog) có thể hạ xuống `reminder`/`instruct` (hoặc chặn mềm có tự thoát), chỉ còn một tập nhỏ bất biến an toàn thực sự cần đánh giá giữ hay chuyển sang opt-in `strict`.

### Tri thức & quyết định đã chốt

- **Định hướng báo cáo:** Không chọn sẵn một thái cực mà lập ma trận so sánh đầy đủ **3 phương án** (`Mềm toàn phần` / `Cân bằng giữ chốt an toàn tối thiểu` / `Chặn có lối thoát nhanh`) kèm **1 phương án khuyến nghị** có căn cứ kỹ thuật và đánh đổi rủi ro rõ ràng.
- **Phạm vi kiểm kê:** Toàn bộ hệ thống TDQ Workflow — gồm hook Rust (`hooks/rust/tdq-dispatch`), hook Python fallback (`hooks/scripts/*.py`), chính sách MCP Quarantine (`scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `scripts/tdq_config.py`), cổng CLI (`scripts/tdq_state.py`, `scripts/doc_lint.py`), và khác biệt cơ chế hook giữa 3 host (Antigravity, Claude Code, Codex).
- **Ranh giới bất biến của request này:** `work_kind=investigate` — **tuyệt đối không sửa mã nguồn sản phẩm** trong nhánh này; chỉ xuất báo cáo kiểm kê + đề xuất thiết kế (Markdown + Archify HTML) và sổ bằng chứng `evidence.jsonl`.
- **Mức QC đã chốt:** `full` (`QC-I1..I4`: 100% mã bằng chứng khớp đĩa `path:line`, không bịa số liệu, gắn nhãn độ tin cậy, kiểm tra `git diff` chỉ chạm `docs/`).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Nghiên cứu hoàn toàn nội bộ trên mã nguồn TDQ Workflow (hooks Rust/Python, MCP policy, CLI và adapter các host có sẵn trong repo) |
| Interview | CÓ | Đã hoàn tất 1 vòng chốt định hướng 3 phương án, phạm vi toàn hệ thống và mức QC `full` |
| Phân tách subagent khảo sát (`implement`) | CÓ | Tách 3 trục đọc độc lập (Rust `tdq-dispatch` + host protocol / Python fallback hooks + CLI gates / `mcp_policy` + config + `docs/kien-truc.md`) để kiểm kê 100% điểm chặn không sót |
| QC bằng chứng (`QC-I1..I4`) | CÓ | Người dùng chốt `muc_qc=full` — đối chiếu 100% trích dẫn `path:line`, gắn nhãn độ tin cậy và kiểm `git diff` không chạm mã nguồn |
| Báo cáo + Archify HTML (`report`) | CÓ | Đầu ra cốt lõi của request: `docs/tdq/reports/<slug>.md` + bản trực quan `docs/tdq/reports/<slug>.html` |

## Hỏi đáp

1. **Định hướng ranh giới giữa `reminder`/`instruct` và chặn cứng trong báo cáo đề xuất:**
   - **Trả lời:** So sánh 3 phương án (`Mềm toàn phần` / `Cân bằng giữ chốt an toàn tối thiểu` / `Chặn có lối thoát nhanh`) và đề xuất 1 phương án khuyến nghị.
2. **Phạm vi kiểm kê các điểm chặn trong báo cáo:**
   - **Trả lời:** Toàn bộ TDQ Workflow — gồm cả hook Rust + Python fallback, MCP Quarantine, cổng CLI (`init` LSP, `approve spec`) và khác biệt giữa các host (Antigravity, Claude Code, Codex).
3. **Mức QC cho request khảo sát và báo cáo này:**
   - **Trả lời:** `full` — DoD + đối chiếu chéo bằng chứng `QC-I1..I4` (100% `path:line` khớp đĩa, gắn nhãn độ tin cậy, kiểm tra không chạm mã nguồn).


