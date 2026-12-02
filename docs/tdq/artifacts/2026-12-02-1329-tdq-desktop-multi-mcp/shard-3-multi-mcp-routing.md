# Shard 3 — Kiến trúc Điều phối Đa MCP/Tools 5 Tầng Tự động & Chống Phình Ngữ cảnh

> **Phạm vi:** Nhánh điều tra `T1.3` cho yêu cầu `2026-12-02-1329-tdq-desktop-multi-mcp` (`Work kind: investigate`, chỉ ghi trong `docs/tdq/artifacts/...`). Toàn bộ `path:line`, số đo byte/số lượng tool đều được kiểm chứng trực tiếp trên workspace hiện tại và binary/schema cục bộ (`<USER_HOME>`, `<REPO_ROOT>`, `<appDataDir>` — không chứa PII).

---

## 1. Tóm tắt kiến trúc mục tiêu

Để tác tử dùng `TDQ-Workflow v2.2.0` tự động phối hợp đúng tổ hợp công cụ mạnh nhất ở từng bước mà **không cần người dùng nhắc tay** và **không làm phình ngữ cảnh nền**, hệ thống cần chuyển từ hướng dẫn tĩnh rải rác sang **Kiến trúc Điều phối 5 Tầng Tự động** kết hợp **Cơ chế Bơm Ngữ cảnh `0 B` vào `AGENTS.md`**:

1. **5 tầng chuyên trách rõ ranh giới:**
   - **Tầng 1 — Code Intelligence:** `LSP -> Grep -> Graphify` (chọn điểm vào theo loại truy vấn, sửa dứt điểm điểm lệch ở `state_cmd.rs:188` & `tdq_state.py:1711`).
   - **Tầng 2 — Web Runtime / DOM / Network:** `chrome-devtools` MCP (`take_snapshot` + `uid`, `list_console_messages`, `list_network_requests`, `evaluate_script`, `tdq devtool-mcp`).
   - **Tầng 3 — Native OS / Desktop A11y:** `agent-desktop` `1.4.0` (`desktop_snapshot --compact`, `desktop_set_value` qua `ValuePattern.SetValue`, `desktop_click` kèm Effect Witness `witness_diff`).
   - **Tầng 4 — Visual Verification / Pixel Diff:** `tdq_vision_diff.py` (`<= 3` vòng, dừng sớm `< 0.2%` plateau) + fallback ảnh chụp màn hình **chỉ** cho bề mặt `<canvas>` / custom-rendered thiếu A11y ref.
   - **Tầng 5 — External Docs & Deep Research:** `tavily-primary` (`tavily_search` -> `tavily_extract` -> failover 1 lần `tavily-backup`), `gemini-api-docs`, `search_web` — luôn ghép với **Empirical Probe** trên binary/schema thật.
2. **Hợp đồng chuyển tầng tường minh (Cross-MCP Handoff Contracts):** Quy chuẩn hóa 3 cầu nối cốt lõi (`Code -> Web -> Visual`, `Web -> Native OS -> Web`, `Code + Docs + Empirical Probe`) với `Trigger Signal -> Handoff Payload -> Fallback -> Verification Witness`.
3. **Bơm ngữ cảnh 0 byte nền (`0 B` vào `AGENTS.md`):** Tận dụng việc Antigravity đã lazy-load schema JSON trên đĩa (`<appDataDir>/mcp/<server>/<tool>.json`), kết hợp **Facade `75 -> 4` tools** giảm nhiễu chọn tool trong `<mcp_servers>`, rule `model_decision` (`domain-mcp-first.md`), gợi ý động theo sự kiện `SessionStart`/`PreToolUse`, và mở rộng bộ định tuyến `skill_cmd.rs` / `skill_router.py`.

---

## 2. Kiến trúc Điều phối Đa MCP/Tools 5 Tầng

```mermaid
flowchart TD
    T["Tác vụ người dùng"] --> D{"Phân loại tín hiệu bước hiện tại"}
    D -->|"Symbol / AST / Refactor / Config"| L1["Tầng 1: Code Intelligence<br/>LSP -> Grep -> Graphify"]
    D -->|"DOM / Console / Network / SPA"| L2["Tầng 2: Web Runtime (CDP)<br/>chrome-devtools + tdq devtool-mcp"]
    D -->|"Win32 File Dialog / Native App / UIA"| L3["Tầng 3: Native OS Desktop<br/>agent-desktop 1.4.0 (Facade 4-tool)"]
    D -->|"Layout Pixel / Canvas / Figma Ref"| L4["Tầng 4: Visual Verification<br/>tdq_vision_diff.py + Screenshot Fallback"]
    D -->|"API / Library / Version ngoài repo"| L5["Tầng 5: External Docs & Research<br/>tavily-primary + gemini-api-docs + Probe"]

    L1 -->|"Edit xong UI/Web -> kiểm runtime"| L2
    L2 -->|"upload_file kẹt root / OS Picker mở"| L3
    L3 -->|"window_closed -> quay lại kiểm DOM"| L2
    L2 -->|"A11y + Console + Network xanh"| L4
    L3 -->|"UIA tree rỗng / Canvas opaque"| L4
    L5 -->|"Kiểm chứng cờ/schema thật trước spec"| L1
```

### 2.1. Tầng 1 — Code Intelligence (`LSP -> Grep -> Graphify`) và sửa điểm lệch nội bộ

Hiện trạng mã nguồn `TDQ-Workflow v2.2.0` đang tồn tại **lệch chỉ dẫn giữa lớp tài liệu rule với lớp hook/CLI trạng thái** `[EV-S3-01]`:

