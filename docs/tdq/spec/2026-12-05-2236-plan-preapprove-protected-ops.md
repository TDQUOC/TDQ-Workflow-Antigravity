# SPEC — Duyệt trước Thao tác Bảo vệ trong Khung Plan (`[TDQ:GIT]` & `[TDQ:MCP-POLICY]`)

Ngày: 2026-12-05 · Bản: 1.0 · Brief: ../brief/2026-12-05-2236-plan-preapprove-protected-ops.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện nay hệ thống luôn bật hộp thoại hỏi tay giữa pha thực thi cho lệnh dọn dẹp hoặc công cụ bên ngoài làm gián đoạn chuỗi 2 pha tự động. Bản nâng cấp này cho phép khai báo trước tối đa 7 nhóm quyền trong khung kế hoạch và khóa chặt hiệu lực bằng chữ ký băm. Khi duyệt kế hoạch, mọi thao tác hợp lệ được thông suốt tới lúc hoàn tất 1 lượt và tự khóa lại ngay sau đó.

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
- Mục tiêu: Cho phép người dùng xem xét và duyệt trước các nhóm thao tác bảo vệ ngay tại bước duyệt kế hoạch để luồng thực thi và kiểm thử chạy trọn vẹn một mạch không bị ngắt hỏi tay giữa chừng.
- Trong phạm vi: Thiết kế mục khai báo tường minh trong khung kế hoạch gồm lệnh quản trị mã nguồn cục bộ như dọn sạch hay đưa thư mục làm việc về trạng thái sạch và công cụ bên ngoài có khả năng ghi xóa phá hủy.
- Trong phạm vi: Ghi nhận danh sách quyền đã duyệt vào trạng thái phiên làm việc gắn chặt với mã yêu cầu hiện tại, chữ ký băm của riêng mục quyền và giai đoạn thi hành đang mở.
- Trong phạm vi: Hỗ trợ loại bớt từng quyền hoặc từ chối toàn bộ quyền đặc biệt ngay lúc người dùng duyệt kế hoạch, áp dụng nhất quán cho cả hai chế độ kiểm soát hướng dẫn và nghiêm ngặt đối với các mục đã khai báo tường minh.
- Trong phạm vi: Chuẩn hóa tùy chọn dọn mạnh an toàn ngay trong công cụ dọn thư mục làm việc để hạn chế tự ghép vòng lặp dòng lệnh, đồng bộ tài liệu kỹ năng, kiểm thử song song hai ngôn ngữ và cập nhật bản đồ kiến trúc tổng.
- NGOÀI phạm vi: Tuyệt đối không nới lỏng hoặc cho phép duyệt trước nhóm cấm tuyệt đối tầng một như đẩy ép ghi đè lịch sử, xóa nhánh chính, chèn chữ ký tự động của công cụ AI, thực thi kịch bản tải trực tiếp từ mạng hoặc lệnh bị từ chối rõ ràng trong chính sách dự án.
- NGOÀI phạm vi: Không cấp quyền thực thi lệnh quản trị mã nguồn bảo vệ cho các tác tử con chạy nhánh phụ.
- NGOÀI phạm vi: Không nâng phiên bản lược đồ trạng thái lên bản bảy, không thay đổi bảy trường khóa của sổ theo dõi thư mục làm việc, không cho phép ký tự đại diện mở toàn bộ máy chủ công cụ bên ngoài, và không mở rộng ngân sách quy tắc thường trực.
- NGOÀI phạm vi: Không tự động nâng phiên bản gói cài đặt, đóng gói phát hành đa hệ điều hành hoặc đẩy mã nguồn lên kho từ xa trong yêu cầu này.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ logic `[TDQ:GIT]`, `[TDQ:MCP-POLICY]`, `tdq_state` và `cmd_sweep` nằm nội bộ repo và đã đọc trực tiếp qua mã nguồn + test sống |
| Interview | CÓ | Đã phỏng vấn `5` câu chốt phạm vi 2 lớp, mô hình grant theo từng Plan, `--force-clean` trong `sweep --clean`, hành vi `strict`, `muc_qc=ultra` và bật Swarm |
| QC độc lập (agent) | CÓ | Người dùng chọn `muc_qc = ultra` (`A4`) vì thay đổi chạm trực tiếp cổng bảo mật `PreToolUse` trên Rust — bắt buộc chạy `tdq-qc-tester`, Red-Team và live probes |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Parser & Validator mục `## Quyền lệnh bảo vệ` (`verify_plan`, tập khóa đóng, cấm `*` & Tier-1) | `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` (`-> scripts/tdq_plan_scaffold.py`), `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` | `tdq plan --verify-plan` Python ↔ Rust báo `exit 0` cho khóa hợp lệ, `exit 1` cho wildcard/Tier-1 |
| 2 | Cơ chế lưu & kiểm `plan_descriptor.pre_approved_ops` + `ops_section_sha256` (`--exclude-op`, `--no-preapprove`, auto-expire) | `plugins/tdq-workflow-agy/scripts/tdq_state.py` (`-> scripts/tdq_state.py`), `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` | Unit + parity test Python ↔ Rust kiểm `ops_section_sha256` khóa chặt theo request & phase |
| 3 | Phân tích target path lệnh Git & Cổng `PreToolUse` tự mở từ Plan (`[TDQ:GIT]` + `[TDQ:MCP-POLICY]`, `guided` & opt-in `strict`) | `hooks/rust/tdq-dispatch/src/command_parser.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` | `cargo test` + live probes `--event PreToolUse` (worktree loop PASS `allow`, tamper SHA / Tier-1 / subagent / ngoài scope `deny`/`force_ask`) |
| 4 | Chuẩn hóa dọn worktree an toàn `tdq team sweep --clean --force-clean` & cập nhật gợi ý `LY_DO_CHAN` | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_team.py`, `tdq_worktree_registry.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `worktree_registry.rs` | Test chứng minh xóa sạch ignored tái tạo được trong `_pool/`/request worktree, chặn khi còn `.env`/`*.pem`/`*.key` hoặc chưa merge |
| 5 | Cập nhật hướng dẫn mẫu Plan, kỹ năng điều phối E2E & Swarm (giữ `0 B` vào `AGENTS.md`, `0` lỗi `i18n_check.py`) | `plugins/tdq-workflow-agy/skills/tdq-plan/` (`SKILL.md`, `plan-template.md`), `skills/tdq-deep/` (`SKILL.md`, `build-quality.md`, `swarm-orchestration.md`) | `sync_plugin_scripts.py --check = 0 drift`, `token_budget.py --kiem = 0 findings`, `i18n_check.py = 0` |
| 6 | Nhị phân Rust release `tdq-dispatch.exe` đồng bộ root ↔ plugin | `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` | `cargo build --release --locked` `exit 0`, hai bản trùng SHA-256 100% |
| 7 | Bộ test `ultra` (unit/parity Python ↔ Rust, exploit Red-Team & live probes) | Toàn bộ unit test mới & parity đa ngôn ngữ, kiểm thử bảo mật và kiểm probe trực tiếp | `cargo test --locked -q`, `tron-bo`, `smoke-e2e --changed`, `@qc-tester` & Red-Team PASS |
| 8 | Đồng bộ Master Architecture Registry (`current`, `0 gaps`, `0 spine_errors`) | `docs/tdq/models/registry/**`, `docs/architecture/**` | `.\bin\tdq-dispatch.exe tdq archify sync-master` + `status --json` trả `"status": "current"` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 |
|---|---|---|---|
| Plan Pre-Approval Parser | `scripts/tdq_plan_scaffold.py`, `src/cli/plan_cmd.rs` | không (hàm thuần đọc markdown) | 1 |
| State Approval Grant Store | `scripts/tdq_state.py`, `src/cli/state_cmd.rs` | Plan Pre-Approval Parser (tính `ops_section_sha256` & lọc `--exclude-op`) | 2 |
| Git Target Classifier & Hook Gate | `src/command_parser.rs`, `src/storage.rs`, `src/events/pre_tool_use.rs` | State JSON (`plan_descriptor`, `quick_descriptor`), file `plan_file` trên đĩa | 3 |
| Safe Worktree Sweep (`--force-clean`) | `scripts/tdq_team.py`, `scripts/tdq_worktree_registry.py`, `src/cli/team_cmd.rs`, `src/cli/worktree_registry.rs` | Git CLI (`worktree`, `status`, `clean -fdx` cục bộ trên đường dẫn đã kiểm) | 4 |
| Skills & Binary Mirror & Registry | `skills/**`, `plugins/tdq-workflow-agy/**`, `bin/tdq-dispatch.exe`, `docs/tdq/models/registry/**` | Toàn bộ các module trên qua `sync_plugin_scripts.py` & `tdq archify sync-master` | 5, 6, 7, 8 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Plan as Trình dựng Kế hoạch
    participant State as Sổ trạng thái duyệt
    participant Hook as Cổng kiểm soát lệnh
    participant Team as Công cụ dọn thư mục
    Plan->>User: Trình bảng đề xuất kèm mục Quyền lệnh bảo vệ
    User-->>State: Gõ duyệt kế hoạch (có thể loại bớt quyền)
    State->>State: Ghi danh sách quyền đã chốt cùng mã băm riêng của mục quyền
    Hook->>Hook: Kiểm tra đủ 7 điều kiện an toàn trước khi cho phép chạy liền mạch
    Hook-->>Team: Cho phép dọn sạch thư mục làm việc cùng yêu cầu hiện tại
    User-->>State: Chốt hoàn tất — quyền duyệt trước tự động hết hiệu lực
