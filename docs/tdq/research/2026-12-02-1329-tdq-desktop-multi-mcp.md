# NGHIÊN CỨU — Tích hợp `agent-desktop` Add-on (`tdq setup`) & Kiến trúc Điều phối Đa MCP/Tools 5 Tầng cho `TDQ-Workflow v2.2.0`

Ngày: 2026-12-02 · Mã yêu cầu: `2026-12-02-1329-tdq-desktop-multi-mcp` · `Work kind: investigate`
Nguồn kiểm chứng: `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/{evidence.jsonl,shard-1..4.md,sim/bench_sim.py,sim/sim-results.json}`
Tổng hợp bằng chứng: **`66` bản ghi** (`53 Verified` · `9 Inferred` · `2 Single-source` · `2 Unverified` · `0` PII · `0` thay đổi mã sản phẩm)

> **Tóm tắt điều hành:** Thực nghiệm chứng minh lệnh shell (`run_command`) trong Antigravity trên Windows chạy trong trạm cách ly `WinSta0\exebox-<REDACTED_ID>` (`EnumWindows = 0` `[EV-S1-03]`, `[EV-S2-06]`), còn stdio MCP server được suy luận chạy trên `WinSta0\Default` ngoài sandbox (`Inferred` `[EV-S1-15]`, cần xác minh live trong Phase B). Vì vậy, kênh MCP cho `agent-desktop 1.4.0` là bắt buộc trong phiên Antigravity, nhưng việc bật thô `75` tool (`42,609 B` compact RPC / `1,510 B` name list; `tdq_mcp_shrink.py` chỉ giảm `1.17%`) sẽ gây pha loãng bộ chọn tool dù Antigravity có lazy-load trên đĩa `[EV-S2-01]`, `[EV-S2-02]`, `[EV-S3-10]`. Nghiên cứu chốt kiến trúc hai nhịp cho `tdq setup` (`--with-agent-desktop --desktop-mode facade|native`) — **Nhịp A: Option 1 Native MCP opt-in (`8.10/10`)** nối sang **Nhịp B: Option 2 Facade/Gateway MCP `75 -> 4` tools (`8.30/10`, `5,063 B`, `-88.12%` payload / `-96.03%` name list, cổng PASS `<= 6,000 B`)** `[EV-S1-14]`, `[EV-S2-04]`, `[EV-S4-11]` — đi kèm **Kiến trúc Điều phối 5 Tầng Tự động** và **bản vá 19 file Dual-Track Python/Rust** (kể cả `tools/patches/agy_manifests.py:90` `[EV-S4-17]` và đủ `10/10` hành động phá hủy + kiểm đệ quy `batch.commands_json`), giữ **`AGENTS.md = 2,463 B (+0 B)`** và **`5` plugin skills** theo chuẩn `AGY-Native v2.2.0` `[EV-S1-01]`, `[EV-S4-15]`.

---

## 1. Đánh giá 4 Phương án `agent-desktop` Add-on (`tdq setup`) & 6 Nút thắt Windows/TDQ

### 1.1 Hợp đồng `agy-customizations` & 6 Nút thắt đã chứng minh bằng `path:line`

Theo `agy-customizations`, Antigravity nạp theo thứ tự ưu tiên `Workspace > Declared > Global (~/.gemini/config/) > Built-in`; tệp `plugins/tdq-workflow-agy/mcp_config.json` kích hoạt mọi phiên khi plugin bật, nên tuyệt đối không được nhồi MCP desktop nặng vào plugin mặc định mà phải đăng ký opt-in ở `~/.gemini/config/mcp_config.json` (hoặc plugin phụ trợ `on_demand` trong `scripts/plugin_tiers.py`) `[EV-S1-02]`. Tổng hợp 6 nút thắt gốc rễ chặn `agent-desktop 1.4.0` trên Windows và `TDQ-Workflow v2.2.0`:

