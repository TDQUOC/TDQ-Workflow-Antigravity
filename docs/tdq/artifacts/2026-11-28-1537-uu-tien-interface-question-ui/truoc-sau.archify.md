# Thiết kế Trước và Sau — Ưu tiên mở giao diện câu hỏi native trong TDQ-Workflow {#spec-uu-tien-interface-question-ui}

@meta locale=en

So sánh luồng hỏi người dùng hiện tại với thiết kế mới ưu tiên khung hỏi native. Các công cụ dòng lệnh không có khung hỏi vẫn tự động dự phòng bằng chat.

## 1. Luồng Hook Kiểm Soát Công Cụ Hỏi (Rust `tdq-dispatch` & Python `ask_gate.py`) {#hook-flow-before-after}

@workflow id=hook-before title="Trước: Chặn cứng ZERO-POPUP trên cả Antigravity và Claude Code"
| ag | Agent gọi ask_question hoặc AskUserQuestion | cloud |
| hk | PreToolUse Rust và Python nhận sự kiện | backend |
| zp | Cổng ZERO-POPUP trả deny khi có request mở | security |
| ch | Agent buộc quay lại in chữ và chờ gõ tay | database |
| ag > hk | |
| hk > zp | |
| zp > ch | |

Trước đây cả `pre_tool_use.rs` và `ask_gate.py` đều chặn cứng công cụ hỏi native bằng mã `ZERO-POPUP`. Người dùng không thể bấm chọn trên khung hỏi dù host hỗ trợ sẵn.

@workflow id=hook-after title="Sau: Cho phép giao diện hỏi native, chỉ nhắc mềm TDQ:ASK khi đang code"
| ag | Agent gọi ask_question hoặc AskUserQuestion | cloud |
| hk | PreToolUse kiểm phase và trạng thái pause | backend |
| zp | Ngoài implement và qc: allow im lặng | security |
| ch | Trong implement hoặc qc thiếu pause: nhắc mềm ASK | database |
| ag > hk | |
| hk > zp | |
| hk > ch | |

Thiết kế mới bỏ hẳn lệnh chặn `ZERO-POPUP` và đổi chỗ với `ASK` để giữ nguyên 23 mã cảnh báo. Khi đang lập trình mà chưa khai báo tạm dừng, hook chỉ nhắc mềm không chặn.

## 2. Trải Nghiệm Hỏi Đáp, Cổng Duyệt & Đồng Bộ Luật Toàn Cục {#ux-rules-before-after}

@workflow id=ux-before title="Trước: Luật cấm popup ở Skills, GEMINI.md, CLAUDE.md và AGENTS.md"
| rl | Khối ghim toàn cục và 8 skill cấm tuyệt đối popup | security |
| gt | Mọi câu hỏi và cổng duyệt đều in chữ ra chat | backend |
| us | Người dùng đọc dài và tự gõ tay 1a 2b 3c | cloud |
| fl | Mọi host đều dùng chung một kiểu gõ chữ | database |
| rl > gt | |
| gt > us | |
| us > fl | |

Luật cấm popup nằm đồng thời ở `skills/`, `AGENTS.md`, `tdq_setup.py` và cấu hình cá nhân `GEMINI.md` lẫn `CLAUDE.md`. Điều này khiến agent bị khóa chặt vào chat thuần.

@workflow id=ux-after title="Sau: Ưu tiên khung hỏi native kèm tóm tắt, tự dự phòng chat ở CLI"
| rl | Skills, AGENTS.md, GEMINI.md và CLAUDE.md ưu tiên UI | security |
| gt | Cổng tài liệu in tóm tắt kèm link trước khi mở UI | backend |
| us | Host có UI mở khung bấm chọn trực tiếp | cloud |
| fl | CLI không có UI tự rơi về chat đánh số 1a 2b | database |
| rl > gt | |
| gt > us | |
| gt > fl | |

Mọi cổng duyệt tài liệu vẫn tóm tắt ngắn gọn và dẫn link trước khi mở khung chọn. Trên công cụ dòng lệnh không có khung hỏi, luồng tự động quay về chat đánh số quen thuộc.
