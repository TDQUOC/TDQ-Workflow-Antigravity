# PLAN — Xử lý triệt để lỗi duyệt UI `ask_question`, tối ưu độ trễ và phát hành `0.111.0`

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-1339-fix-ui-gate-va-do-tre.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo thực tế tdq_bench (he-so-agent 1.5) đạt Winner: đội (nhanh hơn 10.1 phút: 18.4 phút vs 28.5 phút, 14 task / 6 wave, giao 7 và giữ 7 task phụ thuộc/cổng) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch gồm bốn đợt để vá triệt để lỗi nút duyệt hộp thoại, tối ưu cả hai đợt độ trễ và phát hành bản 0.111.0. Đợt đầu sửa song song cầu nối transcript trên Rust, Python parity, kỹ năng ưu tiên hộp thoại, hàm băm thư mục và đồng hồ kiểm thử. Các đợt tiếp theo đồng bộ phiên bản trên ba hệ điều hành thật, đóng gói cục bộ, chạy trọn bộ kiểm thử, kiểm định bảo mật và xuất bản lên GitHub.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Cầu nối UI `transcriptPath`, Lỗi dây chuyền & Tối ưu Gói 1–2
- P2 — Đồng bộ phiên bản `0.111.0`, Build Rust 3 OS thật & Parity
- P3 — Đóng gói AGY, Đồng bộ Cục bộ, Graphify/Master Map, Benchmark & Full Suite
- P4 — Nghiệm thu QC mức `full`, Báo cáo + Archify HTML & Phát hành GitHub `v0.111.0`
- Cụm song song
- Luật file nóng
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `tdq-implementer` (Wave 1–4) / `Leader` | `inherit` | `high` | Chia song song `T1.1`–`T1.5` và `T2.1`–`T2.2` với vùng `Chạm:` rời nhau; SSH, Git & `gh` chạy theo thứ tự phụ thuộc |
| `qc` | `tdq-qc-tester` / `tdq-security-reviewer` | `inherit` / `pro` | `high` | Chạy `muc_qc = full` (`smoke-e2e`, `tron-bo`, kiểm toán bảo mật hook + anti-spoofing, đối chứng `bench_latency.py`) |
| `report` | `Leader` | `inherit` | `high` | Chốt báo cáo `MD` + `Archify HTML` `current` trước khi xin `[TDQ:GIT]` và đóng `idle` |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → kiểm tra điều kiện thất bại trước → thực thi → chạy kiểm chứng xanh → đổi sang `[x]` NGAY vào file này. Trạng thái checkbox: `[ ]` chưa làm · `[~]` đang làm · `[x]` xong.
3. Mỗi bước chạy `tdq_test.py vung-cham`; trọn bộ `smoke-e2e` và `tron-bo` chạy tại `T3.3`.
4. Lệnh thử nghiệm chạm state workflow phải cô lập `TDQ_PROJECT_DIR=<thư mục tạm>`.
5. QC FAIL → thêm task sửa dạng compact vào `P4` rồi chạy lại cho tới khi pass.
6. Chỉ thực hiện `git push` / `gh release create` tại `T4.2` khi turn thực thi có grant `"push"` hợp lệ từ người dùng.
7. Tuân thủ 6 mã cấm cơ học (ANTI-1 Fake Red, ANTI-2 Blind Assertion, ANTI-3 Dirty State Git, ANTI-4 Late Tick, ANTI-5 Raw Dump, ANTI-6 Broad Area).

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cầu nối duyệt UI & worktree | `PostToolUse(ask_question)` bị IDE cắt `result` → rớt `empty_qa`; `extract_spawned_conversation_id` thiếu ID; `.tdq-worktrees/` gán `in_docs=false` | `PreToolUse` stash `pending_ui_call(step_idx)` → `PostToolUse`/Lazy-Resolve đọc step `GENERIC` từ `transcriptPath`, giữ trọn 4 guard & chuẩn hóa worktree |
| Kênh hỏi & hướng dẫn skill | `DUOC_NHAC` khóa 2 file; `gate_guidance.json`, `bash_gate.py`, `skills/` ép quay về chat | `100%` cổng ưu tiên `ask_question` trên IDE (giữ fallback CLI thuần) |
| Độ trễ Đợt 1 & Đợt 2 + Phát hành | `archify-hash` Rust 3,006 ms; RTK/Caveman tràn; `graph.json` 14.98 MB; test `loadfile` flake; `observed_union_seconds=null`; bản `0.110.0` | `filter_entry` (`< 400 ms`), lọc RTK/Caveman, `loadgroup` + `xdist_group`, `.graphifyignore`, timing AGY thật & phát hành `0.111.0` 3 OS |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu [2026-11-29-1339-fix-ui-gate-va-do-tre-preview.html](../spec/2026-11-29-1339-fix-ui-gate-va-do-tre-preview.html) và manifest đã khóa `current` với spec `1.1`. Mọi task bên dưới ánh xạ trực tiếp sang các đầu ra ở Spec §2 và `Q1`–`Q10` ở Spec §6.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- `scripts/` không import `hooks/`; chỉ `scripts/tdq_state.py` ghi `docs/tdq/state.json`; giữ `TDQ_LOG=0` xuất `0` byte `stderr` và `TDQ_LOG=1` xuất dòng ISO-8601; `0` `Co-Authored-By:` ở commit/PR; xóa sạch `/tmp/tdq-build-0111*` trên máy SSH; giữ `docs/tdq/timing.jsonl` dưới `50 MB`.