1. **Bẫy Sandbox Desktop `WinSta0\exebox-*` vs `WinSta0\Default` & `AGENT_DESKTOP_HOME` ACL:** `run_command` chạy trong `WinSta0\exebox-<REDACTED_ID>` (`EnumWindows = 0`, `Verified` `[EV-S1-03]`, `[EV-S2-06]`, `[EV-S4-10]`). Dựa trên quan sát hộp thoại tương tác ở phiên trước và tài liệu vòng đời MCP Antigravity, stdio MCP server trong `~/.gemini/config/mcp_config.json` chạy ngoài sandbox shell trên `WinSta0\Default` (`Inferred` `[EV-S1-15]`, bắt buộc gắn tiêu chí xác minh live ở Phase B). Binary `agent-desktop 1.4.0` hỗ trợ `AGENT_DESKTOP_HOME` để dời dữ liệu về `${PLUGIN_DATA}/agent-desktop` bảo vệ bằng `icacls` user-only tương tự `scripts/tdq_setup_state.py:148-165,593-620` `[EV-S1-04]`, `[EV-S1-12]`.
2. **Lệch shim `fnm 1.4.0` vs `npm 1.1.0`, `.npmrc allow-scripts` & không có `--since`:** Máy thật có đồng thời bản `1.4.0` ở `<FNM_DEFAULT>` và `1.1.0` cũ ở `<APPDATA_NPM>`; `<USER_HOME>/.npmrc` bật `allow-scripts=9router` chặn `postinstall.js`, khiến shim Node chịu `+125 ms` mỗi lần gọi `[EV-S1-05]`. `tdq_setup_probe.mjs:80` tìm `APPDATA\fnm`, còn `tdq_mcp_launcher.mjs:73-85` chỉ quét `LOCALAPPDATA\fnm` nên bỏ sót bản `1.4.0` `[EV-S1-06]`. Đồng thời `agent-desktop 1.4.0 --help` & `snapshot --help` xác nhận **không có cờ `--since`** `[EV-S3-07]`, `[EV-S1-04]`.
3. **Launcher `buildSpawnSpec` thiếu mode `bin`, `windowsHide: true` & `CREATE_NO_WINDOW`:** `scripts/tdq_mcp_launcher.mjs:386-424` chỉ nhận `npx | caveman-npx | lsp | caveman` (ném lỗi với binary khác) và gán cứng `windowsHide: true` tại `:650, :693`; `passthrough.rs:12,101-102` gán cứng `CREATE_NO_WINDOW` khớp `tests/test_no_window_flags.py` `[EV-S1-07]`, `[EV-S4-08]`, `[EV-S4-09]`. Mặc dù stdio MCP không cần console, cờ `SW_HIDE` có thể di truyền sang cửa sổ con khởi tạo bởi `desktop_launch` nếu không reset hoặc cấu hình có điều kiện `--allow-headed` `[EV-S1-13]`.
4. **Cặp lỗi NGƯỢC NHAU của `mcp-policy` trên `75/75` tool `desktop_*`:**
   - *v1 False-Negative:* `_strip_tool_prefix` (`mcp_policy.py:169-177`) và `strip_tool_prefix_lower` (`pre_tool_use.rs:1024-1043`) không bóc tiền tố `desktop_`; khi server được user tin cậy, toàn bộ **`53/75`** tool ghi/phá hủy (kể cả `desktop_click`, `desktop_launch`, `desktop_close_app`, `desktop_batch`, `desktop_sandbox_exec`) rơi xuống nhánh `trusted -> read` `[EV-S1-08]`, `[EV-S2-08]`. Ngoài ra, Rust v1 `evaluate_mcp_policy_decision` (`pre_tool_use.rs:1211-1213`) đòi có mặt ở cả `baseline_trusted` lẫn user `trusted_servers`, lệch với `mcp_policy.py:579` `[EV-S1-09]`.
   - *v2 False-Positive & lọt `9/10` destructive:* `classify_mcp_v2_tier` (`pre_tool_use.rs:2657-2710`) kiểm `words.first() in V2_READ_WORDS`; vì mọi tool `agent-desktop` có `words[0] == "desktop"`, toàn bộ **`22/22`** lệnh đọc bị đẩy thành `McpV2Tier::Write` khi chưa trusted `[EV-S1-10]`, `[EV-S2-09]`, đồng thời **`9/10`** lệnh phá hủy (trừ `desktop_sandbox_exec`) cũng lọt thành `Write` (`ask` thay vì `deny` ở `strict`) `[EV-S2-09]`, `[EV-S2-16]`.
5. **Vắng mặt trong Baseline, Presets & Status:** `agent-desktop` chưa có trong `V2_BASELINE_TRUSTED` (`pre_tool_use.rs:2504-2515`), `mcp-policy.default.json:4-12`, `MCP_PRESETS` (`mcp_policy.py:57-82`, `scanners.rs:35-42`) và `setup_status.py:52-59` `[EV-S1-11]`, `[EV-S4-07]`.
6. **Khóa ngân sách `AGY-Native v2.2.0`:** `AGENTS.md = 2,463 B <= 2,500 B` (còn đúng **`37 B`**), tổng `always-on = 3,538 B <= 5,000 B`, cố định đúng `5` plugin skills (`655 B`), `4` agents (`420 B`), `hooks.json <= 5` entries trên `3` events không qua Node wrapper `[EV-S1-01]`, `[EV-S4-03]`. Điểm nối hợp lệ duy nhất là nhánh optional companion của `tdq_setup.py:2901-2956,3151-3249` `[EV-S1-12]`, `[EV-S4-12]`.

### 1.2 Ma trận Chấm điểm Trọng số 4 Phương án `tdq setup` (`Inferred` `[EV-S1-14]`)

Trọng số: **Quality/Reliability `25%`** · **Sandbox Bypass `25%`** · **Context Bloat & v2.2.0 `25%`** · **Latency/DX `15%`** · **Maintenance/Dual-Track `10%`**.

| Phương án tích hợp | Quality (`25%`) | Sandbox (`25%`) | Bloat & `v2.2.0` (`25%`) | Latency/DX (`15%`) | Maint. (`10%`) | Tổng điểm | Kết luận & Vai trò |
|---|---|---|---|---|---|---|---|
| **Option 2: Facade/Gateway MCP (`75 -> 4`)** | `8.0` (`2.000`) | `9.0` (`2.250`) | **`9.5`** (`2.375`) | `7.5` (`1.125`) | `5.5` (`0.550`) | **`8.30 / 10`** | **#1 — Mục tiêu mặc định (Nhịp B):** giảm `88.12%` byte & còn `4` tên tool |
| **Option 1: Native MCP opt-in (`75` tools)** | **`8.5`** (`2.125`) | `9.0` (`2.250`) | `6.5` (`1.625`) | **`8.0`** (`1.200`) | **`9.0`** (`0.900`) | **`8.10 / 10`** | **#2 — Nền tảng Phase 1 (Nhịp A):** `0` proxy mới, chạy trực tiếp binary |
| **Option 3: Hybrid CLI/MCP theo `WinSta0`** | `7.5` (`1.875`) | `8.5` (`2.125`) | `8.0` (`2.000`) | `7.0` (`1.050`) | `6.0` (`0.600`) | **`7.65 / 10`** | **#3 — Bổ trợ chẩn đoán:** đưa probe `WinSta0` vào `tdq_setup_probe.mjs` |
| **Option 4: Host Terminal Sandbox toggle** | `6.0` (`1.500`) | `4.0` (`1.000`) | `8.5` (`2.125`) | `5.5` (`0.825`) | `7.0` (`0.700`) | **`6.15 / 10`** | **#4 — LOẠI:** phá lớp cách ly shell hệ thống, vi phạm đặc quyền tối thiểu |

