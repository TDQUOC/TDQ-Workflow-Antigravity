# SPEC — Chuẩn hóa Trình bày Tự nhiên, Chất lượng Nội dung & Archify Drill-Down

Ngày: 2026-11-30 · Bản: 1.1 · Brief: ../brief/2026-11-30-1607-trinh-bay-tu-nhien-archify.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Tài liệu thiết kế, kế hoạch và báo cáo hiện tại hay bị rối vì chứa nhiều thuật ngữ kỹ thuật, trong khi giới hạn dòng quá chật lại ép hệ thống viết cụt lủn. Sơ đồ trực quan mặc định vẫn là hình phẳng một tầng nên bấm vào không xem được mô tả hay luồng bên trong. Đợt nâng cấp này tách riêng phần đọc dễ hiểu khỏi phần kỹ thuật và thêm cổng kiểm chất lượng nội dung thực chất. Hệ thống chuyển mặc định sang sơ đồ tương tác bốn tầng. Mọi tệp HTML và Markdown khi nhắc tới cũng luôn đi kèm URL web qua Tailscale hoặc IP nội bộ.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu cho người dùng:** Làm cho mọi trình bày trong chat và phần mở đầu Spec, Plan, Report trở nên tự nhiên, hầu như không chứa tên tệp, tên hàm hay cờ lệnh thô.
- **Mục tiêu cho lập trình viên:** Giúp nắm rõ luồng xử lý, công nghệ và thuật toán qua sơ đồ Mermaid trong chat và sơ đồ tương tác Archify đi sâu nhiều tầng.
- **Trong phạm vi (5 trụ cột đã chốt với người dùng):**
  - **Trụ cột 1 — Trình bày Chat siêu thân thiện:** Viết bằng tiếng Việt đời thường theo mạch Trước → Sau → Lợi ích, bỏ giới hạn cứng 8 đến 16 dòng và tự chèn sơ đồ Mermaid khi giải thích quy trình hay thuật toán.
  - **Trụ cột 2 — Tách 2 vùng rõ ràng trong Spec, Plan, Report:** Phần đầu tài liệu dành trọn cho người dùng và góc nhìn kiến trúc tổng thể; phần dưới dành riêng cho lập trình viên và kiểm thử tự động.
  - **Trụ cột 3 — Sơ đồ tương tác Archify 4 tầng mặc định:** Áp dụng mặc định cho bản xem trước thiết kế, báo cáo và Bản đồ Kiến trúc Tổng thể.
  - **Nâng cấp trải nghiệm sơ đồ:** Hộp rộng hiện đủ nhãn, nhãn mũi tên, huy hiệu công nghệ, dấu hiệu bước con, ngăn kéo 2 chế độ Người dùng/Dev và nút so sánh Trước/Sau.
  - **Trụ cột 4 — Cổng kiểm định chất lượng nội dung:** Áp dụng cho tài liệu tạo từ mốc đợt này trở đi để chặn tường chữ dài, chặn mật độ ký hiệu kỹ thuật cao ở Vùng 1, chặn câu sáo rỗng và chặn khối sơ đồ sơ sài.
  - **Trụ cột 5 — URL web kế bên mọi tệp HTML và Markdown:** Luôn đặt kèm URL web bên cạnh liên kết cục bộ khi nhắc tới Spec, Plan, Brief, Report, bản xem trước hay Bản đồ Tổng thể.
  - **Cơ chế chọn địa chỉ và máy chủ chỉ đọc:** Ưu tiên IP Tailscale nếu đang kết nối, dự phòng sang IP mạng nội bộ LAN, kèm máy chủ chỉ đọc khóa chặt trong thư mục tài liệu để mở được trên mọi thiết bị.
- **NGOÀI phạm vi:**
  - Không viết lại nội dung hơn một trăm hồ sơ cũ đã hoàn thành trước đợt này.
  - Không đẩy mã nguồn lên kho từ xa hay phát hành phiên bản mới trong phạm vi yêu cầu này.
  - Không thay đổi các tệp cấu hình cá nhân của người dùng.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã nghiên cứu sâu chuẩn ISO 24495-1, NN/g, GOV.UK, Minto SCQA, C4 Model, Gestalt, Tufte và WCAG, lưu tại `docs/notes/report-and-diagram-standard.md` |
