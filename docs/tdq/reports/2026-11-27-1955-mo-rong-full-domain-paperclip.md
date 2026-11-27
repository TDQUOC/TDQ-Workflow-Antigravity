# BÁO CÁO — Phân tích khả năng mở rộng nhiều nhánh và full 12 vai trò từ Paperclip cho TDQ Workflow

Ngày: 2026-11-27 · Mã yêu cầu: 2026-11-27-1955-mo-rong-full-domain-paperclip (6 task tick đủ)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow mới có bốn gói lĩnh vực xoay quanh phần mềm, còn Paperclip định nghĩa mười hai vai trò vận hành công ty. Kết quả kiểm chứng trên mã nguồn cho thấy có thể mở thêm nhiều nhánh nữa vì cả Python và Rust đều nạp động được gói dự án. Tuy nhiên không nên ôm cả mười hai vai trò vào lõi TDQ, mà chia làm ba nhóm rõ ràng kèm lộ trình ba pha và danh mục công cụ ngoài phù hợp.

**Trước request (trạng thái/flow):** Chỉ mới biết TDQ `v0.108.0` có 4 Domain Pack (`code-build`, `ops-checklist`, `pm-ba-content`, `research-rca`) và Paperclip liệt kê 12 vai trò agent, chưa kiểm chứng thực chất năng lực từng vai trò, độ chịu tải của bộ định tuyến từ khóa/Rust khi tăng số pack và danh mục Skill/MCP ngoài tương ứng.
**Sau request (trạng thái/flow):** Đã kiểm chứng toàn diện trên mã nguồn thật của cả hai kho và Agent Marketplace, xuất đầy đủ sổ bằng chứng `evidence.jsonl` (`18` dòng), 4 shard (`s1`–`s4`) và ma trận phân tầng 12/12 vai trò:
- **Trả lời thẳng câu hỏi "Có mở thêm nhiều nhánh và full Paperclip được không?":** **Mở thêm nhiều nhánh được, nhưng không nên ôm "full 12 nhánh" vào lõi một cách cào bằng.** Trong 12 vai trò của Paperclip, thực chất chỉ `ceo` có logic quyền backend riêng (`[cdd7d2f28d87]`), 11 vai trò còn lại chủ yếu là persona kèm bộ skill còn mỏng ở mảng phi kỹ thuật (`[f14a4209c1be]`).
- **Phân tầng 3 nhóm cho đủ 12 vai trò (`H4`):**
  - **Nhóm 1 — Mở sạch ngay trên lõi TDQ (6 vai trò):** `engineer`, `qa`, `pm`, `researcher`, `security`, `devops` (riêng `devops` cần tách từ khóa khỏi `ops-checklist` vì đo thực tế bị thua điểm `5` vs `6`, `[ee92d60e9191]`).
  - **Nhóm 2 — Mở được khi ghép Skill/MCP ngoài (4 vai trò):** `designer` (`Figma`/`Canva`/`Mobbin`), `cmo` (`Adspirer`/`Semrush`/`Zoho CRM`/`Bigin`), `cfo` (`Stripe`/`Clerk`/`gsheets`, giới hạn chưa có ERP/sổ cái), `cto` (pack kiến trúc + `tdq-lean`/`graphify`, chú ý tránh hòa điểm, `[2803448e805b]`, `[11ce368fc9fc]`, `[d087ae055a69]`, `[67d8a4177bf4]`).
  - **Nhóm 3 — Không nên ôm vào lõi TDQ (2 vai trò):** `ceo` (đặc quyền Org Chart, `canCreateAgents` và chạy nền đa công ty — giữ ở Paperclip và nối qua `tdq_paperclip_bridge.py`, `[58befd16dd54]`) và `general` (đã có tier `nhỏ` của `tdq-intake`, tránh nhiễu từ khóa).