**Lộ trình khuyến nghị:** Triển khai **Nhịp A** với **Option 1** (`tdq setup --with-agent-desktop --desktop-mode native` + vá `desktop_*` policy + `bin` mode launcher) để mở khóa giao tiếp ngoài sandbox ngay với độ phức tạp thấp nhất, sau đó nâng cấp **Nhịp B** đặt **Option 2 (4-tool Facade `desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system`)** làm mặc định với lọc tham số `action`/`batch`/`output_path` chặt nhằm triệt tiêu phình ngữ cảnh và pha loãng chọn tool `[EV-S1-14]`, `[EV-S4-12]`.

---

## 2. Kết quả Mô phỏng Thực nghiệm Không Xâm lấn (`Sim-A..D`)

> **Tách bạch `Measured` vs `Modeled` (`QC-I3`, `QC-I4`):** Mọi thử nghiệm chạy trong `tempfile.TemporaryDirectory` qua `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/bench_sim.py` (`45` hàm, tối đa `39` LOC `<= 50`), `TDQ_LOG=0`, `TDQ_KHONG_CHAM_MAY=1`, `host_mutated = false`, `0 B` stderr, `0` PII `[EV-S2-15]`. Số liệu `Sim-A/B/C` là **`Measured` (`Verified`)**; `Sim-D` là mô hình phân tích **`Modeled` (`Inferred`)**. Các kích thước byte, tỷ lệ audit `75` tool và kết quả live Rust `8/8` là bất biến; riêng thời gian tường (`ms`/`s`) lấy theo ảnh chụp chạy kiểm chuẩn trên đĩa và dao động nhẹ bình thường giữa các lần tái chạy `bench_sim.py`.

### 2.1 `Sim-A`: Đo Thực tế Độ phình Schema & Hòa giải Số liệu giữa Các Shard (`Verified`)

| Kiến trúc `agent-desktop 1.4.0` (`75` actions) | Tools | Name List (`<mcp_servers>`) | Full JSON-RPC `tools/list` | Giảm vs Raw | Nguồn & Hòa giải liên shard |
|---|---:|---:|---:|---:|---|
| **`raw_75_tools` (Wire RPC compact)** | `75` | `1,510 B` (`378` tok; `1,525 B` có prefix) | **`42,609 B`** (`10,652` tok; `tools[] = 42,412 B`) | Baseline | `[EV-S2-01]` (`sim-results.json`, `21.83 ms`) |
| **`caveman_shrunk_75_tools`** | `75` | `1,510 B` (`378` tok) | **`42,111 B`** (`10,528` tok; `tools[] = 41,914 B`) | **`-1.17%`** (`-498 B`) | `[EV-S2-02]` (`tdq_mcp_shrink.py` chạy trên schema thật) |
| **`facade_4_tools` (`observe/act/window/system`)** | `4` | **`60 B`** (`15` tok, **`-96.03%`**) | **`5,063 B`** (`1,266` tok; `tools[] = 5,019 B`) | **`-88.12%`** | `[EV-S2-04]`, `[EV-S4-11]` (đủ `75/75` actions, cổng PASS **`<= 6,000 B`**) |
| **`cli_on_demand`** | `0` | **`0 B`** (`0` tok) | **`0 B`** nền (stub `155 B` / `skills get` `16,847 B`) | **`-100.00%`** | `[EV-S2-05]` (`18.15 ms`) |

- **Hòa giải sai khác số liệu byte giữa các shard:** (1) Con số `42,575 B` compact / `44,563 B` `tools` / `44,778 B` envelope ở Shard 1 `[EV-S1-04]` là kết quả `json.dumps` có khoảng trắng chuẩn Python vs dòng JSON-RPC compact trực tiếp từ stdout là **`42,609 B`** (`tools[] = 42,412 B`) `[EV-S2-01]`, còn `42,479 B` là tổng 75 tệp `.json` riêng lẻ trên đĩa cache Antigravity `[EV-S3-10]`. (2) Ước lượng sơ bộ ban đầu ở Shard 4 trước phản biện đã được hiệu chỉnh đồng bộ ở `shard-4` và `[EV-S4-11]` về đúng số đo thật **`5,063 B` (`-88.12%`)** của `Sim-A`, đặt cổng kiểm duyệt Phase C thực tế **`<= 6,000 B`** (`<= 1,500` tok bao gồm cả Tool Use Examples).
- **Đối chiếu TDQ hiện hữu (`scripts/context_surface.py`):** Trên `108` MCP tool sẵn có (`65` `lsp`, `33` `chrome-devtools`, `5` `tavily-primary`, `5` `tavily-backup`), `tdq_mcp_shrink.py` nén từ **`100,876 B` (`~25,219` tok) -> `74,118 B` (`~18,530` tok)**, tiết kiệm **`26,758 B` (`-26.53%`)** (nhờ `lsp -30.3%`, `chrome-devtools -25.2%`) `[EV-S2-03]`. Ngược lại, `agent-desktop 1.4.0` sinh schema từ Rust vốn tối giản sẵn nên Caveman chỉ giảm **`1.17%`**.

