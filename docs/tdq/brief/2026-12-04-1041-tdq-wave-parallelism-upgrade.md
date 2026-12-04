# BRIEF — Nâng cấp Độ song song Wave/Swarm & Tăng tốc Điều phối `TDQ-Workflow` (P0 + P1)

Ngày: 2026-12-04 · Mã yêu cầu: `2026-12-04-1041-tdq-wave-parallelism-upgrade` · Lane: `full` · Work kind: `build` · Ngôn ngữ: `vi`

## Nguyên văn
> "commit và merge và mở request upgrade theo lộ trình đề xuất để tăng tốc độ xử lí"

Yêu cầu mở tiếp ngay sau khi hoàn tất và gộp nhánh nghiên cứu `2026-12-03-2228-swarm-wave-parallelism-rca` vào `dev` (`e20d1062`), chốt nâng cấp toàn bộ lộ trình **`P0 + P1`** trong [báo cáo RCA](../reports/2026-12-03-2228-swarm-wave-parallelism-rca.md) để giải phóng các nút nghẽn làm giảm độ song song và tăng thời gian chờ giữa các đợt tác tử.

## Bối cảnh & Rà soát hệ thống

### Kiểm kê kỹ năng (Step B0 — `scripts/skill_inventory.py --match`)
Quét `36` kỹ năng hoạt động, khớp `5/36` kỹ năng liên quan trực tiếp cùng bộ kỹ năng nền TDQ:

| Kỹ năng | Nguồn | Phán quyết | Lý do |
|---|---|---|---|
| `swarm` (`native_swarm`) | `builtin` | `DÙNG` | Thiết kế mẫu tái sử dụng worker `waiting`, bàn giao ngang hàng P2P `#seq` (`@author -> @verifier -> @integrator`) và cập nhật hướng dẫn điều phối Swarm + chạy Swarm cho chính yêu cầu nâng cấp này |
| `swarm_pane` | `builtin` | `DÙNG` | Quản lý cấu trúc `plan.json` Overview cho phiên Antigravity Swarm đang bật từ pha `analyze -> report` |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Khung quy trình Deep Path `build`, kiểm định R14/R16/R18/R19, Archify Drill-Down Preview và chuẩn QC `full` |
| `run-workflow` | `builtin` | `KHÔNG` | Thuộc lộ trình `P2` (offload đọc diện rộng), đã chốt loại khỏi phạm vi `P0 + P1` của yêu cầu này |
| `swarm_monitor`, `swarm_narrator` | `builtin` | `KHÔNG` | Quy tắc hệ thống cấm coordinator đọc hoặc khởi tạo `narrator` thay cho `swarm_pane` Overview |
| Đã xét `27` kỹ năng còn lại | `builtin` / `plugin` | `KHÔNG` | Khác lĩnh vực |

### Bản đồ vùng chạm đã neo mã nguồn (LSP + Rà soát trực tiếp)

| Lớp / Thành phần | Tệp đích & Vị trí chính | Ràng buộc & Đầu mối Master Registry |
|---|---|---|
| Cấu hình dual-track | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py` (`-> scripts/tdq_config.py`), `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | Đảm bảo parity Python <-> Rust 100%, giữ nguyên thứ tự ưu tiên `env > project > plugin > defaults` |
| Bộ lập lịch, TCAS & Worktree Pool | `plugins/tdq-workflow-agy/scripts/tdq_team.py` (`-> scripts/tdq_team.py`), `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` | Node `life_multi_agent` & `rust_cli_team_ledger`; giữ nguyên lược đồ `docs/tdq/worktrees.json` `SCHEMA_VERSION=1` (7 trường `TRUONG`) |
| Kiểm định Kế hoạch & Hợp đồng | `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` (`-> scripts/tdq_plan_scaffold.py`) | Node `life_plan_scaffold_detail`; kiểm tra `check_wave` khớp lập lịch đồ thị phụ thuộc |
| Hook PreToolUse (`WORKTREE:`) | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1707-1725` | Node `flow_hooks_gates`; giữ nguyên chặn `implement_mode != subagent` và cấm `share` cho writer |
| Bảng hướng dẫn state CLI | `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` (`ROW_IMPL_SUBAGENT`) | Giữ nguyên `state schema v6` và `VALID_MODES = ("main", "subagent", "codex")` |
| Tài liệu kỹ năng TDQ (`0 B` always-on) | `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md` (`-> skills/...`) | Đồng bộ 0 lệch qua `sync_plugin_scripts.py`, vượt `i18n_check.py`, giữ nguyên `AGENTS.md <= 2,500 B` |
| Nhị phân Rust & Kiểm định & Registry | `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `tests/test_*.py`, `docs/tdq/models/registry/**` | Biên dịch Rust release, chạy trọn suite Python + Rust, chạy `tdq archify sync-master` (`0 gaps`, `0 spine_errors`) |

