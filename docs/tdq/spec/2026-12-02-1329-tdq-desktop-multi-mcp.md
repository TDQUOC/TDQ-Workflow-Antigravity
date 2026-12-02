# SPEC — Thiết kế Tích hợp `agent-desktop` Add-on (`tdq setup`) và Định tuyến Kết hợp Đa MCP/Tools

Ngày: 2026-12-02 · Bản: 1.0 · Brief: ../brief/2026-12-02-1329-tdq-desktop-multi-mcp.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây công cụ điều khiển máy tính bị kẹt khi chạy qua dòng lệnh, còn tác tử chưa có sơ đồ tự phối hợp nhiều công cụ cùng lúc. Yêu cầu này điều tra mã nguồn và chạy mô phỏng an toàn để chấm điểm bốn hướng cài đặt cùng mô hình định tuyến năm tầng. Nhờ đó hệ thống chốt được thiết kế gọn ngữ cảnh, vượt rào cách ly khi cần và phối hợp công cụ tối ưu.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi
- **Mục tiêu:** Điều tra mã nguồn kết hợp mô phỏng đo kiểm an toàn cho hai bài toán: đưa công cụ màn hình vào trình cài đặt chuẩn không kẹt cách ly, và thiết kế bộ định tuyến nhiều công cụ tự động.
- **Trong phạm vi:**
  - Chấm điểm và mô phỏng bốn phương án cài đặt thành phần phụ trợ màn hình gồm máy chủ ngữ cảnh tùy chọn, cổng gom bốn lệnh chống phình bộ nhớ, đường chạy lai theo môi trường hiển thị, và cấu hình vùng cách ly của trình điều phối.
  - Thiết kế ma trận định tuyến năm tầng kết nối đọc mã nguồn có cấu trúc, kiểm tra trình duyệt, giao diện ứng dụng bản địa, đối chiếu hình ảnh và tra cứu tài liệu tự động theo ngữ cảnh tác vụ.
  - Đề xuất phương án chuẩn hóa các điểm lệch nội bộ liên quan thứ tự tìm kiếm, phân loại quyền công cụ màn hình, cờ ẩn cửa sổ và bộ quy chuẩn chấm điểm ba chiều.
  - Chạy các kịch bản mô phỏng đo dung lượng lược đồ, khả năng nhận diện vùng cách ly và chuỗi kiểm chứng sáu lớp trong thư mục thử nghiệm riêng.
- **NGOÀI phạm vi:**
  - Không sửa bất kỳ tệp mã nguồn sản phẩm, script vận hành, luật hay bộ kiểm thử chính thức nào của hệ thống khi chưa có yêu cầu triển khai riêng được duyệt.
  - Không thay đổi cấu hình máy chủ ngữ cảnh thật hay chính sách tin cậy thật trên máy người dùng trong suốt quá trình chạy mô phỏng.
  - Không lưu nội dung trò chuyện riêng tư hoặc đường dẫn tài khoản cá nhân vào tài liệu, bằng chứng hay nhật ký đo kiểm.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Cần đối chiếu chuẩn SOTA 2025–2026 về Tool Search Tool, deferred MCP loading, định tuyến đa MCP và thay đổi mới của `agent-desktop 1.4.0` |
| Interview | CÓ | Đã chạy `ask_question` 4 câu (`A1`–`A4`) để chốt 4 hướng add-on, 4 mảng multi-MCP, phạm vi simulate test và `muc_qc=ultra` |
| QC độc lập (agent) | CÓ | Người dùng chọn `muc_qc = ultra` tại `A4`: bắt buộc chạy đủ `QC-I1..I4`, kiểm định viên `tdq-qc-tester` và phản biện Red-Team `tdq-reviewer` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | 4 shard điều tra + sổ bằng chứng hợp nhất | `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/{shard-1..4.md,shard-1..4.ev.jsonl,evidence.jsonl}` | `4/4` shard đủ cấu trúc, `0` trùng ID, `100%` gắn `confidence` hợp lệ |
| 2 | Bộ kịch bản & số liệu mô phỏng thực nghiệm không phá máy | `docs/tdq/artifacts/2026-12-02-1329-tdq-desktop-multi-mcp/sim/{bench_sim.py,sim-results.json}` | Chạy độc lập trong sandbox tạm, `TDQ_LOG=0` sạch stderr, `0` chạm file sản phẩm & host config |
| 3 | Hồ sơ nghiên cứu tổng hợp (`<= 500` dòng) | `docs/tdq/research/2026-12-02-1329-tdq-desktop-multi-mcp.md` | Truy vết 1-1 thẻ `[EV-*]` <-> `evidence.jsonl`, `doc_lint` `0` vi phạm |
| 4 | Biên bản QC mức `ultra` (kèm kiểm định độc lập & Red-Team) | `docs/tdq/qc/2026-12-02-1329-tdq-desktop-multi-mcp.md` | `QC-I1..I4`, `tdq-qc-tester` & `tdq-reviewer` đạt `PASS`, `0` lỗ hổng PII/đọc giả |
| 5 | Báo cáo 2 vùng + Archify Drill-Down HTML | `docs/tdq/reports/2026-12-02-1329-tdq-desktop-multi-mcp.{md,html,manifest.json}` | Đủ 4 mục báo cáo, `tdq archify verify` = `current`, `tdq_meta_gate.py` PASS |