```

*Sơ đồ tương tác Archify Drill-Down:* [Xem bản xem trước kiến trúc 4 tầng](./2026-12-05-2236-plan-preapprove-protected-ops-preview.html).

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Duyệt thao tác bảo vệ | Hỏi tay từng lệnh hoặc từng vòng lặp giữa pha thực thi dù đang chạy tự động | Xin duyệt tập trung theo danh sách tường minh ngay tại bước duyệt kế hoạch |
| Phạm vi bảo vệ | Khóa bằng cờ tạm theo từng lượt hội thoại, dễ rớt lại hộp thoại khi mở công cụ mới | Khóa chặt theo mã yêu cầu, mã băm riêng của mục quyền và tự khóa lại sau kiểm thử |
| Dọn thư mục làm việc | Người điều phối hay phải ghép vòng lặp xóa thủ công bên ngoài công cụ chuẩn | Công cụ dọn dẹp hỗ trợ xóa mạnh trong phạm vi an toàn kèm bộ lọc chống mất tệp bí mật |

## 3. Cách tiếp cận & lý do
- **Chọn: Hash riêng mục `## Quyền lệnh bảo vệ` (`ops_section_sha256`) kết hợp tập khóa đóng + kiểm 7 lớp fail-closed trong `pre_tool_use.rs`** — Vì:
  1. Trong `phase=implement` và `phase=qc`, agent liên tục cập nhật checkbox `[ ]` → `[x]` và thêm `- [ ] **QC1.1**` vào file Plan; nếu buộc `sha256` toàn file Plan phải bất biến thì quyền duyệt trước sẽ hỏng ngay sau task đầu tiên. Ngược lại, hash riêng nội dung chuẩn hóa của mục `## Quyền lệnh bảo vệ` vẫn giữ grant hoạt động khi tick task nhưng **vô hiệu hóa fail-closed ngay lập tức** nếu có bất kỳ sửa đổi nào lên danh sách quyền sau khi user duyệt!
  2. Kế thừa trực tiếp cấu trúc `plan_descriptor` / `quick_descriptor` trong `schema_version = 6` giúp giữ nguyên `STATE_SCHEMA` và tương thích 100% các công cụ đọc/ghi hiện có (`tdq_state.py`, `state_cmd.rs`).
