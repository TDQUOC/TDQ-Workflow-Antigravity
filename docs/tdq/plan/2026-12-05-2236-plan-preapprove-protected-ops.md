# PLAN — Duyệt trước Thao tác Bảo vệ trong Khung Plan (`[TDQ:GIT]` & `[TDQ:MCP-POLICY]`)

Ngày: 2026-12-05 · Spec: ../spec/2026-12-05-2236-plan-preapprove-protected-ops.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — đề xuất song song Antigravity Swarm (`tdq_bench`: `team 15.3 phút` vs `main 24.4 phút`, thắng `9.1 phút` với `7/12` task giao nhánh cô lập qua `5` sóng) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia 12 đầu việc thành 5 giai đoạn để xin duyệt trước quyền bảo vệ ngay lúc chốt kế hoạch. Nhiều tác tử chạy song song tối đa 6 nhánh liên tục ở cả hai bản ngôn ngữ mà không bị ngắt hỏi tay. Toàn bộ thay đổi được kiểm định 2 vòng độc lập cùng 0 lỗi.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Hợp đồng Parser Mục Quyền, Git Target & Tài liệu
- P2 — Grant duyệt Plan, Cổng 7 Lớp PreToolUse & Sweep Force-Clean
- P3 — Biên dịch Nhị phân Rust Release
- P4 — Bộ Test Parity, Live Probes, Log & Sync 0-Drift
- P5 — Cập nhật Master Architecture Registry
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `model` hoặc `effort` lúc duyệt plan (`flash` cho explorer, `inherit` cho implementer/QC; khi chạy Swarm mặc định theo `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC/Red-Team).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T1.1`, `T1.4`, `T2.1`, `T2.4`, `T4.1`, `T5.1`) | Worker chuẩn / Python & Docs | `gemini-4-hydrogen-high` | `high` | Xử lý tài liệu, parser/state Python, test parity và đồng bộ Registry trên nhánh cô lập |
| `implement` (`T1.2`, `T1.3`, `T2.2`, `T2.3`, `T2.5`) | Worker phức tạp (Rust Core & Hook) | `gemini-4-hydrogen-xhigh` | `xhigh` | Sửa `command_parser.rs`, `pre_tool_use.rs`, `state_cmd.rs`, `plan_cmd.rs`, `team_cmd.rs` |
| `implement` (`T3.1` & gộp nhánh) | `integrator` | `gemini-4-hydrogen-xhigh` | `xhigh` | Gộp nhánh sạch, biên dịch `tdq-dispatch.exe` release và chạy `cargo test` |
| `qc / report` | `qc-tester`, `redteam-reviewer`, Coordinator | `inherit` | `xhigh` | Kiểm định `muc_qc = ultra`: live probes, Red-Team exploit audit, `tron-bo` & `smoke-e2e` |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phụ thuộc tuân theo `Cần:` (`T1.1..T1.4`, `T2.4`, `T2.5` mở đầu song song tối đa `6` nhánh); không sửa chéo file ngoài `Chạm:`.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao subagent (`Workspace: branch`, giữ `waiting` tái sử dụng) · `[x]` xong (test đỏ trước → code → test xanh → merge sạch → tick `[x]` ngay).
3. Chạy `tdq_test.py vung-cham` mỗi bước (`tron-bo` + `smoke-e2e --changed` + `qc-tester` + Red-Team ở `muc_qc = ultra`); `0 .pyc` dưới `plugins/tdq-workflow-agy/`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); tuân thủ `ANTI-1..ANTI-6`; không tự commit/push; dọn sạch worktree và `_pool/` trước `phase=qc`.
5. Bắt buộc chạy `tdq archify sync-master` ở `T5.1`, bảo đảm `0 coverage_gaps` và `0 spine_errors` qua `tdq archify status --json` trước QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Duyệt thao tác bảo vệ | Bật hộp thoại hỏi tay giữa pha thực thi dù đã duyệt kế hoạch và bật chế độ tự động | Xin duyệt tập trung qua mục khai báo tường minh ngay trong khung kế hoạch |
| Xác thực & Hết hạn | Khóa tạm theo từng lượt hội thoại, dễ gián đoạn và không tách biệt mã băm mục quyền | Khóa chặt theo mã yêu cầu, mã băm riêng mục quyền, áp dụng cả hai chế độ kiểm soát và tự hết hạn sau kiểm thử |
| Dọn thư mục làm việc | Tự ghép vòng lặp xóa thủ công bên ngoài công cụ chuẩn nên vướng cảnh báo dừng | Chuẩn hóa tùy chọn dọn mạnh an toàn trong công cụ dọn dẹp kèm danh sách chặn tệp bí mật |

*Đối chiếu sơ đồ kiến trúc:* Xem HTML Trước/Sau và manifest `current` của [Spec đã duyệt](../spec/2026-12-05-2236-plan-preapprove-protected-ops-preview.html).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI/docs (`i18n_check.py = 0`) · `encoding="utf-8"` · `TDQ_LOG=0` tắt sạch log `stderr` · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên `state schema v6` (`plan_descriptor`/`quick_descriptor`), `7` trường `worktrees.json` và `AGENTS.md <= 2,500 B`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `parse_protected_ops_py`, `ops_section_sha256_py` (Py) | `tdq_plan_scaffold.py` (`T1.1`) | `T2.1` (`tdq_state.py`), `T4.1` |
| `parse_protected_ops_rs`, `ops_section_sha256_rs` (Rs) | `plan_cmd.rs` (`T1.2`) | `T2.2` (`state_cmd.rs`), `T2.3` (`pre_tool_use.rs`), `T3.1` |
| `GitPolicyEvent`, `TdqState.plan_descriptor` | `command_parser.rs` & `storage.rs` (`T1.3`) | `T2.3` (`pre_tool_use.rs`), `T3.1` |
| Docs `plan-template`, `tdq-plan`, `tdq-deep`, `swarm` | `skills/tdq-plan/**` & `skills/tdq-deep/**` (`T1.4`) | `T4.1`, `T5.1` |
| `approve_ops_store_py` / `approve_ops_store_rs` | `tdq_state.py` (`T2.1`), `state_cmd.rs` (`T2.2`) | `T2.3`, `T3.1`, `T4.1` |
| `check_plan_preapproved_git`, `check_plan_preapproved_mcp` | `pre_tool_use.rs` (`T2.3`) | `T3.1`, `T4.1`, `T5.1` |
| `sweep_force_clean_py` / `sweep_force_clean_rs` | `tdq_team.py`/`tdq_worktree_registry.py` (`T2.4`), `team_cmd.rs`/`worktree_registry.rs` (`T2.5`) | `T3.1`, `T4.1`, `T5.1` |

