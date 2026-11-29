# PLAN — Phát hành đồng bộ 0.110.0, xuất nhánh release, push GitHub và tạo GitHub Release

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-1026-bumpver-release-push.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo thực tế tdq_bench (he-so-agent 1.5) đạt Winner: đội (nhanh hơn 10.1 phút: 12.3 phút vs 22.4 phút, tách 5 task vào 4 đợt với vùng Chạm rời nhau hoàn toàn và không có nhãn (mcp)) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Đợt 1 nâng đồng loạt 8 tệp khai báo phiên bản lên `0.110.0` và biên dịch binary Rust trên 3 hệ điều hành thật. Đợt 2 đóng gói lại plugin Antigravity, cài vào cấu hình cục bộ và đồng bộ đồ thị kiến trúc. Đợt 3–4 chạy trọn bộ kiểm thử, cập nhật nhật ký phát hành rồi đẩy 4 ref cùng trang phát hành GitHub.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Đồng bộ phiên bản gốc & biên dịch Rust 3 OS
- P2 — Đóng gói Antigravity, cài cục bộ & đồng bộ đồ thị kiến trúc
- P3 — Log & test bắt buộc
- P4 — Nghiệm thu QC, phát hành Git & GitHub Release
- Cụm song song
- Luật file nóng
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `tdq-implementer` (Wave 1–3) / `Leader` | `inherit` | `high` | Chia batch cho `T1.1`–`T1.3` độc lập; SSH, Git & `gh` chạy tuần tự trên nhánh chính |
| `qc` | `tdq-qc-tester` / `tdq-security-reviewer` | `inherit` / `pro` | `high` | Chạy `muc_qc = full`, kiểm tra bảo mật & không rò đường dẫn cá nhân |
| `report` | `Leader` | `inherit` | `high` | Chốt báo cáo `MD` + `Archify HTML` trước khi đặt `phase=idle` |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → kiểm tra điều kiện thất bại trước → thực thi → chạy kiểm chứng xanh → đổi sang `[x]` NGAY vào file này. Trạng thái checkbox: `[ ]` chưa làm · `[~]` đang làm · `[x]` xong.
3. Mỗi bước: `tdq_test.py vung-cham`; trọn bộ chạy tại `T3.2`.
4. Lệnh thử nghiệm chạm state workflow phải cô lập `TDQ_PROJECT_DIR=<thư mục tạm>`.
5. QC FAIL → thêm task sửa dạng compact vào `P4` rồi chạy lại cho tới khi pass.
6. Chỉ thực hiện `git push` / `gh release create` tại `T4.2` khi turn thực thi có grant `"push"` hợp lệ từ người dùng.
7. Tuân thủ 6 mã cấm cơ học (ANTI-1 Fake Red, ANTI-2 Blind Assertion, ANTI-3 Dirty State Git, ANTI-4 Late Tick, ANTI-5 Raw Dump, ANTI-6 Broad Area).

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Khai báo & binary đa nền tảng | 8 điểm nguồn và 3 binary dừng ở `0.109.0`, `dev` đã nhận vá UI `7f7e1f7b` | Toàn bộ 8 điểm nguồn, 3 binary thật và gói cài cục bộ đồng nhất ở `0.110.0` |
| Đồ thị & Master Map | `docs/architecture/manifest.json` đang `stale` 10 lý do | `graphify extract` + `tdq_archify sync-master` đưa Master Map về `current` |
| Phát hành & GitHub | `origin/dev`, `main`, `release/antigravity` và tag ở `v0.109.0` | Hợp nhất `--no-ff` vào `dev`, đẩy 4 ref đồng bộ và phát hành GitHub Release `v0.110.0` |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu [2026-11-29-1026-bumpver-release-push-preview.html](../spec/2026-11-29-1026-bumpver-release-push-preview.html) và manifest đã khóa `current` với spec `1.0`. Mọi task bên dưới ánh xạ trực tiếp sang 6 đầu ra ở Spec §2 và bảng `Q1`–`Q5` ở Spec §6.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Không đổi logic nghiệp vụ hook duyệt UI; giữ định dạng LF sạch trong `plugins/tdq-workflow-agy/`; tuyệt đối không ghi `Co-Authored-By:` hoặc rò đường dẫn `Users/admin` vào gói phát hành; bảo toàn `TDQ_LOG=0` / `TDQ_LOG=1`; giữ `docs/tdq/timing.jsonl` dưới `50 MB`; xóa sạch `/tmp/tdq-build-0110*` trên `ubuntu-100-95` và `mbair`.

