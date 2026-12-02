# Shard 4 — So sánh Hệ sinh thái Computer Use (4 Nhóm × 8 Trục) & Thiết kế Tích hợp Google Antigravity / `TDQ-Workflow v2.2.0`

> **Request:** `2026-12-02-0129-research-agent-desktop-computer-use` · **Task:** `T1.4 (Shard 4)`
> **Phạm vi:** Đối chiếu đa trục **Hơn gì · Thua gì · Khi nào chọn cái nào** giữa `vercel-labs/agent-desktop` và **4 nhóm công cụ Computer Use (16 đối thủ/tham chiếu)** trên **8 trục bắt buộc**, kèm bản thiết kế tích hợp cho **Google Antigravity** và **`TDQ-Workflow v2.2.0`**.

---

## 1. Bản đồ Đối thủ theo 4 Nhóm & Điều kiện Đánh giá Chuẩn

Mọi số liệu benchmark trong báo cáo này luôn gắn kèm điều kiện đo (bộ benchmark, số bước tối đa `max_steps`, độ phân giải ảnh hoặc mô hình nền LLM/VLM) để tránh đánh đồng các phép đo khác hệ quy chiếu.

### 1.1 Tổng quan Hồ sơ 4 Nhóm + Baseline `agent-desktop`

| Nhóm | Đại diện | Kiến trúc cốt lõi & Giấy phép | Quy mô / Áp dụng (nguồn công khai) |
|---|---|---|---|
| **Baseline (Native A11y CLI/FFI)** | **`vercel-labs/agent-desktop`** | Rust CLI + `libagent_desktop_ffi` (C ABI) + background command host (macOS), **0 bundled LLM**, native A11y (`AXUIElement` / UIA / AT-SPI2) → JSON `@snapshot_id:eN` (`v1.0.2` codebase / `v1.3.1` npm, Apache-2.0; npm mới lên `1.4.0`) | ~28,000+ stars · ~54,734 weekly npm downloads (`Single-source`: `github.com/vercel-labs/agent-desktop`, `npmjs.com/package/agent-desktop`; repo `1.0.2` chưa có benchmark `%` VLM đối chiếu) |
| **Nhóm A — Native A11y / Desktop MCP & CLI** | **`Windows-MCP`** (`CursorTouch`) | Python MCP server (`uvx windows-mcp`) dùng Windows UIA (`comtypes`/`UIAutomation`) + screenshot tùy chọn / `use_dom=True`, model-agnostic | ~12,300+ stars (`Single-source`: `github.com/CursorTouch/Windows-MCP`) |
| **Nhóm A** | **`terminator`** (`mediar-ai`) | Rust core + TypeScript/Python SDK + MCP (`terminator-mcp-agent`), Windows UIA deterministic background + LLM fallback (MIT) | ~1,600+ stars · vendor-reported ~95% task reliability (`Single-source`: `github.com/mediar-ai/terminator`) |
| **Nhóm A** | **`Peekaboo`** (`openclaw` / `steipete`) | Swift CLI + Node 22+ MCP wrapper (`@steipete/peekaboo`), hybrid pixel capture không cướp focus + macOS AX tree + agent loop tùy chọn (macOS 15+ Sequoia) | ~5,000+ stars (`github.com/openclaw/Peekaboo`, `peekaboo.sh`) |
| **Nhóm A** | **`macos-ui-automation-mcp`** (`mb-dev`) | Python MCP server đọc macOS AX tree + lọc kiểu JSONPath / accessibility ID hoặc tọa độ | ~34 stars (`github.com/mb-dev/macos-ui-automation-mcp`) |
| **Nhóm A** | **`Macuse`** (`macuse-app`) | Native macOS app + MCP server cầu nối Calendar/Mail/Notes/Reminders/Messages & UI Mac kèm prompt duyệt từng hành động | ~45–46 stars (`github.com/macuse-app/macuse-mcp`) |
| **Nhóm A** | **`DesktopCommanderMCP`** (`wonderwhy-er`) | **Dev-env MCP** (terminal streaming, process `list`/`kill`, filesystem, diff edit) — **không phải GUI automation** | ~10,400–10,500+ stars (`github.com/wonderwhy-er/DesktopCommanderMCP`) |
| **Nhóm A** | **`nut.js`** (`nut-tree/nut.js`) | Node/TS + native N-API: tọa độ, image template matching + A11y qua `@nut-tree/element-inspector` | ~2,900 stars (`github.com/nut-tree/nut.js`, `nutjs.dev`) |
| **Nhóm A** | **`PyAutoGUI`** (`asweigart/pyautogui`) | Python thuần pixel/tọa độ + OpenCV `locateOnScreen`; **0 A11y**, điều khiển chuột/phím vật lý | ~12,800 stars (`github.com/asweigart/pyautogui`) |
| **Nhóm B — Vision / Screenshot GUI Agents** | **Anthropic `computer-use`** | Versioned tool (`computer_20250124` → `computer_20251124` có `zoom` → `computer_toolset_20260801`), pure pixel screenshots + client-managed VM/Xvfb loop | Sonnet 4.5 **61.4%** OSWorld-Verified (100 steps, avg 4 runs); Sonnet 4: 42.2%; Claude 3.7: 35.9% (`Single-source`: `anthropic.com`, `os-world.github.io`); Claude 4.6/Opus tiers: **66%–72.7%** theo báo cáo thứ cấp (`Single-source`) |
| **Nhóm B** | **OpenAI `CUA` / Operator / Responses API** | `computer-use-preview` (`tools=[{"type":"computer_use_preview"}]`), Vision-RL GUI coordinates trên Responses API + sandbox runtime & human confirmation | Initial CUA **38.1%** OSWorld (`58.1%` WebArena, `87%` WebVoyager, `Single-source` OpenAI); báo cáo thứ cấp frontier 2026 **72.6%–74.2%** OSWorld (`Unverified`, chưa kiểm chứng độc lập) |
| **Nhóm B** | **ByteDance `UI-TARS-desktop` (`1.5`/`2.0`)** | Electron/TS desktop app + Agent TARS CLI/MCP + open-weights GUI VLM (Qwen-VL backbone, multi-turn RL; 2.0 gộp GUI + terminal/FS) | ~29K–40K+ stars (`UI-TARS-desktop`). OSWorld: `UI-TARS-72B-DPO` 24.6% · **`UI-TARS-1.5` 42.5%** (100 steps) · **`UI-TARS-2` 47.5%** (`arxiv.org/abs/2509.02544`) |
| **Nhóm C — Hybrid A11y + Vision** | **Microsoft `OmniParser v2` + `UFO2`** | `OmniParser v2` (`icon_detect_v3` YOLOv9-E, MIT) biến screenshot thành bbox + caption; `UFO2` (Desktop AgentOS) phối hợp `HostAgent` + `AppAgents` bằng **Windows UIA + OmniParser v2** + speculative multi-action | `OmniParser v2` + GPT-4o đạt **39.6** trên **ScreenSpot Pro** (`0.6s/frame` A100, `0.8s` RTX 4090). `UFO2` đạt **27.9%** WAA & **28.6%** OSWorld-W (GPT-4o) / **32.7%** (`o1`), cắt **tới 51.5%** chi phí inference/token (`arxiv.org/abs/2504.14603`) |
| **Nhóm D — Browser-Boundary Tools** | **`Playwright MCP`** (`microsoft/playwright-mcp`) | MCP server dùng Playwright browser accessibility snapshots (`[ref=e5]`) trên Chromium/Firefox/WebKit | ~40,400+ stars; schema khởi đầu **~13.7K–17K tokens** (`github.com/microsoft/playwright-mcp`) |
| **Nhóm D** | **`chrome-devtools-mcp`** (`ChromeDevTools`) | Official Chrome MCP qua Puppeteer/CDP (network traces, console, perf profiles, DOM/A11y) | ~58,000–59,000+ stars; schema khởi đầu **~17K tokens** (`github.com/ChromeDevTools/chrome-devtools-mcp`) |
| **Nhóm D** | **`browser-use`** (`browser-use/browser-use`) | Autonomous Python web-agent framework tự giữ agent loop (CDP + DOM/A11y reduction + optional vision) | ~122,300+ stars (`github.com/browser-use/browser-use`) |
| **Nhóm D** | **`agent-browser`** (`vercel-labs/agent-browser`) | Tool chị em của Vercel Labs: Rust CLI + background Node/CDP daemon + snapshot `-i` (`@eN` refs), Apache-2.0 | ~54,000+ stars; snapshot `-i` **~200–400 tokens** (**-82% đến -93%** vs browser MCP/full DOM) (`github.com/vercel-labs/agent-browser`) |

