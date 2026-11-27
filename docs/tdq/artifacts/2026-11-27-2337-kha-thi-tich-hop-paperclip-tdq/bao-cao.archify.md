# Đánh giá Khả thi Tích hợp Phần Tương thích Paperclip vào TDQ {#tich-hop-paperclip-tdq}

@meta locale=en

Phân tầng các cơ chế từ Paperclip và lộ trình Domain Pack để quyết định phạm vi mở một request nâng cấp an toàn cho TDQ Workflow.

## 1. Phân loại Ranh giới Trước và Sau Đề xuất {#before-after-scope}

@workflow id=paperclip-tdq-gaps title="Hiện trạng TDQ v0.108.0 và khoảng trống an toàn"
| dp | Domain Pack thiếu schema và ưu tiên | cloud |
| mp | mcp_policy ghi đè mảng khi cấu hình | database |
| cc | tdq_ccr xuất thô chưa che secret | security |
| ss | subagent_stop bỏ qua handoff lỗi | backend |
| dp > mp | |
| mp > cc | |
| cc > ss | |

Các module Python đã sẵn có nhưng thiếu lớp validate, chống chèn lệnh trên dữ liệu ngoài và tự ghi cảnh báo khi subagent giao bài lỗi.

@workflow id=paperclip-tdq-triage title="Phân nhóm 12 ứng viên theo ràng buộc 2a"
| g1 | Nhóm Tích hợp ngay: 5 mục Python | cloud |
| g2 | Nhóm Tách đợt: Rust và Marketplace | external |
| g3 | Nhóm Loại bỏ: DB Postgres, OpenRouter | database |
| g4 | Giữ nguyên v6, 23 mã AGY, 5049 test | security |
| g1 > g4 | |
| g2 > g4 | |
| g3 > g4 | |

Năm hạng mục thuần thư viện chuẩn Python đi thẳng vào một request nâng cấp mà không phải biên dịch lại Rust đa nền tảng.

## 2. Cấu trúc Request Feature Đề xuất {#proposed-build-waves}

@workflow id=proposed-feature-waves title="Sơ đồ Wave tách file sạch không trùng file nóng"
| t1 | W1: tdq_domains schema và priority | backend |
| t2 | W1: mcp_policy hợp nhất baseline | security |
| t3 | W1: subagent_stop Claim-vs-Proof | cloud |
| t4 | W1: tdq_ccr và mask_secrets mở rộng | database |
| w2 | W2: Đồng bộ AGY và chạy 5049 test | external |
| t1 > w2 | |
| t2 > w2 | |
| t3 > w2 | |
| t4 > w2 | |

Bốn nhiệm vụ Đợt 1 sửa trên các file hoàn toàn tách biệt, giữ nguyên tệp gốc .raw SHA-256 và không tạo file runtime mới.
