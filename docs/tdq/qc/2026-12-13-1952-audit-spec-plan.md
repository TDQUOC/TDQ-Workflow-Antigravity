# QC — Kiểm toán Hệ thống Spec & Plan (`TDQ v2.6.1`) & Kiến trúc TDQ SDD 2.0
Ngày: 2026-12-13 · Brief: ../brief/2026-12-13-1952-audit-spec-plan.md · Research: ../research/2026-12-13-1952-audit-spec-plan.md (Vòng 2 — Ultra `QC-RES` + `QC-I1..I4`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: KHÔNG ÁP DỤNG (100% Read-Only `work_kind=investigate`, `domain_id=deep-research`, `muc_qc=ultra`; 0 file mã nguồn, rule, skill, script, hook hay test bị chỉnh sửa).
- Chạy thử thật (Before → After + Bằng chứng tươi):
  - 4 Swarm worker độc lập (`gemini-4-hydrogen-xhigh`) hoàn thành đầy đủ 4 shard (`shard-1-prompt-templates.md`, `shard-2-sdd-engine.md`, `shard-3-empirical-corpus.md`, `shard-4-sota-sdd.md`), đã đối chiếu trực tiếp mã nguồn bởi điều phối viên (`plan-template.md:61`, `doc_lint.py:842`, `tdq_team.py:194`, `pre_tool_use.rs:3355-3399`, `state_cmd.rs:2291-2316, 2467-2503, 2614-2659`, `stop_streak.rs:278-306`).
  - Red-Team độc lập (`tdq-reviewer`, Ultra `QC-RES` + `QC-I4`): **Vòng 1 FAIL** (`3 HIGH`, `1 MEDIUM`: thiếu URL Tessl 2026 & Adzic, 3 chỗ over-tag `[Verified]`, 3 lỗ hổng thiết kế biên ở lộ trình `P0.2`/`P1.1`/`P1.3`, sai dòng `stop_streak.rs` & thiếu `tdq_team.py:194`) → đã sửa sạch 100% + tinh chỉnh cả 2 lưu ý `LOW` → **Vòng 2 PASS (`0 HIGH`, `0 MEDIUM`)**.
- Auto Meta-Gate & Smoke E2E: KHÔNG ÁP DỤNG — không sửa file code (`QC-F4`); thay bằng bộ cổng `QC-RES` + `QC-I1..I4` và `tdq lint` trên Brief + Report + `tdq archify verify`.
- Rủi ro còn lại: `timing.jsonl` v2 có cờ `quality="partial"` ở 18 bản ghi (đã đối chứng chéo trên 3 chỉ số độc lập); giai đoạn `2026-12-08..13` mới có `N=4` cặp full (đã báo cáo kèm toàn kỳ tháng 12 và mẫu `N=15`).

| # | Hạng mục (`QC-RES` & `QC-I1..I4`) | Lệnh / Cách kiểm chứng | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | `QC-I1` — Đủ 4 Shard kiểm toán độc lập (Prompt, Engine, Empirical 221/298, SOTA) | Đọc và đối chiếu 4 shard trong `docs/tdq/artifacts/2026-12-13-1952-audit-spec-plan/shard-{1..4}-*.md` | 4/4 shard hoàn chỉnh (`135`, `143`, `237`, `157` dòng), đã đóng sạch 4 worker Swarm | PASS |
| Q2 | `QC-I2` & `QC-RES` — Sổ nguồn `sources.jsonl` & Sổ bằng chứng `evidence.jsonl` | Parse kiểm tra cấu trúc JSONL + đối chiếu chéo bởi `tdq-reviewer` Vòng 2 | `24/24` nguồn SOTA Tier 1–2 hợp lệ (`>= 2` nguồn độc lập cho luận điểm ngành, gắn `[Verified — Single-Origin]` cho chuẩn đơn lẻ), `15/15` bản ghi bằng chứng hợp lệ | PASS |
| Q3 | `QC-I3` — Kỷ luật Read-Only (0 chỉnh sửa ngoài `docs/tdq/`) | `git status --short` + LSP `detect_changes` bởi `tdq-reviewer` | 0 file mã nguồn, rule, skill, script, hook, test bị sửa đổi (`0 .pyc` mới) | PASS |
| Q4 | `QC-I4` — Kiểm định phản biện độc lập (`tdq-reviewer` Ultra Red-Team) | 2 vòng audit bởi `tdq-reviewer` trên `research/*.md`, `sources.jsonl`, `evidence.jsonl` và mã nguồn repo | Vòng 1: `FAIL` (`3 HIGH, 1 MEDIUM`) → đã khắc phục toàn bộ → Vòng 2: **`PASS` (`0 HIGH, 0 MEDIUM`)** + đã chốt cả 2 mục `LOW` | PASS |
| Q5 | `QC-RES` — Sổ mâu thuẫn & Gắn nhãn `[Verified/Inferred/Disputed]` 100% | Soát `research/2026-12-13-1952-audit-spec-plan.md` mục 3, 4, 5, 6 | Đủ `7` mâu thuẫn nội bộ (`C1..C7`) + `4` căng thẳng SOTA (`T1..T4`), 0 nhãn `[Verified]` gắn quá tay | PASS |

## Bằng chứng

### Q1–Q4 (Trích kết quả `tdq-reviewer` Ultra Red-Team Vòng 2)
```text
Round 2 Re-Audit (docs/tdq/research/2026-12-13-1952-audit-spec-plan.md, sources.jsonl 24L, evidence.jsonl 15L):
- Fix #1 [VERIFIED]: SRC-21..24 (Adzic, Tessl 2026, Snyk–Tessl 2026, CodeMySpec OpenSpec) added; distinguishes >=2-origin consensus from [Verified — Single-Origin].
- Fix #2 [VERIFIED]: Over-tagged lines & EV-S02/03 cleanly re-tagged [Inferred].
- Fix #3 [VERIFIED]: P0.2 adds quick/investigate branches, tick/QC-exempt plan hash, & idle --bo-qua-archify; P1.1 scopes <=2,500t to {spec,plan}-template.md; P1.3 adds tdq test/tdq verify with 0 PostToolUse.
- Fix #4 [VERIFIED]: stop_streak.rs:285,303-305 fixed; 6 parsers incl. verified scripts/tdq_team.py:194; qc clarifies 3.8x vs 6.6m / 2.8x vs 9.0m.
- QC-I3 & JSONL [VERIFIED]: 24/24 & 15/15 valid JSONL; 0 src edits outside docs/tdq/ (LSP detect_changes).
CONCLUSION: PASS — 0 HIGH, 0 MEDIUM remaining; Ultra QC-RES & QC-I4 approved.
```

## Lệch spec chờ duyệt <!-- i18n-allow -->
không có

## Kết luận <!-- i18n-allow -->
PASS toàn bộ (`5/5` hạng mục `QC-RES` + `QC-I1..I4` đạt `PASS` ở vòng 2 Ultra Red-Team; `0` lỗi HIGH/MEDIUM).