- **Đã loại:**
  1. Mở toàn bộ Tier-2 Git / MCP mỗi khi `plan_approved == true` không cần khai báo trong Plan — Vì vi phạm nguyên tắc tối thiểu đặc quyền (`least privilege`): một kế hoạch sửa tài liệu đơn giản không bao giờ nên tự động có quyền `git reset --hard` hay `git push`.
  2. Cho phép nới từ khóa hoặc đường dẫn ngoài worktree từ một công tắc cấu hình toàn cục — Vì mất khả năng rà soát từng rủi ro trên mỗi request và dễ biến thành lỗ hổng leo thang xuyên dự án.

## 3b. Năng lực & công cụ
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm` (`native_swarm`) | builtin | DÙNG | Điều phối tác tử song song trên nhánh `workspace:"branch"` ở `implement` / `qc` / `report` |
| `swarm_pane` | builtin | DÙNG | Quản lý bảng tiến độ `plan.json` Overview khi Swarm hoạt động |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Tuân thủ vòng đời Deep Path, `R14`/`R16`/`R18`/`R19`, Archify HTML và chuẩn `ultra` |
| `swarm_monitor`, `swarm_narrator` | builtin | KHÔNG | user đã cấm — quy tắc hệ thống cấm đọc/khởi tạo theo `swarm-orchestration.md` |
| Đã xét các skill còn lại | builtin / plugin | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Tập khóa đóng hợp lệ (Allowlist Grammar):**
  - Mỗi dòng trong `## Quyền lệnh bảo vệ` / `## Protected Operations` có dạng `- <op_key> — <reason>` (`op_key` nằm trong các mẫu đóng):
    - `git:worktree-clean` — cho phép `git clean -f/-fdx` CHỈ khi mọi `-C <path>` / `git_dir` / `work_tree` canonical hóa nằm chặt bên trong `<worktree_root>/<active_request>/` hoặc `<worktree_root>/_pool/` (từ chối symlink/NTFS junction thoát ra ngoài và từ chối mọi vòng lặp động dùng biến/command substitution chưa chứng minh được phạm vi).
    - `git:worktree-reset` — cho phép `git reset --hard` CHỈ trong `<worktree_root>/<active_request>/` hoặc `<worktree_root>/_pool/`.
    - `git:repo-clean` — cho phép `git clean -f` trong workspace gốc `workspace_root`.
    - `git:repo-reset` — cho phép `git reset --hard` trên `workspace_root`.
    - `git:push` — chỉ kích hoạt khi Plan khai tường minh (giữ mặc định hỏi riêng); luôn luôn chặn cứng `--force`, `-f`, `+refspec`, xóa `main/master`.
    - `mcp:<server>` hoặc `mcp:<server>::<tool>` — cho phép công cụ MCP mức `Destructive` (hoặc `Write` ở profile `strict`) khớp đúng tên server (chữ thường, không chứa `*`, `?`, khoảng trắng) hoặc đúng cặp `<server>::<tool>` nếu không nằm trong danh sách deny của `docs/tdq/mcp-policy.json` (`proj_policy.is_denied` luôn thắng tuyệt đối!).
  - Cấm tuyệt đối wildcard `*`, cấm mọi khóa liên quan Tier-1 (`force_push`, `co_authored`, `branch_delete`, `curl_sh`). `verify_plan` (Python + Rust) trả `exit 1` nếu Plan chứa khóa lạ hoặc cú pháp sai.