---

## 2. Ma trận So sánh 8 Trục Bắt buộc (4 Nhóm vs `agent-desktop`)

| Trục | `agent-desktop` (Baseline) | Nhóm A: Native A11y / Desktop MCP & CLI | Nhóm B: Vision / Screenshot GUI Models | Nhóm C: Hybrid A11y + Vision (`OmniParser v2` + `UFO2`) | Nhóm D: Browser-Boundary Tools |
|---|---|---|---|---|---|
| **1. Cơ chế Grounding** | **Pure OS A11y Tree** (`AXUIElement` / `CUIAutomation8` COM / AT-SPI2 D-Bus) → JSON refs `@snapshot_id:eN`; 7-tier `accname` + `--skeleton`/`--root`. | **Pure A11y:** `terminator` (Windows UIA), `macos-ui-automation-mcp` (AX + JSONPath), `Macuse` (AX + Apple apps). **Hybrid nhẹ:** `Windows-MCP` (UIA + optional screenshot/DOM), `Peekaboo` (AX + pixel capture). **Pixel/Tọa độ:** `PyAutoGUI`, `nut.js` (`element-inspector` tùy chọn). **Không GUI:** `DesktopCommanderMCP` (shell/FS). | **Pure Pixel Vision:** Screenshot toàn màn hình/vùng → tọa độ `(x, y)` & phím/chuột (`computer_20251124` thêm `zoom` crop; `UI-TARS-2` ghép GUI coordinates + terminal/FS). | **Hybrid 2 tầng:** `UFO2` ưu tiên **Windows UIA** cho control chuẩn, fallback sang **`OmniParser v2`** (YOLOv9-E `icon_detect_v3` + icon captioning) để bóc bbox + semantic label từ pixel. | **Browser DOM/CDP/A11y:** `Playwright MCP` (Playwright A11y refs), `chrome-devtools-mcp` (CDP DOM/A11y/network/console), `browser-use` (DOM reduction + optional vision), `agent-browser` (CDP A11y `-i` `@eN` refs). |
| **2. Tốc độ & Độ trễ thực thi** | **Nhanh nhất ở tầng OS:** Native CLI link `~21 ms/call` (`postinstall`, hoặc `~146 ms` qua Node wrapper fallback); GTK4 cached read `<20 ms` (`Cache.GetItems` trên Linux probe; adapter production dùng D-Bus đồng thời); macOS socket host tránh cold start; `~100 ms` daemon query; auto-wait `5,000 ms` / snapshot timeout `3,000 ms`. | `terminator`: gần tốc độ CPU cho Windows UIA deterministic. `Windows-MCP`: **0.2–0.5s**/action (lên **0.7–2.5s+** khi tải cao). `Peekaboo`: Swift capture nhanh nhưng gắn VLM turn nếu bật agent loop. `PyAutoGUI`/`nut.js`: ms-level input, `locateOnScreen` tốn chục–trăm ms. *(Lưu ý: `agent-desktop` AT-SPI2 Linux sync `~2.1 ms/node`, concurrent `~0.6 ms/node`).* | **Chậm nhất:** 1–5s+ VLM round-trip cho mỗi bước + encode/upload screenshot; multi-step wall time dài (OSWorld chạy trần `100 steps`). `UI-TARS` local giảm network RTT nếu có GPU mạnh. | **Trung bình-Chậm:** `OmniParser v2` tốn **0.6s/frame** (NVIDIA A100) hoặc **0.8s/frame** (RTX 4090), giảm 60% so với v1, cộng thêm LLM turn; nhưng **`UFO2` speculative multi-action** gom nhiều bước giúp giảm đáng kể tổng số vòng LLM. | **Nhanh ở tầng driver:** CDP/Playwright thao tác cấp ms; bottleneck nằm ở LLM turn. `agent-browser` giữ browser resident qua Node daemon tránh cold-start; `browser-use` loop nội bộ nhanh nhưng chạy nhiều vòng suy luận. |
| **3. Chi phí Token & Schema Overhead** | **Thấp nhất tầng OS:** **0 token MCP schema** (chỉ CLI/skill khi gọi). Snapshot vùng Apple Maps **~273 tokens**; mô phỏng multi-step **~31K tokens** vs **~198K** screenshot loop (**-84%**, `Single-source` từ bài viết thứ cấp; lưu ý repo gốc `1.0.2` chưa có benchmark `%` VLM đối chiếu theo `shard-2:11`). `RefMap` bị giới hạn trần **1 MiB** để chặn tràn context. | `Windows-MCP` UIA text **~250–1,200 tokens/step** nhưng trả phí schema MCP cố định lúc khởi tạo; `Peekaboo` tăng mạnh khi đính ảnh. `DesktopCommanderMCP`, `Macuse`, `macos-ui-automation-mcp` tốn schema MCP thường trực. `PyAutoGUI`/`nut.js` tốn **0 token** nếu code cứng, tốn cao nếu nhồi ảnh cho LLM tự tính tọa độ. | **Cao nhất:** Anthropic `computer-use` tốn **466–499 tokens** system prompt + **735 tokens/tool** + công thức ảnh `ceil(w/28)*ceil(h/28)` = **1,036 tokens** (`1024×768`) hay **1,196 tokens** (`1280×720`) mỗi screenshot (~1,000–1,800+ tok/step tích lũy). Claude Sonnet 4.5 **$3/$15** per 1M in/out, Opus 4.5/4.6 **$5/$25**; OpenAI `computer-use-preview` **~$3/$12**. `UI-TARS` self-host tránh API token bill nhưng tốn GPU. | **Tiết kiệm đáng kể so với Pure Vision:** `OmniParser v2` chuyển ảnh thành danh sách bbox+text nhỏ gọn hơn gửi ảnh raw nhiều vòng, còn **`UFO2` speculative multi-action** cắt **tới 51.5%** chi phí inference/token trong eval của `UFO2` (`arxiv.org/abs/2504.14603`). | **Phân hóa rõ rệt:** `Playwright MCP` (**13.7K–17K tokens** schema khởi đầu, 20+ tools, ~$0.08–$0.35/task khi snapshot cộng dồn) & `chrome-devtools-mcp` (**~17K tokens** schema + trace verbose). Ngược lại **`agent-browser`** dùng CLI (`0` MCP schema bloat) + `snapshot -i` **~200–400 tokens** (**-82% đến -93%**). `browser-use` tốn hàng triệu input tokens nội bộ nhưng cách ly khỏi context IDE chủ. |
| **4. Headless vs Cướp chuột / Focus** | **Headless mặc định** cho A11y semantic (`AXUIElement` / UIA `InvokePattern` / AT-SPI2) — không di chuyển con trỏ vật lý, không cướp focus cửa sổ nền. `--headed` opt-in mới chiếm chuột/focus (bắt buộc cho `type`, `double-click`, `drag` trên Win/macOS tùy lệnh). | `terminator`: chạy **headless/background** UIA trên Windows. `Peekaboo`: chụp ảnh **không cướp focus**, nhưng inject input vật lý. `Windows-MCP`, `nut.js`, `PyAutoGUI`: **cướp chuột & focus** hệ thống (`SendInput`/`CGEvent`). | **Cướp chuột/focus trên máy thật**; trong sản xuất phải cô lập trong **Docker / Xvfb / VM / cloud browser sandbox** để không phá phiên làm việc người dùng. | `UFO2` dùng **Windows UIA nền** khi có thể, chỉ focus/GUI physical khi control không hỗ trợ semantic API (hỗ trợ hybrid). | **Headless browser bẩm sinh** (tab/context cô lập, `0` cướp chuột OS); `chrome-devtools-mcp` chạy profile riêng (`--userDataDir`) không chạm app desktop khác. |
| **5. Hỗ trợ `<canvas>` / WebGL / Game / UI tự vẽ** | **Mù hoàn toàn:** Trả cây rỗng hoặc thiếu node (`no tree nodes = no refs`) trên HTML5 `<canvas>` (Figma), WebGL, game Unity/Unreal, OpenGL/Skia/Dear ImGui không có A11y bridge, hay VNC/RDP pixels. | **Mù** ở tool pure A11y (`terminator`, `macos-ui-automation-mcp`). **Hỗ trợ một phần/đầy đủ** ở tool có kênh vision/pixel fallback (`Peekaboo` capture + VLM, `nut.js`/`PyAutoGUI` template matching). `DesktopCommanderMCP` không liên quan GUI. | **Hỗ trợ toàn diện:** Nhìn mọi pixel render trên màn hình; `UI-TARS-2` huấn luyện riêng cả gameplay lẫn web/OS. | **Hỗ trợ mạnh:** `OmniParser v2` phát hiện icon/vùng bấm ngay cả khi UIA mù (trên Windows), đạt **39.6** trên **ScreenSpot Pro** (benchmark icon siêu nhỏ độ phân giải cao). | **Yếu trên `<canvas>`/WebGL:** Chỉ thấy vỏ `<canvas>` trong DOM/A11y, mù tọa độ nội bộ nếu thiếu JS hook/eval; đồng thời **mù 100%** bên ngoài cửa sổ trình duyệt. |
| **6. Độ phủ đa OS** | **Đa nền tảng (Win + macOS + Linux):** `macOS` (AXUIElement), `Windows` (Win 10 1809+ / Server 2019+), `Linux` (Ubuntu 24.04 GNOME 46, X11 đầy đủ; **Wayland** bị chặn pointer gestures & window ops). | **Phần lớn đơn OS:** `Windows-MCP` & `terminator` (Windows chính; macOS/Linux của `terminator` còn experimental); `Peekaboo` (**macOS 15+ Sequoia only**); `Macuse` & `macos-ui-automation-mcp` (**macOS only**). Đa OS: `nut.js`, `PyAutoGUI`, `DesktopCommanderMCP` (không GUI). | **Độc lập OS** qua framebuffer/VNC/VM (Linux/Win/macOS đều chụp ảnh & gửi tọa độ được). | `OmniParser v2` là model vision chạy đa OS; nhưng **`UFO2` chỉ hỗ trợ Windows** (dựa sâu vào Windows UIA & Win32/Office COM). | **Độc lập OS cho web** (Win/macOS/Linux chạy Chromium/Firefox/WebKit), nhưng **chỉ giới hạn trong trình duyệt** (không mở/bấm app native, OS dialog hay system tray). |
| **7. Tính xác định & Xử lý Stale-Ref** | **Rất cao:** Ref gắn chặt phiên bản snapshot (`@s8f3k2p9:e1`), cấp `InteractionLease` liên tiến trình, re-resolve theo `pid + process_instance` generation token + `retained_object` (macOS) + `native_id` + text + 5-point occlusion gate + post-action verification (`50ms`–`400ms`). Trả lỗi tường minh `STALE_REF`, `AMBIGUOUS_TARGET`, `DeliverySemantics` (`not_delivered` vs `delivered_verified`). | **Cao ở `terminator`** (Playwright-like UIA locators + retry). **Trung bình** ở `Windows-MCP` / `macos-ui-automation-mcp` (UIA/AX selector có thể drift khi DOM/row tái sử dụng). **Thấp** ở `PyAutoGUI`/`nut.js` tọa độ thuần (gãy ngay khi đổi DPI/cửa sổ dịch chuyển). | **Xác suất (Probabilistic):** Dễ lệch vài pixel ("fat-finger") khi UI dịch chuyển hoặc khác DPI; không có cơ chế `STALE_REF` bẩm sinh nếu giữa lúc chụp và lúc click UI vừa đổi trạng thái. | **Cao hơn Pure Vision:** `UFO2` neo bằng UIA handle/control metadata khi có, kết hợp verification vòng sau để giảm trượt tọa độ từ `OmniParser v2`. | **Rất cao:** Playwright/CDP có auto-wait, actionability check và ref gắn DOM/AX (`agent-browser` `@eN` bắt buộc snapshot lại sau khi navigate; `chrome-devtools-mcp` `take_snapshot` trả `uid`). |
| **8. Bảo mật, Quyền OS & Rò rỉ PII** | **Tôn trọng ranh giới OS (nhưng có khe rò PII ở artifact):** Tự phát hiện UIPI/elevation qua `GetTokenInformation` → `PERM_DENIED`; chặn `close-app` tiến trình hệ thống & shortcut nguy hiểm (`POLICY_DENIED`); ẩn field password (`IsPassword`/AT-SPI role 40, trừ ngoại lệ GTK4 `Adw.PasswordEntryRow` role 61). **Rủi ro PII:** `snapshot`, `screenshot`, HTML debug export, `session start --screenshots` và `jev-desktop` chứa nội dung desktop thô chưa redact. | `Windows-MCP`: có human-takeover gate, bị chặn bởi Windows **UIPI / Secure Desktop** (`UIA` 0 phần tử, `SendInput` drop im lặng). `Peekaboo`: đòi cả **Screen Recording + Accessibility** TCC. `Macuse`: nhắc duyệt từng thao tác nhạy cảm. `PyAutoGUI`/`nut.js`: không có guardrail policy sẵn. | **Rủi ro cao nhất nếu chạy host thật:** Screenshot chụp toàn bộ email/mật khẩu/token hiển thị gửi lên cloud VLM; trong thực tế bắt buộc **VM/Docker sandbox** + confirmation gate (OpenAI Operator/CUA bắt buộc user duyệt giao dịch/đăng nhập). | `OmniParser v2` có thể chạy local giảm rò ảnh thô ra ngoài nếu ghép local LLM; `UFO2` chạy host Windows nên chịu nguyên UIPI/UAC và rủi ro PII nếu đẩy screenshot lên GPT-4o/`o1`. | **Cô lập tốt nhất ở tầng trình duyệt:** Chỉ thấy tab/origin trong profile riêng (ví dụ `ChromeDevProfile`), không đọc được app desktop hay file ngoài trình duyệt; rủi ro chính là cookie/session đăng nhập trong profile test. |

