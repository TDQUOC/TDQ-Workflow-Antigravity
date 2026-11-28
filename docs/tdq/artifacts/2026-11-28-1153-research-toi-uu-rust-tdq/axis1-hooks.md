# Trục 1 (T1.1) — Hook Launchers, Dual-Host Wiring & Toàn bộ Nhánh `RouteOutcome::DelegatePython` (Giả thuyết H1)

Ngày đo: 2026-11-28 · Môi trường: Windows x64 (`Python 3.13`, `py -3`, `node` qua fnm, `tdq-dispatch.exe` v0.108.0 = 2.135.552 bytes, `rtk` đã cài tại `~/.local/bin/rtk.EXE`) · Phương pháp: 1 lượt làm nóng (warmup) + 7 lượt đo liên tiếp trong thư mục tạm `tempfile.TemporaryDirectory()` cô lập bằng `TDQ_PROJECT_DIR` (chỉ đọc, không sửa tệp repo), ghi nhận trung vị (`med`), `min`, `max` wall-clock cùng `route=` và `ms=` từ `TDQ_LOG=1`.

> **Tóm tắt dễ hiểu:** Hiện tại binary Rust `tdq-dispatch.exe` xử lý nhánh nóng chỉ mất khoảng 7,4–15,0 ms (nội bộ 0,3–7,7 ms), nhưng mỗi lượt gọi hook trên Antigravity đều bị lớp bọc `node scripts/tdq_hook_launcher.mjs` cộng thêm cố định 61–64 ms (chiếm 81–89% tổng thời gian nhánh nóng). Đồng thời còn 19 điểm trả về `RouteOutcome::DelegatePython` — đáng chú ý nhất là bộ lọc RTK mặc định trong `needs_python_command_gate` đẩy hầu hết lệnh thực tế (`git`, `py`, `pytest`, `cargo`, `npm`, `ls`) vào chuỗi 3 tiến trình `Node -> Rust -> Python`, làm `git status` chậm gấp 13,2 lần (198,8 ms so với 15,0 ms khi gọi thẳng Rust hot). Bên phía Claude Code (`hooks/hooks.json`), toàn bộ 17 mục hook vẫn chạy 100% Python qua chuỗi shell `||`, khiến một lệnh `Bash` hoặc `mcp__lsp__*` kích hoạt tới 3 tiến trình Python (276–374 ms cộng dồn). **Phán quyết H1: `Verified`** (kèm ngoại lệ rõ cho các nhánh lạnh tần suất thấp nên giữ lại ở Python).

---

## 1. Bảng phân rã độ trễ thực đo qua mọi tầng (Windows x64, n=7 sau 1 warmup)

### 1.1. Tầng Google Antigravity (`Node launcher -> Rust` vs `Rust trực tiếp` vs `Python dispatch.py`)