### Phạm vi đã chốt
- **Mặt CHỌN:**
  - Triển khai đầy đủ lộ trình **`P0 + P1`**: đấu nối `dispatch_ready_waves` vào `tdq team` (`wave`/`cum`) theo hàng đợi phụ thuộc xuyên phase; nâng trần mặc định `TRAN_SONG_SONG` từ `4` lên `6` và cấu hình được qua mục `team` trong `tdq-config.json` (kèm env override parity Python <-> Rust).
  - Nới `quyet_dinh_task` / `file-luat` có kiểm soát cho các task chỉ sửa tài liệu phi thực thi; nâng cấp `detect_tcas_collision` / `extract_py_imports` sang mức va chạm ký hiệu công khai (`CONTRACT-DELTA:` / `Produces:` / `Consumes:`); chuẩn hóa Contract-First và `check_wave` trong `tdq_plan_scaffold.py` & `plan-template.md`.
  - Bỏ chạy lại `Test:` trùng lặp ở `lenh_hop` / `cmd_merge` khi nhánh sạch ở đúng `HEAD` đã đạt `lenh_kiem` / `cmd_check` (tự hủy cache khi rebase, commit mới hoặc khác lệnh); thêm cơ chế Worktree Pool opt-in qua cờ `--reuse` (`open` / `merge` / `sweep --clean`).
  - Sửa logic phát hiện `WORKTREE:` trong `pre_tool_use.rs:1719-1725` để không ghi đè `workspace:"branch"` khi không có worktree ngoài gắn kèm, đồng thời cập nhật tài liệu điều phối Swarm/Team (`swarm-orchestration.md`, `build-quality.md`, `ROW_IMPL_SUBAGENT`), kiểm thử Python + Rust và `tdq archify sync-master`.
- **Mặt LOẠI:**
  - Các hạng mục thuộc **`P2`** trong báo cáo RCA: gộp lô suy đoán (speculative batch merge + bisection) trong `integrator`, hiệu chỉnh công thức mô phỏng thời gian của `tdq_bench.py`, và nhánh offload đọc diện rộng qua `run-workflow`.
  - Mọi thay đổi phá vỡ tương thích ngược lược đồ: nâng `state schema` lên `v7`, thêm giá trị thứ 4 vào `VALID_MODES` (`main | subagent | codex`), hoặc sửa cấu trúc 7 trường `TRUONG` của `docs/tdq/worktrees.json` (`SCHEMA_VERSION = 1`).
  - Nới lỏng an toàn mặc định: tuyệt đối không giao subagent các file thuộc `hooks/`, mã thực thi (`.py`, `.rs`, `.ts`, `.tsx`, `.js`, `.mjs`, `.ps1`, `.sh`), file cấu hình (`.json`, `.toml`, `.yaml`) hay `AGENTS.md`/`CLAUDE.md`; không tự bật Worktree Pool khi thiếu cờ opt-in `--reuse` và không bỏ qua bước tẩy sạch/kiểm tra file ignored trước khi tái cấp slot; không mở `workspace:"share"` cho các writer chạy song song.
  - Tăng phiên bản (bump version), đóng gói phát hành 3 hệ điều hành hoặc `git push` lên remote trong phạm vi yêu cầu build này.
  - Phình ngân sách `AGENTS.md` (`2,463 / 2,500 B`), tổng khối `always-on` (`<= 5,000 B`), tăng quá `5` skill plugin hay thêm sự kiện hook mới ngoài `hooks.json`.