| Interview | CÓ | Đã chốt 3 quyết định nền tảng: mức siêu thân thiện người dùng (A1), áp dụng Archify Drill-Down đồng loạt gồm Master Portal (A2), và mức QC `ultra` (A3) |
| QC độc lập (agent) | CÓ | Mức `ultra`: trọn bộ kiểm thử tự động + kiểm thử bấm thao tác thật trên Chrome DevTools MCP + hai vai trò kiểm định độc lập (`tdq-qc-tester` và `tdq-reviewer`) |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Luật kiểm chất lượng nội dung `R18` (giữ nguyên tương thích `R16` lịch sử) | `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `scripts/doc_lint.py` | Bộ kiểm thử `R18` mới và `R16` cũ đạt 100% PASS, 0 lỗi hồi quy trên tài liệu lịch sử |
| 2 | Schema mở rộng (`tech_stack`, `algorithm`, `view_group`, `subtitle`) và `Richness Gate` | `plugins/tdq-workflow-agy/scripts/archify_registry.py`, `scripts/archify_registry.py` | Unit test chặn thành công node rỗng mô tả, `summary == title`, node phức hợp thiếu `sub_flow`, và `target_node_id` chết |
| 3 | Động cơ Archify Drill-Down nâng cấp (hộp giàu chữ, nhãn mũi tên, 2 tab Người dùng/Dev, tab Trước/Sau, bấm đi sâu 4 tầng) | `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `scripts/archify_portal.py`, `scripts/tdq_archify.py` | Unit test + bấm thao tác thật trên Chrome DevTools MCP đạt 0 lỗi console, lazy shell `docs/architecture/index.html` `< 300 KB` |
| 4 | Chuẩn hóa 2 vùng, quy tắc gắn cặp `file:///` + URL web và trình bày Chat siêu thân thiện trên toàn bộ Rules, Skills, Templates và mã nhắc `PLAIN` | `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow}.md`, `plugins/tdq-workflow-agy/skills/**`, `skills/**`, `tools/patches/gate_guidance.json`, `docs/tdq/token-budget.json` | `AGENTS.md <= 2500 B`, tổng `always-on <= 5000 B`, mọi file reference `<= 3500` token, `doc_lint.py` và `agy plugin validate --strict` đạt 0 lỗi |
| 5 | Nâng cấp tương thích Master Architecture Portal với thông tin công nghệ/thuật toán và 2 tab Người dùng/Dev | `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json` | `tdq_archify.py sync-master` + `tdq_archify.py status` trả về `current`, kiểm thử trình duyệt xác nhận đủ 2 tab và đi sâu 4 tầng |
| 6 | Máy chủ xem tài liệu chỉ đọc & bộ sinh URL ưu tiên Tailscale / dự phòng IP nội bộ cho mọi tệp `.html` và `.md` | `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`, `scripts/tdq_doc_server.py`, `scripts/tdq_finish.py` | Unit test xác minh thứ tự `Tailscale -> LAN -> 127.0.0.1`, khóa chặt phạm vi `docs/`, chặn traversal/symlink, và mở thật `.html` + `.md` trả HTTP `200` trên Chrome MCP |
| 7 | Bộ kiểm thử hành vi (`red -> green`), đồng bộ 0-drift và biên bản QC `ultra` | Bộ kiểm thử tự động trong thư mục kiểm thử, `docs/tdq/qc/<slug>.md`, `docs/tdq/reports/<slug>.md` | Trọn bộ `pytest -n auto --dist=loadgroup` xanh 100%, `sync_plugin_scripts.py --check` 0 sai lệch, `tdq-qc-tester` và `tdq-reviewer` đều PASS |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| M1: Bộ kiểm chất lượng nội dung (`R18`) | `plugins/tdq-workflow-agy/scripts/doc_lint.py` | không | 1, 7 <!-- i18n-allow: canonical spec section names --> |
| M2: Schema & Richness Gate cho Node Archify | `plugins/tdq-workflow-agy/scripts/archify_registry.py` | không | 2 <!-- i18n-allow: canonical spec section names --> |
| M3: Giao diện & Bộ vẽ Archify Drill-Down | `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py` | M2 | 3, 7 <!-- i18n-allow: canonical spec section names --> |
| M4: Rules, Skills, Templates & Mã nhắc `PLAIN` | `plugins/tdq-workflow-agy/rules/**`, `plugins/tdq-workflow-agy/skills/**`, `skills/**`, `tools/patches/gate_guidance.json`, `docs/tdq/token-budget.json` | M1, M3, M6 | 4 <!-- i18n-allow: canonical spec section names --> |
| M5: Nâng cấp Master Registry, Sync & Chrome QC | `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/**`, `scripts/` (sync từ plugin) | M1, M2, M3, M4, M6 | 5, 7 <!-- i18n-allow: canonical spec section names --> |
| M6: Máy chủ Xem Tài liệu & URL Tailscale/LAN | `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py` | không | 6, 7 <!-- i18n-allow: canonical spec section names --> |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    user["Người dùng\n[Đầu vào yêu cầu]"]

    subgraph layer_chat["Vùng 1: Trình bày siêu thân thiện"]
        direction TB
        chat_prose["Văn xuôi đời thường\n[Chuẩn ISO 24495-1 · Hầu như 0 mã thô]"]
        chat_mermaid["Sơ đồ luồng trực quan\n[Mermaid · Tên dễ hiểu + Công nghệ]"]
        chat_prose --> chat_mermaid
    end

    subgraph layer_doc["Tài liệu 2 Vùng & Bộ kiểm R18"]
        direction TB
        doc_body["Spec / Plan / Report\n[Vùng 1 Người dùng | Vùng 2 Kỹ thuật]"]
        doc_gate["Bộ kiểm chất lượng nội dung\n[doc_lint R16 + R18]"]
        doc_body --> doc_gate
    end

    subgraph layer_archify["Archify Drill-Down 4 Tầng (Mặc định)"]
        direction TB
        rich_gate["Cổng kiểm độ giàu Node\n[Richness Gate · Chặn node rỗng]"]
        portal_ui["Trang HTML tương tác offline\n[Tab Trước/Sau · Tab Người dùng/Dev · Đi sâu 4 tầng]"]
        rich_gate --> portal_ui
    end

    subgraph layer_url["URL Web Mở Ngay (HTML & MD)"]
        direction TB
        ip_pick["Chọn địa chỉ ưu tiên\n[Tailscale IPv4 → LAN IP → 127.0.0.1]"]
        doc_srv["Máy chủ chỉ đọc (docs/)\n[HTML nguyên bản · MD đọc đẹp UTF-8]"]
        ip_pick --> doc_srv
    end

    user --> layer_chat
    user --> layer_doc
    layer_doc --> layer_archify
    layer_doc --> layer_url
    layer_archify --> layer_url
    doc_srv -->|"Cặp file:/// + URL web kế bên"| user
    portal_ui -->|"Bấm xem mô tả & luồng con"| user
