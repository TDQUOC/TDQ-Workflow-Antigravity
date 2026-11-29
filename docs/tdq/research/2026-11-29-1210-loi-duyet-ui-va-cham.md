# Nghiên cứu T1.2 — Kiểm toán lệch UI vs Chat, 4 Anti-Spoofing Guards & Phương án Kiến trúc Triệt để

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow tuyên bố ở tầng luật (`user_global`, `AGENTS.md`, `user-facing-block.md`) rằng mọi nút hỏi/duyệt đều ưu tiên `ask_question` trên Antigravity IDE. Tuy nhiên trên đĩa tồn tại **3 điểm đứt gãy song song**: (1) `PostToolUse(ask_question)` của Antigravity không gửi `response`/`tool_response` trong `stdin` nên mọi guard UI trong `post_tool_use.rs` đều rỗng ở `empty_qa` và không cấp được `signal`/`git_grants`; (2) `tests/test_luat_gate_chat.py` vẫn cấm nhắc công cụ popup ngoài 2 file quy tắc, khiến hầu hết skill template còn cứng mẫu chat `➤ Trả lời: nhắn "..."`; (3) `gate_guidance.json`, `bash_gate.py` và `prompt_context.py` liên tục ép agent quay về chat mỗi khi chạm `[TDQ:APPROVE]` hoặc `[TDQ:GIT]`. Đó là lý do các bước không có hook gate (`lane`, `interview`) bật `ask_question` trơn tru, còn các gate có enforcement (`spec`, `plan`, `quick`, `mode`, `git push`) bị kẹt hoặc bị đẩy ngược về chat.

---

## 1. Kết quả `antigravity-guide` (`Ra:` và `Kiểm:`)

- **Nguồn offline đã đọc:** `C:/Users/admin/.gemini/antigravity/builtin/skills/antigravity_guide/SKILL.md` (`1–65`) cùng 4 tài liệu tham chiếu `references/{app,ide,cli,sdk}.md`.
- **Nguồn chính thức `antigravity.google` đã kiểm qua `search_web`:** `antigravity.google/docs/hooks`, `antigravity.google/docs/mcp` (MCP Apps), tài liệu `ask_question` (`BuiltinTools.ASK_QUESTION`) và Conversation / Transcript storage.
- **Ra:**
  - `PreInvocation`: chạy trước mỗi lượt gọi model; nhận ngữ cảnh chung (`conversationId`, `workspacePaths`, `transcriptPath`, `artifactDirectoryPath`, `modelName`, `lastUserInput`); `stdout` trả `injectSteps` để chèn context vào trajectory.
  - `PreToolUse`: chạy trước khi gọi tool; `stdin` có `toolCall` (`name`, `args`), `stepIdx` và các trường chung; `stdout` trả `decision` (`"allow"`, `"deny"`, `"ask"`, `"auto_approve"`), `reason`, tùy chọn `argsOverride`, `permissionOverrides`.
  - `PostToolUse`: chạy ngay sau khi tool hoàn tất; `stdin` chỉ gồm `toolCall` (`name`, `args`), `stepIdx`, `error` (tùy chọn) và các trường chung (`conversationId`, `transcriptPath`, …) — **KHÔNG có trường `response`, `tool_response`, `output` hay `result`**; `stdout` chỉ trả `{}` (chỉ dùng cho audit/side-effect).
  - `ask_question` (`BuiltinTools.ASK_QUESTION`): nhận mảng `{question, options, is_multi_select}`; hiển thị UI lựa chọn cho người dùng khi chạy tương tác trên App/IDE/CLI.
  - **MCP Apps:** mở rộng chuẩn MCP cho phép tool trả về tài nguyên HTML giao thức `ui://` lưu trên cùng MCP server để hiển thị thẻ tương tác inline/panel trong Antigravity App; khi chạy ở môi trường non-GUI như Antigravity CLI (`agy`), tool tự fallback về plain-text.
  - **Conversation Transcript Logs:** `transcriptPath` trỏ tới `~/.gemini/antigravity/brain/<conversationId>/.system_generated/logs/transcript.jsonl` (App/IDE) hoặc `~/.gemini/antigravity-cli/brain/<conversation-uuid>/.system_generated/logs/transcript.jsonl` (CLI `agy`, đi kèm `transcript_full.jsonl`). Các dòng JSONL chứa `step_index`, `type` (`USER_INPUT`, `PLANNER_RESPONSE`, `GENERIC`, … — đồng thời `scripts/tdq_transcript.py:28` trong repo xác nhận `AGY_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "SYSTEM", "TOOL_RESPONSE"}`), `source`, `status`, `created_at`.
- **Kiểm:** Đối chiếu trực tiếp với code hook của repo:
  - `plugins/tdq-workflow-agy/hooks.json:3-120` khai báo `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`.
  - `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:292-314` (`parse_response_value`) chỉ đọc `payload.extra.get("response" | "tool_response" | "output" | "result")`, hoàn toàn không đọc `transcriptPath` -> khi `stdin` thực tế của Antigravity `PostToolUse` thiếu các khóa này, `validate_ui_call_context` (`post_tool_use.rs:809-812`) luôn trả `Err(rejected_reason: "empty_qa")` và không cấp bất kỳ `signal` hay `git_grants` nào.

---

