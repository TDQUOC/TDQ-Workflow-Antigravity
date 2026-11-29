# PLAN — Rà soát chất lượng và tối ưu TDQ-Workflow-Antigravity v2.0.0

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — 4 Shard độc lập (không worktree) song song nhanh hơn tuần tự và giữ ngữ cảnh sạch khi đọc toàn hệ thống (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia đợt kiểm toán thành bốn luồng đọc song song không tạo nhánh worktree để rà soát toàn diện runtime, đồng bộ ba lớp, hệ thống prompt và bộ kiểm thử. Sau khi gộp bằng chứng, chuyên viên phản biện độc lập sẽ kiểm chứng chéo toàn bộ phát hiện quan trọng. Cuối cùng, báo cáo xếp hạng ưu tiên và bản trực quan HTML sẽ được trình ra chat trước mọi bước chốt.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — 4 Shard điều tra độc lập (song song, không worktree)
- P2 — Hợp nhất bằng chứng & Phản biện Red-Team (`QC-I1..I4`)
- P3 — Xuất báo cáo xếp hạng & Archify HTML
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`P1` 4 Shard) | `tdq-explorer` | `inherit` | `high` | 4 subagent đọc độc lập (no worktree), ghi `.md` + `.ev.jsonl` + `raw/*.txt` |
| `qc` (`P2` Red-Team) | `tdq-reviewer` / `tdq-qc-tester` | `inherit` | `xhigh` | Kiểm chứng chéo `QC-I1..I4` mọi mục `P0`/`P1`/`OPT-High`, chống false positive |
| `report` (`P3`) | Leader | `inherit` | `high` | Tổng hợp bảng xếp hạng ưu tiên, render Archify HTML, show ra chat trước khi chốt |

## Quy tắc thi hành (áp cho mọi task)

1. Tuyệt đối **không sửa mã nguồn, skill, script, hook, config hay binary nào ngoài `docs/tdq/`**; mọi lệnh Python đều chạy với `-B` (`py -3 -B -X utf8`) để không sinh `.pyc`.
2. Mỗi shard ghi báo cáo riêng vào `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/<task>.md`, lưu trích đoạn thô vào `raw/<ev_id>.txt` và ghi bằng chứng qua `tdq_team.py evidence add --shard <id>`.
3. Đánh `[~]` khi bắt đầu từng task, verify xong mới tick `[x]` ngay; không để nhiều task `[~]` dở dang.
4. Tại mọi cổng duyệt (`plan`, `commit`), luôn in rõ nội dung Plan/Báo cáo kèm link ra chat **trước** khi bật `ask_question`.
5. Không commit/push cho đến khi user yêu cầu.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước rà soát) | Đầu ra sau Plan |
|---|---|---|
| Đồng bộ & Tham chiếu | Đã thấy `bin/tdq-dispatch.exe` là `0.111.0`, manifest archify `stale` | Bản kiểm kê 100% sai lệch 3 lớp + danh sách dead refs có `path:line` |
| Runtime & Probe | Chưa giải thích `archify: not_found` ở `tdq_setup_probe.mjs` và rủi ro `install.py` đè Caveman | Liệt kê rõ lỗi runtime, bảo mật, fallback ngầm và giải pháp đề xuất |
| AI Harness & UX | Thiếu **Approval UX Contract** ở các skill/rule; 3 template sát trần `3,500` token | Bảng điểm Prompt/Context + khuyến nghị chuẩn hóa UX cổng duyệt `ask_question` |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ràng buộc cứng: `git diff --name-only dev` chỉ chứa `docs/tdq/**`; `0 .pyc` mới trong `plugins/tdq-workflow-agy/` và `~/.gemini/config/plugins/tdq-workflow-agy/`.