| Hợp đồng / Ký hiệu (§3c, §3b) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `TurnMeta.pending_ui_call` + `read_agy_transcript_step` | `storage.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `pre_invocation.rs` (`T1.1`) | `T1.3` (Python parity), `T2.1` (Rust parity tests) |
| `should_skip_rtk_rewrite` + `SessionStart` fast-path | `pre_tool_use.rs`, `session_start.rs`, `main.rs` (`T1.1`) | `T2.1`, `T3.2` (`bench_latency.py` đo đối chứng) |
| `cli_archify_hash --paths-file` + `filter_entry` | `ccr_hash.rs`, `scripts/archify_artifacts.py` (`T1.2`) | `T2.1`, `T3.2` |
| Python UI bridge & `gate_guidance` UI-first | `hooks/scripts/_common.py`, `prompt_context.py`, `bash_gate.py`, `tools/patches/agy_hooks.py` (`T1.3`) | `T2.1` (parity), `T3.1` (`build_agy_plugin.py`) |
| `skills/` UI-first contract & `test_luat_gate_chat.py` | `skills/...`, `tests/test_luat_gate_chat.py` (`T1.4`) | `T2.2` / `T3.1` (`skills_and_agents.py` biên dịch AGY) |
| `CAVEMAN_MCP_SERVERS`, `_read_antigravity`, `--dist=loadgroup`, `.graphifyignore` | `caveman_config.py`, `tdq_transcript.py`, `tdq_timing.py`, `tdq_test.py`, `.graphifyignore` (`T1.5`) | `T3.1` (cài AGY), `T3.2` (Graphify & latency), `T3.3` (`tron-bo`) |
| Chuỗi phiên bản `0.111.0` (`Cargo.toml`, 4 tệp Python & 3 tệp JSON) & binary 3 OS | `T2.1`, `T2.2`, `T2.3`, `T2.4` | `T3.1`, `T3.2`, `T3.3`, `T4.1`, `T4.2` |

## P1 — Cầu nối UI `transcriptPath`, Lỗi dây chuyền & Tối ưu Gói 1–2
- Tiến độ: Đã xong T1.2; T1.3 đã sửa gate_guidance, _common.py, bash_gate.py, đang hoàn tất prompt_context.py + agy_hooks.py

- [x] **T1.1** (e18m) Xây cầu nối `transcriptPath` cho `ask_question`, vá `extract_spawned_conversation_id` + `resolve_rel_in_project`, lọc RTK và `SessionStart` nhanh trong Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`
  - Dùng: `agy-customizations`
  - Để: đối chiếu hợp đồng `PostToolUse` (`hooks.md:248`, `plugins.md`) trước khi sửa cầu nối `transcriptPath` và `SessionStart` fast-path
  - Ra: `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`
  - Kiểm: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`
  - Không dùng cho: không sửa file cấu hình hệ thống ngoài phạm vi repo
  - Req: `Spec §1 Nhóm A1, B1, §3c #1–#2, §4 #1–#6, §6 Q1, Q2, Q5` · Ngoài phạm vi: Không nới lỏng 4 guard anti-spoofing; không chạm `ccr_hash.rs` hay `Cargo.toml`
  - Chạm: `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/mod.rs`, `hooks/rust/tdq-dispatch/src/main.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks.md:248`, schema `transcript.jsonl` (`GENERIC`, `PLANNER_RESPONSE`, `USER_INPUT`) | Produces: `TurnMeta.pending_ui_call`, `read_agy_transcript_step`, chuẩn hóa `.tdq-worktrees/`, bộ lọc RTK mới và `session_start` fast-path
  - Neo & Công cụ: `Edit` `TurnMeta`, `handle_ask_tool`, `parse_response_value`, `extract_spawned_conversation_id`, `resolve_rel_in_project`, `should_skip_rtk_rewrite`, `route_event`; `Write` tạo mới `hooks/rust/tdq-dispatch/src/events/session_start.rs`
  - Trước → Sau: `PostToolUse` AGY rớt `empty_qa` im lặng, `sessions.json` thiếu subagent, `.tdq-worktrees/.../docs/` bị chặn nhầm, RTK spawn cả `git status`/`ls`, `SessionStart` luôn qua Python (`220 ms`) → `ask_question` mở đủ 5 cổng, worktree sạch, RTK bỏ lệnh ngắn và `SessionStart` chạy nhanh ở Rust
  - Tiêu chí chấp nhận (EARS): KHI `PostToolUse` thiếu `result` trên host `agy`, HỆ THỐNG PHẢI tra `transcriptPath` đúng `step_idx` (tối đa `512 KB` đuôi), giữ trọn 4 guard + `git push` safety, ghi log rõ và pass `100%` `cargo test`
  - Logic cốt lõi: Thêm `PendingUiCall` vào `TurnMeta`; tách module đọc đuôi `transcript_full.jsonl`/`transcript.jsonl` (`step_index == step_idx`, `GENERIC`, `DONE`, `PLANNER_RESPONSE.tool_calls`, bóc header thời gian, `^A(\d+):`) kèm dọn ticket chống replay; sửa `extract_spawned_conversation_id` và `resolve_rel_in_project`; mở rộng `should_skip_rtk_rewrite`; thêm fast-path `SessionStart` tương đương `HEAD` + `TDQ:GON` khi stamp sẵn sàng.
  - Ca góc hiểm & Assert: Tệp đọc qua `read_file` chứa text `A1: duyệt spec` hoặc flush trễ sau `PostToolUse` → chỉ tin đúng `step_index == ticket.step_idx` và fail-closed khi hủy/trễ quá hạn · `assert cargo_test_rc == 0`

- [x] **T1.2** (e10m) Tăng tốc `archify-hash` Rust bằng `WalkBuilder::filter_entry` + `--paths-file` và đẩy đường băm lớn trong `archify_artifacts.py` về Rust — Test: `py -3 -X utf8 -m pytest tests/test_archify_artifacts.py tests/test_tdq_archify.py -q`
  - Req: `Spec §1 Nhóm B1, §3c #2, §4 #5, §6 Q4` · Ngoài phạm vi: Không đổi định dạng manifest JSON và không làm sai lệch hash đầu ra so với Python
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/ccr_hash.rs`, `scripts/archify_artifacts.py`, `tests/test_archify_artifacts.py`, `tests/test_tdq_archify.py`
  - Cần: Không
  - Giao tiếp: Consumes: danh sách loại trừ Archify và `source_paths` trong `manifest.json` | Produces: `cli_archify_hash` có `filter_entry` + `--paths-file` và `source_fingerprint()` dùng Rust cho tập lớn
  - Neo & Công cụ: `Edit` trên `ccr_hash.rs:348-430`, `archify_artifacts.py:429-460`, thêm test ở `test_archify_artifacts.py` & `test_tdq_archify.py`
  - Trước → Sau: `archify-hash` đi vào `target/` và `.git/` mất `3,006 ms`; `archify_artifacts` băm tuần tự `1,113` tệp mất `833 ms` → tỉa sớm thư mục rác ngay trong walker (`< 400 ms`) và dùng Rust `--paths-file` khi `paths` lớn
  - Tiêu chí chấp nhận (EARS): KHI chạy `archify-hash` hay `source_fingerprint()`, HỆ THỐNG PHẢI cho hash SHA-256 giống hệt bản cũ nhưng không bước vào `target/`/`.git/`/`.pytest_cache/`/`.venv/`/`graphify-out/`
  - Logic cốt lõi: Gắn `WalkBuilder::filter_entry` kiểm tên thư mục bị loại trước khi vào con hoặc gọi `fs::canonicalize`; thêm cờ `--paths-file` đọc danh sách đường dẫn theo từng dòng; trong `archify_artifacts.py` gọi `tdq-dispatch cli archify-hash --paths-file` với fallback Python an toàn nếu thiếu binary.
  - Ca góc hiểm & Assert: Đường dẫn chứa symlink hoặc đường dẫn không tồn tại trong `source_paths` → khớp đúng quy tắc báo lý do thiếu tệp của Python cũ · `assert sha_rust == sha_python`

- [x] **T1.3** (e12m) Đồng bộ cầu nối UI `transcriptPath` trên Python fallback và đổi toàn bộ guidance bị chặn sang ưu tiên `ask_question` — Test: `py -3 -X utf8 -m pytest tests/test_prompt_context.py tests/test_gate_guidance.py -q`
  - Tiến độ: Hoàn tất `T1.3` (kể cả nối `subagent_stop.py` + đồng bộ `agy_hooks.py`); `pytest tests/test_prompt_context.py tests/test_gate_guidance.py tests/test_luat_subagent_pr.py tests/test_subagent_start.py -q` -> `81 passed, 132 subtests`.
  - Req: `Spec §1 Nhóm A1, A2, §3c #1, §4 #1–#3, §6 Q1, Q2, Q3` · Ngoài phạm vi: Không tự ý bỏ fallback chat trên host CLI không có hook UI
  - Chạm: `hooks/scripts/_common.py`, `hooks/scripts/prompt_context.py`, `hooks/scripts/search_observe.py`, `hooks/scripts/subagent_stop.py`, `hooks/scripts/bash_gate.py`, `tools/patches/gate_guidance.json`, `tools/patches/gate_guidance.py`, `tools/patches/agy_hooks.py`, `tests/test_prompt_context.py`, `tests/test_gate_guidance.py`
  - Cần: Không
  - Giao tiếp: Consumes: schema `TurnMeta.pending_ui_call` từ `T1.1` và `gate_guidance` contract | Produces: parity Python đọc `transcriptPath` + hint `[TDQ:APPROVE]`/`[TDQ:GIT]` hướng về `ask_question`
  - Neo & Công cụ: `Edit` trên `_common.py`, `prompt_context.py:307,614,976`, `search_observe.py`, `bash_gate.py:117-126`, `gate_guidance.json:67-80`, `agy_hooks.py`
  - Trước → Sau: Nhánh Python chỉ đọc payload có `response` và khi chặn vẫn ép `"In lại khối lựa chọn trong chat"` / `"wait for user approval message"` → đọc chung `transcriptPath` khi `agy` và hướng dẫn mở `ask_question` trên IDE (giữ fallback CLI)
  - Tiêu chí chấp nhận (EARS): KHI mô phỏng `PostToolUse` AGY không có `result` và `PreInvocation` bằng `TDQ_HOOK_ENGINE=python`, HỆ THỐNG PHẢI giải mã đúng bước `GENERIC`, giữ nguyên `4` guard và chạy mượt `agy_hooks.py` không gãy patch
  - Logic cốt lõi: Thêm helper đọc đuôi `512 KB` `transcriptPath` theo `step_idx` dùng chung giữa `search_observe.py` & `prompt_context.py`; lưu `pending_ui_call` trong `_common.py` `TurnMeta`; sửa `gate_guidance.json`, `bash_gate.py`, `prompt_context.py` và `agy_hooks.py` sang thông điệp UI-first.
  - Ca góc hiểm & Assert: Lệch regex khi `tools/patches/agy_hooks.py` vá `prompt_context.py` → chạy thử patch trên thư mục tạm ngay trong test · `assert patched_ok and python_ui_approved`

