# PLAN — Nâng phiên bản 0.109.0, phát hành đa nhánh, đẩy Git và cập nhật cục bộ

Ngày: 2026-11-28 · Spec: ../spec/2026-11-28-2141-bump-version-release-push-local.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo bằng tdq_bench.py simulate (đội 12,3 phút so với main 16,3 phút, chênh 4,0 phút trên 8 task và 4 đợt với hệ số agent 1,5) (ĐÃ CHỐT: subagent)
Trạng thái plan: ĐÃ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia việc phát hành bản mới thành bốn chặng nối tiếp rõ ràng từ nâng số phiên bản tới đẩy lên GitHub. Chặng đầu đồng bộ khai báo đa nền tảng, tham chiếu động kiểm thử và biên dịch Rust trên cả ba hệ điều hành thật. Chặng hai đóng gói lại plugin Antigravity, cập nhật tài liệu giới thiệu và làm mới đồ thị cùng Master Map. Chặng ba cập nhật máy cục bộ, đo dịch vụ log và chạy trọn bộ kiểm thử mức đầy đủ. Chặng cuối hợp nhất về nhánh phát triển, xuất hai nhánh sạch, gắn nhãn và đẩy lên kho chung.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Nâng version gốc 0.109.0, tham chiếu động test và biên dịch Rust 3 OS thật
- P2 — Đóng gói plugin Antigravity 0.109.0, cập nhật tài liệu, Graphify và Master Map
- P3 — Cài đặt máy cục bộ, log service TDQ_LOG=1/0 và kiểm chứng mức full
- P4 — Hợp nhất dev, xuất bản nhánh sạch, gắn tag v0.109.0 và push origin
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../plugins/tdq-workflow-agy/skills/tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `main` (Leader) hoặc `tdq-implementer` | `inherit` | `high` | Giữ mặc định session; user có thể đổi model hoặc effort ngay khi duyệt |
| `qc` | `main` (Leader, `muc_qc=full`) | `inherit` | `high` | Chạy đủ DoD `Q1`–`Q5`, `QC-F1`–`QC-F4`, `smoke-e2e --changed` và `tron-bo` |
| `report` | `main` (Leader) | `inherit` | `high` | Xuất báo cáo 4 phần + Archify HTML, ghi workinglog và đóng `state.json` về `idle` |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase và phụ thuộc `Cần:` là bắt buộc — không đảo ngược.
2. Mỗi task: đánh `[~]` khi bắt đầu → chạy kiểm tra nền/test đỏ trước → sửa → chạy lệnh `Test:` xanh → đổi sang `[x]` NGAY vào file này.
3. Giữa các bước dùng kiểm chứng đích và `tdq_test.py vung-cham`; trọn bộ `tron-bo` chạy ở `T3.2` và cổng QC (`muc_qc=full`).
4. Mọi lệnh chạm state của workflow trong test phải cách ly `TDQ_PROJECT_DIR=<thư mục tạm>`; state thật chỉ ghi qua `scripts/tdq_state.py`.
5. QC FAIL → thêm task fix `QCn.1` vào mục `## QC vòng N — fix` của file này (không cần duyệt lại), lặp đến khi xanh 100%.
6. Không ghi mật khẩu hay thông tin đăng nhập SSH vào file trong kho mã nguồn; không thêm trailer `Co-Authored-By:` vào commit/tag; xin xác nhận user trong chat nếu `TDQ:GIT` chặn `git push` ở `T4.1`.
7. Tuân thủ 6 mã cấm cơ học (`ANTI-1` Fake Red, `ANTI-2` Blind Assertion, `ANTI-3` Dirty State Git, `ANTI-4` Late Tick, `ANTI-5` Raw Dump, `ANTI-6` Broad Area).

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Phiên bản & Rust 3 OS | Manifest host, `Cargo.toml`, `DEFAULT_PLUGIN_VERSION` và 3 binary giữ `0.108.0`; `test_agy_plugin_validate.py` hardcode chuỗi `"0.108.0"` | Toàn bộ source/manifest nâng `"0.109.0"`, test tham chiếu động `PLUGIN_VERSION`, biên dịch & test `tdq-dispatch` `0.109.0` trên Windows, SSH Linux `serverai` (`100.89.204.103`) và SSH macOS `100.78.55.36` |
| Plugin, Tài liệu & Master Map | `plugins/tdq-workflow-agy/` ở `0.108.0`; `README.md` giữ câu cũ cấm popup; `docs/architecture/` `stale` `49` lý do | Gói AGY `0.109.0` (`0` findings), `CHANGELOG.md <= 500` dòng, `README.md` cập nhật native UI + badge mới, `graphify` & Master Map đạt `current` |
| Cục bộ & Nhánh Phát hành | `~/.gemini/` ở `0.108.0`; `dev` đi trước `origin/dev` `48` commit; `main`/`release/antigravity`/tag ở `v0.108.0` | Antigravity local `0.109.0` giữ RTK/Caveman, merge `dev`, xuất `main` + `release/antigravity`, tag `v0.109.0` trên `main` và push khớp `origin` |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu trực tiếp bản HTML Trước/Sau đã duyệt [2026-11-28-2141-bump-version-release-push-local-preview.html](../spec/2026-11-28-2141-bump-version-release-push-local-preview.html) và manifest `docs/tdq/spec/2026-11-28-2141-bump-version-release-push-local-preview.manifest.json` (`binding: current`).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: docstring/comment ở `scripts/`, `tools/` viết tiếng Anh (`i18n_check.py` `0` lỗi mới); `CHANGELOG.md`/`README*.md` chuẩn `doc_lint`; `TDQ_LOG=0` ra `0B` stderr; `GIỮ NGUYÊN` toàn bộ logic runtime hook/CLI đã nghiệm thu và không lưu thông tin nhạy cảm SSH trên đĩa.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `version = "0.109.0"`, `DEFAULT_PLUGIN_VERSION`, `PLUGIN_VERSION` dynamic tests | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.{toml,lock}`, `bin/tdq-dispatch.exe`, `tests/test_agy_plugin_validate.py` (`T1.1`) | `T1.2`, `T2.1`, `T2.2`, `T3.2`, `T4.1` (`build_portable.py`) |
| Native `0.109.0` Linux musl & macOS arm64 binaries | `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64` (`T1.2`) | `T2.1`, `T3.2`, `T4.1` |
| `agy_manifests.PLUGIN_VERSION = "0.109.0"` & `plugins/tdq-workflow-agy/` | `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`, `plugins/tdq-workflow-agy/` (`T2.1`) | `T2.3`, `T3.1`, `T3.2`, `T4.1` |
| `CHANGELOG.md <= 500` dòng (R6) & `README*.md` (`0.109.0` + native UI) | `CHANGELOG.md`, `README.md`, `README-Antigravity.md` (`T2.2`) | `T2.3`, `T3.2`, `T4.1` |
| Master Map `status == "current"` & fresh `graphify` | `graphify-out/`, `docs/architecture/` (`T2.3`) | `T3.1`, `T4.1` |
| `log-verify.json` & cài đặt `~/.gemini/config/plugins/tdq-workflow-agy` | `docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/log-verify.json` (`T3.1`) | `T3.2`, QC `Q3` |
| `docs/verification_evidence.json` & `full` suite receipt | `docs/verification_evidence.json` (`T3.2`) | `T4.1`, QC `Q5` |
| `release-receipt.json` (SHA `dev`/`main`/`release/antigravity`/`v0.109.0`) | `docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/release-receipt.json` (`T4.1`) | QC `Q5`, Report |

## P1 — Nâng version gốc 0.109.0, tham chiếu động test và biên dịch Rust 3 OS thật

- [x] **T1.1** (e6m) Nâng `"0.109.0"` tại `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.toml`, chuyển `tests/test_agy_plugin_validate.py` đọc động `agy_manifests.PLUGIN_VERSION`, rồi test và build Windows x64 `tdq-dispatch.exe` — Test: `py -3 -X utf8 -c "import json, tomllib; from pathlib import Path; assert json.loads(Path('.claude-plugin/plugin.json').read_text(encoding='utf-8'))['version']=='0.109.0'; assert json.loads(Path('.codex-plugin/plugin.json').read_text(encoding='utf-8'))['version']=='0.109.0'; assert json.loads(Path('docs/tdq/.tdq-phat-hanh.json').read_text(encoding='utf-8'))['phien_ban']=='0.109.0'; assert 'DEFAULT_PLUGIN_VERSION = \"0.109.0\"' in Path('scripts/tdq_rust_cli.py').read_text(encoding='utf-8'); assert tomllib.loads(Path('hooks/rust/tdq-dispatch/Cargo.toml').read_text(encoding='utf-8'))['package']['version']=='0.109.0'" ; cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked ; py -3 -X utf8 -m pytest tests/test_tdq_rust_cli.py -q`
  - Req: `§1`, `§2 #1`, `§3c B1`, `§6 Q1-Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` logic Rust trong `hooks/rust/tdq-dispatch/src/*.rs` và không sửa `userConfig` trong `.claude-plugin/plugin.json`.
  - Chạm: `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/Cargo.lock`, `bin/tdq-dispatch.exe`, `tests/test_agy_plugin_validate.py`
  - Cần: Không
  - Giao tiếp: Consumes: hiện trạng `0.108.0` | Produces: `DEFAULT_PLUGIN_VERSION == "0.109.0"`, `Cargo.lock` khớp `0.109.0`, `bin/tdq-dispatch.exe` trả `--version` `0.109.0`
  - Neo & Công cụ: edit_file sửa JSON/TOML/Python và `tests/test_agy_plugin_validate.py` (`_write_fake_upstream`, `test_v2_verify_binary_version_host_and_cross_os`, `test_v2_strict_stage_fails_on_missing_darwin_x64_or_version_skew`, `test_v2_allow_host_only_skew_warns_and_copies_rust_launchers`); run_command chạy cargo test --locked và cargo build --release (tách CARGO_TARGET_DIR ngoài repo) rồi chép sang `bin/tdq-dispatch.exe`
  - Trước → Sau: Khai báo gốc + `tdq_rust_cli.py` giữ `0.108.0` và test hardcode `0.108.0` → đồng bộ `0.109.0` với Windows binary `--version` khớp và test tham chiếu `PLUGIN_VERSION`
  - Tiêu chí chấp nhận (EARS): KHI chạy kiểm tra JSON/TOML, `cargo test --locked`, `bin/tdq-dispatch.exe --version` và `tests/test_tdq_rust_cli.py`, HỆ THỐNG PHẢI trả `"0.109.0"` và exit `0`
  - Logic cốt lõi: Cập nhật `version` ở 5 nguồn gốc trước khi chạy `cargo build --release --locked` để nhúng chuỗi `0.109.0` qua `build.rs`, giữ các chuỗi kiểm âm tính cố ý như `0.107.0` / mismatch trong `test_agy_plugin_validate.py`
  - Ca góc hiểm & Assert: Bảo đảm `test_tdq_rust_cli.py` không lỗi lệch `DEFAULT_PLUGIN_VERSION` khi gặp fixture test · `assert '0.109.0' in out` và `rc == 0`

