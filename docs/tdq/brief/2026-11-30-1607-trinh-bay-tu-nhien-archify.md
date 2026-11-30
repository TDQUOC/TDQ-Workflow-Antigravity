# Brief: Chuẩn hóa Trình bày Tự nhiên, Chất lượng Nội dung & Archify Drill-Down

- Mã yêu cầu: `2026-11-30-1607-trinh-bay-tu-nhien-archify`
- Nhánh làm việc: `feature/trinh-bay-tu-nhien-archify` (tách từ `dev`)
- Lane: Deep Path (`full`, mức QC: `ultra`, ngôn ngữ: `vi`)

> **Tóm tắt dễ hiểu:** Hiện nay tài liệu thiết kế, kế hoạch và báo cáo thường chứa nhiều thuật ngữ kỹ thuật khiến người dùng khó nắm ý chính và phải yêu cầu viết lại. Sơ đồ trực quan mặc định vẫn là hình phẳng một tầng nên bấm vào không xem được giải thích hay các bước xử lý bên trong. Đợt nâng cấp này sẽ chuẩn hóa cách trình bày siêu thân thiện cho người dùng, đặt tiêu chí khóa chất lượng nội dung thực chất và đưa sơ đồ tương tác đi sâu nhiều tầng trở thành mặc định trên toàn hệ thống.

## Phạm vi đã chốt (qua trao đổi với người dùng)

1. **Mức độ thân thiện ở Chat và Vùng 1 của tài liệu (Spec, Plan, Report):**
   - Áp dụng chế độ **siêu thân thiện người dùng**: phần trình bày trong chat và vùng mở đầu tài liệu diễn đạt bằng ngôn ngữ đời thường dễ hiểu, hầu như không đưa tên tệp, tên hàm hay cờ lệnh thô vào mạch đọc chính.
   - Cho phép chèn sơ đồ trực quan ngay trong chat khi giải thích luồng xử lý, quy trình hoặc thuật toán, giúp người dùng nắm mạch nhanh và lập trình viên thấy rõ tên công nghệ cùng các bước chính.
   - Toàn bộ chi tiết kỹ thuật (đường dẫn, hợp đồng hàm, tiêu chí kiểm thử, mã lệnh) đặt gọn ở Vùng 2 (nửa dưới tài liệu) để tách bạch hẳn khỏi phần đọc tổng quan.
2. **Phạm vi nâng cấp sơ đồ tương tác Archify Drill-Down:**
   - Đổi mặc định bản xem trước thiết kế và báo cáo trực quan sang sơ đồ tương tác đi sâu nhiều tầng (tối đa bốn cấp, mở trực tiếp không cần máy chủ).
   - Nâng cấp đồng bộ cả cổng bản đồ kiến trúc tổng thể của dự án để hiển thị thẻ công nghệ, nhãn mũi tên rõ ràng, dấu hiệu khối có bước bên trong, ngăn kéo chuyển đổi hai chế độ (Người dùng và Dev), nút so sánh Trước và Sau, cùng cổng chặn khối sơ sài thiếu mô tả.
3. **Gỡ giới hạn ép nén phản tác dụng & đặt cổng chất lượng nội dung:**
   - Bỏ giới hạn số dòng quá chật ở phần trình bày chat, chuyển sang kiểm soát độ dài và độ sạch của từng câu, từng ý.
   - Bổ sung luật kiểm tra tự động thế hệ mới cho tài liệu từ mốc thời gian hiện tại trở đi (không làm hỏng hồ sơ lịch sử), chặn tường chữ dài nối bằng dấu chấm phẩy, chặn mật độ ký hiệu code cao ở Vùng 1 và chặn mô tả sáo rỗng.
4. **Mức kiểm định QC:** `ultra` — chạy trọn bộ kiểm thử tự động, kiểm thử bấm thao tác thật trên giao diện HTML qua trình duyệt và kiểm toán độc lập bởi hai vai trò kiểm thử và phản biện.

## Ngoài phạm vi
- Không sửa lại nội dung hơn một trăm hồ sơ lịch sử cũ đã đóng trước đợt này.
- Không đẩy thay đổi lên kho từ xa hoặc thay đổi nhánh chính trong khi người dùng chưa yêu cầu phát hành.
- Không chạm hay ghi đè các tệp cấu hình cá nhân của người dùng.