- [x] **T1.4** (e10m) Mở khóa luật gate UI-first trong `tests/test_luat_gate_chat.py` và cập nhật toàn bộ cổng hỏi trong `skills/` (giữ CLI fallback) — Test: `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py -q`
  - Tiến độ: Hoàn tất `T1.4`, cập nhật `token-budget.json` qua `.venv-tokens`; `pytest test_doc_lint test_docs_consistency test_luat_gate_chat test_token_budget test_luat_skill test_skill_tokens test_skill_shape -q` -> `150 passed, 409 subtests`.
  - Dùng: `antigravity-guide`
  - Để: bám chuẩn `ask_question` UI và CLI `agy` fallback trong tài liệu Antigravity khi viết lại các cổng duyệt `skills/`
  - Ra: `skills/tdq-conventions/references/approval.md`
  - Kiểm: `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py -q`
  - Không dùng cho: không xóa khối hướng dẫn fallback chữ cho host CLI thuần
  - Req: `Spec §1 Nhóm A2, §4 #3, §6 Q3` · Ngoài phạm vi: Không vượt `token_budget` và không vi phạm `i18n_check.py` / ký tự cấm trong user-facing block
  - Chạm: `tests/test_luat_gate_chat.py`, `skills/tdq-conventions/references/approval.md`, `skills/tdq-intake/SKILL.md`, `skills/tdq-intake/references/lane-decision.md`, `skills/tdq-intake/references/analyze-full.md`, `skills/tdq-intake/references/quick-lane.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-plan/references/mode-gate.md`, `skills/tdq-build/references/report-template.md`, `skills/tdq-check-status/SKILL.md`
  - Cần: Không
  - Giao tiếp: Consumes: `user-facing-block.md` và `interview.md` làm chuẩn | Produces: 10 file skill/reference dùng thống nhất native question UI + CLI fallback và test khóa chiều ngược lại
  - Neo & Công cụ: `Edit` trên `test_luat_gate_chat.py:27,68-100`, `approval.md:76` và `9` file cổng gate trong `skills/`
  - Trước → Sau: `DUOC_NHAC` cấm mọi file skill khác nhắc công cụ popup; mẫu `lane`, `muc_qc`, `quick`, `spec`, `plan`, `mode`, `commit`, `check-status` vẫn hướng về chat → toàn bộ cổng gate ưu tiên `AskUserQuestion` (biên dịch thành `ask_question` trên AGY) kèm khung CLI fallback
  - Tiêu chí chấp nhận (EARS): KHI chạy `test_luat_gate_chat.py`, `i18n_check.py` và `doc_lint.py` trên các skill đã sửa, HỆ THỐNG PHẢI đạt `0` lỗi và xác nhận mọi cổng duyệt chính đều ưu tiên UI
  - Logic cốt lõi: Thay test `test_popup_khong_xuat_hien_ngoai_hai_file_viet_luat` bằng kiểm tra bắt buộc mọi cổng trong `GATE_UI_FILES` ưu tiên `AskUserQuestion` kèm nhánh `fall back`; sửa `approval.md:76` hợp lệ hóa chọn lựa qua UI; sửa câu lệnh mẫu ở 9 tệp skill nhưng giữ khối chữ làm fallback CLI.
  - Ca góc hiểm & Assert: Sửa skill làm đội token vượt trần `token_budget` hoặc lộ tiếng Anh/emoji sai quy tắc → kiểm tra ngắn gọn và chạy `token_budget` + `i18n_check.py` · `assert pytest_rc == 0 and i18n_errors == 0`