| Hợp đồng / Ký hiệu (§3c, §3b) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Crate version `"0.110.0"` (`Cargo.toml`) | `hooks/rust/tdq-dispatch/Cargo.toml` (`T1.1`) | `T1.4`, `T2.1`, `bin/tdq-dispatch*` |
| `DEFAULT_PLUGIN_VERSION` / `PLUGIN_VERSION` | `scripts/tdq_rust_cli.py`, `tools/patches/agy_manifests.py` (`T1.2`) | `T2.1` (`build_agy_plugin.py`), `~/.gemini/` |
| Host plugin metadata (`plugin.json`, `.tdq-phat-hanh.json`) | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json` (`T1.3`) | `T2.1`, `T4.2` (`build_portable.py`) |
| `tdq-dispatch-linux-x86_64`, `tdq-dispatch-darwin-arm64` | `bin/tdq-dispatch*` (`T1.4`) | `T2.1` (`plugins/tdq-workflow-agy/bin/`) |
| Bộ skill nền TDQ (`tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-checkportable`) | `T2.1`, `T2.2`, `T3.2`, `T4.1`, `T4.2` | Điều phối xuyên suốt vòng đời request |

## P1 — Đồng bộ phiên bản gốc & biên dịch Rust 3 OS

- [x] **T1.1** (e4m) Nâng phiên bản crate Rust lên `0.110.0`, kiểm tra `clippy`/`cargo test` và build `bin/tdq-dispatch.exe` trên Windows x64 — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`
  - Req: `Spec §1, §2 #1–#2, §6 Q1–Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ logic sự kiện hook Rust trong `src/`
  - Chạm: `hooks/rust/tdq-dispatch/Cargo.toml`, `bin/tdq-dispatch.exe`
  - Cần: Không
  - Giao tiếp: Consumes: `0.109.0` trong `Cargo.toml` | Produces: `bin/tdq-dispatch.exe` mang `--version` `tdq-dispatch 0.110.0`
  - Neo & Công cụ: `Edit` trên `hooks/rust/tdq-dispatch/Cargo.toml` tại dòng `version = "0.109.0"` + `cargo build --release`
  - Trước → Sau: `tdq-dispatch.exe --version` in `0.109.0` → in `0.110.0` và `cargo clippy -- -D warnings` đạt `0` cảnh báo
  - Tiêu chí chấp nhận (EARS): KHI chạy `bin\tdq-dispatch.exe --version`, HỆ THỐNG PHẢI trả mã thoát `0` và chuỗi chứa `0.110.0`
  - Logic cốt lõi: Đổi `version = "0.110.0"` ở `Cargo.toml`, chạy `cargo check` cập nhật `Cargo.lock` cục bộ, chạy `cargo clippy -- -D warnings` và `cargo test --quiet`, rồi xuất release vào `bin/tdq-dispatch.exe`.
  - Ca góc hiểm & Assert: Khóa target khi workspace có daemon chạy → dùng thư mục target tạm rồi ghi đè `bin/tdq-dispatch.exe` · `assert ("0.110.0" in out) and (rc == 0)`

- [x] **T1.2** (e4m) Đồng bộ `0.110.0` cho 4 tệp Python CLI & công cụ đóng gói Antigravity (`Uniform Mechanical Sweep`) — Test: `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py tests/test_tdq_rust_cli.py -q -k "not version_synced and not binary_symmetry"`
  - Req: `Spec §1, §2 #1, §6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` logic đóng gói, vá manifest và chế độ kiểm định
  - Chạm: `scripts/tdq_rust_cli.py`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`
  - Cần: Không
  - Giao tiếp: Consumes: chuỗi `0.109.0` ở `DEFAULT_PLUGIN_VERSION` / `PLUGIN_VERSION` | Produces: hằng số `0.110.0` đồng nhất trong `4` tệp Python
  - Neo & Công cụ: `Edit` trên `scripts/tdq_rust_cli.py:34`, `tools/patches/agy_manifests.py:7`, `tools/patches/__init__.py:1`, `tools/build_agy_plugin.py:2,620`
  - Trước → Sau: `4` tệp Python vẫn khai báo `0.109.0` → đồng bộ `0.110.0`
  - Tiêu chí chấp nhận (EARS): KHI tìm chuỗi `0.109.0` trong `4` tệp trên, HỆ THỐNG PHẢI trả `0` kết quả khớp và `0.110.0` xuất hiện đủ tại `4/4` tệp
  - Logic cốt lõi: Sửa đúng 5 dòng phiên bản từ `0.109.0` sang `0.110.0` ở 4 tệp theo mẫu đồng nhất.
  - Ca góc hiểm & Assert: Sót chuỗi ở `argparse` dòng `620` của `build_agy_plugin.py` → kiểm tra cả `2` dòng đầu và cuối · `assert old_hits == 0 and new_files == 4`

- [x] **T1.3** (e3m) Đồng bộ `0.110.0` cho 3 tệp metadata phát hành của Claude, Codex và bộ theo dõi phát hành TDQ (`Uniform Mechanical Sweep`) — Test: `rg -n "0\.110\.0" .claude-plugin/plugin.json .codex-plugin/plugin.json docs/tdq/.tdq-phat-hanh.json`
  - Req: `Spec §1, §2 #1, §6 Q1` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi trường metadata, tên tác giả và đường dẫn của manifest
  - Chạm: `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`
  - Cần: Không
  - Giao tiếp: Consumes: khóa `"version"` / `"phien_ban"` = `"0.109.0"` | Produces: JSON hợp lệ với giá trị `"0.110.0"`
  - Neo & Công cụ: `Edit` trên `.claude-plugin/plugin.json:4`, `.codex-plugin/plugin.json:3`, `docs/tdq/.tdq-phat-hanh.json:2`
  - Trước → Sau: `3` JSON manifest giữ `"0.109.0"` → cập nhật đúng khóa sang `"0.110.0"`
  - Tiêu chí chấp nhận (EARS): KHI phân tích JSON `3` tệp trên, HỆ THỐNG PHẢI đọc được `"0.110.0"` ở cả `3/3` tệp không lỗi cú pháp
  - Logic cốt lõi: Thay `"0.109.0"` thành `"0.110.0"` ở đúng 3 khóa gốc.
  - Ca góc hiểm & Assert: Hỏng JSON hoặc còn sót `0.109.0` → kiểm chứng bằng grep cả `0.109.0` (`0`) và `0.110.0` (`3`) · `assert matches == 3`

