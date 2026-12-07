# BRIEF — Duyệt trước Thao tác Bảo vệ trong Khung Plan (`[TDQ:GIT]` & `[TDQ:MCP-POLICY]`)

Ngày: 2026-12-05 · Mã yêu cầu: `2026-12-05-2236-plan-preapprove-protected-ops` · Lane: `full` · Work kind: `build` · Ngôn ngữ: `vi`

## Nguyên văn
> "tôi muốn mở request xử lí cái này là sẽ xin hỏi duyệt trong khung plan và làm e2e luôn đỡ bị hỏi như này trong phase implement để hạn chế implement bị ngắt gãy"

Ảnh chụp kèm theo cho thấy trong `phase=implement` ở bước `Clean and sweep team worktrees`, dù đang chạy chế độ `Turbo`/E2E, hook `PreToolUse` phát hộp thoại `[TDQ:GIT] Confirm protected git operation (git push / reset --hard / clean -f).` chặn lệnh `for d in .tdq-worktrees/2026-12-04-1028-tron2-camera-depth-head/*; do [ -d "$d" ] && git -C "$d" clean -fdx; done && tdq team sweep --clean && git worktree list`, làm ngắt luồng thi hành liên tục.

## Bối cảnh & Rà soát hệ thống

### Kiểm kê kỹ năng (`tdq-deep`, `tdq-spec`, `tdq-plan`, `swarm`)
| Kỹ năng | Nguồn | Phán quyết | Lý do |
|---|---|---|---|
| `swarm` (`native_swarm`) | `builtin` | `DÙNG` | Điều phối worker trên nhánh cô lập ở `implement` / `qc` / `report` sau khi user opt-in ở `A5` |
| `swarm_pane` | `builtin` | `DÙNG` | Đồng bộ Overview `plan.json` theo từng luồng công việc khi chạy Antigravity Swarm |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Quy trình Deep Path `build`, kiểm định `R14`/`R16`/`R18`/`R19`, Archify Drill-Down và chuẩn `muc_qc = ultra` |
| `swarm_monitor`, `swarm_narrator` | `builtin` | `KHÔNG` | Không nạp hoặc tạo narrator thay cho `swarm_pane` |
| Các skill còn lại | `builtin` / `plugin` | `KHÔNG` | Khác lĩnh vực |

### Bản đồ vùng chạm đã neo mã nguồn
| Lớp / Thành phần | Tệp đích & Vị trí chính | Ràng buộc & Master Registry |
|---|---|---|
| Phân loại lệnh Git bảo vệ | `hooks/rust/tdq-dispatch/src/command_parser.rs` (`GitPolicyViolation`, `classify_git_tokens`, `collect_git_policy_violations`) | Mở rộng event mang target path cho `clean -f` / `reset --hard` / `push`; giữ chặn cứng Tier-1 |
| Đọc trạng thái Hook | `hooks/rust/tdq-dispatch/src/storage.rs` (`TdqState`, `InvocationContext`) | Bổ sung ánh xạ `plan_descriptor`, `quick_descriptor`, `plan_file`, `active_request`, `phase` |
| Cổng `PreToolUse` (`[TDQ:GIT]`, `[TDQ:MCP-POLICY]`) | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`check_shell_tier2_git`, `handle_mcp_guard_v2`, `resolve_mcp_v2_decision`) | Node `flow_hooks_gates`; áp dụng cho `guided` và opt-in tường minh ở `strict`; giữ chặn subagent cho Tier-2 Git |
| Quản lý duyệt Plan & State CLI | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` (`parse_approve_args`, `record_approval_fields`, `cmd_approve`), `plugins/tdq-workflow-agy/scripts/tdq_state.py` (`-> scripts/tdq_state.py`) | Giữ nguyên `state schema v6`; lưu grant trong `plan_descriptor.pre_approved_ops` & `ops_section_sha256` |
| Parser & Validator mục quyền Plan | `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` (`verify_plan`), `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` (`-> scripts/tdq_plan_scaffold.py`) | Node `life_plan_scaffold_detail`; kiểm tra tập khóa đóng, cấm wildcard `*` & Tier-1 |
| Dọn worktree an toàn | `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` (`cmd_sweep`), `plugins/tdq-workflow-agy/scripts/tdq_team.py` (`lenh_soat`), `worktree_registry.rs`, `tdq_worktree_registry.py` | Node `rust_cli_team_ledger`; thêm `--force-clean` kèm secret denylist & giữ nguyên `7` trường `TRUONG` |
| Tài liệu kỹ năng & Nhị phân | `plugins/tdq-workflow-agy/skills/` (`plan-template.md`, `tdq-plan/SKILL.md`, `tdq-deep/SKILL.md`, `build-quality.md`, `swarm-orchestration.md` `-> skills/`), `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `docs/tdq/models/registry/**` | `0 B` thêm vào `AGENTS.md`, `0 drift`, `i18n_check.py = 0`, `tdq archify status = current` |