## P1 — Hợp đồng Parser Mục Quyền, Git Target & Tài liệu
- [x] **T1.1** (e12m) Parser & Validator mục `## Quyền lệnh bảo vệ` (`parse_protected_ops_section`, `verify_plan`) trong Python — Test: `py -3 -B -X utf8 -m pytest -q tests/test_plan_preapprove.py`
  - Req: `§2 #1, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` AST symbol span extractor và EARS checks hiện hữu trong `verify_plan`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `scripts/tdq_plan_scaffold.py`, `tests/test_plan_preapprove.py`
  - Sinh ra: `tests/test_plan_preapprove.py`
  - Cần: Không
  - Giao tiếp: Consumes: `plan_lines` | Produces: `parse_protected_ops_py(text)`, `validate_protected_op_key_py(key)`
  - CONTRACT-DELTA: Thêm `parse_protected_ops_py` (`parse_protected_ops_section`) trong `tdq_plan_scaffold.py` trả `(ops, ops_section_sha256, errors)` và kiểm tập khóa đóng ở `verify_plan`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` tại `verify_plan` · `Write` trên `tests/test_plan_preapprove.py`
  - Trước → Sau: `verify_plan` chưa đọc mục quyền bảo vệ → Parse chuẩn mục `## Quyền lệnh bảo vệ`/`## Protected Operations`, tính `ops_section_sha256` và từ chối wildcard `*` / Tier-1 (`exit 1`)
  - Tiêu chí chấp nhận (EARS): KHI `verify_plan` gặp khóa lạ hoặc `git:*`/`mcp:*` hoặc thiếu lý do, HỆ THỐNG PHẢI trả `rc=1` kèm thông báo lỗi rõ ràng và giữ `TDQ_LOG=0` sạch `stderr`
  - Logic cốt lõi: Đọc heading quyền không phân biệt hoa/thường; lọc HTML comment & khoảng trắng; chuẩn hóa dòng `"key"` + `"reason"` nối `\n` UTF-8 tính SHA-256; đồng bộ `plugins/` ↔ `scripts/`
  - Ca góc hiểm & Assert: Plan không có mục quyền vẫn `rc=0` với `ops == []` · `assert errs == [] and len(sha) == 64`

- [x] **T1.2** (e12m) Parity Parser & Validator mục `## Quyền lệnh bảo vệ` trong Rust `plan_cmd.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q plan_cmd`
  - Req: `§2 #1, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` `check_parallel_deltas` và `check_wave`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `plan_lines` | Produces: `parse_protected_ops_rs(text)`, `is_valid_protected_op_key_rs(key)` (`pub(crate)`)
  - CONTRACT-DELTA: Xuất `pub(crate) fn parse_protected_ops_section` (`parse_protected_ops_rs`) trong `plan_cmd.rs` cho Rust CLI và hook dùng chung SHA-256
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` tại `verify_plan`
  - Trước → Sau: `plan_cmd.rs::verify_plan` chưa kiểm mục quyền → Parity 100% tập khóa đóng & `ops_section_sha256` với Python `tdq_plan_scaffold.py`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq plan --verify-plan` trên cùng Plan CRLF hay LF, HỆ THỐNG PHẢI xuất `ops_section_sha256` trùng từng byte với Python và chặn wildcard `*`
  - Logic cốt lõi: Dùng cùng regex khóa đóng và chuẩn hóa UTF-8 `\n`; tích hợp kiểm mục quyền vào `verify_plan` kèm unit tests Rust trong `plan_cmd.rs`
  - Ca góc hiểm & Assert: Khoảng trắng thừa hoặc `<!-- comment -->` xen giữa dòng không làm lệch hash giữa Windows CRLF và LF · `assert sha_crlf == sha_lf`

- [x] **T1.3** (e15m) Mở rộng `GitPolicyEvent` target path trong `command_parser.rs` & đọc `plan_descriptor` trong `storage.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q command_parser`
  - Req: `§2 #3, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` chữ ký `collect_git_policy_violations` và `inspect_git_policy` hiện hữu
  - Chạm: `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `raw_cmd`, `state.json` | Produces: `GitPolicyEvent`, `collect_git_policy_events(raw_cmd)`, `TdqState.plan_descriptor`
  - CONTRACT-DELTA: Thêm `pub struct GitPolicyEvent { violation, target_dir, loop_glob }` tại `command_parser.rs` và `plan_descriptor` / `quick_descriptor` tại `storage.rs::TdqState`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/command_parser.rs` tại `collect_git_policy_violations` · `Edit` trên `hooks/rust/tdq-dispatch/src/storage.rs` tại `TdqState`
  - Trước → Sau: Chỉ trả enum `GitPolicyViolation` thiếu đường dẫn `-C`/glob `for` và `TdqState` bỏ qua `plan_descriptor` → Trích đủ `(violation, target_dir, loop_glob)` + đọc `plan_descriptor`/`quick_descriptor`
  - Tiêu chí chấp nhận (EARS): KHI phân tích chuỗi `for d in .tdq-worktrees/req/*; do ... git -C "$d" clean -fdx; done && tdq team sweep --clean`, HỆ THỐNG PHẢI trích đúng `CleanForceNeedsApproval` cùng `loop_glob=".tdq-worktrees/req/*"`
  - Logic cốt lõi: Bóc `-C <path>` / `--work-tree=<path>` cho từng lệnh `git`; gắn biến vòng lặp `for var in <glob>` tới lệnh `git -C "$var"` bên trong thân vòng lặp; giữ fail-closed khi `loop_glob` chứa `$(...)` hoặc `..`
  - Ca góc hiểm & Assert: Chuỗi ghép hai nhánh (`git -C wt1 clean -fd && git reset --hard`) tách đúng 2 event riêng biệt · `assert len(events) == 2`

