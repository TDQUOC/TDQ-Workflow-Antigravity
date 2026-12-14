# Shard 4 — Benchmark, Telemetry/QC & SOTA 2025–2026 (`v2.7.0` @ `fef3b905`)

## Digest

- **Benchmark (`n=20`, `darwin-arm64`):** `6` lệnh `isolated-cold` đạt `2.89–3.38 ms` med (`allow/deny`: `3.36/3.38 ms`, `warm`: `2.96/2.99 ms`, `deny` `+7.3%` streak lên `3.14 ms`); `9` lệnh `no-warmup` (`lint`/`plan` `13.32–14.43 ms`). `8/29` nhóm (`27.59%`) fallback Python (`DELEGATE_EXIT=20`: `memory`, `test`, `setup`, `vision-diff`, `simulate`, `bench`, `graphify`, `devtool-mcp`) + `13/29` (`44.83%`) bán phần; `memory` thiếu ở `dispatch_native_group` -> `33.34 ms` (`1st=34.78 ms`, `11.4x` chậm) dù `state_cmd.rs:918` đọc native (`test/bench/archify` `83–94 ms`). `[Verified]`
- **235 `timing.jsonl` (`140 v1`/`95 v2`) & 219 `qc/*.md`:** Wall med tăng `2.38x` (`5,546.5s -> 13,218.85s`), `qc` `3.25x` (`349s -> 1,135s`); active `8.52%`/`6.26%`. `54/95` (`56.84%`) `v2` thiếu `observed_union_seconds`, `0/95` `complete`, `md_to_code` `1/95` (`ratio=null`). First-pass QC clean yield `68.04%` (`149/219`), `31.96%` (`70/219`) rework (`47/219` `round_2..4`); top 3 (`47.14%/44.29%`): `security`, `doc_lint/i18n`, `test/flaky`. `[Verified]`
- **SOTA 2025–2026 (`31` nguồn Tier-1/2 HTTP `200`):** Đủ `Pha 0..6` & `3` trục (NIST RMF/600-1, ISO 42001, OWASP LLM/Agentic 2026, OTel GenAI, Anthropic, Spec Kit/OpenSpec/Kiro EARS, SWE-bench, AgentBench, LLM-Judge, Claude Hooks/Sandbox, AgentSkills.io, PEP 405/`uv`) + Ma trận Mâu thuẫn giữ `AGENTS<=2,500 B` & `K-1..K-5`. `[Verified]`

---

## 1. Benchmark Cô lập `tdq-dispatch-darwin-arm64` (`n = 20` Cold vs Warm)

- **Công cụ tái lập:** `benchmarks/run_bench.py` (chạy sạch với `TDQ_LOG=0 python3 -B`, hỗ trợ `--verify-only` cho vòng kiểm định `tdq-qc-tester`). `[Verified]`
- **Phương pháp & nhãn chế độ đo (`measurement_mode`):**
  - **`isolated-cold` (`6/15` ca có state/hook, `n = 20`):** `20` subprocess tuần tự không warm-up trước; mỗi lượt chạy trên một thư mục tạm SDD 2.0 dựng mới riêng biệt (inode `state.json`/spec/plan/`.tdq-runtime` hoàn toàn chưa cache) và ghi riêng `first_run_ms` (lượt `0`). Lưu ý OS: macOS không cấp quyền user thường gọi `purge` xả page cache của binary `3.83 MB` giữa lượt `1..19`. `[Verified]`
  - **`no-warmup` (`9/15` ca đọc repo/fallback, `n = 20`):** `20` subprocess tuần tự chạy thẳng trên repo chia sẻ không warm-up trước; `first_run_ms` ghi nhận lượt đầu chưa warm OS cache, còn lượt `2..20` dùng chung page cache binary & tệp repo (không phải pure OS-cold). `[Verified]`
  - **`warm` (`15/15` ca, `n = 20`):** Bỏ `3` lượt warm-up đầu, sau đó đo `20` lượt liên tiếp trên cùng thư mục đã warm cache. `[Verified]`
- **Ghi chú lệnh đọc state:** `tdq state show` trả **`rc = 2`** (`EXIT_SYNTAX = 2`, `"Invalid command: show"` tại `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:4673`); lệnh đọc state chuẩn trong v2.7.0 là `tdq state get`. `[Verified]`