- **Bối cảnh:** Dữ liệu thực địa đa máy trong báo cáo `2026-12-03-2228-swarm-wave-parallelism-rca` cho thấy `64.1%` wave chỉ có `1` task, `46.7%` task bị giữ `tu_lam` (với `file-luat` chiếm `61.3%`), churn `kill` `79.6%–96.7%`, `27.9%` va chạm TCAS AST là import đọc-only và độ trễ điều phối `[done]->brief` trung vị `107.5s`, trong khi `dispatch_ready_waves` đã viết sẵn trong `scripts/tdq_team.py` nhưng hoàn toàn chưa được đấu nối (`1` tham chiếu LSP).
- **Mức đầu tư suy ra:** Tôi hiểu là: `full` (`muc_qc = full`, lane `full`) vì yêu cầu chạm trực tiếp lõi điều phối dual-track Python (`scripts/`) + Rust (`hooks/rust/tdq-dispatch/`), hook `PreToolUse`, kiểm tra hợp đồng kế hoạch, bộ kỹ năng plugin và Master Architecture Registry.

## Hỏi đáp

### Vòng 1 — Chốt phạm vi, an toàn, Swarm Opt-In & `muc_qc` (`2026-12-04T10:49:01+07:00`)
- **`A1` (Phạm vi nâng cấp):** `(Recommended) P0 + P1 đầy đủ` — Triển khai trọn bộ giải pháp `P0` và `P1` (Ready-Queue + trần `6` cấu hình được, giao `file-luat` thuần tài liệu, Symbol-level TCAS + Contract-First, bỏ `Test:` trùng khi merge cùng `HEAD`, Worktree Pool `--reuse`, sửa `pre_tool_use.rs` `WORKTREE:` và cập nhật tài liệu Swarm giữ worker ấm + P2P), không làm `P2`.
- **`A2` (Chính sách an toàn cho `file-luat` & `Worktree Pool`):** `(Recommended) An toàn mặc định` — Chỉ giao `file-luat` khi `100%` file trong `Chạm:` là tài liệu phi thực thi (`.md`, `.txt`; giữ nguyên leader-only với hooks, script, config và `AGENTS.md`/`CLAUDE.md`); Worktree Pool chỉ bật opt-in qua cờ `--reuse` và bắt buộc kiểm tra sạch + reset sạch trước khi tái cấp.
- **`A3` (Tích hợp Antigravity Swarm cho chính request này):** `(Recommended) Có — bật Antigravity Swarm xuyên suốt analyze -> implement -> qc -> report` — Dùng `gemini-4-hydrogen-*` cho workers/explorers/integrator/monitor và `inherit` cho planner/QC/Red-Team; ghi nhận `implement_mode = "subagent"` khi chốt Plan.
- **`A4` (Mức QC áp cho yêu cầu build này):** `(Recommended) full` — Chạy đủ DoD + trọn bộ suite Python & Rust + `smoke-e2e --changed` `< 60s` + đồng bộ `tdq archify status` (`0 coverage_gaps`, `0 spine_errors`).

## Lộ trình
1. `analyze` (đã xong): Chốt `A1..A4`, đo nền R14 (`120` test Rust, `252+6` test Python, `0` drift, `123/123` Master Registry) và neo biểu tượng qua Python/Rust LSP (`DAT`).
2. `spec` (đang vào): Lập Spec 2 vùng + giải thuật P0/P1 + ranh giới module + bảng R14, vượt `doc_lint.py` `0` lỗi và dựng Archify Drill-Down Preview 4 tầng (`current`), rồi dừng tại cổng duyệt Spec bằng chat thường.
3. `plan`: Chuyển Spec thành Plan có `Cần:`, `CONTRACT-DELTA:` và `Ownership Map`, chạy `verify-plan` & `check-wave` trước khi trình cổng duyệt Plan + chế độ Swarm.
4. `implement` (`subagent` + Antigravity Swarm): Triển khai song song qua `tdq team` + worker giữ ấm trên nhánh cô lập (`workspace:"branch"`), hoàn tất đồng bộ Python <-> Rust <-> Plugin <-> Master Registry.
5. `qc` (`full`) -> `report`: Kiểm định trọn bộ DoD `Q1..Qn` + suite Python/Rust + `smoke-e2e` + `tdq archify status`, lập báo cáo + Archify HTML trước khi trình cổng commit.