## 2. Kiểm toán lệch tài liệu `skills/`, `plugins/tdq-workflow-agy/` & Rule `user_global`

### 2.1. Mâu thuẫn giữa luật ưu tiên UI và bộ mẫu/test/hint đang chạy

| Tầng | File:Line | Nội dung hiện hành | Độ vênh |
|---|---|---|---|
| Rule global (`user_global`) | `scripts/tdq_setup.py:1222, 1290` | Mọi câu hỏi, option và gate **ƯU TIÊN `ask_question`**; cổng tài liệu dài in tóm tắt + link trước rồi mở UI; chỉ fallback chat trên host không có UI. | Chuẩn mục tiêu |
| Rule plugin AGY | `plugins/tdq-workflow-agy/rules/AGENTS.md:9` | `Prefer ask_question for all questions and approval gates... fall back to numbered chat options (1a 2b 3c) on CLI hosts without popup UI.` | Khớp `user_global` |
| Quy ước chung (gốc & AGY) | `skills/tdq-conventions/references/user-facing-block.md:116-122`, `plugins/tdq-workflow-agy/skills/tdq-conventions/references/user-facing-block.md:116-122` | `Prefer the native question UI (AskUserQuestion / ask_question) for EVERY question and approval gate.` | Khớp `user_global` |
| Quy ước ghi duyệt | `skills/tdq-conventions/references/approval.md:8-12, 76` | Dòng `8-12` ưu tiên native UI; nhưng dòng `76` ghi `"Options answered by letter (1a, a, chọn a) are valid only when sent directly by the human user in chat."` | Tự mâu thuẫn nội bộ nếu UI chọn chữ cái `A/B` |
| Bộ biên dịch AGY | `tools/patches/skills_and_agents.py:12-26, 106-136` | Compile `skills/` -> `plugins/tdq-workflow-agy/skills/` bằng regex thay `AskUserQuestion` -> `ask_question`, `UserPromptSubmit` -> `PreInvocation`, `${CLAUDE_PLUGIN_ROOT}` -> `${PLUGIN_ROOT}`. | Không tự sửa template chat bên trong `skills/` -> copy nguyên mẫu chat sang AGY |
| Test khóa hành vi skill | `tests/test_luat_gate_chat.py:27-30, 68-76` | `DUOC_NHAC` chỉ cho phép `user-facing-block.md` và `interview.md` chứa tên tool `AskUserQuestion`; mọi skill khác nhắc tới tool UI đều làm FAIL unit test (`test_popup_khong_xuat_hien_ngoai_hai_file_viet_luat`). | **Chốt chặn di sản từ 2026-09-03-1220**, kìm các file gate giữ nguyên mẫu chat |
| Guidance khi hook chặn/nhắc | `tools/patches/gate_guidance.json:67-80` | `APPROVE` (`:70,72`): `"In lại khối lựa chọn trong chat..."` / `"Wait for explicit user approval in chat"`; `GIT` (`:77,79`): `"Xin người dùng duyệt rõ trong chat..."` / `"Ask user approval in chat..."`. | **Đẩy ngược agent sang chat** mỗi khi bị block |
| Hint Python gate | `hooks/scripts/bash_gate.py:117-120` | `_check_signal_mismatch` nhắc: `"How: present {target}, END the turn, wait for the user's own approval message."` | Đòi tin nhắn chat kết turn, không hướng dẫn `ask_question` |

---

## 3. Ma trận kiểm toán toàn bộ điểm hỏi / duyệt (UI vs Chat)