```

Bản xem trước tương tác mẫu (Archify Drill-Down HTML chạy thật để bạn bấm thử trực tiếp) nằm tại [preview.html](2026-11-30-1607-trinh-bay-tu-nhien-archify-preview.html). Bảng đối chiếu Trước và Sau:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Trình bày trong chat | Ép trần 8–16 dòng, nén nhiều tên file và cờ lệnh vào 1 dòng dài, thiếu sơ đồ luồng | Viết thoáng bằng ngôn ngữ đời thường (gần như 0 mã thô ở Vùng 1), tự động chèn sơ đồ Mermaid có tên công nghệ và thuật toán |
| Cấu trúc Spec / Plan / Report | Chỉ kiểm mỗi 1 đoạn tóm tắt đầu trang; phần thân trộn lẫn mục cho người và cấu trúc cho máy | Tách rõ Vùng 1 (Người dùng & bức tranh lớn) ở trên và Vùng 2 (Chi tiết kỹ thuật cho Dev & test) ở dưới |
| Bộ kiểm chất lượng (`doc_lint`) | `R16` bỏ lọt gạch đầu dòng 116 từ nối bằng dấu `;` và mật độ `23` backtick/100 từ ở phần thân | Thêm `R18` (từ mốc `2026-11-30-1607`): chặn tường chữ dài, giới hạn mật độ backtick Vùng 1 `<= 3/100` từ, chặn đường dẫn/hàm thô và cụm sáo rỗng |
| Sơ đồ Archify mặc định | Chạy `--type explainer` phẳng 1 tầng; ngay cả bản drill-down có hộp `136x48` cắt chữ 18 ký tự, bỏ nhãn mũi tên và tự điền `summary = title` | Mặc định `--type drilldown` trên Spec Preview, Report và Master Portal; hộp `>= 210x78` hiển thị đủ tên, công nghệ, nút xem bước con, mũi tên có nhãn, ngăn kéo 2 tab Người dùng/Dev, tab Trước/Sau và Richness Gate |
| Đường dẫn mở tệp `.html` và `.md` | Chỉ có liên kết cục bộ `file:///`, không mở được từ điện thoại hay thiết bị khác qua mạng | Luôn đặt URL web ngay kế bên liên kết cục bộ (tự chọn IP Tailscale nếu có, không thì IP nội bộ LAN), kèm máy chủ chỉ đọc khóa phạm vi `docs/` hiển thị đẹp cả `.html` và `.md` |

## 3. Cách tiếp cận & lý do

- **Chọn:** Tái sử dụng và nâng cấp trực tiếp động cơ thuần Python + HTML/SVG tự chứa trong `archify_portal.py` / `archify_registry.py`, mở rộng `doc_lint.py` bằng luật `R18` có mốc tách biệt (`R18_MOC = "2026-11-30-1607"`), và bổ sung module độc lập `tdq_doc_server.py` chỉ đọc, lắng nghe trên đúng 1 IP Tailscale/LAN để phục vụ riêng thư mục tài liệu.
  - **Vì:** Không thêm phụ thuộc bên ngoài, chạy nhanh ở mức mili-giây, giữ an toàn `100%` cho hơn `100` tài liệu cũ và giữ nguyên hợp đồng bảo mật loopback của `archify_delivery.serve_directory()`, đồng thời giúp mở mọi tệp `.html` và `.md` trên bất kỳ thiết bị nào trong mạng Tailscale hoặc mạng nội bộ.
