# Thiết kế Trước và Sau — Tối ưu hóa Rust và toàn hệ thống TDQ-Workflow {#spec-toi-uu-rust-he-thong}

@meta locale=en

So sánh kiến trúc hiện tại và thiết kế mục tiêu cho đợt nâng cấp đồng bộ Python, Rust multi-call `tdq-dispatch`, dual-host Antigravity và Claude Code cùng quy trình CI 4 nền tảng.

## 1. Tầng Hook Antigravity & Claude Code (Gỡ Node, Cắt Cold-Path, Dual-Host) {#hooks-before-after}

@workflow id=hooks-before title="Trước: Thuế Node +62 ms, 19 DelegatePython, 14 Regex lạnh và Claude 100% Python"
| agy | AGY gọi node launcher (+62 ms) | cloud |
| rst | tdq-dispatch biên dịch 14-15 Regex lạnh | backend |
| rtk | Bẫy RTK đẩy git status thành 198,8 ms | security |
| cc | Claude Code chạy 3 Python mỗi Bash (374 ms) | database |
| agy > rst | |
| rst > rtk | |
| rtk > cc | |

Hiện tại mọi hook Antigravity đều bị chậm thêm 61 đến 64 ms từ lớp bọc Node. Các lệnh phổ biến như git và pytest rơi vào chuỗi 3 tiến trình. Phía Claude Code chưa đi qua Rust.

@workflow id=hooks-after title="Sau: Gọi thẳng binary Rust, Zero-Regex-Waste và 1 lõi cho cả 2 host"
| agy | AGY gọi thẳng binary cục bộ (~7,4 ms) | cloud |
| rst | Byte-prefix guard + InvocationContext (~0,5 ms) | backend |
| rtk | RTK, read_gate, lsp, subagent, Stop trong Rust | security |
| cc | Claude Code dùng --host claude (1 Rust ~15 ms) | database |
| agy > rst | |
| rst > rtk | |
| rtk > cc | |

Trình cài đặt smoke-test binary rồi bỏ lớp bọc Node cục bộ. Rust bổ sung bộ xuất JSON chuẩn cho Claude Code kèm đường thoát Python 100% khi tắt hoặc thiếu binary.

## 2. Tầng CLI Python, Lịch sử Timing & Đóng gói 4 Nền tảng {#cli-ci-before-after}

@workflow id=cli-ci-before title="Trước: Timing 23,7s (57 MB), Shadow Walk 100 ms và Lệch 9 Commit Binary"
| tm | tdq_timing quét 6.429 tệp AGY (23,7s) | database |
| py | state get 206 ms, i18n 635 ms, test 2,69s | backend |
| ci | CI thiếu cache, thiếu darwin-x64, lệch 9 commit | security |
| mn | Nhánh main 0 binary, chạm trần 161/161 tệp | cloud |
| tm > py | |
| py > ci | |
| ci > mn | |

Bốn lỗi thuật toán Python làm phình timing.jsonl lên 57 MB và tốn 23,7 giây. Quy trình đóng gói chỉ soát 4 byte magic nên không phát hiện bản Linux và macOS đã lỗi thời.

@workflow id=cli-ci-after title="Sau: Vá thuật toán Python, 8 lệnh CLI Rust đa năng và Khóa CI 4 OS"
| tm | Lọc mtime + nén timing.jsonl < 1 MB (< 0,5s) | database |
| py | 8 lệnh cli Rust + shim Python + cache AST | backend |
| ci | CI 4 OS + Cargo cache + pytest parity + khóa version | security |
| mn | Nhánh main đóng gói bin/ kèm ngân sách minh bạch | cloud |
| tm > py | |
| py > ci | |
| ci > mn | |

Giữ nguyên 13 script điều phối và ghi trạng thái ở Python để tránh lệch luật. Một binary đa lệnh `tdq-dispatch` phục vụ cả hook lẫn 8 lệnh CLI nóng trên cả 2 host.
