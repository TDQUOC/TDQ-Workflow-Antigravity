# SPEC — Nâng cấp Độ song song Wave/Swarm & Tăng tốc Điều phối `TDQ-Workflow` (P0 + P1)

Ngày: 2026-12-04 · Bản: 1.0 · Brief: ../brief/2026-12-04-1041-tdq-wave-parallelism-upgrade.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại bộ điều phối đa tác tử chia việc theo từng đợt cứng và giữ lại nhiều việc chỉ sửa tài liệu. Ngoài ra hệ thống còn khóa chéo tệp chỉ đọc và phải hủy rồi dựng lại tác tử qua từng lượt. Đợt nâng cấp này mở khóa các nút nghẽn bằng hàng đợi sẵn sàng sáu luồng, kiểm tra xung đột theo ký hiệu công khai và giữ tác tử ấm. Nhờ đó các nhánh độc lập chạy gối đầu nhanh hơn rõ rệt mà vẫn bảo toàn an toàn hợp nhất git.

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
- **Mục tiêu:** Loại bỏ các điểm nghẽn cấu trúc trong bộ điều phối đội tác tử và kiểm soát bảng tin nhằm nâng độ song song thực thi liên tục tới sáu luồng an toàn, giảm thời gian chờ giữa các đợt và giảm tỷ lệ tác tử bị đóng ngang chừng.
- **Trong phạm vi:**
  - Chuyển bộ điều phối đợt từ barie cứng sang hàng đợi sẵn sàng theo đồ thị phụ thuộc, tự nạp khe trống ngay khi có nhánh hoàn tất và nâng giới hạn song song mặc định từ bốn lên sáu luồng có thể cấu hình.
  - Cho phép giao cho tác tử con các việc chỉ sửa tài liệu văn bản không chứa mã thực thi, đồng thời giữ nguyên cơ chế bảo vệ tuyệt đối với tệp quy tắc lõi, cấu hình hệ thống, bộ lọc kiểm soát và mã nguồn chạy được.
  - Thu hẹp phát hiện va chạm phụ thuộc chéo từ mức đọc mô đun sang mức ký hiệu công khai thay đổi, đi kèm quy trình chốt hợp đồng giao tiếp sớm khi lập kế hoạch.
  - Tự động tái sử dụng kết quả kiểm thử vừa đạt của đúng trạng thái nhánh trước khi gộp để tránh chạy lặp vô ích, đồng thời bổ sung tùy chọn tái sử dụng vùng làm việc đã được dọn sạch nghiêm ngặt.
  - Sửa bộ lọc kiểm soát vùng làm việc để phân biệt đúng đường dẫn có sẵn với hướng dẫn chung của bảng tin đa tác tử, giữ tác tử ở trạng thái ngủ chờ miễn phí và chuyển sang bàn giao ngang hàng trước khi gộp nhánh.
- **NGOÀI phạm vi:**
  - Các cải tiến thuộc giai đoạn ba gồm gộp nhánh theo lô suy đoán có tách lỗi, cân chỉnh lại mô hình tính điểm ước lượng thời gian và nhánh phân luồng tác vụ đọc diện rộng tách biệt bảng tin.
  - Mọi thay đổi phá vỡ cấu trúc dữ liệu trạng thái hoặc sổ vùng làm việc hiện hành, bao gồm việc nâng cấp phiên bản lược đồ trạng thái, thêm chế độ thi hành mới hay đổi cấu trúc bảy trường sổ vùng làm việc.
  - Mọi nới lỏng an toàn mặc định như tự ý giao tệp thực thi hoặc tệp quy tắc gốc, tự động bật tái sử dụng vùng làm việc khi chưa chọn cờ cho phép, bỏ qua bước tẩy sạch trước tái cấp hay mở chế độ chia sẻ thư mục chung cho nhiều người cùng sửa.
  - Các thao tác nâng số phiên bản phát hành, đóng gói cài đặt cho đa hệ điều hành hoặc đẩy mã nguồn lên kho lưu trữ từ xa trong phạm vi yêu cầu này.
  - Phình dung lượng phần ngữ cảnh luôn nạp và tệp quy tắc chung vượt ngưỡng quy định, tăng thêm kỹ năng vượt giới hạn năm gói sẵn có hoặc thêm sự kiện lọc mới.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Kế thừa đầy đủ bằng chứng lịch sử đa máy, nghiên cứu SOTA và kết quả mô phỏng rời rạc `M0..M4` từ báo cáo RCA `2026-12-03-2228-swarm-wave-parallelism-rca` đã duyệt (`e20d1062`) |