- [x] **T1.2** (e10m) Biên dịch & chạy `cargo test --locked` cho `tdq-dispatch` `0.109.0` trên 2 máy SSH thật — Linux `x86_64` musl (`serverai` `100.89.204.103` theo `sshinfo.md` Desktop) và macOS `arm64` (`tdq@100.78.55.36`, xác thực cục bộ không ghi vào repo) — cập nhật `bin/tdq-dispatch-linux-x86_64` và `bin/tdq-dispatch-darwin-arm64` — Test: `py -3 -X utf8 -c "from pathlib import Path; b_lin=Path('bin/tdq-dispatch-linux-x86_64').read_bytes(); b_mac=Path('bin/tdq-dispatch-darwin-arm64').read_bytes(); assert b_lin.startswith(b'\x7fELF') and b_mac[:4] in (b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe') and len(b_lin)>500000 and len(b_mac)>500000"`
  - Req: `§1`, `§2 #1`, `§3c B2`, `§6 Q2` · Ngoài phạm vi: Không biên dịch `darwin-x64`, và TUYỆT ĐỐI KHÔNG ghi mật khẩu hoặc thông tin xác thực SSH vào bất kỳ file nào trong repo
  - Chạm: `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: crate `hooks/rust/tdq-dispatch/` bản `0.109.0` từ `T1.1` | Produces: `bin/tdq-dispatch-linux-x86_64` và `bin/tdq-dispatch-darwin-arm64` mới đều pass `cargo test --locked` và in `--version` `0.109.0`
  - Neo & Công cụ: `run_command` đóng gói mã nguồn crate qua đường ống/tạm ngoài workspace, chạy `cargo test --locked` và `cargo build --release --locked` qua SSH trên `serverai` (`x86_64-unknown-linux-musl`) và `100.78.55.36` (`aarch64-apple-darwin`), ghi log stdout xác nhận `--version` `0.109.0`, kéo binary về `bin/`
  - Trước → Sau: Hai binary Linux và macOS còn mang bản `0.108.0` cũ → được biên dịch thật ở bản `0.109.0` khớp `Cargo.toml`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất cả 2 lượt build SSH, mỗi máy PHẢI đạt `cargo test --locked` `0` failed, binary `--version` chứa `0.109.0` và file trong `bin/` đạt đúng header ELF / Mach-O
  - Logic cốt lõi: Tái sử dụng quy trình SSH musl/arm64 đã kiểm chứng ở đợt trước (kiểm `rustup target list --installed`, tách build trên thư mục tạm `/tmp/` phía remote và dọn sạch sau khi kéo file về)
  - Ca góc hiểm & Assert: Nếu mất kết nối mạng hoặc thiếu quyền SSH, gọi `tdq_state.py pause --loai mat-truy-cap` báo user ngay thay vì bỏ qua · `assert b_lin.startswith(b"\x7fELF")`

**Xong P1 khi**: Cả `T1.1` và `T1.2` đạt `[x]`, `0.109.0` đồng bộ trên 3 hệ điều hành thật và mọi manifest nguồn đều khớp `"0.109.0"`.

## P2 — Đóng gói plugin Antigravity 0.109.0, cập nhật tài liệu, Graphify và Master Map

- [>] **T2.1** (e6m) Nâng `"0.109.0"` ở `tools/patches/agy_manifests.py` (`PLUGIN_VERSION`), `tools/patches/__init__.py` và `tools/build_agy_plugin.py`, chạy `py -3 -B tools/build_agy_plugin.py --allow-host-only-skew` tái tạo `plugins/tdq-workflow-agy/`, kiểm `agy plugin validate` và đối chiếu SHA-256 3 OS binary — Test: `py -3 -B tools/build_agy_plugin.py --allow-host-only-skew ; agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json ; py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py tests/test_agy_release_e2e.py -q`
  - Req: `§1`, `§2 #2`, `§3c B3`, `§6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` logic patcher và 23 mã AGY; dùng `--allow-host-only-skew` chỉ để nhường `darwin-x64` cho GitHub Actions CI
  - Chạm: `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`, `plugins/tdq-workflow-agy/`
  - Cần: `T1.2`
  - Giao tiếp: Consumes: 3 binary `0.109.0` trong `bin/` và `tests/test_agy_plugin_validate.py` từ `T1.1`–`T1.2` | Produces: `plugins/tdq-workflow-agy/` mang `"0.109.0"` với `findings == []` và 3 binary khớp SHA-256 `bin/`
  - Neo & Công cụ: edit_file sửa `PLUGIN_VERSION` tại `tools/patches/agy_manifests.py:7` và docstring ở `tools/patches/__init__.py:1`, `tools/build_agy_plugin.py:2,595`; run_command chạy `tools/build_agy_plugin.py` (--allow-host-only-skew), agy.EXE plugin validate --strict --json và kiểm tra i18n
  - Trước → Sau: `PLUGIN_VERSION = "0.108.0"` và gói plugin AGY cũ → gói `plugins/tdq-workflow-agy/` `0.109.0` có `bin/` khớp SHA-256 `bin/` gốc
  - Tiêu chí chấp nhận (EARS): KHI chạy build, validate và pytest liên quan, HỆ THỐNG PHẢI trả `"findings": []`, `plugins/tdq-workflow-agy/plugin.json` mang `"0.109.0"` và SHA-256 3 binary khớp `bin/`
  - Logic cốt lõi: Chuẩn hóa docstring tiếng Anh (`i18n_check`), kiểm `bin-versions.json` hoặc đường fallback `bin/`, và bảo đảm mọi file text trong `plugins/tdq-workflow-agy/` giữ đúng LF
  - Ca góc hiểm & Assert: Không để lọt đường dẫn cá nhân hay `0.108.0` ở manifest AGY · `assert data["findings"] == []` và `assert h_repo == h_plugin`

