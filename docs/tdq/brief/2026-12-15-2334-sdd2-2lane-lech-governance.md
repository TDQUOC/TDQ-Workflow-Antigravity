# BRIEF — Nâng cấp SDD 2.0 Quản trị Lệch Spec 2 Làn & Backup Hub Cô lập

Ngày: 2026-12-15 · Slug: 2026-12-15-2334-sdd2-2lane-lech-governance · Lane: full · Work kind: build · Domain: code-build · Persona: Principal Product & Software Engineer
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> Yêu cầu #66: "okay tôi muốn mở request phân tích và tổng hợp kĩ tại sao hay bị lỗi lệch spec như này và cần cho tôi biết nguyên nhân và đề xuất sửa để chỉ cần duyệt lệch spec với những cái thật sự lệch như đợt trên thấy báo thật sự chỉ có 2 mục lệch còn lại thì ko phải mà vẫn bị list ra rất nhiều"
> Yêu cầu #67: "1a 2a 3 đúng nhưng ý tôi là với log hoặc test file QC thì ko gây báo lỗi lệch spec chỉ warning thôi, còn lệch spec thật thì vẫn phải báo 4 auto commit backup và tự động đẩy mục đó lên danh sách lệch thật để duyệt ở cuối"
> Yêu cầu #71: "okay commit và mở request thực thi nâng cấp full đề xuất giúp tôi"
> Phản hồi chốt Vòng 1: `1a 2a 3 đúng 4a`
> Bổ sung tại cổng Spec: "bổ sung thêm một yêu cầu nhỏ là trong quá trình implement khi tick plan thì nên báo đã làm xong bao nhiêu task/ tổng task ví dụ đã xong 5/7 task , đợt này phân thêm 2 task,..."

- **Mục tiêu:** Hiện thực hóa trọn gói bản thiết kế Quản trị Lệch Spec 2 Làn & Backup Hub Cô lập (`SDD 2.0`) nhằm triệt tiêu nhiễu hành chính phạm vi (`39/41 = 95.1%` mục `--kind scope` trên `3` đợt `build` hậu-`SDD2_MOC`), giữ nguyên kỷ luật Fail-Closed cho lệch thật (`metric`/`behavior`/`gate`/tệp lõi `CORE_HUB_FILES` ngoài `Chạm:`), bổ sung sao lưu git cô lập (`GIT_INDEX_FILE` + `refs/tdq-backups/...`) + hoàn tác 1 tệp `lech bac`, tiền kiểm khô `Test:` lúc `plan --check-all`, đóng băng `fallback_cmd_sha256` cho `tdq verify --waiver` (vẫn cấm `--cmd` và ghi `fallback_receipt` đúng chuẩn Single-Writer `K-2`), phát xung `[TDQ:PROGRESS]` khi tick plan trong lúc thực thi/QC (`đã xong X/Y task, đợt này phân/mở thêm N task, còn lại Z task`), và đóng gói đủ `4/4` nhị phân Rust đa HĐH kèm kiểm thử thực địa macOS + Tailscale Linux (`100.67.252.79`) + Windows (`100.70.184.78`).
- **Ràng buộc cứng:** Giữ nguyên `schema_version = 6` (`state.json`) và `K-1..K-5`; giữ `PreToolUse <= 15 ms` (không gọi git trong hook); dùng `id` số nguyên trên `lech_spec`; gọi `resolve_rel_within_workspace` trước bước kiểm tra `..`; giữ lệnh cấm `--cmd` ở `tdq verify`; dừng tại nhánh `feat/` sau khi `QC Ultra` đạt (`4A`), chỉ merge/bump/cập nhật local/push khi người dùng duyệt ở báo cáo cuối.