| Điểm dừng / hỏi | Skill chỉ đạo gì? (`file:line`) | Plugin AGY khác bản gốc `skills/` không? | Hook đòi gì khi thực thi tiếp? (`file:line`) | Thực tế trên Antigravity IDE hiện nay & Lý do |
|---|---|---|---|---|
| **1. Chọn `lane` (pipeline)** | `skills/tdq-intake/SKILL.md:67-82` trỏ `lane-decision.md:56-70` (chỉ có mẫu chat `➤ Trả lời: nhắn "1a" hoặc "1b"`), nhưng `user-facing-block.md:116` ưu tiên `ask_question`. | Chỉ đổi `AskUserQuestion` -> `ask_question` trong `user-facing-block.md` (compile từ `skills/`). | **Không có gate kiểm signal.** `tdq_state.py init` không đi qua `APPROVE_CLI` (`bash_gate.py:72`). | **Hỏi được bằng `ask_question` trơn tru.** Dù `PostToolUse` trả `empty_qa`, bước `init` tiếp theo không bị hook nào chặn nên agent dùng ngay câu trả lời UI trong ngữ cảnh. |
| **2. `interview` & `scope-round` (`Hỏi đáp`)** | `skills/tdq-intake/references/interview.md:49-63`: nói rõ `Prefer the native question UI`, kèm khung mẫu chat fallback. | Không lệch logic (chỉ dịch tên tool sang `ask_question`). | **Không có gate kiểm signal.** Agent chỉ ghi `docs/tdq/brief/<slug>.md` (vùng `docs/` được miễn gate ở `pre_tool_use.rs:1804,1912`). | **Hỏi được bằng `ask_question` trơn tru.** Không chạm lệnh `approve` hay sửa code ngoài `docs/`. |
| **3. Chọn `muc_qc` (trong `analyze` & `quick`)** | `skills/tdq-intake/references/analyze-full.md:96-108` & `quick-lane.md:71-83`: mẫu chat A/B/C (`full`, `lite`, `ultra`), không nhắc `ask_question` do `test_luat_gate_chat.py:68`. | Giống `skills/` (chỉ thay `${CLAUDE_PLUGIN_ROOT}` -> `${PLUGIN_ROOT}`). | Ở `full`: `tdq_state.py set muc_qc=...` **không bị gate**. Nhưng ở `quick`: `quick-lane.md:71-83` gộp chung với `approve quick`, đòi signal `quick` chứ không được khớp `mức qc` (`cross_gate_mismatch` tại `post_tool_use.rs:552-566`). | Ở `full` dùng `ask_question` trơn (nếu agent tự nhớ rule `user_global`); ở `quick` nếu agent ghép câu hỏi QC cùng lựa chọn `full`/`deep` sẽ bị guard `cross_gate_mismatch` loại, hoặc không mint được `quick` vì `empty_qa`. |
| **4. Duyệt `spec`** | `skills/tdq-spec/SKILL.md:73-86`: bắt in summary + dòng chat `➤ Duyệt: nhắn "duyệt spec"`, rồi dòng `:85` mới viết `present the approval via the native question UI`. | `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md:73-86` giữ y nguyên cấu trúc. | `pre_tool_use.rs:1931` (`is_search_or_dump_command` khớp `tdq_state\.py` tại `command_parser.rs:1281`) -> `DelegatePython` -> `bash_gate.py:894-896` (`APPROVE_CLI`) -> `_check_signal_mismatch` đòi `kind="signal", target="spec", matched=true`. Ngoài ra `pre_tool_use.rs:1805,1913` chặn sửa ngoài `docs/` với `[TDQ:APPROVE]`. | **Lỗi / Ép quay về chat.** `PostToolUse(ask_question)` bị `empty_qa` -> không mint được `signal`. Khi agent gọi `tdq_state.py approve spec` (nếu `turn_start` đã ghi bởi `PreInvocation`), `bash_gate.py:126` **DENY `[TDQ:APPROVE]`**; `gate_guidance.json:70` + `bash_gate.py:120` ép agent in lại khối chat và kết turn chờ user nhắn chữ. |
| **5. Duyệt `plan`** | `skills/tdq-plan/SKILL.md:94-103`: in summary + dòng chat `➤ Duyệt: nhắn "duyệt plan"`, dòng `:102` nói `present the approval via the native question UI`. | `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md:94-103` y hệt. | Giống `spec`: `APPROVE_CLI` (`bash_gate.py:72,894`) đòi `signal` `plan` hoặc `mode`; `pre_tool_use.rs:1805,1913` chặn viết code với `[TDQ:APPROVE]`. | **Lỗi / Ép quay về chat** cùng nguyên nhân `empty_qa` ở `PostToolUse` + hint chat ở `gate_guidance.json:70` & `bash_gate.py:120`. |
| **6. Duyệt `quick` (mini-plan)** | `skills/tdq-intake/references/quick-lane.md:74-83`: `"Print this, then STOP:"` + `➤ Duyệt: nhắn "duyệt nhanh"...`, không nhắc `ask_question`. | Giống `skills/`. | `APPROVE_CLI` (`bash_gate.py:72,894`) khớp `approve quick|nhanh|express` -> đòi `signal(target="quick", matched=true)`. | **Hay tự rớt về chat** (vì skill bảo `Print this, then STOP`), và nếu dùng `ask_question` cũng hỏng ở `PostToolUse` (`empty_qa`) rồi bị `bash_gate.py` / `gate_guidance.json` ép về chat. |
| **7. Chọn `mode` (`main` / `subagent` / `codex`)** | `skills/tdq-plan/references/mode-gate.md:45-79` + `SKILL.md:111-118`: bảo `print the question block then STOP` + `➤ Trả lời: nhắn "1a" / "inline"...`. | Giống `skills/`. | `post_tool_use.rs:711,834-835` có hỗ trợ `gate == "mode"`, nhưng thực tế `approve plan --mode <m>` cần `signal` (`target in ("plan", "mode")`) khi chạy `bash_gate.py:77,894` (`SIGNAL_TARGETS["plan"] = ("plan", "mode")`). | **Thường in chat** vì `mode-gate.md` hoàn toàn không nói tới UI; nếu agent dùng `ask_question`, `PostToolUse` không cấp `signal("mode")`, khiến `tdq_state.py approve plan --mode ...` bị `APPROVE` chặn nếu ở cùng turn hoặc chưa có `signal`. |
| **8. `implement_pause` / Hỏi giữa `implement` & `qc`** | `skills/tdq-build/SKILL.md:108-109`, `tdq-conventions/references/user-facing-block.md:116`: hỏi khi kẹt/cần chọn hoặc chạy `pause --loai`. | Không lệch. | `pre_tool_use.rs:2102-2117` (`handle_ask_tool`) & `tests/test_ask_gate.py`: **chỉ `allow` + soft-remind `[TDQ:ASK]`** (1 lần/lượt nếu chưa chạy `tdq_state.py pause --loai`). | **Chạy được bằng `ask_question`**, vì `handle_ask_tool` cho phép ngay ở `PreToolUse` và không phụ thuộc `PostToolUse` mint token. |
| **9. `commit` (cuối `report`)** | `skills/tdq-build/references/report-template.md:46-70`: mẫu chat cứng `➤ Trả lời: nhắn "commit"...`, không nhắc `ask_question`. | Không lệch. | **Không có gate hỏi trước khi commit.** `pre_tool_use.rs` / `bash_gate.py:882-890` chỉ kiểm cấm `Co-Authored-By:` & chữ ký AI. | Nếu agent theo `report-template.md` -> **in chat**. Nếu agent theo `user_global` bật `ask_question` -> chạy trơn vì không cần `signal` từ hook. |
| **10. `git push` / `reset --hard` / `clean -f`** | `skills/tdq-build/references/report-template.md:68` ghi `"tôi commit, không push"`; chưa có mẫu `ask_question` riêng cho `git push`, ngoài unit test `post_tool_use.rs:1020-1035`. | Không lệch. | **Khóa cứng `[TDQ:GIT]` ở Rust `pre_tool_use.rs:1852-1855` -> `:1233-1271` -> `:1197-1231` (`verify_turn_git_grants`)**: bắt buộc `turn-meta-<sid>.json` có `git_grants` trong lượt đang mở (`turn_closed == false`), và cấm subagent. | **Chắc chắn bị chặn ở Rust `[TDQ:GIT]`** nếu agent hỏi bằng `ask_question`, vì `PostToolUse` rỗng `empty_qa` nên `git_grants == []`. Sau khi bị deny, `gate_guidance.json:77,79` **ép agent quay ra chat** xin user gõ lệnh `push`! |
| **11. `escalation` / `dirty branch` / `check-status`** | `tdq-intake/SKILL.md:87-96` (hỏi trước khi wipe request cũ / dirty code), `tdq-check-status/SKILL.md:49-52` (`VÁ RỒI TIẾP TỤC` / `CẦN USER QUYẾT`), `issue-triage.md:12-13,35`. | Không lệch. | Chưa có gate signal riêng (trừ `escalate-to-build` của `work_kind=investigate` cần chuỗi từ prompt ở `pre_tool_use.rs:768` hoặc CLI flag `--by`). | **Hay rớt về chat** do các tài liệu đều viết `"print ... and ask the user"` / `"STOP and wait for the user"` không gắn hướng dẫn `ask_question`. |