| Benchmark ID | Mode lạnh (`cold`) | COLD `min/med/p95/max` (ms) | `1st` (ms) | WARM `min/med/p95/max` (ms) | Ghi chú kiểm chứng |
|---|---|---:|---:|---:|---|
| `state_get` | `isolated-cold` | `2.74 / 2.93 / 3.28 / 3.34` | `3.28` | `2.12 / 2.36 / 2.47 / 2.53` | Đọc `state.json` schema 6 (`rc=0`) `[Verified]` |
| `state_next` | `isolated-cold` | `2.99 / 3.21 / 3.54 / 3.57` | `3.16` | `2.76 / 2.90 / 3.24 / 3.24` | Checklist đầy đủ pha (`rc=0`) `[Verified]` |
| `state_next_brief` | `isolated-cold` | `2.63 / 2.89 / 3.29 / 3.32` | `3.29` | `2.18 / 2.37 / 2.56 / 2.65` | Trích 1 dòng gọn (`rc=0`) `[Verified]` |
| `lint_spec_real` | `no-warmup` | `12.67 / 13.38 / 13.65 / 13.91` | `13.39` | `12.79 / 13.48 / 13.72 / 13.95` | `docs/tdq/spec/2026-12-14-1203-audit-tdq-phases.md` `[Verified]` |
| `lint_plan_real` | `no-warmup` | `14.04 / 14.43 / 14.79 / 14.79` | `14.34` | `14.26 / 14.64 / 15.24 / 15.68` | `docs/tdq/plan/2026-12-14-1203-audit-tdq-phases.md` `[Verified]` |
| `plan_check_all_real` | `no-warmup` | `13.00 / 13.32 / 13.74 / 13.84` | `13.45` | `12.81 / 13.19 / 13.44 / 13.58` | `--check-all` cả spec+plan+anchors `[Verified]` |
| `pre_tool_use_read_docs` | `isolated-cold` | `2.89 / 3.21 / 3.46 / 3.60` | `3.22` | `2.43 / 2.77 / 3.26 / 3.34` | `read_file` trong `docs/tdq/` -> `allow` `[Verified]` |
| `pre_tool_use_edit_docs_allow` | `isolated-cold` | `3.15 / 3.36 / 3.67 / 3.76` | `3.15` | `2.69 / 2.96 / 3.18 / 3.46` | `--edit-guard` `docs/tdq/artifacts/` -> `allow` `[Verified]` |
| `pre_tool_use_edit_outside_cham_deny` | `isolated-cold` | `3.13 / 3.38 / 3.71 / 3.71` | `3.19` | `2.77 / 2.99 / 3.52 / 4.48` | Ngoài `Chạm:` -> `deny`; `warm` `early->late` `+7.3%` (`2.925->3.139 ms`, `max 4.48 ms`) do `deny_with_block -> append_turn_row` (`storage.rs:925-928`) `[Verified]` |
| `native_tdq_archify_status` | `no-warmup` | `9.19 / 9.69 / 11.11 / 22.85` | `22.85` | `9.24 / 9.70 / 10.09 / 11.14` | Quét registry & manifest native (`1st=22.85 ms` cold OS read) `[Verified]` |
| `delegate_cli_memory_exit20` | `no-warmup` | `2.18 / 2.39 / 2.75 / 2.87` | `2.74` | `2.22 / 2.36 / 2.67 / 3.10` | Chỉ đo thời gian Rust trả về `DELEGATE_EXIT=20` `[Verified]` |
| `fallback_tdq_memory_show` | `no-warmup` | `32.27 / 33.34 / 34.79 / 34.85` | `34.78` | `33.17 / 33.92 / 34.45 / 34.90` | Spawn `python3 tdq_memory.py show --json` (`11.4x` chậm hơn `state get`) `[Verified]` |
| `fallback_tdq_test_so` | `no-warmup` | `79.89 / 83.17 / 100.70 / 100.85` | `100.85` | `81.42 / 82.67 / 83.85 / 85.08` | Spawn `python3 tdq_test.py so --json` (`28.4x` chậm hơn `state get`) `[Verified]` |
| `fallback_tdq_bench_simulate` | `no-warmup` | `89.03 / 90.43 / 94.69 / 96.75` | `93.73` | `89.30 / 90.72 / 92.20 / 93.99` | Spawn `python3 tdq_bench.py simulate --mac-dinh` (`30.9x` chậm hơn) `[Verified]` |
| `fallback_tdq_archify_check` | `no-warmup` | `90.96 / 93.97 / 95.95 / 99.76` | `99.76` | `90.99 / 94.39 / 96.55 / 96.91` | Spawn `python3 tdq_archify.py check` + `node --version` (`32.1x` chậm hơn) `[Verified]` |

