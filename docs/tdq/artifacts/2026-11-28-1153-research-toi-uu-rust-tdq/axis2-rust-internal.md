# Trục 2 (T1.2) — Hồ sơ nội bộ crate Rust `tdq-dispatch` & Giải mã độ chênh 0,62 ms vs 7,88 ms (Giả thuyết H2)

Ngày đo: 2026-11-28 · Môi trường: Windows x64, `rustc 1.99.0`, `cargo 1.99.0`, binary `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` (`2,135,552` bytes, release build) · Chế độ: Chỉ đọc (`work_kind=investigate`, 0 tệp mã nguồn bị sửa) · Sổ bằng chứng kèm theo: `axis2-rust-internal.ev.jsonl` (`EV-A2-01`–`EV-A2-10`).

> **Tóm tắt dễ hiểu:** Ban đầu giả thuyết H2 nghi ngờ độ chênh nội bộ `0,62 ms` (`read_file`) so với `7,88 ms` (`run_command`) do `Regex::new` thiếu `OnceLock` hoặc do đọc đĩa `state.json` lặp. Kiểm toán mã nguồn và đo thực nghiệm đối chứng (24 kịch bản × 7 lượt + 11 kịch bản cô lập chặt × 15 lượt) cho thấy **100% 39 biểu thức `Regex::new` trong crate đều đã bọc `OnceLock`**, nhưng vì `tdq-dispatch.exe` là **tiến trình CLI chạy 1 lần rồi thoát (one-shot)**, `OnceLock` chỉ sống trong đúng 1 lần gọi hook và **biên dịch lại từ đầu 14–15 Unicode Regex mỗi lần `run_command`** (tốn `~6,0–7,4 ms`, chiếm **~85–90%** thời gian nội bộ), còn I/O đọc lặp `state.json` (2×) + `config.json` (2×) chỉ chiếm **`+0,41 ms`** (~5,9%). Phán quyết H2: **Verified (có hiệu chỉnh bản chất kỹ thuật)** — nguyên nhân gốc là **biên dịch lạnh Unicode Regex theo tiến trình** chứ không phải thiếu `OnceLock`, và khi đánh giá phản biện (`QC-I3`) cần đặt mức tiết kiệm `~6,2–7,0 ms` cạnh sàn tạo tiến trình Windows (`~7,2–7,8 ms`) và lớp bọc Node/Python.

---

## 1. Phán quyết Giả thuyết H2 & Mức độ tin cậy

- **Phán quyết H2:** **Verified (có hiệu chỉnh tinh về cơ chế)** `[Verified]` `[EV-A2-01]` `[EV-A2-02]` `[EV-A2-03]`.
  - **Đúng như H2 dự đoán:** Biên dịch `Regex` là nguyên nhân áp đảo tạo ra khoảng cách ~12–18 lần giữa nhánh `read_file` (`0,39–0,41 ms` không state / `0,62 ms` baseline có state) và nhánh `run_command` (`7,22–8,04 ms` không state / `7,88 ms` baseline có state).
  - **Hiệu chỉnh quan trọng so với giả định ban đầu:** Không có lệnh `Regex::new` nào bị bỏ quên `OnceLock` trong vòng lặp (`0/39`). Vấn đề thực sự là **lệch pha vòng đời (lifecycle mismatch)**: `static OnceLock<Regex>` chỉ hữu ích cho tiến trình sống lâu (server/daemon), còn với tiến trình CLI one-shot `tdq-dispatch.exe`, mọi `OnceLock` chạm tới trên hot-path đều **biên dịch mới hoàn toàn trên mỗi hook call**, trong khi `regex = "1.10"` mặc định bật toàn bộ bảng Unicode (`unicode-case`, `unicode-perl`, `unicode-gencat`, `unicode-script`, `unicode-segment`) khiến mỗi regex phức tạp tốn trung bình **`0,45–0,85 ms`** để dựng HIR → NFA → prefilter/DFA.
  - **Vai trò thật của I/O đĩa lặp:** Thực nghiệm đối chứng cặp song sinh (`F_ro_cmd_ev_expl_13re` không có `state.json`/`config.json` vs `G_real_cmd_ev_expl_13re` trên repo thật với **cùng đúng 13 regex**) đo được độ chênh chính xác **`+0,41 ms`** (`6,48 ms` → `6,89 ms` ở mẫu 15 lượt; `6,55 ms` → `6,96 ms` ở mẫu 7 lượt) — chỉ chiếm **5,9%** thời gian nội bộ `run_command`, nhỏ hơn ~15 lần so với chi phí biên dịch regex `[EV-A2-03]`.

---

## 2. Kết quả Benchmark chỉ đọc & Thực nghiệm đối chứng (Cô lập nguyên nhân)

### 2.1. Phương pháp đo & Đảm bảo không làm bẩn repo

- Binary đo: `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` (giống byte-for-byte với `hooks/rust/tdq-dispatch/target/release/tdq-dispatch.exe`: `2,135,552` bytes).
- Cô lập hoàn toàn ghi đĩa:
  - **Môi trường A (`ro_dir`, không `state.json`/`config.json`):** `TDQ_PROJECT_DIR=C:\Windows\System32` với quyền non-admin (`is_admin=False`) → không tồn tại `docs/tdq/state.json`, `config.json`, `.tdq-runtime`; mọi nỗ lực `create_dir_all`/`append` thất bại trong im lặng (0 tệp ghi ra đĩa).
  - **Môi trường B (`real repo`, có `state.json` 3.648 B + `config.json` 201 B + 441 tệp `.tdq-runtime`):** chỉ chạy các payload 0-write đã xác minh trên mã nguồn (`list_resources`, `call_mcp_tool` read-tier, `PostInvocation` với `sid` mới, và `run_command "echo tdq_team evidence add"` với `sid="bench-ro-999"` đi qua nhánh `reset_burden_checkpoint` kiểm `!cpath.exists()` trả sớm). Kiểm chứng hậu kỳ: `0` tệp checkpoint phát sinh, `0` tệp nguồn thay đổi.