### 2.2 `Sim-B`: Probe `WinSta0`, Launcher, Live Rust `tdq-dispatch.exe` & Kiểm toán `75` Tool (`Verified`)

- **Probe, Launcher & Live Rust Binary (`Measured`):** Probe Win32 `ctypes` phát hiện `WinSta0\exebox-<REDACTED_ID>` (`is_sandbox_desktop = true`, `EnumWindows = 0`) trong **`0.0098 ms`** median (`p95 = 0.014 ms`) `[EV-S2-06]`. `tdq_mcp_shrink.transform_rpc_response` tốn **`5.601 ms`** median (`p95 = 5.69 ms`) `[EV-S2-07]`. `node scripts/tdq_mcp_launcher.mjs caveman -- <exe> mcp --headed` đạt `node --check` OK (`49.91 ms`), stdio `tools/list` **`78.14 ms`** (`75` tools, `42,109 B`, `0 B` stderr với `TDQ_LOG=0`) `[EV-S2-07]`. Gọi trực tiếp **`plugins/tdq-workflow-agy/bin/tdq-dispatch.exe --event PreToolUse --mcp-guard --profile strict`** (`TDQ_USER_MCP_POLICY` rỗng) trên `8` tool đại diện (`snapshot`, `list_windows`, `click`, `launch`, `close_app`, `batch`, `sandbox_rm`, `sandbox_exec`) xác nhận **`8/8` khớp 100% (`all_match_mirror = true`)** với mirror Python `[EV-S2-16]`.

| Bộ phân loại trên `75` tool thật (`22` read · `43` write · **`10` destructive**) | `read` | `write` | `destructive` | Sai số kiểm toán thực nghiệm (`Verified`) |
|---|---:|---:|---:|---|
| **Ground Truth (gồm `desktop_launch` RCE)** | `22` | `43` | `10` | `10` destructive: `launch`, `close_app`, `clipboard_clear`, `dismiss_notification`, `dismiss_all_notifications`, `session_gc`, `batch`, `sandbox_install`, `sandbox_rm`, `sandbox_exec` |
| **`mcp_policy.py` v1 (server đã `trusted`)** `[EV-S1-08]`, `[EV-S2-08]`, `[EV-S4-06]` | **`75`** | `0` | `0` | **`53/75` FN (100% write/destructive bị hạ thành `read`)** do không bóc `desktop_` trước nhánh `trusted` |
| **`mcp_policy.py` v1 / `scanners.rs` (untrusted)** `[EV-S2-08]`, `[EV-S4-06]` | `0` | **`75`** | `0` | **`22/22` read bị đẩy lên `write`** & **`10/10` destructive bị hạ thành `write`** |
| **Rust v2 mirror & Live `tdq-dispatch.exe` (untrusted)** `[EV-S1-10]`, `[EV-S2-09]`, `[EV-S2-16]`, `[EV-S4-05]` | `0` | **`74`** | `1` | **`22/22` FP (`100%` read thành `Write`)** vì `words[0]=="desktop"`, và **`9/10` destructive lọt thành `Write`** (`ask` thay vì `deny`; chỉ bắt `desktop_sandbox_exec`) |

### 2.3 `Sim-C`: `tdq_setup.py --scan-json`, Slot `tdq_simulate_verify.py` & Routing `10` Prompt (`Verified`)

- **`tdq_setup.py --scan-json` (`TDQ_KHONG_CHAM_MAY=1`, `TDQ_LOG=0`):** Trả `exit 0` trong **`2,264.2 ms`**, `0 B` stderr, `claude_debt_count = 0`, **`agent_desktop_present = false`** `[EV-S2-10]`.
- **`scripts/tdq_simulate_verify.py:600-1322`:** Đã có sẵn `6` lớp `T1..T6` (`T6` là `_run_t6_agents_and_subagent_hooks`); do đó phương án chuẩn hóa thống nhất là **mở rộng `T3` (optional desktop handshake) và thêm slot mới `T7` (`_run_t7_desktop_and_policy_guard`)**, **giữ nguyên 100% `T6` hiện hữu** `[EV-S2-11]`, `[EV-S4-14]`.
- **Probe Routing `10` Prompt (`36` live skills vs `284` legacy `skill-index.json`):** **`5/10` prompt** (`hybrid_zalo_upload`, `native_desktop_test`, `visual_pixel_diff`, `multi_mcp_e2e`, `ambiguous_gui_api`) hụt năng lực desktop/visual kỳ vọng trong Top-3 `KhoBM25` live `[EV-S2-12]`, do thiếu từ khóa trong `DOMAIN_TRIGGERS` (`skill_cmd.rs:54-103`, `skill_inventory.py:64-110`), `skill_router.py` chưa nối hook, và tệp `docs/tdq/audit/skill-index.json` + `scripts/defaults/domains/designer.json` vẫn giữ skill v1 cũ `[EV-S2-12]`, `[EV-S3-13]`.

### 2.4 `Sim-D`: Mô hình 3D Chất lượng × Tốc độ × Token (`Modeled` · `Inferred`)