## Hiểu & kiến thức
- Touch table (đối chiếu từ `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md` + kiểm toán kiến trúc `K-1..K-5`):

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| Đợt 1: `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{guards,mod,swarm_scope,v2_policy}.rs` | `Grep` + `LSP` + đọc trực tiếp | Bộ phân loại 4 tầng (`Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2b/2c/2d -> Tier 4`), mở rộng `39` `CORE_HUB_FILES` + glob `*`/`**`, bảo vệ `scope-warnings.jsonl` cả trong hook/shell, phân tách `PreToolUse` (`implement \| qc`) vs `git_diff` (`implement \| qc \| report`), xung `[TDQ:PROGRESS]` khi tick plan & nối `inject_steps` không ghi đè, giữ `<= 15 ms` |
| Đợt 2 (State/Gates/Lifecycle): `hooks/rust/tdq-dispatch/src/cli/state_cmd/{lifecycle,gates,schema}.rs` & `scripts/tdq_{state_lifecycle,state_gates,state_io,state_render}.py` | `Grep` + `LSP` + đọc trực tiếp | Ghi `scope-warnings.jsonl` (schema 9 khóa), CLI `hub-backup` (`GIT_INDEX_FILE`), `lech add` (`--kind hub_scope`, `--ledger-id`, `--waiver-kind`), `lech bac` (`#[cfg(unix)]`/NTFS mode, unlink idempotent, xóa toàn ledger khi Hub vs targeted khi phi-Hub, hạ `qc`/`report` -> `implement`), parity `format_plan_tick_progress_note`, giữ `schema_version = 6`, cổng `check_report_ledger_gate` 4 điều kiện |
| Đợt 2 (Plan/Verify/Approve): `hooks/rust/tdq-dispatch/src/cli/{plan_cmd,verify_cmd}.rs`, `cli/state_cmd/approve.rs`, `scripts/tdq_{plan_scaffold,state_gates,verify}.py` | `Grep` + `LSP` + đọc trực tiếp | Thêm `extract_plan_dry_check_entries`, `pub strip_env_and_uv_prefix`, `split_safe_and_subcommands`, cờ Python (`-B/-X/-u/-E/-s/-O`), bắt `--files` khác rỗng (`tdq_meta_gate.py`), sàn `R14`, `extract_paths_from_scope_line`, niêm phong `fallback_cmd` + `fallback_cmd_sha256` trong `entry_core_value` & `verify_ledger_against_state_and_plan`, ghi `fallback_receipt` vào `spec-ledger` qua `tdq verify --waiver` |
| Đợt 3 (Tests, Doctrine, Mirrors, Archify, Multi-OS): `tests/test_sdd2_2lane_classification.py`, `tests/test_sdd2_p1_ledger.py`, `hooks/rust/tdq-dispatch/src/{cli/state_cmd,events/pre_tool_use}/tests.rs`, `skills/tdq-deep/references/build-quality.md`, `plugins/tdq-workflow-agy/`, `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `docs/architecture/`, `tools/build_agy_plugin.py` | Đọc trực tiếp + kế hoạch kiểm định | Bổ sung bộ test chống giả mạo, rollback cô lập & parity `[TDQ:PROGRESS]` (bao gồm tệp Hub mới & `100755` NTFS mode), thêm quy tắc báo tiến độ trực tiếp khi tick plan vào `build-quality.md` (`<= 3,500` tok, `i18n_check.py` sạch) + đồng bộ script (`2` bề mặt) + bundle (`6` bề mặt) & Master Registry Archify, build + kiểm chứng `4/4` nhị phân Rust & smoke trên macOS + Tailscale Linux (`100.67.252.79`) / Windows (`100.70.184.78`) |

- **Thiết kế đã chốt:** Triển khai đầy đủ 3 đợt trong `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md` (đã qua phản biện `QC1.1` đạt `0 CRIT/HIGH/MED`) cùng các bổ sung kiểm toán kiến trúc trước Spec (`38` Hubs, `K-2` `fallback_receipt` trên `spec-ledger`, bảo vệ `scope-warnings.jsonl` tại `swarm_scope.rs`/`v2_policy.rs`) và chứng cứ RCA tại `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md`.

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | `NỀN` | Điều phối quy trình SDD 2.0 `analyze -> spec -> plan -> implement -> qc -> report` |
| `tdq-spec` | `plugin:tdq-workflow-agy` | `NỀN` | Soạn Spec `§1..§7` chuẩn `R14/R16/R18/R19/R20` và xem trước Archify BA |
| `tdq-plan` | `plugin:tdq-workflow-agy` | `NỀN` | Chuyển đổi 1-1 `§1c` thành Plan chia wave và tiền kiểm khô |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Chạy `QC-CODE` mức `ultra`, xuất Dual-Surface HTML và trình bày `TDQ-PRES` |
| `tdq-setup` | `plugin:tdq-workflow-agy` | `NỀN` | Tham chiếu chuẩn kiểm tra công cụ/LSP và đóng gói trên máy |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | `DÙNG` | Kiểm tra Archify HTML preview & báo cáo trực quan khi cần |
| `inspect-in-devtools` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — chỉ mở kiểm tra tương tác DevTools UI khi có lỗi layout trình duyệt |
| `swarm`, `swarm_pane`, `swarm_monitor`, `swarm_narrator` | `builtin` | `KHÔNG` | `khác lĩnh vực` — người dùng không yêu cầu `/swarm`; thực thi trực tiếp trên luồng chính và subagent chuẩn |
| `a11y-debugging`, `cookie-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`, `troubleshooting` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — nâng cấp lõi CLI/hook/lập lịch kiểm chứng, không phải ứng dụng web frontend |
| `google-antigravity-sdk` | `plugin:google-antigravity-sdk` | `KHÔNG` | `khác lĩnh vực` — không dùng Python ADK |
| `agy-customizations`, `antigravity-guide`, `automation`, `conversations`, `generative_ui`, `mcp-app-development`, `migrate-agent-settings`, `migrate-workflows`, `permissioned-github`, `plugin`, `run-workflow`, `ui-plugin-navigation` | `builtin` | `KHÔNG` | `khác lĩnh vực` — không nằm trong phạm vi nâng cấp bộ lọc `lech_spec`, `hub-backup` và `verify --waiver` |

### Phạm vi đã chốt
- B3 & Archetype (`L3`, `A3 pipeline-cli`):
  - **Bucket 1 — Core Ask (`Now`):** Phân tách rạch ròi 2 làn (`scope_audit_warnings` phi-chặn vào `scope-warnings.jsonl` cho log sạch, test QC chuẩn cấu trúc, tệp dẫn xuất SSOT xác thực, sửa lỗi không chạm Hub dưới `## QC vòng N` vs `lech_spec` chặn duyệt cho lệch `metric`/`behavior`/`gate` và chạm `CORE_HUB_FILES` ngoài `Chạm:`), kèm auto-backup `hub-backup` + hoàn tác `lech bac`.
  - **Bucket 2 — MVP+ Recommended (`Now`):** Mở rộng `39` `CORE_HUB_FILES` (đủ cả `pre_tool_use/mod.rs`, `stop_streak.rs`, `spec_cmd.rs`, `tdq_team.py`, `tdq_spec_sync.py` từ Hiến chương `docs/kien-truc.md`) + matcher glob `*`/`**`, 7 lớp chống giả mạo (`A1..A7`) đánh giá theo thứ tự `Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2b/2c/2d -> Tier 4`, bảo vệ `scope-warnings.jsonl` cả ở `swarm_scope.rs` và `v2_policy.rs`, `plan --check-all` tiền kiểm khô lệnh `Test:` & bắt đường dẫn gốc (`install.py`), đóng băng `fallback_cmd_sha256` ở `approve plan` + `tdq verify --waiver` ghi `fallback_receipt` vào `spec-ledger` (tuân `K-2`) + đối soát 4 điều kiện tại `check_report_ledger_gate`, xung `[TDQ:PROGRESS]` trực tiếp khi tick plan (`đã xong X/Y task, đợt này phân/mở thêm N task, còn lại Z task`, `# i18n-allow`) + cập nhật `build-quality.md` (`K-4`), build đủ `4/4` nhị phân Rust & smoke macOS + Tailscale Linux (`100.67.252.79`) + Windows (`100.70.184.78`).
  - **Bucket 3 — Deferred & Traps (`Later / Mitigated`):** Chặn giả mạo `*test*` trong `scripts/`/`src/` (`is_test_rel_path`), `.LOG`/`.sh` trên Linux lọt Tier 1, sửa tay SSOT ở `qc`, mở cửa RCE `--cmd` trên `tdq verify`, chạm symlink/file bí mật khi `hub-backup`, và trễ `PreToolUse > 15 ms`; chưa tự động hóa `merge -> bump version -> push` (giữ ở chốt `4A`).
