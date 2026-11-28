# BRIEF — Điều tra lỗi hook chặn duyệt trên giao diện câu hỏi và đề xuất hướng sửa
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> hiện tại đang có vấn đề khi ở các cổng duyệt ở câu hỏi interface thì khi mà tôi bấm duyệt trên đó vẫn bị hook chặn hãy check xem tại sao và cho tôi đề xuất làm sao để fix triệt để, hãy mở request và trả ra report đề xuát cho tôi

- **Mục tiêu:** Tìm đúng nguyên nhân gốc rễ khiến thao tác bấm duyệt qua giao diện câu hỏi native (`ask_question` / `AskUserQuestion`) vẫn bị hook `[TDQ:APPROVE]` hoặc cổng duyệt liên quan chặn, đồng thời đề xuất phương án sửa triệt để đa nền tảng kèm báo cáo chi tiết.
- **Phạm vi ban đầu:** Khảo sát chuỗi sự kiện giữa `ask_question` / `AskUserQuestion`, `prompt_context.py`, `bash_gate.py`, `edit_gate.py`, `ask_gate.py`, bộ định tuyến Rust `tdq-dispatch` và `scripts/tdq_state.py`; chưa chỉnh sửa mã nguồn vận hành trước khi chốt hướng sửa.
- **Điểm cần làm rõ:** Chọn pipeline (`express` hay `deep`) để khởi tạo request và xuất báo cáo đề xuất.

## Hiểu & kiến thức

- **Sức khỏe nền tảng (`tdq_lsp.py check`):** Đạt `5/8` bậc, smoke cả `3/3` tầng (`grep`, `LSP`, `graphify`) hoạt động bình thường; áp dụng `--bo-qua-lsp` hợp lệ cho tác vụ điều tra và sẽ đối chiếu 3 chiều trong pha thực thi.
- **Các điểm vào mã nguồn đã xác định (khảo sát nông):**
  - `hooks/scripts/bash_gate.py:75-128`: chặn `[TDQ:APPROVE]` khi chạy `tdq_state.py approve` nếu thiếu `approve_pending` có `matched=True` trong `turns-<sid>.jsonl`.
  - `hooks/scripts/prompt_context.py:600-725`: tín hiệu `approve_pending` và `git_grant` hiện chỉ được sinh khi mở lượt mới ở `UserPromptSubmit`/`PreInvocation`, không sinh khi `ask_question` hoặc `AskUserQuestion` trả kết quả giữa lượt.
  - `hooks/scripts/edit_gate.py` & `hooks/scripts/ask_gate.py`: đồng kiểm soát trạng thái `[TDQ:APPROVE]` và nhắc nhở `[TDQ:ASK]` cho `ask_question`.
  - `hooks/rust/tdq-dispatch/src/events/{pre_tool_use.rs,post_tool_use.rs,pre_invocation.rs,user_prompt_submit.rs}`: lớp định tuyến nhanh, giữ `turn-meta-<sid>.json` (`git_grants`) và ghi lịch sử phiên.
  - `scripts/tdq_state.py:2651-2861`: `_cli_approve` ghi nhận duyệt spec/plan/quick/mode vào `state.json`.
- **4 giả thuyết có thể kiểm chứng sai (Falsifiable Hypotheses):**
  - **H1 — Đứt mạch sự kiện giữa lượt:** Người dùng bấm duyệt qua `ask_question`/`AskUserQuestion` chỉ hoàn thành một tool call (`PostToolUse`) chứ không tạo sự kiện `UserPromptSubmit`/`PreInvocation` mới, nên `turns-<sid>.jsonl` vẫn trống hoặc còn dấu từ lúc hỏi ban đầu dẫn tới `bash_gate` chặn `[TDQ:APPROVE]`.
  - **H2 — Chuỗi hai cổng liên tiếp trong cùng lượt (`spec` → `plan`, `plan` → `mode`):** Ngay cả khi có dấu lượt đầu, chuyển trạng thái nội bộ sang cổng kế tiếp không cập nhật lại `approve_pending` nếu lần hỏi tiếp theo dùng `ask_question`.
  - **H3 — Cổng duyệt lệnh Git (`[TDQ:GIT]`) & các cổng xác nhận khác:** `git_grants` trong `turn-meta-<sid>.json`, `mcp_policy` và `escalate-to-build` cũng có nguy cơ thiếu cầu nối tương ứng khi người dùng chọn qua hộp thoại UI.
  - **H4 — Rủi ro giả mạo nếu mở tin cậy mù từ `PostToolUse`:** Nếu cho phép tool response ghi nhận duyệt mà không ràng buộc đúng tool native không bị bọc MCP (`!is_mcp_wrapper`) và chữ ký phiên hợp lệ, prompt injection hoặc tool trả chữ `"duyệt"` có thể tự mở khóa cổng duyệt.

## Hỏi đáp

- **Câu 1 (2026-11-29T00:23:35+07:00):** Bạn muốn chạy pipeline nào cho yêu cầu điều tra lỗi hook chặn duyệt trên giao diện câu hỏi (loại request: docs · work_kind: investigate)?
  - Tùy chọn: `A (đề xuất): Chế độ nhanh (express)` · `B: Chế độ chuyên sâu (deep)`
  - Người dùng chọn: `A1: (Recommended) Chế độ nhanh (express) — Phù hợp yêu cầu điều tra đã rõ đầu ra, chỉ qua 1 cổng duyệt mini-plan rồi phân tích sâu và xuất báo cáo đề xuất + Archify HTML`
