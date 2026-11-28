# Thiết kế Trước và Sau — Tích hợp Giỏ 1 + Giỏ 2 vào TDQ Workflow {#spec-tich-hop-gio-12}

@meta locale=en

So sánh luồng vận hành hiện tại (`v0.108.0`) và kiến trúc sau nâng cấp cho 8 gói lĩnh vực, chính sách MCP cộng dồn, che secret kèm cảnh báo chèn lệnh và kiểm chứng bàn giao subagent.

## 1. Định tuyến Lĩnh vực & Chính sách MCP (Python + Rust) {#domains-and-mcp}

@workflow id=domains-mcp-before title="Trước: 4 gói cố định, thiếu schema và ghi đè mảng MCP"
| dp | 4 pack mặc định, thiếu schema | cloud |
| tie | Hòa điểm rơi thẳng về code-build | security |
| mp | mcp_policy ghi đè nguyên mảng | database |
| rs | Rust nhúng 4 pack và ghi đè | backend |
| dp > tie | |
| tie > mp | |
| mp > rs | |

Trong `scripts/tdq_domains.py`, `scripts/mcp_policy.py` và `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, việc thêm server tin cậy làm mất danh sách gốc còn pack mới chưa được validate kiểu dữ liệu.

@workflow id=domains-mcp-after title="Sau: 8 pack mặc định, priority tie-break và append MCP"
| dp | 8 pack mặc định kèm schema check | cloud |
| tie | Priority giải hòa, giữ 4 pack gốc | security |
| mp | mcp_policy append_* + 6 preset | database |
| rs | Rust đồng bộ 8 pack và append_* | backend |
| dp > tie | |
| tie > mp | |
| mp > rs | |

Bốn gói mới (`security`, `devops`, `designer`, `cto`) tách hẳn từ khóa khỏi 4 gói gốc; khóa `append_*` và lệnh `preset` giúp mở rộng MCP ngoài không mất server mặc định.

## 2. Che Khóa Bí Mật, Cảnh báo Chèn Lệnh & Bàn Giao Subagent {#safety-and-handoff}

@workflow id=safety-before title="Trước: Tóm tắt CCR lộ khóa và subagent_stop bỏ qua handoff lỗi"
| ccr | tdq_ccr xuất thô chưa che khóa | database |
| rustc | Rust storage.rs ghi .txt thô | backend |
| pi | Chưa quét chèn lệnh dữ liệu ngoài | security |
| sub | subagent_stop chỉ log _info lỗi | cloud |
| ccr > rustc | |
| rustc > pi | |
| pi > sub | |

`scripts/tdq_ccr.py`, `scripts/setup_status.py`, `hooks/rust/tdq-dispatch/src/storage.rs` và `hooks/scripts/subagent_stop.py` chưa kiểm tra toàn diện secret/JSON/JWT hay tự cảnh báo khi bàn giao trợ lý thiếu bằng chứng.

@workflow id=safety-after title="Sau: Quét trước che sau, giữ .raw gốc và tự ghi Blackboard"
| ccr | tdq_ccr giữ .raw, che stdout | database |
| rustc | Rust storage.rs che khóa .txt | backend |
| pi | 4 regex + input_redaction_mismatch | security |
| sub | subagent_stop ghi Blackboard + nhắc | cloud |
| ccr > rustc | |
| rustc > pi | |
| pi > sub | |

Nguyên tắc bất biến: luôn giữ byte gốc `.raw` SHA-256 lossless ở Python, quét Prompt Injection trên văn bản gốc trước khi che khóa và không tạo thêm mã AGY ngoài 23 mã hiện hành.
