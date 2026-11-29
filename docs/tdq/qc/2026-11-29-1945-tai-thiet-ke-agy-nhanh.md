# QC — Phân tích TDQ Workflow và đề xuất tái thiết kế siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Plan: ../plan/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mức QC: ultra · Work kind: investigate

## Dev Behavior QC Card

- **Luồng mục tiêu:** Phân tích định lượng 4 gốc rễ gây chậm của `tdq-workflow`, tra cứu năng lực native Antigravity 2.0 (`antigravity-guide`, `agy-customizations`), nghiên cứu web AI/Prompt/Agent Harness 2025–2026, so sánh 2 phương án AGY-only, chốt khuyến nghị kèm bộ prompt/rule mẫu và trải qua vòng phản biện Red-Team độc lập (`ultra`) mà không sửa mã nguồn ngoài `docs/`.
- **Kết quả tổng thể:** **PASS (4/4 hạng mục DoD + QC-I1..I4 mức `ultra` + Red-Team 8/8 lỗ hổng đã vá + QC-F3)** · `QC-F1` / `QC-F4`: `KHÔNG ÁP DỤNG — không sửa file code` (`git diff --name-only dev` và `git status --porcelain` có `0` file ngoài `docs/`).

## Bảng kết quả QC & DoD

| # | Hạng mục | Lệnh / Phương thức kiểm chứng | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|
| Q1 (`QC-I1`) | Toàn vẹn bằng chứng, nguồn web & ranh giới không chạm code | Script kiểm `evidence.jsonl` + regex `[EV-\d{3}]` + kiểm URL `http` + `git diff --name-only dev` | `total_ev=65`, `cited=53`, `web_urls=11`, `missing_ids=0`, `bad_bounds=0`, `placeholders=0`, `non_docs=[]` | **PASS** |
| Q2 (`QC-I2`) | Đối chiếu nguồn trực tiếp (`Claim <-> Disk / Native Docs`) | Đọc đối chiếu 12 mẫu đại diện từ mã nguồn TDQ và tài liệu gốc `agy-customizations` (`EV-002, 005, 006, 007, 022, 023, 025, 027, 028, 048, 050, 058`) | 12/12 dòng trên đĩa khớp chính xác từng khẳng định; phát hiện và xử lý luôn mâu thuẫn `ephemeralMessage` deprecated (`EV-027` vs `EV-062`) | **PASS** |
| Q3 (`QC-I3` — Red-Team độc lập `ultra`) | Phản biện độc lập >= 5 rủi ro tụt chất lượng | Subagent `tdq-reviewer` độc lập (`t3-1-redteam.md`) phản biện bản thảo đề xuất | Phát hiện **8 vector (`5 Critical · 3 High`: `AV-1`–`AV-8`)**; cả **8/8** đã được tích hợp biện pháp bù trừ O(1) trực tiếp vào Mẫu 1, Mẫu 3, §3, §5 và §6 của báo cáo | **PASS** |
| Q4 (`QC-I4`, hợp đồng skill & `doc_lint` + Archify) | Nhãn độ tin cậy, hợp đồng 2 skill `DÙNG` & chuẩn tài liệu | Kiểm `T1.2` (`antigravity-guide`, `agy-customizations`) + `doc_lint.py` 4 file + render Archify HTML | `skill_contract_ok=True`; `doc_lint` exit 0 (`0 violation(s) total`, `R14=0`, `R16=0`); mọi dự báo tốc độ đích gắn rõ `Inferred` và mọi số đo gắn `Verified`; Archify HTML xác minh ở phase `report` | **PASS** |
| `QC-F3` | Ràng buộc kiến trúc `docs/kien-truc.md` (§5 spec) | Kiểm nhánh `docs/tai-thiet-ke-agy-nhanh` từ `dev`, đối chiếu `soul.md` | 0 file ngoài `docs/`, không chạm `main`; vòng Red-Team đã đảm bảo giữ nguyên bậc 1 `soul.md` (`chất lượng > runtime > context cost`) | **PASS** |
| `QC-F4` | Clean code | Kiểm thay đổi mã nguồn | `KHÔNG ÁP DỤNG — không sửa file code` | **PASS** |

## Bằng chứng đối chiếu trực tiếp `QC-I2`

- `EV-002` `plugins/tdq-workflow-agy/scripts/tdq_hook_launcher.mjs:66` → `const res = spawnSync(binPath, args, {`
- `EV-005` `hooks/rust/tdq-dispatch/src/events/session_start.rs:310` → `fn can_run_rust_session_start(payload: &HookPayload, workspace_root: &Path, host: HostKind, sid: &st`
- `EV-006` `hooks/rust/tdq-dispatch/src/events/pre_invocation.rs:253` → `if sig != meta.last_user_sig {`
- `EV-007` `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:266` → `RouteOutcome::DelegatePython`
- `EV-022` `agy-customizations/docs/rules.md:31` → `Per-File Limit (24 KB / 24,000 bytes): Each rule file is capped at`
- `EV-023` `agy-customizations/docs/skills.md:58` → `1. Progressive Disclosure: Keep the main SKILL.md concise.`
- `EV-025` `agy-customizations/docs/hooks.md:428` → `Only type: "command" is supported (no HTTP or prompt hooks yet).`
- `EV-027` `agy-customizations/docs/hooks.md:329` → `{"systemMessage": {"systemMessage": "...", "metadata": {...}}}` (và `ephemeralMessage` deprecated ở `:337-338`)
- `EV-028` `agy-customizations/docs/hooks.md:265` → `Output (stdout): Expects an empty JSON object {}.`
- `EV-048` `C:/Users/admin/.gemini/GEMINI.md:1` → `<!-- TDQ:TOOLS -->`
- `EV-050` `plugins/tdq-workflow-agy/rules/AGENTS.md:1` → `# TDQ Workflow — Google Antigravity Core Rules (Soul & Constitution)`
- `EV-058` `hooks/rust/tdq-dispatch/src/events/session_start.rs:366` → `format!("[TDQ:GON] The build-less-than-asked law (muc_gat={}) ...`

## Kết luận

**PASS (mức `ultra`)** — đủ điều kiện chuyển sang phase `report`, xuất Archify HTML và trình bày đầy đủ đề xuất dễ hiểu ngay trong chat.