**Kiểm tra nhật ký runtime thực tế (`docs/tdq/.tdq-runtime/`):** Grep toàn bộ `turns-*.jsonl` trên repo cho thấy **0 bản ghi** có `"via":"ui"`, `"git_grant"` hay `"approve_pending"`, xác nhận 100% đường `PostToolUse(ask_question)` chưa từng mint được token nào trong vận hành thật trên Antigravity IDE.

---

## 4. Trích xuất 4 Lớp Guard Anti-Spoofing & Guard An Toàn `git push`

> **Lưu ý tệp kiểm thử thực tế:** Đường dẫn `tests/hooks/test_ui_approval.py` **không tồn tại trên đĩa** (`Test-Path -> False`). Toàn bộ kịch bản kiểm thử UI approval & 4 guard anti-spoofing hiện nằm tại:
> - `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:931-1111` (`test_ui_approval_gates_git_grants_and_4_spoof_guards`)
> - `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3184-3312` (`test_ask_tool_allows_and_soft_reminds_only_mid_implement_qc`, `test_mcp_wrapper_named_ask_question_hits_mcp_quarantine`)
> - `tests/test_prompt_context.py:605-657`
> - `tests/test_rust_dispatch_parity.py:1642-1728` (`_verify_q6_spoof_guards`, `_verify_claude_turn_reset`)

1. **Guard 1 — MCP Wrapper & Native UI Tool Guard (chống MCP giả mạo hộp thoại):**
   - *Rust:* `validate_ui_call_context` (`post_tool_use.rs:789-797`), `is_ui_question_tool` (`post_tool_use.rs:208-213`), `handle_pre_tool_use_for_host` (`pre_tool_use.rs:2131-2138`), và test `test_mcp_wrapper_named_ask_question_hits_mcp_quarantine` (`pre_tool_use.rs:3284-3312`).
   - *Python:* `_ui_is_mcp_spoof` (`prompt_context.py:567-583`) và `_ui_precheck_call` (`prompt_context.py:618-625`).
   - *Cơ chế:* Từ chối ngay (`rejected_reason = "mcp_wrapper"` hoặc `"non_ui_tool"`) nếu `is_mcp_wrapper == true`, `server_name.is_some()`, `raw_tool_name == "call_mcp_tool"`, tên bắt đầu bằng `mcp_`/`mcp__`, hoặc tên tool không khớp native tool của host (`ask_question`/`ask_user_question` trên AGY, `AskUserQuestion` trên Claude).

2. **Guard 2 — Subagent Guard (chống subagent tự duyệt thay leader/user):**
   - *Rust:* `validate_ui_call_context` (`post_tool_use.rs:798-804`), `detect_subagent_role` (`pre_tool_use.rs:39-69`), và `check_git_command_gate_with_violations` (`pre_tool_use.rs:1262-1268`).
   - *Python:* `_ui_precheck_call` (`prompt_context.py:627-630`).
   - *Cơ chế:* Nếu phát hiện `detect_subagent_role(...).is_some()` hoặc `is_subagent == true` / `agent_id` / `agent_type`, từ chối `PostToolUse` với `rejected_reason = "subagent"`, và ở `PreToolUse` chặn vĩnh viễn subagent chạy `git push` / `reset --hard` / `clean -f` ngay cả khi session đã có `git_grants`.