- **4 điểm nghẽn kỹ thuật phải xử lý trước khi mở rộng (`H2`):** `_read_pack_file` chưa validate schema (`[510423570740]`); `_select_best_pack` hòa điểm rơi về `code-build` (`[ee92d60e9191]`, đo được 1/6 ca đa ngành rơi nhầm); `pre_tool_use.rs` nhúng tĩnh 4 pack mặc định nên nếu đưa vào `defaults` phải build lại Rust 3 OS (`[e12e85e78846]`), dù đặt ở `docs/tdq/domains/` đã nạp động được ngay (`[6ba82cbc3b7b]`); và `mcp_policy.py` đang khóa ghi ở mọi MCP ngoài mới thêm (`[53be422cc673]`).
**Đã test gì:** Đối chiếu trực tiếp mã nguồn `TDQ-Workflow-Antigravity` và `C:/Users/admin/Documents/paperclip`; chạy mô phỏng chỉ đọc trong RAM 12 pack trên `_select_best_pack` (`12` câu chuẩn + `6` câu giao thoa đa ngành); tra cứu `search_marketplace` cho 4 cụm ngành; chạy `doc_lint.py`, kiểm chứng tự động `QC-I1`, đối chiếu nguyên văn + Red-Team độc lập bởi `tdq-qc-tester` (`ultra`) và `tdq_archify.py verify`.
**Kết quả test:** `18/18` bằng chứng hợp lệ trong `evidence.jsonl`; mô phỏng 12 pack đạt `11/12` câu chuẩn (`devops` vướng `ops-checklist`) và `1/6` câu giao thoa bị hòa điểm rơi về `code-build`; `doc_lint.py` đạt `0` vi phạm; `0` file mã nguồn bị sửa ở cả hai kho; `QC-I1..I4` + `tdq-qc-tester` đạt `PASS`; Archify HTML xác minh `current`.
**Đầu ra:** `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/{s1,s2,s3,s4}.md`, `evidence.jsonl`, `evidence-log.md`, `role-domain-matrix-and-roadmap.md`, `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md` · **Archify HTML:** `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.html`
**Giới hạn:** Chỉ khảo sát mã nguồn tĩnh và tra cứu Marketplace tại thời điểm hiện tại, không cài đặt plugin ngoài lên máy và không sửa mã nguồn (`work_kind=investigate`); các nhận định về tách pack `cto` gắn nhãn `Inferred`, còn lại đạt `Verified`.
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (đang trên nhánh `docs/mo-rong-full-domain-paperclip`, `0` thay đổi mã nguồn ở cả hai repository)

---

## Tầng 2 — Tổng hợp Kiểm chứng & Lộ trình Đề xuất

### 1. Kết luận 4 giả thuyết (`H1`–`H4`)

| Giả thuyết | Kết luận | Tin cậy | Tóm tắt bằng chứng cốt lõi |
|---|---|---|---|
| **H1 (Độ phủ 12 vai trò trên lõi TDQ)** | **Xác nhận** | `Verified` | Paperclip có 12 `AGENT_ROLES` (`[0b69d14d9860]`), nhưng chỉ `ceo` có đặc quyền backend (`[cdd7d2f28d87]`, `[ed353fed71fe]`); `finance` chỉ có 1 skill `ramp` và `research` có 0 `SKILL.md` (`[f14a4209c1be]`). TDQ phủ sẵn `engineer`, `qa`, `pm`, `researcher`, `security` (`[552372be530f]`). |
| **H2 (Điểm nghẽn khi tăng lên 12+ pack)** | **Xác nhận** | `Verified` | `load_domain_packs` và Rust `domain_requires_code_escalation` đã nạp động từ `docs/tdq/domains/` (`[636440f3cdb0]`, `[6ba82cbc3b7b]`). Tuy nhiên `_read_pack_file` thiếu validate schema (`[510423570740]`), `_select_best_pack` hòa điểm rơi về `code-build` (`[ee92d60e9191]`) và `EMBEDDED_DOMAIN_PACKS` khóa cứng 4 pack mặc định ở Rust (`[e12e85e78846]`). |
| **H3 (Ghép Skill/MCP ngoài theo `3c`)** | **Xác nhận có điều kiện** | `Verified` | Marketplace có đủ công cụ cho `designer` (`figma`, `canva`, `mobbin` — `[11ce368fc9fc]`), `cmo` (`adspirer-analytics`, `semrush`, `zoho-crm-plugin`, `zoho-bigin` — `[d087ae055a69]`), `pm` (`linear`, `atlassian-twg-cli` — `[67d8a4177bf4]`), `security`/`devops` (`orca-security`, `sonarqube`, `cloudflare`, `harness-antigravity` — `[43dfb250b724]`) và thanh toán `cfo` (`stripe`, `clerk` — `[67d8a4177bf4]`), thiếu ERP/kế toán sổ cái. Mọi MCP mới đều chịu kiểm soát `mcp_policy.py` (`[53be422cc673]`). |
| **H4 (Phân tầng 3 nhóm & Lộ trình 3 pha)** | **Xác nhận** | `Verified` | Phân rạch ròi 6 vai trò mở sạch + 4 vai trò ghép ngoài + 2 vai trò giữ ngoài qua `tdq_paperclip_bridge.py` (`[58befd16dd54]`). Xem bảng đầy đủ 12 vai trò tại `role-domain-matrix-and-roadmap.md`. |