- [x] **T1.5** (e12m) Triển khai tối ưu Đợt 2: `caveman_config.py` bỏ `lsp`, parser Antigravity cho `tdq_transcript.py` + `tdq_timing.py`, `tdq_test.py` `--dist=loadgroup` + `xdist_group` & `.graphifyignore` — Test: `py -3 -X utf8 -m pytest tests/test_caveman_setup.py tests/test_caveman_agy_launcher.py tests/test_transcript.py tests/test_timing.py tests/test_tdq_runner_integration.py tests/test_tdq_test_manifest.py -q`
  - Tiến độ: Đã gộp `t1.5` + áp dụng root `pytest.ini`, `.graphifyignore`, sửa `tests/test_agy_host_setup.py`; chạy trọn bộ `T1.5` + 4 tệp `serial_timing` (`-W error::pytest.PytestUnknownMarkWarning`) -> `309 passed, 59 subtests`.
  - Req: `Spec §1 Nhóm B1, B2, §3c #2–#3, §4 #7–#8, §6 Q5, Q6, Q7` · Ngoài phạm vi: Không phá hỗ trợ Claude Code & Codex CLI trong `tdq_transcript.py`
  - Chạm: `scripts/caveman_config.py`, `scripts/tdq_transcript.py`, `scripts/tdq_timing.py`, `scripts/tdq_test.py`, `pytest.ini`, `.graphifyignore`, `tests/test_caveman_setup.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_transcript.py`, `tests/test_timing.py`, `tests/test_tdq_runner_integration.py`, `tests/test_tdq_test_manifest.py`, `tests/test_setup_bundle_e2e.py`, `tests/test_setup_log_service.py`, `tests/test_tdq_simulate_verify.py`, `tests/test_rust_latency_benchmark.py`
  - Cần: Không
  - Giao tiếp: Consumes: cấu trúc `transcript.jsonl` Antigravity và cơ chế `.tdq-runtime/` | Produces: `CAVEMAN_MCP_SERVERS` bỏ `lsp`, `_read_antigravity` tính `tool_call_seconds`/`observed_union_seconds`, `--dist=loadgroup` và `.graphifyignore`
  - Neo & Công cụ: `Edit` trên `caveman_config.py:20`, `tdq_transcript.py:341,473`, `tdq_test.py:1124,1155`, `pytest.ini`, tạo `.graphifyignore`, gắn `@pytest.mark.xdist_group("serial_timing")` lên `4` tệp test hay tranh chấp
  - Trước → Sau: Caveman bọc cả `lsp`; `47/47` request AGY trả `missing_metadata` / `observed_union_seconds=null`; `tdq_test.py` dùng `--dist=loadfile` gây flake CPU; Graphify quét trùng `plugins/tdq-workflow-agy/` → hết `missing_metadata` trên phiên AGY có runtime, hết tranh chấp nhóm `serial_timing` và loại bản sao sinh tự động khỏi Graphify
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_timing.py show` trên bản ghi `transcript.jsonl` Antigravity kèm `.tdq-runtime/`, HỆ THỐNG PHẢI trả `observed_union_seconds > 0` và loại bỏ bước chờ `ask_question` (`^A1:`) khỏi `tool_call_seconds`
  - Logic cốt lõi: Thu gọn `CAVEMAN_MCP_SERVERS = ("chrome-devtools", "tavily-primary")`; thêm `_read_antigravity` + map phiên từ `.tdq-runtime/` trong `tdq_transcript.py` (kèm `tdq_timing.py` nếu cần truyền mapping); đổi `loadfile` → `loadgroup` ở `tdq_test.py` & cập nhật 2 test runner/manifest; khai báo marker `xdist_group` ở `pytest.ini`; tạo `.graphifyignore` chứa `plugins/tdq-workflow-agy/` và `docs/tdq/artifacts/`.
  - Ca góc hiểm & Assert: Bước `GENERIC` là `ask_question` kéo dài nhiều giờ chờ user → nhận diện cặp `Created At:/Completed At:` + thân `^A1:` và không cộng vào `tool_call_seconds` · `assert observed_union > 0 and "lsp" not in caveman_servers`

**Xong P1 khi**: Cả `5` task `T1.1`–`T1.5` pass test thành phần, `cargo test` xanh, Python parity khớp 100%, và hoàn thành `TDQ` skill UI-first + tối ưu Đợt 1–2.

## P2 — Đồng bộ phiên bản `0.111.0`, Build Rust 3 OS thật & Parity

- [x] **T2.1** (e8m) Nâng crate `Cargo.toml` lên `0.111.0`, kiểm `cargo clippy -- -D warnings`, biên dịch `bin/tdq-dispatch.exe` Windows & mở rộng + chạy `tests/test_rust_dispatch_parity.py` — Test: `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q`
  - Tiến độ: Đã nâng `Cargo.toml` lên `0.111.0`, pass `cargo clippy` + `62` Rust tests (`58 + 4`), atomic-copy `bin/tdq-dispatch.exe` (`0.111.0`), đồng bộ Python `scripts/rtk_integration.py` + `hooks/scripts/edit_gate.py`, pass `tests/test_edit_gate.py tests/test_rtk_integration.py` (`68 passed, 3 subtests`) và `test_v0111` parity (`1 passed`).
  - Req: `Spec §1 Nhóm C, §2 #1–#2, §6 Q1, Q2, Q8, Q9` · Ngoài phạm vi: Không sửa mã sự kiện khác ngoài nâng phiên bản & kiểm parity
  - Chạm: `hooks/rust/tdq-dispatch/Cargo.toml`, `bin/tdq-dispatch.exe`, `tests/test_rust_dispatch_parity.py`
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: toàn bộ thay đổi Rust từ `T1.1`–`T1.2` và Python từ `T1.3` | Produces: `bin/tdq-dispatch.exe` `0.111.0` + ca test parity mới cho `transcriptPath` UI bridge, RTK skip, `archify-hash --paths-file` và worktree `in_docs`
  - Neo & Công cụ: `Edit` trên `Cargo.toml` (`0.110.0` → `0.111.0`) và `tests/test_rust_dispatch_parity.py`, `cargo clippy -- -D warnings`, `cargo test --quiet`, `cargo build --release`
  - Trước → Sau: `bin/tdq-dispatch.exe` dừng ở `0.110.0` chưa chứa bản vá → `0.111.0`, pass `100%` clippy, `cargo test` và parity test giữa Rust & Python
  - Tiêu chí chấp nhận (EARS): KHI chạy `bin\tdq-dispatch.exe --version` và `test_rust_dispatch_parity.py`, HỆ THỐNG PHẢI in `0.111.0` và `0` sai khác hành vi giữa Rust và Python
  - Logic cốt lõi: Cập nhật `version = "0.111.0"`, thêm các test case parity mới vào `test_rust_dispatch_parity.py`, kiểm `clippy`, `cargo test`, build release sang `bin/tdq-dispatch.exe` (dùng target dir riêng nếu `tdq-dispatch.exe` đang bị process giữ khóa).
  - Ca góc hiểm & Assert: `bin/tdq-dispatch.exe` bị Windows khóa khi đang chạy hook → đóng ghi an toàn qua copy nguyên tử hoặc ghi sang tệp tạm rồi `os.replace` · `assert ("0.111.0" in ver_out) and parity_rc == 0`