3. **Guard 3 — Turn-Closed Boundary & Single-Turn Grant Reset Guard (chống replay approval lượt cũ):**
   - *Rust:* `validate_ui_call_context` (`post_tool_use.rs:805-808`), `verify_turn_git_grants` (`pre_tool_use.rs:1197-1231`), và `record_turn_git_grants` (`user_prompt_submit.rs:23-61`).
   - *Python:* `_ui_reset_turn_meta_open` (`prompt_context.py:497-518`), `_ui_turn_is_closed` (`prompt_context.py:602-611`), `_ui_precheck_call` (`prompt_context.py:631-633`).
   - *Cơ chế:* Khi `Stop` đóng lượt (`turn-meta-<sid>.json` đặt `turn_closed = true`), mọi `PostToolUse(ask_question)` hoặc `PreToolUse(git push)` tiếp theo đều bị từ chối (`rejected_reason = "turn_closed"` / `[TDQ:GIT]`); trên Claude/lượt chat mới `UserPromptSubmit` xóa sạch `git_grants` cũ về `[]` để quyền `push` không bao giờ rò sang lượt sau.

4. **Guard 4 — Declared-Option, Negation/Hedge/Injection & Cross-Gate Guard (chống bẻ ngữ nghĩa & nhầm cổng):**
   - *Rust:* `strip_matched_ui_explanation` (`post_tool_use.rs:250-269`), `has_ui_approval_blocker` (`post_tool_use.rs:489-520`), `q_mentions_pending` & `cross_gate_mismatch` (`post_tool_use.rs:522-574`), `ui_pair_matches_pending` (`post_tool_use.rs:597-632`), `effective_pending_gate` (`post_tool_use.rs:697-714`).
   - *Python:* `_effective_ui_pending_gate` (`prompt_context.py:586-599`), `evaluate_ui_tool_approval_py` (`prompt_context.py:656`).
   - *Cơ chế:* Chỉ tước phần giải thích sau `—` nếu nhãn người dùng chọn khớp chính xác một mục trong `declared_options` (`from_declared = true`), còn chữ tự gõ qua `Other` (`from_declared = false`) giữ nguyên toàn văn và bắt buộc vượt qua bộ lọc phủ định/nghi vấn (`không`, `chưa`, `đừng`, `nhưng`, `?`, chuỗi bọc ngoặc kép, thẻ `<notification>`/`<system-reminder>`/`trích dẫn:`). Chặn lệch cổng (`spec` vs `plan`, `mức qc` vs `quick`, chọn chữ cái `b`/`c`/`d`).

5. **Guard 5 — `git push` Safety Guard (cấm force-push & trailer AI tuyệt đối):**
   - *Rust:* `strip_benign_force_note` (`post_tool_use.rs:634-640`), `has_force_push_intent` (`post_tool_use.rs:642-661`), `extract_ui_git_grants_for_pair` (`post_tool_use.rs:663-695`), `is_force_push_args` (`command_parser.rs:388-421`), `classify_git_tokens` (`command_parser.rs:423-447`), `has_prompt_grant_blockers` & `extract_git_grants` (`command_parser.rs:516-612`), `verify_turn_git_grants` & `check_git_command_gate_with_violations` (`pre_tool_use.rs:1197-1271`), `handle_command_tool` (`pre_tool_use.rs:1852-1855`).
   - *Python:* `_has_ai_trailer` & `_is_force_push_args` (`bash_gate.py:581-632`).
   - *Cơ chế:* Chỉ bỏ cụm `(không force-push)` khi `from_declared == true`; hễ còn dấu hiệu `--force`, `--force-with-lease`, `--force-if-includes`, `-f` (ngoài `clean`), hoặc `+refspec` ở câu hỏi lẫn câu trả lời thì không cấp grant (`Vec::new()`). Tại `PreToolUse`, `git push --force` và `Co-Authored-By:` bị **hard-ban không ngoại lệ** dù có UI grant.

---

## 5. Đề xuất Phương án Kiến trúc Triệt để

Mục tiêu bắt buộc: **100% nút hỏi/duyệt trên Antigravity IDE dùng `ask_question` UI**, chat chỉ còn là fallback trên host CLI thuần (Codex CLI, Copilot CLI, `agy` headless không interactive), và **giữ nguyên toàn vẹn 4 lớp anti-spoofing + guard an toàn `git push`**.

## Phương án 1 — Cầu nối Xác thực Transcript (`transcriptPath` + `stepIdx`) kết hợp Lazy-Resolve & Unified UI-First Skills/Guidance