- [x] **T1.4** (e8m) Biên dịch + `cargo test` cho `tdq-dispatch` `0.110.0` qua SSH `ubuntu-100-95` (Linux musl) và `mbair` (macOS arm64) — Test: `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py -q`
  - Req: `Spec §1, §2 #2, §3c Bước 2, §6 Q2` · Ngoài phạm vi: Không build `darwin-x64` từ Windows; không sửa `.gitignore` hay CI workflow
  - Chạm: `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: mã nguồn `hooks/rust/tdq-dispatch/` từ `T1.1` | Produces: binary ELF musl và Mach-O arm64 hợp lệ kèm `cargo test` xanh 2 máy
  - Neo & Công cụ: SSH `ubuntu-100-95` (`musl-gcc`, `rustc 1.100.0`) và `mbair` (`rustc 1.100.0`) với tarball sạch + `try/finally` xóa `/tmp/tdq-build-0110*`
  - Trước → Sau: `bin/tdq-dispatch-linux-x86_64` và `darwin-arm64` ở `0.109.0` → binary `0.110.0` đã chạy `cargo test` trên 2 OS thật
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất kéo binary về `bin/`, HỆ THỐNG PHẢI xác nhận `cargo test` đạt `100%` trên cả 2 máy, `--version` trên `mbair` in `0.110.0` và thư mục tạm `/tmp/tdq-build-0110*` đã xóa `0` còn sót
  - Logic cốt lõi: Đóng gói tarball sạch (`Cargo.toml`, `Cargo.lock`, `src/`), chạy `export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"` + `cargo test` + `cargo build --release` trên từng host, scp về `bin/`, dọn `/tmp/tdq-build-0110*`.
  - Ca góc hiểm & Assert: SSH non-interactive thiếu PATH hoặc rớt mạng → luôn chạy cleanup trong cùng lệnh shell · `assert magic_elf == b"\x7fELF" and magic_macho == b"\xcf\xfa\xed\xfe"`

