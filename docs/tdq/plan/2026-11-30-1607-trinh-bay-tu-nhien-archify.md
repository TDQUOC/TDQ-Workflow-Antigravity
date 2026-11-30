# PLAN — Chuẩn hóa Trình bày Tự nhiên, Chất lượng Nội dung, Archify Drill-Down & URL Tailscale/LAN

Ngày: 2026-11-30 · Spec: ../spec/2026-11-30-1607-trinh-bay-tu-nhien-archify.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng 9 task qua 5 đợt (7 giao subagent trên nhánh riêng, 2 do leader giữ vì chạm luật và Chrome MCP): chạy đội mất 10.2 phút so với 18.3 phút chạy tuần tự (nhanh hơn 8.1 phút, ~44%; user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành bốn đợt nối tiếp nhau với hai đợt đầu chạy song song trên các nhóm tệp hoàn toàn tách biệt để tiết kiệm thời gian mà không xung đột. Đợt đầu xây dựng bộ kiểm chất lượng nội dung mới, cổng kiểm độ giàu sơ đồ và máy chủ tạo đường dẫn web qua Tailscale hoặc mạng nội bộ. Đợt hai nâng cấp giao diện sơ đồ đi sâu bốn tầng cùng toàn bộ quy tắc và mẫu tài liệu hai vùng. Hai đợt cuối làm giàu bản đồ tổng thể, đồng bộ không sai lệch, kiểm thử bấm thật trên Chrome và chạy trọn bộ kiểm định ở mức cao nhất.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Nền tảng Kiểm định R18, Schema Richness Gate & Máy chủ Xem Tài liệu
- P2 — Giao diện Archify Drill-Down, Tích hợp Finish & Quy chuẩn Trình bày
- P3 — Làm giàu Master Portal, Đồng bộ 0-Drift & Kiểm thử Chrome MCP
- Cụm song song
- Luật file nóng
- P4 — Log & test bắt buộc
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement (P1, P2)` | `tdq-implementer` (Wave 1: 3 luồng, Wave 2: 2 luồng) | `inherit` | `high` | Mỗi luồng chạy `Workspace: branch` tách biệt hoàn toàn |
| `implement (P3, P4)` | `main` (Leader hợp nhất, sync & Chrome MCP E2E) | `inherit` | `high` | Hợp nhất nhánh, chạy `sync-master` và bấm thử thật trên Chrome MCP |
| `qc (ultra)` | `tdq-qc-tester` + `tdq-reviewer` (độc lập, chỉ đọc) | `inherit` | `xhigh` | Rà soát độc lập `Q1`–`Q7` và đối chiếu diff với Spec |
| `report` | `main` (Leader) | `inherit` | `medium` | Soạn báo cáo thân thiện chuẩn R18 kèm Archify Drill-Down và URL web |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy test đích mỗi bước (trọn bộ `pytest -n auto --dist=loadgroup` ở QC); không để sót `.pyc`; test chạm state dùng `TDQ_PROJECT_DIR=<tmp>`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Kiểm chất lượng nội dung | Chỉ kiểm 1 đoạn mở đầu, bỏ lọt câu 116 từ nối bằng dấu chấm phẩy và dày đặc mã nguồn trong phần thân | Tách rõ 2 vùng; luật `R18` từ mốc hôm nay chặn tường chữ dài, giới hạn mật độ mã nguồn Vùng 1 và chặn câu sáo rỗng |
| Sơ đồ Archify mặc định | Mặc định sơ đồ phẳng một tầng; bản đi sâu có hộp nhỏ cắt chữ, không hiện nhãn mũi tên và thiếu ngăn kéo 2 chế độ | Mặc định sơ đồ đi sâu 4 tầng cho Spec Preview, Report và Master Portal; hộp rộng đủ nhãn, tab Người dùng/Dev, tab Trước/Sau và Richness Gate |
| Mở tệp HTML và Markdown | Chỉ hiển thị liên kết cục bộ, không mở được từ điện thoại hay thiết bị khác | Luôn đặt URL web (ưu tiên Tailscale, dự phòng IP LAN) kế bên liên kết cục bộ cùng máy chủ chỉ đọc khóa chặt thư mục tài liệu |

*Đối chiếu sơ đồ kiến trúc:* Xem [2026-11-30-1607-trinh-bay-tu-nhien-archify-preview.html](../spec/2026-11-30-1607-trinh-bay-tu-nhien-archify-preview.html) (`status=current`, đã gắn manifest với Spec bản 1.1).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI (`# i18n-allow` cho chuỗi tiếng Việt hiển thị) · `encoding='utf-8'` · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên chữ ký public và giữ nguyên hợp đồng bảo mật loopback của `archify_delivery.serve_directory()`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `R18_MOC`, `r18_loi()`, `rule_r18()` | `plugins/tdq-workflow-agy/scripts/doc_lint.py` (`T1.1`) | `T2.2`, `T3.1`, `T4.1`, `T4.2` |
| `validate_node_richness()`, `tech_stack`, `algorithm`, `view_group`, `subtitle` | `plugins/tdq-workflow-agy/scripts/archify_registry.py` (`T1.2`) | `T2.1`, `T3.1`, `T4.1` |
| `resolve_preview_host()`, `ensure_server()`, `build_doc_urls()`, CLI `ensure/url/status/stop` | `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py` (`T1.3`) | `T2.1`, `T2.2`, `T3.1`, `T3.2`, `T4.1` |
| `build_portal_shell()`, `render_drilldown_standalone()`, `handle_render()`, `tdq_finish.main()` | `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `tdq_archify.py`, `tdq_finish.py` (`T2.1`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| Rules/Skills/Templates 2 vùng, `PLAIN` guidance, `docs/tdq/token-budget.json` | `plugins/tdq-workflow-agy/rules/**`, `skills/**`, `tools/patches/gate_guidance.json` (`T2.2`) | `T3.1`, `T4.2` |

## P1 — Nền tảng Kiểm định R18, Schema Richness Gate & Máy chủ Xem Tài liệu

- [x] **T1.1** (e25m) M1: Cài đặt luật kiểm chất lượng nội dung `R18` trong `doc_lint.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_doc_lint_r18.py tests/test_doc_lint_r16.py -q`
  - Req: `§1 Trụ cột 4, §2 #1, §3c #1, §6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` kết quả `R1`–`R17` và 0 vi phạm trên toàn bộ tài liệu cũ trước `R18_MOC`
  - Chạm: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `tests/test_doc_lint_r18.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `Doc`, văn bản Spec/Plan/Report | Produces: `R18_MOC`, `r18_loi(text, ten_file)`, `rule_r18(doc, out)`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/doc_lint.py` tại `rule_r16()`, `lint_file()`; `Write` `tests/test_doc_lint_r18.py`
  - Trước → Sau: Chỉ quét `R16` đoạn mở đầu (bỏ lọt câu 116 từ nối `;` và 23 backtick/100w) → Thêm `rule_r18()` quét Vùng 1 từ mốc `2026-11-30-1607`
  - Tiêu chí chấp nhận (EARS): KHI kiểm định tài liệu có slug `>= 2026-11-30-1607`, HỆ THỐNG PHẢI chặn bullet/đoạn `> 60` từ, mật độ backtick `> 3/100` từ, đường dẫn/hàm/cờ thô ở Vùng 1 và câu sáo rỗng, đồng thời bỏ qua đích liên kết Markdown `[nhãn](url)` và bỏ qua hồ sơ lịch sử
  - Logic cốt lõi: Tách Vùng 1 theo loại tài liệu (Report/Spec/Plan), bỏ code fence/Mermaid và đích `[text](url)`, chạy 4 kiểm tra tuyến tính $O(L)$ với log ISO-8601 tắt qua `TDQ_LOG=0`
  - Ca góc hiểm & Assert: URL HTTP trong `[Mở web](http://...)` không bị báo nhầm; hồ sơ cũ trước mốc trả `[]` · `assert len(r18_loi(wall_text, "docs/tdq/reports/2026-11-30-1607-demo.md")) >= 1 and r18_loi(wall_text, "docs/tdq/reports/2026-11-29-2353-old.md") == []`

- [x] **T1.2** (e20m) M2: Mở rộng Schema Node & `validate_node_richness` trong `archify_registry.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_richness.py tests/test_archify_registry.py -q`
  - Req: `§1 Trụ cột 3-4, §2 #2, §3c #2, §6 Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` chữ ký `validate_logic_node()` và tương thích ngược `strict=False`
  - Chạm: `plugins/tdq-workflow-agy/scripts/archify_registry.py`, `tests/test_archify_richness.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `dict` node / đồ thị ứng viên JSON | Produces: trường `tech_stack`, `algorithm`, `view_group`, `subtitle`, `requires_subflow` và `validate_node_richness(payload, strict=True)`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/archify_registry.py` tại `_validate_prose_and_io()`, `validate_logic_node()`; `Write` `tests/test_archify_richness.py`
  - Trước → Sau: Chưa kiểm độ giàu mô tả và chưa hỗ trợ trường công nghệ/thuật toán/nhóm Trước-Sau → Bổ sung schema mới và cổng `validate_node_richness()`
  - Tiêu chí chấp nhận (EARS): KHI `validate_node_richness(..., strict=True)` kiểm tra đồ thị, HỆ THỐNG PHẢI từ chối node có `summary` rỗng/`< 15` ký tự/trùng `title`, thiếu cả `what_goes_where` lẫn `why_it_exists`, `target_node_id`/`cycle_back_to` chết, hoặc node gốc đa tầng thiếu `sub_flow` hay thông tin kỹ thuật
  - Logic cốt lõi: Tách các hàm con `<= 50` dòng cho kiểm tra độ giàu văn bản, liên kết `sub_flow`, và metadata kỹ thuật (`tech_stack`/`algorithm`/`io_contract`)
  - Ca góc hiểm & Assert: Đồ thị 1 node lá hợp lệ vẫn qua `strict=True`; chế độ `strict=False` giữ xanh toàn bộ test legacy · `assert any("summary" in e for e in validate_node_richness(shallow_graph, strict=True))`

- [x] **T1.3** (e25m) M6: Xây dựng Máy chủ Xem Tài liệu Chỉ đọc & Bộ sinh URL Tailscale/LAN (`tdq_doc_server.py`) — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_doc_server.py tests/test_archify_delivery.py -q`
  - Req: `§1 Trụ cột 5, §2 #6, §3c #4, §6 Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` `archify_delivery.serve_directory()` chỉ lắng nghe loopback
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `tests/test_tdq_doc_server.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: đường dẫn tệp `.html`/`.md`, `tailscale status --json`, biến `TDQ_PREVIEW_HOST` | Produces: `resolve_preview_host()`, `ensure_server()`, `build_doc_urls()`, CLI `ensure|url|status|stop`
  - Neo & Công cụ: `Write` `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `tests/test_tdq_doc_server.py`
  - Trước → Sau: Chỉ có liên kết cục bộ `file:///` và server tiền cảnh loopback cho `docs/architecture` → Có bộ chọn IP ưu tiên `Tailscale -> LAN -> 127.0.0.1` và máy chủ nền chỉ đọc khóa `docs/` hiển thị đẹp `.html` và `.md`
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq_doc_server.py url <file>`, HỆ THỐNG PHẢI ưu tiên IP Tailscale (`100.64.0.0/10`) nếu đang chạy, fallback IP LAN RFC 1918 rồi `127.0.0.1`, chỉ bind đúng 1 IP riêng đó, chặn tuyệt đối `0.0.0.0`/IP công cộng/traversal/symlink/file ngoài `docs/`, và trả cặp `file:///` + URL HTTP hoạt động cho `.html` và `.md` (trang đọc UTF-8 + `?raw=1`)
  - Logic cốt lõi: Phát hiện IP 3 tầng (timeout `<= 2s`), quản lý tiến trình nền đơn lẻ qua `.tdq-runtime/doc-server.json` (cổng `18470..18490`, `/__tdq_health`, tự restart khi đổi IP), trình render Markdown sang HTML thuần Python thoát XSS
  - Ca góc hiểm & Assert: Truy cập `/../.env`, `/.git/config`, `/scripts/tdq_state.py` trả `403`/`404`; tắt Tailscale tự fallback LAN · `assert resp.status in (403, 404) and host_info["source"] in ("tailscale", "lan", "loopback")`

**Xong P1 khi**: Cả 3 nhóm kiểm thử `test_doc_lint_r18.py`, `test_archify_richness.py`, `test_tdq_doc_server.py` cùng các test hồi quy `test_doc_lint_r16.py`, `test_archify_registry.py`, `test_archify_delivery.py` đạt `100%` PASS.

## P2 — Giao diện Archify Drill-Down, Tích hợp Finish & Quy chuẩn Trình bày

- [x] **T2.1** (e30m) M3: Nâng cấp SVG/Drawer 2 chế độ trong `archify_portal.py`, gắn Richness Gate ở `tdq_archify.py` & xuất URL kế bên ở `tdq_finish.py` — Test: `py -3 -B -X utf8 -m pytest tests/test_archify_drilldown_ui.py tests/test_archify_portal.py tests/test_tdq_archify.py tests/test_tdq_finish.py -q`
  - Req: `§1 Trụ cột 3 & 5, §2 #3 & #6, §3c #3-#4, §6 Q3 & Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` dung lượng `docs/architecture/index.html < 300,000 B` và cơ chế `showCycleAnchor`
  - Chạm: `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`, `tests/test_archify_drilldown_ui.py`
  - Cần: `T1.2, T1.3`
  - Giao tiếp: Consumes: `validate_node_richness(payload, strict=True)` (`T1.2`), `tdq_doc_server` (`T1.3`) | Produces: SVG thẻ `220x84` + mũi tên có nhãn + Drawer 2 tab Người dùng/Dev + Tab Trước/Sau + URL kế bên từ `tdq_finish.py`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/archify_portal.py` tại `_render_body_html()`, `build_portal_shell()`, `_normalize_candidate_node()`, `render_drilldown_standalone()`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py` tại `_render_drilldown_to_temp()`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py` tại `main()`; `Write` `tests/test_archify_drilldown_ui.py`
  - Trước → Sau: Hộp `136x48` cắt chữ 18 ký tự, bỏ `ed.label`, `has_mode_toggle=False`, fallback `summary=title` → Thẻ `220x84` tự xuống dòng, mũi tên + `ed.label`, tab Người dùng/Dev, tab Trước/Sau, bước lá bấm được, Richness Gate chặn nút rỗng khi render CLI và `tdq_finish.py` kèm URL Tailscale/LAN
  - Tiêu chí chấp nhận (EARS): KHI xuất HTML drill-down hoặc portal, HỆ THỐNG PHẢI hiển thị đủ tiêu đề/công nghệ/nhãn cạnh, chuyển đổi mượt 2 tab Người dùng và Dev cùng bộ lọc Trước/Sau, mở ngăn kéo cho cả bước lá, thoát XSS mọi nhãn tiếng Việt, và giữ vỏ lazy `< 300,000 B`
  - Logic cốt lõi: Khai báo `<marker id="tdq-arrow">`, viết `wrapLabel` tối đa 2 dòng theo từ, bổ sung thanh tab `#drawer-tabs` và `#view-group-tabs` trong `_PORTAL_JS`, gọi `validate_node_richness(strict=True)` trong `_render_drilldown_to_temp`
  - Ca góc hiểm & Assert: Nhãn chứa `<script>` bị thoát an toàn; đồ thị node rỗng bị `_render_drilldown_to_temp` từ chối · `assert "<marker id=\"tdq-arrow\"" in html and "data-drawer-tab=\"dev\"" in html and len(lazy_html.encode("utf-8")) < 300000`

- [x] **T2.2** (e25m) M4: Chuẩn hóa Rules, Skills, Templates 2 vùng, Mã nhắc `PLAIN` & Ngân sách Prompt — Test: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_gate_guidance.py tests/test_doc_lint_r17.py -q`
  - Req: `§1 Trụ cột 1-2-5, §2 #4, §5, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B`, tổng `always-on <= 5,000 B`, mọi file reference `<= 3,500` token và 23 mã cổng chuẩn
  - Chạm: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/report-template.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/SKILL.md`, `skills/tdq-qc-report/references/report-template.md`, `skills/tdq-deep/SKILL.md`, `tools/patches/gate_guidance.json`, `docs/tdq/token-budget.json`
  - Cần: `T1.1, T1.3`
  - Giao tiếp: Consumes: luật `R18` (`T1.1`), CLI `tdq_doc_server.py` (`T1.3`) | Produces: Rules/Skills/Templates đồng bộ 2 vùng, mặc định `--type drilldown`, gỡ trần 8–16 dòng, quy tắc URL kế bên `.html`/`.md`, `PLAIN` mới và `token-budget.json`
  - Neo & Công cụ: `Edit` trên `AGENTS.md`, `domain-deep-workflow.md`, 4 cặp skill/template (`plugins/tdq-workflow-agy/skills/**` đồng bộ với `skills/**`), `tools/patches/gate_guidance.json`, cập nhật `docs/tdq/token-budget.json` qua `scripts/token_budget.py`
  - Trước → Sau: `report-template.md` khóa 8–16 dòng, mặc định `--type explainer`, chưa quy định URL Tailscale/LAN kế bên → Chuẩn User-First 2 vùng, Mermaid trong chat, mặc định `--type drilldown`, luôn kèm URL Tailscale/LAN cho `.html`/`.md`
  - Tiêu chí chấp nhận (EARS): KHI chạy kiểm tra ngân sách và hợp đồng cổng, HỆ THỐNG PHẢI đạt `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, mọi file reference `<= 3500` token, `token_budget.py --kiem` PASS và `cargo test --locked` PASS
  - Logic cốt lõi: Giữ `AGENTS.md` siêu gọn (1 câu neo), đặt quy chuẩn đầy đủ ở `domain-deep-workflow.md` và các template, đồng bộ nguyên văn giữa `plugins/tdq-workflow-agy/skills/` và `skills/`, làm mới chữ ký SHA-256 trong `docs/tdq/token-budget.json`
  - Ca góc hiểm & Assert: Không vi phạm luật 3 tầng `i18n_check.py` (rule/skill bằng tiếng Anh cố định); danh sách 23 mã cổng giữ nguyên · `assert len(Path("plugins/tdq-workflow-agy/rules/AGENTS.md").read_bytes()) <= 2500`
  - Dùng: `agy-customizations`
  - Để: Đối chiếu cấu trúc loading ưu tiên của Antigravity khi cập nhật rules và skills để không phình ngữ cảnh nền
  - Ra: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `docs/tdq/token-budget.json`
  - Kiểm: `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_gate_guidance.py -q`
  - Không dùng cho: Không tạo thêm rule always-on mới hay sửa cấu hình cá nhân ngoài repo

**Xong P2 khi**: Toàn bộ test Archify UI/Portal/Finish, Budget, Gate Guidance và `cargo test --locked` đều xanh `100%`.

## P3 — Làm giàu Master Portal, Đồng bộ 0-Drift & Kiểm thử Chrome MCP

- [x] **T3.1** (e20m) M5: Bổ sung `tech_stack`/`algorithm` cho 20 Master Registry Nodes, đồng bộ 0-drift & `sync-master` — Test: `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check; py -3 -B -X utf8 scripts/tdq_archify.py status --json; py -3 -B -X utf8 scripts/i18n_check.py`
  - Req: `§1 Trụ cột 3, §2 #5 & #7, §4, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` `0` tệp `.pyc` trong `plugins/tdq-workflow-agy/` và không sửa cấu hình cá nhân
  - Chạm: `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`, `scripts/doc_lint.py`, `scripts/archify_registry.py`, `scripts/archify_portal.py`, `scripts/tdq_archify.py`, `scripts/tdq_doc_server.py`, `scripts/tdq_finish.py`
  - Cần: `T2.1, T2.2`
  - Giao tiếp: Consumes: plugin scripts (`T1.1`–`T2.1`) & templates (`T2.2`) | Produces: 20 node giàu thông tin, `scripts/` đồng bộ 0-drift, Master Portal `< 300 KB` ở trạng thái `current`
  - Neo & Công cụ: `Edit` 20 tệp `docs/tdq/models/registry/nodes/*.json`; `Write` `scripts/tdq_doc_server.py` qua `scripts/sync_plugin_scripts.py`, chạy `scripts/tdq_archify.py sync-master` và `agy plugin validate --strict`
  - Trước → Sau: 20 pilot node thiếu `tech_stack`/`algorithm` và Master Portal dùng giao diện cũ → Đủ dữ liệu Dev tab, `sync-master` sinh vỏ mới `< 300 KB`, plugin validate `0` lỗi
  - Tiêu chí chấp nhận (EARS): KHI đồng bộ xong, HỆ THỐNG PHẢI đạt `0` drift ở `sync_plugin_scripts.py --check`, `status=current` ở `tdq_archify.py status`, `docs/architecture/index.html < 300,000 B`, `0` lỗi `i18n_check.py` và `0` lỗi `agy plugin validate --strict`
  - Logic cốt lõi: Gán `tech_stack`, `algorithm`, `subtitle` khớp mã nguồn thật cho 20 node hiện có, sync script từ plugin ra `scripts/` chuẩn LF, dựng lại Master Portal và xác thực gói plugin
  - Ca góc hiểm & Assert: Giữ nguyên `span_binding` và `ast_symbol_sha256` để không làm gãy liên kết AST · `assert Path("docs/architecture/index.html").stat().st_size < 300000`
  - Dùng: `plugin`
  - Để: Xác thực đóng gói plugin `plugins/tdq-workflow-agy` nghiêm ngặt sau khi bổ sung script mới và cập nhật rules/skills
  - Ra: `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
  - Kiểm: `agy plugin validate --strict plugins/tdq-workflow-agy`
  - Không dùng cho: Không cài đè lên thư mục `~/.gemini/config/plugins/` hay đẩy lên kho từ xa khi chưa được yêu cầu

- [x] **T3.2** (e15m) Kiểm thử bấm thao tác thật (E2E) trên Chrome DevTools MCP cho HTML Drill-Down, Master Portal và URL Tailscale/LAN — Test: `py -3 -B -X utf8 -c "import json; d=json.loads(open('docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json',encoding='utf-8').read()); assert d['console_errors']==0 and d['drawer_user_ok'] and d['drawer_dev_ok'] and d['drilldown_ok'] and d['ba_toggle_ok'] and d['md_http_ok']"`
  - Req: `§1 Trụ cột 3 & 5, §6 Q4 & Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` tab NotebookLM đang mở của người dùng (mở trang mới riêng để test)
  - Chạm: `docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `tdq_doc_server.py ensure`, Preview HTML, Master Portal HTML, Spec `.md` | Produces: tệp bằng chứng JSON xác nhận 0 lỗi console và đủ tương tác UI + HTTP
  - Neo & Công cụ: `Write` `docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json` sau khi chạy kiểm thử qua MCP `chrome-devtools`
  - Trước → Sau: Chưa kiểm chứng bấm thật trên trình duyệt cho 2 tab ngăn kéo, đi sâu 4 tầng, Trước/Sau và URL Tailscale/LAN → Xác nhận chạy thật trên Chrome không lỗi console
  - Tiêu chí chấp nhận (EARS): KHI mở Preview HTML, Master Portal và Spec `.md` qua URL Tailscale/LAN trên Chrome MCP, HỆ THỐNG PHẢI đạt `0` lỗi console, mở đúng ngăn kéo tab Người dùng/Dev, bấm đi sâu vào luồng con và quay lại qua breadcrumb, chuyển đổi Trước/Sau, và hiển thị đẹp trang đọc `.md` + `?raw=1`
  - Logic cốt lõi: Chạy `tdq_doc_server.py ensure`, mở lần lượt 3 URL HTTP qua Chrome MCP, thao tác click thực tế và kiểm tra DOM + `list_console_messages`
  - Ca góc hiểm & Assert: Không đóng tab NotebookLM của người dùng; kiểm tra cả tải lazy slice của Master Portal trên HTTP · `assert evidence["console_errors"] == 0 and evidence["md_http_ok"] is True`
  - Dùng: `chrome-devtools` (mcp)
  - Để: Mở và tương tác trực tiếp giao diện HTML Drill-Down, Master Portal và trang đọc Markdown qua URL Tailscale/LAN trên trình duyệt thật
  - Ra: `docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json`
  - Kiểm: `py -3 -B -X utf8 -c "import json; d=json.loads(open('docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json',encoding='utf-8').read()); assert d['console_errors']==0 and d['drilldown_ok'] and d['md_http_ok']"`
  - Không dùng cho: Không dùng thay cho unit test Python và không tương tác với tài khoản hay tab ngoài dự án

**Xong P3 khi**: Đồng bộ 0-drift PASS, Master Portal `current` (`< 300 KB`), `agy plugin validate --strict` PASS và bằng chứng Chrome MCP ghi nhận `0` lỗi console với đầy đủ tương tác.

## Cụm song song
- **Wave 1 (3 luồng song song, `Workspace: branch`):** `T1.1` (`doc_lint.py` R18) || `T1.2` (`archify_registry.py` Richness Gate) || `T1.3` (`tdq_doc_server.py` Tailscale/LAN URL) — tập `Chạm:` hoàn toàn tách rời (0 tệp trùng).
- **Wave 2 (2 luồng song song, `Workspace: branch`, sau khi hợp nhất Wave 1):** `T2.1` (`archify_portal.py` + `tdq_archify.py` + `tdq_finish.py`) || `T2.2` (Rules + Skills + Templates + `gate_guidance.json` + `token-budget.json`) — tập `Chạm:` hoàn toàn tách rời (0 tệp trùng).
- **Wave 3 (tuần tự trên nhánh chính sau khi hợp nhất Wave 2):** `T3.1` (20 Master Registry Nodes + `sync_plugin_scripts.py` + `sync-master` + `agy plugin validate`) → `T3.2` (Chrome DevTools MCP E2E) → `T4.1` (Log `TDQ_LOG=0`) → `T4.2` (Full pytest + Cargo + QC `ultra`).

## Luật file nóng (một file, nhiều task chạm)
Không có file nóng xung đột trong cùng một wave: mọi tệp nguồn trong `plugins/tdq-workflow-agy/scripts/` chỉ có đúng 1 chủ ghi duy nhất ở Wave 1 hoặc Wave 2; bản sao tương ứng tại `scripts/` chỉ được đồng bộ một lần ở `T3.1` qua `sync_plugin_scripts.py`.

## P4 — Log & test bắt buộc

- [x] **T4.1** (e6m) Kiểm thử tắt log `TDQ_LOG=0` trên toàn bộ script mới và sửa — Test: `py -3 -B -X utf8 -m pytest tests/test_tdq_log_v21_trinh_bay.py -q`
  - Req: `§4, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` định dạng log ISO-8601 hiện có trên các script không sửa
  - Chạm: `tests/test_tdq_log_v21_trinh_bay.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `doc_lint.py`, `archify_registry.py`, `archify_portal.py`, `tdq_doc_server.py`, `tdq_finish.py` | Produces: bộ kiểm thử hành vi log ISO-8601 và im lặng `0` byte khi `TDQ_LOG=0`
  - Neo & Công cụ: `Write` `tests/test_tdq_log_v21_trinh_bay.py`
  - Trước → Sau: Chưa có kiểm thử `TDQ_LOG=0` cho `R18`, `Richness Gate` và `tdq_doc_server.py` → Bao phủ đầy đủ bật/tắt log không rò stderr
  - Tiêu chí chấp nhận (EARS): KHI chạy với `TDQ_LOG=0`, HỆ THỐNG PHẢI xuất `0` byte trên stderr; KHI chạy mặc định `TDQ_LOG=1`, HỆ THỐNG PHẢI xuất dòng log có mốc thời gian ISO-8601
  - Logic cốt lõi: Gọi từng script trong tiến trình con với `TDQ_LOG=0` và `TDQ_LOG=1`, kiểm tra `stderr`
  - Ca góc hiểm & Assert: Kiểm tra cả nhánh lỗi đầu vào khi `TDQ_LOG=0` không bị in log thừa · `assert proc_quiet.stderr == ""`

- [x] **T4.2** (e10m) Chạy trọn bộ kiểm thử hồi quy, rà soát QC độc lập `ultra` và lập biên bản QC — Test: `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
- [x] **QC1.1** (e8m) Vá 2 lỗi UTF-8 (`test_archify_drilldown_ui.py:273`, `tdq_doc_server.py` `utf8_io`), P1 (`defaults/token-budget.json`) và 4 P2 từ `tdq-reviewer` (PID safety, R18 multi-line block, deduplicate `tdq-arrow` + `hasBefore && hasAfter`, `gate_guidance.py` fallback + test `favicon`/PID) — Test: `py -3 -B -X utf8 -m pytest tests/test_ma_hoa_subprocess.py tests/test_utf8_io.py tests/test_doc_lint_r18.py tests/test_tdq_doc_server.py tests/test_archify_drilldown_ui.py tests/test_gate_guidance.py -q`
  - Req: `§2 #7, §6 Q1–Q7` · Ngoài phạm vi: `GIỮ NGUYÊN` không sửa mã nguồn trong bước QC trừ khi mở vòng sửa `QC1.1`
  - Chạm: `docs/tdq/qc/2026-11-30-1607-trinh-bay-tu-nhien-archify.md`
  - Cần: `T3.2, T4.1`
  - Giao tiếp: Consumes: toàn bộ repo sau `T3.1`–`T4.1` | Produces: biên bản QC `ultra` gồm kết quả `pytest`, `cargo test`, `tdq-qc-tester` và `tdq-reviewer`
  - Neo & Công cụ: `Write` `docs/tdq/qc/2026-11-30-1607-trinh-bay-tu-nhien-archify.md`
  - Trước → Sau: Chưa có biên bản nghiệm thu `ultra` tổng hợp đủ `Q1`–`Q7` → Đầy đủ bằng chứng đo thật, 2 vai trò độc lập đều PASS
  - Tiêu chí chấp nhận (EARS): KHI kết thúc QC `ultra`, HỆ THỐNG PHẢI đạt 100% PASS trên `pytest -n auto --dist=loadgroup`, `cargo test --locked`, `token_budget.py --kiem`, `i18n_check.py`, `sync_plugin_scripts.py --check`, `agy plugin validate --strict`, và `VERDICT: PASS` (0 P0/P1) từ cả `tdq-qc-tester` lẫn `tdq-reviewer`
  - Logic cốt lõi: Chạy toàn bộ bộ kiểm tự động, triệu hồi song song 2 subagent độc lập chỉ đọc, tổng hợp bằng chứng `Q1`–`Q7`
  - Ca góc hiểm & Assert: Nếu phát hiện P0/P1, mở vòng sửa `QC1.1` (tối đa 3 vòng) và kiểm lại từ đầu · `assert rc_pytest == 0 and rc_cargo == 0 and rc_validate == 0`

**Xong P4 khi**: `test_tdq_log_v21_trinh_bay.py` PASS, trọn bộ kiểm thử Python/Rust/Plugin xanh `100%` và biên bản QC `ultra` chốt `VERDICT: PASS`.

## Definition of Done
Liệt kê từng hạng mục §6 Spec + lệnh kiểm:

- [x] Q1 Bộ kiểm chất lượng nội dung `R18` chặn tường chữ dài `> 60` từ, mật độ backtick Vùng 1 `> 3/100` từ, đường dẫn/hàm/cờ thô, câu sáo rỗng, bỏ qua URL trong liên kết Markdown và `0` lỗi hồi quy hồ sơ cũ — `py -3 -B -X utf8 -m pytest tests/test_doc_lint_r18.py tests/test_doc_lint_r16.py -q`
- [x] Q2 Schema & `Richness Gate` hỗ trợ `tech_stack`, `algorithm`, `view_group`, `subtitle`, chặn node rỗng/`< 15` ký tự/trùng `title`/thiếu `sub_flow`/`target_node_id` chết khi `strict=True`, giữ tương thích ngược `strict=False` — `py -3 -B -X utf8 -m pytest tests/test_archify_richness.py tests/test_archify_registry.py -q`
- [x] Q3 Giao diện SVG & Ngăn kéo 2 chế độ đạt hộp `>= 210x78` hiển thị đủ nhãn, mũi tên có `ed.label`, badge công nghệ + `▶ N bước`, ngăn kéo 2 tab Người dùng/Dev, tab Trước/Sau, và `docs/architecture/index.html < 300,000 B` — `py -3 -B -X utf8 -m pytest tests/test_archify_drilldown_ui.py tests/test_archify_portal.py -q`
- [x] Q4 Kiểm thử bấm thật trên Chrome DevTools MCP đạt `0` lỗi console, đủ tương tác tab Người dùng/Dev, bấm đi sâu luồng con + breadcrumb quay lại, chuyển tab Trước/Sau — `py -3 -B -X utf8 -c "import json; d=json.loads(open('docs/tdq/artifacts/2026-11-30-1607-trinh-bay-tu-nhien-archify/chrome-e2e-evidence.json',encoding='utf-8').read()); assert d['console_errors']==0 and d['drawer_user_ok'] and d['drawer_dev_ok'] and d['drilldown_ok'] and d['ba_toggle_ok']"`
- [x] Q5 Chuẩn trình bày Chat, Templates 2 vùng, mặc định `--type drilldown`, quy tắc gắn URL kế bên `.html`/`.md` đạt `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, mọi file reference `<= 3500` token và `cargo test --locked` PASS — `py -3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_gate_guidance.py -q`
- [x] Q6 Master Portal `current`, `sync_plugin_scripts.py --check` `0` sai lệch, `agy plugin validate --strict` `0` lỗi, trọn bộ `pytest -n auto --dist=loadgroup` xanh `100%`, `TDQ_LOG=0` `0` byte stderr, `tdq-qc-tester` và `tdq-reviewer` đều `VERDICT: PASS` — `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q`
- [x] Q7 Máy chủ xem tài liệu & URL Tailscale/LAN (`tdq_doc_server.py`) đạt `100%` unit test thứ tự `Tailscale -> LAN -> 127.0.0.1`, chặn `0.0.0.0`/traversal/file ngoài `docs/`, mở thật HTTP `200` trên Chrome MCP cho `.html` và `.md` (UTF-8 + `?raw=1`), và mọi liên kết `.html`/`.md` ở báo cáo có đủ cặp `file:///` + URL kế bên — `py -3 -B -X utf8 -m pytest tests/test_tdq_doc_server.py tests/test_archify_delivery.py -q`