- [x] **T2.2** (e4m) Đồng bộ `0.111.0` trên `4` tệp Python CLI & công cụ đóng gói Antigravity (`Uniform Mechanical Sweep`) — Test: `py -3 -X utf8 -c "import pathlib; fs=['scripts/tdq_rust_cli.py','tools/patches/agy_manifests.py','tools/patches/__init__.py','tools/build_agy_plugin.py']; assert all('0.111.0' in pathlib.Path(f).read_text(encoding='utf-8') for f in fs)"`
  - Req: `Spec §1 Nhóm C, §2 #2, §6 Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` logic runtime ngoài các chuỗi phiên bản `0.110.0` → `0.111.0`
  - Chạm: `scripts/tdq_rust_cli.py`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`
  - Cần: `T1.3`, `T1.4`, `T1.5`
  - Giao tiếp: Consumes: chuỗi `0.110.0` tại `4` nguồn Python | Produces: `4/4` tệp Python đồng nhất `0.111.0`
  - Neo & Công cụ: `Edit` trên `scripts/tdq_rust_cli.py`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`
  - Trước → Sau: `4` tệp Python mang `0.110.0` → đồng loạt chuyển sang `0.111.0` với `0` sót
  - Tiêu chí chấp nhận (EARS): KHI tìm chuỗi `0.110.0` trong `4` tệp này, HỆ THỐNG PHẢI trả `0` kết quả và `0.111.0` hiện diện đủ tại `4/4` tệp
  - Logic cốt lõi: Sửa đúng các hằng số và trợ giúp phiên bản ở `4` tệp theo mẫu đồng nhất.
  - Ca góc hiểm & Assert: Sót chuỗi `0.110.0` ở dòng trợ giúp CLI `build_agy_plugin.py` → kiểm tra cả dòng đầu lẫn phần `argparse` · `assert remaining_py_0110 == 0`

- [x] **T2.3** (e3m) Đồng bộ `0.111.0` trên `3` tệp JSON metadata phát hành (`Uniform Mechanical Sweep`) — Test: `py -3 -X utf8 -c "import json, pathlib; fs=['.claude-plugin/plugin.json','.codex-plugin/plugin.json','docs/tdq/.tdq-phat-hanh.json']; assert all('0.111.0' in json.dumps(json.loads(pathlib.Path(f).read_text(encoding='utf-8'))) for f in fs)"`
  - Req: `Spec §1 Nhóm C, §2 #2, §6 Q9` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi trường metadata khác ngoài phiên bản `0.110.0` → `0.111.0`
  - Chạm: `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`
  - Cần: `T1.4`, `T1.5`
  - Giao tiếp: Consumes: khóa phiên bản `"0.110.0"` tại `3` tệp JSON | Produces: `3/3` tệp JSON hợp lệ ở `"0.111.0"`
  - Neo & Công cụ: `Edit` trên `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`
  - Trước → Sau: `3` JSON manifest mang `0.110.0` → đồng loạt chuyển sang `0.111.0` không lỗi cú pháp
  - Tiêu chí chấp nhận (EARS): KHI phân tích JSON `3` tệp trên, HỆ THỐNG PHẢI đọc được `"0.111.0"` tại cả `3/3` tệp
  - Logic cốt lõi: Thay `"0.110.0"` thành `"0.111.0"` ở đúng `3` khóa phiên bản.
  - Ca góc hiểm & Assert: Lỗi dấu phẩy JSON hoặc sót chuỗi cũ → xác thực trực tiếp bằng `json.loads` · `assert remaining_json_0110 == 0`

- [x] **T2.4** (e8m) Biên dịch + `cargo test` `tdq-dispatch 0.111.0` qua SSH `ubuntu-100-95` (Linux musl) và `mbair` (macOS arm64) — Test: `py -3 -X utf8 -c "import pathlib; assert pathlib.Path('bin/tdq-dispatch-linux-x86_64').read_bytes()[:4]==b'\x7fELF' and pathlib.Path('bin/tdq-dispatch-darwin-arm64').read_bytes()[:4]==b'\xcf\xfa\xed\xfe'"`
  - Tiến độ: Đã chạy `cargo test --quiet` (`58` + `4` = `62` passed) & `--version` (`0.111.0 (757bf6e9)`) trên cả `ubuntu-100-95` (`x86_64-unknown-linux-musl`) và `mbair` (`darwin-arm64`), `scp` về `bin/` (xác nhận `\x7fELF` và `\xcf\xfa\xed\xfe`), và dọn sạch `/tmp/tdq-build-0111*`.
  - Req: `Spec §1 Nhóm C, §2 #1, §6 Q8` · Ngoài phạm vi: Không build `darwin-x64` từ Windows; không sửa CI workflow
  - Chạm: `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: mã nguồn Rust `0.111.0` sạch từ `T1.1`, `T1.2`, `T2.1` | Produces: 2 nhị phân release Linux musl và macOS arm64 tại `bin/` đã qua `cargo test` thật
  - Neo & Công cụ: Tarball `Cargo.toml` + `src/`, SSH `ubuntu-100-95` (`musl-gcc`) và `mbair`, `scp` kéo về `bin/`, dọn `/tmp/tdq-build-0111*`
  - Trước → Sau: `bin/tdq-dispatch-linux-x86_64` và `darwin-arm64` đang là `0.110.0` cũ → binary `0.111.0` đã kiểm `cargo test` xanh trên 2 OS thật
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất kéo về `bin/`, HỆ THỐNG PHẢI có `cargo test` `100%` pass trên cả 2 máy, `--version` trên `mbair` in `0.111.0`, và `0` thư mục `/tmp/tdq-build-0111*` còn sót
  - Logic cốt lõi: Đóng gói tarball sạch, xuất PATH Cargo trên host SSH, chạy `cargo test --quiet` rồi `cargo build --release`, tải nhị phân về `bin/`, dọn dẹp `/tmp` trong `try/finally`.
  - Ca góc hiểm & Assert: SSH non-interactive thiếu `$HOME/.cargo/bin` → đặt `export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"` ngay đầu lệnh · `assert elf_ok and macho_ok and tmp_cleaned`

**Xong P2 khi**: Cả `8/8` nguồn version mang `0.111.0`, `3/3` binary thật (`Windows x64`, `Linux musl`, `macOS arm64`) đều qua `cargo test` và parity test xanh `100%`.

## P3 — Đóng gói AGY, Đồng bộ Cục bộ, Graphify/Master Map, Benchmark & Full Suite