- [x] **T1.4** (e12m) Cập nhật hướng dẫn mục quyền Plan, E2E không ngắt & Swarm (`0 B` vào `AGENTS.md`) — Test: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Req: `§2 #5, §3b` · Ngoài phạm vi: `GIỮ NGUYÊN` `AGENTS.md <= 2,500 B` (`+0 B`)
  - Chạm: `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/build-quality.md`, `skills/tdq-deep/references/swarm-orchestration.md`
  - Cần: Không
  - Giao tiếp: Consumes: `ops_grammar_spec` | Produces: `plan_preapprove_guidance`
  - CONTRACT-DELTA: Thêm mẫu `## Quyền lệnh bảo vệ` (`<!-- i18n-allow -->`) vào `plan-template.md` và hướng dẫn `--force-clean` / `--exclude-op` vào skills
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md` tại `# The plan shape`
  - Dùng: `swarm` (`native_swarm`)
  - Để: Ghi rõ quy trình xin quyền `git:worktree-clean`/`mcp:...` trước khi tung worker branch để không bị ngắt lúc dọn worktree
  - Ra: Hướng dẫn trong `swarm-orchestration.md` & `build-quality.md` đồng bộ plugin ↔ `skills/`
  - Kiểm: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Không dùng cho: Không ghi thêm vào `AGENTS.md` hoặc nạp `swarm_monitor`/`swarm_narrator`
  - Dùng: `swarm_pane`
  - Để: Bảo đảm `plan.json` Overview phản ánh đúng thread xử lý quyền Plan & E2E
  - Ra: Luồng cập nhật Overview sạch trong `swarm-orchestration.md`
  - Kiểm: `py -3 -B -X utf8 scripts/i18n_check.py plugins/tdq-workflow-agy/skills/tdq-deep/ plugins/tdq-workflow-agy/skills/tdq-plan/`
  - Không dùng cho: Không ghi `plan.json` bằng cách vượt hook `[TDQ:APPROVE]`
  - Trước → Sau: Tài liệu chưa có mẫu xin duyệt thao tác bảo vệ ở bước Plan → Đầy đủ mẫu khai báo khóa đóng, cờ `--exclude-op`/`--no-preapprove` và `sweep --clean --force-clean`
  - Tiêu chí chấp nhận (EARS): KHI chạy `i18n_check.py`, `doc_lint.py` và kiểm kích thước `AGENTS.md`, HỆ THỐNG PHẢI trả `0` lỗi và đồng bộ 100% giữa `plugins/` với `skills/`
  - Ca góc hiểm & Assert: Giữ nguyên các thẻ `<!-- i18n-allow -->` quanh heading tiếng Việt · `assert len(agents_bytes) <= 2500`

**Xong P1 khi**: `tests/test_plan_preapprove.py`, `cargo test plan_cmd command_parser`, và `i18n_check.py` đều PASS `100%`.

## P2 — Grant duyệt Plan, Cổng 7 Lớp PreToolUse & Sweep Force-Clean
- [x] **T2.1** (e14m) Ghi & lọc `pre_approved_ops` + `ops_section_sha256` trong Python `tdq_state.py` — Test: `py -3 -B -X utf8 -m pytest -q tests/test_rust_parity_state.py`
  - Req: `§2 #2, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` `schema_version = 6` và trạng thái `phase` cũ
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `scripts/tdq_state.py`
  - Cần: T1.1
  - Giao tiếp: Consumes: `parse_protected_ops_py(text)` | Produces: `approve_ops_store_py`, `ops_section_sha256_py`
  - CONTRACT-DELTA: Mở rộng `tdq_state.py` (`_parse_approve_args`/`_cli_approve`) hỗ trợ `--exclude-op <csv>` & `--no-preapprove`, ghi vào `state_py_descriptor`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_state.py` tại `_parse_approve_args` và `_cli_approve`
  - Trước → Sau: `approve plan` chỉ lưu `sha256` toàn tệp Plan → Lưu thêm `pre_approved_ops`, `pre_approved_ops_excluded`, `ops_section_sha256`, `pre_approved_scope="implement|qc"`
  - Tiêu chí chấp nhận (EARS): KHI chạy `approve plan --exclude-op git:push`, HỆ THỐNG PHẢI loại `git:push` khỏi `pre_approved_ops`, giữ nguyên các quyền còn lại và đặt `ops_section_sha256` đúng bản Plan
  - Logic cốt lõi: Đọc `plan_file` (hoặc mini-plan ở `quick`) gọi `parse_protected_ops_section`; từ chối `approve` nếu `parse` báo lỗi khóa cấm; hỗ trợ `--no-preapprove`; đồng bộ `plugins/` ↔ `scripts/`
  - Ca góc hiểm & Assert: Truyền `--no-preapprove` lưu `pre_approved_ops == []` nhưng vẫn giữ `ops_section_sha256` kiểm soát · `assert desc["pre_approved_ops"] == []`

- [x] **T2.2** (e14m) Parity `--exclude-op`, `--no-preapprove` & `ops_section_sha256` trong Rust `state_cmd.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q state_cmd`
  - Req: `§2 #2, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` `cmd_pause_resume` và `default_state_value` cấp 1
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`
  - Cần: T1.2
  - Giao tiếp: Consumes: `parse_protected_ops_rs(text)` | Produces: `approve_ops_store_rs`, `ops_section_sha256_rs`
  - CONTRACT-DELTA: Mở rộng `state_cmd.rs` (`parse_approve_args`/`record_approval_fields`) chấp nhận `--exclude-op <csv>` & `--no-preapprove`, xuất `state_rs_descriptor` khớp 100% Python
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` tại `parse_approve_args` và `record_approval_fields`
  - Trước → Sau: `state_cmd.rs` từ chối cờ mới và thiếu trường grant trong `plan_descriptor` → Parity 100% với `tdq_state.py` cả lúc duyệt mới lẫn re-approve
  - Tiêu chí chấp nhận (EARS): KHI chạy cùng chuỗi `tdq state approve plan --exclude-op ...` trên Python và Rust, HỆ THỐNG PHẢI tạo cấu trúc `plan_descriptor` đồng nhất từng khóa và kiểu
  - Logic cốt lõi: Mở rộng `ApproveArgs` & `parse_approve_args`, gọi `plan_cmd::parse_protected_ops_section`, fail-syntax nếu Plan chứa khóa cấm; bổ sung test Rust trong `state_cmd.rs`
  - Ca góc hiểm & Assert: `--exclude-op` rỗng hoặc chứa khoảng trắng bị chuẩn hóa/từ chối nhất quán hai bên · `assert desc_py == desc_rs`

