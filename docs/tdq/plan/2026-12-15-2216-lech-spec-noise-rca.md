# PLAN — Phân tích gốc rễ nhiễu `lech_spec` & Thiết kế cơ chế lọc 2 làn SDD 2.0

Ngày: 2026-12-15 · Spec: ../spec/2026-12-15-2216-lech-spec-noise-rca.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng `tdq_bench.py mo-phong --mac-dinh --he-so-agent 1.5` đạt `T_team = 69.0 phút` vs `T_main = 74.0 phút` (`Winner: đội`, chênh lệch `5.0 phút`, `1/6` giao subagent qua `team assign` cho `T3.1` & `5/6` giữ trên điều phối viên có hỗ trợ MCP) (MẶC ĐỊNH lúc duyệt nếu user không đổi; user được đổi qua `--mode`)
Trạng thái plan: CHỜ DUYỆT <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia đợt điều tra thành ba chặng nối tiếp. Chặng đầu chạy song song ba nhánh đọc chỉ để kiểm kê số liệu thực nghiệm, thiết kế bộ lọc hai làn kèm rào chống giả mạo và quy chuẩn sao lưu cô lập. Chặng hai tổng hợp nguồn chuẩn bên ngoài và xuất bản thiết kế kiến trúc sẵn sàng nâng cấp. Chặng ba chạy kiểm định độc lập mức nghiêm ngặt nhất rồi xuất báo cáo tương tác hoàn chỉnh.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Không mở Swarm mới (user không yêu cầu `/swarm` ở lượt này); Wave 1 dùng `3` subagent đọc-chỉ (`research`), Wave 3 dùng bộ đôi kiểm định độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer`), giữ mặc định `inherit` theo cấu hình hệ thống. User có thể đổi `model` / `effort` hoặc mode lúc duyệt plan.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1: `T1.1`–`T1.3`) | `3` subagent `research` (`invoke_subagent`, `workspace: "inherit"`) | `inherit` | `high` | Đọc-chỉ mã nguồn & báo cáo, ghi vào `3` nhánh artifact tách rời |
| `implement` (Wave 2: `T2.1`) | Điều phối viên + `tavily-primary` | `inherit` | `high` | Xác thực `HTTP 200` nguồn ngoài, hợp nhất `evidence.jsonl` & `blueprint` |
| `qc` (Wave 3: `T3.1`) | `tdq-qc-tester` + `tdq-reviewer` (Red-Team) | `inherit` | `xhigh` | Kiểm định độc lập mức `ultra` (`QC-RES`), rà chống giả mạo & rollback |
| `report` (Wave 3: `T3.2`) | Điều phối viên | `inherit` | `high` | Xuất báo cáo cuối, sơ đồ tương tác và phục vụ `HTTP 200` qua Tailscale |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c`:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Hàng đợi chờ duyệt cuối | Gộp chung sửa kiểm thử, tệp sinh tự động và lệch chỉ tiêu vào một danh sách chặn | Tách làm hai làn: cảnh báo vận hành không chặn đóng phiên và hàng đợi lệch thật bắt buộc duyệt |
| Nhật ký và bài kiểm thử chất lượng | Phát sinh thêm hoặc sửa trong kiểm định đều buộc mở ngoại lệ chặn | Chỉ ghi cảnh báo minh bạch khi nằm đúng thư mục kiểm thử hoặc nhật ký quy chuẩn |
| Kiểm định chạm tệp lõi bất ngờ | Chặn ngang hoặc thiếu lịch sử sao lưu từng tệp trước khi sửa | Chụp bản sao lưu cô lập trên chỉ mục tạm rồi đẩy mục đó vào làn chặn chờ duyệt cuối |
| Kiểm tra lệnh lúc lập kế hoạch | Chưa rà thử cú pháp và sàn phần cứng trước khi khóa sổ kiểm định | Tiền kiểm cú pháp lệnh ghép trước lúc khóa sổ và đối soát ngoại lệ đã duyệt ở cuối |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Bất biến chỉ-đọc (`Work kind: investigate`): `0` chỉnh sửa đối với mã nguồn sản phẩm ngoài `docs/tdq/` và `docs/workinglog/`; giữ nguyên Hiến chương `K-1..K-5` (`schema_version=6`, `hooks.json 3/5`, `PreToolUse <= 15 ms`, `AGENTS <= 2,500 B`, tách Zone 1/2); chạy Python với `-B` (`0 .pyc`), `TDQ_LOG=0` khi parse JSON; mọi dòng `.ev.jsonl` mang `{id, mechanism_or_area, claim, evidence, status}` với `status` in `{"[Verified]", "[Inferred]", "[Disputed]"}`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `shard1_census_rca(md, ev)` (`24` báo cáo Dec / `239` lịch sử, `39/41` vs `2/41`, `5` cơ chế `file:line`) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-1-census-rca.md`, `shard-1.ev.jsonl` (`T1.1`) | `T2.1`, `T3.1`, `T3.2` |
| `shard2_2lane_security(md, ev)` (bộ phân loại 4 nhóm, `CORE_HUB_FILES` mở rộng, chống giả mạo) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-2-2lane-security.md`, `shard-2.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `shard3_backup_ledger(md, ev)` (`GIT_INDEX_FILE` CLI backup, `lech bac`, tiền kiểm `Test:`, `spec-ledger`) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-3-backup-ledger.md`, `shard-3.ev.jsonl` (`T1.3`) | `T2.1`, `T3.1`, `T3.2` |
| `merged_dossier_and_blueprint(sources, ev, res, bp)` (SOTA `HTTP 200`, Mâu thuẫn, Blueprint sẵn sàng `build`) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/{sources.jsonl,evidence.jsonl,blueprint-2lane-architecture.md}`, `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md` (`T2.1`) | `T3.1`, `T3.2` |
| `verified_ultra_qc(qc_md)` (`QC-RES` `0 CRIT/HIGH/MED`, `0` thay đổi ngoài `docs/tdq/`) | `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md` (`T3.1`) | `T3.2`, Cổng commit |
| `verified_final_report(dd, md, html, man)` (Report + Archify HTML `current` + Tailscale `HTTP 200`) | `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/report-drilldown.json`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.{md,html,manifest.json}` (`T3.2`) | Cổng người dùng |

