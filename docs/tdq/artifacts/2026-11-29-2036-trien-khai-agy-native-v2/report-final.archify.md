# Báo cáo Triển khai TDQ-AGY Native v2.0.0 {#report-agy-native-v2}

@meta locale=en

Đã hoàn tất chuyển đổi sang **AGY-Native v2.0.0** thuần Antigravity và cài sống trên máy này với kết quả QC ultra PASS 100%.

## 1. Hiện trạng Trước (v0.111.0) {#truoc-v0111}

@workflow id=before-v0111-measured title="v0.111.0: 19,160 B always-on, 271.77 ms SessionStart, 72.71 ms PreToolUse"
| b1 | Always-on 19,160 B (GEMINI 8.4 KB + 12 skills) | frontend |
| b2 | 12 hooks qua Node.exe: PreToolUse 72.71 ms | messagebus |
| b3 | SessionStart idle 271.77 ms (bơm 685 B) | security |
| b4 | Plugin 319 tệp (58 .pyc) + đa-host legacy | backend |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Phiên bản cũ có độ trễ lớn trên Windows và chặn cứng MCP ngoài ở mức từng tool.

## 2. Kết quả Sau (AGY-Native v2.0.0) {#sau-v200}

@workflow id=after-v200-measured title="v2.0.0: 3,128 B always-on (-83.7%), 6.72 ms SessionStart (-97.5%), 6.77 ms PreToolUse (-90.7%)"
| a1 | Always-on 3,128 B (AGENTS 2.2 KB · 5 skills · 4 agents) | frontend |
| a2 | 5 hooks trực tiếp Rust 2.0.0: PreToolUse 6.77 ms | backend |
| a3 | SessionStart & Stop idle 6.50–6.72 ms trả {} | cloud |
| a4 | Plugin 89 tệp (0 .pyc) · RTK + Graphify/CCR/VisionDiff · MCP ask | security |
| a1 > a2 | |
| a1 > a3 | |
| a2 > a4 | |
| a3 > a4 | |

Bản cài sống đạt `tdq_simulate_verify` PASS 6 tầng, `agy plugin validate` 0 findings và 2,928/2,928 pytest xanh.
