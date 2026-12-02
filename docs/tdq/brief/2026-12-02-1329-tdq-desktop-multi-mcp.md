# BRIEF — Tích hợp `agent-desktop` vào `tdq setup` & Kiến trúc Định tuyến Đa MCP/Tools cho `TDQ-Workflow v2.2.0`

Ngày: 2026-12-02 · Slug: `2026-12-02-1329-tdq-desktop-multi-mcp` · Lane: `full` · Work kind: `investigate` · Nhánh: `research/tdq-desktop-multi-mcp` (`nhanh_goc`: `dev`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn

- *"vậy hãy tổng hợp, resreach và có thể simulate test để tìm phương án tối ưu để đưa agent desktop vào làm add on cảu tdq-workflow vầ có trong setup luôn để ko bị lỗi kẹt trong sandbox; ngoài ra resreach và phân tích để agent dùng tdq workflow sẽ có tư duy kết hợp nhiều mcp/ tools lại tận dụng những cái mạnh nhất của từng tool và tự động kết hợp để ra output chất lượng cao và hiệu suất nhanh nhất có thể. hãy resreach và tổng hợp để báo cáo lại tôi phương án tối ưu"*
- **Mục tiêu cốt lõi:** Điều tra nội bộ `TDQ-Workflow-Antigravity` + nghiên cứu SOTA 2025–2026 + chạy mô phỏng thực nghiệm không xâm lấn (`simulate test`) để chốt 2 bản thiết kế tối ưu:
  1. Đưa `agent-desktop` thành add-on chính thức tích hợp trong `tdq setup` mà không bị lỗi kẹt desktop sandbox (`WinSta0\exebox-*` vs `WinSta0\Default`) và không phá vỡ trần ngân sách `AGENTS.md` (`2,463 / 2,500 B`), `always-on` (`3,538 / 5,000 B`), `5` plugin skills.
  2. Hệ thống hóa "tư duy & cơ chế điều phối đa MCP/Tools tự động" (`Code LSP+Grep+Graphify` ↔ `Web CDP` ↔ `Native Desktop A11y` ↔ `Visual Diff/Vision` ↔ `Docs/Research`) để agent luôn tự ghép đúng chuỗi công cụ nhanh nhất và chất lượng cao nhất với chi phí ngữ cảnh tối thiểu.

## Hiểu & kiến thức

- **Kết quả khảo sát mã nguồn (`tdq-explorer` `#1` & `#2` + đọc trực tiếp):**
  - **Ngân sách & giới hạn nội dung (`tests/test_agy_v2_budget.py:47-108`):** `AGENTS.md = 2,463 B` (`<= 2,500 B`, chỉ còn `37 B`), tổng `always-on = 3,538 B` (`<= 5,000 B`), cố định đúng `5` plugin skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`), `hooks.json <= 5` entries trên `3` events (`SessionStart`, `PreToolUse`, `Stop`), không dùng Node wrapper cho hooks.
  - **Điểm nối add-on & setup (`scripts/tdq_setup.py:2901-3250`, `tdq_mcp_launcher.mjs:386-693`, `caveman_config.py:21`, `tdq_simulate_verify.py:11`):**
    - `tdq_setup.py` đã có mô hình `_apply_addons_agy` (RTK, Caveman, Archify, Tree-sitter) và `_apply_optional_companions_agy` (Chrome DevTools, Tavily — lỗi/thiếu chỉ `SKIPPED`, không chặn Core Gate).
    - `tdq_mcp_launcher.mjs:386` (`buildSpawnSpec`) hiện chỉ hỗ trợ `lsp | npx | caveman | caveman-npx`, gắn cứng `windowsHide: true` (`:650, :693`), và `hooks/rust/tdq-dispatch/src/cli/passthrough.rs:12` gắn `CREATE_NO_WINDOW`.
    - `agent-desktop 1.4.0` (`mcp --headed`) phơi `75` tool (`42.5 KB` / `~10.6K` est. tokens); `tdq_mcp_shrink.py` dự kiến chỉ giảm rất ít (`~1.7%` cần đo xác nhận) so với `100.9 KB -> 74.1 KB` (`-26.5%`) trên `108` tools hiện hữu của `tdq-workflow-agy_*`.
  - **Lệch bảo mật & đồng bộ song song (`pre_tool_use.rs:1200-1240, 2504-2710, 3265-3307`, `mcp_policy.py:57-140`, `skill_inventory.py`, `skill_cmd.rs`):**
    - Hai bộ phân loại tier MCP v1 (`mcp_policy.py` / `evaluate_mcp_policy_decision`) vs v2 (`handle_mcp_guard_v2` / `classify_mcp_v2_tier`) lệch nhau khi gặp tiền tố `desktop_*`: v1 xếp nhầm `desktop_click` thành `read`, trong khi v2 xếp cả `desktop_snapshot`/`desktop_list_windows` thành `Write` nếu server chưa trusted!
    - `state_cmd.rs:188` đang dặn thứ tự `LSP -> Graphify -> Grep` lệch với `AGENTS.md:21` (`LSP -> Grep -> Graphify`), còn `qc.md:32` chưa tích hợp tầng Desktop A11y trước Visual Diff.
  - **Bức tường Sandbox Windows & SOTA:** Trong phiên Antigravity, `run_command` bị cô lập trong `WinSta0\exebox-*` (`EnumWindows = 0`), còn stdio MCP server trong `~/.gemini/config/mcp_config.json` chạy trên `WinSta0\Default` (thấy và điều khiển được hộp thoại `Open` thật qua `ValuePattern.SetValue` + effect witness). SOTA Anthropic *Advanced Tool Use* (`Tool Search Tool`, `Programmatic Tool Calling`, `Examples`) giảm `~85%` token định nghĩa tool (`77K -> 8.7K`) và tăng độ chính xác chọn tool (`Opus 4: 49% -> 74%`, `Opus 4.5: 79.5% -> 88.1%`).

| Vùng file chạm (chỉ-đọc phân tích) | Phát hiện qua lớp nào | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_setup.py`, `tdq_setup_state.py`, `tdq_setup_probe.mjs`, `setup_status.py`, `tdq_simulate_verify.py` | `tdq-explorer` + `Grep` + `read_file` | Hạ tầng quét, cài optional companion, probe toolchain và kiểm định 6 lớp sau restart |
| `scripts/tdq_mcp_launcher.mjs`, `tdq_mcp_shrink.py`, `caveman_config.py`, `context_surface.py`, `plugins/tdq-workflow-agy/mcp_config.json` | `tdq-explorer` + `read_file` + đo `context_surface.py` | Bọc MCP launcher, Caveman shrink và đo thuế schema trước/sau |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `session_start.rs`, `cli/{skill_cmd,state_cmd,scanners,passthrough}.rs`, `scripts/mcp_policy.py`, `scripts/skill_inventory.py` | `tdq-explorer` + `read_file` | Chính sách tin cậy MCP, `DOMAIN_TRIGGERS`, passthrough CLI và gợi ý tìm kiếm |
| `plugins/tdq-workflow-agy/rules/{AGENTS,domain-mcp-first}.md`, `skills/{tdq-setup/SKILL,tdq-deep/references/analyze-research,tdq-qc-report/references/qc}.md`, `tests/test_agy_v2_budget.py` | `read_file` | Trần ngân sách `always-on`, luật routing đa công cụ và quy chuẩn test UI |

### Năng lực dùng được

| Skill | Nguồn | Phán quyết | Lý do / Vai trò |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` | `plugin:tdq-workflow-agy` | `NỀN` | Bộ kỹ năng lõi điều phối Deep Path `investigate` và chuẩn hóa cấu trúc `tdq setup` |
| `agy-customizations`, `mcp-app-development`, `chrome-devtools` | `builtin` / `plugin:chrome-devtools-plugin` | `DÙNG` | Đối chiếu cơ chế plugin/`mcp_config.json`/progressive disclosure và luồng phối hợp Browser CDP + Desktop |
| `migrate-agent-settings`, `google-antigravity-sdk`, `run-workflow`, `plugin` | `builtin` / `plugin` | `KHÔNG` | `khác lĩnh vực` |

### Phạm vi đã chốt

- **Mặt CHỌN:**
  1. Đánh giá & mô phỏng đối chiếu `4` phương án đưa `agent-desktop` vào `tdq setup` + `mcp-policy`: (1) Native MCP opt-in (`agent-desktop mcp`), (2) Facade/Gateway MCP nén `75 -> 4` tool chống bloat, (3) Hybrid CLI/MCP tự chọn theo `WinSta0` desktop, (4) Cấu hình Terminal Sandbox của host — giữ chặt bất biến `v2.2.0` (`AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `5` plugin skills).
  2. Thiết kế ma trận định tuyến `5` tầng (`Code LSP+Grep+Graphify` ↔ `Web CDP` ↔ `Desktop A11y` ↔ `Vision Diff` ↔ `Docs`), cơ chế chống tràn ngữ cảnh `10.6K` tok, phương án vá đồng bộ các điểm lệch nội bộ TDQ (`state_cmd.rs` vs `AGENTS.md`, `desktop_*` trong `mcp_policy`, `windowsHide` trong launcher), và quy chuẩn benchmark `3` chiều (Chất lượng × Tốc độ ms × Chi phí token).
  3. Chạy mô phỏng + benchmark thực nghiệm không phá máy (`docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/`): đo `75`-tool raw vs Caveman shrink vs Facade `4`-tool trên binary `agent-desktop 1.4.0` thật; đo nhận diện `WinSta0\exebox-*` vs `WinSta0\Default`; đo tác động `tdq_simulate_verify.py` / `tdq_setup.py --scan-json` và mô phỏng độ chính xác/token routing đa công cụ.
