# QC — Khôi phục Bộ lõi Hành vi TDQ Workflow (5 Trụ cột) Giữ Hiệu năng Cao
Ngày: 2026-12-01 · Plan: ../plan/2026-12-01-1546-restore-tdq-core-behavior.md (Vòng 2)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: Khôi phục 5 trụ cột hành vi lõi trên `AGENTS.md` (`2,463 B` LF), 4 tệp tham chiếu theo pha (`analyze-research`, `interview`, `build-quality`, `governance-addons`), bộ `SKILL.md`/template/`agents/`/`plugin.json`/`hooks.json`, luật `R19` + `tdq_bench.py` trên Python/Rust, 3 bản vá phanh cơ học Rust O(1) (`reset_stop_streak`, `Stop --deep-only`, `[TDQ:ASK]` phát trực tiếp qua `PreToolUse` `injectSteps`), và sửa sạch ở Vòng 2 các điểm `QC1.1`–`QC1.2` (tách `agent_role` khỏi `agent_type` tránh fail-open `serde`, truyền `TDQ_PLUGIN_ROOT` trong `test_rust_parity_doc_lint.py`, đồng bộ `--profile guided`, tách `_chay_task_mau` trong `tdq_bench.py`, cân fence CommonMark `i18n_check`).
- Chạy thử thật (Before → After + Bằng chứng tươi): Vòng 1 phát hiện 2 lỗi từ `qc-tester` (`tdq_meta_gate.py` `exit 1` và `smoke-e2e --changed` `exit 1` ở `test_parity_pair_and_cli_errors`) cùng 3 lỗi chặn từ `redteam-reviewer` (`protocol.rs` duplicate-field fail-open, `[TDQ:ASK]` dead-letter trên `HostKind::Agy`, `i18n_check`). Sau sửa `QC1.1`–`QC1.2` tại Vòng 2: `tdq_meta_gate.py` đạt `PASS (4/4 checks, 0.27s)`; `tdq_test.py smoke-e2e --changed` đạt `PASS` (`177 passed, 2801 deselected, 34 subtests in 107.38s`); `token_budget.py --kiem` đạt `10/10` (`0` findings); `sync_plugin_scripts.py --check` `0 drift`; `doc_lint.py` sạch `26` file plugin (`0` lỗi); `i18n_check.py` sạch `0` lỗi trên `29/30` file (1 dòng sẵn có chưa sửa từ `dev` tại `archify-ba.md:32`); `cargo clippy` `0` cảnh báo; `cargo test --locked` đạt `119/119`; 3 binary OS khớp SHA-256 `#55`; `tdq archify status` đạt `current` (`123/123`, `index.html = 246,969 B`, warm median `40.76 ms`); `agy plugin validate --strict` `exit 0`; trọn bộ `pytest -n 8 --dist=loadgroup --tb=short -q` đạt `2972 passed, 6 skipped, 657 subtests in 169.51s` với `0 .pyc`.
- Auto Meta-Gate & Smoke E2E: `tdq_meta_gate.py` → **PASS** (`4/4 checks`, `0.27s`); `tdq_test.py smoke-e2e --changed` → **PASS** (`177 passed`, `107.38s`); `pytest -n 8 --dist=loadgroup --tb=short -q` → **PASS** (`2972 passed, 6 skipped, 657 subtests`, `169.51s`).
- Rủi ro còn lại: Khi quét toàn thư mục `plugins/tdq-workflow-agy/{rules,skills,agents}`, tệp untouched từ `dev` `plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md:32` còn 1 từ tiếng Việt có sẵn (`mốc` — không thuộc diff nhánh này, nên `tdq_meta_gate.py` và `29/29` file còn lại đều `0` lỗi); `master.model.json` glob `scripts/*.py` đếm `123` file (gồm `scripts/tdq_bench.py`) thay vì `124` như ghi chú spec.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Ngân sách `AGENTS.md` (`<= 2,500 B` LF), Always-on (`<= 5,000 B`), `test_agy_v2_budget` & `test_install_agy_v2` | Đo byte `AGENTS.md` + `pytest tests/test_agy_v2_budget.py tests/test_install_agy_v2.py -q` (V1) & đo lại V2 | `AGENTS.md = 2,463 B` (`0` CRLF), Always-on `= 3,538 B`; `12 passed` (V1) + full `pytest` V2 `2972 passed` | PASS |
| Q2 | Khóa token (`<= 3,500` tok), 3 bản `token-budget.json` & mirror LF `100%` | `token_budget.py --kiem` (Rust & `TDQ_RUST_CLI=0`), SHA-256 3 lock & `19` cặp mirror (V2) | `checked=10 findings=0`; `10/10` ref `1,087–2,907` tok; 3 lock khớp `sha256=cbd7390a...` (`0` CRLF); `19/19` cặp khớp LF | PASS |
| Q3 | `SKILL_LINE_LIMITS`, `doc_lint.py`, `i18n_check.py` & `tdq_meta_gate.py` | `tdq_meta_gate.py`, `doc_lint.py` (plugin rules+skills), `i18n_check.py` (Rust & Python) (V2) | `tdq_meta_gate.py PASS (4/4 checks, 0.27s)`; `doc_lint` `0` lỗi (`26` files); `i18n_check` `0` lỗi trên `29` file mới/sửa (`1` dòng sẵn từ `dev` ở `archify-ba.md:32`) | PASS |
| Q4 | Luật `R19` parity 1:1 Python ↔ Rust | `pytest` V2 (`2972 passed`) + `smoke-e2e --changed` V2 (`test_doc_lint_r19` & `test_rust_parity_doc_lint`) | `100%` pass trên cả `pytest -n 8` và `smoke-e2e --changed` (`HOME` cô lập) | PASS |
| Q5 | Passthrough `tdq bench`, standalone plugin & phủ registry | `.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe tdq bench --help` & `tdq archify status --json` (V2) | `bench --help` `exit 0`; `coverage_gaps=[]`, `spine_errors=[]`, `required=123 covered=123` | PASS |
| Q6 | Clippy, `cargo test --locked`, và parity/hook/log pytest | `cargo clippy -- -D warnings`, `cargo test --locked`, full `pytest` (V2) | Clippy `0` warnings; Cargo `119/119` (`114 + 5`); `2972 passed` gồm `test_core_behavior_recovery.py` | PASS |
| Q7 | 3-OS binary SHA-256 parity, magic bytes, dung lượng & mode `100755` | Kiểm SHA-256/magic/size giữa `bin/` & `plugins/.../bin/`, `git ls-files -s` (V2) | Win `3,585,024 B` (`60919656...`), Linux `4,036,304 B` (`cf809116...`, `100755`), macOS `3,169,488 B` (`79165353...`, `100755`), khớp `#55` | PASS |
| Q8 | Portal `< 260,000 B`, `tdq archify status` & warm latency `N=5` (`<= 45 ms`) | Đo `docs/architecture/index.html`, `tdq archify status --json`, `N=5` với `TDQ_LOG=0` (V2) | `index.html = 246,969 B`; `status="current"`, `gaps=[]`; `N=5`: `42.72, 40.58, 40.65, 42.05, 40.76 ms` → median `40.76 ms` | PASS |
| Q9 | `sync_plugin_scripts`, `agy plugin validate`, `0 .pyc` & full `pytest -n 8` | `sync_plugin_scripts.py --check`, `agy plugin validate --strict`, `.pyc` trước/sau, full `pytest` (V2) | `0 drift`; `Validation passed` (`version 2.1.0`); `0 .pyc` / `0 __pycache__`; `2972 passed, 6 skipped, 657 subtests in 169.51s` | PASS |
| Q10 | Kiểm `report-template.md`, `ANTI-1..6`, `<= 50` LOC/hàm, `redteam-reviewer` & lint QC | Kiểm `report-template.md`, diff `QC1.1`–`QC1.2`, `tdq state lech list`, `doc_lint` QC (V2) | `redteam-reviewer` V2 `CONCLUSION: PASS` (`#58`); mọi hàm mới/sửa `<= 50` LOC; `no spec deviation recorded`; QC lint `0` lỗi | PASS |
| QC-F1 | Trọn suite, `smoke-e2e --changed`, `tdq_meta_gate.py`, `cargo test`, `agy validate`, `0 .pyc` | Toàn bộ lệnh V2 | `pytest 2972 passed`, `smoke-e2e 177 passed`, `meta_gate PASS (4/4)`, `cargo 119/119`, `agy exit 0`, `0 .pyc` | PASS |
| QC-F2 | Hồi quy mọi module vùng `Chạm:` | Full `pytest` + `smoke-e2e --changed` + Cargo `119/119` (V2) | Mọi module chạm đạt `100%` pass không skip/nới assertion | PASS |
| QC-F3 | Bất biến kiến trúc `§5` & Master Coverage Gate | Kiểm diff + `tdq-dispatch.exe tdq archify status --json` (V2) | `5` skills, `4` agents, `5` entries / `3` events, `2.1.0`; `status="current"`, `coverage_gaps=[]`, `spine_errors=[]` | PASS |
| QC-F4 | Clean Code (`<= 50` LOC), `TDQ_LOG=1/0` & manifest parity | Quét `protocol.rs`, `pre_tool_use.rs`, `tdq_bench.py`, `hooks.json`, `manifest.json` (V2) | `_chay_task_mau` `15` L, `_do_mot_luot` `33` L; `TDQ_LOG=0/1` sạch; `--profile guided` & `tdq_bench.py` khớp manifest | PASS |