| Nguồn trong repo | Vị trí chính xác | Chỉ dẫn hiện tại | Đánh giá & hành động chuẩn hóa |
|---|---|---|---|
| `AGENTS.md` | `plugins/tdq-workflow-agy/rules/AGENTS.md:21` | `3-tier code search (LSP -> Grep -> Graphify)` | Chuẩn mực hợp nhất `v2.2.0` |
| `domain-mcp-first.md` | `plugins/tdq-workflow-agy/rules/domain-mcp-first.md:9` | `LSP -> Grep -> Graphify` | Nhất quán với `AGENTS.md:21` |
| `domain-deep-workflow.md` | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md:12` | `LSP -> Grep -> Graphify` | Nhất quán với `AGENTS.md:21` |
| `analyze-research.md` | `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md:38-44` | *3-Dimension Survey Triangle*: chọn tầng đầu theo loại truy vấn (`Grep` cho literal/UI text/`tests/`/`docs/`, `LSP` cho symbol/callers, `Graphify` cho blast radius/vague concept) | Bổ sung hợp lý vì `.graphifyignore` bỏ qua `tests/` và `docs/` (`:42`) |
| `state_cmd.rs` | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188,195` | `"...grep is the last layer"` và `"forbidden: ... grepping for a symbol with no LSP or graphify attempt first"` | **LỆCH:** Ép `Grep` xuống cuối cùng ở mọi pha `quick_analyze`, gây sai cho literal/`tests/`/`docs/` |
| `tdq_state.py` | `scripts/tdq_state.py:1709-1711,1725` (và bản đồng bộ trong `plugins/tdq-workflow-agy/scripts/tdq_state.py:1711`) | Bản sao Python chứa nguyên văn `"grep is the last layer"` | **LỆCH SONG HÀNH:** Cần vá đồng thời cả Rust và Python |

**Cơ chế kiểm soát thực thi tại hook (`PreToolUse`)** `[EV-S3-02]`:
- Ở pha khám phá (`analyze`, `quick_analyze`, `spec`), `scripts/search_rules.py:1038-1040` mở quota `Grep` tự do (`free code search in exploration phase`), còn `pre_tool_use.rs:1747-1752` cho phép `grep_search` vào `docs/` không bị chặn.
- Ở pha `implement`, `handle_search_tool_fast` (`pre_tool_use.rs:1740-1764`) và `search_rules.py:1041-1057` yêu cầu có truy vấn tầng khái niệm/cấu trúc (`LSP` hoặc `Graphify`) để mở cửa sổ `CUA_SO = 10` lượt grep (trừ tên symbol có sẵn trong prompt người dùng), đồng thời `evaluate_start_lsp_gate` (`pre_tool_use.rs:1792-1841`) và `evaluate_blast_radius_gate` (`:1843-1868`, `:3193-3233`) khóa `blast_radius` tối đa `<= 3` file với `scope="exported"` và `include_transitive=false`.

**Đề xuất chuẩn hóa cho `state_cmd.rs:188,195` và `tdq_state.py:1711,1725`:**
Thay câu `"grep is the last layer"` bằng luật chọn điểm vào theo bản chất truy vấn nhưng vẫn bảo toàn nguyên tắc 3 tầng `LSP -> Grep -> Graphify`:
- *Symbol / kiểu dữ liệu / caller / rename an toàn* -> gọi `LSP` (`start_lsp` -> `find_symbol` / `find_references` / `go_to_definition`) trước.
- *Chuỗi ký tự chính xác / config key / UI text / thư mục `tests/` hoặc `docs/`* -> dùng `Grep` trực tiếp (vì `.graphifyignore` bỏ qua `tests/` và `docs/`).
- *Khái niệm mơ hồ hoặc tác động liên module 2-hop* -> gọi `Graphify` (`graphify query` / `tdq_graphify.py`) song song `Grep` các từ đồng nghĩa rồi hợp nhất.

### 2.2. Tầng 2 — Web Runtime / DOM / Network (`chrome-devtools` MCP)

Dựa trên hợp đồng kỹ năng `chrome-devtools/SKILL.md:14-43` và schema thực tế tại `<appDataDir>/mcp/tdq-workflow-agy_chrome-devtools/*.json` (`33` tools, `31,256 B`) `[EV-S3-03]`:
- **Thứ tự chuẩn khi tương tác web:** `navigate_page` / `new_page` -> `wait_for` -> `take_snapshot(pageId)` (lấy cây A11y dạng text kèm `uid` duy nhất) -> thao tác theo `uid` (`click`, `fill`, đặt `includeSnapshot: false` nếu chưa cần cây mới).
- **Chẩn đoán runtime:** `list_console_messages(pageId)` (bắt JS error/warning sau điều hướng) + `list_network_requests(pageId)` (bắt HTTP `4xx/5xx` hoặc request upload bị rớt) + `get_css_styles` (chính xác theo cascade) + `evaluate_script` (truyền `pageId`, hoặc `serviceWorkerId` khi bật `--categoryExtensions`).
- **Tối ưu token:** Luôn ưu tiên `take_snapshot` (text A11y nhẹ) thay cho `take_screenshot`; dùng `filePath`, `pageIdx`/`pageSize`, `types`/`resourceTypes` khi dữ liệu lớn.
- **Kiểm tra sẵn sàng:** `tdq devtool-mcp` (`scripts/tdq_devtool_mcp.py:27-99`) dò cổng CDP `127.0.0.1:9222` (`/json/version`) và cô lập profile Chrome (`--userDataDir=${PLUGIN_DATA}/chrome-devtools-profile` trong `plugins/tdq-workflow-agy/mcp_config.json:17`).
- **Giới hạn ranh giới bắt buộc (`upload_file.json`)** `[EV-S3-04]`: Tham số `filePaths` ghi rõ ràng buộc `"File paths have to be local to the browser instance (not the MCP)."`, và quy tắc `scripts/tdq_setup.py:1237` khẳng định `handle_dialog` **không** mặc định điều khiển được hộp thoại chọn file gốc của Windows. Đây chính là ranh giới kích hoạt bàn giao sang Tầng 3.

### 2.3. Tầng 3 — Native OS / Desktop A11y (`agent-desktop` `1.4.0`)