- **Mặt LOẠI:**
  - Không sửa mã nguồn sản phẩm của `TDQ-Workflow-Antigravity` (`plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`) khi chưa có request build riêng được duyệt.
  - Không thay đổi cấu hình host thật (`~/.gemini/config/mcp_config.json` hay `~/.tdq/mcp-policy.json`) trong quá trình chạy mô phỏng (toàn bộ mô phỏng chạy trong sandbox tạm `TDQ_KHONG_CHAM_MAY=1` / thư mục tạm cách ly).
  - Không đưa thông tin nhạy cảm/PII cá nhân (hội thoại, đường dẫn tài khoản thật `Users\admin`) vào tài liệu, evidence hay log mô phỏng.
- **Bối cảnh:** Dành cho bạn & team phát triển nội bộ sử dụng `TDQ-Workflow v2.2.0` đa hệ điều hành (`Windows` / `macOS` / `Linux`), mức kiểm định **`ultra`**.
- **Mức đầu tư suy ra:** `full` (`muc_qc = ultra`) vì nghiên cứu bao trùm đồng thời cả kiến trúc add-on `tdq setup`, chính sách bảo mật Rust/Python `mcp_policy`, thiết kế hệ định tuyến đa MCP toàn cục và kiểm chứng mô phỏng thực nghiệm đa lớp.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Cần đối chiếu SOTA 2025–2026 về Tool Search Tool, deferred MCP loading, multi-MCP orchestration và hành vi `agent-desktop 1.4.0` |
| Interview | CÓ | Đã phỏng vấn 4 câu (`A1`–`A4`) để chốt đủ 4 phương án addon, 4 mảng multi-MCP, phạm vi simulate test và `muc_qc=ultra` |
| QC độc lập (agent) | CÓ | Người dùng chọn `muc_qc = ultra` (`A4`): chạy đủ `QC-I1..I4`, `tdq-qc-tester` độc lập và phản biện Red-Team `tdq-reviewer` |

