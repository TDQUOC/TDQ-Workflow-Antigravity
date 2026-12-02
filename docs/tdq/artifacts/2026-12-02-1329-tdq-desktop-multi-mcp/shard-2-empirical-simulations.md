# Shard 2 — Mô phỏng Thực nghiệm Không Xâm lấn (`Sim-A..D`)

> **Request:** `2026-12-02-1329-tdq-desktop-multi-mcp` · **Task:** `T1.2 (Shard 2)`  
> **Script tái lập:** `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/bench_sim.py` (`45` hàm, tối đa `39` dòng/hàm `<= 50` LOC)  
> **Dữ liệu xuất tươi:** `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/sim-results.json` (`< 10 s` / `3.657 s`, `TDQ_LOG=0`, `stderr` rỗng, `TDQ_KHONG_CHAM_MAY=1`, `host_mutated: false`, `0` PII)

---

## 1. Bối cảnh An toàn & Tách bạch `Measured` vs `Modeled`

Toàn bộ mô phỏng chạy trong `tempfile.TemporaryDirectory` với `TDQ_KHONG_CHAM_MAY=1`, `TDQ_LOG=0`, `TDQ_SETUP_STATE_DIR=<TEMP_SANDBOX>/state` và `TDQ_USER_MCP_POLICY=<TEMP_SANDBOX>/nonexistent-policy.json`. Trước và sau khi chạy, `bench_sim.py` kiểm băm SHA-256 của `<USER_HOME>/.gemini/config/mcp_config.json`, `<USER_HOME>/.tdq/mcp-policy.json` và `<REPO_ROOT>/docs/tdq/state.json` — xác nhận **`host_mutated: false`**.

Để tránh thiên vị số liệu, báo cáo phân tách cứng hai loại bằng chứng:
1. **Số đo trực tiếp (`Measured` — `Sim-A`, `Sim-B`, `Sim-C`, nhãn `Verified`):** Đo tươi trên binary `agent-desktop 1.4.0` (`agent-desktop-win32-x64.exe`), script thực của `TDQ-Workflow`, API Win32 `ctypes` và logic phân loại v1/v2 thật. Không thực hiện thao tác GUI vật lý nào (`0` click/gõ/cửa sổ).
2. **Mô hình phân tích 3 chiều (`Modeled` — `Sim-D`, nhãn `Inferred`):** Tính toán bằng công thức minh bạch neo vào các hằng số đo được từ `Sim-A`, `Sim-B` và `win-bench.json`, **không phải** số đo chạy E2E trực tiếp trên các ứng dụng đích.

---

## 2. `Sim-A` — Đo Thực tế Độ phình Schema (`Measured` · `Verified`)

### 2.1 Đối chiếu 4 kiến trúc cung cấp `agent-desktop 1.4.0` (`75` tools)

Phép đo khởi chạy `agent-desktop-win32-x64.exe mcp --headed` qua stdio JSON-RPC (`initialize` + `tools/list`, đóng sạch ngay sau khi nhận phản hồi, `handshake_ms = 21.83 ms`, `0` tương tác GUI):

| Biến thể (`Sim-A`) | Số tool | Upfront `<mcp_servers>` Name List (B / Tok) | Full JSON-RPC `tools/list` (B / Tok) | Mức giảm vs Raw | Ghi chú thực nghiệm |
|---|---:|---:|---:|---:|---|
| **`raw_75_tools`** | `75` | `1,510 B` / `378` tok (`1,525 B` có prefix) | **`42,609 B`** / `10,652` tok (`tools[] = 42,412 B`) | Baseline (`0.00%`) | Trả về đủ 75 lệnh `desktop_*` của bản `1.4.0` |
| **`caveman_shrunk_75_tools`** | `75` | `1,510 B` / `378` tok | **`42,111 B`** / `10,528` tok (`tools[] = 41,914 B`) | **`-498 B` (`1.17%`)** | Chạy trực tiếp `tdq_mcp_shrink.transform_rpc_response` |
| **`facade_4_tools`** | `4` | **`60 B`** / `15` tok | **`5,063 B`** / `1,266` tok (`tools[] = 5,019 B`) | **`88.12%`** | Gom 75 action vào `desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system` |
| **`cli_on_demand`** | `0` | **`0 B`** / `0` tok | **`0 B`** / `0` tok upfront | **`100.00%` nền** | Nạp theo nhu cầu: stub `155 B` (`39` tok) hoặc `skills get desktop` = `16,847 B` (`4,212` tok, `18.15 ms`) |