Áp dụng công thức neo vào hằng số `Sim-A/B` và `win-bench.json` (`facade_4_tools = 1,266 tok`, `launcher_ms = 78.14 ms`, `uia_snapshot_floor_ms = 45.78 ms`, `a11y_snapshot = 273 tok`, `screenshot_vlm = 1,196 tok/frame`, giả định `llm_turn_overhead_ms = 1,800 ms`, `Q = 0.40*grounding + 0.35*verification + 0.25*recovery`) `[EV-S2-13]`. **Lưu ý phản biện:** Điểm `quality_breakdown` là rubric phân tích do người thiết kế gán (không phải pass-rate thực nghiệm); Workflow #1 giả định LSP đã warm (bỏ qua cold-start `start_lsp`); Workflow #3 đã cộng đủ `1,266` tok Facade và `78.14 ms` launcher, nhưng độ trễ proxy runtime của `tdq_desktop_facade_mcp.mjs` vẫn ở trạng thái `Unverified` `[EV-M-02]`:

| Kịch bản Workflow (`Modeled`, `Inferred`) | Baseline đơn công cụ (`Q` · `ms` · `Token`) | Phối hợp 5 Tầng (`Q` · `ms` · `Token`) | Chênh lệch ước tính |
|---|---|---|---|
| **1. Sửa bug đa module Python/Rust** | `Grep-only`: `65.5` · `14,400.0 ms` · `11,200` tok | `LSP -> Grep -> Graphify` (warm LSP): `95.5` · `5,850.0 ms` · `2,180` tok | **`+30.0 Q`** · **`2.46×`** · **`-80.54%` tok** |
| **2. Debug Web UI + Console** | Chụp ảnh lặp: `50.8` · `12,000.0 ms` · `8,388` tok | `CDP A11y+Console+Net -> tdq_vision_diff`: `95.2` · `6,120.0 ms` · `2,649` tok | **`+44.4 Q`** · **`1.96×`** · **`-68.42%` tok** |
| **3. Hybrid Web Upload + OS Dialog (Zalo-style)** | `upload_file` lỗi + ảnh lặp: `29.2` · `14,600.0 ms` · `10,800` tok | `CDP -> Facade ValuePattern.SetValue + Witness -> CDP` (+`1,266` tok Facade, +`78.14 ms` launcher): `94.1` · `7,595.5 ms` · `4,325` tok | **`+64.9 Q`** · **`1.92×`** · **`-59.95%` tok** `[EV-S2-14]` |
| **4. Điều tra Kiến trúc Mới** | Tìm web thô: `59.3` · `12,600.0 ms` · `9,400` tok | `LSP/Grep + tavily-primary + probe`: `96.7` · `8,150.0 ms` · `4,120` tok | **`+37.4 Q`** · **`1.55×`** · **`-56.17%` tok** |

---

## 3. Kiến trúc Điều phối Đa MCP/Tools 5 Tầng Tự động & Bơm Ngữ cảnh `0 B`

```mermaid
flowchart TD
    T["Tác vụ người dùng"] --> D{"Định tuyến tự động theo tín hiệu bước"}
    D -->|"Symbol / Config / Module"| L1["Tầng 1: Code Intelligence<br/>LSP -> Grep -> Graphify"]
    D -->|"DOM / Console / Network"| L2["Tầng 2: Web Runtime (CDP)<br/>chrome-devtools + tdq devtool-mcp"]
    D -->|"Win32 Dialog / Native App"| L3["Tầng 3: Native OS Desktop<br/>agent-desktop 1.4.0 (Facade 4-tool)"]
    D -->|"Pixel Diff / Canvas Opaque"| L4["Tầng 4: Visual Verification<br/>tdq_vision_diff.py + Screenshot Fallback"]
    D -->|"Docs / API ngoài repo"| L5["Tầng 5: External Docs<br/>tavily-primary + Empirical Probe"]
    L1 -->|"H1: Sửa Web UI"| L2
    L2 -->|"H2: upload_file kẹt / OS Picker"| L3
    L3 -->|"H2: witness_diff window_closed"| L2
    L2 -->|"H1: A11y + Console + Net sạch"| L4
    L3 -->|"UIA rỗng @ref / Canvas"| L4
    L5 -->|"H3: Kiểm cờ & schema thật"| L1
```

### 3.1 Ma trận 5 Tầng, Thang QC UI 3 Bề mặt & 3 Hợp đồng Handoff Tường minh

| Tầng | Công cụ chính & Ngưỡng chuẩn | Chuẩn hóa điểm lệch / Ranh giới kỹ thuật đã xác minh |
|---|---|---|
| **Tầng 1: Code Intelligence** | `LSP -> Grep -> Graphify` (`start_lsp`, `rg`, `tdq_graphify.py`, `blast_radius <= 3` file `PreToolUse` gate) | `AGENTS.md:21`, `domain-mcp-first.md:9`, `analyze-research.md:38-44` cho phép chọn điểm vào theo truy vấn (`LSP` cho symbol, `Grep` cho literal/`tests/`/`docs/` do `.graphifyignore` bỏ qua), nhưng `state_cmd.rs:188,195` & `tdq_state.py:1710-1711` đang ghi lệch `"grep is the last layer"` `[EV-S3-01]`, `[EV-S3-02]`. |
| **Tầng 2: Web Runtime** | `chrome-devtools` (`take_snapshot` + `uid`, `list_console_messages`, `list_network_requests`, `tdq devtool-mcp` cổng `9222`) | Ưu tiên A11y text thay `take_screenshot`; `upload_file.json` chỉ nhận file local với browser instance và `handle_dialog` không điều khiển native Windows picker (`tdq_setup.py:1237`) -> điểm bàn giao sang Tầng 3 `[EV-S3-03]`, `[EV-S3-04]`. |
| **Tầng 3: Native OS Desktop** | `agent-desktop 1.4.0` (`desktop_list_windows -> desktop_snapshot --compact -> desktop_set_value / desktop_click`) | Chạy headless mặc định (`POLICY_DENIED` nếu đòi `--headed`); qua MCP ngoài sandbox shell (vẫn tuân UIPI); không có cờ `--since` `[EV-S3-05]`, `[EV-S3-07]`, `[EV-S1-15]`. |
| **Tầng 4: Visual Diff** | `tdq_vision_diff.py` (`threshold=0.02`, `<= 3` vòng, plateau `< 0.2%`, exit `3` Figma -> `pause --loai dau-vao-user`) | Chạy **SAU** Tầng 2/3; `take_screenshot` / `desktop_screenshot` cho LLM **chỉ** dùng khi `<canvas>` / WebGL / control custom rỗng `@ref` `[EV-S3-08]`. Cần mở rộng `qc.md:32` thành thang 3 bề mặt (Web / Native OS / Hybrid) `[EV-S3-09]`. |
| **Tầng 5: Docs + Probe** | `tavily-primary` (`search -> extract`, failover 1 lần `tavily-backup`), `gemini-api-docs`, `search_web` | Mọi cờ CLI/API rút từ web bắt buộc đối chiếu `<binary> --help` và `<appDataDir>/mcp/<server>/*.json` trước khi vào Spec `[EV-S3-07]`, `[EV-S3-10]`. |

