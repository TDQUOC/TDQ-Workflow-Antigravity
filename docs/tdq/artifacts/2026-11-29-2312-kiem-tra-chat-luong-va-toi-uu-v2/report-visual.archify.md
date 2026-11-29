# Kiểm toán Chất lượng & Tối ưu TDQ-Workflow-Antigravity v2.0.0 {#audit-v2-overview}

@meta locale=en

Tổng hợp kết quả kiểm toán 1 vòng trên 3 lớp theo 4 trục: Runtime/Rust/MCP, Đồng bộ/Tham chiếu chết, AI Harness/UX Cổng duyệt, và Tests/Hiệu năng.

## 1. Bản đồ điểm nghẽn & Lệch đồng bộ 3 lớp (Hiện trạng) {#audit-current-gaps}

@workflow id=wf-audit-gaps title="4 nhóm phát hiện chính trên TDQ-Workflow-Antigravity v2.0.0"
| l1 | Repo: bin 0.111.0 + 52 script trùng + pytest.ini | frontend |
| l2 | Plugin: non-Win 0.111.0 + 17 link gãy + UX duyệt | backend |
| l3 | Runtime: RTK $env/2>&1 + MCP split-brain + Stop [>] | security |
| l4 | AI & Perf: timing 2.1s + ref 99% trần + stale | cloud |
| l1 > l2 | |
| l2 > l3 | |
| l3 > l4 | |

Mọi phát hiện được neo bằng chứng từ 4 luồng đọc độc lập và phản biện Red-Team (`QC-I1..I4`).

## 2. Lộ trình khắc phục 3 đợt (Đích khuyến nghị) {#audit-fix-roadmap}

@workflow id=wf-fix-waves title="Lộ trình 3 đợt: Vá P0 & UX -> Đồng bộ 3 lớp -> Tối ưu AI & Hiệu năng"
| w1 | Đợt 1 (P0 + UX): non-Win bin, RTK, UX duyệt, Stop | security |
| w2 | Đợt 2 (P1 Parity): MCP v2, hooks, dead refs, CI | backend |
| w3 | Đợt 3 (OPT): reference <75%, flash, timing, Caveman | cloud |
| w1 > w2 | |
| w2 > w3 | |

Tách 3 đợt giúp xử lý ngay lỗi gãy luồng trước khi tối ưu hiệu năng và ngữ cảnh AI.