- **Đã loại:** Dùng thư viện giao diện nặng (React/D3 bundle ngoài) để vẽ lại Archify từ đầu — **Vì:** Sẽ làm phình kích thước tệp HTML vượt trần `300 KB` của Master Portal và phát sinh thêm bước build Node/npm phức tạp.
- **Đã loại:** Siết trực tiếp các quy tắc mới vào `R16` không có mốc mới — **Vì:** Sẽ làm đỏ hàng loạt bài kiểm thử và hồ sơ lịch sử từ ngày `2026-11-21` đến nay.
- **Đã loại:** Nới lỏng `archify_delivery.serve_directory()` mở `0.0.0.0` cho toàn kho mã nguồn — **Vì:** Làm vỡ hợp đồng bảo mật loopback hiện tại và có rủi ro lộ tệp mã nguồn hoặc tệp cấu hình ra mạng LAN.

## 3b. Năng lực & công cụ

Phán quyết chỉ nhận `DÙNG` / `KHÔNG` / `NỀN`; ưu tiên MCP-First.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Điều phối vòng đời Deep Path và là đối tượng được cập nhật quy chuẩn |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Kiểm thử bấm thao tác thật trên giao diện HTML Archify Drill-Down (M5 / QC) |
| `agy-customizations` | `builtin` | DÙNG | Đối chiếu cấu trúc rules/skills và giới hạn progressive loading của Antigravity |
| `plugin` | `builtin` | DÙNG | Xác thực gói `plugins/tdq-workflow-agy` bằng validator nghiêm ngặt |
| Đã xét 32 skill khác | `builtin/plugin/user` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước (Step-by-step):**
  1. **Bộ kiểm chất lượng nội dung `R18` (`doc_lint.py`):**
     - Lọc phạm vi tài liệu theo slug `>= R18_MOC` (`2026-11-30-1607`) trong `docs/tdq/{spec,plan,reports}/` (miễn tài liệu cũ và bỏ qua nội dung bên trong khối code fence / Mermaid).
     - Xác định **Vùng 1 (User-Facing Zone)**:
       - Với **Report:** Từ sau tiêu đề đến trước `## 3.` / `**Đã test gì**` / `## Chi tiết kỹ thuật` / `## Thời gian`.
       - Với **Spec:** Callout đầu trang + `## 1.` + `## 2c.` + `## 3d.` (trừ bảng `§2`, `§2b`, `§3b`, `§3c`, `§6`).
       - Với **Plan:** Callout đầu trang + phần tóm tắt tổng quan / `Thiết kế Trước vs Sau` (trừ các khối task `P1..Pn` và `Ownership Map`).
     - Quét `4` tiêu chí trên Vùng 1 (sau khi tách bỏ đích liên kết Markdown `[nhãn](url)` để không báo nhầm đường dẫn web hợp lệ): (a) tổng độ dài mỗi bullet/đoạn không vượt trần (`<= 60` từ mỗi bullet/đoạn để chặn tường chữ nối bằng `;`), (b) mật độ backtick `<= 3` cặp / `100` từ, (c) không chứa đường dẫn tệp thô (`a/b/c.py`), tên hàm dạng `snake_case()` hoặc cờ CLI `--flag` trong văn xuôi Vùng 1, (d) chặn các mẫu câu sáo rỗng mơ hồ ở callout tóm tắt (như *"còn vài lỗi", "được cải thiện tốt hơn", "nhiều vấn đề liên quan"* mà không nêu đối tượng cụ thể).
  2. **Cổng kiểm độ giàu Node (`validate_node_richness` trong `archify_registry.py`):**
     - Kiểm tra từng node trong đồ thị ứng viên: từ chối khi `natural_explanation.summary` rỗng, `< 15` ký tự hoặc chuẩn hóa chữ thường trùng với `title`; từ chối khi cả `what_goes_where` và `why_it_exists` đều trống.
     - Kiểm tra tính toàn vẹn liên kết: mọi `target_node_id` và `cycle_back_to` trong `sub_flow.steps` phải trỏ tới một `node_id` có thật trong từ điển `nodes`.
     - Kiểm tra bắt buộc phân rã luồng con: khi `strict=True` và đồ thị có nhiều hơn `1` node, mọi `root_flow` (hoặc node gắn `requires_subflow=True`) phải có `sub_flow.steps` không rỗng; đồng thời mọi node cấp cao không phải nút lá phải có ít nhất `1` thông tin kỹ thuật (`tech_stack`, `algorithm` hoặc `io_contract.inputs/outputs`).
  3. **Bộ vẽ SVG & Ngăn kéo 2 chế độ (`archify_portal.py`):**
     - Nâng `buildSubflowSvg` sang bố cục thẻ rộng `220x84` (tự xuống dòng tiêu đề tối đa `2` dòng với `wrapLabel`, hiển thị dòng phụ đề / badge công nghệ ở mép dưới và huy hiệu `▶ N bước` khi `target_node` có `sub_flow`, hoặc `i Xem mô tả` với bước lá).
     - Khai báo SVG `<defs><marker id="tdq-arrow">` để vẽ mũi tên có hướng rõ ràng, đường nối thẳng/gấp khúc (`stroke-dasharray` cho nhánh phụ/lỗi) kèm hộp nhãn nền tối/sáng cho `ed.label`.
     - Thêm bộ chuyển đổi `view_group` (`Tất cả | Trước | Sau`) trên thanh điều hướng khi tồn tại cả luồng `before` và `after`.
     - Thêm bộ chuyển tab **`Người dùng` | `Dev`** ngay đầu ngăn kéo (`#portal-drawer`): tab `Người dùng` hiển thị `summary`, `what_goes_where`, `why_it_exists`, `edge_cases`, sơ đồ bước con bấm được và nút **"Đi sâu vào luồng bên trong"**; tab `Dev` hiển thị `tech_stack`, `algorithm`, `io_contract` (Đầu vào / Đầu ra / Tác động phụ) và `sources` (`path:line` + `symbol_ref`).
  4. **Bộ chọn địa chỉ ưu tiên Tailscale/LAN & Máy chủ xem tài liệu chỉ đọc (`tdq_doc_server.py`):**
     - **Ưu tiên phát hiện IP (`resolve_preview_host`):** (1) Kiểm tra Tailscale đang hoạt động (`tailscale status --json` với `BackendState == "Running"` hoặc `tailscale ip -4`, timeout `2s`; dự phòng quét giao diện mạng dải `100.64.0.0/10`) để lấy IPv4 Tailscale; (2) Nếu không có Tailscale, lấy IPv4 LAN chính thuộc dải mạng riêng RFC 1918 qua socket định tuyến UDP không gửi gói; (3) Nếu máy hoàn toàn ngoại tuyến, fallback `127.0.0.1`. Hỗ trợ ghi đè hợp lệ bằng `TDQ_PREVIEW_HOST` (chỉ nhận IP Tailscale/LAN/loopback).
     - **Bảo mật & Phạm vi phục vụ:** Chỉ lắng nghe trên đúng 1 IP riêng/Tailscale đã chọn (tuyệt đối từ chối `0.0.0.0` và IP công cộng); chỉ chấp nhận `GET`/`HEAD`; chỉ phục vụ tệp nằm trong `docs/` (và tệp `.md` gốc hợp lệ như `README.md`, `CHANGELOG.md`) thuộc danh sách phần mở rộng tài liệu/tĩnh (`.html`, `.htm`, `.md`, `.css`, `.js`, `.json`, `.svg`, `.png`, `.jpg`, `.jpeg`, `.ico`); chặn tuyệt đối `..`, symlink trỏ ra ngoài, `.env`, `.git/`, `.tdq-runtime/` và mã nguồn.
     - **Hiển thị thân thiện & Quản lý tiến trình nền:** Tệp `.html` phục vụ nguyên bản; tệp `.md` mặc định tự gói trong trang đọc HTML UTF-8 thuần Python dễ đọc (giữ bảng, tiêu đề, danh sách, khối mã và nút xem nguyên bản `?raw=1`). Quản lý một tiến trình nền duy nhất theo từng repo qua `.tdq-runtime/doc-server.json` (cổng mặc định `18470`, tự xoay đến `18490` nếu trùng cổng), kiểm tra sống qua `/__tdq_health`, tự khởi động lại khi IP Tailscale/LAN thay đổi.
     - **Quy tắc gắn URL kế bên mọi `.html`/`.md`:** `tdq_doc_server.py url <file>` và `tdq_finish.py` trả về cặp `file:///` + URL HTTP kế bên; quy tắc trình bày chat bắt buộc luôn hiển thị URL web ngay kế bên liên kết cục bộ mỗi khi nhắc tới tệp `.html` hoặc `.md`.
