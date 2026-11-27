# Phụ lục — Ma trận Phân tầng 12 Vai trò Paperclip & Lộ trình Mở rộng TDQ

> **Tóm tắt dễ hiểu:** Tài liệu này tổng hợp bảng chấm điểm đầy đủ cho cả mười hai vai trò agent của Paperclip khi đưa sang TDQ Workflow. Sáu vai trò kỹ thuật và sản phẩm có thể mở sạch trên nền có sẵn, bốn vai trò chuyên môn mở rộng được nếu ghép thêm plugin trên Marketplace, còn hai vai trò điều hành tổng và trợ lý chung nên giữ ngoài lõi TDQ. Phần cuối nêu rõ lộ trình nâng cấp từng bước để tránh xung đột định tuyến.

## 1. Bảng phân tầng 12/12 vai trò Paperclip

| # | Vai trò | Độ chín ở Paperclip | Độ phủ TDQ sẵn có | Phân tầng hành động | Skill / MCP ngoài đề xuất (`3c`) | Giá trị | Độ khó | Rủi ro | Tin cậy & Chứng cứ |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `engineer` | Cao (`senior-coder`, `github-pr-workflow`) | Đầy đủ (`code-build`, 8 agent) | **Mở sạch được** (đã có) | Không bắt buộc (sẵn `lsp`, `graphify`) | 5 | 1 | 1 | `Verified` (`[552372be530f]`) |
| 2 | `qa` | Cao (`qa-acceptance`, `qa/AGENTS.md`) | Đầy đủ (`tdq-qc-tester`, `tdq-browser-test`) | **Mở sạch được** (đã có/tách nhẹ) | Không bắt buộc (`chrome-devtools` sẵn) | 5 | 1 | 1 | `Verified` (`[552372be530f]`) |
| 3 | `pm` | Trung bình (`wireframe`, `paperclip-capsules`) | Tốt (`pm-ba-content`, `tdq-spec`, `tdq-plan`) | **Mở sạch được** (đã có/tách nhẹ) | `Linear` (`.../linear`), `Atlassian` (`.../atlassian-twg-cli`) | 5 | 1 | 1 | `Verified` (`[552372be530f]`, `[67d8a4177bf4]`) |
| 4 | `researcher` | Mỏng (0 `SKILL.md` ở `optional/research`) | Mạnh (`research-rca`, `tdq-explorer`) | **Mở sạch được** (đã có) | Không bắt buộc (`tavily-primary` sẵn) | 5 | 1 | 1 | `Verified` (`[f14a4209c1be]`, `[552372be530f]`) |
| 5 | `security` | Mỏng (chỉ có tên enum, chưa có team riêng) | Có `tdq-security-reviewer` (`READONLY`) | **Mở sạch được** (nâng thêm khi ghép MCP) | `Orca Security` (`.../orca-security`), `SonarQube` (`.../sonarqube`) | 5 | 2 | 2 | `Verified` (`[0b69d14d9860]`, `[43dfb250b724]`) |
| 6 | `devops` | Mỏng (rải trong `ops`, chưa có team riêng) | Có nền `ops-checklist` | **Mở sạch được** (sau khi tách từ khóa khỏi `ops-checklist`) | `Cloudflare` (`.../cloudflare`), `Harness` (`.../harness-antigravity`), `Postman` (`.../postman`) | 4 | 2 | 2 | `Verified` (`[ee92d60e9191]`, `[43dfb250b724]`) |
| 7 | `designer` | Trung bình (`product-design`, `wireframe`, `design-critique`) | Chỉ có UI/a11y check | **Cần ghép Skill/MCP ngoài** | `Figma` (`.../figma`), `Canva` (`.../canva`), `Mobbin` (`.../mobbin`) | 4 | 2 | 2 | `Verified` (`[2803448e805b]`, `[11ce368fc9fc]`) |
| 8 | `cmo` | Mỏng (`release-announcement`, `simplified-english`) | Chỉ có viết docs (`pm-ba-content`) | **Cần ghép Skill/MCP ngoài** | `Adspirer` (`.../adspirer-analytics`), `Semrush` (`.../semrush`), `Zoho CRM`/`Bigin` | 4 | 3 | 3 | `Verified` (`[0b69d14d9860]`, `[d087ae055a69]`) |
| 9 | `cto` | Trung bình (`core-exec-team`, `product-engineering`) | Phủ gián tiếp (`research-rca` + `tdq-reviewer`) | **Cần ghép cấu hình/tránh hòa điểm** | `Linear` / `Atlassian` + `graphify` (`Inferred` tách pack kiến trúc) | 3 | 2 | 3 | `Inferred` (`[2803448e805b]`, `[ee92d60e9191]`) |
| 10 | `cfo` | Mỏng (chỉ có 1 skill `ramp` optional) | Chỉ có `gsheets` sẵn; thiếu ERP/kế toán | **Cần ghép Skill/MCP ngoài (giới hạn hẹp)** | `Stripe` (`.../stripe`), `Clerk` (`.../clerk`), `gsheets` | 3 | 4 | 4 | `Verified` (`[f14a4209c1be]`, `[67d8a4177bf4]`) |
| 11 | `ceo` | Đặc quyền lõi (`canCreateAgents`, Org Chart, checkout) | Không phù hợp mô hình 1-request | **Không nên ôm vào lõi TDQ** | Giữ ở Paperclip, nối qua `tdq_paperclip_bridge.py` | 2 | 5 | 5 | `Verified` (`[cdd7d2f28d87]`, `[ed353fed71fe]`, `[58befd16dd54]`) |
| 12 | `general` | Fallback mặc định (`grok-bot.ts:8`) | Đã có tier `nhỏ` trong `tdq-intake` | **Không nên tạo pack riêng** | Dùng tier `nhỏ` sẵn có để tránh nhiễu từ khóa | 1 | 1 | 2 | `Verified` (`[0b69d14d9860]`, `[ee92d60e9191]`) |