### Phạm vi đã chốt
- **Mặt CHỌN:**
  - Bổ sung mục khai báo tường minh quyền bảo vệ trong khung Plan (`## Quyền lệnh bảo vệ` / `## Protected Operations`) với tập khóa đóng (`git:worktree-clean`, `git:worktree-reset`, `git:repo-clean`, `git:repo-reset`, `git:push`, `mcp:<server>`, `mcp:<server>::<tool>`).
  - Ghi nhận grant khóa cứng theo `active_request + ops_section_sha256` bên trong `plan_descriptor.pre_approved_ops` (giữ nguyên `state schema v6`), hỗ trợ `--exclude-op` / `--no-preapprove` lúc duyệt Plan; chỉ có hiệu lực trong `phase=implement|qc` và tự hết hiệu lực khi chuyển sang `report`/`idle` hoặc khi mục quyền trong Plan bị chỉnh sửa.
  - Nâng cấp `command_parser.rs` & `pre_tool_use.rs` cho cả `[TDQ:GIT]` cục bộ lẫn `[TDQ:MCP-POLICY]` phá hủy chưa tin cậy (áp dụng ở `guided` và chỉ mở các mục khai báo tường minh ở `strict`; giữ nguyên `git push` hỏi riêng trừ khi Plan khai rõ; luôn chặn cứng Tier-1 và chặn subagent thực thi Tier-2 Git).
  - Chuẩn hóa đường dọn worktree an toàn trong `tdq team sweep --clean --force-clean` trên cả Python và Rust (giới hạn trong scope request/`_pool/`, kiểm tra đã merge/untracked trong scope, không bị lock, chặn khi có tệp bí mật `.env`/`*.pem`/`*.key`/`*secret*`/`*credential*`, và cập nhật gợi ý `LY_DO_CHAN`).
  - Cập nhật tài liệu `plan-template.md`, `tdq-plan`, `tdq-deep`, `build-quality.md`, `swarm-orchestration.md` (`0 B` vào `AGENTS.md`), rebuild `tdq-dispatch.exe` trên Windows, chạy trọn bộ QC `ultra` (`tdq-qc-tester` + Red-Team + live probes + full suites) và cập nhật Master Architecture Registry (`tdq archify sync-master`).
- **Mặt LOẠI:**
  - Tuyệt đối không nới lỏng hoặc cho phép duyệt trước nhóm cấm tuyệt đối tầng một như đẩy ép ghi đè lịch sử, xóa nhánh chính, chèn chữ ký tự động của công cụ AI, thực thi kịch bản tải trực tiếp từ mạng hoặc lệnh bị từ chối rõ ràng trong chính sách dự án.
  - Không cấp quyền thực thi lệnh quản trị mã nguồn bảo vệ cho các tác tử con chạy nhánh phụ.
  - Không nâng phiên bản lược đồ trạng thái lên bản bảy, không thay đổi bảy trường khóa của sổ theo dõi thư mục làm việc, không cho phép ký tự đại diện mở toàn bộ máy chủ công cụ bên ngoài, và không mở rộng ngân sách quy tắc thường trực.
  - Không tự động nâng phiên bản gói cài đặt, đóng gói phát hành đa hệ điều hành hoặc đẩy mã nguồn lên kho từ xa trong yêu cầu này.
