# PLAN — Triệt tiêu giọng văn điện tín & áp dụng Gói A cho TDQ-Workflow

Ngày: 2026-12-19 · Spec: ../spec/2026-12-19-0058-fix-tdq-friendly-concise-voice.md (bản 1.2, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent (MẶC ĐỊNH lúc duyệt nếu bạn không đổi; bạn được đổi sang `--mode main` lúc duyệt)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia làm 3 đợt để vừa chạy song song an toàn vừa bảo vệ các tệp lõi đang vận hành hệ thống. Đợt đầu tách 2 luồng con độc lập cho luật nền và mẫu phỏng vấn, còn trưởng nhóm trực tiếp xử lý phần thông báo và bộ lọc vì chạm mã hook Rust. Hai đợt sau lần lượt đồng bộ bộ cài, khóa chỉ số ngữ cảnh, biên dịch đủ 4 hệ điều hành và kiểm tra lại toàn bộ hệ thống.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`subagent` mặc định chạy `inherit`, không bật `/swarm` trừ khi user yêu cầu rõ).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1 `T1.1, T1.2`) | `tdq-implementer` (2 nhánh độc lập) | `inherit` | `high` | Mỗi luồng giữ `Workspace: branch` tách biệt tuyệt đối |
| `implement` (Wave 1 `T1.3, T1.4` + Wave 2 `T2.1, T2.2`) | Leader trên nhánh `feat` | `inherit` | `high` | `T1.3..T1.4` giữ trên Leader theo `file-luat` (chạm hooks); `T2.1..T2.2` đóng gói tuần tự |
| `qc / audit` (Mức `ultra`) | `tdq-qc-tester` + `tdq-reviewer` | `inherit` | `high` | Kiểm định độc lập & rà diff trước khi báo cáo |
| `report` (Báo cáo & HTML) | Leader | `inherit` | `high` | Tổng hợp báo cáo 2 vùng, Archify HTML & trình chat |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c` và bản xem trước Archify HTML đang hiệu lực (`status=current`):
- **Trước:** Tin nhắn ngắn gắt mang mã máy nội bộ, cột bảng phỏng vấn bị nén chữ và các tên công nghệ quen thuộc bị phạt mật độ dấu nhấn nên trợ lý hay tự dịch gượng.
- **Sau:** Câu mở đầu tự nhiên hai đối tượng, tách rạch ròi mã hệ thống khỏi lời thoại người dùng, miễn trừ tên công nghệ phổ biến và phát cảnh báo mềm tùy chọn không chặn báo cáo cũ.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-5` (`docs/kien-truc.md`: parity Rust <-> Python, single-writer `state.json`, `<= 50` LOC/fn, `TDQ_LOG=0`, giữ `hooks.json` `3/5` và `schema_version=6`, `root -> build_agy_plugin.py -> sync_plugin_scripts.py --check`).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `domain-chat-voice.md` & `_DOMAIN_RULE_SPECS` / `_AGENTS_MD_V2` | `tools/patches/agy_manifests.py` (`T1.1`) | `plugins/tdq-workflow-agy/rules/*.md` (`T2.1`), `tests/test_agy_v2_budget.py` |
| `voice-and-examples-vi.md` (`<!-- i18n-allow -->` fences) & bảng `Lựa chọn / Điểm được / Điểm cần cân nhắc` | `skills/tdq-qc-report/references/voice-and-examples-vi.md`, `skills/tdq-deep/SKILL.md`, `agents/*.md` (`T1.2`) | `presentation-standards.md`, `plugins/tdq-workflow-agy/{skills,agents}/` (`T2.1`), `tests/test_presentation_standards.py` |
| `RULE_LINE`, `[TDQ:CHAT-INTERVIEW]`, `[TDQ:PROGRESS]`, `GUIDANCE_TABLE` (`24` mã) | `tools/patches/gate_guidance.{py,json}`, `session_start.rs`, `pre_tool_use/mod.rs`, `storage.rs`, `scripts/tdq_state_render.py` (`T1.3`) | `protocol.rs:843` (`format_4part_card`), `tests/test_gate_guidance.py`, `tests/test_plan_tick.py` |
| `is_common_tech_noun`, `--warn` CLI + `CALQUE_WARNINGS` (`WARN` via `log_msg`) | `vi_prose.rs`, `doc_lint_cmd/mod.rs`, `scripts/doc_lint.py` (`T1.4`) | `tests/test_rust_parity_doc_lint.py`, `tests/test_tdq_log_rust_cli.py`, `T3.1`, `T3.2` |
| `3` bản `token-budget.json` & bản cài đặt plugin LF | `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/.../defaults/token-budget.json` (`T2.1`) | `tools/build_agy_plugin.py --verify`, `scripts/sync_plugin_scripts.py --check`, `T2.2` |
| `4/4` target nhị phân (`3` thư mục) & Master Registry | `bin/`, `prebuilt/`, `plugins/.../bin/`, `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/` (`T2.2`) | `tools/install_agy_plugin.py --backup`, `tdq archify status --json` |

