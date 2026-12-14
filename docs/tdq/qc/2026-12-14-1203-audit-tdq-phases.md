# BIÊN BẢN KIỂM ĐỊNH ĐỘC LẬP (`ultra`) — Kiểm toán Toàn Pha TDQ Workflow v2.7.0

Ngày: 2026-12-14 · Mã yêu cầu: `2026-12-14-1203-audit-tdq-phases` · Vòng: 2 (`QC1.1`) · Mức QC: `ultra` · Work kind: `investigate`
Hồ sơ kiểm định: `QC-RES` + `QC-I1..I4` · Baseline: `dev@fef3b905` · Vai trò: Independent Ultra QC Tester (`tdq-qc-tester`)
**Phán quyết: `PASS` (`Q1..Q5` ĐẠT · `0 CRITICAL` · `0 HIGH` · `0 MEDIUM`)**

---

## 1. Bảng Tổng Hợp Kiểm Định `Q1..Q5` (DoD Plan `T3.1`)

| Hạng mục | Tiêu chí kiểm định (`Spec §6` / `Plan DoD`) | Lệnh chạy tươi | Kết quả đo được | Phán quyết |
|---|---|---|---|---|
| **Q1 (`QC-I1`)** | Đủ `4` shard hoàn chỉnh (`shard-1..4`), không placeholder, `0` cặp task trùng file | `TDQ_LOG=0 python3 -B -c "...glob('shard-*.md')..."` | `4` shard (`92/71/99/116` dòng), digest `1,301..1,410` ký tự, `placeholder=False` | **PASS** |
| **Q2 (`QC-I2`)** | `100%` issue có `file:line` trên `fef3b905`; `run_bench.py` `n>=20`, `235` `timing.jsonl` `v1/v2`, `3` stack `/tmp` & tách `macOS Runtime` vs `Static Win/Linux` | `TDQ_LOG=0 python3 -B .../run_bench.py --verify-only` | `status: PASS`, `saved_n_runs: 20`, `timing_total_rows: 235`, `qc_total_files: 219`, `live_probe_n: 20` (`2.835/2.741/2.413 ms`), `15/15` `file:line` khớp 100% | **PASS** |
| **Q3 (`QC-I3`)** | `git status` & `git diff` sạch `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, `/tmp/tdq_audit_*` sạch | `git status --porcelain -- hooks plugins scripts skills rules tests .github` & `find ... -name '*.pyc'` | `0` tệp bẩn ngoài `docs/tdq/`, `0` tệp `.pyc`, `0` thư mục dư trong `/tmp/tdq_*` | **PASS** |
| **Q4 (`QC-RES`)** | `>= 1` chuẩn/pha+trục, `sources.jsonl` Tier-1/2 `>= 2` nguồn độc lập/claim, live `HTTP 200`, Bảng Mâu thuẫn & `100%` tag `[Verified/Inferred/Disputed]` | `curl -ILs -o /dev/null -w '%{http_code}'` trên `31/31` URLs & kiểm schema | `31/31` URLs trả `HTTP 200`, `tiers={1,2}` (`0` Tier-3), phủ `7` pha + `3` trục (`2..11` nguồn/mục), `AGENTS.md = 2,120 B <= 2,500 B`, `tdq lint research/*.md` exit `0` | **PASS** |
| **Q5 (`QC-I4`)** | Kiểm định độc lập toàn diện (`tdq-qc-tester`), `0` fake test/shortcut, `tdq lint qc/*.md` exit `0` | `TDQ_LOG=0 .../tdq-dispatch-darwin-arm64 tdq lint docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` | Tự kiểm chéo toàn bộ số đo, không có mock/giả lập né kiểm chứng, `tdq lint` exit `0` | **PASS** |

*(Ghi chú phạm vi: `Q6` là cổng xuất Báo cáo hai vùng và Archify Drilldown HTML thuộc Wave 4 `T3.2`, thực hiện ngay sau khi biên bản `T3.1` chốt `PASS`.)*

---

## 2. Kiểm Định `QC-I1..I4` & Anti-Shortcut Audit

| Cổng | Nội dung kiểm chứng độc lập | Bằng chứng tươi trên `dev@fef3b905` | Kết quả |
|---|---|---|---|
| **QC-I1** | Độ phủ `7` pha (`Pha 0..6`), `3` trục (`Runtime`, `Context`, `Multi-OS`), `4` shard và `49` bản ghi hợp nhất | `shard-1..4.md` đủ digest `<= 1,500` ký tự (`1,301`, `1,351`, `1,322`, `1,410`); `evidence.jsonl` có `49` dòng = `12+14+12+11` từ `shard-1..4.ev.jsonl`, `49/49` ID duy nhất, `0` thiếu khóa bắt buộc, `49/49` có `file:line`, `100%` `confidence` hợp lệ | **PASS** |
| **QC-I2** | Tái chạy benchmark, kiểm chứng số liệu `timing.jsonl` & `qc/*.md`, ranh giới `macOS Runtime` vs `Static Win/Linux` | `run_bench.py` chạy thật `n=20` subprocess (không mock `time.sleep` hay stub JSON), tạo workspace tạm cô lập với fixture SDD 2.0 hợp lệ; đếm độc lập `timing.jsonl` cho `total=235` (`140` `v1` + `95` `v2`, rò `"idle"` `139/140` + `95/95` = `234/235`, `obs_v2=41/95`, `md_to_code=1/95`) và `219` tệp `docs/tdq/qc/*.md`; `shard-3` & `research.md` tách rõ nhãn `macOS Runtime` vs `Static Win/Linux` | **PASS** |
| **QC-I3** | Ranh giới chỉ-đọc mã nguồn & vệ sinh môi trường | `git status --porcelain -- hooks plugins scripts skills rules tests .github` rỗng; `git diff -- hooks ...` rỗng; `find plugins/tdq-workflow-agy scripts tests -name '*.pyc'` rỗng; `/tmp/tdq_audit_*` và `/tmp/tdq_bench_*` đều rỗng (`[]`) | **PASS** |
| **QC-I4** | Chống gian lận, phản biện Red-Team & kiểm tra `TDQ_LOG=1/0` | `TDQ_LOG=1` trên `tdq timing show` in log ISO-8601 ra `stderr`; `TDQ_LOG=0` tắt sạch log `stderr`. Không phát hiện `assert True`, mock logic lõi hay gộp runtime macOS sang Win/Linux. Phát hiện nhỏ ghi nhận (LOW, không ảnh hưởng PASS): `EV-S2-07` và `EV-S3-12` trong `evidence.jsonl` gắn `"confidence": "Verified"` ở mức bằng chứng mã nguồn, còn `research.md` tách rạch ròi tác động runtime Win/Linux là `[Inferred]` và mô hình `tdq bench mo-phong` là `[Disputed]` — giữ nguyên tính nhất quán | **PASS** |

---

## 3. Đối Chiếu Trực Tiếp `15` Tham Chiếu `file:line` trên `dev@fef3b905`

| # | Tham chiếu (`file:line`) | Nội dung trích dẫn trong Shards / Research | Quan sát đọc trực tiếp trên `dev@fef3b905` | Khớp |
|---|---|---|---|---|
| 1 | `hooks/rust/tdq-dispatch/src/cli/mod.rs:70,88-115` | `frontdoor_help_text` liệt kê `memory`, `dispatch_native_group` bỏ sót `"memory"` | Đúng: dòng 70 in `memory      Working memory...`, nhánh `match group` dòng 89–113 không có `"memory"` → rơi `_ => DELEGATE_EXIT` | **PASS** |
| 2 | `scripts/defaults/domains/hardware-iot.json:40` | Từ đơn `"nhung"` nằm trong `keywords_vi_ascii` | Đúng: dòng 40 là `"nhung",` trong mảng `keywords_vi_ascii` | **PASS** |
| 3 | `scripts/defaults/domains/deep-research.json:4,14-41` | `"research"` chỉ nằm trong `aliases`, `keywords_en` thiếu từ đơn `"research"` | Đúng: dòng 4 `"aliases": ["research-rca", "research", "rca"]`, `keywords_en` dòng 14–27 chỉ có `"deep research"` | **PASS** |
| 4 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:186,3301-3317` | `is_scoped_artifact_role` gộp `"tdq-reviewer" \| "reviewer"` và chạy trước `is_readonly_role` | Đúng: dòng 186 khớp `"tdq-reviewer" \| "reviewer"`, dòng 3301 kiểm `is_scoped_artifact_role` trước dòng 3312 `is_readonly_role` | **PASS** |
| 5 | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:407,2029-2034` | Chặn `role_opt.is_some()` tại `is_agy_brain_artifact_target` và chặn `swarm add workspace="share"` | Đúng: dòng 407 `if role_opt.is_some() { return false; }`; dòng 2029–2034 trả deny `"Swarm writers must use workspace='branch' (never 'share')."` | **PASS** |
| 6 | `scripts/tdq_test_receipt.py:66,170` | `_runtime_identity()` truyền `Path(sys.executable)` chưa `.resolve()` vào `_file_digest()` kích hoạt `ValueError` khi `is_symlink()` | Đúng: dòng 65–66 kiểm `if path.is_symlink(): raise ValueError(...)`, dòng 170 truyền `Path(sys.executable)` (khác dòng 169 đã `.resolve()`) | **PASS** |
| 7 | `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs:755-774,1177-1186` | `memory_harvest_enabled` chỉ đọc 2 file `tdq-config.json`; `step_timing` & `step_memory` chạy bất kể `step_phase` | Đúng: dòng 761 chỉ duyệt `["plugins/tdq-workflow-agy/tdq-config.json", "tdq-config.json"]`; dòng 1181–1183 chạy `step_timing`, `step_phase`, `step_memory` tuần tự | **PASS** |
| 8 | `scripts/tdq_memory.py:793-817` | `_extract_markdown_sections` chỉ lọc `("\|---", "<!--")` nên nuốt dòng tiêu đề bảng Markdown | Đúng: dòng 812 `if stripped.startswith(("\|---", "<!--")): continue`, không lọc dòng header bảng `\| ... \|` | **PASS** |
| 9 | `skills/tdq-qc-report/references/report-template.md:21` | Hướng dẫn đóng phiên bằng `tdq state set phase=idle` | Đúng: dòng 21 là `tdq state set phase=idle` | **PASS** |
| 10 | `scripts/doc_lint.py:1342` | Dùng `str \| None` ở module-level khi chưa có `from __future__ import annotations` | Đúng: dòng 1342 là `_SCRIPT_FLAGS_CACHE: dict[tuple[str, int, int, str \| None], set[str]] = {}` | **PASS** |
| 11 | `install.py:327-342` | `smoke_test_rust_binary` kiểm `expected_version` và ném `RuntimeError` nếu fail mà không có `cargo` | Đúng: dòng 327 kiểm `smoke_test_rust_binary(native_bin, expected_version=expected_version)`, dòng 342 `raise RuntimeError(msg)` | **PASS** |
| 12 | `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:2653-2689,3147-3168,4673` | `check_report_before_idle` gợi ý `scripts/tdq_archify.py`; `check_post_approval_lock` chặn `nhanh_goc` trước `validate_nhanh_goc_set`; không có `state show` | Đúng: dòng 2686 in `python3 scripts/tdq_archify.py render...`; dòng 3160 kiểm `spec_ok \|\| plan_ok \|\| quick_ok` không kiểm `phase != "idle"`; dòng 4673 `Invalid command: show` | **PASS** |
| 13 | `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:345-356` | `handle_stop_deep_only` tính `dod_total - dod_done_count` ở `phase=qc` và chặn 2 lượt nếu `dispatched_count == 0` | Đúng: dòng 345–356 kiểm `open_count`, `has_in_flight = tick.dispatched_count > 0`, `streak > 2` | **PASS** |
| 14 | `skills/tdq-spec/SKILL.md:14` & `skills/tdq-deep/SKILL.md:6` | `tdq-spec/SKILL.md:14` giữ `§1` ở Zone 1; `tdq-deep/SKILL.md:6` ghi `(v2.6.1)` | Đúng: dòng 14 ghi `Zone 1 (... §1, §2c, §3d)`; dòng 6 ghi `# TDQ Deep Path & Express Orchestrator (v2.6.1)` | **PASS** |
| 15 | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs:61-77` & `scripts/tdq_test.py:104-106` | `verify_cmd` chỉ nhận 1 ID và dùng `cmd /C` trên Windows; `DATA_EXTS` thiếu `.lock` | Đúng: `verify_cmd.rs:61-77` kiểm 1 `target_id` và `Command::new("cmd").args(["/C", cmd])`; `tdq_test.py:104-106` thiếu `.lock` | **PASS** |

---

## 4. Kiểm Định `QC-RES` & Xác Thực Sống `31/31` URLs (`sources.jsonl`)

### 4.1 Tiêu chí `QC-RES`
- **Phân hạng nguồn:** `31/31` nguồn đều thuộc `tier in {1, 2}` (`26` Tier-1, `5` Tier-2; `0` Tier-3).
- **Độ phủ pha & trục (`>= 1` chuẩn/mục, `>= 2` nguồn độc lập/claim):** `Pha 0` (`10`), `Pha 1` (`5`), `Pha 2` (`6`), `Pha 3` (`6`), `Pha 4` (`8`), `Pha 5` (`11`), `Pha 6` (`9`), `Axis-1-Runtime` (`9`), `Axis-2-Context` (`2`), `Axis-3-MultiOS` (`4`). Mọi khuyến nghị ở `research.md §3` và `§5` đều neo `>= 2` nguồn độc lập.
- **Bảng Mâu thuẫn & Hiến chương `K-1..K-5`:** Có đủ Bảng Mâu thuẫn ở `research.md §4` (`7` hàng), giữ nguyên `AGENTS.md` = `2,120 B` (`<= 2,500 B`), `hooks.json` `3/5` (`K-2`), `schema_version = 6`.
- **Nhãn tin cậy (`100%` `[Verified/Inferred/Disputed]`):** Mọi bảng và nhận định trong `research.md` gắn nhãn đầy đủ, tách bạch `[Inferred]` cho tác động runtime Win/Linux và `[Disputed]` cho mô hình `tdq bench mo-phong` (`75.0` vs `83.0` phút) và ước lượng `~chars/4`.

### 4.2 Kết quả kiểm tra sống toàn bộ `31` URLs (`curl -ILs`)

| ID | Tier | Pha / Trục | HTTP Live | URL (`sources.jsonl`) |
|---|---|---|---|---|
| `SRC-01` | 1 | `Pha 0,5,6` | `200` | `https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-ai-rmf-10` |
| `SRC-02` | 1 | `Pha 0,1,6` | `200` | `https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence` |
| `SRC-03` | 1 | `Pha 0,6` | `200` | `https://www.nist.gov/itl/ai-risk-management-framework/nist-ai-rmf-playbook` |
| `SRC-04` | 2 | `Pha 0,6` | `200` | `https://cloud.google.com/security/compliance/iso-42001` |
| `SRC-05` | 2 | `Pha 0,6` | `200` | `https://learn.microsoft.com/en-us/compliance/regulatory/offering-iso-42001` |
| `SRC-06` | 1 | `Pha 0,4,Axis-1` | `200` | `https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/` |
| `SRC-07` | 1 | `Pha 0,4,Axis-1` | `200` | `https://genai.owasp.org/llm-top-10/` |
| `SRC-08` | 1 | `Pha 4,Axis-1` | `200` | `https://genai.owasp.org/resource/agentic-ai-threats-and-mitigations/` |
| `SRC-09` | 1 | `Pha 5,6,Axis-1` | `200` | `https://opentelemetry.io/docs/specs/semconv/gen-ai/` |
| `SRC-10` | 1 | `Pha 6,Axis-1` | `200` | `https://github.com/open-telemetry/semantic-conventions-genai` |
| `SRC-11` | 1 | `Pha 0,1,3,4` | `200` | `https://www.anthropic.com/engineering/building-effective-agents` |
| `SRC-12` | 1 | `Pha 0,1,Axis-2` | `200` | `https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents` |
| `SRC-13` | 1 | `Pha 5,6` | `200` | `https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents` |
| `SRC-14` | 1 | `Pha 4,Axis-1` | `200` | `https://code.claude.com/docs/en/hooks` |
| `SRC-15` | 1 | `Pha 4,Axis-1,3` | `200` | `https://code.claude.com/docs/en/sandboxing` |
| `SRC-16` | 1 | `Pha 4,Axis-1,3` | `200` | `https://github.com/anthropic-experimental/sandbox-runtime` |
| `SRC-17` | 1 | `Pha 1,2,3` | `200` | `https://github.com/github/spec-kit` |
| `SRC-18` | 2 | `Pha 2,3,6` | `200` | `https://github.com/Fission-AI/OpenSpec` |
| `SRC-19` | 1 | `Pha 2,3,5` | `200` | `https://kiro.dev/docs/specs/` |
| `SRC-20` | 1 | `Pha 2,3` | `200` | `https://kiro.dev/docs/specs/best-practices/` |
| `SRC-21` | 2 | `Pha 2` | `200` | `https://alistairmavin.com/ears/` |
| `SRC-22` | 1 | `Pha 0,1,Axis-2` | `200` | `https://agentskills.io/specification` |
| `SRC-23` | 1 | `Pha 5` | `200` | `https://openai.com/index/introducing-swe-bench-verified/` |
| `SRC-24` | 2 | `Pha 5` | `200` | `https://www.swebench.com/` |
| `SRC-25` | 1 | `Pha 5` | `200` | `https://arxiv.org/abs/2308.03688` |
| `SRC-26` | 1 | `Pha 5` | `200` | `https://arxiv.org/abs/2411.15594` |
| `SRC-27` | 1 | `Pha 5` | `200` | `https://arxiv.org/abs/2406.07791` |
| `SRC-28` | 1 | `Pha 4,Axis-1` | `200` | `https://modelcontextprotocol.io/specification/2025-11-25` |
| `SRC-29` | 1 | `Pha 5,Axis-3` | `200` | `https://docs.astral.sh/uv/` |
| `SRC-30` | 1 | `Pha 5,Axis-3` | `200` | `https://docs.python.org/3/library/venv.html` |
| `SRC-31` | 1 | `Pha 2,3` | `200` | `https://www.ietf.org/rfc/rfc2119.txt` |

---

## 5. Nhật Ký Lệnh Chạy Tươi (`Fresh Evidence Gate`)

1. `git status --porcelain -- hooks plugins scripts skills rules tests .github` → `""` (`exit 0`); `git rev-parse --short HEAD` → `fef3b905`.
2. `find plugins/tdq-workflow-agy scripts tests -name '*.pyc'` → `0` tệp; `Path('/tmp').glob('tdq_audit_*')` → `[]`.
3. `TDQ_LOG=0 python3 -B docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/run_bench.py --verify-only` → `{"verify_only": true, "status": "PASS", "saved_n_runs": 20, "timing_total_rows": 235, "qc_total_files": 219, "live_probe_n": 20, "live_pre_tool_allow_med_ms": 2.835, "live_pre_tool_deny_med_ms": 2.741, "live_delegate_exit_20_med_ms": 2.413}` (`exit 0`).
4. `wc -l docs/tdq/timing.jsonl` → `235`; kiểm phân tích độc lập: `v1=140`, `v2=95`, `idle_v1=139/140`, `idle_v2=95/95`, `obs_v2=41/95`, `md_to_code=1/95`.
5. `ls -la plugins/tdq-workflow-agy/bin/` & `strings tdq-dispatch-linux-x86_64` → xác nhận `tdq-dispatch 2.4.0 (` (`Dec 8 00:45`); `~/.local/bin/tdq` → `BROKEN_SYMLINK`.
6. `TDQ_LOG=1` vs `TDQ_LOG=0` trên `tdq-dispatch-darwin-arm64 tdq timing show` → `TDQ_LOG=1` in dòng log `[2026-12-14T...] tdq-dispatch cli timing:...`, `TDQ_LOG=0` tắt sạch log `stderr`.
7. `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md` → `exit 0`.
8. `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` → kiểm sau khi ghi tệp QC (xác nhận `exit 0`).

---

## 6. Kiểm Chứng Tươi Vòng 2 (`QC1.1`: `#58` + `#60`)

| Hạng mục sửa `QC1.1` | Lệnh / Tệp kiểm chứng tươi | Kết quả đo được thực tế | Phán quyết |
|---|---|---|---|
| **1. `run_bench.py --verify-only`** | `TDQ_LOG=0 python3 -B .../run_bench.py --verify-only` | `status: PASS`, `saved_n_runs: 20`, `timing_total_rows: 235`, `qc_total_files: 219`, `live_probe_n: 20` (`2.801 / 2.878 / 2.405 ms`) | **PASS** |
| **2. `bench_results.json` (`isolated-cold` vs `no-warmup`, `rc=2`)** | Đọc trực tiếp `bench_results.json` + chạy `tdq state show` | Đã tách `measurement_mode` (`6/15` `isolated-cold`, `9/15` `no-warmup`), ghi đủ `first_run_ms`, bổ sung `warm_deny_streak_analysis` (`2.925 -> 3.139 ms`, `+7.3%`, `append_turn_row` tại `storage.rs:925-928`); xác nhận live `tdq state show` trả `rc = 2` (`Invalid command: show`) | **PASS** |
| **3. `timing_qc_summary.json` (`219` baseline)** | Đọc trực tiếp `timing_qc_summary.json` & `mine_qc_archive` (`run_bench.py`) | Loại trừ chính xác `2026-12-14-1203-audit-tdq-phases.md` (`on_disk=220` -> `total_files=219`); bộ lọc `_QC_ZERO_NEG_RE`/`_QC_PASS_ROW_RE` bỏ false positive → **`149/219` (`68.04%`)** clean first-pass, **`70/219` (`31.96%`)** rework (`47/219` đa vòng) | **PASS** |
| **4. `sources.jsonl` (`SRC-26/27` Tier-2)** | Đọc trực tiếp `sources.jsonl` (`31` dòng) | `SRC-26` & `SRC-27` đã hạ đúng xuống `tier: 2` (`24` Tier-1 + `7` Tier-2, `0` Tier-3, `31/31` HTTP `200`) | **PASS** |
| **5. `evidence.jsonl` (`EV-S2-07`)** | Kiểm schema `49` dòng `evidence.jsonl` | `49/49` bản ghi, `49` ID duy nhất, `EV-S2-07` có `confidence_note` tách rõ lỗi mã nguồn `[Verified]` và dự báo Swarm `[Inferred]/[Disputed]` | **PASS** |
| **6. `research.md` (`159` dòng, đa tổ chức, tokenizer, `tdq lint`)** | `wc -l`, đọc `§1..§5`, chạy `tdq lint` | `159` dòng, `tdq lint` exit `0`; `§1.3` ghi rõ cột `Mixed Tok (R13 refs + ~ch/4 khác)`; `§2.1` khớp từng số `bench_results.json` & `rc = 2`; `§4` Bảng Mâu thuẫn có `3–4` tổ chức Tier-1/2 độc lập cho cả `7/7` hàng | **PASS** |
| **7. `QC-I3` ranh giới chỉ-đọc** | `git status --porcelain -- hooks plugins scripts skills rules tests .github` & `find ... -name '*.pyc'` | `0` tệp thay đổi ngoài `docs/tdq/`, `0` `.pyc`, `0` thư mục dư `/tmp/tdq_*` | **PASS** |

**KẾT LUẬN TỔNG QUÁT (`tdq-qc-tester`, Vòng 2 `QC1.1`):** `VERDICT: PASS` (`0` lỗi `CRITICAL`/`HIGH`/`MEDIUM`; đủ điều kiện chốt `T3.1` và mở `T3.2`).
