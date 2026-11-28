# Báo cáo Nghiên cứu — Tích hợp thêm vào Rust cho TDQ-Workflow {#report-research-rust-tdq}

@meta locale=en

Báo cáo tổng kết khảo sát định lượng chỉ đọc trên nhánh `docs/research-toi-uu-rust-tdq`, phủ kín tầng hook đa host (Google Antigravity và Claude Code), hồ sơ nội bộ crate `tdq-dispatch`, 82 script CLI Python, cùng bài toán đóng gói binary đa nền tảng và ranh giới giữ lại ở Python.

## 1. Trước và Sau Request (Hiện trạng vs Kiến trúc đề xuất) {#before-after-flow}

@workflow id=report-before title="Trước request: 3 tiến trình nối tiếp, bẫy RTK, 4 lỗi Python và lệch binary chéo OS"
| h0 | Antigravity: Node launcher (+62 ms) | cloud |
| r0 | tdq-dispatch: 14-15 Regex lạnh & 19 DelegatePython | backend |
| c0 | Claude Code: 17 Python hooks (3x/Bash = 374 ms) | security |
| p0 | CLI Python: timing 23.7s, state 206ms, i18n 635ms | database |
| h0 > r0 | |
| r0 > c0 | |
| c0 > p0 | |

Trước nghiên cứu, mọi hook trên Antigravity phải chịu thuế cố định 61 đến 64 ms từ lớp bọc Node.js; bẫy lọc RTK đẩy lệnh shell thường xuyên như git status thành chuỗi 3 tiến trình chậm gấp 13 lần (198,8 ms); mỗi lệnh run_command nội bộ Rust biên dịch lạnh 14 đến 15 Unicode Regex; 2 binary Linux và macOS tụt sau bản Windows 9 commit bảo mật (thiếu hẳn darwin-x64); và lệnh tdq_timing.py show tốn 23,68 giây do 4 lỗi thuật toán Python quét 6.429 tệp Antigravity (1,06 GB) rồi bác bỏ sạch.

@workflow id=report-after title="Kiến trúc đề xuất: Giỏ 0 (Vá Python + Gỡ Node + CI) → Giỏ 1-2 (1 Multi-call Binary) + Giữ 13 script Python"
| g0 | Giỏ 0: Vá 4 lỗi Python + Gỡ Node + Khóa CI 4 OS | security |
| g1 | Giỏ 1: RTK Rust + Zero-Regex-Waste + state-get (<12ms) | backend |
| g2 | Giỏ 2: --host claude + i18n/CCR/archify-hash (<40ms) | cloud |
| py | Ranh giới Python: Giữ 13 script lõi (40% LOC, 240 commits) | database |
| g0 > g1 | |
| g1 > g2 | |
| g2 > py | |

Lộ trình đề xuất đi từ tiền đề 0 dòng Rust mới (Giỏ 0: cắt 23,5 giây timing, cắt 62 ms trên mọi hook AGY, khóa version 4/4 binary trên CI), tiếp đến Giỏ 1–2 xây trên Cargo Workspace (tdq-core + tdq-dispatch) xuất 1 multi-call binary duy nhất mỗi OS (~9,6–12,8 MB cho 4 OS so với ~18–23 MB nếu tách 2 binary) kèm Python shim fallback 100%, và giữ vĩnh viễn 13 script điều phối, git, setup, template, ghi state ở Python.

## 2. Đã Kiểm & Đo Gì (4 Trục Song Song + cProfile) {#what-was-tested}

@workflow id=report-testing title="4 mũi điều tra độc lập & phương pháp đo chuẩn hóa trên Windows x64"
| a1 | Trục 1 (T1.1): 19 DelegatePython & 20+ benchmark hook | cloud |
| a2 | Trục 2 (T1.2): 39 OnceLock Regex & đối chứng 15 lượt | backend |
| a3 | Trục 3 (T1.3): 82 CLI, 26 benchmark & cProfile 76M calls | database |
| a4 | Trục 4 (T1.4): CI 4 OS, PE/ELF, 161/161 main & 13 script PY | security |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Toàn bộ dữ liệu đo được thực hiện chỉ đọc trên Windows x64 theo chuẩn 1 lượt làm nóng cộng trung vị tối thiểu 5 đến 15 lượt đo (3 lượt kèm cProfile cho tdq_timing.py show), đối chứng song sinh để cô lập chi phí biên dịch Regex với I/O đĩa, và dùng Rust LSP find_references xác minh toàn bộ tham chiếu RouteOutcome và get_runtime_dir.

## 3. Kết Quả Kiểm Định QC-I1..I4 & Giới Hạn {#test-results-limits}

@workflow id=report-results title="Kết quả kiểm chứng mức full (QC-I1..I4 + doc_lint + Meta-Gate)"
| q1 | QC-I1/I2: 52/52 [EV-xxx] hợp lệ 100% file:line trên đĩa | security |
| q2 | bench-cli.json: 26/26 kịch bản đo đủ median/min/max | database |
| q3 | QC-I3/I4: Phản biện 5 rủi ro + gắn nhãn Verified/Inferred | backend |
| q4 | doc_lint PASS · Archify verify PASS · 0 file sửa ngoài docs/ | cloud |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Tất cả 6 hạng mục DoD (Q1–Q6) ở mức full đạt PASS không lỗi; 0 tệp mã nguồn sản phẩm ngoài thư mục docs/ bị chỉnh sửa. Giới hạn ghi nhận minh bạch: phép đo latency thực hiện trên 1 máy Windows x64 (hệ số tăng tốc macOS/Linux và ước tính số lượt gọi mỗi request mang nhãn Inferred), và request mở qua cổng bỏ qua LSP bậc 8 với Rust LSP được bật sống trực tiếp trong phiên.