## 2b. Ranh giới module

Miễn áp dụng ranh giới sửa code theo `Work kind: investigate` (tuyệt đối `0` sửa đổi ngoài `docs/tdq/`). Bảng dưới đây khóa ranh giới **chỉ-đọc & mô phỏng đối chiếu** trên các module nguồn của `TDQ-Workflow`:

| Module khảo sát | Vùng file đọc & mô phỏng | Phụ thuộc cốt lõi | Đầu ra §2 liên kết |
|---|---|---|---|
| Cài đặt & kiểm chứng | `scripts/{tdq_setup,tdq_setup_state,setup_status}.py`, `tdq_setup_probe.mjs` | `plugin_tiers.py`, `caveman_config.py` | 1, 2, 3 |
| Bọc & nén MCP | `scripts/{tdq_mcp_launcher.mjs,tdq_mcp_shrink.py,caveman_config.py,context_surface.py}`, `plugins/tdq-workflow-agy/mcp_config.json` | `Agent Desktop 1.4.0` schema | 1, 2, 3 |
| Bảo mật & điều phối hook | `hooks/rust/tdq-dispatch/src/{events/pre_tool_use,events/session_start,cli/skill_cmd,cli/state_cmd,cli/passthrough,cli/scanners}.rs`, `scripts/{mcp_policy,skill_inventory,skill_router}.py` | `scripts/defaults/mcp-policy.default.json` | 1, 2, 3 |
| Luật & ngân sách nội dung | `plugins/tdq-workflow-agy/rules/{AGENTS,domain-mcp-first}.md`, `skills/{tdq-setup/SKILL,tdq-deep/references/analyze-research,tdq-qc-report/references/qc}.md` | `doc_lint`, `i18n_check`, kiểm tra ngân sách v2.2.0 | 1, 3, 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    U["Tác vụ người dùng"] --> R["Bộ định tuyến năm tầng tự động"]
    R --> C["Tầng Mã nguồn"]
    R --> W["Tầng Trình duyệt"]
    R --> D["Tầng Màn hình bản địa"]
    R --> V["Tầng Đối chiếu ảnh"]
    R --> K["Tầng Tài liệu mạng"]
    D --> G["Cổng chọn kênh sạch tránh kẹt cách ly"]
    G --> B["Đo kiểm ba chiều chất lượng tốc độ chi phí"]
