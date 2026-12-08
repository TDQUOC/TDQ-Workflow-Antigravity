# PLAN — Tối ưu hóa 3 pha Analyze / Spec / Plan của TDQ Workflow (Đợt 1–3: P0–P2)

Ngày: 2026-12-08 · Spec: ../spec/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Swarm 6 luồng song song theo quyết định người dùng; `tdq bench mo-phong` chọn đội (`18.4` phút so với `24.4` phút luồng chính, nhanh hơn `6.1` phút) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia mười một hạng mục thành bốn giai đoạn với ranh giới tệp tách bạch để chạy nhóm song song không xung đột. Giai đoạn đầu vá lỗi lõi và dựng hợp đồng, giai đoạn hai nối lõi Rust cùng bộ kiểm tra và đo lường. Hai giai đoạn cuối dọn tài liệu, đồng bộ sáu bề mặt và chạy kiểm thử nâng cao độc lập.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Đợt 1 Hợp đồng Lõi & Tối ưu P0 Độc lập
- P2 — Đợt 1–3 Nối Lõi Rust, Kế hoạch, Đo lường & Swarm
- P3 — Đợt 2–3 Luật, Kỹ năng, Công cụ Dựng gói & Đồng bộ 6 Bề mặt
- Cụm song song
- Luật file nóng
- P4 — Log, Kiểm thử Toàn diện & Kiểm toán Độc lập (ultra)
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`gemini-4-hydrogen-xhigh` cố định cho toàn bộ worker chính của Swarm theo quy tắc toàn cục; vai trò phụ trợ chọn thích ứng theo độ khó; mọi tác giả song song dùng `Workspace: branch`).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1–P3) | Swarm Workers (tác giả chính) | `gemini-4-hydrogen-xhigh` | `xhigh` | Bắt buộc theo quy tắc người dùng cho mọi worker chính; `Workspace: branch` |
| `implement` (P1–P3) | Integrator / Coordinator | `inherit` | `high` | Điều phối, gộp nhánh theo đợt, biên dịch binary macOS arm64 |
| `implement` (P1–P3) | Swarm Monitor (tùy chọn) | `gemini-4-carbon-low` | `low` | Giám sát tắc nghẽn nhẹ, chỉ bật nếu cần |
| `qc` (P4, `ultra`) | Verifier & Red-Team độc lập | `gemini-4-hydrogen-xhigh` | `xhigh` | Đọc thuần (`Workspace: inherit`), soi lỗi chéo và chạy lại DoD độc lập |
| `report` | Coordinator | `inherit` | `high` | Kế thừa `node_id` sang báo cáo cuối, trình bày tự nhiên |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo; mọi task P1–P3 làm theo `red -> green`, sửa nguồn chuẩn `plugins/tdq-workflow-agy/scripts/` trước khi đồng bộ sang `scripts/` ở `T3.2`.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao Swarm worker (`Workspace: branch`) · `[x]` xong (test đỏ trước → code → test xanh → tick `[x]` ngay).
3. Chạy kiểm thử đích với `PYTHONDONTWRITEBYTECODE=1` và `python3 -B -X utf8`; không để sót `.pyc`; cô lập `HOME` và dùng `TDQ_PROJECT_DIR=<tmp>` cho test chạm state/install.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push; không tự ghi đè plugin toàn máy trước khi duyệt commit.
5. `T3.2` bắt buộc đồng bộ Master Registry (`tdq archify sync-master`), bảo đảm `0 coverage_gaps` và `0 spine_errors` qua `tdq archify status` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Lõi thực thi và bước duyệt | Bước duyệt quay về Python nhiều lần, hay dừng hỏi chọn chế độ thừa và có nguy cơ trượt xuống bản dựng cũ | Lõi Rust xử lý trực tiếp mọi cổng duyệt, tự nhận chế độ đã đề xuất trong kế hoạch và chặn dứt điểm lỗi bản cũ |
| Kiểm tra ngôn ngữ và bản vẽ | Chẩn đoán ngôn ngữ chạy trùng hai lần mất năm giây; bản vẽ nháp băm cả nghìn tệp và lệch xuống dòng giữa hệ điều hành | Chẩn đoán ngôn ngữ chạy đúng một lần theo ngôn ngữ thật; bản vẽ nháp gọn, chuẩn hóa xuống dòng và tái dùng sang báo cáo cuối |
| Kiểm tra kế hoạch, đo lường và chạy nhóm | Kiểm tra kế hoạch rời rạc, cắt vòng lặp trong im lặng, bỏ trống thời gian chờ AI và chặn ghi tệp tổng quan Swarm | Gom kiểm tra một lệnh, báo lỗi vòng lặp cùng bài kiểm thử giả, đo đủ thời gian chờ và mở ngoại lệ an toàn cho Swarm |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu [2026-12-08-2113-optimize-analyze-spec-plan-p0-p2-preview.html](../spec/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2-preview.html) và manifest `current` của Spec.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI · `encoding='utf-8'` · `TDQ_LOG=0` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · mốc tương thích ngược `OPT_V242_MOC = "2026-12-08-2113"`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `_candidate_binaries` / `_run_candidate_binary` (`DELEGATE_EXIT=20`) | `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py` (`T1.1`) | `T3.2`, `T4.1`, `T4.2` |
| `archify_status::verify_document_and_manifest` & `validate_node_richness(..., evidence_kind)` | `hooks/rust/tdq-dispatch/src/cli/archify_status.rs` & `plugins/tdq-workflow-agy/scripts/archify_registry.py` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `_doctor_args_for_project` & `swarm.ask_lanes = ["full"]` | `plugins/tdq-workflow-agy/scripts/tdq_lsp.py` & `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` (`T1.3`) | `T3.1`, `T3.2`, `T4.2` |
| `doc_lint_cmd::r14_check_text` & `r15_check_plan_file` & `OPT_V242_MOC` | `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` & `plugins/tdq-workflow-agy/scripts/doc_lint.py` (`T1.4`) | `T2.1`, `T2.2`, `T3.1`, `T3.2` |
| `read_plan_declared_mode` & Rust direct `approve` / `set plan_file` | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` & `plugins/tdq-workflow-agy/scripts/tdq_state.py` (`T2.1`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| `tdq plan --check-all` / Rust `--files` / `--emit-cards` & phase-aware `finish` | `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,finish_cmd}.rs` (`T2.2`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |
| `match_skills` (`--files` isolated) & AGY `USER_INPUT->PLANNER_RESPONSE` + `_matches_slug` | `hooks/rust/tdq-dispatch/src/cli/{skill_cmd,timing_cmd}.rs` (`T2.3`) | `T3.2`, `T4.1`, `T4.2` |
| Swarm `plan.json` guard exemption, `handle_subagent_dispatch` wiring, `tdq_graphify` CLI & `tdq_bench` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` & `plugins/tdq-workflow-agy/hooks.json` (`T2.4`) | `T3.1`, `T3.2`, `T4.1`, `T4.2` |