## P1 — Wave 1: Phẫu thuật Thực nghiệm & Thiết kế 3 Trụ cột Kiến trúc (3 nhánh đọc-chỉ song song)
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task, cap 35) -->

- [x] **T1.1** (e12m) Shard 1 (`Census & 5 RCA Mechanisms`): Đối soát toàn bộ `24` báo cáo tháng 12/`239` lịch sử (`19` báo cáo trọng tâm: `16` tiền-SDD2 + `3` hậu-`SDD2_MOC`, và kiểm chéo `21` báo cáo tiền-SDD2 đạt `0/21` `--kind scope`) xác nhận tỷ lệ `39/41` (`95.1%`) nhiễu vs `2/41` (`4.9%`) lệch thật; xác minh `file:line` cả `5` cơ chế trong Rust & Python (`storage.rs`, `gates.rs`, `lifecycle.rs`, `approve.rs`, `guards.rs`, `plan_cmd.rs`, `verify_cmd.rs`, `tdq_verify.py`, `tdq_state_gates.py`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `doc_lint.py`, readiness) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards'); md=p.joinpath('shard-1-census-rca.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-1.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; ver=[r for r in rows if r.get('status')=='[Verified]']; mechs={r.get('mechanism_or_area','') for r in rows}; assert len(ver)>=10 and all(k in md for k in ('39/41','2/41','storage.rs','gates.rs','lifecycle.rs','plan_cmd.rs','tdq_verify.py')) and len(mechs)>=5"`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, không tự suy đoán `file:line` ngoài bằng chứng đọc được
  - Chạm: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-1-census-rca.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-1.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-1-census-rca.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-1.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/reports/*.md`, `hooks/rust/tdq-dispatch/src/**`, `scripts/*.py`, `tests/test_tdq_readiness.py` | Produces: `shard1_census_rca(md, ev)`
  - Neo & Công cụ: Dùng `research` subagent + `LSP`/`Grep` kiểm chứng từng dòng `file:line` và số liệu báo cáo
  - Trước → Sau: Mới có thống kê sơ bộ `19` báo cáo → Kiểm kê đầy đủ `24` báo cáo tháng 12 + `>= 10` bản ghi `[Verified]` cho `5` cơ chế
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.1`, HỆ THỐNG PHẢI chứng minh đủ `5` cơ chế gây nhiễu Rust/Python kèm `file:line` thật và khớp số liệu `39/41` vs `2/41` (`0/21` tiền-SDD2)
  - Logic cốt lõi: Tách rạch ròi từng mục trong `20` mục perf-opt (`18` scope vs `2` thật), `16` mục v2.8.0, `5` mục full-mcp và `2` mục metric tiền-SDD2 (`Q2`, `Q8`).
  - Ca góc hiểm & Assert: Phân biệt rõ số liệu `16` baseline vs `21` tổng tiền-SDD2 tháng 12 trong `239` báo cáo để không mâu thuẫn số đếm · `assert len(ver) >= 10`
  - Dùng: `tdq-workflow-agy_lsp` & `Grep` (mcp)
  - Để: Truy vết chính xác định nghĩa và điểm gọi hàm Rust/Python cho cả `5` cơ chế RCA
  - Ra: `shard-1-census-rca.md` và `shard-1.ev.jsonl`
  - Kiểm: Test đếm `>= 10` `[Verified]`, đủ `5` cơ chế và các số liệu `39/41`, `2/41` PASS
  - Không dùng cho: Không sửa tệp nguồn hoặc thiết kế phần backup/ledger của `T1.3`

- [x] **T1.2** (e14m) Shard 2 (`Bộ lọc 2 Làn, CORE_HUB_FILES & Chống giả mạo`): Thiết kế bộ phân loại đường dẫn 4 nhóm (`Free Exempt` `docs/tdq/`+`docs/workinglog/`; `Warning-Only` `scope_audit_warnings` gồm `log` ở `docs/tdq/logs/**`+`artifacts/**`, `test QC` chỉ ở `tests/**`+`hooks/rust/**/tests/**`+`*/tests.rs` có `#[cfg(test)]`, SSOT-provenance `docs/architecture/`+`scripts/defaults/token-budget.json`, vá `## QC vòng N` không chạm Hub; `Hub-Auto-Backup & Blocking`; `Hard-Blocking lech_spec`), mở rộng `CORE_HUB_FILES` Rust/Python thêm `plan_cmd.rs`, `lifecycle.rs`, `approve.rs`, `verify_cmd.rs`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `doc_lint.py`, `bin/*`, `prebuilt/**`, `tools/patches/agy_*`, và ma trận chống giả mạo (`symlink_metadata`, `..`, case-folding, chặn `*test*` ở `scripts/`/`src/` và `*/tests.rs` thiếu `#[cfg(test)]`, giữ `K-1` `schema_version=6` và `K-3` `<= 15 ms`) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards'); md=p.joinpath('shard-2-2lane-security.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-2.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=8 and all(k in md for k in ('CORE_HUB_FILES','symlink','#[cfg(test)]','scope_audit_warnings','schema_version','plan_cmd.rs','tdq_meta_gate.py'))"`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, không hạ `bin/*`/`prebuilt/**`/`agy_*` hay file runtime xuống cảnh báo nhẹ
  - Chạm: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-2-2lane-security.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-2.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-2-2lane-security.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-2.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `storage.rs`, `guards.rs`, `tdq_verify.py`, `docs/kien-truc.md` (`K-1..K-5`) | Produces: `shard2_2lane_security(md, ev)`
  - Neo & Công cụ: Dùng `research` subagent + `LSP` kiểm tra cả hai bản `is_test_rel_path`, `is_exempt_scope_path`, `CORE_HUB_FILES`, `SDD2_MIRROR_PAIRS`
  - Trước → Sau: `is_test_rel_path` hở `*test*` khắp kho & `CORE_HUB_FILES` thiếu nhiều file điều phối → Ma trận 4 nhóm + rào chống giả mạo đồng bộ Rust & Python
  - Tiêu chí chấp nhận (EARS): LUÔN bảo đảm mọi đường dẫn `.log`/`*test*` đặt trong thư mục runtime, symlink thoát kho hoặc `CORE_HUB_FILES` PHẢI bị chặn Fail-Closed và không phình `state.json`
  - Logic cốt lõi: Tách telemetry cảnh báo sang JSONL cô lập (`artifacts/`/`docs/tdq/logs/`) hoặc trường tùy chọn giữ `schema_version=6`; đường kiểm tra `PreToolUse` chỉ dùng so chuỗi `< 1 ms`.
  - Ca góc hiểm & Assert: Chặn trường hợp `tests.rs` không chứa `#[cfg(test)]`, lệch chữ hoa-thường trên macOS/Windows và sửa tay `bin/*` không qua lệnh build · `assert len(rows) >= 8`
  - Dùng: `tdq-workflow-agy_lsp` & `Grep` (mcp)
  - Để: Rà hết mọi call-site của `CORE_HUB_FILES`, `is_exempt_scope_path` và `is_test_rel_path` ở cả Rust & Python
  - Ra: `shard-2-2lane-security.md` và `shard-2.ev.jsonl`
  - Kiểm: Test kiểm tra `>= 8` bản ghi và đủ từ khóa kiến trúc + bảo mật trong shard 2 PASS
  - Không dùng cho: Không tự viết code vá trực tiếp vào `storage.rs` hay `tdq_verify.py`