```

Miễn Archify BA HTML preview theo `Work kind: investigate`; bảng đối chiếu Hiện trạng và Thiết kế mục tiêu dưới đây là khung kiểm định cốt lõi:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mục tiêu (Sau) |
|---|---|---|
| Cài đặt phần mềm màn hình | Chưa có trong danh sách tiện ích phụ trợ; chạy qua dòng lệnh bị chặn bởi vùng cách ly | Phát hiện đúng môi trường hiển thị, tách thư mục quyền người dùng và gắn vào trình cài đặt chuẩn |
| Chi phí ngữ cảnh máy chủ | Bật trực tiếp bơm hơn bốn mươi kilobyte lược đồ cho bảy mươi lăm lệnh vào mọi phiên chat | Tách tùy chọn bật theo nhu cầu hoặc nén qua cổng gom bốn lệnh giúp giảm mạnh dung lượng nền |
| Định tuyến nhiều công cụ | Hướng dẫn phân mảnh giữa các tài liệu, thứ tự tìm mã chưa đồng nhất và thiếu nhánh màn hình | Bảng quyết định một cửa trên năm tầng công cụ kèm điều kiện chuyển tầng tự động theo tín hiệu |
| Phân loại an toàn công cụ | Bộ lọc nhầm lệnh ghi màn hình với lệnh đọc ở phiên bản cũ và ngược lại ở lớp kiểm mới | Thống nhất luật phân tầng đọc hay ghi hay phá hoại trên cả hai lớp kiểm tra của bộ công cụ |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra đa nhánh kết hợp **mô phỏng đo kiểm thực nghiệm** (`docs/tdq/artifacts/.../sim/`) nhằm định lượng chính xác 4 phương án add-on (`Native MCP opt-in` vs `Facade/Gateway MCP 75->4 tools` vs `Hybrid CLI/MCP theo WinSta0` vs `Host Sandbox toggle`) và thiết kế hệ định tuyến `5` tầng + bản vá đồng bộ Dual-Track Python/Rust (`tdq_setup`, `tdq_mcp_launcher.mjs`, `pre_tool_use.rs`, `mcp_policy.py`, `skill_inventory.py`, `state_cmd.rs`).
- **Đã loại:** Đề xuất cải tiến dựa trên phỏng đoán lý thuyết mà không đo thực tế schema `agent-desktop 1.4.0` qua `tdq_mcp_shrink.py` hoặc không kiểm tra tương thích với ràng buộc ngân sách `AGY-Native v2.2.0` — vì rất dễ đề xuất thêm skill thứ 6 hay sửa trực tiếp `AGENTS.md` (chỉ còn `37 B` đệm) gây phá vỡ trần `always-on`.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` | `plugin:tdq-workflow-agy` | NỀN | Bộ kỹ năng điều phối Deep Path `investigate` và chuẩn mực `tdq setup` |
| `agy-customizations` | `builtin` | DÙNG | Thiết kế plugin/rule `model_decision` và `mcp_config.json` đúng chuẩn ưu tiên của Antigravity (sản phẩm §2 đầu ra 1, 3) |
| `mcp-app-development` | `builtin` | DÙNG | Phân tích thiết kế Facade/Gateway MCP nén `75 -> 4` tool & kiến trúc stdio MCP (sản phẩm §2 đầu ra 1, 2, 3) |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Thiết kế đường ranh giới & handoff `Web CDP` -> `Native OS` -> `tdq_vision_diff.py` trong ma trận 5 tầng (sản phẩm §2 đầu ra 1, 3) |
| `migrate-agent-settings`, `google-antigravity-sdk`, `run-workflow`, `plugin` | `builtin` / `plugin` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

1. **Bước 1 — Phân tích 4 kiến trúc Add-on & `tdq setup` (Shard 1):** Đối chiếu chi tiết mã nguồn `tdq_setup.py`, `tdq_setup_probe.mjs`, `tdq_setup_state.py`, `setup_status.py`, `tdq_simulate_verify.py`, `tdq_mcp_launcher.mjs`, `pre_tool_use.rs` và bộ quy chuẩn ngân sách `v2.2.0` để chấm điểm có trọng số `4` phương án, giải quyết triệt để: `WinSta0\exebox-*` vs `WinSta0\Default`, `AGENT_DESKTOP_HOME` ACL, `windowsHide` / `CREATE_NO_WINDOW`, `fnm` vs `AppData\Roaming\npm` shim drift, và 2 lỗi ngược nhau trong phân loại `desktop_*` ở `pre_tool_use.rs` v1/v2.
2. **Bước 2 — Chạy bộ Mô phỏng Thực nghiệm Không Xâm lấn (`sim/bench_sim.py` — Shard 2):**
   - *Sim-A (Schema Bloat Benchmark):* Lấy full schema `agent-desktop 1.4.0 mcp --headed` (`75` tools) đo: (1) Raw bytes/tokens, (2) Sau `tdq_mcp_shrink.shrink_tool_schema` (Caveman thực tế), (3) Mô phỏng **Facade/Gateway 4-tool MCP** (`desktop_observe`, `desktop_act`, `desktop_window`, `desktop_system`), (4) `agent-desktop` CLI + on-demand skill (`0` schema MCP).
   - *Sim-B (Desktop & Launcher Environment Probe):* Đo probe phát hiện `GetProcessWindowStation` + `GetThreadDesktop` (`WinSta0\exebox-*` vs `Default`) trên Windows bằng Python `ctypes`, benchmark thời gian chạy `tdq_mcp_launcher.mjs` / `tdq_mcp_shrink.py` pipe, và kiểm tra `pre_tool_use.rs` / `mcp_policy.py` trên toàn bộ `75` tên tool `desktop_*` thật.
   - *Sim-C (Setup Dry-Run & Skill Router Probe):* Chạy an toàn với `TDQ_KHONG_CHAM_MAY=1` trên `tdq_setup.py --scan-json` & kiểm tra điểm khớp `skill_inventory` / `skill_router` BM25 trên tập câu truy vấn hỗn hợp (Code, Web, Desktop GUI, Hybrid Upload, Research).
   - *Sim-D (3D Multi-MCP Sequence Simulation):* Mô phỏng tính chi phí `ms × token × error-rate` trên 4 kịch bản thực tế (Sửa bug multi-module, Debug UI Web + Console, Hybrid Web Upload + OS Dialog như Zalo test, Điều tra kiến trúc mới) khi dùng công cụ đơn lẻ vs phối hợp đa MCP theo ma trận 5 tầng.
