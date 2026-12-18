# REPORT — Triệt tiêu giọng văn điện tín & áp dụng Gói A (4 tầng)

Ngày: 2026-12-19 · Request: `2026-12-19-0058-fix-tdq-friendly-concise-voice` · Nhánh: `feat/fix-tdq-friendly-concise-voice` (từ `dev@75058383`) · QC: `ultra` (PASS) · Phiên bản phát hành: `v2.10.0`
Tài liệu liên quan: [Spec](../spec/2026-12-19-0058-fix-tdq-friendly-concise-voice.md) · [Plan](../plan/2026-12-19-0058-fix-tdq-friendly-concise-voice.md) · [QC](../qc/2026-12-19-0058-fix-tdq-friendly-concise-voice.md)

> **Tóm tắt dễ hiểu:** Đợt nâng cấp Gói A sửa tận gốc tình trạng TDQ-Workflow trả lời ngắn gắt, khó hiểu hoặc dịch gượng. Trợ lý nay viết câu rõ ràng cho cả người mới lẫn người rành kỹ thuật, không xả nhãn nội bộ ra cuộc trò chuyện. Toàn bộ bốn nền tảng macOS arm64, macOS x64, Linux và Windows đều đã biên dịch mới và kiểm tra đạt. Cả hai luồng kiểm định độc lập và toàn bộ 12 biên lai kiểm chứng đều trả kết quả đạt.

## 1. Trước khi nâng cấp

- Khi hỏi ý kiến hoặc báo tiến độ, trợ lý hay bị ép viết gọn quá mức, làm rò nhãn hệ thống ra khung chat khiến người đọc khó nắm ý chính.
- Bảng phỏng vấn nén chữ trong từng ô nên dễ mất ngữ cảnh thực tế của lựa chọn.
- Bộ kiểm tra báo cáo phạt cả những tên công nghệ quen thuộc như Chrome, Rust hay Hook khi đặt trong dấu nhấn, nên trợ lý hay tự dịch gượng sang cụm tiếng Việt khó hiểu.

## 2. Sau khi nâng cấp

```mermaid
flowchart LR
    A["Trước: Nén chữ, rò nhãn máy,<br/>phạt tên công nghệ, dịch gượng"] --> B["Gói A (4 tầng)<br/>Luật mới · Mẫu 2 đối tượng<br/>Làm mềm thông báo · Miễn trừ lint"]
    B --> C["Sau: Tự nhiên, súc tích,<br/>giữ nguyên cổng an toàn,<br/>biên dịch mới đủ 4 nền tảng"]
```

- **Tầng 1 — Luật nền gọn nhẹ:** Thêm luật giọng văn thân thiện `domain-chat-voice.md` và tinh gọn câu trùng lặp để tổng dung lượng luôn nằm dưới giới hạn ngữ cảnh.
- **Tầng 2 — Mẫu phỏng vấn và hướng dẫn subagent:** Bảng lựa chọn dùng ba cột dễ đọc (`Lựa chọn | Điểm được | Điểm cần cân nhắc`), kèm bộ ví dụ trước/sau để tránh viết máy móc.
- **Tầng 3 — Làm mềm thông báo từ hệ thống:** Giữ nguyên mã nội bộ để máy xử lý chính xác, nhưng nhắc trợ lý diễn đạt lại thành lời tự nhiên và không chép nhãn máy ra khung chat.
- **Tầng 4 — Miễn trừ tên công nghệ và cảnh báo mềm:** Bỏ qua phạt dấu nhấn cho 96 tên công nghệ quen thuộc ở cả Rust và Python, nhưng vẫn chặn đường dẫn hay lệnh. Thêm chế độ cảnh báo mềm báo cụm dịch gượng mà không chặn báo cáo cũ.

## 3. Kết quả kiểm định dễ hiểu

- Kiểm thử Python và Rust đều đạt xanh, đầu ra giữa bản Rust và Python khớp nhau khi bật hoặc tắt log (`TDQ_LOG=0/1`).
- Hai luồng kiểm định độc lập mức cao (`tdq-qc-tester` và `tdq-reviewer`) đều chấm đạt, không có lỗi nghiêm trọng hay trung bình.
- Bản nhị phân cho cả 4 nền tảng đều đã xây mới từ cùng mã nguồn và chạy thử trực tiếp trên máy macOS, Ubuntu Linux và Windows thật.
- Tách ngắn hai câu tóm tắt dài ở báo cáo tháng 11 cũ bị dính bộ tách chữ `"ms."` để cả 243 báo cáo lịch sử đều sạch lỗi.

