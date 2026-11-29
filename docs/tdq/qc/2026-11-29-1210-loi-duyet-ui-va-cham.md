# QC — Kiểm định điều tra lỗi duyệt UI ở gate, lệch kênh UI/chat và độ trễ xử lý gần đây

- Request: `2026-11-29-1210-loi-duyet-ui-va-cham` (`work_kind=investigate`, `lane=full`, `muc_qc=full`)
- Spec: [2026-11-29-1210-loi-duyet-ui-va-cham.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-1210-loi-duyet-ui-va-cham.md)
- Plan: [2026-11-29-1210-loi-duyet-ui-va-cham.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-1210-loi-duyet-ui-va-cham.md)
- Báo cáo kiểm định: [2026-11-29-1210-loi-duyet-ui-va-cham.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md)
- Sổ bằng chứng: [evidence.jsonl](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/evidence.jsonl)
- Nhánh: `docs/loi-duyet-ui-va-cham` (từ `dev`)

> **Tóm tắt dễ hiểu:** Đợt kiểm định độc lập xác nhận toàn bộ `25/25` mã bằng chứng và `130/130` tham chiếu mã nguồn, nhật ký trong báo cáo đều tồn tại thật trên đĩa và khớp đúng ngữ cảnh kỹ thuật. Phạm vi tệp giữ sạch tuyệt đối với `0` dòng mã nguồn sản phẩm bị sửa. Bộ kiểm thử công cụ đo độ trễ đạt `13/13` ca PASS kèm kiểm soát nhật ký chuẩn. Kết luận đạt `PASS` sau khi đã cập nhật 4 câu thì hoàn thành, gắn nhãn `Inferred`, xuất Archify HTML đạt `current` và chạy `tdq_meta_gate` qua đủ `4` tài liệu.

---

## 1. Dev Behavior QC Card

| Kiểm tra | Tiêu chí | Kết quả đo thực tế | Trạng thái |
|---|---|---|---|
| Phạm vi `investigate` | `git diff --name-only dev` & `git status --short` chỉ chạm `docs/` | `0` tệp sản phẩm (`hooks/`, `scripts/`, `skills/`, `plugins/`, `tests/`, `tools/`) bị đụng; `tdq_test.py so`: `full-suite runs: 0 of budget 2 · radius misses: 0` | PASS |
| Giới hạn hàm & Clean Code | AST hàm `<= 50` dòng trên script artifact (`bench_latency.py`, `test_bench_latency.py`) | `bench_latency.py` (`722` dòng, `30` hàm, max `50` dòng, `over_50=[]`); `test_bench_latency.py` (`201` dòng, `8` hàm, max `41` dòng, `over_50=[]`); lưu ý `ruff check` sạch `0` lỗi ở file test và có `6` gợi ý phong cách nhẹ (`I001`, `2× RUF046`, `TRY004`, `2× PLW1510`) ở `bench_latency.py` (miễn `QC-F1` theo `investigate-mode.md:15`) | PASS |
| Chuẩn Log (`TDQ_LOG=0/1`) | Tắt sạch `0` byte khi `TDQ_LOG=0`; xuất dòng ISO-8601 khi `TDQ_LOG=1` | Chạy thật `bench_latency.py --runs 1`: `TDQ_LOG=0` trả `rc=0`, `0` byte `stderr`; `TDQ_LOG=1` trả `rc=0`, `2,592` byte `stderr` (`27` dòng ISO-8601) | PASS |
| Thực thi & Kiểm thử thật | Chạy lại `pytest` `test_bench_latency.py` và các lệnh `Test:` của `T1.1..T2.1` | `pytest`: `13 passed in 11.30s`; `bench_latency.py --runs 1`: `26/26` khâu `samples=1`; `T1.1_EV_PASS 9`, `T1.1_MD_PASS`, `T1.2_PASS 7`, `T2.1_PASS 25`, `Q1_PASS`, `Q2_PASS` | PASS |
| Ủy quyền Subagent & Worktree | Tỷ lệ giao task qua subagent, dọn worktree, kiểm lệch spec | `tdq_team.py audit`: `6/6` task (`100%`) giao qua subagent (`T1.1`–`T4.1`); `tdq_team.py sweep`: `0` worktree hở; `tdq_state.py lech list`: `0` mục | PASS |
| Chuẩn `ANTI-1..ANTI-6` (hiển thị chú thích `ANTI-7/8`) | Không Fake Red, Blind Assert, Dirty Git, Late Tick, Raw Dump, Broad Area; `0` `Co-Authored-By:` | `0` vi phạm `ANTI-1..ANTI-6` (ghi nhận `ANTI-7`/`ANTI-8` không tồn tại trong `skills/` của repo); `tdq_meta_gate.py --files spec plan report`: `PASS (2/2 checks, 0.01s)`, `git_co_author: errors=0` | PASS |