- **Thuật toán trích xuất & `ops_section_sha256` (Parity Python ↔ Rust):**
  1. Tìm heading `^##\s+(?:Quyền lệnh bảo vệ|Protected Operations)\b` (không phân biệt hoa/thường), dừng ở heading `## ` tiếp theo hoặc cuối tệp.
  2. Chuẩn hóa từng dòng item quyền hợp lệ: cắt khoảng trắng thừa, bỏ comment HTML, sắp xếp giữ nguyên thứ tự chuẩn `"key"` + `"reason"`, nối bằng `\n` UTF-8 và tính SHA-256 (`ops_section_sha256`), cùng danh sách `pre_approved_ops: Vec<String>`.
  3. Khi chạy `tdq state approve plan --by "..." [--mode ...] [--exclude-op <k1,k2>] [--no-preapprove]`:
     - Nếu không có `--no-preapprove`, loại bỏ các khóa trong `--exclude-op` và ghi vào `plan_descriptor.pre_approved_ops`, `plan_descriptor.pre_approved_ops_excluded`, `plan_descriptor.ops_section_sha256`, `plan_descriptor.pre_approved_scope = "implement|qc"`.
     - Với lane `quick`, hỗ trợ tương đương trên `quick_descriptor` đọc từ mini-plan nếu khai báo.
