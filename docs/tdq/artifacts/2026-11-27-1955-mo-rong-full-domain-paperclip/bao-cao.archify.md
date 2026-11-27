# Mở rộng TDQ sang Full 12 Vai trò Paperclip {#mo-rong-full-paperclip}

@meta locale=en

Đánh giá khả thi, phân tầng 3 nhóm cho đủ 12 vai trò Paperclip và lộ trình mở rộng an toàn cho TDQ Workflow.

## 1. Phân tầng 12 Vai trò Paperclip vào TDQ {#tiering-12-roles}

@workflow id=paperclip-12-before title="Hiện trạng: TDQ mới phủ 4 pack kỹ thuật quanh code"
| four | 4 Pack TDQ mặc định | cloud |
| gap | Chưa có Design, CMO, CFO, DevOps | database |
| tie | Hòa điểm rơi về code-build | security |
| rust | Rust nhúng tĩnh 4 pack | backend |
| four > gap | |
| gap > tie | |
| tie > rust | |

TDQ đã có cơ chế nạp động `docs/tdq/domains/` ở cả Python và Rust, nhưng thiếu schema kiểm pack và dễ hòa điểm khi vượt quá 4 pack.

@workflow id=paperclip-12-after title="Đề xuất: Phân 3 nhóm mở rộng theo năng lực thực"
| t1 | Nhóm 1 (6): Mở sạch trên TDQ | cloud |
| t2 | Nhóm 2 (4): Ghép Skill/MCP ngoài | database |
| t3 | Nhóm 3 (2): Giữ ngoài qua Bridge | external |
| guard | mcp_policy + Schema + Priority | security |
| t1 > guard | |
| t2 > guard | |
| t3 > guard | |

Sáu vai trò kỹ thuật mở sạch ngay; bốn vai trò chuyên môn ghép plugin Marketplace dưới `mcp_policy.py`; `ceo` giữ ở Paperclip qua `tdq_paperclip_bridge.py`.

## 2. Lộ trình Nâng cấp 3 Pha An toàn {#upgrade-roadmap}

@workflow id=paperclip-roadmap title="Lộ trình 3 pha giữ nguyên schema v6 và 23 mã cổng"
| pa | Pha A: Schema + giải hòa điểm | backend |
| pb | Pha B: Security & DevOps động | cloud |
| pc | Pha C: Designer, CMO, CFO + MCP | database |
| br | Giữ CEO ở Paperclip Bridge | external |
| pa > pb | |
| pb > pc | |
| pc > br | |

Gia cố `_read_pack_file` và `_select_best_pack` trước giúp tránh rơi nhầm sang `code-build` khi tăng số pack lên 12.
