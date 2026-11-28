# BÁO CÁO ĐỀ XUẤT — Khắc phục triệt để lỗi hook chặn duyệt trên giao diện câu hỏi

Ngày: 2026-11-29 · Mã yêu cầu: 2026-11-29-0018-loi-hook-chan-duyet-ui · Work kind: investigate
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Khi bạn bấm đồng ý trên hộp thoại câu hỏi giao diện, hook vẫn chặn vì không nhận tín hiệu duyệt. Hệ thống hiện chưa lắng nghe sự kiện hoàn tất hộp thoại để mở cổng trong nhật ký phiên. Ngoài ra, bộ lọc từ khóa còn đánh trượt nhầm vì phần mô tả giải thích đi kèm mỗi nút chọn. Báo cáo này trình bày 6 nguyên nhân đã kiểm chứng và đề xuất kiến trúc cầu nối an toàn đa nền tảng để sửa triệt để.

**Trước request (trạng thái/flow):** Sau đợt ưu tiên mở hộp thoại câu hỏi native (`ask_question` trên Antigravity và `AskUserQuestion` trên Claude Code), người dùng chọn phương án duyệt qua UI nhưng vẫn thường xuyên vấp chặn `[TDQ:APPROVE]` hoặc `[TDQ:GIT]`. Lỗi xảy ra khi người dùng không gõ một lượt chat mới mà bấm trả lời hộp thoại giữa lượt, hoặc duyệt nối tiếp hai cổng liên tiếp.

**Sau request (trạng thái/flow):** Đã xác định đầy đủ `6` điểm gãy cấu trúc trên cả hai nhánh thực thi (nhị phân Rust `tdq-dispatch` và Python fallback) trên cả hai nền tảng, kèm `6` thực nghiệm phản chứng thành công trong sandbox cô lập và bản thiết kế sửa triệt để sẵn sàng nâng cấp sang pha triển khai khi bạn đồng ý:

- **Chốt đúng nguyên nhân gốc rễ (`[EV-001]`–`[EV-006]`):** Chuỗi đứt gãy gồm `4` tầng từ cấu hình `PostToolUse` thiếu matcher câu hỏi UI, tầng `PostToolUse` im lặng không sinh `signal`, bộ phân loại đánh rớt định dạng `"A1: (Recommended) ..."`, cho tới dòng gán đè `prompt` trong `prompt_context.py`.
- **Thiết kế giải pháp triệt để (Phương án A khuyên dùng):** Nối sự kiện `PostToolUse` của `ask_question` / `AskUserQuestion` qua một bộ xử lý dùng chung có kiểm soát nguồn (`!is_mcp_wrapper`, `!is_subagent`), tách phần mô tả giải thích sau ` — ` khi khớp tùy chọn gốc, và cấp tín hiệu chính xác cho đúng cổng đang chờ.