**3 Hợp đồng Chuyển tầng (`Trigger -> Payload -> Fallback -> Witness`):**
1. **H1 (`Code -> Web -> Visual`):** Sau edit UI -> kiểm cổng `9222` (`tdq devtool-mcp`) -> `take_snapshot` + `list_console_messages` (`0` errors) + `list_network_requests` (`0` `4xx/5xx`) -> `tdq_vision_diff.py` (`<= 3` vòng) `[EV-S3-03]`, `[EV-S3-08]`.
2. **H2 (`Web -> Win32 File Dialog -> Web`, mẫu Zalo `Inferred` `[EV-S3-06]`):** Khi `upload_file` bị từ chối hoặc click web mở OS File Picker -> MCP `agent-desktop` chạy `desktop_list_windows` -> `desktop_snapshot --compact` -> ưu tiên **`desktop_set_value` (`ValuePattern.SetValue`, `delivered_verified`)** thay `desktop_type` (tránh `SendInput`/AutoComplete cắt đường dẫn) -> `desktop_click` nút `Open` thu `witness_diff: window_closed` -> quay lại `chrome-devtools` `take_snapshot` + `list_network_requests` xác nhận attachment & HTTP `2xx`.
3. **H3 (`Code + Docs + Empirical Probe`):** Ghép `tavily_extract` (`Tầng 5`) + đọc adapter repo (`Tầng 1`) + probe `<binary> --help` / schema thật để khóa chứng cứ thực tế (`Verified`) hoặc hạ cấp trung thực (`Single-source`/`Unverified`) `[EV-S3-07]`.

### 3.2 Cơ chế Chống Bloat & Bơm Ngữ cảnh `0 B` vào `AGENTS.md` (Nối SOTA 2025–2026)

- **Bằng chứng SOTA 2025–2026 (`Single-source` `[EV-S3-14]`, `[EV-S3-15]`):** Anthropic *Advanced Tool Use* ghi nhận `defer_loading: true` + Tool Search Tool cắt **~85%** token định nghĩa tool (`77K -> 8.7K`), tăng độ chính xác chọn tool trên **Opus 4 (`49% -> 74%`)** và **Opus 4.5 (`79.5% -> 88.1%`)**; Programmatic Tool Calling giảm **~37%** input token; Tool Use Examples tăng độ chính xác tham số từ **`72% -> 90%`**; kiến trúc Multi-MCP Gateway 2026 khuyến nghị giữ số tool chủ động dưới ngưỡng nhiễu `30–50`.
- **Thực tế Antigravity & Giải pháp 4 lớp (`0 B` vào `AGENTS.md`):** Đo cục bộ xác nhận Antigravity lưu lazy-load JSON từng tool trên đĩa (`357` file trong `<appDataDir>/mcp/`, `agent-desktop = 42,479 B`, `lsp = 54,254 B`, `chrome-devtools = 31,256 B`) `[EV-S3-10]`; suy luận khi mở `75` tên tool vào `<mcp_servers>` sẽ gây pha loãng chọn tool `[EV-S3-16]`. TDQ khắc phục qua 4 lớp giữ `AGENTS.md = 2,463 B` `[EV-S3-11]`, `[EV-S3-16]`:
  1. **Facade 4-tool Gateway + Tool Use Examples** trong schema (cắt 71/75 tên tool khỏi `<mcp_servers>`) `[EV-S2-04]`, `[EV-S3-14]`.
  2. **Rule `trigger: model_decision`** tại `domain-mcp-first.md` (`1,312 B`, `0 B` always-on) chứa ma trận 5 tầng & H1–H3 `[EV-S3-11]`.
  3. **Gợi ý đúng thời điểm tại Hook Event (`AGY v2.2.0`):** Chỉ **`SessionStart --silent-on-idle`** (`[TDQ:NEXT]`, `session_start.rs:387-418`) và **`PreToolUse`** (`--edit-guard`, `--shell-guard`, `--mcp-guard` `[TDQ:MCP-POLICY]` tại `pre_tool_use.rs:3265-3354`) thực sự được nối trong `hooks.json:1-52`. Còn `[TDQ:SEARCH]` (`:1740-1764`) và `[TDQ:DOC]` (`:2126-2147`, đẩy vào `queue_pending_reminder` nhưng không có `PreInvocation`/`PostInvocation` để xả) là **mã v1 chưa đấu dây trong `hooks.json:13-41`** (`[EV-S3-12]`) — muốn dùng lại ở request `build` phải gộp trong trần `<= 5` entries hiện hữu.
  4. **BM25 + `DOMAIN_TRIGGERS` (`0 B` nền):** Đồng bộ từ khóa desktop vào `skill_cmd.rs` / `skill_inventory.py`, sửa `designer.json` và nối `skill_router.py` (`KhoBM25`) `[EV-S3-13]`. Thước đo đánh giá tổ hợp mọi workflow dùng **3D Rubric (`Quality > Runtime ms > Context Cost`)**.

