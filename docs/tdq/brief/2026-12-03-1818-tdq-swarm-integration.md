# BRIEF — Tích hợp Tư duy Antigravity Swarm & Cổng Hỏi Bật Chủ động vào `TDQ-Workflow`

Ngày: 2026-12-03 · Mã yêu cầu: `2026-12-03-1818-tdq-swarm-integration` · Lane: `full` · Work kind: `build` · Ngôn ngữ: `vi`

## Nguyên văn
> "/swarm bây giờ tôi muốn mở request handle tdq-workflow học hỏi từ swarm và khi mở reqeust sẽ có hỏi là bạn có muốn chạy với swarm của antigravity không để có thể chủ động trigger swarm của antigravity cho chất lượng cao hơn"

## Hỏi đáp

### Vòng 1 — Chốt phạm vi, thời điểm kích hoạt, chính sách model & `muc_qc` (`2026-12-03T18:50:32+07:00`)
- **`A1` (Phạm vi triển khai):** `(Recommended) Cả hai lõi: hỏi bật Swarm khi mở request + bộ quy chuẩn TDQ học hỏi từ Swarm (#seq, @name P2P, fork, đổi model in-place, plan.json, [done], branch vs inherit)`
- **`A2` (Thời điểm & phạm vi hỏi bật Swarm):** `(Recommended) Hỏi ngay đầu pha analyze của cả Deep Path (full) lẫn Express (quick), không hỏi ở Fast Path; chọn CÓ sẽ dùng Swarm xuyên suốt analyze -> implement -> qc -> report`
- **`A3` (Chính sách model mặc định trong plugin TDQ):** `chọn 1 nhưng mặc định là như 3 worker/ monitor là hydrogen còn planer/qc/redteam là inherit` — tức linh hoạt cấu hình qua `tdq-config.json`, với mặc định Worker/Explorer/Integrator/Monitor dùng dòng `gemini-4-hydrogen-*` và Planner/Plan-Verifier/QC-Tester/Red-Team Reviewer kế thừa `inherit` model hiện tại của Coordinator (người dùng được quyền đổi lúc duyệt Plan).
- **`A4` (`muc_qc`):** `(Recommended) full` — DoD + trọn bộ unit/parity test Python & Rust + `smoke-e2e --changed` (`< 60s`) + Master Portal `tdq archify status`.

### Phạm vi đã chốt
- **Mặt CHỌN:**
  - Cơ chế hỏi chủ động opt-in Antigravity Swarm bằng `ask_question` ngay đầu pha `analyze` (Deep Path `full`) và `quick_analyze` (Express `quick`), tuyệt đối không hỏi ở Fast Path và không tự khởi chạy Swarm khi người dùng chưa đồng ý; khi người dùng chọn CÓ thì tài liệu kỹ năng `tdq-deep` hướng dẫn rõ cách kích hoạt hợp lệ và vận hành Swarm xuyên suốt `analyze -> implement -> qc -> report`.
  - Bộ quy chuẩn điều phối học hỏi từ Antigravity native Swarm đặt trong tài liệu tham chiếu nạp theo nhu cầu (`0 B` tăng `always-on`): tham chiếu `#seq` thay copy-paste báo cáo dài, `@name` làm chuông đánh thức bàn giao ngang hàng `author <-> verifier`, Coordinator điều phối không viết code nặng inline, nhân bản ngữ cảnh ấm `fork`, đổi model tại chỗ `swarm{action:"model"}` khi cạn quota, đồng bộ `swarm_pane` (`plan.json` + dòng `Screenshot:`), ngủ miễn phí `swarm_wait` & đóng yên `monitor` bằng `[done]`, tách `workspace: "branch"` cho concurrent writers vs `"inherit"` cho readers/verifiers/integrator, và giữ `open_board` đúng chuẩn.
  - Bổ sung mục cấu hình `"swarm"` linh hoạt trong `tdq-config.json` (đồng bộ cả Python `tdq_config.py` lẫn Rust `config_cmd.rs` + biên dịch lại `tdq-dispatch.exe`) với mặc định Worker/Explorer/Integrator/Monitor = `gemini-4-hydrogen-{high,xhigh}` và Planner/QC/Red-Team = `inherit`, cùng hướng dẫn cập nhật `tdq-plan` & `tdq-qc-report` và cập nhật Master Architecture Registry (`tdq archify sync-master`).
- **Mặt LOẠI:**
  - Không bổ sung chế độ `swarm` thành một giá trị mới trong danh sách chế độ thi hành của trình quản lý trạng thái và bộ đo tốc độ hai nhánh để bảo toàn tương thích ngược toàn bộ lược đồ trạng thái hiện hữu.
  - Không sửa mã bộ lọc hook Rust kiểm soát ghi tệp ngoài thư mục tài liệu cho bảng tổng quan hay bộ lọc điều phối tác tử con trong đợt này, chỉ ghi chú rõ cách xử lý an toàn khi gặp rào chắn ở pha điều tra hoặc trước khi thi công.
- **Bối cảnh:** Sản phẩm plugin `TDQ-Workflow-Antigravity` v`2.2.0` vận hành đa hệ điều hành (Windows/Linux/macOS), duy trì đồng bộ song song Python (`scripts/` <-> `plugins/tdq-workflow-agy/scripts/`), Rust (`hooks/rust/tdq-dispatch`), tài liệu kỹ năng (`skills/` <-> `plugins/tdq-workflow-agy/skills/`) và Master Architecture Portal (`123/123` tệp phủ kín).
- **Mức đầu tư suy ra:** Tôi hiểu là: `full` vì thay đổi chạm trực tiếp luồng điều phối lõi, quy tắc nạp kỹ năng, cấu hình kép Python/Rust và ngân sách `AGY-Native v2.2.0` (`AGENTS.md` chỉ còn `37 B` đệm).

## Ràng buộc & Bối cảnh mã nguồn
- **Nhánh & Trạng thái:** Nhánh `feat/tdq-swarm-integration` tách từ `dev` (`5466ec50`); LSP đã xác minh tươi cho Python (`2` refs) và Rust (`38` refs).
- **Ngân sách `AGY-Native v2.2.0` (`tests/test_agy_v2_budget.py`):** `AGENTS.md = 2,463 B <= 2,500 B` (giữ `+0 B`), tổng `always-on = 3,538 B <= 5,000 B` (giữ `+0 B`), cố định đúng `5` plugin skills, `4` agents, `hooks.json <= 5` entries trên `3` events.
- **Đồng bộ bắt buộc:** `skills/` <-> `plugins/tdq-workflow-agy/skills/`, `tdq-config.json` <-> `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py` -> `scripts/tdq_config.py` (`sync_plugin_scripts.py --check = 0 drift`), `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` -> biên dịch `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` + `bin/tdq-dispatch.exe` (`test_rust_parity_timing_config.py`), `i18n_check.py`, và `tdq archify sync-master` (`0 coverage_gaps`, `0 spine_errors`).
