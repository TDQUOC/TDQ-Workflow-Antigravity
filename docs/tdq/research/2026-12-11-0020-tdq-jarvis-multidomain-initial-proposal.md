# Đề xuất Khởi điểm — TDQ-JARVIS (`TDQ-Workflow v2.5` Multi-Domain & Dynamic Expert Persona)

Ngày ghi nhận: 2026-12-11T00:20+07:00
Bối cảnh kế thừa: Mở rộng từ báo cáo kiểm toán Swarm `2026-12-10-2348-proactive-product-consulting-v25` (`dev@4c44cd51`).
Mục đích tệp này: Lưu trữ bản thiết kế khởi điểm `TDQ-JARVIS v2.5` vào kho mã nguồn dự án làm cơ sở đầu vào (baseline) để phiên Deep Swarm tiếp theo rà soát chéo, bóc tách lỗ hổng ẩn và tự nâng cấp (self-improve) thành bản đặc tả kiến trúc hoàn chỉnh.

---

## 1. Bài toán & Tầm nhìn Sản phẩm ("J.A.R.V.I.S. của Iron Man")

Người dùng mong muốn nâng cấp `TDQ-Workflow` lên tầm một hệ điều phối nhận thức đa năng kiểu **J.A.R.V.I.S.**:
1. **Lập trình & Xây dựng Sản phẩm hoàn chỉnh:** Giữ vững và nâng cấp mô hình *Công ty Tư vấn & Outsourcing Chủ động* (`Two-Hat`: Tư vấn mở rộng 360 độ theo 5 Software Archetypes ở đầu phễu -> Thực thi tinh gọn `TDQ:GON` khi viết code, khóa `R20-6` và đối chiếu `1-1` Spec-Plan-QC, bảo toàn `0 ms` Fast Path `L0`).
2. **Đa miền hạng nhất (First-Class Non-Coding Domains):** Xử lý sâu sắc, có phương pháp luận và trực quan hóa cao cho các tác vụ phi lập trình hoặc lai ghép:
   - **Thiết kế (`designer`):** Thiết kế UI/UX, luồng tương tác người dùng, hệ thống/sản phẩm, mockup HTML sống.
   - **Tra cứu & Nghiên cứu sâu (`deep-research`):** Đối chiếu đa nguồn, kiểm chứng chéo sự thật, phân tầng độ tin cậy, xử lý mâu thuẫn dữ liệu.
   - **Phân tích Số liệu & Phân tích Data (`data-analytics`):** Khám phá dữ liệu (EDA), kiểm định chất lượng dữ liệu, thống kê định lượng, script Python/SQL tái lập kết quả, biểu đồ & dashboard HTML tương tác.
   - **Kiểm toán Bảo mật (`security`), Kiến trúc Hệ thống (`cto`), Hạ tầng/SRE (`devops`), Phân tích Nghiệp vụ (`pm-ba-content`), Vận hành (`ops-checklist`).**
3. **Gán vai trò Chuyên gia Động (`Dynamic Expert Persona`):** Cho phép người dùng gán trực tiếp bất kỳ vai trò nào (ví dụ: *"bạn là một chuyên gia bảo mật"*, *"bạn là chuyên gia phân tích dữ liệu"*, hoặc vai trò chuyên ngành bất kỳ ngoài danh sách cứng), đồng thời tự nhận diện góc nhìn chuyên gia ngầm hoặc triệu tập Hội đồng Đa Chuyên gia khi gặp bài toán liên ngành.

---

## 2. Phát hiện từ Đợt Rà soát Mã nguồn Bước 1

### 2.1. Hạ tầng Domain Engine đang "ngủ đông" trong Rust & Python
Codebase `TDQ-Workflow v2.4.2` đã nhúng sẵn bộ định tuyến Domain `O(1)` hỗ trợ bỏ dấu tiếng Việt:
- `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:409-418` (`EMBEDDED_DOMAIN_PACKS` nhúng tĩnh 8 file JSON qua `include_str!`).
- `hooks/rust/tdq-dispatch/src/cli/scanners.rs:889-969` (`select_domain_route`, `run_domains_route` xử lý `tdq domains route --prompt ... --explicit ... --json`).
- `scripts/tdq_domains.py:32-80` (quản lý `DEFAULT_DOMAINS_DIR = scripts/defaults/domains`, `docs/tdq/domains` override và khóa `zero-downgrade`).

