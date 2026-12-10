# BÁO CÁO — Kiểm toán & Cải tiến Kiến trúc Tư vấn Sản phẩm Chủ động (TDQ-Workflow v2.5)

Ngày: 2026-12-10 · Mã yêu cầu: `2026-12-10-2348-proactive-product-consulting-v25` (Swarm 5 worker, mức ultra, 4/4 DoD)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Đợt kiểm toán năm luồng song song đã rà soát toàn bộ mã nguồn thật, đo ngân sách ngữ cảnh và thử nghiệm bốn bài toán khách hàng. Kết quả giúp phát hiện sáu lỗi ẩn trong đề xuất ban đầu. Bản thiết kế mới chốt mô hình hai mũ: tư vấn sản phẩm toàn diện lúc đầu, rồi siết gọn mã nguồn lúc cài đặt mà không làm chậm sửa nhỏ.

**Trước request:** Đề xuất ban đầu mới dừng ở phác thảo khái niệm hai mũ và bảng kiểm thêm-xem-sửa-xóa. Chưa có số đo kích thước tệp quy tắc hay kiểm tra bẫy đóng gói, chưa xử lý phần mềm thời gian thực và chưa thử kịch bản lách luật.

**Sau request:** Năm thành viên đã đọc thẳng mã nguồn và đối chiếu chuẩn tư vấn để chốt bản kiến trúc mới hoàn chỉnh. Hệ thống tách năm nhóm bài toán từ lưu trữ đến robot thời gian thực, giữ nguyên tốc độ tức thì cho sửa nhỏ và khóa đối chiếu tới kiểm thử cuối.

```mermaid
flowchart LR
    U["Khách hàng nêu ý tưởng thô"] --> R{"Phân loại nhanh"}
    R -->|"Sửa nhỏ, vận hành"| F["Đi thẳng không thủ tục"]
    R -->|"Xây tính năng, sản phẩm"| C["Mũ Tư vấn: Soi 5 nhóm bài toán & Bẫy ẩn"]
    C --> P["Chào 3 rổ sản phẩm để khách tick chọn"]
    P --> S["Khóa đặc tả & Kiểm tra độ phủ MVP"]
    S --> D["Mũ Kỹ sư: Tối giản code, chạy thử E2E"]
```

**Đã test gì:** Năm thành viên phân tích độc lập mã nguồn, chạy thử công cụ đo ngân sách và đối chiếu chéo toàn bộ trích dẫn dòng lệnh. Sau đó điều phối viên kiểm chứng lại kích thước tệp quy tắc, kiểm tra ngôn ngữ, chạy bài test khởi động phiên bằng công cụ hệ thống và chạy thử bản thiết kế qua bốn kịch bản khách hàng từ ghi hình, thanh toán đến điều khiển robot và sửa cờ lệnh nhỏ.

**Kết quả test:** Đạt toàn bộ bốn tiêu chí kiểm định chất lượng ở mức cao nhất tại hồ sơ kiểm định, không phát sinh thay đổi ngoài thư mục tài liệu, không sót tệp biên dịch tạm và các bộ kiểm tra ngân sách cũng như mã khởi động đều thông qua.

### 1. Sáu phát hiện & bước nhảy chất lượng từ Swarm Red-Team

Kiểm tra trực tiếp trên repo `TDQ-Workflow-Antigravity` (`v2.4.2`, commit `10017968`) và phản biện chéo của `w5-redteam-critic` đã lật ra 6 điểm mấu chốt mà phác thảo ban đầu chưa nhìn thấy:

1. **Sự thật về `SessionStart` và bẫy nhiễm độc `already_reminded` (`session_start.rs` & `protocol.rs`):**
   - Trong `plugins/tdq-workflow-agy/hooks.json:7`, `SessionStart` chạy cờ `--silent-on-idle` (`session_start.rs:387-431`): trả `{}` khi `idle` và đúng 1 dòng `[TDQ:NEXT]` khi active (tức là bản thân `--silent-on-idle` *không* tiêm `TDQ:GON`). Tuy nhiên đường fallback non-silent (`session_start.rs:359-384`) lại tiêm `[TDQ:GON]` vào pha `analyze`/`spec` (`:368`) và ghi vết `already_reminded` (`:359`), làm mất luôn thang 7 bậc ở `implement`.
   - Khi `w3-rust-gates` đề xuất gắn `injectSteps` chung với `overwrite` (RTK rewrite) trong `PreToolUse`, `w5` phát hiện `hooks/rust/tdq-dispatch/src/protocol.rs:314-357` (`to_claude_json`) return sớm nếu `inject_steps` khác rỗng -> **rớt mất `overwrite`**. Giải pháp chuẩn: đồng bộ 2 kênh (**stdout echo ngay trong `state_cmd.rs`/`tdq_state.py`** khi đổi pha + **`TurnMeta` latch trong `PreToolUse`**, bỏ qua inject nếu `decision.overwrite.is_some()`).