### 2.2 Đối chiếu với `108` MCP tools hiện hữu của TDQ (`context_surface.py`)

Chạy trực tiếp bộ đo từ `scripts/context_surface.py` trên schema MCP Antigravity hiện tại:

| Server nhóm `tdq-workflow-agy_*` | Số tools | Raw (B) | Caveman Shrunk (B) | Tiết kiệm |
|---|---:|---:|---:|---:|
| `tdq-workflow-agy_lsp` | `65` | `54,254` | `37,805` | `-30.3%` |
| `tdq-workflow-agy_chrome-devtools` | `33` | `31,256` | `23,385` | `-25.2%` |
| `tdq-workflow-agy_tavily-primary` | `5` | `7,683` | `6,464` | `-15.9%` |
| `tdq-workflow-agy_tavily-backup` | `5` | `7,683` | `6,464` | `-15.9%` |
| **Tổng cộng** | **`108`** | **`100,876` (`~25,219` tok)** | **`74,118` (`~18,530` tok)** | **`-26,758 B` (`26.53%`)** |

**Kết luận kiểm chứng giả thuyết (`Sim-A`):**
1. Giả thuyết "Caveman chỉ giảm rất ít trên `agent-desktop` (`~1.7%`)" được **xác nhận và thậm chí còn thấp hơn thực tế: chỉ giảm `1.17%` (`498 B`)**, vì schema JSON sinh từ Rust của `agent-desktop 1.4.0` vốn đã không có `$schema`, `title`, `examples` hay câu mở đầu dư thừa ("This tool..."). Ngược lại, trên các MCP giàu prose như `lsp` và `chrome-devtools`, Caveman giảm được **`26.53%`**.
2. Dù Antigravity chỉ nạp danh sách tên vào `<mcp_servers>` lúc đầu (`1,510 B` cho 75 tên vs `60 B` cho 4 tên Facade), một khi server được kích hoạt (hoặc trên host eager-loading), `75` tool vẫn bơm **`42.6 KB` (`~10.65K` tokens)** và gây nhiễu chọn tool. **Facade 4-tool** cắt gọn tới **`88.12%`** (`5,063 B`) mà vẫn giữ nguyên `75/75` hành động; còn **CLI on-demand** giữ **`0 B`** nền tuyệt đối khi không dùng GUI.

---

## 3. `Sim-B` — Probe Môi trường `WinSta0`, Launcher & Kiểm toán `75` Tool Policy (`Measured` · `Verified`)

### 3.1 Probe Sandbox Desktop (`ctypes`), Caveman Transform & `tdq_mcp_launcher.mjs`