## P1 — Triển khai song song 4 tầng Gói A
- [x] **T1.1** (e15m) Bổ sung `domain-chat-voice.md` & tinh gọn rule nền trong `agy_manifests.py` — Test: `.venv/bin/python3 -B -m pytest tests/test_voice_rules_budget.py -q`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` các khóa bắt buộc (`Strict Explicit-Only Swarm`, `` `swarm.ask_on_open = false` ``, `/swarm`, `plain chat`, `presentation-standards.md`, `3-5`, `BLUF`, `expand`, `RIGHT`, `WRONG`, `<= 2`, `<= 30`, `chất lượng > runtime > context cost`, `Markdown`, `Exclusions & Escape`, `Ambiguity/user choices`, `ask_question`, `E2E 1-turn`, `pause --loai`, `Research anytime`) và tuyệt đối `0` chữ `"swarm"` (không phân biệt hoa/thường) trong `AGENTS.md`
  - Chạm: `tools/patches/agy_manifests.py`
  - Sinh ra: `tests/test_voice_rules_budget.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: Spec §3c Layer 1 rules & `_DOMAIN_RULE_SPECS` | Produces: Updated `tools/patches/agy_manifests.py` generating `domain-chat-voice.md` within `9,200 B`
  - Neo & Công cụ: Edit `tools/patches/agy_manifests.py` tại `generate_two_tier_rules` (`L251`) & `generate_manifest_and_readme` (`L260`); TDD file `tests/test_voice_rules_budget.py`
  - Trước → Sau: `rules/*.md` chỉ còn dư `425 B` thiếu luật giọng văn 2 đối tượng → rút gọn ~`450–650 B` câu trùng, thêm `domain-chat-voice.md` tiếng Anh giữ `AGENTS <= 2,150 B` và tổng `<= 9,200 B`
  - Tiêu chí chấp nhận (EARS): KHI chạy `generate_two_tier_rules()`, HỆ THỐNG PHẢI sinh `domain-chat-voice.md` chuẩn tiếng Anh với `AGENTS.md <= 2,150 B`, mỗi file `<= 2,200 B`, tổng `<= 9,200 B`, idempotent và `0` vi phạm test contract
  - Logic cốt lõi: Rút gọn diễn giải lặp ở `_AGENTS_MD_V2`, `domain-deep-workflow.md` và `domain-mcp-first.md` (giữ nguyên mọi từ khóa assertions); thêm quy tắc `domain-chat-voice.md` (trả lời 2 đối tượng, tránh calque, không rò thẻ nội bộ, không bọc backtick quanh tên quen thuộc/số đếm)
  - Ca góc hiểm & Assert: Chạy `generate_two_tier_rules()` 2 lần liên tiếp cho kết quả byte giống nhau · `assert agents_bytes <= 2150 and total_rules_bytes <= 9200`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Kiểm tra `find_references` của `generate_two_tier_rules` trước bước đỏ | Ra: Bản vá `agy_manifests.py` & `tests/test_voice_rules_budget.py` | Kiểm: `.venv/bin/python3 -B -m pytest tests/test_voice_rules_budget.py -q` | Không dùng cho: Không sửa `gate_guidance` hay `skills/`
  - Dùng: `tdq-implementer`, `tdq-reviewer`, `tdq-qc-tester`
    - Để: Triển khai biệt lập trên nhánh worktree ở Wave 1 rồi rà soát trước khi hợp nhất | Ra: Diff sạch cô lập cho Tầng 1 | Kiểm: `tdq test vung-cham` xanh 100% | Không dùng cho: Không chạy trực tiếp `install_agy_plugin.py` ở nhánh con

