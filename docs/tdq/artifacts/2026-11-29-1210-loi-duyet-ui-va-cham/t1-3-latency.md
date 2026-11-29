# Báo cáo Trục 3 (`T1.3`) — Đo định lượng nguyên nhân xử lý chậm gần đây

Ngày: 2026-11-29 · Request: `2026-11-29-1210-loi-duyet-ui-va-cham` · Shard: `T1.3` (`bench_latency.py`, `--runs 5`, Windows `win32`, Python `3.13.15`)

> **Tóm tắt dễ hiểu:** Có hai nguyên nhân riêng biệt khiến cảm giác gần đây chạy rất lâu. Một nửa đến từ cách đồng hồ ghi nhận cả lúc chờ bạn bấm duyệt hoặc nghỉ qua đêm, khiến nhiều việc hiện vài trăm phút dù máy chỉ chạy mười mấy phút. Nửa còn lại là thời gian máy chạy thật trên các đợt sửa mã và phát hành đã tăng gần gấp đôi vì bộ kiểm thử hơn năm nghìn ca chạy lặp lại nhiều lần, cộng thêm lỗi quét thừa thư mục ở lệnh băm Archify, gọi Graphify trên tệp lớn, bọc proxy Caveman và kiểm tra RTK trên mỗi lệnh shell.

---

## 1. Phân rã lịch sử `timing.jsonl` & `workinglog` — Tách Chờ User vs Thời gian Máy

### 1.1. Đồng hồ `timing.jsonl` thực chất đo gì? `[EV-301]`
- Tại `scripts/tdq_timing.py:118-132` (`cua_so_phase`) và `561-562` (`tong_hop`), `treo_tuong_giay` chỉ là hiệu đồng hồ `closed_at - started_at`, còn thời lượng từng pha là hiệu giữa hai mốc chuyển pha trong `phase_history`.
- Trong **207** bản ghi của `docs/tdq/timing.jsonl` (`140` v1, `67` v2):
  - Chỉ **20/67** bản ghi v2 (từ `<= 2026-11-11-0035` trên Claude Code) có `observed_union_seconds`, và kể cả ở nhóm này, thời gian máy/API quan sát được chỉ chiếm **1.9%–46.0%** wall clock (còn lại **54%–98.1%** là `unattributed`).
  - Toàn bộ **47** bản ghi v2 gần đây trên Antigravity (`2026-11-11` → `2026-11-29`) đều ghi `observed_union_seconds = null (unavailable)` và `model_giay = null`. Thước đo không tách được lúc model/tool chạy với lúc chờ người dùng bấm duyệt.

### 1.2. So sánh giữa các mốc phiên bản & tách `code/release` vs `investigate` `[EV-302]`

| Mốc thời gian / Era | Số request | Wall median (toàn bộ) | `full_code_release` `implement` median | `full_code_release` `qc` median | `full_investigate` `implement` median |
|---|---:|---:|---:|---:|---:|
| Era A: Pre-AGY (`<= 2026-11-11`) | 160 | `102.09m` | `19.63m` (`n=105`) | `4.22m` | `0.00m` (`n=3`) |
| Era B: AGY đầu, hook Python (`11-12..20`) | 14 | `355.56m` | `73.27m` (`n=11`) | `29.18m` | — |
| Era C: `v0.102–0.107` Rust + Plan V2 (`11-21..24`) | 18 | `114.35m` | `44.88m` (`n=11`) | `23.98m` | `15.38m` (`n=5`) |
| Era D: `v0.108–0.110` Paperclip + 5.136 test (`11-25..29`) | 15 | `182.36m` | **`74.60m`** (`n=9`) | `23.03m` | **`13.53m`** (`n=5`) |