### Thiết kế kiến trúc
1. **Tầng Hook Verification (Transcript-Backed UI Resolver):**
   - Giữ `PreToolUse(ask_question)` như cũ (`handle_ask_tool` cho phép ngay, chỉ soft-remind `[TDQ:ASK]` giữa `implement`/`qc`).
   - Bổ sung vào `PostToolUse(ask_question)` (cả Rust `post_tool_use.rs` và Python `prompt_context.py`) bộ đọc `payload.transcriptPath` (tự động ưu tiên file `transcript_full.jsonl` nằm cùng thư mục `.system_generated/logs/` khi tồn tại để tránh bị cắt trường). Trình đọc chỉ trích đúng dòng ứng với `stepIdx` (hoặc step `TOOL_RESPONSE` đầu tiên ngay sau `stepIdx` gắn với `toolCall.name == "ask_question"` và trùng nội dung `questions`) để lấy câu trả lời thật do host Antigravity ghi xuống đĩa, rồi nạp thẳng qua hàm `evaluate_ui_tool_approval` / 4 anti-spoofing guards hiện có.
   - **Cơ chế Lazy-Resolve chống race flush:** Nếu ở thời điểm `PostToolUse` chạy mà host Antigravity chưa kịp flush kết quả `ask_question` vào `transcript.jsonl`, hook không bỏ cuộc tại `empty_qa` mà ghi một **pending ticket** vào `turn-meta-<sid>.json` gồm `{ "step_idx", "tool_call_hash", "questions", "captured_at" }`. Ngay đầu bước kế tiếp — khi agent gọi `PreToolUse` (`tdq_state.py approve`, `git push`, `edit_file`) hoặc ở `PreInvocation` — Rust/Python đọc ticket pending đó, tra ngược đúng `step_idx` trong `transcriptPath` (lúc này host chắc chắn đã ghi xong để đưa vào prompt LLM!), xác thực qua đủ 4 anti-spoofing guards + `git push` safety, mint `signal(via="ui")` / `git_grants`, và xóa ticket (một lần dùng — anti-replay!).
2. **Tầng Skill, Guidance & Contract Compiler (UI-First 100% trên IDE):**
   - Cập nhật `tests/test_luat_gate_chat.py`: thay test cấm nhắc `AskUserQuestion` bằng test khẳng định **mọi file gate (`lane-decision.md`, `analyze-full.md`, `quick-lane.md`, `tdq-spec`, `tdq-plan`, `mode-gate.md`, `report-template.md`, `tdq-check-status`) bắt buộc ưu tiên native question UI** và chỉ giữ khối chat làm phần `CLI fallback`.
   - Sửa `tools/patches/gate_guidance.json` (`APPROVE`, `GIT`), `hooks/scripts/bash_gate.py:117-120`, `hooks/scripts/prompt_context.py:976-980`, `tools/patches/agy_hooks.py`: mọi thông điệp deny/remind hướng dẫn rõ `"Mở ask_question (hoặc AskUserQuestion) với lựa chọn tường minh để người dùng duyệt"` (chỉ giữ chat fallback cho CLI không có UI), bỏ hoàn toàn câu `"In lại khối lựa chọn trong chat"` / `"Ask user approval in chat"`.
   - Sửa `skills/tdq-conventions/references/approval.md:76` để hợp lệ hóa lựa chọn chữ cái hoặc option nhãn từ **native question UI** đã được hook xác thực, vẫn cấm agent tự suy diễn ngoài UI/human prompt.
   - Chạy lại `tools/patches/skills_and_agents.py` để đồng bộ `skills/` -> `plugins/tdq-workflow-agy/skills/`.

- **Ưu điểm (Pros):**
  - Đạt **100% UX đồng nhất bằng `ask_question`** trên Antigravity IDE cho mọi nút từ `lane`, `interview`, `muc_qc`, `spec`, `plan`, `quick`, `mode`, `commit` đến `git push` (với cổng tài liệu dài: in summary + `Xem đầy đủ tại:` rồi mở ngay `ask_question`).
  - Tái sử dụng **100% bộ máy Rust `tdq-dispatch.exe` + 4 anti-spoofing guards + `git push` safety** đã kiểm chứng bằng parity test, không phát sinh thêm MCP server hay phụ thuộc mạng.
  - Không làm gãy CLI host nào: Claude Code tiếp tục đi nhánh `tool_response`; `agy` CLI non-UI / Codex CLI / Copilot CLI tự fallback chat qua `PreInvocation` / `UserPromptSubmit`.
- **Nhược điểm (Cons):**
  - Phụ thuộc vào đường dẫn & định dạng JSONL của `transcript.jsonl` / `transcript_full.jsonl` nội bộ Antigravity. Nếu tương lai Antigravity đổi tên trường trong transcript, cần cập nhật parser đọc transcript.
  - Đòi hỏi T1.1 / bước implementation kiểm tra thực nghiệm exact JSON schema 1 bước `ask_question` thật trong `transcriptPath` trên máy Windows để khóa regex/parser theo dữ liệu thật.
- **Rủi ro bảo mật & Đối chiếu 4 Guard:**
  - *Rủi ro giả mạo file transcript:* LLM hoặc tool có thể cố ghi đè vào `transcriptPath` hoặc `turn-meta-<sid>.json`. **Giảm thiểu triệt để:** `PreToolUse` tiếp tục chặn ghi `docs/tdq/.tdq-runtime/**` và chặn ghi ngoài workspace / `.gemini/antigravity/brain/*/logs/**` qua `handle_edit_tool` + `mutates_tdq_state`; ticket chỉ tin kết quả ở đúng `step_idx` + hash `toolCall` do `PostToolUse` ghi nhận từ stdin của host; mọi text trả về vẫn đi qua đủ 4 guard (`mcp_wrapper`, `subagent`, `turn_closed`, `declared_options` + negation + cross-gate) và cấm `--force` / `-f`.
