# Đề xuất tái thiết kế TDQ Workflow siêu nhanh riêng cho Antigravity {#report-tai-thiet-ke-agy-nhanh}

@meta locale=en

Báo cáo tổng hợp 65 bằng chứng nội bộ, nghiên cứu AI/Prompt 2025–2026 và phản biện Red-Team mức ultra.

## 1. Bốn gốc rễ gây chậm ở TDQ Workflow hiện tại {#bon-goc-re-gay-cham}

@workflow id=current-tdq-bottlenecks title="Thuế thủ tục, độ trễ hook Node, phình prompt 19-24 KB và 209 file đa-host"
| c1 | 18-55 CLI + 103-450 hook trên quick/full | backend |
| c2 | Chuỗi node launcher cộng +53-60 ms/hook | messagebus |
| c3 | 19.16 KB idle / 24.61 KB implement lặp 9 khối | database |
| c4 | 209/527 file đa-host xóa 100% + MCP chặn cứng | security |
| c1 > c2 | |
| c2 > c3 | |
| c3 > c4 | |

Trải nghiệm chậm 3–10× đến chủ yếu từ thuế vòng lặp thủ tục và nạp thừa ngữ cảnh.

## 2. Kiến trúc đích TDQ-AGY v2 (3 làn + Native Antigravity 2.0) {#kien-truc-agy-v2}

@workflow id=target-agy-v2-architecture title="Fast Path 0-overhead + Express 1 cổng + Deep Spec-Plan-QC-Archify"
| t1 | AGENTS.md tĩnh 1.8 KB giữ chuẩn KV-Cache | frontend |
| t2 | Fast Path <=2 file <=30 LOC: 0 CLI, 0 state | backend |
| t3 | Deep Path: 5 skills + 4 agents + Archify HTML | cloud |
| t4 | Hook O(1) theo OS: overwrite + ask + edit/stop | security |
| t1 > t2 | |
| t2 > t3 | |
| t3 > t4 | |

Tận dụng `glob`/`model_decision` rules, `tools:` allowlist, `Workspace: branch` và `PreToolUse` `ask`/`overwrite`.

## 3. Kiểm chứng mức ultra & Red-Team độc lập (8/8 lỗ hổng đã vá) {#ket-qua-qc-ultra}

@workflow id=ultra-redteam-qc title="65/65 bằng chứng khớp đĩa/URL, 8/8 phản biện Red-Team đã bù trừ, 0 file ngoài docs"
| q1 | QC-I1: 65/65 EV + 11 URL thật, 0 non-docs | database |
| q2 | QC-I2: 12/12 dòng mã & tài liệu AGY khớp đĩa | backend |
| q3 | QC-I3: Red-Team phát hiện 5C/3H -> vá đủ 8/8 | security |
| q4 | QC-I4: doc_lint 4 file exit 0 + Archify HTML | frontend |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Hoàn tất 4/4 DoD mà chưa sửa bất kỳ tệp mã nguồn nào ngoài thư mục `docs/`.