- [x] **T3.1** (e6m) Biên dịch `plugins/tdq-workflow-agy/` (`0.111.0`), `agy plugin validate --strict`, cập nhật & chạy `tools/install_agy_plugin.py` (giữ direct binary + Caveman bỏ `lsp`) và `tools/run_full_verification.py` — Test: `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py tests/test_tdq_rust_cli.py -q`
  - Tiến độ: Đã đóng gói `plugins/tdq-workflow-agy/` `0.111.0`, `agy.exe plugin validate --strict` `0` findings, cài `241` tệp sang `~/.gemini/` (SHA-256 3 chiều khớp, `lsp` bỏ bọc Caveman), `run_full_verification.py --allow-host-only-skew` đạt `28/28`, và `62 passed` trên 5 suite kiểm isolation + validate + CLI (`test_rust_dispatch_parity.py` + `test_rust_latency_benchmark.py` cũng đạt `0` lỗi).
  - Req: `Spec §1 Nhóm B1, C, §2 #3, #5, §6 Q3, Q5, Q8` · Ngoài phạm vi: Không ghi đè tệp cá nhân ngoài `~/.gemini/config/plugins/tdq-workflow-agy/` và `~/.gemini/config/config.json` (nếu cần)
  - Chạm: `tools/install_agy_plugin.py`, `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/manifest.json`, `plugins/tdq-workflow-agy/README.md`, `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
  - Cần: `T2.1`, `T2.2`, `T2.3`, `T2.4`
  - Giao tiếp: Consumes: `skills/`, `hooks/`, `tools/patches/`, `caveman_config.py`, `3` binary `0.111.0` | Produces: `plugins/tdq-workflow-agy/` hoàn chỉnh + bản cài `~/.gemini/` đồng bộ SHA-256 `3/3`
  - Neo & Công cụ: `tools/build_agy_plugin.py --allow-host-only-skew`, `agy.EXE plugin validate --strict --json`, `tools/install_agy_plugin.py --sync-local-mcp --backup`, `tools/run_full_verification.py --allow-host-only-skew`
  - Trước → Sau: Gói AGY và `~/.gemini/` chạy bản `0.110.0` (chưa có cầu nối UI và Caveman vẫn bọc `lsp`) → gói `0.111.0` `0` findings, `~/.gemini/` dùng trực tiếp `bin\tdq-dispatch.exe` mới và Caveman chỉ bọc `chrome-devtools` + `tavily-primary`
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra SHA-256 `3` chiều (`bin/`, `plugins/`, `~/.gemini/`), `agy plugin validate` và `mcp_config.json` cục bộ, HỆ THỐNG PHẢI khớp `100%` hash, `0` findings và `lsp` không còn bị bọc bởi `caveman`
  - Logic cốt lõi: Kiểm tra `install_agy_plugin.py` khi đồng bộ `--sync-local-mcp` gọi lại `caveman_config` để tháo bọc `lsp` nếu trước đó từng bật; chạy `build_agy_plugin.py --allow-host-only-skew`, `install_agy_plugin.py`, `agy plugin validate --strict` và `run_full_verification.py`.
  - Ca góc hiểm & Assert: Sót đường dẫn `Users/admin` hay thiếu file patch trong `plugins/tdq-workflow-agy/` → kiểm tra sạch bằng `run_full_verification.py` · `assert agy_findings == 0 and sha_3way_match`

- [x] **T3.2** (e5m) Tái tạo Graphify với `.graphifyignore`, đồng bộ Master Map `docs/architecture/` về `current`, kiểm `TDQ_LOG=0/1` trên binary cục bộ & chạy `bench_latency.py --runs 5` đối chứng — Test: `py -3 -X utf8 scripts/tdq_archify.py status`
  - Tiến độ: Đã tái tạo Graphify (`8.65 MB`, `7,026` nodes, `0` hits `plugins/tdq-workflow-agy/`), `tdq_archify sync-master` đạt `status=current` (`reasons=[]`), probe `TDQ_LOG=0/1` đạt `0`/`90` bytes, và xuất `bench-after.json` (`archify_rust_cli_hash=247.08 ms`, `hook_rust_pretool_bash_rtk=22.37 ms`, `archify_verify_report=532.06 ms`, `graphify_query_readonly=915.74 ms`).
  - Req: `Spec §1 Nhóm B1, B2, C, §4 #5–#9, §6 Q4, Q5, Q7, Q9` · Ngoài phạm vi: Không sửa mã sản phẩm nếu không có lỗi thật phát sinh từ phép đo
  - Chạm: `graphify-out/graph.json`, `docs/architecture/manifest.json`, `docs/architecture/index.html`, `docs/architecture/status.json`, `docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/bench-after.json`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: `.graphifyignore`, toàn bộ code `0.111.0` + binary `~/.gemini/` | Produces: `graph.json` gọn (`< 9 MB`), Master Map `current`, số đo đối chứng `bench-after.json` + probe `TDQ_LOG=0/1`
  - Neo & Công cụ: `Edit` `docs/architecture/manifest.json`; `Write` tạo mới `docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/bench-after.json` (từ `bench_latency.py --runs 5` và `graphify update . --force` + `scripts/tdq_archify.py sync-master`)
  - Trước → Sau: `graph.json` nặng `14.98 MB`, `archify-hash` tốn `3,006 ms`, `git status` hook `72.46 ms`, `SessionStart` `220.68 ms` → `graph.json < 9 MB`, Master Map `current`, `archify-hash < 400 ms`, `git status` hook `~20 ms`, `TDQ_LOG=0` ra `0` byte
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_archify.py status` và `bench_latency.py --runs 5`, HỆ THỐNG PHẢI đạt `current` (`reasons=[]`), `archify_rust_cli_hash < 400 ms` và `graph.json < 9 MB`
  - Logic cốt lõi: Quét lại Graphify áp `.graphifyignore`, đồng bộ `sync-master`, đo `TDQ_LOG=0/1` trực tiếp trên `~/.gemini/.../tdq-dispatch.exe` và xuất `bench-after.json`.
  - Ca góc hiểm & Assert: `graphify` đọc nhầm cache cũ chưa loại bỏ `plugins/tdq-workflow-agy/` → kiểm kích thước và danh sách source trong `graph.json` · `assert status == "current" and archify_hash_ms < 400`

- [x] **T3.3** (e10m) Chạy trọn bộ kiểm thử `muc_qc = full` (`smoke-e2e --changed` + `tron-bo --workers auto --fresh --reuse off` dùng `--dist=loadgroup`), cập nhật `CHANGELOG.md` (`<= 500` dòng), `README.md` & `README-Antigravity.md` — Test: `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`
  - Tiến độ: Đã sửa `T4` `list_symbols` (`c6c8cffc`) + `strip_xdist_group` (`de19ee2`) + 5 điểm hở hợp đồng (`c43a397b`), `smoke-e2e --changed --workers auto` PASS `432 passed, 239 subtests passed` (`167.62s`), `tron-bo --workers auto --fresh --reuse off` PASS `5,212 passed, 12 skipped, 3,161 subtests passed` (`494.01s`, `sha256: 5f67f430`), `test_docs_consistency.py` (`9 passed`) + `doc_lint` (`0` lỗi) + Master Map `current`.
  - Req: `Spec §1 Nhóm C, §2 #2, §6 Q7, Q8, Q9` · Ngoài phạm vi: Không nới assertion hoặc giấu ca lỗi; giữ `CHANGELOG.md <= 500` dòng
  - Chạm: `CHANGELOG.md`, `README.md`, `README-Antigravity.md`
  - Cần: `T3.1`, `T3.2`
  - Giao tiếp: Consumes: bộ mã & gói `0.111.0` đã đóng gói + số đo thực từ `T3.2` | Produces: kết quả `smoke-e2e` & `tron-bo` xanh `100%` dưới `--dist=loadgroup` và tài liệu gốc `0.111.0` chuẩn xác
  - Neo & Công cụ: `scripts/tdq_test.py smoke-e2e --changed --workers auto`, `scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`, `Edit` trên `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, rồi `tests/test_docs_consistency.py`
  - Trước → Sau: Bản phát hành dừng ở `0.110.0` và `tron-bo` thỉnh thoảng flake xdist → `tron-bo` xanh sạch dưới `--dist=loadgroup`, `CHANGELOG.md` + `README.md` + `README-Antigravity.md` đồng bộ `0.111.0` & tổng test pass thực đo
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `smoke-e2e`, `tron-bo` và sửa tài liệu, HỆ THỐNG PHẢI đạt `0` lỗi thật (`tron-bo` pass sạch không cần rerun solo cho nhóm `serial_timing`), `CHANGELOG.md <= 500` dòng và `test_docs_consistency.py` PASS
  - Logic cốt lõi: Chạy `smoke-e2e` và `tron-bo`; điền đúng tổng pass thực đo vào `README.md` và mục `## 0.111.0 — 2026-11-29` vào `CHANGELOG.md`, cập nhật `README-Antigravity.md`, chạy `doc_lint.py`, `i18n_check.py` và `test_docs_consistency.py` sau chỉnh sửa cuối.
  - Ca góc hiểm & Assert: Sửa `README.md` sau `tron-bo` khiến `test_docs_consistency` lệch chữ → chạy lại `test_docs_consistency` & `tdq_archify status` sau lần sửa cuối · `assert tron_bo_failed == 0 and changelog_lines <= 500`