- **Khả năng làm gãy CLI host:** Rất thấp (gần như 0%). Khi `transcriptPath` không tồn tại hoặc host là Claude (`tool_response` có sẵn), parser rẽ nhánh sạch sẽ không ảnh hưởng.

---

## Phương án 2 — Cổng duyệt Độc lập qua `MCP Apps` (`ui://`) + Challenge-Response Signed Nonce (`tdq-gate` MCP Server)

### Thiết kế kiến trúc
1. **MCP Server chuyên trách (`tdq-gate` kèm MCP Apps `ui://`):**
   - Đăng ký một local MCP server nhẹ (`tdq-gate`) khai báo tool `tdq_approval_gate` gắn tài nguyên `ui://tdq/gate` (Antigravity hỗ trợ MCP Apps `ui://` hiển thị HTML tương tác inline/side-panel).
   - Khi chạm bất kỳ cổng nào (`lane`, `spec`, `plan`, `quick`, `mode`, `commit`, `push`), skill yêu cầu gọi `tdq_approval_gate(gate_type, summary_path, options)`.
2. **Cơ chế Anti-Spoofing bằng Signed Nonce ngoài LLM (chống nới Guard 1 mù quáng):**
   - Để KHÔNG phá vỡ Guard 1 (`mcp_wrapper` / quarantine MCP), `PreToolUse` của Rust `tdq-dispatch` sinh ra một **`nonce` ngẫu nhiên gắn HMAC + `stepIdx` + `sid`**, ghi vào file runtime bị khóa quyền ghi (`turn-gate-nonce-<sid>.json`) và tiêm `nonce` qua `argsOverride` (Antigravity `PreToolUse` hỗ trợ `argsOverride`) hoặc để `tdq-gate` đọc chữ ký từ process/IPC riêng chỉ server tin cậy truy cập.
   - Người dùng bấm trực tiếp nút trên thẻ HTML `ui://` (hoặc fallback trên localhost WebView nếu cần); `tdq-gate` chỉ trả kết quả và ghi `signal` / `git_grants` khi người dùng bấm nút thực sự trên UI, đồng thời kiểm tra 4 điều kiện (không phải subagent từ hook `PreToolUse`, `turn_closed == false`, không cho phép option `--force`, khớp đúng `pending_gate` + HMAC nonce).
   - Trong `post_tool_use.rs` & `pre_tool_use.rs`, giữ Guard 1 chặn tuyệt đối mọi `call_mcp_tool` / `mcp_*` khác, **chỉ mở ngoại lệ duy nhất** cho server `tdq-gate` đã pin `sha256` schema trong `mcp_policy.json` và có chữ ký HMAC khớp nonce của `PreToolUse`.
3. **Tầng Skill & Guidance:** Chuyển toàn bộ mẫu gate trong `skills/` và `gate_guidance.json` sang gọi `tdq_approval_gate` trên Antigravity App/IDE.

- **Ưu điểm (Pros):**
  - Miễn nhiễm 100% trước việc Antigravity `PostToolUse` thiếu `response` hoặc đổi schema `transcript.jsonl`, vì server MCP nắm trực tiếp hành động click của người dùng.
  - UX trực quan vượt trội (có thể render bảng diff spec/plan, cảnh báo đỏ cho `git push`, chọn mode bằng radio card ngay trong chat).
  - MCP Apps tự fallback plain-text ở môi trường không có GUI (theo docs `antigravity.google`).
- **Nhược điểm (Cons):**
  - Phức tạp triển khai và bảo trì rất cao: phải ship thêm binary/script MCP server, tự động cấu hình `mcp_config.json` khi cài plugin, pin/update SHA-256 trong `mcp_policy.json` mỗi lần đổi schema.
  - Trên **Claude Code, Codex CLI hoặc `agy` CLI thuần**, `MCP Apps ui://` không render thành form bấm nút tương tác được — tức lại phải tách nhánh dùng `AskUserQuestion` ở Claude và chat ở CLI, làm phình ma trận test và phá vỡ tính đơn giản của portable plugin.
- **Rủi ro bảo mật & Đối chiếu 4 Guard:**
  - Rủi ro lớn nhất nằm ở việc **đục lỗ Guard 1 (`mcp_wrapper`)** và truyền payload từ MCP (nơi nếu LLM biết trước nonce hoặc server bên thứ ba giả danh `tdq-gate`, LLM có thể tự tạo argument qua `call_mcp_tool`). Nếu không triển khai `argsOverride` bí mật + `sha256` pinning + giới hạn `subagent` ngay tại `PreToolUse`, lỗ hổng spoof nghiêm trọng hơn nhiều so với native `ask_question`.
- **Khả năng làm gãy CLI host:** Trung bình–Cao nếu bắt buộc cài MCP server để mở cổng; bắt buộc phải giữ toàn bộ đường fallback `AskUserQuestion` + `UserPromptSubmit` chat song song.

---

## Phương án 3 — Kết hợp `PreToolUse` Native Decision `"ask"` (cho Hành động Hệ thống) + Prompt Chat cho Cổng Nội dung