| Phép đo (`Sim-B`) | Phương pháp | Kết quả đo tươi | Ý nghĩa kiến trúc |
|---|---|---|---|
| **Win32 WindowStation / Desktop** | `ctypes` `GetProcessWindowStation` + `GetThreadDesktop` + `GetUserObjectInformationW(UOI_NAME=2)` + `EnumWindows` (5 lần sau warmup) | `winsta_name = "WinSta0"`, `desktop_name = "exebox-<REDACTED_ID>"`, `is_sandbox_desktop = true`, `enum_windows_count = 0`, **`0.0098 ms`** median (`p95 = 0.014 ms`) | `tdq setup` có thể phát hiện sandbox `exebox-*` gần như tức thời (`< 0.02 ms`) để cảnh báo tránh chạy CLI GUI trong shell bị cách ly |
| **Caveman Shrink Latency** | `tdq_mcp_shrink.transform_rpc_response` trên 75 tool (5 lần sau warmup) | **`5.601 ms`** median (`p95 = 5.69 ms`) | Chi phí proxy Caveman cho 75 tool không đáng kể (`< 6 ms`) |
| **Launcher Check (`tdq_mcp_launcher.mjs`)** | `node --check` + chạy proxy `caveman -- agent-desktop mcp --headed` (`TDQ_LOG=0`) | Syntax OK (`49.91 ms`); stdio handshake **`78.14 ms`**, `75` tools, `42,109 B` RPC line, **`0 B` stderr** | Đường ống Caveman qua `tdq_mcp_launcher.mjs` chạy ổn định không rò stderr, nhưng hàm `buildSpawnSpec` hiện chưa có mode cho binary tổng quát ngoài `lsp`/`npx`/`caveman` |
| **Live Rust Binary v2 (`tdq-dispatch.exe`)** | Gọi trực tiếp `tdq-dispatch.exe --event PreToolUse --mcp-guard --profile strict` (`TDQ_USER_MCP_POLICY` rỗng) trên 8 tool đại diện | **`8/8` khớp 100% với Python mirror (`all_match_mirror: true`)**: `desktop_snapshot`/`list_windows`/`click`/`launch`/`close_app`/`batch`/`sandbox_rm` -> `Write` (`ask`), chỉ `desktop_sandbox_exec` -> `Destructive` (`deny`) | Chứng minh trực tiếp bằng binary Rust thật (không chỉ mirror Python) lỗi `Write` trên lệnh đọc và lỗ hổng `ask` cho lệnh phá hủy chưa được vá |

### 3.2 Kiểm toán Toàn bộ `75` Tool `desktop_*` qua `mcp_policy` v1 vs v2