---

## 4. Bản thiết kế Triển khai Dual-Track Python/Rust (`19` File) & Chứng minh Ngân sách `v2.2.0`

Tuân thủ Kiến trúc Sạch (`hooks/` gọi `scripts/`, `scripts/` không import `hooks/`, `skills/` chỉ nhắc lệnh CLI, chỉ `tdq_state.py` ghi `state.json`, canonical tại `plugins/tdq-workflow-agy/scripts/` đồng bộ LF sang `scripts/` qua `sync_plugin_scripts.py`) `[EV-S4-01]`, `[EV-S4-02]`.

### 4.1 3 Bản vá Lỗi Nội bộ, Chống Bypass Facade (`H1`/`H2`/`H4`) & Ma trận `19` File

1. **Vá (a) `LSP -> Grep -> Graphify`:** Sửa `state_cmd.rs:188,195` và `tdq_state.py:1709-1711,1725` bỏ câu `"grep is the last layer"`, khớp `AGENTS.md:21` `[EV-S4-04]`.
2. **Vá (b) Bảo mật `desktop_*` / Facade & Đủ `10/10` Hành động Phá hủy (`H1`, `H2`, `L3`):** Đồng bộ `mcp_policy.py`, `pre_tool_use.rs`, `scanners.rs` và `mcp-policy.default.json`:
   - *Quy tắc tên server gạch nối (`L3`):* Bắt buộc đăng ký **`agent-desktop`** (hoặc `tdq-desktop-facade`), **không đặt `agent_desktop`** vì `extract_mcp_server_and_tool` (`pre_tool_use.rs:1003`) tách sai ở dấu `_` đầu tiên; bóc `desktop_` thống nhất trong `_strip_tool_prefix`/`strip_tool_prefix_lower`/`strip_tool_prefix` `[EV-S4-05]`.
   - *Đủ `10/10` hành động phá hủy (`H1`):* Đưa cả `launch`, `close_app`, `clipboard_clear`, `dismiss_notification`, `dismiss_all_notifications`, `session_gc`, `batch`, `sandbox_install`, `sandbox_rm`, `sandbox_exec` (cùng `rm`, `kill`, `terminate`, `purge`, `truncate`, `wipe`) vào `DESTRUCTIVE_VERBS` / kiểm word token (bỏ `clipboard_clear`, `dismiss_`, `launch` khỏi `write_prefixes`) `[EV-S4-06]`, `[EV-S4-07]`.
   - *Bảo vệ `launch`, `output_path`/`out` & `batch.commands_json` (`H1`, `H2`):* Nâng **`desktop_launch`** (thực thi tiến trình tùy ý + `args`) lên **`Destructive`** (`ask` + binary allowlist ngay cả ở `guided`); chỉ xếp `desktop_observe(action="screenshot")` là `Read` khi **không** truyền `output_path` (truyền `output_path` hoặc `trace_export(out=...)` phải nâng lên **`Write`** và khóa path nằm trong `${AGENT_DESKTOP_HOME}`/`docs/tdq/artifacts/`); ép mọi `action == "batch"` về **`Destructive` VÀ parse đệ quy `commands_json` fail-closed** trong cả `pre_tool_use.rs` lẫn `tdq_desktop_facade_mcp.mjs`; luôn tính `tier` **trước** `trusted_servers` để `Destructive` không bao giờ bị bypass `[EV-S4-06]`, `[EV-S4-11]`.
3. **Vá (c) Launcher, `CREATE_NO_WINDOW` & `agy_manifests.py:90` (`H4`):** Thêm `APPDATA\fnm\aliases\default` & `APPDATA\npm` vào `tdq_mcp_launcher.mjs`, thêm mode `"bin"`, tiêm `AGENT_DESKTOP_HOME`, chỉ đặt `windowsHide: false` khi nhận tường minh `--allow-headed` kèm `--headed`, miễn `CREATE_NO_WINDOW` ở `passthrough.rs:101-102` khi bật `TDQ_PASSTHROUGH_HEADED=1` `[EV-S4-08]`, `[EV-S4-09]`. Đồng thời bắt buộc sửa **file `#19` `tools/patches/agy_manifests.py:90`** (gọi bởi `tools/build_agy_plugin.py:583`) từ matcher hẹp `"mcp_.*(delete|...|blast_radius)|call_mcp_tool"` sang **`"mcp_.*|call_mcp_tool"`** khớp 1-1 `plugins/tdq-workflow-agy/hooks.json:33`, ngăn đóng gói plugin làm `--mcp-guard` bỏ lọt toàn bộ `desktop_*` & 4 Facade tools `[EV-S4-17]`.