**Xong P1 khi**: Cả `8/8` tệp khai báo phiên bản ở mức `0.110.0` và đủ `3/3` binary thật (`Windows x64`, `Linux musl`, `macOS arm64`) đều đã qua `cargo test` và đặt tại `bin/`.

## P2 — Đóng gói Antigravity, cài cục bộ & đồng bộ đồ thị kiến trúc

- [x] **T2.1** (e5m) Biên dịch `plugins/tdq-workflow-agy/`, xác thực `--strict`, cài đặt cục bộ `~/.gemini/` và chạy `run_full_verification.py` — Test: `py -3 -X utf8 -m pytest tests/test_agy_plugin_validate.py tests/test_cli_fixes_new01_28.py tests/test_e2e_workflow.py tests/test_hooks_dual_protocol.py tests/test_ntfs_concurrency.py -q`
  - Req: `Spec §1, §2 #3, §3c Bước 3, §6 Q3` · Ngoài phạm vi: Không ghi đè `~/.claude/plugins/`, `GEMINI.md`, `CLAUDE.md`
  - Chạm: `plugins/tdq-workflow-agy/plugin.json`, `plugins/tdq-workflow-agy/manifest.json`, `plugins/tdq-workflow-agy/README.md`, `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`
  - Giao tiếp: Consumes: `3` binary `0.110.0` tại `bin/` + script đã nâng `T1.2` | Produces: gói `plugins/tdq-workflow-agy/` `0.110.0` và bản cài `~/.gemini/` đồng nhất SHA-256
  - Neo & Công cụ: `tools/build_agy_plugin.py --allow-host-only-skew`, `agy.EXE plugin validate --strict`, `tools/install_agy_plugin.py --sync-local-mcp --backup`
  - Trước → Sau: Gói `plugins/tdq-workflow-agy/` và `~/.gemini/` còn ở `0.109.0` → gói `0.110.0` đạt `0` findings và khớp SHA-256 `3/3` binary
  - Tiêu chí chấp nhận (EARS): KHI chạy `agy plugin validate --strict` và đối chiếu SHA-256, HỆ THỐNG PHẢI trả `0` findings, `3/3` hash khớp giữa `bin/`, `plugins/` và `~/.gemini/`, và `0` chuỗi `Users/admin` rò rỉ trong gói
  - Logic cốt lõi: Build gói Antigravity với `--allow-host-only-skew` cho riêng `darwin-x64`, kiểm định nghiêm ngặt, cài vào `~/.gemini/config/plugins/tdq-workflow-agy`, chạy `run_full_verification.py`.
  - Ca góc hiểm & Assert: Lệch hash `manifest.json` hoặc thiếu file đồng bộ → so trực tiếp `Get-FileHash` `3` chiều · `assert sha_bin == sha_pkg == sha_local`