- [x] **T2.2** (e6m) Thêm đầu mục `## 0.109.0 — 2026-11-28` vào đầu `CHANGELOG.md` (giữ `<= 500` dòng R6), cập nhật `README.md` (`version-0.109.0`, badge `5127%20passed`, cập nhật `L80` sang ưu tiên native question UI kèm fallback chat, `L154` `v0.109.0`) và `README-Antigravity.md` (`v0.109.0`) — Test: `py -3 -X utf8 scripts/doc_lint.py CHANGELOG.md README.md README-Antigravity.md ; py -3 -X utf8 -c "from pathlib import Path; cl=Path('CHANGELOG.md').read_text(encoding='utf-8').splitlines(); rm=Path('README.md').read_text(encoding='utf-8'); ra=Path('README-Antigravity.md').read_text(encoding='utf-8'); assert len(cl)<=500 and any(l.startswith('## 0.109.0') for l in cl); assert 'version-0.109.0' in rm and 'v0.109.0' in rm and 'cấm' not in rm.lower() and 'v0.109.0' in ra"`
  - Req: `§1`, `§2 #3`, `§3c B3`, `§5`, `§6 Q1, Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` nguyên văn lịch sử từ `0.108.0` trở về trước (nếu `CHANGELOG.md` vượt `490` dòng mới chuyển nhóm cũ nhất sang `docs/CHANGELOG-archive-4.md`)
  - Chạm: `CHANGELOG.md`, `README.md`, `README-Antigravity.md`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: nội dung báo cáo 2 đợt `a218af41` và `eec857cb` đã chốt | Produces: `CHANGELOG.md <= 500` dòng và bộ `README*.md` đồng bộ `0.109.0`
  - Neo & Công cụ: `edit_file` trên `CHANGELOG.md:5`, `README.md:3-4,80,154` và `README-Antigravity.md:3`; `run_command` kiểm `doc_lint.py` và điều kiện chuỗi
  - Trước → Sau: `CHANGELOG.md` dừng ở `0.108.0` (`425` dòng), `README.md` ghi `0.108.0`, `5012 passed` và câu cũ cấm popup → có mục `0.109.0` gọn (`<= 500` dòng) và `README*` cập nhật đúng luồng UI mới
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint.py` trên 3 tệp, HỆ THỐNG PHẢI thoát `0` (`0` vi phạm), `len(cl) <= 500`, `README.md` mang `0.109.0` và không còn mô tả cấm popup ở `L80`
  - Logic cốt lõi: Viết mục `0.109.0` súc tích (`~15–20` dòng) tóm gọn cả 2 cột mốc `2026-11-28-1257` (tối ưu Rust/CLI) và `2026-11-28-1537` (ưu tiên native question UI); kiểm lại badge test sau khi `T3.2` chạy xong nếu số ca test tăng
  - Ca góc hiểm & Assert: Giữ `CHANGELOG.md <= 500` dòng (còn dư `~75` dòng trước trần R6 nên vừa đủ, nếu gần `495` thì tách bản `0.97.0` sang archive) · `assert len(cl) <= 500`

- [ ] **T2.3** (e6m) Chạy `graphify extract . --code-only` và `scripts/tdq_archify.py sync-master` đưa Master Map `docs/architecture/` từ `stale` (`49` lý do) về `status == "current"` — Test: `py -3 -X utf8 -m graphify extract . --code-only ; py -3 -X utf8 scripts/tdq_archify.py sync-master --model docs/tdq/models/master.model.json --project . --out docs/architecture ; py -3 -X utf8 -c "import json, subprocess; st=json.loads(subprocess.check_output(['py','-3','-X','utf8','scripts/tdq_archify.py','status','--project','.'], text=True, encoding='utf-8')); assert st['status']=='current' and st['reasons']==[]"`
  - Req: `§1`, `§2 #3`, `§3c B3`, `§6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ báo cáo Archify của các request trước trong `docs/tdq/reports/`
  - Chạm: `graphify-out/`, `docs/architecture/`
  - Cần: `T2.1`, `T2.2`
  - Giao tiếp: Consumes: toàn bộ thay đổi mã nguồn/tài liệu từ `T1.1`–`T2.2` | Produces: `graphify-out/` tươi và `docs/architecture/status.json` có `status == "current"`
  - Neo & Công cụ: `run_command` chạy `graphify extract . --code-only`, `tdq_archify.py sync-master` và `tdq_archify.py status`
  - Trước → Sau: `docs/architecture/` ở trạng thái `stale` với `49` lý do và đồ thị cũ → đồ thị và Master Map đạt `current` (`0` lý do)
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `sync-master`, lệnh `tdq_archify.py status` PHẢI trả JSON với `"status": "current"` và `"reasons": []`
  - Logic cốt lõi: Trích xuất đồ thị mã nguồn mới trước để mọi node/đường dẫn từ 2 đợt mới có mặt, rồi đồng bộ toàn bộ Master Map portal và xác nhận trạng thái `current`
  - Ca góc hiểm & Assert: Nếu chế độ `--incremental` còn sót lý do `stale` do tệp mới thêm ở Rust/CLI, chạy `sync-master` đầy đủ hoặc kiểm node thiếu trong `master.model.json` · `assert st["status"] == "current"`