`bench_sim.py` đối chiếu toàn bộ **75 tool thật** (`ground_truth`: `22` `read`, `43` `write`, **`10` `destructive`**, gồm cả `desktop_launch`) qua cả hàm Python v1 (`scripts/mcp_policy.py:360-380`), bản soi 1:1 hàm Rust v2 `classify_mcp_v2_tier` (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:2657-2710`) và đối chiếu trực tiếp `tdq-dispatch.exe` trên 8 tool mẫu:

| Bộ phân loại & Trạng thái Server | `read` | `write` | `destructive` | Lỗi nghiêm trọng phát hiện trên `75` tool |
|---|---:|---:|---:|---|
| **Ground Truth (Ngữ nghĩa thực)** | `22` | `43` | `10` | Chuẩn đối chiếu (`desktop_snapshot` = `read`; `desktop_click` = `write`; `desktop_launch`, `desktop_close_app`, `desktop_sandbox_exec`, `desktop_sandbox_rm`, `desktop_batch`, `desktop_clipboard_clear`, `desktop_dismiss_*`, `desktop_session_gc`, `desktop_sandbox_install` = `destructive`) |
| **v1 Python (`agent-desktop` đã `trusted` ở `~/.tdq`)** | **`75`** | `0` | `0` | **53/75 False Negatives (100% mutating & destructive bị hạ thành `read`)** — vì `_strip_tool_prefix` không cắt tiền tố `desktop_`, bỏ lọt `write_prefixes` và `_DESTRUCTIVE_VERBS`, rơi thẳng vào nhánh `trusted_servers -> read` (`mcp_policy.py:373`) |
| **v1 Python (server chưa `trusted`)** | `0` | **`75`** | `0` | **22/22 tool `read` bị over-block thành `write`**, đồng thời **10/10 tool `destructive` bị hạ cấp thành `write`** (auto-allow trong profile `guided`) |
| **v2 Rust mirror + Live binary (chưa `trusted`)** | `0` | **`74`** | `1` | **22/22 False Positives (`100%` tool `read` bị xếp nhầm thành `Write`)** vì `split_tool_words("desktop_snapshot")` cho `words[0] = "desktop"` không khớp `V2_READ_WORDS`! Đồng thời **9/10 tool `destructive` bị lọt thành `Write`** (chỉ bắt được `desktop_sandbox_exec`; bỏ sót `desktop_launch`, `desktop_close_app`, `desktop_sandbox_rm`, `desktop_clipboard_clear`, `desktop_batch`, `desktop_session_gc`, `desktop_sandbox_install`, `desktop_dismiss_notification`, `desktop_dismiss_all_notifications`) |

**Tác động thực tế:** Nếu đưa `agent-desktop` vào TDQ mà không vá đồng bộ cả `mcp_policy.py` lẫn `pre_tool_use.rs` (bóc tiền tố `desktop_` trước khi tra động từ và bổ sung đầy đủ cả `10` động từ/hành động phá hủy gồm `launch`, `close_app`, `batch` + parse `commands_json`, `rm`, `clear`, `dismiss`, `gc`, `install`), chế độ `strict` sẽ chặn nhầm toàn bộ `22` lệnh đọc (`desktop_snapshot`, `desktop_list_windows`, `desktop_status`), còn chế độ `v1` khi user bấm approve server sẽ thả cửa toàn bộ `53` lệnh ghi/xóa dưới mác `read`.

---

## 4. `Sim-C` — Kiểm tra `tdq_setup.py --scan-json`, Slot `tdq_simulate_verify.py` & Probe Routing `10` Prompt (`Measured` · `Verified`)

### 4.1 Kết quả `tdq_setup.py --scan-json` & Khoảng trống `tdq_simulate_verify.py`

- **`tdq_setup.py --scan-json`** (env cô lập hoàn toàn, `TDQ_KHONG_CHAM_MAY=1`, `TDQ_LOG=0`): `exit_code = 0`, **`2,264.2 ms`**, `stderr_bytes = 0`, `host = "antigravity"`, `claude_debt_count = 0`. Các slot hiện có: `core` (`gemini_md`, `tdq_lsp`, `tdq_workflow_agy`), `addons` (`archify`, `caveman`, `rtk`, `tree_sitter`), `optional_companions` (`chrome_browser`, `chrome_devtools_plugin`, `tavily`). **`agent_desktop_present: false`**.
- **Kiểm tra tĩnh `scripts/tdq_simulate_verify.py`:** Script hiện đã triển khai đủ **`6` lớp `T1..T6`** (`_run_t1_manifest_and_probe`, `_run_t2_lifecycle_hooks`, `_run_t3_mcp_handshakes`, `_run_t4_lsp_and_graphify`, `_run_t5_rtk_and_archify`, `_run_t6_agents_and_subagent_hooks`), trong đó `agent_desktop_coverage = false`. Do slot `T6` đã thuộc về kiểm tra `agents/*.md` và edit-guard subagent, phần kiểm chứng `agent-desktop` + `WinSta0` + `desktop_*` policy phải mở rộng vào **`T3` (`optional_addons`)** và bổ sung slot mới **`T7` (`_run_t7_desktop_and_policy_guard`)** để giữ nguyên `T6` không va chạm.

### 4.2 Probe Định tuyến trên `10` Prompt Hỗn hợp (`skill_inventory` vs `skill_router` BM25)

Đo trên kho live **`36` skills Antigravity** (`skill_inventory.inventory_records` & `skill_router.dung_kho`) đối chiếu với chỉ mục legacy **`284` skills** tại `docs/tdq/audit/skill-index.json` (`skill_router.doc_kho`):

| ID Prompt | Năng lực kỳ vọng | Top-3 `skill_inventory` (`36` live) | Top-3 `KhoBM25` live (`36`) | Top-1 Legacy `skill-index.json` (`284`) | Lỗ hổng định tuyến |
|---|---|---|---|---|---|
| `code_bugfix` | `tdq-deep` | `cookie-debugging` (4), `conversations` (3) | `swarm_pane` (3.94), `tdq-deep` (2.97) | `hook-development` (15.11) | `skill_inventory` ẩn `FRAMEWORK_SKILLS` |
| `rust_refactor` | `tdq-deep` | `mcp-app-development` (7), `agy-customizations` (2) | `mcp-app-development` (5.96), `tdq-deep` (3.05) | `hook-development` (20.59) | Thiếu tín hiệu từ khóa Rust/LSP |
| `web_ui_debug` | `chrome-devtools`, `debug-optimize-lcp` | `debug-optimize-lcp` (18), `chrome-devtools` (9) | `debug-optimize-lcp` (8.19), `chrome-devtools` (3.05) | `web-perf` (23.1) | Khớp tốt (nhờ `DOMAIN_TRIGGERS` web) |
| `hybrid_zalo_upload` | `chrome-devtools`, `agent-desktop` | `chrome-devtools` (3), `debug-optimize-lcp` (3) | `swarm_monitor` (3.21), `chrome-devtools` (3.05) | `figma-create-new-file` (9.77) | **Thiếu `agent-desktop`**; BM25 nhiễu chữ `hybrid` |
| `native_desktop_test` | `agent-desktop` | `mcp-app-development` (6), `a11y-debugging` (3) | `mcp-app-development` (4.26), `swarm_monitor` (3.21) | `terminal` (8.13) | **Thiếu 100% `agent-desktop` / Win32 UIA** |
| `visual_pixel_diff` | `tdq-qc-report`, `chrome-devtools` | `gemini-api-dev` (4), `debug-optimize-lcp` (1) | `agy-customizations` (3.42), `automation` (2.93) | `figma-implement` (23.08) | **Thiếu `tdq_vision_diff` / `tdq-qc-report`** |
| `deep_arch_research` | `tdq-deep` | `mcp-app-development` (6), `gemini-api-cli` (2) | `tdq-deep` (6.74), `mcp-app-development` (3.22) | `tavily-research` (12.48) | `skill_inventory` lọc mất `tdq-deep` |
| `tdq_setup_check` | `tdq-setup` | `mcp-app-development` (6), `run-workflow` (6) | `tdq-setup` (10.63), `tdq-deep` (6.02) | `tdq-status` (17.89) | `skill_inventory` đòi viết đúng `tdq-setup` |
| `multi_mcp_e2e` | `tdq-qc-report`, `chrome-devtools`, `agent-desktop` | `chrome-devtools` (5), `run-workflow` (4) | `tdq-qc-report` (7.56), `run-workflow` (4.29) | `excalidraw-skill` (12.61) | **Thiếu `chrome-devtools` & `agent-desktop`** trong BM25 |
| `ambiguous_gui_api` | `tdq-deep`, `agent-desktop` | `gemini-api-cli` (4), `gemini-api-dev` (4) | `tdq-qc-report` (4.85), `ui-plugin-navigation` (4.14) | `chrome-devtools-cli` (9.29) | **Thiếu `tdq-deep` & `agent-desktop`** |

**Tổng kết `Sim-C`:** `5/10` prompt (`hybrid_zalo_upload`, `native_desktop_test`, `visual_pixel_diff`, `multi_mcp_e2e`, `ambiguous_gui_api`) hụt năng lực trọng yếu. Ngoài ra, `docs/tdq/audit/skill-index.json` đã lỗi thời nghiêm trọng (vẫn chứa skill Claude cũ như `tdq-conventions`, `tdq-intake`, `desktop-commander-overview`).

---

## 5. `Sim-D` — Mô hình Phân tích 3 Chiều: Chất lượng × Tốc độ × Token (`Modeled` · `Inferred`)

> **Cảnh báo minh bạch (`QC-I4`):** Mục này mang nhãn **`modeled: true`, `confidence: "Inferred"`**. Toàn bộ số đầu vào được tính đại số trong `bench_sim.py` (`_build_sim_d_anchors`, `_score_3d_variant`) từ các mốc đã đo ở `Sim-A/B` và `win-bench.json` (`direct_exe_fast_ms = 16.57 ms`, `uia_snapshot_floor_ms = 45.78 ms`, `facade_4_tools = 1,266 tok`, `launcher_ms = 78.14 ms`, `a11y_snapshot = 273 tok`, `screenshot_vlm = 1,196 tok/frame`) cùng giả định `llm_turn_overhead_ms = 1,800 ms`, `screenshot_encode_vlm_ms = 2,200 ms`, công thức điểm chất lượng `Q = 0.40 * grounding + 0.35 * verification + 0.25 * recovery` (**điểm rubric phân tích do người thiết kế gán**, không phải tỷ lệ pass E2E thực tế; riêng Workflow #1 giả định workspace warm bỏ qua cold-start `start_lsp`, và Workflow #3 chưa tính độ trễ runtime của proxy `tdq_desktop_facade_mcp.mjs` `[EV-M-02]`).

| Kịch bản Workflow (`Sim-D`) | Phương án Đơn công cụ (Baseline) | Phương án Phối hợp 5 Tầng (Orchestrated) | Chênh lệch (`Orch` vs `Naive`) |
|---|---|---|---|
| **1. Sửa bug đa module Python/Rust** | `Grep-only` + đọc toàn file<br>`Q = 65.5` · `14,400.0 ms` · `11,200` tok | `LSP -> Grep -> Graphify` (warm LSP)<br>`Q = 95.5` · `5,850.0 ms` · `2,180` tok | **`+30.0` điểm Q** · **`2.46×` nhanh hơn** · **`-80.54%` token** |
| **2. Debug Web UI + Console** | Chụp ảnh lặp 3 vòng mù<br>`Q = 50.8` · `12,000.0 ms` · `8,388` tok | `chrome-devtools` A11y+Console+Net `-> tdq_vision_diff`<br>`Q = 95.2` · `6,120.0 ms` · `2,649` tok | **`+44.4` điểm Q** · **`1.96×` nhanh hơn** · **`-68.42%` token** |
| **3. Hybrid Web Upload + OS Dialog (Zalo-style)** | `upload_file` lỗi hộp thoại OS + chụp ảnh lặp<br>`Q = 29.2` · `14,600.0 ms` · `10,800` tok | `CDP click -> Facade ValuePattern.SetValue + Effect Witness -> CDP verify` (đã cộng `1,266` tok Facade + `78.14 ms` launcher)<br>`Q = 94.1` · `7,595.5 ms` · `4,325` tok | **`+64.9` điểm Q** · **`1.92×` nhanh hơn** · **`-59.95%` token** |
| **4. Điều tra Kiến trúc Mới** | Tìm web thô không neo symbol cục bộ<br>`Q = 59.3` · `12,600.0 ms` · `9,400` tok | `LSP/Grep` cục bộ + `tavily-primary` + probe thực nghiệm<br>`Q = 96.7` · `8,150.0 ms` · `4,120` tok | **`+37.4` điểm Q** · **`1.55×` nhanh hơn** · **`-56.17%` token** |

**Ý nghĩa cho kiến trúc điều phối:** Khoản tăng lớn nhất cả về chất lượng lẫn chi phí không đến từ việc gọt vài phần trăm schema, mà từ việc **chọn đúng tầng cho đúng biên giới** (Browser CDP không đoán mò hộp thoại OS, Desktop UIA `ValuePattern.SetValue` + Effect Witness không chụp ảnh VLM lặp lại, LSP thu hẹp phạm vi đọc trước khi Grep/Graphify).