## 2. Lộ trình nâng cấp đề xuất (3 pha an toàn)

| Pha | Hạng mục cụ thể | Tệp đích dự kiến | Lý do & Điều kiện tiên quyết |
|---|---|---|---|
| **Pha A — Gia cố lõi Pack (`P1.5`)** | 1) Validate schema pack trong `_read_pack_file` (`[510423570740]`); 2) Thay cơ chế hòa điểm rơi về `code-build` bằng trường `priority` hoặc bảng giải hòa (`[ee92d60e9191]`); 3) Tách từ khóa `ops-checklist` vs `devops` | `scripts/tdq_domains.py`, `tests/test_tdq_domains.py` | Chặn gãy im lặng và lỗi rơi nhầm về nhánh cho phép sửa code khi vượt quá 4 pack |
| **Pha B — Mở Pack kỹ thuật mới qua `docs/tdq/domains/`** | Bổ sung `security.json`, `devops.json`, và tùy chọn `cto.json` trong `docs/tdq/domains/` để Python + Rust cùng nạp động không cần biên dịch lại (`[636440f3cdb0]`, `[6ba82cbc3b7b]`) | `docs/tdq/domains/{security,devops}.json` | Tận dụng cơ chế nạp động sẵn có trên cả Python lẫn `tdq-dispatch.exe` (`[6ba82cbc3b7b]`) |
| **Pha C — Ghép bộ mở rộng `Skill + MCP` ngoài (`3c`)** | Tạo các gói theo dự án cho `designer` (`figma`/`canva`), `cmo` (`adspirer-analytics`/`semrush`/`zoho-crm-plugin`), `cfo` (`stripe`/`gsheets`) đi kèm cấu hình `docs/tdq/mcp-policy.json` phân quyền `read_prefixes` vs `write_prefixes` (`[53be422cc673]`); giữ `ceo` tại Paperclip qua `tdq_paperclip_bridge.py` (`[58befd16dd54]`) | `docs/tdq/domains/*.json`, `docs/tdq/mcp-policy.json` | Đảm bảo mở sang lĩnh vực ngoài phần mềm mà vẫn giữ `balanced` quarantine và không biến TDQ thành bản sao nặng nề của Paperclip |
