# Điều tra lỗi duyệt UI, lệch kênh hỏi và độ trễ xử lý {#report-loi-duyet-ui-va-cham}

@meta locale=en

Phân tích gốc rễ lỗi chặn `ask_question`, kiểm toán độ vênh UI với chat và đo định lượng 26 khâu độ trễ.

## 1. Trục 1 và 2 — Lỗi `ask_question` ở gate & Giải pháp UI 100% {#ui-gate-rca}

@workflow id=ui-before title="Trước: Antigravity tước trường result nên PostToolUse rớt empty_qa và ép về chat"
| b1 | PreToolUse cho ask_question chạy | frontend |
| b2 | PostToolUse thiếu trường result | backend |
| b3 | parse_response_value rớt empty_qa im lặng | security |
| b4 | Gate chặn và đẩy về chat | external |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Antigravity vẫn bắn `PostToolUse`, nhưng tước bỏ câu trả lời khiến mọi cổng duyệt bị hụt tín hiệu.

@workflow id=ui-after title="Phương án 1: Lưu câu hỏi ở PreToolUse và giải mã GENERIC từ transcript"
| a1 | PreToolUse lưu câu hỏi pending | frontend |
| a2 | IDE ghi bước GENERIC vào transcript | backend |
| a3 | Cầu nối kiểm đủ 4 guard | security |
| a4 | Cấp quyền UI 100% và fallback CLI | external |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Phương án giữ trọn 4 lớp chống giả mạo và đưa toàn bộ cổng duyệt về `ask_question`.

## 2. Trục 3 — Tách chờ người dùng và 5 nút thắt độ trễ {#latency-audit}

@workflow id=lat-causes title="Phân rã 207 request và 26 khâu benchmark N=5 trên sandbox"
| l1 | Chờ gate chiếm 65% đến 88% | frontend |
| l2 | Bộ test 5136 ca chiếm 35%–45% | backend |
| l3 | Đa wave và build 3 OS 30%–40% | cloud |
| l4 | archify-hash và wrapper tốn 10%–18% | database |
| l1 > l2 | |
| l2 > l3 | |
| l3 > l4 | |

Điều tra thuần không chậm, độ trễ máy thật dồn ở kiểm thử lớn, build và quét thừa thư mục.

@workflow id=qc-escalate title="Đầu ra QC-I1..I4: 25 bằng chứng, 13 unit test xanh và gói escalate-to-build"
| q1 | Sổ 25 EV và 130 file:line | security |
| q2 | 13 ca pytest bench_latency xanh | backend |
| q3 | Đóng gói bảng Chạm 11 vùng | messagebus |
| q4 | Sẵn sàng escalate-to-build hoặc đóng nhánh | external |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Toàn bộ kết quả chỉ chạm vùng tài liệu và sẵn sàng chuyển thẳng sang sửa mã.