### 2. Lộ trình triển khai đề xuất (khi bạn quyết định mở rộng thật)

1. **Pha A — Gia cố hạ tầng Pack (ưu tiên số 1, trước khi thêm pack):** Thêm kiểm tra schema trong `scripts/tdq_domains.py` (`_read_pack_file`), bổ sung trường `priority` hoặc cơ chế giải hòa điểm thay cho `ambiguous_tie_fallback` rơi thẳng về `code-build`, và tách bộ từ khóa `devops` khỏi `ops-checklist`.
2. **Pha B — Mở nhanh các pack kỹ thuật qua `docs/tdq/domains/`:** Đặt `security.json` và `devops.json` vào `docs/tdq/domains/` để cả Python và `tdq-dispatch.exe` tự nạp động mà chưa cần biên dịch lại Rust ngay.
3. **Pha C — Mở rộng có chọn lọc sang ngành ngoài qua Skill/MCP + Bridge:** Với từng ngành cần dùng thật (`designer` → Figma/Canva, `cmo` → Adspirer/Semrush/CRM, `cfo` → Stripe/GSheets), ghép cặp `Domain Pack + docs/tdq/mcp-policy.json` (mở quyền đọc trước, giữ `write_prefixes` qua duyệt); giữ vai trò `ceo` / quản trị đa công ty bên Paperclip và nối qua `tdq_paperclip_bridge.py`.

## Thời gian

```text
Request `2026-11-27-1955-mo-rong-full-domain-paperclip` · lane full · opened at 2026-11-27T19:57:39+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 13s | 1 |
| analyze | 12 min | 1 |
| spec | 3 min | 1 |
| plan | 2h 58min | 1 |
| mode | 1 min | 1 |
| implement | 4 min | 1 |
| Total | 3h 19min |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |
```

## Thân PR (soạn sẵn)

**Tóm tắt:** Báo cáo phân tích khả năng mở rộng TDQ Workflow từ 4 Domain Pack lên đủ 12 vai trò Paperclip, kèm ma trận phân tầng 3 nhóm, danh mục Skill/MCP ngoài từ Marketplace và lộ trình nâng cấp 3 pha (`work_kind=investigate`, 0 sửa mã nguồn).
**Trước/Sau:** `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.html`
**Đã kiểm:**
- `py -3 -X utf8 scripts/doc_lint.py` trên báo cáo chính, phụ lục `role-domain-matrix-and-roadmap.md` và biên bản QC (`0 violation(s)`)
- Kiểm chứng `QC-I1..I4` mức `ultra` kèm phản biện Red-Team độc lập bởi `tdq-qc-tester` (`18/18` `[EV]` khớp nguồn, `0` thay đổi mã nguồn ở cả 2 repo)
- `py -3 -X utf8 scripts/tdq_archify.py verify` xác minh Archify HTML báo cáo đạt `current`
**Rủi ro hồi quy:** Không có — chỉ thêm tài liệu phân tích trong `docs/tdq/`, `git diff` mã nguồn rỗng trên cả hai repository.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-27-1955-mo-rong-full-domain-paperclip.manifest.json -->
<!-- manifest_digest: 24f97b9d6b925e4c7afa6f9eb28096c775f9a99b0a4368e68a2d00061cd04990 -->
<!-- tdq-archify-binding:end -->