## Bằng chứng
### Vòng 2 — Xác minh tươi sau `QC1.1`–`QC1.2` (`#55`)
- **Q1 & Q2 (`AGENTS.md`, Token Budget, Sync, Mirror LF):**
  - `plugins/tdq-workflow-agy/rules/AGENTS.md`: `2,463 B` (`<= 2,500 B`, `0` CRLF); Always-on total `= 3,538 B` (`AGENTS.md = 2,463 B`, `5` skill descriptions `= 655 B`, `4` agent descriptions `= 420 B`, `<= 5,000 B`).
  - `py -3 -B -X utf8 scripts/token_budget.py --kiem` → `checked=10 findings=0` (`exit 0` trên cả Rust CLI và `TDQ_RUST_CLI=0`).
  - Bốn tệp reference mới trong `docs/tdq/token-budget.json`: `analyze-research.md` (`125` L, `2,907` tok), `interview.md` (`85` L, `2,246` tok), `build-quality.md` (`79` L, `2,278` tok), `governance-addons.md` (`101` L, `2,222` tok); toàn bộ `10/10` bản ghi `1,087–2,907` tok (`<= 3,500`).
  - Ba bản `token-budget.json` trùng SHA-256 `cbd7390a5b3bb83768f5d63cccb28c6b69de989187a1e7bfd2afb8cc36e7cb9c` (`0` CRLF); `py -3 -B -X utf8 scripts/sync_plugin_scripts.py --check` → `0 drift item(s)` (`exit 0`); `19/19` cặp `{skills,agents}/**` khớp byte-for-byte LF (`0` mismatches, `0` CRLF).