| Nhóm module trong ma trận `19` file (`shard-4`) | File nguồn chính (Python/Node/JSON/Docs <-> Rust) | Build Rust? |
|---|---|---|
| Chính sách & Baseline MCP (`#1..4`) | `mcp-policy.default.json`, `mcp_policy.py` <-> `pre_tool_use.rs`, `scanners.rs` | **CÓ** (`include_str!`) |
| Chuẩn tìm mã (`#5..6`) | `plugins/.../scripts/tdq_state.py` <-> `state_cmd.rs:188,195` | **CÓ** |
| Launcher, Facade & Probe (`#7..12`) | `tdq_mcp_launcher.mjs`, `tdq_desktop_facade_mcp.mjs` *(MỚI)*, `tdq_setup_probe.mjs`, `tdq_setup.py`, `caveman_config.py` <-> `passthrough.rs` | **CÓ** (`passthrough.rs`) |
| Định tuyến & Smoke `T3`/`T7` (`#13..15`) | `skill_inventory.py`, `tdq_simulate_verify.py` (giữ `T6`, mở rộng `T3` + thêm `T7`) <-> `skill_cmd.rs:54-82` `[EV-S4-13]`, `[EV-S4-14]` | **CÓ** (`skill_cmd.rs`) |
| Luật on-demand & Build Manifest (`#16..19`) | `domain-mcp-first.md`, `tdq-setup/SKILL.md`, `qc.md` `[EV-S4-15]`, và **`tools/patches/agy_manifests.py:90`** (`[EV-S4-17]`) | Không |

### 4.2 Chứng minh Ngân sách `AGY-Native v2.2.0`, Build 3-OS & Rollback 1 Bước

- **Chứng minh toán học (`tests/test_agy_v2_budget.py:47-128`):** Baseline hiện đo là `AGENTS.md = 2,463 B (<= 2,500 B)`, `5` skill descriptions = `655 B`, `4` agent descriptions = `420 B` -> **Tổng `always-on = 3,538 B <= 5,000 B`**, `5` skills, `hooks.json = 5` entries / `3` events (`1,253 B`), `mcp_config.json = 3` servers `[EV-S4-03]`. Do toàn bộ tri thức mới đặt ở `domain-mcp-first.md` (`model_decision`), `tdq-setup/SKILL.md` (body) và `qc.md` (reference), thiết kế dự kiến đóng góp **`+0 B` `always-on`** (`Inferred` `[EV-S4-15]`).
- **Thứ tự Build 3-OS (`build-rust-hooks.yml:23-160`):** `plugins/.../scripts/` -> `sync_plugin_scripts.py` + `--check` -> `cargo test --locked` & `--release` (4 target 3-OS + `SHA256SUMS` v`2.2.0`) -> `pytest` (bao gồm matcher parity `hooks.json` vs `agy_manifests.py`) -> `agy plugin validate --strict` + `tdq_simulate_verify.py` `T1..T7` (`0 .pyc`) `[EV-S4-16]`.
- **Triển khai 3 Phase & Rollback 1 bước:** `Phase A` (vá bug + `agy_manifests.py:90` + routing) -> `Phase B` (`--with-agent-desktop` opt-in + **live MCP `WinSta0` probe** + `T7`) -> `Phase C` (`tdq_desktop_facade_mcp.mjs` mặc định, cổng PASS **`<= 6,000 B`** + test từ chối `batch` & `output_path`). Rollback runtime = `tdq_setup.py --without-agent-desktop` (hoặc gỡ khóa ở `~/.gemini/config/mcp_config.json` & `~/.tdq/mcp-policy.json`); rollback repo = `git revert` + `sync_plugin_scripts.py` + biên dịch lại `tdq-dispatch`.

---

## 5. Giới hạn, Phản biện & Mục Chưa Kiểm Chứng (`Unverified`)

1. **Hành vi macOS/Linux chưa đo trực tiếp (`Unverified` `[EV-M-01]`):** Toàn bộ benchmark và probe `WinSta0` chạy trên Windows (`win32`); hành vi `agent-desktop 1.4.0` (`--headed`) và Facade trên macOS (AX/TCC) và Linux (AT-SPI/Wayland) chưa kiểm chứng thực nghiệm.
2. **Độ trễ & ca góc thực tế của proxy `tdq_desktop_facade_mcp.mjs` (`Unverified` `[EV-M-02]`):** Do ràng buộc `Work kind: investigate`, Phase C chưa viết mã sản phẩm nên độ trễ chuyển tiếp stdio thực tế và lỗi biên `action` vẫn chưa đo trực tiếp.
3. **Phân tách nguồn thứ cấp & suy luận:** SOTA ngoài (`~85%`, `49%->74%`, `79.5%->88.1%`, `~37%`, `72%->90%`) giữ nhãn `Single-source` `[EV-S3-14]`, `[EV-S3-15]`; suy luận `stdio MCP -> WinSta0\Default` giữ `Inferred` `[EV-S1-15]` (chờ live probe ở Phase B); bảng điểm `8.30/8.10/7.65/6.15`, mô hình `Sim-D` (gồm giả định warm LSP và rubric gán tay), dự báo `+0 B` thiết kế và `STARTUPINFO` `SW_HIDE` giữ `Inferred` `[EV-S1-13]`, `[EV-S1-14]`, `[EV-S2-13]`, `[EV-S2-14]`, `[EV-S3-06]`, `[EV-S3-16]`, `[EV-S4-11]`, `[EV-S4-15]`.
4. **Ranh giới bảo mật bất biến:** Không có `--since` trên `v1.4.0` (`EV-S3-07`), chịu chặn UIPI với cửa sổ quyền Admin cao hơn (`EV-S3-05`), và tuyệt đối không đưa `agent-desktop` vào `V2_BASELINE_TRUSTED` mặc định toàn cục (`EV-S1-11`).