- **Chuỗi kiểm 7 lớp fail-closed tại `PreToolUse` (`check_plan_preapproved_git` & `check_plan_preapproved_mcp`):**
  - Hoạt động khi `profile == Guided || profile == Strict` (tất cả điều kiện dưới phải `true`, nếu sai **1 điều kiện** lập tức rơi về hành vi chuẩn: `force_ask`/`ask` ở `Guided`, `deny`/`ask` ở `Strict`):
    1. `state.plan_approved == Some(true)` (hoặc `quick_approved == Some(true)` ở lane `quick`).
    2. `effective_phase(state)` là `"implement"` hoặc `"qc"` (tự vô hiệu ở `analyze`, `spec`, `plan`, `mode`, `report`, `idle`).
    3. `active_request` khác rỗng và bằng `plan_descriptor.request` (hoặc `quick_descriptor.request`).
    4. `descriptor.assurance == "cli-verified"` và `descriptor.pre_approved_ops` khác rỗng.
    5. Đọc trực tiếp tệp Plan đăng ký tại `plan_file` (hoặc `descriptor.file`) trên đĩa, parse lại mục quyền -> SHA-256 thực tế PHẢI khớp `descriptor.ops_section_sha256` (nếu tệp missing, không đọc được, hoặc mục quyền bị sửa dù 1 byte -> fail-closed!).
    6. Với Tier-2 Git: `role_opt.is_none()` (subagent luôn bị chặn Tier-2 Git).
    7. **Kiểm tra toàn diện chuỗi lệnh ghép (`&&`, `;`, `|`, vòng lặp `for ...`):** Parser `command_parser.rs` trích mọi `GitPolicyEvent { violation, target_dir }` từ tất cả đoạn lệnh; MỌI sự kiện cần quyền đều phải được grant trong `pre_approved_ops` cho phép (ví dụ vòng lặp `for d in .tdq-worktrees/<active_request>/*; do ... git -C "$d" clean -fdx; done` chỉ qua khi mẫu glob `for` / `-C` phân giải tĩnh trỏ chặt vào `.tdq-worktrees/<active_request>/` hoặc `_pool/` **và** `pre_approved_ops` có `git:worktree-clean`; bất kỳ đoạn ghép nào có `-C ..`, đường dẫn ngoài request, `$(...)` trong target, hoặc thêm `git reset --hard` khi chưa duyệt `git:worktree-reset` đều bị chặn!).
  - Mọi lần bỏ qua hỏi tay thành công đều ghi audit event JSONL (`plan_preapprove_used`) và log `stderr` chuẩn ISO-8601 (`TDQ_LOG=0` tắt được).