**Xong P2 khi**: Cả `T2.1`, `T2.2`, `T2.3` đạt `[x]`, `plugins/tdq-workflow-agy/` mang `0.109.0` (`0` findings), `CHANGELOG.md <= 500` dòng và Master Map đạt `current`.

## P3 — Cài đặt máy cục bộ, log service TDQ_LOG=1/0 và kiểm chứng mức full

- [ ] **T3.1** (e5m) Cài đồng bộ `0.109.0` vào `~/.gemini/config/plugins/tdq-workflow-agy` (`tools/install_agy_plugin.py`, giữ nguyên RTK/Caveman), xác minh `~/.gemini/GEMINI.md` và `~/.claude/CLAUDE.md` khớp khối `TDQ:TOOLS`, đo `TDQ_LOG=1/0` trên `build_portable.py` và `tdq-dispatch.exe` (repo + local), ghi biên bản `log-verify.json` — Test: `py -3 -X utf8 tools/install_agy_plugin.py ; py -3 -X utf8 -c "import json, os, subprocess; from pathlib import Path; env0={**os.environ,'TDQ_LOG':'0'}; p0=subprocess.run(['py','-3','-X','utf8','scripts/build_portable.py','--sinh-main','--dry-run'], env=env0, capture_output=True, text=True, encoding='utf-8', check=True); assert p0.stderr==''; env1={**os.environ,'TDQ_LOG':'1'}; p1=subprocess.run(['py','-3','-X','utf8','scripts/build_portable.py','--sinh-main','--dry-run'], env=env1, capture_output=True, text=True, encoding='utf-8', check=True); assert '[' in p1.stderr; inst=json.loads((Path.home()/'.gemini'/'config'/'plugins'/'tdq-workflow-agy'/'plugin.json').read_text(encoding='utf-8')); lv=json.loads(Path('docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/log-verify.json').read_text(encoding='utf-8')); assert inst['version']=='0.109.0' and lv['overall_pass'] is True"`
  - Req: `§1`, `§2 #2`, `§4`, `§6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` cấu hình RTK/Caveman hiện có trong `~/.gemini/config/plugins/tdq-workflow-agy` và không chạm `~/.claude/plugins/` cache
  - Chạm: `docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/log-verify.json` (tạo mới)
  - Cần: `T2.3`
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/` `0.109.0` từ `T2.1` | Produces: bản cài Antigravity cục bộ `0.109.0` + biên bản `log-verify.json` (`TDQ_LOG=1/0` + đối chiếu `GEMINI.md`/`CLAUDE.md`)
  - Neo & Công cụ: `run_command` gọi `tools/install_agy_plugin.py` (không dùng `--sync-local-mcp`), kiểm tra khối `TDQ:TOOLS` trong `~/.gemini/GEMINI.md` và `~/.claude/CLAUDE.md`, chạy `tdq-dispatch.exe --version` cả ở `bin/` lẫn `~/.gemini/.../bin/`, đo `TDQ_LOG=1/0` và lưu `log-verify.json`
  - Trước → Sau: Bản cài Antigravity cục bộ ở `0.108.0` → nâng lên `0.109.0` kèm smoke binary local thành công và giữ nguyên RTK/Caveman
  - Tiêu chí chấp nhận (EARS): KHI chạy với `TDQ_LOG=0`, stderr PHẢI rỗng hoàn toàn (`0` byte); KHI cài xong, `~/.gemini/config/plugins/tdq-workflow-agy/plugin.json` PHẢI mang `"version": "0.109.0"` và binary cục bộ in `0.109.0`
  - Logic cốt lõi: Dùng `sync_tree_inplace` sẵn trong `install_agy_plugin.py`, kiểm tra `TDQ:TOOLS` từ `tdq_setup.py` trên `GEMINI.md`/`CLAUDE.md`, ghi kết quả đo thực tế vào `log-verify.json`
  - Ca góc hiểm & Assert: Nếu file ở `~/.gemini/` bị tiến trình giữ khóa trên Windows, báo rõ tệp bị khóa không nuốt lỗi · `assert inst["version"] == "0.109.0"` và `assert lv["overall_pass"] is True`

- [ ] **T3.2** (e12m) Chạy `tools/run_full_verification.py`, cụm test đóng gói/parity/Rust CLI, `tdq_test.py smoke-e2e --changed --workers auto --fresh` và trọn bộ `tdq_test.py tron-bo --workers auto --fresh --reuse off` (tách `CARGO_TARGET_DIR` ngoài repo), cập nhật `docs/verification_evidence.json` — Test: `py -3 -X utf8 tools/run_full_verification.py ; py -3 -X utf8 -m pytest -q tests/test_build_portable.py tests/test_agy_plugin_validate.py tests/test_agy_release_e2e.py tests/test_agy_launchers.py tests/test_rust_dispatch_parity.py tests/test_tdq_rust_cli.py ; py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto --fresh ; py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`
  - Req: `§1`, `§2 #1-#3`, `§4`, `§6 Q1-Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn logic; nếu số ca pass ở `tron-bo` thay đổi so với `5127`, cập nhật lại đúng số thực đo lên badge `README.md` trước khi kết thúc `T3.2`
  - Chạm: `docs/verification_evidence.json`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: toàn bộ thay đổi ở `P1`–`P3.1` | Produces: biên nhận xanh sạch `docs/verification_evidence.json`, `smoke-e2e --changed` và `tron-bo` đạt `0` fail thực chất
  - Neo & Công cụ: `run_command` tách `$env:CARGO_TARGET_DIR` ra scratch ngoài repo, chạy `tools/run_full_verification.py`, cụm pytest đóng gói/parity, `smoke-e2e --changed`, `tron-bo` và `scripts/tdq_meta_gate.py --files`
  - Trước → Sau: `docs/verification_evidence.json` mang kết quả cũ trước `0.109.0` → cập nhật bằng chứng mới cho `0.109.0` qua trọn bộ `full`
  - Tiêu chí chấp nhận (EARS): KHI kết thúc toàn bộ các lệnh kiểm thử, HỆ THỐNG PHẢI đạt `0` failed ở `run_full_verification.py`, cụm test đóng gói/parity, `smoke-e2e --changed` và `tron-bo`
  - Logic cốt lõi: Chạy `run_full_verification.py` cập nhật `docs/verification_evidence.json`, sau đó chạy `smoke-e2e --changed` và `tron-bo --workers auto --fresh --reuse off`; nếu gặp 1 ca flake tranh chấp CPU ở `tron-bo` khi chạy song song, chạy tái xác minh cô lập và ghi rõ kết quả
  - Ca góc hiểm & Assert: Luôn tách `CARGO_TARGET_DIR` ra ngoài repo để `test_hook_setup_resume` không làm bẩn workspace · `assert returncode == 0` trên toàn bộ lệnh kiểm thử