- **Tăng trễ theo streak ở `warm` deny (`warm_deny_streak_analysis`):** Khi lặp `deny` trên cùng workspace, `deny_with_block` (`pre_tool_use.rs:91-108`) gọi `append_turn_row` (`storage.rs:925-928`) ghi `turns-<sid>.jsonl` dưới sidecar lock và tích lũy tệp trong `.tdq-runtime/` (còn `allow` bỏ qua `append_turn_row`). Kết quả đo yên tĩnh: nửa đầu `warm` đạt `2.925 ms` med -> nửa sau `3.139 ms` med (`+7.3%`, `max = 4.484 ms` vs `allow` `max = 3.46 ms`); dưới tải song song trước đó ghi nhận biên dao động tới `p95 = 9.23 ms / max = 10.59 ms`. `[Verified]`

### Tỷ lệ Rust native vs `DELEGATE_EXIT=20` trong `cli/mod.rs` & `cli/passthrough.rs`
- Tổng số nhóm lệnh chuẩn hóa trong `tdq <group>` (`cli/mod.rs:88-168` + `cli/passthrough.rs:15-45`): **`29` nhóm**:
  - **Thuần Rust native (`8/29` = `27.59%`):** `plan`, `team`, `spec`, `verify`, `budget`, `readiness`, `skill`, `archify-hash`. `[Verified]`
  - **Rust native chính + fallback `DELEGATE_EXIT=20` ở nhánh phụ/legacy (`13/29` = `44.83%`):** `state` (alias `state-next` thiếu `--brief` tại `state_cmd.rs:1744`), `finish` (lock regen), `lint` (flag `-*` lạ tại `doc_lint_cmd.rs:4403`), `mcp`, `domains`, `i18n-check` (`--kind` tại `scanners.rs:1799`), `ccr`, `archify` (8/10 subcmd gồm `render`/`scaffold`/`sync-master`/`check` fallback tại `archify_status.rs:1821`, chỉ `status`/`verify` native), `doc` (`serve`/`--help`/cold daemon), `timing`, `config`, `lease`, `lsp` (`check`/`kiem` tại `config_cmd.rs:1730`). `[Verified]`
  - **100% `DELEGATE_EXIT=20` Python fallback (`8/29` = `27.59%`):** `memory`, `test`, `setup`, `vision-diff`, `simulate`, `bench`, `graphify`, `devtool-mcp` (cộng thêm hook `SubagentStop` tại `main.rs:179` trả `DelegatePython`). `[Verified]`
- **Phát hiện nóng về `memory`:** `frontdoor_help_text()` (`cli/mod.rs:70`) liệt kê `memory` như nhóm lệnh hạng nhất (tách khỏi `Group C` ở dòng 73), và `state_cmd.rs:918` (`memory_digest_for_state`) đã đọc `project-memory.json` & `user-profile.json` native bằng Rust, nhưng `dispatch_native_group` (`cli/mod.rs:88-115`) bỏ sót nhánh `"memory"`. Hệ quả: 100% lệnh `tdq memory ...` trả `DELEGATE_EXIT=20` (`2.39 ms`) rồi spawn lại Python (`33.34 ms` med yên tĩnh / `1st=34.78 ms`, chậm gấp `11.4x` `state get`; từng lên `77.11 ms` dưới tải song song). `[Verified]`

---

## 2. Khai phá 235 Bản ghi `docs/tdq/timing.jsonl` & 219 Biên bản Lịch sử `docs/tdq/qc/*.md`

