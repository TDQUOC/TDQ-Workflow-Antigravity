# BRIEF — Tối ưu hóa 3 pha Analyze / Spec / Plan của TDQ Workflow (Đợt 1–3: P0–P2)

Ngày: 2026-12-08 · Slug: 2026-12-08-2113-optimize-analyze-spec-plan-p0-p2 · Lane: full · Work kind: build
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn

> okay quay lại cái lượt trước mình note về {Đợt 1 — Vá lỗi và cắt độ trễ rõ rệt nhất (nên làm trước):
> Sửa lỗi gọi nhầm bản cũ và dọn bản build cũ bị sót để thao tác chuyển trạng thái không bao giờ trượt im lặng.
> Bỏ bước hỏi chọn chế độ thừa: Khi bạn nhắn duyệt kế hoạch mà không nói gì thêm thì mặc định chạy luôn theo phương án đã đề xuất; đồng thời gỡ ràng buộc vẽ sơ đồ thừa và lời hỏi chạy nhóm trên luồng làm nhanh.
> Cho bước duyệt chạy thẳng bằng lõi Rust có sẵn thay vì đẩy ngược về Python, đỡ khởi động lại nhiều lần.
> Thu gọn phạm vi kiểm tra của bản vẽ nháp (chỉ theo dõi các tệp liên quan thay vì quét cả nghìn tệp), bỏ qua khác biệt xuống dòng Windows/Mac và rút ngắn thông báo lỗi.
> Sửa bước kiểm tra công cụ đọc hiểu mã nguồn để chỉ chẩn đoán 1 lần và lọc đúng ngôn ngữ dự án đang dùng — giảm thời gian chờ từ 5 giây xuống khoảng 1–2 giây và không còn báo lỗi oan.
> Đợt 2 — Giảm lặp nội dung, tiết kiệm token và siết chất lượng: 6. Gọn hóa sơ đồ ở bước đặc tả (chỉ cần bức tranh tổng quan đủ hiểu) và kế thừa trực tiếp sang báo cáo cuối, tránh tốn công viết hai lần. 7. Cắt phần chép lại vô ích giữa bản tóm tắt, đặc tả và kế hoạch; gom 6–8 lệnh kiểm tra kế hoạch rời rạc xuống còn 2–3 bước gọn gàng. 8. Bịt các khe hở chất lượng và số liệu: Báo lỗi ngay khi các đầu việc phụ thuộc vòng tròn, chặn các lệnh kiểm thử đối phó, sửa cách đo thời gian chờ AI trên Antigravity, và dọn gọn các tệp hướng dẫn bị trùng lặp hoặc đã lỗi thời.
> Đợt 3 — Hoàn thiện thêm cho chạy nhóm và mô phỏng: 9. Mở ngoại lệ để giao diện Swarm ghi được tệp tổng quan công việc ngay từ bước phân tích mà không bị cổng bảo vệ chặn nhầm, đồng thời cập nhật bộ mô phỏng thời gian chạy nhóm theo cơ chế hàng đợi mới.} mở một request handle cả 3 luôn giúp tôi

Phân rã ban đầu:
- Mục tiêu: Thực thi trọn bộ 11 hạng mục tối ưu (`P0-1`..`P0-5`, `P1-1`..`P1-5`, `P2-1`) đã kiểm chứng từ báo cáo điều tra `2026-12-08-1137-audit-analyze-spec-plan-opt` trên nền `v2.4.1` (`dev@eecd91cf`), bảo toàn 100% chuẩn trình bày tự nhiên (`presentation-standards.md`), đồng bộ 6 bề mặt (`scripts/`, `plugins/tdq-workflow-agy/scripts/`, `skills/`, `plugins/tdq-workflow-agy/skills/`, `hooks/rust/tdq-dispatch/`, `bin/` macOS arm64 + `token-budget.json` + Master Architecture Registry).
- Ràng buộc rõ: Không ghi đè plugin toàn máy trước khi user duyệt commit; bản Windows/Linux đợi CI 3-OS; áp dụng mốc ngày `>= 2026-12-08-2113` cho luật chặt mới để không phá tài liệu và fixture cũ; QC nâng cao (`ultra`) kết hợp Swarm (worker chính dùng `Gemini 4 Hydrogen (XHigh)`).

## Hiểu & kiến thức