**Xong P3 khi**: `T3.1` và `T3.2` đạt `[x]`, máy cục bộ mang `0.109.0`, `log-verify.json` pass và trọn bộ test mức `full` xanh sạch.

## P4 — Hợp nhất dev, xuất bản nhánh sạch, gắn tag v0.109.0 và push origin

- [ ] **T4.1** (e6m) Commit bản `0.109.0` trên `chore/bump-version-release-push-local` (qua `tdq_meta_gate.py --git-msg-file`, 0 trailer AI), merge `--no-ff` về `dev`, xóa nhánh `chore`, giữ chuẩn `LF` trên `plugins/tdq-workflow-agy/`, xuất `main` (`--sinh-main`) và `release/antigravity` (`--sinh-release-agy`), gắn annotated tag `v0.109.0` trên `main`, push cả 4 ref lên `origin`, đối chiếu `git ls-remote origin` và ghi `release-receipt.json` — Test: `py -3 -X utf8 -c "import json, subprocess; from pathlib import Path; r=json.loads(Path('docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/release-receipt.json').read_text(encoding='utf-8')); ls=subprocess.check_output(['git','ls-remote','origin','refs/heads/dev','refs/heads/main','refs/heads/release/antigravity','refs/tags/v0.109.0'], text=True, encoding='utf-8'); assert r['version']=='0.109.0' and r['tag_points_to_main'] is True and r['dev_sha'] in ls and r['main_sha'] in ls and r['release_agy_sha'] in ls and r['tag_sha'] in ls"`
  - Req: `§1`, `§2 #4`, `§3c B4`, `§5`, `§6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` cấm `--force` push, không push lên `local-upstream`/`upstream`, không thêm `Co-Authored-By:`
  - Chạm: `docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/release-receipt.json` (tạo mới)
  - Cần: `T3.2`
  - Giao tiếp: Consumes: nhánh `chore/bump-version-release-push-local` đã xanh sạch từ `T3.2` | Produces: `dev`, `main`, `release/antigravity`, tag `v0.109.0` đồng bộ trên `origin` và biên nhận `release-receipt.json`
  - Neo & Công cụ: `run_command` dùng file commit message thuần kỹ thuật qua `tdq_meta_gate.py --git-msg-file`, `git merge --no-ff`, `git branch -d`, `scripts/build_portable.py` (`sinh_nhanh_main`, `sinh_nhanh_release_agy`), `git tag -a v0.109.0`, `git push origin` và ghi `release-receipt.json`
  - Trước → Sau: `origin/dev` trễ `48`+ commit và `main`/`release/antigravity`/tag dừng ở `v0.108.0` → cả `4` ref khớp SHA `v0.109.0` trên `origin`
  - Tiêu chí chấp nhận (EARS): KHI đối chiếu `git ls-remote origin`, HỆ THỐNG PHẢI khớp SHA của `dev`, `main`, `release/antigravity` và annotated tag `v0.109.0`, với `git rev-parse v0.109.0^{commit} == git rev-parse main`
  - Logic cốt lõi: Merge về `dev` và kiểm `tdq_archify.py status` lại nếu `sync-master` cần làm mới sau merge; bảo đảm `plugins/tdq-workflow-agy/` giữ LF trước khi chạy `--sinh-release-agy`; gắn tag trên đỉnh `main`; thực hiện `git push origin dev main release/antigravity v0.109.0`
  - Ca góc hiểm & Assert: Nếu `PreToolUse` (`TDQ:GIT`) chặn `git push` do chưa có quyền lượt hiện tại từ câu chat của user, dừng mở cổng xin user nhắn `"duyệt push origin"` rồi chạy push sạch · `assert r["tag_points_to_main"] is True`

