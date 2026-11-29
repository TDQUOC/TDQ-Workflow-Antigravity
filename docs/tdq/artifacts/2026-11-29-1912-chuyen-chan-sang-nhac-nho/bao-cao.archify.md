# Báo cáo kiểm kê chặn cứng TDQ Workflow & Đề xuất chuyển sang nhắc nhở {#report-chuyen-chan-sang-nhac-nho}

@meta locale=en

Tổng hợp 94 bằng chứng xác minh từ Rust `tdq-dispatch`, Python fallback hooks, MCP Quarantine P0, cổng CLI và giao thức 3 host — đề xuất phương án `PA2` cân bằng, chưa thay đổi mã nguồn.

## 1. Hiện trạng trước request — Toàn cảnh các lớp chặn cứng {#hien-trang-chan-cung}

@workflow id=current-hard-blocks title="Hiện trạng phân tán 31 chốt Rust, 33 chốt Python, 9 cổng CLI và MCP Quarantine P0"
| b1 | 31 chốt Rust tdq-dispatch (29 PreToolUse, 2 Stop) | backend |
| b2 | 33 quy tắc Python fallback + 6 điểm drift Rust-Py | messagebus |
| b3 | MCP Quarantine P0 chặn lẻ từng tool ngoài 7 server | security |
| b4 | 9 nhóm cổng CLI + AGY PreToolUse thiếu sync remind | external |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Gốc rễ ma sát trên `haolt`: `mcp_quarantine_enabled=true` mặc định, phép giao `baseline_trusted & trusted` vô hiệu hóa cấu hình dự án, thiếu `--server` wildcard và dùng nhầm mã `[TDQ:READONLY]`.

## 2. Đề xuất sau request — Phương án khuyến nghị PA2 & Lộ trình 4 đợt {#de-xuat-pa2}

@workflow id=proposed-pa2-roadmap title="PA2 Cân bằng: Giữ chốt an toàn Tầng 1, hạ quy trình & MCP write sang reminder/instruct"
| p1 | Đợt 1: Sửa queue_remind_once đa host + AGY DecisionKind Ask | backend |
| p2 | Đợt 2: Tách MCP-POLICY, mặc định warn/user-trust theo server | security |
| p3 | Đợt 3: Hạ SEARCH/TICK/LSP/Stop sang guided + xóa 6 drift | messagebus |
| p4 | Đợt 4: Cập nhật kien-truc/reminder-codes + build binary Rust | cloud |
| p1 > p2 | |
| p2 > p3 | |
| p3 > p4 | |

So sánh đầy đủ 3 phương án (`PA1 Mềm toàn phần` · `PA2 Cân bằng giữ chốt tối thiểu` · `PA3 Chặn có lối thoát nhanh`) kèm phân tích rủi ro từng nhóm cổng theo `soul.md`.

## 3. Đã kiểm gì & Kết quả kiểm chứng QC-I1..I4 {#ket-qua-kiem-chung}

@workflow id=qc-verification-results title="Đối chiếu bằng chứng mức full: 94/94 khớp đĩa, 0 tệp ngoài docs/, doc_lint 0 lỗi"
| q1 | QC-I1: 94/94 EV hợp lệ, 70 trích dẫn, 0 non-docs | database |
| q2 | QC-I2: 16/16 mẫu đối chiếu dòng mã thực trên đĩa | backend |
| q3 | QC-I3: Phản biện rủi ro 4 nhóm + giới hạn 3 host | security |
| q4 | QC-I4: 100% nhãn Verified + doc_lint 4 file exit 0 | frontend |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Toàn bộ 4/4 hạng mục DoD đạt `PASS`; giữ nguyên 100% mã nguồn trong nhánh `docs/chuyen-chan-sang-nhac-nho` chờ người dùng chốt phương án và duyệt commit.
