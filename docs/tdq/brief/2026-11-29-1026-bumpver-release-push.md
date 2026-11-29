# Brief Request: Bump phiên bản, hợp nhất phát hành và push

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

- Yêu cầu của người dùng: `bumpver commit merge và release và push` (nối tiếp ngay sau khi đóng request `2026-11-29-0105-sua-hook-duyet-ui`).
- Đã hoàn tất trước đó (Stage 1 đóng request `2026-11-29-0105-sua-hook-duyet-ui`): chuyển `phase=idle`, commit `4b4c7333` trên `bugfix/sua-hook-duyet-ui`, merge `--no-ff` vào `dev` (`7f7e1f7b`), xóa nhánh `bugfix/sua-hook-duyet-ui`. Nhánh `dev` hiện đi trước `origin/dev` 8 commit.
- Mục tiêu request mới: nâng phiên bản tiếp theo từ `0.109.0`, cập nhật manifest đa host (`plugin.json`, `Cargo.toml`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/*`, `CHANGELOG.md`, `README*`), đóng gói `plugins/tdq-workflow-agy/` + đồng bộ cài đặt cục bộ, xuất nhánh phát hành (`main`, `release/antigravity`), gắn tag và `git push` lên `origin`.
- Điểm cần làm rõ ở vòng tiếp theo: phiên bản đích (`0.109.1` patch bugfix hay `0.110.0` minor), chiến lược build binary đa nền tảng (`ubuntu-100-95`/`mbair` SSH hay Windows `--allow-host-only-skew` + CI `build-rust-hooks.yml`), và phạm vi release trên GitHub (đẩy 4 ref + tag hay tạo thêm GitHub Release).

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: `42` skill trên đĩa (`23` khớp `--loc "bump version release rust build"`, ẩn `19`), cộng bộ skill built-in trong context.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-checkportable` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | `NỀN` | Quy trình TDQ điều phối đặc tả, plan, kiểm thử và nghiệm thu |
| Đã xét `19` skill bị ẩn + skill ngoài nhóm phát hành | `user` / `plugin` / `built-in` | `KHÔNG` | `khác lĩnh vực` |

### Bảng đối chiếu vùng chạm (Khảo sát 3 chiều: LSP + Graphify + Grep)

| Vùng file chạm | Phát hiện qua lớp nào | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/Cargo.toml`, `hooks/rust/tdq-dispatch/src/main.rs` | `LSP` (`start_lsp`, `find_symbol`, `find_references` `has_version_flag`) + `Grep` (`0.109.0`) | Nhúng phiên bản vào `tdq-dispatch` binary (`--version`), kiểm tra khi launcher/CLI shim đối chiếu `DEFAULT_PLUGIN_VERSION` |
| `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py`, `plugins/tdq-workflow-agy/*` | `Graphify` (`query`, `build()`, `_stage_rust_binaries()`, `PLUGIN_VERSION`) + `Grep` (`0.109.0`) | `PLUGIN_VERSION` đồng bộ `plugin.json`, `manifest.json`, `README.md` của gói Antigravity và thư mục cài cục bộ `~/.gemini/config/plugins/tdq-workflow-agy` |
| `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json` | `Grep` (`0.109.0`) + đối chiếu commit phát hành `0.109.0` | Khai báo phiên bản đồng nhất cho Claude Code, Codex và mốc phát hành TDQ |
| `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `docs/architecture/`, `graphify-out/` | `Grep` (`5128`, `v0.109.0`) + `Graphify` (`god-nodes`) | Cập nhật lịch sử thay đổi cho bản sửa lỗi hook duyệt UI, huy hiệu phiên bản/test mới nhất và làm mới Master Map `docs/architecture/` |
| `scripts/build_portable.py`, `.github/workflows/build-rust-hooks.yml` | `Graphify` (`sinh_nhanh_main`, `sinh_nhanh_release_agy`, `_publish_filtered_branch`) | Xuất bản nhánh sạch `main` và `release/antigravity` không chạm working tree, gắn tag và push `origin` (`gh` CLI đã đăng nhập tài khoản `TDQUOC`) |

### Kiến trúc hiện trạng & bối cảnh Git

- Tuân thủ mô hình kiến trúc `docs/kien-truc.md`: giữ ranh giới `scripts/` ↔ `hooks/` ↔ `tests/`.
- Trên nhánh `dev`, commit hợp nhất `7f7e1f7b` (`bugfix/sua-hook-duyet-ui`) đã bổ sung đầy đủ bản vá Phương án A (duyệt UI `PostToolUse` + chat `PreInvocation` + `[TDQ:GIT]` + `EV-008`), chưa xuất sang `main`, `release/antigravity`, tag mới và chưa push `origin` (`dev` đang đi trước `origin/dev` `8` commit).
- `gh.exe` (`TDQUOC` với scope `repo`, `workflow`, `read:org`, `gist`) và `ssh.exe` đều sẵn sàng trên máy Windows.

## Hỏi đáp

1. **Pipeline:** Đã chốt `Chế độ chuyên sâu (deep)` (`lane = full`, `loai_request = chore`).
2. **Phiên bản đích:** Đã chốt **`0.110.0`** (`minor` — nâng thẳng lên mốc phiên bản phụ mới trên nền `0.109.0`).
3. **Chiến lược build binary đa nền tảng:** Đã chốt phương án A (`Windows` cục bộ + `Linux` `ubuntu-100-95` qua SSH `export PATH="$HOME/.cargo/bin:$PATH"` + `macOS arm64` `mbair` sau khi người dùng bật lại máy thành công và xác nhận `rustc 1.100.0`/`cargo 1.100.0`; `darwin-x64` giao GitHub Actions CI qua `--allow-host-only-skew`).
4. **Phạm vi phát hành & push:** Đã chốt xuất `main` + `release/antigravity`, gắn tag `v0.110.0`, push `4` ref lên `origin`, và tạo GitHub Release `v0.110.0` qua `gh release create`.
5. **Mức QC:** Đã chốt `full` (`muc_qc = full`).

### Kết luận phương án

- Thực thi đồng bộ bản phát hành `0.110.0` trên toàn bộ manifest đa host (`.claude-plugin`, `.codex-plugin`, `.tdq-phat-hanh.json`, `Cargo.toml`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/*`), cập nhật `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, làm mới `graphify-out/` và `docs/architecture/` về `current`.
- Biên dịch và chạy `cargo test` bản `0.110.0` trên cả 3 hệ điều hành thật (`Windows` cục bộ, `Linux musl` qua `ubuntu-100-95`, `macOS arm64` qua `mbair`), xóa sạch thư mục tạm `/tmp/tdq-build-0110*`, đóng gói `plugins/tdq-workflow-agy/` (`0` findings `agy plugin validate`) và đồng bộ cài đặt cục bộ `~/.gemini/config/plugins/tdq-workflow-agy`.
- Hoàn tất commit & merge `--no-ff` về `dev`, xuất `main` (`build_portable.py --sinh-main`) và `release/antigravity` (`build_portable.py --sinh-release-agy`), gắn annotated tag `v0.110.0`, push cả 4 ref lên `origin` và tạo GitHub Release `v0.110.0` bằng `gh`.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Công việc thuần nội bộ repo, git, Cargo và CLI phát hành đã kiểm chứng trực tiếp |
| Interview | CÓ | Đã hoàn tất 2 vòng chốt `deep`, `0.110.0`, SSH `ubuntu-100-95`/`mbair`, GitHub Release `gh` và `muc_qc = full` |
| Đặc tả (Spec + Archify BA) | CÓ | Yêu cầu `lane = full` đụng nhiều file phiên bản, binary 3 OS và release công khai |
| Kế hoạch (Plan Red-Green) | CÓ | Chia batch rõ ràng giữa manifest/docs, build Rust 3 OS, đóng gói/verify và phát hành GitHub |
| Thực thi & kiểm chứng (Implement + QC full) | CÓ | Chạy `cargo test` trên 3 OS, `smoke-e2e`, `tron-bo`, `doc_lint`, `meta_gate` |
| QC độc lập (agent) | CÓ | Rà lại bảng DoD & log/cấu hình phát hành bằng `tdq-qc-tester` / `tdq-security-reviewer` |
| Báo cáo & Push phát hành | CÓ | Tổng hợp báo cáo MD + Archify HTML, merge `dev`, xuất `main`/`release/antigravity`, tag, push và tạo GitHub Release |