- **Q3 (`tdq_meta_gate.py`, `doc_lint.py`, `i18n_check.py`):**
  - `py -3 -B -X utf8 scripts/tdq_meta_gate.py` → `Auto Meta-Gate: PASS (4/4 checks, 0.27s)` (`exit 0`; `doc_lint: 40 file(s) errors=0`, `i18n_check: 37 file(s) errors=0`, `token_budget: errors=0`, `git_co_author: errors=0`).
  - `py -3 -B -X utf8 scripts/doc_lint.py plugins/tdq-workflow-agy/rules plugins/tdq-workflow-agy/skills` → `lint 26 file`, `0 violation(s) total, exit 0`.
  - `py -3 -B -X utf8 scripts/i18n_check.py` trên `29` tệp plugin (`rules/`, `tdq-deep/`, `tdq-plan/`, `tdq-qc-report/`, `tdq-setup/`, `tdq-spec/SKILL.md`, `spec-template.md`, `agents/`) → `0 Vietnamese line(s) in 29 file(s)` (`exit 0`). Khi quét cả thư mục gốc gồm `archify-ba.md` (không sửa ở nhánh này, `git diff dev` rỗng), Rust và `TDQ_RUST_CLI=0` đều báo đúng 1 dòng sẵn từ `dev`: `plugins/tdq-workflow-agy/skills/tdq-spec/references/archify-ba.md:32` (`mốc`, `1 Vietnamese line(s) in 30 file(s)`).
- **Q4, Q6, Q7 (Clippy, Cargo `119/119`, 3-OS SHA-256 Parity):**
  - `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings` → `exit 0`, `0` cảnh báo.
  - `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → `114 passed` (`lib`) + `5 passed` (`main`) = `119/119 passed` (`exit 0`).
  - 3 binary OS (`bin/` khớp 1-1 `plugins/tdq-workflow-agy/bin/` và khớp từng ký tự SHA-256 ở `#55`):
    - `tdq-dispatch.exe`: `3,585,024 B` (`<= 4,718,592`), magic `4d5a9000`, `sha256=609196567a198e16c1eacd310bbf4015c6d9a0f6247e58c493d34afdabd15302`, mode `100644`.
    - `tdq-dispatch-linux-x86_64`: `4,036,304 B` (`<= 4,718,592`), magic `7f454c46`, `sha256=cf809116e5616e7b67a4fe095fdba3efea06e17a09980886881d50011616287d`, mode `100755`.
    - `tdq-dispatch-darwin-arm64`: `3,169,488 B` (`<= 4,718,592`), magic `cffaedfe`, `sha256=79165353074ae8bf220caf4d3183eab18445ffc85f243b9e9ddff0ecc7ab1c30`, mode `100755`.