**Xong P4 khi**: Cả 4 ref (`dev`, `main`, `release/antigravity`, tag `v0.109.0`) khớp SHA giữa local và `origin`, nhánh `chore` đã xóa sạch và không còn file nguồn bẩn.

## Cụm song song

- Wave 1: `T1.1` (chốt phiên bản gốc `0.109.0`, cập nhật test tham chiếu động và build Windows x64).
- Wave 2 (2 task chạy song song được, `Chạm:` 0 giao nhau): `T1.2` (SSH build Rust Linux musl & macOS arm64) ∥ `T2.2` (cập nhật `CHANGELOG.md`, `README.md`, `README-Antigravity.md`).
- Wave 3 → Wave 7 (tuần tự theo phụ thuộc): `T2.1` (build plugin AGY 3 OS) → `T2.3` (Graphify & `sync-master`) → `T3.1` (cài local & log verify) → `T3.2` (kiểm thử `full`) → `T4.1` (commit, merge `dev`, xuất `main` + `release/antigravity`, tag `v0.109.0`, push `origin`).

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng (`0` đường dẫn bị từ 2 task trở lên cùng khai ở `Chạm:`); mọi đường dẫn đều do đúng 1 task sở hữu theo `Ownership Map`.

## Definition of Done

Trỏ về §6 của spec `docs/tdq/spec/2026-11-28-2141-bump-version-release-push-local.md` (5 hạng mục kiểm định, mức QC `full`):

