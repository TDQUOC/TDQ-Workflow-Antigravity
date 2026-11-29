# SPEC — Phát hành đồng bộ 0.110.0, xuất nhánh release, push GitHub và tạo GitHub Release

Ngày: 2026-11-29 · Bản: 1.0 · Brief: ../brief/2026-11-29-1026-bumpver-release-push.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Nhánh phát triển đã nhận bản vá lỗi hook duyệt giao diện. Tuy nhiên mã phiên bản, bộ nhị phân đa nền tảng, tài liệu và bản phát hành công khai vẫn ở mốc cũ. Bản nâng cấp này đưa toàn bộ khai báo và bộ nhị phân Rust trên ba hệ điều hành thật lên bản mới nhất. Gói cài đặt cục bộ cùng bản đồ kiến trúc cũng được đồng bộ theo. Sau kiểm định đầy đủ, nhánh chính, nhánh phát hành Antigravity, nhãn phiên bản và trang phát hành GitHub sẽ được đẩy đồng bộ.

Xem sơ đồ Trước/Sau tương tác: [truoc-sau-preview.html](2026-11-29-1026-bumpver-release-push-preview.html)

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Đồng bộ phiên bản `0.110.0` toàn diện cho mã nguồn TDQ-Workflow, biên dịch và kiểm chứng `tdq-dispatch` trên 3 hệ điều hành thật (Windows x64, Linux x86_64 musl, macOS arm64), đóng gói lại `plugins/tdq-workflow-agy/` cùng bản cài cục bộ, cập nhật `CHANGELOG.md` / `README*` / `graphify-out/` / Master Map `docs/architecture/`, xuất nhánh `main` và `release/antigravity`, gắn tag `v0.110.0`, push 4 ref lên `origin` và tạo GitHub Release `v0.110.0` bằng `gh`.
- **Trong phạm vi:**
  - Nâng chuỗi phiên bản từ `0.109.0` sang `0.110.0` trong `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `hooks/rust/tdq-dispatch/Cargo.toml`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py`.
  - Biên dịch và chạy `cargo test` cho `tdq-dispatch` `0.110.0` trên Windows cục bộ (`bin/tdq-dispatch.exe`), Linux (`ubuntu-100-95` -> `bin/tdq-dispatch-linux-x86_64`) và macOS arm64 (`mbair` -> `bin/tdq-dispatch-darwin-arm64`), xóa sạch `/tmp/tdq-build-0110*` trên 2 máy từ xa; target `darwin-x64` bàn giao qua `--allow-host-only-skew` cho GitHub Actions CI.
  - Biên dịch lại `plugins/tdq-workflow-agy/` (`0` findings `agy plugin validate --strict`) và cài đặt cục bộ `~/.gemini/config/plugins/tdq-workflow-agy` bảo toàn RTK/Caveman.
  - Bổ sung mục `0.110.0` vào `CHANGELOG.md` (giữ `<= 500` dòng), cập nhật `README.md` (badge `0.110.0` + số test xanh mới nhất) và `README-Antigravity.md`, chạy `graphify extract . --code-only` và `tdq_archify.py sync-master` đưa Master Map `docs/architecture/` về `current`.
  - Commit & merge `--no-ff` nhánh `chore/bumpver-release-push` vào `dev`, xóa nhánh `chore`, chạy `scripts/build_portable.py --sinh-main` và `--sinh-release-agy`, gắn annotated tag `v0.110.0` tại `main`, `git push origin dev main release/antigravity v0.110.0`, kiểm tra `git ls-remote origin`, và chạy `gh release create v0.110.0`.