2. **Ngân sách `AGENTS.md` chỉ còn 16 byte & bẫy `R13 <= 3,500 tokens`:**
   - Đo thực tế bằng `wc -c` và `token_budget.py`: `plugins/tdq-workflow-agy/rules/AGENTS.md` đang chiếm **`2,484 / 2,500 B`** (chỉ dư **16 B**!), tổng always-on (`AGENTS.md` + 5 skill descriptions `655 B` + 4 agent descriptions `420 B`) = **`3,559 / 5,000 B`**.
   - 12 file `references/*.md` hiện tại tổng **`31,415 tokens`**, trong đó `analyze-research.md` (`2,916` tok) và `interview.md` (`2,615` tok) đã gần sát trần **`R13 <= 3,500 tokens`** (chặt hơn trần `< 24,000 B` trong `tools/build_agy_plugin.py:463`). Vì vậy bản thảo `product-discovery.md` `~12.5 KB` của `w1` có nguy cơ gãy `R13`; `w5` chốt giới hạn cứng **`<= 2,800 tokens` (`~8.5–9.5 KB`)**, đồng thời nhúng thẳng bảng sanity `L1` (`~180` tok) vào `analyze-research.md §5` để luồng Express không phải đọc thêm file.

3. **12 bẫy trong `tools/build_agy_plugin.py` và `tools/patches/*` (`w2`):**
   - `build_agy_plugin.py` hiện có 12 bẫy âm thầm: (a) `cli_fixes_a.py:544` đòi `tdq_codex_mcp.py` không còn tồn tại; (b) `common_utils.py:176-223` (`ensure_utf8_import`) chèn code trước `from __future__` (gãy `skill_inventory.py:13`); (c) `skills_and_agents.py:86-96` đổi `` `Read` ``/`` `Write` `` thành `` `read_file` ``/`` `write_file` `` (cấm viết tên tool kiểu Claude trong backtick ở file skill mới); (d) `agy_manifests.py:146-263` ghi đè `AGENTS.md` và `domain-deep-workflow.md`; (e) `token-budget.json` phải đồng bộ cả 3 bản trên repo. Mọi nâng cấp `v2.5` phải dọn các bẫy này ở `P0`.

4. **CRUDL gãy trên bài toán Non-CRUD → Nâng lên 5 Archetypes + `R20-6`:**
   - Đối với hệ thống điều khiển robot (`Tron2_Control` WebSocket/Joystick), streaming hay pipeline/CLI, bắt kiểm tra *Create/Edit/Delete* là sai domain. `w1` nâng thành **5 Domain Archetypes**:
     - `A1 stateful-crudl` (CRUDL + 5 UI states + Quota + Delete cascade)
     - `A2 realtime-control` (Control Lease, Watchdog/Heartbeat, Dead-Man Switch, E-Stop về `0`, WAL/init-header recovery)
     - `A3 pipeline-cli` (Idempotency, Evals/Dry-run, Cost/Time budget, `stdout`/`stderr`/exit codes)
     - `A4 transactional-auth` (State machine thanh toán, Signed Webhook + DB `event_id` idempotency, RBAC/Tenant isolation, Audit Log)
     - `A5 internal-refactor` (`L0` hoặc refactor thuần nội bộ, miễn bề mặt người dùng)
   - `w5` bổ sung **luật `R20-6`** (`doc_lint_cmd.rs`): ngoài việc chặn `100% N/A`, `> 40% N/A` và giả mạo `A5` qua 5 nhóm signal (`UI|API|PERSIST|AUTH_TX|REALTIME`), còn **bắt buộc có `>= 1` dòng `INCLUDED` phủ đúng chiều an toàn/khôi phục lõi** của Archetype đã khai (để LLM không thể lách bằng cách "quên" viết dòng Webhook hay Watchdog).

5. **Đóng lỗ hổng Chat tự do & Express mà không làm chậm L0 (`w4` + `w5`):**
   - Bản nháp `AGENTS.md` `2,477 B` của `w4` đã test pass `R1..R6, R17` và `i18n_check.py`, giữ nguyên ngưỡng `L0` (`<= 2` file, `<= 30` LOC, ops/CLI/bug fix = `0 ms` overhead), đồng thời kích hoạt **Tư vấn 3 rổ** cho mọi yêu cầu dựng tính năng / lập dev plan trong chat tự do hoặc `/plan` (sau khi `w5` siết từ khóa để Q&A giải thích kỹ thuật không kích hoạt nhầm).
   - Ở `quick_analyze` (`L1`): kiểm tra nhanh 3 dòng trong `analyze-research.md §5`; hễ thiếu `>= 2` lát cắt MVP lớn hoặc dính miền loại trừ → tạm dừng `#QUICK`, gọi `ask_question` nâng lên `tdq state set lane=full` (xóa `plan_file` `# QUICK` cũ và chặn hạ `full -> quick` khi `downgrade_locked=true`).