- [ ] Q1 Đồng bộ chuỗi phiên bản `0.109.0` đa host, `scripts/tdq_rust_cli.py`, tham chiếu động `PLUGIN_VERSION` và `CHANGELOG.md <= 500` dòng — `py -3 -X utf8 -c "import json, tomllib; from pathlib import Path; assert json.loads(Path('.claude-plugin/plugin.json').read_text(encoding='utf-8'))['version']=='0.109.0'; assert json.loads(Path('.codex-plugin/plugin.json').read_text(encoding='utf-8'))['version']=='0.109.0'; assert json.loads(Path('docs/tdq/.tdq-phat-hanh.json').read_text(encoding='utf-8'))['phien_ban']=='0.109.0'; assert 'DEFAULT_PLUGIN_VERSION = \"0.109.0\"' in Path('scripts/tdq_rust_cli.py').read_text(encoding='utf-8'); assert tomllib.loads(Path('hooks/rust/tdq-dispatch/Cargo.toml').read_text(encoding='utf-8'))['package']['version']=='0.109.0'; assert len(Path('CHANGELOG.md').read_text(encoding='utf-8').splitlines())<=500" ; py -3 -X utf8 scripts/doc_lint.py CHANGELOG.md README.md README-Antigravity.md`
- [ ] Q2 Biên dịch & `cargo test --locked` Rust `0.109.0` trên 3 OS thật và khớp SHA-256 `bin/` ↔ `plugins/tdq-workflow-agy/bin/` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked ; py -3 -X utf8 -c "import hashlib; from pathlib import Path; [assert_eq := (hashlib.sha256(Path('bin',n).read_bytes()).hexdigest()==hashlib.sha256(Path('plugins/tdq-workflow-agy/bin',n).read_bytes()).hexdigest()) for n in ('tdq-dispatch.exe','tdq-dispatch-linux-x86_64','tdq-dispatch-darwin-arm64')]; assert all(hashlib.sha256(Path('bin',n).read_bytes()).hexdigest()==hashlib.sha256(Path('plugins/tdq-workflow-agy/bin',n).read_bytes()).hexdigest() for n in ('tdq-dispatch.exe','tdq-dispatch-linux-x86_64','tdq-dispatch-darwin-arm64'))"`
- [ ] Q3 Đóng gói `plugins/tdq-workflow-agy/` (`0` findings), cài đặt cục bộ `~/.gemini/` mang `0.109.0` giữ nguyên RTK/Caveman và kiểm tra `GEMINI.md`/`CLAUDE.md` — `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json ; py -3 -X utf8 -c "import json; from pathlib import Path; assert json.loads((Path.home()/'.gemini'/'config'/'plugins'/'tdq-workflow-agy'/'plugin.json').read_text(encoding='utf-8'))['version']=='0.109.0'"`
- [ ] Q4 Tài liệu `README*` cập nhật đúng luồng UI mới, chạy `graphify extract` và `tdq_archify.py status` đạt `current` (`0` lý do `stale`) — `py -3 -X utf8 -c "import json, subprocess; from pathlib import Path; rm=Path('README.md').read_text(encoding='utf-8'); assert 'version-0.109.0' in rm and 'v0.109.0' in rm; st=json.loads(subprocess.check_output(['py','-3','-X','utf8','scripts/tdq_archify.py','status','--project','.'], text=True, encoding='utf-8')); assert st['status']=='current' and st['reasons']==[]"`
- [ ] Q5 Kiểm thử mức `full` xanh sạch, merge `dev`, xuất `main` + `release/antigravity`, gắn tag `v0.109.0` trên `main` và `git ls-remote origin` khớp SHA cả 4 ref — `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off ; py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed --workers auto --fresh ; py -3 -X utf8 -c "import json, subprocess; from pathlib import Path; r=json.loads(Path('docs/tdq/artifacts/2026-11-28-2141-bump-version-release-push-local/release-receipt.json').read_text(encoding='utf-8')); ls=subprocess.check_output(['git','ls-remote','origin','refs/heads/dev','refs/heads/main','refs/heads/release/antigravity','refs/tags/v0.109.0'], text=True, encoding='utf-8'); assert r['tag_points_to_main'] is True and all(r[k] in ls for k in ('dev_sha','main_sha','release_agy_sha','tag_sha'))"`