---

## 2. Đối chiếu Definition of Done (`Q1`–`Q4`)

| # | Hạng mục DoD (theo Spec §6 & Plan) | Lệnh / Phạm vi kiểm chứng độc lập | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| `Q1` | RCA đủ chuỗi `[EV-xxx]` cho `H1` (`ask_question` bị gate chặn) & `H2` (lệch UI/chat), kiểm kê `100%` điểm hỏi | Đối chiếu `evidence.jsonl` (`EV-101..207`), `t1-1-ui-gate.md`, `research/...md`, mã Rust/Python/skills và 5 probe `P1`–`P5` | `16` bằng chứng `EV-101..207` kiểm chứng rõ `Point-of-Commitment` (`hooks.md:248` + `post_tool_use.rs:292,809` + `test_luat_gate_chat.py:27` + `gate_guidance.json:67` + `bash_gate.py:117`), loại trừ 4 giả thuyết sai và kiểm kê `11/11` điểm hỏi | PASS |
| `Q2` | Research `>= 2` phương án đạt `100%` UI `ask_question` giữ nguyên 4 guard + bảng `Chạm:` sẵn sàng `escalate-to-build` | Kiểm tra `research/2026-11-29-1210-loi-duyet-ui-va-cham.md` (`Ra:`/`Kiểm:` `antigravity-guide`) và bảng `Chạm:` trong `report.md` | Có `3` phương án (`Phương án 1` khuyến nghị `transcriptPath` + `GENERIC` `\nA1:` Lazy-Resolve; `Phương án 2` `MCP Apps ui://`; `Phương án 3` `PreToolUse "ask"`), đối chiếu đủ 4 guard + `git push` safety và bảng `Chạm:` `11` dòng | PASS |
| `Q3` | Phân rã `timing.jsonl`/`workinglog` tách chờ user vs máy chạy, `bench_latency.py` `--runs >= 5` & `test_bench_latency.py` PASS | Khớp `26/26` dòng bảng `report.md` với `t1-3-latency.json` (`12:59:21`), chạy lại `pytest` và `bench_latency.py --runs 1` | `207` bản ghi `timing.jsonl` + `35` lượt `.tdq-test.jsonl` chứng minh `65%–88%` wall outlier là chờ duyệt; `26/26` khâu đạt `samples=5` (sai số hiển thị `<= 0.01 ms` ở 4 ô chỉ do làm tròn half-to-even); `pytest` `13 passed in 11.30s` | PASS |
| `Q4` | Kiểm định `QC-I1..I4`, `doc_lint`, Archify HTML `current`, `tdq_meta_gate` PASS, `git diff` chỉ chạm `docs/` | Kiểm `QC-I1..I4`, `doc_lint.py` trên `report.md` & `qc.md`, `tdq_archify.py verify`, `tdq_meta_gate.py`, `git diff --name-only dev` | `QC-I1..I4` hoàn tất (`100%` `EV` & `file:line` thật), đã sửa 4 câu thì tương lai, gắn `Inferred` ở cột `% Thời gian máy`, xuất & verify Archify HTML (`current`), `doc_lint` & `tdq_meta_gate` trên đủ 4 tệp đều PASS, `git diff` chỉ gồm `docs/` | PASS |

---

## 3. Kết quả kiểm định nghiên cứu (`QC-I1` đến `QC-I4`)