---

## 3. Phân tích "Hơn gì · Thua gì · Khi nào chọn cái nào"

### 3.1 `agent-desktop` vs Nhóm A (Native A11y / Desktop MCP & CLI)
- **Hơn gì:**
  1. **Độ phủ 3 OS trong 1 binary/contract thống nhất:** Thay vì ghép `Windows-MCP`/`terminator` (Win) + `Peekaboo`/`Macuse` (macOS) với schema khác nhau, `agent-desktop` cung cấp cùng 60 subcommands và JSON v2.5 `DeliverySemantics` trên macOS, Windows và Linux.
  2. **0 MCP Schema Bloat & Ràng buộc An toàn Chặt:** Không bơm hàng nghìn token schema MCP cố định vào context; có sẵn `InteractionLease`, 5-point `receives_events` occlusion check, `STALE_REF`/`AMBIGUOUS_TARGET`, và `DeliverySemantics` (`retry: safe` chỉ khi `not_delivered`) — điều mà `PyAutoGUI`, `nut.js`, `Windows-MCP` hay `macos-ui-automation-mcp` thiếu hoặc chỉ có ở mức cơ bản.
  3. **Hiệu năng CLI native (`~21 ms`) + Headless mặc định:** Hơn hẳn `PyAutoGUI`/`nut.js` (luôn cướp chuột/focus) và nhanh hơn chu kỳ `0.2–0.5s` Python COM của `Windows-MCP`.