### 2.2. Năm Điểm Đứt Gãy Hiện Tại
1. **Không có dây nối vào Rules/Skills:** Chưa có `AGENTS.md` hay `SKILL.md` nào gọi `tdq domains route` hoặc lưu `domain_id` vào `docs/tdq/state.json` ở pha mở đầu.
2. **Schema v1 lỗi thời:** Toàn bộ 8 gói `scripts/defaults/domains/*.json` vẫn tham chiếu tên skill v1 đã bị xóa (`tdq-intake`, `tdq-build`, `tdq-lean`, `tdq-browser-test`, `tdq-checkportable`) và đặt `"default_muc_qc": "standard"` (trong khi `state.json` v6 dùng `lite|full|ultra|off`).
3. **Thiếu miền Dữ liệu & Nghiên cứu ngoài mã nguồn:** Hoàn toàn thiếu gói `data-analytics.json`; còn `research-rca.json` chỉ mô tả điều tra lỗi nội bộ codebase.
4. **Thiếu Khung Nhận thức Chuyên gia:** Các gói JSON hiện chỉ đóng vai trò cờ chặn sửa code (`escalate_on_code_edit`), chưa mang phương pháp luận, câu hỏi tư vấn chủ động, ràng buộc chống làm tắt hay rubric nghiệm thu.
5. **Thiếu Chốt Gán Vai Trò & Bộ Tổng Hợp Chuyên Gia Động:** Chưa có cơ chế nhận diện câu lệnh gán vai trò tự nhiên của người dùng (`persona_latch`) hay cơ chế sinh khung chuyên gia động cho các lĩnh vực ngoài danh sách đóng sẵn.

---

## 3. Kiến trúc Khởi điểm `TDQ-JARVIS v2.5` (3 Tầng)

### Tầng 1 — Bộ điều phối Nhận thức 2 Trục (`2-Axis Cognitive Dispatcher`)
- **Trục 1 (Độ sâu `L0` vs `L1–L3`):**
  - `L0` (Hỏi đáp nhanh, tra cứu gọn, tính nhẩm nhỏ, sửa `<= 2` file / `<= 30` LOC rõ nghĩa): Phản hồi tức thì `0 ms` thủ tục, vẫn giữ tư duy sắc bén của vai trò đang kích hoạt nhưng không tạo `state.json`, không chặn cổng duyệt.
  - `L1–L3` (Bài toán có khoảng trống nghiệp vụ, phân tích dữ liệu nhiều bảng, thiết kế sản phẩm/kiến trúc, kiểm toán bảo mật): Kích hoạt chế độ tư vấn chủ động đi trước 2 bước.
- **Trục 2 (Góc nhìn Chuyên gia — `Explicit Latch > O(1) Auto-Route > Multi-Expert Council`):**
  - Ưu tiên 1: Vai trò do người dùng gán tường minh bằng lời hoặc cờ CLI (`--domain`, `--persona`). Nếu vai trò nằm ngoài gói chuẩn, kích hoạt **5-Part Custom Persona Synthesizer**.
  - Ưu tiên 2: Tự động định tuyến `O(1)` qua `tdq domains route`.
  - Ưu tiên 3: Ghép Hội đồng Đa Chuyên gia cho tác vụ liên ngành (đặc biệt khi chạy Swarm).

### Tầng 2 — Khung Nhận thức Chuyên gia 5 Phần & 9 Gói Chuẩn (`schema_version: 2`)
Tránh "Hiệu ứng Hóa trang" (*Costume Effect*) bằng cách chuẩn hóa mọi chuyên gia theo 5 thành phần:
1. **Identity & Mandate** (Góc nhìn bảo vệ giá trị & quyền phản biện giả định sai).
2. **Formal Methodology** (Phương pháp luận chuẩn ngành).
3. **Diagnostic Probes** (3–5 câu hỏi/điểm mù bắt mạch chủ động).
4. **Anti-Shortcut Invariants** (Luật cấm làm tắt đặc thù của miền).
5. **Deliverable Shape & Domain-Adaptive QC** (Đầu ra & cổng nghiệm thu đúng bản chất miền).