| Kịch bản & sự kiện | Đường thực thi | Wall med (ms) | Wall min–max (ms) | `rust_ms` med | `py_ms` med | `route=` | Chênh lệch / Phí tầng |
|---|---|---:|---:|---:|---:|---|---|
| `PreToolUse` hot `read_file` (có `StartLine`/`EndLine`) | `node tdq_hook_launcher.mjs` | 69,00 | 67,35–70,52 | 0,33 | — | `hot` | **+61,65 ms** phí Node (89,3% wall, chậm 9,39x) |
| `PreToolUse` hot `read_file` (có `StartLine`/`EndLine`) | `tdq-dispatch.exe` trực tiếp | 7,35 | 6,41–7,91 | 0,34 | — | `hot` | Chuẩn đáy Rust (~7,0 ms `CreateProcess` + 0,34 ms nội bộ) |
| `PreToolUse` hot `run_command` (`echo hello`) | `node tdq_hook_launcher.mjs` | 77,02 | 74,32–80,55 | 7,13 | — | `hot` | **+62,16 ms** phí Node (80,7% wall, chậm 5,18x) |
| `PreToolUse` hot `run_command` (`echo hello`) | `tdq-dispatch.exe` trực tiếp | 14,86 | 14,12–15,44 | 7,18 | — | `hot` | Nội bộ Rust ~7,2 ms (phân tích ở Trục 2) |
| `PreToolUse` hot `run_command` (`git status`, `TDQ_RTK=0`) | `tdq-dispatch.exe` trực tiếp | 15,03 | 14,20–15,67 | 7,66 | — | `hot` | Nhanh hơn nhánh mặc định `RTK=1` qua Node tới **13,2x** |
| `PreToolUse` cold `read_file` (>2 KB nguyên tệp) | `node tdq_hook_launcher.mjs` | 152,33 | 146,48–154,59 | 83,53 | 1,50 | `cold` | **+80,32 ms** so với Python thẳng (2,12x chậm hơn Python) |
| `PreToolUse` cold `read_file` (>2 KB nguyên tệp) | `tdq-dispatch.exe` trực tiếp | 95,84 | 92,71–97,88 | 89,45 | 7,20 | `cold` | **+23,83 ms** phí double-spawn Rust → Python |
| `PreToolUse` cold `read_file` (>2 KB nguyên tệp) | `python.exe dispatch.py` thẳng | 72,01 | 71,18–73,26 | — | 1,50 | — | Phí khởi động `python.exe` + import ~70,5 ms |
| `PreToolUse` cold `run_command` (`git status`, RTK mặc định) | `node tdq_hook_launcher.mjs` | 198,77 | 194,55–201,63 | 130,87 | 38,90 | `cold` | **+88,03 ms** so với Python thẳng; **+183,74 ms** so với Rust hot |
| `PreToolUse` cold `run_command` (`git status`, RTK mặc định) | `tdq-dispatch.exe` trực tiếp | 138,83 | 135,14–143,29 | 131,52 | 38,90 | `cold` | **+28,09 ms** phí double-spawn Rust → Python |
| `PreToolUse` cold `run_command` (`git status`, RTK mặc định) | `python.exe dispatch.py` thẳng | 110,74 | 108,53–114,16 | — | 37,50 | — | Riêng `command_gate` + `rtk` probe/rewrite tốn ~37,5 ms |
| `PreToolUse` cold `grep_search` (`Query=RouteOutcome`) | `node tdq_hook_launcher.mjs` | 162,27 | 157,44–174,80 | 91,05 | 7,60 | `cold` | **+65,58 ms** phí Node trên nhánh lạnh |
| `PreToolUse` cold `grep_search` (`Query=RouteOutcome`) | `tdq-dispatch.exe` trực tiếp | 96,69 | 95,19–102,81 | 90,07 | 7,00 | `cold` | 90,1 ms bị nuốt bởi spawn Python chỉ cho 7,0 ms logic `search_gate` |
| `PreInvocation` hot mid-turn flush | `node tdq_hook_launcher.mjs` | 71,42 | 68,39–76,43 | 0,87 | — | `hot` | **+63,64 ms** phí Node (89,1% wall, chậm 9,18x) |
| `PreInvocation` hot mid-turn flush | `tdq-dispatch.exe` trực tiếp | 7,78 | 7,50–8,48 | 0,83 | — | `hot` | Chạy thuần Rust trong <1 ms nội bộ |
| `PreInvocation` cold new-turn | `node tdq_hook_launcher.mjs` | 321,06 | 316,47–326,41 | 253,63 | 169,60 | `cold` | **+63,06 ms** phí Node + **+11,00 ms** double-spawn = **+74,06 ms** |
| `PreInvocation` cold new-turn | `tdq-dispatch.exe` trực tiếp | 258,00 | 257,30–305,33 | 251,32 | 168,60 | `cold` | Nội bộ `prompt_context.py` tốn ~169 ms (`turn_snapshot` + `tdq_state`) |
| `PreInvocation` cold new-turn | `python.exe dispatch.py` thẳng | 247,00 | 241,06–298,48 | — | 171,60 | — | Độ trễ chính đến từ `py_ms` (~170 ms) + khởi động Python (~75 ms) |
| `PostInvocation` hot (hàng đợi rỗng) | `node tdq_hook_launcher.mjs` | 69,05 | 66,76–70,79 | 0,30 | — | `hot` | **+61,20 ms** phí Node (88,6% wall) |
| `PostInvocation` hot (hàng đợi rỗng) | `tdq-dispatch.exe` trực tiếp | 7,85 | 7,22–9,63 | 0,30 | — | `hot` | Thuần Rust |
| `PostToolUse` hot (`mcp_lsp_find_symbol`) | `node tdq_hook_launcher.mjs` | 70,36 | 69,56–73,02 | 1,12 | — | `hot` | **+61,88 ms** phí Node (87,9% wall) |
| `PostToolUse` hot (`mcp_lsp_find_symbol`) | `tdq-dispatch.exe` trực tiếp | 8,48 | 7,49–8,88 | 1,13 | — | `hot` | Thuần Rust ghi `.tdq-search.jsonl` + `turns-<sid>.jsonl` |
| `PostToolUse` cold (`invoke_subagent`) | `node tdq_hook_launcher.mjs` | 175,33 | 167,35–187,03 | 105,04 | 14,10 | `cold` | **+69,23 ms** phí Node; Rust đã ghi role nhưng vẫn gọi Python |
| `PostToolUse` cold (`invoke_subagent`) | `tdq-dispatch.exe` trực tiếp | 106,10 | 104,88–109,05 | 99,33 | 13,90 | `cold` | Tốn 99 ms chỉ để chạy `subagent_stop._handle_spawn_event` (10 dòng) |
| `Stop` hot (idle / không có request) | `node tdq_hook_launcher.mjs` | 69,12 | 67,31–71,61 | 0,60 | — | `hot` | **+61,59 ms** phí Node (89,1% wall) |
| `Stop` hot (idle / không có request) | `tdq-dispatch.exe` trực tiếp | 7,53 | 7,27–8,20 | 0,53 | — | `hot` | Thuần Rust |
| `Stop` cold (active request `phase=analyze`) | `node tdq_hook_launcher.mjs` | 155,94 | 153,46–189,40 | 86,34 | 1,70 | `cold` | **+61,00 ms** phí Node + **+20,42 ms** double-spawn = **+81,42 ms** |
| `Stop` cold (active request `phase=analyze`) | `tdq-dispatch.exe` trực tiếp | 94,94 | 90,14–113,20 | 87,67 | 1,60 | `cold` | **+20,42 ms** phí double-spawn Rust → Python |
| `Stop` cold (active request `phase=analyze`) | `python.exe dispatch.py` thẳng | 74,52 | 72,76–76,98 | — | 1,60 | — | Logic `stop_gate.py` chỉ mất 1,60 ms khi không cần `git status` |
| `Stop` cold (subagent `tdq-explorer`) | `node tdq_hook_launcher.mjs` | 166,45 | 161,75–169,67 | 98,49 | 14,10 | `cold` | **+60,22 ms** phí Node |
| `Stop` cold (subagent `tdq-explorer`) | `tdq-dispatch.exe` trực tiếp | 106,23 | 103,12–113,87 | 99,65 | 13,90 | `cold` | Đẩy sang `stop_gate.py` → `subagent_stop.py` |
| `SessionStart` cold (luôn `DelegatePython`) | `node tdq_hook_launcher.mjs` | 257,01 | 251,03–257,77 | 187,61 | 94,90 | `cold` | **+62,16 ms** phí Node + **+16,51 ms** double-spawn = **+78,67 ms** |
| `SessionStart` cold (luôn `DelegatePython`) | `tdq-dispatch.exe` trực tiếp | 194,85 | 189,05–203,56 | 188,15 | 94,30 | `cold` | Nội bộ `session_start.py` tốn ~94,5 ms |
| `SessionStart` cold | `python.exe dispatch.py` thẳng | 178,34 | 176,25–180,66 | — | 94,90 | — | Chạy 1 lần duy nhất mỗi phiên |