- [x] **T1.3** (e14m) Shard 3 (`CLI GIT_INDEX_FILE Backup, Tiền kiểm Test: & spec-ledger`): Thiết kế luồng ngoài hook `PreToolUse` từ chối thuần (`<= 15 ms`) trả lệnh CLI `tdq state lech hub-backup` dùng temporary `GIT_INDEX_FILE` (`read-tree HEAD`, `update-index`, `write-tree`, `commit-tree`, `update-ref refs/tdq-backups/<slug>/<id>`, lọc `is_secret_blocked_path`, tiền kiểm không vướng merge/rebase/detached/worktree lỗi, giữ cố định `git_head`) + hoàn tác đúng `1` tệp qua `cmd_lech_decide`/`lech bac`; thiết kế tiền kiểm khô lệnh `Test:` lúc `plan --check-all` tái sử dụng `split_safe_and_subcommands` (`verify_cmd.rs:298`) + kiểm sàn `R14` + giới hạn `extract_paths_from_text` cho tệp gốc không gạch chéo trên dòng `Chạm:`; và thiết kế `build_lech_item` (`entry.id`, `target`, `backup_ref`) nối khớp `check_report_ledger_gate` đòi `duyet` + `git_head` tươi + `worktree_diff_sha256` tươi + receipt dự phòng `exit == 0` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards'); md=p.joinpath('shard-3-backup-ledger.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-3.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=8 and all(k in md for k in ('GIT_INDEX_FILE','refs/tdq-backups','lech bac','split_safe_and_subcommands','entry.id','worktree_diff_sha256','R14'))"`
  - Req: `§1c#M3, §1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, cấm thiết kế chạy `git commit` trong `PreToolUse` hoặc mở khóa `report` thiếu `git_head`/`diff_sha256` tươi
  - Chạm: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-3-backup-ledger.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-3.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-3-backup-ledger.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/shards/shard-3.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `gates.rs`, `lifecycle.rs`, `approve.rs`, `guards.rs`, `plan_cmd.rs`, `verify_cmd.rs`, `tdq_state_gates.py`, `tdq_state_lifecycle.py` | Produces: `shard3_backup_ledger(md, ev)`
  - Neo & Công cụ: Dùng `research` subagent + `LSP` đối chiếu `entry_receipt_valid` (`gates.rs:421`), `cmd_lech_decide` (`lifecycle.rs:509`), `split_safe_and_subcommands` (`verify_cmd.rs:298`)
  - Trước → Sau: Thiếu sao lưu cô lập cho `Hub`, thiếu tiền kiểm `Test:` trước khi đóng băng và `spec-ledger` tách rời `lech_spec` → Đặc tả đầy đủ luồng backup tạm + `lech bac` + tiền kiểm + cổng ledger chặt
  - Tiêu chí chấp nhận (EARS): KHI QC cần sửa `Hub` ngoài `Chạm:`, HỆ THỐNG PHẢI đặc tả cơ chế snapshot giữ nguyên `git_head` & dirty edits khác, hoàn tác đúng `1` tệp khi từ chối, và bảo đảm cổng `report` không bao giờ bỏ qua `git_head`/`worktree_diff_sha256`
  - Logic cốt lõi: Xử lý cả cây làm việc đang có tệp sửa dở chưa staged và khôi phục index sạch (`git reset -q -- <file>`) sau `update-ref` cô lập để tránh ảo giác `git status` lệch.
  - Ca góc hiểm & Assert: Cấm mở khóa `check_report_ledger_gate` chỉ vì có nhãn `duyet` chung chung mà thiếu khớp `entry.id` + receipt chạy lại · `assert len(rows) >= 8`
  - Dùng: `tdq-workflow-agy_lsp` & `Grep` (mcp)
  - Để: Xác thực chữ ký và tham số thực tế của `entry_receipt_valid`, `cmd_lech_decide` và `split_safe_and_subcommands`
  - Ra: `shard-3-backup-ledger.md` và `shard-3.ev.jsonl`
  - Kiểm: Test kiểm tra `>= 8` bản ghi và đủ từ khóa backup/rollback/ledger trong shard 3 PASS
  - Không dùng cho: Không chạm vào các tệp Python/Rust thật

**Xong P1 khi**: Cả 3 nhánh `T1.1`–`T1.3` hoàn tất `6` tệp tách rời, mỗi shard pass test Python tự kiểm và `0` thay đổi ngoài `docs/tdq/`.

## P2 — Wave 2: Đối chiếu SOTA Đa nguồn & Bản thiết kế Sẵn sàng Nâng cấp `build`

- [x] **T2.1** (e14m) Hợp nhất chứng cứ, xác thực SOTA `HTTP 200` và soạn Blueprint sẵn sàng `escalate-to-build`: Kiểm chứng live `HTTP 200` toàn bộ URL trong `sources.jsonl` (bổ sung trường `http_status: 200`, bảo đảm `>= 2` nguồn độc lập/luận điểm cốt lõi gồm cả `GIT_INDEX_FILE`/`update-ref` snapshot), hợp nhất `shard-1..3.ev.jsonl` thành `evidence.jsonl` không trùng ID, hoàn thiện `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md` (có Bảng Mâu thuẫn giữ `K-1..K-5` và `100%` thẻ `[Verified]`/`[Inferred]`/`[Disputed]`), và soạn `blueprint-2lane-architecture.md` (ma trận parity Rust <-> Python, lược đồ JSONL/`state.json`, hợp đồng CLI `hub-backup`/`lech bac`/`plan --check-all`, bảng ca góc hiểm, bản đồ `Chạm:` sẵn sàng nâng cấp `build`) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca'); srcs=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; web=[s for s in srcs if str(s.get('origin','')).startswith('web:')]; ev=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; res=pathlib.Path('docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md').read_text('utf-8'); bp=p.joinpath('blueprint-2lane-architecture.md').read_text('utf-8'); ids=[r['id'] for r in ev]; assert len(ids)==len(set(ids)) and len(ev)>=26 and len(web)>=9 and all(s.get('http_status')==200 for s in web) and all(k in res for k in ('Verified','K-1','Mâu thuẫn')) and all(k in bp for k in ('Rust','Python','CORE_HUB_FILES','GIT_INDEX_FILE','Chạm:')); subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','lint','docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md'],check=True)"`
  - Req: `§1c#M5, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, không trích nguồn chưa kiểm tra HTTP `200`
  - Chạm: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/sources.jsonl`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/evidence.jsonl`, `docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md`
  - Sinh ra: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/evidence.jsonl`, `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md`
  - Cần: `T1.1, T1.2, T1.3`
  - Giao tiếp: Consumes: `shard1_census_rca(md, ev)`, `shard2_2lane_security(md, ev)`, `shard3_backup_ledger(md, ev)` | Produces: `merged_dossier_and_blueprint(sources, ev, res, bp)`
  - Neo & Công cụ: Dùng `tavily-primary` (nếu cần thêm nguồn) + `curl -sIL` kiểm `HTTP 200`, viết `evidence.jsonl`, `research/*.md` và `blueprint-2lane-architecture.md`
  - Trước → Sau: Ba nhánh phân tích rời và sổ nguồn chưa lưu `http_status` → Bộ hồ sơ hợp nhất `100%` gắn thẻ nhận thức và Blueprint chi tiết đủ nâng cấp sang `build`
  - Tiêu chí chấp nhận (EARS): LUÔN bảo đảm `>= 9` nguồn web đều đạt `http_status == 200`, `>= 26` bằng chứng không trùng ID, có Bảng Mâu thuẫn giữ `K-1..K-5` và `research.md` đạt `cli lint` exit `0`
  - Logic cốt lõi: Đối chiếu trực diện xung đột giữa chuẩn công nghiệp (`warn` vs `deny`, `git snap`) với Hiến chương `K-1..K-5` để chốt điểm cân bằng tối ưu.
  - Ca góc hiểm & Assert: Hạ xuống `[Disputed]` bất kỳ luận điểm nào thiếu `>= 2` nguồn độc lập hoặc chết URL · `assert len(ids) == len(set(ids)) and all(s.get('http_status') == 200 for s in web)`
  - Dùng: `tdq-workflow-agy_tavily-primary` (mcp)
  - Để: Bổ sung hoặc thay thế ngay nếu có nguồn nào trong `sources.jsonl` không trả HTTP `200`
  - Ra: `sources.jsonl`, `evidence.jsonl`, `research/*.md`, `blueprint-2lane-architecture.md`
  - Kiểm: Test JSONL + từ khóa Blueprint + `cli lint` `research.md` PASS
  - Không dùng cho: Không tự ý chuyển request sang `build` khi chưa có lệnh user