- [x] **T1.2** (e20m) Nâng cấp mẫu phỏng vấn, `voice-and-examples-vi.md` & hướng dẫn subagent — Test: `.venv/bin/python3 -B -m pytest tests/test_voice_skills_examples.py -q && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/i18n_check.py skills/ agents/`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` các khóa bắt buộc (`Plain-Chat Everywhere Contract`, `Plain-Chat Interview 2.0`, `references/interview.md`, `## Hỏi đáp`, `TDQ-PRES-1..6`, `When it applies`, `What to do`, `Self-check`, `BLUF`, `Jargon Translation`, `Muốn hiểu sâu thêm?`, `Layer 2a/2b`, `set phase=analyze`, `mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`, `phase="mode"`, `tdq state modes`, `escalate-to-build`, `reset-breaker`) và `SKILL.md <= 100` dòng
  - Chạm: `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/product-discovery.md`, `skills/tdq-qc-report/references/presentation-standards.md`, `agents/tdq-explorer.md`, `agents/tdq-implementer.md`, `agents/tdq-qc-tester.md`, `agents/tdq-reviewer.md`
  - Sinh ra: `skills/tdq-qc-report/references/voice-and-examples-vi.md`, `tests/test_voice_skills_examples.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `2026-12-18-0500` research `reference-templates-vi.md` | Produces: Dual-audience English skills + fenced Vietnamese examples (`<!-- i18n-allow -->`)
  - Neo & Công cụ: Edit `skills/tdq-deep/SKILL.md` (`L33-36`), `interview.md`, `product-discovery.md`, `presentation-standards.md`, `agents/tdq-*.md`; Write `voice-and-examples-vi.md` & `tests/test_voice_skills_examples.py`
  - Trước → Sau: Bảng phỏng vấn ép `<= 15 từ/ô` + xả nhãn `B3 Mirror` / `Bucket` / `Mặt CHỌN` và `presentation-standards.md` chạm `3,301/3,500` tok → dùng bảng `Lựa chọn | Điểm được | Điểm cần cân nhắc`, dẫn mẫu 2 đối tượng qua `voice-and-examples-vi.md` tiếng Anh + fence `<!-- i18n-allow -->`
  - Tiêu chí chấp nhận (EARS): NƠI mở phỏng vấn `analyze`, xuất báo cáo hoặc trả tóm tắt subagent, HỆ THỐNG PHẢI hướng dẫn trình bày 2 đối tượng không calque, giữ mọi tệp `references/*.md <= 3,500` tok, `always_on <= 5,000 B` và `i18n_check.py = 0`
  - Logic cốt lõi: Đồng bộ `tdq-deep/SKILL.md`, `interview.md` và `product-discovery.md` bỏ nén cột và chống rò nhãn nội bộ; viết `voice-and-examples-vi.md` tiếng Anh kèm các khối ví dụ `<!-- i18n-allow -->` từ bộ 5 ngữ cảnh; thêm nhắc viết tóm tắt thân thiện vào `agents/tdq-*.md`
  - Ca góc hiểm & Assert: Kiểm không có tiếng Việt nằm ngoài khối fence `<!-- i18n-allow -->` · `assert always_on <= 5000 and len(deep_skill_lines) <= 100`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Xác nhận không sót tham chiếu hỏng trong `skills/` và `agents/` | Ra: Bộ file skills/agents cập nhật chuẩn `K-4` | Kiểm: `i18n_check.py skills/ agents/` trả `0` dòng lỗi | Không dùng cho: Không tự sửa `plugins/tdq-workflow-agy/` (để `T2.1` build từ gốc)
  - Dùng: `tdq-implementer`, `tdq-reviewer`, `tdq-qc-tester`
    - Để: Triển khai trên nhánh cô lập Wave 1 | Ra: Skills, templates, subagent prompts & `tests/test_voice_skills_examples.py` | Kiểm: `pytest` & `i18n_check.py` xanh | Không dùng cho: Không chỉnh `doc_lint` hay Rust code

- [x] **T1.3** (e20m) Làm mềm `gate_guidance`, sửa `RULE_LINE` / `[TDQ:CHAT-INTERVIEW]` / `[TDQ:PROGRESS]` — Test: `.venv/bin/python3 -B -m pytest tests/test_gate_guidance.py tests/test_plan_tick.py tests/test_voice_guidance_hooks.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` `24` mã `ALL_AGY_CODES`, `format_4part_card` tại `protocol.rs:843` (`**[TDQ:...]**` + `FOUR_PART_LABELS`), `[TDQ:CHAT-INTERVIEW]` & `"Pure Visual Markdown Tables"` (`mod.rs:197`), từ khóa `GIT`/`APPROVE` và `"đợt này phân/mở thêm"` + `{done}/{total}` ở `plan tick`
  - Chạm: `tools/patches/gate_guidance.py`, `tools/patches/gate_guidance.json`, `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs`, `scripts/tdq_state_render.py`
  - Sinh ra: `tests/test_voice_guidance_hooks.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `GUIDANCE_TABLE` (`gate_guidance.py`), `RULE_LINE` (`session_start.rs:17`), `pre_tool_use/mod.rs:197`, `format_plan_tick_progress_note` (`L2735`/`L1092`) | Produces: Softened `gate_guidance` JSON + anti-leak instructions preserving internal JSON markers
  - Neo & Công cụ: Edit `tools/patches/gate_guidance.{py,json}`, `session_start.rs` (`RULE_LINE` `L17`), `pre_tool_use/mod.rs` (`L197`), `storage.rs` (`L2735-2765`), `tdq_state_render.py` (`L1092-1123`)
  - Trước → Sau: `RULE_LINE` ép AI in `✓ [TDQ:<CODE>]`, `mod.rs:197` ép `(1 line Pro, 1 line Risk, 1 line Example)`, `gate_guidance` dùng giọng hành chính (`VÙNG FILE được cấp`) → bỏ ép in thẻ máy, đổi sang chỉ thị diễn đạt tự nhiên và làm mềm `24` mục hướng dẫn
  - Tiêu chí chấp nhận (EARS): KHI hook Rust hoặc `tdq_state_render.py` phát hướng dẫn hay tiến độ, HỆ THỐNG PHẢI giữ nguyên mã `[TDQ:...]` trong payload JSON và `format_4part_card`, nhưng nhắc AI dịch thành lời tự nhiên và không xả thẻ máy ra chat
  - Logic cốt lõi: Đồng bộ `gate_guidance.py` <-> `gate_guidance.json` (làm mềm `chuyen_gi`/`vi_sao`/`lam_gi`/`PLAIN`, giữ nguyên khóa test); cập nhật `RULE_LINE` (`session_start.rs:17`) hướng dẫn không in `✓ [TDQ:<CODE>]`; chỉnh `mod.rs:197` bỏ ghi chú telegraphic; giữ parity Rust <-> Python ở `format_plan_tick_progress_note`
  - Ca góc hiểm & Assert: Kiểm mọi entry `model_hint` ASCII `<= 160` chars, không chứa `BANNED_CHARS`, `TDQ_LOG=0` không in stderr · `assert "duyệt" in lam_gi and "[TDQ:CHAT-INTERVIEW]" in reason`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Kiểm `find_references` của `format_plan_tick_progress_note` và `RULE_LINE` trên Rust + Python | Ra: Bản vá `gate_guidance` + Rust hooks + `tdq_state_render.py` | Kiểm: `test_gate_guidance.py`, `test_plan_tick.py`, `test_voice_guidance_hooks.py` & `cargo test --locked` PASS | Không dùng cho: Không sửa `doc_lint` hay `vi_prose.rs`
  - Dùng: `tdq-implementer`, `tdq-reviewer`, `tdq-qc-tester`
    - Để: Triển khai trên nhánh cô lập Wave 1 | Ra: Rust + Python hooks parity & tests | Kiểm: Rust + Python tests xanh | Không dùng cho: Không sửa `rules/` hay `skills/`

- [x] **T1.4** (e25m) Cài miễn trừ danh từ công nghệ `R16`/`R18` & cờ `--warn` (`calque`) đồng bộ Rust <-> Python — Test: `.venv/bin/python3 -B -m pytest tests/test_voice_lint_parity.py tests/test_doc_lint.py tests/test_sdd2_p1_lint.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet`
  - Req: `§1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` chặn đường dẫn `/`, `hàm()`, `--flag`, token generic `` `a` `b` `c` `d` `` (`mod.rs:822`), toàn bộ báo cáo lịch sử `exit 0` và `0 B stderr` khi `TDQ_LOG=0`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/vi_prose.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/mod.rs`, `scripts/doc_lint.py`
  - Sinh ra: `tests/test_voice_lint_parity.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `r18_loi` (`vi_prose.rs:594`, `doc_lint.py:2737`), `run_doc_lint_cmd` (`mod.rs:483`), `main` (`doc_lint.py:3745`) | Produces: Identical tech-noun allowlist + `--warn` CLI flag + calque soft warnings
  - Neo & Công cụ: Edit `vi_prose.rs` (`L425-625`), `doc_lint_cmd/mod.rs` (`help_text` `L475`, `run_doc_lint_cmd` `L483`), `scripts/doc_lint.py` (`L2630-2760`, `_help_text` `L3736`, `main` `L3745`)
  - Trước → Sau: Từ `` `Chrome` ``, `` `Rust` ``, `` `Hook` `` bị đếm vào ngưỡng `<= 3` bt/`100` từ gây bẫy dịch gượng; không có cảnh báo calque → miễn trừ danh từ công nghệ an toàn ở cả Rust & Python + thêm cảnh báo calque qua `log_msg` / `--warn`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq lint` hoặc `doc_lint.py` trên Zone 1 chứa danh từ công nghệ phổ thông, HỆ THỐNG PHẢI bỏ qua đếm mật độ backtick (nhưng vẫn chặn `/`, `()`, `--`, `` `a` `b` `c` `d` ``), bóc `--warn` trước kiểm tra `DELEGATE_EXIT` / đường dẫn thiếu, mặc định phát `WARN` qua `log_msg` (`0 B` khi `TDQ_LOG=0`) và chỉ in `[WARN]` `stdout` khi truyền `--warn` (`exit 0`)
  - Logic cốt lõi: Xây dựng hàm `is_common_tech_noun(tok)` khớp tập danh từ chuẩn ở cả Rust & Python (`Chrome`, `Git`, `Rust`, `Python`, `Node`, `Hook`, `Keychain`, `mock keychain`, `Tailscale`, `MCP`, `API`, `HTTP`, `JSON`, `HTML`, ...); bóc `--warn` trước check flag ở `mod.rs:499` & `doc_lint.py:3763`, đồng bộ `help_text`; thêm bộ regex `CALQUE_WARNINGS` trả cảnh báo mềm không tăng số `violation`
  - Ca góc hiểm & Assert: `--warn path.md` không kích hoạt `DELEGATE_EXIT=20` hay `rc=2`; Zone 1 chứa *"cặp cờ kho khóa giả lập"* với `TDQ_LOG=0` trả `stderr == ""` và `stdout == ""` · `assert rs.stdout == py.stdout and rs.returncode == 0`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Kiểm `find_references` của `r18_loi` & `_r18_check_density` trước bước đỏ | Ra: Bộ lint Rust + Python đồng nhất 100% | Kiểm: `test_voice_lint_parity.py`, `test_doc_lint.py`, `test_sdd2_p1_lint.py`, `cargo test --locked` | Không dùng cho: Không chạm `gate_guidance` hay `rules/`
  - Dùng: `tdq-implementer`, `tdq-reviewer`, `tdq-qc-tester`
    - Để: Triển khai & test parity TDD trên nhánh cô lập Wave 1 | Ra: `vi_prose.rs`, `mod.rs`, `doc_lint.py`, `tests/test_voice_lint_parity.py` | Kiểm: 100% parity Rust <-> Python xanh | Không dùng cho: Không đóng gói binary ở Wave 1

## P2 — Khóa Token, Đồng bộ Plugin & Đóng gói 4/4 Hệ điều hành
- [x] **T2.1** (e15m) Cài `.venv-tokens`, khóa `3` bản `token-budget.json` & build plugin (`root -> plugin -> sync --check`) — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/token_budget.py --kiem && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/sync_plugin_scripts.py --check && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/ && .venv/bin/python3 -B -m pytest tests/test_agy_v2_budget.py tests/test_presentation_standards.py tests/test_swarm_docs_opt_in.py -q`
  - Req: `§1c#M1, §1c#M2, §1c#M6` · Ngoài phạm vi: `CẤM` chạy `sync_plugin_scripts.py` (không có `--check`) trước khi `build_agy_plugin.py` chạy để tránh ghi đè ngược bản gốc `scripts/`
  - Chạm: `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/interview.md`, `plugins/tdq-workflow-agy/skills/tdq-deep/references/product-discovery.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/presentation-standards.md`, `plugins/tdq-workflow-agy/agents/tdq-explorer.md`, `plugins/tdq-workflow-agy/agents/tdq-implementer.md`, `plugins/tdq-workflow-agy/agents/tdq-qc-tester.md`, `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`, `plugins/tdq-workflow-agy/scripts/doc_lint.py`, `plugins/tdq-workflow-agy/scripts/tdq_state_render.py`
  - Sinh ra: `plugins/tdq-workflow-agy/rules/domain-chat-voice.md`, `plugins/tdq-workflow-agy/skills/tdq-qc-report/references/voice-and-examples-vi.md`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`
  - Giao tiếp: Consumes: Edited root files from `T1.1..T1.4` | Produces: Synced 6-surface LF plugin bundle + identical 3-copy `token-budget.json`
  - Neo & Công cụ: Setup `.venv-tokens`, run `tools/build_agy_plugin.py --allow-host-only-skew`, sync 3 lock copies, `sync_plugin_scripts.py --check`
  - Trước → Sau: Kho chưa có `.venv-tokens`, các bản sửa Wave 1 mới nằm ở gốc chưa đóng gói sang `plugins/` → đủ `3` bản `token-budget.json` khớp SHA-256 LF và `6` bề mặt khớp 100%
  - Tiêu chí chấp nhận (EARS): KHI xây dựng plugin từ các tệp nguồn Wave 1, HỆ THỐNG PHẢI dùng `anthropic-tokenizer==0.1.0` tính lại khóa token `<= 3,500` tok/tệp, đồng bộ `3` bản `token-budget.json` khớp từng byte LF và giữ `always_on <= 5,000 B`
  - Logic cốt lõi: Tạo `.venv-tokens` cài `anthropic-tokenizer==0.1.0`; chạy `token_budget.py` cập nhật `docs/tdq/token-budget.json` & `scripts/defaults/token-budget.json`; chạy `tools/build_agy_plugin.py --allow-host-only-skew` (nếu `build_agy_plugin` tự cập nhật `manifest.json`/`README.md` ngoài `§2b`, ghi nhận ngay qua `tdq state lech add --kind scope`); xác nhận `sync_plugin_scripts.py --check` và `token_budget.py --kiem` ra `0` findings
  - Ca góc hiểm & Assert: So sánh byte-for-byte cả 3 bản `token-budget.json` và không có `CRLF` (`b"\r\n"`) · `assert lock1 == lock2 == lock3`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Kiểm tra diagnostics sạch trên các file Python/Markdown sau hợp nhất Wave 1 | Ra: Bản plugin sync 6 bề mặt + 3 lock token đồng nhất | Kiểm: `token_budget --kiem`, `sync_plugin_scripts --check`, `pytest` | Không dùng cho: Chưa đóng gói nhị phân `4/4` cross-OS (thuộc `T2.2`)

- [x] **T2.2** (e25m) Biên dịch lại `4/4` target Rust, đồng bộ `3` thư mục binary, cập nhật Master + `sync-master`, mô phỏng đa HĐH & cài plugin local — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_agy_plugin.py --verify && PYTHONDONTWRITEBYTECODE=1 tdq archify status --json && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/tdq_simulate_verify.py --json && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/install_agy_plugin.py --backup && .venv/bin/python3 -B -m pytest tests/test_core_behavior_recovery.py tests/test_rust_parity_doc_lint.py -q`
  - Req: `§1c#M5` · Ngoài phạm vi: `CẤM` bỏ qua bước `cargo build --release` do bản cũ cùng version `2.9.0`; `CẤM` ghi đè hỏng Mac binary hoặc treo SSH quá `15s` khi Windows/Linux tắt
  - Chạm: `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch-darwin-x64`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch.exe`, `bin/SHA256SUMS`, `bin/bin-versions.json`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-darwin-arm64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-darwin-x64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-linux-x86_64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch.exe`, `hooks/rust/tdq-dispatch/prebuilt/SHA256SUMS`, `hooks/rust/tdq-dispatch/prebuilt/bin-versions.json`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-x64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/SHA256SUMS`, `plugins/tdq-workflow-agy/bin/bin-versions.json`, `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/*`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: Updated Rust crates (`T1.3`, `T1.4`) & staged plugin (`T2.1`) | Produces: Rebuilt `4/4` binaries in `3` dirs with fresh SHA-256/metadata, mapped `domain-chat-voice.md` in Master Registry, and installed local plugin
  - Neo & Công cụ: Chạy cargo build release cho cả 4 target OS/arch, tái tạo checksum và bin-versions đồng bộ 3 thư mục, map rule mới trước khi chạy sync-master, chạy simulate verify, kiểm SSH Win/Linux và install plugin local
  - Trước → Sau: Bản `build_agy_plugin.py` thấy cùng version `2.9.0` sẽ bỏ qua build và `coverage_contract` sẽ chặn `domain-chat-voice.md` nếu thiếu khai báo → ép `cargo build --release` đủ `4/4` target, map rule vào Master Registry, `sync-master` xanh và plugin local cập nhật
  - Tiêu chí chấp nhận (EARS): NẾU LỖI preflight SSH Windows/Linux quá `15s` hoặc thiếu toolchain MSVC trên Mac, HỆ THỐNG PHẢI giữ nguyên bản dự phòng (`rollback`) không làm hỏng Mac binary và chuyển chế độ fallback offline có log chứng cứ rõ; khi build xong đủ `4/4` target và map rule xong thì `verify_release_bundle()`, `tdq archify status` (`current`) và `install_agy_plugin.py --backup` PHẢI trả `exit 0`
  - Logic cốt lõi: Ép build mới từng target (không ỷ lại cache `2.9.0` của `build_agy_plugin`), ghi đè nguyên tử vào `prebuilt/`, `bin/`, `plugins/.../bin/` với `SHA256SUMS` & `bin-versions.json` mới khớp SHA-256; map `plugins/tdq-workflow-agy/rules/domain-chat-voice.md` vào `sys_rules_core.json`/`master.model.json` rồi chạy `tdq archify sync-master`; kiểm tra trên Mac + SSH Win/Linux (`ConnectTimeout=10`, retry `1`) rồi chạy `install_agy_plugin.py --backup`
  - Ca góc hiểm & Assert: `bin-versions.json` chứa đủ `sha256`, `version`, `version_output`, `target` mới nhất cho cả `4` file; host Win/Linux tắt không treo pipeline · `assert targets_verified == 4 and verify_status == "OK"`
  - Dùng: `tdq-workflow-agy_lsp` (MCP)
    - Để: Kiểm tra lại workspace sau build & sync Master Registry | Ra: `4/4` nhị phân khớp trên `3` thư mục & plugin local đã cài | Kiểm: `tools/build_agy_plugin.py --verify` & `tdq archify sync-master` | Không dùng cho: Không tự động commit, bump tag hay push Git

## P3 — Log & test bắt buộc
- [x] **T3.1** (e6m) Kiểm định dịch vụ log bật mặc định và tắt sạch `0 B` khi `TDQ_LOG=0` (gồm cảnh báo `calque`) — Test: `.venv/bin/python3 -B -m pytest tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v21_trinh_bay.py -q`
  - Req: `§1c#M4, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` hành vi `TDQ_LOG` trên toàn bộ CLI khác
  - Sinh ra: `docs/tdq/qc/2026-12-19-0058-fix-tdq-friendly-concise-voice.md`
  - Cần: `T2.2`
  - Giao tiếp: Consumes: Built `tdq-dispatch` & `doc_lint.py` | Produces: Verified `TDQ_LOG=0/1` stdout/stderr evidence in QC report
  - Neo & Công cụ: Run both `tdq lint` & `doc_lint.py` under `TDQ_LOG=0` and `TDQ_LOG=1` with and without `--warn`
  - Trước → Sau: Chưa kiểm chứng kênh `calque WARN` dưới `TDQ_LOG=0` sau nâng cấp → chứng minh `0 B stderr` khi `TDQ_LOG=0` và ISO-8601 stderr khi `TDQ_LOG=1`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq lint` hoặc `doc_lint.py` với `TDQ_LOG=0` trên file có `calque`, HỆ THỐNG PHẢI trả `stderr == ""`, `stdout == ""` (trừ khi bật `--warn`) và `exit 0`
  - Logic cốt lõi: Đối chiếu đầu ra Rust <-> Python trên mẫu sạch, mẫu vi phạm thật và mẫu `calque`; ghi log bằng chứng vào báo cáo QC
  - Ca góc hiểm & Assert: Chế độ `TDQ_LOG=0` không được rò log cảnh báo ra stderr · `assert muted.stderr == "" and muted.returncode == 0`
  - Dùng: `tdq-qc-tester`
    - Để: Kiểm định độc lập mức `ultra` hành vi logging | Ra: Chứng cứ trong `docs/tdq/qc/2026-12-19-0058-fix-tdq-friendly-concise-voice.md` | Kiểm: `test_tdq_log_rust_cli.py` + `test_tdq_log_v21_trinh_bay.py` PASS | Không dùng cho: Không sửa mã nguồn ở pha kiểm định

- [x] **T3.2** (e10m) Chạy trọn bộ kiểm định hồi quy Python, Rust `cargo test --locked` & rà báo cáo lịch sử — Test: `.venv/bin/python3 -B -m pytest tests/test_agy_v2_budget.py tests/test_presentation_standards.py tests/test_rust_parity_doc_lint.py tests/test_gate_guidance.py tests/test_doc_lint.py tests/test_plan_tick.py tests/test_core_behavior_recovery.py tests/test_swarm_docs_opt_in.py tests/test_doc_lint_approval_ux.py tests/test_sdd2_p1_lint.py tests/test_doc_lint_r20_multidomain.py tests/test_voice_rules_budget.py tests/test_voice_skills_examples.py tests/test_voice_guidance_hooks.py tests/test_voice_lint_parity.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet && PYTHONDONTWRITEBYTECODE=1 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/reports/`
  - Req: `§1c#M1, §1c#M2, §1c#M3, §1c#M4, §1c#M5, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ báo cáo lịch sử (`0` regression)
  - Sinh ra: `docs/tdq/artifacts/2026-12-19-0058-fix-tdq-friendly-concise-voice/qc-regression-evidence.md`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: Final compiled workspace + plugin | Produces: Full regression & historical lint sign-off
  - Neo & Công cụ: Execute full targeted Python test suites + `cargo test --locked` + `tdq lint docs/tdq/reports/`
  - Trước → Sau: Chưa tổng kiểm định toàn hệ thống sau khi nối cả 4 tầng và đóng gói → mọi bộ test cũ + mới và lịch sử báo cáo đều xanh 100%
  - Tiêu chí chấp nhận (EARS): KHI chạy toàn bộ kiểm định kết thúc, HỆ THỐNG PHẢI đạt `0` ca lỗi trên cả Python, Rust, kiểm định gói A mới và lịch sử `docs/tdq/reports/`
  - Logic cốt lõi: Ghi nhận từng mã exit và tổng số ca pass vào `docs/tdq/qc/`, kiểm tra `0 .pyc` rò trong `plugins/` và `scripts/`
  - Ca góc hiểm & Assert: Không để lọt file `.pyc` hay stale digest của `token-budget.json` · `assert pyc_count == 0 and cargo_failed == 0`
  - Dùng: `tdq-reviewer`, `tdq-qc-tester`
    - Để: Rà soát chéo toàn bộ diff & chạy QC độc lập mức `ultra` | Ra: Hồ sơ `docs/tdq/qc/2026-12-19-0058-fix-tdq-friendly-concise-voice.md` PASS | Kiểm: Toàn bộ lệnh ở `Test:` đạt `exit 0` | Không dùng cho: Không tự ý `commit`/`merge`/`push`

**Xong P3 khi**: Đủ `100%` task `T1.1..T3.2` xanh sạch, `docs/tdq/qc/2026-12-19-0058-fix-tdq-friendly-concise-voice.md` ghi đủ chứng cứ độc lập và `0` vi phạm tồn đọng.

## Cụm song song
- **Wave 1 (Song song kết hợp — `T1.1, T1.2` `Workspace: branch`; `T1.3, T1.4` giữ trên Leader theo `file-luat`):** `tdq team assign` phân 2 nhánh con độc lập cho `T1.1` (`tools/patches/agy_manifests.py`) và `T1.2` (`skills/` + `agents/`), còn Leader giữ `T1.3` (`gate_guidance` + Rust hooks) và `T1.4` (`doc_lint` + `vi_prose.rs`) vì chạm trực tiếp mã hook; `T_team = 101.0` phút so với `T_main = 136.0` phút (tiết kiệm `35.0` phút).
- **Wave 2 (Tuần tự — Leader trên nhánh `feat`):** `T2.1` đợi đủ 4 phần Wave 1 hợp nhất sạch rồi đồng bộ `root -> build_agy_plugin -> token-budget -> sync --check`; tiếp theo `T2.2` build `4/4` target nhị phân, cập nhật `3` thư mục `bin/`, `sync-master`, chạy mô phỏng đa HĐH và cài plugin local.
- **Wave 3 (Tuần tự — Kiểm định độc lập `ultra`):** `T3.1` -> `T3.2` do `tdq-qc-tester` và `tdq-reviewer` xác minh.

## Luật file nóng
- Wave 1 đã tách hoàn toàn các file chạm — không có file nóng dùng chung giữa `T1.1`, `T1.2`, `T1.3`, `T1.4`.
- Từ Wave 2 trở đi chạy tuần tự 1 luồng ghi (`T2.1 -> T2.2 -> T3.1 -> T3.2`) để `plugins/`, `token-budget.json` (`3` bản) và `bin/`/`prebuilt/`/`plugins/.../bin/` (`3` thư mục) luôn có đúng một chủ ghi duy nhất tại từng thời điểm.

## Quyền lệnh bảo vệ
- `git:worktree-clean` — Dọn worktree cô lập của 4 nhánh Wave 1 trước pha QC bằng `tdq team sweep --clean`
- `git:worktree-reset` — Đặt lại worktree trong phạm vi yêu cầu nếu phát sinh xung đột khi hợp nhất Wave 1
- `mcp:tdq-workflow-agy_lsp` — Cấp quyền dùng công cụ LSP kiểm tra tham chiếu và chẩn đoán biên dịch cho Rust & Python

## Definition of Done
- [x] Q1 Ngân sách byte `rules/` (`AGENTS <= 2,150 B`, mỗi file `<= 2,200 B`, tổng `<= 9,200 B`, `always_on <= 5,000 B`) & `i18n_check.py = 0` — `.venv/bin/python3 -B -m pytest tests/test_agy_v2_budget.py tests/test_voice_rules_budget.py -q && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/`
- [x] Q2 Trần token `<= 3,500` tok/tệp tham chiếu, đồng bộ byte LF `3` bản `token-budget.json` & `token_budget.py --kiem` = `0` — `.venv/bin/python3 -B scripts/token_budget.py --kiem && .venv/bin/python3 -B -m pytest tests/test_core_behavior_recovery.py tests/test_voice_skills_examples.py -q`
- [x] Q3 Bộ test Python lõi (`budget`, `presentation`, `guidance`, `parity`, `tick`, `recovery`, `swarm`, Gói A mới) đạt `100%` — `.venv/bin/python3 -B -m pytest tests/test_agy_v2_budget.py tests/test_presentation_standards.py tests/test_rust_parity_doc_lint.py tests/test_gate_guidance.py tests/test_doc_lint.py tests/test_plan_tick.py tests/test_core_behavior_recovery.py tests/test_swarm_docs_opt_in.py tests/test_voice_rules_budget.py tests/test_voice_skills_examples.py tests/test_voice_guidance_hooks.py tests/test_voice_lint_parity.py -q`
- [x] Q4 Rust `cargo test --locked` đạt `100%` & parity `R16`/`R18` + `--warn` + `TDQ_LOG=0` xanh — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet && .venv/bin/python3 -B -m pytest tests/test_voice_lint_parity.py tests/test_tdq_log_rust_cli.py -q`
- [x] Q5 Đủ `4/4` nhị phân khớp `SHA256SUMS` & `bin-versions.json` trên `bin/`, `prebuilt/`, `plugins/.../bin/`, `verify_release_bundle()` + `archify status` (`current`) PASS, mô phỏng đa HĐH & `install_agy_plugin.py --backup` exit `0` — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_agy_plugin.py --verify && PYTHONDONTWRITEBYTECODE=1 tdq archify status --json && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/tdq_simulate_verify.py --json && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/install_agy_plugin.py --backup`
- [x] Q6 Không lỗi hồi tố trên báo cáo lịch sử bằng nhị phân mới & sync `plugins/` khớp `0` drift — `PYTHONDONTWRITEBYTECODE=1 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/reports/ && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/sync_plugin_scripts.py --check`

## QC vòng 1
- Đang hoàn tất Wave 1 (`3/8` xong: `T1.1`, `T1.3`, `T1.4`); còn `T1.2` sửa 2 điểm cuối (`Pure Visual Markdown Tables` ở `skills/tdq-deep/SKILL.md` và dòng giọng văn ở `agents/tdq-reviewer.md`) trước khi vào `T2.1`.
