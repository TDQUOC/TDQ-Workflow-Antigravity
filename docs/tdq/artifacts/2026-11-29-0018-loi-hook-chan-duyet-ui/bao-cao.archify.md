# Báo cáo trực quan — Điều tra lỗi hook chặn duyệt trên giao diện câu hỏi {#bao-cao-loi-duyet-ui}

@meta locale=en

Trực quan hóa nguyên nhân gốc rễ khiến thao tác bấm duyệt trên giao diện câu hỏi bị hook chặn và kiến trúc sửa triệt để đề xuất.

## 1. Hiện trạng gãy chuỗi sự kiện giữa UI và Hook {#ui-gate-before-after}

@workflow id=ui-bug-before title="Trước: Đứt mạch PostToolUse và gãy bộ lọc chuỗi giao diện"
| ui | Người dùng bấm chọn duyệt trên hộp thoại UI giữa lượt | frontend |
| hk | hooks.json thiếu matcher PostToolUse cho hộp thoại hỏi UI | cloud |
| lg | Nhật ký phiên thiếu signal duyệt mới và git_grants rỗng | database |
| bl | bash_gate hoặc Rust PreToolUse chặn [TDQ:APPROVE] / [TDQ:GIT] | security |
| ui > hk | |
| hk > lg | |
| lg > bl | |

Cả Antigravity và Claude Code đều chưa nối `PostToolUse` cho công cụ hỏi UI nên thao tác ghi nhận duyệt bị coi là chưa có xác nhận người dùng.

@workflow id=ui-fix-after title="Sau (Đề xuất Phương án A): Cầu nối PostToolUse chuẩn hóa an toàn"
| ui2 | Hộp thoại UI trả câu trả lời cùng danh sách options gốc | frontend |
| hk2 | PostToolUse kiểm tra không bọc MCP và không phải subagent | security |
| lg2 | Tách phần mô tả sau dấu gạch nối rồi ghi signal và git_grants | backend |
| ok2 | PreToolUse và bash_gate cho phép tdq_state.py và git push chạy sạch | cloud |
| ui2 > hk2 | |
| hk2 > lg2 | |
| lg2 > ok2 | |

Phương án A xử lý thống nhất trên Rust và Python fallback, hỗ trợ duyệt nhiều cổng liên tiếp trong cùng lượt mà vẫn khóa chặt giả mạo.

## 2. Kết quả Thực nghiệm Phản chứng (6 mắt xích EV-001 đến EV-006) {#ui-rca-evidence}

@workflow id=ui-rca-checks title="Tóm tắt 6 kiểm chứng thực tế trên sandbox cô lập"
| e1 | EV-001 & EV-002: PostToolUse thiếu matcher và im lặng gây chặn APPROVE | backend |
| e2 | EV-003: Duyệt nối tiếp spec sang plan bị chặn vì thiếu signal mới | security |
| e3 | EV-004 & EV-006: Định dạng A1, từ phủ định ở mô tả và ghi đè prompt | database |
| e4 | EV-005: Xác nhận git push qua hộp thoại UI vẫn bị chặn GIT | cloud |
| e1 > e2 | |
| e2 > e3 | |
| e3 > e4 | |

Toàn bộ sáu mắt xích lỗi đã được tái hiện thật bằng nhị phân và kịch bản Python trong hộp cát cô lập, sẵn sàng triển khai sửa khi được duyệt.