| Hợp đồng / Hiện vật (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Shard 1 output (`s1.md` + `s1.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.1.md` (`T1.1`) | `T2.1`, `T3.1` |
| Shard 2 output (`s2.md` + `s2.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.2.md` (`T1.2`) | `T2.1`, `T3.1` |
| Shard 3 output (`s3.md` + `s3.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.3.md` (`T1.3`) | `T2.1`, `T3.1` |
| Shard 4 output (`s4.md` + `s4.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.4.md` (`T1.4`) | `T2.1`, `T3.1` |
| Merged evidence (`evidence.jsonl`) | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/evidence.jsonl` (`T2.1`) | `T2.2`, `T3.1` |

## P1 — 4 Shard điều tra độc lập (song song, không worktree)
<!-- i18n-allow: Per-Task Mini-Spec for P1 shards -->

- [x] **T1.1** (e12m) Shard 1 — Kiểm toán Runtime, Hook Rust, MCP Policy, Launcher, Setup Probe & Installer — Test: `py -3 -B -X utf8 -c "import json,pathlib; lines=pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/s1.ev.jsonl').read_text(encoding='utf-8').splitlines(); assert len(lines)>=4 and all(json.loads(l).get('source') for l in lines)"`
  - Dùng: `tdq-explorer`
  - Để: Đọc `hooks/rust/tdq-dispatch/src/*.rs`, `tdq_mcp_launcher.mjs`, `mcp_policy.py`, `tdq_setup.py`, `tdq_setup_probe.mjs`, `tdq_archify.py`, `tdq_state.py`, `install.py` theo góc nhìn bảo mật, độ trễ và edge case
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.1.md`, `s1.ev.jsonl`, `raw/EV-*.txt`
  - Kiểm: Đủ >= 4 bằng chứng có `path:line` và snapshot `raw/*.txt`, `git diff` ngoài `docs/` rỗng
  - Không dùng cho: Sửa mã nguồn, chạy `install.py` ghi đè máy, hoặc đánh giá prompt
  - Req: `§1 Trục 1`, `§3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã sản phẩm · Chạm: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.1.md` · Cần: Không

- [x] **T1.2** (e10m) Shard 2 — Kiểm toán Đồng bộ 3 lớp (Repo ↔ Plugin ↔ Local) & Tham chiếu chết đa-host — Test: `py -3 -B -X utf8 -c "import json,pathlib; lines=pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/s2.ev.jsonl').read_text(encoding='utf-8').splitlines(); assert len(lines)>=4 and all(json.loads(l).get('source') for l in lines)"`
  - Dùng: `tdq-explorer`
  - Để: So sánh toàn diện `bin/`, `scripts/`, `skills/`, `rules/`, `agents/`, `tdq-config.json`, `mcp_config.json` giữa repo root, `plugins/tdq-workflow-agy/` và `~/.gemini/config/plugins/tdq-workflow-agy`; quét dead refs (`CLAUDE_PLUGIN_ROOT`, `tdq-conventions`, `tdq-build`, `codex`, v.v.)
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.2.md`, `s2.ev.jsonl`, `raw/EV-*.txt`
  - Kiểm: Đủ >= 4 bằng chứng có diff/hash thật giữa 3 lớp và vị trí dead ref chính xác
  - Không dùng cho: Tự ý đồng bộ hoặc xóa file ngoài `docs/tdq/`
  - Req: `§1 Trục 2`, `§3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ tệp repo & local · Chạm: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.2.md` · Cần: Không

- [x] **T1.3** (e10m) Shard 3 — Kiểm toán AI Harness, Prompt Engineering, Context Budget & Approval UX Contract — Test: `py -3 -B -X utf8 -c "import json,pathlib; lines=pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/s3.ev.jsonl').read_text(encoding='utf-8').splitlines(); assert len(lines)>=4 and all(json.loads(l).get('source') for l in lines)"`
  - Dùng: `tdq-explorer`
  - Để: Đọc `AGENTS.md`, `domain-*.md`, 7 `lang-*.md`, 5 `SKILL.md`, 6 `references/*.md`, 4 `agents/*.md` để chấm điểm prompt, ngân sách token (`<= 3,500`) và thiết kế **Approval UX Contract**
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.3.md`, `s3.ev.jsonl`, `raw/EV-*.txt`
  - Kiểm: Đủ >= 4 bằng chứng kèm số đo byte/token và thiếu sót UX cổng duyệt `ask_question`
  - Không dùng cho: Sửa `rules/`, `skills/`, hoặc `agents/`
  - Dùng: `antigravity-guide`
  - Để: Đối chiếu cơ chế Antigravity 2.0 native (hooks, skills, rules, subagents) khi đánh giá kiến trúc v2.0.0 ở Shard 3
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.3.md`
  - Kiểm: Trích dẫn chuẩn AGY 2.0 đối chiếu trong mục Shard 3 khớp tài liệu skill
  - Không dùng cho: Sửa cấu hình IDE hay cài đặt thêm plugin
  - Dùng: `agy-customizations`
  - Để: Kiểm chuẩn cấu trúc YAML frontmatter, loading priority và scope rules/skills/agents/plugins AGY 2.0 trong Shard 3
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.3.md`
  - Kiểm: Bảng đánh giá chuẩn customizations AGY 2.0 có mặt trong Shard 3
  - Không dùng cho: Tạo hoặc chỉnh sửa bất kỳ customization hay skill mới nào
  - Req: `§1 Trục 3`, `§3b`, `§3c` · Ngoài phạm vi: `GIỮ NGUYÊN` các tệp prompt/skill · Chạm: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.3.md` · Cần: Không

- [x] **T1.4** (e10m) Shard 4 — Kiểm toán Bộ Tests, Hiệu năng CLI/Hook, Telemetry & DX — Test: `py -3 -B -X utf8 -c "import json,pathlib; lines=pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/s4.ev.jsonl').read_text(encoding='utf-8').splitlines(); assert len(lines)>=4 and all(json.loads(l).get('source') for l in lines)"`
  - Dùng: `tdq-explorer`
  - Để: Rà soát `tests/`, kiểm tra cảnh báo sai lệch `version mismatch`, hiệu năng CLI (`tdq_timing.py`, `doc_lint.py`, `token_budget.py`, `tdq_simulate_verify.py`), ma sát khi mở/đóng request (`--bo-qua-lsp`, `archify stale`), và đề xuất tối ưu tốc độ kiểm chứng
  - Ra: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.4.md`, `s4.ev.jsonl`, `raw/EV-*.txt`
  - Kiểm: Đủ >= 4 bằng chứng đo đạc thật (lệnh & thời gian ms/s) và trích dẫn file test
  - Không dùng cho: Chỉnh sửa test hay xóa fixture
  - Req: `§1 Trục 4`, `§3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `tests/` · Chạm: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/T1.4.md` · Cần: Không

**Xong P1 khi**: Cả 4 shard `T1.1`–`T1.4` tick `[x]` và có đủ `.md`, `.ev.jsonl`, `raw/*.txt`.

## P2 — Hợp nhất bằng chứng & Phản biện Red-Team (`QC-I1..I4`)

- [x] **T2.1** (e6m) Gộp bằng chứng 4 shard, chuẩn hóa mã `[EV-*]` và tổng hợp bảng xếp hạng Issue + Tối ưu — Test: `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_team.py evidence merge --slug 2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2`
  - Req: `§3c`, `§6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn ngoài `docs/tdq/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/evidence.jsonl`
  - Neo & Công cụ: `Write` tạo tệp gộp bằng `tdq_team.py evidence merge`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`

- [x] **T2.2** (e12m) Vòng Red-Team độc lập (`QC-I1..I4`, mức `ultra`) phản biện toàn bộ `P0`/`P1` và `OPT-High` — Test: `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/doc_lint.py docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md`
  - Dùng: `tdq-reviewer`
  - Để: Kiểm chéo mọi phát hiện `P0`/`P1` & `OPT-High` trên `raw/<ev_id>.txt`, truy ngược khả năng false-positive, gán nhãn `Verified` | `Single-source` | `Inferred` và xuất biên bản QC
  - Ra: `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md`
  - Kiểm: 100% mục `P0`/`P1` và `OPT-High` có phán quyết Red-Team và nhãn tin cậy rõ ràng
  - Không dùng cho: Sửa mã nguồn hay tự ý xóa bằng chứng gốc trong `evidence.jsonl`
  - Req: `§6 Q1..Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` bằng chứng gốc ở `raw/` · Chạm: `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` · Cần: `T2.1`

**Xong P2 khi**: `evidence.jsonl` gộp xong và `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` đạt `QC-I1..I4 PASS`.

## P3 — Xuất báo cáo xếp hạng & Archify HTML

- [x] **T3.1** (e10m) Viết báo cáo tổng hợp 4 mục (Issue + Tối ưu xếp hạng `Impact × Effort`), render Archify HTML và show toàn bộ danh sách ra chat trước cổng chốt — Test: `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md --manifest docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.manifest.json`
  - Req: `§2`, `§4`, `§6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã sản phẩm ngoài `docs/tdq/`
  - Chạm: `docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md`, `docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.html`
  - Neo & Công cụ: `Write` tạo báo cáo Markdown + `tdq_archify.py render` xuất HTML mới
  - Cần: `T2.2`

**Log & test bắt buộc:** Log: BỎ — Yêu cầu điều tra (`investigate`) không tạo hay sửa mã chạy được ngoài `docs/tdq/`.

## Cụm song song

- **Cụm 1 (`P1`):** `T1.1`, `T1.2`, `T1.3`, `T1.4` chạy **đồng thời 4 subagent `tdq-explorer`** (chế độ chỉ-đọc, không tạo git worktree) vì mỗi shard ghi vào tệp artifact riêng biệt.
- **Tuần tự (`P2` → `P3`):** `T2.1` hợp nhất bằng chứng → `T2.2` Red-Team (`tdq-reviewer`) → `T3.1` tổng hợp báo cáo & Archify HTML.

## Luật file nóng (một file, nhiều task chạm)

- Không có file nóng ở `P1` vì 4 shard ghi vào 4 tệp độc lập (`T1.1.md`..`T1.4.md` và `s1.ev.jsonl`..`s4.ev.jsonl`); chỉ `T2.1` ghi `evidence.jsonl` sau khi `P1` kết thúc.

## Definition of Done

- [x] Q1 QC-I1: 100% mã `[EV-*]` trong báo cáo có mặt trong `evidence.jsonl` kèm `path:line` hoặc lệnh thật, `0` placeholder — `py -3 -B -X utf8 -c "import json,pathlib; ev=pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/evidence.jsonl').read_text(encoding='utf-8').splitlines(); assert len(ev)>=16"`
- [x] Q2 QC-I2 & QC-I4: 100% phát hiện `P0`/`P1` và `OPT-High` khớp `raw/<ev_id>.txt` và gắn nhãn `Verified` | `Single-source` | `Inferred` — `py -3 -B -X utf8 -c "import pathlib; raw=list(pathlib.Path('docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/raw').glob('*.txt')); assert len(raw)>=4"`
- [x] Q3 QC-I3: Phản biện Red-Team độc lập (`tdq-reviewer`, mức `ultra`) hoàn tất trong `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` — `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/doc_lint.py docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md`
- [x] Q4 Phạm vi sạch & chuẩn tài liệu: `git diff --name-only dev` chỉ chứa `docs/`, `doc_lint.py` exit `0`, Archify HTML `status=current` — `py -3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md --manifest docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.manifest.json`