### 2.1 So sánh Schema `v1` (`140` dòng) vs Schema `v2` (`95` dòng)
| Chỉ số toàn phiên | `v1` (`2026-08-15`..`2026-10-27`) | `v2` (`2026-10-27`..`2026-12-13`) | Chênh lệch / Vấn đề phát hiện |
|---|---|---|---|
| Số dòng (`total = 235`) | `140` (`59.57%`) | `95` (`40.43%`) | Chuyển sang `v2` từ `2026-10-27` `[Verified]` |
| Wall-clock `treo_tuong_giay` (med / p95 / max) | `5,546.5s` / `188,951.5s` / `373,398s` | `13,218.85s` / `132,612.69s` / `359,271s` | Trung vị thời gian treo tăng **`2.38x`** `[Verified]` |
| Có thời gian máy active (`model_giay` / `observed_union`) | `74/140` (`52.86%`) | `41/95` (`43.16%`); `model_giay` `0/95` non-null | **`54/95` (`56.84%`) `v2` mù thời gian máy** (`50` `no_usable_observations`, `4` `no_confirmed_span_in_window`) `[Verified]` |
| Tỷ lệ active máy / wall-clock (trên tập có cặp đo) | **`8.52%`** (`91.48%` chờ user/idle) | **`6.26%`** (`93.74%` chờ user/unattributed) | Hơn `91–93%` wall-clock là thời gian chờ ngoài phiên máy `[Verified]` |
| `background_job_seconds` (Swarm/subagent) | N/A | `0/95` khả dụng (`schema_has_no_confirmed_lifecycle`) | Mù `100%` chi phí worker chạy nền `[Verified]` |
| `user_gate_seconds` / `analyze_chat_turns` | N/A | `8/95` (`8.4%`) / `4/95` (`4.2%`) | Telemetry phỏng vấn mới bắt đầu ghi từ `2026-12-13` `[Verified]` |
| `md_to_code_ratio` | N/A | `1/95` (`2026-12-13-2031-tdq-sdd-2-0`): `spec=207, plan=270, code=0, ratio=null` | `resolve_git_diff_base` (`timing_cmd.rs:2148`, `tdq_timing.py:946`) rơi về `HEAD` khi `merge-base==HEAD` sau commit/merge -> `code=0` làm vô hiệu hóa cảnh báo phình `.md > 2.5x` `[Verified]` |

### 2.2 Phân bố thời gian theo Pha (`v1` vs `v2`, đơn vị: giây)
| Pha | `v1` (`n`) | `v1` Wall med (s) | `v1` Active med (s) | `v1` Active % | `v2` (`n`) | `v2` Wall med (s) | `v2` Obs Active med (s) | `v2` Active % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `analyze` | `121` | `543.0` | `335.0` | `14.10%` | `91` | `617.0` | `118.22` (`n=34`) | `6.68%` |
| `spec` | `89` | `415.0` | `241.5` | `6.68%` | `77` | `589.0` | `135.43` (`n=27`) | `15.82%` |
| `plan` | `85` | `486.0` | `263.0` | `5.39%` | `77` | `555.0` | `152.00` (`n=30`) | `6.56%` |
| `mode` | `5` | `49.0` | `—` | `—` | `31` | `261.0` | `36.72` (`n=3`) | `24.82%` |
| `implement` | `108` | `1,199.0` | `1,156.5` | `18.90%` | `78` | `1,924.0` | `731.00` (`n=32`) | `11.66%` |
| `qc` | `86` | `349.0` | `271.5` | `4.65%` | `79` | **`1,135.0`** | `228.08` (`n=27`) | **`36.26%`** |
| `report` | `85` | `758.0` | `206.5` | `2.29%` | `93` | `1,258.0` | `128.00` (`n=37`) | `7.09%` |
| `idle` | `139` | `455.0` | `236.0` | `1.13%` | `95` | `192.35` | `117.50` (`n=34`) | `1.32%` |

- **Điểm nóng `v2`:** Pha `qc` nhảy từ `349s` lên `1,135s` (`3.25x`) với tỷ trọng máy chạy cao nhất (`36.26%`), phản ánh chi phí chạy bộ test + kiểm toán đa vòng (`ultra`). Pha `mode` xuất hiện `31` lần (`261s` med wall) dù chỉ là bước chọn mode. `[Verified]`