- [x] **T2.2** (e4m) Làm mới đồ thị mã nguồn Graphify, đồng bộ Master Map `docs/architecture/` về `current` và kiểm biên lớp AST — Test: `py -3 -X utf8 scripts/tdq_archify.py status`
  - Req: `Spec §1, §2 #4, §5, §6 Q4` · Ngoài phạm vi: Không sửa code chỉ để chiều sơ đồ; giữ nguyên quy tắc `docs/kien-truc.md`
  - Chạm: `graphify-out/graph.json`, `docs/architecture/manifest.json`, `docs/architecture/index.html`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: mã nguồn sau hợp nhất `7f7e1f7b` + `T2.1` | Produces: `docs/architecture/manifest.json` đạt `status=current` (`0` reasons)
  - Neo & Công cụ: `graphify extract . --code-only` + `scripts/tdq_archify.py sync-master` + kiểm tra AST biên lớp `scripts/` vs `hooks/` vs `tests/`
  - Trước → Sau: `tdq_archify status` đang báo `stale` (`10` reasons) → chuyển hẳn về `current` (`0` reasons)
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_archify.py status`, HỆ THỐNG PHẢI báo `status: current` với `reasons: []` và `0` vi phạm biên lớp nhập mô-đun
  - Logic cốt lõi: Quét lại đồ thị `graphify-out/`, chạy `tdq_archify.py sync-master`, chạy bộ kiểm tra biên lớp AST trên `scripts/` và `hooks/scripts/`.
  - Ca góc hiểm & Assert: Phát sinh file mới chưa đồng bộ trên `manifest.json` → kiểm trực tiếp trường `reasons` rỗng · `assert status == "current" and len(reasons) == 0`

**Xong P2 khi**: Gói `plugins/tdq-workflow-agy/` & `~/.gemini/` đạt `0` findings và khớp SHA-256 `3/3`; `tdq_archify.py status` trả `current`.

## P3 — Log & test bắt buộc

- [x] **T3.1** (e2m) Kiểm chứng cơ chế tắt/bật log `TDQ_LOG=0` / `TDQ_LOG=1` và độ trễ khởi chạy trên `tdq-dispatch.exe` `0.110.0` tại bản cài cục bộ — Test: `bin\tdq-dispatch.exe --version`
  - Req: `Spec §2 #3, §4` · Ngoài phạm vi: `GIỮ NGUYÊN` hành vi runtime của `tdq-dispatch.exe`
  - Chạm: Không (kiểm chứng đọc trực tiếp hành vi binary `tdq-dispatch.exe` tại `plugins/` và `~/.gemini/`)
  - Cần: `T2.1`
  - Giao tiếp: Consumes: binary `tdq-dispatch.exe` `0.110.0` vừa cài | Produces: số đo `stderr` cho `TDQ_LOG=0`, `TDQ_LOG=1` và trung vị thời gian phản hồi
  - Neo & Công cụ: Chạy kiểm chứng trực tiếp bằng stdin JSON mô phỏng sự kiện `PostToolUse` với `TDQ_LOG=0` rồi `TDQ_LOG=1` trên `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`
  - Trước → Sau: Chưa có số đo `TDQ_LOG` và latency cho bản biên dịch `0.110.0` → ghi đủ số đo chứng thực bản `0.110.0`
  - Tiêu chí chấp nhận (EARS): KHI đặt `TDQ_LOG=0`, HỆ THỐNG PHẢI xuất `0` byte trên `stderr`; KHI đặt `TDQ_LOG=1`, `stderr` PHẢI chứa dòng log ISO UTC và độ trễ trung vị `<= 50 ms`
  - Logic cốt lõi: Đo 5 mẫu phản hồi sự kiện `PostToolUse` và 2 lần chạy bật/tắt `TDQ_LOG`.
  - Ca góc hiểm & Assert: Biến môi trường thừa trong shell ảnh hưởng phép đo → thiết lập cục bộ theo từng subprocess · `assert len(stderr_off) == 0 and ("T" in stderr_on and "Z" in stderr_on)`

- [x] **T3.2** (e8m) Chạy trọn bộ kiểm thử `muc_qc = full`: `smoke-e2e`, `tron-bo` (kèm solo rerun nếu tranh chấp CPU) và kiểm AST giới hạn `<= 50` dòng — Test: `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`
  - Req: `Spec §2 #4, #6, §6 Q4, QC-F1–QC-F4` · Ngoài phạm vi: Không nới lỏng assertion hoặc bỏ qua module thất bại thật
  - Chạm: Không (chỉ chạy bộ kiểm thử toàn repo sau build `0.110.0`)
  - Cần: `T2.1`, `T3.3`
  - Giao tiếp: Consumes: bộ mã và gói `0.110.0` đã đóng gói | Produces: con số pass/fail/skipped và mã SHA xác thực biên bản cho `T3.3` & `T4.1`
  - Neo & Công cụ: `scripts/tdq_test.py smoke-e2e --changed --workers auto`, `scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`, và `pytest -vv` cho module nhạy tải CPU nếu cần
  - Trước → Sau: Số liệu test cũ đang gắn mốc `0.109.0` (`5128 passed`) → có số đo thực tế mới nhất của bản `0.110.0`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `smoke-e2e` và `tron-bo`, HỆ THỐNG PHẢI đạt `0` lỗi thật (`exit 0`, hoặc ca contention song song pass `100%` khi chạy solo)
  - Logic cốt lõi: Chạy `smoke-e2e`, tiếp tục chạy `tron-bo` toàn bộ 251+ module, chạy lại solo `-vv` nếu có ca `simulate_verify` tranh chấp CPU, kiểm AST hàm `<= 50` dòng.
  - Ca góc hiểm & Assert: Tranh chấp CPU từ `-n auto` tạo false positive → tách solo kiểm chứng ngay và ghi trung thực cả hai lượt · `assert e2e_rc == 0 and real_failures == 0`

