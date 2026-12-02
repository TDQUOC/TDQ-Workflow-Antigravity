# Shard 1 — Tích hợp `agent-desktop` Add-on vào `tdq setup` dưới Bất biến `AGY-Native v2.2.0`

Ngày: 2026-12-02 · Request: `2026-12-02-1329-tdq-desktop-multi-mcp` · Task: `T1.1` · Nhánh: cô lập (`branch`)
Phạm vi: Phân tích chỉ-đọc mã nguồn `TDQ-Workflow-Antigravity`, chuẩn `agy-customizations`, môi trường `agent-desktop 1.4.0` trên Windows và chấm điểm trọng số 4 phương án tích hợp vào `tdq setup`.

> **Tóm tắt quyết định:** Trong Antigravity trên Windows, `run_command` chạy trong trạm cửa sổ cách ly `WinSta0\exebox-*` (không thấy cửa sổ người dùng), còn stdio MCP server cấu hình qua `~/.gemini/config/mcp_config.json` chạy trên `WinSta0\Default` thật. **Phương án 2 (Facade/Gateway MCP nén `75 -> 4` tool)** đạt điểm cao nhất (**8.30 / 10**) nhờ cắt giảm triệt để độ phình ngữ cảnh và pha loãng tên tool, nhưng đòi hỏi duy trì thêm lớp proxy đa nền tảng; **Phương án 1 (Native MCP opt-in)** đạt **8.10 / 10** là nền tảng triển khai bước 1 ít rủi ro nhất (`0` proxy mới) trước khi nâng cấp sang Facade. Cả hai phương án đều bảo toàn 100% bất biến `AGY-Native v2.2.0` (`AGENTS.md = 2,463 / 2,500 B`, `always-on = 3,538 / 5,000 B`, đúng `5` plugin skills) và chỉ khả thi sau khi vá 6 nút thắt Windows/TDQ đã chứng minh bằng `path:line` bên dưới.

---

## 1. Hợp đồng tải tùy biến Antigravity (`agy-customizations`) & Ràng buộc `v2.2.0`

### 1.1 Thứ tự ưu tiên tải của Antigravity (`agy-customizations`)
Theo `agy-customizations/SKILL.md:67-98`, `docs/rules.md:29-40` và `docs/mcp_servers.md:17-23, 86-92`:
1. **Thứ tự ưu tiên từ cao xuống thấp (`SKILL.md:67-78`):**
   - `(1)` **Workspace Project**: `.agents/`, `GEMINI.md`, `AGENTS.md` đi ngược từ CWD lên gốc repo.
   - `(2)` **Declared Configurations**: `skills.json` / `plugins.json` trong workspace.
   - `(3)` **Global Discovery**: `~/.gemini/config/` (áp dụng cho mọi phiên trên máy, bao gồm `~/.gemini/config/mcp_config.json`).
   - `(4)` **Built-in Customizations**: skill dựng sẵn gắn theo tên.
   - `(5)` **Global Declared Configurations**: khai báo JSON toàn cục.
2. **Phân biệt `mcp_config.json` cấp Plugin vs cấp User (`docs/mcp_servers.md:17-23, 86-92`):**
   - `plugins/<plugin_name>/mcp_config.json`: tự động kích hoạt **mọi lúc** plugin được bật (`plugins/tdq-workflow-agy/mcp_config.json:1-30` hiện bật sẵn `lsp`, `chrome-devtools`, `tavily-primary`). Nếu nhồi `agent-desktop` (`75` tool, `42,575 B` compact JSON / `44,563 B` mảng `tools` / `44,778 B` JSON-RPC envelope) vào `mcp_config.json` của plugin, mọi phiên chat — kể cả phiên chỉ sửa backend/CLI — đều gánh 75 tên tool trong `<mcp_servers>`.
   - `~/.gemini/config/mcp_config.json`: phạm vi toàn cục do `tdq setup` ghi có opt-in (`--with-agent-desktop`), hoặc tách vào plugin phụ trợ tùy chọn (quản lý qua `scripts/plugin_tiers.py:23-33, 169-195` với `on_demand`).
3. **Nạp lũy tiến (`Progressive Disclosure`, `SKILL.md:83-93`, `docs/rules.md:29-40`):**
   - Chỉ `always_on` (`AGENTS.md`, `GEMINI.md`) và phần `name` + `description` của `SKILL.md` / `agents/*.md` bị nạp vô điều kiện vào context nền.
   - Rule có frontmatter `trigger: model_decision` (`plugins/tdq-workflow-agy/rules/domain-mcp-first.md:1-4`) chỉ nạp khi mô hình khớp ngữ cảnh (trần mỗi file `24,000 B`, ngân sách tổng rules `20,000` tokens tách biệt với ngân sách MCP/skills).
   - Tài liệu trong `skills/<name>/references/*.md` tốn **0 B** trong `always-on` cho tới khi agent chủ động đọc.