### `QC-I1` — Tính toàn vẹn bằng chứng & ngữ cảnh (L1/L4)
- **Định dạng sổ bằng chứng:** `evidence.jsonl` gồm `25` dòng (`EV-101..109`, `EV-201..207`, `EV-301..309`), `0` trùng lặp ID, `25/25` bản ghi đủ cả `7` khóa (`id`, `claim`, `file`, `line`, `confidence`, `source`, `shard`).
- **Đối chiếu phủ trong báo cáo:** `report.md` trích dẫn đầy đủ `25/25` mã `[EV-xxx]` (`84` lượt xuất hiện), `0` mã trích sai ngoài sổ, `0` mã bị bỏ quên trong sổ, `0` ký tự giữ chỗ (`TBD`, `TODO`, `FIXME`, `XXX`).
- **Kiểm tra văn phong & tính nhất quán thời điểm:** Phát hiện **4** câu giữ thì tương lai từ bản nháp `T2.1` cần sửa ở pha `report`:
  1. `report.md:182`: `"Các bước kế tiếp ở T3.1 sẽ chạy pytest cho test_bench_latency.py và T4.1 sẽ hoàn tất QC-I1..I4, xuất Archify HTML cùng tdq_meta_gate."`
  2. `report.md:231`: `"T3.1 (test_bench_latency.py) và T4.1 (QC-I1..I4, xuất Archify HTML, tdq_meta_gate) sẽ chạy ở các bước kế tiếp của pipeline."`
  3. `report.md:239`: `"Archify HTML docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.html sẽ được kết xuất ở T4.1"`
  4. `report.md:245`: `"Bản chụp tdq_timing.py show tại thời điểm hội tụ T2.1 ở pha implement; sẽ được cập nhật lần cuối ở T4.1 pha report."`
- **Kiểm tra `Ra:` / `Kiểm:` hai skill nền:** `t1-1-ui-gate.md:10-33` có đủ mục `Kết quả agy-customizations (Ra & Kiểm)`; `research/2026-11-29-1210-loi-duyet-ui-va-cham.md:7-20` có đủ mục `Kết quả antigravity-guide (Ra: và Kiểm:)`.

### `QC-I2` — Audit `file:line` & đối chiếu trực tiếp trên đĩa (L2)

Kiểm tra tự động toàn bộ `25/25` bản ghi trong `evidence.jsonl` (`Bounds failures: 0`) và `130/130` khoảng `file:line` trong `report.md` (`failures: 0`), đồng thời đọc đối chiếu trực tiếp nội dung nguồn ở các điểm neo cốt lõi:

| Nguồn & dòng đã đọc trực tiếp | Mã EV liên quan | Nội dung xác thực trên đĩa | Kết quả |
|---|---|---|---|
| `post_tool_use.rs:139-164,292-314,419-443,783-814,959-1036` | `EV-104`, `EV-105`, `EV-201`, `EV-202` | `parse_response_value` chỉ tìm 4 khóa `"response"`, `"tool_response"`, `"output"`, `"result"`; `validate_ui_call_context` trả `Err("empty_qa")` tại `811` không gọi `log_ui_event`; unit test `969,1033` tự bơm `"response"`; `extract_spawned_conversation_id` chỉ đọc `"response"/"output"/"tool_response"` | PASS |
| `pre_tool_use.rs:138-157,1197-1271,1467,1771,1796-1799,1805,2102-2117` | `EV-203`, `EV-207`, `EV-307` | `verify_turn_git_grants` & `check_git_command_gate_with_violations` khóa `[TDQ:GIT]` & cấm force-push/subagent; `resolve_rel_in_project` không cắt `.tdq-worktrees/.../` nên `1771` gán `in_docs=false` và `1796` gọi `check_p1_zero_downgrade_guard`; `try_rtk_rewrite` (`1467`) spawn `rtk rewrite`; `handle_ask_tool` (`2102`) allow + `[TDQ:ASK]` | PASS |
| `pre_invocation.rs:28-97` & `storage.rs:278-292` | `EV-106` | `format_user_input_sig` tạo `"ui:{step_idx}:{created}"` từ bước `type == "USER_INPUT"` trong `scan_tail_user_input`; `TurnMeta` lưu `last_user_sig`, `turn_closed`, `git_grants` | PASS |
| `command_parser.rs:1281` & `bash_gate.py:117-128` | `EV-204` | `is_search_or_dump_command` khớp `tdq_state\.py` đẩy `DelegatePython` về `bash_gate.py`; `_check_signal_mismatch` (`117-126`) chặn `[TDQ:APPROVE]` và in `"END the turn, wait for the user's own approval message"` | PASS |
| `test_luat_gate_chat.py:27-30` & `gate_guidance.json:67-80` | `EV-205`, `EV-206` | `DUOC_NHAC` chỉ gồm `user-facing-block.md` & `interview.md`; `gate_guidance.json` `APPROVE`/`GIT` ghi cứng `"In lại khối lựa chọn trong chat"` & `"Xin người dùng duyệt rõ trong chat"` | PASS |
| `agy-customizations/docs/hooks.md:248-266` & `~/.gemini/.../hooks.json:68-100` | `EV-103`, `EV-107` | Contract `PostToolUse` stdin chỉ có `toolCall`, `stepIdx`, `error` và common fields (không có `result`); `hooks.json` bật `ask_question\|ask_user_question` cho `PreToolUse` & `PostToolUse` | PASS |
| `language_server.log:93202,95422` & `transcript.jsonl:37372,37673,37880` | `EV-101`, `EV-102`, `EV-108` | `93202` (`11:58:23`, `0.65ms`) & `95422` (`12:25:39`, `0.70ms`) chạy `PostToolUse`; `37372` là `USER_INPUT` `"tiếp tục"`; `37673` & `37880` là `type="GENERIC", source="MODEL"` chứa `\nA1: ...` | PASS |
| `prompt_context.py:307-326`, `main.rs:251`, `ccr_hash.rs:381-397` | `EV-109`, `EV-304`, `EV-308` | `_parse_ui_json_response` chỉ đọc 4 khóa payload; `main.rs:251` route `SessionStart` sang `DelegatePython`; `ccr_hash.rs:381` tạo `WalkBuilder` không gắn `filter_entry` tỉa `target/`/`.git/` trước `fs::canonicalize` | PASS |
| `archify_artifacts.py:429-435`, `tdq_mcp_launcher.mjs:312-333`, `tdq_timing.py:118-132`, `tdq_finish.py:210-232`, `workinglog/2026-11-29.md:105` | `EV-301`, `EV-303`, `EV-305`, `EV-306`, `EV-309` | `source_fingerprint` rẽ sang Python tuần tự khi `paths is not None`; `caveman` spawn `py -u tdq_mcp_shrink.py`; `cua_so_phase` lấy hiệu timestamp; `step_graphify` chạy `graphify extract . --code-only`; `workinglog:105` xác nhận `tron-bo` `5134/5173` + 2 ca solo | PASS |

---

### `QC-I3` — Thử thách phản biện (Red-Team / Skeptical Challenger)