6. **Kiểm soát độ trễ ASP (`28.4 phút` trung vị) & Archify Client Pitch (`w2` + `w4` + `w5`):**
   - Telemetry `docs/tdq/timing.jsonl` (`228` dòng; `N=21` full gần đây) cho thấy `ASP` trung vị là `1,706.0s` (`28.4m`). Do đó `w5` giới hạn **Pre-Spec Client/UX Skeptic (`tdq-reviewer`)** chỉ chạy ở **`L3` (`realtime-control`, `transactional-auth`, greenfield `>= 4` luồng) hoặc `muc_qc == ultra`** thay vì chạy đại trà mọi `L2`.
   - `w4` kiểm chứng Archify `ba-preview` (`6,790 B < 32 KB`, `0` lỗi HTML/strict richness) tận dụng sẵn `lane: "main"` (Core + MVP Added), `lane: "branch"` (Deferred P1/P2), `lane: "error"` (Rabbit Holes) trong `archify_portal.py` — chỉ cần `tdq archify scaffold --from-spec` giữ trần `<= 4` `mod-*` steps để không đụng giới hạn `6` steps của `archify_registry.py:698`.

---

### 2. Kiến trúc `TDQ-Workflow v2.5` hợp nhất & Kết quả Stress-Test `S1`–`S4`

| Kịch bản thử nghiệm | Archetype / Cấp độ | Khoảng trống sống còn được phát hiện tự động | Rào chắn code & QC kiểm chứng |
|---|---|---|---|
| **S1:** *"Làm tính năng Record Session"* | Hybrid `A1` + `A2` (`L2`) | List/Playback/Rename/Cascade Delete; `MediaRecorder` init-header cache + IndexedDB WAL chống mất dữ liệu khi rớt tab/crash; Quota | `§1` tag Zone 1 (`R18`), `§1c` (`M1..M4`), `R20-6` bắt buộc Recovery, `QC-F5` test crash/reload |
| **S2:** *"Thêm đăng ký gói Pro & Stripe"* | `A4 transactional-auth` (`L3`) | Stripe Checkout + Customer Portal; Signed Webhook + DB `event_id` idempotency; Grace period `past_due`; RBAC + Audit Log | `AGENTS.md` ép vào `full`, `R20-6` khóa Webhook/Auth, `tdq-reviewer` UX Skeptic rà `3DS`/dispute |
| **S3:** *"Điều khiển robot Tron2 WS/Joystick"* | `A2 realtime-control` (`L3`) | Control Lease 1 người lái; Watchdog `150–250ms` + Dead-Man Switch + E-Stop về `0`; Clamp tần số; HUD & Fault Log (không hỏi CRUDL vô lý) | `R20-6` bắt buộc Watchdog/E-Stop, `QC-F5` test rớt WS qua mock server không cần phần cứng thật |
| **S4:** *"Đổi cờ CLI & sửa parse JSON 15 dòng"* | `L0 Fast Path` | `LSP find_references` kiểm caller nội bộ; không mở `tdq state`, không pitch 3 rổ | `SessionStart --silent-on-idle` trả `{}`, **`0 ms` / `0 token`** phụ trội |

---

### 3. Lộ trình triển khai `v2.5.0` đề xuất (P0 → P1 → P2)