| Interview | CÓ | Đã hoàn tất vòng phỏng vấn `ask_question` 4 trục (`A1..A4`) ở pha `analyze` để chốt phạm vi `P0 + P1`, chính sách an toàn mặc định, bật Antigravity Swarm và mức QC `full` |
| QC độc lập (agent) | CÓ | Người dùng chốt `muc_qc = full` tại `A4` và bật Antigravity Swarm: chạy trọn bộ kiểm thử Python & Rust, `smoke-e2e --changed`, rà soát độc lập `qc-tester` / `redteam-reviewer` (`inherit`) và `tdq archify status` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Khối cấu hình `"team"` đa tầng & Parity Python ↔ Rust | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py` (`-> scripts/tdq_config.py`), `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | Thêm mục `team`: `max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`; hỗ trợ env `TDQ_MAX_PARALLEL_BRANCHES` (clamp `[1, 16]`), `TDQ_ALLOW_DOC_ONLY_FILE_LUAT`, `TDQ_TCAS_MODE`, `TDQ_REUSE_CHECK_CACHE`; `tdq config show --json` Python & Rust khớp 100% và fail-closed kèm cảnh báo `TDQ_LOG` |
| 2 | Đấu nối `dispatch_ready_waves` & Lập lịch hàng đợi sẵn sàng (`cap=6`) | `plugins/tdq-workflow-agy/scripts/tdq_team.py` (`-> scripts/tdq_team.py`), `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` | `lenh_cum` / `cmd_wave` dùng hàng đợi DAG sẵn sàng (`dispatch_ready_waves` / `build_prereqs` + `tdq_config` cap `6`) thay thế barie phase khi có `Cần:`, tự nạp bù khe trống khi tác tử xong sớm; bảo toàn fallback phase-order khi kế hoạch không khai `Cần:`; LSP ghi nhận `dispatch_ready_waves` có caller sản xuất |
| 3 | Nới `file-luat` an toàn cho task 100% tài liệu | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` | `quyet_dinh_task` / `assign` chuyển sang `"giao"` khi `allow_doc_only_file_luat=true` và 100% path trong `Chạm:` có đuôi `.md`/`.txt`, không nằm dưới `hooks/`, và tên tệp không phải `AGENTS.md`/`CLAUDE.md`; mọi file `.py`/`.rs`/`.ts`/`.js`/`.ps1`/`.sh`/config/`hooks/`/`AGENTS.md` vẫn giữ `tu_lam` (`file-luat`) |
| 4 | TCAS mức ký hiệu công khai & Hợp đồng (`CONTRACT-DELTA` / `Produces` / `Consumes`) | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` | Khi `tcas_mode="symbol"`, trùng file `Chạm:` luôn xung đột; import Python/Rust thuần túy không tự khóa chéo trừ khi giao nhau với ký hiệu được xuất/thay đổi trong `CONTRACT-DELTA:`/`Produces:` hoặc `tcas_mode="import"` được chọn; chữ ký cũ 3 tham số `detect_tcas_collision(a, b, root)` vẫn tương thích 100% |
| 5 | Contract-First & Chuẩn hóa mẫu Plan đa đợt | `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` (`-> scripts/tdq_plan_scaffold.py`), `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md` (`-> skills/...`) | `check_wave` Python & Rust đồng bộ chế độ `tcas_mode="symbol"` và cảnh báo task nội bộ phase thiếu `Cần:` rõ ràng khi chia `CONTRACT-DELTA:`; `plan-template.md` chuẩn hóa Contract-First đầu sóng và hướng dẫn ghi `Cần:` xuyên phase cho `tdq bench mo-phong` |
| 6 | Bộ nhớ đệm kết quả `check -> merge` chống chạy `Test:` lặp | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` | `lenh_kiem`/`cmd_check` ghi phiếu xác thực nguyên tử tại `.tdq-runtime/team-check-cache/<slug>.json` (bọc sidecar lock NTFS); `lenh_hop`/`cmd_merge` tái sử dụng kết quả PASS khi sạch working tree, đúng `task_head_sha` sau rebase, đúng `integration_tip_sha`, đúng `test_cmd_sha` và trong TTL `3600s`; tự vô hiệu khi rebase đổi SHA, có commit mới hoặc `reuse_check_cache=false` |
| 7 | Cơ chế Worktree Pool opt-in (`--reuse`) | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` | `open <task> --reuse` nhận khe sạch từ `<worktree_root>/_pool/` (chuyển sang nhánh task mới ở `tich_hop`); `merge <task> --reuse` sau khi merge `--no-ff` kiểm tra sạch + không sót file ignored quý hiếm, `git reset --hard && git clean -fd` và trả khe về `_pool/` thay vì xóa; `sweep --clean` / `clean` dọn cả `_pool/`; giữ nguyên 100% 7 trường `TRUONG` trong `docs/tdq/worktrees.json` (`SCHEMA_VERSION=1`) |
| 8 | Sửa `pre_tool_use.rs` `WORKTREE:` + Tài liệu Swarm ấm & `ROW_IMPL_SUBAGENT` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1719-1725`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md` (`-> skills/...`), `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` | Hook chỉ ghi đè `Workspace="inherit"` khi prompt chứa dòng trường `WORKTREE:` trỏ tới đường dẫn worktree ngoài có thật (hỗ trợ cả `Workspace` lẫn `workspace`), giữ nguyên `workspace:"branch"` của `swarm add` khi không dùng worktree ngoài và tiếp tục chặn `share`; cập nhật `swarm-orchestration.md`, `build-quality.md`, `ROW_IMPL_SUBAGENT` cho trần `6`, giữ worker `waiting`, P2P `#seq`, `@author -> @verifier -> @integrator` và `--reuse` |
| 9 | Biên dịch nhị phân Rust, Đồng bộ Plugin, Unit/Parity Tests & Master Registry | `bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `tests/test_*.py`, `docs/tdq/models/registry/**`, `docs/architecture/**` | `cargo test --locked` PASS, `pytest` trọn bộ PASS (cập nhật các test cũ neo cứng `cap=4` và bổ sung test red->green cho mọi mục #1–#8), `sync_plugin_scripts.py --check` = `0 drift`, `i18n_check.py` = `0` lỗi trên file mới/sửa, `AGENTS.md <= 2,500 B`, `tdq archify sync-master` & `tdq archify status` = `current` (`0 gaps`, `0 spine_errors`) |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `team-config` | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `plugins/tdq-workflow-agy/scripts/tdq_config.py`, `scripts/tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` | Không (stdlib Python + `serde_json` Rust) | 1, 9 |
| `team-scheduler` | `plugins/tdq-workflow-agy/scripts/tdq_team.py`, `scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` (`life_multi_agent`, `rust_cli_team_ledger`) | `team-config`, `tcas-contract` | 2, 3, 9 |
| `tcas-contract` | `detect_tcas_collision` / `extract_py_imports` trong `tdq_team.py`, `team_cmd.rs`, `tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` | `team-config`, `plan-scaffold` | 4, 9 |
| `plan-scaffold` | `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py`, `scripts/tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` (`life_plan_scaffold_detail`) | `tcas-contract`, `team-scheduler` | 4, 5, 9 |
| `worktree-pool-cache` | `lenh_mo`/`lenh_kiem`/`lenh_hop`/`lenh_soat` trong `tdq_team.py` & `team_cmd.rs` (giữ nguyên `tdq_worktree_registry.py` / `worktree_registry.rs` 7 trường) | `team-config`, `lock.rs` | 6, 7, 9 |
| `pre-tool-hook` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`flow_hooks_gates`) | `state_cmd.rs` (`implement_mode == "subagent"`) | 8, 9 |
| `skills-guidance` | `plugins/tdq-workflow-agy/skills/{tdq-deep,tdq-plan}/references/*`, `skills/...`, `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` | `team-config`, `team-scheduler` (chỉ nhắc CLI, không nhúng code) | 5, 8, 9 |
| `master-registry` | `docs/tdq/models/registry/{index.json,nodes/*.json}`, `docs/architecture/{index.html,manifest.json}`, `tests/test_*.py`, `bin/tdq-dispatch.exe` | Tất cả module trên | 9 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor Lead as Người điều phối
    participant Queue as Hàng đợi sẵn sàng
    participant Writer as Tác tử viết nhánh riêng
    participant Verifier as Người kiểm định ngang hàng
    participant Pool as Kho vùng làm việc sạch
    participant Hook as Bộ lọc an toàn lệnh

    Lead->>Queue: Đọc kế hoạch hợp đồng và cấu hình trần sáu luồng
    Queue-->>Lead: Trả danh sách việc sẵn sàng theo đường găng và ký hiệu công khai
    Lead->>Hook: Mở luồng song song cho tác tử viết trên nhánh cô lập
    Hook-->>Lead: Cho phép nhánh riêng và giữ bảo vệ khi thiếu vùng làm việc ngoài
    alt Bật tái sử dụng vùng làm việc
        Lead->>Pool: Mượn khe làm việc đã tẩy sạch và trỏ sang nhánh mới
    end
    Writer->>Verifier: Báo kết quả qua số bài đăng để kiểm tra độc lập
    Verifier-->>Writer: Gửi phản hồi sửa ngay nếu còn lỗi trong vùng tệp
    Verifier-->>Lead: Xác nhận đạt kiểm thử và ghi nhận trạng thái nhánh sạch
    Lead->>Lead: Bỏ chạy lặp kiểm thử khi trạng thái khớp và gộp nhánh gối đầu
    Lead->>Pool: Tẩy sạch rồi trả khe hoặc giữ tác tử ngủ chờ việc mới
    Queue-->>Lead: Tự nạp ngay việc kế tiếp vào khe vừa trống không chờ cả đợt
```

HTML Trước/Sau bốn tầng theo chuẩn Archify BA là phần biểu diễn kiến trúc chính; bảng dưới tóm tắt nhanh:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cách phát đợt | Đợi cả đợt cũ hoàn tất mới phát đợt sau, giữ gần một nửa việc nhỏ ở điều phối | Hàng đợi sẵn sàng liên tục tới sáu luồng, tự nạp khe trống và cho phép giao việc thuần tài liệu |
| Phát hiện xung đột | Mọi liên kết đọc giữa hai tệp đều bị tính là đụng độ nên bị dồn nối tiếp | Kiểm tra xung đột dựa trên thay đổi ký hiệu công khai và hợp đồng được chốt sớm trước khi viết |
| Vòng đời tác tử & vùng làm việc | Kiểm thử lại hai lần liên tiếp rồi đóng hẳn tác tử và xóa vùng làm việc sau mỗi lượt | Tái sử dụng kết quả kiểm thử vừa xác thực khi đúng trạng thái, mượn khe vùng sạch và giữ tác tử ấm |

## 3. Cách tiếp cận & lý do
- **Chọn:** Triển khai trọn bộ **`P0 + P1`** giữ nguyên tính tương thích lược đồ (`state schema v6`, `worktrees.json` `SCHEMA_VERSION=1`), bật cấu hình động qua `tdq-config.json`, đồng bộ 2 chiều Python (`scripts/`) <-> Rust (`hooks/rust/tdq-dispatch/`) và tách rõ chính sách an toàn mặc định (`allow_doc_only_file_luat=true` chỉ cho `.md`/`.txt` không nằm trong `hooks/`/`AGENTS.md`, Worktree Pool opt-in qua `--reuse`) — Vì:
  1. Dữ liệu mô phỏng trong báo cáo RCA chứng minh **`M4_cap6`** giải phóng song song thực chất (`1.447x` toàn tập, `1.500x` plan hiện đại, `1.68x–2.27x` plan Swarm) trong khi giữ `cap=6` ngay tại điểm gãy tối ưu trước khi xung đột tăng vọt ở `cap >= 8`.
  2. Kế thừa hàm `dispatch_ready_waves` đã có unit test sẵn trong `tdq_team.py` và bảo toàn đường dẫn dự phòng không-`Cần:` giúp không làm gãy 280+ plan hay toàn bộ test hiện hữu.
  3. Giữ `P2` (speculative batch merge, hiệu chỉnh `tdq_bench.py`, offload `run-workflow`) ngoài phạm vi giúp phạm vi build sắc gọn, dễ kiểm soát rủi ro hồi quy và đạt `0` vỡ ngân sách `AGY-Native v2.3.0`.
- **Đã loại:**
  - *Chỉ tăng hằng số `TRAN_SONG_SONG` lên `6` hoặc `8` mà không nối Ready-Queue, nới doc-only `file-luat` và Symbol-TCAS:* mô phỏng `M2_cap6`/`M2_cap8` chứng minh tăng tốc gần như `0%` (`1.074x` vs `1.076x` của `M1`) do nguồn cung task `giao` bị khóa trước khi chạm trần `4`.
  - *Bật Worktree Pool tự động cho mọi lệnh `open`/`merge` không cần `--reuse`:* tiềm ẩn rủi ro sót trạng thái bẩn/tệp `.env` ignored hoặc lệch kỳ vọng của các script/test cũ kiểm tra thư mục worktree bị xóa sau merge.
  - *Gộp gộp lô suy đoán `P2` vào đợt này:* độ phức tạp bisection & rollback làm tăng rủi ro hợp nhất sai trong giai đoạn thay đổi lõi scheduler.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Khung quy trình Deep Path `build` và kiểm định chất lượng mức `full` |
| `swarm` (`native_swarm`) | `builtin` | DÙNG | Chuẩn hóa mẫu giữ worker `waiting`, bàn giao ngang hàng P2P `#seq` trong `swarm-orchestration.md` (đầu ra §2 #8) và chạy Swarm thi công request này |
| `swarm_pane` | `builtin` | DÙNG | Cập nhật hướng dẫn `plan.json` Overview cho đội tác tử giữ ấm và vận hành UI Swarm của request này |
| `run-workflow` | `builtin` | KHÔNG | khác lĩnh vực (thuộc hạng mục `P2` đã loại theo quyết định `A1`) |
| `swarm_monitor`, `swarm_narrator` | `builtin` | KHÔNG | khác lĩnh vực (quy tắc hệ thống cấm coordinator nạp hoặc thay thế Overview) |
| Đã xét `31` skill khác | `builtin` / `plugin` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước 1 — Đọc & hợp nhất cấu hình `"team"` (Python `tdq_config.py` <-> Rust `config_cmd.rs`):**
  1. Thêm khối `team` vào `DEFAULT_CONFIG` & `default_config_value()`: `max_parallel_branches: 6`, `allow_doc_only_file_luat: true`, `tcas_mode: "symbol"` (`"symbol" | "import"`), `reuse_check_cache: true`, `worktree_pool_default: false`.
  2. Hỗ trợ biến môi trường ghi đè theo thứ tự `env > project > plugin > defaults`: `TDQ_MAX_PARALLEL_BRANCHES` (ép int dương, kẹp an toàn vào `[1, 16]`; sai kiểu -> cảnh báo ISO-8601 stderr + rơi về `6`), `TDQ_ALLOW_DOC_ONLY_FILE_LUAT`, `TDQ_REUSE_CHECK_CACHE` (chuẩn hóa bool như `_SECTION_BOOL_KEYS`), và `TDQ_TCAS_MODE` (chỉ nhận `"symbol" | "import"`).
  3. Xuất hàm `resolve_team_config(cwd=None)` trong `tdq_config.py` và helper tương ứng trong `config_cmd.rs` để `tdq_team.py`, `tdq_plan_scaffold.py`, `team_cmd.rs`, `plan_cmd.rs` đọc nhất quán; giữ hằng số module `TRAN_SONG_SONG = 6` làm mặc định khi không truyền cấu hình riêng.
- **Bước 2 — Đấu nối `dispatch_ready_waves` & Slot-Refill (`cap = team.max_parallel_branches`):**
  1. Trong `lenh_cum` (`tdq_team.py`) và `cmd_wave` (`team_cmd.rs`), đọc `cap = resolve_team_config(project)["max_parallel_branches"]`.
  2. Khi kế hoạch có khai `Cần:` rõ ràng (`explicit` deps): giữ nguyên tập điều kiện tiên quyết theo `phu_thuoc` (bỏ barie phase nhân tạo), tính điểm đường găng `b_level`, chuyển các task chưa giao/chưa xong thành mục sẵn sàng qua luồng lọc phụ thuộc & chống va chạm (`dispatch_ready_waves` với `oldest_share`), sau đó cấp tối đa `cap - in_flight` khe (tránh tràn quá `cap` khi tác tử đợt trước đang chạy). Nếu bất kỳ task nào xong sớm (`[x]`), lần gọi `wave`/`cum` kế tiếp lập tức nạp bù task sẵn sàng tiếp theo vào khe trống.
  3. Khi kế hoạch không có `Cần:` nào: bảo toàn 100% fallback `_chia_dot_theo_phase` / `build_prereqs` cũ để không phá vỡ hành vi legacy plan.
- **Bước 3 — Nới `file-luat` an toàn (`quyet_dinh_task` Python <-> Rust):**
  1. Helper thuần `_is_doc_only_luat_path(rel_path)` kiểm tra: chuẩn hóa dấu `/`, không nằm dưới tiền tố `hooks/`, basename viết thường không thuộc `{"agents.md", "claude.md"}`, và phần mở rộng nằm trong `{".md", ".txt"}`.
  2. Trong `quyet_dinh_task`: khi gặp đường dẫn thuộc `TIEN_TO_FILE_LUAT`, nếu `allow_doc_only_file_luat == True` và **tất cả `100%`** đường dẫn trong `task.vung_file` thỏa `_is_doc_only_luat_path`, bỏ qua nhãn giữ `file-luat` và tiếp tục xét giao `"giao"` (dùng `Workspace: branch` hoặc `--reuse`). Nếu lẫn dù chỉ 1 file `.py`, `.rs`, `.ts`, `.js`, `.ps1`, `.sh`, `.json`, `.yaml`, `hooks/**` hay `AGENTS.md`/`CLAUDE.md` -> lập tức giữ `("tu_lam", "file-luat")`.
- **Bước 4 — Symbol-Level TCAS (`detect_tcas_collision` Python <-> Rust):**
  1. Giữ nguyên luật: giao nhau trực tiếp `set(a_files) & set(b_files)` LUÔN trả va chạm `(True, "Direct file collision: ...")`.
  2. Nếu `tcas_mode == "import"` (fallback tắt hoặc test legacy yêu cầu chế độ cũ): giữ hành vi khóa theo mọi `ast.Import` / `ImportFrom` như hiện tại.
  3. Khi `tcas_mode == "symbol"` (mặc định mới) và truyền kèm hợp đồng task (hoặc bản đồ ký hiệu thay đổi trích từ `CONTRACT-DELTA:` / `Produces:` / `Consumes:`): trích xuất tập ký hiệu mà tệp `fb` thật sự import từ module của `fa` (`ast.ImportFrom` lấy `names`, `ast.Import` kết hợp truy cập thuộc tính `alias.attr` nếu phân giải được — nếu dùng `from mod import *` coi như import toàn bộ). Va chạm CHỈ kích hoạt khi giao nhau của `(exported/mutated symbols của task bên sửa module)` với `(imported symbols của task kia)` khác rỗng, hoặc khi `CONTRACT-DELTA:` tuyên bố xóa/đổi chữ ký công khai dùng chung. Nếu cả hai task không đụng ký hiệu công khai nào mà chỉ đọc import sẵn có -> trả `(False, "")`, loại bỏ `27.9%` khóa giả.
  4. Luôn giữ tương thích lời gọi 3 đối số `detect_tcas_collision(a_files, b_files, project_root=".")` bằng các tham số tùy chọn có giá trị mặc định `None`/`"symbol"` (khi không có contract metadata kèm theo trên hai file Python phụ thuộc trực tiếp, giữ suy đoán an toàn hoặc kiểm giao AST public-symbol delta khi có).
- **Bước 5 — Contract-First (`tdq_plan_scaffold.py` <-> `plan_cmd.rs` & `plan-template.md`):**
  1. Cập nhật `check_wave` đồng bộ với `tcas_mode="symbol"` qua `tdq_config` và bổ sung quy tắc kiểm tra Contract-First: nếu một task khai `CONTRACT-DELTA:` làm thay đổi chữ ký hoặc tạo interface dùng bởi task khác cùng wave hoặc sớm hơn, báo lỗi rõ với chỉ dẫn tách wave hoặc bổ sung `Cần:`.
  2. Cập nhật `plan-template.md` nhấn mạnh quy tắc gom contract dùng chung vào một task đầu sóng (`T1.x`), khai `Cần:` xuyên phase cho `tdq team` & `tdq bench`, và chỉ định giữ worker ấm + P2P `author -> verifier -> integrator` khi bật Swarm.
- **Bước 6 — Bộ nhớ đệm `check -> merge` chống chạy `Test:` lặp:**
  1. Trong `lenh_kiem` / `cmd_check`, sau khi kiểm conflict clean và chạy `_kiem_test_cua_task` PASS (Exit 0), tính dấu vân tay `fingerprint = sha256(branch + "|" + task_head_sha + "|" + integration_tip_sha + "|" + normalized_test_cmd)` và ghi nguyên tử vào `.tdq-runtime/team-check-cache/<slug>.json` dưới khóa NTFS `.lock` (tương thích `lock.rs` / `_ntfs_lock`) với `verified_at` UTC epoch và `ttl_sec = 3600`.
  2. Trong `lenh_hop` / `cmd_merge`: chạy `_rebase_len_tich_hop` trước như cũ. Sau rebase, tính lại `task_head_sha` hiện tại của worktree task, `integration_tip_sha` hiện tại, kiểm tra worktree task sạch (`status --porcelain` rỗng) và `reuse_check_cache == true`. Nếu cache tồn tại, cùng fingerprint, chưa quá TTL `3600s` và `rebase` không tạo commit mới (SHA giữ nguyên đúng bản đã `check`), cho phép bỏ qua gọi lại `_kiem_test_cua_task` và in/log dòng rõ ràng `skipping duplicate test (verified check cache <sha8>)`. Ngược lại (rebase thay đổi SHA, có commit mới, working tree bẩn, khác lệnh test, hết hạn hoặc flag tắt) -> **bắt buộc chạy lại `_kiem_test_cua_task`** fail-closed.
- **Bước 7 — Worktree Pool opt-in (`--reuse`):**
  1. Thêm cờ tùy chọn `--reuse` vào parser của `open`, `merge` và hỗ trợ pool trong `sweep --clean`/`clean` trên cả `tdq_team.py` & `team_cmd.rs` (hoặc đọc `team.worktree_pool_default` nếu bật). Mặc định cờ là `False` (an toàn mặc định).
  2. Đường dẫn kho chung: `<worktree_root>/_pool/slot-<i>` và sổ khóa nguyên tử `.tdq-runtime/worktree-pool.json` (cùng `.lock`), KHÔNG thêm cột mới vào `docs/tdq/worktrees.json` (`SCHEMA_VERSION = 1` giữ nguyên 7 trường `TRUONG`).
  3. Khi `open <task> --reuse`: tìm slot trạng thái `free` trong `_pool/`; xác minh thực tế thư mục còn tồn tại là git worktree hợp lệ, sạch 100%, không chứa tệp ignored nhạy cảm (`_file_bo_qua_dang_ke`); nếu đạt -> `git fetch/checkout -B tdq/<slug>/<task> <tich_hop>` + `git reset --hard <tich_hop>` + `git clean -fd`, cập nhật sổ pool thành `in_use` (hoặc liên kết đường dẫn slot đó vào dòng `dong_mo` hợp lệ của `worktrees.json`). Nếu không có slot sạch rảnh -> tạo khe pool mới sạch tinh hoặc fallback `git worktree add` thường.
  4. Khi `merge <task> --reuse`: sau khi merge `--no-ff` thành công vào `tich_hop`, thay vì gọi `git worktree remove`, xác minh worktree sạch và không có ignored file quan trọng, tách `HEAD --detach` tại `<tich_hop>`, chạy `git reset --hard && git clean -fd`, xóa nhánh `tdq/<slug>/<task>` nếu đã merge, và chuyển slot về `free` trong pool + đóng dòng trong `worktrees.json` (`dong_dong`) để cổng `phase=qc` không bị chặn!
  5. Khi `sweep --clean` / `clean`: dọn các slot `free` hết hạn hoặc toàn bộ `_pool/` khi kết thúc request và chạy `git worktree prune`.
- **Bước 8 — Sửa `pre_tool_use.rs:1719-1725` (`WORKTREE:`):**
  1. Thay kiểm tra thô `prompt.contains("WORKTREE:")` bằng parser kiểm tra từng dòng: chỉ khớp khi tồn tại dòng dạng `^WORKTREE:\s*(.+)$` có giá trị KHÔNG rỗng và KHÔNG bắt đầu bằng `(no_worktree` hay `(none` (tức thật sự có đường dẫn worktree cô lập được `tdq team packet` hoặc điều phối gắn vào).
  2. Hỗ trợ chuẩn hóa khóa cả `"Workspace"` (cho `invoke_subagent`) lẫn `"workspace"` (cho `swarm{action:"add"}`) để tránh bỏ sót case chữ hoa/thường: nếu thật sự có đường dẫn `WORKTREE:` hợp lệ và tác tử truyền `branch`/`share` -> giữ hành vi `HostKind::Agy` ghi đè `"inherit"` (trên host khác trả block); nếu **không** có dòng đường dẫn `WORKTREE:` thực, **tuyệt đối không ghi đè** `workspace:"branch"` trên `swarm add` (vẫn chặn `workspace:"share"` cho writer theo chính sách an toàn!).
- **Độ phức tạp:**
  - Lập lịch hàng đợi sẵn sàng & `b_level`: Time $O(V + E + W \cdot V)$ với $V \le 100$ task, $E$ số cạnh `Cần:`, $W$ số đợt.
  - Symbol-TCAS & hợp đồng: Time $O(F \cdot L + S)$ trên số tệp chạm $F$ và dòng AST $L$ (tuyến tính trên tệp Python/Rust được chạm), Space $O(S)$ cho tập ký hiệu.
  - Tra cache `check -> merge` và mượn slot Worktree Pool: Time $O(1)$ hash lookup (SHA + epoch) + $O(1)$ git worktree reuse (~`0.1s` thay cho checkout mới toàn cây).
- **Ca góc hiểm:**
  - *Chu kỳ phụ thuộc `Cần:` hoặc sai config `max_parallel_branches <= 0` / chữ rác:* cắt chu kỳ có log `chia-dot -> cut the dependency cycle` tương tự hiện hữu; giá trị config sai hoặc âm bị từ chối kèm log ISO-8601 `stderr` và rơi về mặc định an toàn (`6`).
  - *Rebase trước merge làm đổi cây mã dù `check` vừa chạy trước đó:* SHA nhánh sau rebase thay đổi -> cache `check` miss 100% -> bắt buộc chạy lại `Test:` mới trên mã đã rebase trước khi `merge --no-ff`.
  - *Worktree trong `_pool/` còn sót tệp `.env`, key cá nhân (ignored không nằm trong `RAC_SINH_LAI`) hoặc khóa NTFS Windows:* `_file_bo_qua_dang_ke` / `_khoa_khong` chặn tái cấp/tẩy trắng slot hỏng, đánh dấu slot quarantined hoặc xóa an toàn và tạo khe mới để không bao giờ mất dữ liệu cá nhân hay trộn lẫn ngữ cảnh task.
  - *Đường dẫn `Chạm:` lẫn 1 tệp `.md` với 1 tệp `.py`/hook hoặc `AGENTS.md`:* hàm `_is_doc_only_luat_path` kiểm tra lượng từ `all(...)`, chỉ cần 1 tệp không đạt lập tức ép `tu_lam` (`file-luat`).
  - *Gọi `swarm{action:"add", workspace:"branch"}` khi prompt chỉ giải thích khái niệm `WORKTREE:` trong đoạn văn hoặc chứa `WORKTREE: (no_worktree ...)`:* parser theo dòng `pre_tool_use.rs` không khớp giả nên giữ nguyên `workspace:"branch"`.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Quy trình cũ giống chuyến phà bốn chỗ buộc chờ chiếc xe cuối cùng cập bến mới mở thanh chắn cho lượt tiếp. Quy trình mới giống trạm cao tốc sáu làn: xe nhẹ đi riêng, xe xong trước nhường ngay làn trống cho xe kế tiếp, không soát vé trùng và luôn giữ sẵn bãi đỗ sạch.
- **Thuật ngữ:**
  - `Hàng đợi sẵn sàng`: danh sách những việc đã xong hết việc tiền quyết nên được đẩy ngay vào khe trống thay vì ngồi chờ toàn bộ các việc không liên quan trong cùng một đợt cũ kết thúc.
  - `Khóa ký hiệu công khai`: cơ chế chỉ coi hai nhánh là xung đột khi một nhánh sửa đúng hàm hoặc hợp đồng dữ liệu mà nhánh kia trực tiếp sử dụng, thay vì chặn oan chỉ vì có dòng nhập thư viện đọc thụ động.
  - `Tái sử dụng tác tử ấm`: giữ những tác tử đã nắm bối cảnh mã nguồn ở trạng thái ngủ chờ miễn phí trên bảng tin chung để giao việc nối tiếp thay vì xóa bỏ rồi khởi tạo lại từ đầu.

## 4. Yêu cầu bắt buộc
- Toàn bộ hàm mới hoặc sửa đổi trong `tdq_config.py`, `tdq_team.py`, `tdq_plan_scaffold.py` và các module Rust (`config_cmd.rs`, `team_cmd.rs`, `plan_cmd.rs`, `pre_tool_use.rs`, `state_cmd.rs`) phải ngắn gọn (`<= 50` LOC/hàm, `Cyclomatic <= 10`, `Cognitive <= 15`), không placeholder/TODO stub, không nuốt lỗi, `encoding="utf-8"`.
- Hệ thống log chẩn đoán chuẩn ISO-8601 ra `stderr` bật mặc định và tắt sạch khi `TDQ_LOG=0`; đầu ra `--json` trên `stdout` sạch 100%.
- Mọi chuỗi trong mã nguồn, comment, docstring và CLI mới ở `plugins/` & `scripts/` viết bằng tiếng Anh theo quy tắc tầng `i18n_check.py` (chỉ gắn `<!-- i18n-allow -->` cho chuỗi tiếng Việt canon bắt buộc trong khung kế hoạch/packet).
- Không để sót tệp `.pyc` hoặc thư mục `__pycache__` trong `plugins/tdq-workflow-agy/` (luôn dùng `PYTHONDONTWRITEBYTECODE=1` và `py -3 -B -X utf8`).
- Đồng bộ 0 lệch giữa bản gốc plugin và thư mục gốc (`sync_plugin_scripts.py`), biên dịch nhị phân Windows `tdq-dispatch.exe` và cập nhật đầy đủ `docs/tdq/models/registry/` qua `tdq archify sync-master`.

## 5. Ràng buộc & rủi ro
Các ràng buộc kiến trúc bắt buộc từ `docs/kien-truc.md`:
- `hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — chạm ở `hooks/rust/tdq-dispatch/src/{cli/team_cmd.rs,cli/config_cmd.rs,cli/plan_cmd.rs,cli/state_cmd.rs,events/pre_tool_use.rs}` và `scripts/{tdq_team.py,tdq_config.py,tdq_plan_scaffold.py,tdq_state.py}` (chỉ chia sẻ hợp đồng JSON qua `tdq-config.json` & `.tdq-runtime/`, tuyệt đối không phụ thuộc chéo ngược).
- `skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill — chạm ở `skills/tdq-deep/references/{swarm-orchestration.md,build-quality.md}` và `skills/tdq-plan/references/plan-template.md`.
- Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI — giữ nguyên schema `v6` (`VALID_MODES = ("main", "subagent", "codex")`).
- `2026-11-29 AGY-Native v2.0.0`: giữ nguyên `AGENTS.md <= 2,500 B` (hiện `2,463 B`), tổng `always-on <= 5,000 B`, cố định `5` plugin skills, `4` agents, `hooks.json <= 5` entries trên `3` events.
- Mô hình 2 nhánh `dev`/`main`: phát triển trọn vẹn trên nhánh `feat/2026-12-04-1041-tdq-wave-parallelism-upgrade` mở từ `dev`; không push hay đóng gói release 3-OS trong yêu cầu này.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Test cũ neo cứng `TRAN_SONG_SONG == 4` hoặc hành vi `file-luat` trên `.md` (`test_tdq_queue.py:23`, `test_team_mode.py:579,828`) | Hồi quy thất bại ngay sau khi đổi mặc định lên `6` và nới doc-only `file-luat` | Cập nhật có kiểm soát 3 assertion test cũ phản ánh chuẩn `cap=6` + thêm test khóa riêng `cap=4` via `TDQ_MAX_PARALLEL_BRANCHES=4` và `allow_doc_only_file_luat=false` |
| Lệch parity giữa 2 bản `tdq_team.py`/`tdq_plan_scaffold.py` (Python) và `team_cmd.rs`/`plan_cmd.rs` (Rust) | Kết quả `assign`, `wave`, `--check-wave`, `check`/`merge` khác nhau khi fallback | Thiết kế từng hàm parity song song (cấu hình, doc-only filter, symbol TCAS, check cache, `--reuse` pool) kèm test parity trực tiếp Rust vs Python (`test_rust_parity_team.py`, `test_rust_parity_timing_config.py`) |
| Rò rỉ tệp ignored nhạy cảm (`.env`, scratch) hoặc khóa NTFS Windows khi tái sử dụng `_pool/` | Mất tệp cá nhân của người dùng hoặc lỗi `Access Denied` trên Windows | Dùng lại nguyên hàm kiểm `RAC_SINH_LAI` / `_file_bo_qua_dang_ke` + sidecar lock `.lock`; hễ phát hiện bất thường thì giữ/xóa slot lỗi an toàn và mở khe mới, không bao giờ ép `clean -fdx` đè file quý hiếm |
| Cache `check -> merge` trả sai PASS sau khi rebase tự động giải quyết xung đột | Hợp nhất mã chưa chạy test sau bước rebase | Ràng buộc khóa cache bằng CẢ `task_head_sha` SAU khi `_rebase_len_tich_hop` chạy xong lẫn `integration_tip_sha`; bất kỳ thay đổi SHA nào sau rebase đều hủy cache và chạy lại `Test:` |
| Binary Rust Linux/macOS trong `bin/` chưa được biên dịch lại cục bộ trên máy Windows | Máy Linux/macOS tạm dùng fallback `tdq-dispatch` cũ trong khi Windows chạy nhị phân mới | Đóng dấu rõ giới hạn build Windows-local trong báo cáo, giữ `tdq-config.json` tương thích ngược để binary cũ vẫn đọc JSON sạch và kiểm chứng đầy đủ bằng bộ Rust test (`cargo test --locked`) lẫn Python |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Cấu hình `"team"` & Parity Python ↔ Rust (`tdq_config.py` ↔ `config_cmd.rs`) | `tdq config show --json` Python & `tdq-dispatch.exe` khớp 100% khóa `team` (`max_parallel_branches=6`, `allow_doc_only_file_luat=true`, `tcas_mode="symbol"`, `reuse_check_cache=true`, `worktree_pool_default=false`), env override & clamp `[1, 16]` đúng; `TDQ_LOG=0` im lặng `stderr`; unit/parity test PASS | Chưa có khóa `team` trong `tdq-config.json`; `TRAN_SONG_SONG=4` hardcode tại `tdq_team.py:101` (`6` refs LSP) & `team_cmd.rs:29` (`3` refs LSP) | Đối chiếu từng khóa trong `DEFAULT_CONFIG`/`default_config_value`, sửa chênh lệch và biên dịch lại `tdq-dispatch.exe` |
| Q2 | Ready-Queue Scheduler (`cap=6`) & Doc-only `file-luat` | `dispatch_ready_waves` có caller sản xuất trong `tdq_team.py` & `cmd_wave` (`team_cmd.rs`) mở khe xuyên phase khi có `Cần:` tối đa `6` nhánh (lấp ngay slot trống); fallback phase-order giữ nguyên khi thiếu `Cần:`; `100%` doc-only `.md`/`.txt` ngoài `hooks/`/`AGENTS.md`/`CLAUDE.md` được `"giao"`, mọi file code/hook/config giữ `tu_lam` (`file-luat`) | `dispatch_ready_waves` có đúng `1` ref LSP (`0` caller sản xuất); lịch sử `61.3%` (`223/364`) giữ `file-luat` với `48.0%` (`308/642`) chỉ sửa tài liệu; `64.1%` wave `1` task | Tách helper lọc doc-only và ready-queue thành hàm thuần nhỏ, vá edge case trên bộ test parity và chạy lại `assign`/`audit`/`wave` |
| Q3 | Symbol-Level TCAS & Contract-First Plan Validation | Hai task không chung file nhưng chỉ import đọc không bị khóa oan; va chạm chỉ nổ khi trùng `CONTRACT-DELTA:`/`Produces:` ký hiệu công khai (gỡ tỷ lệ khóa giả) hoặc `tcas_mode="import"`; `tdq_plan_scaffold.py` & `plan_cmd.rs` `--check-wave` khớp 100% | Import-only AST khóa chéo `615/2,202` (`27.9%`) cặp không va chạm; `check_wave` (`4` refs LSP) & `plan_cmd.rs:1963` vẫn dùng import-level | Giữ nguyên fallback `tcas_mode="import"` cho ca mơ hồ `import *`, thu hẹp luật khớp AST và chạy lại bộ kiểm định scaffolder & hàng đợi |
| Q4 | Cache `check -> merge` & Opt-in Worktree Pool (`--reuse`) | `lenh_hop`/`cmd_merge` bỏ chạy lại `Test:` khi đúng `task_head_sha` post-rebase & `integration_tip_sha` trong TTL `3600s` và **chạy lại 100%** khi SHA đổi/bẩn/hết hạn; `open/merge --reuse` mượn/trả khe sạch dưới `_pool/` không phá 7 trường `docs/tdq/worktrees.json` (`SCHEMA_VERSION=1`), không sót file ignored nhạy cảm và `sweep --clean` dọn sạch trước `phase=qc` | Hiện `lenh_hop` (`1` ref LSP) luôn chạy lại `Test:` lần 2 sau `lenh_kiem`; `0` cơ chế `--reuse` pool; `worktree_registry.rs` khóa `7` trường | Vô hiệu mặc định `reuse_check_cache` hoặc `--reuse` nếu phát hiện race NTFS rồi vá lại khóa atomic và verify độc lập |
| Q5 | Hook `pre_tool_use.rs` `WORKTREE:` + Tài liệu Swarm/Team | Prompt `swarm add` có `workspace:"branch"` KHÔNG bị ép về `"inherit"` khi thiếu dòng `WORKTREE: <path>` thật; trường hợp có `WORKTREE:` thực vẫn ghi đè `"inherit"` (hỗ trợ cả `Workspace`/`workspace`); `share` tiếp tục bị chặn; `swarm-orchestration.md`, `build-quality.md`, `plan-template.md`, `ROW_IMPL_SUBAGENT` cập nhật đủ + `i18n_check.py` `0` lỗi | `pre_tool_use.rs:1720` khớp chuỗi rộng `prompt.contains("WORKTREE:")`; `i18n_check.py` scoped `0 Vietnamese line(s) in 11 file(s)` (full repo scan cũ `25` dòng trong `archify-ba.md` & `tdq_team.py`) | Thu chặt regex dòng `WORKTREE:` kèm unit test Rust ở `hooks/rust/tdq-dispatch`, gắn `<!-- i18n-allow -->` cho chuỗi canon nếu cần |
| Q6 | Ngân sách `AGY-Native v2.3.0`, Sync 0-Drift & Master Registry | `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `5` skills, `4` agents; `sync_plugin_scripts.py --check` = `0 drift`; `skills/` & `tdq-config.json` & `tdq-dispatch.exe` khớp 100% plugin <-> root; `0 .pyc`; `tdq archify status --json` = `current` (`0 coverage_gaps`, `0 spine_errors`) | `AGENTS.md = 2,463 B` (`+37 B` đệm), `sync_plugin_scripts --check = 0 drift`, `archify status = current` (`123/123` files, `0 gaps`, `0 spine_errors`) | Dời chi tiết hướng dẫn vào `skills/*/references/*.md` (`0 B` always-on), chạy `sync_plugin_scripts.py` và `tdq archify sync-master` |
| Q7 | Trọn bộ Kiểm thử Python, Rust & Smoke E2E (`muc_qc = full`) | `cargo test --locked -q` PASS (`0 failed`); `py -3 -B -m pytest` trọn bộ PASS (`0 failed`, gồm toàn bộ test mới & test cập nhật `cap=6`); `smoke-e2e --changed` PASS (`< 60s`) và `tdq_meta_gate.py` / `doc_lint.py` `0` vi phạm | Baseline đã đo: Rust `120 passed` (`115+5`, `11.02s`); Pytest 10 core modules `252 passed, 1 skipped, 43 subtests` (`179.02s`) + `test_tdq_state_cong_lsp.py` & `test_rust_lock_safety.py` `6 passed` (`1.22s`) | Khoanh vùng test fail qua `tdq test vung-cham`, sửa red->green trong tối đa 3 vòng QC và tái chạy trọn suite |

DoD: Hoàn tất đủ 9 đầu ra §2 trên nhánh `feat/2026-12-04-1041-tdq-wave-parallelism-upgrade` với parity Python <-> Rust <-> Plugin 100%, vượt qua trọn bộ `Q1`–`Q7` (`cargo test --locked`, trọn suite `pytest`, `smoke-e2e --changed`, `i18n_check.py`, `sync_plugin_scripts.py --check`, `AGENTS.md` budget, `tdq archify status = current`, `0 .pyc`), kèm báo cáo 2 vùng và Archify Drill-Down HTML đạt `status=current` trước khi dừng ở cổng commit.

## 7. Câu hỏi còn mở

(Không có — toàn bộ phạm vi `P0 + P1`, chính sách an toàn `file-luat` & `--reuse` pool, bật Antigravity Swarm và mức QC `full` đã được chốt tại `docs/tdq/brief/2026-12-04-1041-tdq-wave-parallelism-upgrade.md` mục `## Hỏi đáp`.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-04-1041-tdq-wave-parallelism-upgrade-preview.manifest.json -->
<!-- manifest_digest: 014ca8a22ddef20f52c953b2fac8a15cdb98e50ddf0debeaccafdec57eaac365 -->
<!-- tdq-archify-binding:end -->