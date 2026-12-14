# BÁO CÁO — Kiểm toán Toàn Pha TDQ Workflow v2.7.0 (Chất lượng · Hiệu năng · Chuẩn SOTA)

Ngày: 2026-12-14 · Mã yêu cầu: 2026-12-14-1203-audit-tdq-phases (7 task + 1 vòng fix QC tick đủ) · Domain: deep-research · Persona: Principal Systems & Research Auditor · Secondary lenses: cto, code-build · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Cuộc kiểm toán đọc-chỉ đã rà soát đủ bảy pha vòng đời của bản phát hành mới nhất và đo hiệu năng cô lập. Kết quả cho thấy bộ gác chính chạy dưới bốn mili-giây nhưng còn lỗi kiểm thử trên máy Mac và tải ngữ cảnh nặng. Toàn bộ phát hiện được xếp thành ba đợt cải tiến giúp ổn định quy trình mà không làm phình bộ nhớ.

```mermaid
flowchart LR
    P0["Pha 0-1: Route & Tải ngữ cảnh nặng"] --> P2["Pha 2-4: Bộ gác & Swarm va chạm"]
    P2 --> P5["Pha 5-6: Test Mac gãy & Rò telemetry"]
    P5 --> SOTA["Đối chiếu 31 chuẩn SOTA"]
    SOTA --> Road["Lộ trình P0 / P1 / P2 bảo toàn lõi"]
```

**Trước request (trạng thái/flow):** Đánh giá trước đây rời rạc, chưa tách lỗi cũ với lỗi còn tồn tại và thiếu số đo tải ngữ cảnh.
**Sau request (trạng thái/flow):** Bảy pha và ba trục được bốn luồng Swarm kiểm chứng qua hai vòng siêu nghiêm ngặt:
- **Bản đồ lỗi thực chứng:** Chỉ rõ điểm gãy phân tuyến, tải đầu phiên cao, va chạm chế độ điều tra và lỗi kiểm thử Mac.
- **Số đo & Dự án ngoài:** Bộ gác gốc dưới bốn mili-giây nhưng lệnh bộ nhớ chậm gấp mười một lần; tỷ lệ sạch vòng đầu đạt 68,04%.
- **Chuẩn quốc tế & Lộ trình:** Đối chiếu 31 nguồn chuẩn và chia chín gói P0, P1, P2 kèm mức tác động, công sức, rủi ro.