3. **Bước 3 — Thiết kế Hệ Định tuyến Đa MCP/Tools 5 Tầng (Shard 3):** Chuẩn hóa SOTA 2025–2026 (`Tool Search Tool`, `Programmatic Tool Calling`, `BM25` + `Hook Routing Hints`) vào thực tế `TDQ-Workflow`: giải quyết triệt để mâu thuẫn `state_cmd.rs:188` vs `AGENTS.md:21`, cơ chế bơm gợi ý `0 B` nền qua `SessionStart` / `PreToolUse` / `domain-mcp-first.md`, và hợp đồng chuyển tiếp (`handoff contract`) giữa `LSP`, `chrome-devtools`, `agent-desktop`, `tdq_vision_diff.py` và `tavily-primary`.
4. **Bước 4 — Bản thiết kế Triển khai Sẵn sàng & Danh sách Vá Đồng bộ (Shard 4):** Lập bảng chi tiết từng file cần chạm (kể cả `sync_plugin_scripts.py` & biên dịch lại `tdq-dispatch`), tiêu chuẩn `smoke` T1–T6 trong `tdq_simulate_verify.py`, và kế hoạch đề xuất nếu người dùng duyệt mở request `build` sau báo cáo này.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Hãy hình dung AI giống một bác sĩ phẫu thuật cần nhiều dụng cụ chuyên khoa. Thay vì bày sẵn cả trăm món lên bàn làm chật kín tầm nhìn ngay từ đầu khiến chọn nhầm, hệ thống giữ bàn mổ thật gọn và chỉ đưa đúng món sắc bén nhất theo từng chặng xử lý.
- **Thuật ngữ:**
  - `Ngân sách luôn nạp`: phần hướng dẫn cố định xuất hiện ở mọi cuộc trò chuyện, cần giữ thật nhỏ để chừa chỗ cho ngữ cảnh công việc.
  - `Cổng gom lệnh`: một công cụ đại diện gọn gàng đứng trước máy chủ nhiều lệnh, giúp giảm đáng kể số lượng mô tả phải đưa vào trí nhớ mô hình.
  - `Vùng cách ly màn hình`: cơ chế tách riêng nơi chạy lệnh tự động khỏi màn hình làm việc chính của người dùng để bảo vệ an toàn hệ thống.

## 4. Yêu cầu bắt buộc

- Toàn bộ quá trình chạy nghiên cứu & `sim/bench_sim.py` phải hỗ trợ `TDQ_LOG=0`, chạy thuần thư viện chuẩn Python/Node trong thư mục tạm cô lập, tuyệt đối `0` ghi đè `~/.gemini/config/mcp_config.json`, `~/.tdq/`, hay các thư mục sản phẩm `TDQ-Workflow-Antigravity`.
- Mọi khẳng định kỹ thuật và số liệu phải nối trực tiếp tới `path:line`, lệnh chạy thực tế, hoặc URL trích xuất từ `tavily_search`/`tavily_extract`/`search_web`, gán đủ 4 nhãn `confidence` (`Verified`, `Single-source`, `Inferred`, `Unverified`), tuân thủ kỷ luật phản biện ngược (`QC-I3`) và `0` rò PII (`users\admin` / `users/admin`).
- Không sử dụng `playwright` làm đối thủ chính sai phạm vi hoặc gán nhầm tính năng `--since` chưa xác nhận trên binary `agent-desktop 1.4.0` thật.

## 5. Ràng buộc & rủi ro

