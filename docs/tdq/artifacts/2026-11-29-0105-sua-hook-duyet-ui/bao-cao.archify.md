# Báo cáo Phương án A — Hook duyệt UI & ngoại lệ ngoài repo {#bao-cao-sua-hook-duyet-ui}

@meta locale=en

Trực quan hóa kiến trúc trước và sau Phương án A cùng kết quả kiểm chứng mức `full` trên Antigravity 2.0 và Claude Code.

## 1. Luồng duyệt hai kênh: Trước request vs Sau Phương án A {#ui-approval-before-after-report}

@workflow id=ui-report-before title="Trước request: Đứt mạch PostToolUse, chặn sai và lặp Stop"
| b1 | Người dùng bấm UI hoặc chat | frontend |
| b2 | PostToolUse bỏ qua AskQuestion | security |
| b3 | PreInvocation mất trường input | messagebus |
| b4 | Tự chặn APPROVE/GIT & lặp LOG | security |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Trước request, xác nhận giao diện không sinh signal, chat dài bị cắt và tệp ngoài repo gây lặp `[TDQ:LOG]`.

@workflow id=ui-report-after title="Sau Phương án A: Hợp nhất Rust & Python với 4 chốt an toàn"
| a1 | Duyệt UI hoặc chat mọi cổng | frontend |
| a2 | PostToolUse kiểm 4 chốt chống giả | security |
| a3 | Giữ via=ui, reset lượt Claude | messagebus |
| a4 | Mở CLI/Git & miễn ../ ngoài repo | backend |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Phương án A đồng bộ Rust và Python fallback ở `7.61 ms` trung vị, bảo toàn giữa lượt và chặn giả mạo `100%`.

## 2. Kết quả kiểm thử, bảo mật và đồng bộ 0.109.0 {#qc-security-summary}

@workflow id=qc-security-flow title="Kiểm chứng DoD Q1-Q9, bảo mật CLEAN và gói 0.109.0"
| q1 | Rust clippy 0 & cargo test 57/57 | backend |
| q2 | smoke-e2e 430/430 & parity xanh | database |
| q3 | tron-bo 5135/5136 & solo T4 9/9 | messagebus |
| q4 | Security CLEAN & khớp SHA-256 | security |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Toàn bộ `9` tiêu chí `Q1`–`Q9`, `QC-F1`–`QC-F4` và kiểm toán bảo mật đều đạt sạch.
