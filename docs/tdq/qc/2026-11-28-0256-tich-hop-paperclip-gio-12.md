# QC — Tích hợp các cơ chế tương thích từ Paperclip và mở rộng Domain Pack (Giỏ 1 + Giỏ 2)

Ngày: 2026-11-28 · Plan: ../plan/2026-11-28-0256-tich-hop-paperclip-gio-12.md (Vòng 1 — đã đóng 4 task fix `QC1.1`–`QC1.4`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Dev Behavior QC Card

- Auto Meta-Gate: PASS (3/3 checks, 0.29s) — `doc_lint` 0 lỗi, `i18n_check` 0 lỗi trên 18 file, `git_co_author` 0 lỗi
- Luồng đổi: Mở rộng từ 4 lên 8 gói lĩnh vực mặc định (thêm `security`, `devops`, `designer`, `cto`) đồng bộ Python–Rust kèm kiểm kiểu và giải hòa `priority`; thêm khóa cộng dồn `append_*` và 6 preset chỉ đọc ở `mcp_policy.py` (chặn lệnh ghi/phá hủy kể cả khi nằm ngoài `write_prefixes` và chống nâng cấp từ `workspace_root`); che khóa bí mật chống ReDoS + quét 4 mẫu chèn lệnh trước khi che trên stdout `tdq_ccr.py` (giữ `.raw` SHA-256 nguyên vẹn) và che secret trên tệp `.txt` của Rust `storage.rs`; tự ghi Blackboard `needs_verify` ở `subagent_stop.py` khi writer thiếu phiếu bàn giao hợp lệ hoặc thiếu `test_result` (kể cả khi giả mạo status ngoài enum).
- Chạy thử thật (Before → After + Bằng chứng tươi): `tools/build_agy_plugin.py` (`OK`, `py=93`, `mjs=3`, `md=22`, `ref_md=68`), `cargo test --locked` (`46 passed`, `0 failed`), `tdq_test.py smoke-e2e --changed` (`419 passed`, `239 subtests`, `0 failed`, `302.03s`), `tdq_test.py tron-bo --workers auto --fresh --reuse off` (`5037 passed`, `38 skipped`, `3134 subtests`, `cases=5075`, `0 failed`, `324.71s`), đo thực tế ReDoS `"-key"*2000` giảm từ `5.09s` xuống `0.0067s`.
- Rủi ro còn lại: 3 binary Rust Linux/macOS (`tdq-dispatch-linux-x86_64`, `tdq-dispatch-darwin-arm64`, `tdq-dispatch-darwin-x64`) giữ nguyên bản đóng gói sẵn trên đĩa và sẽ được CI `.github/workflows/build-rust-hooks.yml` biên dịch lại sau khi user duyệt push; `muc_qc=full` không chạy live runtime test (`4a`).

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Domain Pack (`8` gói ASCII, schema check, `priority`, `<= 50` dòng/hàm) | `py -3 -X utf8 -m unittest tests/test_tdq_domains.py -v` | 18/18 OK (`max_fn=37L`, 8 pack ASCII) | PASS |
| Q2 | MCP Policy (`append_*`, `6` preset chỉ đọc, chặn phá hủy/ghi, `<= 50` dòng/hàm) | `py -3 -X utf8 -m unittest tests/test_mcp_policy.py -v` | 17/17 OK (`max_fn=38L`, vá HIGH #1/#3) | PASS |
| Q3 | Secret Redaction (chống ReDoS), Prompt Injection Guard & Rust CCR `.txt` | `py -3 -X utf8 -m pytest tests/test_setup_status.py tests/test_tdq_ccr.py tests/test_codex_run.py -q` | 125 passed, 2 skipped, 89 subtests (`-key*2000`: `0.0067s`) | PASS |
| Q4 | Claim-vs-Proof ở `SubagentStop` (ghi Blackboard `needs_verify`, chặn spoof status) | `py -3 -X utf8 -m pytest tests/test_agent_upgrade_mvp.py tests/test_read_gate.py -q` | 52 passed, 45 subtests (gồm ca spoof `"ok"`) | PASS |
| Q5 | Rust Build Windows, Parity `23` mã AGY & Đóng gói Portable | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` & `pytest tests/test_rust_dispatch_parity.py tests/test_setup_bundle_e2e.py tests/test_build_portable.py -q` | Cargo 46 passed; Pytest 103 passed, 4 subtests (`len(AGY_CODES)==23`) | PASS |
| Q6 | Trọn bộ kiểm thử kho, Meta-Gate & `i18n_check` (`muc_qc=full`) | `tdq_meta_gate.py`, `tdq_test.py smoke-e2e --changed`, `tdq_test.py tron-bo --workers auto --fresh --reuse off` | Meta-Gate PASS 3/3; smoke-e2e 419 passed; tron-bo 5037 passed / 38 skipped / 0 failed | PASS |
| QC-F1 | Auto Meta-Gate, Changed-Flow E2E Smoke & Full Suite + `tdq_test.py so` | `tdq_meta_gate.py`, `smoke-e2e --changed`, `tron-bo`, `tdq_test.py so` | `full-suite runs: 1 of budget 2`, `radius misses: 0`, `executed=5075` | PASS |
| QC-F2 | Hồi quy vùng chạm (mọi module trên `Chạm:` đều có test thật) | `tdq_test.py tron-bo` + test đích từng cụm `T1.1`–`T3.1`, `QC1.1`–`QC1.4` | 0 module thiếu test, 0 hồi quy | PASS |
| QC-F3 | Ràng buộc kiến trúc spec §5 (`docs/kien-truc.md`) | Kiểm AST import, `i18n_check`, `gate_guidance.json`, `test_build_portable.py` | 0 import `hooks/` từ `scripts/`; không ghi trực tiếp `state.json`; 0 script mới ngoài `APPROVED_RUNTIME_MODULES`; 23 mã AGY | PASS |
| QC-F4 | Clean code, Security Audit (`tdq-security-reviewer`), `ruff`, `cargo clippy` | AST max line cap, `ruff check --select F,E,B`, `cargo clippy --locked`, `tdq-security-reviewer` | Mọi hàm sửa `<= 42L` (`tdq_domains` 37L, `mcp_policy` 38L); 0 lỗi logic `ruff`/`clippy`; 5/5 phát hiện bảo mật đã vá và kiểm lại xanh | PASS |

## Bằng chứng

### Vòng phát hiện & vá bảo mật (`QC1.1`–`QC1.4`)

```text
Audit tdq-security-reviewer (diff dev..HEAD) phát hiện 5 điểm (3 HIGH, 1 MEDIUM, 1 LOW) và Auto Meta-Gate phát hiện 25 dòng tiếng Việt UI sẵn có chưa gắn i18n-allow:
1. HIGH #1 (mcp_policy.py & pre_tool_use.rs): classify_tool_tier gán read cho append_trusted_servers trước khi kiểm destructive -> đã đảo kiểm destructive trước, giới hạn nhánh default read cho baseline_trusted & trusted.
2. HIGH #2 (setup_status.py): ReDoS O(N^3) ở _RE_CO_LENH/_RE_THAM_SO/_JSON_KEY_PATTERN (3.2KB "-key"*800 mất 5.09s) -> đã giới hạn quantifier {0,64}/{0,47}; đo lại "-key"*2000 = 0.0067s, "?key"*2000 = 0.0024s, "A_KEY_"*1000 = 0.0007s.
3. HIGH #3 (pre_tool_use.rs): load_mcp_baseline đọc workspace_root trước EMBEDDED_MCP_POLICY_JSON -> đã khóa thuần vào EMBEDDED_MCP_POLICY_JSON.
4. MEDIUM #4 (storage.rs): redact_ccr_secrets đồng bộ đủ 9 regex (PEM, escaped JSON, vendor-prefixed JSON, quoted env, Digest, Bearer/Basic, URL query, ENV, JWT).
5. LOW #5 (pre_tool_use.rs & subagent_stop.py): validate kiểu bool/work_kind trong merge_domain_pack_obj; đổi guard subagent_stop thành status in ("failed", "blocked") để chặn spoof status ngoài enum ("ok").
6. Auto Meta-Gate: gắn # i18n-allow trên 1 dòng chuẩn ở subagent_stop.py và 24 dòng chuỗi UI tiếng Việt sẵn có ở setup_status.py -> Auto Meta-Gate PASS (3/3 checks, 0.29s).
```

### QC-F1 — Auto Meta-Gate, Build AGY, Parity, Smoke E2E & Full Suite (`tron-bo`)

```text
[build_agy_plugin] status=OK sha=603be0ad ast_checked_py=93 mjs_checked=3 md_checked_budget=22 ref_md_checked_budget=68
Auto Meta-Gate: PASS (3/3 checks, 0.29s)
  doc_lint: checked 7 file(s), errors=0
  i18n_check: checked 18 file(s), errors=0
  git_co_author: errors=0

[cargo test --locked] 42 passed (lib) + 4 passed (bin) = 46 passed; 0 failed
[cargo clippy --locked --all-targets] 0 errors; 0 warnings in modified files
[pytest parity + bundle + portable] 103 passed, 4 subtests passed in 118.64s
[tdq_test.py smoke-e2e --changed] 419 passed, 4656 deselected, 239 subtests passed in 302.03s (status=PASS)
[tdq_test.py tron-bo --workers auto --fresh --reuse off] 5037 passed, 38 skipped, 3134 subtests passed in 324.71s (cases=5075, status=PASS, exit=0)
[tdq_test.py so] full-suite runs: 1 of budget 2 · radius misses: 0
```

### QC-F3 & QC-F4 — AST, Kiến trúc & Clean Code

```text
scripts/tdq_domains.py: max_fn=37L (_build_parser:634) bad_hooks_import=[]
scripts/mcp_policy.py: max_fn=38L (approve_tool:564) bad_hooks_import=[]
scripts/setup_status.py: max_fn=42L (_run_tool:203) bad_hooks_import=[]
scripts/tdq_ccr.py: max_fn=42L (ingest_bytes:258) bad_hooks_import=[]
hooks/scripts/subagent_stop.py: max_fn=40L (_record_stop_outcomes:150) bad_hooks_import=[]
default_packs=8 ascii_all=True · all_agy_codes=23 · TDQ_LOG=1/0 verified
```

## Lệch spec chờ duyệt

không có

## Kết luận

PASS toàn bộ (6/6 hạng mục DoD `Q1`–`Q6` và 4/4 hạng mục cố định `QC-F1`–`QC-F4` đạt PASS sau 1 vòng vá bảo mật `QC1.1`–`QC1.4`; 0 lỗi trên 5075 test case Python và 46 test Rust).
