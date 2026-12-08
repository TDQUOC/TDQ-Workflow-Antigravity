# SPEC — Tối ưu hóa 3 pha Analyze / Spec / Plan của TDQ Workflow (Đợt 1–3: P0–P2)

Ngày: 2026-12-08 · Bản: 1.0 · Brief: ../brief/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Ba pha đầu của TDQ Workflow hiện chậm và dễ phát sinh lỗi ngầm. Nguyên nhân đến từ việc gọi nhầm bản dựng cũ, hỏi chọn chế độ thừa, chẩn đoán ngôn ngữ hai lần và chép lặp tài liệu. Bản nâng cấp triển khai cả ba đợt để tăng tốc, siết kiểm tra chất lượng và mở rộng chạy nhóm mà vẫn giữ nguyên dữ liệu cũ.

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

- Mục tiêu: Khắc phục triệt để các điểm nghẽn độ trễ, lỗi trượt im lặng, chép lặp tài liệu và khe hở kiểm tra chất lượng trên cả ba pha đầu của quy trình TDQ, triển khai trọn vẹn mười một hạng mục thuộc ba đợt tối ưu và giữ xanh toàn bộ tài liệu lịch sử.
- Trong phạm vi:
  - Đợt một vá lỗi nghiêm trọng và cắt độ trễ trực tiếp. Chặn lỗi rơi xuống bản dựng cũ, bỏ nhịp hỏi chọn chế độ thừa khi duyệt kế hoạch, và gỡ ràng buộc thừa trên luồng làm nhanh.
  - Đợt một còn nối thẳng lõi Rust cho bước duyệt, thu gọn phạm vi bản vẽ nháp kèm chuẩn hóa xuống dòng, và chỉ chạy chẩn đoán ngôn ngữ một lần theo đúng dự án.
  - Đợt hai cắt chép lặp và tiết kiệm ngữ cảnh. Thu gọn bản vẽ ở bước đặc tả để kế thừa sang báo cáo cuối, giảm lặp giữa ba tài liệu đầu vào, và gom kiểm tra kế hoạch còn hai đến ba bước.
  - Đợt hai còn bịt khe hở chất lượng và số liệu. Báo lỗi ngay khi đầu việc phụ thuộc vòng tròn, chặn lệnh kiểm thử đối phó, sửa đo thời gian chờ trên Antigravity, và dọn gọn hướng dẫn cũ.
  - Đợt ba hoàn thiện chạy nhóm và bộ mô phỏng. Mở ngoại lệ an toàn cho phép giao diện Swarm ghi tệp tổng quan công việc ngay từ pha phân tích và bật cổng điều phối nhóm.
  - Đợt ba còn bổ sung giao diện dòng lệnh cho công cụ đồ thị và nâng cấp bộ mô phỏng thời gian chạy nhóm theo ước lượng từng đầu việc cùng hàng đợi song song.
- NGOÀI phạm vi:
  - Không biên dịch chéo bản chạy cho Windows hay Linux trên máy hiện tại vì hai hệ điều hành đó do hệ thống tự động trên kho mã đảm nhiệm khi đẩy lên.
  - Không tự ghi đè gói cài đặt toàn máy trước khi người dùng duyệt cam kết mã nguồn và không bật công khai đường dẫn xem trước ra ngoài mạng nội bộ.
  - Không hạ thấp tiêu chuẩn kiểm tra bản vẽ hoàn chỉnh ở báo cáo cuối và cổng kiến trúc tổng thể, đồng thời không phá tương thích ngược của các tài liệu và bộ kiểm thử trước thời điểm mở yêu cầu này.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ mười một hạng mục nằm trong mã nguồn nội bộ và đã có số liệu đo trực tiếp từ cuộc điều tra thực nghiệm trước đó |