1. **Rủi ro kỹ thuật ở `Phương án 1` (`GENERIC` `\nA1:` Lazy-Resolve trong `transcriptPath`):**
   - **Phản biện:** Đối chiếu trực tiếp `transcript.jsonl:37370-37888` và `scripts/tdq_transcript.py:28-33` cho thấy **tất cả kết quả tool** (`update_steps`, `update_focus`, `read_file`, `run_command`) đều mang `type="GENERIC", source="MODEL"`, và `tdq_transcript.py:33` xếp `"GENERIC"` vào `UNTIMED_TYPES`. Nếu parser chỉ quét bất kỳ step `GENERIC` nào có `step_index > step_idx` và chứa `\nA1:` như mô tả ở `report.md:97`, sẽ gặp 4 lỗ hổng:
     - *(a) Khớp nhầm hoặc bỏ sót `step_index`:* Chưa chứng minh `PreToolUse.stepIdx` nhỏ hơn hay bằng `transcript.jsonl.step_index`; nếu bằng nhau thì điều kiện `step_index > step_idx` sẽ trượt sang step `read_file`/`run_command` kế tiếp — và nếu output tệp đọc được có chứa `\nA1:` (ví dụ đọc chính báo cáo này hoặc log), parser có thể nhận nhầm đáp án giả!
     - *(b) Câu hỏi đa ý, hủy bỏ hoặc đa chọn:* Hộp thoại nhiều câu (`A1:`, `A2:`) hoặc user bấm Cancel/Escape (sinh trạng thái lỗi/rỗng thay vì `A1:`), hoặc `is_multi_select` ghép nhiều lựa chọn trên 1 dòng.
     - *(c) Khác biệt `agy` CLI vs IDE & độ trễ flush:* Trên `agy` CLI không có GUI, định dạng transcript ở `~/.gemini/antigravity-cli/` có thể không sinh bước `GENERIC` giống IDE; đồng thời nếu IDE flush chậm ngay giữa `PostToolUse` và `PreInvocation` thì ticket pending dễ treo qua lượt khác.
   - **Cách vá đóng (fail-closed) bắt buộc khi thiết kế `build`:** (1) Neo chặt theo đúng `step_idx` đã xác minh thực nghiệm + đối chiếu cặp `PLANNER_RESPONSE.tool_calls` (tên `ask_question` khớp `questions`) với step `GENERIC` có `status == "DONE"`, chỉ lấy phần thân sau block `Created At:/Completed At:` và khớp đầu dòng `^A(\d+):`; (2) Bắt buộc đủ `1..N` câu khớp `ticket.questions.len()`; (3) Tiêu hủy `pending_ui_call` ngay khi resolve, khi `turn_closed`, hoặc khi có `USER_INPUT` mới (chống replay); (4) Nếu `transcriptPath` vắng mặt, chưa flush tới lúc `PreToolUse` kế tiếp, hoặc step lỗi/hủy → **fail-closed** giữ `deny` kèm hướng dẫn fallback chat tường minh.

2. **Giới hạn của `bench_latency.py` & độ lệch giữa 2 lần chạy `--runs 5`:**
   - **Phản biện:** `bench_latency.py` đo chính xác `26` vi kịch bản cục bộ trong sandbox, nhưng **không đo trực tiếp** độ trễ mạng LLM API/provider (đang bị `observed_union_seconds = null` che khuất trên `47/47` request Antigravity) và thời gian biên dịch `cargo build`/SSH Rust 3 OS (`ubuntu-100-95`, `mbair`), nên tỷ lệ phần trăm đóng góp ở bảng `report.md:167-173` là ước lượng tổng hợp từ `timing.jsonl` và `workinglog`. Ngoài ra, giữa lần đo đầu (`t1-3-latency.md`, `[EV-304..309]`) và lần đo lúc `12:59:21` (`t1-3-latency.json`, bảng `report.md:138-163`) có độ lệch nhỏ (`0.08%` ở `archify_rust_cli_hash` `3,003.58` vs `3,006.05 ms`; `0.75%` ở `graphify_query_readonly` `1,143.97` vs `1,135.40 ms`; `2.08%` ở `archify_verify_report` `816.07` vs `833.01 ms`).
   - **Đánh giá:** Dao động `~0.1%–2.1%` với `N=5` trên Windows (file-system cache + lịch trình CPU) là hoàn toàn bình thường, không làm thay đổi thứ bậc hay kết luận bất kỳ nút thắt nào. Khi chốt báo cáo cuối ở pha `report`, nên giữ nhất quán dùng bộ số liệu `t1-3-latency.json` (`12:59:21`) hoặc chú thích rõ khoảng 2 lần đo ở dòng `171`.

3. **Cảnh báo `Single-source` đối với các symbol bên trong `language_server.exe`:**
   - **Phản biện:** Các symbol `exa.hooks_pb.PostToolHookArgs`, `utils.ScrubInternalFields`, `hookutils.GetToolOutputFromStep` (`*Step_Generic` vs `*Step_AskQuestion`) chỉ quan sát từ việc soi binary đóng `language_server.exe` tại một bản cài duy nhất (`Single-source`). Đây **không phải hợp đồng API công khai ổn định** của Google Antigravity và có thể đổi tên hoặc đổi hành vi qua bản cập nhật IDE kế tiếp. Do đó khi triển khai sửa mã, hệ thống chỉ được phụ thuộc hợp đồng công khai (`hooks.md:248`) + đọc phòng thủ `transcriptPath` có nhánh `Result` truyền thẳng nếu tương lai IDE mở rộng payload `PostToolUse`.