## P1 — Đợt 1 Hợp đồng Lõi & Tối ưu P0 Độc lập

- [x] **T1.1** (e15m) Vá `P0-1` chặn fallthrough `DELEGATE_EXIT=20` và loại `target/release/` khi đã có binary đóng gói — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_rust_cli.py tests/test_wave2_python_cli.py -q`
  - Req: `Spec §2 #1, §3c P0-1` · Ngoài phạm vi: `GIỮ NGUYÊN` thứ tự ưu tiên `plugins/` -> `bin/` và khả năng nhảy qua binary sai phiên bản
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `tests/test_tdq_rust_cli.py`
  - Cần: Không
  - Giao tiếp: Consumes: `DELEGATE_EXIT_CODE=20` | Produces: `p0_1_rust_cli_delegate_guard`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py` tại `_candidate_binaries()`, `_run_candidate_binary()`, `try_run_rust_cli()`
  - Trước → Sau: `rc == 20` trả `None` khiến vòng lặp thử bản cũ `target/release/` in `{}` `rc=0` → phân biệt `("delegate", None)` vs `("skip", None)` và ẩn `target/release/` khi đã có binary đóng gói
  - Tiêu chí chấp nhận (EARS): KHI binary khớp phiên bản trả mã thoát `20`, HỆ THỐNG PHẢI dừng ngay và giao về Python, không gọi bản cũ phía sau
  - Logic cốt lõi: Khi `single_spawn=True` nhận `rc==20`, xác minh `_verify_binary` (cache `(path, mtime_ns)`) để trả `"delegate"` nếu khớp hoặc `"skip"` nếu lệch; chỉ thêm `target/release/` khi chưa có binary đóng gói hoặc `TDQ_RUST_DEV=1`
  - Ca góc hiểm & Assert: `stale_bin` (phiên bản sai) đứng trước `fresh_bin` vẫn được bỏ qua sang `fresh_bin`; `assert try_run_rust_cli(...) is None and calls == [fresh_bin]`

- [x] **T1.2** (e25m) Triển khai `P0-4` và `P1-1` lõi Archify (manifest `planned` gọn, chuẩn hóa LF, loại `.venv*`/`.tdq-runtime`, cap `verify`, `status --json`, profile L1–L2 & `scaffold`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked archify -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_archify.py tests/test_archify_artifacts.py tests/test_archify_richness.py -q`
  - Req: `Spec §2 #4, #6, §3c P0-4, P1-1` · Ngoài phạm vi: `GIỮ NGUYÊN` `strict=True` cho `committed`, `working-tree`, Master Portal và `build_manifest(..., source_paths=None)`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `plugins/tdq-workflow-agy/scripts/archify_artifacts.py`, `plugins/tdq-workflow-agy/scripts/archify_registry.py`, `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`, `hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs`, `tests/test_tdq_archify.py`
  - Cần: Không
  - Giao tiếp: Consumes: `candidate JSON & manifest schema` | Produces: `archify_status_verify_document_and_manifest`, `p0_4_p1_1_archify_core`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_archify.py` tại `_deliver_render_manifest()`, `handle_status()`, `handle_verify()`, `plugins/tdq-workflow-agy/scripts/archify_artifacts.py` tại `_hash_file()`, `plugins/tdq-workflow-agy/scripts/archify_registry.py` tại `validate_node_richness()`, `hooks/rust/tdq-dispatch/src/cli/archify_status.rs` tại `hash_file()`, `verify_document_and_manifest()`, `verify_archify_docs()`
  - Trước → Sau: Manifest `planned` băm toàn repo CRLF và xả `149 KB` stdout khi stale → chỉ băm tệp `sources[].path` tham chiếu, chuẩn hóa `\r\n->\n` cho tệp text UTF-8, loại `.tdq-runtime`/`.venv*`, giới hạn `<= 20` lý do (`--full` in hết), export `pub(crate) verify_document_and_manifest`, thêm profile `planned` L1–L2 và `tdq archify scaffold --from-spec`
  - Tiêu chí chấp nhận (EARS): KHI băm cùng tệp văn bản với CRLF và LF hoặc kiểm tra manifest `planned` bị stale, HỆ THỐNG PHẢI cho cùng SHA-256 và giới hạn mặc định `<= 20` lý do kèm `reasons_truncated`
  - Logic cốt lõi: Chỉ chuẩn hóa `\r\n/\r -> \n` khi tệp không chứa `\0` và giải mã được UTF-8; bổ sung `--json`/`--manifest` cho Python `status` và `--full` cho `verify` đồng bộ Rust
  - Ca góc hiểm & Assert: Tệp nhị phân chứa byte `0x0D 0x0A` giữ nguyên băm byte thô; `assert hash_crlf == hash_lf and len(out["reasons"]) <= 20 and out["reasons_truncated"] is True`

- [x] **T1.3** (e25m) Triển khai `P0-5` sửa `tdq_lsp.py` (chạy `doctor` 1 lần theo ngôn ngữ dự án, Rung 2/6, lọc `plugins/`/`docs/`) và đổi `swarm.ask_lanes` thành `["full"]` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked config_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_lsp.py tests/test_lsp_module.py tests/test_tdq_setup.py tests/test_swarm_config.py -q`
  - Req: `Spec §2 #2, #5, §3c P0-2, P0-5` · Ngoài phạm vi: `GIỮ NGUYÊN` fallback `agent-lsp doctor` khi thư mục dự án rỗng không có tệp mã nguồn
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_lsp.py`, `plugins/tdq-workflow-agy/scripts/lsp_module.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `tests/test_tdq_lsp.py`, `tests/test_swarm_config.py`
  - Cần: Không
  - Giao tiếp: Consumes: `tdq_readiness.probe_context` | Produces: `p0_5_lsp_and_ask_lanes_config`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_lsp.py` tại `bac2_mcp()`, `_chay_doctor()`, `bac3_language_server()`, `bac6_cau_hinh_goc_import()`, `kiem_mot_lenh()`, `plugins/tdq-workflow-agy/scripts/lsp_module.py` tại `do_module()`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py` tại `smoke_lsp()`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` tại `read_mcp_args()`, `collect_project_files()`
  - Trước → Sau: `check` gọi `doctor` 2 lần (`5.17s`), fail oan Rung 2 khi có `~/.claude` + `~/.gemini`, fail Rung 6 vì `Cargo.toml` ở module con, và hỏi Swarm trên `quick` → memoize 1 lần chạy `doctor` lọc theo `do_ngon_ngu`, kiểm `_agy_mcp_configs()` vô điều kiện, kiểm gốc module ở Rung 6, loại `plugins/`/`docs/architecture/`/`docs/tdq/artifacts/`, và `swarm.ask_lanes = ["full"]`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq lsp check` trên repo có Python và Rust, HỆ THỐNG PHẢI gọi `agent-lsp doctor` đúng `1` lần theo ngôn ngữ dự án và vượt qua Rung 2 cùng Rung 6
  - Logic cốt lõi: Đồng bộ danh sách tiền tố bỏ qua giữa `_language_files`, `lsp_module._file_cua_git`/`_cay` và `config_cmd::collect_project_files`; ánh xạ ngôn ngữ dự án sang tham số lọc cho cả `_chay_doctor` và `smoke_lsp`
  - Ca góc hiểm & Assert: Khi `~/.claude` và `~/.gemini` cùng tồn tại hoặc `do_ngon_ngu` rỗng; `assert doctor_calls == 1 and r2["dat"] is True and cfg["swarm"]["ask_lanes"] == ["full"]`

