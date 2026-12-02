# Shard 4 — Bản thiết kế Triển khai Dual-Track Python/Rust, Chứng minh Ngân sách `v2.2.0` & Ma trận Smoke `T1..T7`

Ngày: 2026-12-02 · Request: `2026-12-02-1329-tdq-desktop-multi-mcp` · Vai trò: `T1.4` (`Shard 4`)  
Trạng thái: **CHỈ-ĐỌC / BẢN THIẾT KẾ CHO REQUEST `build` TƯƠNG LAI** (`0` sửa đổi mã sản phẩm hay cấu hình máy thật).

---

## 1. Tóm tắt điều hành & Ranh giới Kiến trúc Sạch (`docs/kien-truc.md`)

Bản thiết kế này đóng gói toàn bộ thay đổi cần thiết cho request `build` kế tiếp nhằm: (1) đưa `agent-desktop 1.4.0` vào `tdq setup` dưới dạng add-on tùy chọn (`Native MCP opt-in` hoặc `4-tool Facade MCP`) vượt rào cách ly `WinSta0\exebox-*`, (2) vá đồng bộ `3` lỗi nội bộ đã xác minh (`state_cmd.rs` vs `AGENTS.md`, phân loại `desktop_*` ở `mcp_policy` v1/v2, và `buildSpawnSpec` / `windowsHide` / `CREATE_NO_WINDOW`), và (3) giữ nguyên **100% bất biến ngân sách `AGY-Native v2.2.0`** (`AGENTS.md = 2,463 B <= 2,500 B`, tổng `always-on = 3,538 B <= 5,000 B`, đúng `5` plugin skills, `hooks.json <= 5` entries trên `3` events).

### Kiểm chứng Bất biến Kiến trúc Sạch (`docs/kien-truc.md:21-29`)

| Luật kiến trúc (`source`) | Yêu cầu bắt buộc | Cách bản thiết kế tuân thủ |
|---|---|---|
| Chiều gọi `hooks/` -> `scripts/` (`docs/kien-truc.md:21-22`) | `hooks/` được gọi `scripts/`; `scripts/` **tuyệt đối không** import `hooks/` | `pre_tool_use.rs`, `scanners.rs`, `state_cmd.rs`, `skill_cmd.rs`, `passthrough.rs` giữ nguyên biên Rust; mọi script Python/Node mới (`tdq_desktop_facade_mcp.mjs`) chỉ nằm trong `scripts/`, không import ngược `hooks/` |
| Cấm chép code vào `skills/` (`docs/kien-truc.md:23-24`) | `skills/` chỉ nhắc tên lệnh CLI của `scripts/` | `tdq-setup/SKILL.md` và `qc.md` chỉ gọi `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_setup.py" --with-agent-desktop` và `tdq mcp approve`, không nhúng logic Python/JS |
| Quyền ghi `state.json` (`docs/kien-truc.md:25`) | Chỉ `scripts/tdq_state.py` ghi `docs/tdq/state.json` | Không module cài đặt/launcher/facade nào chạm `docs/tdq/state.json`; trạng thái setup chỉ ghi vào `${PLUGIN_DATA}/setup-state.json` qua `tdq_setup_state.py` |
| Vị trí code mới (`docs/kien-truc.md:26-28`) | Code mới bắt buộc nằm trong `scripts/` hoặc `hooks/` | `tdq_desktop_facade_mcp.mjs` đặt tại `plugins/tdq-workflow-agy/scripts/` và đồng bộ sang `scripts/` để Graphify index đầy đủ |
| Chiều đồng bộ Canonical (`scripts/sync_plugin_scripts.py:29-30`) | Nguồn chuẩn là `plugins/tdq-workflow-agy/scripts/` -> `scripts/` (LF) | Mọi sửa đổi Python/Node/JSON mặc định phải sửa ở `plugins/tdq-workflow-agy/scripts/` trước, rồi chạy `sync_plugin_scripts.py` (`0` drift, `0 .pyc`) |

---

## 2. Ma trận Vá Đồng bộ Dual-Track Python/Rust theo từng File

> Lưu ý vận hành: Mọi tệp dưới `plugins/tdq-workflow-agy/scripts/` là bản nguồn chuẩn được `scripts/sync_plugin_scripts.py:82-96` đồng bộ LF sang `scripts/`. Ký hiệu `<USER_HOME>`, `<FNM_DEFAULT>`, `<REPO_ROOT>`, `<PLUGIN_ROOT>`, `<PLUGIN_DATA>` thay thế toàn bộ đường dẫn cá nhân.