Kiểm chứng trực tiếp trên binary `agent-desktop 1.4.0` (`skills get desktop`, `skills get platform`, `set-value --help`, `type --help`, `snapshot --help`) và `75` schema JSON (`42,479 B`) `[EV-S3-05]`:
- **Mặc định Headless qua UIA/Accessibility:** Mọi lệnh mặc định chạy headless thông qua UI Automation (Windows), AX (macOS), AT-SPI (Linux) và native control messages, không cướp tiêu điểm foreground. Các thao tác vật lý đòi hỏi `--headed` sẽ trả `POLICY_DENIED` nếu chạy headless; tác tử không được tự ý thêm `--headed` nếu người dùng chưa yêu cầu.
- **Vòng lặp `Observe -> Act -> Verify`:**
  1. `desktop_list_windows` (lọc theo `--app`, lấy ID cửa sổ `w-*`) để định vị cửa sổ mục tiêu, tránh snapshot toàn desktop tốn token.
  2. `desktop_snapshot` với `compact=true` (`--compact`), `interactive_only=true` (`-i`), hoặc `window_id` để thu cây A11y gọn kèm `@ref` (`@<snapshot_id>:eN`).
  3. **Quy tắc chọn `desktop_set_value` vs `desktop_type` trên Win32 File Dialog:** Trên các hộp thoại `Open` / `Save As` của Win32, trường nhập tên file thường gắn AutoComplete/IME khiến `SendInput` (`desktop_type`) có nguy cơ bị cắt chuỗi hoặc chèn đè gợi ý. Ngược lại, `desktop_set_value` đặt giá trị trực tiếp qua thuộc tính accessibility (`ValuePattern.SetValue` trên UIA), không phụ thuộc focus vật lý và xác nhận được kết quả (`delivered_verified`) `[EV-S3-05]`, `[EV-S3-06]`.
  4. **Effect Witness trên `desktop_click`:** Sau khi bấm nút xác nhận (`Open` / `Save` / `OK`), đối chiếu chứng cứ thay đổi trạng thái (`witness_diff`, ví dụ `window_closed` của dialog `w-*`) thay vì chỉ tin rằng lời gọi `click` trả OK `[EV-S3-06]`.
- **Ràng buộc sandbox Windows:** Trong Antigravity, `run_command` chạy trong trạm cửa sổ cô lập (`WinSta0\exebox-*`), còn MCP stdio cấu hình trong `~/.gemini/config/mcp_config.json` chạy trên `WinSta0\Default` (thấy được cửa sổ người dùng thật; vẫn chịu giới hạn UIPI nếu tiến trình đích chạy quyền Admin cao hơn). Lưu ý nếu dùng CLI qua PowerShell 5.1 phải bọc ngoặc đơn quanh ref (`'@s8f3k2p9:e1'`) tránh splatting `@`.
- **Cảnh báo tài liệu lỗi thời:** Kiểm tra trực tiếp `agent-desktop --help` xác nhận phiên bản `1.4.0` **không có cờ `--since`** (`help_has_since = False`) `[EV-S3-07]`.

### 2.4. Tầng 4 — Visual Verification / Pixel Diff (`tdq_vision_diff.py`) & Screenshot Fallback

Theo `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md:32` và `scripts/tdq_vision_diff.py:14-18,621-633,690-721` `[EV-S3-08]`:
- **Nguyên tắc A11y-First:** Tầng 4 luôn chạy **SAU** khi Tầng 2 (`chrome-devtools`) và/hoặc Tầng 3 (`agent-desktop`) đã xác nhận cây A11y, console và network sạch.
- **Thông số chạy chuẩn:**
  ```powershell
  py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/tdq_vision_diff.py" --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug> --round 1
  ```
  - Ngưỡng mặc định: `--threshold 0.02`, `--color-tolerance 12`, `--grid-size 16`, `--min-area 16`, hỗ trợ `--ignore-boxes` cho vùng động và `--figma-url` lấy ảnh nguồn.
  - **Giới hạn vòng lặp:** Tối đa `<= 3` vòng tự sửa; dừng sớm ngay nếu mức cải thiện giữa hai vòng đạt plateau `< 0.2%` (`qc.md:32`).
  - **Mã thoát (`Exit codes`):** `0` = PASS (`mismatch_rate <= threshold`), `1` = FAIL (vẫn sinh `diff_highlight.png`, `metrics.json`, `rounds_history.json`, báo cáo `.md`/`.html` cho vòng sửa tiếp), `2` = sai tham số/thiếu file, `3` = lỗi `FIGMA_TOKEN` hoặc Figma API -> bắt buộc kích hoạt `tdq_state.py pause --loai dau-vao-user`.
- **Screenshot Vision Fallback (khi nào được phép dùng ảnh thô cho LLM nhìn):** Chỉ dùng `take_screenshot` (Tầng 2) hoặc `desktop_screenshot` (Tầng 3) khi bề mặt là `<canvas>`, WebGL, biểu đồ SVG phức tạp, game viewport, hoặc custom-drawn control **không có `uid` / `@ref` trong cây A11y** (cửa sổ opaque). Không chụp ảnh toàn trang lặp đi lặp lại để "đọc chữ" vốn đã có sẵn trong `take_snapshot` / `desktop_snapshot`.

### 2.5. Tầng 5 — External Docs, Deep Research (`tavily-primary` / `gemini-api-docs`) & Empirical Probe

Theo `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md:60-63` `[EV-S3-10]`:
- **Chuỗi failover tìm kiếm:** `tavily-primary` (`tavily_search` -> `tavily_extract` -> `tavily_map`/`tavily_crawl`) làm tuyến đầu; chỉ failover **1 lần** sang `tavily-backup` khi gặp lỗi kết nối, xác thực, timeout hoặc hết quota; dùng `gemini-api_gemini-api-docs` cho API Gemini/Google GenAI; dùng `search_web` khi Tavily MCP không khả dụng.
- **Kỷ luật truy vấn:** Tách 2–4 góc tìm kiếm (`official docs`, `best practices`, `known issues`, `recent changes`), trích xuất trang gốc bằng `tavily_extract` thay vì tin snippet, lưu tổng hợp vào `docs/tdq/research/<slug>.md` và trả digest `<= 1,500` ký tự về ngữ cảnh chính.
- **Nguyên tắc chống doc web lỗi thời (Empirical Probe):** Mọi cờ CLI, tên tham số hoặc hành vi runtime lấy từ web phải đối chiếu ngay với `<binary> --help` / `--version` hoặc schema JSON trong `<appDataDir>/mcp/<server>/*.json` trước khi đưa vào Spec/Plan (điển hình là bác bỏ cờ `--since` không tồn tại trên `agent-desktop 1.4.0` `[EV-S3-07]`).