Danh mục 9 gói chuẩn dự kiến nâng cấp lên `schema_version: 2`:
- `code-build`: Principal Product & Software Engineer (`Two-Hat`, 5 Software Archetypes, `TDQ:GON` khi code, `R20-6` + `TDD red->green` / `QC-CODE`).
- `data-analytics` *(Mới)*: Lead Data Scientist & Quant Analyst (`CRISP-DM` + Analytical Contract, Data Profiling `null/outlier/grain/TZ`, Pre/Post-join Row-Count Assertions, kiểm định thống kê & khoảng tin cậy, script Python/SQL tái lập + Dashboard HTML tương tác / `QC-DATA`).
- `deep-research` *(Nâng cấp từ `research-rca`)*: Principal Research & RCA Lead (Đối chiếu tam giác `>= 2` nguồn độc lập, xếp hạng uy tín nguồn, giải quyết mâu thuẫn tường minh, gắn nhãn `[Verified / Inferred / Disputed]` / `QC-RES`).
- `designer`: Principal Product & UI/UX Designer (`Story Map + Breadboarding` 0 ngõ cụt, đủ 5 trạng thái UI, `WCAG 2.2 AA`, Interactive HTML Mockup/Prototype / `QC-DES`).
- `security`: Principal Security Architect & Auditor (`STRIDE/PASTA` Threat Model, Trust Boundaries, `OWASP ASVS/Top 10`, `Impact x Likelihood`, PoC an toàn & hướng vá gốc / `QC-SEC`).
- `cto`: CTO & Systems Architect (`ADR Trade-off Matrix`, tính toán tải/độ trễ/chi phí, Failure Modes, `Archify L1–L3` / `QC-ARCH`).
- `devops`: Staff SRE & Infrastructure Engineer (IaC, Blast Radius, Rollback, SLO/Healthcheck / `QC-OPS`).
- `pm-ba-content`: Principal PM / BA & Technical Strategist (PRD, Business Rules & Edge-Case Matrix, KPI / `QC-DOC`).
- `ops-checklist`: Release & Runbook Commander (Preflight/Postflight runbook, zero-downgrade) + `custom-persona` (Bộ tổng hợp động 5 phần).

### Tầng 3 — Giao diện Trực quan "Hologram" & Tương thích Ngân sách
- **Trực quan hóa:** Phối hợp `Archify Drilldown HTML` + kỹ năng `generative_ui` (biểu đồ sống, bảng lọc dữ liệu, bản dựng UI tương tác) + phát tự động qua `Tailscale Serve HTTPS` nội bộ.
- **Bảo toàn giới hạn kỹ thuật:**
  - `AGENTS.md <= 2,500 B` (Always-On `< 5,000 B`).
  - Mọi tài liệu tham chiếu nạp lười (`product-discovery.md`, `expert-personas.md`) giữ dưới trần `R13 <= 3,500 tokens`.
  - Cô lập `R20-6` chỉ chạy cho `work_kind == "build"` thuộc miền phần mềm để không bắt bài toán Data/Design/Research làm bảng CRUDL hay viết Unit Test giả.

---

## 4. Câu hỏi Mở cho Phiên Deep Swarm Recheck & Self-Improve Tiếp Theo

1. Có lỗ hổng nào trong `hooks/rust/tdq-dispatch` (ví dụ `edit_guard_v2`, `escalate_on_code_edit`, `state_cmd.rs`, `doc_lint_cmd.rs`, `tdq_domains.py`) khi chạy thực tế các kịch bản phi lập trình (ví dụ `data-analytics` cần chạy script `.py`/`.sql` phân tích dữ liệu hoặc xuất `.html` dashboard, hay `designer` cần dựng file `.html` prototype mà bị `escalate_on_code_edit: true` chặn oan)?
2. Liệu gộp `research-rca` thành `deep-research` có làm gãy các test hiện có của `tdq_domains` / `scanners.rs` không (hay nên giữ backward-compat alias / tách `research-rca` vs `deep-research`)?
3. Làm sao để J.A.R.V.I.S. có **trí nhớ liên phiên (Working Memory / Context Continuity)** và khả năng **chuyển đổi/kết hợp vai trò mượt giữa chừng cuộc hội thoại** mà không tốn token Always-On hay gây nhiễu ngữ cảnh?
4. Các cổng `tdq lint` (`R14`, `R16`, `R18`, `R19`, `R20`) và `report-template.md` hiện có những giả định ngầm nào chỉ đúng cho code mà sẽ làm hỏng báo cáo Phân tích Số liệu, Thiết kế hoặc Kiểm toán Bảo mật?