| # | File nguồn chuẩn (`path:line`) | Thay đổi đề xuất | Đối tác Dual-Track / Đồng bộ | Cần build Rust? | Kiểm Clean Architecture |
|---|---|---|---|---|---|
| 1 | `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json:13-59` | Bổ sung `read_prefixes` (`snapshot`, `find`, `is`, `status`, `version`, `permissions`, `clipboard_get`, `trace_show`, `sandbox_status`, `sandbox_list`; riêng `screenshot` & `observe` chỉ `read` khi không truyền `output_path`/`out`) & `write_prefixes` (`set_value`, `type`, `clear`, `focus`, `toggle`, `check`, `uncheck`, `expand`, `collapse`, `scroll`, `hover`, `mouse_`, `key_`, `minimize`, `maximize`, `restore`, `clipboard_set`, `act`, `window`, `screenshot_to_file`, `trace_export`). **Bỏ hẳn `clipboard_clear`, `dismiss_`, `launch` khỏi `write_prefixes`** | `scripts/defaults/mcp-policy.default.json` (qua `sync_plugin_scripts.py`); nhúng tĩnh vào `pre_tool_use.rs:332-333` & `scanners.rs:6` | **CÓ** (`include_str!`) | Chỉ dữ liệu JSON chuẩn |
| 2 | `plugins/tdq-workflow-agy/scripts/mcp_policy.py:32-46, 57-82, 169-177, 186-192, 360-380, 578-582` | Bóc tiền tố `desktop_` trong `_strip_tool_prefix` (kể cả server có `_` -> ưu tiên đặt tên gạch nối `agent-desktop`); kiểm `_DESTRUCTIVE_VERBS` theo word-boundary (`_` split) đủ cả **10/10 hành động phá hủy** (`launch`, `close_app`, `clipboard_clear`, `dismiss_notification`, `dismiss_all_notifications`, `session_gc`, `batch`, `sandbox_install`, `sandbox_rm`, `sandbox_exec`, `rm`, `kill`, `terminate`, `purge`, `truncate`, `wipe`); nâng `screenshot(output_path)` / `trace_export(out)` lên `write` + khóa path trong `${AGENT_DESKTOP_HOME}`/`docs/tdq/artifacts/`; kiểm đệ quy `batch.commands_json` fail-closed; thêm preset `"agent-desktop"`; chặn `trusted_servers` bỏ qua tầng `destructive` | `scripts/mcp_policy.py` <-> `pre_tool_use.rs` & `scanners.rs` | **CÓ** | Không import `hooks/` |
| 3 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:346-348, 1003, 1024-1078, 2681-2710, 3296-3306` | Đồng bộ `DESTRUCTIVE_VERBS` v1 với v2 (`purge`, `truncate`, `wipe`) và đủ **10/10 hành động phá hủy desktop** (`launch`, `close_app`, `clipboard_clear`, `dismiss_notification`, `dismiss_all_notifications`, `session_gc`, `batch`, `sandbox_install`, `sandbox_rm`, `sandbox_exec`, `rm`, `kill`, `terminate`); bóc `desktop_` trong `strip_tool_prefix_lower` (ưu tiên server gạch nối `agent-desktop` tránh lỗi `:1003`); nâng `desktop_observe(screenshot, output_path)` & `trace_export(out)` lên `Write`; luôn chạy `classify_*` trước `trusted_servers`; kiểm tra `args.action` + **parse đệ quy `commands_json` fail-closed khi `action == "batch"`** | `mcp_policy.py` & `scanners.rs` | **CÓ** | Thuần tầng `hooks/` |
| 4 | `hooks/rust/tdq-dispatch/src/cli/scanners.rs:30-42, 184-242, 398-404` | Đồng bộ `DESTRUCTIVE_VERBS` (đủ `10/10` destructive desktop), `MCP_PRESETS` (`agent-desktop`), `strip_tool_prefix` (bóc `desktop_`), `is_destructive_verb` theo word token, và thứ tự kiểm tra `destructive` trước `trusted.contains(&srv)` trong `classify_tool_tier` & `evaluate_check_payload` | `mcp_policy.py` & `pre_tool_use.rs` | **CÓ** | Thuần tầng `hooks/` |
| 5 | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188,195` | Đổi thông điệp B1 trong `ROW_QUICK_ANALYZE` từ `"graphify query plus grep ...; grep is the last layer"` sang chuẩn `LSP -> Grep -> Graphify` (`AGENTS.md:21`) | `plugins/tdq-workflow-agy/scripts/tdq_state.py:1709-1711` <-> `scripts/tdq_state.py` | **CÓ** | `state_cmd.rs` chỉ in checklist, không phá state schema |
| 6 | `plugins/tdq-workflow-agy/scripts/tdq_state.py:1709-1711` | Cập nhật `QUICK_PHASE_GUIDES["quick_analyze"]["checklist"][0]` khớp từng chữ với `state_cmd.rs:188` (`LSP -> Grep -> Graphify`) | `scripts/tdq_state.py` <-> `state_cmd.rs:188` | Không (nếu chỉ Python), đi kèm #5 | Duy nhất `tdq_state.py` ghi `state.json` |
| 7 | `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs:73-85, 386-424, 646-695` | Thêm `<APPDATA>/fnm/aliases/default` & `<APPDATA>/npm` vào `collectFnmDirs`/`buildUserBinDirs`; thêm mode `"bin"` trong `buildSpawnSpec` cho binary chung (như `agent-desktop`); tiêm `AGENT_DESKTOP_HOME` qua `buildChildEnv`; đặt `windowsHide: false` **chỉ** khi có cờ opt-in `--allow-headed` kèm `--headed` (mặc định giữ `windowsHide: true`) | `scripts/tdq_mcp_launcher.mjs`; đối chiếu `tdq_setup_probe.mjs:75-84` | Không | Node launcher thuần user-space |
| 8 | `hooks/rust/tdq-dispatch/src/cli/passthrough.rs:12,101-102` | Giữ `CREATE_NO_WINDOW` (`0x08000000`) mặc định cho 100% lệnh CLI (`test_no_window_flags.py`), chỉ miễn `CREATE_NO_WINDOW` khi `TDQ_PASSTHROUGH_HEADED=1` được bật tường minh cho tiến trình con GUI | `scripts/tdq_ten_lenh.py` (giữ nguyên mặc định ẩn cửa sổ) | **CÓ** | Không phá `test_no_window_flags.py` |
| 9 | `plugins/tdq-workflow-agy/scripts/tdq_desktop_facade_mcp.mjs` *(MỚI)* | Cổng JSON-RPC stdio 0-dependency nén `75` tools của `agent-desktop` thành đúng `4` tools (`desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system`, đo `5,063 B` / `-88.12%`), chặn/kiểm đệ quy `commands_json` của `batch`, khóa `output_path`/`out` vào `${AGENT_DESKTOP_HOME}`/`docs/tdq/artifacts/` và chuẩn hóa `ValuePattern.SetValue` | `scripts/tdq_desktop_facade_mcp.mjs` (qua `sync_plugin_scripts.py`) | Không | Nằm trong `scripts/`, 0 phụ thuộc `hooks/` |
| 10 | `plugins/tdq-workflow-agy/scripts/tdq_setup_probe.mjs:67-94, 367-395` | Thêm `probeAgentDesktop(dirs, safeEnv, platform)` và `probeWindowStation()` (báo `winsta0_desktop` nếu phát hiện `exebox-*`) vào JSON report `probeToolchain` | `scripts/tdq_setup_probe.mjs` <-> `tdq_setup.py` | Không | Read-only probe |
| 11 | `plugins/tdq-workflow-agy/scripts/tdq_setup.py:2850-2956, 3151-3249` | Thêm `_inspect_desktop_companion` + nhánh `agent-desktop` trong `_apply_optional_companions_agy` (chế độ opt-in `--with-agent-desktop [--desktop-mode facade|native]`, ghi user `~/.gemini/config/mcp_config.json` & `~/.tdq/mcp-policy.json`, cấu hình `AGENT_DESKTOP_HOME=${PLUGIN_DATA}/agent-desktop`, kiểm `WinSta0` qua `ctypes`); thiếu chỉ `SKIPPED` | `scripts/tdq_setup.py` | Không | Không đụng `~/.claude*`, tôn trọng `TDQ_KHONG_CHAM_MAY=1` |
| 12 | `plugins/tdq-workflow-agy/scripts/caveman_config.py:21, 262-293` | Hỗ trợ opt-in bọc `agent-desktop` khi dùng chế độ Native (`CAVEMAN_OPTIONAL_SERVERS`), bỏ qua bọc nếu server đã dùng `tdq_desktop_facade_mcp.mjs` (vì đã nén 94% và Caveman chỉ giảm `-1.17%` trên schema `agent-desktop`) | `scripts/caveman_config.py` | Không | Bảo toàn `caveman-mcp-config.bak.json` |
| 13 | `plugins/tdq-workflow-agy/scripts/skill_inventory.py:64-173` | Bổ sung token desktop/GUI/sandbox (`desktop`, `uia`, `headed`, `winsta0`, `sandbox`, `agent-desktop`) vào `DOMAIN_TRIGGERS` cho `tdq-setup` và `chrome-devtools`/`tdq-qc-report` | `scripts/skill_inventory.py` <-> `skill_cmd.rs:54-82` | **CÓ** (đồng bộ `DOMAIN_TRIGGERS`) | Chỉ dữ liệu match BM25 |
| 14 | `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs:54-82` | Đồng bộ hằng `DOMAIN_TRIGGERS` 1-1 với `skill_inventory.py` để `tdq skill --match` cho kết quả y hệt Python fallback | `skill_inventory.py` | **CÓ** | Không thay đổi `FRAMEWORK_SKILLS` (vẫn 5) |
| 15 | `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py:14, 945-965, 1259-1288` | Mở rộng `T3` (probe optional `agent-desktop` khi đã cấu hình), **giữ nguyên `T6` hiện hữu (`_run_t6_agents_and_subagent_hooks`)**, và bổ sung slot mới **`T7` (`_run_t7_desktop_and_policy_guard`)** kiểm `WinSta0` probe, parity matcher `hooks.json` (`agy_manifests.py:90`), ma trận `desktop_*` v1/v2 (đủ `10` destructive + `batch` + `output_path`), và ngân sách Facade `<= 6,000 B` dưới `TDQ_KHONG_CHAM_MAY=1` | `scripts/tdq_simulate_verify.py` | Không | Cô lập 100% trong `tdq_sim_*` |
| 16 | `plugins/tdq-workflow-agy/rules/domain-mcp-first.md:1-11` | Bổ sung bảng định tuyến 5 tầng (`Code LSP/Grep/Graphify` ↔ `Web CDP` ↔ `Desktop A11y` ↔ `Vision Diff` ↔ `Docs`), quy tắc `WinSta0` & opt-in `agent-desktop` (`trigger: model_decision`, `+0 B` `always-on`) | Không (chỉ tệp rule plugin) | Không | Không sửa `AGENTS.md` |
| 17 | `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md:43-58` | Bổ sung hướng dẫn cờ `--with-agent-desktop [--desktop-mode facade|native]`, biến `AGENT_DESKTOP_HOME` và giải thích cách ly `WinSta0\exebox-*` ở §3 Optional Companions (`+0 B` frontmatter `description`) | Không | Không | Chỉ nhắc lệnh CLI `tdq_setup.py` |
| 18 | `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md:32` | Bổ sung tầng Desktop A11y (`desktop_observe` / `desktop_snapshot`) song song Web CDP trước khi chạy `tdq_vision_diff.py` (`+0 B` `always-on`) | Không | Không | Tài liệu reference on-demand |
| 19 | `tools/patches/agy_manifests.py:90` *(gọi bởi `tools/build_agy_plugin.py:583`)* | **MỞ RỘNG MATCHER BẮT BUỘC:** Đổi chuỗi matcher `PreToolUse --mcp-guard` tại `:90` từ `"mcp_.*(delete\|remove\|drop\|destroy\|purge\|truncate\|wipe\|reset\|deploy\|push\|exec\|execute\|run\|start_lsp\|blast_radius)\|call_mcp_tool"` sang **`"mcp_.*\|call_mcp_tool"`** để khớp 1-1 với `plugins/tdq-workflow-agy/hooks.json:33`, ngăn `build_agy_plugin.py` ghi đè làm `--mcp-guard` bỏ lọt `desktop_*` và 4 Facade tools | `plugins/tdq-workflow-agy/hooks.json:33` + thêm parity assertion trong `test_agy_v2_budget.py` & `T7` | Không (Python build pipeline) | Ngăn regression lúc đóng gói plugin |