### 1.2. Tầng Claude Code (`hooks/hooks.json` — 100% Python, 17 lệnh trên 8 sự kiện)

| Lệnh hook Claude Code (`hooks/hooks.json`) | Cách gọi đo | Wall med (ms) | Wall min–max (ms) | Ghi chú cấu trúc |
|---|---|---:|---:|---|
| `hooks/scripts/edit_gate.py` (`Edit`) | `py -3 -X utf8` | 92,55 | 90,54–116,02 | 1 tiến trình Python / `Edit\|Write\|MultiEdit\|NotebookEdit` |
| `hooks/scripts/bash_gate.py` (`Bash git status`) | `py -3 -X utf8` | 113,41 | 111,05–115,58 | Chạy CÙNG LÚC với `search_gate.py` trên mỗi `Bash\|PowerShell` |
| `hooks/scripts/search_gate.py` (`Bash git status`) | `py -3 -X utf8` | 89,77 | 87,10–102,49 | Khớp trùng matcher `Bash\|Grep\|PowerShell` |
| `hooks/scripts/read_gate.py` (`Read` có `offset/limit`) | `py -3 -X utf8` | 92,90 | 88,83–114,28 | Chạy mọi lượt `Read` (kể cả tệp nhỏ / có range) |
| `hooks/scripts/lsp_gate.py` (`mcp__lsp__find_symbol`) | `py -3 -X utf8` | 89,75 | 88,43–94,23 | Chạy CÙNG LÚC với `search_observe.py` trên mỗi `mcp__lsp__*` |
| `hooks/scripts/search_observe.py` (`PostToolUse Bash`) | `py -3 -X utf8` | 93,16 | 90,04–103,07 | Chạy ở `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure` |
| `hooks/scripts/stop_gate.py` (`Stop`) | `py -3 -X utf8` | 93,62 | 90,57–97,14 | Chạy mỗi lượt `Stop` |
| **Chuỗi shell thực trong `hooks/hooks.json` (`edit_gate.py`)** | `cmd /c "python3 ... \|\| py -3 ... \|\| python ..."` | **121,13** | 110,86–141,05 | **+28,58 ms** so với `py -3` do `cmd.exe` → `python3.CMD` (`@py -3 %*`) → `py.exe` → `python.exe` |
| **Chuỗi shell thực trong `hooks/hooks.json` (`bash_gate.py`)** | `cmd /c "python3 ... \|\| py -3 ... \|\| python ..."` | **135,06** | 132,85–139,09 | **+21,65 ms** phí shell + `python3.CMD` shim |

**Hệ số nhân tiến trình trong `hooks/hooks.json` (164 dòng, 17 lệnh trên 8 sự kiện):**
- `SessionStart` (`hooks/hooks.json:9`): 1 Python (`session_start.py`).
- `SubagentStart` (`hooks/hooks.json:19`): 1 Python (`subagent_start.py`).
- `UserPromptSubmit` (`hooks/hooks.json:29,33`): **2 Python** (`prompt_context.py` + `search_observe.py`).
- `PreToolUse` (`hooks/hooks.json:38-111`, 8 matcher):
  - `Edit|Write|MultiEdit|NotebookEdit` (`:44`): 1 Python (`edit_gate.py`).
  - `Read` (`:53`): 1 Python (`read_gate.py`).
  - `Bash|PowerShell` (`:62` + `:71`) + `PostToolUse` (`:118`): **3 tiến trình Python cho mỗi lệnh shell** (`bash_gate.py` + `search_gate.py` + `search_observe.py` = **296,34 ms** cộng dồn bằng `py -3`, hoặc **~374 ms** qua chuỗi shell `||`).
  - `mcp__lsp__*` (`:80` + `:89`) + `PostToolUse`/`PostToolUseFailure` (`:118` / `:138`): **3 tiến trình Python cho mỗi lượt gọi LSP** (`lsp_gate.py` + `search_observe.py` + `search_observe.py` = **276,07 ms** cộng dồn bằng `py -3`).
  - `AskUserQuestion` (`:98`): 1 Python (`ask_gate.py`).
  - `Task|Agent|invoke_subagent|swarm|define_subagent` (`:107` + `:127` + `:148`): **3 tiến trình Python** (`subagent_stop.py` ở `PreToolUse`, `PostToolUse`, `SubagentStop`).
- `Stop` (`hooks/hooks.json:158`): 1 Python (`stop_gate.py`).

---

## 2. Kiểm kê đầy đủ 100% các điểm trả về `RouteOutcome::DelegatePython` trong `tdq-dispatch`

