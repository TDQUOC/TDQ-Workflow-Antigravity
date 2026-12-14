# LIVING SPEC — interview

Updated: 2026-12-13
Source Specs: [2026-12-13-2031-tdq-sdd-2-0]

## Behavioral Contracts (EARS & Oracles)
| ID | Requirement (EARS) | Oracle | Invariant/Scope |
|---|---|---|---|
| IV-1 | **UI Popup Hard-Disable:** WHEN `interview.disable_ask_question_ui=true` (default in `tdq-config.json` and `InterviewConfig::default()`), `PreToolUse` (`handle_ask_tool`) SHALL deny `ask_question`, `ask_user_question`, and `AskUserQuestion` with `[TDQ:CHAT-INTERVIEW]` unless overridden by `docs/tdq/config.json` or `TDQ_DISABLE_ASK_QUESTION_UI=0`. | Example-GWT | `pre_tool_use.rs`, `config_cmd.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |
| IV-2 | **100% Markdown Table Channel:** ALWAYS when `interview.question_ui_mode="markdown_table"` (with `channel="plain_chat"`, `max_questions_per_round=4`, `option_include_example=true`), discovery interviews SHALL render Pure Visual Markdown Tables (`Lựa chọn \| Được \| Vỡ nếu \| Ví dụ cụ thể`) with `0` `<agent-embed>` or HTML interview widgets (enforced by `R17`). | Example-GWT | `tdq-config.json`, `interview.md`, `doc_lint_cmd.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |
| IV-3 | **Grounded Recommendation & Zero Meta Noise:** WHEN presenting contrastive trade-offs in `phase=analyze`, SYSTEM SHALL include a 2-line Grounded Recommendation (`Vì sao đề xuất` + `Chỉ chọn ... nếu`) or safe-default note, emit `0` meta-config questions (`muc_qc`, Swarm opt-in), and run `tdq domains route` (`.tdq-runtime/domain-probes.json`) plus `B3` (`product-discovery.md`) beforehand. | Example-GWT | `interview.md`, `product-discovery.md`, `tdq_domains.py` (`2026-12-13-2031-tdq-sdd-2-0`) |
| IV-4 | **Substantive Stop Turn Counting:** WHEN `Stop` (`handle_stop_deep_only`) runs during `phase=analyze` on a non-subagent turn, SYSTEM SHALL increment `analyze_chat_turns` in `.tdq-runtime/turn-meta-<sid>.json` ONLY IF `has_interactive_stop_turn` holds and `continuation_active != true` and `internal != true`. | Example-GWT | `stop_streak.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |
| IV-5 | **R21 Brief & Interview Exit Gate:** IF `slug >= 2026-12-13-0000` (`R21_MOC`), `tdq state set phase=spec` and `approve quick` SHALL refuse `exit 1` unless `brief_file` matches `docs/tdq/brief/<slug>.md`, passes `R21` (`## Nguyên văn`, `### B3`/`### Phạm vi đã chốt`, `### Giả định & Bẫy`, substantive `## Hỏi đáp`), AND `analyze_chat_turns >= 1`. | Example-GWT | `state_cmd.rs`, `tdq_state.py`, `doc_lint_cmd.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |
| IV-6 | **Verified `--no-ask-reason` Exemption:** IF `analyze_chat_turns == 0` at `set phase=spec` or `approve quick`, SYSTEM SHALL permit bypass ONLY WHEN `--no-ask-reason <prd\|deterministic\|followup>` matches `<!-- interview-skip: <type> — <reason >= 20 chars> -->` and `>= 2` entries in `### Giả định & Bẫy`. | Example-GWT | `state_cmd.rs`, `tdq_state.py`, `doc_lint_cmd.rs` (`2026-12-13-2031-tdq-sdd-2-0`) |

## Approved Decisions & Deviations
- `2026-12-13-2031-tdq-sdd-2-0`: Replaced interview `<agent-embed>` / HTML widgets with 100% Pure Markdown Tables (`question_ui_mode="markdown_table"`), reserving dual-surface Hologram HTML solely for `tdq archify render` reports without CDN Tailwind.
