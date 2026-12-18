# Regression Evidence — `2026-12-19-0058-fix-tdq-friendly-concise-voice`

- Python 15-suite regression (`env -u TDQ_LOG`): `213 passed in 17.82s` (`exit 0`)
- Rust `cargo test --locked --quiet`: `261 passed; 0 failed` (unit) + `6 passed; 0 failed` (integration) (`exit 0`)
- `test_tdq_log_rust_cli.py` + `test_tdq_log_v21_trinh_bay.py`: `19 passed in 8.29s` (`exit 0`)
- `test_core_behavior_recovery.py` + `test_rust_parity_doc_lint.py`: `16 passed in 3.47s` (`exit 0`)
- `CALQUE_LOG_PARITY=OK` across `rust/python x TDQ_LOG=0/1 x --warn=0/1`
- `scripts/sync_plugin_scripts.py --check`: `0 drift item(s)` (`exit 0`)
- `scripts/token_budget.py --kiem`: `checked=16 findings=0` (`exit 0`)
- `scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/`: `0 Vietnamese line(s) in 37 file(s)` (`exit 0`)
- `docs/tdq/reports/` (243 files): `ALL_243_EXACT_MATCH= True` vs pre-Package-A backup binary (`241/243` clean, `2` pre-existing Nov `R16` >35w violations logged as `lech Q6`; `NEW_STDERR_BYTES=0` under `TDQ_LOG=0`)
- `PYC_COUNT_AFTER=0` after clearing 2 transient `.pyc` files in `scripts/__pycache__/`