---

## 3. Cây Quyết định Định tuyến Tự động (Auto-Routing Matrix)

Bảng dưới đây cho phép tác tử chọn chuỗi công cụ tối ưu theo **tín hiệu tác vụ** mà không cần người dùng chỉ định tên MCP:

| Tín hiệu tác vụ đầu vào | Tầng khởi đầu | Điều kiện chuyển / ghép tầng kế tiếp | Fallback khi tắc | Ngưỡng dừng / Chứng cứ xong |
|---|---|---|---|---|
| Tìm định nghĩa hàm, callers, đổi tên symbol an toàn | **Tầng 1 (`LSP`)** | Sang `Grep` nếu language server thiếu/chậm; sang `Graphify` nếu cần tác động 2-hop | `Grep` (mở cửa sổ `analyze`/`spec`, hoặc qua `LSP` unlock ở `implement`) | Có đủ `path:line` & danh sách caller đã đọc trực tiếp |
| Tìm chuỗi literal, config key, text UI, file trong `tests/` hoặc `docs/` | **Tầng 1 (`Grep`)** | Sang `LSP` để xác nhận kiểu/caller tại file vừa tìm thấy | Đọc rộng `100–300` dòng vùng chạm | Đủ tệp ứng viên và xác nhận không sót biến thể |
| Sửa/tạo UI Web, lỗi JS runtime, API SPA | **Tầng 1 -> Tầng 2 (`chrome-devtools`)** | Nếu `take_snapshot` / console / network xanh -> **Tầng 4 (`tdq_vision_diff.py`)** nếu có ref thiết kế | `tdq devtool-mcp` khởi động Chrome debug port `9222`; `take_screenshot` nếu vùng `<canvas>` thiếu `uid` | `0` console error, `0` HTTP 4xx/5xx, `mismatch_rate <= threshold` |
| Upload file trên Web bị kẹt ranh giới đường dẫn hoặc bật OS Picker | **Tầng 2 -> Tầng 3 (`agent-desktop`) -> Tầng 2** | `upload_file` lỗi / hộp thoại `Open` mở -> `agent-desktop` điền & xác nhận -> quay lại `chrome-devtools` kiểm DOM | Nếu `POLICY_DENIED` (`--headed`) hoặc UIPI chặn -> dừng `pause --loai mat-truy-cap` / `dau-vao-user` | `witness_diff: window_closed` + DOM `take_snapshot` hiện tệp đính kèm + HTTP POST 2xx |
| Điều khiển app desktop bản địa (Electron, Win32, WPF) | **Tầng 3 (`agent-desktop`)** | Nếu control custom-drawn rỗng `@ref` -> **Tầng 4** (`desktop_screenshot` / `tdq_vision_diff.py`) | Nếu chạy qua shell bị cô lập `WinSta0\exebox-*` -> chuyển sang MCP stdio trên `WinSta0\Default` | `@ref` xác nhận trạng thái đích (`get`/`is`) hoặc `witness_diff` hợp lệ |
| Thư viện mới, lỗi lạ, so sánh SOTA 2025–2026 | **Tầng 5 (`tavily-primary` / `gemini-api-docs`) + Empirical Probe** | Đối chiếu kết quả web với mã nguồn (`Tầng 1`) và `--help`/schema cục bộ | `tavily-backup` (1 lần) -> `search_web` | Có URL trích xuất gốc + nhãn `confidence` trung thực (`Verified`/`Single-source`) |

---

## 4. Hợp đồng Chuyển tầng Tường minh (Cross-MCP Handoff Contracts)

Mỗi hợp đồng bàn giao giữa các MCP phải khóa đủ 4 thành phần: **Trigger Signal** -> **Handoff Payload** -> **Fallback** -> **Verification Witness**.

### 4.1. Contract H1 — `Code -> Web -> Visual` (`Tầng 1 -> Tầng 2 -> Tầng 4`)

- **Trigger Signal:** Hoàn tất sửa tệp giao diện/frontend (`edit_file` trên `.html`, `.tsx`, `.css`, hoặc report HTML) và build/server đã sẵn sàng.
- **Handoff Payload:** `{target_url, pageId, expected_dom_selectors, reference_image_or_figma_url, artifact_out_dir}`.
- **Trình tự thực thi:**
  1. **Probe CDP (`Tầng 2`):** Kiểm cổng `9222` qua `tdq devtool-mcp` (hoặc mở trang qua `new_page` / `navigate_page` + `wait_for`).
  2. **Kiểm tra A11y & Runtime (`Tầng 2`):** Gọi `take_snapshot(pageId)` xác nhận cấu trúc và `uid` các phần tử tương tác; gọi `list_console_messages(pageId)` (yêu cầu `0` lỗi) và `list_network_requests(pageId)` (yêu cầu `0` phản hồi `4xx/5xx`).
  3. **Kiểm tra Pixel (`Tầng 4`):** Nếu có thiết kế mẫu (`--source` / `--figma-url`), chụp `take_screenshot(filePath=...)` và chạy `tdq_vision_diff.py` (`<= 3` vòng, dừng sớm khi cải thiện `< 0.2%`).
- **Fallback:**
  - Nếu `tdq devtool-mcp` báo cổng `9222` chưa mở -> chạy `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/tdq_devtool_mcp.py" launch`.
  - Nếu `tdq_vision_diff.py` trả exit `3` (`FIGMA_TOKEN` / API lỗi) -> không tự đoán, gọi `tdq_state.py pause --loai dau-vao-user`.
  - Nếu bề mặt là `<canvas>`/WebGL không xuất hiện node trong `take_snapshot` -> cho phép dùng `take_screenshot` để đọc trực quan.