- **NGOÀI phạm vi:**
  - Không thay đổi logic nghiệp vụ hook duyệt UI vừa hợp nhất vào `dev`.
  - Không tự biên dịch chéo `tdq-dispatch-darwin-x64` từ Windows hoặc sửa `.gitignore` để chỉnh CI `build-rust-hooks.yml`.
  - Không ghi đè hoặc xóa cấu hình ngoài plugin (`~/.claude/plugins/`, `GEMINI.md`, `CLAUDE.md`).

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Công việc thuần nội bộ repo, git, Cargo và CLI phát hành đã kiểm chứng trực tiếp |
| Interview | CÓ | Đã hoàn tất 2 vòng chốt `deep`, `0.110.0`, SSH `ubuntu-100-95`/`mbair`, GitHub Release `gh` và `muc_qc = full` |
| Đặc tả (Spec + Archify BA) | CÓ | Yêu cầu `lane = full` đụng nhiều file phiên bản, binary 3 OS và release công khai |
| Kế hoạch (Plan Red-Green) | CÓ | Chia batch rõ ràng giữa manifest/docs, build Rust 3 OS, đóng gói/verify và phát hành GitHub |
| Thực thi & kiểm chứng (Implement + QC full) | CÓ | Chạy `cargo test` trên 3 OS, `smoke-e2e`, `tron-bo`, `doc_lint`, `meta_gate` |
| QC độc lập (agent) | CÓ | Rà lại bảng DoD & log/cấu hình phát hành bằng `tdq-qc-tester` / `tdq-security-reviewer` |
| Báo cáo & Push phát hành | CÓ | Tổng hợp báo cáo MD + Archify HTML, merge `dev`, xuất `main`/`release/antigravity`, tag, push và tạo GitHub Release |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Khai báo phiên bản & CLI shim đồng bộ `0.110.0` | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `hooks/rust/tdq-dispatch/Cargo.toml`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py` | Grep `0.110.0` khớp `8/8` tệp nguồn gốc, không còn chuỗi `0.109.0` tại các khóa version đang hoạt động |
| 2 | Binary Rust `tdq-dispatch` bản `0.110.0` cho 3 OS | `bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64` | `cargo test` pass trên 3 OS thật, `--version` in `0.110.0` trên Windows & macOS, magic bytes ELF/PE/Mach-O hợp lệ, `/tmp/tdq-build-0110*` sạch |
| 3 | Gói Antigravity & bản cài cục bộ `0.110.0` | `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/` | `agy plugin validate --strict` trả `0` findings; SHA-256 `bin/` khớp `plugins/` và bản cài cục bộ `3/3`; `TDQ_LOG=0` tắt log, `TDQ_LOG=1` log ISO |
| 4 | Tài liệu phát hành, Graphify & Master Map `current` | `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `graphify-out/`, `docs/architecture/` | `CHANGELOG.md <= 500` dòng có mục `0.110.0`, badge `README.md` khớp thực đo, `tdq_archify.py status` trả `current` (`0` reasons) |
| 5 | Xuất bản `dev`, `main`, `release/antigravity`, tag & GitHub Release | `origin` refs + GitHub Release `v0.110.0` | `git ls-remote origin` khớp `4/4` ref SHA (`dev`, `main`, `release/antigravity`, `refs/tags/v0.110.0`) và `gh release view v0.110.0` thành công |
| 6 | Hồ sơ QC & báo cáo nghiệm thu `0.110.0` | `docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md`, `docs/tdq/reports/2026-11-29-1026-bumpver-release-push.{md,html}` | `doc_lint` đạt `0` lỗi, `tdq_archify verify` đạt `current`, `tdq_meta_gate` PASS |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `Rust Core` | `hooks/rust/tdq-dispatch/Cargo.toml`, `bin/tdq-dispatch*` | không | 1, 2 |
| `CLI & Build Tooling` | `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/*` | `Rust Core` | 1, 3 |
| `Host Manifests & Plugin Bundle` | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `plugins/tdq-workflow-agy/*` | `Rust Core`, `CLI & Build Tooling` | 1, 3 |
| `Docs, Graphify & Master Map` | `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `graphify-out/*`, `docs/architecture/*` | `Host Manifests & Plugin Bundle` | 4, 6 |
| `Release Publisher` | `scripts/build_portable.py`, nhánh git `main` & `release/antigravity`, tag `v0.110.0`, `origin` | `Host Manifests & Plugin Bundle`, `Docs, Graphify & Master Map` | 5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Leader
    participant Repo as Workspace (chore/bumpver-release-push)
    participant SSH as Remote Build (ubuntu-100-95 & mbair)
    participant Pkg as AGY Builder & Local (~/.gemini)
    participant GitHub as origin + GitHub Release (gh)

    Dev->>Repo: Bump 0.110.0 trong manifests, Cargo.toml, README, CHANGELOG
    Dev->>Repo: Build & cargo test Windows cục bộ
    Dev->>SSH: Gửi tarball nguồn sạch, chạy cargo test + build release musl & arm64
    SSH-->>Repo: Kéo binary về bin/ và xóa sạch /tmp/tdq-build-0110*
    Dev->>Pkg: Chạy build_agy_plugin & install_agy_plugin + verify full + sync-master
    Dev->>Repo: Commit và merge --no-ff vào dev, chạy build_portable sinh main & release/antigravity
    Dev->>GitHub: Tạo tag v0.110.0, push 4 ref lên origin và gh release create v0.110.0
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Phiên bản & binary | Nhánh `dev` mang vá lỗi UI mới từ `7f7e1f7b` nhưng mọi manifest và binary vẫn ở `0.109.0` | Toàn bộ 8 điểm khai báo, 3 binary thật và bản cài cục bộ đồng bộ ở `0.110.0` |
| Master Map & đồ thị | `docs/architecture/manifest.json` đang `stale` 10 lý do sau đợt sửa hook | `graphify extract` + `tdq_archify sync-master` đưa Master Map về `current` (`0` reasons) |
| Phát hành từ xa | `origin/dev`, `main`, `release/antigravity` và tag mới nhất dừng ở `v0.109.0` | `4` ref đẩy đồng bộ lên `origin` và xuất bản GitHub Release `v0.110.0` qua `gh` |

## 3. Cách tiếp cận & lý do

- **Chọn:** Thực hiện nâng cấp tuần tự theo chuẩn phát hành `0.109.0`: cập nhật toàn bộ điểm neo phiên bản sang `0.110.0`, biên dịch và kiểm thử `tdq-dispatch` thật trên 3 OS (Windows cục bộ, Linux `musl` qua `ubuntu-100-95`, macOS `arm64` qua `mbair`), đóng gói + cài đặt cục bộ + làm mới `graphify` & `docs/architecture/`, chạy trọn bộ `muc_qc = full`, xuất nhánh `main` và `release/antigravity` bằng Git plumbing (`build_portable.py`), gắn annotated tag `v0.110.0`, push 4 ref và tạo GitHub Release qua `gh`.
- **Vì:** Tái sử dụng hoàn toàn hạ tầng kiểm chứng sẵn có (`build_agy_plugin.py`, `install_agy_plugin.py`, `build_portable.py`, `tdq_archify.py`, `gh`), tránh biến động ngoài phạm vi đối với `.gitignore` hay CI workflow mà vẫn bảo đảm binary thật `0.110.0` trên 3 OS chính (`darwin-x64` giữ bàn giao CI hợp lệ `--allow-host-only-skew`).
- **Đã loại:** Không dùng chế độ bump một phần chỉ Windows (vì bỏ lỡ khả năng build thật `ubuntu-100-95` và `mbair` vừa kết nối sẵn sàng).

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-checkportable` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | NỀN | Khung quy trình điều phối toàn bộ pha từ phân tích tới phát hành và báo cáo |
| Đã xét `19` skill bị ẩn + skill built-in ngoài nhóm phát hành | `user` / `plugin` / `built-in` | KHÔNG | `khác lĩnh vực` |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật:**
  1. **Bước 1 (Bump version & Docs):** Cập nhật chuỗi `0.110.0` vào `Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`, `README-Antigravity.md`, `README.md`, và thêm mục `0.110.0` vào đầu `CHANGELOG.md`.
  2. **Bước 2 (Build Rust 3 OS):** Compile + `cargo test` tại Windows (`--target x86_64-pc-windows-msvc`), gói tarball sạch mã nguồn `hooks/rust/tdq-dispatch/` gửi qua SSH dựng `x86_64-unknown-linux-musl` trên `ubuntu-100-95` (thêm `$HOME/.cargo/bin` vào `PATH` vì SSH non-interactive không nạp `.bashrc`) và `aarch64-apple-darwin` trên `mbair` (kèm `cargo test` trên từng máy), kéo binary về `bin/`, xác minh magic bytes & xóa sạch `/tmp/tdq-build-0110*` trên 2 máy từ xa.
  3. **Bước 3 (Đóng gói AGY, cài cục bộ & đồng bộ Master Map):** Chạy `build_agy_plugin.py --allow-host-only-skew` (cho riêng `darwin-x64`), xác thực `agy plugin validate --strict`, cài vào `~/.gemini/config/plugins/tdq-workflow-agy` bằng `install_agy_plugin.py --sync-local-mcp --backup`, chạy `graphify extract . --code-only` + `tdq_archify.py sync-master` + cập nhật badge số test ở `README.md`.
  4. **Bước 4 (Kiểm thử `full` & Closeout phát hành):** Chạy Rust/Python/Parity/`smoke-e2e`/`tron-bo`, lập QC & báo cáo, đặt `phase=idle`, commit & merge `--no-ff` về `dev`, xuất `main` (`build_portable.py --sinh-main`) & `release/antigravity` (`build_portable.py --sinh-release-agy`), gắn annotated tag `v0.110.0` trên `main`, chạy `git push origin dev main release/antigravity v0.110.0`, kiểm tra `git ls-remote origin`, và chạy `gh release create v0.110.0 --target main`.
- **Độ phức tạp tính toán:**
  - Thời gian (Time Complexity): $O(F + B + T)$ với $F$ là số tệp phiên bản (`~12`), $B$ là thời gian biên dịch 3 binary Rust song song/tuần tự và $T$ là tổng thời gian chạy trọn suite kiểm thử (`~6` phút).
  - Không gian (Space Complexity): $O(S_{\text{target}})$ trong thư mục build ngoài repo / `/tmp/tdq-build-0110*` trên máy từ xa (được thu hồi hoàn toàn bằng `rm -rf` ngay sau khi kéo binary).
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *SSH non-interactive thiếu PATH Rust:* `ubuntu-100-95` và `mbair` không đọc `.bashrc`/`.zshrc` khi chạy lệnh trực tiếp qua SSH → luôn chèn `export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"` ở đầu lệnh SSH và chạy `try ... finally rm -rf /tmp/tdq-build-0110*`.
  - *CARGO_TARGET_DIR bị kẹt giữa repo và build cục bộ:* Dùng thư mục tạm ngoài workspace nếu cần để `xdist` và Cargo không tranh khóa file, sau đó copy binary thành phẩm vào `bin/`.
  - *Lệch CRLF Windows khi đóng gói `plugins/tdq-workflow-agy/`:* `build_agy_plugin.py` xuất LF và `.gitattributes` khóa `-text` trên nhánh phát hành; khi xuất `release/antigravity` qua `build_portable.py --sinh-release-agy`, git plumbing đọc thẳng từ commit LF trên `dev` nên không nhiễm CRLF.
  - *Vượt ngưỡng cảnh báo file GitHub (100 MB cứng / 50 MB khuyến nghị):* Không thêm tệp nhị phân thừa vào git ngoài `bin/` và kiểm tra kích thước các tệp log/timing trước khi push.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan:** Phát hành bản `0.110.0` giống như việc đóng dấu kiểm định đồng loạt cho một lô sản phẩm vừa sửa lỗi xong: phải đổi số lô trên nhãn hộp (`plugin.json`), khắc số seri lên đúng con chip cho từng thị trường (Windows/Linux/macOS `tdq-dispatch`), thử chạy dây chuyền toàn xưởng (`tron-bo`, `smoke-e2e`), rồi mới gửi thùng hàng chuẩn hóa ra cảng (`main`, `release/antigravity`, tag và trang Releases GitHub).
- **Thuật ngữ dự án:**
  - `Plumbing Release (build_portable.py)`: Cơ chế tạo commit trực tiếp từ cây đối tượng Git lên `main` và `release/antigravity` mà không làm thay đổi thư mục làm việc của nhánh `dev`.
  - `bin-versions.json` & `--allow-host-only-skew`: Metadata kiểm chứng hash SHA-256 cho binary đa hệ điều hành trong gói Antigravity, và cờ cho phép bỏ qua riêng target `darwin-x64` khi đóng gói trên máy Windows không có trình biên dịch chéo macOS Intel.
  - `TDQ:GIT push grant`: Giấy phép tạm theo lượt được mở khi người dùng yêu cầu rõ ràng `"push"` trong turn thực thi đẩy code.

## 4. Yêu cầu bắt buộc

- Request này là đợt đóng gói, đồng bộ và phát hành trên nền mã nhị phân/hook sẵn có (không thêm logic ứng dụng mới ngoài chuỗi phiên bản & tài liệu); vẫn bắt buộc kiểm chứng cơ chế `TDQ_LOG=1` (in timestamp ISO trên stderr) và `TDQ_LOG=0` (tắt hoàn toàn) trên `tdq-dispatch.exe` `0.110.0` sau khi cài cục bộ.
- Không để placeholder, không `Co-Authored-By:` hoặc chữ ký AI trong commit/tag/PR/Release body.
- Mọi bước biến đổi trạng thái TDQ đi qua `scripts/tdq_state.py` và kết thúc turn thay đổi repo bằng `scripts/tdq_finish.py`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- Lớp `scripts/` không được phép import `hooks/` hoặc `tests/`; `hooks/scripts/` không import `tests/`.
- Không sửa trực tiếp `docs/tdq/state.json` / `docs/tdq/STATE.md` qua shell; không gắn tiền tố AI vào branch/worktree/commit/tag.
- Khi tách/đóng gói phát hành không để lọt đường dẫn máy cá nhân (`Users/admin`) vào gói phân phối.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Máy `mbair` hoặc `ubuntu-100-95` rớt kết nối SSH giữa chừng khi đang build `0.110.0` | Thiếu 1 trong 3 binary thật cho gói `0.110.0` | Dựng và `cargo test` ngay ở wave đầu với `try/finally` xóa `/tmp`; nếu `mbair` mất kết nối sẽ báo rõ thay vì âm thầm đóng gói bản `0.109.0` |
| File `docs/tdq/timing.jsonl` vượt ngưỡng khuyến nghị GitHub `50 MB` | Cảnh báo khi push `dev` | Kiểm tra dung lượng `docs/tdq/timing.jsonl` trước push (đã được nén từ `0.109.0`, bảo đảm `< 50 MB`) |
| `tron-bo` gặp tranh chấp CPU khi chạy `-n auto` giống các đợt trước | Báo fail giả ở test đo tải (`simulate_verify` hoặc `latency`) | Chạy lại solo `-vv` ngay cho module bị tranh chấp CPU và ghi trung thực cả hai kết quả vào QC & báo cáo |
| Lệch phiên bản giữa `plugins/tdq-workflow-agy/`, bản cài cục bộ và `origin` `main`/`release/antigravity` | Người dùng nhận bản cũ hoặc launcher từ chối chạy | Kiểm tra SHA-256 `3` bản, `tdq_rust_cli.py`, `agy plugin validate --strict` và `git ls-remote origin` + `gh release view` |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Khai báo phiên bản đa host đồng nhất `0.110.0` | Grep chuỗi `0.110.0` khớp đủ `8/8` tệp cấu hình nguồn (`Cargo.toml`, 2 plugin manifest JSON, `.tdq-phat-hanh.json`, `tdq_rust_cli.py`, `build_agy_plugin.py`, `agy_manifests.py`, `__init__.py`), `CHANGELOG.md` `<= 500` dòng | Hiện có `8/8` tệp mang `0.109.0`; `CHANGELOG.md` hiện dài `434` dòng (dư biên `66` dòng dưới ngưỡng `500`) | Nén bớt định dạng dòng thừa của các mục changelog cũ hơn `0.105.0` để giữ tổng `<= 500` dòng rồi `lech add` nếu cần |
| Q2 | Binary Rust `0.110.0` biên dịch và test trên 3 OS thật | `cargo test` pass `100%` (`>= 57` ca) trên Windows cục bộ, Linux `musl` (`ubuntu-100-95`) và macOS `arm64` (`mbair`); không còn thư mục tạm `/tmp/tdq-build-0110*` | Trên `dev` trước khi bump, Windows `cargo test` đạt `57/57` pass (`0.46s`); SSH `ubuntu-100-95` và `mbair` đều sẵn sàng `rustc 1.100.0` | Nếu một máy SSH rớt mạng không phục hồi được sau 1 lần thử lại, kích hoạt `pause --loai mat-truy-cap` hỏi người dùng trước khi quyết định `--allow-host-only-skew` |
| Q3 | Đóng gói `plugins/tdq-workflow-agy/` & đồng bộ cục bộ `0.110.0` | Gói biên dịch đạt `0` findings ở validator `agy --strict`; SHA-256 của `3` binary trùng khớp `3/3` giữa kho nguồn, gói đóng gói và bản cài cục bộ; bật `TDQ_LOG=1` sinh log ISO và tắt `TDQ_LOG=0` trả stderr rỗng `0` byte; không rò đường dẫn cá nhân `Users/admin` | Trước đợt này tại bản `0.109.0`, validator đạt `0` findings với `242` file đồng bộ; `TDQ_LOG=0` đạt `0 B` | Kiểm tra lại bản vá manifest/paths trong bộ `tools/patches/`, đồng bộ lại qua `install_agy_plugin.py --sync-local-mcp --backup` |
| Q4 | Đủ kiểm thử toàn diện `muc_qc = full` và tài liệu/kiến trúc `current` | Bộ kiểm thử toàn repo xanh không có lỗi thật (cho phép tái chạy solo `1` lượt nếu test nhạy tải CPU tranh chấp dưới worker song song); `tdq_archify status` đạt `current` (`0` lý do); kiểm tra biên lớp AST sạch `0` vi phạm | Lần chạy gần nhất ở `7f7e1f7b`: `smoke-e2e` đạt `430/430`; `tron-bo` đạt `5135/5136` + ca contention solo `9/9`; `docs/architecture/` hiện `stale` `10` lý do | Chạy `graphify extract . --code-only` + `tdq_archify.py sync-master` cho đến khi `0` lý do `stale`; tái chạy solo nếu có tranh chấp CPU và ghi đủ vào QC |
| Q5 | Hợp nhất `dev`, xuất `main` + `release/antigravity`, gắn tag & GitHub Release | Nhánh `chore/bumpver-release-push` hợp nhất `--no-ff` sạch vào `dev` rồi xóa; `git ls-remote origin` khớp `4/4` tham chiếu (`dev`, `main`, `release/antigravity`, `refs/tags/v0.110.0`); `gh release view v0.110.0` tồn tại hợp lệ và không có commit hay tag nào chứa `Co-Authored-By:` | Hiện tại `dev` đi trước `origin/dev` `8` commit; `gh` CLI đã đăng nhập `TDQUOC`; `docs/tdq/timing.jsonl` đo được `0.5447 MB` (`571,177 bytes`), dưới trần `50 MB` | Kiểm tra `git status` và quyền push/token `gh`, chạy lại riêng bước push ref hoặc tạo GitHub Release thiếu mà không sửa lại hash đã nghiệm thu |

- **QC-F1–QC-F4 (cố định cho mức `full`):** Kiểm tra AST giới hạn hàm `<= 50` dòng nếu sửa code chạy, rà không có dead code hay chữ ký AI, kiểm tra biên lớp `docs/kien-truc.md`, và `tdq-qc-tester` / `tdq-security-reviewer` xác nhận sạch trước khi chốt báo cáo.

## 7. Câu hỏi còn mở

Không có.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1026-bumpver-release-push-preview.manifest.json -->
<!-- manifest_digest: ea308ba87ff926ab740d367f11cedf02825a5b3e89046107e3553406a34bdb1a -->
<!-- tdq-archify-binding:end -->