- **Thua gì:**
  1. **Thua `Peekaboo` ở macOS hybrid vision:** `Peekaboo` kết hợp pixel capture + AX tree + multi-model agent loop cho phép xử lý icon/canvas không có `AX` node trên macOS 15+.
  2. **Thua `terminator` về độ sâu Windows-native & persistent locator:** `terminator` bám sâu vào Windows UIA với Playwright-style selector không phụ thuộc vào vòng chụp snapshot tĩnh 1 MiB, trong khi `agent-desktop` không có command host giữ handle trên Windows/Linux (chỉ macOS mới có `RetainedRefSession` 15 phút) và từng ghi nhận bottleneck teardown UIA event handler khi cửa sổ churn (`86,184 ms` trên test probe Windows Server 2019).
  3. **Không thay thế `DesktopCommanderMCP`:** `DesktopCommanderMCP` làm terminal streaming, process management, surgical file edits; `agent-desktop` chỉ làm GUI desktop.
- **Khi nào chọn cái nào:**
  - Chọn **`agent-desktop`** khi agent cần điều khiển **app native đa OS** (macOS + Windows + Linux) có expose A11y tốt, chạy nền không cướp chuột, và đã có shell capability (Claude Code, Codex, Antigravity).
  - Chọn **`terminator`** nếu bài toán **100% Windows** (ERP, WPF/Win32/Electron phức tạp) cần Playwright-like semantic locator tốc độ cao.
  - Chọn **`Peekaboo`** nếu **100% macOS 15+ (Sequoia)** và cần chụp/nhìn pixel các app không gắn đủ `AX` labels.
  - Chọn **`Macuse`** cho người dùng cuối muốn cầu nối an toàn vào Apple Mail/Calendar/Notes với prompt xác nhận từng bước.
  - Chọn **`nut.js` / `PyAutoGUI`** chỉ cho script kiểm thử cố định trên màn hình khóa độ phân giải (kiosk/game đơn giản) không cần LLM.