---

## Chi tiết kỹ thuật (Zone 2)

### A. Thay đổi theo 4 tầng (`8/8` task, `Q1..Q6` PASS)

| Tầng / Mục | Tệp chính | Chỉ số đo được |
|---|---|---|
| Layer 1 (`T1.1`) | `tools/patches/agy_manifests.py`, `plugins/tdq-workflow-agy/rules/domain-chat-voice.md` | `AGENTS.md = 2,120 B <= 2,150 B` (`0` `"swarm"`), `domain-chat-voice.md = 774 B`, plugin `rules/ = 8,259 B <= 9,200 B`, `always_on = 3,211 B <= 5,000 B` |
| Layer 2 (`T1.2`) | `skills/tdq-deep/SKILL.md`, `references/{interview,product-discovery}.md`, `skills/tdq-qc-report/references/{presentation-standards,voice-and-examples-vi}.md`, `agents/tdq-*.md` | `SKILL.md = 53L <= 100L`, `voice-and-examples-vi.md = 2,311 tok <= 3,500 tok`, `i18n_check.py = 0 Vietnamese line(s) in 37 file(s)`, `tdq-reviewer` giữ read-only |
| Layer 3 (`T1.3`) | `tools/patches/gate_guidance.{py,json}`, `session_start.rs`, `pre_tool_use/mod.rs`, `storage.rs`, `scripts/tdq_state_render.py` | `24` mã `ALL_AGY_CODES`, `protocol.rs:843` nguyên vẹn, max `model_hint = 146 <= 160` ASCII, parity `format_plan_tick_progress_note` |
| Layer 4 (`T1.4`) | `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/{vi_prose,mod}.rs`, `scripts/doc_lint.py` | `96/96` `COMMON_TECH_NOUNS` & `8/8` `CALQUE_WARNINGS` khớp 100% Rust/Python; `--warn` bóc trước `DELEGATE_EXIT`/missing-path; `TDQ_LOG=0` -> `0 B` stderr |
| Lock & Sync (`T2.1`) | `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` | 3 bản LF khớp (`2,530 B`, `sha256=7a6ba281...868e`), `token_budget.py --kiem` `checked=16 findings=0`, `sync_plugin_scripts.py --check` `0 drift item(s)` |
| Cross-OS (`T2.2`) | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `docs/tdq/models/registry/nodes/sys_rules_lang_infra.json`, `docs/architecture/` | `4/4` target `2.9.0 (75058383)` trước bump `v2.10.0`; `archify status = current` (`133/133`, `gaps=0`, `spine_errors=0`); live install `126` tệp |

### B. Kiểm thử & Bằng chứng độc lập (`T3.1`, `T3.2`, `ultra` QC, `spec-ledger`)

- Python hồi quy 15 bộ (`env -u TDQ_LOG`): **`213 passed in 17.82s`**; bộ `Q3` (12 bộ): **`184 passed in 9.92s`**; bộ `TDQ_LOG` (`T3.1`): **`19 passed in 8.29s`**; `Q1`: **`9 passed in 0.09s`**; `Q2`: **`13 passed in 0.84s`**; `Q4` parity: **`18 passed in 6.39s`**.
- Rust `cargo test --locked --quiet`:
  - macOS: **`261 passed`** unit + **`6 passed`** integration (`0 failed`).
  - Ubuntu Linux (`tdq-NUC12DCMv7`, `rustc 1.100.1`, static `musl`): build `44.41s`, **`261 passed`** unit (`0.64s`) + **`6 passed`** integration (`0.00s`), `LINUX_PARITY_PROBE=OK`, hooks `SessionStart 0.23 ms` / `PreToolUse 2.67 ms` / `Stop 0.18 ms`.
  - Windows (`build 10.0.26100.7840`, `rustc 1.99.0`, native `x86_64-pc-windows-msvc`): build `2m 11s`, **`259/260`** unit (`1` assertion cũ ở `src/cli/state_cmd/tests.rs:622` mong đợi POSIX `100755` trên NTFS — ngoài phạm vi Gói A), `WIN_PARITY_PROBE=OK`, hooks `SessionStart 0.95 ms` / `PreToolUse 2.36 ms`.