- **Độ phức tạp:**
  - `R18` scanner: Time $O(L)$ tuyến tính theo số dòng tài liệu, Space $O(L)$.
  - `validate_node_richness` & `buildSubflowSvg`: Time $O(V + E)$ theo số node và cạnh, Space $O(V + E)$.
  - `resolve_preview_host` & phục vụ tệp tĩnh: Time $O(1)$ theo mỗi yêu cầu (có giới hạn timeout phát hiện Tailscale `<= 2s`).
- **Ca góc hiểm:**
  - Hồ sơ lịch sử trước mốc `R18_MOC`: phải bỏ qua hoàn toàn (0 vi phạm mới).
  - Node có tiêu đề tiếng Việt có dấu dài hoặc chứa ký tự HTML đặc biệt (`< > & "`): phải thoát XSS bằng `textContent` / `html.escape` và ngắt dòng gọn theo từ, không cắt giữa ký tự có dấu.
  - Bước lá trong `sub_flow` không có `target_node_id`: khi bấm vẫn mở ngăn kéo hiển thị `label`, `summary`, `tech_badge` của chính bước đó thay vì im lặng không phản hồi.
  - Chu trình (cycle) khi bấm đi sâu: giữ nguyên cơ chế `showCycleAnchor` chống lặp vô hạn.
  - `docs/architecture/index.html` ở chế độ `lazy`: tổng dung lượng phải giữ nghiêm ngặt `< 300,000` bytes.
  - Máy bật/tắt Tailscale giữa phiên làm việc: lệnh `ensure` / `url` đối chiếu IP hiện tại với IP đang lắng nghe; nếu lệch thì khởi động lại máy chủ nền trên IP mới.
  - Truy cập trái phép trên mạng LAN tới `/../.env`, `/.git/config` hoặc tệp mã nguồn ngoài `docs/`: trả về `403`/`404`, tuyệt đối không rò rỉ dữ liệu.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Hãy xem toàn bộ tài liệu và sơ đồ như **tấm bản đồ tương tác hai mặt có mã mở nhanh**: mặt trước cho người đọc nắm ý trong 30 giây, còn mặt sau (tab Dev và Vùng 2) dành cho kỹ sư.