- **Mặt CHỌN:** Triển khai trọn gói cả 3 đợt (`1A`) cùng báo tiến độ `[TDQ:PROGRESS]` khi tick plan, test đầy đủ local macOS + live smoke Linux (`100.67.252.79`) & Windows (`100.70.184.78`) có fallback an toàn nếu node vắng mặt (`2A`), giữ 3 giả định kỹ thuật `3a/3b/3c` (`3 đúng`), và dừng ở nhánh `feat/` sau `QC Ultra` PASS (`4A`).
- **Mặt LOẠI:** Không dùng `swarm`; không đổi `schema_version = 6` sang v7; không đổi `id` số nguyên của `lech_spec` sang chuỗi; không để `tdq verify` ghi trực tiếp `state.json` (giữ `K-2`); không chạy `git add -A` hay `git checkout`/`git reset --hard` khi hoàn tác 1 tệp; không mở lại `--cmd` tự do trên `tdq verify`; không tự ý merge/bump/push khi chưa có xác nhận cuối.
- **Bối cảnh:** Kho mã `TDQ Workflow v2.8.1` (`dev` tại `a78e594`) với bản thiết kế chi tiết đã kiểm định tại `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md`.
- **Mức đầu tư suy ra:** `đầy đủ` (`muc_qc=ultra`) — vì thay đổi trực tiếp `PreToolUse` guard, cổng `spec-ledger`/`state_cmd`, quy trình git backup/rollback và bản build `4/4` HĐH.