| Interview | CÓ | Một vòng bốn câu hỏi đã chốt hành vi mặc định chọn chế độ, mốc tương thích ngược, phạm vi biên dịch bản chạy và mức kiểm thử nâng cao kèm Swarm |
| QC độc lập (agent) | CÓ | Người dùng chọn mức kiểm thử nâng cao kèm Swarm chia việc song song để kiểm chứng độc lập và soi lỗi chéo |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | `P0-1`: Chặn fallthrough `DELEGATE_EXIT=20` xuống bản build cũ | `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `scripts/tdq_rust_cli.py` | Gọi qua binary khớp phiên bản trả mã `20` dừng ngay, không rơi xuống `target/release/`; `sync_plugin_scripts.py --check` `0` lệch |
| 2 | `P0-2`: Gộp chọn chế độ vào cổng duyệt Plan & sửa luồng `quick` | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `skills/tdq-{deep,plan}/**` | `approve plan` đọc `Mode thực thi:` từ Plan khi thiếu `--mode`, chỉ vào `phase="mode"` khi Plan không khai báo; `approve quick` miễn `--type flow`, chạy R14 nhẹ, hỗ trợ `--mode`; `swarm.ask_lanes == ["full"]`; bỏ trần 10 dòng ở `ROW_QUICK` |
| 3 | `P0-3`: Nối trực tiếp R14, R15 & Archify trong Rust `state_cmd.rs` + múi giờ cục bộ | `hooks/rust/tdq-dispatch/src/cli/{state_cmd,doc_lint_cmd,archify_status}.rs`, `plugins/tdq-workflow-agy/scripts/tdq_state.py` | `tdq-dispatch cli state set plan_file=...` và `approve spec\|plan\|quick` chạy trực tiếp trong Rust (`rc != 20`), parity với Python, bỏ gợi ý `--type architecture`, `now_iso_offset` khớp offset cục bộ |
| 4 | `P0-4`: Khoanh vùng manifest `planned`, chuẩn hóa LF, loại `.venv*`/`.tdq-runtime`, giới hạn stdout `verify` & parity `status --json` | `plugins/tdq-workflow-agy/scripts/{tdq_archify,archify_artifacts}.py`, `hooks/rust/tdq-dispatch/src/cli/{archify_status,ccr_hash}.rs` | Manifest `planned` chỉ băm tệp liên quan; CRLF và LF cho cùng SHA-256 trên tệp text; `.tdq-runtime`/`.venv*` bị loại; `verify` mặc định in `<= 20` lý do (`--full` in hết); Python `status --json` hoạt động ngang Rust |
| 5 | `P0-5`: Khử chạy `agent-lsp doctor` 2 lần & sửa Rung 2/6/`smoke_lsp` theo ngôn ngữ thực | `plugins/tdq-workflow-agy/scripts/{tdq_lsp,lsp_module,tdq_setup}.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | `tdq_lsp.py check` chạy `agent-lsp doctor` đúng `1` lần trong `< 2.8s`, qua Rung 2 trên máy có cả `~/.claude` & `~/.gemini`, qua Rung 6 với `hooks/rust/tdq-dispatch/Cargo.toml`, loại `plugins/`/`docs/architecture/`/`docs/tdq/artifacts/`, lọc `smoke_lsp` theo ngôn ngữ dự án |
| 6 | `P1-1`: Gọn hóa `preview-drilldown.json` (`L1–L2`), scaffold từ Spec & tái dùng `node_id` sang Report | `skills/tdq-spec/references/archify-ba.md`, `plugins/tdq-workflow-agy/scripts/{archify_registry,archify_portal,tdq_archify}.py` | `archify-ba.md` bỏ link chết `Archify SKILL.md`, có mẫu JSON tối giản + hướng dẫn tái dùng `node_id`; profile `planned` gọn `L1–L2` qua Richness Gate trong khi `committed`/Master giữ nguyên `strict=True`; có `tdq archify scaffold --from-spec` |
| 7 | `P1-2`: Giảm chép lặp Brief↔Spec↔Plan & vá lỗi `doc_lint` (`R8/R10/R11/R16/R18/R19`/EN) | `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `skills/tdq-{deep,spec,plan}/**` | Sửa `_r19_has_file_waiver` inline backtick, Rust `r19_has_skip` không khoảng trắng, `R11` `in_fence` + mã `R11`, `R16` nhận `Plain summary`, i18n EN cho `R8/R10/R16/R19`, gọn `§3b` (`DÙNG`-only hợp lệ), `§1` tránh xung đột `Mặt LOẠI` vs `R18`, bỏ backtick ở `§3d` template, giữ nguyên chuẩn `presentation-standards.md` |
| 8 | `P1-3`: Rút gọn `domain-deep-workflow.md` + `tdq-deep/SKILL.md`, cập nhật `docs/kien-truc.md`, `tools/patches/` & `skill_tokens.py` | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-deep/SKILL.md`, `docs/kien-truc.md`, `tools/patches/{agy_manifests,skills_and_agents}.py`, `scripts/skill_tokens.py`, `docs/tdq/token-budget.json` | `domain-deep-workflow.md <= 4,200 B`, `tdq-deep/SKILL.md <= 4,200 B`, `AGENTS.md <= 2,500 B`, thống nhất thứ tự `LSP -> Grep -> Graphify`, `docs/kien-truc.md` chuẩn `v2.4.1`, `tools/patches/` khớp AGY-Native v2 (`5` skills, `4` agents, `tdq-reviewer` chỉ đọc), `skill_tokens.py` đúng 5 skill v2 |
| 9 | `P1-4`: Gộp bước kiểm tra Plan (`--check-all`), port `--files`/`--emit-cards` sang Rust, phase-aware `finish` & siết DAG/Oracle | `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,finish_cmd,doc_lint_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{tdq_plan_scaffold,tdq_finish,doc_lint}.py`, `skills/tdq-plan/SKILL.md` | `tdq plan --check-all` gộp verify+wave+pair; `--files`/`--emit-cards` (`--summary`) chạy bằng Rust `< 50 ms`, sửa dồn `T1.1` & soft-warn `§3c` rỗng sau mốc `2026-12-08-2113`; `check_wave` fail `exit 1` khi có vòng lặp `Cần:` và hiểu `Interface:`; chặn `Test: true`/`echo`/`exit 0` & đối chiếu `Ownership Map` sau mốc `2026-12-08-2113`; `finish --phase spec\|plan --urls` bỏ qua bước thừa và mở server khi cần |
| 10 | `P1-5`: Vá `skill --match --files`, cache Python, AGY `USER_INPUT->PLANNER_RESPONSE`, `_matches_slug`, Swarm snap-cache & `STATE.md` | `hooks/rust/tdq-dispatch/src/cli/{skill_cmd,timing_cmd,state_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{skill_inventory,tdq_transcript,tdq_timing,tdq_state}.py` | `--files` không rò vào `norm_query`/`exact_name_requested`; Python `skill_inventory` có `.tdq-runtime/agy-plugins-cache.json`; AGY `api_request_seconds != null` + tách `user_gate_seconds`; `_matches_slug` chặn dòng rỗng slug; snap-cache loại transcript không thuộc dự án; `STATE.md` hiển thị `schema 6` + `tdq state` |
| 11 | `P2-1`: Ngoại lệ Swarm `plan.json`, nối `handle_subagent_dispatch`, `luat-gon`, CLI `tdq_graphify`, nâng cấp `tdq_bench` & đồng bộ `tdq-explorer.md` + build binary macOS arm64 + đồng bộ Registry | `hooks/rust/tdq-dispatch/src/events/{pre_tool_use,session_start}.rs`, `plugins/tdq-workflow-agy/hooks.json`, `skills/tdq-deep/references/{soul,analyze-research}.md`, `plugins/tdq-workflow-agy/scripts/{tdq_graphify,tdq_bench}.py`, `agents/tdq-explorer.md`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `docs/tdq/models/registry/**` | `plan.json` trong `.gemini/antigravity/brain/<id>/.system_generated/swarm/` qua được `--edit-guard` (chặn path traversal & symlink); `hooks.json` giữ `total == 5` nhưng chạy `handle_subagent_dispatch`; `soul.md` có mốc `luat-gon`; `tdq graphify freshness\|status\|query` chạy thật; `tdq_bench.py` đọc `(eNm)`, `tcas_mode`, `Ready-Queue cap=6` & phí setup 1 lần; `tdq-explorer.md` bỏ `tavily-backup`; binary macOS arm64 mới build qua toàn bộ kiểm thử; Master Registry `0` gaps |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `rust-cli-shim` | `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `scripts/tdq_rust_cli.py` | không | 1 |
| `state-gates` | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `tdq-config.json`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_config.py` | `doc-lint`, `archify-core` | 2, 3, 10 |
| `archify-core` | `plugins/tdq-workflow-agy/scripts/{tdq_archify,archify_artifacts,archify_portal,archify_registry}.py`, `hooks/rust/tdq-dispatch/src/cli/{archify_status,ccr_hash}.rs`, `skills/tdq-spec/references/archify-ba.md` | không | 4, 6 |
| `lsp-readiness` | `plugins/tdq-workflow-agy/scripts/{tdq_lsp,lsp_module,tdq_setup}.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | không | 5 |
| `doc-lint` | `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | không | 7, 9 |
| `plan-finish` | `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,finish_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{tdq_plan_scaffold,tdq_finish,tdq_team}.py` | `doc-lint`, `archify-core`, `state-gates` | 9 |
| `skill-telemetry` | `hooks/rust/tdq-dispatch/src/cli/{skill_cmd,timing_cmd}.rs`, `plugins/tdq-workflow-agy/scripts/{skill_inventory,tdq_transcript,tdq_timing}.py` | không | 10 |
| `hooks-swarm-bench` | `hooks/rust/tdq-dispatch/src/events/{pre_tool_use,session_start}.rs`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/scripts/{tdq_graphify,tdq_bench}.py`, `agents/tdq-explorer.md` | `state-gates` | 11 |
| `rules-skills-patches` | `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/**`, `plugins/tdq-workflow-agy/skills/**`, `docs/kien-truc.md`, `tools/patches/{agy_manifests,skills_and_agents}.py`, `scripts/skill_tokens.py`, `docs/tdq/token-budget.json`, `docs/tdq/models/registry/**` | `state-gates`, `archify-core`, `doc-lint`, `plan-finish` | 2, 6, 7, 8, 9, 11 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    A["Phân tích nhanh và chuẩn"] -->|"Kiểm tra ngôn ngữ 1 lần và ghi tổng quan Swarm"| B["Đặc tả gọn nhẹ"]
    B -->|"Bản vẽ tổng quan L1-L2 và băm tệp liên quan"| C["Duyệt bằng lõi Rust"]
    C -->|"Sinh thẻ nhanh và gộp bước kiểm tra kế hoạch"| D["Duyệt kế hoạch 1 nhịp"]
    D -->|"Mặc định chế độ đã đề xuất, chặn vòng lặp và kiểm thử giả"| E["Triển khai và Báo cáo kế thừa"]
```

HTML Trước/Sau theo [Archify BA](archify-ba.md) là nội dung chính; bảng dưới chỉ bổ trợ:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Trình tự duyệt và chế độ | Duyệt kế hoạch hay dừng thêm một lượt hỏi chọn chế độ; lệnh duyệt gọi vòng về Python và đôi khi trượt xuống bản dựng cũ | Duyệt kế hoạch tự lấy chế độ đã đề xuất trừ khi người dùng ghi đè; lõi Rust xử lý trực tiếp và không bao giờ rơi xuống bản dựng cũ |
| Công cụ kiểm tra và bản vẽ | Kiểm tra ngôn ngữ chạy chẩn đoán trùng hai lần và dễ báo lỗi oan; bản vẽ nháp băm cả nghìn tệp gây lệch giữa Windows và Mac | Chẩn đoán ngôn ngữ chạy đúng một lần theo ngôn ngữ thật của dự án; bản vẽ nháp chỉ theo dõi tệp liên quan, chuẩn hóa xuống dòng và thu gọn lỗi |
| Tài liệu, đo lường và chạy nhóm | Ba tài liệu đầu vào lặp nhiều mục; bước kiểm tra kế hoạch rời rạc; đo thời gian chờ trên Antigravity bị trống và cổng bảo vệ chặn tệp tổng quan Swarm | Giảm lặp nội dung theo mốc ngày mới, gộp kiểm tra kế hoạch, chặn phụ thuộc vòng tròn cùng lệnh kiểm thử đối phó, đo đủ thời gian chờ và mở ngoại lệ an toàn cho Swarm |

## 3. Cách tiếp cận & lý do

- Chọn: Triển khai gom 11 hạng mục theo 3 đợt trên cùng một nhánh tính năng (`P0` lõi tin cậy & tốc độ -> `P1` gọn tài liệu, gộp lệnh & đo lường -> `P2` hoàn thiện Swarm/hooks/bench), áp dụng mốc 15 ký tự `2026-12-08-2113` cho mọi luật kiểm tra chặt hơn, biên dịch lại bản macOS arm64 trong repo và đồng bộ đầy đủ 6 bề mặt.
  - Vì: Các hạng mục dùng chung cùng các module hub (`state_cmd.rs`, `doc_lint_cmd.rs`, `plan_cmd.rs`, `tdq_state.py`, `doc_lint.py`, `tdq_archify.py`); làm trong một vòng thiết kế giúp bảo toàn parity Python↔Rust, tránh sửa đi sửa lại các file luật và giảm số lần biên dịch Rust/cập nhật Registry.
- Đã loại: Tách thành 3 request nối tiếp hoặc áp dụng hồi tố các luật chặt mới cho toàn bộ tài liệu lịch sử.
  - Vì: Người dùng yêu cầu xử lý trọn cả 3 đợt trong một request và giữ xanh 100% tài liệu cùng fixture lịch sử (`<= 2026-12-08-1231`).

## 3b. Năng lực & công cụ

Phán quyết chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm_pane` | builtin | DÙNG | Ghi tệp tổng quan Swarm `plan.json` và đối chiếu đặc tả ngoại lệ `P2-1` trong `pre_tool_use.rs` |
| `tdq-deep` | plugin:tdq-workflow-agy | NỀN | Điều phối quy trình Deep Path và chuẩn Swarm của request hiện tại |
| `tdq-spec` | plugin:tdq-workflow-agy | NỀN | Chuẩn soạn Spec và Archify BA Preview |
| `tdq-plan` | plugin:tdq-workflow-agy | NỀN | Chuẩn soạn Plan và kiểm tra đối xứng hợp đồng |
| `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Chuẩn QC `ultra`, báo cáo 4 mục và trình bày tự nhiên |
| `swarm_monitor` | builtin | KHÔNG | khác lĩnh vực |
| `debug-optimize-lcp` | plugin:chrome-devtools-plugin | KHÔNG | khác lĩnh vực |
| Đã xét 18 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

### Mốc tương thích ngược thống nhất (`A2`)
- Hằng mốc mới cho toàn bộ ràng buộc siết ở Đợt 2: `OPT_V242_MOC = "2026-12-08-2113"` (định dạng 15 ký tự `YYYY-MM-DD-HHMM`, đồng bộ Python và Rust). Mọi tài liệu/fixture có tiền tố nhỏ hơn `"2026-12-08-2113"` (bao gồm toàn bộ fixture `<= 2026-12-07-1030` và 2 bộ tài liệu sáng `2026-12-08-1137`, `2026-12-08-1231`) giữ nguyên hành vi tương thích ngược.

### Đợt 1 (`P0-1`..`P0-5`)
1. **`P0-1` (`tdq_rust_cli.py`)**:
   - `_candidate_binaries(repo_root: Path | None = None) -> list[Path]`: khi có ít nhất một binary đóng gói trong `plugins/tdq-workflow-agy/bin/` hoặc `bin/`, không nối thêm `hooks/rust/tdq-dispatch/target/release/<exe>` (chỉ dùng `target/release/` khi danh sách binary đóng gói rỗng hoặc `TDQ_RUST_DEV=1`).
   - `_run_candidate_binary(...) -> tuple[str, tuple[int, str, str] | None]`: phân biệt trạng thái `"ok"`, `"delegate"` (binary khớp phiên bản trả `DELEGATE_EXIT_CODE = 20`), và `"skip"` (lỗi chạy hoặc lệch phiên bản). Khi `single_spawn=True` nhận `rc == 20`, gọi `_verify_binary(bin_path, expected_version, repo_root)` (có cache theo `(path, mtime_ns)`): nếu khớp phiên bản thì trả `"delegate"` để `try_run_rust_cli` dừng vòng lặp ngay và giao về Python; nếu lệch phiên bản thì trả `"skip"` để thử candidate kế tiếp.
2. **`P0-2` (`state_cmd.rs`, `tdq_state.py`, `tdq-config.json`, `config_cmd.rs`, `tdq_config.py`)**:
   - Thêm hàm `read_plan_declared_mode(plan_text: &str) -> Option<&'static str>` (và bản Python `_doc_mode_tu_plan(plan_text: str) -> str | None`) quét 60 dòng đầu tìm `Mode thực thi:` / `Execution mode:` trả `"main"` hoặc `"subagent"` (bỏ qua placeholder `<main|subagent>`).
   - Trong `cmd_approve` / `_cli_approve` cho `target == "plan"`: thứ tự ưu tiên chốt `implement_mode` là `parsed.mode` (`--mode`) -> `state.implement_mode` đã chốt -> `read_plan_declared_mode(plan_text)`. Nếu chốt được thì chuyển thẳng `phase = "implement"`; chỉ rơi vào `phase = "mode"` khi không có `--mode`, `state.implement_mode` rỗng và Plan không ghi rõ chế độ. Cập nhật `ROW_PLAN` bỏ câu cấm hỏi chế độ (giữ `ROW_MODE` nguyên vẹn và không ép `--mode` trong `PHASE_TABLE["plan"]["cmd"]`).
   - Trong `approve quick`: miễn cổng Archify `--type flow` trong `run_approve_archify_gate` và `_archify_gate`; chạy kiểm tra `R14` nhẹ trên mini-plan (hỗ trợ `--bo-qua-do`, bỏ qua với `work_kind=investigate` và slug `< OPT_V242_MOC`); chốt `implement_mode` từ `--mode` hoặc `Mode thực thi:` trong mini-plan; đổi `swarm.ask_lanes` thành `["full"]` ở `tdq-config.json` (root + plugin), `config_cmd.rs`, `tdq_config.py`, `interview.md`; gỡ câu `"of at most 10 lines"` ở `ROW_QUICK` đồng bộ Python/Rust (`phases-doc` khớp từng byte).
3. **`P0-3` (`state_cmd.rs`, `doc_lint_cmd.rs`, `archify_status.rs`)**:
   - Export `pub(crate) fn r14_check_text(text: &str, file_name: &str) -> Vec<(usize, String)>` và `pub(crate) fn r15_check_plan_file(path: &Path) -> Result<(), Vec<String>>` từ `doc_lint_cmd.rs`.
   - Export `pub(crate) fn verify_document_and_manifest(doc_arg: &str, man_arg: &str, project_root: &Path) -> Value` từ `archify_status.rs`; xóa bản trùng lặp nội bộ trong `state_cmd.rs` và gọi trực tiếp.
   - Nối `r15_check_plan_file` vào `validate_set_field("plan_file", ...)` và `run_approve_gates("plan" | "quick")`; nối `r14_check_text` + `--bo-qua-do` (`spec_bo_qua_do`) vào `run_approve_gates("spec" | "quick")`; gỡ `plan_needs_r15_delegate` và `spec_needs_r14_delegate`.
   - Sửa gợi ý `--type architecture` -> `--type drilldown` ở `state_cmd.rs` và `tdq_state.py`; cập nhật `now_iso_offset()` trong `state_cmd.rs` dùng `localtime_r` (Unix) / `_localtime64_s` (Windows) để xuất đúng offset cục bộ (ví dụ `+07:00`) đồng nhất với `tdq_state.py`.
4. **`P0-4` (`tdq_archify.py`, `archify_artifacts.py`, `archify_status.rs`, `ccr_hash.rs`)**:
   - Trong `_deliver_render_manifest(...)`: khi `evidence_kind == "planned"`, chỉ truyền danh sách tệp có thật được trích từ `candidate` (`sources[].path`) làm `source_paths` (hoặc `[]` nếu không tham chiếu tệp mã nguồn nào), không quét cả repo; giữ nguyên mặc định toàn repo cho `committed` và `build_manifest(..., source_paths=None)`.
   - Thêm `".tdq-runtime"` vào `EXCLUDED_DIR_NAMES` / `EXCLUDED_DIRS` / `ARCHIFY_EX_DIRS` và bỏ qua mọi thư mục bắt đầu bằng `".venv"` trên cả 3 nơi (`archify_artifacts.py`, `archify_status.rs`, `ccr_hash.rs`).
   - Trong `_hash_file` / `hash_file` / `ccr_hash`: chuẩn hóa `\r\n -> \n` (và `\r -> \n`) cho tệp văn bản UTF-8 không chứa byte `\0` trước khi tính SHA-256; giữ nguyên băm byte thô cho tệp nhị phân.
   - Trong `handle_verify` / `verify_archify_docs`: giới hạn mặc định `<= 20` phần tử trong `reasons`, kèm `"reasons_truncated": true` và `"total_reasons": N` khi vượt trần; bổ sung cờ `--full` cho `verify`/`status` và bổ sung `--json`, `--manifest` cho Python `tdq_archify.py status` để đạt parity với Rust.
5. **`P0-5` (`tdq_lsp.py`, `lsp_module.py`, `tdq_setup.py`, `config_cmd.rs`)**:
   - Trong `bac2_mcp` / `_all_mcp_configs` / `config_cmd::read_mcp_args`: kiểm tra `_agy_mcp_configs()` vô điều kiện khi có `~/.gemini/config` hoặc `~/.gemini/antigravity` (kể cả khi `~/.claude` cùng tồn tại trên máy), nhất quán với `bac4_quyen_tool`.
   - Loại tiền tố đường dẫn tương đối `plugins/`, `docs/architecture/`, `docs/tdq/artifacts/`, `docs/tdq/cache/` thống nhất ở `_language_files`, `lsp_module._file_cua_git`, `lsp_module._file_cua_cay`, và `config_cmd::collect_project_files`.
   - Trong `bac6_cau_hinh_goc_import(project)`: kiểm tra thư mục gốc trước, nếu thiếu thì kiểm tra tiếp các gốc module trả về từ `lsp_module.do_module(project)` (chấp nhận `hooks/rust/tdq-dispatch/Cargo.toml`).
   - Thêm `_doctor_args_for_project(project)` ánh xạ các ngôn ngữ thật từ `do_ngon_ngu(project)` sang tham số lọc cho `agent-lsp doctor` (chỉ chạy không lọc khi `do_ngon_ngu` rỗng); dùng chung một kết quả chẩn đoán trong suốt một phiên `kiem_mot_lenh` qua `probe_context` để `bac3_language_server` và `smoke_lsp` không bao giờ chạy `agent-lsp doctor` 2 lần.

### Đợt 2 (`P1-1`..`P1-5`)
6. **`P1-1` (`archify_registry.py`, `archify_portal.py`, `tdq_archify.py`, `archify-ba.md`)**:
   - Trong `validate_node_richness(payload, strict=True, evidence_kind=None)`: giữ nguyên `strict=True` cho `committed`, `working-tree`, Master Portal và các lời gọi mặc định; bổ sung hồ sơ `planned` gọn (`L1–L2`, `<= 6` node gốc/nhánh, miễn yêu cầu nhồi nhiều lớp `sub_flow` lá nếu các node `L1–L2` đã đủ `natural_explanation.summary`, `what_goes_where`/`why_it_exists`, và `tech_stack`/`io_contract`).
   - Thêm lệnh con `tdq archify scaffold --from-spec <spec> --out <json>` trong `tdq_archify.py` sinh khung `preview-drilldown.json` từ `§2b`/`§3c` với `node_id` ổn định để kế thừa trực tiếp sang `report-drilldown.json`.
   - Cập nhật `skills/tdq-spec/references/archify-ba.md` (giữ `<= 3,500` tokens): xóa tham chiếu chết `installed Archify SKILL.md`, nhúng mẫu JSON tối giản chuẩn, và ghi rõ hợp đồng tái dùng `node_id` từ Spec sang Report.
7. **`P1-2` (`doc_lint.py`, `doc_lint_cmd.rs`, `skills/tdq-{deep,spec,plan}/**`)**:
   - Vá lỗi parity & chính xác: `_r19_has_file_waiver` / `r19_has_file_waiver` chạy trên `clean_lines` (bỏ inline backtick); Rust `r19_has_skip` dùng `.is_none_or(...)` khớp zero-space `<!--spec-skip-r19-->`; `rule_r11` bỏ qua `in_fence` và chỉ nhận `allow R11`; `R16` nhận cả `**Plain summary:**` đồng bộ với `R18`; `R8`/`R10`/`R19` hỗ trợ thêm cột/trạng thái tiếng Anh (`Verdict`, `USE`/`BACKGROUND`/`NO`, `2b. module boundaries`, `YES`/`SKIP`).
   - Giảm lặp tài liệu (từ mốc `OPT_V242_MOC`): `§3b` hợp lệ khi chỉ giữ các dòng `DÙNG` kèm 1 dòng tóm tắt tham chiếu Brief cho phần `NỀN`/`KHÔNG`; `§1 NGOÀI phạm vi` cho phép diễn đạt tự nhiên thay vì ép chép backtick từ Brief; gỡ bọc backtick khỏi dòng mẫu `§3d` trong `spec-template.md`; làm gọn bảng lặp `Thiết kế Trước vs Sau` và `Quy tắc thi hành` ở `plan-template.md` khi đã có link Spec HTML; giữ nguyên 100% quy chuẩn `presentation-standards.md`.
8. **`P1-3` (`domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `docs/kien-truc.md`, `tools/patches/`, `skill_tokens.py`)**:
   - Rút gọn `domain-deep-workflow.md` (`7,558 B` -> `<= 4,200 B`) và `skills/tdq-deep/SKILL.md` (`6,221 B` -> `<= 4,200 B`, `<= 100` dòng) thành con trỏ pha sắc gọn, chuẩn hóa thứ tự `LSP -> Grep -> Graphify`, giữ đủ các cụm bắt buộc của chuẩn trình bày tự nhiên, Swarm opt-in, `pause --loai`, và `AGENTS.md <= 2,500 B`.
   - Cập nhật `docs/kien-truc.md` bỏ trạng thái `NHÁP 2026-08-15` và mô tả v1 lỗi thời, phản ánh đúng kiến trúc `AGY-Native v2.4.1` (Rust `tdq-dispatch`, 5 skills, 4 agents, `plugins/tdq-workflow-agy/`).
   - Cập nhật `tools/patches/agy_manifests.py` (`generate_two_tier_rules`) và `tools/patches/skills_and_agents.py` (`AGENT_FRONTMATTERS`/`transform_agents`) khớp `AGY-Native v2` (5 skills, 4 agents, `tdq-reviewer` read-only không có tool ghi, plain-chat approval gates).
   - Cập nhật `scripts/skill_tokens.py` (`KHOI_PHASE`) và `doc_lint*` (`NEEDS_TEMPLATE`) theo 5 skill v2; tính lại `docs/tdq/token-budget.json` và 2 bản `defaults/token-budget.json`.
9. **`P1-4` (`plan_cmd.rs`, `finish_cmd.rs`, `tdq_plan_scaffold.py`, `tdq_finish.py`, `doc_lint*`, `tdq-plan/SKILL.md`)**:
   - Thêm cờ `--check-all` vào `tdq plan` (Rust + Python) chạy gộp `--verify-plan` + `--check-wave` + `lint --pair` trong 1 lệnh; hoãn `tdq team assign`/`wave` sang khi `implement_mode=subagent`.
   - Port `--files`, `--refs`, `--emit-cards` và thêm `--summary` (đầu ra gọn ký hiệu chính) sang `plan_cmd.rs` đồng bộ với `tdq_plan_scaffold.py`; tách mỗi tệp thành card/nhóm độc lập khi gọi `--emit-cards --files ...` không kèm `--plan` (sửa lỗi dồn 1 `T1.1`); sau mốc `OPT_V242_MOC` (hoặc `--allow-empty-3c`), chỉ cảnh báo mềm khi Spec `§3c` thuần văn xuôi không có ký hiệu AST.
   - Trong `check_wave` (Rust + Python): thêm phát hiện chu trình đồ thị có hướng `Cần:` (DFS 3 màu) trả `exit 1` kèm chuỗi chu trình (giữ nguyên `tdq_team.chia_dot` không crash khi gặp chu trình); phân tích cả `Giao tiếp:` lẫn `Interface:` (không phân biệt hoa thường).
   - Sau mốc `OPT_V242_MOC`: chặn lệnh `Test:` đối phó (`true`, `:`, `echo ...`, `exit 0`) ở cả `doc_lint*` và `verify_plan`; đối chiếu bảng `Ownership Map` với các chủ sở hữu trong `Chạm:`/`Produces:`.
   - Trong `finish_cmd.rs` & `tdq_finish.py`: khi `--phase spec|plan` và không sửa mã nguồn/Master, `step_archify` trả `archify=skip` (không quét lại toàn repo); hỗ trợ `--skip-lint`; khi có `--urls` mặc định đảm bảo bật doc server (`ensure=True`) trừ khi truyền `--no-start` hoặc `TDQ_DOC_NO_START=1`.
10. **`P1-5` (`skill_cmd.rs`, `skill_inventory.py`, `tdq_transcript.py`, `timing_cmd.rs`, `tdq_timing.py`, `state_cmd.rs`, `tdq_state.py`)**:
    - Tách hoàn toàn `files` khỏi `norm_query`/`q_tokens`/`exact_name_requested` trong `match_skills` (Rust + Python), chỉ dùng `files` trong `file_bonus`; bổ sung đọc/ghi `.tdq-runtime/agy-plugins-cache.json` cho Python `skill_inventory.py` ngang bằng Rust.
    - Trong `tdq_transcript.py` và `timing_cmd.rs`: khi `PLANNER_RESPONSE` thiếu `completed_at`/`ended_at` và có `step_index` khác `USER_INPUT`, ghép cặp tuần tự `USER_INPUT` mở gần nhất -> `PLANNER_RESPONSE` kế tiếp theo mã lượt (`turn:{k}`) (giữ ưu tiên khớp cùng `step_index` nếu có); ghi nhận các khoảng `ask_question` tách riêng thành trường bổ sung `user_gate_seconds` (giữ nguyên 5 khóa cốt lõi `METRIC_KEYS`).
    - Trong `_matches_slug` (`tdq_timing.py`) và `parse_telemetry_entries` (`timing_cmd.rs`): khi `slug` khác rỗng, chỉ nhận các dòng telemetry có `rec["slug"] == slug` (không nhận dòng trống/thiếu `slug`).
    - Trong `_snap_fingerprints` / `timing_snap_context`: bỏ qua các bản ghi transcript khác thư mục dự án trước khi tính vân tay cache để giảm vô hiệu hóa thừa khi Swarm chạy song song.
    - Cập nhật `render_state_md` (Rust + Python) hiển thị đúng `schema 6` và câu hướng dẫn `tdq state` (giữ dòng nhắc fallback `tdq_state.py` tương thích).

### Đợt 3 (`P2-1`)
11. **`P2-1` (`pre_tool_use.rs`, `session_start.rs`, `hooks.json`, `soul.md`, `tdq_graphify.py`, `tdq_bench.py`, `tdq-explorer.md`)**:
    - Ngoại lệ Swarm `plan.json` trong `handle_edit_guard_v2`: chỉ xét sau `is_state_target` và `check_edit_role_scope`, chỉ cho coordinator (`role_opt.is_none()`), cấm NUL / `:` thừa / `Component::ParentDir` (`..`), chuẩn hóa đường dẫn thật (`canonical_or_ancestor`) cả `brain_root` lẫn đích, và chỉ mở khi phần dư sau `brain_root` khớp chính xác 4 đoạn `[conv_id, ".system_generated", "swarm", "plan.json"]`.
    - Nối `handle_subagent_dispatch`: mở rộng matcher `PreToolUse` mục 1 trong `plugins/tdq-workflow-agy/hooks.json` (và `tools/patches/agy_manifests.py`) thêm `|swarm|invoke_subagent|define_subagent` (giữ nguyên tổng số `5` entries), và định tuyến các tool này vào `handle_subagent_dispatch` trước nhánh `opts.edit_guard` trong `handle_pre_tool_use_with_options`; bổ sung `docs/tdq/research/{slug}*.md` vào thông báo từ chối của `check_edit_role_scope`.
    - Khôi phục mốc `<!-- luat-gon:bat-dau -->` ... `<!-- luat-gon:ket-thuc -->` trong `skills/tdq-deep/references/soul.md` (giữ nguyên 3 tiêu đề R9 `## When it applies`/`## What to do`/`## Self-check`, đồng bộ plugin mirror và `token-budget.json`) để `session_start.rs::filter_gon_law_body` chạy nội bộ thay vì rơi xuống `DelegatePython`.
    - Thêm hàm `main(argv=None)` vào `plugins/tdq-workflow-agy/scripts/tdq_graphify.py` (hỗ trợ `freshness`, `status`, `query`, `--json`, `--project`, `--help`, tôn trọng `TDQ_LOG=0`).
    - Nâng cấp `plugins/tdq-workflow-agy/scripts/tdq_bench.py`: đọc ước lượng `(eNm)` cho từng task (khi không có mới dùng `t_task`), đọc `team.tcas_mode` và `team.max_parallel_branches` (`cap=6`) mô phỏng theo hàng đợi `Ready-Queue` (tính phí thiết lập `t_phat` một lần theo nhánh song song thay vì nhân mỗi đợt), thêm cờ `--swarm-hooks` cho phép ước lượng task `hooks/` chạy trên nhánh Swarm, và thêm cờ `--mac-dinh` (giữ hành vi fail-closed mặc định khi thiếu `--thuc-do`).
    - Đồng bộ `agents/tdq-explorer.md` (+ plugin mirror) với `tdq-config.json` (`model: inherit` / tài liệu hóa vai trò `explorer`), gỡ tham chiếu chết `tavily-backup` khỏi `skills/tdq-deep/references/analyze-research.md`.

### Độ phức tạp & Ca góc hiểm
- **Độ phức tạp:**
  - `check_wave` phát hiện chu trình: Time $O(V + E)$, Space $O(V + E)$ với $V$ là số task và $E$ là số cạnh phụ thuộc `Cần:`.
  - `planned` Archify fingerprint: Time $O(K)$ với $K$ là số tệp thực sự được tham chiếu trong bản vẽ nháp (thay vì $O(N)$ với $N \approx 1{,}085$ tệp toàn repo), Space $O(K)$.
  - Ghép cặp AGY `USER_INPUT`->`PLANNER_RESPONSE`: Time $O(M)$ duyệt một lượt bản ghi transcript, Space $O(1)$ cho hàng đợi lượt đang mở.
- **Ca góc hiểm:**
  - Đường dẫn symlink hoặc `../` giả mạo `plan.json` trỏ ra ngoài `brain_root` -> bị từ chối fail-closed nhờ `canonical_or_ancestor` + kiểm tra 4 đoạn cố định.
  - Binary giả/cũ sai phiên bản đứng trước binary mới khi `single_spawn=True` -> `_verify_binary` xác định lệch phiên bản nên bỏ qua (`"skip"`) để gọi binary mới, còn binary đúng phiên bản trả `20` thì dừng ngay (`"delegate"`).
  - Tệp nhị phân (`.png`, `.woff2`, binary) chứa byte `0x0D 0x0A` -> hàm chuẩn hóa LF bỏ qua mọi tệp chứa `\0` hoặc không phải UTF-8 hợp lệ để không làm hỏng hash nhị phân.
  - Tài liệu và bộ kiểm thử lịch sử trước `2026-12-08-2113` -> được bảo toàn 100% nhờ hằng mốc `OPT_V242_MOC`.
  - Dự án không có mã nguồn (thư mục rỗng trong bài kiểm thử `smoke_lsp`) -> `do_ngon_ngu` rỗng rơi về `agent-lsp doctor` chuẩn để không làm gãy bài kiểm thử hiện có.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Quy trình ba pha đầu cũ giống trạm kiểm soát sân bay nơi khách bị kiểm tra hộ chiếu hai lần liên tiếp và phải điền lại cùng một tờ khai ba lượt. Bản nâng cấp dọn sạch quầy thừa, quét một lần đúng chuyến bay và nối thẳng dữ liệu đến cửa lên máy bay.
- **Thuật ngữ:**
  - Cổng duyệt tự động theo đề xuất: Cơ chế cho phép lệnh duyệt kế hoạch tự nhận chế độ thực thi đã ghi trong bản kế hoạch khi người dùng chỉ nhắn đồng ý, thay vì dừng hỏi thêm một lượt riêng.
  - Mốc ngày tương thích ngược: Đường phân giới theo thời điểm mở yêu cầu giúp các quy tắc kiểm tra chặt hơn chỉ áp dụng cho tài liệu mới mà không làm hỏng dữ liệu cũ.
  - Khoanh vùng dấu vân tay bản vẽ: Kỹ thuật chỉ theo dõi thay đổi của các tệp thực sự liên quan đến bản vẽ nháp thay vì quét toàn bộ kho mã nguồn.
  - Ghép cặp lượt chờ trên Antigravity: Cách nối mốc người dùng gửi yêu cầu với phản hồi lập kế hoạch tiếp theo theo thứ tự thời gian để đo đúng thời gian chờ AI và tách riêng thời gian chờ người dùng trả lời.

## 4. Yêu cầu bắt buộc

- Mọi script CLI và binary Rust phải bật log stderr chuẩn ISO-8601 mặc định và im lặng hoàn toàn (`0 B` stderr) khi đặt `TDQ_LOG=0`.
- Giữ chuẩn Clean Code: mỗi hàm mới hoặc sửa `<= 50` dòng (`cyc <= 10`, `cog <= 15`), không nuốt lỗi im lặng, không để stub/placeholder/TODO.
- Đồng bộ 100% 6 bề mặt: `plugins/tdq-workflow-agy/scripts/` <-> `scripts/` (`0` lệch), `skills/` <-> `plugins/tdq-workflow-agy/skills/` (`0` lệch LF), `hooks/rust/tdq-dispatch/` -> `bin/tdq-dispatch-darwin-arm64` + `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `docs/tdq/token-budget.json` + 2 bản `defaults/token-budget.json` (`<= 3,500` tokens/tệp tham chiếu), `i18n_check.py = 0`, và Master Architecture Registry (`0` gaps, `0` spine errors).
- Không để phát sinh tệp `.pyc` trong repo; không tự ý ghi đè plugin toàn máy trước khi người dùng duyệt commit; không thêm `Co-Authored-By:`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- `hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — chạm ở `hooks/rust/tdq-dispatch/src/` và `plugins/tdq-workflow-agy/scripts/`.
- `skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill — chạm ở `skills/tdq-{deep,spec,plan}/**`.
- `skills/`, `agents/`, chú thích/docstring của `hooks/` + `scripts/` và chuỗi máy in ra viết tiếng Anh cố định (`i18n_check.py` gác tầng 1–2) — chạm ở toàn bộ `skills/`, `agents/`, `scripts/`, `hooks/`.
- `AGENTS.md` giữ `<= 2,500 B`, tổng always-on `<= 5,000 B`, `hooks.json <= 5` mục trên 3 sự kiện (`SessionStart`, `PreToolUse`, `Stop`), `tdq-reviewer.md` chỉ đọc — chạm ở `plugins/tdq-workflow-agy/{rules,hooks.json,agents}/` và `tools/patches/`.
- Toàn bộ bài kiểm thử phải giữ xanh trên macOS arm64; không tự động sửa đổi cài đặt ngoài repo (đặc biệt cô lập biến `HOME` khi kiểm thử cài đặt).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Các bài kiểm thử khóa chuỗi cũ (`test_swarm_docs_opt_in`, `test_archify_gate`, `test_bench`, `test_timing`, `test_plan_scaffold`) bị đỏ khi đổi hành vi có chủ đích | Chặn cổng QC nếu không đối chiếu trước | Đã định danh toàn bộ điểm khóa từ pha phân tích; dùng mốc `2026-12-08-2113` cho luật chặt mới và cập nhật đồng bộ các bài kiểm thử gắn với thay đổi có chủ đích (`ask_lanes`, `approve quick`, `bench`, `timing`) |
| Lệch parity giữa Python CLI và Rust `tdq-dispatch` khi chuyển cổng R14/R15/Archify/`--emit-cards` sang Rust | Kết quả khác nhau tùy đường gọi `tdq` hay `python3` | Kiểm thử đối xứng trực tiếp bằng cả đường `tdq-dispatch cli ...` (`rc != 20`) lẫn `TDQ_RUST_CLI=0` trên cùng đầu vào |
| Xung đột sửa tệp giữa các Swarm worker song song khi chạm vào module hub (`state_cmd.rs`, `doc_lint_cmd.rs`) | Lỗi merge hoặc mất thay đổi | Chia Ownership Map rạch ròi theo từng đợt/tệp, mọi tác giả song song chạy trên `workspace: "branch"`, gộp tuần tự từng đợt kèm kiểm thử tích hợp trước khi `kill` |
| Ngoại lệ Swarm `plan.json` tạo kẽ hở vượt cổng `[TDQ:APPROVE]` cho tệp ngoài `docs/` | Rủi ro bảo mật hook | Chỉ mở cho coordinator, chặn `..`/NUL/symlink escape bằng `canonical_or_ancestor`, bắt buộc khớp đúng 4 phân đoạn `[conv_id, ".system_generated", "swarm", "plan.json"]` |

## 6. QC & Definition of Done

Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Chống fallthrough bản cũ (`P0-1`) | Binary khớp phiên bản trả mã `20` dừng ngay, không rơi xuống bản cũ in `{}` `rc=0` | Bản cũ trả `{}` `rc=0` (bỏ qua cổng `init`/`approve`) | Ghi nhận lỗi và giữ kiểm tra `--version` bắt buộc trước mỗi candidate |
| Q2 | Độ trễ `tdq lsp check` & số lần gọi `agent-lsp doctor` (`P0-5`) | Chạy `agent-lsp doctor` đúng `1` lần, thời gian `<= 2.8s`, qua Rung 2 và Rung 6 trên repo này (`0` báo lỗi oan) | `5,174 ms` (`2` lần gọi `doctor` tốn `4,737 ms`), fail `rc=3` (`4/8` bậc) | Ghi chênh lệch và tách cờ `--fast` nếu môi trường thiếu cache |
| Q3 | Chạy thuần Rust ở `state_cmd.rs` (`P0-2`, `P0-3`) | `tdq-dispatch cli state set plan_file=...` và `approve spec\|plan\|quick` trả `rc != 20` (0 lần delegate Python), `approve plan` tự lấy mode từ Plan khi không ghi đè | `100%` `approve spec`/`plan`/`set plan_file` rơi `DELEGATE_EXIT=20`; pha `mode` tốn trung vị `458.5s` | Giữ parity Python và bổ sung kiểm thử từng đường nhánh fail-closed |
| Q4 | Manifest `planned` gọn, chuẩn hóa LF & giới hạn stdout `verify` (`P0-4`) | Manifest `planned` không băm toàn repo (`<= 25` tệp tham chiếu), tệp CRLF và LF cho cùng SHA-256, `verify` mặc định in `<= 20` lý do (`<= 8 KB`) | Manifest `191–282 KB` (`1,043–1,519` tệp), `verify` xả `149,377 B` (`919` lý do) | Bổ sung cờ giới hạn động theo kích thước byte nếu vẫn vượt `8 KB` |
| Q5 | Gọn `preview-drilldown.json` & tái dùng `node_id` (`P1-1`) | Profile `planned` L1–L2 (`<= 6` node) qua Richness Gate và sinh được bằng `tdq archify scaffold`; `committed`/Master giữ nguyên `strict=True` | Trung bình `715` dòng (`32.4 KB`), `4/6` lần viết lại `0` `node_id` chung | Tách tham số `--profile ba-preview` tường minh nếu gây mơ hồ |
| Q6 | Sửa lỗi `doc_lint` & parity Python↔Rust (`P1-2`, `P1-4`) | `0` lỗi sai lệch parity giữa Python và Rust; sửa triệt để `R19` inline backtick, `R11` fence, `R16` `Plain summary`, i18n EN, vòng lặp `Cần:` trả `exit 1`, chặn `Test: true`/`echo`/`exit 0` sau mốc `2026-12-08-2113` | `5` lỗi sai lệch/hổng parity đã xác minh; vòng lặp `Cần:` bị cắt im lặng | Khoanh vùng từng quy tắc bằng cờ mốc ngày riêng để không ảnh hưởng tài liệu cũ |
| Q7 | Tốc độ & gọn hóa Plan (`P1-4`) | `tdq plan --check-all` gộp 3 kiểm tra trong 1 lệnh; `--emit-cards` chạy bằng Rust `<= 50 ms`; `finish --phase plan` bỏ quét Master | `--emit-cards` `687.9 ms` (`25.6 KB` dump), Step 3–5 cần `6–8` lệnh rời rạc | Giữ `--summary` mặc định và bản đầy đủ qua `--full` nếu đầu ra còn lớn |
| Q8 | Ngân sách dung lượng luật & kỹ năng (`P1-3`) | `AGENTS.md <= 2,500 B`, `domain-deep-workflow.md <= 4,200 B`, `tdq-deep/SKILL.md <= 4,200 B` (`<= 100` dòng), mọi tệp tham chiếu `<= 3,500` tokens, `i18n_check = 0` | `AGENTS.md = 2,484 B`, `domain-deep-workflow.md = 7,558 B`, `tdq-deep/SKILL.md = 6,221 B` | Chuyển thêm chi tiết ít dùng vào tệp tham chiếu chuyên biệt để giữ dưới ngưỡng |
| Q9 | Chính xác telemetry & skill match (`P1-5`) | `--files` không rò vào `exact_name_requested`; ghép cặp AGY trả `api_request_seconds != null` + tách `user_gate_seconds`; `_matches_slug` chặn `100%` dòng rỗng slug | `17/17` lượt AGY có `api_request_seconds = null`; `tdq-deep` bị đẩy lên hạng #1 bởi `--files` | Giữ `METRIC_KEYS` 5 khóa gốc ổn định và ghi cảnh báo khi transcript thiếu trường |
| Q10 | Swarm `plan.json`, hooks, `tdq_graphify` & `tdq_bench` (`P2-1`) | Coordinator ghi `plan.json` qua được `--edit-guard` (`0` path traversal), `hooks.json` giữ đúng `5` mục và kích hoạt `handle_subagent_dispatch`, `tdq graphify` chạy CLI thật, `tdq_bench` tính theo `(eNm)` + `Ready-Queue cap=6` | `plan.json` bị `[TDQ:APPROVE]` chặn 100% ở `analyze`/`plan`; `tdq_graphify` thoát trống; `tdq_bench` bỏ qua `(eNm)` | Giữ chế độ mặc định an toàn fail-closed nếu phát hiện ca góc hiểm về đường dẫn |
| Q11 | Kiểm thử toàn diện (`ultra`), đồng bộ 6 bề mặt & Registry | Toàn bộ bộ kiểm thử đơn vị Rust (`0` cảnh báo clippy), toàn bộ bộ kiểm thử Python liên quan & hồi quy, `sync_plugin_scripts --check = 0`, `diff -rq skills/ plugins/.../skills/ = 0`, `tdq_meta_gate = PASS`, `TDQ_LOG=0` = `0 B` stderr, `0 .pyc`, Master Registry `status=current` (`0` gaps), và kiểm toán độc lập `ultra` PASS | `159` bài kiểm thử Rust xanh, Master Registry `123/123` `current`, `0` drift | Dừng sửa ngay mọi hạng mục đỏ trước khi sang pha báo cáo; không bỏ qua kiểm tra |

DoD: Hoàn tất đầy đủ 11 đầu ra ở §2, toàn bộ Q1–Q11 đạt PASS, kiểm thử độc lập mức `ultra` xác nhận không có hồi quy, biên dịch xong binary macOS arm64 trong repo và hoàn thành báo cáo 4 mục kèm bản vẽ Archify kế thừa `node_id` ở trạng thái `current`.

## 7. Câu hỏi còn mở
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-08-2113-optimize-analyze-spec-plan-p0-p2-preview.manifest.json -->
<!-- manifest_digest: 96052b1d90af9e73fccba6ec96afb6c55c162dbdc8fd73f9b7fafefd7630e6dc -->
<!-- tdq-archify-binding:end -->