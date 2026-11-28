# Báo cáo Kết quả — Tối ưu hóa Rust và toàn hệ thống TDQ-Workflow {#report-toi-uu-rust-he-thong}

@meta locale=en

Tổng kết triển khai trọn bộ Nhóm 1, 2 và 3 trên toàn hệ thống TDQ-Workflow. Đợt nâng cấp vá Python lõi, hợp nhất binary Rust đa lệnh và kiểm định full trên 3 hệ điều hành.

## 1. Tầng Hook Dual-Host: Antigravity và Claude Code {#report-hooks-before-after}

@workflow id=report-hooks-before title="Trước: Bọc Node +62 ms, 19 cold-path, 14 Regex lạnh, Claude 17 lệnh Python"
| agy | AGY gọi node launcher (+62 ms mỗi hook) | cloud |
| rst | Rust chạy 14-15 Regex lạnh và đọc state 4 lần | backend |
| rtk | Lệnh git status rơi cold-path 198,8 ms | security |
| cc | Claude Code chạy 17 lệnh Python (3x/Bash = 374 ms) | database |
| agy > rst | |
| rst > rtk | |
| rtk > cc | |

Trước đợt nâng cấp, mọi hook Antigravity gánh thêm độ trễ khởi động Node và các lệnh phổ biến như `git`, `read_file` > 2 KB hay `Stop` đều rơi sang chuỗi Python. Host Claude Code chưa dùng Rust.

@workflow id=report-hooks-after title="Sau: Binary trực tiếp, 9 nhánh nóng Rust và --host claude dùng chung 1 lõi"
| agy | Installer smoke-test rồi gọi thẳng binary Rust | cloud |
| rst | Byte-prefix + obfuscation guard + InvocationContext | backend |
| rtk | RTK hot 54 ms, read/lsp/subagent/Stop thuần Rust | security |
| cc | Claude Code 16 mục qua --host claude + fallback Python | database |
| agy > rst | |
| rst > rtk | |
| rtk > cc | |

Sau nâng cấp, 23 mã AGY đạt Golden Parity 59/59 và benchmark độ trễ đạt chuẩn. Kiểm toán bảo mật độc lập xác nhận 0 lỗ hổng Cao và Trung bình.

## 2. Tầng CLI Python, Timing và Chuỗi Phát Hành 3/4 OS {#report-cli-ci-before-after}

@workflow id=report-cli-before title="Trước: Timing 23,7s (57 MB), Shadow Walk 100 ms, Lệch 9 Commit Binary"
| tm | tdq_timing quét trùng thư mục chunks (23,7s) | database |
| py | tdq_state 206 ms, i18n 635 ms, tdq_test 2,69s | backend |
| ci | CI thiếu cache và parity, chỉ soi 4 byte magic | security |
| mn | Nhánh main 0 binary, 290 tệp lock/tmp mồ côi | cloud |
| tm > py | |
| py > ci | |
| ci > mn | |

Lịch sử `timing.jsonl` phình 55 MB do lưu mảng nguồn bị loại và `_walk_jsonl` quét trùng các bản sao chunks. Quy trình đóng gói không khóa version binary giữa các hệ điều hành.

@workflow id=report-cli-after title="Sau: Timing 0,99s (0,52 MB), 8 Lệnh CLI Rust (7 ms) và 3/4 OS Build Thật"
| tm | Nén timing.jsonl 0,52 MB (201/201 dòng) · show 0,99s | database |
| py | 8 lệnh cli Rust (6,9-9,9 ms) + 7 shim Python + AST cache | backend |
| ci | CI 4 OS + Cargo cache + strict version lock + permissions | security |
| mn | Đóng gói bin/ fail-closed + 3/4 OS build thật (53/53 test) | cloud |
| tm > py | |
| py > ci | |
| ci > mn | |

Trọn bộ kiểm thử `tdq_test.py tron-bo` đạt 5.121 passed, 37 skipped, 0 failed và `smoke-e2e --changed` đạt 428/428 PASS; riêng mục `darwin-x64` chờ GitHub Actions CI khi push.