### 1.2 Chứng minh ngân sách `AGY-Native v2.2.0` (`tests/test_agy_v2_budget.py`)
Đo trực tiếp trên workspace hiện tại (`py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py -q` → `5 passed in 0.09s`):

| Thành phần bị khóa | Ràng buộc trong test | Đo thực tế hiện tại | Khoảng đệm còn lại | Hệ quả thiết kế Add-on |
|---|---|---|---|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | `<= 2,500 B` (`test_agy_v2_budget.py:52`) | `2,463 B` (`AGENTS.md:1-22`) | **`37 B`** | **Cấm** thêm hướng dẫn `agent-desktop` vào `AGENTS.md` (chỉ đủ chỗ sửa vài chữ nếu cần; thực tế phải giữ `0 B` tăng thêm). |
| `5` skill `description` | Cộng dồn vào trần `5,000 B` (`:54-58`) | `655 B` (`tdq-deep` 132, `tdq-plan` 131, `tdq-qc-report` 127, `tdq-setup` 135, `tdq-spec` 130) | Nằm trong tổng | Không thể thêm skill thứ 6: `test_agy_v2_budget.py:93-97` khóa cứng `actual_skills == ["tdq-deep", "tdq-plan", "tdq-qc-report", "tdq-setup", "tdq-spec"]`. |
| `4` agent `description` | Cộng dồn vào trần `5,000 B` (`:59-63`) | `420 B` (`tdq-explorer` 107, `tdq-implementer` 109, `tdq-qc-tester` 104, `tdq-reviewer` 100) | Nằm trong tổng | Giữ nguyên 4 agent; `tdq-reviewer.md` bắt buộc chỉ-đọc (`:109-112`). |
| Tổng `always-on` | `<= 5,000 B` (`:64-68`) | **`3,538 B`** | `1,462 B` | Tuyệt đối không phình `AGENTS.md` hay thêm skill/agent mới. |
| `plugins/tdq-workflow-agy/hooks.json` | `<= 5` entries, đúng `3` events (`:80-90`) | `5` entries (`SessionStart`, `PreToolUse`, `Stop`), gọi thẳng `bin\tdq-dispatch.exe` (`hooks.json:1-52`) | **`0` slot trống** | Không được thêm hook entry thứ 6 hay Node wrapper (`tdq_hook_launcher.mjs`); mọi kiểm tra `desktop_*` phải gộp vào `--mcp-guard` (`hooks.json:33-40`) của `tdq-dispatch`. |

