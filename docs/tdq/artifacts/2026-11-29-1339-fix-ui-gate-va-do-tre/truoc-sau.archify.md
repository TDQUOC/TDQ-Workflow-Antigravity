# Kiến trúc Trước và Sau — Duyệt UI 100% và Tối ưu Độ trễ {#kien-truc-ui-va-do-tre}

@meta locale=en

Trực quan hóa cầu nối xác thực hộp thoại qua transcript cùng hai đợt tối ưu độ trễ hệ thống.

## 1. Gói 1 — Luồng duyệt `ask_question` & lỗi dây chuyền: Trước vs Sau {#ui-gate-before-after}

@workflow id=ui-before title="Trước: Antigravity tước trường result khiến gate chặn và worktree báo nhầm"
| b1 | Người dùng bấm nút trên ask_question | frontend |
| b2 | PostToolUse thiếu result nên thoát empty_qa | security |
| b3 | Gate chặn lệnh và ép quay về chat | external |
| b4 | Subagent thiếu sessions.json và kẹt worktree | database |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Thiếu trường kết quả làm đứt tín hiệu duyệt UI, gây lệch kênh chat và làm hụt nhận diện subagent.

@workflow id=ui-after title="Sau: Stash step_idx ở PreToolUse, đọc GENERIC an toàn và chuẩn hóa worktree"
| a1 | PreToolUse lưu pending_ui_call theo step_idx | frontend |
| a2 | Cầu nối đọc bước GENERIC từ transcriptPath | backend |
| a3 | Soi đủ 4 lớp anti-spoofing và khóa git | security |
| a4 | Duyệt UI 100% và mở sạch worktree docs | external |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Cầu nối neo chặt từng bước giúp mở toàn bộ cổng bằng hộp thoại mà vẫn giữ nguyên lớp bảo vệ.

## 2. Gói 2 — Xử lý 5 nút thắt độ trễ và đồng hồ telemetry {#latency-before-after}

@workflow id=lat-before title="Trước: Rust quét thừa target, RTK và Caveman chạy tràn, timing thiếu AGY"
| l1 | archify-hash Rust tốn 3006 ms vì quét target | backend |
| l2 | RTK bọc lệnh ngắn và Caveman bọc lsp | messagebus |
| l3 | Graphify 15 MB quét trùng bản sao plugin | database |
| l4 | Test xdist flake và timing thiếu số đo máy | cloud |
| l1 > l2 | |
| l2 > l3 | |
| l3 > l4 | |

Nhiều chi phí nhỏ lặp lại mỗi lệnh kết hợp với flake kiểm thử và đồng hồ thiếu số đo máy.

@workflow id=lat-after title="Sau: Tỉa sớm thư mục, lọc RTK và Caveman, loadgroup, timing AGY và phát hành 0.111.0"
| n1 | filter_entry tỉa sớm giúp băm dưới 400 ms | backend |
| n2 | RTK chọn lọc, Caveman bỏ lsp và .graphifyignore | messagebus |
| n3 | loadgroup ổn định test và timing tách giờ chờ | cloud |
| n4 | Build 3 OS 0.111.0, merge dev và Release GitHub | external |
| n1 > n2 | |
| n2 > n3 | |
| n3 > n4 | |

Toàn bộ bản vá, tối ưu độ trễ và đồng hồ telemetry được đóng gói 0.111.0 và phát hành lên GitHub.