**Xong P2 khi**: `T2.1` PASS kiểm tra `evidence.jsonl` (`>= 26`), `sources.jsonl` (`>= 9` web `http_status==200`), `blueprint-2lane-architecture.md` đủ ma trận parity và `research.md` pass `cli lint`.

## Cụm song song
- **Wave 1 (`3` subagent `research` chạy song song cùng lúc, `workspace: "inherit"`, `no_worktree + evidence`, `0` trùng file ghi):** `T1.1` (`shard-1*`) || `T1.2` (`shard-2*`) || `T1.3` (`shard-3*`).
- **Wave 2 (`T2.1`):** Điều phối viên kiểm HTTP `200` và hợp nhất `sources.jsonl` + `evidence.jsonl` + `research.md` + `blueprint-2lane-architecture.md`.
- **Wave 3 (`T3.1` -> `T3.2`):** Kiểm định độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer`, `workspace: "inherit"`), sau đó xuất Báo cáo cuối & Archify Drilldown HTML.

## Luật file nóng (một file, nhiều task chạm)
- `0` tệp xung đột ghi giữa các tác vụ song song: mỗi shard trong Wave 1 sở hữu cặp tệp riêng biệt; chỉ một chủ ghi duy nhất cho mỗi artifact ở Wave 2 và Wave 3; toàn bộ mã nguồn sản phẩm bị khóa chỉ-đọc `100%`.

## P3 — Log & Kiểm định Bắt buộc (QC Ultra `T3.1` & Báo cáo cuối `T3.2`)

Log & Unit test: BỎ — Thuần điều tra chỉ đọc (`Work kind: investigate`), không chỉnh sửa mã nguồn runtime sản phẩm.

- [x] **T3.1** (e10m) Kiểm định độc lập mức `ultra` (`tdq-qc-tester` & `tdq-reviewer` Red-Team): Rà soát độc lập `Q1..Q5` & `QC-RES` (đối soát chéo số liệu `39/41` vs `2/41` trên `19`/`24` báo cáo và `file:line` 5 cơ chế, kiểm tra sống `HTTP 200` các URL trong `sources.jsonl`, tấn công thử lỗ hổng giả mạo `.log`/`*test*`/symlink/`bin/*` và ca góc `GIT_INDEX_FILE`/`lech bac`/`spec-ledger`, xác nhận ranh giới chỉ-đọc `0` thay đổi trong mã nguồn sản phẩm và `0 .pyc`), xuất `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md` đạt `0 CRIT`, `0 HIGH`, `0 MED` — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; qc=pathlib.Path('docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md').read_text('utf-8'); dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); pyc=[x for x in pathlib.Path('scripts').rglob('*.pyc')]+list(pathlib.Path('plugins').rglob('*.pyc')); assert dirty=='' and not pyc and all(k in qc for k in ('QC-RES','Q1','Q5','PASS')); subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','lint','docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md'],check=True)"`
  - Req: `§1c#M5, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ ghi biên bản QC tại `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md`
  - Chạm: `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md`
  - Sinh ra: `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `merged_dossier_and_blueprint(sources, ev, res, bp)` | Produces: `verified_ultra_qc(qc_md)`
  - Neo & Công cụ: Gọi `tdq-qc-tester` và `tdq-reviewer` chạy kiểm chứng độc lập song song rồi ký biên bản `QC-RES`
  - Trước → Sau: Bản nghiên cứu và Blueprint vừa hoàn thành → Biên bản QC mức `ultra` xác nhận `PASS` (`0 CRIT/HIGH/MED`)
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI đạt `Q1..Q5` & `QC-RES` `PASS`, `0` lỗ hổng `CRIT/HIGH/MED` chưa vá, `0` diff ngoài `docs/tdq/`/`docs/workinglog/`, và `cli lint` exit `0`
  - Logic cốt lõi: Nếu `tdq-qc-tester` hoặc `tdq-reviewer` phát hiện điểm yếu, phải vá ngay vào `research.md`/`blueprint-2lane-architecture.md` rồi chạy tái kiểm định cho tới khi `PASS` hoàn toàn.
  - Ca góc hiểm & Assert: Rà lại mọi đường dẫn `file:line` mới bổ sung trong Blueprint xem có thật trên đĩa hay không · `assert dirty == '' and not pyc and 'PASS' in qc`
  - Dùng: `tdq-qc-tester` & `tdq-reviewer`
  - Để: Bảo đảm kiểm chứng độc lập hai chiều ở ngưỡng `ultra` (`muc_qc=ultra`)
  - Ra: `docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md`
  - Kiểm: Test trạng thái sạch + `QC-RES`/`PASS` + `cli lint` exit `0` PASS
  - Không dùng cho: Không chỉnh sửa mã nguồn hoặc soạn thay báo cáo cuối

- [x] **T3.2** (e10m) Xuất Báo cáo Tổng hợp Cuối & Archify Drilldown HTML (`2A`): Hoàn tất `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md` (đủ `Trước request`/`Sau request`/`Đã test`/`Kết quả test`, bảng thời gian, RCA thực nghiệm `39/41` vs `2/41`, `5` cơ chế, thiết kế 2 làn + `GIT_INDEX_FILE` + `Test:` + `spec-ledger` và hướng dẫn rõ cách gọi `escalate-to-build`), soạn `report-drilldown.json`, render Archify HTML, xác thực `cli lint` exit `0`, `cli archify verify` = `current`, `tdq_meta_gate.py --files` PASS và kiểm tra Tailscale Serve trả `HTTP 200` — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; rp=pathlib.Path('docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md').read_text('utf-8').lower(); assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test','escalate-to-build')); subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','lint','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md'],check=True); subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','archify','verify','--document','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md','--manifest','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.manifest.json'],check=True); subprocess.run(['python3','-B','-X','utf8','scripts/tdq_meta_gate.py','--files','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md'],check=True)"`
  - Req: `§1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ đọc mã nguồn; không sửa `reports/*.md` sau khi đã `archify render`
  - Chạm: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/report-drilldown.json`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.html`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.manifest.json`
  - Sinh ra: `docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/report-drilldown.json`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.html`, `docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.manifest.json`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `merged_dossier_and_blueprint(sources, ev, res, bp)`, `verified_ultra_qc(qc_md)` | Produces: `verified_final_report(dd, md, html, man)`
  - Neo & Công cụ: Soạn Báo cáo + `report-drilldown.json`, chạy `cli archify render`, `cli archify verify`, kiểm Tailscale Serve `HTTP 200` (tuyệt đối không bật `tailscale funnel`)
  - Trước → Sau: Hồ sơ phân tích kỹ thuật rời → Báo cáo tổng hợp chuẩn Zone 1/2 kèm giao diện HTML Drilldown dễ tra cứu trên mạng nội bộ Tailnet
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.2`, HỆ THỐNG PHẢI đạt `cli lint` exit `0`, `archify verify` `current`, `tdq_meta_gate.py --files` PASS và URL Tailscale Serve trả `HTTP 200`
  - Logic cốt lõi: Đưa gọn nguyên nhân, số liệu `39/41` vs `2/41` và lựa chọn thiết kế lên đầu báo cáo, còn sơ đồ 4 nhóm và lộ trình `Chạm:` chi tiết vào Drilldown HTML.
  - Ca góc hiểm & Assert: Luôn xuất HTML trước rồi mới chốt chữ ký manifest; giữ nguyên Zone 1 không chứa mã nguồn thô (`R18`) · `assert 'escalate-to-build' in rp`
  - Dùng: `tdq-workflow-agy_lsp` & `Grep` (mcp)
  - Để: Rà soát chéo lần cuối tên tệp và biểu tượng đưa vào bảng `Chạm:` đề xuất nâng cấp `build` trong báo cáo
  - Ra: Báo cáo `.md`, `.html`, `.manifest.json` và `report-drilldown.json`
  - Kiểm: Test nội dung báo cáo + `cli lint` + `archify verify` + `tdq_meta_gate.py --files` PASS
  - Không dùng cho: Không tự ý kích hoạt `escalate-to-build` hoặc chạy `git commit`

**Xong P3 khi**: `T3.1` ký `PASS` (`0 CRIT/HIGH/MED`) và `T3.2` xuất đủ Báo cáo + Archify HTML `current` trả Tailscale `HTTP 200`.

## QC vòng 1 — fix

- [x] **QC1.1** (e8m) Vá đủ `4 CRIT`, `2 HIGH`, `1 MED`, `1 LOW` từ `tdq-reviewer` (`2210c670`) + `4 LOW` từ `tdq-qc-tester` (`ee00b6e6`): (1) Tier 3 miễn trừ `Chạm:` Hub hợp lệ qua cả `implement|qc|report` tại `gates.rs:470` + `read_plan_allowed_files_for_guard` hợp nhất `## QC vòng N`; (2) thêm `docs/tdq/.tdq-runtime/**`, `docs/tdq/memory/**`, `.git/**` vào Tier 0, gấp `fold_scope_case` trước Tier 0/2a và khóa `.{log,jsonl}` không phân biệt hoa-thường trên Linux; (3) gọi `resolve_rel_within_workspace` trước khi kiểm `..` thoát kho để giữ `tests/test_sdd2_p1_ledger.py:502-503` + đổi `"id"` của `lech_spec` sang số nguyên (`12`); (4) đóng băng `fallback_cmd_sha256` từ `Dự phòng`/`Fallback:` lúc `approve plan` để `tdq verify --waiver` không vi phạm lệnh cấm `--cmd`, xử lý `snap.is_none()`; (5) bổ sung các mô-đun chia tách (`swarm_scope.rs`, `v2_policy.rs`, `plan_grants.rs`, `schema.rs`, `doc_lint_cmd/**`, `team_cmd/**`, `finish_cmd.rs`, `archify_status.rs`, `tdq_state_io.py`, `tdq_finish.py`, `tdq_archify.py`, `tools/build_agy_plugin.py`) vào `CORE_HUB_FILES` và sửa `§7 Chạm:` (`verify_cmd.rs`, `schema.rs`, `tdq_state_io.py`); (6) hỗ trợ Hub mới (`pre_edit_blob_sha=null`), giữ mode `100755`/`100644` qua index/Windows và xóa toàn bộ receipt `SpecLedgerEntry` (`allowed_files`/`related_tests`, bỏ `cone_files`) khi `lech bac` chạm Hub; (7) kiểm `mod.rs` sau khi bỏ comment + chặn export runtime trong `tests.rs`, parse cờ Python (`-B/-X/-u/-E/-s`) + `--files` khác rỗng ở `check_all` bằng hàm bổ sung không gãy 1-arg `extract_plan_ledger_spec`; (8) thay `archify_status.rs:2297` bằng `validate_child_rel_path` `:626-641` và đồng bộ `req_id` trong `scope-warnings.jsonl` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; bp=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md').read_text('utf-8'); assert all(k in bp for k in ('implement | qc | report','docs/tdq/.tdq-runtime','fold_scope_case','resolve_rel_within_workspace','fallback_cmd_sha256','swarm_scope.rs','verify_cmd.rs','pre_edit_blob_sha','validate_child_rel_path','req_id')) and 'L-12' not in bp and 'cone_files' not in bp and ':2297' not in bp"`

## Quyền lệnh bảo vệ
- mcp:tdq-workflow-agy_lsp — Truy vết tham chiếu hàm Rust/Python trong storage.rs, gates.rs, lifecycle.rs, approve.rs, guards.rs, plan_cmd.rs, verify_cmd.rs và parity Python theo Spec §3b
- mcp:tdq-workflow-agy_tavily-primary — Kiểm chứng và bổ sung nguồn tài liệu chuẩn SOTA đa nguồn trong sources.jsonl theo Spec §3b

## Definition of Done
- [x] Q1 Độ chính xác RCA Thực nghiệm (`39/41` vs `2/41`): Xác thực `100%` số liệu trên `19` báo cáo trọng tâm / `24` tháng 12 (`0/21` tiền-SDD2) và trích dẫn `file:line` cả `5` cơ chế — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca'); ev=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; res=pathlib.Path('docs/tdq/research/2026-12-15-2216-lech-spec-noise-rca.md').read_text('utf-8'); assert len([r for r in ev if r.get('status')=='[Verified]'])>=10 and '39/41' in res and '2/41' in res"`
- [x] Q2 Thiết kế Lọc 2 Làn, `CORE_HUB_FILES` & Chống giả mạo: Đủ `log`, `test QC` (`tests/**`, `**/tests/**`, `*/tests.rs` `#[cfg(test)]`), SSOT-verified warning, `CORE_HUB_FILES` mở rộng và chặn symlink/`..`/case/runtime `*test*` — `TDQ_LOG=0 python3 -B -c "import pathlib; bp=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md').read_text('utf-8'); assert all(k in bp for k in ('CORE_HUB_FILES','scope_audit_warnings','symlink','#[cfg(test)]','plan_cmd.rs','approve.rs','tdq_state_lifecycle.py','tdq_plan_scaffold.py','tdq_meta_gate.py','doc_lint.py'))"`
- [x] Q3 Thiết kế `GIT_INDEX_FILE` Backup, Tiền kiểm `Test:` & `spec-ledger`: Ngoài `PreToolUse` (`<= 15 ms`), `refs/tdq-backups/...` giữ `git_head`, `lech bac` 1 tệp, `split_safe_and_subcommands` + `R14`, `entry.id` + `git_head`/`diff_sha256` tươi — `TDQ_LOG=0 python3 -B -c "import pathlib; bp=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca/blueprint-2lane-architecture.md').read_text('utf-8'); assert all(k in bp for k in ('GIT_INDEX_FILE','refs/tdq-backups','lech bac','is_secret_blocked_path','split_safe_and_subcommands','entry.id','worktree_diff_sha256','R14'))"`
- [x] Q4 Triangulation Đa nguồn & Sẵn sàng `escalate-to-build` (`QC-RES`): `>= 9` nguồn web `http_status==200`, `>= 2` nguồn/luận điểm gồm cả rollback, `100%` thẻ `[Verified/Inferred/Disputed]`, Bảng Mâu thuẫn giữ `K-1..K-5` — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-15-2216-lech-spec-noise-rca'); srcs=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; web=[s for s in srcs if str(s.get('origin','')).startswith('web:')]; bp=p.joinpath('blueprint-2lane-architecture.md').read_text('utf-8'); assert len(web)>=9 and all(s.get('http_status')==200 for s in web) and 'Chạm:' in bp and 'Rust' in bp and 'Python' in bp"`
- [x] Q5 Ranh giới Chỉ đọc, QC Ultra & Báo cáo Archify HTML: `0` thay đổi ngoài `docs/tdq/`/`docs/workinglog/`, `0 .pyc`, `QC-RES` `PASS`, `cli lint` `exit 0`, `archify verify` `current`, `tdq_meta_gate.py --files` `PASS` — `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); qc=pathlib.Path('docs/tdq/qc/2026-12-15-2216-lech-spec-noise-rca.md').read_text('utf-8'); assert dirty=='' and not list(pathlib.Path('scripts').rglob('*.pyc')) and 'PASS' in qc; subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','lint','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md'],check=True); subprocess.run(['./bin/tdq-dispatch-darwin-arm64','cli','archify','verify','--document','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md','--manifest','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.manifest.json'],check=True); subprocess.run(['python3','-B','-X','utf8','scripts/tdq_meta_gate.py','--files','docs/tdq/reports/2026-12-15-2216-lech-spec-noise-rca.md'],check=True)"`