**Đã test gì:**
- Kiểm tra chéo 3 chiều trên mã nguồn `hooks/hooks.json`, `tools/patches/agy_manifests.py`, `hooks/rust/tdq-dispatch/`, `hooks/scripts/`, `plugins/tdq-workflow-agy/` và `scripts/tdq_state.py`.
- Chạy bộ tái hiện phản chứng `docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/repro_rca.py` trên thư mục tạm cô lập chống chạm dữ liệu thật, gọi trực tiếp `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `bin/tdq-dispatch.exe`, `hooks/scripts/prompt_context.py` và `hooks/scripts/bash_gate.py`.

**Kết quả test:**
- Đã tái hiện thành công `6/6` kịch bản lỗi thực tế ghi vào [evidence.jsonl](../artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/evidence.jsonl) (`raw/EV-001.txt` đến `raw/EV-006.txt`).
- Xác nhận bằng số đo thực: `EV-001` và `EV-003` bị `bash_gate.py` chặn với `[TDQ:APPROVE]`, `EV-005` bị Rust `PreToolUse` chặn với `[TDQ:GIT]`, `EV-002` vắng mặt trên `100%` matcher `PostToolUse`, `EV-004` đánh trượt chuỗi `"A1: (Recommended) Duyệt spec — xác nhận phạm vi"` và `"(không force-push)"`, còn `EV-006` đánh rớt đầu vào `"duyệt nhanh"` khi nằm ở trường `user_message`.

## 1. Nguyên nhân gốc rễ (`Point-of-Commitment` → `Manifestation`)

Toàn bộ cơ chế khóa duyệt của TDQ dựa trên nhật ký đơn lượt `turns-<sid>.jsonl` và thẻ `turn-meta-<sid>.json`. Mỗi lần gọi `scripts/tdq_state.py approve`, bộ phân tích Rust [command_parser.rs](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/rust/tdq-dispatch/src/command_parser.rs#L1281) xếp `tdq_state.py` vào nhóm chuyển tiếp sang Python ([pre_tool_use.rs](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs#L1931)), kích hoạt [bash_gate.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/bash_gate.py#L96-L129). Khi thấy `turn_start` nhưng thiếu dòng `signal` có `matched=true` cho đúng cổng, hệ thống chặn `[TDQ:APPROVE]`. Khi bấm qua hộp thoại UI thay vì gõ chat, `6` mắt xích sau gây ra lỗi:

1. **`[EV-002]` `[Verified]` `PostToolUse` bỏ sót hoàn toàn công cụ hỏi UI trong `hooks.json`:**
   - Tại [hooks/hooks.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/hooks.json#L103-L122) (Claude Code), danh sách `PostToolUse` chỉ bắt MCP LSP, `Bash|PowerShell`, `search_web` và subagent. Công cụ `AskUserQuestion` chỉ có mặt ở `PreToolUse` dòng `85`, hoàn toàn vắng mặt ở `PostToolUse`.
   - Tại [tools/patches/agy_manifests.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/tools/patches/agy_manifests.py#L90-L98) và [plugins/tdq-workflow-agy/hooks.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/plugins/tdq-workflow-agy/hooks.json#L58-L69) (Antigravity), `tdq-post-tool-observe` chỉ bắt tìm kiếm, MCP và subagent, không hề có `ask_question|ask_user_question`. Vì vậy khi người dùng bấm chọn trên UI, sự kiện `PostToolUse` không bao giờ chạy.

2. **`[EV-001]` `[Verified]` Bộ xử lý `PostToolUse` ở cả Rust và Python bỏ qua phản hồi hộp thoại:**
   - Kể cả khi gọi trực tiếp [post_tool_use.rs](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/rust/tdq-dispatch/src/events/post_tool_use.rs#L165-L191) (Rust) hay [dispatch.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/plugins/tdq-workflow-agy/hooks/scripts/dispatch.py#L177-L183) cùng [search_observe.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/search_observe.py#L180-L220) (Python), cả hai nhánh chỉ xử lý spawn subagent và thống kê tìm kiếm. Không có đoạn mã nào đọc câu trả lời của người dùng từ `response`/`tool_response` để ghi `signal` `approve_pending(matched=true)` vào `turns-<sid>.jsonl`.
   - Trong thử nghiệm `EV-001`, sau khi mô phỏng hoàn tất `ask_question` với câu trả lời `"A1: (Recommended) Duyệt nhanh"`, tệp `turns-<sid>.jsonl` giữ nguyên trạng thái `matched: false`, và lệnh `tdq_state.py approve quick` ngay sau đó bị `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` chặn với `decision: "deny"` và thông báo `[TDQ:APPROVE]`.

3. **`[EV-003]` `[Verified]` Bẫy duyệt nối tiếp 2 cổng trong cùng một lượt (`spec` → `plan` hoặc `plan` → `mode`):**
   - Hàm `_check_signal_mismatch` tại [bash_gate.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/bash_gate.py#L96-L129) đối chiếu đúng tên cổng qua bảng `SIGNAL_TARGETS` ở dòng `77`. Nếu người dùng duyệt `spec` bằng chat (ghi `signal` đích `spec`), rồi trong cùng lượt agent lập xong `plan` và bật `ask_question` hỏi duyệt `plan`, hộp thoại UI không tạo lượt mới và cũng không ghi `signal` cho `plan`.
   - Trong thử nghiệm `EV-003`, dù `turns-<sid>.jsonl` đã có `signal(target="spec", matched=true)`, lệnh `approve plan` kế tiếp vẫn bị chặn ngay với thông báo `did not approve plan` (`[TDQ:APPROVE]`). Lỗi tương tự xảy ra giữa `approve plan` và chọn `mode` khi dùng hộp thoại `ask_question`.

4. **`[EV-004]` `[Verified]` Bộ phân loại văn bản gãy trên định dạng thật của `ask_question` và mô tả có chữ phủ định:**
   - Kết quả `ask_question` thực tế trả về dạng `"A1: (Recommended) <nhãn tùy chọn đầy đủ>"` (nhiều câu thì có nhiều dòng `A1:`, `A2:`). Regex `LETTER` tại [prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/prompt_context.py#L83-L88) chỉ khớp một chữ cái đứng riêng (`a` hoặc `1a`), nên bỏ lọt `"A1: ..."`.
   - Khi rơi sang đối chiếu `AGREE + OBJECT`, regex `QUESTION` ở [prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/prompt_context.py#L62-L68) cấm các từ như `không`, `xác nhận`, `confirm`, còn `_GIT_GRANT_NEG_RE` ở dòng `120-123` cấm mọi chuỗi chứa `không`. Kết quả thực đo cho thấy `"A1: (Recommended) Duyệt spec — xác nhận phạm vi"` trả `False`, `"A1: (Recommended) Chế độ nhanh (express)"` trả `False`, và `"A1: (Recommended) Duyệt git push 4 nhánh (không force-push)"` trả `[]` dù người dùng chọn nút đồng ý.

5. **`[EV-005]` `[Verified]` Cổng `[TDQ:GIT]` (`git push`, `reset --hard`, `clean -f`) mất quyền khi xác nhận qua hộp thoại:**
   - Quyền `git_grants` trong `turn-meta-<sid>.json` chỉ được cấp duy nhất tại `UserPromptSubmit` ([user_prompt_submit.rs](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/rust/tdq-dispatch/src/events/user_prompt_submit.rs#L23-L61)) hoặc `_mint_agy_turn_meta` khi mở lượt mới. Hàm `verify_turn_git_grants` tại [pre_tool_use.rs](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs#L1197-L1271) từ chối mọi `git push` nếu thiếu `"push"` trong `meta.git_grants`.
   - Trong thử nghiệm `EV-005`, xác nhận `"A1: (Recommended) Duyệt git push lên origin"` qua `ask_question` xong vẫn bị `tdq-dispatch.exe` chặn cứng với `[TDQ:GIT]`.

6. **`[EV-006]` `[Verified]` Lỗi ghi đè `prompt` làm rớt đầu vào ở `user_message` và `transcriptPath`:**
   - Tại [hooks/scripts/prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/prompt_context.py#L431) (và dòng `485`), mã đọc được `user_message` ở đầu hàm `main()`, nhưng vào nhánh `if pending:` ở dòng `485` lại gán `prompt = payload.get("prompt") or ""`. Lỗi y hệt nằm ở dòng `671` của bản plugin Antigravity ([plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py#L611-L671)), xóa trắng chuỗi vừa khôi phục từ `lastUserInput` hay `_extract_transcript_human_prompt`.
   - Trong thử nghiệm `EV-006`, gửi `{"user_message": "duyệt nhanh"}` khiến `prompt_context.py` ghi `matched: false` và in cảnh báo `NOT clearly an approval`. Các cổng mở rộng như [mcp_policy.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/scripts/mcp_policy.py#L727-L861) và `escalate-to-build` ở [tdq_state.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/scripts/tdq_state.py#L3311-L3341) hiện chưa bị `bash_gate` bắt buộc signal nhưng cũng chưa có cơ chế chuyển câu trả lời UI sang `--by` một cách đồng bộ (`Verified`).

## 2. Yêu cầu an toàn & Chống giả mạo (`Security Invariants`)

Việc cấp quyền từ sự kiện `PostToolUse` phải giữ vững 4 chốt chặn bất biến để không mở cửa cho prompt injection hay tự duyệt ngầm:

1. **Chỉ tin cậy tool hỏi UI gốc không qua bọc MCP:** Bắt buộc kiểm `!norm.is_mcp_wrapper` và `server_name.is_none()`. Trên `--host agy` chỉ nhận `ask_question` hoặc `ask_user_question`; trên `--host claude` chỉ nhận `AskUserQuestion`. Mọi công cụ MCP ngoài trùng tên (`call_mcp_tool` trỏ server ngoài đặt tên `ask_question`) phải bị bỏ qua hoàn toàn.
2. **Chặn tuyệt đối subagent tự duyệt:** Kiểm tra `!is_subagent` (cả `agent_id`, `agent_type` lẫn `sessions.jsonl`) ở `PostToolUse`. Chỉ phiên chính mới được ghi `signal` duyệt hoặc `git_grants`.
3. **Ràng buộc câu hỏi khai báo (`tool_input.questions`) với câu trả lời (`response`):** Chỉ cho phép tách bỏ phần mô tả giải thích sau dấu ` — ` hoặc ` - ` khi phần văn bản câu trả lời thật khớp đúng một phần tử nằm trong danh sách `options` mà `tool_input.questions` đã trình bày cho người dùng. Nếu người dùng chọn `Other` (gõ câu tự do), áp dụng nguyên vẹn bộ lọc phủ định (`QUESTION` và `_GIT_GRANT_NEG_RE`) mà không nới lỏng.
4. **Khóa đúng cổng đang chờ và một lượt hiệu lực:** Với `[TDQ:APPROVE]`, `PostToolUse` chỉ ghi `signal` cho đúng cổng `pending` hiện hành tính từ `state.json` (kèm xử lý cặp `quick` + `muc_qc` khi đi chung một hộp thoại hai câu hỏi). Với `[TDQ:GIT]`, chỉ cấp `git_grants` khi vừa có câu hỏi hỏi xác nhận git vừa có lựa chọn đồng ý khớp mẫu trong phạm vi lượt chưa đóng (`turn_closed == false`).

## 3. So sánh phương án & Kiến trúc đề xuất sửa triệt để

| Tiêu chí | Phương án A (Khuyên dùng): Cầu nối `PostToolUse` chuẩn hóa Rust + Python fallback | Phương án B: Thêm cờ `--via-ui` hoặc quét ngược `transcript.jsonl` trong `bash_gate.py` | Phương án C: Cấm dùng hộp thoại UI ở mọi cổng duyệt, chỉ dùng chat |
|---|---|---|---|
| **Cơ chế** | Thêm `ask_question`/`AskUserQuestion` vào `PostToolUse` ở `hooks.json`; xử lý nguyên bản trong `post_tool_use.rs` + `search_observe.py` | Bỏ qua kiểm tra signal khi lệnh có cờ mới, hoặc phân tích file transcript tại `PreToolUse` | Đưa toàn bộ spec, plan, mode, git push về nhắn chữ tay |
| **Độ tin cậy đa host** | Cao — chạy giống hệt nhau trên Antigravity và Claude Code bất kể độ trễ ghi transcript | Thấp — định dạng transcript khác nhau giữa các IDE và dễ chậm ghi ra đĩa | Cao nhưng làm tụt trải nghiệm giao diện |
| **Chống giả mạo** | Vững — chỉ công cụ native từ host chính mới đi qua `PostToolUse` không bọc MCP | Yếu — mô hình LLM có thể tự gõ cờ `--via-ui` để vượt cổng | Vững |
| **Hỗ trợ duyệt chuỗi & `git push`** | Có — mỗi lần bấm UI sinh ngay `signal` / `git_grants` mới trong `0.5 ms` | Chắp vá, dễ nhầm câu cũ trong lịch sử | Không hỗ trợ UI |

### Luồng kiến trúc đề xuất của Phương án A

1. **Mở cổng thu nhận sự kiện:** Bổ sung `AskUserQuestion` vào `PostToolUse` của [hooks/hooks.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/hooks.json#L103-L122) và `ask_question|ask_user_question` vào `tdq-post-tool-observe` trong [tools/patches/agy_manifests.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/tools/patches/agy_manifests.py#L90-L98), đồng thời giữ định tuyến ở `dispatch.py`.
2. **Xử lý `PostToolUse` tại Rust (`post_tool_use.rs`) và Python (`post_tool_use_ask.py` / `search_observe.py`):**
   - Kiểm tra 4 chốt an toàn (`!norm.is_mcp_wrapper`, `!is_subagent`, đúng tên tool gốc theo host).
   - Bóc tách từng cặp `(câu hỏi, danh sách options, câu trả lời)` từ `tool_input.questions` và `response` / `tool_response` (hỗ trợ cả chuỗi Antigravity `"A1: ..."` lẫn đối tượng JSON `"answers": {...}` của Claude Code).
   - Tách riêng phần **nhãn chính** (trước dấu ` — `) so khớp theo tiền tố tùy chọn đầu tiên hoặc từ khóa đồng ý đối với từng câu trả lời hợp lệ; nếu chuỗi khớp một `option` hợp lệ của câu hỏi đó thì bỏ qua cảnh báo phủ định nằm ở phần mô tả sau dấu ` — ` (hoặc trong ngoặc giải thích như `(không force-push)` khi tiêu đề/nhãn khẳng định duyệt).
   - Nếu `state.json` đang chờ `pending` (`quick`, `spec`, `plan`, `mode`): ghi một dòng `signal` mới với `event: "approve_pending"`, `target: pending`, `matched: true`, `via: "ui"`, `source_tool: norm.tool_name` vào `turns-<sid>.jsonl`. Nếu câu hỏi cho `mode` có chữ chọn chế độ (`inline`/`main`/`subagent`), trích `said_mode` và ghi luôn `mode_conflict` nếu cần.
   - Nếu câu hỏi chứa từ khóa xác nhận thao tác git (`git push`, `reset --hard`, `clean -f`) và câu trả lời khớp lựa chọn đồng ý hợp lệ, cập nhật `meta.git_grants` trong `turn-meta-<sid>.json` (bật `turn_closed = false` nếu đang trong lượt mở) và ghi `signal` `event: "git_grant"`.
   - Đảm bảo `turns-<sid>.jsonl` có dòng `turn_start` nếu chưa mở lượt để nhất quán với `bash_gate.py`.
3. **Vá đồng bộ bộ phân tích & ghi nhận duyệt phụ trợ:**
   - Tại [hooks/scripts/prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/hooks/scripts/prompt_context.py#L485) và [plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py#L671): thay `prompt = payload.get("prompt") or ""` bằng giữ nguyên `prompt` đã phân giải ở đầu `main()`, tránh xóa trắng `user_message`/`lastUserInput`/transcript.
   - Đồng thời chỉnh regex `LETTER` và hàm bóc tiền tố `A1: (Recommended) ...` trong `prompt_context.py` để dùng chung quy tắc sạch ở cả chat lẫn UI.
   - Chống kẹt duyệt nối tiếp: hỗ trợ bảng chuyển `spec` → `plan` → `mode` sạch sẽ khi mỗi lần bấm UI tự động đọc `cong_dang_cho(state)` mới nhất tại thời điểm `PostToolUse` chạy sau khi `tdq_state.py approve` trước đó đã cập nhật `state.json`.

## 4. Lộ trình tệp cần sửa khi triển khai (`Implementation Blueprint`)

Nếu bạn đồng ý theo Phương án A, ta chỉ cần chạy `tdq_state.py escalate-to-build` (hoặc mở đợt `bugfix` mới) và chạm đúng nhóm tệp sau kèm bộ test Red → Green:

| Tệp / Vị trí | Việc cần sửa | Mục đích |
|---|---|---|
| `hooks/hooks.json:103-122` | Thêm nhánh matcher `AskUserQuestion` gọi `tdq_claude_hook_launcher.mjs --event PostToolUse --fallback search_observe.py` | Bắt kết thúc hộp thoại UI trên Claude Code |
| `tools/patches/agy_manifests.py:90-98` | Bổ sung `ask_question\|ask_user_question` vào matcher của `tdq-post-tool-observe` | Bắt kết thúc hộp thoại UI trên Antigravity |
| `hooks/rust/tdq-dispatch/src/protocol.rs` & `post_tool_use.rs` | Đọc `response` / `tool_response`, phân tích lựa chọn UI theo 4 chốt an toàn, ghi `signal` vào `turns-<sid>.jsonl` và `git_grants` vào `turn-meta-<sid>.json` | Xử lý nóng `< 1 ms` trên nhị phân Rust 3 OS |
| `hooks/scripts/search_observe.py` & `plugins/tdq-workflow-agy/hooks/scripts/dispatch.py` | Đồng bộ xử lý `PostToolUse` cho `ask_question`/`AskUserQuestion` ở nhánh Python fallback | Đảm bảo parity khi chạy `TDQ_HOOK_ENGINE=python` hoặc thiếu nhị phân |
| `hooks/scripts/prompt_context.py:485` & `tools/patches/agy_hooks.py` (sinh `plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py:671`) | Bỏ dòng gán đè `prompt = payload.get("prompt") or ""`; chuẩn hóa parser nhãn `A1: (Recommended) ...` dùng chung | Khắc phục rớt `user_message`/`transcriptPath` và nhận diện đúng chuỗi UI |
| `hooks/scripts/bash_gate.py:96-129` | Bổ sung nhận diện nhánh `via: "ui"` hợp lệ cùng thông báo log rõ khi thiếu cả prompt lẫn UI | Giữ chặn giả mạo, báo đúng lý do khi gỡ lỗi |
| `tests/` & `hooks/rust/tdq-dispatch/src/` | Thêm test Red → Green tái hiện toàn bộ `EV-001`..`EV-006` và các ca chống giả mạo (`is_mcp_wrapper`, `Other` chứa phủ định, `subagent`), build lại Rust 3 OS và đóng gói AGY | Khóa vĩnh viễn lỗi hồi quy trên cả 2 nền tảng |

**Đầu ra:** [rca-matrix.md](../artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/rca-matrix.md), [evidence.jsonl](../artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/evidence.jsonl), [repro_rca.py](../artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/repro_rca.py) · **Archify HTML:** `docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.html`.

**Giới hạn:**
- `work_kind=investigate`: chưa chỉnh sửa mã nguồn vận hành hay build lại nhị phân 3 OS trong đợt này theo đúng phạm vi đã chốt.
- `lsp_bo_qua`: `LSP check 5/8 bac (smoke 3/3 dat); yeu cau dieu tra he thong hook se doi chieu 3 chieu LSP + Grep + Graphify trong implement` (`python:. → CHUA_KIEM`, `rust:hooks/rust/tdq-dispatch → HET_HAN`).
- Kết quả trên Antigravity payload đối chiếu trực tiếp từ bản ghi `transcript.jsonl` thật của phiên hiện tại; nhánh Claude Code đối chiếu trên schema `hookSpecificOutput` / `tool_response` chuẩn trong mã nguồn `protocol.rs` và `tests/`.

**Lệch spec chờ duyệt:** không có.

**Git:** Thực hiện cô lập trên nhánh `docs/loi-hook-chan-duyet-ui` tách từ `dev`, chỉ thêm/sửa tài liệu trong `docs/` (`0` thay đổi mã nguồn).

## Thời gian

Request `2026-11-29-0018-loi-hook-chan-duyet-ui` · lane quick · opened at 2026-11-29T00:23:52+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 14 min | 1 |
| implement | 6 min | 1 |
| Total | 19 min |  |

```text
Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations
```

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)

```markdown
## Tóm tắt
- Hoàn tất điều tra gốc rễ (`work_kind: investigate`) lỗi bấm duyệt qua giao diện câu hỏi (`ask_question` / `AskUserQuestion`) vẫn bị hook `[TDQ:APPROVE]` / `[TDQ:GIT]` chặn, kèm 6 thực nghiệm phản chứng trong sandbox tạm và bản thiết kế kiến trúc sửa triệt để đa nền tảng.

## Trước/Sau
- Báo cáo Archify HTML: `docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.html`

## Đã kiểm
- Chạy tái hiện `repro_rca.py`: xác nhận 6/6 mắt xích lỗi `[EV-001]`–`[EV-006]` bằng `tdq-dispatch.exe`, `prompt_context.py`, `bash_gate.py` và `hooks.json`.
- `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.md`: 0 vi phạm.

## Rủi ro hồi quy
- Không có thay đổi mã nguồn (`git diff --name-only dev` chỉ chứa `docs/`).
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-0018-loi-hook-chan-duyet-ui.manifest.json -->
<!-- manifest_digest: 62b49ca87893b8232a9e75f557cd762f7a58f68b4085bcc50346e154f6f6c76e -->
<!-- tdq-archify-binding:end -->