- **Bối cảnh:** Đo thực tế trực tiếp trên nhị phân `bin/tdq-dispatch.exe` hiện tại: `git -C .tdq-worktrees/.../t1 clean -fdx` trả `decision="force_ask"` (`[TDQ:GIT]`), vòng lặp `for d in .tdq-worktrees/.../*; do ... git -C "$d" clean -fdx; done && tdq team sweep --clean` trả `decision="force_ask"` (`[TDQ:GIT]`), công cụ `mcp_demo_delete_item` trả `decision="ask"` (`[TDQ:MCP-POLICY]`); `AGENTS.md` hiện dài `2,463 B` (`<= 2,500 B`); `tdq archify status` là `current` (`123/123` covered, `0` gaps); bộ kiểm thử Rust hiện đạt `127 passed`.
- **Mức đầu tư suy ra:** Tôi hiểu là: `full` (`muc_qc = ultra`, lane `full`) vì yêu cầu sửa trực tiếp hàng rào bảo mật PreToolUse trên Rust, hợp đồng duyệt Plan trên cả Python và Rust, cơ chế dọn worktree và Master Architecture Registry.

## Hỏi đáp

### Vòng 1 — Chốt phạm vi, cơ chế grant, `sweep --clean`, `muc_qc` & Swarm Opt-In (`2026-12-05T22:41:47+07:00`)
- **`A1` (Phạm vi nhóm thao tác bảo vệ):** `(Recommended)` Cả hai lớp — gom xin duyệt trong khung Plan cho lệnh Git cục bộ (`clean -f`, `reset --hard` trên worktree/repo) và công cụ MCP phá hủy chưa tin cậy (`[TDQ:MCP-POLICY]`); giữ `git push` mặc định hỏi riêng (trừ khi Plan ghi rõ); luôn chặn cứng Tier-1 (`push --force`, xóa `main/master`, `Co-Authored-By`, `curl|sh`).
- **`A2` (Cơ chế khai báo & hiệu lực):** `(Recommended)` Khai báo tường minh theo từng Plan (`opt-in per plan`) — Plan có mục liệt kê quyền bảo vệ cần dùng; khi duyệt Plan, state khóa cứng theo `active_request + plan_sha256` (`ops_section_sha256`) và chỉ mở trong `phase=implement|qc` (tự hết hiệu lực khi sang `report`/`idle` hoặc sửa mục quyền trong Plan; user có thể loại bớt từng quyền lúc duyệt).
- **`A3` (Chuẩn hóa `tdq team sweep` & profile `strict`):** `(Recommended)` Chuẩn hóa luôn đường dọn worktree an toàn trong `tdq team sweep --clean` để hạn chế agent ghép chuỗi `git clean -fdx` thủ công; áp dụng pre-approval ở `guided` và ở `strict` chỉ mở các mục khai báo tường minh trong Plan.
- **`A4` (`muc_qc`):** `(Recommended) ultra` — Đầy đủ unit/parity Python & Rust + `smoke-e2e` + live hook/CLI probes + audit độc lập (`tdq-qc-tester` & Red-Team reviewer).
- **`A5` (Chế độ Antigravity Swarm):** `(Recommended)` Bật Antigravity Swarm cho toàn bộ vòng đời yêu cầu mới (`analyze -> implement -> qc -> report`) theo `swarm.role_models`.

## Lộ trình
1. `analyze` (đã xong): Làm mới LSP (`rust=38`, `python=2`), chốt `A1..A5`, đo nền R14 (`force_ask` / `ask` / `127` test Rust / `123/123` Master Registry) và thiết lập Swarm title.
2. `spec` (đang vào): Soạn Spec 2 vùng + giải thuật `ops_section_sha256` & 7 lớp chặn fail-closed + Archify Drill-Down Preview 4 tầng (`current`), vượt `doc_lint` `0` lỗi rồi dừng tại cổng duyệt Spec bằng chat thường.
3. `plan`: Chuyển Spec thành Plan có mục `## Quyền lệnh bảo vệ`, `CONTRACT-DELTA:` và `Ownership Map`, kiểm định `--verify-plan` & `--check-wave` trước khi trình cổng duyệt Plan.
4. `implement` (`subagent` + Antigravity Swarm): Triển khai song song Python ↔ Rust qua `tdq team` + Swarm workers trên `workspace:"branch"`, build `tdq-dispatch.exe` và cập nhật Master Registry.
5. `qc` (`ultra`) -> `report`: Audit độc lập `tdq-qc-tester` & `tdq-reviewer` Red-Team, live PreToolUse probes, `tron-bo` + `smoke-e2e --changed`, `tdq archify status` (`current`), trình báo cáo + Archify HTML ở cổng commit.