| Đợt | Nhóm hạng mục | Tệp chạm chính | Tiêu chí xong đo được |
|---|---|---|---|
| **P0** | Dọn 4 bẫy `build_agy_plugin.py` + `tools/patches/*`; tạo `product-discovery.md` (`<= 2,800` tok); cập nhật `AGENTS.md` (`<= 2,485 B`), `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `interview.md`, `analyze-research.md §5`; nối Hai Mũ `TDQ:CONSULT` vs `TDQ:GON` (`session_start.rs`, `pre_tool_use.rs`, `storage.rs`, `state_cmd.rs`, `tdq_state.py`); sửa `soul.md` theo Spec duyệt riêng | `tools/build_agy_plugin.py`, `tools/patches/*`, `plugins/tdq-workflow-agy/rules/*`, `skills/tdq-deep/*`, `hooks/rust/tdq-dispatch/src/{events,cli}/`, `scripts/tdq_state.py` | `AGENTS.md <= 2,500 B`, `product-discovery.md <= 2,800` tok, `build_agy_plugin.py` exit `0`, `protocol.rs` giữ nguyên RTK `overwrite`, `SessionStart --silent-on-idle` PASS |
| **P1** | Schema `discovery` (`tdq-config.json`, `config_cmd.rs`, `tdq_config.py`); Spec `§1` tags + `§1c` (`M1..Mn`); cài **`R20-1..6`** (`R20_MOC`) trong `doc_lint_cmd.rs` & `doc_lint.py` + `approve spec`; đối chiếu 1-1 `Req: §1c#M<k>` trong `--pair`, `plan --check-all`, `approve plan`; thêm `QC-F5` | `tdq-config.json`, `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd,state_cmd,config_cmd}.rs`, `scripts/{doc_lint,tdq_plan_scaffold,tdq_state,tdq_config}.py`, `skills/{tdq-spec,tdq-plan,tdq-qc-report}/` | `R20` chặn 100% spoofing S1–S3 và PASS S4/internal-refactor; `--check-all` khóa 1-1 `M1..Mn`; 100% test parity Python ↔ Rust PASS |
| **P2** | Archify 3-Bucket BA Preview (`archify-ba.md`, `tdq_archify.py` <= 6 steps); `presentation-standards.md` context `pitch`; `tdq-reviewer.md` `PRE-SPEC-UX-AUDIT` (`L3`/`ultra`); CI `build-rust-hooks.yml` chạy đủ 5 parity suite + bump lockstep `2.5.0` trên 3 OS & sync Master Registry | `skills/tdq-spec/references/archify-ba.md`, `scripts/tdq_archify.py`, `skills/tdq-qc-report/references/presentation-standards.md`, `agents/tdq-reviewer.md`, `.github/workflows/build-rust-hooks.yml` | `ba-preview` <= `12 KB` & strict PASS; `presentation-standards.md <= 3,500` tok; `tdq archify sync-master` `0` gaps; CI 3-OS `2.5.0` xanh |

---

### 4. Tài liệu & Bằng chứng Swarm đã kiểm chứng

- **Brief:** `docs/tdq/brief/2026-12-10-2348-proactive-product-consulting-v25.md`
- **5 bản ghi Swarm (`docs/tdq/artifacts/2026-12-10-2348-proactive-product-consulting-v25/`):**
  - `w1-product-methodology.md` — Nghiên cứu Consulting Discovery, 5 Archetypes, Anti-Fatigue Pitch & 12 nguồn tham khảo web.
  - `w2-codebase-token-audit.md` — Kiểm toán ngân sách `R13`, `AGENTS.md`, 12 bẫy `build_agy_plugin.py` và telemetry `228` dòng `timing.jsonl`.
  - `w3-rust-gates.md` — Thiết kế Hai Mũ `TDQ:CONSULT`/`TDQ:GON`, `R20` anti-gaming, truy vết 1-1 `§1c` ↔ Plan, và schema `discovery`.
  - `w4-consulting-ux.md` — Bản nháp `AGENTS.md 2,477 B`, luồng `quick -> full`, Archify 3-Bucket `6,790 B`, `presentation-standards.md`, và `tdq-reviewer`.
  - `w5-redteam-critic.md` — Kiểm toán chéo toàn bộ `file:line`, 6 lỗ hổng Red-Team và trace 4 kịch bản `S1`–`S4`.
- **Hồ sơ QC:** `docs/tdq/qc/2026-12-10-2348-proactive-product-consulting-v25.md`
- **Archify HTML:** `docs/tdq/reports/2026-12-10-2348-proactive-product-consulting-v25.html`

**Giới hạn:** Yêu cầu ở chế độ `investigate` (`0` tệp mã nguồn bị sửa); các mục thay đổi `soul.md` ở `P0` giữ nguyên nguyên tắc chỉ áp dụng khi người dùng duyệt ở cổng Spec của đợt triển khai `v2.5.0`. Khi chạy `cargo test session_start`, suite `session_start` đạt `5 passed`; suite Python `pytest` chưa cài sẵn trong interpreter mặc định nên đối chiếu bằng chạy trực tiếp `token_budget.py`, `i18n_check.py`, `doc_lint.py` và kiểm toán đọc-trực-tiếp mã nguồn.

**Lệch spec chờ duyệt:** không có

**Git:** Đang trên nhánh `investigate/2026-12-10-2348-proactive-product-consulting-v25` (tách từ `dev@10017968`), chỉ chứa tài liệu dưới `docs/tdq/`, chưa commit.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-10-2348-proactive-product-consulting-v25.manifest.json -->
<!-- manifest_digest: b5085dc4a108876e87667039208aaf3b4d2e6be7cbda1bc3f233af9b6a66154e -->
<!-- tdq-archify-binding:end -->