---

## 3. Thiết kế Chi tiết 3 Bản vá Lỗi Nội bộ TDQ

### 3.1 Lỗi (a): Chuẩn hóa Thứ tự Tìm kiếm `LSP -> Grep -> Graphify`

- **Hiện trạng đã xác minh:** `plugins/tdq-workflow-agy/rules/AGENTS.md:21` và `plugins/tdq-workflow-agy/rules/domain-mcp-first.md:9` đều quy định **`LSP -> Grep -> Graphify`**. Ngược lại, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188` và bản song song `scripts/tdq_state.py:1709-1711` viết: *"a vague concept -> graphify query plus grep over synonyms, merged; grep is the last layer"*.
- **Bản vá đề xuất:**
  - Cập nhật đồng bộ `state_cmd.rs:188` và `tdq_state.py:1709-1711` thành:
    `"B1 read the code — ALWAYS, never skipped. Order: LSP (mcp__lsp__* for symbols/callers; start_lsp if uninitialized) -> Grep (rg across synonyms for vague concepts) -> Graphify (graphify query for cross-module blast radius)."`
  - Cập nhật `state_cmd.rs:195` & `tdq_state.py:1725` (`forbidden`): `"Skipping B1; grepping a known symbol without LSP first; skipping Graphify on multi-module blast radius..."`
  - **Lý do kỹ thuật:** Giữ `LSP` là lớp số 1 cho ký hiệu chính xác, `Grep` là lớp số 2 nhanh cho từ khóa/chuỗi văn bản (`< 50ms` với `rg`), và `Graphify` là lớp số 3 cho đồ thị phụ thuộc liên-module thay vì ép `grep` xuống cuối.

### 3.2 Lỗi (b): Phân loại `desktop_*` giữa v1/v2 & Bảo vệ Nhánh `Destructive`

**Kết quả kiểm chứng thực nghiệm trên `75` tools của `agent-desktop 1.4.0`:**

| Nhóm tool mẫu (`agent-desktop 1.4.0`, `22` read / `43` write / **`10` destructive**) | `mcp_policy.py` v1 (untrusted) | `scanners.rs` `tdq mcp check` (untrusted) | `pre_tool_use.rs` v2 `--profile strict` & live `tdq-dispatch.exe` | Khi user trust `agent-desktop` (v1 & v2 hiện tại) | Tier mục tiêu chuẩn |
|---|---|---|---|---|---|
| `desktop_snapshot`, `desktop_list_windows`, `screenshot` (không `output_path`) | `write` | `write` (`allow` guided) | `Write` (`ask` strict) | `read` / `allow` | **`Read`** |
| `desktop_click`, `desktop_set_value`, `screenshot(output_path)` / `trace_export(out)` | `write` | `write` (`allow` guided) | `Write` (`ask` strict) | `read` / `allow` | **`Write`** (khóa path ghi đĩa) |
| **`desktop_launch`**, `desktop_close_app`, `desktop_sandbox_rm`, **`desktop_batch`**, `clipboard_clear`, `dismiss_*`, `session_gc`, `sandbox_install` | `write` | `write` (`allow` guided) | `Write` (`ask` strict) | `read` / `allow` | **`Destructive`** (`ask` + allowlist/`batch` đệ quy) |
| `desktop_sandbox_exec` | `write` | `write` (`allow` guided) | `Destructive` (`deny` strict) | `read` / `allow` | **`Destructive`** |

**Thiết kế vá đồng bộ cả 3 nơi (`mcp_policy.py`, `pre_tool_use.rs`, `scanners.rs`) + `mcp-policy.default.json` + `agy_manifests.py:90`:**

1. **Quy tắc đặt tên server gạch nối & Bóc tiền tố `desktop_` thống nhất (`[L3]`):**
   - Bắt buộc đăng ký tên server dùng gạch nối **`agent-desktop`** (hoặc `tdq-desktop-facade`), **tuyệt đối không đặt `agent_desktop`** — vì `extract_mcp_server_and_tool` (`pre_tool_use.rs:1003`) tách theo dấu `_` đầu tiên ở dạng eager `mcp_agent_desktop_*` và nhận nhầm server là `"agent"`. Đồng thời nâng cấp parser prefix trong `_strip_tool_prefix` / `strip_tool_prefix_lower` / `strip_tool_prefix` để nhận diện an toàn tiền tố `desktop_` (`desktop_snapshot -> snapshot`, `desktop_launch -> launch`, `desktop_close_app -> close_app`, `desktop_batch -> batch`, `desktop_sandbox_rm -> sandbox_rm`, `desktop_sandbox_exec -> sandbox_exec`).
2. **Đủ `10/10` hành động phá hủy (`[H1]`, `[H2]`):**
   - Đồng bộ `DESTRUCTIVE_VERBS` ở `pre_tool_use.rs:346` với v2 (`purge`, `truncate`, `wipe`) và bổ sung đủ **`10/10`** động từ/hành động phá hủy desktop: **`"launch"`**, `"close_app"`, `"clipboard_clear"`, `"dismiss_notification"`, `"dismiss_all_notifications"`, `"session_gc"`, **`"batch"`**, `"sandbox_install"`, `"sandbox_rm"`, `"sandbox_exec"`, `"rm"`, `"kill"`, `"terminate"`, `"shutdown"`.
   - **`desktop_launch` (RCE tùy ý + `args`):** Bắt buộc nâng từ `Write` lên **`Destructive`** (yêu cầu `ask` + allowlist binary ngay cả dưới `--profile guided`).
   - **`desktop_observe(action="screenshot", output_path)` & `trace_export(out)` (`[H2]`):** Chỉ `Read` khi `output_path` / `out` rỗng; hễ truyền `output_path` hoặc `out`, nâng lên **`Write`** và kiểm đường dẫn nằm trong `${AGENT_DESKTOP_HOME}` hoặc `docs/tdq/artifacts/`.
   - **Chống bypass `desktop_act(action="batch", commands_json)` (`[H1]`):** Bắt buộc mọi lời gọi `desktop_batch` / `desktop_act(action="batch")` về **`Destructive`**, VÀ parse đệ quy toàn bộ mảng `commands_json` theo kiểu **fail-closed** (JSON lỗi cú pháp -> `deny`; bất kỳ phần tử nào chứa `close-app`, `launch`, `sandbox`, `batch` lồng nhau... -> kế thừa mức tier cao nhất) ở cả `pre_tool_use.rs` lẫn `tdq_desktop_facade_mcp.mjs`.
3. **Không để `trusted_servers` vô hiệu hóa hàng rào `Destructive`:**
   - Trong `mcp_policy.py:578-585`, `scanners.rs:399-404`, `pre_tool_use.rs:1213-1215` (v1) và `pre_tool_use.rs:3297-3306` (v2): tính `tier` **TRƯỚC**; nếu `tier == "destructive"`, bỏ qua nhánh auto-allow của `trusted_servers` và yêu cầu khớp `approved_tools` hoặc `ask`/`deny` theo `guided`/`strict`.
   - Với **4-tool Facade**, `pre_tool_use.rs` & `mcp_policy.py` kiểm tra cả `norm.args["action"]`, `output_path`/`out`, và `commands_json` trước khi ra quyết định!
4. **Preset `"agent-desktop"` an toàn & mở rộng `agy_manifests.py:90` (`[H4]`):**
   - Thêm `"agent-desktop": {"servers": ["agent-desktop", "tdq-desktop-facade"], "description": "Opt-in Windows/OS desktop UI automation (launch, batch, close_app & sandbox destructive actions remain gated)."}` vào `mcp_policy.py:57` & `scanners.rs:35`. Đồng thời vá `tools/patches/agy_manifests.py:90` sang `"mcp_.*|call_mcp_tool"` để `tools/build_agy_plugin.py:583` không ghi đè làm `--mcp-guard` bỏ lọt `desktop_*` và Facade tools.

### 3.3 Lỗi (c): `tdq_mcp_launcher.mjs` (`bin` mode + `windowsHide`) & `passthrough.rs` (`CREATE_NO_WINDOW`)

1. **Giải quyết lệch `fnm`/`npm` path (`tdq_mcp_launcher.mjs:73-85` vs `tdq_setup_probe.mjs:80`):**
   - `tdq_setup_probe.mjs:80` tìm `path.join(appData, "fnm", "aliases", "default")` (`%APPDATA%\fnm\...`), trong khi `tdq_mcp_launcher.mjs:74-77` chỉ quét `HOME/.local/share/fnm`, `HOME/.fnm`, và `LOCALAPPDATA/fnm`. Thêm `envVars?.APPDATA` (`fnm\aliases\default` và `npm`) vào `collectFnmDirs` / `buildUserBinDirs` của `tdq_mcp_launcher.mjs`.
2. **Hỗ trợ mode `"bin"` trong `buildSpawnSpec` (`tdq_mcp_launcher.mjs:386-424`):**
   - Hiện tại `buildSpawnSpec` chỉ nhận `"npx" | "caveman-npx" | "lsp" | "caveman"`. Mở rộng thêm mode `"bin"`: phần tử đầu của `forwardedArgs` (hoặc `--cmd <name>`) được phân giải qua `findRealExecutable` trong `expandUserPath(...)`, dùng `wrapBatchSpawn` nếu là `.cmd`/`.bat` trên Windows.
3. **Điều kiện hóa `windowsHide` (`tdq_mcp_launcher.mjs:650,693`) & `CREATE_NO_WINDOW` (`passthrough.rs:12,102`):**
   - Giữ `windowsHide: true` làm **mặc định bất biến** cho mọi tiến trình headless (`lsp`, `tavily-primary`, `chrome-devtools`, `caveman`).
   - Chỉ khi `tdq_mcp_launcher.mjs` nhận cờ nội bộ `--allow-headed` (do `tdq_setup.py --with-agent-desktop` sinh ra cho entry GUI) **và** chuỗi đối số đích chứa `--headed`, `spawn(...)` mới đặt `windowsHide: false` để tiến trình MCP server kế thừa đúng quyền tương tác với desktop `WinSta0\Default` mà không bị ẩn cửa sổ UI cần thiết.
   - Tương tự, `passthrough.rs:101-102` giữ `CREATE_NO_WINDOW` mặc định để `tests/test_no_window_flags.py` giữ nguyên `100%` PASS, chỉ bỏ qua `creation_flags(CREATE_NO_WINDOW)` nếu biến môi trường `TDQ_PASSTHROUGH_HEADED=1` được set tường minh.

---

## 4. Thiết kế 4-Tool Facade MCP vs Native MCP Opt-in & `WinSta0` Probe

```mermaid
flowchart TD
    S["tdq_setup.py --with-agent-desktop"] --> P["tdq_setup_probe.mjs + WinSta0 ctypes probe"]
    P --> W{"Kiem moi truong chay"}
    W -->|"WinSta0\exebox-* (Terminal)"| T["Canh bao: CLI bi cach ly, phai dung stdio MCP"]
    W -->|"WinSta0\Default (Host IDE)"| M{"Che do --desktop-mode"}
    M -->|"facade (khuyen nghi)"| F["tdq_desktop_facade_mcp.mjs (4 tools, 5,063 B / -88.12%)"]
    M -->|"native (opt-in)"| N["tdq_mcp_launcher.mjs bin --allow-headed (75 tools, 42,609 B)"]
    F --> C["~/.gemini/config/mcp_config.json + AGENT_DESKTOP_HOME"]
    N --> C
