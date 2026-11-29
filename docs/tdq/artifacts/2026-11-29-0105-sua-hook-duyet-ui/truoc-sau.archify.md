# Kiến trúc Trước và Sau — Sửa triệt để lỗi hook duyệt giao diện {#kien-truc-sua-hook-duyet-ui}

@meta locale=en

Trực quan hóa thay đổi luồng sự kiện giữa hộp thoại UI, bộ xử lý giữa lượt và cổng kết thúc lượt trên cả hai nền tảng.

## 1. Luồng duyệt giữa lượt và kết thúc lượt: Trước vs Sau Phương án A {#ui-approval-before-after}

@workflow id=ui-approval-before title="Trước: Đứt mạch PostToolUse, ghi đè giữa lượt và lặp Stop ngoài repo"
| u1 | Người dùng bấm duyệt trên UI hoặc gửi user_message | frontend |
| hk1 | PostToolUse thiếu matcher nên bỏ qua hộp thoại UI | security |
| pi1 | PreInvocation giữa lượt ghi đè signal bằng prompt cũ | messagebus |
| db1 | Nhật ký turns thiếu matched=true và git_grants rỗng | database |
| bl1 | bash_gate hoặc Rust PreToolUse chặn APPROVE và GIT | security |
| st1 | Stop kẹt vòng lặp LOG với tệp scratch ngoài repo | security |
| u1 > hk1 | |
| hk1 > pi1 | |
| pi1 > db1 | |
| db1 > bl1 | |
| bl1 > st1 | |

Trước khi sửa, phản hồi UI không tạo phiếu xác nhận, lần chạy trung gian xóa nhầm tín hiệu và Stop kẹt ngoài repo.

@workflow id=ui-approval-after title="Sau (Phương án A): Cầu nối PostToolUse an toàn và thoát Stop sạch"
| u2 | Người dùng bấm duyệt trên UI hoặc gửi user_message | frontend |
| hk2 | PostToolUse bắt tool hỏi UI và kiểm tra đủ nguồn | security |
| br2 | Rust và Python khớp option gốc rồi tách phần mô tả | backend |
| db2 | Ghi signal cùng git_grants và làm mới mtime meta | database |
| pi2 | PreInvocation giữa lượt giữ nguyên signal vừa cấp | messagebus |
| ok2 | bash_gate, PreToolUse và Stop cho phép chạy sạch sau tdq_finish | security |
| u2 > hk2 | |
| hk2 > br2 | |
| br2 > db2 | |
| db2 > pi2 | |
| pi2 > ok2 | |

Phương án A đồng bộ bấm giao diện lẫn nhắn chat, hỗ trợ duyệt nối tiếp nhiều cổng và giữ Stop thoát sạch.

## 2. Cơ chế 4 chốt an toàn chống giả mạo và bảo vệ đầu vào {#ui-security-guards}

@workflow id=ui-security-pipeline title="Bốn chốt bảo vệ khi nhận phản hồi hộp thoại UI"
| g1 | Chốt 1: Kiểm !is_mcp_wrapper để loại server MCP ngoài | security |
| g2 | Chốt 2: Kiểm !is_subagent chặn tự duyệt từ agent con | security |
| g3 | Chốt 3: Đối chiếu options khai báo trước khi tách gạch nối | backend |
| g4 | Chốt 4: Khóa đúng cổng pending và lượt chưa đóng | database |
| g1 > g2 | |
| g2 > g3 | |
| g3 > g4 | |

Nếu câu trả lời là văn bản tự do từ mục Other, hệ thống giữ nguyên bộ lọc phủ định đầy đủ để chặn rò rỉ.