- [x] **T1.4** (e25m) Triển khai `P1-2` và `P1-4` lõi `doc_lint` Python↔Rust (`OPT_V242_MOC`, export `r14`/`r15`, sửa `R8/R10/R11/R16/R18/R19`/EN, chặn `Test:` giả & `Ownership Map`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked doc_lint -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_doc_lint.py tests/test_doc_lint_r14.py tests/test_doc_lint_r16.py tests/test_doc_lint_r19.py tests/test_rust_parity_doc_lint.py -q`
  - Req: `Spec §2 #3, #7, #9, §3c P1-2, P1-4` · Ngoài phạm vi: `GIỮ NGUYÊN` 100% kết quả xanh cho mọi Spec/Plan có tiền tố nhỏ hơn `2026-12-08-2113`
  - Chạm: `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`, `tests/test_rust_parity_doc_lint.py`, `tests/test_doc_lint_r19.py`
  - Cần: Không
  - Giao tiếp: Consumes: `spec & plan markdown AST` | Produces: `doc_lint_cmd_r14_r15_exports`, `p1_2_doc_lint_parity`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/doc_lint.py` tại `_spec3b_rows()`, `rule_r11()`, `_r19_has_file_waiver()`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` tại `r14_loi()`, `r15_loi()`, `r19_has_skip()`
  - Trước → Sau: `R19` tự miễn trong inline backtick, Rust `r19_has_skip` lệch zero-space, `R11` quét trong fence, `R16` bỏ sót `Plain summary`, `--lang en` gãy `R8/R10/R19`, và `Test: true` lọt lưới → sửa đồng bộ Python/Rust, export `pub(crate) r14_check_text` & `r15_check_plan_file`, thêm `OPT_V242_MOC = "2026-12-08-2113"` cho `§3b` gọn, chặn `Test:` đối phó và kiểm tra `Ownership Map`
  - Tiêu chí chấp nhận (EARS): KHI lint cùng tập tài liệu bằng Python và Rust, HỆ THỐNG PHẢI trả mã thoát và danh sách lỗi giống hệt từng dòng
  - Logic cốt lõi: Chạy `_r19_has_file_waiver` trên `clean_lines`; `r19_has_skip` dùng `.is_none_or`; `rule_r11` kiểm `in_fence` và đúng mã `R11`; cập nhật `NEEDS_TEMPLATE` theo skill v2
  - Ca góc hiểm & Assert: `` `<!-- spec-skip-r19 -->` `` nằm trong backtick KHÔNG miễn file; `assert py_out == rs_out and "R19" in py_out`

**Xong P1 khi**: T1.1–T1.4 tick `[x]`, toàn bộ test đơn vị P1 xanh trên cả Python và Rust với `0` xung đột tệp.

## P2 — Đợt 1–3 Nối Lõi Rust, Kế hoạch, Đo lường & Swarm

- [x] **T2.1** (e30m) Triển khai `P0-2`, `P0-3` và `P1-5` (`STATE.md`) trên `state_cmd.rs` & `tdq_state.py` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_mode_phase.py tests/test_archify_gate.py tests/test_state_file.py tests/test_rust_parity_state.py tests/test_rust_parity_plan_preapprove.py -q`
  - Req: `Spec §2 #2, #3, #10, §3c P0-2, P0-3, P1-5` · Ngoài phạm vi: `GIỮ NGUYÊN` `ROW_MODE`, không thêm `--mode` vào `PHASE_TABLE["plan"]["cmd"]`, giữ fallback khi Plan không ghi chế độ
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `tests/test_rust_parity_plan_preapprove.py`, `tests/test_archify_gate.py`, `tests/test_state_file.py`
  - Cần: `T1.2`, `T1.4`
  - Giao tiếp: Consumes: `archify_status_verify_document_and_manifest`, `doc_lint_cmd_r14_r15_exports` | Produces: `p0_2_p0_3_rust_state_gates`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` tại `validate_set_field()`, `run_approve_archify_gate()`, `run_approve_gates()`, `cmd_approve()`, `now_iso_offset()`, `render_state_md()`, `plugins/tdq-workflow-agy/scripts/tdq_state.py` tại `_cli_approve()`, `_archify_gate()`, `_r14_gate()`
  - Trước → Sau: `state_cmd.rs` đẩy mã `20` về Python ở `set plan_file`/`approve`, `approve plan` buộc dừng ở `phase="mode"`, `approve quick` đòi `--type flow`, `STATE.md` in `schema 3` → gọi trực tiếp `doc_lint_cmd::r14/r15` và `archify_status::verify_document_and_manifest`, đọc `Mode thực thi:` từ Plan, miễn `--type flow` + thêm R14 nhẹ cho `quick`, sửa `--type drilldown`, local timezone offset và `STATE.md` `schema 6` + `tdq state`
  - Tiêu chí chấp nhận (EARS): KHI gọi trực tiếp `tdq-dispatch cli state approve plan|spec|quick` hoặc `set plan_file=...` trên slug `>= 2026-11-20`, HỆ THỐNG PHẢI chạy thuần Rust (`rc != 20`) và tự nhận chế độ đã đề xuất khi không ghi đè
  - Logic cốt lõi: Gỡ `plan_needs_r15_delegate` và `spec_needs_r14_delegate`; xóa bản Archify trùng lặp trong `state_cmd.rs`; sửa `ROW_PLAN`/`ROW_QUICK` khớp byte `phases-doc` giữa Rust và Python; thêm kiểm thử gọi thẳng `cli` trong `test_rust_parity_plan_preapprove.py`
  - Ca góc hiểm & Assert: Plan không có dòng `Mode thực thi:` vẫn vào `phase="mode"` giữ xanh `test_mode_phase.py`; `assert rc != 20 and state["phase"] == "implement" and state["implement_mode"] == "subagent"`

- [x] **T2.2** (e30m) Triển khai `P1-4` gộp bước Plan (`--check-all`), port `--files`/`--refs`/`--emit-cards` (`--summary`) sang Rust, siết vòng lặp `Cần:`/`Interface:` & phase-aware `finish` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked plan_cmd finish_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_plan_scaffold.py tests/test_team_mode.py tests/test_rust_parity_archify_plan.py tests/test_rust_parity_finish.py tests/test_archify_finish.py -q`
  - Req: `Spec §2 #9, §3c P1-4` · Ngoài phạm vi: `GIỮ NGUYÊN` `tdq_team.chia_dot` không crash khi gặp chu trình để giữ xanh `test_team_mode.py`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `plugins/tdq-workflow-agy/scripts/tdq_finish.py`, `tests/test_plan_scaffold.py`, `tests/test_rust_parity_finish.py`
  - Cần: `T1.4`
  - Giao tiếp: Consumes: `doc_lint_cmd_r14_r15_exports` | Produces: `p1_4_plan_finish_hardening`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` tại `parse_plan_cli()`, `chia_dot_with_mode()`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` tại `_load_contracts_or_fail()`, `_collect_cards_tasks()`, `check_wave()`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`
  - Trước → Sau: `--files`/`--emit-cards` rơi mã `20` về Python (`688 ms`, dồn `T1.1`, hard-fail `§3c` rỗng), `check_wave` cắt vòng lặp `Cần:` im lặng, `finish` chạy lại `archify` toàn repo trên `spec|plan` → port sang Rust với `--check-all` & `--summary`, tách từng tệp khi không có `--plan`, soft-warn `§3c` rỗng sau `OPT_V242_MOC`, fail `exit 1` trên vòng lặp `Cần:` + hỗ trợ `Interface:`, và phase-aware `finish --urls`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq plan --check-wave` trên kế hoạch có vòng lặp `T1 -> T2 -> T1` hoặc gọi `tdq plan --emit-cards`, HỆ THỐNG PHẢI trả `exit 1` báo chu trình và chạy `--emit-cards` thuần Rust `<= 50 ms`
  - Logic cốt lõi: Thêm DFS 3 màu phát hiện chu trình trong `check_wave` (Rust + Python); `finish` bỏ qua `step_archify` khi `--phase spec|plan` không sửa code và tự bật doc server khi có `--urls` (trừ `--no-start` / `TDQ_DOC_NO_START=1`)
  - Ca góc hiểm & Assert: Fixture cũ `2026-11-20-gf.md` giữ `rc == 1` khi `§3c` rỗng; `assert rc_cycle == 1 and "cycle" in err.lower() and rc_emit == 0`

- [x] **T2.3** (e25m) Triển khai `P1-5` vá `skill --match --files`, cache Python, ghép cặp AGY `USER_INPUT->PLANNER_RESPONSE`, `_matches_slug` & Swarm snap-cache — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked skill_cmd timing_cmd -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_rust_parity_skill_doc.py tests/test_skill_auto_detect.py tests/test_transcript.py tests/test_timing.py tests/test_rust_parity_timing_config.py -q`
  - Req: `Spec §2 #10, §3c P1-5` · Ngoài phạm vi: `GIỮ NGUYÊN` 5 khóa cốt lõi `METRIC_KEYS` trên cả Python và Rust
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `plugins/tdq-workflow-agy/scripts/skill_inventory.py`, `plugins/tdq-workflow-agy/scripts/tdq_transcript.py`, `plugins/tdq-workflow-agy/scripts/tdq_timing.py`, `tests/test_rust_parity_skill_doc.py`, `tests/test_timing.py`
  - Cần: Không
  - Giao tiếp: Consumes: `AGY transcript.jsonl & plugin list` | Produces: `p1_5_skill_telemetry_fixes`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs` tại `match_skills()`, `plugins/tdq-workflow-agy/scripts/skill_inventory.py` tại `match_skills()`, `plugins/tdq-workflow-agy/scripts/tdq_transcript.py` tại `_read_antigravity_planner()`, `plugins/tdq-workflow-agy/scripts/tdq_timing.py` tại `_matches_slug()`, `_snap_context()`, `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs` tại `read_agy_planner()`, `parse_telemetry_entries()`
  - Trước → Sau: `--files` làm `tdq-deep` nhảy lên hạng #1, Python thiếu plugin cache, AGY `api_request_seconds=null` 17/17 lượt, `_matches_slug` nhận dòng rỗng slug → tách `files` chỉ dùng trong `file_bonus`, thêm `.tdq-runtime/agy-plugins-cache.json` cho Python, ghép tuần tự `USER_INPUT->PLANNER_RESPONSE` + trường bổ sung `user_gate_seconds`, chặn dòng rỗng slug và lọc transcript theo dự án trong snap-cache
  - Tiêu chí chấp nhận (EARS): KHI đối khớp skill kèm `--files` hoặc đọc transcript AGY có `USER_INPUT(step 0)` và `PLANNER_RESPONSE(step 2)`, HỆ THỐNG PHẢI không tự kích hoạt framework skill qua tên tệp và trả `api_request_seconds > 0`
  - Logic cốt lõi: Giữ khớp cùng `step_index` ưu tiên trước rồi ghép tuần tự `turn:{k}` khi `PLANNER_RESPONSE` thiếu `completed_at`; tách `ask_question` khỏi `tool_call_seconds` vào trường bổ sung `user_gate_seconds`; cập nhật fixture slug trong `tests/test_timing.py`
  - Ca góc hiểm & Assert: Khi `slug` được truyền vào `_matches_slug` và dòng telemetry thiếu `"slug"`; `assert _matches_slug({"role": "self"}, "2026-12-08-2113-opt") is False and out["api_request_seconds"] > 0`

- [x] **T2.4** (e30m) Triển khai `P2-1` ngoại lệ Swarm `plan.json`, nối `handle_subagent_dispatch` trong 5 mục `hooks.json`, thêm CLI `tdq_graphify` & nâng cấp `tdq_bench` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_agy_v2_budget.py tests/test_tdq_graphify.py tests/test_bench.py -q`
  - Req: `Spec §2 #11, §3b swarm_pane, §3c P2-1` · Ngoài phạm vi: `GIỮ NGUYÊN` tổng `<= 5` mục trong `hooks.json` và chặn fail-closed với mọi đường dẫn ngoài `plan.json` hoặc chứa `..`/symlink
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `plugins/tdq-workflow-agy/hooks.json`, `plugins/tdq-workflow-agy/scripts/tdq_graphify.py`, `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `tests/test_tdq_graphify.py`, `tests/test_bench.py`
  - Cần: Không
  - Giao tiếp: Consumes: `swarm_pane plan.json path & team config` | Produces: `p2_1_hooks_graphify_bench`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `handle_edit_guard_v2()`, `handle_subagent_dispatch()`, `handle_pre_tool_use_with_options()`, `check_edit_role_scope()`, `plugins/tdq-workflow-agy/scripts/tdq_graphify.py` tại `freshness()`, `plugins/tdq-workflow-agy/scripts/tdq_bench.py` tại `mo_phong_tasks()`, `nap_hang_so()`
  - Trước → Sau: `[TDQ:APPROVE]` chặn ghi Swarm `plan.json`, `handle_subagent_dispatch` bị bỏ qua dưới `--edit-guard`, `tdq_graphify.py` không có `main()`, `tdq_bench.py` bỏ qua `(eNm)` và tính phí lặp mỗi đợt → mở ngoại lệ 4 đoạn qua `canonical_or_ancestor` cho coordinator ghi `plan.json`, nối `swarm|invoke_subagent|define_subagent` vào PreToolUse #1, thêm `docs/tdq/research/{slug}*.md` vào thông báo từ chối, thêm CLI `tdq_graphify` và nâng cấp `tdq_bench` theo `(eNm)` + `tcas_mode` + `Ready-Queue cap=6` + phí setup 1 lần
  - Tiêu chí chấp nhận (EARS): KHI coordinator ghi `<brain_root>/<conv_id>/.system_generated/swarm/plan.json` ở pha `analyze` hoặc `plan`, HỆ THỐNG PHẢI cho phép ghi, còn mọi đường dẫn `..`/symlink escape đều bị từ chối
  - Logic cốt lõi: Kiểm tra ngoại lệ `plan.json` sau `is_state_target` và `check_edit_role_scope` chỉ khi `role_opt.is_none()`; định tuyến `swarm|invoke_subagent|define_subagent` trước `opts.edit_guard`; giữ `--thuc-do` bắt buộc mặc định trong `tdq_bench` trừ khi truyền `--mac-dinh`
  - Ca góc hiểm & Assert: Symlink `plan.json` trỏ vào tệp nguồn bị chặn; `assert bench_res["t_doi"] > 0 and graphify_rc == 0`
  - Dùng: `swarm_pane`
  - Để: Đối chiếu đúng cấu trúc đường dẫn và lược đồ `plan.json` khi triển khai ngoại lệ `handle_edit_guard_v2` và ghi tệp tổng quan Swarm của chính phiên này
  - Ra: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` và bài kiểm thử đường dẫn `plan.json`
  - Kiểm: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use -q`
  - Không dùng cho: Bỏ qua cổng `[TDQ:APPROVE]` đối với mã nguồn dự án hoặc tệp bên ngoài `.system_generated/swarm/plan.json`

**Xong P2 khi**: T2.1–T2.4 tick `[x]`, toàn bộ unit test Rust và parity test Python của P2 xanh.

## P3 — Đợt 2–3 Luật, Kỹ năng, Công cụ Dựng gói & Đồng bộ 6 Bề mặt

- [x] **T3.1** (e25m) Triển khai `P1-1`, `P1-2`, `P1-3` và `P2-1` phần luật, kỹ năng, hồ sơ `tdq-explorer`, `docs/kien-truc.md`, `tools/patches/` và `skill_tokens.py` — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_presentation_standards.py tests/test_swarm_docs_opt_in.py tests/test_core_behavior_recovery.py tests/test_doc_lint_approval_ux.py tests/test_agy_v2_budget.py -q`
  - Req: `Spec §2 #6, #7, #8, #11, §3c P1-1, P1-2, P1-3, P2-1` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B`, toàn bộ chuẩn `presentation-standards.md`, và 3 tiêu đề R9 trong `soul.md`
  - Chạm: `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/soul.md`, `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-spec/references/archify-ba.md`, `skills/tdq-spec/references/spec-template.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/plan-template.md`, `agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `docs/kien-truc.md`, `tools/patches/agy_manifests.py`, `tools/patches/skills_and_agents.py`, `scripts/skill_tokens.py`, `tests/test_swarm_docs_opt_in.py`
  - Cần: `T2.1`, `T2.2`, `T2.4`
  - Giao tiếp: Consumes: `p0_2_p0_3_rust_state_gates`, `p1_4_plan_finish_hardening`, `p2_1_hooks_graphify_bench` | Produces: `p1_3_rules_skills_patches_synced`
  - Neo & Công cụ: `Edit` trên `tools/patches/agy_manifests.py` tại `generate_two_tier_rules()`, `tools/patches/skills_and_agents.py` tại `transform_agents()`, `scripts/skill_tokens.py` tại `KHOI_PHASE`, cùng các tệp luật/kỹ năng/tài liệu
  - Trước → Sau: `domain-deep-workflow.md` (`7,558 B`) và `tdq-deep/SKILL.md` (`6,221 B`) trùng lặp, `archify-ba.md:9` trỏ chết, `soul.md` thiếu mốc `luat-gon`, `docs/kien-truc.md` cũ v1, `tools/patches/` sinh v1 ghi đè `tdq-reviewer` → rút gọn `<= 4,200 B`, nhúng JSON tối giản + tái dùng `node_id`, khôi phục mốc `luat-gon`, bỏ `tavily-backup`, đồng bộ `tdq-explorer.md`, cập nhật `docs/kien-truc.md` v2.4.1, sửa `tools/patches/` theo 5 skills/4 agents read-only `tdq-reviewer` và `KHOI_PHASE`
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra ngân sách dung lượng và `i18n_check.py`, HỆ THỐNG PHẢI đạt `domain-deep-workflow.md <= 4,200 B`, `tdq-deep/SKILL.md <= 4,200 B`, `AGENTS.md <= 2,500 B` và `0` lỗi i18n
  - Logic cốt lõi: Bảo toàn mọi chuỗi bắt buộc của `test_core_behavior_recovery.py`, `test_presentation_standards.py`, và cập nhật khóa byte cũ (`2463` -> `<= 2500`) + `ask_lanes` trong `tests/test_swarm_docs_opt_in.py`
  - Ca góc hiểm & Assert: `tdq-reviewer.md` trong `tools/patches/skills_and_agents.py` tuyệt đối không chứa `edit_file`/`write_file`/`run_command`; `assert len(domain_bytes) <= 4200 and len(deep_bytes) <= 4200`

- [x] **T3.2** (e20m) Đồng bộ 6 bề mặt (`sync_plugin_scripts`, mirror `skills/`, rebuild binary macOS arm64, `token-budget.json`, Master Architecture Registry) — Test: `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && diff -rq skills/ plugins/tdq-workflow-agy/skills/ && tdq archify status --json`
  - Req: `Spec §2 #11, §4, §6 Q8, Q11` · Ngoài phạm vi: `GIỮ NGUYÊN` không tự cài đè plugin toàn máy trước bước duyệt commit, không biên dịch chéo Windows/Linux
  - Chạm: `scripts/tdq_rust_cli.py`, `scripts/tdq_state.py`, `scripts/tdq_archify.py`, `scripts/archify_artifacts.py`, `scripts/archify_registry.py`, `scripts/archify_portal.py`, `scripts/tdq_lsp.py`, `scripts/lsp_module.py`, `scripts/tdq_setup.py`, `scripts/tdq_config.py`, `scripts/doc_lint.py`, `scripts/tdq_plan_scaffold.py`, `scripts/tdq_finish.py`, `scripts/skill_inventory.py`, `scripts/tdq_transcript.py`, `scripts/tdq_timing.py`, `scripts/tdq_graphify.py`, `scripts/tdq_bench.py`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/analyze-research.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md`, `plugins/tdq-workflow-agy/skills/tdq-spec/references/spec-template.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `docs/tdq/models/registry/index.json`
  - Cần: `T1.1`, `T1.3`, `T2.1`, `T2.2`, `T2.3`, `T2.4`, `T3.1`
  - Giao tiếp: Consumes: `p0_1_rust_cli_delegate_guard`, `p0_5_lsp_and_ask_lanes_config`, `p1_5_skill_telemetry_fixes`, `p1_3_rules_skills_patches_synced` | Produces: `six_surface_build_and_registry_current`
  - Neo & Công cụ: `Bash` chạy `scripts/sync_plugin_scripts.py`, sao chép LF `skills/` -> `plugins/tdq-workflow-agy/skills/`, `cargo build --release`, `scripts/token_budget.py`, `tdq archify sync-master`
  - Trước → Sau: Thay đổi nằm rải ở nguồn chuẩn và Rust `src/` → 6 bề mặt khớp 0 drift, binary `darwin-arm64` mới nhất, `token-budget.json` 3 bản bằng byte nhau và Master Registry `status=current` (`0` gaps, `0` spine errors)
  - Tiêu chí chấp nhận (EARS): KHI chạy kiểm tra đồng bộ sau build, HỆ THỐNG PHẢI trả `0` lệch trên scripts/skills/tokens và `coverage_gaps == []`
  - Logic cốt lõi: Gộp toàn bộ nhánh Swarm sạch vào nhánh request trước khi build `cargo build --release --locked`, sao chép binary sang cả `bin/` và `plugins/tdq-workflow-agy/bin/`, chạy `token_budget.py` qua `uv run --with anthropic-tokenizer==0.1.0`, chạy `tdq archify sync-master`
  - Ca góc hiểm & Assert: Không để sót tệp `.pyc` và xóa bản `target/release/tdq-dispatch` cũ nếu cần sau khi đã kiểm chứng; `assert status["status"] == "current" and status["coverage_gaps"] == []`

**Xong P3 khi**: T3.1–T3.2 tick `[x]`, 6 bề mặt đồng bộ `0` lệch, binary macOS arm64 biên dịch sạch và Master Registry `current`.

## Cụm song song
- **Cụm 1 (Wave 1 — 6 nhánh song song hoàn toàn không trùng tệp, chạm trần `max_parallel_branches=6`):** `T1.1` (`tdq_rust_cli`), `T1.2` (`archify` Python+Rust), `T1.3` (`lsp` + `config`), `T1.4` (`doc_lint` Python+Rust), `T2.3` (`skill` + `timing`), `T2.4` (`hooks` + `graphify` + `bench`). Mọi worker chạy `Workspace: branch` với `gemini-4-hydrogen-xhigh`.
- **Cụm 2 (Wave 2 — 2 nhánh song song sau khi `T1.2` & `T1.4` gộp hợp đồng):** `T2.1` (`state_cmd` + `tdq_state`) và `T2.2` (`plan_cmd` + `finish_cmd` + `tdq_plan_scaffold` + `tdq_finish`).
- **Cụm 3 (Wave 3 — tuần tự trên coordinator/nhánh hợp nhất):** `T3.1` (luật/kỹ năng/docs/patches) → `T3.2` (đồng bộ 6 bề mặt, build binary macOS arm64, token budget, Master Registry) → `T4.1` → `T4.2` (QC độc lập `ultra`).

## Luật file nóng
- Không có tệp nào bị 2 task cùng sóng ghi đồng thời (`0` overlap trong Cụm 1 và Cụm 2).
- `plugins/tdq-workflow-agy/scripts/*.py` chỉ được sửa ở tác giả của từng module tại P1/P2; `scripts/*.py` và `plugins/tdq-workflow-agy/skills/**` chỉ được đồng bộ duy nhất một lần bởi `T3.2` (`sync_plugin_scripts.py` + copy LF).
- `hooks/rust/tdq-dispatch/src/cli/{archify_status,doc_lint_cmd}.rs` mở rộng `pub(crate)` xong ở Wave 1 (`T1.2`, `T1.4`) trước khi `T2.1` và `T2.2` gọi ở Wave 2.

## P4 — Log, Kiểm thử Toàn diện & Kiểm toán Độc lập (ultra)

- [x] **T4.1** (e8m) Kiểm chứng log service mặc định và im lặng hoàn toàn (`0 B` stderr) khi `TDQ_LOG=0` trên toàn bộ lệnh Rust và Python đã sửa — Test: `TDQ_LOG=0 tdq state get --json >/dev/null && TDQ_LOG=0 tdq archify status --json >/dev/null && TDQ_LOG=0 tdq graphify freshness --json >/dev/null`
  - Req: `Spec §4, §6 Q11` · Ngoài phạm vi: `GIỮ NGUYÊN` format log ISO-8601 khi không đặt `TDQ_LOG=0`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_graphify.py`, `plugins/tdq-workflow-agy/scripts/tdq_archify.py`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: `six_surface_build_and_registry_current` | Produces: `tdq_log_zero_verified`
  - Neo & Công cụ: `Bash` chạy lần lượt từng lệnh Rust + Python với `TDQ_LOG=0` và đo byte stderr (`wc -c == 0`)
  - Trước → Sau: Chưa kiểm tra đồng loạt `TDQ_LOG=0` sau nâng cấp → xác nhận `0 B` stderr trên toàn bộ `state`, `lint`, `plan`, `archify`, `lsp`, `skill`, `timing`, `graphify`, `bench`
  - Tiêu chí chấp nhận (EARS): KHI chạy bất kỳ lệnh CLI nào với `TDQ_LOG=0`, HỆ THỐNG PHẢI không ghi byte nào ra stderr
  - Logic cốt lõi: Thu stderr từng lệnh và khẳng định độ dài bằng `0`; xác nhận log ISO-8601 vẫn bật khi không đặt `TDQ_LOG=0`
  - Ca góc hiểm & Assert: Kiểm tra cả nhánh Python (`TDQ_RUST_CLI=0`) lẫn binary Rust mới; `assert len(stderr_bytes) == 0`

- [x] **T4.2** (e15m) Chạy trọn bộ kiểm thử Rust (`cargo test` + `clippy`), Python parity/hồi quy, `tdq_meta_gate.py`, `i18n_check.py` và kiểm toán độc lập `ultra` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_meta_gate.py --all`
  - Req: `Spec §6 Q1–Q11` · Ngoài phạm vi: `GIỮ NGUYÊN` cô lập `HOME` khi kiểm thử cài đặt, không chạy ca chỉ dành cho Windows trên macOS
  - Chạm: `docs/tdq/qc/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.md`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: `tdq_log_zero_verified` | Produces: `ultra_qc_pass_evidence`
  - Neo & Công cụ: `Write` `docs/tdq/qc/2026-12-08-2113-optimize-analyze-spec-plan-p0-p2.md` và `Bash` chạy bộ kiểm thử Rust/Python + cử worker đọc thuần độc lập soi lỗi chéo và đo lại Q1–Q11
  - Trước → Sau: Chưa có bằng chứng QC mức `ultra` → đủ bằng chứng Q1–Q11, `0` cảnh báo clippy, `0 .pyc`, `0` lỗi i18n, và xác nhận độc lập từ kiểm toán viên Swarm
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T4.2`, HỆ THỐNG PHẢI đạt `100%` Q1–Q11 PASS và ghi đầy đủ bằng chứng vào tệp QC
  - Logic cốt lõi: Chạy `cargo test --locked`, `cargo clippy -- -D warnings`, toàn bộ pytest liên quan + hồi quy với `PYTHONDONTWRITEBYTECODE=1`, đo thực tế `tdq lsp check`, `tdq plan --emit-cards`, `tdq archify verify`, và chạy 1 worker kiểm toán độc lập đọc thuần (tối đa 3 vòng sửa nếu phát hiện lỗi)
  - Ca góc hiểm & Assert: Không chạy `test_install_caveman.py` với `HOME` thật; `assert pyc_count == 0 and clippy_rc == 0 and qc_verdict == "PASS"`

## QC vòng 1 — fix
- [x] **QC1.1** (e3m) Sửa `_norm` giữ dấu `/` đầu đường dẫn tuyệt đối trong `tdq_plan_scaffold.py` cho parity với Rust — Test: `TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_plan_scaffold.py -q`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `scripts/tdq_plan_scaffold.py`
  - Vị trí neo: `_norm()` tại dòng 125
  - Trước → Sau: `.lstrip("./")` cắt mất `/` đầu đường dẫn tuyệt đối → lặp `s.startswith("./")` giữ nguyên `/` đầu
  - Logic: Chuẩn hóa `\` thành `/` rồi chỉ cắt tiền tố `./` đúng bằng Rust `strip_prefix("./")`
  - Tiêu chí: `--emit-cards --files /abs/path/file.py` trả `exit 0` ngang bằng Rust
- [x] **QC1.2** (e2m) Ghi log thay vì `except: pass` trong `_extract_planned_source_paths` — Test: `TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_archify.py -q`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_archify.py`, `scripts/tdq_archify.py`
  - Vị trí neo: `_extract_planned_source_paths()` tại dòng 1785
  - Trước → Sau: `except (OSError, ValueError): pass` → ghi `_log(...)` khi candidate JSON lỗi
  - Logic: Không nuốt lỗi im lặng, vẫn tắt log khi `TDQ_LOG=0`
  - Tiêu chí: `test_tdq_archify.py` xanh và `TDQ_LOG=0` sạch `0 B` stderr
- [x] **QC1.3** (e2m) Dọn sạch `hooks/scripts/__pycache__` và mọi `__pycache__` tồn đọng ngoài git — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_plugin_scripts_parity.py -q`
  - Chạm: `hooks/scripts/`, `scripts/__pycache__/`
  - Vị trí neo: `tests/test_plugin_scripts_parity.py::test_legacy_duplicate_trees_removed`
  - Trước → Sau: Còn `24` tệp `.pyc` cũ làm `test_plugin_scripts_parity.py` fail → `0 .pyc` toàn kho mã
  - Logic: Xóa các thư mục `__pycache__` untracked và `hooks/scripts/` rỗng
  - Tiêu chí: `test_plugin_scripts_parity.py` PASS và `find . -name '*.pyc' -not -path './.git/*'` trả `0`
- [x] **QC1.4** (e4m) Tách `dispatch_v2_by_tool_name` để `handle_pre_tool_use_with_options <= 50` dòng và biên dịch lại bản macOS — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings`
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
  - Vị trí neo: `handle_pre_tool_use_with_options()` tại dòng 4025
  - Trước → Sau: Hàm `53` dòng (`> 50` LOC) → tách helper còn `36` dòng và biên dịch lại binary `darwin-arm64`
  - Logic: Giữ nguyên thứ tự định tuyến và toàn bộ kiểm thử bảo mật `pre_tool_use`
  - Tiêu chí: `172` Rust tests PASS, `0` clippy warnings, `<= 50` LOC
- [x] **QC1.5** (e2m) Tách 2 câu `> 40` từ trong `docs/kien-truc.md` để qua `doc_lint` R5 — Test: `TDQ_RUST_CLI=0 PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/doc_lint.py docs/kien-truc.md`
  - Chạm: `docs/kien-truc.md`
  - Vị trí neo: `docs/kien-truc.md` dòng 50–51
  - Trước → Sau: 2 câu `51` và `42` từ vi phạm `[R5]` → 4 câu ngắn `<= 35` từ
  - Logic: Giữ nguyên đủ ý và thông số kiến trúc
  - Tiêu chí: `doc_lint.py docs/kien-truc.md` thoát `0`

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn sạch nhánh và thư mục worktree cô lập khi tích hợp các nhánh Swarm trước pha QC
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch nếu cần xử lý xung đột gộp nhánh

## Definition of Done
- [x] Q1 Chống fallthrough bản cũ (`P0-1`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_rust_cli.py tests/test_wave2_python_cli.py -q`
- [x] Q2 Độ trễ `tdq lsp check <= 2.8s` và `agent-lsp doctor` chạy đúng `1` lần (`P0-5`) — `TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check`
- [x] Q3 Chạy thuần Rust ở `state_cmd.rs` (`rc != 20`) và mặc định mode theo Plan (`P0-2`, `P0-3`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_rust_parity_plan_preapprove.py tests/test_mode_phase.py tests/test_archify_gate.py -q`
- [x] Q4 Manifest `planned` gọn, chuẩn hóa LF và `verify` giới hạn `<= 20` lý do (`P0-4`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_archify.py tests/test_archify_artifacts.py -q`
- [x] Q5 Profile `planned` L1–L2 gọn và `tdq archify scaffold --from-spec` tái dùng `node_id` (`P1-1`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_archify_richness.py tests/test_tdq_archify.py -q`
- [x] Q6 Vá lỗi `doc_lint` và đối xứng Python↔Rust (`P1-2`, `P1-4`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_rust_parity_doc_lint.py tests/test_doc_lint_r19.py tests/test_doc_lint_r16.py -q`
- [x] Q7 Gộp `--check-all`, Rust `--emit-cards <= 50 ms`, báo lỗi vòng lặp `Cần:` và phase-aware `finish` (`P1-4`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_plan_scaffold.py tests/test_rust_parity_archify_plan.py tests/test_rust_parity_finish.py -q`
- [x] Q8 Ngân sách dung lượng `AGENTS.md <= 2,500 B`, `domain-deep-workflow.md <= 4,200 B`, `tdq-deep/SKILL.md <= 4,200 B`, `i18n_check = 0` (`P1-3`) — `PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/i18n_check.py && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_presentation_standards.py tests/test_swarm_docs_opt_in.py tests/test_agy_v2_budget.py -q`
- [x] Q9 Vá `skill --match --files`, ghép cặp AGY `api_request_seconds != null` + `user_gate_seconds` và `_matches_slug` (`P1-5`) — `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_rust_parity_skill_doc.py tests/test_timing.py tests/test_transcript.py -q`
- [x] Q10 Ngoại lệ Swarm `plan.json`, `handle_subagent_dispatch` trong `5` mục `hooks.json`, `tdq graphify` CLI và `tdq_bench` (`P2-1`) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use -q && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python3 -B -X utf8 -m pytest tests/test_tdq_graphify.py tests/test_bench.py -q`
- [x] Q11 Kiểm thử toàn diện `ultra`, `cargo clippy -- -D warnings`, đồng bộ 6 bề mặt, `TDQ_LOG=0` = `0 B`, `0 .pyc`, Master Registry `current` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q && cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && tdq archify status --json && PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_meta_gate.py --all`
