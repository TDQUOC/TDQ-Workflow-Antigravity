# Ghi chú dễ hiểu & Backlog tối ưu Analyze / Spec / Plan (TDQ-Workflow v2.4.0)

Ngày: 2026-12-08 · Tham chiếu báo cáo: `docs/tdq/reports/2026-12-08-1137-audit-analyze-spec-plan-opt.md`

## Tóm tắt hiện trạng
- Phần kỷ luật chất lượng của 3 pha đầu (`analyze`, `spec`, `plan`) đã khá tốt, nhưng tốc độ và độ gọn nhẹ chưa tối ưu.
- Trung bình 3 pha đầu tốn khoảng **30 phút** (~22%–29% thời gian làm việc) và AI phải soạn hơn **1.000–1.600 dòng** tài liệu trước khi viết dòng code đầu tiên.

## 5 nguyên nhân chính
1. **Dừng hỏi thừa bước chọn chế độ (`phase="mode"`):** Nếu người dùng duyệt ngắn gọn không nêu lại chế độ chạy, hệ thống dừng thêm một nhịp (+5 đến gần 8 phút).
2. **Viết lặp giữa Brief → Spec → Plan → Report:** Sơ đồ JSON nháp ở Spec nặng hơn cả file Spec (trung bình >700 dòng), nhưng 4/6 lần sang Report lại viết mới hoàn toàn thay vì tái sử dụng.
3. **Công cụ kiểm tra chạy thừa & báo lỗi oan:** `tdq_lsp.py check` chạy chẩn đoán trùng 2 lần mất ~5 giây và dễ fail oan; duyệt Spec/Plan vẫn vòng về Python thay vì chạy lõi Rust có sẵn; manifest nháp băm cả ~1.085 tệp gây báo `stale` giả vì khác biệt xuống dòng Windows/Mac.
4. **Lỗi gọi nhầm bản build cũ (`tdq_rust_cli.py`):** Khi gọi qua đường dẫn Python `scripts/tdq_state.py`, lệnh trả mã 20 bị rơi xuống binary cũ ngày 24/11 trong `target/release/`, in `{}` và thoát `0` mà không ghi state.
5. **Luồng Express (`quick`) chưa đủ gọn & vài kẽ hở chất lượng:** `approve quick` vẫn đòi vẽ flow HTML ngầm và hỏi Swarm; `check_wave` tự cắt vòng lặp phụ thuộc `Cần:` trong im lặng; `tdq_bench` chưa dùng ước lượng `(eNm)`; thống kê thời gian Antigravity đang mất tách bạch giữa thời gian chờ API và thời gian chờ người.

## Backlog đề xuất để xử lý sau (11 hạng mục, 3 đợt)
- **Đợt 1 (P0 — Làm trước):**
  - `P0-1`: Chặn fallthrough mã 20 trong `scripts/tdq_rust_cli.py` và xóa `hooks/rust/tdq-dispatch/target/release/tdq-dispatch` cũ.
  - `P0-2`: Gộp chọn chế độ vào cổng duyệt Plan (bỏ `phase="mode"` khi không ghi đè) và sửa ràng buộc thừa ở `approve quick` (`--type flow`, Swarm trên `quick`, thêm `R14` nhẹ).
  - `P0-3`: Nối trực tiếp `R14`, `R15` và `archify_status` trong Rust `state_cmd.rs`.
  - `P0-4`: Khoanh vùng manifest khi `--evidence-kind planned`, chuẩn hóa xuống dòng LF, loại `.venv*`/`.tdq-runtime`, giới hạn stdout `archify verify`.
  - `P0-5`: Khử gọi `agent-lsp doctor` 2 lần trong `tdq_lsp.py check` và sửa kiểm tra Rung 2/6/`smoke_lsp` theo ngôn ngữ thực của dự án.
- **Đợt 2 (P1 — Giảm token & siết chất lượng):**
  - `P1-1`: Gọn hóa `preview-drilldown.json` (L1–L2) và tái sử dụng thẳng sang `report-drilldown.json`.
  - `P1-2`: Giảm chép lặp Brief/Spec/Plan và sửa xung đột `Mặt LOẠI`/R8/R10/R16/R18/R19/i18n tiếng Anh.
  - `P1-3`: Rút gọn `domain-deep-workflow.md` + `tdq-deep/SKILL.md`, cập nhật `docs/kien-truc.md` và `tools/patches/`.
  - `P1-4`: Gộp bước 3–5 của Plan (2–3 lệnh), port `--emit-cards` sang Rust, cho `check_wave` báo lỗi vòng lặp `Cần:` và bắt `Test:` giả.
  - `P1-5`: Sửa `tdq skill --match --files` leak, ghép cặp thời gian API trên Antigravity và lọc đúng `slug` cho `role_telemetry`.
- **Đợt 3 (P2 — Hoàn thiện Swarm & Bench):**
  - `P2-1`: Mở ngoại lệ ghi Swarm `plan.json` trong `--edit-guard`, nối `handle_subagent_dispatch` vào `hooks.json`, thêm CLI `tdq_graphify` và nâng cấp `tdq_bench` theo `(eNm)` + `Ready-Queue cap=6`.
