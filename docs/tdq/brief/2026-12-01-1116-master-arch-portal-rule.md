# BRIEF — Hoàn thiện Bản đồ Kiến trúc Tổng thể, Full Pipeline TDQ & Luật Khóa Độ phủ

Ngày: 2026-12-01 · Slug: `2026-12-01-1116-master-arch-portal-rule` · Nhánh: `feat/master-arch-portal-rule` (từ `dev`) · Yêu cầu gốc: Phương án 1 + Full End-to-End TDQ Workflow Pipeline làm xương sống Master + siết luật TDQ Workflow chống thiếu lặp lại.

## Bối cảnh & Số liệu đo hiện trạng
- Bản đồ tổng thể hiện tại (`docs/architecture/index.html`, `194,933 B`; `registry-bundle.js`, `250,752 B`) chỉ đăng ký **2 luồng gốc** (`flow_hooks_gates`, `flow_search_archify`) và **20 nút** trong `docs/tdq/models/registry/index.json` — thiếu hoàn toàn **Pipeline Full Tổng thể End-to-End của TDQ Workflow** làm điểm vào trung tâm.
- Đối chiếu trên `123` tệp cốt lõi thuộc `7` miền mã thật (`hooks/rust/tdq-dispatch/src/cli/*.rs` 15, `src/events/*.rs` 9, `src/*.rs` 6, `scripts/*.py` 73, `plugins/tdq-workflow-agy/rules/*.md` 11, `skills/*/SKILL.md` 5, `agents/*.md` 4): hiện chỉ **9/123 tệp (`7.3%`)** được neo `span_binding`/`sources` trong `docs/tdq/models/registry/nodes/*.json`.
- `sync_master()` và `check_master_status()` mới băm SHA-256 của `20` nút cũ, chưa kiểm tra sự hiện diện của **Full Pipeline tổng thể** lẫn **100% độ phủ tệp lõi**.

### Phạm vi đã chốt (bổ sung Spec 1.1)
- **Luồng trung tâm mở đầu mặc định — `flow_master_pipeline` (Full End-to-End TDQ Workflow Pipeline):** Vẽ trọn vẹn luồng đi từ lúc nhận yêu cầu người dùng → rẽ nhánh 3 làn (`Fast Path` / `Express` / `Deep` + `Investigate`) → `Analyze` (LSP + Auto-Skill) → `Spec` + BA Preview + Duyệt chat → `Plan` + Wave Bench + Duyệt chat → `Implement` (Red→Green + Rust CLI `tdq` + Hook Gates + `tdq team`/Worktree + `tdq finish`) → `QC` (`lite`/`full`/`ultra` + Tự chữa lành `<= 3` vòng + `lech` + Master Coverage Gate) → `Report` 4 phần + Archify HTML + Tailscale URL + Commit/Merge Gate → `sync-master` → `idle` (kèm nhánh `Pause`/`Resume`), mỗi bước bấm đi sâu thẳng vào **6 phân hệ con** (**tổng 7 `root_flows`**).
- **Mở rộng 6 phân hệ đầy đủ dưới `flow_master_pipeline`:** `flow_system_overview`, `flow_pipeline_lifecycle`, `flow_rust_cli`, `flow_hooks_gates` (cập nhật khớp Rust), `flow_search_archify`, `flow_setup_mcp_verify`.
- **Tối ưu lazy shell `< 300 KB`** trong `scripts/archify_portal.py` cho `7` luồng gốc (`>= 42` nút) để `docs/architecture/index.html < 260 KB`.
- **Cổng Kiểm tra Độ phủ 2 phần (`Master Coverage Gate` — Python + Rust `archify_status.rs`):** Phần A kiểm tra xương sống (`master_pipeline_flow` bắt buộc tồn tại, làm tab đầu tiên và nối tới đủ mọi phân hệ con); Phần B kiểm tra `100%` `required_globs` được map hoặc khai báo `excluded` có lý do tường minh.
- **Khóa luật TDQ Workflow vĩnh viễn** cho mọi dự án dùng TDQ: mọi Master Portal hợp lệ bắt buộc có đủ (1) Pipeline tổng thể End-to-End làm luồng gốc mở đầu nối mọi phân hệ và (2) `0` `coverage_gaps`; mọi request đổi kiến trúc/vòng đời buộc cập nhật Master Registry trước khi QC PASS & đóng pha `idle`.
- **Không trong phạm vi:** Chưa nâng version (`2.1.0`), không đẩy remote tự động, không nhúng trực tiếp các bài kiểm thử nội bộ thành nút kiến trúc sản phẩm.