- [x] **T3.3** (e4m) Cập nhật `CHANGELOG.md` (`<= 500` dòng), `README.md` (`0.110.0` + số test xanh thực đo ở `T3.2`) và `README-Antigravity.md` — Test: `py -3 -X utf8 scripts/doc_lint.py CHANGELOG.md README.md README-Antigravity.md`
  - Req: `Spec §1, §2 #4, §6 Q1, Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` các mục changelog cũ trừ nén khoảng trống nếu cần giữ trần `<= 500` dòng
  - Chạm: `CHANGELOG.md`, `README.md`, `README-Antigravity.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: kết quả đếm pass từ `T3.2` | Produces: `CHANGELOG.md` có mục `0.110.0`, badge `README.md` chuẩn xác, `README-Antigravity.md` bản `v0.110.0`
  - Neo & Công cụ: `Edit` trên `CHANGELOG.md:1-6`, `README.md:3-4,154`, `README-Antigravity.md:3`
  - Trước → Sau: Ba tài liệu gốc hiển thị `0.109.0` và `5128 passed` → đồng bộ `0.110.0` và tổng test pass thực đo của đợt này
  - Tiêu chí chấp nhận (EARS): KHI kiểm đếm số dòng `CHANGELOG.md` và badge `README.md`, HỆ THỐNG PHẢI xác nhận `CHANGELOG.md <= 500` dòng, `0` badge lỗi thời và `pytest tests/test_agy_plugin_validate.py tests/test_tdq_rust_cli.py` xanh sau chỉnh sửa
  - Logic cốt lõi: Chèn khối `## 0.110.0 — 2026-11-29` lên đầu `CHANGELOG.md`, thay phiên bản và badge tại `README.md` & `README-Antigravity.md`, chạy `doc_lint.py` + test CLI/AGY xác minh lại.
  - Ca góc hiểm & Assert: Tổng dòng `CHANGELOG.md` vượt `500` hoặc ghi sai tổng số pass → đếm `Get-Content CHANGELOG.md | Measure-Object -Line` · `assert lines <= 500`

**Xong P3 khi**: `TDQ_LOG=0/1` xác nhận đạt chuẩn trên `tdq-dispatch.exe` `0.110.0`, bộ test `full` không còn lỗi thật nào, và bộ tài liệu phát hành khớp số đo thực tế.

## P4 — Nghiệm thu QC, phát hành Git & GitHub Release