- Lấy mẫu: Bảng 1 chạy **1 warmup + 7 lượt đo** (ghi cả `W_MED` wall-clock và `I_MED` từ trường `ms=` trên stderr `TDQ_LOG=1`); Bảng 2 chạy **2 warmup + 15 lượt đo** (ghi thêm khoảng tứ phân vị `I_P25`–`I_P75`).

### 2.2. Bảng 1 — 24 kịch bản `PreToolUse` / `PostToolUse` / `PostInvocation` / `UserPromptSubmit` (1 warmup + 7 lượt)

| # | Kịch bản | Event | Route | Regex biên dịch | `W_MED` (ms) | `W_MIN`–`W_MAX` | `I_MED` (ms) | `I_MIN`–`I_MAX` | Phí Spawn `W-I` (ms) |
|---|---|---|---|---:|---:|---|---:|---|---:|
| 01 | `noop_tool` (`list_resources`, `ro_dir`) | PreToolUse | `hot` | 0 | 7,94 | 7,06–8,42 | **0,35** | 0,32–0,45 | 7,59 |
| 02 | `read_file` có `StartLine`/`EndLine` (`ro_dir`) | PreToolUse | `hot` | 0 | 8,00 | 7,59–20,44 | **0,39** | 0,36–0,50 | 7,61 |
| 03 | `read_file` không range, tệp nhỏ `Cargo.toml` 455 B | PreToolUse | `hot` | 0 | 7,69 | 7,16–10,11 | **0,43** | 0,41–0,65 | 7,26 |
| 04 | `read_file` không range, tệp lớn `pre_tool_use.rs` 99 KB | PreToolUse | `cold` | 0 | 90,69 | 86,57–101,44 | **83,87** | 80,39–94,61 | 6,82 |
| 05 | `run_command` (`echo hi`, `ro_dir`) | PreToolUse | `hot` | **14** | 14,94 | 14,05–15,91 | **7,22** | 7,09–7,55 | 7,72 |
| 06 | `run_command` (`echo hi`, `TDQ_RTK=0`, `ro_dir`) | PreToolUse | `hot` | **13** | 18,25 | 16,47–20,94 | **7,19** | 6,93–7,52 | 11,06 |
| 07 | `run_command` (`git status`, RTK bật, `ro_dir`) | PreToolUse | `cold` | **16** | 2257,67 | 2235,58–2277,29 | **2244,22** | 2228,80–2270,17 | 13,45 |
| 08 | `run_command` (`git status`, `TDQ_RTK=0`, `ro_dir`) | PreToolUse | `hot` | **15** | 16,61 | 15,65–17,48 | **7,84** | 7,62–8,86 | 8,77 |
| 09 | `run_command` (`echo tdq_team evidence add`, `role=None`, `ro_dir`) | PreToolUse | `hot` | **11** | 12,71 | 11,97–13,15 | **4,99** | 4,83–5,13 | 7,72 |
| 10 | `run_command` (`echo tdq_team evidence add`, `tdq-explorer`, `ro_dir`) | PreToolUse | `hot` | **13** | 20,57 | 14,27–30,33 | **6,55** | 6,32–6,88 | 14,02 |
| 11 | `edit_file` markdown (`docs\note.md`, `ro_dir`) | PreToolUse | `hot` | 0 | 9,83 | 9,45–10,72 | **1,60** | 1,51–2,06 | 8,23 |
| 12 | `edit_file` source (`src\app.rs`, `ro_dir`) | PreToolUse | `hot` | 0 | 9,66 | 9,25–11,00 | **1,78** | 1,44–1,97 | 7,88 |
| 13 | `grep_search` (`Query="foo"`, `ro_dir`) | PreToolUse | `cold` | 0 | 92,57 | 91,65–95,19 | **85,46** | 84,46–88,11 | 7,11 |
| 14 | `call_mcp_tool` read-tier (`custom-mcp::list_items`, `ro_dir`) | PreToolUse | `hot` | 0 | 8,33 | 7,68–9,13 | **0,57** | 0,48–0,69 | 7,76 |
| 15 | `PostInvocation` hàng đợi rỗng (`ro_dir`) | PostInvocation | `hot` | 0 | 7,57 | 7,30–8,37 | **0,34** | 0,33–0,43 | 7,23 |
| 16 | `PostToolUse` (`read_file`, `ro_dir`) | PostToolUse | `hot` | 0 | 8,81 | 8,13–9,62 | **0,73** | 0,67–0,96 | 8,08 |
| 17 | `PostToolUse` (`run_command "echo hi"`, `ro_dir`) | PostToolUse | `hot` | **4** | 11,17 | 9,84–11,97 | **3,15** | 3,04–3,25 | 8,02 |
| 18 | `UserPromptSubmit` (`"tiếp tục kiểm tra"`, `ro_dir`) | UserPromptSubmit | `hot` | **8** | 15,07 | 14,50–15,62 | **7,20** | 6,79–7,65 | 7,87 |
| 19 | `run_command` (`echo tdq_team evidence add`, `tdq-explorer`, **repo thật**) | PreToolUse | `hot` | **13** | 16,01 | 14,70–40,70 | **6,96** | 6,58–7,29 | 9,05 |
| 20 | `run_command` (`echo tdq_team evidence add`, `role=None`, **repo thật**) | PreToolUse | `hot` | **14** | 14,91 | 14,02–15,88 | **7,08** | 6,73–7,43 | 7,83 |
| 21 | `noop_tool` (`list_resources`, **repo thật**, có `TDQ_PROJECT_DIR`) | PreToolUse | `hot` | 0 | 7,58 | 7,37–8,81 | **0,33** | 0,30–0,37 | 7,25 |
| 22 | `call_mcp_tool` read-tier (**repo thật**, 2× `config.json`) | PreToolUse | `hot` | 0 | 8,00 | 7,90–8,84 | **0,60** | 0,56–0,65 | 7,40 |
| 23 | `PostInvocation` hàng đợi rỗng (**repo thật**, 441 tệp runtime) | PostInvocation | `hot` | 0 | 7,62 | 7,04–8,41 | **0,31** | 0,28–0,36 | 7,31 |
| 24 | `noop_tool` (**repo thật**, bỏ `TDQ_PROJECT_DIR`, `cwd` sâu 5 cấp) | PreToolUse | `hot` | 0 | 8,07 | 7,48–8,59 | **0,64** | 0,60–0,71 | 7,43 |