- **Verification Witness:** `take_snapshot` chứa đủ node mục tiêu + `console_errors == 0` + `http_4xx_5xx == 0` + `metrics.json` có `"passed": true` (hoặc đã ghi nhận `lech add` nếu vượt trần 3 vòng).

### 4.2. Contract H2 — `Web -> Native OS -> Web` (`Tầng 2 -> Tầng 3 -> Tầng 2`, Mẫu thực chiến Zalo / Win32 File Upload)

Đây là hợp đồng giải quyết bài toán thực tế khi `chrome-devtools` không thể tự hoàn tất bước chọn tệp hệ điều hành `[EV-S3-04]`, `[EV-S3-05]`, `[EV-S3-06]`:

```mermaid
sequenceDiagram
    participant L2 as Tầng 2 (chrome-devtools CDP)
    participant OS as Win32 File Dialog (WinSta0\Default)
    participant L3 as Tầng 3 (agent-desktop MCP)

    L2->>L2: 1. Thử upload_file(pageId, uid, filePaths)
    Note over L2: Thất bại do root/browser-instance check<br/>hoặc click nút tải mở OS File Picker
    L2->>OS: click(uid nút chọn tệp)
    L2-->>L3: 2. Handoff {pageId, abs_file_path, app_hint}
    L3->>OS: desktop_list_windows() -> định vị dialog w-*
    L3->>OS: desktop_snapshot(window_id=w-*, compact=true)
    L3->>OS: desktop_set_value(ref_edit, abs_file_path) [ValuePattern.SetValue]
    L3->>OS: desktop_click(ref_open_btn) -> witness_diff: window_closed
    L3-->>L2: 3. Báo dialog đã đóng + đường dẫn đã giao
    L2->>L2: 4. take_snapshot(pageId) + list_network_requests(pageId)
    Note over L2: Xác nhận attachment hiển thị trên DOM & upload 2xx
```

- **Trigger Signal (một trong hai):**
  1. `chrome-devtools` `upload_file` thất bại do ràng buộc đường dẫn cục bộ với browser instance (`upload_file.json`), hoặc phần tử upload không phải `<input type="file">` trực tiếp.
  2. Thao tác `click(uid)` trên web (ví dụ nút đính kèm ảnh/tài liệu trên Zalo Web) làm bật hộp thoại File Chooser gốc của Windows (`Open`), nơi `handle_dialog` của browser không điều khiển được (`tdq_setup.py:1237`).
- **Handoff Payload:** `{source_pageId, attachment_trigger_uid, absolute_file_path, target_dialog_hint: "Open" | "Save As", expected_dom_marker}`.
- **Trình tự thực thi chi tiết:**
  1. **Định vị cửa sổ (`Tầng 3` qua MCP stdio trên `WinSta0\Default`):** Gọi `desktop_list_windows` để lấy `window_id` (`w-*`) của hộp thoại hệ điều hành vừa mở (tuyệt đối không gọi `agent-desktop` qua `run_command` vì bị nhốt trong `WinSta0\exebox-*`).
  2. **Chụp cây A11y thu gọn:** Gọi `desktop_snapshot(window_id="w-...", compact=true)` để lấy `@ref` của ô nhập tên tệp (`File name` Edit/ComboBox) và nút xác nhận (`Open`).
  3. **Điền đường dẫn an toàn:** Bắt buộc dùng `desktop_set_value(ref_id, value=absolute_file_path)` (cơ chế `ValuePattern.SetValue` trên UIA), **tránh** `desktop_type` vì `SendInput` dễ bị Windows File Dialog AutoComplete/IME cắt ký tự hoặc nhảy gợi ý `[EV-S3-06]`.
  4. **Xác nhận & lấy Effect Witness:** Gọi `desktop_click(ref_id=open_btn_ref)` và kiểm tra `witness_diff` xác nhận hộp thoại đã đóng (`window_closed`) trước khi trả quyền về Tầng 2.
  5. **Xác minh chéo lại trên Web (`Tầng 2`):** Gọi `take_snapshot(pageId)` để kiểm tra tệp đính kèm/tên tệp thực sự xuất hiện trong DOM (và nếu gửi đi, kiểm `list_network_requests(pageId)` xác nhận upload `2xx`) — tuân thủ nguyên tắc `tdq_setup.py:1238-1241` (*click thành công chưa phải hoàn tất*).
- **Fallback:**
  - Nếu `desktop_list_windows` không thấy dialog hoặc gặp `POLICY_DENIED` (thao tác đòi `--headed`) / UIPI (cửa sổ mục tiêu chạy quyền Admin cao hơn) -> **dừng ngay**, không lặp lại hành động click gửi hoặc chuyển công cụ vượt quyền; báo blocker chuẩn (`pause --loai mat-truy-cap` hoặc `dau-vao-user`).
  - Nếu `desktop_set_value` bị từ chối trên control đặc thù không hỗ trợ `ValuePattern`, chỉ dùng `desktop_type` với `interval_ms` hoặc `desktop_clipboard_set` khi đã xác nhận không mất ngữ cảnh người dùng và luôn đọc lại `get value` để kiểm chứng trước khi bấm `Open`.
- **Verification Witness:** `delivered_verified` trên `desktop_set_value` + `witness_diff: window_closed` trên `desktop_click` + DOM `take_snapshot(pageId)` có attachment node (và `list_network_requests` `200`/`201` khi submit).

### 4.3. Contract H3 — `Code + Docs + Empirical Probe` (`Tầng 1 + Tầng 5 -> Kiểm chứng cục bộ`)