- **Q5 & Q8 (`tdq bench`, Master Portal & Warm Latency):**
  - `.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe tdq bench --help` → `exit 0`.
  - `.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe tdq archify status --json` → `status="current"`, `coverage_gaps=[]`, `spine_errors=[]`, `required=123 covered=123`; `docs/architecture/index.html = 246,969 B` (`< 260,000 B`).
  - Benchmark warm Windows `N=5` với `TDQ_LOG=0`: `42.72, 40.58, 40.65, 42.05, 40.76 ms` → **trung vị `40.76 ms`** (`<= 45 ms`); đã unset `TDQ_LOG` ngay sau đo (`[]`).
- **Q9, Q10 & QC-F1..F4 (`agy validate`, `smoke-e2e`, Full `pytest`, `0 .pyc`, Red-Team):**
  - `agy plugin validate --strict plugins/tdq-workflow-agy` → `Validation passed` (`exit 0`, `version "2.1.0"`, `skills 5 · agents 4 · rules 11 · hooks 3 · mcpServers 3`).
  - `plugins/tdq-workflow-agy/` có `0 .pyc` và `0 __pycache__` cả **trước** lẫn **sau** khi chạy `pytest`.
  - `py -3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed` → `177 passed, 2801 deselected, 34 subtests passed in 107.38s` (`exit 0`).
  - `py -3 -B -X utf8 -m pytest -n 8 --dist=loadgroup --tb=short -q` (không đặt `TDQ_LOG=0`) → `2972 passed, 6 skipped, 657 subtests passed in 169.51s (0:02:49)` (`exit 0`).
  - Kiểm `QC1.1`–`QC1.2` tại nguồn: `protocol.rs:544-547` tách `agent_role`; `pre_tool_use.rs:2241-2255` phát `[TDQ:ASK]` trực tiếp qua `HookDecision::allow_inject`; `tdq_bench.py:399-449` tách `_chay_task_mau` (`15` L) và `_do_mot_luot` (`33` L); `hooks.json` có `--profile guided`; `manifest.json` liệt kê `tdq_bench.py`; `redteam-reviewer` (`#58`) kết luận `CONCLUSION: PASS`; `tdq state lech list` → `no spec deviation recorded`.

### Lịch sử Vòng 1 (đã vá triệt để ở `QC1.1`–`QC1.2`)
- Vòng 1 kiểm đầu tiên đạt `Q1`, `Q2`, `Q4`–`Q10` (`2972 passed` trong `pytest -n 8`, Cargo `118/118`, warm median `43.34 ms`, `AGENTS.md = 2,463 B`), nhưng FAIL 2 cổng chặn: (1) `tdq_meta_gate.py` `exit 1` (`errors=97` `i18n_check` trên `soul.md`, `spec-template.md`, `scripts/archify_model.py`); (2) `tdq_test.py smoke-e2e --changed` `exit 1` (`test_parity_pair_and_cli_errors:401` trả `127` khi `HOME`/`USERPROFILE` cô lập); đồng thời Red-Team `#53` chỉ ra fail-open `serde` khi gửi trùng `agent_type`+`agent_role`, dead-letter `[TDQ:ASK]` trên `HostKind::Agy`, và `_do_mot_luot` `52` dòng. Toàn bộ đã được xử lý và kiểm chứng lại PASS ở Vòng 2.

## Lệch spec chờ duyệt <!-- i18n-allow -->
không có (`tdq state lech list` → `no spec deviation recorded`)

## Kết luận <!-- i18n-allow -->
PASS toàn bộ Vòng 2 (`Q1`–`Q10`, `QC-F1`–`QC-F4`; ghi chú phi chặn: tệp untouched từ `dev` `archify-ba.md:32` còn 1 từ `mốc` có sẵn, `0` lỗi trên `29/29` tệp còn lại và `tdq_meta_gate.py PASS 4/4`)