- **Cách khám phá:** Muốn biết bên trong một khối lớn làm gì, chỉ cần bấm vào để phóng sâu vào luồng con; cần xem trên điện thoại hay máy khác, chỉ cần bấm URL web đặt ngay kế bên.
- **Thuật ngữ:**
  - **Vùng 1 (User-Facing Zone):** Phần mở đầu tài liệu và tin nhắn chat, nơi ưu tiên tuyệt đối ngôn ngữ tự nhiên cho người dùng.
  - **Richness Gate:** Cổng kiểm tra tự động trước khi xuất HTML, buộc mọi hộp trên sơ đồ phải có mô tả thực chất thay vì để trống.
  - **Drill-Down 4 tầng:** Khả năng bấm từ luồng tổng quan đi sâu từng bước vào các quy trình con bên trong và quay ra bất cứ lúc nào qua thanh đường dẫn (breadcrumb).
  - **URL Tailscale/LAN kế bên:** Đường dẫn HTTP chỉ đọc đi kèm ngay bên cạnh mọi liên kết tệp `.html` hoặc `.md`, tự ưu tiên địa chỉ mạng riêng Tailscale nếu có và dự phòng sang IP mạng nội bộ.

## 4. Yêu cầu bắt buộc

- Mọi hàm mới hoặc sửa đổi trong `scripts/` giữ gọn `<= 50` dòng, không nuốt lỗi, bật log chuẩn ISO-8601 ra `stderr` và tắt sạch khi `TDQ_LOG=0`.
- Không để placeholder/stub; mọi đường dẫn mã hóa/đọc tệp dùng `encoding="utf-8"`; đồng bộ `0` sai lệch giữa `plugins/tdq-workflow-agy/scripts/` và `scripts/` qua `sync_plugin_scripts.py`, giữ `0` tệp `.pyc`.
- Giữ nghiêm ngặt luật ngôn ngữ 3 tầng của repo (`i18n_check.py`: chú thích/docstring code bằng tiếng Anh, chuỗi tiếng Việt hiển thị cho người dùng đánh dấu `# i18n-allow`).
- Nếu chỉnh `tools/patches/gate_guidance.json`, chạy kiểm thử `cargo test --locked` để đảm bảo mã nhúng trong Rust vẫn biên dịch và vượt bài kiểm hợp đồng `gate_guidance`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc trích từ `docs/kien-truc.md`:
- "`scripts/` **không** được import `hooks/`" — áp dụng cho `doc_lint.py`, `archify_portal.py`, `archify_registry.py`, `tdq_archify.py`, `tdq_doc_server.py`.
- "`skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill" — áp dụng khi cập nhật `skills/tdq-spec`, `skills/tdq-plan`, `skills/tdq-qc-report`.
- "ngôn ngữ chia 3 tầng — luật trong `skills/`, `agents/`, chú thích/docstring của `hooks/` + `scripts/` và chuỗi máy in ra đều viết TIẾNG ANH cố định; tài liệu sinh cho user và lời thoại viết theo `doc_lang`" — giữ nguyên cho mọi tệp sửa ở M1–M6.
- "mức QC là quyết định của USER" — đã chốt `ultra`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Thêm quy tắc trình bày vào `AGENTS.md` hoặc reference làm vượt trần ngân sách prompt (`2,500 B` / `5,000 B` / `3,500` token) | Làm đỏ `test_agy_v2_budget.py` và phình ngữ cảnh chạy nền | Chỉ thêm 1 câu neo siêu gọn trong `AGENTS.md` (`<= 2,500 B`), đặt toàn bộ quy chuẩn chi tiết ở `domain-deep-workflow.md` và các file reference (`<= 3,500` token) |
| Thêm JS/CSS cho ngăn kéo 2 tab và SVG giàu nhãn làm `docs/architecture/index.html` vượt `300 KB` | `build_portal_shell(mode="lazy")` từ chối biên dịch | Viết CSS/JS tối giản (dự kiến thêm `~4–6 KB` trên nền `206.8 KB`, vẫn còn dư `~87 KB` dưới trần `300 KB`) |
| `R18` quá nhạy gây chặn nhầm trên tài liệu cũ hoặc từ khóa tên công nghệ phổ thông (như `Python`, `Rust`, `Mermaid`) | Gây phiền khi viết Spec/Plan/Report hợp lệ | Khóa chặt theo mốc `R18_MOC = "2026-11-30-1607"`, loại bỏ đích liên kết Markdown trước khi quét, chỉ chặn đường dẫn tệp thô, cờ `--flag`, tên hàm `foo_bar()` và mật độ backtick vượt ngưỡng |
| Sửa `tools/patches/gate_guidance.json` lệch với binary Rust đã đóng gói | Cảnh báo hoặc trượt `test_gate_guidance.py` | Chạy `test_gate_guidance.py` và `cargo test --locked`; giữ nguyên danh sách 23 mã cổng và trường JSON bắt buộc |
| Mở HTTP trên IP Tailscale/LAN có nguy cơ lộ mã nguồn hoặc tệp cấu hình nhạy cảm | Rò rỉ tệp `.env`, `.git/` hoặc làm vỡ kiểm thử loopback cũ | Tách riêng `tdq_doc_server.py`, chỉ bind đúng 1 IP riêng/Tailscale (cấm `0.0.0.0`), allowlist nghiêm ngặt `docs/` + phần mở rộng tài liệu, chặn traversal/symlink và giữ nguyên `archify_delivery.serve_directory()` chỉ loopback |