- **Trigger Signal:** Khi đặc tả/nghiên cứu cần xác nhận hành vi của công cụ/thư viện bên ngoài (`agent-desktop`, `chrome-devtools-mcp`, `tavily`, Anthropic SDK), hoặc khi bài viết web có dấu hiệu khác phiên bản cài đặt thực tế.
- **Handoff Payload:** `{topic, web_urls_extracted, repo_adapter_paths, local_binary_or_schema_dir}`.
- **Trình tự thực thi:**
  1. `Tầng 5`: `tavily_search` -> `tavily_extract` (2–4 góc truy vấn), trích xuất URL gốc.
  2. `Tầng 1`: Đọc adapter/wrapper trong repo (`pre_tool_use.rs`, `mcp_policy.py`, `tdq_mcp_launcher.mjs`, `tdq_setup.py`) để kiểm cách TDQ gọi và bảo vệ công cụ đó.
  3. **Empirical Probe:** Chạy `<binary> --version`, `<binary> --help`, `<binary> <subcmd> --help` và đọc trực tiếp schema tại `<appDataDir>/mcp/<server>/*.json` (không suy diễn từ trí nhớ hay blog cũ).
- **Fallback:** Nếu binary chưa cài trên máy -> ghi nhận giới hạn và hạ nhãn `confidence` xuống `Single-source` hoặc `Unverified` theo chuẩn `QC-I4`.
- **Verification Witness:** Kết quả đối chiếu 3 chiều khớp nhau (ví dụ: khẳng định `agent-desktop 1.4.0` không có `--since` dù một số tài liệu cũ/nhầm lẫn có nhắc tới `[EV-S3-07]`).

---

## 5. Cập nhật Chuẩn Kiểm định UI trong `qc.md:32`

Hiện tại, dòng `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/qc.md:32` (`UI Accessibility-First & Visual Diff`) mới quy định kiểm tra **Web (`chrome-devtools`) trước `tdq_vision_diff.py`**, chưa bao phủ bề mặt Native OS Desktop và luồng lai Web + OS Dialog `[EV-S3-09]`. Đề xuất mở rộng thành **Thang Kiểm định UI 3 Bề mặt (A11y-First -> Native OS -> Visual Diff)**:

| Bề mặt thay đổi | Bước 1 — Accessibility & Runtime Witness (Bắt buộc trước) | Bước 2 — Visual Diff (`tdq_vision_diff.py`) | Bước 3 — Fallback & Điều kiện dừng |
|---|---|---|---|
| **Web / SPA / HTML (`Archify`, Frontend)** | `chrome-devtools`: `take_snapshot` + `uid`, `list_console_messages` (`0` errors), `list_network_requests` (`0` 4xx/5xx), kiểm layout desktop/mobile (`tdq devtool-mcp`) | Chạy `tdq_vision_diff.py --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>` khi có ảnh/Figma ref | `<= 3` vòng; dừng sớm `< 0.2%` plateau; exit `3` -> `pause --loai dau-vao-user`; chỉ `take_screenshot` thêm cho `<canvas>`/WebGL thiếu `uid` |
| **Native OS / Desktop GUI** | `agent-desktop`: `desktop_list_windows` -> `desktop_snapshot --compact` (`@ref` hợp lệ), thao tác semantic (`desktop_set_value` / `desktop_click`), kiểm tra trạng thái đích / `witness_diff` | Chụp `desktop_screenshot` làm `--dist` đưa vào `tdq_vision_diff.py` nếu cần đối chiếu bố cục chuẩn | Nếu `POLICY_DENIED` (`--headed`) hoặc UIPI -> `pause --loai mat-truy-cap`; cửa sổ custom/opaque thiếu `@ref` mới dùng `desktop_screenshot` |
| **Hybrid Web <-> OS File Dialog** | Thực thi **Contract H2**: `chrome-devtools` `upload_file` -> nếu bật OS dialog thì `agent-desktop` (`desktop_set_value` + `desktop_click` -> `window_closed`) -> quay lại `chrome-devtools` `take_snapshot` + `list_network_requests` xác nhận attachment | Chạy `tdq_vision_diff.py` trên kết quả Web sau khi đính kèm nếu có kiểm định giao diện | Cấm lặp thao tác gửi khi kết quả chưa rõ; xác nhận DOM attachment + HTTP 2xx trước khi báo PASS |

---

## 6. Cơ chế Chống Phình Ngữ cảnh & Bơm Ngữ cảnh `0 B` Nền

### 6.1. Bằng chứng SOTA 2025–2026 về Context Bloat & Tool Space Interference

Nghiên cứu SOTA 2025–2026 chỉ ra hai nút thắt chí tử khi gắn nhiều MCP server vào một tác tử `[EV-S3-14]`, `[EV-S3-15]`:
1. **Context Bloat:** Nạp sẵn lược đồ JSON của nhiều MCP server (GitHub, Jira, Sentry, Desktop, Browser...) dễ tiêu tốn hàng chục nghìn token (ví dụ `55K–77K` tokens) trước khi mô hình kịp đọc yêu cầu người dùng (`Single-source` — Anthropic *Advanced Tool Use* & bài viết kiến trúc Multi-MCP 2026).
2. **Tool Space Interference (TSI) & Attention Dilution:** Khi danh mục công cụ vượt ngưỡng `~30–50` tools, độ chính xác chọn đúng tool và sinh đúng tham số suy giảm rõ rệt do nhiễu tên lệnh na ná nhau (`Single-source`).

Các giải pháp chuẩn SOTA từ Anthropic *Advanced Tool Use* (`anthropic.com/engineering/advanced-tool-use`) `[EV-S3-14]`:
- **`defer_loading: true` + Tool Search Tool:** Giữ định nghĩa tool chi tiết ngoài ngữ cảnh ban đầu và chỉ mở 3–5 `tool_reference` theo truy vấn BM25/regex lúc cần — giảm **~85% token định nghĩa tool** (`77K -> 8.7K` tokens trong thử nghiệm nội bộ), đồng thời nâng độ chính xác chọn tool trên các tác vụ MCP phức tạp: **Opus 4 từ `49% -> 74%`**, **Opus 4.5 từ `79.5% -> 88.1%`** (`Single-source`; đánh đổi: thêm 1 lượt gọi search khi tra tool mới).
- **Programmatic Tool Calling:** Cho mô hình viết code trong sandbox để gọi chuỗi tool/lọc dữ liệu trung gian thay vì round-trip từng tool call qua ngữ cảnh chính — giảm **~37%** input token (`Single-source`).
- **Tool Use Examples:** Gắn ví dụ sử dụng chuẩn ngay trong schema công cụ giúp độ chính xác tham số tăng từ **`72% -> 90%`** (`Single-source`).
- **MCP Gateway / Meta-MCP (2026 Multi-MCP Pattern):** Gom backend nhiều lệnh sau một gateway ít đầu mối để chống va chạm namespace và giữ số lượng công cụ chủ động trong khoảng 3–5 lựa chọn rõ ràng (`Single-source`) `[EV-S3-15]`.