```

| Khía cạnh thiết kế | Phương án Facade 4-Tool (`tdq_desktop_facade_mcp.mjs`) | Phương án Native Opt-in (`agent-desktop mcp --headed`) |
|---|---|---|
| Cách đăng ký trong `tdq setup` | Mặc định khi chạy `tdq setup --with-agent-desktop` (opt-in, ghi vào `~/.gemini/config/mcp_config.json`, **không** thêm vào `plugins/tdq-workflow-agy/mcp_config.json`) | Chọn qua `tdq setup --with-agent-desktop --desktop-mode native` |
| Số tool & chi phí schema | **4 tools** (`desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system`), **đo thật ở `Sim-A` phủ đủ `75/75` action = `5,063 B`** (`5,019 B` `tools[]`, `-88.12%`; name list `60 B` = `-96.03%`), cổng PASS **`<= 6,000 B`** (`<= 1,500` tok gồm Tool Use Examples) | **75 tools**, đo trực tiếp `42,609 B` raw; qua `tdq_mcp_shrink.py` còn `42,111 B` (**`-1.17%`**) |
| Xử lý `WinSta0\exebox-*` | Chạy qua stdio MCP của Antigravity trên `WinSta0\Default`; `tdq_setup_probe.mjs` + `tdq_setup.py` cảnh báo nếu gọi CLI trong `exebox-*` | Tương tự (stdio MCP chạy trên `WinSta0\Default`), dùng `tdq_mcp_launcher.mjs bin --allow-headed -- agent-desktop mcp --headed` |
| Cách ly dữ liệu `AGENT_DESKTOP_HOME` | `buildChildEnv` tiêm `AGENT_DESKTOP_HOME=${PLUGIN_DATA}/agent-desktop` (hoặc `~/.tdq/agent-desktop`) | Tiêm cùng biến `AGENT_DESKTOP_HOME` user-space, `0` ghi vào thư mục hệ thống |
| Bảo vệ `ValuePattern.SetValue` & `Effect Witness` | `desktop_act` ưu tiên gọi `desktop_set_value` trước `desktop_type` cho input đường dẫn/dialog và trả kèm snapshot delta | Phụ thuộc hướng dẫn trong `domain-mcp-first.md` (`model_decision`) |

---

## 5. Chứng minh Toán học Ngân sách Byte `AGY-Native v2.2.0`

Kiểm chứng theo đúng công thức trong `tests/test_agy_v2_budget.py:47-128` và đo trực tiếp trên repo hiện tại:

| Hạng mục ngân sách | Trần v2.2.0 (`test_agy_v2_budget.py`) | Đo Trước (`Before`) | Thay đổi (`Delta`) | Sau (`After`) | Kết luận |
|---|---|---|---|---|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | `<= 2,500 B` | `2,463 B` | **`+0 B`** | `2,463 B` | **ĐẠT** (còn dư `37 B`) |
| `description` của `5` plugin skills (`tdq-deep` 132, `tdq-plan` 131, `tdq-qc-report` 127, `tdq-setup` 135, `tdq-spec` 130) | Đúng `5` skills | `655 B` (`5` skills) | **`+0 B`** (`+0` skill) | `655 B` (`5` skills) | **ĐẠT** |
| `description` của `4` agents (`explorer` 107, `implementer` 109, `qc-tester` 104, `reviewer` 100) | `4` agents (`reviewer` read-only) | `420 B` (`4` agents) | **`+0 B`** | `420 B` (`4` agents) | **ĐẠT** |
| **Tổng `always-on` (`AGENTS + 5 skill desc + 4 agent desc`)** | **`<= 5,000 B`** | **`3,538 B`** | **`+0 B`** | **`3,538 B`** | **ĐẠT** (dư `1,462 B`) |
| `plugins/tdq-workflow-agy/hooks.json` | `<= 5` entries, `3` events, `0` Node wrapper | `5` entries / `3` events (`1,253 B`) | **`+0` entries / `+0 B`** | `5` entries / `3` events (`1,253 B`) | **ĐẠT** |
| `plugins/tdq-workflow-agy/mcp_config.json` | Không tràn schema mặc định | `3` servers (`lsp`, `chrome-devtools`, `tavily-primary`) | **`+0` server mặc định** | `3` servers (`agent-desktop` opt-in user-level) | **ĐẠT** (`0 B` khi chưa opt-in) |
| Tài liệu `model_decision` & on-demand (`domain-mcp-first.md`, `tdq-setup/SKILL.md`, `qc.md`) | Không tính vào `always-on` | `1,312 B` + `5,060 B` + `69` dòng | `~+1,400 B` on-demand | Chỉ nạp khi task chạm MCP/Setup/QC | **ĐẠT** |

**Chứng minh bất biến:**
$$\text{Total}_{\text{after}} = 2{,}463 + 655 + 420 = 3{,}538\text{ B} \le 5{,}000\text{ B}, \quad \Delta_{\text{always-on}} = 0\text{ B}$$
Toàn bộ tri thức định tuyến 5 tầng, quy tắc `WinSta0`, và hướng dẫn `--with-agent-desktop` đều chuyển sang `domain-mcp-first.md` (`trigger: model_decision`), `tdq-setup/SKILL.md` (body), và `qc.md` (reference), nên `test_always_on_prompt_budget_under_5000_bytes` và `test_five_progressive_skills_and_four_clean_agents_with_readonly_reviewer` vẫn xanh tuyệt đối.

---

## 6. Ma trận Smoke `T1..T7` Mở rộng `scripts/tdq_simulate_verify.py`

Hiện tại `scripts/tdq_simulate_verify.py:600-1288` đã chạy `6` lớp `T1..T6` trong sandbox tạm `tdq_sim_*`. Để không gây regression cho `T1..T6` hiện hữu mà vẫn kiểm định đầy đủ `agent-desktop` và `desktop_*`, bản thiết kế giữ nguyên Core Gate `T1..T5` và **`T6` hiện hữu (`_run_t6_agents_and_subagent_hooks`)**, mở rộng probe tùy chọn vào **`T3`**, và bổ sung slot mới **`T7` (`_run_t7_desktop_and_policy_guard`)** dưới `TDQ_KHONG_CHAM_MAY=1`:

| Lớp | Hiện trạng trong `tdq_simulate_verify.py` (`path:line`) | Mở rộng đề xuất cho request `build` | Điều kiện PASS (`TDQ_KHONG_CHAM_MAY=1`) |
|---|---|---|---|
| `T1` | `_run_t1_manifest_and_probe` (`:600-622`): `agy plugin validate` + `tdq_setup_probe.mjs` | `tdq_setup_probe.mjs` trả thêm khóa `agent-desktop` (`optional`) và `window_station` | `agy plugin validate` PASS; thiếu `agent-desktop` không làm FAIL `T1` |
| `T2` | `_run_t2_lifecycle_hooks` (`:765-791`): `SessionStart`, `PreToolUse`, `Stop` `< 50 ms` | Giữ nguyên (thêm đo `PreToolUse --mcp-guard` với `mcp__agent-desktop__desktop_snapshot` `< 50 ms`) | `exit 0`, JSON hợp lệ, latency `< 50 ms` |
| `T3` | `_run_t3_mcp_handshakes` (`:945-965`): `lsp` + `caveman` + optional `chrome`/`tavily` | Thêm optional `_probe_optional_desktop` (chỉ chạy khi user config hoặc env có `agent-desktop`, kiểm `tools/list` qua `tdq_desktop_facade_mcp.mjs` hoặc `bin`) | Core (`lsp` + `caveman`) PASS; optional `SKIPPED` nếu chưa cài |
| `T4` | `_run_t4_lsp_and_graphify` (`:1066-1088`): live `start_lsp` + `find_symbol` + `graphify` | Giữ nguyên | `symbol_found == True`, `rung6_ok == True`, `graph_ok == True` |
| `T5` | `_run_t5_rtk_and_archify` (`:1139-1158`): `rtk` + `rg` + sandbox `archify_delivery` HTML | Giữ nguyên | `collision == False`, `archify` tạo HTML trong sandbox |
| `T6` | `_run_t6_agents_and_subagent_hooks` (`:1259-1288`): 4 `agents/*.md` + subagent `edit-guard` | **Giữ nguyên 100%** để không đụng hợp đồng kiểm tra `agents/*.md` hiện hữu | 4 agents hợp lệ, `tdq-reviewer` chỉ-đọc, edit-guard PASS |
| **`T7`** *(MỚI)* | *(Chưa có slot cho desktop/WinSta0)* | **`_run_t7_desktop_and_policy_guard`:** (1) `WinSta0` sandbox probe (`ctypes` trên Windows / `SKIPPED` POSIX), (2) parity matcher `hooks.json` (`agy_manifests.py:90`), (3) ma trận `desktop_*` v1 (`mcp_policy.py` & `tdq-dispatch tdq mcp check`) vs v2 (`PreToolUse --mcp-guard`) đủ `22 read / 43 write / 10 destructive` + `batch.commands_json` + `screenshot(output_path)`, (4) ngân sách Facade `<= 6,000 B` & `always-on <= 5,000 B` | `desktop_*` phân loại 100% khớp giữa Python & Rust, `Destructive` (`10/10` + `batch`) bị chặn/hỏi kể cả khi server trusted, `Facade <= 6,000 B`, `0` chạm `~/.gemini/config/` & `state.json` |

---

## 7. Thứ tự Build 3-OS, Triển khai theo Phase & Kế hoạch Rollback 1 Bước

### 7.1 Thứ tự Build, Sync & Kiểm thử cho Request `build`

```powershell
# Bước 1: Chỉnh sửa canonical scripts & rules/skills trong plugins/tdq-workflow-agy/ + Rust hooks/rust/tdq-dispatch/
# Bước 2: Đồng bộ 1 chiều canonical scripts -> scripts/ và kiểm tra 0 drift
$env:PYTHONDONTWRITEBYTECODE="1"
py -3 -B -X utf8 scripts/sync_plugin_scripts.py
py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check

# Bước 3: Kiểm thử & biên dịch Rust (tại máy Windows và qua CI 3-OS .github/workflows/build-rust-hooks.yml)
cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked
cargo build --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --release
# CI 3-OS tạo: tdq-dispatch.exe (windows), tdq-dispatch-linux-x86_64 (musl), tdq-dispatch-darwin-arm64/x64 + SHA256SUMS + bin-versions.json (2.2.0)

# Bước 4: Chạy bộ test Python & parity
py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_mcp_policy_v2.py tests/test_no_window_flags.py tests/test_agy_launcher_v2.py tests/test_rust_dispatch_parity.py tests/test_plugin_scripts_parity.py tests/test_tdq_simulate_verify.py -q

# Bước 5: Kiểm tra plugin strict, smoke T1..T7 không chạm máy, và 0 .pyc
agy plugin validate --strict plugins/tdq-workflow-agy
$env:TDQ_KHONG_CHAM_MAY="1"
py -3 -B -X utf8 scripts/tdq_simulate_verify.py --plugin-root plugins/tdq-workflow-agy --khong-log --json
```

### 7.2 Lộ trình Triển khai theo Phase

| Phase | Phạm vi | Rủi ro | Tiêu chí chuyển pha |
|---|---|---|---|
| **Phase A** (Zero-risk bugfixes + Routing) | Vá `state_cmd.rs`/`tdq_state.py` (`LSP -> Grep -> Graphify`); vá `desktop_*` & đủ `10/10` `Destructive` + `batch` + `output_path` ở `mcp_policy.py`, `pre_tool_use.rs`, `scanners.rs`, `mcp-policy.default.json`; vá matcher `tools/patches/agy_manifests.py:90`; cập nhật `domain-mcp-first.md`, `qc.md`, `skill_inventory.py`/`skill_cmd.rs` | Rất thấp (không đổi hành vi default của user chưa cài `agent-desktop`) | `cargo test --locked` + `pytest` parity + `test_agy_v2_budget.py` + `hooks.json` matcher parity PASS |
| **Phase B** (`tdq setup` Opt-in + `WinSta0` + Launcher) | Thêm mode `bin` & `--allow-headed` (`windowsHide: false`) trong `tdq_mcp_launcher.mjs`; điều kiện hóa `passthrough.rs`; thêm `agent-desktop` + `WinSta0` probe trong `tdq_setup_probe.mjs`, `tdq_setup.py`, `tdq-setup/SKILL.md`; chạy **live MCP `WinSta0` probe** xác nhận tiến trình MCP chạy trên `WinSta0\Default`; thêm `T7` (giữ nguyên `T6`) trong `tdq_simulate_verify.py` | Thấp (cách ly hoàn toàn dưới cờ opt-in `--with-agent-desktop`) | `T1..T7` PASS dưới `TDQ_KHONG_CHAM_MAY=1`; live MCP `WinSta0` probe = `WinSta0\Default`; `test_no_window_flags.py` PASS |
| **Phase C** (4-Tool Facade MCP + Caveman Integration) | Bổ sung `tdq_desktop_facade_mcp.mjs` (`4` tools, lọc đệ quy `batch.commands_json` & path `output_path`/`out`), tích hợp `--desktop-mode facade|native` vào `tdq_setup.py` & `caveman_config.py` | Trung bình thấp (cần test pipe JSON-RPC thực tế trên `agent-desktop 1.4.0`) | **Facade schema `<= 6,000 B` (`<= 1,500` tok gồm Tool Use Examples)**; round-trip `desktop_observe`/`desktop_act` + test từ chối `batch` PASS; `0 .pyc` |

### 7.3 Kế hoạch Rollback 1 Bước (Không mất cấu hình người dùng)

Quy trình rollback 1 bước được tách riêng giữa tầng cấu hình runtime và tầng mã nguồn repo:

1. **Rollback cấu hình runtime người dùng (tức thời, 1 lệnh):**
   - Chạy `py -3 -B -X utf8 scripts/tdq_setup.py --without-agent-desktop` (hoặc gỡ khóa `"agent-desktop"` khỏi `~/.gemini/config/mcp_config.json` và `~/.tdq/mcp-policy.json`; nếu trước đó bật Caveman thì khôi phục qua `caveman_config.py` từ `~/.tdq/caveman-mcp-config.bak.json`).
   - Đặt biến môi trường/cờ `TDQ_DESKTOP_FACADE=0` hoặc gỡ `tdq-desktop-facade` để quay về chế độ `0` desktop MCP mà không ảnh hưởng `lsp`, `chrome-devtools`, `tavily-primary`.
2. **Rollback mã nguồn repo (1 bước Git):**
   - Thực hiện `git revert --no-edit <commit_or_range>` theo thứ tự ngược (`Phase C -> Phase B -> Phase A`), chạy lại `py -3 -B -X utf8 scripts/sync_plugin_scripts.py`, biên dịch lại `tdq-dispatch` (nếu chạm Rust) và xác nhận `agy plugin validate --strict plugins/tdq-workflow-agy` + `test_agy_v2_budget.py` PASS.