- **Cơ chế `tdq team sweep --clean --force-clean`:**
  - Chỉ xóa worktree thỏa mãn đồng thời: (a) đường dẫn canonical nằm dưới `<worktree_root>/<active_request>/` hoặc `<worktree_root>/_pool/`; (b) không bị `git worktree lock`; (c) đã merge vào nhánh tích hợp hoặc là untracked dir trong scope; (d) không chứa tệp khớp danh sách bí mật bất biến (`.env`, `.env.*`, `*.pem`, `*.key`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`). Nếu có tệp bẩn thông thường hoặc ignored tái tạo được (như `.venv/`, `target/`, `node_modules/`), thực thi trực tiếp qua git nội bộ mà không cần subshell bên ngoài. Cập nhật chuỗi gợi ý `LY_DO_CHAN["bo-qua"]` trong `tdq_worktree_registry.py` và `worktree_registry.rs` ưu tiên `tdq team sweep --clean --force-clean` thay cho `git clean -fdx`.
- **Độ phức tạp & Ca góc hiểm:**
  - Time: $O(L + S)$ với $L$ là số dòng mục quyền Plan và $S$ là số segment lệnh shell; Space: $O(L + S)$.
  - Ca góc hiểm: sửa âm thầm file Plan sau duyệt (`ops_section_sha256` mismatch -> chặn); đặt chuỗi giả `WORKTREE:` hoặc glob `../` / symlink junction trong `git -C` -> từ chối `git:worktree-*`; trộn 1 lệnh hợp lệ + 1 `git push` chưa duyệt trong cùng câu shell -> chặn toàn câu; MCP nằm trong `proj_policy.is_denied` nhưng Plan xin `mcp:<server>` -> `proj_policy` deny thắng tuyệt đối; hết pha sang `report` -> tự hết hiệu lực ngay không cần chạy lệnh thu hồi riêng.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Cơ chế mới giống như ký một tờ giấy thông hành ghi sẵn danh sách phòng được phép vào ngay lúc duyệt kế hoạch. Thẻ chỉ dùng trong giờ thi công và tự hết hạn ngay khi chuyển pha hoặc khi nội dung bị sửa.
- **Thuật ngữ:**
  - **Duyệt trước theo kế hoạch:** Quyền được người dùng chấp thuận ngay tại bước duyệt kế hoạch để tránh bật hộp thoại dừng giữa chừng khi dọn dẹp hoặc gọi công cụ đã khai báo.
  - **Mã băm mục quyền:** Dấu vân tay số chỉ tính trên phần danh sách quyền bảo vệ trong kế hoạch, giúp vẫn đánh dấu hoàn thành các đầu việc khác mà không làm mất quyền đã duyệt.
  - **Khóa thất bại an toàn:** Nguyên tắc bảo vệ buộc hệ thống tự quay về trạng thái hỏi xác nhận hoặc từ chối ngay khi thiếu dữ liệu hoặc phát hiện bất kỳ sai lệch nhỏ nào.

## 4. Yêu cầu bắt buộc
- Duy trì dịch vụ log `stderr` định dạng ISO-8601 (`TDQ_LOG=0` tắt hoàn toàn log); không nuốt lỗi, không dùng `assert True` hay test giả lập vượt ẩu; mọi hàm mới/sửa giữ `<= 50` LOC (`cyc <= 10`, `cog <= 15`) và đồng bộ 100% logic giữa Python ↔ Rust.
- Bảo toàn nghiêm ngặt `AGENTS.md <= 2,500 B` (`0 B` tăng thêm), tổng `always-on <= 5,000 B`, `0 .pyc` trong `plugins/tdq-workflow-agy/`, `0` vi phạm `i18n_check.py` trên code/tài liệu kỹ thuật, và `tdq archify status --json` đạt `status="current"` (`0` gaps, `0` spine_errors).

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- `hooks/` được gọi `scripts/`; `scripts/` không được import `hooks/` — giữ nguyên tách lớp giữa `hooks/rust/tdq-dispatch/` và `scripts/`.
- Chỉ `scripts/tdq_state.py` (cùng bản parity Rust `state_cmd.rs`) được ghi `docs/tdq/state.json`; các hook và CLI khác chỉ đọc.
- Ngôn ngữ chia 3 tầng (`skills/`, code comments/docstrings/CLI tiếng Anh, `i18n_check.py` đạt `0` lỗi; tài liệu user viết tiếng Việt theo `doc_lang`).
- Giữ nguyên `schema_version = 6` của `state.json` (lưu trong `plan_descriptor` / `quick_descriptor`) và giữ nguyên `7` trường `TRUONG` của `docs/tdq/worktrees.json`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Chỉnh sửa lén mục quyền trong file Plan sau khi đã duyệt | Mở quyền ngoài ý muốn lúc thi hành | `PreToolUse` đọc file Plan từ đĩa và đối chiếu `ops_section_sha256` trước mọi lần cho phép; sai lệch 1 byte -> fail-closed |
| Lệnh ghép có đường dẫn `..`, symlink/NTFS junction hoặc glob thoát `.tdq-worktrees/<slug>/` | Chạy `clean -f` / `reset --hard` nhầm ra workspace gốc hoặc thư mục khác | Phân giải target path canonical hóa trên đĩa; từ chối junction/traversal/biến chưa giải được dưới `git:worktree-*` |
| Xóa nhầm tệp bí mật `.env` hoặc private key khi chạy `--force-clean` | Mất thông tin nhạy cảm cục bộ của user | Cài denylist bất biến trong `sweep --clean --force-clean` ở cả Python và Rust; chặn và trả gợi ý giữ lại ngay khi phát hiện |
| Lệch hành vi giữa Python CLI (`tdq_state.py`/`tdq_team.py`/`tdq_plan_scaffold.py`) và Rust `tdq-dispatch.exe` | Hook đọc sai descriptor hoặc parser từ chối sai | Bộ test parity trực tiếp Python ↔ Rust cho `ops_section_sha256`, `approve --exclude-op`, `verify_plan`, `sweep --force-clean` |
| Build đa hệ điều hành trên máy Windows | Không tự biên dịch bản Linux/macOS tại local | Rebuild & verify đầy đủ `tdq-dispatch.exe` Windows root + plugin, ghi rõ giới hạn 2 nhị phân Linux/macOS chờ CI 3-OS |

## 6. QC & Definition of Done
| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Parser mục `## Quyền lệnh bảo vệ` (`tdq_plan_scaffold.py` ↔ `plan_cmd.rs`) | Tập khóa đóng hợp lệ đạt `exit 0`; từ chối `exit 1` mọi wildcard `*`, Tier-1, khóa lạ trên cả Python & Rust (`0` sai lệch `ops_section_sha256`) | Chưa có parser quyền trong `verify_plan` (mới có `verify_plan` AST span hiện hữu) | Thu hẹp bảng khóa về nhóm Git + MCP rõ ràng và viết parity fixture 1-1 |
| Q2 | Lưu & lọc grant tại `tdq_state.py approve` ↔ `state_cmd.rs` | `approve plan/quick` ghi đúng `pre_approved_ops`, `ops_section_sha256`, hỗ trợ `--exclude-op` & `--no-preapprove`, giữ `schema_version=6` (`100%` parity) | `plan_descriptor` chưa có trường `pre_approved_ops` hay `ops_section_sha256` | Chuẩn hóa schema JSON cùng thứ tự khóa giữa Python và Rust |
| Q3 | Cổng `PreToolUse` `[TDQ:GIT]` (worktree loop, `clean -f`, `reset --hard`, `push`) | Khi Plan đã duyệt đúng `ops_section_sha256` ở `implement`/`qc`: `git -C .tdq-worktrees/<active_request>/* clean -fdx` và vòng lặp `for d in ...` trả `allow` (0 hỏi tay); khi thiếu grant/tamper SHA/sang `report`/`idle`/subagent/Tier-1/đường dẫn ngoài scope -> trả `force_ask` hoặc `deny` (`guided` & `strict`) | Đo live `2026-12-05`: `SHELL_CLEAN` và `SHELL_LOOP` đều trả `decision="force_ask"` (`[TDQ:GIT]`) | Bổ sung case mẫu glob shell rõ ràng vào `command_parser.rs` và giữ fallback an toàn hỏi tay cho cú pháp lạ |
| Q4 | Cổng `PreToolUse` `[TDQ:MCP-POLICY]` | Khi Plan đã duyệt `mcp:<server>` hoặc `mcp:<server>::<tool>` không bị `mcp-policy.json` từ chối: tool `Destructive` ở `guided` và `Write`/`Destructive` ở `strict` trả `allow`; tool ngoài danh sách/sau khi sửa Plan/`proj_policy.is_denied` trả `ask`/`deny` | Đo live `2026-12-05`: `MCP_DESTR` (`mcp_demo_delete_item`) trả `decision="ask"` (`[TDQ:MCP-POLICY]`) | Rút phạm vi mặc định về chỉ khớp chính xác `<server>::<tool>` trước khi mở rộng theo server |
| Q5 | Chuẩn hóa `tdq team sweep --clean --force-clean` (Python ↔ Rust) | Xóa sạch ignored không nhạy cảm (`.venv/`, `node_modules/`, `target/`) trong scope; từ chối & giữ nguyên tệp bí mật (`.env`, `*.pem`, `*.key`) hoặc nhánh chưa merge; giữ `7` trường `worktrees.json` | `cmd_sweep` / `lenh_soat` hiện chưa có cờ `--force-clean`, gợi ý `LY_DO_CHAN["bo-qua"]` trỏ `git clean -fdx` thủ công | Tắt xóa tự động khi gặp lỗi đọc status (fail-closed `bo-qua`) |
| Q6 | Tài liệu kỹ năng, Đồng bộ `0 drift`, Ngân sách & `TDQ_LOG=0` | `sync_plugin_scripts.py --check = 0 drift`, `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `i18n_check.py = 0` trên file chạm, `TDQ_LOG=0` `0 B` stderr, hai bản `tdq-dispatch.exe` trùng SHA-256 | `AGENTS.md = 2,463 B`, `sync_plugin_scripts = 0 drift`, `token_budget --kiem = 0 findings` | Tách nội dung chi tiết sang `references/` giữ `AGENTS.md` nguyên `2,463 B` |
| Q7 | Trọn bộ Kiểm thử Python, Rust & E2E (`muc_qc = ultra`) | `cargo test --locked -q` PASS (`0 failed`); `py -3 -B -X utf8 scripts/tdq_test.py tron-bo` & `smoke-e2e --changed` PASS; `0 .pyc` dưới plugin | `cargo test` nền hiện `127 passed; 0 failed` | Khoanh vùng test flaky hạ tầng (nếu có) và tái chạy độc lập tới `0` lỗi |
| Q8 | Audit Độc lập (`ultra`) & Master Architecture Registry | `tdq-qc-tester` + Red-Team reviewer PASS (`0 HIGH`, `0 MEDIUM`); `tdq archify status --json` = `current` (`0 gaps`, `0 spine_errors`) | `archify status`: `current`, `required=123`, `covered=123`, `gaps=0`, `spine_errors=0` | Sửa mọi phát hiện HIGH/MEDIUM theo vòng `QC1..QC3` và chạy lại `sync-master` |

DoD: Đạt trọn vẹn `Q1–Q8`, `doc_lint.py` & `tdq archify verify` = `current` và không phát sinh vi phạm `ANTI-1..ANTI-6` trên bất kỳ file nào.

## 7. Câu hỏi còn mở
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-05-2236-plan-preapprove-protected-ops-preview.manifest.json -->
<!-- manifest_digest: d2d5552bcfe00b34e9585d28e9d3c94e8b369618e760e27d1ab8d9c1fa655c99 -->
<!-- tdq-archify-binding:end -->