**Kết luận vị trí đặt tài liệu `agent-desktop`:** Hướng dẫn điều phối thuộc `domain-mcp-first.md` (`trigger: model_decision`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md:1-11`), quy trình cài đặt thuộc `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md` (`:43-58` mục 3 Add-ons & Optional Companions) + file tham chiếu tùy chọn `skills/tdq-setup/references/agent-desktop.md` (`0 B` always-on), và quy chuẩn test UI thuộc `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md:32`.

---

## 2. Phân tích gốc rễ 6 Nút thắt Windows / TDQ (Kèm `path:line` & Thực chứng)

### Blocker 1 — Bẫy Sandbox Desktop `WinSta0\exebox-*` vs `WinSta0\Default` & `AGENT_DESKTOP_HOME` ACL
- **Thực chứng môi trường:** Chạy `GetProcessWindowStation` + `GetThreadDesktop` qua Python `ctypes` trong phiên `run_command` trả về `WinSta0\exebox-<REDACTED_ID>` (`Verified` `[EV-S1-03]`, không phải `WinSta0\Default`). Trong trạm cách ly này, tiến trình CLI bị tách khỏi desktop tương tác của người dùng nên không liệt kê hay thao tác được cửa sổ GUI thật (như hộp thoại File Open của hệ điều hành).
- **Cơ chế vượt hợp lệ (`Inferred` `[EV-S1-15]`):** Stdio MCP server khai báo trong `~/.gemini/config/mcp_config.json` được Language Server của Antigravity khởi chạy (`agy-customizations/docs/mcp_servers.md:48-57`); theo quan sát phiên trước ở `brief:24`, tiến trình MCP này chạy trên `WinSta0\Default` thật ngoài sandbox shell (bắt buộc bổ sung **live MCP `WinSta0` probe** ở Phase B để xác minh trực tiếp).
- **Cô lập trạng thái & ACL (`AGENT_DESKTOP_HOME`):** Qua kiểm tra `agent-desktop-win32-x64.exe --help`, binary `1.4.0` hỗ trợ biến môi trường `AGENT_DESKTOP_HOME` để dời thư mục gốc trạng thái (mặc định `<USER_HOME>\.agent-desktop`) sang đường dẫn tuyệt đối do TDQ quản lý (ví dụ `${PLUGIN_DATA}/agent-desktop`). Tham chiếu mô hình bảo vệ file riêng tư sẵn có tại `scripts/tdq_setup_state.py:148-165` (`resolve_plugin_data_dir`, tôn trọng `TDQ_KHONG_CHAM_MAY=1`) và `scripts/tdq_setup_state.py:593-620` (`_apply_private_permissions` dùng `icacls <path> /inheritance:r /grant:r <principal>:F` trên Windows).

### Blocker 2 — Lệch Shim `fnm` vs `AppData\Roaming\npm` & `.npmrc` `allow-scripts` chặn `postinstall.js`
- **Thực chứng môi trường trên Windows:**
  - Cả `<FNM_DEFAULT>\agent-desktop.cmd` (**`agent-desktop 1.4.0`**) và `<APPDATA_NPM>\agent-desktop.cmd` (**`agent-desktop 1.1.0`**) cùng tồn tại trên máy! Nếu `PATH` đứng trước `<APPDATA_NPM>` thay vì `<FNM_DEFAULT>`, phiên bản `1.1.0` cũ bị gọi nhầm (mất cờ/sửa lỗi của `1.4.0`).
  - Trong `<USER_HOME>\.npmrc` có cấu hình `allow-scripts=9router`. Trong gói `agent-desktop@1.4.0`, `package.json` khai báo `"scripts": {"postinstall": "node scripts/postinstall.js"}` — khi bị `.npmrc` chặn, `npm` không chạy `postinstall.js` để link thẳng binary bản địa.
  - Hệ quả ghi nhận ngay trong `bin/agent-desktop:16-28`: mỗi lần gọi qua shim Node, wrapper phải in cảnh báo `LAUNCHER_NOTICE` và chịu **~125 ms phụ trội mỗi lần gọi** trước khi spawn `bin/agent-desktop-win32-x64.exe` (trong gói đã đóng gói sẵn đủ binary `win32-x64.exe`, `win32-arm64.exe`, `darwin-*`, `linux-*`).
- **Lệch tìm thư mục `fnm` giữa `tdq_setup_probe.mjs` và `tdq_mcp_launcher.mjs`:**
  - `scripts/tdq_setup_probe.mjs:75-85` đã tìm đúng `APPDATA\fnm\aliases\default` (`:80`) và `.local\share\fnm\aliases\default` (`:81`), nhưng hiện chỉ probe `git, node, uv, python, agy, agent-lsp, rtk, rg, browser, archify` (`:373-388`) — **chưa có** probe cho `agent-desktop`.
  - Ngược lại, `scripts/tdq_mcp_launcher.mjs:73-85` trong `collectFnmDirs` chỉ đẩy `envVars.LOCALAPPDATA\fnm` (`:75-76`), **bỏ sót** `APPDATA\fnm\aliases\default`! Khi `PATH` của MCP bị thu gọn, `tdq_mcp_launcher.mjs` có thể không tìm thấy bản `fnm` `1.4.0`.
- **Lưu ý flag `--since`:** Kiểm tra trực tiếp `agent-desktop-win32-x64.exe --help` và `snapshot --help` cho kết quả `has_since_in_help: False, False`. **`agent-desktop 1.4.0` KHÔNG có cờ `--since`** — mọi tài liệu hay wrapper tuyệt đối không được giả định hay truyền `--since`.

### Blocker 3 — `tdq_mcp_launcher.mjs` thiếu chế độ binary chung, `windowsHide: true` & `passthrough.rs` `CREATE_NO_WINDOW`
- **Thiếu mode binary tổng quát (`scripts/tdq_mcp_launcher.mjs:386-424`):** Hàm `buildSpawnSpec(mode, ...)` chỉ hỗ trợ đúng 4 giá trị: `"npx"`, `"caveman-npx"`, `"lsp"`, `"caveman"`. Mọi `mode` khác (như `"bin"` hoặc `"desktop"`) rơi xuống `:423` và ném lỗi `Unsupported MCP launcher mode`. Ngoài ra `:684-687` mặc định fallback binary về `"agent-lsp"`.
- **Cứng cờ ẩn cửa sổ (`tdq_mcp_launcher.mjs:650, :693` và `passthrough.rs:12, :101-102`):**
  - `runCavemanProxy` (`tdq_mcp_launcher.mjs:650`) và `main` (`:693`) đều gán cứng `windowsHide: true` trong `spawn(...)`.
  - `hooks/rust/tdq-dispatch/src/cli/passthrough.rs:12, :101-102` gán cứng `CREATE_NO_WINDOW = 0x08000000` cho mọi lệnh `tdq <group>` gọi qua Python.
  - **Tác động lên `--headed` GUI (`Inferred` từ hành vi `STARTUPINFO` của Win32 / Node `libuv`, tách biệt khỏi lỗi MCP stdio):** Với tiến trình MCP server chạy stdio, `windowsHide: true` là cần thiết để không nháy cửa sổ terminal `conhost.exe`; thao tác UIA/`SendInput` vào cửa sổ GUI đã mở sẵn trên `WinSta0\Default` không bị ảnh hưởng bởi console ẩn của MCP. Tuy nhiên, nếu MCP server (sinh ra với `windowsHide: true` -> `STARTF_USESHOWWINDOW` + `SW_HIDE`) gọi `desktop_launch` mở một ứng dụng GUI con mà `agent-desktop` không reset cờ show window, tiến trình con có thể kế thừa trạng thái cửa sổ ẩn (`SW_HIDE`) và làm trượt kiểm tra kích hoạt cửa sổ (`--activate`). Cần cho phép `tdq_mcp_launcher.mjs` cấu hình tường minh hoặc phân tách `windowsHide` theo `mode` và ưu tiên gọi trực tiếp binary native `.exe` không qua `.cmd`/`cmd.exe`.

### Blocker 4 — Hai lỗi NGƯỢC NHAU của `mcp-policy` trên tiền tố `desktop_*` (`pre_tool_use.rs` & `mcp_policy.py`)
Kiểm tra trực tiếp `tools/list` từ `agent-desktop-win32-x64.exe mcp --headed` xác nhận toàn bộ **`75 / 75` tool đều mang tiền tố `desktop_`** (`desktop_snapshot`, `desktop_click`, `desktop_type`, `desktop_list_windows`, `desktop_status`, `desktop_sandbox_exec`, ...). Điều này phơi bày **cặp lỗi ngược chiều** giữa v1 và v2:

1. **Lỗi v1 — Âm tính giả (`False-Negative`: `desktop_click` bị xếp là `read`!):**
   - Vị trí mã nguồn: `scripts/mcp_policy.py:186-192, 360-380` và `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1039-1078` (`classify_mcp_tier_rust`).
   - Cơ chế: `_matches_any_prefix` (`mcp_policy.py:190-191`) và `matches_any_prefix` (`pre_tool_use.rs:1039-1043`) chỉ so `starts_with` theo đầu chuỗi. Vì tên tool là `desktop_click`, `desktop_type`, `desktop_sandbox_exec` (bắt đầu bằng `desktop_`, không phải `click`, `write_`, `exec`), **0/75 tool** khớp `write_prefixes` (`mcp_policy.py:115-141`) hoặc `DESTRUCTIVE_VERBS` (`mcp_policy.py:32-46`, `pre_tool_use.rs:346-348`).
   - Sau đó, khi server được user tin cậy (`srv in _effective_trusted_servers()` tại `mcp_policy.py:373-374`, hoặc `is_full_trusted` tại `pre_tool_use.rs:1070-1071`), hàm phân loại **trả thẳng `"read"` cho cả `desktop_click`, `desktop_type`, `desktop_close_app`, `desktop_sandbox_exec`**! (Đã chạy kiểm chứng thực tế trên `mcp_policy.classify_tool_tier('agent-desktop', t, pol)` khi host tin cậy `agent-desktop`: `Counter({'read': 75})`!). Khi chưa trusted (`TDQ_USER_MCP_POLICY` rỗng), v1 rơi xuống `:380` / `:1077` trả `"write"` cho tất cả 75 tool — tức `desktop_sandbox_exec` vẫn bị hạ cấp từ `destructive` xuống `write`!
   - Ghi nhận thêm độ lệch Python vs Rust v1: `pre_tool_use.rs:1211-1213` đòi `is_full_trusted` phải có mặt đồng thời trong cả user `trusted_servers` LẪN `baseline_trusted` (`scripts/defaults/mcp-policy.default.json`), trong khi `mcp_policy.py:579` cho phép ngay nếu có trong user `trusted_servers`.

2. **Lỗi v2 — Dương tính giả (`False-Positive`: `desktop_snapshot` / `desktop_list_windows` / `desktop_status` bị xếp là `Write`!):**
   - Vị trí mã nguồn: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:2657-2710` (`split_tool_words`, `V2_READ_WORDS`, `classify_mcp_v2_tier`) và `:3265-3307` (`handle_mcp_guard_v2`).
   - Cơ chế: `split_tool_words("desktop_snapshot")` tách thành `["desktop", "snapshot"]`. Trong `classify_mcp_v2_tier`:
     - Nhánh `Destructive` (`:2695-2700`) duyệt `.iter().any(...)` trên toàn bộ mảng từ, nên bắt đúng `desktop_sandbox_exec` (`["desktop", "sandbox", "exec"]`).
     - Nhưng nhánh `Read` (`:2702-2708`) chỉ kiểm tra một số tên cố định (`blast_radius`, `start_lsp`, `take_snapshot`, `take_screenshot`, `wait_for`, `type_hierarchy`) hoặc **`words.first().is_some_and(|w| V2_READ_WORDS.iter().any(|r| w == r))`** (`:2705`)!
     - Vì `words.first()` của mọi tool `agent-desktop` luôn là **`"desktop"`** (không nằm trong `V2_READ_WORDS` ở `:2686-2690`), toàn bộ lệnh chỉ-đọc như **`desktop_snapshot`**, **`desktop_list_windows`**, **`desktop_status`**, **`desktop_get`**, **`desktop_find`**, **`desktop_screenshot`**, **`desktop_version`** đều trượt qua nhánh `Read` và bị xếp thành **`McpV2Tier::Write`** (`:2709`)!
   - Hậu quả: Nếu user chưa chạy `tdq mcp approve --server agent-desktop` và bật profile `strict` (`resolve_mcp_v2_decision` ở `:3255-3261`), mọi thao tác quan sát màn hình vô hại đều bị hỏi xác nhận `[TDQ:MCP-POLICY]`. Ngoài ra, nếu tên server có dấu gạch dưới (vd. `agent_desktop`) và tool gọi ở dạng eager `mcp_agent_desktop_desktop_snapshot` không kèm `server_name`, `extract_mcp_server_and_tool` (`:1003`) sẽ tách sai ở dấu `_` đầu tiên thành `("agent", "desktop_desktop_snapshot")`.

### Blocker 5 — Thiếu `agent-desktop` trong Baseline, Policy Default & Presets
Kiểm tra 4 bảng cấu hình song hành đều **vắng mặt** `agent-desktop` (và mọi alias `desktop` / `agent-desktop-facade`):
- `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:2504-2515`: `V2_BASELINE_TRUSTED` chỉ có `lsp`, `context7`, `gemini-api`, `chrome-devtools`, `playwright`, `graphify`, `tavily-primary`. (Lưu ý bảo mật: với công cụ điều khiển desktop/chuột/phím như `agent-desktop`, **không nên** tự động nhét vào `V2_BASELINE_TRUSTED` mặc định toàn cục; nên giữ mô hình **opt-in qua `tdq setup` / `tdq mcp approve` hoặc tách read-only preset riêng** sau khi sửa lỗi `classify_mcp_v2_tier`!).
- `scripts/defaults/mcp-policy.default.json:4-12` & `scripts/mcp_policy.py:86-94`: `trusted_servers` chưa có `agent-desktop`.
- `scripts/mcp_policy.py:57-82` & `hooks/rust/tdq-dispatch/src/cli/scanners.rs:35-42`: `MCP_PRESETS` chỉ có `sonarqube`, `orca-security`, `harness`, `arize`, `figma`, `stripe`.
- `scripts/setup_status.py:52-59`: `CONG_CU` chỉ kiểm tra `graphify`, `agent-lsp`, `rtk`, `rg` — chưa hiển thị trạng thái `agent-desktop` (version, shim `fnm` vs `npm`, `AGENT_DESKTOP_HOME`).

### Blocker 6 — Ràng buộc ngân sách `AGY-Native v2.2.0` & Điểm gắn `tdq setup`
- `plugins/tdq-workflow-agy/rules/AGENTS.md` hiện dài **`2,463 B` / `2,500 B`** (`37 B` đệm).
- `tests/test_agy_v2_budget.py:93-97` cấm thêm skill thứ 6; `:80-90` cấm thêm hook entry thứ 6.
- `scripts/tdq_setup.py:2901-2955` (`scan_setup_manifest`), `:3119-3148` (`_apply_addons_agy`), `:3151-3187` (`_apply_optional_companions_agy`) đã có sẵn khung `Optional Add-on Gate` (thiếu chỉ `SKIPPED`, không chặn `Core Gate`) và mô hình opt-in riêng `caveman_config.py` + `tdq_simulate_verify.py` (`T1..T6`). Đây chính là điểm neo tự nhiên nhất để gắn add-on `agent-desktop`.

---

## 3. Ma trận chấm điểm trọng số 4 phương án tích hợp vào `tdq setup`

### Tiêu chí & Trọng số (Tổng = `100%`)
1. **Quality / Reliability (`25%`)**: Độ tin cậy thao tác UIA/`SendInput`, giữ nguyên hợp đồng dữ liệu (`@ref`, `disposition`), ít điểm gãy.
2. **Sandbox Bypass on Windows (`25%`)**: Khả năng chạy sạch trên `WinSta0\Default`, né `WinSta0\exebox-*`, bảo toàn `AGENT_DESKTOP_HOME` ACL và an toàn hệ thống.
3. **Context Bloat / v2.2.0 Compliance (`25%`)**: Kiểm soát token lược đồ & số lượng tên tool trong `<mcp_servers>`, giữ `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `5` plugin skills.
4. **Latency / DX (`15%`)**: Độ trễ khởi động/gọi tool, sự mượt mà của `tdq setup --scan-json` / `--apply-manifest`, ít thao tác tay.
5. **Maintenance / Dual-Track Complexity (`10%`)**: Chi phí bảo trì đa OS (`Windows`/`macOS`/`Linux`) và đồng bộ `Python + Rust + Node`.

### Bảng mô tả 4 phương án đối chiếu
- **Phương án 1 — Native MCP opt-in:** `tdq setup --with-agent-desktop --desktop-mode native` đăng ký `agent-desktop` vào `~/.gemini/config/mcp_config.json` (user opt-in, không ép vào `plugins/tdq-workflow-agy/mcp_config.json`), chạy trực tiếp binary native (`agent-desktop-win32-x64.exe mcp [--headed]`) qua `tdq_mcp_launcher.mjs` mode `bin`, đặt `AGENT_DESKTOP_HOME` trong `${PLUGIN_DATA}/agent-desktop` với `icacls` user-only.
- **Phương án 2 — Facade / Gateway MCP (`75 -> 4` tools):** `tdq setup` đăng ký một stdio MCP Gateway gọn nhẹ trong `~/.gemini/config/mcp_config.json` chỉ phơi **4 tool hợp nhất**: `desktop_observe` (snapshot/find/get/is/list/status/screenshot), `desktop_act` (click/type/set_value/press/scroll/drag/wait), `desktop_window` (launch/close/focus/resize/move/surfaces/notifications), `desktop_system` (clipboard/session/trace/permissions). Bên dưới gateway gọi thẳng binary native `agent-desktop` (hoặc giữ 1 kết nối MCP nội bộ tới `agent-desktop mcp`).
- **Phương án 3 — Hybrid CLI/MCP theo `WinSta0` desktop:** Tự dò `GetProcessWindowStation` + `GetThreadDesktop` trong `tdq_setup_probe.mjs` / `SessionStart`: nếu đang ở `WinSta0\exebox-*` (Antigravity sandbox) thì bắt buộc định tuyến qua MCP trên `WinSta0\Default`; nếu ở `WinSta0\Default` (terminal ngoài sandbox) thì gọi trực tiếp binary native CLI (`0 B` schema MCP).
- **Phương án 4 — Host Terminal Sandbox config toggle:** Yêu cầu người dùng tắt hoặc nới sandbox của Antigravity IDE để `run_command` chạy thẳng trên `WinSta0\Default` rồi gọi `agent-desktop` CLI trực tiếp.

### Bảng chấm điểm trọng số (Thang `0–10`)

| Phương án | Quality / Reliability (`25%`) | Sandbox Bypass (`25%`) | Context Bloat & `v2.2.0` (`25%`) | Latency / DX (`15%`) | Maintenance / Dual-Track (`10%`) | Tổng điểm có trọng số | Xếp hạng |
|---|---|---|---|---|---|---|---|
| **Option 1: Native MCP opt-in** | `8.5` (`2.125`) — đủ 75 tool bản địa, không mất cờ chuyên sâu | `9.0` (`2.250`) — chạy trên `WinSta0\Default`, có `AGENT_DESKTOP_HOME` | `6.5` (`1.625`) — `0 B` khi chưa bật, nhưng khi bật bơm `75` tên tool & `~42.6 KB` (`tdq_mcp_shrink` giảm rất ít) | `8.0` (`1.200`) — stdio server thường trực, `0` code proxy mới | `9.0` (`0.900`) — chỉ vá launcher + policy + setup | **`8.10 / 10`** | **#2 (Nền tảng Phase 1)** |
| **Option 2: Facade / Gateway MCP (`75 -> 4`)** | `8.0` (`2.000`) — giảm nhiễu chọn tool, nhưng cần thiết kế schema đa năng chặt để không mất cờ `launch --cdp` / `wait` | `9.0` (`2.250`) — chạy trên `WinSta0\Default` ngoài `exebox-*`, giữ `AGENT_DESKTOP_HOME` ACL | `9.5` (`2.375`) — chỉ `4` tool trong `<mcp_servers>`, cắt `> 90%` dung lượng schema, giữ nguyên `AGENTS.md` & `5` skills | `7.5` (`1.125`) — ít token nhất; nếu giữ kết nối MCP nội bộ thì nhanh, nếu spawn CLI mỗi lần sẽ thêm độ trễ spawn | `5.5` (`0.550`) — phải viết & test thêm MCP gateway Node/Python theo `agent-desktop` 3-OS | **`8.30 / 10`** | **#1 (Mục tiêu tối ưu)** |
| **Option 3: Hybrid CLI/MCP theo `WinSta0`** | `7.5` (`1.875`) — phải gánh cả lỗi quote `@ref` của PowerShell trên nhánh CLI và khác biệt trạng thái `--session` | `8.5` (`2.125`) — xử lý được cả 2 desktop, nhưng trong Antigravity thực tế luôn kẹt `WinSta0\exebox-*` nên vẫn phải chạy MCP | `8.0` (`2.000`) — `0 B` khi ở `Default`, nhưng vẫn phình khi ở `exebox-*` trừ phi ghép với Facade | `7.0` (`1.050`) — agent phải kiểm tra môi trường trước khi chọn kênh gọi | `6.0` (`0.600`) — bảo trì 2 luồng hướng dẫn + probe Win32 `ctypes` | **`7.65 / 10`** | **#3 (Bổ trợ chẩn đoán)** |
| **Option 4: Host Terminal Sandbox toggle** | `6.0` (`1.500`) — vẫn vướng PowerShell `@ref`, shim `1.1.0` vs `1.4.0`, `.npmrc allow-scripts` (`+125 ms`) | `4.0` (`1.000`) — **phá lớp cách ly shell** cho mọi lệnh; không tự cấu hình được từ `tdq setup` nếu policy host khóa | `8.5` (`2.125`) — `0 B` MCP schema nhưng vi phạm kỷ luật đặc quyền tối thiểu | `5.5` (`0.825`) — cấu hình tay từng máy, thiếu nhất quán | `7.0` (`0.700`) — phụ thuộc thiết lập nội bộ của IDE host | **`6.15 / 10`** | **#4 (Loại)** |

### Phân tích đánh đổi & Khuyến nghị kiến trúc kết hợp (`Opt-in Native` → `Facade 4-tool`)
1. **Vì sao Option 2 (`Facade 75 -> 4`) thắng về tổng thể (`8.30 / 10`):** Thực nghiệm trên môi trường thật chứng minh phiên `run_command` của Antigravity chạy trong `WinSta0\exebox-*`, nên đường MCP trên `WinSta0\Default` là **bắt buộc** trong mọi phiên Antigravity có hỗ trợ GUI. Khi đó, nhược điểm lớn nhất của `agent-desktop 1.4.0` là **75 tool names** + **`42,575 B` compact (`44,778 B` envelope)** gây pha loãng bộ chọn công cụ (`tool-name dilution`) dù Antigravity có lazy-load schema. Facade `4`-tool triệt tiêu nút thắt này ngay ở tầng `<mcp_servers>` và chỉ tốn 1 dòng cấu hình opt-in trong `~/.gemini/config/mcp_config.json`.
2. **Vì sao Option 1 (`8.10 / 10`) là bước đệm triển khai an toàn & Option 3 làm công cụ chẩn đoán:**
   - Nếu triển khai theo 2 nhịp, **Nhịp A** tích hợp Option 1 (opt-in trong `~/.gemini/config/mcp_config.json`, gọi thẳng native binary qua `tdq_mcp_launcher.mjs` + vá `desktop_*` trong `mcp_policy`), giúp chạy được ngay với `0` mã proxy mới; **Nhịp B** đóng gói Facade `4`-tool làm chế độ mặc định khi bật add-on (`tdq setup --with-agent-desktop --desktop-mode facade`, kèm `--desktop-mode native` cho người cần đủ 75 tool).
   - Cơ chế dò `WinSta0\exebox-*` của **Option 3** nên được đưa vào `tdq_setup_probe.mjs` / `setup_status.py` để chẩn đoán vì sao CLI bị cô lập và hướng dẫn bật MCP, chứ không dùng để bỏ qua MCP trong Antigravity.
   - **Option 4** bị loại vì đánh đổi an toàn sandbox hệ thống chỉ để chạy một công cụ phụ trợ.

---

## 4. Kiến trúc gắn vào `tdq setup` (Tuân thủ `AGY-Native v2.2.0` — `0 B` vào `AGENTS.md`)

1. **Phát hiện (`tdq_setup_probe.mjs` & `tdq_setup.py --scan-json`):**
   - Quét `APPDATA\fnm\aliases\default` trước `APPDATA\npm`; kiểm tra phiên bản (`>= 1.4.0` vs `1.1.0` drift), kiểm tra file binary bản địa `node_modules/agent-desktop/bin/agent-desktop-win32-x64.exe` (để né `.npmrc allow-scripts` và `+125 ms` Node shim), và probe `WinSta0` desktop (`exebox-*` vs `Default`).
   - Đưa vào mục `optional_companions.agent_desktop` trong `scan_setup_manifest` (`scripts/tdq_setup.py:2951-2953`): thiếu không bao giờ chặn `Core Gate`.
2. **Khởi chạy (`scripts/tdq_mcp_launcher.mjs`):**
   - Bổ sung `collectFnmDirs` đọc `APPDATA\fnm` ngoài `LOCALAPPDATA\fnm` (`:75`).
   - Bổ sung `mode === "bin"` (hoặc `"desktop"`) trong `buildSpawnSpec` (`:386-424`) để chạy trực tiếp binary bản địa, kèm tùy chọn `AGENT_DESKTOP_HOME=${PLUGIN_DATA}/agent-desktop` và tham số `--headed` chỉ khi user bật opt-in (mặc định `agent-desktop mcp` chạy headless semantic UIA; `--headed` khi cần thao tác vật lý / tọa độ / OS dialog đặc thù).
3. **Chính sách bảo mật (`mcp_policy.py` & `pre_tool_use.rs`):**
   - Vá lỗi v1 (`classify_tool_tier` / `classify_mcp_tier_rust`) để tách `desktop_` namespace prefix trước khi đối chiếu `write_prefixes` và `DESTRUCTIVE_VERBS` (không để `desktop_click` bị xếp là `read` khi trusted!).
   - Vá lỗi v2 (`classify_mcp_v2_tier` ở `pre_tool_use.rs:2705`) để bỏ qua từ khóa namespace `"desktop"` ở `words[0]` (kiểm `words.get(1)` khi `words[0] == "desktop"`), giúp `desktop_snapshot`, `desktop_list_windows`, `desktop_status`, `desktop_get`, `desktop_find` được xếp đúng là `McpV2Tier::Read`!
   - Với **Option 2 (Facade 4-tool)**, cần kiểm tra đồng thời `action` và tham số đầu vào ở runtime: `desktop_observe` chỉ ở tier `Read` khi **không** truyền `output_path` (nếu `screenshot` truyền `output_path` hoặc `trace_export(out=...)` phải nâng lên `Write` và khóa đường dẫn trong `${AGENT_DESKTOP_HOME}`/`docs/tdq/artifacts/`); `desktop_act(action="batch")` (kèm parse đệ quy `commands_json` fail-closed), `desktop_window(action in {"launch","close_app"})` và `desktop_system(action in {"sandbox_exec","sandbox_rm","sandbox_install","session_gc"})` bắt buộc vào tier `Destructive`!
4. **Hồ sơ hướng dẫn (`0 B` tăng `always-on`):**
   - `AGENTS.md`: **giữ nguyên `2,463 B`** (chạm `0 B`).
   - `plugins/tdq-workflow-agy/rules/domain-mcp-first.md` (`trigger: model_decision`): thêm 1–2 dòng quy tắc chuyển giao `Web CDP -> Native Desktop (agent-desktop) -> Visual Diff` khi đụng OS dialog / native app.
   - `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md`: thêm mục opt-in `--with-agent-desktop [--desktop-mode facade|native]` vào §3 Add-ons & Optional Companions.
