# Kiến trúc TDQ Workflow — Trước (v0.111.0) vs Sau (AGY-Native v2.0.0) {#spec-ba-agy-native-v2}

@meta locale=en

So sánh trực quan luồng xử lý, bề mặt ngữ cảnh và lớp hook trước và sau khi chuyển sang AGY-Native v2.0.0.

## 1. Luồng xử lý & Lớp Hook — Trước (v0.111.0) {#truoc-v0111}

@workflow id=before-v0111-flow title="v0.111.0: 19 KB luật lặp, 12 hook qua Node, 31 chốt Rust + 33 Python"
| b1 | GEMINI.md 8.4 KB + AGENTS.md 4.1 KB + 12 skills | frontend |
| b2 | Mọi prompt qua tdq-intake + 12 hook qua Node | messagebus |
| b3 | PreToolUse 7 matcher + MCP Quarantine chặn lẻ | security |
| b4 | PostToolUse + Pre/PostInvocation + 209 file đa-host | backend |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Hiện trạng có thuế thủ tục lớn trên việc nhỏ và độ trễ tích lũy trên Windows.

## 2. Luồng xử lý & Lớp Hook — Sau (AGY-Native v2.0.0) {#sau-v200}

@workflow id=after-v200-flow title="v2.0.0: 1.8 KB tĩnh, Fast Path 0 thủ tục, O(1) Rust Hook + Native Ask/Overwrite"
| a1 | AGENTS.md 1.8 KB tĩnh + 5 skills + 4 agents | frontend |
| a2 | Fast Path <=2 file <=30 LOC: 0 CLI, 0 state | backend |
| a3 | Deep Path: giữ đủ Spec -> Plan -> QC -> Archify | cloud |
| a4 | 3 matcher PreToolUse O(1) + Ask/Overwrite + Stop Deep | security |
| a1 > a2 | |
| a1 > a3 | |
| a2 > a4 | |
| a3 > a4 | |

Bỏ 100% đa-host, xóa Node launcher và giữ trọn chất lượng Deep Path cho việc lớn.
