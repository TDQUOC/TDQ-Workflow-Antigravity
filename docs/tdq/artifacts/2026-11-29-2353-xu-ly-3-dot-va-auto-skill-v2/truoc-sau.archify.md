# Kiến trúc TDQ v2.0.0 — Trước Audit vs Sau Vá 3 Đợt & Auto-Skill {#spec-ba-3dot-autoskill}

@meta locale=en

So sánh trực quan quy trình duyệt, tự động phát hiện skill, lớp hook Rust và kiến trúc đồng bộ trước và sau đợt xử lý.

## 1. Hiện trạng sau Audit v2.0.0 (Trước) {#truoc-audit}

@workflow id=before-audit-flow title="Trước: popup che Spec, skill quét ~/.claude, Linux/macOS kẹt 0.111.0"
| b1 | 1-Turn Approval: ask_question che nội dung Spec/Plan | frontend |
| b2 | skill_inventory quét ~/.claude, thiếu 16 built-in | messagebus |
| b3 | Linux/macOS 0.111.0 + RTK gãy $env/2>&1 + Stop [>] | security |
| b4 | 52 script trùng + 14 file chết + timing 2.1s–3.5s | backend |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Hiện trạng tồn tại `29` lỗi kiểm toán (`3` P0) và chưa tự động gợi ý các skill Antigravity đã cài.

## 2. Thiết kế Sau Vá 3 Đợt & Auto-Skill (Sau) {#sau-xu-ly}

@workflow id=after-v200plus-flow title="Sau: Duyệt Chat Turn (0 Popup), Auto-Skill AGY, 3-OS 2.0.0 & SSOT Parity"
| a1 | Chat Turn Duyệt: in đủ Spec/Plan/Report, 0 popup | frontend |
| a2 | Auto-Skill 4 gốc AGY + --match + description chuẩn | cloud |
| a3 | 3-OS 2.0.0 (Win + SSH Linux/macOS) + RTK/Guard hợp nhất | security |
| a4 | SSOT scripts/ + Caveman Node ESM + timing <= 150 ms | backend |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Tất cả thay đổi được khóa bằng test `red -> green`, `pytest` ở root 0 lỗi và QC độc lập `ultra`.
