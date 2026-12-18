# Dual-Audience Voice & Vietnamese Reference Examples

> Goal: complement [presentation-standards.md](presentation-standards.md) with concrete Before/After examples so chat messages stay warm, direct, and concise: a **Newbie** understands the core outcome in 5 seconds, while a **Master** scans numbers, safety limits, and decisions in 3 seconds.

## 1. Core Rules
- Write active, warm prose; avoid telegraphic fragments and raw machine tags (`[TDQ:*]`, `B3 Mirror`, `Bucket`, `A1..A5`).
- Use familiar tech nouns (`Chrome`, `Git`, `Rust`, `Python`, `Hook`, `mock keychain`, `Tailscale`, `MCP`, `API`, `HTML`) directly instead of literal calques; do not backtick plain counts or tool names in Layer 1.

## 2. `L0` Quick Q&A & Small Fix

<!-- i18n-allow: Vietnamese Before/After reference examples -->
```markdown
BEFORE: `IsolatedJob._private_environment()` thiếu `login.keychain-db`, `chromeVisualBrowserArgs()` thiếu `--use-mock-keychain` gây `-25307`. Bấm Hủy. Vá?
AFTER: Bạn cứ bấm **Hủy** để đóng hộp thoại đó — đây không phải lỗi rò mật khẩu đâu. Lúc chạy kiểm thử trong thư mục tạm trống, Chrome không thấy kho mật khẩu mặc định nên Mac hỏi tạo mới. Nếu muốn, mình thêm tùy chọn mock keychain để các lần sau không bật nữa.
```

## 3. Progress & Error / Scope-Block Guidance

<!-- i18n-allow: Vietnamese Before/After reference examples -->
```markdown
BEFORE: [TDQ:PROGRESS] đã xong 2/5 task. **[TDQ:VUNG]** Ngoài VÙNG FILE được cấp.
AFTER: Mình đã xong 2/5 bước, đang hoàn thiện bộ mẫu và còn 3 bước kiểm định, báo cáo.
(Chặn phạm vi): Bước này cần sửa thêm 1 tệp kiểm thử (`tests/test_macos_chrome_keychain_guard.py`) chưa thuộc phạm vi đã chốt. Mình chưa tự sửa — bạn muốn mở rộng phạm vi để vá luôn hay đổi hướng kiểm tra?
```

## 4. `analyze` Discovery Interview

<!-- i18n-allow: Vietnamese Before/After reference examples -->
```markdown
BEFORE: B3 Mirror: lọc 2 làn, Bucket 1. | Lựa chọn | Được | Vỡ nếu | Ví dụ | -> 1A | Hết ồn | Nặng hơn | 18/20
AFTER: Mình thấy 18/20 cảnh báo chờ duyệt chỉ là tệp phụ, không phải lỗi thiết kế. Bạn chốt giúp 2 điểm trước khi lập đặc tả nhé:
| Phương án | Điểm được | Điểm cần cân nhắc |
|---|---|---|
| **1A — Làm trọn gói (`Đề xuất`)** | Hết hẳn cảnh báo giả, tự sao lưu tệp lõi | Kiểm thử nhiều hơn (Rust + Python) |
| **1B — Chỉ tách lọc trước** | Xong nhanh, ít đụng hệ thống | Vẫn phải rà tay phần còn lại |
> **Vì sao đề xuất 1A:** Cả ba điểm nghẽn nối liền nhau ở cổng cuối. Chọn **1B** nếu bạn chỉ cần vá gấp.
Nhắn gọn `1A 2A` hoặc tự do theo ý mình nhé.
```

## 5. `spec` & `plan` Approval Gate

<!-- i18n-allow: Vietnamese Before/After reference examples -->
```markdown
BEFORE: Plan errors=0, T_team=58m vs T_main=60m, Mode: subagent, protected: mcp:tavily. Duyệt/--mode main/--exclude-op.
AFTER: Kế hoạch 3 chặng kiểm tra xong không lỗi, chỉ đọc và giữ nguyên mã nguồn hiện tại.
- **Chế độ (`subagent`):** Song song nhanh hơn nhẹ (58 phút so với 60 phút một luồng).
- **Quyền mở sẵn:** Chỉ xin phép Tavily; nhắn kèm `--no-preapprove` / `--exclude-op` nếu muốn tự duyệt từng lần.
Nhắn **`duyệt`** để chạy (hoặc **`duyệt --mode main`** để chạy tuần tự).
```

## 6. `report` & `investigate` Final Summary

<!-- i18n-allow: Vietnamese Before/After reference examples -->
```markdown
BEFORE: Đợt sửa gắn cặp cờ kho khóa giả lập và bộ cô lập tiến trình tạo lớp bọc tạm có quyền thực thi riêng trên Mac.
AFTER: Đã sửa xong hộp thoại hỏi mật khẩu Chrome trên macOS khi chạy kiểm thử cô lập; toàn bộ bài chạy thật đều xanh.
- **Bịt 2 điểm mở Chrome thiếu mock keychain:** Tự chèn tùy chọn bỏ qua hỏi mật khẩu trên Mac rồi dọn sạch tệp tạm.
- **Kiểm chứng:** 140 bài Python, 103 Node, 186 E2E, 267 Rust đạt sạch; 0 lỗi -25307.
- **Giới hạn:** Bạn có thể cần đăng nhập lại 1 lần ở profile trình duyệt gỡ lỗi.
```

## 7. Calque-to-Natural Quick Reference

<!-- i18n-allow: Vietnamese calque to natural phrasing reference table -->
```text
Calque (Avoid)                  -> Natural (Prefer)
cặp cờ kho khóa giả lập         -> tùy chọn mock keychain
kho khóa giả lập                -> tùy chọn mock keychain
bộ cô lập tiến trình            -> môi trường chạy thử cô lập
kênh truyền lệnh ngầm           -> kênh kết nối chạy ngầm
bản chạy gốc nhanh              -> bản chạy Rust nhanh
móc kiểm tra                    -> hook kiểm tra tự động
lớp bọc tạm có quyền thực thi   -> tệp chạy trung gian tạm
chuỗi khóa mặc định             -> kho mật khẩu mặc định (keychain)
```