- **Kết luận đối chứng 1 (Ảo giác Gate/Idle):** Trong `18` request có pha chờ `> 30` phút ở Era C–D (`t1-3-latency.json` `recent_gate_wait_outliers`), **65%–88%** tổng wall clock nằm ở các cổng chờ duyệt hoặc nghỉ qua đêm:
  - `2026-11-26-0210-p1-domain-packs-bm25`: wall **`1,276.7m`** (`21.3h`) — `report` chờ commit **`1,122.5m`** (`18.7h`, `87.9%`) so với `implement` `84.3m`, `qc` `38.1m` (`docs/workinglog/2026-11-26.md:27-29`).
  - `2026-11-24-2359-research-paperclip-features-apps`: wall **`880.2m`** — `mode` `601.1m` + `report` `216.3m` (`92.9%` chờ gate), `implement` chỉ `14.1m`.
  - `2026-11-27-0157-nang-version-release-commit-push`: wall **`637.1m`** — `spec` chờ duyệt **`493.6m`** (`8.2h`, `77.5%`), `implement` `123.1m` (`docs/workinglog/2026-11-27.md:37-41`).
  - `2026-11-29-0105-sua-hook-duyet-ui`: wall **`557.3m`** — `report` chờ commit từ `04:14` tới `10:25` mất **`374.9m`** (`67.3%`), `implement` `71.3m`, `qc` `58.9m` (`docs/workinglog/2026-11-29.md:71-77`).
- **Kết luận đối chứng 2 (Chậm thật chỉ xảy ra ở `code/release`):** Các request `investigate/docs` không chạy `tron-bo` giữ nguyên tốc độ (`15.38m` → `13.53m`). Ngược lại, `full_code_release` có thời gian `implement` thực tế tăng **+66%** từ Era C (`44.88m`) lên Era D (`74.60m`, gấp `3.80x` Era A), kể cả ca chạy liên tục ban ngày không qua đêm như `2026-11-28-1257` (`implement = 93.8m`, `qc = 23.0m`) và `2026-11-29-1026` (`implement = 45.1m`, `qc = 8.8m`).

---

## 2. Kết quả Benchmark Vi mô (`bench_latency.py --runs 5`, cô lập `tempfile`)

Lệnh kiểm chứng:
`py -3 -X utf8 docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py --runs 5 --out docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.json`
Kiểm tra log: `TDQ_LOG=0` xuất đúng **`0` bytes** `stderr`; `TDQ_LOG=1` xuất dòng ISO-8601 (`2,592` bytes ở `--runs 1`). Toàn bộ **26/26** khâu đều đạt `samples == 5` và exit code hợp lệ (`0`, riêng `rtk rewrite` trả `3` đúng chuẩn RTK).

### 2.1. Bảng số đo `min / median / p95 / max` (đơn vị: `ms`)