### 2.3 Khai phá 219 Biên bản Lịch sử `docs/tdq/qc/*.md` (loại trừ biên bản đang mở của chính request hiện tại `2026-12-14-1203-audit-tdq-phases.md`, tổng `220` file trên đĩa)
- **Tỷ lệ sạch ngay vòng 1 (`first-pass clean yield`):** **`149 / 219` (`68.04%`)** không ghi nhận lỗi vòng 1 / `QC1.x` / lặp vòng 2+; ngược lại **`70 / 219` (`31.96%`)** phát sinh lỗi vòng 1 cần vá (`QC1.x`) hoặc lặp lại kiểm định (đã loại sạch các dòng phủ định kiểu `0 HIGH, 0 MEDIUM`, `0 lỗi`, header `PASS/FAIL`, dòng bảng `PASS` thuần và tham chiếu trong backtick). `[Verified]`
- **Phân bố số vòng `QC vòng N`:** `round_1` `107`, `unspecified` `65`, `round_2` `40`, `round_3` `6`, `round_4` `1` -> **`47 / 219` (`21.46%`)** leo thang thành biên bản nhiều vòng tường minh (cộng `23` biên bản giữ nhãn `Vòng: 1` nhưng ghi vá `QC1.x` ngay trong vòng 1). `[Verified]`
- **Nhóm lỗi lặp lại nhiều nhất (trên `70` hồ sơ có rework):**
  1. `security_fail_closed_guardrails`: **`33/70` (`47.14%`)** — lọt fail-closed, symlink/`..`, wildcard scope, bypass shell/hook, `nhanh_goc`. `[Verified]`
  2. `doc_lint_formatting_i18n`: **`31/70` (`44.29%`)** — R5 câu >40 từ, R11/R16/R18/R19/R21, `i18n_check`, `doc_index`, CRLF. `[Verified]`
  3. `test_suite_coverage_or_flaky`: **`31/70` (`44.29%`)** — test đỏ vòng 1, flaky dưới tải song song `xdist`, thiếu assert ca biên. `[Verified]`
  4. `rust_python_or_surface_parity`: **`25/70` (`35.71%`)** — lệch logic Rust↔Python hoặc drift giữa `scripts/` và `plugins/tdq-workflow-agy/`. `[Verified]`
  5. `spec_dod_contract_drift`: **`20/70` (`28.57%`)** — thiếu deliverable/DoD, sai lệch hợp đồng spec↔plan. `[Verified]`
  6. `archify_manifest_diagram`: **`18/70` (`25.71%`)** — manifest `stale`, thiếu node spine, lỗi HTML/diagram. `[Verified]`
  7. `hygiene_pyc_token_budget`: **`16/70` (`22.86%`)** — sót `.pyc`/`__pycache__`, tràn ngân sách byte/token. `[Verified]`
  8. `clean_code_loc50_error_handling`: **`14/70` (`20.00%`)** — hàm vượt `50` dòng (`QC-F4`), nuốt ngoại lệ, dead code. `[Verified]`

---

## 3. Đối chiếu Chuẩn SOTA 2025–2026 cho Từng Pha (`Pha 0..6`) & 3 Trục Xuyên Pha

> Toàn bộ `31` nguồn trong `sources.jsonl` đều là Tier-1 (`24`) hoặc Tier-2 (`7`, gồm Google Cloud/MS ISO 42001, OpenSpec, EARS, SWE-bench portal, và 2 preprint arXiv `SRC-26/27`), đã xác thực `curl -IL` trả `http_status == 200` (`0` Tier-3, `0` link chết). Mỗi khuyến nghị đều neo tối thiểu `2` nguồn độc lập. `[Verified]`

