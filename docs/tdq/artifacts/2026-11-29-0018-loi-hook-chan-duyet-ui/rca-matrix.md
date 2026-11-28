# Ma trận Nguyên nhân Gốc rễ (`Point-of-Commitment` → `Manifestation`)

| Mã bằng chứng | Điểm phát sinh (Point-of-Commitment) | Biểu hiện (Manifestation) | Phạm vi host / cổng | Nhãn tin cậy |
|---|---|---|---|---|
| `[EV-001]` | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:165-191`, `hooks/scripts/search_observe.py:180-220`, `hooks/rust/tdq-dispatch/src/command_parser.rs:1281` | Rust đẩy `tdq_state.py` sang `bash_gate.py`; `PostToolUse` không ghi `approve_pending(matched=true)` nên `bash_gate.py:104-129` chặn `[TDQ:APPROVE]` | Antigravity + Claude Code (`spec`, `plan`, `quick`, `mode`) | Verified |
| `[EV-002]` | `hooks/hooks.json:103-122`, `tools/patches/agy_manifests.py:90-98` | `PostToolUse` matcher bỏ sót hoàn toàn `AskUserQuestion` (Claude) và `ask_question|ask_user_question` (Antigravity) nên hook không được kích hoạt | Antigravity + Claude Code | Verified |
| `[EV-003]` | `hooks/scripts/bash_gate.py:77,96-129` | Phê duyệt nối tiếp 2 cổng trong 1 lượt (`spec` → `plan` hoặc `plan` → `mode`) không có `signal` mới cho cổng thứ 2 nên bị chặn `[TDQ:APPROVE]` | Antigravity + Claude Code | Verified |
| `[EV-004]` | `hooks/scripts/prompt_context.py:62-88,120-166,243-279` | Định dạng `A1: (Recommended) ...` làm hụt regex `LETTER`; từ khóa mô tả (`Không chạy...`, `xác nhận`, `(không force-push)`) làm `QUESTION`/`_GIT_GRANT_NEG_RE` từ chối duyệt | Antigravity + Claude Code | Verified |
| `[EV-005]` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1197-1271`, `hooks/rust/tdq-dispatch/src/events/user_prompt_submit.rs:23-61` | Bấm xác nhận `git push` qua hộp thoại UI không cấp `git_grants` vào `turn-meta-<sid>.json`, khiến `[TDQ:GIT]` chặn `git push` | Antigravity + Claude Code (`git push`, `reset --hard`, `clean -f`) | Verified |
| `[EV-006]` | `hooks/scripts/prompt_context.py:431,485`, `plugins/tdq-workflow-agy/hooks/scripts/prompt_context.py:611-613,671` | Câu lệnh `prompt = payload.get("prompt") or ""` trong nhánh `if pending:` ghi đè xóa trắng chuỗi đã trích từ `user_message`/`lastUserInput`/`transcriptPath` | Antigravity + Claude Code (`user_message` / fallback transcript) | Verified |

## Cổng ngoài (`mcp_policy.py` & `escalate-to-build`)
- `scripts/mcp_policy.py:727-861` và `scripts/tdq_state.py:3311-3341` hiện chưa gắn tín hiệu bắt buộc trong `bash_gate.py:72` (`APPROVE_CLI` chỉ bắt `spec|plan|quick|nhanh|express`), nhưng thiếu cầu nối chuẩn hóa `--by` trực tiếp từ câu trả lời hộp thoại UI và cũng cần đi qua cùng cơ chế xác thực nguồn `PostToolUse` nếu mở rộng đồng bộ sau này (`Verified`).