| Nhóm | Khâu đo | `min_ms` | `median_ms` | `p95_ms` | `max_ms` | Ghi chú |
|---|---|---:|---:|---:|---:|---|
| Hooks | `hook_rust_session_start` | 215.49 | **220.01** | 222.80 | 222.97 | Rust luôn `DelegatePython` sang `session_start.py` (`main.rs:251`) |
| Hooks | `hook_rust_pre_inv_new_turn` | 164.32 | **169.99** | 183.40 | 186.30 | Nhánh `resume`/lượt mới gọi `prompt_context.py` |
| Hooks | `hook_rust_pre_inv_mid_turn` | 17.56 | **18.15** | 19.98 | 20.43 | Rust thuần giữa lượt (`pre_invocation.rs:238`) |
| Hooks | `hook_rust_pretool_read` | 17.50 | **18.01** | 18.46 | 18.50 | Rust thuần hot path |
| Hooks | `hook_rust_pretool_bash_builtin` | 18.86 | **19.56** | 20.86 | 21.16 | `echo ok` không spawn RTK |
| Hooks | `hook_rust_pretool_bash_rtk` | 71.25 | **71.76** | 72.38 | 72.40 | `git status` spawn `rtk rewrite` (`+52.43 ms`) |
| Hooks | `hook_rust_pretool_bash_rtk_off` | 19.01 | **19.33** | 19.49 | 19.51 | Đối chứng `TDQ_RTK=0` |
| Hooks | `hook_rust_posttool_ask_ui` | 22.33 | **22.90** | 23.50 | 23.63 | Rust thuần cầu nối `ask_question` |
| Hooks | `hook_node_launcher_pretool_read` | 77.88 | **78.84** | 85.02 | 85.20 | Vỏ Node trong `plugins/tdq-workflow-agy/hooks.json` (`+60.83 ms`) |
| Hooks | `hook_python_dispatch_pretool_read` | 82.26 | **84.33** | 87.43 | 87.90 | Fallback Python `dispatch.py` (`+66.32 ms` vs Rust) |
| MCP/Caveman | `mcp_mock_direct` | 66.58 | **68.32** | 69.27 | 69.39 | Baseline Node MCP trực tiếp (`tools/list`) |
| MCP/Caveman | `mcp_launcher_raw_lsp` | 130.37 | **133.57** | 135.71 | 136.15 | Node launcher không bật Caveman (`+64.37 ms`) |
| MCP/Caveman | `mcp_launcher_caveman` | 221.70 | **224.06** | 227.96 | 228.03 | Node → Python `tdq_mcp_shrink.py` → MCP (`+155.74 ms`) |
| RTK | `rtk_version` | 24.20 | **24.97** | 26.10 | 26.15 | Binary `rtk.EXE 1.2.0` khởi động |
| RTK | `rtk_rewrite_git_status` | 45.00 | **45.14** | 46.21 | 46.42 | Chi phí chạy `rtk rewrite -- git status` |
| RTK | `git_status_direct` | 76.66 | **77.22** | 79.60 | 79.65 | Đối chứng `git status --short` trực tiếp |
| RTK | `rtk_exec_git_status` | 104.72 | **105.25** | 108.56 | 108.74 | Chạy qua `rtk git status --short` (`+28.03 ms`) |
| Archify/Graph | `archify_status_master` | 276.25 | **276.57** | 290.57 | 293.36 | `docs/architecture/manifest.json` (`50` `source_paths`, `261` file) |
| Archify/Graph | `archify_verify_report` | 807.73 | **816.07** | 833.10 | 834.63 | Report `1026` (`1,113` `source_paths` băm tuần tự Python) |
| Archify/Graph | `archify_rust_cli_hash` | 2,973.42 | **3,003.58** | 3,033.99 | 3,038.72 | **Bất thường:** Rust `WalkBuilder` chậm hơn Python `3.68x` |
| Archify/Graph | `graphify_query_readonly` | 1,127.95 | **1,143.97** | 1,157.08 | 1,158.87 | Đọc `graphify-out/graph.json` (`14.98 MB`) |
| Bookkeeping | `doc_lint_spec` | 77.02 | **79.45** | 80.10 | 80.19 | Lint 1 file đặc tả |
| Bookkeeping | `tdq_meta_gate_spec` | 90.09 | **91.80** | 95.48 | 96.18 | Meta-gate 1 file đặc tả |
| Bookkeeping | `tdq_team_wave_sandbox` | 110.98 | **112.74** | 116.65 | 116.85 | Tính wave song song trên sandbox |
| Bookkeeping | `tdq_finish_sandbox_turn` | 141.52 | **142.72** | 144.54 | 144.91 | End-of-turn sandbox (không sửa code/graphify) |
| Bookkeeping | `tdq_timing_show_json` | 941.88 | **955.24** | 979.60 | 985.02 | Sau tối ưu `0.109.0` (trước đó `23.68s`) |

---

## 3. Xếp hạng Nút thắt Cổ chai (Thời gian Máy chạy ở Request Code/Release)

Trên chuỗi request `full_code_release` Era D (`implement` median `74.6m` + `qc` median `23.0m`), kết hợp `docs/tdq/.tdq-test.jsonl` (35 lần chạy từ `2026-11-26`), `docs/workinglog/2026-11-28..29.md` và số đo trên:

| Hạng | Nút thắt cổ chai | % Đóng góp (Machine Time) | Bằng chứng định lượng & Vị trí `file:line` |
|---:|---|---:|---|
| 1 | **Phình bộ test (`251` module / `~5,136` ca), chạy lặp `tron-bo` + `smoke-e2e` + `xdist` solo rerun** | **35% – 45%** (`~22–38m`) | `tron-bo` `373.08s` median (max `407.86s`), `smoke-e2e` `183.35s` (max `369.16s`), `vung-cham` full-radius `391.59–398.06s` (`docs/tdq/.tdq-test.jsonl`). Cộng flake tranh chấp CPU `xdist` buộc chạy lại cô lập (`docs/workinglog/2026-11-28.md:133, 173`, `docs/workinglog/2026-11-29.md:105`). |
| 2 | **Đa wave subagent/worktree + Security/QC hardening + Build Rust 3 OS qua SSH** | **30% – 40%** (`~20–35m`) | `4–9` subagent/request với worktree git (`tdq_team.py`), vòng vá 6 điểm bảo mật (`0105` tốn `32m` tại `docs/workinglog/2026-11-29.md:53-65`), build Rust Windows/Linux/macOS (`docs/workinglog/2026-11-29.md:97-105`). |
| 3 | **Chi phí tích lũy per-turn/per-tool: `archify-hash` walk thừa (`3.00s`), `graphify` (`14.98 MB`), `Archify verify` (`816ms`), `Caveman` (`+156ms`), `SessionStart` (`220ms`), `RTK` (`+80ms/cmd`)** | **10% – 18%** (`~6–15m`) | `ccr_hash.rs:381-397` (`3,003.58 ms`, không tỉa `target/`/`.git/` trước khi canonicalize), `archify_artifacts.py:429` (`816.07 ms` băm tuần tự Python), `tdq_finish.py:210-232` (`graphify extract` `~0.69–4.8s` + `mark_stale`), `tdq_mcp_launcher.mjs:312-333` (`+155.74 ms`), `main.rs:251` (`220.01 ms`), `pre_tool_use.rs:1467, 1935` (`+52.43 ms` hook + `+28.03 ms` exec). |
| 4 | **Cổng chặn UI `[TDQ:GIT]`/`[TDQ:APPROVE]` gây mất lượt hồi phục & chờ user phản hồi** | **5% – 12%** (cộng dồn chờ) | Gián đoạn mạch tự động hóa, buộc user gõ lại qua chat hoặc bỏ dở phiên (`docs/tdq/spec/2026-11-29-1210-loi-duyet-ui-va-cham.md:83`). |
| 5 | **Các gate lint/team nhỏ (`doc_lint`, `tdq_meta_gate`, `tdq_team wave`, `tdq_finish` nhẹ)** | **< 2%** (`< 1m`) | Đều ở mức `79.45–142.72 ms/lượt` — không phải nút thắt chính. |

### Điểm phát hiện kỹ thuật mới cần sửa khi `escalate-to-build`
1. **Lỗi hiệu năng `archify-hash` trong Rust (`hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs:381-397`):** `WalkBuilder` không gắn `filter_entry()` để tỉa `target/`, `.git/`, `.pytest_cache/`, `graphify-out/`, `node_modules/`, `.venv/` từ bước duyệt thư mục, dẫn tới gọi `fs::canonicalize()` trên hàng nghìn file build khiến Rust chạy **chậm hơn Python `3.68x`** (`3,003.58 ms` vs `816.07 ms`).
2. **Bỏ qua đường nhanh Rust ở `archify_artifacts.py:429`:** Khi manifest có danh sách `source_paths` (`1,113` mục trong report), `source_fingerprint()` không gọi `archify-hash` mà rơi về `_fingerprint_explicit_paths()` tuần tự trong Python (`816.07 ms`).
3. **Vỏ Node còn sót ở `plugins/tdq-workflow-agy/hooks.json:7`:** Tệp nguồn trong repo vẫn trỏ `node scripts/tdq_hook_launcher.mjs` (`+60.83 ms` mỗi hook) dù bản cài đặt đã trỏ thẳng `bin\tdq-dispatch.exe`.
4. **Hợp nhất telemetry Antigravity vào `tdq_timing.py`:** Khắc phục tình trạng `observed_union_seconds = unavailable` trên `47/47` request Antigravity gần đây để không còn trộn lẫn `18.7h` ngủ qua đêm vào thời gian chạy máy.