Các ràng buộc kiến trúc bắt buộc từ `docs/kien-truc.md`:
- `2026-11-29 AGY-Native v2.0.0`: giữ nguyên `AGENTS.md <= 2,500 B` (hiện `2,463 B`), tổng `always-on <= 5,000 B` (hiện `3,538 B`), cố định `5` plugin skills theo bộ quy chuẩn ngân sách nội dung, `hooks.json <= 5` entries trên `3` events không qua Node hook wrapper — mọi phương án đề xuất phải tuân thủ hoặc nêu rõ tradeoffs nếu chạm giới hạn này.
- `hooks/` được gọi `scripts/`; `scripts/` không import `hooks/`; chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`.
- Mô hình 2 nhánh `dev` / `main`: mọi thay đổi của request nghiên cứu giữ gọn trong `docs/` trên nhánh `research/*` xuất phát từ `dev`, `0 .pyc` / `0 __pycache__` trong `plugins/tdq-workflow-agy/`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Chạm ngoài phạm vi làm bẩn config thật hoặc repo | Vi phạm ranh giới `investigate` hoặc hỏng phiên IDE | Mọi mô phỏng dùng thư mục tạm + `TDQ_KHONG_CHAM_MAY=1` + kiểm tra `git status` sản phẩm sạch 100% ở `Q5` |
| Dual-track Python/Rust thiết kế thiếu một nửa | Đề xuất build sau này bị lệch giữa Rust binary và Python script | Lập bảng đối chiếu `sync_plugin_scripts.py` + `pre_tool_use.rs` vs `mcp_policy.py` + `skill_cmd.rs` vs `skill_inventory.py` |
| Mô phỏng thiên vị số liệu đẹp cho phương án ưa thích | Chọn nhầm kiến trúc sai thực tế | Ghi rõ điều kiện biên (vd. Antigravity vốn lazy-load MCP nhưng vẫn liệt kê tên 75 tools trong `<mcp_servers>`, Caveman `-1.7%` đo trên schema thật) và phản biện Red-Team `tdq-reviewer` |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Đủ `4/4` shard + `evidence.jsonl` chuẩn `QC-I1..I4` | Tối thiểu `48` bản ghi truy vết, `0` trùng ID, đủ `4` mức `confidence` trung thực | Hiện có `0` shard (chỉ có 2 digest explorer) | Bổ sung đủ chứng cứ từ nguồn/thực nghiệm trước khi hợp nhất |
| Q2 | Kịch bản mô phỏng `sim/` chạy tươi độc lập | Chạy `sim/bench_sim.py` (`TDQ_LOG=0`) tạo `sim-results.json` có đủ số đo `Sim-A..D`, exit `0`, `0` đụng host config | Schema `agent-desktop 1.4.0` raw `tools/list = 42,609 B` (đo bước trước) | Chạy fallback từ file schema đã cache ở bước trước nếu binary không phản hồi và đánh dấu `Single-source` |
| Q3 | Bao phủ đủ 4 phương án add-on + ma trận 5 tầng + bản vá TDQ | Có bảng chấm điểm trọng số 4 phương án `tdq setup`, ma trận 5 tầng multi-MCP, và đối chiếu đủ 3 điểm lệch TDQ (`state_cmd.rs`, `pre_tool_use.rs`, `tdq_mcp_launcher.mjs`) | Đã định vị đủ `3` điểm lệch trong `analyze` | Mở rộng shard tương ứng và kiểm chéo `QC-I2` |
| Q4 | Toàn vẹn chỉ-đọc & sạch PII (`QC-I3`, `Q5`) | `0` thay đổi ở `plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`; `0` rò PII (`users\admin`/`users/admin`); `0 .pyc` | Working tree hiện tại chỉ có `?? .agents/` | Khôi phục ngay nếu lỡ sửa ngoài `docs/tdq/` |
| Q5 | Kiểm định mức **`ultra`** | Cả `tdq-qc-tester` (độc lập) lẫn `tdq-reviewer` (Red-Team) trả `VERDICT: PASS`; giải quyết hết lỗi nghiêm trọng (`<= 3` vòng) | Chuẩn bị kích hoạt ở cuối phase QC | Sửa bằng chứng/lập luận theo checklist `QCn.x` rồi tái kiểm |
| Q6 | Đóng gói `research`, `qc`, `reports/*.{md,html,manifest.json}` | `doc_lint` (Rust & `TDQ_RUST_CLI=0`) `0` vi phạm; `tdq archify verify` = `current`; `tdq_meta_gate.py` PASS | Hiện chỉ mới có `brief/*.md` (0 vi phạm lint) | Sửa đúng section vi phạm trước khi render lại Archify HTML |

DoD: Hoàn tất đủ `4/4` shard, bộ mô phỏng `sim/` chạy tươi exit `0`, hồ sơ `research` + `qc` (`ultra`: `tdq-qc-tester` + `tdq-reviewer` PASS) + báo cáo `2` vùng & Archify Drill-Down HTML đạt `status=current`, `doc_lint` `0` lỗi và `tdq_meta_gate.py` PASS với `0` thay đổi mã sản phẩm.

## 7. Câu hỏi còn mở

(Không có — toàn bộ câu hỏi thay đổi kết quả đã được chốt tại `docs/tdq/brief/2026-12-02-1329-tdq-desktop-multi-mcp.md` mục `## Hỏi đáp`.)