### 3.2 `agent-desktop` vs Nhóm B (Vision / Screenshot GUI Agents & Models)
- **Hơn gì:**
  1. **Chi phí token giảm ~84% theo mô phỏng thứ cấp (`31K` vs `198K` tokens, `Single-source`; lưu ý `shard-2:11` repo gốc `1.0.2` chưa có benchmark `%` VLM đối chiếu)** và độ trễ mỗi thao tác giảm từ **vài giây VLM + 1,036–1,800+ token ảnh/lượt** xuống **`~21–100 ms` + ~273 token JSON vùng**.
  2. **Không cướp chuột vật lý & tính xác định cao:** `agent-desktop` không bị "lệch 4px" khi độ phân giải đổi hoặc pop-up bật đè (bị `InterceptedBy` bắt tại 5-point occlusion gate).
- **Thua gì:**
  1. **Mù 100% khi không có cây A11y:** Anthropic `computer-use` (Sonnet 4.5 **61.4%** OSWorld-Verified, 100 steps), OpenAI CUA (**38.1%** initial OSWorld `Single-source` → **72.6%–74.2%** thế hệ 2026 `Unverified`), và `UI-TARS-2` (**47.5%** OSWorld) làm được mọi tác vụ trên Figma `<canvas>`, game, app remote desktop/VNC, installer tự vẽ mà `agent-desktop` trả cây rỗng.
  2. **Không tự lý luận thị giác:** `agent-desktop` không có VLM nội tại để hiểu ngữ nghĩa hình ảnh/biểu đồ chưa gán nhãn `accname`.
- **Khi nào chọn cái nào:**
  - Chọn **Nhóm B (Anthropic `computer-use` / OpenAI CUA / `UI-TARS-2`)** khi môi trường mục tiêu là **sandbox/VM/Docker cô lập** chứa app đồ họa, `<canvas>`, game, VNC hoặc OS sạch không kiểm soát được cờ `--force-renderer-accessibility`. Chọn **`UI-TARS-desktop` (`1.5`/`2.0`)** nếu cần **open-weights self-hosted** tránh lộ dữ liệu màn hình lên API ngoài.

### 3.3 `agent-desktop` vs Nhóm C (Hybrid A11y + Vision: `OmniParser v2` + `UFO2`)
- **Hơn gì:**
  1. **`agent-desktop` gọn nhẹ, đa OS, không cần GPU:** `tdq-dispatch`-scale workflow chạy ngay trên laptop thường không cần RTX 4090/A100 (`0.6s–0.8s/frame` của `OmniParser v2`), chạy cả macOS & Linux X11 trong khi `UFO2` khóa chặt Windows.
- **Thua gì:**
  1. **Khả năng "fallback thông minh" trên Windows:** `UFO2` chứng minh kiến trúc **UIA trước, `OmniParser v2` sau** giải quyết triệt để điểm mù icon không nhãn trên Windows (ScreenSpot Pro **39.6**) và **speculative multi-action** giúp cắt **tới 51.5%** chi phí suy luận. `agent-desktop` không có tầng parser thị giác dự phòng nào (trừ `jev-desktop` chỉ đọc skeleton JSON qua API ngoài).
- **Khi nào chọn cái nào:**
  - Chọn **`OmniParser v2` + `UFO2`** cho nghiên cứu hoặc agent tự trị **chuyên Windows** cần độ phủ tối đa trên phần mềm kế thừa/Office/CAD có nhiều icon tự vẽ. Lấy **bài học kiến trúc của `UFO2`** (A11y-first + Vision fallback có chọn lọc) để vá điểm mù `<canvas>` cho `agent-desktop`.

### 3.4 `agent-desktop` vs Nhóm D (Browser-Boundary Tools)
- **Hơn gì:**
  1. **Vượt ranh giới trình duyệt:** `Playwright MCP`, `chrome-devtools-mcp`, `browser-use`, và `agent-browser` hoàn toàn bất lực trước hộp thoại OS (`Save As` native dialog), tray icon, Electron app chưa bật CDP port, Finder/Explorer, hay thao tác chéo app (Excel → Slack → Chrome).
  2. **Hơn `Playwright MCP` & `chrome-devtools-mcp` về token:** Tránh khoản thuế **13.7K–17K tokens** schema MCP ngay khi mở phiên.
- **Thua gì:**
  1. **Thua toàn diện *bên trong* trang web:** Công cụ trình duyệt đọc thẳng DOM, Shadow DOM, `network` requests, `console` errors, cookies, `evaluate_script` và chạy **headless thực sự** không cần cờ Chromium `--force-renderer-accessibility` (và không dính bug 2s debounce `AXEnhancedUserInterface` trên macOS hay cây 13 node khi bị che trên Windows).
  2. **Thua `agent-browser` ngay trong cùng nhà Vercel cho web:** `agent-browser` đạt đúng triết lý `-i` `@eN` **~200–400 tokens** (`-82%` đến `-93%` vs browser MCP) trực tiếp qua CDP nên sạch, ổn định và nhẹ hơn gấp nhiều lần việc đi vòng qua OS A11y tree để đọc Chrome/Arc.
- **Khi nào chọn cái nào:**
  - **Web / SPA / HTML preview / Network & Console debugging:** Dùng **`chrome-devtools-mcp`** (khi cần debug console/network/perf) hoặc **`agent-browser` / `Playwright MCP`** (khi cần E2E browser flow sạch; ưu tiên `agent-browser` cho chuỗi >10 bước để tránh context bloat).
  - **Native Desktop / Electron không mở CDP / Cross-app OS workflow:** Dùng **`agent-desktop`** (hoặc `terminator` nếu chỉ Windows).

---

## 4. Kiến trúc Hiện tại của Google Antigravity & `TDQ-Workflow v2.2.0`

Đo kiểm trực tiếp trên mã nguồn nhánh hiện tại (`plugins/tdq-workflow-agy/` và `hooks/rust/tdq-dispatch/`):