Xác minh qua Rust LSP `find_references` trên `hooks/rust/tdq-dispatch/src/lib.rs:15` (`symbols=33`): gồm 1 khai báo enum (`src/lib.rs:15`), 1 nhánh match điều phối (`src/main.rs:264`), 12 tham chiếu trong unit test, và chính xác **19 điểm trả về `RouteOutcome::DelegatePython` trong mã sản phẩm** sau đây:

| # | Vị trí `file:line` | Sự kiện & Điều kiện kích hoạt | Script Python đích (qua `dispatch.py`) | Tần suất / request | Độ khó chuyển sang Rust | Rủi ro parity | Ưu tiên khuyến nghị |
|---|---|---|---|---|---|---|---|
| 1 | `hooks/rust/tdq-dispatch/src/main.rs:194` | `SessionStart` — **luôn đẩy sang Python** (lưu ý: `src/events/session_start.rs:10-62` tồn tại trong crate nhưng hoàn toàn chưa được nối vào `route_event`) | `session_start.py` (466 dòng; kéo `tdq_setup`, `tdq_devtool_mcp`, `rtk_integration`, `caveman_config`, `luat_gon`, `tdq_setup_state`) | Rất thấp (1 lần/phiên) | Hard | Rất cao (nhiều probe môi trường & tự khởi tạo nền) | **Giữ Python** (xóa hoặc hợp nhất code thừa `session_start.rs`) |
| 2 | `hooks/rust/tdq-dispatch/src/main.rs:199` | `SubagentStop` — **luôn đẩy sang Python** | `subagent_stop.py --event SubagentStop` (241 dòng; `tdq_team.parse_handoff_from_text`, `validate_handoff_payload`, `blackboard_record`, `git status` worktree) | Thấp (2–8 lần/request team) | Hard | Cao (gắn chặt với schema handoff/blackboard của `tdq_team.py`) | **Giữ Python** |
| 3 | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:216` | `PreInvocation`: `setup_pending == true` (`setup-pending.flag` tồn tại) | `prompt_context.py` (`_evaluate_setup_setup_line` → `tdq_setup_state`) | Rất thấp (chỉ khi đang cài đặt dở) | Hard | Trung bình | **Giữ Python** |
| 4 | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:219` | `PreInvocation`: chưa có tệp `turn-meta-<sid>.json` (lượt đầu tiên của phiên) | `prompt_context.py` (826 dòng bản AGY) + `search_observe.py` | Thấp (1 lần/phiên) | Hard | Cao (duyệt NLP tiếng Việt/Anh, `turn_snapshot` gọi `git`, `render_next`) | **Giữ Python** |
| 5 | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:222` | `PreInvocation`: `meta.turn_closed \|\| state_newer_than_meta` (lượt mới sau `Stop` hoặc sau mỗi lệnh `tdq_state.py`) | `prompt_context.py` + `search_observe.py` | Trung bình (1 lần/turn + mỗi lần đổi `state.json`, ~5–15 lần/request) | Hard (nếu port hết) / Medium (chỉ tách nhánh `state_newer` khi cùng turn) | Cao (chỉ riêng nhánh `state_newer` ở giữa turn có thể giảm bớt delegate nếu tách logic) | **Giữ Python** (cân nhắc P2 tối ưu nhánh `state_newer`) |
| 6 | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:232` | `PreInvocation`: `sig != meta.last_user_sig \|\| (sig.is_empty() && !turns_exists)` (người dùng gửi tin nhắn mới) | `prompt_context.py` + `search_observe.py` | Trung bình (1 lần/user turn) | Hard | Cao (`looks_like_approval`, `mode_from_answer`, `turn_snapshot`) | **Giữ Python** |
| 7 | `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:236` | `PreInvocation`: `source` là `"compact"` hoặc `"resume"` cho main agent | `prompt_context.py` (`_agy_phase_anchor`, `setup` check, `render_next`) | Rất thấp (0–2 lần/phiên) | Medium | Trung bình | **Giữ Python** |
| 8 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1372` | `PreToolUse` (`edit_file`/`write_file`...): `resolve_rel_in_project` là `None` (tệp nằm ngoài workspace) | `edit_gate.py` (413/428 dòng; chỉ `observe` + nhắc `TDQ:APPROVE` không chặn) | Rất thấp (0–2 lần/request) | Easy (~15 dòng Rust: chỉ `observe` + `queue_remind_once`) | Thấp | **P2 (Giỏ 3)** |
| 9 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1406` | `PreToolUse` (`edit_file`...): `role_opt.is_some() \|\| state.implement_mode == Some("subagent")` (mọi lượt sửa tệp khi đang ở chế độ `subagent` hoặc do writer subagent gọi) | `edit_gate.py` (`tdq_team.canh_bao_lach_luat`, `ngoai_vung_khai` đọc `docs/tdq/team/<slug>.json`) | Cao khi chạy team mode (10–40 lần/request subagent) | Medium (~150–200 dòng đọc JSON team map + kiểm glob `vung_file`, nhưng `da-giao-thieu-nhanh` cần check ref git) | Trung bình (dễ lệch nếu schema `docs/tdq/team/*.json` thay đổi) | **P1 (Giỏ 2)** — nhanh nhất là bypass `in_docs` cho leader trước khi delegate! |
| 10 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1504` | `PreToolUse` (`run_command`): `role_opt.is_some() && phase not in (implement, qc) && mutates_outside_docs(&cmd)` | `command_gate.py` → `bash_gate.py:1068-1075` (trả block `[TDQ:TEAM]` cố định!) | Rất thấp (ca vi phạm hiếm) | **Easy** (~10 dòng: gọi thẳng `deny_with_block(..., "TEAM", ...)` trong Rust!) | Rất thấp (logic chặn đã có sẵn ở ngay dòng 1500–1503!) | **P0 (Giỏ 1)** |
| 11 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1528` | `PreToolUse` (`run_command`): `needs_python_command_gate(&cmd)` (`command_parser.rs:1119-1147`) — **BẪY LỚN NHẤT**: khi RTK bật mặc định (`TDQ_RTK != "0"`), regex `:1140` khớp **mọi lệnh bắt đầu bằng `rtk\|git\|pytest\|py\|python3?\|cargo\|npm\|pnpm\|npx\|go\|ls\|dir\|find\|fd\|vitest\|jest\|eslint\|ruff`**; thêm nhóm `grep\|rg\|graphify\|tdq_state.py\|cat\|git log/diff/show` | `command_gate.py` (115 dòng) → `search_gate.py` + `bash_gate.py` + `rtk_integration.rewrite_command` | **Rất cao** (80–95% mọi lệnh `run_command` thực tế; 15–50+ lần/request) | **Medium** (tách 2 tầng: (a) đưa RTK `rewrite_command` + `STATE_CLI` observe + `TDQ:OUTPUT` dump remind sang Rust xử lý ngay `git`/`py`/`pytest`/`cargo`/`ls`; (b) chỉ đẩy sang Python khi thực sự là search command `grep`/`rg`/`findstr`) | Thấp–Trung bình (chỉ cần đọc cache `probe_rtk` & gọi `rtk rewrite` trực tiếp từ Rust không qua Python) | **P0 (Giỏ 1 — ROI cao nhất sau bỏ Node launcher)** |
| 12 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1552` | `PreToolUse` (`read_file`/`view_file`/`Read`): không có `StartLine`/`EndLine`/`offset`/`limit`/`ByteOffset` VÀ tệp > 2.048 bytes (hoặc không `stat` được) | `read_gate.py` (275 dòng; đọc/ghi `.tdq-read.jsonl` kiểm tra đọc lặp nguyên tệp + gợi ý CCR > 32 KB) | **Cao** (10–30 lần/request khi đọc tệp spec/config/source nguyên vẹn) | **Easy** (~120 dòng Rust dùng lại `lock` + `storage`; đồng thời bịt lỗ hổng parity là hiện nhánh hot `has_range` tại `:1538` đang bỏ qua kiểm tra overlap >= 70% của `read_gate.py:166-179`) | Rất thấp (thuần `fs::metadata` + JSONL đơn giản, không phụ thuộc `tdq_state`) | **P0 (Giỏ 1)** |
| 13 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1590` | `PreToolUse` MCP: `op == "blast_radius"` | `lsp_gate.py:87-126` (`phan_xu_blast_radius`: kiểm `changed_files` 1–3 tệp, `scope=="exported"`, `!include_transitive`, circuit breaker từ `.tdq-search.jsonl`) | Thấp (1–3 lần/request) | **Easy** (~50 dòng Rust) | Rất thấp (4 điều kiện thuần JSON + đọc `.tdq-search.jsonl`) | **P0 (Giỏ 1)** |
| 14 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1621` | `PreToolUse` MCP: `op == "start_lsp"` thiếu `language_id` và `detect_unique_language_o1` không tìm được duy nhất 1 ngôn ngữ (ví dụ repo đa ngôn ngữ Python+Rust) | `lsp_gate.py:53-85` (đọc `docs/tdq/.tdq-lsp-module.json`, trả deny kèm danh sách module hợp lệ) | Thấp (0–2 lần/phiên) | **Easy** (~45 dòng đọc `.tdq-lsp-module.json`, lưu ý nhánh có sẵn `language_id` ở `:1623` hiện cũng chưa kiểm tra khớp bảng `.tdq-lsp-module.json` như Python!) | Thấp (sửa luôn chênh lệch parity khi `start_lsp` truyền sai cặp `(root, lang)`) | **P0 (Giỏ 1)** |
| 15 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1699` | `PreToolUse`: `grep_search \| search_directory \| Grep \| find_by_name` — **luôn đẩy sang Python** | `search_gate.py` (289 dòng) + `scripts/search_rules.py` (1.423 dòng) | **Cao** (5–25 lần/request) | **Medium–Hard** (toàn bộ `search_rules.py` dài 1.423 dòng; nhưng có thể làm **fast-path Medium** ~120 dòng cho trường hợp rõ ràng: đã gọi concept layer trong cửa sổ `CUA_SO=10` hoặc phase `analyze`/`quick_analyze` miễn chặn, chỉ delegate khi cần phân tích biểu thức phức tạp/từ khóa mơ hồ) | Trung bình–Cao nếu port toàn bộ; Thấp nếu chỉ làm fast-path đọc `.tdq-search.jsonl` | **P1 (Giỏ 2)** |
| 16 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1713` | `PreToolUse`: `invoke_subagent \| swarm \| define_subagent \| Task \| Agent` — **luôn đẩy sang Python** | `plugins/tdq-workflow-agy/hooks/scripts/subagent_dispatch_gate.py` (chỉ 107 dòng!) | Trung bình (2–10 lần/request team) | **Easy** (~80 dòng Rust: ghi `sessions.json` + `observe`, chặn `swarm add` khi `implement_mode != subagent`, overwrite `Workspace=inherit`, nhắc thiếu 5 trường `REQUIRED_IMPL_FIELDS`) | Rất thấp (logic gọn 107 dòng, tự trị) | **P0 (Giỏ 1)** |
| 17 | `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs:165` | `PostToolUse`: `invoke_subagent \| swarm \| define_subagent \| Task \| Agent` — Rust ĐÃ ghi `register_sessions_role` ở `:163` nhưng **vẫn luôn đẩy sang Python** | `subagent_stop.py --event PostToolUse` → `_handle_spawn_event` (`subagent_stop.py:124-134`, chỉ 10 dòng!) | Trung bình (2–10 lần/request team) | **Easy** (~20 dòng Rust: trích thêm `task_id` regex `T\d+...\.\d+`, `model`, `effort` rồi ghi `sessions.json`, bỏ hẳn `DelegatePython`!) | Rất thấp (đo thực tế tiết kiệm ngay ~98 ms mỗi lần spawn subagent!) | **P0 (Giỏ 1 — quả chín dễ hái nhất)** |
| 18 | `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:71` | `Stop`: subagent dừng (`detect_subagent_role.is_some()` hoặc nằm trong `.tdq-worktrees`) | `stop_gate.py:262-271` → `subagent_stop.py::handle_subagent_stop` | Thấp (2–8 lần/request team) | Hard (handoff parsing + `tdq_team` blackboard + `git status` worktree) | Cao | **Giữ Python** |
| 19 | `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:84` | `Stop`: bất kỳ lượt dừng nào của leader khi `active_request` khác rỗng và `phase != "idle"` — **luôn đẩy sang Python** (dù `evaluate_open_plan_stop()` ở `:30-59` đã viết sẵn bằng Rust nhưng không được gọi!) | `stop_gate.py` (391/441 dòng: kiểm `TDQ:LOG`, `TDQ:TICK`, `TDQ:UNFINISHED`, `TDQ:DOD`, `EFFECTS`, và so `git status --porcelain` với `turn_start` snapshot) | Trung bình–Cao (1 lần cuối mỗi turn trong toàn bộ request) | **Medium** (~180 dòng Rust: tận dụng sẵn `evaluate_open_plan_stop`, đọc `turns-<sid>.jsonl` + `sha256` workinglog + `plan_tick_state` + chỉ gọi 1 lệnh `git status --porcelain` trực tiếp từ Rust khi `edited` rỗng và có `snap.repo_sha`) | Trung bình (cần đối xứng chính xác danh sách `BOOKKEEPING_PATHS` và logic `stop_hook_active`) | **P1 (Giỏ 2)** |

**Ghi chú phụ về mã cũ (`hooks/scripts/agy_pretooluse_gate.py` 428 dòng & `agy_stop_gate.py` 219 dòng):**
Hai script này chỉ được dùng bởi nhánh đóng gói cũ `scripts/build_portable.py:249-257` (`--sinh-agy` cho `agy 1.1.11`), KHÔNG còn được gọi bởi `plugins/tdq-workflow-agy/hooks.json` hay `tdq-dispatch`. Không cần chuyển sang Rust; chỉ lưu ý để tránh nhầm với `dispatch.py` khi đánh giá bề mặt bảo trì.

---

## 3. Phân tích loại bỏ `node scripts/tdq_hook_launcher.mjs` và nối Claude Code `hooks/hooks.json` vào `tdq-dispatch`

### 3.1. Vì sao `node scripts/tdq_hook_launcher.mjs` tồn tại — và cách gỡ bỏ sạch hoàn toàn tại thời điểm cài đặt/setup

1. **Lý do ra đời (Verified từ lịch sử git & mã nguồn):**
   - Trước commit `49ab7f21` (2026-11-22), `plugins/tdq-workflow-agy/hooks.json` gọi thẳng `bin\tdq-dispatch.exe --event <Event>`.
   - Khi phát hành nhánh `release/antigravity` đa nền tảng (`scripts/build_portable.py:738-758, 827-848`), Antigravity chỉ đọc một tệp `hooks.json` tĩnh chung cho cả 4 nền tảng (`win32:x64`, `darwin:arm64`, `darwin:x64`, `linux:x64`) mà không có cú pháp rẽ nhánh theo OS trong JSON.
   - Do đó `tools/patches/agy_manifests.py:54-60` và `tools/patches/agy_launchers.py:8-136` bọc cả 12 lệnh hook bằng `node scripts/tdq_hook_launcher.mjs --event <Event>` để tự chọn đúng tệp trong `bin/` và rơi về `dispatch.py` khi binary lỗi.
2. **Điểm bất hợp lý hiện tại:**
   - Ngay cả khi người dùng chạy trình cài đặt máy cục bộ `install.py` (`install.py:68-115`) hoặc `tools/install_agy_plugin.py` (`:122-145`) — vốn **đã biết chính xác OS/kiến trúc**, đã copy `tdq-dispatch-<os>-<arch>` thành `bin/tdq-dispatch` kèm `chmod 0755` trên POSIX và kiểm tra `bin/tdq-dispatch.exe` trên Windows — cả hai bộ cài đặt vẫn chủ động **giữ nguyên** `node scripts/tdq_hook_launcher.mjs --event` (`install.py:103-104`, `tools/install_agy_plugin.py:137-140`).
   - Hậu quả đo thực tế: **100% lượt gọi hook trên Antigravity đều phải trả thuế cố định 61–64 ms cho tiến trình Node.js V8 khởi động chỉ để gọi `spawnSync` sang `tdq-dispatch.exe`** (biến nhánh hot 7,35 ms thành 69,00 ms — chậm hơn 9,4 lần).
3. **Phương án gỡ bỏ sạch không phá vỡ `release/antigravity`:**
   - **Bước 1 (Giữ bản phân phối portable an toàn):** Trong git (`plugins/tdq-workflow-agy/hooks.json` và nhánh `release/antigravity`), vẫn giữ `node scripts/tdq_hook_launcher.mjs --event <Event>` làm mặc định zero-config khi cài thô qua `agy plugin install`.
   - **Bước 2 (Chuyên biệt hóa tại chỗ lúc cài đặt / setup):** Trong `install.py:_adjust_hooks_for_platform`, `tools/install_agy_plugin.py:_ensure_binary_executable_and_hooks`, và `scripts/tdq_setup.py`, sau khi chạy smoke-test thực sự binary bản địa (truyền `{}` qua stdin với `--event PostInvocation`, kiểm exit code = 0 và stdout = `{}`), tự động viết lại bản `hooks.json` đã cài tại `~/.gemini/config/plugins/tdq-workflow-agy/hooks.json` sang gọi trực tiếp:
     - Windows: `bin\tdq-dispatch.exe --event <Event>`
     - macOS/Linux: `./bin/tdq-dispatch --event <Event>` (đã `chmod 0755`)
     - Nếu smoke-test thất bại: giữ nguyên `node scripts/tdq_hook_launcher.mjs` (hoặc rơi về `dispatch.py` nếu thiếu Node).
   - **Bước 3 (Tối ưu phụ ngay trong `main.rs:177-186`):** Trên Windows, `execute_python_fallback` hiện thử `Command::new("python")` trước rồi mới rơi về `py -3`. Trên máy có WindowsApps `python.exe` stub, nhánh cold sẽ tốn thêm 1 lần spawn thất bại trước khi gọi `py -3`; cần lọc bỏ đường dẫn chứa `windowsapps` (tương tự `isWindowsAppsStub` trong `tdq_hook_launcher.mjs:28-30`) hoặc ưu tiên `py -3` / đường dẫn `python.exe` thật đã xác định.
   - **Lợi ích đo được ngay lập tức:** Tiết kiệm **61–64 ms trên MỌI hook call của Antigravity** (0 dòng Rust mới cần viết, rủi ro parity = 0).

### 3.2. Nối Claude Code `hooks/hooks.json` vào `tdq-dispatch`

1. **Hiện trạng & tổn thất thực đo:**
   - `hooks/hooks.json` (164 dòng) khai báo **17 lệnh Python độc lập trên 8 sự kiện**, tất cả đều đi qua chuỗi fallback shell `python3 "${CLAUDE_PLUGIN_ROOT}/..." || py -3 "..." || python "..."`.
   - Trên Windows hiện tại, `python3` trỏ tới `C:/Users/admin/.gemini/antigravity/bin/python3.CMD` (`@py -3 %*`), làm mỗi hook đơn lẻ tốn **121–135 ms** thay vì 72 ms của `python.exe` trực tiếp; còn mỗi lệnh `Bash` hoặc `mcp__lsp__*` kích hoạt đồng thời **3 tiến trình Python** (tổng 276–374 ms CPU/lượt gọi công cụ).
2. **3 rào cản kỹ thuật cần tháo gỡ khi nối Claude Code sang `tdq-dispatch` (đã xác minh trong mã nguồn):**
   - **Rào cản 1 — Hợp đồng JSON đầu ra khác nhau:** `hooks/rust/tdq-dispatch/src/protocol.rs:56-190` hiện chỉ xuất JSON chuẩn Antigravity 2.0 (`{"decision":"allow|deny|continue"}`, `injectSteps`, `overwrite`). Trong khi đó, Claude Code (`hooks/scripts/_common.py:686-692, 767-774, 818-821`) đòi hỏi:
     - `PreToolUse` remind/deny: `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow|deny","permissionDecisionReason":...,"additionalContext":...}}` (và với `AskUserQuestion` phải bỏ `permissionDecision`, xem `ask_gate.py:60-66`).
     - `SessionStart` / `UserPromptSubmit` / `SubagentStart`: văn bản thuần trên stdout (`emit_context` tại `_common.py:608`).
     - `Stop`: `{"decision":"block","reason":...,"stop_hook_active":false}` (`_common.py:818-821`), đồng thời phải giữ nguyên khác biệt hành vi giữa Claude Code (`edit_gate.py` nhắc `TDQ:STATE` ở mức remind cho main agent và chặn cho subagent, `ask_gate.py` chỉ remind thay vì hard-deny `ZERO-POPUP`).
     - Giải pháp sạch: Thêm cờ `--host claude` (hoặc tự nhận diện qua biến môi trường `CLAUDE_PLUGIN_ROOT` + vắng `toolCall`) và một tầng serializer `HookDecision::to_claude_json(event)` trong `protocol.rs`.
   - **Rào cản 2 — Phân phối binary trên nhánh `main`:** `scripts/build_portable.py:69,647-648` hiện loại bỏ cả `plugins/` lẫn `hooks/rust/` khỏi nhánh phát hành `main` (vốn là nguồn Claude Code đọc qua `.claude-plugin/marketplace.json`). Muốn Claude Code dùng binary sẵn có mà không bắt người dùng cài Rust toolchain, cần đặt thư mục `bin/` chung ở root (hoặc `hooks/bin/`) và mở ngoại lệ trong `la_duong_dan_release`, hoặc tải binary theo OS ở bước `tdq_setup.py`.
   - **Rào cản 3 — Gộp đa matcher và fallback an toàn:** Có thể gộp 8 mục `PreToolUse` của `hooks/hooks.json` thành 1–2 lệnh `tdq-dispatch --host claude --event PreToolUse` kèm fallback `|| py -3 ...` / `|| python3 ...` (hoặc chuyên biệt hóa bằng `scripts/build_portable.py --sinh-hook-claude` vốn đã có sẵn ở `build_portable.py:382-416`). Nhờ đó một lệnh `Bash` trên Claude Code giảm từ **3 tiến trình Python (~296–374 ms)** xuống **1 tiến trình Rust (~15 ms)** ở nhánh nóng.