Nguồn kiểm chứng gốc: `docs/tdq/artifacts/2026-12-08-1137-audit-analyze-spec-plan-opt/{w1-telemetry,w2-analyze,w3-spec,w4-plan,w5-critic,note-roadmap-de-hieu}.md` và đối chiếu trực tiếp mã nguồn `v2.4.1` qua 3 worker đọc thuần Swarm (`#14 g-p0-core`, `#15 g-p15-p2-hooks`, `#16 g-p1-docs-plan`).

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py` (+ `scripts/`) | Grep + đọc nguồn `#14` | `P0-1`: Chặn lặp qua bản build cũ khi binary khớp phiên bản trả mã `20` (`DELEGATE_EXIT`), loại `target/release/` khi đã có binary đóng gói |
| `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` & `plugins/tdq-workflow-agy/scripts/tdq_state.py` (+ `scripts/`) | Grep + đọc nguồn `#14`, `#15` | `P0-2`, `P0-3`, `P1-5`: Mặc định mode theo Kế hoạch khi duyệt không ghi đè; gỡ ràng buộc `--type flow` & trần 10 dòng của `quick`, thêm R14 nhẹ cho `quick`; nối trực tiếp `doc_lint_cmd::r14/r15` & `archify_status::verify_document_and_manifest`; sửa `--type architecture` -> `drilldown`, múi giờ cục bộ `now_iso_offset`, `STATE.md` `schema 6` + `tdq state` |
| `plugins/tdq-workflow-agy/scripts/{tdq_archify,archify_artifacts,archify_portal,archify_registry}.py`, `hooks/rust/tdq-dispatch/src/cli/{archify_status,ccr_hash}.rs` | Grep + đọc nguồn `#14`, `#16` | `P0-4`, `P1-1`: Khoanh vùng manifest cho `--evidence-kind planned`, chuẩn hóa CRLF->LF khi băm tệp văn bản, loại `.venv*`/`.tdq-runtime`, giới hạn stdout `verify` (`<= 20` lý do + `--full`), parity `status --json`; profile `planned` gọn L1–L2 + `tdq archify scaffold --from-spec` |
| `plugins/tdq-workflow-agy/scripts/{tdq_lsp,lsp_module,tdq_setup}.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | Grep + đọc nguồn `#14` | `P0-5`: Bỏ chạy trùng `agent-lsp doctor` 2 lần, kiểm tra `_agy_mcp_configs()` vô điều kiện khi có `~/.gemini`, kiểm gốc module ở Bậc 6, loại `plugins/`/`docs/architecture/`/`docs/tdq/artifacts/`, lọc `doctor`/`smoke_lsp` theo ngôn ngữ thực của dự án |
| `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | Grep + đọc nguồn `#16` | `P1-2`, `P1-4`: Sửa `_r19_has_file_waiver` inline backtick, parity `r19_has_skip` không khoảng trắng, `R11` `in_fence` + đúng mã `R11`, `R16` nhận `Plain summary`, i18n EN cho `R8/R10/R16/R19`, gọn `§3b`/`§1b`/`§2b`, chặn `Test: true`/`echo`/`exit 0` & đối chiếu `Ownership Map` sau mốc `2026-12-08-2113` |
| `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,finish_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{tdq_plan_scaffold,tdq_finish,tdq_team}.py` | Grep + đọc nguồn `#16` | `P1-4`: Thêm `--check-all` (verify + wave + pair), port `--files`/`--refs`/`--emit-cards` (+ `--summary`) sang Rust, sửa lỗi dồn `T1.1` & soft-warn `§3c` rỗng sau mốc `2026-12-08-2113`, `check_wave` fail `exit 1` khi có vòng lặp `Cần:` (giữ `tdq_team.chia_dot` không crash), nhận `Interface:` tiếng Anh, phase-aware `finish --urls` |
| `hooks/rust/tdq-dispatch/src/cli/{skill_cmd,timing_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{skill_inventory,tdq_transcript,tdq_timing}.py` | Grep + đọc nguồn `#15` | `P1-5`: Tách `--files` khỏi `norm_query`/`exact_name_requested`, thêm cache plugin cho Python `skill_inventory.py`; ghép cặp tuần tự `USER_INPUT`->`PLANNER_RESPONSE` trên AGY + tách `user_gate_seconds` (`ask_question`); khóa chặt `_matches_slug` không nhận dòng rỗng slug; ổn định cache snapshot khi chạy Swarm |
| `hooks/rust/tdq-dispatch/src/events/{pre_tool_use,session_start}.rs`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/scripts/{tdq_graphify,tdq_bench}.py`, `agents/tdq-explorer.md` | Grep + đọc nguồn `#15` | `P2-1`: Ngoại lệ an toàn cho `<appData>/brain/<conv-id>/.system_generated/swarm/plan.json` trong `handle_edit_guard_v2`; nối `swarm\|invoke_subagent\|define_subagent` vào PreToolUse #1 giữ nguyên `total == 5` và gọi `handle_subagent_dispatch`; sửa thông báo `check_edit_role_scope` thêm `docs/tdq/research/`; khôi phục mốc `luat-gon` cho `session_start.rs` + `soul.md`; thêm CLI `main()` cho `tdq_graphify.py`; nâng cấp `tdq_bench.py` dùng `(eNm)`, `tcas_mode`, `Ready-Queue cap=6` & phí khởi tạo 1 lần; đồng bộ `tdq-explorer.md` |
| `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/{tdq-deep,tdq-spec,tdq-plan}/**` (+ plugin mirrors), `tdq-config.json`, `docs/kien-truc.md`, `tools/patches/{agy_manifests,skills_and_agents}.py`, `scripts/skill_tokens.py`, `docs/tdq/token-budget.json`, `docs/tdq/models/registry/**` | Grep + đọc nguồn `#14`, `#15`, `#16` | `P0-2`, `P1-1`, `P1-2`, `P1-3`: Rút gọn trùng lặp `domain-deep-workflow.md` (`7,558 B` -> `<= 4,200 B`) và `tdq-deep/SKILL.md` (`6,221 B` -> `<= 4,200 B`) giữ nguyên mọi lock của `presentation-standards.md` & Swarm opt-in; cập nhật `archify-ba.md` (bỏ link chết `Archify SKILL.md`, thêm mẫu JSON tối giản + tái dùng `node_id`); cập nhật `docs/kien-truc.md` lên `v2.4.1`; sửa `tools/patches/` theo AGY-Native v2; cập nhật `skill_tokens.py` (`KHOI_PHASE`); cập nhật `token-budget.json` & Master Registry |