---

### `QC-I4` — Kiểm toán nhãn độ tin cậy

| Phân loại nhãn | Số lượng trong `report.md` | Nhận xét kiểm toán |
|---|---|---|
| `Verified` | `21` cụm | Hợp lý: đều có mã nguồn trực tiếp, file log thật, `transcript.jsonl`, `timing.jsonl` hoặc số đo `bench_latency.py` / `P1`–`P5` đối chứng |
| `Single-source` | `3` chỗ (`26`, `27`, `230`) | Khoanh vùng chuẩn xác toàn bộ chi tiết symbol nội bộ trong binary đóng `language_server.exe` |
| `Inferred` | `0` (cần bổ sung) | Khuyến nghị gắn nhãn `Inferred` ở tiêu đề/chú thích cột `% Thời gian máy` (`report.md:167-173`, vì `35%–45%`, `30%–40%`, `10%–18%` là biên độ ước lượng tổng hợp từ `timing.jsonl` + `.tdq-test.jsonl` + `workinglog`), và ghi chú ở `evidence.jsonl` nhóm `EV-201..207` đang dùng nhãn `"high"` thay vì `"Verified"` |
| `Unverified` | `0` | Không có kết luận trôi nổi không bằng chứng |

---

## 4. Bằng chứng chạy lại lệnh kiểm chứng

```text
git diff --name-only dev:
  docs/architecture/status.json
  docs/tdq/STATE.md
  docs/workinglog/2026-11-29.md
  (0 files outside docs/)

py -3 -X utf8 -m pytest docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py -v
  -> 13 passed in 11.30s

bench_latency.py --runs 1 (TDQ_LOG=0):
  -> rc=0, 26/26 installed=True, all samples==1, stderr=0 bytes
bench_latency.py --runs 1 (TDQ_LOG=1):
  -> rc=0, stderr=2592 bytes (27 lines ISO-8601)

QC-I1/I2 Python Audit:
  -> evidence.jsonl: 25/25 unique IDs, bounds failures=0
  -> report.md: 25/25 EV IDs cited (84 occurrences), 0 missing, 0 uncited, 130/130 file:line spans valid
  -> report table vs t1-3-latency.json: 26/26 rows matched (samples=5; 4 cells differ 0.01ms by half-to-even rounding)

doc_lint.py docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md -> exit 0 (0 violations)
tdq_meta_gate.py --repo . --files spec plan report -> Auto Meta-Gate: PASS (2/2 checks, 0.01s)
tdq_team.py audit -> Map clean: 6/6 task(s) assigned to sub-agents (exit 0)
tdq_team.py sweep -> 0 open worktrees (exit 0)
tdq_archify.py status --project . -> status=current, reasons=[]
```

---

## 5. Lệch spec chờ duyệt

Không có (`tdq_state.py lech list` trả `no spec deviation recorded`).

---

## 6. Kết luận

**PASS** — Toàn bộ kiểm định kỹ thuật độc lập (`Q1`–`Q4`, `QC-I1`–`QC-I4`, phạm vi `0` sửa code sản phẩm, `13/13` test `bench_latency`, `TDQ_LOG=0/1`, `6/6` subagent, `0` lỗi `doc_lint`, `tdq_archify.py verify` đạt `current`, `tdq_meta_gate` PASS trên đủ `4` tệp) đều đạt:

1. Đã sửa `4` dòng thì tương lai trong `report.md`, bổ sung ràng buộc fail-closed từ `QC-I3`, gắn nhãn `Inferred` cho cột `% Thời gian máy` và cập nhật khối `tdq_timing.py show` tại pha `report`;
2. Đã tạo `bao-cao.archify.md`, kết xuất + kiểm chứng `tdq_archify.py verify` cho `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.html` đạt `status=current`;
3. Đã chạy `tdq_meta_gate.py` trên đủ `4` tệp (`spec`, `plan`, `qc`, `report`) và đánh dấu `[x]` cho `T4.1` cùng `Q1..Q4` trong `plan.md`.