### Giả định & Bẫy
- **Giả định 1 (đã xác nhận — `3a`):** Giữ `schema_version = 6` trên `docs/tdq/state.json`; lưu dòng cảnh báo `scope_audit_warnings` vào `docs/tdq/artifacts/<slug>/scope-warnings.jsonl` (được bảo vệ ở Tier 0 trong `storage.rs`, `swarm_scope.rs` và `v2_policy.rs`) và chỉ thêm trường đếm tùy chọn `#[serde(default)] scope_audit_warnings_count`.
- **Giả định 2 (đã xác nhận — `3b`):** Giữ nguyên `id` kiểu số nguyên (`u64`/`int`) cho toàn bộ mục `lech_spec` (kể cả `hub_scope`, tương thích `tdq_state_lifecycle.py:909`) và chạy `resolve_rel_within_workspace` TRƯỚC khi chặn `..` thoát kho để `./src/../src/a.py` (`tests/test_sdd2_p1_ledger.py:502-503`) vẫn `allow`.
- **Giả định 3 (đã xác nhận — `3c` & `K-2`):** Giữ nguyên lệnh cấm `--cmd` trên `tdq verify`; chỉ cho phép `tdq verify <entry.id> --waiver <id>` chạy chính `entry.fallback_cmd` khớp `fallback_cmd_sha256` đã niêm phong trong `entry_core_value` lúc `approve plan`, và ghi `fallback_receipt` vào `SpecLedgerEntry` của `spec-ledger-<slug>.json` (không ghi thẳng `state.json`).
- **Bẫy kỹ thuật cần phòng thủ:**
  - `PreToolUse <= 15 ms` (`K-3`): hook không được gọi tiến trình `git`, chỉ tra cứu O(1) và yêu cầu chạy `tdq state lech hub-backup`.
  - Mất bit `100755` trên NTFS Windows & `.LOG`/`.sh` hoa trên Linux: `hub-backup` ưu tiên đọc mode từ `git ls-files -s`; `lech bac` dùng `#[cfg(unix)] PermissionsExt::from_mode` trên Unix và cập nhật mode index trên Windows; Tier 2a ép `.to_ascii_lowercase()` trên cả Linux.
  - `*/tests.rs` không tự chứa `#[cfg(test)]`: phải lọc bỏ comment `//` và `/* */` ở `mod.rs` anh em trước khi kiểm `#[cfg(test)] mod tests;` và cấm `pub` runtime exports trong `tests.rs`.
  - Trường hợp `snap.is_none()` (kho kiểm thử tạm không có `.git`): `check_report_ledger_gate` đối chiếu `rec_head == ""` và bỏ qua diff snapshot khớp `entry_diff_valid`.
  - Máy Tailscale Windows/Linux offline lúc chạy thực địa (`2A`): chạy kiểm chứng đầy đủ trên macOS trước, kết nối thực địa Linux/Windows nếu SSH online, và ghi nhận rõ trạng thái `PASS` hoặc lùi an toàn theo `2A` nếu node đích không phản hồi.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Kế thừa `14` nguồn SOTA `HTTP 200` + đối chiếu 36 bằng chứng `[Verified]` từ `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md` |