**Xong P3 khi**: Gói AGY & `~/.gemini/` đồng bộ SHA `0.111.0`, `archify-hash < 400 ms`, `graph.json < 9 MB`, Master Map `current`, `smoke-e2e` + `tron-bo` xanh `100%`, và `CHANGELOG.md`/`README.md`/`README-Antigravity.md` khớp số thực.

## P4 — Nghiệm thu QC mức `full`, Báo cáo + Archify HTML & Phát hành GitHub `v0.111.0`

- [x] **T4.1** (e8m) Kiểm định độc lập `tdq-security-reviewer` + `tdq-qc-tester`, xuất biên bản QC, báo cáo hoàn tất MD + Archify HTML `current` và chạy `tdq_meta_gate --all --check-cli` — Test: `py -3 -X utf8 scripts/tdq_meta_gate.py --all --check-cli`
  - Req: `Spec §2 #7, §6 Q1–Q9` · Ngoài phạm vi: Không đóng `phase=idle` trước khi xuất đủ QC, báo cáo MD + HTML và `tdq_meta_gate`
  - Chạm: `docs/tdq/qc/2026-11-29-1339-fix-ui-gate-va-do-tre.md`, `docs/tdq/reports/2026-11-29-1339-fix-ui-gate-va-do-tre.md`, `docs/tdq/reports/2026-11-29-1339-fix-ui-gate-va-do-tre.html`, `docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/bao-cao.archify.md`
  - Cần: `T3.3`
  - Giao tiếp: Consumes: toàn bộ bằng chứng `T1.1`–`T3.3` và `bench-after.json` | Produces: thẻ QC CLEAN/PASS, báo cáo `4` phần + bảng đối chứng Trước/Sau, Archify HTML `current`
  - Neo & Công cụ: `tdq-security-reviewer` (`model=pro`), `tdq-qc-tester`, `Write` `qc/*.md`, `reports/*.md`, `bao-cao.archify.md`, `tdq_archify.py render/verify`, `doc_lint.py`, `tdq_meta_gate.py --all --check-cli`
  - Trước → Sau: Chưa có hồ sơ QC và báo cáo cho `0.111.0` → đủ bằng chứng `Q1`–`Q9` (chờ `Q10` tại `T4.2`), báo cáo MD + HTML đạt `current` và `tdq_meta_gate` PASS
  - Tiêu chí chấp nhận (EARS): KHI kiểm `tdq_archify.py verify`, `doc_lint.py` và `tdq_meta_gate.py --all --check-cli`, HỆ THỐNG PHẢI trả `0` lỗi và `status == current`
  - Logic cốt lõi: Chạy `tdq-security-reviewer` soi toàn bộ diff Rust/Python (4 guard + path traversal + chống replay `pending_ui_call`), chạy `tdq-qc-tester` xác minh AST `<= 50` dòng + `i18n_check.py` + số liệu thực, viết báo cáo kèm bảng `Trước vs Sau` `bench_latency.py` và xuất Archify HTML.
  - Ca góc hiểm & Assert: Báo cáo thiếu phần `Trước` / `Sau` / `Đã test gì` / `Kết quả test` hoặc còn gợi ý chưa làm → kiểm tra tự động bằng `doc_lint.py` và `tdq_meta_gate.py` · `assert meta_rc == 0 and report_status == "current"`

- [x] **T4.2** (e6m) Đóng `idle`, commit sạch (không `Co-Authored-By:`), merge `--no-ff` vào `dev`, xuất `main` + `release/antigravity`, gắn tag `v0.111.0`, xin xác nhận `[TDQ:GIT]`, push `4/4` ref lên `origin` và tạo GitHub Release `v0.111.0` — Test: `gh release view v0.111.0 --repo TDQUOC/TDQ-Workflow-Antigravity --json tagName,targetCommitish,url`
  - Tiến độ: Đã gộp `feat/fix-ui-gate-va-do-tre` vào `dev` (`dcc21724`), vá hotfix mở lại `turn_closed=false` khi resume từ subagent (`c36aa839`, 6 suite `189 passed`), xuất `main@9d9082be` + `release/antigravity@2f881e45`, gắn tag `v0.111.0@6cb41317`, duyệt trực tiếp qua `ask_question` UI (`git_grants=["push"]`), đẩy `4/4` ref lên `origin` và phát hành [v0.111.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.111.0).
  - Req: `Spec §1 Nhóm C, §2 #6, §6 Q10` · Ngoài phạm vi: Tuyệt đối không dùng `--force`; không đẩy lên `upstream`; không ghi `Co-Authored-By:`
  - Chạm: Không (thao tác đóng request, Git plumbing `scripts/build_portable.py`, tag, `git push origin` và `gh release create`)
  - Cần: `T4.1`
  - Giao tiếp: Consumes: mã nguồn & báo cáo đã nghiệm thu ở `T4.1` kèm grant `"push"` hợp lệ từ user | Produces: `origin` khớp `4/4` ref + GitHub Release `v0.111.0`
  - Neo & Công cụ: `tdq_finish.py --phase idle`, `git merge --no-ff feat/fix-ui-gate-va-do-tre`, `git branch -d`, `scripts/build_portable.py --sinh-main` & `--sinh-release-agy`, `git tag -a v0.111.0 main`, hỏi `[TDQ:GIT]`, `git push origin dev main release/antigravity v0.111.0`, `gh release create v0.111.0 --repo TDQUOC/TDQ-Workflow-Antigravity --target main`
  - Trước → Sau: `origin` dừng ở `v0.110.0` và nhánh `feat/` chưa gộp → `4/4` ref (`dev`, `main`, `release/antigravity`, `refs/tags/v0.111.0`) đồng bộ trên `origin` và Release `v0.111.0` công khai
  - Tiêu chí chấp nhận (EARS): KHI kiểm `git ls-remote origin` và `gh release view v0.111.0 --repo TDQUOC/TDQ-Workflow-Antigravity`, HỆ THỐNG PHẢI khớp `4/4` hash local, working tree sạch, `0` `Co-Authored-By:` và không chạm `upstream`
  - Logic cốt lõi: Đóng sổ `idle`, commit sạch, merge `--no-ff` về `dev`, xuất nhánh `main` và `release/antigravity`, gắn annotated tag `v0.111.0`, mở cổng `[TDQ:GIT]` xin duyệt user (bằng UI/chat theo cấu hình đang chạy), đẩy `4` ref lên `origin`, tạo Release và đối chiếu `git ls-remote origin`.
  - Ca góc hiểm & Assert: Nhánh `upstream` vô tình có mặt hoặc chưa nhận grant `[TDQ:GIT]` → chỉ dùng tên remote `origin` + repo `TDQUOC/TDQ-Workflow-Antigravity` và dừng xin duyệt nếu chưa có grant · `assert remote_refs == 4 and co_authors == 0`