---

## 4. Phán quyết Giả thuyết H1 & Phản biện / Ngoại lệ (`QC-I3`)

- **Phán quyết H1:** **`Verified`** (độ tin cậy: `Verified`).
- **3 trụ cột bằng chứng thực đo xác nhận H1:**
  1. **Lớp bọc Node launcher (`tdq_hook_launcher.mjs`) là nguồn tiêu tốn lớn nhất trên nhánh nóng AGY:** Cộng cố định `+61,0` đến `+64,0 ms` vào mọi lượt hook (`69,00 ms` vs `7,35 ms` trên hot `read_file` — chiếm **89,3%** tổng thời gian).
  2. **19 điểm `RouteOutcome::DelegatePython` tạo hình phạt 3-tiến-trình `Node -> Rust -> Python` nặng hơn gọi thẳng Python `+74` đến `+88 ms`:** Nghiêm trọng nhất là `needs_python_command_gate` (`command_parser.rs:1135-1145`) đẩy gần như toàn bộ lệnh thực tế (`git`, `py`, `pytest`, `cargo`, `npm`, `ls`, `ruff`) vào nhánh lạnh mỗi khi RTK bật mặc định (`git status`: `198,77 ms` qua Node+Rust+Python vs `15,03 ms` Rust hot khi `TDQ_RTK=0` — chậm gấp **13,2x**), tiếp theo là `read_file` > 2 KB không range (`152,33 ms` vs `7,35 ms`), `grep_search` (`162,27 ms`), và `Stop` active (`155,94 ms`).
  3. **Claude Code (`hooks/hooks.json`) chưa đi qua `tdq-dispatch` và bị nhân bản tiến trình:** 17 lệnh Python qua chuỗi shell `||` tốn `121–135 ms`/hook trên Windows và kích hoạt 3 tiến trình Python cho mỗi `Bash` hoặc `mcp__lsp__*` (`276–374 ms` cộng dồn).