| Interview | CÓ | Hoàn tất Vòng 1 bằng bảng Markdown thuần trong chat (`"1a 2a 3 đúng 4a"`) chốt trọn phạm vi 3 đợt, test đa HĐH, 3 giả định kỹ thuật và chốt dừng `4A` |
| PRE-SPEC-UX-AUDIT | CÓ | Chạy `tdq-reviewer` mức `ultra` phản biện Spec `§1c`, `§2b`, `R14/R20` và hàng rào bảo mật trước khi xuất Archify preview |
| QC độc lập (agent) | CÓ | `muc_qc=ultra` — chạy kiểm thử độc lập `tdq-qc-tester` + `tdq-reviewer` qua hai phía Rust/Python và `4/4` OS build trước báo cáo |

## Hỏi đáp
- Round 1 (`2026-12-15T23:34:00+07:00`):
  - Q1 Phạm vi thực thi (`1A` trọn gói 3 đợt vs `1B` chỉ đợt 1–2) -> User chọn **`1A`** (triển khai cả 3 đợt: phân loại 4 tầng + `39` Hubs + 7 lớp chống giả mạo; CLI `hub-backup` + `lech bac` + `plan --check-all` + `--waiver` ledger; test mới + rebuild `4/4` OS binary).
  - Q2 Phạm vi kiểm chứng đa HĐH (`2A` macOS + Tailscale Windows/Linux thực tế vs `2B` chỉ macOS + giả lập) -> User chọn **`2A`** (test đầy đủ macOS + chạy live smoke trên Linux `100.67.252.79` & Windows `100.70.184.78`, lùi an toàn nếu node offline).
  - Q3 Xác nhận 3 giả định kỹ thuật (`3a` giữ `schema_version = 6` + `scope-warnings.jsonl`; `3b` giữ `id` số nguyên + `resolve_rel_within_workspace` trước khi chặn `..` thoát kho; `3c` giữ cấm `--cmd`, chỉ mở `--waiver` khớp `fallback_cmd_sha256` đóng băng lúc `approve plan`) -> User xác nhận **`đúng`**.
  - Q4 Điểm dừng bàn giao sau QC Ultra (`4A` dừng ở nhánh `feat/` chờ duyệt báo cáo + HTML vs `4B` tự động merge + bump + update local + push) -> User chọn **`4A`**.
- Bổ sung tại cổng Spec (`2026-12-16T00:02:38+07:00`):
  - User yêu cầu bổ sung hiển thị tiến độ khi tick plan trong lúc `implement` (ví dụ `đã xong 5/7 task, đợt này phân thêm 2 task, còn lại ...`) -> Đưa thành **`M7` / `Q7`** trong Spec v1.1 (`[TDQ:PROGRESS]` trong Rust `PreToolUse` khi tick plan đổi trạng thái + nối `inject_steps` không ghi đè ở `pre_tool_use/mod.rs` + parity `format_plan_tick_progress_note` ở `scripts/tdq_state_render.py` + 1 quy tắc tiếng Anh ngắn gọn tại `skills/tdq-deep/references/build-quality.md`, không gián đoạn luồng E2E 1 lượt).