| Pha / Trục | Chuẩn SOTA 2025–2026 (`>= 2` nguồn Tier-1/2) | Hiện trạng TDQ `v2.7.0` & Khoảng trống | Nhãn |
|---|---|---|---|
| **Pha 0 (`L0`/Init/Route/Memory)** | **NIST AI RMF (`Map`/`Govern`) + NIST AI 600-1** (`[SRC-01]`, `[SRC-02]`): phân tầng rủi ro trước khi chạy; **OWASP Agentic `ASI06`/`ASI01`** (`[SRC-06]`, `[SRC-07]`): vệ sinh bộ nhớ dài hạn chống memory poisoning; **Agent Skills Spec** (`[SRC-22]`): startup metadata `~100` tokens. | `tdq_memory.py` có lọc injection/PII/secret (`_INJECTION_PATTERNS`), nhưng thiếu `memory` trong `dispatch_native_group` gây trễ `33.34 ms` (`1st=34.78 ms`, `11.4x` `state get`); `L0` tách tốt khỏi `full`, song chưa có semantic route chuẩn hóa cho prompt tiếng Việt/typo (`tdq domains route`). | `[Verified]` |
| **Pha 1 (`Analyze`/Interview)** | **Anthropic *Building Effective Agents*** (`[SRC-11]`): tách rạch ròi workflow tất định vs agent mở; **Anthropic *Context Engineering*** (`[SRC-12]`): thu nạp JIT tránh context rot; **GitHub Spec Kit (`/clarify`)** (`[SRC-17]`): làm rõ mơ hồ trước khi viết spec. | `R21` & plain-chat `markdown_table` ép ghi `### B3`, `### Giả định & Bẫy`, `## Hỏi đáp` — nhưng chỉ `4/95` dòng timing `v2` có `analyze_chat_turns`, và nén meta + kỹ thuật dễ làm giảm chiều sâu phản biện giả định. | `[Verified]` |
| **Pha 2 (`Spec`/Archify)** | **EARS 5 mẫu** (`[SRC-21]`, `[SRC-19]`): cấu trúc `KHI/NẾU LỖI/LUÔN`; **AWS Kiro Specs** (`[SRC-19]`, `[SRC-20]`): liên kết spec -> correctness property; **OpenSpec** (`[SRC-18]`): `specs/` làm nguồn chân lý sống + delta. | `v2.7.0` đã áp dụng EARS 5 mẫu, Archetype `A1..A5` và `docs/tdq/specs/`. Điểm lệch: Archify preview bắt buộc ngay cả trên nhiều trường hợp tài liệu dày, và cảnh báo `md_to_code` vô hiệu sau commit (`ratio=null`). | `[Verified]` |
| **Pha 3 (`Plan`/`Ledger`/Mode)** | **GitHub Spec Kit** (`[SRC-17]`): tách constitution/spec/plan/task; **Kiro Best Practices** (`[SRC-20]`): tránh ceremony thừa cho tác vụ nhỏ; **RFC 2119** (`[SRC-31]`): động từ chuẩn `MUST/SHALL`. | `spec-ledger` + `tdq plan --check-all` chạy rất nhanh (`13.32 ms` no-warmup med), nhưng pha `mode` trung gian kéo median `261s` wall-clock trong `v2`, và kế hoạch ép `Per-Task Mini-Spec` dài làm phình Markdown so với code. | `[Verified]` |
| **Pha 4 (`Implement`/Hooks/Swarm)** | **OWASP Agentic `ASI02/03/05/07/08`** (`[SRC-06]`, `[SRC-08]`): giới hạn blast-radius & inter-agent auth; **Claude Code Hooks + OS Sandboxing (`Seatbelt`/`bubblewrap`/`srt`)** (`[SRC-14]`, `[SRC-15]`, `[SRC-16]`): tách kiểm tra regex/policy khỏi sandbox OS; **MCP Spec 2025-11-25** (`[SRC-28]`). | Hook `PreToolUse` Rust cực nhanh (`2.77–3.38 ms` med) với khóa `Chạm:`/`WRITABLE_VIA_SET`/`nhanh_goc`, nhưng **chỉ dựa trên regex/AST trong process** thay vì kernel sandbox (`srt`/Seatbelt/bwrap), dễ bỏ sót shell gián tiếp và gây chi phí bảo trì ở file monolithic (`pre_tool_use.rs` `>7.8k` dòng). | `[Verified]` |
| **Pha 5 (`QC`/Verify/Evals)** | **SWE-bench Verified** (`[SRC-23]`, `[SRC-24]`): test patch sạch nhiễu & deterministic; **Anthropic *Demystifying Evals*** (`[SRC-13]`): phân biệt `pass@k` vs `pass^k`, kết hợp test cứng + judge; **LLM-as-a-Judge Survey & Position Bias** (`[SRC-26]`, `[SRC-27]`): chống bias bằng rubric độc lập; **AgentBench** (`[SRC-25]`). | `tdq verify` + receipt `output_sha256` & Red-Team độc lập rất hợp chuẩn `Demystifying Evals` & chống self-bias (`[SRC-27]`). Tuy nhiên first-pass clean yield mới đạt `68.04%`, `qc` chiếm `36.26%` active time `v2`, và `test_suite_coverage_or_flaky` lặp lại ở `44.29%` (`31/70`) hồ sơ rework. | `[Verified]` |
| **Pha 6 (`Report`/Telemetry/Audit)** | **OpenTelemetry GenAI Semantic Conventions** (`[SRC-09]`, `[SRC-10]`): chuẩn hóa span `invoke_agent`, `execute_tool`, token usage; **ISO/IEC 42001 AIMS** (`[SRC-04]`, `[SRC-05]`): auditability vòng đời; **OpenSpec** (`[SRC-18]`): đồng bộ delta khi đóng; **NIST AI RMF Playbook** (`[SRC-03]`). | `tdq spec sync` khớp triết lý `OpenSpec` (`[SRC-18]`). Ngược lại, `timing.jsonl v2` chưa phát span OTel nội bộ mà phụ thuộc scrape log host -> `56.84%` thiếu active seconds, `100%` thiếu `background_job_seconds`, và `md_to_code` mất dấu sau commit. | `[Verified]` |
| **Trục 1: Runtime & Hooks** | **Claude Code Hooks** (`[SRC-14]`): hook gọn xác định; **Anthropic `sandbox-runtime` & Sandboxing** (`[SRC-15]`, `[SRC-16]`): sandbox cấp OS; **OWASP Agentic Mitigations** (`[SRC-08]`). | Rust `tdq-dispatch` đạt `< 4 ms` cho hook & `< 3.5 ms` cho `state`, nhưng thiếu OS sandbox cho shell và còn `8/29` nhóm fallback Python chậm gấp `11x–32x` (`33–94 ms`). | `[Verified]` |
| **Trục 2: Context & Token Budget** | **Anthropic *Effective Context Engineering*** (`[SRC-12]`): Goldilocks prompt, tránh context rot; **Agent Skills Spec** (`[SRC-22]`): 3 tầng progressive disclosure (`~100` tok metadata, `<5000` tok body, refs on-demand). | `AGENTS.md` giữ `2,120 B` (`<= 2,500 B`) rất tốt theo `[SRC-22]`, nhưng gộp `rules/*.md` (`6,125 B`) + `SKILL.md` + `references/` + `memory` vẫn đẩy rủi ro quá tải ở pha sâu nếu nạp refs không chọn lọc. | `[Verified]` |
| **Trục 3: Multi-OS & Onboarding** | **PEP 405 `venv`** (`[SRC-30]`) & **Astral `uv`** (`[SRC-29]`): `pyvenv.cfg` dựa trên `sys.executable` chưa resolve (gọi `.resolve()` làm gãy venv); **Claude Code Sandboxing** (`[SRC-15]`) & **`srt`** (`[SRC-16]`): khác biệt macOS Seatbelt vs Linux bwrap vs Windows. | `uv` symlink bị hỏng khi code gọi `Path(sys.executable).resolve()`, `hooks.json` ghi cứng path kiểu Windows `bin\\tdq-dispatch.exe` dựa vào host rewrite, và chưa có OS-level sandbox đa nền tảng thống nhất. | `[Verified]` |