**Xong P4 khi**: `Q1`–`Q10` đều đạt PASS `100%`, `tdq_meta_gate --all --check-cli` PASS, `4/4` ref trên `origin` khớp hash và Release `v0.111.0` công khai.

## Cụm song song

- **Đợt 1 (5 nhánh song song):** `T1.1` (Rust UI bridge, RTK, `SessionStart`), `T1.2` (`archify-hash` + `archify_artifacts.py`), `T1.3` (Python parity + `gate_guidance` + `agy_hooks`), `T1.4` (`skills/` UI-first + `test_luat_gate_chat.py`), `T1.5` (Caveman, `tdq_transcript`/`tdq_timing`, `loadgroup` + `xdist_group`, `.graphifyignore`). Năm task có `Chạm:` hoàn toàn rời nhau.
- **Đợt 2 (3 nhánh song song):** `T2.1` (`Cargo.toml` `0.111.0` + Windows build + `test_rust_dispatch_parity.py`), `T2.2` (`4` tệp Python `0.111.0`), `T2.3` (`3` tệp JSON metadata `0.111.0`).
- **Đợt 3–7 (tuần tự theo phụ thuộc):** `T2.4` (SSH Linux/macOS) → `T3.1` (đóng gói & cài AGY) → `T3.2` (Graphify, Master Map, `bench_latency.py`) → `T3.3` (`smoke-e2e`, `tron-bo`, `CHANGELOG`/`README`) → `T4.1` (Security, QC `full`, Report + HTML) → `T4.2` (Commit, merge `dev`, `main`/`release/antigravity`, tag, push `origin` & GitHub Release).

## Luật file nóng

Không có tệp nào xuất hiện trùng `Chạm:` giữa hai task trong cùng một đợt song song. Các tệp lõi Rust dùng chung (`pre_tool_use.rs`, `post_tool_use.rs`, `pre_invocation.rs`, `storage.rs`) gom toàn bộ vào `T1.1`, tách hẳn khỏi `ccr_hash.rs` (`T1.2`), `Cargo.toml` (`T2.1`), `hooks/scripts/` (`T1.3`), `skills/` (`T1.4`) và `scripts/tdq_*.py` (`T1.5`).

## Definition of Done

- [x] Q1 Cầu nối `ask_question` qua `transcriptPath` trên Rust & Python mở thông cả `5` cổng (`spec`, `plan`, `quick`, `mode`, `git push`) với payload chuẩn `hooks.md:248` — `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py tests/test_prompt_context.py -q`
- [x] Q2 Giữ nguyên `4` guard anti-spoofing + `git push` safety + chống replay và sửa đủ `extract_spawned_conversation_id` AGY + `resolve_rel_in_project` worktree — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`
- [x] Q3 Thống nhất `100%` kênh UI-first trong `skills/`, `gate_guidance`, `bash_gate`, `prompt_context` & `plugins/tdq-workflow-agy/skills/` — `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py tests/test_gate_guidance.py -q`
- [x] Q4 Tăng tốc `archify-hash` Rust (`filter_entry`, `< 400 ms`) & `archify_artifacts.py` (`--paths-file`) với hash SHA-256 khớp `100%` — `py -3 -X utf8 -m pytest tests/test_archify_artifacts.py tests/test_tdq_archify.py -q`
- [x] Q5 Lọc thông minh RTK (bỏ lệnh git ngắn & alias PowerShell), `SessionStart` nhanh và `CAVEMAN_MCP_SERVERS` bỏ bọc `lsp` — `py -3 -X utf8 -m pytest tests/test_caveman_setup.py tests/test_caveman_agy_launcher.py -q`
- [x] Q6 Telemetry Antigravity trong `tdq_transcript.py` & `tdq_timing.py` trả `observed_union_seconds > 0` (loại trừ giờ chờ `ask_question`) — `py -3 -X utf8 -m pytest tests/test_transcript.py tests/test_timing.py -q`
- [x] Q7 Cô lập test tranh chấp qua `--dist=loadgroup` + `xdist_group` (`tron-bo` pass không flake) và `.graphifyignore` thu gọn `graph.json < 9 MB` — `py -3 -X utf8 -m pytest tests/test_tdq_runner_integration.py tests/test_tdq_test_manifest.py -q`
- [x] Q8 Biên dịch `tdq-dispatch 0.111.0` trên `3` OS thật, đồng bộ SHA-256 `3` chiều ra `~/.gemini/` và đạt chuẩn `agy plugin validate` + `smoke-e2e` + `tron-bo` + `TDQ_LOG=0/1` — `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py tests/test_tdq_rust_cli.py -q`
- [x] Q9 Đồng bộ `8/8` nguồn phiên bản `0.111.0`, Master Map `current`, `CHANGELOG.md <= 500` dòng, `README.md`, `README-Antigravity.md`, `doc_lint`, `i18n_check` và `tdq_meta_gate --all --check-cli` PASS — `py -3 -X utf8 scripts/tdq_meta_gate.py --all --check-cli`
- [x] Q10 Sau xác nhận `[TDQ:GIT]`: merge `--no-ff` về `dev`, xuất `main` + `release/antigravity`, tag `v0.111.0`, đẩy `4/4` ref lên `origin` (`TDQUOC/TDQ-Workflow-Antigravity`) & xuất bản GitHub Release `v0.111.0` — `gh release view v0.111.0 --repo TDQUOC/TDQ-Workflow-Antigravity --json tagName,targetCommitish,url`