### 2.3. Bảng 2 — Cô lập định lượng từng thành phần (2 warmup + 15 lượt đo) `[EV-A2-02]` `[EV-A2-03]`

| Cặp đối chứng | Khác biệt duy nhất | Trung vị `I_MED` (P25–P75) | Chênh lệch cô lập | Kết luận nhân quả |
|---|---|---|---|---|
| `B` (`read_file` ranged, 0 re) vs `A` (`noop`, 0 re) | 1 lần kiểm `state.json` (miss) | `0,41` (`0,39–0,43`) vs `0,41` (`0,36–0,43`) | **0,00 ms** | Nhánh `read_file` gần như bằng 0 chi phí logic |
| `D` (`PostToolUse` cmd, 4 re) vs `C` (`PostToolUse` read, 0 re) | Chỉ biên dịch **4 regex**: `RE_PS_BIN/VAR/CMD` + `RE_GR` | `3,25` (`3,09–3,36`) vs `0,77` (`0,76–0,82`) | **+2,48 ms** | **~0,62 ms/regex** dù lệnh chỉ là `"echo hi"` |
| `E` (`echo tdq_team evidence add`, 11 re) vs `A` (0 re) | 11 regex (`RE_PS_BIN/VAR/CMD`, `RE_RED`, `RE_SH/CMD/PS/ENC`, `RE_BAN`, `RE_COMPLEX`, `RE_RTK_CLI`) | `5,33` (`5,19–5,61`) vs `0,41` (`0,36–0,43`) | **+4,92 ms** | Chiếm phần lớn chi phí ngay cả khi **không có `state.json`** |
| `F` (`tdq-explorer`, 13 re) vs `E` (`role=None`, 11 re) | Chỉ thêm **2 regex mutator** `RE_PS` + `RE_SH` (512 ký tự) | `6,48` (`6,35–6,71`) vs `5,33` (`5,19–5,61`) | **+1,15 ms** | Riêng 2 regex mutator tốn `1,15–1,56 ms` mỗi lần gọi |
| `G` (**repo thật**, 13 re) vs `F` (`ro_dir`, 13 re) | **Cùng đúng 13 regex**; chỉ thêm đọc đĩa `state.json` (2×) + `config.json` (2×) | `6,89` (`6,75–7,12`) vs `6,48` (`6,35–6,71`) | **+0,41 ms** | I/O state+config chỉ đóng góp **5,9%** thời gian nội bộ |
| `J` (`git status` `TDQ_RTK=0`, 15 re) vs `H` (`echo hi` `TDQ_RTK=0`, 13 re) | Chỉ thêm **2 regex** `RE_GEN` + `RE_TAO` (tiếng Việt `.{0,40}?`) trong `has_ai_trailer` | `7,53` (`7,48–7,93`) vs `6,86` (`6,66–7,12`) | **+0,67 ms** | Biên dịch 2 regex trailer **dù `git status` có `rest = []` (0 tham số)!** |
| `K` (`UserPromptSubmit`, 8 re) vs `A` (0 re) | 8 regex (nhiều nhánh tiếng Việt `(?i)` + `\b` + `[^\n]{0,40}`) | `7,16` (`7,10–7,45`) vs `0,41` (`0,36–0,43`) | **+6,75 ms** | `UserPromptSubmit` chịu đúng nút thắt regex tương tự `run_command` (~0,84 ms/regex) |
| Kịch bản 11/12 (`edit_file`) vs 01 (`noop`) | 4× `fs::canonicalize` (`is_state_target` + `resolve_rel_in_project`) | `1,60` / `1,78` vs `0,35` | **+1,25–1,43 ms** | Nút thắt riêng của `edit_file` (không dùng regex, hoàn toàn do syscall Win32 `canonicalize`) |
| Kịch bản 24 (`ancestor walk`) vs 21 (`TDQ_PROJECT_DIR`) | Đi bộ ngược `find_project_ancestor` lên tới `C:\` không `break` | `0,64` vs `0,33` | **+0,31 ms** | Phí stat thừa do không dừng ngay khi thấy `.git` |

*Ghi chú bổ sung về kịch bản 07 (`run_command "git status"`, RTK bật):* Trung vị wall-clock tăng vọt lên **`2.257,67 ms`** (`route=cold`) vì sau khi biên dịch 16 regex trong Rust, `RE_RTK_CLI` khớp `git` và đẩy sang Python `dispatch.py` → gọi tiếp `rtk rewrite`. Đây là phát hiện giao thoa với Trục 1 (H1), không thuộc thời gian xử lý thuần Rust hot-path.

---

## 3. Kiểm kê đầy đủ điểm nghẽn nội bộ trong `hooks/rust/tdq-dispatch/`

### 3.1. Kiểm kê 100% vị trí `Regex::new` / `OnceLock` (39 mẫu, 31 ô `OnceLock`) `[EV-A2-01]`

Toàn crate có đúng **39 biểu thức `Regex::new`** phân bố ở 2 tệp (`command_parser.rs`: 29; `storage.rs`: 10). Không có `Regex::new` trần trong vòng lặp, nhưng **34/39 mẫu (87,2%) là thuần ASCII** đang phải chịu chi phí biên dịch Unicode mặc định và hầu hết thiếu điều kiện canh (byte-prefix guard) trước khi khởi tạo `OnceLock`:

| Nhóm / Hàm | Vị trí `file:line` | Số mẫu | Đụng trên hot-path nào? | Vấn đề cốt lõi & Cách loại bỏ |
|---|---|---:|---|---|
| `has_ps_herestring_context` (`RE_PS_BIN`, `RE_PS_VAR`, `RE_PS_CMD`) | `src/command_parser.rs:30-38` | 3 (ASCII) | **Mọi** `run_command` (`PreToolUse` + `PostToolUse`) | `strip_powershell_herestrings` (`:114`) gọi vô điều kiện dù lệnh không chứa `@'` hay `@"`. Chỉ cần canh `cmd.contains("@'") \|\| cmd.contains("@\"")` là cắt 3/3 regex ở 99,9% lệnh. |
| `has_ai_trailer` (`RE_GEN`, `RE_TAO`) | `src/command_parser.rs:318-334` | 2 (1 ASCII, 1 VI) | **Mọi** lệnh `git ...` (`git status`, `git log`...) | Biên dịch 2 regex `.{0,40}?` ở `:321-328` **trước** khi kiểm `args.is_empty()` hay chuỗi chứa `claude`/`gemini`/`codex`/`antigravity`. Tốn `+0,67 ms` vô ích trên `git status`. |
| `has_prompt_grant_blockers` (`RE_NO_HUMAN`, `RE_QUOTE_SPEECH`, `RE_META`, `RE_NEG`) | `src/command_parser.rs:464-498` | 4 (1 ASCII, 3 VI) | **Mọi** `UserPromptSubmit` có `sid` | Biên dịch cả 4 regex trước `wrapped_quote` (`:493`) và cả khi prompt không nhắc tới `push`/`đẩy`/`reset`/`clean`. |
| `extract_git_grants` (`RE_WRAP`, `RE_PUSH`, `RE_RESET`, `RE_CLEAN`) | `src/command_parser.rs:500-533` | 4 (3 ASCII, 1 VI) | **Mọi** `UserPromptSubmit` có `sid` | `RE_WRAP` biên dịch dù không có `<tdq_workflow`; `RE_PUSH`/`RE_RESET`/`RE_CLEAN` biên dịch dù prompt bình thường (`"tiếp tục kiểm tra"` tốn `7,16 ms`). |
| `is_pure_intake_branch_create` (`RE_BRANCH_TAIL`) | `src/command_parser.rs:536-566` | 1 (ASCII) | Chỉ khi khớp `git switch -c` / `checkout -b` | Mẫu `^[a-z0-9][a-z0-9._-]*$` thay thế bằng 3 dòng kiểm `bytes().all(...)` (0 regex). |
| `extract_shell_subcommands` (`RE_SH`, `RE_CMD`, `RE_PS`, `RE_ENC`) | `src/command_parser.rs:795-827` | 4 (ASCII) | **Mọi** `run_command` (gọi lặp 6+ lần/call) | Biên dịch cả 4 regex vỏ shell dù lệnh không chứa `sh`, `cmd`, `pwsh`, `powershell`. |
| `part_has_shell_mutator_depth` (`RE_PS`, `RE_SH`) | `src/command_parser.rs:829-854` | 2 (ASCII) | **Mọi** `run_command` không sớm thoát | `RE_SH` (`:838`) dài 512 ký tự `(?is)` kèm nhiều `.*`, `\b`, `\s`; riêng 2 mẫu này tốn `+1,15–1,56 ms`. Thay được bằng `match` trên token đầu tiên `cmd_basename_no_exe`. |
| `part_stdout_targets_depth` (`RE_RED`) | `src/command_parser.rs:856-886` | 1 (ASCII) | **Mọi** `run_command` | Biên dịch `(>>\|>)\s*([^\s;&\|]+)` dù `!part.contains('>')`, đồng thời gọi `mask_quoted_shell_ops` + `extract_shell_subcommands`. |
| `mutates_outside_docs` (`RE_ART`) & `mutates_outside_docs_any` (`RE_DOCS`) | `src/command_parser.rs:902-926` | 2 (ASCII) | `run_command` khi có `active_request` | `RE_ART` là so khớp chuỗi con ASCII; `pre_tool_use.rs:1508` chạy `mutates_outside_docs_any` **trước** khi kiểm `cong_dang_cho(&state).is_some()`. |
| `seg_has_state_write_op` (`RE_POS_PS`, `RE_PY_NODE`) | `src/command_parser.rs:984-997` | 2 (ASCII) | Chỉ khi lệnh nhắc `state.json`/`STATE.md`/`.tdq-runtime` | Đã canh sau `is_state_or_runtime_text` (`:1017`) — mẫu thiết kế đúng cần nhân rộng. (Lưu ý phụ: `\bcopy\b` trong `RE_POS_PS:991` có thể khớp nhầm `os.environ.copy()` khi cùng lệnh có chuỗi `.tdq-runtime`). |
| `has_banned_ai_branch` (`RE_BAN`) | `src/command_parser.rs:1099-1104` | 1 (ASCII) | **Mọi** `run_command` | `(?i)^(?:claude\|antigravity\|gemini\|codex)` chỉ cần 4 phép `starts_with` và chỉ chạy khi lệnh chứa `git`. |
| `is_graphify_shell_query` (`RE_GR`) | `src/command_parser.rs:1107-1116` | 1 (ASCII) | **Mọi** `run_command` (`PreToolUse` + `PostToolUse`) | Không canh `contains("graphify")`, kéo theo cả `strip_powershell_herestrings` (3 regex) trên `PostToolUse` (`+2,48 ms` tổng). |
| `needs_python_command_gate` (`RE_COMPLEX`, `RE_RTK_CLI`) | `src/command_parser.rs:1119-1147` | 2 (ASCII) | **Mọi** `run_command` đi hết nhánh hot | Danh sách tên lệnh tĩnh (`grep`, `rg`, `git`, `pytest`, `cargo`...) thay hoàn toàn bằng bảng `match` token sau 1 lần parse. |
| `task_line_regex` (`RE`) | `src/storage.rs:486-492` | 1 (ASCII) | `edit_file` mã nguồn (`implement`/`qc`), `Stop` | Mẫu checkbox `- [x] **T1.1**` thay được bằng 10 dòng cắt lát `&str` thuần. |
| `ccr_secret_rules` (`RULES` — 9 `SecretRule`) | `src/storage.rs:713-764` | 9 (ASCII) | Chỉ khi output `PostToolUse` > 32 KB hoặc >= 200 dòng | Đã canh lười sau ngưỡng CCR (`:783`); có thể canh thêm chuỗi từ khóa bí mật trước từng quy tắc để tránh biên dịch 9 regex khi khối lớn chỉ là log sạch. |

### 3.2. Phân tích lặp lại cùng một lệnh shell & chuẩn hóa payload (Redundant Parsing) `[EV-A2-04]`

Trong **một lần gọi** `PreToolUse(run_command)` trên lệnh bình thường (`echo hi`, có `active_request`), `tdq-dispatch` thực hiện:
1. **`normalize_tool_call()` chạy 2 lần** (`pre_tool_use.rs:1661` rồi `pre_tool_use.rs:1433` → `protocol.rs:529` bên trong `payload.get_command()`). Tương tự ở `PostToolUse`: **`normalize_tool_call()` chạy 3 lần** (`post_tool_use.rs:154` → `:71` → `:72`)!
2. **`strip_powershell_herestrings(&cmd)` chạy tới 9–10 lần** trên đúng một chuỗi `cmd`: `is_shell_mutator` (nếu subagent, `:1437`), `mutates_tdq_state` (`:1446` → `command_parser.rs:1032`), `check_git_command_gate` (`:1454` → `:418`), `inspect_command_safety` (`:1457` → gọi lại `inspect_git_policy` → `:418` **lần nữa**, rồi gọi tiếp `:452`!), `has_banned_ai_branch` (`:1479` → `:1102`), `is_pure_intake_branch_create` (`:1506` → `:538`), `mutates_outside_docs_any` (`:1508` → `:918`), `is_graphify_shell_query` (`:1522` → `:1113`), `is_shell_mutator` (`:1524` → `:890`), `needs_python_command_gate` (`:1527` → `:1122`).
3. **Chạy thừa hoàn toàn `collect_git_policy_violations` lần 2:** `pre_tool_use.rs:1454` gọi `check_git_command_gate` (gọi `collect_git_policy_violations`), ngay sau đó `:1457` gọi `inspect_command_safety` — hàm này ở `command_parser.rs:440` **gọi lại toàn bộ `inspect_git_policy` → `collect_git_policy_violations`**, rồi `pre_tool_use.rs:1471-1473` **vứt bỏ toàn bộ kết quả git** (`=> None`)!
4. **Đảo ngược thứ tự short-circuit đắt → rẻ:**
   - `pre_tool_use.rs:559`: `if read_p0_bool(workspace_root, "breaker_enabled", true) && breaker_open` — đọc `config.json` từ đĩa **trước** khi kiểm biến `bool` trong RAM `breaker_open` (99,9% là `false`)!
   - `pre_tool_use.rs:1506-1507`: `is_pure_intake_branch_create(&cmd) && matches!(effective_phase(&state), "analyze" | "idle")` — parse shell đầy đủ **trước** khi kiểm `phase`!
   - `pre_tool_use.rs:1508-1509`: `mutates_outside_docs_any(&cmd)` chạy **trước** `if let Some(gate) = cong_dang_cho(&state)` — chạy 3 regex + parser shell ngay cả khi đã duyệt đủ spec & plan!

### 3.3. Kiểm kê I/O hệ thống tệp, khóa tệp (`lock.rs`) & JSON lặp `[EV-A2-05]` `[EV-A2-06]` `[EV-A2-07]`

| Hạng mục I/O / Syscall | Vị trí `file:line` | Hành vi lặp trong 1 lần gọi | Chi phí đo được / Tác động |
|---|---|---|---|
| **Đọc `docs/tdq/state.json` tới 4 lần trong 1 `run_command`** | `pre_tool_use.rs:549` (`read_json_object`), `:1492` (`read_tdq_state`), `storage.rs:229` (`fs::read_to_string`), `:235` (`read_tdq_state` lần 2 khi có `"investigate"`) | Đọc cùng tệp 3,6 KB từ đĩa 3–4 lần và parse JSON 3 lần | `+0,41 ms` (cùng 2× `config.json`, cặp `G-F`); dễ khử về **1 lần đọc** bằng struct `InvocationContext`. |
| **Đọc `docs/tdq/config.json` 2–3 lần** | `pre_tool_use.rs:332` (`read_p0_bool` `:559`, `:1112`; `read_p0_mcp_mode` `:1063`), `:487` (`load_budget_caps_rust`), `:623` (`read_p1_zero_downgrade_enabled`) | Đọc lặp 2× trên `run_command`/`MCP`, 3× trên `edit_file` mã nguồn | Tránh được toàn bộ ở `check_p0_runtime_guard` khi đảo `breaker_open && read_p0_bool(...)` và cache 1 lần/invocation. |
| **4× `fs::canonicalize` trên `edit_file`** | `pre_tool_use.rs:119,143,145` gọi từ `is_state_target` (`:288`) rồi gọi lặp tại `:1371` (và `:1335` + `:1337` cho subagent) | Trên Windows mỗi `canonicalize` gọi `CreateFileW` + `GetFinalPathNameByHandleW` | **`+1,25–1,43 ms`** (kịch bản 11/12: `1,60–1,78 ms` so với `0,35 ms` baseline) — chiếm **~78%** thời gian nội bộ `edit_file`! |
| **Parse 3× `EMBEDDED_MCP_POLICY_JSON` trên mỗi MCP call** | `pre_tool_use.rs:774` gọi ở `:868` (`load_mcp_policy_merged`), `:984` (`classify_mcp_tier_rust`), `:1121` (`evaluate_non_lsp_mcp_rust`) | Parse JSON nhúng `1.065 B` 3 lần không có `OnceLock` | `+0,22 ms` (kịch bản 14: `0,57 ms` vs `0,35 ms` baseline). |
| **Parse 8 domain nhúng + quét 2 thư mục đĩa trên mỗi `edit_file` mã nguồn** | `pre_tool_use.rs:691-710` (`domain_requires_code_escalation`) | Parse 8 `EMBEDDED_DOMAIN_PACKS` (`5.575 B`) + `fs::read_dir` + đọc 8 tệp `scripts/defaults/domains/*.json` + `docs/tdq/domains/*.json` mỗi lần sửa code có `domain_id` | 16+ lần `serde_json::from_str` + 2× `read_dir` chỉ để tra 1 `domain_id` (`O(D)` đĩa thay vì tra đúng tệp `<domain_id>.json`). |
| **`reset_stop_streak` khóa + ghi đè đĩa vô điều kiện trên MỌI `PostToolUse`** | `post_tool_use.rs:69` → `storage.rs:844-858` → `lock.rs:32,90` | Trên **mọi** `PostToolUse` đều tạo/mở `stop_streak.json.lock`, `try_lock()`, ghi `.tmp.<pid>.stop_streak.json.dat`, `remove_file`, `rename` — **kể cả khi `count == 0` sẵn hoặc tệp không tồn tại!** | Gây `~0,38 ms` ngay cả khi lỗi ghi (`C: 0,77 ms` vs `A: 0,41 ms`), và trên ổ đĩa ghi thật tạo 5 syscall NTFS + cạnh tranh khóa `stop_streak.json.lock` khi nhiều subagent chạy song song (`lock.rs:42` ngủ 5 ms/vòng poll!). |
| **`get_runtime_dir` gọi `fs::create_dir_all` ở 21 chỗ (cả đọc-chỉ)** | `storage.rs:89-93` (LSP `find_references` = 21 tham chiếu) | Mỗi lần kiểm `sessions.json`, `turn-meta-*.json`, `pending-reminders-*.jsonl`, `checkpoint-*.json` đều gọi `create_dir_all` | Dư syscall stat/mkdir liên tiếp trong cùng 1 tiến trình; chỉ nên gọi `create_dir_all` ở nhánh ghi (`atomic_write_file`/`append_jsonl_record`/`acquire_sidecar_lock` vốn đã tự gọi tại `lock.rs:38,92` và `storage.rs:685`!). |
| **`find_project_ancestor` đi bộ ngược tới `C:\` không dừng sớm** | `main.rs:40-65` | Khi đã tìm thấy `git_root` (dòng 62 ưu tiên `git_root.or(state_root)`), vòng lặp vẫn leo tiếp qua mọi thư mục cha đến gốc ổ đĩa | **`+0,31 ms`** đo được khi `TDQ_PROJECT_DIR` không đặt (kịch bản 24: `0,64 ms` vs 21: `0,33 ms`). Chỉ cần `if git_root.is_some() { break; }` sau dòng 56! |
| **Đọc lại toàn bộ `turns-<sid>.jsonl` nhiều lần & ghi lặp** | `storage.rs:541-594` (`read_turn_rows` gọi từ `count_code_edits_for_sha` `:560`, `already_reminded` `:572`); `pre_tool_use.rs:1288-1320` | `handle_edit_tool` đọc+parse toàn bộ `turns-<sid>.jsonl` tới 3 lần (`:1258`, `:1268`, `:1305`) và ghi 2 bản ghi JSONL riêng lẻ (2 vòng khóa sidecar) tại `:1288` và `:1313` | Tuyến tính theo độ dài phiên (tệp lớn nhất hiện tại trong `.tdq-runtime` là `7.642 B`), cộng 2× lock/flush thay vì gộp 1 lần ghi. |
| **Cơ chế khóa `lock.rs` & tranh chấp đa subagent** | `lock.rs:32-123` (`acquire_sidecar_lock`, `atomic_write_file`) | Dùng OS `File::try_lock()` chuẩn không sinh race xóa anchor, nhưng `poll_interval = 5 ms` (`:42`) và trên Windows `atomic_write_file` gọi `remove_file` + `rename` với backoff `5*(attempt+1) ms` (`:109-118`) | Ổn ở đơn luồng, nhưng khi 4 subagent ghi đồng thời vào `stop_streak.json` (do `PostToolUse`) hoặc `turns-*.jsonl`, mỗi lần đụng khóa tốn tối thiểu 5 ms sleep. |

### 3.4. Đánh giá các handler còn lại (phủ 100% `src/events/`)

- `post_invocation.rs:10-28`: Rất gọn (`0,31–0,34 ms` nội bộ, 1 lần `fs::metadata` rồi trả sớm `{}`), chỉ vướng 1 lần `create_dir_all` thừa qua `pending_reminders_path` → `get_runtime_dir`.
- `pre_invocation.rs:189-239`: Đọc đuôi transcript đã giới hạn tốt ở `TAIL_BYTES = 65_536` (`:18`, dùng `SeekFrom::Start`), nhưng gọi `read_sessions_role` (`:211`, đọc `sessions.json`) rồi trong `subagent_resume_decision` (`:141`) gọi `handle_post_invocation` (đã pop `pending-reminders`) rồi lại kiểm `pending_reminders_path` ở `:176` và gọi `read_sessions_role` **lần 2** ở `:159`!
- `session_start.rs:10-62`: Hiện **không bao giờ chạy trên nhánh hot** vì `main.rs:194` trả thẳng `RouteOutcome::DelegatePython` (code chết/chưa kích hoạt ở binary hiện tại; nếu kích hoạt lưu ý `clean_old_runtime_files` ở `:11` duyệt toàn bộ 441 tệp trong `.tdq-runtime`).
- `stop_streak.rs:62-85`: Gọn ở nhánh terminal/idle, nhưng gọi `detect_subagent_role` (`:68`, đọc `sessions.json` + có thể mở transcript) trước khi kiểm `state.json`.
- `notification.rs:9-20`: Gọn, 1 lần `append_jsonl_record` khi có message.

---

## 4. Phân tích `Cargo.toml`, cấu trúc PE binary & Chiến lược tối ưu crate `[EV-A2-08]` `[EV-A2-09]`

### 4.1. Hiện trạng `Cargo.toml` và phân tích PE binary `tdq-dispatch.exe`

Cấu hình hiện tại tại `hooks/rust/tdq-dispatch/Cargo.toml:8-20`:
- Dependencies: `serde = { version = "1.0", features = ["derive"] }`, `serde_json = "1.0"`, `regex = "1.10"` (resolve thành `1.13.2` kéo theo `regex-automata 0.4.19`, `regex-syntax 0.8.12`, `aho-corasick 1.1.5`, `memchr 2.8.3` tại `Cargo.lock:5-131`), `sha2 = "0.10"`.
- `[profile.release]`: `opt-level = 3`, `lto = "thin"`, `codegen-units = 1`, `panic = "abort"`, `strip = "symbols"`. CI `.github/workflows/build-rust-hooks.yml:55` build bằng `cargo build --locked --release --target ...` không truyền thêm `RUSTFLAGS`.

Phân tích cấu trúc PE thực tế trên đĩa của `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` (`2,135,552` bytes = `2,04 MiB`) `[EV-A2-08]`:

| Section PE | Kích thước raw (bytes) | Tỷ lệ | Nội dung chủ đạo |
|---|---:|---:|---|
| `.text` | `1,512,448` | **70,8%** | Mã máy Rust (`regex-automata` multi-engine DFA/NFA/Teddy + `aho-corasick` + `serde_json` + `std` + logic TDQ) |
| `.rdata` | `579,584` | **27,1%** | Bảng dữ liệu Unicode của `regex-syntax` (chiếm phần lớn) + chuỗi hằng; toàn bộ 10 tệp JSON nhúng (`gate_guidance.json` `15.220 B` + `mcp-policy.default.json` `1.065 B` + 8 domain packs `5.575 B`) chỉ chiếm **`21.860 B` (3,8% `.rdata`, 1,0% tổng binary)**! |
| `.pdata` | `24,064` | 1,1% | Bảng metadata x64 unwind |
| `.reloc` | `16,384` | 0,8% | Bảng relocation |
| `.data` | `2,048` | 0,1% | Dữ liệu tĩnh khả biến |

### 4.2. So sánh các hướng tối ưu kỹ thuật (độ lợi thực tế vs rủi ro)

| Đề xuất tối ưu | Mức giảm độ trễ nội bộ | Mức giảm dung lượng binary | Rủi ro parity | Nhận định |
|---|---:|---:|---|---|
| **1. Byte-prefix guards + 1-pass `ParsedCommand` + bỏ regex thừa ASCII** (`has_ps_herestring_context`, `extract_shell_subcommands`, `is_graphify_shell_query`, `has_ai_trailer`, `has_banned_ai_branch`, `extract_git_grants`, `needs_python_command_gate`) | **`-6,0` đến `-7,0 ms`** trên `run_command` & `UserPromptSubmit`; **`-2,4 ms`** trên `PostToolUse(cmd)` | Nhỏ (`~10–30 KB` nếu vẫn giữ `regex`) | **Rất thấp** (đã có `tests/test_rust_dispatch_parity.py` + unit test Rust đầy đủ) | **Ưu tiên #1 (ROI cao nhất trong Rust):** cắt ~85–90% thời gian nội bộ `run_command` mà không thêm crate mới. |
| **2. `InvocationContext` (đọc `state.json`/`config.json` tối đa 1 lần, bỏ 2× `canonicalize` thừa, bỏ `reset_stop_streak` khi `count==0`, `break` sớm ở `find_project_ancestor`, `OnceLock` cho MCP/domain JSON)** | **`-0,4 ms`** (`run_command`), **`-0,9 ms`** (`edit_file`), **`-0,3 ms`** (`ancestor walk`), tránh tranh chấp khóa `stop_streak` | Không đáng kể | **Rất thấp** | **Ưu tiên #2:** gọn, sạch, giảm I/O + contention khi chạy đa subagent. |
| **3. Thu gọn tính năng `regex` (`default-features = false`, bỏ `unicode-age/bool/gencat/script/segment`) hoặc chuyển `regex-lite`** | Giảm mạnh thời gian biên dịch khi thực sự phải chạy regex (`~3–5×` nhanh hơn với `regex-lite` vì không dựng lazy DFA/Unicode tables) | **Giảm lớn (~0,8–1,1 MB, ~40–50% binary)** `[Inferred]` — cắt phần lớn `.text` DFA và `.rdata` bảng Unicode | **Thấp–Trung bình** (chỉ cần xử lý 5 mẫu tiếng Việt bằng `.to_lowercase()` trước khi khớp, vì `regex-lite` chỉ case-fold ASCII) | **Đáng làm song song mục #1** nếu muốn giảm thêm footprint image/Defender scan trên Windows (~2,04 MB → ~1,0 MB). |
| **4. Gom vào `RegexSet`** | **PHẢN TÁC DỤNG (-)** trong tiến trình CLI one-shot | Tăng nhẹ | Thấp | **KHÔNG khuyến nghị** cho các mẫu rẽ nhánh theo điều kiện: `RegexSet::new` biên dịch **cả bộ** mẫu kể cả mẫu không bao giờ cần cho `"echo hi"`. Chỉ dùng `RegexSet` khi 100% mẫu bắt buộc chạy mọi lúc. |
| **5. Đổi `[profile.release]` (`lto = "fat"`, cân nhắc `opt-level = "s"`)** | `~0,0–0,1 ms` trực tiếp (vì `opt-level=3` + `lto="thin"` + `codegen-units=1` + `strip="symbols"` đã gần tối ưu) | Giảm ~3–10% `.text` (`lto="fat"`) hoặc ~15–25% (`opt-level="s"`) `[Inferred]` | **Bằng 0** | Dễ bật `lto = "fat"` (tăng nhẹ thời gian build CI vài giây); chỉ dùng `opt-level = "s"` sau khi đo lại không làm chậm nhánh nóng. |
| **6. `aho-corasick` (đã có sẵn gián tiếp qua `regex` ở `Cargo.lock:6`)** | Khớp nhiều từ khóa ASCII trong 1 lần duyệt nhưng **vẫn tốn thời gian dựng automaton mỗi tiến trình** nếu dùng `AhoCorasick::new` runtime | ~0 KB nếu giữ `regex` | Thấp | Với lệnh shell ngắn (<200 byte), tách token 1 lần + `match` (`phf`/Rust `match`) nhanh hơn nhiều vì **0 chi phí dựng automaton lúc chạy**. |

---

## 5. Phản biện rủi ro & Tương quan với toàn cục (`QC-I3`) `[EV-A2-10]`

1. **Giới hạn sàn tạo tiến trình Windows (`CreateProcess` floor ≈ `7,2–7,8 ms`):** `[Verified]`
   - Từ Bảng 1, hiệu `W_MED - I_MED` ổn định ở **`7,23–7,87 ms`** trên mọi kịch bản nóng (`01: 7,59 ms`, `02: 7,61 ms`, `05: 7,72 ms`, `21: 7,25 ms`, `23: 7,31 ms`).
   - Do đó, ngay cả khi tối ưu nội bộ Rust `run_command` từ `7,2–8,0 ms` xuống **`0,5 ms`**, wall-clock gọi trực tiếp `tdq-dispatch.exe` cũng sẽ chạm sàn ở **`~8,0–8,5 ms`** (giảm ~43–48% từ `14,9–16,6 ms`, tiết kiệm tuyệt đối `~6,5–7,3 ms/lượt`). Không một tối ưu nội bộ nào có thể kéo 1 tiến trình one-shot trên Windows xuống dưới ~7,5 ms nếu không đổi kiến trúc sang daemon sống dài.
2. **Tương quan với lớp bọc Node.js và `DelegatePython` (Trục 1 / H1):** `[Verified]`
   - Nếu Antigravity vẫn gọi qua `node scripts/tdq_hook_launcher.mjs` (tốn hàng chục ms khởi động Node) hoặc nhánh `run_command` rơi vào `DelegatePython` (`85–101 ms` cho Python thường, và **`2.257 ms`** cho `git status` qua RTK ở kịch bản 07), mức tiết kiệm `6,5 ms` bên trong Rust chỉ chiếm phần nhỏ của độ trễ cuối-đến-cuối.
   - **Ngược lại:** Ngay sau khi gỡ lớp bọc Node (Giỏ 1 của Trục 1) và giảm `DelegatePython`, tối ưu nội bộ Rust biến `run_command` từ `~15–17 ms` thành `~8,0–8,5 ms` (gần gấp đôi tốc độ!) với rủi ro parity gần như bằng 0 — rất xứng đáng xếp **Giỏ 1 (Quick Win)** song hành với gỡ Node launcher, nhưng **không được kỳ vọng thay thế việc gỡ Node launcher hay giải quyết cold-path Python/RTK**.
3. **Rủi ro hồi quy bảo mật khi thêm byte-prefix guard (`QC-I3`):** `[Inferred]`
   - Mọi bộ lọc nhanh (như canh `@'`/`@"` trước `has_ps_herestring_context`, canh `>` trước `RE_RED`, canh `graphify` trước `RE_GR`) phải đảm bảo **không tạo âm tính giả (false negative)** trước các biến thể viết hoa/thường (`GRAPHIFY`, `PowerShell`), chuỗi mã hóa (`-EncodedCommand` — vẫn cần canh `-e`/`-enc` hoặc `pwsh`/`powershell` case-insensitive trước khi bỏ qua `extract_shell_subcommands`), và ký tự thoát. Giải pháp an toàn là chạy toàn bộ bộ unit test bảo mật `command_parser::tests` + `pre_tool_use::tests` + `tests/test_rust_dispatch_parity.py` sau mỗi thay đổi.