**Đã test gì / Phương pháp kiểm chứng:**
- Quét đọc-chỉ toàn bộ mã nguồn trên mốc `dev@fef3b905` (`0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, `0` rác `/tmp/tdq_audit_*`) và kiểm chéo checksum SHA-256 `116` tệp giữa repo với `~/.gemini/config/plugins/tdq-workflow-agy/`.
- Chạy bộ benchmark cô lập `benchmarks/run_bench.py` (`n = 20` lượt, tách `6/15` ca `isolated-cold` vs `9/15` ca `no-warmup`, ghi `first_run_ms` và phân tích độ lệch `warm` deny streak), khai phá toàn bộ `235` dòng `docs/tdq/timing.jsonl` (`140` `v1` + `95` `v2`) và `219` biên bản lịch sử `docs/tdq/qc/*.md`.
- Thực thi trực tiếp vòng đời `init -> analyze/turn -> spec/quick -> finish` của `tdq-dispatch-darwin-arm64` trên 3 dự án cô lập `/tmp` (`greenfield`, `non-Python` JS/Node, `no-uv` Python `3.9.6`) kèm rà soát tĩnh đa nền tảng Windows/Linux (`Static Win/Linux`).
- Kiểm tra sống `curl -IL` `100%` `31/31` URL chuẩn SOTA 2025–2026 (`24` Tier-1 + `7` Tier-2, `0` Tier-3, `>= 2` tổ chức độc lập/hạng mục) và chạy 2 vòng kiểm định độc lập Ultra QC (`tdq-qc-tester` + `tdq-reviewer` Red-Team).

**Kết quả test / Kết quả kiểm chứng:**
- **Toàn bộ `6/6` cổng DoD (`Q1..Q6`), `QC-RES` và `QC-I1..I4` đạt `PASS` sau vòng vá `QC1.1` (`0 CRITICAL`, `0 HIGH`, `0 MEDIUM`, `0` thay đổi mã sản phẩm):**
  - `run_bench.py --verify-only`: `status: PASS`, `n = 20`, `235` timing, `219` QC baseline, probe tươi `2.801 / 2.878 / 2.405 ms`; `31/31` URL `sources.jsonl` trả HTTP `200`; `tdq lint` trả `exit 0` cho `research`, `qc` và `report`; `tdq archify verify` trả `status = current`; `tdq_meta_gate.py` `PASS`.

### Bảng Tổng hợp Issue Trọng yếu theo 7 Pha & 3 Trục (`v2.7.0`, `dev@fef3b905`)

| Pha / Trục | Issue cốt lõi đã xác minh (`[EV-S*]`) | Chuẩn SOTA & Lộ trình (`P0/P1/P2`) |
|---|---|---|
| **Pha 0** (`L0`, Route, Memory) | `"nhung"` (`hardware-iot.json:40`) khớp nhầm `"những"`; `"research"` ở `aliases` rơi về `code-build`; `cli/mod.rs` bỏ sót `memory` (`33.342 ms` Python fallback, chậm `11.4x`); `[TDQ:MEM]` bị mục `v2.6.1` chiếm `400ch` `[EV-S1-01..03]` `[Verified]`. | NIST AI RMF, OWASP `ASI06`, Agent Skills -> **`P1-2`** (`High\|Low\|Low`) |
| **Pha 1** (`Analyze`, Interview) | Tải tĩnh lên **`59,619 B` (`17,754` mixed tok)** tại Pha 1; `doc_lint.py:1342` (+5 script) sập `TypeError` trên Python `3.9.6`; `tdq-deep/SKILL.md:6` ghi `v2.6.1`; `soul.md:188` trỏ test chết; `R21` bỏ qua bảng/fence `[EV-S1-05..08]` `[Verified]`. | Anthropic Context Engineering, Spec Kit -> **`P0-3`**, **`P1-3`** |
| **Pha 2** (`Spec`, `doc_lint`) | `tdq-spec/SKILL.md:14` lệch Zone 1; `R20-7`/`PRE-SPEC-UX-AUDIT` bỏ `A1`/`A3` và chỉ bắt 2/5 từ khóa EARS; `split_whitespace()` thổi `1.4x–1.7x` tiếng Việt; `tdq_state.py:2925` fail-open Archify; `plan --emit-cards` thiếu suy diễn và `check-all` bỏ `§2b >= Chạm:` `[EV-S1-09..11]`, `[EV-S2-01,02]` `[Verified]`. | EARS 5 mẫu, OpenSpec, AWS Kiro -> **`P1-3`**, **`P2-2`** |
| **Pha 3** (`Plan`, `Ledger`, `Team`) | `approve plan` đúc `spec-ledger` thừa cho `investigate`; `lech --kind scope` mở khóa ngay ở `"cho"`; `phase=mode` (`261s` med) + `tdq_bench` giữ `codex` chết & bỏ Swarm latency; `assign` ép `KEPT — mcp` cả `/swarm`; `tcas_mode` lệch AST & chỉ đọc `.py`; `.tdq-runtime/` tách đôi `[EV-S2-03..07]` `[Verified]`. | GitHub Spec Kit, Kiro Best Practices, RFC 2119 -> **`P1-3`**, **`P2-2`** |
| **Pha 4** (`Impl`, Hooks, Swarm) | `Stop --deep-only` chặn `swarm_wait` lúc `phase=qc` `[EV-S2-12]`; `PreToolUse` chặn `tdq-explorer` ghi `evidence*.jsonl`/`.py`, chặn `.../brain/.../plan.json`, chặn `workspace:"share"` `[EV-S2-09,10]`; `nhanh_goc` khóa chết cả lúc `idle` `[EV-S2-11]`; `team sweep` bỏ `~/.gemini/.../worktrees/` `[EV-S2-13]`; `pre_tool_use.rs` phình **`7,898` LOC** (8 hàm >50L) `[EV-S2-08]` `[Verified]`. | OWASP Agentic `ASI02/03/08`, Claude Hooks + Sandbox -> **`P0-2`**, **`P1-3`**, **`P2-1`**, **`P2-3`** |
| **Pha 5** (`QC`, `tdq test`, `verify`) | `tdq test` gãy kép macOS (`pytest` thiếu & `uv` symlink `tdq_test_receipt.py:66`) `[EV-S3-01]`; `vung-cham` coi `.lock` là file lạ & thiếu `--json` `[EV-S3-02]`; `QC-*`/`ultra` chỉ là prompt; `tdq-reviewer` lọt `is_scoped_artifact_role` (`pre_tool_use.rs:186`) `[EV-S3-03]`; `qc.md:30` ghi `py -3`; `verify` chỉ nhận 1 ID `[EV-S3-08]` `[Verified]`. | SWE-bench Verified, Anthropic Evals, LLM-Judge -> **`P0-1`**, **`P0-2`**, **`P0-3`** |
| **Pha 6** (`Report`, `Finish`, `Timing`) | `tdq finish` ghi `timing`/`memory` trước khi `step_phase` FAIL, thiếu `--bo-qua-archify`, bỏ `docs/tdq/config.json` `[EV-S2-14,S3-04]`; `memory` nuốt header bảng `## Hỏi đáp` `[EV-S3-05]`; `234/235` dòng `timing` rò `"idle"`, `56.84%` `v2` thiếu `observed_union`, `md_to_code` chỉ `1/95` (`ratio=null`) `[EV-S4-04..06]` `[Verified]`. | OTel GenAI Semconv, ISO 42001 AIMS, OpenSpec -> **`P1-1`**, **`P1-2`** |
| **3 Trục Xuyên Pha** | **Runtime:** `8/29` fallback Python (`33–94 ms` vs `2.9 ms` Rust), `PreToolUse` `< 4 ms` (`+7.3%` streak ghi turn). **Context:** `token_budget.py` bỏ `SKILL.md` (`8,233 B`), `ch/4` sai `2.19x` tiếng Việt. **Ngoài/Đa OS:** `non-Python` gãy `pytest`/`archify`; `linux-x86_64` kẹt `2.4.0`, thiếu `darwin-x64`, `~/.local/bin/tdq` gãy, `hooks.json` `.exe`, `lock.rs`/`storage.rs`/`verify_cmd.rs` Win/Linux `[EV-S1-12,S3-08..12]` `[Verified]`/`[Inferred]`. | Progressive Disclosure, PEP 405/`uv`, `srt`/Seatbelt -> **`P0-1`**, **`P0-3`**, **`P1-4`** |

### Tổng hợp Số đo & Đường dẫn Chi tiết
- **Hiệu năng & Lịch sử:** `n=20` Rust `state get` `2.928 ms` (`isolated-cold`) vs `fallback_tdq_memory_show` `33.342 ms` (`no-warmup`, `11.4x`), `fallback_tdq_archify_check` `93.967 ms` (`32.1x`); `235` `timing.jsonl` (`140 v1` `5,546.5s` med -> `95 v2` `13,218.85s` med `2.38x`, active `8.52%` -> `6.26%`, `qc` `349s` -> `1,135s` `3.25x`); `219` QC lịch sử (`68.04%` `149/219` sạch vòng 1, `31.96%` `70/219` rework, `47/219` đa vòng; top lỗi `47.14%` security, `44.29%` doc_lint, `44.29%` test_suite).
- **Lộ trình ưu tiên (`9` gói `P0-1..P0-3`, `P1-1..P1-4`, `P2-1..P2-3`, bảo toàn `K-1..K-5`):** Toàn bộ chi tiết từng `file:line`, 7 hàng Bảng Mâu thuẫn nén theo `K-4`, 31 nguồn `sources.jsonl` và chấm điểm `[Impact | Effort | Risk]` xem tại [research/2026-12-14-1203-audit-tdq-phases.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md).

**Đầu ra:** [2026-12-14-1203-audit-tdq-phases.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md), [2026-12-14-1203-audit-tdq-phases.md](file:///Users/tdq/Documents/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md) · **Tạo tác:** `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/` (`evidence.jsonl` `49` dòng, `sources.jsonl` `31` URL, `shards/shard-1..4*.md`, `benchmarks/{run_bench.py,bench_results.json,timing_qc_summary.json}`) · **Archify HTML:** `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.html`
**Giới hạn:** (`lsp_bo_qua`: tự miễn cho `work_kind=investigate`); `0` chỉnh sửa mã nguồn sản phẩm; kiểm thử runtime và benchmark chạy trên macOS (`darwin-arm64`), các lỗi Windows/Linux (`lock.rs`, `storage.rs`, `verify_cmd.rs`, `install.ps1`, `linux-x86_64 2.4.0`) là kiểm chứng tĩnh mã nguồn/binary `[Inferred]` cho runtime Win/Linux; `timing v2` hiện chưa có `background_job_seconds` và `md_to_code` chỉ có `1/95` bản ghi; một nit `LOW` ở `shard-4:115-116` (dẫn nguồn hẹp hơn bản tổng hợp cuối ở `research.md:124-125`).
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (toàn bộ `git diff` mã sản phẩm sạch `0`; chỉ phát sinh tài liệu kiểm toán dưới `docs/tdq/`)

## Thời gian
Request `2026-12-14-1203-audit-tdq-phases` · lane full · opened at 2026-12-14T12:04:28+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 7 min | 3 min [partial] | 21s [partial] | — [unavailable] | 3 min [partial] | 4 min [partial] | 1 |
| spec | 11 min | 11 min [partial] | 53s [partial] | — [unavailable] | 11 min [partial] | 33s [partial] | 1 |
| plan | 5 min | 3 min [partial] | 26s [partial] | — [unavailable] | 3 min [partial] | 2 min [partial] | 1 |
| implement | 1h 39min | 21 min [partial] | 47s [partial] | — [unavailable] | 21 min [partial] | 1h 17min [partial] | 1 |
| qc | 12 min | 12 min [partial] | 1 min [partial] | — [unavailable] | 12 min [partial] | 6s [partial] | 1 |
| Total | 2h 14min | 50 min [partial] | 4 min [partial] | — [unavailable] | 50 min [partial] | 1h 24min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 3 min (1 turn(s))

## Agent Role Telemetry

No agent role telemetry recorded yet.

## Thân PR
KHÔNG ÁP DỤNG (thuần điều tra chỉ đọc — `Work kind: investigate`, `0` thay đổi mã nguồn sản phẩm)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-14-1203-audit-tdq-phases.manifest.json -->
<!-- manifest_digest: 6893bd98cad23f128aabdf418a2a0621c2f0336c3cc95a62a2d909297c7aee3a -->
<!-- tdq-archify-binding:end -->