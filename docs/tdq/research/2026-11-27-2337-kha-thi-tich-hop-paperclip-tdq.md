# HỒ SƠ WEB RESEARCH — Cập nhật Paperclip sau 2026-11-17, Hệ sinh thái Antigravity & Agent Marketplace

Ngày truy cập: `2026-11-28T01:15+07:00` · Mã yêu cầu: `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq` · Work kind: `investigate`
Mục tiêu (`3a`): Kiểm chứng xem kho `paperclipai/paperclip` trên GitHub có phát hành hay cơ chế mới nào sau bản clone local ngày `2026-11-17` (`9c776cdf39`) không, đồng thời rà chuẩn MCP/Skills của Google Antigravity và các plugin có sẵn trên Agent Marketplace để tránh tự code lại công cụ đã có.

---

## 1. Cập nhật mới nhất của `paperclipai/paperclip` (tính tới `2026-11-28`)

- **Kết quả tra cứu (`search_web` trên `github.com` và `paperclip.ing`):** Bản phát hành stable mới nhất được ghi nhận là **`v2026.1117.0` (`November 17, 2026`, `1,586` commit)** — **trùng khớp ngày với bản clone local hiện tại (`9c776cdf39`, `2026-11-17`)**. Trước đó là `v2026.1106.0` (`2026-11-06`, đưa `Prompt Injection Prevention` bằng OpenRouter, `GitHub Copilot` harness và đồng bộ skill tự động vào bản chính).
- **Những thay đổi lớn có mặt từ `v2026.1106.0` – `v2026.1117.0` và mức liên quan tới TDQ:**

| Mảng trong Paperclip | Nội dung cập nhật tới `v2026.1117.0` | Giá trị cho bài toán tích hợp vào TDQ |
|---|---|---|
| **Bố cục Coordinator & Agent Chat + Compacting UI** | Chuyển Coordinator làm mặc định; hiển thị inline diff/subagent; thêm nút compact ngữ cảnh 1 chạm và chuyển run log ra khỏi PostgreSQL. | **TDQ đã có sẵn cơ chế lõi:** `tdq_ccr.py` + `strategic_compact_gate.py` lo compact mất ít token ngay ở tầng CLI; phần Web UI/Chat thuộc host khác, không mang về TDQ CLI. |
| **Prompt Injection Prevention (`v2026.1106.0`)** | Chặn kết quả MCP/Google Workspace độc hại: tầng 1 dùng 4 regex nội bộ (`tool-content-guards.ts`), tầng 2 gọi OpenRouter model, kèm kiểm tra `input_redaction_mismatch`. | **Đáng chọn lọc:** Lõi regex + cơ chế bất biến `input_redaction_mismatch` thuần stdlib tích hợp sạch vào `tdq_ccr.py`; bỏ tầng OpenRouter & PostgreSQL accounting. |
| **Connectors (`1Password`, `Supabase`, `Vercel`, `Google Workspace` read)** | Cho phép plugin mở rộng danh mục kết nối REST/Secrets thay vì viết adapter riêng trong lõi. | **Đã khớp mô hình `Pha C`:** TDQ dùng `mcp_policy.py` (`docs/tdq/mcp-policy.json`) + plugin Marketplace thay vì code connector vào lõi TDQ. |
| **Task Watchdog & Silent Run Watchdog** | Đẩy cơ chế giám sát nhánh dừng (`stop fingerprint` + thẩm định bằng chứng thay vì tin "done" suông) và phát hiện tiến trình im lặng. | **Tách đôi:** Bỏ daemon DB; chỉ mang logic **Claim-vs-Proof** nhẹ vào `subagent_stop.py` / `tdq_team.py check`. |

---

## 2. Đối chiếu hệ sinh thái Google Antigravity (`2026`)

- **Xu hướng kiến trúc chính thức (`antigravity.google`):** Antigravity tập trung giải quyết bài toán quá tải ngữ cảnh (*Context Saturation / Tool Bloat*) bằng **Progressive Disclosure** thông qua:
  - `AGENTS.md` và `.agents/rules/` kích hoạt chọn lọc theo pha/glob.
  - `SKILL.md` chỉ nạp metadata nhẹ ở đầu phiên, chỉ nạp phần thân và `references/` khi tác vụ khớp mô tả.
  - `MCP` là chuẩn kết nối dịch vụ ngoài thay vì viết tích hợp cứng vào lõi workflow.