### 6.2. Thực tế Antigravity: Đã Lazy-Load Schema nhưng Vẫn Dính Pha Loãng Tên Tool (`Tool Dilution`)

Đo kiểm trực tiếp trên thư mục cache MCP cục bộ của Antigravity (`<appDataDir>/mcp/`) và kiểm tra `scripts/context_surface.py:189-308` xác nhận một sự thật kiến trúc quan trọng `[EV-S3-10]`:
- **Antigravity ĐÃ tự lazy-load toàn bộ JSON schema chi tiết của từng tool trên đĩa** dưới dạng từng file `<appDataDir>/mcp/<server>/<tool>.json` (đo trực tiếp trên máy: tổng `357` file JSON thuộc `12` thư mục server).
- Cụ thể dung lượng schema đầy đủ trên đĩa của từng MCP server liên quan:

| Server trong `<appDataDir>/mcp/` | Số tool (file `.json`) | Tổng bytes schema trên đĩa | Hệ quả trong phiên chat |
|---|---|---|---|
| `agent-desktop` | `75` | `42,479 B` (`~10.6K` tok) | Liệt kê cả `75` tên tool vào `<mcp_servers>` ngay từ đầu -> vượt xa trần `30–50` tool, gây pha loãng chọn tool |
| `tdq-workflow-agy_lsp` | `65` | `54,254 B` (`~13.6K` tok) | Đã được TDQ rào qua `start_lsp` / `PreToolUse` |
| `tdq-workflow-agy_chrome-devtools` | `33` | `31,256 B` (`~7.8K` tok) | Đã có `SKILL.md` hướng dẫn gọn quy trình `uid` |
| `tdq-workflow-agy_tavily-primary` | `5` | `7,683 B` (`~1.9K` tok) | Gọn, ít nhiễu |
| `gemini-api_gemini-api-docs` | `2` | `2,775 B` (`~0.7K` tok) | Rất gọn |

- **Điểm nghẽn thực sự tại Antigravity không chỉ là byte schema khi gọi, mà là danh sách 75 tên tool `desktop_*` nằm trong `<mcp_servers>`** (và nếu chạy ở client eager-load như Claude Code hoặc qua `tools/list` chưa gom, `tdq_mcp_shrink.py` chỉ nén được rất ít do schema `agent-desktop` vốn ngắn gọn, ít prose thừa). Do đó, bật thô `75` tools của `agent-desktop` làm hỏng tỷ lệ tín hiệu/nhiễu cho cả các phiên chỉ sửa code thuần túy.

### 6.3. Kiến trúc Bơm Ngữ cảnh `0 B` vào `AGENTS.md` của TDQ (`AGY-Native v2.2.0`)