- [x] **T4.1** (e5m) Kiểm định độc lập `tdq-security-reviewer`, chốt biên bản QC, xuất báo cáo `MD` + `Archify HTML` và chạy `tdq_meta_gate` — Test: `py -3 -X utf8 scripts/tdq_meta_gate.py --files docs/tdq/spec/2026-11-29-1026-bumpver-release-push.md docs/tdq/plan/2026-11-29-1026-bumpver-release-push.md docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md docs/tdq/reports/2026-11-29-1026-bumpver-release-push.md`
  - Req: `Spec §2 #6, §6 Q1–Q5, QC-F1–QC-F4` · Ngoài phạm vi: Không đóng `phase=idle` trước khi hoàn tất báo cáo & HTML
  - Chạm: `docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md`, `docs/tdq/reports/2026-11-29-1026-bumpver-release-push.md`, `docs/tdq/reports/2026-11-29-1026-bumpver-release-push.html`
  - Cần: `T2.2`, `T3.1`, `T3.2`, `T3.3`
  - Giao tiếp: Consumes: toàn bộ bằng chứng `T1.1`–`T3.3` | Produces: QC pass + báo cáo `4` phần (`Trước` / `Sau` / `Đã test gì` / `Kết quả test`) + HTML bound `current`
  - Neo & Công cụ: `Write` tạo mới `docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md`, `docs/tdq/reports/2026-11-29-1026-bumpver-release-push.md`, `docs/tdq/reports/2026-11-29-1026-bumpver-release-push.html` + `tdq-security-reviewer` + `tdq_archify.py render --evidence-kind working-tree` + `doc_lint.py` + `tdq_meta_gate.py`
  - Trước → Sau: Chưa có hồ sơ nghiệm thu cho `2026-11-29-1026-bumpver-release-push` → đủ QC, báo cáo MD + HTML và `tdq_meta_gate` PASS
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_archify.py status`, `doc_lint.py` và `tdq_meta_gate.py`, HỆ THỐNG PHẢI trả `0` lỗi và manifest `current` cho cả Master Map lẫn Report HTML
  - Logic cốt lõi: Thu thập chứng cứ không suy diễn, ticks đủ `Q1`–`Q5` sau khi chạy `tdq-security-reviewer`, kết xuất và khóa manifest báo cáo HTML.
  - Ca góc hiểm & Assert: Báo cáo thiếu 1 trong 4 mục bắt buộc hoặc còn heading lệch → chạy `doc_lint.py` kiểm trực tiếp trước khi xong · `assert meta_rc == 0 and report_status == "current"`

- [x] **T4.2** (e6m) Đóng state `idle`, commit & merge `--no-ff` vào `dev`, xuất `main` + `release/antigravity`, gắn tag `v0.110.0`, push 4 ref và tạo GitHub Release — Test: `gh release view v0.110.0 --json tagName,targetCommitish,url`
  - Req: `Spec §1, §2 #5, §3c Bước 4, §6 Q5` · Ngoài phạm vi: Không dùng `--force` push; không tạo commit có `Co-Authored-By:`; không bỏ sót xóa nhánh `chore/bumpver-release-push`
  - Chạm: Không (thao tác đóng request, Git plumbing `build_portable.py`, tag, `git push` 4 ref và `gh release create`)
  - Cần: `T4.1`
  - Giao tiếp: Consumes: mã nguồn & báo cáo đã nghiệm thu ở `T4.1` kèm grant `"push"` hợp lệ | Produces: `origin` khớp `4/4` ref + GitHub Release `v0.110.0`
  - Neo & Công cụ: `tdq_state.py set phase=idle`, `tdq_finish.py`, `git merge --no-ff chore/bumpver-release-push`, `scripts/build_portable.py --sinh-main` & `--sinh-release-agy`, `git tag -a v0.110.0 main`, `git push origin dev main release/antigravity v0.110.0`, `gh release create v0.110.0 --target main`
  - Trước → Sau: `origin` dừng ở `v0.109.0` · chưa có tag & release `v0.110.0` → cả `4` ref (`dev`, `main`, `release/antigravity`, `refs/tags/v0.110.0`) khớp SHA trên `origin` và trang Release công khai hợp lệ
  - Tiêu chí chấp nhận (EARS): KHI kiểm `git ls-remote origin` và `gh release view v0.110.0`, HỆ THỐNG PHẢI xác nhận `4/4` ref trùng hash local, working tree sạch, và `0` commit/tag chứa `Co-Authored-By:`
  - Logic cốt lõi: Chốt `phase=idle`, commit trên nhánh `chore`, hợp nhất `--no-ff` về `dev`, xóa nhánh `chore`, sinh 2 nhánh phát hành, tạo tag `v0.110.0`, đảm bảo có quyền `"push"` của phiên rồi đẩy đồng bộ và tạo Release `gh`.
  - Ca góc hiểm & Assert: `docs/tdq/timing.jsonl` vượt `50 MB` hoặc sót grant `"push"` → xác nhận dung lượng `< 50 MB` và xin grant UI/chat rõ ràng trước lệnh đẩy · `assert remote_match_count == 4 and gh_rc == 0`