1. **Trần Ngân sách Always-On (`tests/test_agy_v2_budget.py:47-68`):**
   - `plugins/tdq-workflow-agy/rules/AGENTS.md`: đo thực tế **`2,463 B`** (trần cứng `<= 2,500 B` → **chỉ còn dư `37 B`**!).
   - Tổng always-on (`AGENTS.md` `2,463 B` + `5` skill descriptions `655 B` + `4` agent descriptions `420 B`): **`3,538 B`** (trần cứng `<= 5,000 B` → **còn dư `1,462 B`**).
   - Lưu ý cấp nền tảng Antigravity (`docs/research/01-soul-and-rules-audit.md:221`): mọi always-on rules chia sẻ `20,000 tokens` `defaultRulesBudget`; vượt ngưỡng bị giáng cấp thành file pointer.
2. **Hợp đồng Progressive Skills (`plugins/tdq-workflow-agy/skills/` & `scripts/token_budget.py`):**
   - `tests/test_agy_v2_budget.py:93-97` khóa **đúng `5` plugin skills** (`tdq-deep`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`, `tdq-spec`), mọi file `skills/*/references/*.md` chịu trần **`3,500 tokens`** (`token_budget.py:48`).
   - `scripts/skill_inventory.py` (`DOMAIN_TRIGGERS`, `EXTENSION_BONUSES`) và Rust `tdq skill --match "<query>"` định tuyến theo ngữ cảnh trên **4 Antigravity roots** (`workspace`, `user`, `plugin:<id>`, `builtin`) mà không nạp nội dung skill vào always-on prompt.
3. **Kiến trúc `tdq-dispatch` Rust CLI & Hook (`hooks/rust/tdq-dispatch/`):**
   - `Cargo.toml:8-22`: chỉ **7 crate nhẹ** (`serde`, `serde_json`, `regex`, `sha2`, `lexopt`, `ignore`, `memchr`), build với **`panic = "abort"`**, `opt-level = "s"`, `lto = true`, `strip = "symbols"`.
   - Kích thước binary phát hành trên đĩa (`plugins/tdq-workflow-agy/bin/`): `tdq-dispatch-darwin-arm64` **`3,169,488 B`** (`3.17 MB`), `tdq-dispatch.exe` **`3,585,024 B`** (`3.59 MB`), `tdq-dispatch-linux-x86_64` **`4,154,664 B`** (`4.15 MB`).
   - `hooks.json`: `5` hook entries trên `3` events (`SessionStart`, `PreToolUse` `--edit-guard`/`--shell-guard`/`--mcp-guard`, `Stop --deep-only`).
   - Nhóm C passthrough (`hooks/rust/tdq-dispatch/src/cli/passthrough.rs:15-44`): `tdq <group>` ủy quyền minh bạch sang Python/Node trong `scripts/` (với `TDQ_RUST_CLI=0`) khi không cài đặt native trong Rust.
4. **Kiểm dịch MCP & Chính sách Tin cậy (`~/.tdq/mcp-policy.json`):**
   - `plugins/tdq-workflow-agy/mcp_config.json` hiện chỉ khai báo `3` MCP servers (`lsp`, `chrome-devtools`, `tavily-primary`), toàn bộ đi qua `scripts/tdq_mcp_launcher.mjs` (có **Caveman `tools/list` schema shrink** bỏ `$schema`, `title`, `examples`, `$comment` và rút gọn mô tả mà giữ nguyên ràng buộc).
   - `pre_tool_use.rs:1188-1240` + `scripts/mcp_policy.py` thi hành chế độ `balanced`: chỉ server nằm đồng thời trong user policy và baseline mặc định (`scripts/defaults/mcp-policy.default.json`) hoặc tool có tiền tố `read_prefixes` mới auto-allow; mọi tool write/destructive từ server lạ bị **`deny`** tới khi user chạy `tdq mcp approve --server <name>` (lưu SHA-256 schema vào `~/.tdq/mcp-policy.json`).
5. **Kỷ luật PII / Transcript & Kênh Kiểm thử UI Hiện có:**
   - `scripts/tdq_transcript.py:1-6` chỉ trích identities, timestamps và diagnostic counters; `hooks/rust/tdq-dispatch/src/storage.rs:968` áp dụng `redact_ccr_secrets` + `mask_home_paths` trước khi ghi CCR; tức chuẩn mực TDQ là **`0` PII chưa duyệt lọt vào transcript/log**.
   - Kiểm thử UI hiện tại (`skills/tdq-qc-report/references/qc.md:32`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_vision_diff.py`): kiểm Accessibility Tree qua `chrome-devtools` (`take_snapshot` + `uid`, `list_console_messages`, `list_network_requests`) trước khi chụp `--dist` cho `tdq_vision_diff.py` so diff pixel (tối đa 3 vòng, hỗ trợ `--ignore-boxes` che vùng động).

---

## 5. So sánh & Chấm điểm 3 Phương án Tích hợp `agent-desktop` vào `TDQ-Workflow v2.2.0`

Thang điểm `1–5` (5 = tối ưu nhất), trọng số phản ánh trực tiếp Soul **`chất lượng > runtime > context cost`** và các bất biến `v2.2.0`:

| Tiêu chí (Trọng số) | Option 1: Progressive On-Demand Skill + Local CLI (`skill_inventory --match` + PII guardrail) | Option 2: C-ABI FFI Binding (`libagent_desktop_ffi`) nhúng trong `tdq-dispatch` Rust | Option 3: Dedicated MCP Wrapper (`mcp_config.json` / `tdq_mcp_launcher.mjs` + `tdq mcp approve`) |
|---|---|---|---|
| **1. Tác động Always-On Budget (`25%`)** | **5/5** — `0 B` vào `AGENTS.md` (giữ nguyên `2,463 B <= 2,500 B`); `0` MCP tool schema bloat. Nếu đặt skill ở root `workspace`/`user` (hoặc cập nhật danh sách skill có kiểm soát), tổng plugin always-on `3,538 B <= 5,000 B` không bị phình. | **4/5** — `0 B` vào `AGENTS.md`, nhưng vẫn phải viết hướng dẫn CLI subcommands + tăng độ phức tạp tài liệu. | **2/5** — Ngay cả khi qua `tdq_mcp_launcher.mjs` Caveman shrink, bọc 60 subcommands `agent-desktop` thành MCP tools sẽ bơm hàng nghìn token `tools/list` schema vào mọi phiên kích hoạt server (tương tự gánh nặng 13.7K–17K tokens của `Playwright MCP`/`chrome-devtools-mcp`). |
| **2. Chi phí Bảo trì Build & Đa OS (`20%`)** | **5/5** — Tận dụng binary release có chữ ký/attestation từ `vercel-labs/agent-desktop` (hoặc cài qua `npm`/`brew` trong `tdq setup`), `0` thay đổi `Cargo.toml` của `tdq-dispatch`. | **1/5** — **Đứt gãy kiến trúc nặng:** `tdq-dispatch` nặng `3.17–4.15 MB` với 7 crates & `panic = "abort"`; nhúng `agent-desktop` kéo theo giới hạn **15 MB/binary**, ép đổi `panic = "unwind"` (do `crates/ffi/src/lib.rs:24-38` `compile_error!` nếu `abort`), và đòi hỏi toolchain Obj-C `.m` (macOS), COM/WinRT (Windows), D-Bus/X11 (Linux). | **2/5** — `agent-desktop` **không có MCP server chính chủ**; TDQ phải tự viết & bảo trì thêm lớp Node/Python MCP server dịch 60 subcommands JSON-RPC sang CLI/FFI, tự gánh bug phiên bản khi `agent-desktop` nâng cấp. |
| **3. Độ đầy đủ Tính năng & Độ tin cậy (`25%`)** | **5/5** — Dùng trọn vẹn 60 subcommands CLI: `--skeleton`, `--root <ref>`, `--interactive --compact`, `window_id`, `DeliverySemantics` đầy đủ và macOS 15-min `RetainedRefSession` command host. | **2/5** — **Thiếu parity nghiêm trọng ở FFI (`recon-agent-desktop.md:58`):** `ad_snapshot` chỉ chụp cửa sổ đang focus, **không hỗ trợ `window_id`, `--skeleton`, hay `--root` drill-down**; `ad_close_app` và `ad_drag` không trả `OperationReport` (`disposition`, `steps`, `target`); `AdNativeHandle` bị khóa thread-affine. | **4/5** — Nếu MCP wrapper gọi lại CLI thì đủ tính năng, nhưng thêm 1 hop stdio JSON-RPC và khó kiểm soát batch/auto-wait linh hoạt bằng gọi CLI trực tiếp. |
| **4. Kiểm soát Bảo mật, Quyền & Chống Rò PII (`20%`)** | **5/5** — Mọi lệnh shell đi qua `PreToolUse --shell-guard` của `tdq-dispatch`; có thể chặn ngay trong hook/wrapper các cờ rò PII (`session start --screenshots`, `jev-desktop`, dump HTML debug thô), chạy `redact_ccr_secrets` + `mask_home_paths` trên output lớn qua `tdq ccr`. | **4/5** — Có thể redact ở lớp Rust trước khi trả stdout, nhưng phải tự viết lại toàn bộ bộ lọc ảnh/tree trong Rust. | **3/5** — Có cổng `~/.tdq/mcp-policy.json` (`tdq mcp approve` phân loại `read_prefixes` vs `write_prefixes` và khóa SHA-256), nhưng payload `call_mcp_tool` vẫn đi thẳng vào lịch sử chat của IDE (nguy cơ `snapshot`/`clipboard` chứa PII lọt nguyên vào transcript phiên làm việc). |
| **5. Khả năng Khám phá bởi Agent (`10%`)** | **4/5** — `tdq skill --match "<query>" --json` (`skill_inventory.py`) + rule `model_decision` (`rules/domain-desktop-qa.md` hoặc cập nhật `domain-mcp-first.md` lazy) kích hoạt đúng lúc cần test desktop mà không tốn context nền. | **3/5** — Ẩn trong `tdq` subcommand, model ít tự biết nếu không có skill/rule chỉ đường. | **5/5** — Tự động lộ diện trong danh sách MCP tools chuẩn của mọi IDE tương thích MCP. |
| **Tổng điểm có trọng số** | **4.90 / 5.00 (TỐI ƯU)** | **2.65 / 5.00 (LOẠI)** | **3.00 / 5.00 (DỰ PHÒNG CÓ ĐIỀU KIỆN)** |

### Lý giải chi tiết tại sao Option 2 & Option 3 bị loại / hạ ưu tiên
- **Tại sao LOẠI Option 2 (C-ABI FFI trong `tdq-dispatch`):**
  1. **Xung đột chiến lược biên dịch:** `tdq-dispatch` là hook dispatcher `O(1)` chạy ở mọi turn (`6.72 ms` `SessionStart`), tối ưu kích thước `3.17–4.15 MB` và dùng `panic = "abort"`. Trong khi đó `crates/ffi` ép `panic = "unwind"` (`compile_error!` nếu `abort`), kéo thêm hệ phụ thuộc đồ sộ (macOS Obj-C bridges + `AXUIElement`, Windows `CUIAutomation8` + WinRT `WGC`, Linux `zbus` + `x11rb`) làm binary phình lên mức ngân sách `15 MB` (`+3.5×` đến `+4.7×` kích thước hiện tại).
  2. **Mất các tính năng cốt lõi chống tràn context:** `ad_snapshot` trong FFI thiếu `--skeleton` và `--root` (`recon-agent-desktop.md:58`). Với các app Electron lớn như VS Code hay Antigravity IDE (hàng nghìn node A11y), gọi FFI `ad_snapshot` full sẽ làm tràn ngưỡng `1 MiB` RefMap hoặc làm nghẽn context agent — phá vỡ chính mục tiêu tiết kiệm token của `agent-desktop`.
- **Tại sao KHÔNG chọn Option 3 (Dedicated MCP Wrapper) làm mặc định:**
  1. **Đi ngược thiết kế "Zero MCP Bloat" của cả Vercel lẫn TDQ v2.2.0:** Chính Chris Tate / Vercel Labs tách `agent-desktop` thành CLI thay vì MCP để không lặp lại thuế schema **13.7K–17K tokens** của `Playwright MCP` và `chrome-devtools-mcp`. Dù `tdq_mcp_launcher.mjs` có Caveman shrink (`tools/list`), việc tự duy trì một MCP wrapper riêng cho 60 subcommands vẫn tạo gánh nặng bảo trì và chi phí schema thường trực, đồng thời làm kết quả `snapshot` thô đổ thẳng vào chat transcript thay vì lọc/offload qua `tdq ccr`.

---

## 6. Kiến trúc Khuyến nghị cho Kiểm thử UI / E2E Desktop trong Antigravity & TDQ

Kết hợp **Option 1 (Progressive On-Demand Skill + Local CLI)** với bài học hybrid từ **`Peekaboo`** và **`UFO2`**, hệ thống kiểm thử UI/E2E của TDQ nên vận hành theo **tháp 3 tầng phân định ranh giới rõ ràng** (cùng `chrome-devtools` và `tdq_vision_diff.py`):

```text
Mục tiêu UI cần kiểm thử trong QC / E2E
  ├─► [1] Web / SPA / Archify HTML Preview (trong trình duyệt)
  │     └─ chrome-devtools MCP (take_snapshot + uid, console, network)
  │        [hoặc agent-browser CLI nếu flow E2E > 10 bước cần tiết kiệm token]
  │
  ├─► [2] Native Desktop App / Electron chưa bật CDP / Cross-App OS Flow
  │     └─ agent-desktop CLI (on-demand qua Skill + tdq desktop/shell-guard)
  │        • Mặc định --headless, --interactive --compact
  │        • App lớn (Electron/IDE): --skeleton -> --root <ref>
  │        • Windows-only heavy WPF/UIA fallback tùy chọn: terminator
  │
  └─► [3] Visual Regression & Điểm mù (<canvas> / WebGL / Game / Custom-drawn UI)
        ├─ Kiểm sai lệch pixel: agent-desktop screenshot (cấm capture ngoài vùng app)
        │    ──► tdq_vision_diff.py (--ignore-boxes vùng động, <= 3 vòng)
        └─ Tương tác nút tự vẽ không có A11y node (bài học Peekaboo + UFO2):
             • macOS 15+: Peekaboo hybrid AX + capture
             • Windows: OmniParser v2 / UFO2 bbox grounding
             • Đa OS có kiểm soát: VLM + agent-desktop --headed click x y (User Gate)
```

### Quy tắc Triển khai Cụ thể trên `TDQ-Workflow v2.2.0` (Không phá vỡ Bất biến)

1. **Giữ `AGENTS.md <= 2,500 B` & `5` Plugin Skills cố định:**
   - **Không thêm dòng nào vào `plugins/tdq-workflow-agy/rules/AGENTS.md`** (đang ở `2,463 B`, chỉ còn `37 B` đệm).
   - Đặt quy trình thao tác `agent-desktop` dưới dạng **on-demand workspace/user skill** (ví dụ `.agents/skills/desktop-e2e/SKILL.md` hoặc cập nhật trong `rules/domain-*.md` `trigger: model_decision` + `skills/tdq-qc-report/references/qc.md` dưới trần `3,500 tokens`), và bổ sung từ khóa (`desktop`, `electron`, `canvas`, `uia`, `ax`, `window`, `e2e`) vào bảng `DOMAIN_TRIGGERS` của `skill_inventory.py` / `skill_cmd.rs` để `tdq skill --match` tự gợi ý đúng thời điểm (`0 B` tốn vào always-on prompt).
2. **Bổ sung Group C Passthrough nhẹ `tdq desktop` (tùy chọn bọc an toàn, không nhúng FFI):**
   - Trong `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, chỉ cần thêm 1 ánh xạ Group C (`"desktop" => Some("tdq_desktop.py")`) — giữ nguyên `Cargo.toml` 7 crates và `3.17–4.15 MB` binary size.
   - Script `tdq_desktop.py` (hoặc `--shell-guard` trong `pre_tool_use.rs`) đóng vai trò **cổng kiểm soát PII & quyền OS** trước khi gọi `agent-desktop`:
     - **Chặn mặc định (`fail-closed`)** các lệnh dễ làm rò PII/transcript: `session start --screenshots`, `jev-desktop` (gửi skeleton ra API ngoài `api.typesafe.ai`), và `clipboard read` khi chưa có cờ `--allow-pii` được duyệt.
     - Tự động lọc/chuyển hướng output JSON > `32 KB` (hoặc cây Electron khổng lồ) qua **`tdq ccr`** (`redact_ccr_secrets` + `mask_home_paths` trong `storage.rs:968`), đảm bảo **`0` PII chưa duyệt lọt vào transcript**.
     - Tự kiểm tra điều kiện tiên quyết theo OS trước khi chạy: macOS TCC Accessibility (`agent-desktop status`), Windows elevation/UIPI (`PERM_DENIED` thay vì im lặng), Linux Wayland warning / `--force-renderer-accessibility` cho Electron.
3. **Phối hợp trực tiếp với `chrome-devtools` & `tdq_vision_diff.py` (Bài học `Peekaboo` + `UFO2`):**
   - **Ranh giới cứng Browser vs OS:** Tuyệt đối dùng **`chrome-devtools` MCP** (hoặc `agent-browser`) cho mọi web UI / Archify HTML (`qc.md:32`) vì đọc được `console`, `network`, và không bị lag 2s debounce `AXEnhancedUserInterface` của Chromium trên macOS. Chỉ chuyển sang `agent-desktop` khi test **app desktop native**, **Electron shell ngoài DOM**, hoặc **hộp thoại OS** (Save/Open file dialog) mà browser MCP không chạm tới được.
   - **Xử lý `<canvas>` / WebGL / Custom UI theo mô hình `UFO2` + `Peekaboo`:** Khi `agent-desktop snapshot` trả về vùng `<canvas>` rỗng node (`no tree nodes = no refs`), **không** bật vòng lặp screenshot VLM mù toàn màn hình gây tốn `~198K` tokens & cướp chuột. Thay vào đó:
     1. Chụp ảnh **giới hạn đúng cửa sổ app** (`--window-id`) sau khi kiểm tra không chứa nội dung nhạy cảm ngoài app.
     2. Chạy **`tdq_vision_diff.py`** với `--ignore-boxes` che vùng động để xác minh hồi quy giao diện (giữ nguyên kỷ luật `<= 3` vòng trong `qc.md:32`).
     3. Chỉ khi bắt buộc phải click/drag *bên trong* `<canvas>` (nơi A11y mù 100%), mới kích hoạt fallback cục bộ: `Peekaboo` (nếu macOS 15+), `OmniParser v2` local bbox (nếu Windows có GPU), hoặc human-in-the-loop `--headed` coordinate action.