- [x] **T2.3** (e20m) Cổng kiểm 7 lớp fail-closed `[TDQ:GIT]` & `[TDQ:MCP-POLICY]` trong `pre_tool_use.rs` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q pre_tool_use`
  - Req: `§2 #3, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` chặn tuyệt đối Tier-1 (`force_push`, `co_author`, `delete_branch`, `curl|sh`), chặn subagent Tier-2 Git, và `proj_policy.is_denied`
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`
  - Cần: T1.2, T1.3
  - Giao tiếp: Consumes: `parse_protected_ops_rs`, `collect_git_policy_events`, `TdqState` | Produces: `resolve_active_plan_grants`, `check_plan_preapproved_git`, `check_plan_preapproved_mcp`
  - CONTRACT-DELTA: Áp dụng grant 7 lớp fail-closed tại `check_shell_tier2_git` & `handle_mcp_guard_v2` cho cả `guided` lẫn `strict`, ghi `plan_preapprove_used`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `check_shell_tier2_git` và `handle_mcp_guard_v2`
  - Trước → Sau: Luôn trả `force_ask`/`ask`/`deny` kể cả lệnh dọn worktree hay MCP đã duyệt trong Plan → Kiểm đủ 7 lớp (`approved`, `phase=implement|qc`, `request`, `cli-verified`, SHA mục quyền trên đĩa, `role_opt`, mọi đoạn shell/canonical scope) trước khi trả `allow`
  - Tiêu chí chấp nhận (EARS): KHI Plan hợp lệ ở `implement`/`qc`, lệnh `for d in .tdq-worktrees/<req>/*; do ... git -C "$d" clean -fdx; done && tdq team sweep --clean` trả `allow`; KHI sửa mục quyền Plan dù 1 byte hoặc sang `report`/`idle` hoặc trỏ `-C ..`/NTFS junction -> trả `force_ask`/`deny`
  - Logic cốt lõi: Viết helper nhỏ `<= 50` LOC tách biệt resolver grant, kiểm canonical/junction `.tdq-worktrees/<req>` + `_pool/`, và khớp MCP `mcp:<server>`/`mcp:<server>::<tool>` sau `proj_policy.is_denied`
  - Ca góc hiểm & Assert: Chuỗi hỗn hợp 1 worktree hợp lệ + 1 `git -C . reset --hard` khi chỉ duyệt `git:worktree-clean` phải bị chặn cả câu · `assert decision != "allow"`

- [x] **T2.4** (e15m) Chuẩn hóa `tdq team sweep --clean --force-clean` & secret denylist trong Python — Test: `py -3 -B -X utf8 -m pytest -q tests/test_team_pool_cache.py`
  - Req: `§2 #4, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` `7` trường `TRUONG` trong `tdq_worktree_registry.py` (`SCHEMA_VERSION = 1`)
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_team.py`, `plugins/tdq-workflow-agy/scripts/tdq_worktree_registry.py`, `scripts/tdq_worktree_registry.py`
  - Cần: Không
  - Giao tiếp: Consumes: `tdq_worktree_registry.TRUONG` | Produces: `sweep_force_clean_py`, `secret_denylist_py`
  - CONTRACT-DELTA: Thêm `--force-clean` (`--don-manh`) ở `tdq_team.py` xóa ignored không nhạy cảm qua git nội bộ, cập nhật `LY_DO_CHAN["bo-qua"]`
  - Neo & Công cụ: `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_team.py` tại `lenh_soat` và `build_parser` · `Edit` trên `plugins/tdq-workflow-agy/scripts/tdq_worktree_registry.py` tại `LY_DO_CHAN`
  - Trước → Sau: `sweep --clean` bị kẹt bởi ignored build cache và gợi ý `git clean -fdx` thủ công → `--force-clean` xóa an toàn trong scope khi không có file bí mật & ưu tiên gợi ý `tdq team sweep --clean --force-clean`
  - Tiêu chí chấp nhận (EARS): KHI chạy `sweep --clean --force-clean` trên worktree đã merge có `.venv/` hoặc `target/`, HỆ THỐNG PHẢI dọn sạch; KHI có `.env`, `*.pem`, `*.key`, `*secret*`, `*credential*`, `id_rsa*` -> PHẢI từ chối `exit 1` và bảo toàn tệp
  - Logic cốt lõi: Giữ mặc định `sweep --clean` thận trọng; tách helper kiểm denylist & giới hạn scope `<worktree_root>/<active_request>` hoặc `_pool/`; đồng bộ `plugins/` ↔ `scripts/`
  - Ca góc hiểm & Assert: Worktree bị khóa (`khoa`) hoặc nhánh chưa merge (`chua-merge`) không bao giờ bị `--force-clean` xóa · `assert rc == 1 and os.path.exists(env_file)`

- [x] **T2.5** (e15m) Parity `cmd_sweep --clean --force-clean` & `BLOCKING_RULES` trong Rust — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q team_cmd`
  - Req: `§2 #4, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` cấu trúc `WorktreeRow` `7` trường và hành vi mặc định khi không truyền `--force-clean`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `blocking_dir_reason` | Produces: `sweep_force_clean_rs`, `secret_denylist_rs`
  - CONTRACT-DELTA: Thêm `--force-clean` (`--don-manh`) trong `team_cmd.rs` & `worktree_registry.rs` khớp `secret_denylist_rs` và `blocking_rule`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` tại `cmd_sweep` và `validate_allowed_flags` · `Edit` trên `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs` tại `blocking_rule`
  - Trước → Sau: Rust `cmd_sweep` từ chối `--force-clean` và gợi ý lệnh `git clean -fdx` thô → Parity 100% Python trong kiểm scope, check merge/lock, secret denylist và dọn nội bộ
  - Tiêu chí chấp nhận (EARS): KHI gọi `tdq-dispatch.exe tdq team sweep --clean --force-clean`, HỆ THỐNG PHẢI cho kết quả dọn/chặn trùng khớp Python `tdq_team.py`
  - Logic cốt lõi: Chia helper kiểm secret `<= 50` LOC (giữ hàm `sweep_untracked_worktrees` gọn `<= 50` LOC), tái sử dụng `run_git_raw` nội bộ khi an toàn; thêm test Rust trong `team_cmd.rs`
  - Ca góc hiểm & Assert: `git status` lỗi trong thư mục worktree -> fail-closed giữ nguyên thư mục · `assert cmd_sweep == 1`

**Xong P2 khi**: Toàn bộ logic State Grant, PreToolUse 7-Lớp và `sweep --force-clean` trên Python và Rust vượt unit tests riêng lẻ (`<= 50` LOC/hàm).

## P3 — Biên dịch Nhị phân Rust Release
- [x] **T3.1** (e12m) Biên dịch `tdq-dispatch.exe` Release, Đồng bộ Hai Bản & Chạy `cargo test` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q`
  - Req: `§2 #6` · Ngoài phạm vi: `GIỮ NGUYÊN` nhị phân Linux/macOS (ghi rõ giới hạn build Windows-local ở báo cáo)
  - Chạm: `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Cần: T1.2, T1.3, T2.2, T2.3, T2.5
  - Giao tiếp: Consumes: `Hooks Rust crates` | Produces: `tdq-dispatch.exe` (`root & plugin SHA-256 matched`)
  - CONTRACT-DELTA: Cập nhật cả `bin/tdq-dispatch.exe` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` từ bản build release `--locked` mới nhất
  - Neo & Công cụ: `Write` trên `bin/tdq-dispatch.exe` và `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Trước → Sau: Nhị phân Windows cũ thiếu pre-approval Plan & `--force-clean` → Hai bản `.exe` mới khớp SHA-256 100% và `0` compiler warning
  - Tiêu chí chấp nhận (EARS): KHI chạy `cargo build --release --locked` và `cargo test --locked -q`, HỆ THỐNG PHẢI thoát `0` với `0` failed và `0` warnings
  - Logic cốt lõi: Chạy `cargo build --release --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`; sao chép sang hai đích; kiểm SHA-256 trùng nhau
  - Ca góc hiểm & Assert: Kiểm không còn tiến trình giữ khóa file `.exe` trước khi chép · `assert sha_root == sha_plugin`

**Xong P3 khi**: `cargo test --locked -q` PASS 100% và `bin/tdq-dispatch.exe` == `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`.

## P4 — Bộ Test Parity, Live Probes, Log & Sync 0-Drift
- [x] **T4.1** (e18m) Kiểm định Parity Python ↔ Rust, Live PreToolUse Exploit Probes, `TDQ_LOG=0` & 0-Drift — Test: `py -3 -B -X utf8 -m pytest -q tests/test_plan_preapprove.py tests/test_rust_parity_plan_preapprove.py tests/test_rust_parity_state.py tests/test_rust_parity_team.py tests/test_team_pool_cache.py tests/test_agy_v2_budget.py`
  - Req: `§2 #7, §4` · Ngoài phạm vi: `GIỮ NGUYÊN` không bỏ qua test thật, không dùng `assert True`
  - Chạm: `tests/test_rust_parity_plan_preapprove.py`, `tests/test_team_pool_cache.py`, `tests/test_rust_parity_state.py`, `tests/test_rust_parity_team.py`, `tests/test_agy_v2_budget.py`
  - Sinh ra: `tests/test_rust_parity_plan_preapprove.py`
  - Cần: T1.4, T2.1, T2.4, T3.1
  - Giao tiếp: Consumes: `tdq-dispatch.exe`, `tdq_state.py`, `tdq_team.py`, `tdq_plan_scaffold.py` | Produces: `ultra_parity_security_suite`
  - CONTRACT-DELTA: Bổ sung suite test hành vi live `tdq-dispatch.exe --event PreToolUse` (`guided` + `strict`), tamper SHA, junction escape, Tier-1 deny, `--force-clean` secret guard và `TDQ_LOG=0`
  - Neo & Công cụ: `Write` trên `tests/test_rust_parity_plan_preapprove.py` · `Edit` trên `tests/test_rust_parity_state.py` tại `test_next_brief_idle_with_active_request_parity`, `tests/test_team_pool_cache.py` tại `test_parser_reuse_flag_on_open_merge_clean`, `tests/test_rust_parity_team.py` tại `test_team_help_aliases_and_usage_errors_parity`, `tests/test_agy_v2_budget.py` tại `test_always_on_prompt_budget_under_5000_bytes`
  - Trước → Sau: Chưa có test live hook & parity pre-approval Plan → Bộ kiểm định phủ đủ `Q1–Q7`, `sync_plugin_scripts --check` `0 drift`, `0 .pyc`, `TDQ_LOG=0` im lặng `stderr`
  - Tiêu chí chấp nhận (EARS): KHI chạy suite parity và probe trực tiếp `bin/tdq-dispatch.exe`, HỆ THỐNG PHẢI PASS `100%`, không sót file `.pyc` trong `plugins/tdq-workflow-agy/`
  - Logic cốt lõi: Chạy `sync_plugin_scripts.py`, kiểm mọi kịch bản bypass (sửa Plan `1` byte, `../`, junction `/J`, lệnh ghép trộn, subagent, `proj_policy.is_denied`), kiểm `TDQ_LOG=0` và encoding UTF-8
  - Ca góc hiểm & Assert: Kiểm trường hợp `strict` opt-in mở được mục có trong Plan nhưng vẫn chặn/hỏi mục ngoài Plan · `assert proc.returncode == 0`

**Xong P4 khi**: Toàn bộ suite unit, parity, live exploit probes, `sync_plugin_scripts --check` (`0 drift`), `token_budget --kiem` (`0 findings`) và `0 .pyc` đều PASS.

## P5 — Cập nhật Master Architecture Registry
- [x] **T5.1** (e10m) Đồng bộ Master Architecture Registry & Xác thực Portal `current` — Test: `.\bin\tdq-dispatch.exe tdq archify status --json`
  - Req: `§2 #8, Q8` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ node không liên quan ngoài `hooks`, `plan`, `state`, `team`
  - Chạm: `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/flow_hooks_gates.json`, `docs/tdq/models/registry/nodes/life_plan_scaffold_detail.json`, `docs/tdq/models/registry/nodes/life_state_machine.json`, `docs/tdq/models/registry/nodes/rust_cli_team_ledger.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`
  - Cần: T4.1
  - Giao tiếp: Consumes: `ultra_parity_security_suite` | Produces: `master_registry_current`
  - CONTRACT-DELTA: Cập nhật mô tả & AST spans các node kiến trúc mới vào Master Registry và chạy `tdq archify sync-master`
  - Neo & Công cụ: `Edit` trên `docs/tdq/models/registry/index.json` tại `flow_hooks_gates`
  - Trước → Sau: Registry cũ chưa ghi nhận cơ chế Plan Pre-Approval & `sweep --force-clean` → Portal & manifest phản ánh đúng thực tế và đạt `current` (`0 coverage_gaps`)
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify status --json` sau chỉnh sửa cuối cùng, HỆ THỐNG PHẢI trả `"status": "current"`, `"gaps": 0`, `"spine_errors": 0`
  - Logic cốt lõi: Cập nhật summary/sources trên 4 node ảnh hưởng, chạy `tdq archify sync-master`, kiểm tra `status --json`
  - Ca góc hiểm & Assert: Không để test/node mới phát sinh `coverage_gaps` · `assert status["status"] == "current" and status["gaps"] == 0`

**Xong P5 khi**: `tdq archify status --json` trả `current`, sẵn sàng sang pha QC `ultra` (`@qc-tester`, `@redteam-reviewer`, `tron-bo`, `smoke-e2e --changed`).

- [x] **QC1.1** (e5m) Khôi phục đếm `5` test ở `tests/test_agy_v2_budget.py`, chuyển test đồng bộ `5` cặp skill sang `tests/test_plan_preapprove.py` và dọn sạch `.pyc`/`__pycache__` dưới `plugins/tdq-workflow-agy/` — Test: `$env:PYTHONDONTWRITEBYTECODE="1"; py -3 -B -X utf8 -m pytest -q tests/test_agy_v2_budget.py tests/test_plan_preapprove.py tests/test_tdq_test_process.py tests/test_plugin_scripts_parity.py`
  - Req: `Q6, Q7, QC-F1` · Ngoài phạm vi: `GIỮ NGUYÊN` `tests/test_tdq_test_process.py:215` và mã production
  - Chạm: `tests/test_agy_v2_budget.py`, `tests/test_plan_preapprove.py`
  - Neo & Công cụ: `Edit` on `tests/test_agy_v2_budget.py` at `test_five_progressive_skills_and_four_clean_agents_with_readonly_reviewer()` · `Edit` on `tests/test_plan_preapprove.py` at `test_preapprove_skill_docs_synced_and_template_has_protected_ops()`
  - Trước → Sau: `test_agy_v2_budget.py` có `6` test làm `test_nested_agy_v2_cleanup` FAIL và `plugins/tdq-workflow-agy/scripts/__pycache__/` còn `8 .pyc` → Khôi phục `5 passed` ở `test_agy_v2_budget.py`, giữ full parity check ở `test_plan_preapprove.py`, và `0 .pyc`
  - Logic cốt lõi: Gộp 2 assert pre-approval vào `test_five_progressive_skills_and_four_clean_agents_with_readonly_reviewer`, chuyển `test_preapprove_skill_docs_synced_and_template_has_protected_ops` sang `tests/test_plan_preapprove.py`, xóa `__pycache__` dưới plugin
  - Ca góc hiểm & Assert: Kiểm `Get-ChildItem -Recurse plugins/tdq-workflow-agy -Filter *.pyc` bằng `0` trước và sau chạy pytest · `assert "5 passed" in result["stdout"]`

- [x] **QC1.2** (e20m) Vá trọn bộ `4 HIGH` + `3 MEDIUM` + `1 LOW` từ Red-Team Round-1 (`#204`): subshell `(...)`, shell bypass containment (`GIT_WORK_TREE`/`-c`/`cd`/`mklink`/loop-var/target phải tồn tại), `git status -c core.quotepath=false -z` bảo toàn bí mật tiếng Việt, đồng bộ 100% parser Plan Python ↔ Rust (`BOM`/inline comment/word-boundary/backtick), `sweep` scope/unmerged/status parity và khóa path `approve` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q` & `py -3 -B -X utf8 -m pytest -q tests/test_plan_preapprove.py tests/test_rust_parity_plan_preapprove.py tests/test_rust_parity_state.py tests/test_rust_parity_team.py tests/test_team_pool_cache.py`
  - Req: `Q1–Q8, QC-F1` · Ngoài phạm vi: `GIỮ NGUYÊN` tập khóa đóng, `schema_version=6` và hợp đồng Spec `§2`
  - Chạm: `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `plugins/tdq-workflow-agy/scripts/tdq_state.py`, `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_plan_scaffold.py`, `scripts/tdq_state.py`, `scripts/tdq_team.py`, `tests/test_rust_parity_plan_preapprove.py`, `tests/test_rust_parity_team.py`, `tests/test_rust_parity_state.py`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/command_parser.rs` tại `extract_shell_subcommands()`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `check_plan_preapproved_git()`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` tại `parse_protected_ops_section()`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` tại `secret_blocked_files()`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` tại `resolve_plan_text_for_approve()`
  - Trước → Sau: Subshell `(...)`, env/flag git override, `cd`/`mklink`/loop-var mutation, thư mục bí mật tiếng Việt octal-escaped và lệch parser BOM/inline comment bị lọt hoặc drift → Cả Python lẫn Rust fail-closed đồng nhất 100% (`0 HIGH`, `0 MEDIUM`) và giữ hàm mới `<= 50` LOC
  - Logic cốt lõi: Giải nén `(...)` trong `extract_shell_subcommands`; thêm `has_preapprove_shell_bypass` + yêu cầu target `is_worktree_target_allowed`/`is_repo_target_allowed` tồn tại trên đĩa; dùng `status --porcelain=v1 -z -c core.quotepath=false`; đồng bộ BOM/comment/backtick/Tier-1 regex giữa `tdq_plan_scaffold.py` và `plan_cmd.rs`; chặn out-of-workspace `plan_file` khi `approve`, kiểm merge untracked non-pool worktree và chuẩn hóa `_trong_pham_vi_soat`
  - Ca góc hiểm & Assert: Tái lập toàn bộ PoC `#1–#8` từ `@redteam-reviewer` trong suite tự động (bao gồm `(git push --force)`, `GIT_WORK_TREE=...`, `cd outside && git clean -fdx`, `d=.; git -C "$d"`, `thư-mục/.env`, 10 case parser BOM/comment/tier1, sibling `.tdq-worktrees-other/*`, untracked unmerged, `../ext_plan.md`) · `assert dec["decision"] in ("force_ask", "deny")` và `assert (wt / "thư-mục" / ".env").is_file()`

- [x] **QC2.1** (e12m) Vá `3 HIGH` từ Red-Team Round-2 (`#209`): truyền `eff` trong `scan_preapprove_bypass_depth`, siết bypass PowerShell/`.NET`/glued `env -C`/loop-var `d+=`/`printf -v`, và bỏ qua global git flags trong `has_protected_branch_delete` & `has_hard_force_push` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q` & `$env:PYTHONDONTWRITEBYTECODE="1"; py -3 -B -X utf8 -m pytest -q tests/test_rust_parity_plan_preapprove.py`
  - Req: `Q3, Q7, Q8, QC-F1` · Ngoài phạm vi: `GIỮ NGUYÊN` tập khóa đóng, `schema_version=6` và cấu trúc `plan-template.md`
  - Chạm: `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `tests/test_rust_parity_plan_preapprove.py`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/command_parser.rs` tại `scan_preapprove_bypass_depth()`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` tại `has_protected_branch_delete()`, `tests/test_rust_parity_plan_preapprove.py` tại cuối file
  - Trước → Sau: Tiền tố `do`/`then`/`else`/`{`/`!`, biến PowerShell spaced `$env:GIT_WORK_TREE = ...`/`Push-Location`/`env -C<dir>`/`d+=`/`printf -v`, và cờ toàn cục `git -C . push origin --delete main` / `branch -D main` lọt kiểm soát → Toàn bộ vector `#209` #1–#3 fail-closed (`deny`/`force_ask`), giữ lệnh hợp lệ `allow` và mọi hàm Rust mới/sửa `<= 50` LOC
  - Logic cốt lõi: Truyền `eff` vào `segment_has_preapprove_bypass`; mở rộng `contains_disallowed_git_env_or_ps`, `strip_preapprove_control_prefix`, `env_args_have_bypass`, `is_loop_var_mutation_tok`; tái sử dụng `parse_git_subcommand` trong `has_protected_branch_delete` & `has_hard_force_push`
  - Ca góc hiểm & Assert: `git -C . push origin :main` & `git --no-pager branch -D main` bị `deny` kể cả khi granted `git:push`; `for d in .tdq-worktrees/<req>/*; do [ -d "$d" ] && git -C "$d" clean -fdx; done` vẫn `allow` · `assert dec["decision"] == "deny"`

- [x] **QC3.1** (e10m) Vá `1 HIGH` (`&{git ...}`/`.{git ...}`/`{git ...;}` PS scriptblock/brace group) + `1 LOW` (chặn giả `env FOO=bar git -C`) từ Red-Team Round-3 (`#212`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -q` & `$env:PYTHONDONTWRITEBYTECODE="1"; py -3 -B -X utf8 -m pytest -q tests/test_plan_preapprove.py tests/test_rust_parity_plan_preapprove.py tests/test_ma_hoa_subprocess.py`
  - Req: `Q3, Q7, Q8, QC-F1` · Ngoài phạm vi: `GIỮ NGUYÊN` tập khóa đóng, `schema_version=6` và cấu trúc `plan-template.md`
  - Chạm: `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `tests/test_rust_parity_plan_preapprove.py`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/src/command_parser.rs` tại `skip_command_wrappers()`, `extract_bare_subshells()`, `env_args_have_bypass()` · `Edit` trên `pre_tool_use.rs` & `tests/test_rust_parity_plan_preapprove.py` tại cuối file
  - Trước → Sau: Khối `{...}` / `&{git ...}` / `.{git ...}` không tách thân trong parser và `env_args_have_bypass` quét tràn sang `-C` của `git` → Trích xuất đầy đủ `extract_brace_groups` (`<= 45` LOC/hàm) qua mọi tầng sự kiện/vi phạm/subshell & giới hạn `env_args_have_bypass` dừng ở `env_flag_token_step == 0`
  - Logic cốt lõi: Gộp `scan_balanced_body` & `unwrap_nested_delims` cho `extract_bare_subshells` + `extract_brace_groups` -> `extract_grouped_subshells` tại cả 5 điểm gọi; bổ sung `--`, `command -p/-v/-V/--` và `.` trong `skip_command_wrappers` kèm giữ chặn `.` dot-source trong `segment_has_preapprove_bypass`
  - Ca góc hiểm & Assert: `&{git push --force origin main}` & `.{git push --force origin main}` trả `deny`; `env FOO=bar git -C .tdq-worktrees/<req>/wt-1 clean -fdx` trả `allow`; `echo foo{a,b}` & `${d}` không bị tách nhầm · `assert dec["decision"] == "deny"`

## Cụm song song
- **Wave 1 (`6` luồng song song tối đa, `0` trùng file `Chạm:`):** `T1.1` (Python Plan Parser), `T1.2` (Rust Plan Parser), `T1.3` (Rust `command_parser` + `storage`), `T1.4` (Skills Docs doc-only), `T2.4` (Python `sweep --force-clean`), `T2.5` (Rust `sweep --force-clean`).
- **Ready-Queue Backfill (`<= 6` luồng):** Khi `T1.1` xong mở ngay `T2.1`; `T1.2` xong mở ngay `T2.2`; `T1.2 + T1.3` xong mở ngay `T2.3` → hợp nhất vào `T3.1` (`integrator`) → `T4.1` → `T5.1`. Toàn bộ writer đồng thời chạy với `Workspace: branch` (không dùng `share`).

## Luật file nóng (một file, nhiều task chạm)
- Phân chia đồ thị `Chạm:` đảm bảo mỗi tệp mã nguồn và tài liệu chỉ thuộc quyền ghi của **tối đa `1` task** trong cùng một sóng (`T1.1..T5.1` rời rạc từng tệp), loại bỏ xung đột khi gộp nhánh.

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn sạch thư mục worktree cô lập thuộc yêu cầu hiện tại (`.tdq-worktrees/<active_request>/` và `_pool/`) trước pha QC bằng `git clean -f` hoặc `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa nhánh worktree thuộc yêu cầu hiện tại về trạng thái sạch qua `git reset --hard` khi xử lý xung đột hoặc tái sử dụng khe làm việc

## Definition of Done
- [x] Q1 Parser & Validator mục `## Quyền lệnh bảo vệ` (`tdq_plan_scaffold.py` ↔ `plan_cmd.rs`) — Tập khóa đóng hợp lệ đạt `exit 0`; từ chối `exit 1` mọi wildcard `*`, Tier-1, khóa lạ trên cả Python & Rust (`0` sai lệch `ops_section_sha256`)
- [x] Q2 Lưu & lọc grant tại `tdq_state.py approve` ↔ `state_cmd.rs` — `approve plan/quick` ghi đúng `pre_approved_ops`, `ops_section_sha256`, hỗ trợ `--exclude-op` & `--no-preapprove`, giữ `schema_version=6` (`100%` parity)
- [x] Q3 Cổng `PreToolUse` `[TDQ:GIT]` (worktree loop, `clean -f`, `reset --hard`, `push`) — Khi Plan đã duyệt đúng `ops_section_sha256` ở `implement`/`qc`: `git -C .tdq-worktrees/<active_request>/* clean -fdx` và vòng lặp `for d in ...` trả `allow` (0 hỏi tay); khi thiếu grant/tamper SHA/sang `report`/`idle`/subagent/Tier-1/đường dẫn ngoài scope -> trả `force_ask` hoặc `deny` (`guided` & `strict`)
- [x] Q4 Cổng `PreToolUse` `[TDQ:MCP-POLICY]` — Khi Plan đã duyệt `mcp:<server>` hoặc `mcp:<server>::<tool>` không bị `mcp-policy.json` từ chối: tool `Destructive` ở `guided` và `Write`/`Destructive` ở `strict` trả `allow`; tool ngoài danh sách/sau khi sửa Plan/`proj_policy.is_denied` trả `ask`/`deny`
- [x] Q5 Chuẩn hóa `tdq team sweep --clean --force-clean` (Python ↔ Rust) — Xóa sạch ignored không nhạy cảm (`.venv/`, `node_modules/`, `target/`) trong scope; từ chối & giữ nguyên tệp bí mật (`.env`, `*.pem`, `*.key`) hoặc nhánh chưa merge; giữ `7` trường `worktrees.json`
- [x] Q6 Tài liệu kỹ năng, Đồng bộ `0 drift`, Ngân sách & `TDQ_LOG=0` — `sync_plugin_scripts.py --check = 0 drift`, `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `i18n_check.py = 0` trên file chạm, `TDQ_LOG=0` `0 B` stderr, hai bản `tdq-dispatch.exe` trùng SHA-256
- [x] Q7 Trọn bộ Kiểm thử Python, Rust & E2E (`muc_qc = ultra`) — `cargo test --locked -q` PASS (`0 failed`); `py -3 -B -X utf8 scripts/tdq_test.py tron-bo` & `smoke-e2e --changed` PASS; `0 .pyc` dưới plugin
- [x] Q8 Audit Độc lập (`ultra`) & Master Architecture Registry — `tdq-qc-tester` + Red-Team reviewer PASS (`0 HIGH`, `0 MEDIUM`); `tdq archify status --json` = `current` (`0 gaps`, `0 spine_errors`)