- **Phản biện & Ngoại lệ quan trọng (Counter-evidence & Nuances):**
  1. **Không phải mọi `DelegatePython` đều có ROI tốt khi port sang Rust:** Trong 19 điểm delegate, có **8 điểm** (`SessionStart`, `SubagentStop`, 5 nhánh `PreInvocation` new-turn/setup/compact, và subagent `Stop`) chạy rất ít (1 lần/phiên hoặc 1 lần/turn) nhưng kéo theo logic nghiệp vụ phức tạp (`tdq_setup`, phân tích duyệt tiếng Việt/Anh của `prompt_context.py`, `tdq_team` blackboard/worktree). Di chuyển các nhánh này sang Rust sẽ gây rủi ro parity drift cao hơn nhiều so với thời gian tiết kiệm được.
  2. **Độ trễ lớn trên `PreInvocation` cold (`321 ms`) và `SessionStart` (`257 ms`) chủ yếu do logic bên trong Python, không chỉ do spawn:** Đo tách lớp cho thấy riêng `py_ms` đã chiếm `168,6–171,6 ms` ở `PreInvocation` (do `turn_snapshot()` chạy `git status` + đọc state) và `94,3–94,9 ms` ở `SessionStart`. Bỏ Node launcher cắt ngay ~62 ms, nhưng muốn giảm thêm cần tối ưu I/O/subprocess bên trong thay vì chỉ đổi ngôn ngữ lớp vỏ.
  3. **Phát hiện lệch parity đang tồn tại sẵn giữa Rust và Python (tác dụng phụ cần lưu ý khi mở rộng Rust):**
     - `pre_tool_use.rs:1538-1540` cho qua ngay mọi `read_file` có `StartLine`/`EndLine` mà không ghi `.tdq-read.jsonl` và bỏ qua cảnh báo đọc lặp dải >= 70% (`read_gate.py:166-179`).
     - `pre_tool_use.rs:1623` cho qua ngay `start_lsp` có `language_id` mà không kiểm tra bảng `docs/tdq/.tdq-lsp-module.json` như `lsp_gate.py:75-91`.
     - `src/events/session_start.rs:10-62` và `stop_streak.rs:30-59` (`evaluate_open_plan_stop`) là mã Rust đã viết sẵn nhưng hiện chưa được nối vào luồng `route_event` thực tế.
  4. **Lợi ích cao nhất nằm ở đúng 3 đòn bẩy tập trung:** (1) Chuyên biệt hóa `hooks.json` bỏ `node tdq_hook_launcher.mjs` tại install/setup (`-62 ms` mọi hook AGY, không cần sửa Rust); (2) Port nhóm **Giỏ 1** trong `PreToolUse`/`PostToolUse` gồm RTK `command_gate` fast-path + `read_gate` + `PostToolUse` subagent + `subagent_dispatch_gate` + `lsp_gate` + `pre_tool_use.rs:1504` (cắt >80% số lần `DelegatePython` trong phiên thực tế); và (3) Bổ sung `--host claude` + serializer `hookSpecificOutput` để gộp và tăng tốc `hooks/hooks.json` của Claude Code.