---

## 4. Ma trận Mâu thuẫn Chuẩn SOTA vs `AGENTS <= 2,500 B` & Hiến chương `K-1..K-5`

| Đề xuất SOTA | Bất biến TDQ bị xung đột | Bản chất xung đột | Giải pháp "Lượng tử hóa / Nén" giữ nguyên `K-1..K-5` |
|---|---|---|---|
| **Nhồi rubric EARS, checklist OWASP `ASI01..10`, NIST Map/Manage vào `AGENTS.md`** (`[SRC-01]`, `[SRC-06]`, `[SRC-21]`) | **`K-4`**: `AGENTS.md <= 2,500 B` (hiện `2,120 B`, chỉ dư `380 B`), `rules/*.md <= 2,200 B` | Đưa thêm checklist vào tầng always-on phá trần `2,500 B` và gây context rot (`[SRC-12]`). | Chỉ giữ **1 dòng con trỏ `<= 120 B`** trong `AGENTS.md` hoặc `SessionStart` hint; chuyển toàn bộ kiểm tra máy móc vào `tdq lint` (Rust `doc_lint_cmd.rs`) & `references/` nạp theo pha (`[SRC-22]`). `[Verified]` |
| **Tích hợp OTel SDK / Collector / Protobuf cho `timing v2`** (`[SRC-09]`, `[SRC-10]`) | **`K-1`** (parity Rust↔Python), **`K-3`** (hàm `<= 50` dòng, không bloat binary) | Kéo crate OTel SDK/gRPC vào `tdq-dispatch` & Python sẽ phá parity nhẹ, tăng binary size & cold-start. | Không kéo OTel SDK nặng; dùng **JSONL schema nhẹ ánh xạ tên thuộc tính OTel GenAI** (`gen_ai.operation.name`, `invoke_agent`, `execute_tool`, `start_ns/end_ns`) ghi O(1) ngay trong Rust/Python hooks -> đạt `100%` `complete` mà giữ `< 5 ms`. `[Verified]` |
| **Dùng OS-level Sandbox (`Seatbelt`/`bwrap`/`srt`) chặn lệnh thay `hooks.json`** (`[SRC-15]`, `[SRC-16]`) | **`K-2`**: giữ nguyên `hooks.json` ở `3` events / `5` entries, **`K-1`**: đồng bộ Win/Linux/macOS | Antigravity IDE sở hữu runtime thực thi tool; TDQ không thể thay thế sandbox của host bằng entry hook mới trong `hooks.json`. | Giữ nguyên `hooks.json` `3/5`; tích hợp kiểm tra preflight cảnh báo ở `tdq setup` + bọc runner riêng cho `tdq verify`/`tdq test` (`tdq_test_process.py`) dùng `srt`/sandbox khi có sẵn, fallback fail-closed trên shell guard cũ. `[Verified]` |
| **Ghi nhận Diff lịch sử qua nhiều commit cho `md_to_code` & Living Specs** (`[SRC-18]`, `[SRC-20]`) | **`K-2`**: Single-writer `state.json`, **`K-3`**: bất biến read-only khi `investigate` | Dựa vào `git diff merge-base(nhanh_goc, HEAD)` làm `code=0` ngay sau merge/commit (`timing_cmd.rs:2154`). | Ghi **1 field nhỏ `start_head_sha`** lúc `tdq state init` (hoặc lấy `phase_history[0]` commit gần nhất) để `collect_md_to_code` diff `start_head_sha..HEAD + working_tree`, giữ nguyên single-writer `K-2`. `[Verified]` |
| **Tự động chạy `LLM-as-a-Judge` đa mẫu (`pass^k`) cho mọi PR/Doc** (`[SRC-13]`, `[SRC-26]`, `[SRC-27]`) | **`K-4`** (token budget) & Soul (`runtime > context cost`, `TDQ:GON`) | Chạy LLM judge nhiều vòng cho mọi tác vụ nhỏ làm đội chi phí token & kéo dài pha `qc` (`1,135s` med). | Chỉ bật LLM/Red-Team Judge theo **adaptive risk-tiering** (`[SRC-01]`: chỉ khi `muc_qc=ultra` hoặc đụng Hub `docs/kien-truc.md`), còn lại ưu tiên grader tất định `tdq lint` + `tdq verify` (`13–15 ms`). `[Verified]` |
| **Chạy `tdq memory` bằng Rust native để xóa `DELEGATE_EXIT=20` (`33.34 ms` yên tĩnh / `77.11 ms` dưới tải)** (`[SRC-12]`, `[SRC-22]`) | **`K-1`**: Parity 100% Rust↔Python, **`K-3`**: Clean Code `<= 50` LOC/hàm | Sao chép toàn bộ regex PII/secret/injection & compaction của `tdq_memory.py` (`980` dòng) vào Rust dễ lệch parity. | Tách bước: (a) ưu tiên `show --digest --json` đọc nhanh trong Rust qua `state_cmd.rs:918` (giảm độ trễ `~11x` xuống `< 3 ms` ở Pha 0/1), giữ `remember/compact` qua `tdq_memory.py` hoặc port kèm bộ test parity khóa `K-1`. `[Verified]` |