## 6. QC & Definition of Done

Mọi ngưỡng số đều kèm `Đo trước` thực tế và `Dự phòng nếu trượt` theo luật R14.

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Bộ kiểm chất lượng nội dung `R18` (`doc_lint.py`) | Chặn được tường chữ dài `> 60` từ (kể cả khi nối bằng `;`), mật độ backtick Vùng 1 `> 3/100` từ, đường dẫn/hàm/cờ thô ở Vùng 1, câu sáo rỗng; không báo nhầm URL trong liên kết Markdown; `0` lỗi hồi quy trên toàn bộ tài liệu cũ trước `R18_MOC` | Báo cáo `2026-11-29-2353` dòng 8 dài `116` từ (`16` backtick) và dòng 11 dài `108` từ (`25` backtick) qua `doc_lint` với `0` lỗi | Tinh chỉnh regex loại trừ cụm ngoại lệ hợp lệ (như phiên bản `v2.0.1` hoặc tên công nghệ phổ thông) và bổ sung test biên |
| Q2 | Schema & `Richness Gate` (`archify_registry.py`) | Hỗ trợ đầy đủ `tech_stack`, `algorithm`, `view_group`, `subtitle`; `strict=True` từ chối node `summary` rỗng/`< 15` ký tự/trùng `title`, thiếu `sub_flow` ở node gốc đa tầng, hoặc `target_node_id` chết; giữ tương thích ngược `strict=False` | Hiện `archify_portal.py:941` tự fallback `summary = title`, `has_tech_stack = False`, không có `validate_node_richness` | Tách rõ `strict=True` cho CLI `render --type drilldown` và `strict=False` cho test legacy để giữ `0` vỡ ngược |
| Q3 | Giao diện SVG & Ngăn kéo 2 chế độ (`archify_portal.py`) | Hộp SVG rộng `>= 210x78` hiển thị đủ tiêu đề (không cắt 18 ký tự), nhãn mũi tên `ed.label` + đầu mũi tên, badge công nghệ, dấu hiệu `▶ N bước`, ngăn kéo 2 tab `Người dùng`/`Dev`, tab `Trước`/`Sau`, và `docs/architecture/index.html < 300,000 B` | `buildSubflowSvg` hộp `136x48` cắt chữ ở `18` ký tự, bỏ qua `ed.label`, `has_mode_toggle = False`; `docs/architecture/index.html` = `206,783 B` | Rút gọn số slice eager nạp sẵn trong `_select_eager_slices` nếu file lazy vượt `285 KB` để luôn an toàn `< 300 KB` |
| Q4 | Kiểm thử bấm thật trên Chrome DevTools MCP (`E2E UI`) | Mở trực tiếp HTML Drill-Down trên Chrome MCP: `0` lỗi console; bấm node mở tab `Người dùng` đủ mô tả tự nhiên; bấm tab `Dev` hiện công nghệ/thuật toán/I/O/nguồn; bấm node cấp cao đi sâu vào luồng con và bấm breadcrumb quay lại; chuyển tab `Trước`/`Sau` đổi sơ đồ đúng | Chưa có chế độ 2 tab hay tab Trước/Sau trên giao diện trình duyệt; `--type explainer` bấm node không hiện mô tả | Sửa trực tiếp sự kiện delegation DOM trong `_PORTAL_JS` và chạy lại chụp snapshot/console trên Chrome MCP |
| Q5 | Chuẩn trình bày Chat, Templates 2 vùng & Ngân sách Prompt | Cập nhật đồng bộ `AGENTS.md`, `domain-deep-workflow.md`, 4 skill và templates (mặc định `--type drilldown`, gỡ trần chat `8–16` dòng, quy định Mermaid, Vùng 1 siêu thân thiện và cặp `file:///` + URL kế bên cho mọi `.html`/`.md`); `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, mọi file reference `<= 3500` token | `AGENTS.md = 2,382 B`, 6 file reference `1,313–2,507` token, `report-template.md:56` khóa `8–16` dòng, `tdq-spec`/`tdq-qc-report` mặc định `--type explainer` | Chuyển phần ví dụ dài sang `docs/notes/report-and-diagram-standard.md` và trỏ liên kết ngắn trong template nếu file reference sát `3,200` token |
| Q6 | Master Portal, Đồng bộ 0-Drift, Full Pytest & QC `ultra` | `tdq_archify.py sync-master` + `status` trả `current`; `sync_plugin_scripts.py --check` `0` sai lệch; `agy plugin validate --strict` `0` lỗi; trọn bộ `pytest -n auto --dist=loadgroup` xanh `100%`; `TDQ_LOG=0` xuất `0` byte stderr; `tdq-qc-tester` và `tdq-reviewer` đều `VERDICT: PASS` với `0` lỗi P0/P1 | Hiện tại `2773 passed, 6 skipped`, `0` findings `agy plugin validate`, Master Map `20` pilot nodes chưa có `tech_stack`/`algorithm` | Nếu subagent phát hiện lỗi P0/P1, mở vòng sửa `QC1.1` (tối đa 3 vòng) và chạy lại toàn bộ kiểm định |
| Q7 | Máy chủ Xem Tài liệu & URL Tailscale/LAN (`tdq_doc_server.py`) | Unit test 100% PASS cho thứ tự ưu tiên `Tailscale -> LAN -> 127.0.0.1`, chặn `0.0.0.0`/IP công cộng/traversal/symlink/file ngoài `docs/`; mở thật qua HTTP trên Chrome MCP trả `200` cho cả `.html` (Archify Drill-Down) và `.md` (giao diện đọc UTF-8 + `?raw=1`); mọi tham chiếu `.html`/`.md` ở báo cáo đều có cặp `file:///` + URL kế bên | Hiện chưa có `tdq_doc_server.py`; `archify_delivery.py:316` khóa cứng loopback và chỉ phục vụ tiền cảnh `docs/architecture`; trên máy đo thực tế Tailscale `100.70.184.78` (`Running`) và LAN `192.168.10.188` | Nếu tường lửa hoặc cổng mặc định `18470` bận, tự xoay cổng `18470–18490` và hiển thị rõ trạng thái địa chỉ trong `tdq_doc_server.py status` |

DoD: Đạt đủ `7/7` hạng mục `Q1`–`Q7`, có bằng chứng bấm thao tác thật trên Chrome DevTools MCP (gồm mở qua URL Tailscale/LAN), `tdq_finish.py` hoàn tất không lỗi, báo cáo cuối tự áp dụng đúng chuẩn `R18` siêu thân thiện kèm Archify Drill-Down HTML mới ở trạng thái `current` và đầy đủ URL kế bên mọi tệp `.html`/`.md`.

## 7. Câu hỏi còn mở

(Rỗng — mọi quyết định cốt lõi đã được chốt trong pha phân tích.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-30-1607-trinh-bay-tu-nhien-archify-preview.manifest.json -->
<!-- manifest_digest: 8e142f6ed983219029747522814469ff6ac903eb4fd0434c12ec38afde9c4d42 -->
<!-- tdq-archify-binding:end -->