Thiết kế đã chọn:
- Dùng mốc 15 ký tự `2026-12-08-2113` (đúng chuẩn `R14_MOC`/`R16_MOC`/`R18_MOC`/`R19_MOC`) cho các ràng buộc siết mới ở Đợt 2 để 100% tài liệu cũ (bao gồm 2 bộ tài liệu sáng ngày `2026-12-08-1137` và `2026-12-08-1231`) và toàn bộ test fixture lịch sử (`<= 2026-12-07-1030`) vẫn xanh nguyên vẹn.
- Mọi thay đổi CLI Python thực hiện tại nguồn chuẩn `plugins/tdq-workflow-agy/scripts/` rồi đồng bộ sang `scripts/` qua `scripts/sync_plugin_scripts.py`, và đồng bộ `skills/` <-> `plugins/tdq-workflow-agy/skills/` bằng byte LF.
- Biên dịch lại binary `bin/tdq-dispatch-darwin-arm64` và `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64` trên macOS arm64 để kiểm chứng parity trực tiếp Python <-> Rust; bản Windows/Linux để CI 3-OS dựng khi đẩy lên remote.

### Năng lực dùng được

Kết quả `tdq skill --match`:

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | builtin | DÙNG | Ghi tệp tổng quan Swarm `plan.json` (và kiểm chứng ngoại lệ `P2-1` trong `pre_tool_use.rs`) |
| `tdq-deep` | plugin:tdq-workflow-agy | NỀN | Đang điều phối luồng Deep Path của request hiện tại |
| `tdq-spec` | plugin:tdq-workflow-agy | NỀN | Chuẩn soạn Spec và Archify BA ở pha tiếp theo |
| `tdq-plan` | plugin:tdq-workflow-agy | NỀN | Chuẩn soạn Plan ở pha tiếp theo |
| `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Chuẩn kiểm thử `ultra`, báo cáo 4 mục và trình bày tự nhiên `TDQ-PRES-1..6` |
| `swarm_monitor` | builtin | KHÔNG | khác lĩnh vực |
| `debug-optimize-lcp` | plugin:chrome-devtools-plugin | KHÔNG | khác lĩnh vực |
| Đã xét 18 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Phạm vi đã chốt

- Mặt CHỌN: Thực thi trọn bộ 3 đợt tối ưu gồm vá lỗi trượt im lặng bản build cũ, bỏ bước hỏi chọn chế độ thừa, gỡ ràng buộc thừa trên luồng làm nhanh, nối lõi Rust cho cổng duyệt và kiểm tra tài liệu, khoanh vùng bản vẽ nháp và chuẩn hóa xuống dòng, khử kiểm tra công cụ ngôn ngữ chạy trùng hai lần, gọn hóa bản vẽ nháp để tái dùng sang báo cáo, giảm chép lặp giữa ba tài liệu đầu vào, gộp bước kiểm tra kế hoạch, siết phát hiện phụ thuộc vòng tròn và lệnh kiểm thử giả, sửa thống kê thời gian chờ trên Antigravity, dọn gọn tệp hướng dẫn và công cụ sinh gói, mở ngoại lệ ghi tệp tổng quan Swarm và nâng cấp bộ mô phỏng hàng đợi.
- Mặt LOẠI: Không biên dịch chéo bản chạy cho Windows hay Linux trên máy hiện tại vì hai hệ điều hành đó do hệ thống tự động trên kho mã đảm nhiệm khi đẩy lên, không tự ghi đè gói cài đặt toàn máy trước khi người dùng duyệt cam kết mã nguồn, không hạ thấp tiêu chuẩn kiểm tra bản vẽ hoàn chỉnh ở báo cáo cuối và cổng kiến trúc tổng thể, không phá khả năng tương thích ngược của các tài liệu và bộ kiểm thử đã lưu trước thời điểm mở yêu cầu này, và không bật công khai đường dẫn xem trước ra ngoài mạng nội bộ.
- Bối cảnh: Repo lõi TDQ Workflow v2.4.1 chạy trên macOS arm64, gồm lõi Rust hơn 150 bài kiểm thử đơn vị và hơn 100 tệp kiểm thử Python; mục tiêu là triển khai đồng bộ 6 bề mặt với mức kiểm thử nâng cao và hỗ trợ chạy nhóm song song.
- Mức đầu tư suy ra: đầy đủ — vì đây là thay đổi lõi xuyên suốt trạng thái, cổng kiểm duyệt, lõi Rust và chuẩn tài liệu của toàn hệ thống.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ 11 hạng mục nằm trong mã nguồn nội bộ và đã có số liệu đo thực tế từ cuộc điều tra trực tiếp trước đó |
| Interview | CÓ | 1 vòng 4 câu hỏi chốt hành vi mặc định chọn chế độ, mốc tương thích ngược, phạm vi biên dịch bản chạy và mức QC + Swarm |
| QC độc lập (agent) | CÓ | Người dùng chọn mức QC nâng cao (`ultra`) kèm Swarm chia việc song song với kiểm thử độc lập và soi lỗi chéo |

## Hỏi đáp

- Round 1 (2026-12-08T21:16:46+07:00):
  1. Hành vi mặc định bỏ bước hỏi chọn chế độ sau duyệt Kế hoạch -> User chọn: `(Recommended) Tự động chạy theo chế độ đã đề xuất trong Kế hoạch khi bạn nhắn "duyệt" (vẫn hỗ trợ ghi đè rõ ràng như "duyệt — dùng main", chỉ dừng hỏi riêng nếu Kế hoạch không ghi chế độ)` -> Chốt `A1`.
  2. Tương thích ngược cho luật chặt hơn ở Đợt 2 -> User chọn: `(Recommended) Áp dụng theo mốc ngày mới (từ 2026-12-08 trở đi) để toàn bộ tài liệu và bộ kiểm thử cũ vẫn xanh nguyên vẹn` -> Chốt `A2` (dùng mốc 15 ký tự `2026-12-08-2113` để giữ xanh cả 2 bộ tài liệu sáng `2026-12-08`).
  3. Phạm vi biên dịch Rust và cài plugin toàn máy -> User chọn: `(Recommended) Biên dịch lại bản chạy Rust cho macOS ngay trong repo để kiểm thử đầy đủ (bản Windows/Linux đợi CI khi đẩy mã), chỉ cập nhật plugin toàn máy sau khi bạn duyệt commit` -> Chốt `A3`.
  4. Mức QC và chế độ thực thi -> User chọn: `QC nâng cao (ultra) + mở Swarm chia việc song song (các worker chính dùng Gemini 4 Hydrogen XHigh)` -> Chốt `A4` (`muc_qc=ultra`, `implement_mode=subagent`, Swarm bật chính thức theo yêu cầu rõ của user).
