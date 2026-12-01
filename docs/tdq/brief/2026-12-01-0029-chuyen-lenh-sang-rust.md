# BRIEF — Kiểm toán lệnh hay dùng & Thiết kế đưa đa số CLI vào Rust (`tdq`)

Ngày: 2026-12-01 · Request: `2026-12-01-0029-chuyen-lenh-sang-rust` · Nhánh: `feat/chuyen-lenh-sang-rust` (gốc `dev`) · Lane: `full` · Work kind: `build`

> **Tóm tắt dễ hiểu:** Người dùng muốn rà soát toàn bộ các lệnh hay dùng hiện chưa nằm trong Rust và tìm cách chuyển đa số vào một cửa trước Rust duy nhất. Hiện hệ thống vẫn có 52 tệp script Python rời, nhiều lệnh thậm chí khởi động Python trước rồi mới gọi ngược sang Rust khiến thao tác lặp lại tốn thời gian. Đợt này kiểm toán bằng số liệu thực đo và thiết kế kiến trúc hợp nhất đa số lệnh hằng ngày vào Rust.

## Bối cảnh & Bài toán

- Ở bản phát hành 2.1.0, phần hook tự động của hệ thống đã chạy rất nhanh bằng Rust, nhưng các lệnh trợ giúp hằng ngày cho agent và người dùng vẫn phân tán qua nhiều script Python rời.
- Qua phân tích 5,431 lời gọi thật từ 25 phiên Antigravity gần nhất và đo tốc độ trực tiếp trên Windows, khoảng 90% lời gọi vẫn đi qua Python hoặc bị lỗi khởi động hai lần (`Python -> Rust -> quay lại Python`).

### Phạm vi đã chốt

- **Trong phạm vi:**
  - Kiểm toán toàn bộ 52 script trong gói plugin cùng 23 script công cụ trong kho và 8 lệnh Rust hiện có, gắn số liệu tần suất thực tế và độ trễ trung vị thực đo.
  - Thiết kế kiến trúc **Cửa trước hợp nhất `tdq` (Rust-First Multi-Call Front-Door)** đặt chung trong nhị phân đa năng và ánh xạ `tdq.exe` / `tdq` vào thư mục chạy hệ thống.
  - Phân nhóm di trú rõ ràng theo **3 Wave** phủ trên 95% lời gọi hằng ngày, giữ lớp vỏ Python tương thích ngược và cơ chế chuyển tiếp ngầm cho nhóm lệnh đặc thù giữ ở Python hoặc Node.
  - Xác định hợp đồng kiểm định 1:1 giữa Rust và Python, giới hạn kích thước nhị phân (`<= 4.5 MB`) và phương án dựng cho cả `3` hệ điều hành.
- **Ngoài phạm vi:**
  - Không viết lại sang Rust các thành phần ít chạy hoặc phụ thuộc chặt hệ sinh thái Python/Node/công cụ ngoài (`archify_portal.py`/trình dựng HTML, `tdq_vision_diff.py`/Pillow, `tdq_test.py`/pytest runner, `tdq_setup.py`/`install.py`/`tdq_simulate_verify.py`, `tdq_mcp_launcher.mjs`/Node proxy, `tdq_graphify.py`, và bộ eval/bench chỉ dùng trong kho phát triển).
  - Không phá vỡ các script cũ đang được test hoặc lời gọi ngoài sử dụng trực tiếp.
  - Không thay đổi hành vi các cổng hook `v2` hay đẩy mã lên kho từ xa trong yêu cầu thiết kế này cho tới khi người dùng duyệt kế hoạch triển khai.
