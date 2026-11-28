# Báo cáo Kết quả — Ưu tiên mở giao diện câu hỏi native trong TDQ-Workflow {#report-uu-tien-interface-question-ui}

@meta locale=en

Tổng kết chuyển đổi toàn bộ TDQ Workflow sang ưu tiên khung câu hỏi native trên Antigravity và Claude Code, đồng bộ bảng 23 mã, biên dịch Rust trên 3 hệ điều hành thật và hoàn tất kiểm định full.

## 1. Lõi Hook PreToolUse: Rust tdq-dispatch và Python ask_gate.py {#report-hooks-before-after}

@workflow id=report-hooks-before title="Trước: Chặn cứng ZERO-POPUP, chưa có nhánh inject_no_decide trên Claude"
| ag | Gọi ask_question hoặc AskUserQuestion khi mở request | cloud |
| hk | PreToolUse Rust và Python trả deny ZERO-POPUP | security |
| cl | Claude mặc định gắn permissionDecision allow | backend |
| bt | Nhóm hard_deny 9 mã, ASK nằm ngoài tập hoạt động | database |
| ag > hk | |
| hk > cl | |
| hk > bt | |

Trước khi nâng cấp, mọi lệnh gọi công cụ hỏi native giữa lúc có request đều bị chặn cứng bằng mã `ZERO-POPUP`, buộc quay về chat thường.

@workflow id=report-hooks-after title="Sau: Cho phép UI, nhắc mềm ASK không chặn và vá bảo mật MCP wrapper"
| ag | Tool hỏi native bỏ qua khi không bọc call_mcp_tool | cloud |
| hk | Ngoài implement và qc hoặc đã pause: allow im lặng | backend |
| cl | Trong implement hoặc qc thiếu pause: nhắc ASK không quyết | security |
| bt | 23 mã chuẩn (8 hard_deny, 14 guidance ASK), 55/55 Rust | database |
| ag > hk | |
| hk > cl | |
| hk > bt | |

Hook nay cho phép bấm chọn trực tiếp trên UI; kiểm toán bảo mật tái kiểm sạch lỗi sau khi chặn MCP wrapper `ask_question` bằng `READONLY` và bọc lỗi `ask_gate.py`.

## 2. Luật Skill, Đồng bộ Cục bộ và Kiểm chứng Hệ thống {#report-rules-sync-before-after}

@workflow id=report-ux-before title="Trước: Luật cấm popup ở 7 skill, khối ghim và máy cục bộ"
| sk | 7 skill và AGENTS.md ghi cấm tuyệt đối popup UI | backend |
| gb | GEMINI.md, CLAUDE.md và plugin cục bộ giữ luật cũ | security |
| ts | 9 bộ test parity và dual-protocol khóa mã ZERO-POPUP | database |
| os | Chưa đồng bộ lại binary và cấu hình trên máy người dùng | cloud |
| sk > gb | |
| gb > ts | |
| ts > os | |

Người dùng luôn phải gõ tay `1a 2b 3c` ngay cả khi Antigravity hay Claude Code đã hỗ trợ giao diện chọn phương án.

@workflow id=report-ux-after title="Sau: Ưu tiên native UI có tóm tắt, fallback CLI và xanh 5.127 + 428 test"
| sk | 7 skill + AGENTS.md ưu tiên UI, i18n 0 lỗi, token OK | backend |
| gb | Đồng bộ GEMINI.md, CLAUDE.md, plugin 222 tệp có sao lưu | security |
| ts | 5.127 passed tron-bo + 5/5 cô lập, 428/428 smoke-e2e | database |
| os | Đồng bộ 3 OS thật (Windows, Linux, macOS), darwin-x64 chờ CI | cloud |
| sk > gb | |
| gb > ts | |
| ts > os | |

Mọi cổng tài liệu dài in tóm tắt dễ hiểu kèm liên kết trước khi mở khung chọn, còn host dòng lệnh không có UI tự động dự phòng bằng chat đánh số.