## Hỏi đáp

- **Vòng 1 (`2026-12-02T13:35:22+07:00` — `ask_question` 4 câu hỏi):**
  - *A1 (Hướng tích hợp `agent-desktop` vào add-on & `tdq setup`):* `(Recommended) Toàn diện 4 hướng addon vào tdq setup: (1) Native MCP opt-in, (2) Facade/Gateway MCP nén 75→4 tool chống bloat, (3) Hybrid CLI/MCP theo WinSta0 desktop, (4) Cấu hình Sandbox host — giữ chặt bất biến v2.2.0 (AGENTS <= 2,500B, 5 skills)`.
  - *A2 (Phạm vi "tư duy kết hợp nhiều MCP/Tools tự động" — chọn cả 4 mảng):* `(Recommended) Ma trận định tuyến 5 tầng (Code LSP+Grep+Graphify ↔ Web CDP ↔ Desktop A11y ↔ Vision Diff ↔ Docs) + cơ chế tự chọn/ghép chuỗi không cần nhắc tay`, `Cơ chế chống phình ngữ cảnh (Lazy/Facade MCP, Caveman shrink đo thực, progressive rules, không tràn 10.6K tok vào phiên không dùng GUI)`, `Chuẩn hóa điểm lệch nội bộ TDQ vừa soi thấy (state_cmd.rs vs AGENTS.md, phân loại desktop_* trong mcp_policy, windowsHide trong launcher)`, `Quy chuẩn Benchmark 3 chiều (Chất lượng đầu ra × Tốc độ ms × Chi phí token) trên các tổ hợp MCP thực tế (chỉ viết hồ sơ, chưa sửa code sản phẩm)`.
  - *A3 (Mức độ chạy `simulate test`):* `(Recommended) Chạy mô phỏng + benchmark thực nghiệm không phá máy (đo 75-tool raw vs Caveman vs Facade 4-tool, đo detect WinSta0\exebox vs Default, test tdq_simulate_verify, viết benchmark prototype trong docs/tdq/artifacts/), 0 sửa mã TDQ gốc`.
  - *A4 (`muc_qc`):* `ultra — Mức full + thêm kiểm định độc lập (tdq-qc-tester) và phản biện Red-Team (tdq-reviewer)`.