- **Nhận định tương thích với TDQ `v0.108.0`:** TDQ đang đi đúng chuẩn kiến trúc này (`two-tier rules`, `token-budget.json`, `SKILL.md` gọn và `mcp_policy.py`). Việc mở rộng bằng `docs/tdq/domains/*.json` + cấu hình `docs/tdq/mcp-policy.json` vừa hợp chuẩn Antigravity vừa tránh phình ngữ cảnh khi chưa mở yêu cầu chuyên ngành.

---

## 3. Rà soát Agent Marketplace (`search_marketplace`, truy cập `2026-11-28`)

Kết quả tra cứu trực tiếp trên danh mục plugin Antigravity ở phiên hiện tại cho thấy các năng lực bảo mật, đánh giá và vận hành chuyên sâu **đã có plugin đối tác sẵn sàng**:

| Plugin ID (Marketplace) | Chức năng chính | Ý nghĩa với đề xuất tích hợp TDQ |
|---|---|---|
| `antigravity-plugins-partners/plugin/sonarqube` | Quét bug, lỗ hổng bảo mật và **secret bị lộ** ngay trong vòng lặp code (`7,500+` rule). | Không cần xây bộ quét code/secret nặng kiểu SAST vào TDQ; TDQ chỉ lo che khóa ở log/`tdq_ccr.py`. |
| `antigravity-plugins-partners/plugin/orca-security` | Tra cứu cảnh báo cloud, lỗ hổng CVE và tư thế tuân thủ qua MCP. | Bổ sung tự nhiên cho Domain Pack `security` / `devops` ở `Pha B–C` qua `mcp_policy.py`. |
| `antigravity-plugins-partners/plugin/harness-antigravity` | Chạy và gỡ lỗi pipeline CI/CD, triển khai và rà phát hiện bảo mật. | Ghép được cho vai trò `devops` mà không cần nhúng runner CI vào TDQ. |
| `antigravity-plugins-partners/plugin/arize-skills` | Truy vết trace, tập dữ liệu, **evals** và tối ưu prompt qua MCP. | Bổ sung tốt khi team muốn tracing/eval sâu; giữ `tdq_skill_eval.py` của TDQ gọn nhẹ opt-in. |
| `antigravity-plugins-partners/plugin/semrush` / `pandadoc` | Nghiên cứu SEO/competitor live; tạo và theo dõi hợp đồng/tài liệu e-sign. | Phục vụ nhóm vai trò phi kỹ thuật (`cmo`, `pm`/ops) qua MCP ngoài theo `Pha C`. |

*(Lưu ý: Không tự ý cài bất kỳ plugin nào ở trên trong phạm vi request nghiên cứu `investigate`.)*

---

## 4. Nguồn tham chiếu đã kiểm chứng (`URL + ngày`)

1. GitHub Releases — `paperclipai/paperclip`: https://github.com/paperclipai/paperclip/releases (truy cập `2026-11-28T01:15+07:00`, bản `v2026.1117.0` ngày `2026-11-17` và `v2026.1106.0` ngày `2026-11-06`).
2. Paperclip Documentation Hub & Onboard: https://paperclip.ing (truy cập `2026-11-28T01:15+07:00`, ghi chú phát hành `v2026.1106.0` / `v2026.1023.0`).
3. Google Antigravity Platform Docs: https://antigravity.google (truy cập `2026-11-28T01:15+07:00`, mô hình `Progressive Disclosure`, `AGENTS.md`, `SKILL.md` và MCP Ecosystem `2026`).
4. Benchmark Prompt Injection Agents (tham chiếu ngữ cảnh nghiên cứu web): https://arxiv.org (AgentDojo / WASP benchmarks, truy cập `2026-11-28T01:15+07:00`).
5. Agent Marketplace runtime catalog (`search_marketplace` tool output, truy cập `2026-11-28T01:15+07:00`, nhóm `security|guard|secret` và `eval|audit|contract`).