### Thiết kế kiến trúc
- Tận dụng việc tài liệu Antigravity `PreToolUse` hỗ trợ trả về `decision: "ask"` kèm `reason` cho `run_command` (`git push`, `git reset --hard`, `git clean -f`) để chính IDE bật hộp thoại Allow/Deny native trước khi chạy lệnh git nguy hiểm, thay cho luồng 2 bước (`ask_question` -> `PostToolUse` mint `git_grants` -> `run_command`).
- Các bước hỏi lựa chọn nhiều nhánh (`spec`, `plan`, `mode`, `quick`) vẫn phải quay về chat (hoặc không có giải pháp cho `PostToolUse` `empty_qa`).

- **Ưu điểm (Pros):** Không cần đụng `transcriptPath` hay MCP server cho riêng `git push`; thay `deny` cứng bằng `ask` ngay tại thời điểm lệnh chạy.
- **Nhược điểm (Cons):**
  - **Không đạt mục tiêu 100% `ask_question` UI:** `PreToolUse("ask")` chỉ là hộp thoại Allow/Deny thô cho một tool call, không dùng được cho `spec`, `plan`, `quick`, `mode`, `lane`, `interview` (vì user cần chọn `lite/full/ultra` hoặc `inline/subagent/codex` hoặc sửa góp ý).
  - Rủi ro an toàn git: người dùng quen tay bấm Allow trên popup shell có thể vô tình chạy `git push --force` nếu UI host không làm nổi bật cờ `--force` như TDQ option card, và với CLI non-interactive thì `"ask"` không hoạt động đồng nhất.
- **Khả năng làm gãy CLI host:** Trung bình (Claude Code có `permissionDecision: "ask"`, nhưng không giải quyết `[TDQ:APPROVE]` cho `spec`/`plan`/`mode`).

---

## 6. Bảng So sánh & Khuyến nghị Tối ưu

| Tiêu chí | Phương án 1 (`transcriptPath` + Lazy-Resolve + UI-First Skills) | Phương án 2 (`MCP Apps ui://` + HMAC Nonce) | Phương án 3 (`PreToolUse "ask"` + Chat) |
|---|---|---|---|
| **Đạt 100% `ask_question` UI trên AGY IDE?** | **Đạt trọn vẹn 100%** (mọi gate đều dùng cùng 1 UI native `ask_question`) | Thay `ask_question` bằng custom MCP App UI (phức tạp hơn) | **Không đạt** (chỉ áp dụng cho `run_command`, bỏ ngỏ `spec`/`plan`/`mode`) |
| **Giữ nguyên 4 Guard Anti-Spoofing + `git push`?** | **Giữ nguyên 100%** kiến trúc Rust/Python hiện tại | Phải mở ngoại lệ Guard 1 & tự quản lý HMAC/SHA-256 | Giữ cho `git`, nhưng không giải quyết `[TDQ:APPROVE]` |
| **Độ phức tạp triển khai & bảo trì** | Thấp–Trung bình (thuần hooks + skills + tests sẵn có) | Rất cao (MCP server mới, config đa host, `mcp_policy`) | Thấp nhưng chắp vá |
| **Nguy cơ làm gãy CLI host (`Claude`, `agy`, `Codex`)** | **Không gãy** (Claude dùng `tool_response`, CLI dùng chat fallback) | Trung bình–Cao (CLI không render được `ui://` interactive) | Trung bình |

### Khuyến nghị chính thức
**Chọn Phương án 1 (`Transcript-Verified ask_question Bridge + Lazy-Resolve + Unified UI-First Skills/Guidance`)** làm giải pháp triệt để và tối ưu cho request này:
1. Giải quyết tận gốc nguyên nhân khiến lúc dùng được UI (`lane`/`interview`) lúc bị ép về chat (`spec`/`plan`/`quick`/`mode`/`git push`) bằng cách lấp đúng chỗ trống của `PostToolUse` Antigravity qua `transcriptPath` + cơ chế lazy-resolve theo `stepIdx`, mà không phải từ bỏ kiến trúc bảo mật Rust/Python hiện có.
2. Làm sạch đồng thời toàn bộ tầng văn bản (`tests/test_luat_gate_chat.py`, `gate_guidance.json`, `bash_gate.py`, `prompt_context.py`, `approval.md`, `skills/` -> `plugins/tdq-workflow-agy/skills/`) để mọi thông điệp hướng dẫn trên Antigravity IDE **100% dẫn agent tới `ask_question`**, chỉ fallback sang chat ở CLI host không có UI.
3. Phương án 2 (`MCP Apps ui://`) được lưu làm phương án dự phòng dài hạn nếu phiên bản Antigravity tương lai thay đổi cơ chế `transcriptPath` hoặc cần thẻ duyệt tương tác phong phú hơn.

---

## 7. Khoảng trống cần khóa khi chuyển sang pha `spec` / `implement`
- Đối chiếu kết quả đo thực tế của **Task T1.1** về cấu trúc chính xác của một step `ask_question` và thời điểm flush vào `transcript.jsonl` / `transcript_full.jsonl` tại `PostToolUse` vs `PreToolUse`/`PreInvocation` kế tiếp trên máy Windows để thiết kế parser transcript không hụt dữ liệu.
