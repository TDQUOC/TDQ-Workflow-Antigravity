# Audit Evidence: Kiểm toán lệnh CLI & Lộ trình hợp nhất vào Rust (`tdq`)

- Request: `2026-12-01-0029-chuyen-lenh-sang-rust`
- Thời điểm đo: `2026-12-01T00:32+07:00` · Nền tảng đo: Windows 11 x64 (`TDQ_LOG=0`, 1 warmup + N=5 median)
- Nguồn dữ liệu: `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `plugins/tdq-workflow-agy/scripts/` (52 files), `scripts/` (23 repo-only files), và 25 transcript Antigravity gần nhất (`5,431` lời gọi `run_command` chứa `scripts/`).

---

## 1. Hiện trạng 8 subcommand trong `tdq-dispatch cli` (`v2.1.0`)

| # | Subcommand (`mod.rs`) | Phạm vi Rust hiện làm được | Phần còn khuyết rơi về Python (`rc=20`) |
|---|---|---|---|
| 1 | `state-get` | Chỉ `get [<key>]` (schema v6) | `set`, `init`, `approve`, `pause`, `resume`, `lech`, `modes`, `reset` |
| 2 | `state-next` | Chỉ `next --brief` khi `phase != idle` | `next` đầy đủ, và **lỗi logic tại `state_cmd.rs:146`**: khi `phase=idle` nhưng `active_request != ""` vẫn trả `rc=20` fallback về Python! |
| 3 | `mcp-policy` | Chỉ `check <server> <tool>` | `list`, `approve`, `reset`, `preset`, `apply`, `policy` |
| 4 | `domains-route` | Chỉ prompt ASCII thuần | Prompt tiếng Việt có dấu trả `rc=20` về Python |
| 5 | `i18n-check` | Quét tệp repo | `0%` dùng từ agent plugin (script repo-only `scripts/i18n_check.py`) |
| 6 | `token-budget` | Kiểm tra ngân sách (`--kiem`) | Tạo mới khóa (`token_budget.py` không arg) phụ thuộc `anthropic_tokenizer` hoặc cần đồng bộ nhẹ |
| 7 | `ccr` | `retrieve`, `gc`, `ingest`, `summarize` | Toàn bộ phần dùng nhiều đã vào Rust |
| 8 | `archify-hash` | Hash nội bộ slice/file | Chỉ là helper nội bộ của `archify_artifacts.py`, chưa gánh `tdq_archify.py verify/status` |

---

## 2. Tần suất gọi thực tế (5,431 lời gọi từ 25 transcript Antigravity)

| Hạng | Script (`plugins/tdq-workflow-agy/scripts/`) | Số lần gọi thực tế | Nhóm lệnh hay dùng nhất | Tỉ lệ đã chạy Rust thật |
|---|---|---|---|---|
| 1 | `tdq_state.py` | **1,324x** | `set` (522), `approve` (163), `get` (160), `init` (71), `modes` (61), `lech` (54), `next` (46) | ~15% (chỉ `get` & một phần `next --brief`, nhưng vẫn tốn Python spawn!) |
| 2 | `tdq_team.py` | **1,258x** | `sweep` (171), `merge` (158), `wave` (133), `open` (123), `assign` (121), `check` (121), `audit` (117), `evidence` (94), `packet` (70) | **0%** |
| 3 | `tdq_archify.py` | **904x** | `verify` (309), `render` (295), `status` (76), `sync-master` (49) | ~5% (chỉ `archify-hash` gián tiếp) |
| 4 | `doc_lint.py` | **881x** | `<files>`, `--pair` (148), `skills` (60) | **0%** |
| 5 | `tdq_finish.py` | **559x** | `--files` (349), `--phase` (64), `--log` (53) | **0%** (gọi dây chuyền **4–6** tiến trình Python con mỗi turn!) |
| 6 | `tdq_plan_scaffold.py` | **296x** | `--verify-plan` (101), `--check-wave` (96) | **0%** |
| 7 | `tdq_test.py` | **289x** | `so` (68), `tron-bo` (66), `smoke-e2e` (44) | **0%** (wrapper quanh `pytest`/`cargo`) |
| 8 | `i18n_check.py` (repo-only) | **190x** | `<paths>` | Đã có Rust nhưng vẫn gọi `python scripts/i18n_check.py` |
| 9 | `token_budget.py` | **183x** | `--kiem` (108), sinh khóa | Gọi Python wrapper trước khi sang Rust |
| 10 | `tdq_timing.py` | **162x** | `show` (98), `status`, `close`, `roles` | **0%** |
| 11 | `skill_inventory.py` | **82x** | `--match` (bắt buộc v2.1.0), `--loc` (41) | **0%** (chậm nhất: `375.5 ms`!) |
| 12 | `tdq_setup.py` + `tdq_simulate_verify.py` | **91x + 70x** | `tdq_setup`, `tdq_simulate_verify` | **0%** (cài máy / smoke harness) |
| 13 | `tdq_lsp.py` | **110x** | `check` (52), `kich-ban`, `ghi-kiem` | **0%** |
| 14 | `tdq_domains.py` + `tdq_config.py` | **42x + 35x** | `route`, `get`/`set` | Partial / **0%** |
| Mới | `tdq_doc_server.py` | Mới v2.1.0 (`8x` static) | `url`, `status`, `ensure`, `stop`, `serve` | **0%** (chạy ở mọi cổng Spec/Plan/Report) |

---

## 3. Đo độ trễ thực tế Windows (`N=5`, `TDQ_LOG=0`)

| Case đo thực tế | Trung vị (ms) | Min–Max (ms) | Ghi chú |
|---|---|---|---|
| Rust: `tdq-dispatch.exe --version` | **6.5 ms** | 6.1–7.3 | Chuẩn nền khởi động nhị phân Rust |
| Rust: `tdq-dispatch.exe cli state-get phase` | **6.3 ms** | 5.7–7.0 | Đọc thẳng không qua Python |
| Rust: `tdq-dispatch.exe cli state-next --brief` | **6.1 ms** | 5.5–6.8 | Hỏng ở `idle` khi còn `active_request` (`RC=20`) |
| Rust: `tdq-dispatch.exe cli token-budget --kiem` | **11.4 ms** | 10.8–11.9 | Nhanh hơn **8.5x** so với `token_budget.py` |
| Rust: `tdq-dispatch.exe cli mcp-policy check lsp find_symbol` | **6.8 ms** | 6.1–8.0 | Đọc trực tiếp JSON chính sách |
| Python (đã có Rust!): `tdq_state.py get phase` | **124.8 ms** | 122.4–126.8 | Lãng phí **~118 ms** vì Double-Spawn Python → Rust |
| Python (đã có Rust!): `tdq_state.py next --brief` | **126.1 ms** | 122.9–134.9 | Gồm Python boot + `--version` / `cli` subprocess |
| Python (đã có Rust!): `token_budget.py --kiem` | **96.9 ms** | 95.8–99.5 | Gồm Python boot + Rust subprocess |
| Python thuần: `skill_inventory.py --match "rust cli"` | **375.5 ms** | 366.5–387.4 | Quét `4` gốc Antigravity + gọi `agy plugin list --json` |
| Python thuần: `tdq_archify.py status` | **312.9 ms** | 310.0–315.8 | Import nặng + gọi `archify-hash` |
| Python thuần: `tdq_plan_scaffold.py --help` | **204.9 ms** | 202.7–209.7 | Mới chỉ parse import, chưa tính `--verify-plan` |
| Python thuần: `tdq_team.py --help` | **170.7 ms** | 169.1–171.7 | Module 3,298 LOC; lệnh thật còn gọi git/JSON |
| Python thuần: `tdq_doc_server.py url CHANGELOG.md` | **162.6 ms** | 158.3–172.9 | Detect IP + `HTTP GET /__tdq_health` |
| Python thuần: `tdq_doc_server.py status` | **160.6 ms** | 159.3–162.0 | Detect IP + health probe |
| Python thuần: `tdq_timing.py status` | **124.1 ms** | 120.8–124.7 | Đọc `state.json` + cache transcript JSONL |
| Python thuần: `tdq_state.py next` (full) | **108.8 ms** | 107.4–111.5 | Rơi về Python hoàn toàn khi thiếu `--brief` |
| Python thuần: `doc_lint.py CHANGELOG.md` | **102.2 ms** | 97.4–105.8 | 1 file nhỏ ~100 ms; quét `skills/` mất ~1.5–2.5s |
| Python thuần: `mcp_policy.py status` | **94.4 ms** | 92.9–95.3 | Chỉ đọc `mcp-policy.json` |
| Python thuần: `tdq_finish.py --help` | **75.2 ms** | 73.6–76.0 | Thực tế gọi nối tiếp 4–6 Python con: **~600–1,200 ms** |

---

## 4. Ba nút thắt kiến trúc gốc rễ

1. **Double-Spawn Anti-Pattern:** Vì luật/skill vẫn chỉ dẫn gọi `py -3 scripts/tdq_state.py ...`, hệ thống phải khởi động Python (`~90–120 ms`) chỉ để Python lại chạy `subprocess.run(["tdq-dispatch.exe", "cli", ...])` (`~6 ms`). Cách duy nhất giải phóng **95% độ trễ** là đảo chiều: **Agent & Skills gọi thẳng `tdq <nhóm> <lệnh>`**, chỉ khi rơi vào Group C mới chuyển tiếp xuống Python/Node.
2. **Dây chuyền đa tiến trình ở `tdq_finish.py`:** Mỗi cuối lượt `tdq_finish.py` lại gọi tuần tự tới `doc_lint.py` + `tdq_state.py` + `tdq_timing.py` + `token_budget.py` + `archify_artifacts` + `tdq_doc_server.py`. Hợp nhất chúng thành các hàm thư viện Rust nội bộ giúp `tdq finish` hoàn thành toàn bộ trong `1` tiến trình (`<= 50 ms`).
3. **Phủ chưa hết lệnh nhánh phụ:** Ngay cả nhóm đã bắt đầu đưa vào Rust (`state`, `mcp-policy`, `domains-route`, `token-budget`) vẫn bỏ trống nhánh ghi (`set`, `init`, `approve`, `lech`, `reset`, `pause`, `resume`), khiến >85% lời gọi cùng một script vẫn rớt (`rc=20`) về Python.

---

## 5. Phân loại toàn bộ 52 script plugin + 23 script repo-only (Group A / B / C)

### Group A — Đã có một phần trong Rust (6 script, cần hoàn thiện 100%)
- `tdq_state.py` (3,853 LOC, **1,324x**) → `tdq state` (`get`, `next`, `set`, `init`, `approve`, `pause`, `resume`, `lech`, `modes`, `reset`, `phases-doc`, `escalate-to-build`, `eval-enable`, `hotfix`)
- `mcp_policy.py` (1,027 LOC) → `tdq mcp` (`check`, `list`, `approve`, `reset`, `preset`, `apply`, `policy`)
- `token_budget.py` (206 LOC, **183x**) → `tdq budget` (`--kiem`, `--check`, và chế độ đồng bộ `sha256` + ước lượng token khi không đổi luật cần tokenizer đặc thù)
- `tdq_domains.py` (707 LOC, **42x**) → `tdq domains` (gấp dấu tiếng Việt Unicode, `route`, `list`, `check`)
- `tdq_ccr.py` (719 LOC) → `tdq ccr` (đã gần đủ, giữ tương thích cờ chuẩn dưới tên `tdq ccr`)
- `archify_artifacts.py` + `tdq_archify.py` → đã có `archify-hash`, nâng lên `tdq archify verify|status`

### Group B — Chưa vào Rust nhưng tần suất cao / chạy bằng Python thuần không cần thư viện ngoài (14 script → chia 3 Wave)

| Wave | Lệnh `tdq` mới | Nguồn thay thế (`scripts/`) | Tần suất / Lý do ưu tiên |
|---|---|---|---|
| **Wave 1 (Lõi turn, ~54% tổng lời gọi)** | `tdq state ...` | `tdq_state.py` (3,853 LOC) | 1,324x — trung tâm khóa file nguyên tử & luồng phase |
| **Wave 1** | `tdq finish ...` | `tdq_finish.py` (445 LOC) | 559x — xóa dây chuyền 4–6 subprocess cuối mọi turn |
| **Wave 1** | `tdq lint ...` | `doc_lint.py` (2,220 LOC) | 881x — thuần regex + parse Markdown/frontmatter (`R1–R18`) |
| **Wave 1** | `tdq mcp ...` | `mcp_policy.py` (1,027 LOC) | Mọi tác vụ tin cậy MCP (`approve`/`list`/`reset`/`check`) |
| **Wave 1** | `tdq budget ...` | `token_budget.py` (206 LOC) | 183x — đọc `token-budget.json` & hash SHA-256 |
| **Wave 2 (Tiện ích nóng, lũy kế ~85%)** | `tdq archify verify\|status` | `tdq_archify.py` (`verify` 309x, `status` 76x) | Gọi mọi cổng Spec/Report; nặng hash & đọc manifest JSON |
| **Wave 2** | `tdq skill ...` | `skill_inventory.py` (824 LOC) + `skill_router.py` (343 LOC) | Bắt buộc đầu mọi task từ v2.1.0; nặng nhất (`375.5 ms`) |
| **Wave 2** | `tdq doc url\|status\|stop\|ensure` (+ `serve` đọc-only gọn nhẹ) | `tdq_doc_server.py` (1,410 LOC) | Mọi phản hồi chứa `.md`/`.html`; Tailscale IPv4 + health check (`162 ms -> ~10 ms`) |
| **Wave 2** | `tdq timing ...` | `tdq_timing.py` (1,077 LOC) + `tdq_transcript.py` + `tdq_transcript_cache.py` | 162x — quét JSONL & đồng hồ phase |
| **Wave 2** | `tdq plan verify\|check-wave` | `tdq_plan_scaffold.py` (1,175 LOC) | 296x — parser DAG checkbox Markdown & blast-radius |
| **Wave 2** | `tdq domains\|config\|lease\|readiness\|lsp check` | `tdq_domains.py`, `tdq_config.py`, `tdq_lease.py`, `tdq_readiness.py`, `tdq_lsp.py` | Gỡ nốt các CLI JSON/config nhỏ hay dùng (<1,000 LOC mỗi file) |
| **Wave 3 (Đa agent, lũy kế >95%)** | `tdq team ...` | `tdq_team.py` (3,298 LOC) + `tdq_worktree_registry.py` | 1,258x — quét AST/worktree git, blackboard, evidence, validate-handoff |

### Group C — Cố ý GIỮ ở Python / Node (Cửa trước `tdq` chuyển tiếp ngầm khi được gọi)

| Nhóm Script | Vai trò | Lý do kỹ thuật không nên ép vào Rust |
|---|---|---|
| `archify_portal.py`, `archify_model.py`, `archify_registry.py`, `archify_delivery.py`, `tdq_archify.py render/sync-master/bridge` | Dựng HTML Drill-Down 4 tầng & Node Archify native | Sinh template HTML/JS lớn, tích hợp `npx` / Node Archify, chỉ chạy khi render/sync-master |
| `tdq_vision_diff.py` | So khớp ảnh UI | Phụ thuộc Pillow (`PIL`) xử lý ma trận pixel |
| `tdq_test*.py` (5 files) | Đọc AST bán kính chạm & bọc `pytest` / `cargo` | Thư viện chuẩn Python `ast` + thời gian chạy do `pytest` quyết định |
| `tdq_setup.py`, `install.py`, `tdq_simulate_verify.py`, `tdq_devtool_mcp.py` | Cài đặt tương tác, tải RTK/rg, kiểm tra E2E môi trường | Tần suất rất thấp (lúc setup/release), chạm HTTP tải gói & validator `agy` |
| `tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs`, `caveman_config.py`, `tdq_mcp_shrink.py` | Proxy JSON-RPC MCP | Phải chạy trên Node ESM stream cho `mcp_config.json` |
| `tdq_graphify.py`, `tdq_no.py`, `tdq_ten_lenh.py`, `utf8_io.py`, `context_surface.py`, `plugin_tiers.py`, `rtk_integration.py`, `search_rules.py`, `lsp_module.py`, `skill_tokens.py` | Helper thư viện / tích hợp | Các module thư viện nội bộ sẽ được thu gọn hoặc thay thế tự nhiên khi Group B sang Rust |
| 23 script repo-only (`tdq_eval*.py`, `tdq_bench.py`, `tdq_meta_gate.py`, `sync_plugin_scripts.py`, ...) | Eval AI, benchmark, CI phát hành kho | Không đóng gói trong plugin người dùng; riêng `i18n-check` & `token-budget` đã có sẵn trong Rust |
