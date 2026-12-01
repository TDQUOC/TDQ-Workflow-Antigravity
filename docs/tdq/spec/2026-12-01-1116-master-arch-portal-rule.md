# SPEC — Hoàn thiện Bản đồ Kiến trúc Tổng thể, Full Pipeline TDQ & Luật Khóa Độ phủ

Ngày: 2026-12-01 · Bản: 1.1 · Brief: ../brief/2026-12-01-1116-master-arch-portal-rule.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Bản đồ Kiến trúc Tổng thể hiện thiếu cả luồng vận hành đầy đủ từ đầu đến cuối của TDQ Workflow lẫn bốn trên sáu mảng kỹ thuật cốt lõi. Vì vậy cụm Rust hợp nhất, vòng đời ba làn và hệ thống cài đặt đều vắng mặt. Đặc tả này đặt luồng tổng thể đầy đủ làm màn hình chính nối xuống sáu phân hệ chuyên sâu. Đồng thời cổng kiểm tự động và luật quy trình mới sẽ chặn đóng lượt nếu thiếu đường đi chính hoặc bỏ sót thành phần mới.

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
- Mục tiêu: Biến trang Kiến trúc Tổng thể thành bản đồ chủ thực thụ, mở đầu bằng luồng vận hành đầy đủ từ đầu đến cuối của quy trình TDQ và nối liền tới toàn bộ sáu mảng kỹ thuật bên dưới kèm cổng kiểm tự động chống thiếu sót về sau.
- Trong phạm vi: Dựng luồng tổng thể từ lúc nhận yêu cầu đến khi hoàn tất và quay về trạng thái nghỉ, mở rộng thêm sáu luồng phân hệ với đầy đủ ngữ cảnh cho mọi tệp lõi, tối ưu trang tải lười gọn nhẹ, dựng cổng kiểm hai lớp và khóa luật vào quy trình TDQ.
- NGOÀI phạm vi: Không tự nâng số phiên bản gói, không tự đẩy mã lên máy chủ từ xa và không biến các tệp kiểm thử nội bộ hay hồ sơ từng phiên thành nút kiến trúc sản phẩm.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ vòng đời quy trình, sổ đăng ký Archify và luật TDQ đều nằm nội bộ trong kho mã |
| Interview | BỎ | Người dùng đã yêu cầu rõ bổ sung Full Pipeline tổng thể, mở rộng toàn bộ bản đồ và đặt luật khóa |
| QC độc lập (agent) | CÓ | Thay đổi cấu trúc 7 luồng tổng thể, cổng kiểm 2 lớp Python/Rust, giao diện HTML và bộ quy tắc TDQ |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Full Master Pipeline + 6 luồng phân hệ (`7` `root_flows`) | `docs/tdq/models/registry/nodes/*.json` & `docs/tdq/models/master.model.json` | Tab 1 là `flow_master_pipeline` nối tới đủ 6 phân hệ, `>= 42` nodes, `validate_node_richness strict=True` `0` lỗi |
| 2 | Cổng Master Coverage Gate 2 lớp (Python & Rust parity) | `scripts/archify_model.py`, `scripts/archify_registry.py`, `scripts/tdq_archify.py`, `hooks/rust/tdq-dispatch/src/cli/archify_status.rs` | Phần A (xương sống End-to-End nối đủ phân hệ) + Phần B (`100%` tệp lõi không sót); thiếu bất kỳ lớp nào trả `stale` |
| 3 | Tối ưu giữ vỏ Lazy Portal `< 300 KB` cho 7 luồng | `scripts/archify_portal.py` | `docs/architecture/index.html < 260 KB` (`< 300,000 B`), đủ 7 tab gốc bấm đi sâu mượt, `0` lỗi 404/console |
| 4 | Khóa luật chống sót vào Rules, Skills & Templates | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/references/qc.md` | Ép kiểm cả xương sống Pipeline tổng thể lẫn độ phủ file lõi, `token_budget.py --kiem` `exit 0`, `AGENTS.md <= 2,500 B`, `0` drift |
| 5 | Kiểm thử Red→Green, build Rust 3 OS & xác minh UI 7 luồng | Cụm kiểm thử độ phủ & xương sống mới + `bin/` + `docs/architecture/index.html` | Full `pytest` `0` fail, `cargo test --locked` `100%` pass trên 3 OS, Chrome MCP `0` lỗi, `0 .pyc` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| M1 Master Pipeline + 6 Pillars | `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/**` | M2, M3 | 1 |
| M2 Lazy Shell Hydration | `scripts/archify_portal.py` | M1 | 3 |
| M3 Two-Part Master Coverage Gate | `scripts/archify_model.py`, `scripts/archify_registry.py`, `scripts/tdq_archify.py`, `hooks/rust/tdq-dispatch/src/cli/archify_status.rs` | M1 | 2 |
| M4 TDQ Workflow Rule Lock | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/**`, `scripts/defaults/token-budget.json` | M3 | 4 |
| M5 Coverage & UI Verify | Nhóm test độ phủ hai lớp và xác minh trình duyệt | M1–M4 | 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    U[Nhận yêu cầu & Phân 3 làn] --> A[Khảo sát mã & Soạn Đặc tả]
    A --> P[Lập Kế hoạch & Chia đợt]
    P --> I[Thi công bằng Rust CLI · Hook · Đa tác nhân]
    I --> Q{Kiểm định QC & Độ phủ Bản đồ}
    Q -->|Chưa đạt hoặc sót thành phần| F[Sửa lỗi tối đa 3 vòng & Bổ sung bản đồ]
    F --> Q
    Q -->|Đạt 100%| R[Báo cáo 4 phần · HTML · URL Tailscale]
    R --> G[Duyệt Commit & Đóng về Nghỉ]
    A -.->|Bấm đi sâu phân hệ| S1[Tổng quan 5 tầng & Tìm kiếm 3 tầng]
    I -.->|Bấm đi sâu phân hệ| S2[Cụm Rust hợp nhất & Cổng chặn Hook]
    Q -.->|Bấm đi sâu phân hệ| S3[Cài đặt · MCP · Máy chủ xem Web · Kiểm định]
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Trụ cột mở đầu trang chủ | Không có luồng tổng thể quy trình TDQ, chỉ có hai tab kỹ thuật rời về chốt chặn và tìm kiếm | Mở ngay vào Luồng Tổng thể Quy trình TDQ từ đầu đến cuối nối thẳng xuống đủ sáu phân hệ con |
| Độ phủ mảng kỹ thuật & tệp lõi | Bỏ trống cụm Rust hợp nhất, vòng đời quy trình, đa tác nhân, máy chủ tài liệu và bộ cài đặt | Phủ toàn bộ bảy nhóm thành phần và trăm phần trăm vùng tệp lõi trên kho mã |
| Cơ chế chống thiếu lặp lại | Cổng kiểm chỉ băm các nút có sẵn, không biết nếu bản đồ thiếu luồng chính hay module mới | Cổng hai lớp kiểm tra đồng thời xương sống tổng thể và tệp chưa khai báo, khóa chặt trong quy trình |

## 3. Cách tiếp cận & lý do
- Chọn: Thiết kế `flow_master_pipeline` làm `root_flows[0]` mặc định của Master Portal (gồm 3 làn swimlane `main` / `branch` / `error`: 7 chặng Deep Path chính, nhánh rẽ Fast/Express/Investigate và vòng lặp Pause/Resume + QC tự chữa lành `<= 3` vòng/`lech`), mỗi chặng nối `target_node_id` tới đúng phân hệ trong `6` luồng còn lại; đồng thời mở rộng `coverage_contract` trong `master.model.json` thành **2 lớp** (Lớp A Spine Completeness + Lớp B File Coverage) chạy chung ở Python và Rust `archify_status.rs` — Vì: giải quyết tận gốc cả 2 thiếu sót (thiếu luồng vận hành tổng thể ở tầng cao lẫn thiếu module/file ở tầng sâu) ngay trong lệnh `sync-master` / `tdq archify status` / `tdq finish` ở mức `10–40 ms` mà không cần thêm script rời.
- Đã loại: Chỉ vẽ sơ đồ tĩnh không nối tới 6 phân hệ con, hoặc chỉ kiểm tra độ phủ file mà không kiểm tra `master_pipeline_flow` — Vì: một Master Map rời rạc không dẫn từ vòng đời tổng thể xuống từng phân hệ vẫn rời rạc, còn nếu không có Lớp A kiểm xương sống thì trong tương lai vẫn có thể xóa nhầm luồng tổng thể hoặc thêm phân hệ mồ côi mà Lớp B không phát hiện.

## 3b. Năng lực & công cụ
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin:tdq-workflow-agy | DÙNG | Điều phối quy trình Deep Path và khóa luật độ phủ + xương sống vào rules/templates ở M4 |
| `agy-customizations` | built-in | DÙNG | Kiểm chuẩn cấu trúc `rules/`, `skills/`, ngân sách token trước khi sửa M4 |
| `chrome-devtools` | plugin:chrome-devtools-plugin | DÙNG | Duyệt thật đủ `7` tab (bắt đầu tại tab Full Pipeline Tổng thể) & ngăn kéo User/Dev với `0` lỗi |
| `tdq-setup`, `run-workflow`, `plugin`, `antigravity-guide`, `migrate-workflows` | built-in / plugin | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Từng bước (Step-by-step):**
  1. **Kiến trúc 7 Root Flows liên thông (`M1`):**
     - `root_flows[0] = flow_master_pipeline`: Full End-to-End TDQ Workflow Pipeline (User Prompt → Route 3 Làn (`Fast`/`Express`/`Deep`/`Investigate`) → `Analyze` (`LSP + Skill Match`) → `Spec` (`BA Drill-Down + Plain Approve`) → `Plan` (`Wave Bench + Plain Approve`) → `Implement` (`Red→Green + Rust CLI + PreToolUse Gates + tdq team + tdq finish`) → `QC` (`lite/full/ultra + Red-Team + Self-Heal <= 3 + lech + Master Coverage Gate`) → `Report` (`4-Section + Archify HTML + Tailscale URL + Commit/Merge Gate`) → `sync-master` → `idle`, cộng đường biên `pause`/`resume`). Các bước chính trỏ `target_node_id` thẳng vào 6 phân hệ:
       1. `flow_system_overview` — Toàn cảnh 5 tầng kiến trúc (Host/Adapter → Rules/Skills/Agents → Rust Dispatch → Python Fallback → Storage/Portal).
       2. `flow_pipeline_lifecycle` — Máy trạng thái 3 làn, kiểm chuẩn `R1–R18`, `token_budget`, `skill_inventory` & điều phối đa tác nhân (`tdq team`, `worktree_registry`).
       3. `flow_rust_cli` — Cửa trước Rust CLI hợp nhất (`tdq`, Wave 1–3, `tdq finish` nội bộ, Group C passthrough, `TDQ_RUST_CLI=0`, shim 1-spawn, 3 OS).
       4. `flow_hooks_gates` — Cổng chặn Lifecycle Hooks & Verify-by-Effect (cập nhật khớp Rust `pre_tool_use.rs`, `stop_streak.rs`, `command_parser.rs` & fallback).
       5. `flow_search_archify` — Tam giác tìm kiếm 3 tầng (`LSP/Grep/Graphify`) & động cơ Archify 4 tầng (`Richness Gate`, `Master Coverage Gate`, `HashCache`).
       6. `flow_setup_mcp_verify` — Cài đặt (`install.py`), Chính sách MCP cấp user + Caveman launcher, Máy chủ tài liệu Tailscale/LAN (`tdq_doc_server`) & Kiểm định (`agy validate`, `tdq_simulate_verify`).
  2. **Master Coverage Gate 2 lớp (`O(F + N + E)`, `M3`):**
     - **Lớp A (Spine & Reachability Check):** Đọc `coverage_contract.master_pipeline_flow` và `coverage_contract.subsystem_flows` trong `master.model.json`. Kiểm tra: (i) `master_pipeline_flow` tồn tại ở `root_flows[0]`, `depth == 1`, có `sub_flow.steps` không rỗng; (ii) duyệt đồ thị (`BFS/DFS` qua `sub_flow.steps[].target_node_id` và `reused_by`, độ sâu tới đa `max_depth`) bảo đảm mọi phân hệ trong `subsystem_flows` đều có thể chạm tới từ `master_pipeline_flow` (cấm phân hệ mồ côi!).
     - **Lớp B (Core File Coverage Check):** Quét tập file khớp `required_globs`, loại tập `excluded` (bắt buộc có `reason`), lấy hợp `span_binding.path` + `sources[].path` trên toàn bộ `registry/nodes/*.json`; mọi file dư trong `required - covered - excluded` bị báo `"Coverage gap: <path> not mapped in master registry"`.
     - Bất kỳ vi phạm Lớp A hoặc Lớp B đều khiến `sync_master()` ghi rõ lý do và fail đóng (khi enforce) và khiến `check_master_status()` ở cả Python lẫn Rust `archify_status.rs` trả `"status": "stale"`.
  3. **Bảo toàn Lazy Shell `< 300 KB` (`M2`):** `_select_eager_slices` ưu tiên nạp `flow_master_pipeline` (`root_flows[0]`) cùng bảng tổng quan và `depth=1` root flows trước, còn các lát sâu `depth >= 2` của `>= 42` nút đọc mượt từ `registry-bundle.js`.
- **Độ phức tạp:** Time `O(F + N + E)` với `F ~ 125` tệp, `N ~ 45` nút; Space `O(F + N)`.
- **Ca góc hiểm:**
  - Nếu một bước trong `flow_master_pipeline` dùng `cycle_back_to` (như vòng lặp QC tự chữa lành hoặc quay về `idle`), BFS kiểm tiếp cận (reachability) vẫn phải tránh lặp vô hạn bằng tập `visited`.
  - Chuẩn hóa `/` vs `\` giữa Windows và Linux/macOS trước khi so khớp glob & `master_pipeline_flow`.
  - Project test tối giản không khai báo `coverage_contract` trong `master.model.json` vẫn giữ tương thích ngược `100%` để không làm gãy các bài kiểm thử fixture cũ.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Bản đồ tổng thể giống sơ đồ tàu điện thành phố: cần có tuyến đường sắt xương sống chạy xuyên mọi quận trước, rồi từ từng ga mới bấm vào xem tuyến buýt chi tiết; cổng hai lớp vừa soi độ liền mạch xương sống vừa điểm danh đủ từng con đường mới.
- **Thuật ngữ:**
  - **Xương sống tổng thể**: Luồng vận hành đầu-cuối mặc định ở màn hình đầu tiên, nối mọi giai đoạn làm việc tới từng phân hệ kỹ thuật.
  - **Phân hệ mồ côi**: Một nhóm tính năng đã tồn tại trong sổ đăng ký nhưng không có đường bấm đi từ xương sống tổng thể.
  - **Cổng độ phủ hai lớp**: Bộ kiểm tự động kiểm cả đường nối tổng thể lẫn danh sách từng tệp mã nguồn cốt lõi.

## 4. Yêu cầu bắt buộc
- Nhật ký thực thi của Python và Rust giữ định dạng ISO-8601 ra `stderr`, im lặng `0` byte khi tắt nhật ký, và không lẫn vào đầu ra JSON chuẩn.
- Không để placeholder hay TODO; mọi script sửa ở `scripts/` phải đồng bộ `0` sai lệch với bản trong gói plugin và khóa ngân sách `token-budget.json`.
- Mọi logic mới đều viết kiểm thử đỏ trước khi cài đặt xanh, không sinh tệp rác bytecode và giữ mọi hàm mới `<= 50` dòng.

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ (trích theo `docs/kien-truc.md` và `AGENTS.md`):
- `hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — chạm ở `hooks/rust/tdq-dispatch/src/cli/archify_status.rs` và `scripts/archify_registry.py`.
- `skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill — chạm ở `plugins/tdq-workflow-agy/skills/**` khi khóa luật ở M4.
- Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI — chạm ở `scripts/tdq_archify.py` và `archify_status.rs`.
- Ngôn ngữ chia 3 tầng; `scripts/i18n_check.py` gác tầng 1–2 — comment/log/error code mới viết tiếng Anh, nội dung hiển thị nút theo `doc_lang=vi`.
- Hàng rào `AGENTS.md`: giữ `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, không nâng version khỏi `2.1.0`, biên dịch đồng bộ 3 OS nếu `archify_status.rs` thay đổi.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Tăng lên `7` luồng gốc (`>= 42` nút) làm vỏ `index.html` vượt ngưỡng `300,000 B` | Lỗi tràn ngân sách lazy portal ở `build_portal_shell` | Chỉ nhúng eager `flow_master_pipeline` + lát tầng 1, đẩy lát `depth >= 2` vào `registry-bundle.js`, giữ `< 260 KB` |
| Chuỗi `flow_master_pipeline` chứa nhiều bước và vòng lặp QC → sinh cycle sai ở DFS | `archify_registry` báo cycle error hoặc lặp vô hạn | Dùng `cycle_back_to` hợp chuẩn như `gate_stop_verify` và dùng tập `visited` khi kiểm reachability ở M3 |
| Lệch parity giữa Python `tdq_archify.py status` và Rust `tdq archify status` | Hai lệnh trả kết quả `current`/`stale` khác nhau | Cài cùng thuật toán kiểm Lớp A + Lớp B trong cả Python lẫn Rust `archify_status.rs`, kèm suite test parity và build 3 OS |

## 6. QC & Definition of Done
| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Full Pipeline Tổng thể + 6 phân hệ (`7` `root_flows`) | `docs/tdq/models/registry/index.json` đặt `flow_master_pipeline` làm `root_flows[0]` (đủ hành trình 3 làn → Analyze → Spec → Plan → Implement/Rust/Hooks → QC/Tự chữa lành → Report/Commit/Idle), nối tới đủ `6` luồng phân hệ, `>= 42` nodes, `0` lỗi `validate_node_richness strict=True` | `2` `root_flows`, `20` nodes, thiếu hẳn Full Pipeline tổng thể | Gọn bớt nút lá bậc 5–6 để bảo đảm luồng xương sống và đủ 6 phân hệ ở tầng 1–4 |
| Q2 | Độ phủ `100%` tệp kiến trúc lõi theo `coverage_contract` | `100%` trong `123` tệp lõi (`rust_cli`, `rust_events`, `rust_core`, `scripts_py`, `rules`, `skills`, `agents`) được map trong `registry/nodes/*.json` hoặc liệt kê `excluded` có `reason`; `coverage_gaps = []` | `9 / 123` tệp (`7.3%`), thiếu `15/15` Rust CLI | Kiểm kê hợp lệ các script nội bộ phụ trợ vào `excluded` có lý do rõ để không bỏ sót module lõi |
| Q3 | Dung lượng vỏ Portal & độ trễ `tdq archify status` | `docs/architecture/index.html < 260,000 B` (trần cứng `300,000 B`); `tdq.exe archify status --json` giữ trung vị `<= 45 ms` trên Windows | `194,933 B` (20 nodes); `34.49 ms` | Tắt eager cho mọi lát `depth >= 2`; giữ bộ quét coverage nhẹ `O(F)` trong Rust |
| Q4 | Đồng nhất Python & Rust `Master Coverage Gate` 2 lớp | Lớp A bắt được thiếu `master_pipeline_flow` hoặc phân hệ mồ côi -> `stale`; Lớp B bắt được file lõi mới chưa map -> `stale`; map đủ -> `current`; Python & Rust khớp 100%, `0` drift | `0` kiểm tra Lớp A, `0` kiểm tra Lớp B (`sync-master` báo `current` giả dù sót `114/123` tệp) | Rút gọn `coverage_contract` về lược đồ JSON phẳng dễ đọc 1:1 giữa Python và Rust |
| Q5 | Khóa luật TDQ Workflow & ngân sách kích thước | Khóa yêu cầu Master Full Pipeline + 0 `coverage_gaps` vào `domain-deep-workflow.md`, `plan-template.md`, `qc.md`, `tdq-deep/SKILL.md`; `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `token_budget.py --kiem` `0` findings | `AGENTS.md = 2,437 B`, chưa có luật khóa kiểm độ phủ | Giữ nguyên hoặc thêm tối đa 1 câu ngắn vào `AGENTS.md`, đặt toàn bộ quy định ở `domain-deep-workflow.md` |
| Q6 | Trải nghiệm UI thực tế 7 tab & chất lượng mã | Chrome DevTools MCP mở `http://<tailscale_or_lan>:18470/docs/architecture/index.html` thấy tab mặc định là `Full Pipeline Tổng thể`, bấm chuyển mượt cả `7` tab, đi sâu từ chặng chính sang phân hệ & ngăn kéo User/Dev với `0` console error / 404; hàm mới `<= 50` dòng | Portal cũ chỉ có 2 tab, `hooks-and-gates` còn nhắc script Python cũ | Kiểm tra trực tiếp từng SVG slice và đường nối `target_node_id` bằng browser subagent/Chrome MCP |
| Q7 | Toàn bộ bộ kiểm thử & đóng gói 3 OS | `cargo clippy --all-targets -- -D warnings` `0` cảnh báo, `cargo test --locked` `100%` pass trên Win/Linux/macOS (`<= 4.5 MB`, SHA-256 parity), `pytest -n auto --dist=loadgroup` `100%` pass (`2,944+` test + suite mới), `agy plugin validate --strict` `exit 0`, `0 .pyc` | `103/103` Cargo, `2,944 passed` pytest, `0 .pyc` | Cô lập test mới trong `tmp_path` và biên dịch đồng bộ lại 3 OS |

DoD: Đạt trọn vẹn Q1–Q7, trang chủ Master Portal mở ra là thấy ngay **Full End-to-End TDQ Workflow Pipeline** nối thông 6 phân hệ con, `coverage_gaps = []`, `0 .pyc`, và trình bày kèm URL Tailscale/LAN.

## 7. Câu hỏi còn mở
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-1116-master-arch-portal-rule-preview.manifest.json -->
<!-- manifest_digest: 927d13edb0f36634cb0ef65b7a85a267994a299c31221bc54c23ed6d94eb74a8 -->
<!-- tdq-archify-binding:end -->