Theo `tests/test_agy_v2_budget.py:47-112` và đo đạc trực tiếp trên `plugins/tdq-workflow-agy/rules/`, trần ngân sách bất biến rất chặt `[EV-S3-11]`:
- `AGENTS.md`: **`2,463 / 2,500 B`** (chỉ còn **`37 B`** trống -> tuyệt đối không thêm bảng định tuyến hay luật mới vào `AGENTS.md`).
- Tổng `always-on` (`AGENTS.md` + `5` skill descriptions + `4` agent summaries): **`3,538 / 5,000 B`** (`<= 5,000 B`).
- Cố định đúng **`5` plugin skills** (`tdq-deep`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`, `tdq-spec`) và **`<= 5` entries** trong `hooks.json` trên 3 events (`SessionStart`, `PreToolUse`, `Stop`).

Thay vì đụng `AGENTS.md`, TDQ phối hợp **4 cơ chế bơm ngữ cảnh động (`0 B` vào `AGENTS.md`)** để đạt độ chính xác tối đa `[EV-S3-12]`, `[EV-S3-13]`, `[EV-S3-16]`:

| Lớp cơ chế | Thành phần thực thi trong repo | Chi phí `always-on` | Tác dụng chống bloat & định tuyến |
|---|---|---|---|
| **1. Facade `75 -> 4` MCP Gateway** | Bọc `agent-desktop` sau 4 meta-tool (`desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system`) kèm **Tool Use Examples** ngay trong schema | `0 B` vào `AGENTS.md`; giảm **71 tên tool** (`-94.7%` số slot tên trong `<mcp_servers>`) | Giữ tổng tool hiển thị dưới ngưỡng nhiễu `30–50`, tận dụng trực tiếp hiệu ứng `Tool Use Examples` (`72% -> 90%` theo SOTA) |
| **2. Rule `model_decision` theo ngữ cảnh** | `plugins/tdq-workflow-agy/rules/domain-mcp-first.md` (`1,312 B`, `trigger: model_decision`) | `0 B` vào `AGENTS.md` (chỉ nạp khi mô tả `trigger` khớp tác vụ MCP/UI/Docs) | Nơi chứa bảng quyết định 5 tầng & quy tắc handoff Web <-> OS mà không tiêu tốn byte khi làm tác vụ code thuần |
| **3. Gợi ý động theo Hook Event (`AGY v2.2.0`)** | **Đang hoạt động ở `hooks.json:1-52`:** `SessionStart --silent-on-idle` (`session_start.rs:387-418`, `[TDQ:NEXT]`) và `PreToolUse` (`--edit-guard`, `--shell-guard`, `--mcp-guard` `[TDQ:MCP-POLICY]` tại `pre_tool_use.rs:3265-3354`). **Lưu ý `[H3]`:** nhánh `[TDQ:SEARCH]` (`:1740-1764`) và `[TDQ:DOC]` (`:2126-2146` gọi `queue_pending_reminder`) là mã v1 **chưa đấu dây** trong `hooks.json:13-41` (`handle_pre_tool_use_with_options` ở `:3310-3354` không rẽ vào và `hooks.json` thiếu sự kiện `PreInvocation`/`PostInvocation` để xả queue) `[EV-S3-12]` | `0 B` khi nhàn rỗi; không tốn ngân sách `AGENTS.md` | Chặn rào bảo vệ tức thời tại tool boundary; muốn kích hoạt lại `[TDQ:DOC]`/`[TDQ:SEARCH]` ở request `build` phải gộp trong trần `<= 5` entries của `hooks.json` |
| **4. Bộ định tuyến Skill BM25 + `DOMAIN_TRIGGERS`** | `skill_cmd.rs:54-103`, `skill_inventory.py:64-110` (`tdq skill --match`), `skill_router.py:154-209` (`KhoBM25`, `k1=1.5`, `b=0.75`, `DOMAIN_BOOST=1.25`) | `0 B` (chạy ngoài ngữ cảnh qua CLI) | Cần bổ sung mục `agent-desktop` vào `DOMAIN_TRIGGERS` và thay danh sách skill v1 cũ trong `scripts/defaults/domains/designer.json` (`['tdq-intake', 'tdq-spec', 'tdq-browser-test']`) bằng `chrome-devtools` + `tdq-qc-report` |

**Lưu ý đồng bộ hóa `skill_router.py` (BM25):** Hiện tại `scripts/skill_router.py:2-8` là prototype (`KhoBM25`) chưa nối vào hook nào; khi đưa vào sử dụng cho phase `analyze` (`B0`), kết hợp `DOMAIN_TRIGGERS` (trong `skill_cmd.rs`/`skill_inventory.py`) với chỉ mục BM25 `KhoBM25` và domain packs sẽ giúp tự động gọi đúng skill (`chrome-devtools`, `agent-desktop`, `tdq-qc-report`) mà không cần thêm skill thứ 6 vào plugin.

---

## 7. Chuẩn Đánh giá 3 Chiều (3D Benchmark Rubric) cho Tổ hợp Đa MCP

Mọi tổ hợp công cụ trong mô phỏng (`Sim-D`) và kiểm chứng sau này được chấm đồng thời trên **3 chiều** tương ứng với Soul (`chất lượng > runtime > context cost`):

| Chiều đo | Chỉ số định lượng | Ngưỡng kỳ vọng khi phối hợp đúng chuỗi 5 tầng |
|---|---|---|
| **1. Chất lượng đầu ra (`Quality`)** | Tỷ lệ hoàn thành có chứng cứ xác minh (`Verified` DOM/UIA/LSP), `0` lỗi im lặng, `0` lặp thao tác mù | Đạt witness hợp lệ ở mọi bước bàn giao (`witness_diff`, `take_snapshot`, `list_console_messages == 0`, `mismatch_rate <= 0.02`) |
| **2. Tốc độ thực thi (`Runtime ms`)** | Tổng độ trễ tường (`wall-clock ms`) gồm số lượt round-trip LLM + thời gian thực thi tool/hook | Giảm số lượt thử sai (ví dụ `LSP` tìm đúng chỗ gọi trong 1–2 lệnh thay vì grep mò; `desktop_set_value` 1 phát thay cho nhiều lần sửa lỗi AutoComplete) |
| **3. Chi phí ngữ cảnh (`Context Cost tokens`)** | Token tiêu thụ bởi `<mcp_servers>` / schema nền + payload kết quả trả về (`take_snapshot` vs ảnh chụp, `--compact` vs full tree, `tdq ccr` cho JSON >32 KB) | Giảm mạnh chi phí nền nhờ Facade `75 -> 4` + lazy `model_decision`, và tránh bơm ảnh thô khi text A11y đã đủ |

---

## 8. Tóm tắt các điểm hành động cho Bản thiết kế Triển khai (chỉ-đọc, chưa sửa code)

1. **Sửa lệch thứ tự tìm kiếm code:** Cập nhật `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188,195` và `scripts/tdq_state.py:1710-1711,1725` (kèm đồng bộ sang `plugins/tdq-workflow-agy/scripts/tdq_state.py`) theo quy tắc chọn điểm vào (`LSP` cho symbol, `Grep` cho literal/`tests/`/`docs/`, `Graphify` + `Grep` cho khái niệm rộng) khớp với `AGENTS.md:21` và `analyze-research.md:38-44`.
2. **Mở rộng `qc.md:32`:** Bổ sung nhánh Native OS Desktop (`agent-desktop` + `witness_diff`) và hợp đồng `Hybrid Web <-> OS File Dialog` (Contract H2) vào trước bước `tdq_vision_diff.py` (`<= 3` vòng, `< 0.2%` plateau).
3. **Nâng cấp `domain-mcp-first.md` (giữ `trigger: model_decision`, `0 B` vào `AGENTS.md`):** Chứa bảng định tuyến 5 tầng và 3 hợp đồng handoff (`H1`, `H2`, `H3`) ở mức súc tích dưới ngưỡng ngân sách.
4. **Đồng bộ Skill Routing:** Thêm `agent-desktop` vào `DOMAIN_TRIGGERS` trong cả `skill_cmd.rs:54-82` lẫn `skill_inventory.py:64-110`, đồng thời cập nhật `scripts/defaults/domains/designer.json` bỏ tên skill v1 cũ (`tdq-intake`, `tdq-browser-test`).
5. **Bọc `agent-desktop` qua Facade `4-tool` (hoặc opt-in companion):** Loại bỏ 71 tên tool dư thừa khỏi `<mcp_servers>`, kèm `Tool Use Examples` cho `desktop_set_value` vs `desktop_type` và `witness_diff`.