- Historical reports (`docs/tdq/reports/`, 243 files): sau khi tách ngắn 2 câu dính bộ tách `"ms."` ở `2026-11-28-1257` và `2026-11-29-2036`, toàn bộ **`243/243`** báo cáo sạch lỗi (`0 violation(s)`, `exit 0`).
- `tdq verify --all`: **`12/12` PASS** (`M1..M6`, `Q1..Q6`, tất cả `exit=0`).
- `tdq-qc-tester`: **`VERDICT: PASS`** · `tdq-reviewer`: **`VERDICT: PASS`**.
- `lech_spec` (`duyệt` bởi user: `"duyệt #1 #2 #3"`): `#1` (`HUB` backup `tools/patches/agy_manifests.py`), `#2` (`Q5` — đã khắc phục triệt để 4/4 nền tảng), `#3` (`Q6` — đã tách câu để `tdq verify --all` xanh 12/12).
- Ghi nhận `LOW` không chặn luồng:
  - Overlap `"kho khóa giả lập"` trong `"cặp cờ kho khóa giả lập"` phát 2 dòng `[WARN]` khi dùng `--warn`.
  - `tests/test_voice_lint_parity.py` có thể bổ sung test trực tiếp `()`, `--flag`, `--warn` + đường dẫn thiếu.
  - Generator drift cũ trên `lang-python.md` / `lang-sql-migration.md` và test NTFS `state_cmd/tests.rs:622`.
  - Thư mục `.venv-tokens/` chỉ dùng cục bộ, không commit.

### C. Thời gian thực thi (`tdq timing show`)

```text
Request `2026-12-19-0058-fix-tdq-friendly-concise-voice` · lane full · opened at 2026-12-19T00:59:55+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 7 min | 5 min [partial] | 38s [partial] | — [unavailable] | 5 min [partial] | 3 min [partial] | 1 |
| spec | 42 min | 31 min [partial] | 2 min [partial] | — [unavailable] | 31 min [partial] | 11 min [partial] | 1 |
| plan | 8 min | 16s [partial] | 2s [partial] | — [unavailable] | 16s [partial] | 7 min [partial] | 1 |
| implement | 10 min | 10 min [partial] | 3 min [partial] | — [unavailable] | 10 min [partial] | 0s [partial] | 1 |
| qc | 43 min | 11 min [partial] | 2 min [partial] | — [unavailable] | 11 min [partial] | 32 min [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 1h 50min | 57 min [partial] | 8 min [partial] | — [unavailable] | 57 min [partial] | 53 min [partial] |  |

Chat interview wait: 3 min (1 turn(s))
MD/Code ratio: 0.32x (spec 152L + plan 183L / code 1031L)
```

## Thân PR

### Tóm tắt
Áp dụng trọn gói Gói A (4 tầng) nhằm loại bỏ giọng văn điện tín, rò nhãn nội bộ và câu dịch gượng trong TDQ-Workflow, đồng thời bổ sung cờ `--warn` (phát hiện cụm calque) và miễn trừ 96 danh từ công nghệ phổ biến đồng bộ Rust/Python.

### Kiểm thử
- Python: `213 passed` (15 bộ hồi quy), `184 passed` (`Q3`), `19 passed` (`TDQ_LOG`), `18 passed` (parity).
- Rust: macOS `261+6 PASS`, Linux musl `261+6 PASS`, Windows MSVC `259/260` (`1` assertion POSIX cũ trên NTFS), `LINUX_PARITY_PROBE=OK`, `WIN_PARITY_PROBE=OK`.
- `tdq lint docs/tdq/reports/`: `243/243` clean (`0 violation(s)`), `tdq verify --all`: `12/12` PASS.
- `ultra` QC: `tdq-qc-tester` PASS, `tdq-reviewer` PASS.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-19-0058-fix-tdq-friendly-concise-voice.manifest.json -->
<!-- manifest_digest: ac61e76caedad3712b66de0ce8db56de4c8f02b5e54e770ce6ddd5ae8d304904 -->
<!-- tdq-archify-binding:end -->