**Xong P4 khi**: `tdq_meta_gate` PASS, nhánh `dev` / `main` / `release/antigravity` / tag `v0.110.0` đồng bộ trên `origin` và `gh release view v0.110.0` trả về hợp lệ.

## Cụm song song

- **Đợt 1 (chạy đồng thời 3 nhóm tệp không chồng lấn `Chạm:`):** `T1.1` (`Cargo.toml` + Windows binary), `T1.2` (4 tệp Python CLI/build), `T1.3` (3 tệp manifest JSON).
- **Đợt 2:** `T1.4` (build & test SSH Linux musl + macOS arm64 sau khi `T1.1` cập nhật `Cargo.toml`).
- **Đợt 3–6 (tuần tự theo dây chuyền đóng gói → test → docs):** `T2.1` → nhóm `T2.2` & `T3.1` & `T3.2` → `T3.3` → `T4.1` → `T4.2` (riêng `T2.2`, `T3.1`, `T3.2` đều có `Chạm:` tách rời sau `T2.1`, sau đó `T3.3` dùng số test của `T3.2`).

## Luật file nóng

Không có đường dẫn nào bị từ `2` task trở lên khai trùng ở `Chạm:` nhờ việc tách: `T1.1` giữ `Cargo.toml` + `bin/tdq-dispatch.exe`, `T1.2` giữ `4` tệp Python CLI/tool, `T1.3` giữ `3` manifest gốc, `T1.4` giữ `2` binary SSH, `T2.1` sở hữu duy nhất `plugins/tdq-workflow-agy/`, `T2.2` giữ `graphify-out/` + `docs/architecture/`, `T3.3` giữ `CHANGELOG.md` + `README*`, và `T4.1` giữ `qc/` + `reports/`.

## Definition of Done

- [x] Q1 Khai báo phiên bản đồng nhất `0.110.0` tại đủ `8/8` tệp nguồn gốc (`Cargo.toml`, 2 plugin manifest JSON, `.tdq-phat-hanh.json`, `tdq_rust_cli.py`, `build_agy_plugin.py`, `agy_manifests.py`, `__init__.py`), không sót chuỗi `0.109.0` đang hoạt động và `CHANGELOG.md <= 500` dòng — `rg -n "0\.110\.0" hooks/rust/tdq-dispatch/Cargo.toml .claude-plugin/plugin.json .codex-plugin/plugin.json docs/tdq/.tdq-phat-hanh.json scripts/tdq_rust_cli.py tools/patches/agy_manifests.py tools/patches/__init__.py tools/build_agy_plugin.py`
- [x] Q2 Cả `3` binary Rust `tdq-dispatch` (`Windows x64`, `Linux musl` qua `ubuntu-100-95`, `macOS arm64` qua `mbair`) biên dịch ở `0.110.0`, vượt `cargo test` `100%` trên 3 OS thật và đã dọn sạch `/tmp/tdq-build-0110*` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`
- [x] Q3 Gói `plugins/tdq-workflow-agy/` `0.110.0` đạt `0` findings ở validator `agy`, khớp SHA-256 `3/3` với `bin/` và bản cài cục bộ `~/.gemini/`, tắt/bật chuẩn `TDQ_LOG=0/1`, và không rò đường dẫn `Users/admin` — `py -3 -X utf8 tools/run_full_verification.py`
- [x] Q4 Kiểm thử mức `full` (`smoke-e2e`, `tron-bo`, và solo rerun nếu có tranh chấp CPU) đạt `0` lỗi thật, `tdq_archify.py status` đạt `current` (`0` reasons), AST `<= 50` dòng & biên lớp sạch, và `tdq-security-reviewer` xác nhận CLEAN — `py -3 -X utf8 scripts/tdq_archify.py status`
- [x] Q5 Nhánh `chore/bumpver-release-push` hợp nhất `--no-ff` vào `dev` và đã xóa, `git ls-remote origin` khớp `4/4` tham chiếu (`dev`, `main`, `release/antigravity`, `refs/tags/v0.110.0`), `gh release view v0.110.0` thành công và `0` commit/tag chứa `Co-Authored-By:` — `gh release view v0.110.0 --json tagName,url`
