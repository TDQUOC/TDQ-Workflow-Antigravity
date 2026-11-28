# SPEC — Nâng phiên bản 0.109.0, phát hành đa nhánh, đẩy Git và cập nhật cục bộ

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-28-2141-bump-version-release-push-local.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build (loại request: `chore`) · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước khi làm, hai đợt nâng cấp lớn về lõi Rust đa lệnh và giao diện câu hỏi native đã nằm trên nhánh phát triển. Tuy vậy nhãn phiên bản, nhị phân đa nền tảng, tài liệu và bản đồ kiến trúc vẫn ở bản cũ 0.108.0. Sau đợt phát hành này, toàn bộ khai báo đa host và binary Rust trên ba hệ điều hành thật sẽ nâng đồng bộ lên 0.109.0. Tài liệu giới thiệu, Master Map và bản cài Antigravity cục bộ cũng được làm mới đồng thời. Nhờ vậy cả máy cá nhân lẫn hai nhánh phát hành sạch trên GitHub đều khớp một phiên bản duy nhất và vượt kiểm định mức đầy đủ.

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

- **Mục tiêu:** Nâng đồng bộ phiên bản dự án lên `0.109.0` trên toàn bộ manifest đa host, `scripts/tdq_rust_cli.py` và crate Rust `tdq-dispatch`; biên dịch lại binary Rust trên 3 hệ điều hành thật; đóng gói `plugins/tdq-workflow-agy/`; cập nhật `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, đồ thị Graphify và Master Architecture; cài mới bản Antigravity cục bộ và kiểm tra đồng bộ cấu hình cá nhân; kiểm định QC mức `full`; rồi merge về `dev`, xuất bản 2 nhánh sạch `main` và `release/antigravity`, gắn annotated tag `v0.109.0` trên `main` và đẩy đủ 4 ref lên remote `origin`.
- **Trong phạm vi:**
  - Cập nhật chuỗi `"0.109.0"` tại `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json` (kèm `cap_nhat`), `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.toml` (kèm `Cargo.lock`), `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`, `README.md` và `README-Antigravity.md`.
  - Chuyển hằng số cứng `"0.108.0"` trong bộ kiểm định plugin Antigravity sang đọc động `agy_manifests.PLUGIN_VERSION` (trừ chuỗi âm tính cố ý kiểm sai lệch version).
  - Biên dịch và chạy `cargo test --locked` cho `tdq-dispatch` `0.109.0` trên 3 hệ điều hành thật: Windows x64 cục bộ, Linux `x86_64` musl qua SSH mini server (khai báo tại `sshinfo.md` trên Desktop, host `serverai` `100.89.204.103`), và macOS `arm64` qua SSH `100.78.55.36` (user `tdq`, xác thực cục bộ); cập nhật `bin/tdq-dispatch{.exe,-linux-x86_64,-darwin-arm64}` và `plugins/tdq-workflow-agy/bin/`.
  - Đóng gói `plugins/tdq-workflow-agy/` (`0.109.0`, qua `tools/build_agy_plugin.py --allow-host-only-skew`), kiểm định `agy plugin validate --strict --json`, và cài mới vào `~/.gemini/config/plugins/tdq-workflow-agy` (`tools/install_agy_plugin.py`, giữ nguyên RTK/Caveman) kèm kiểm tra đồng bộ `~/.gemini/GEMINI.md` và `~/.claude/CLAUDE.md`.
  - Thêm đầu mục `## 0.109.0 — 2026-11-28` vào `CHANGELOG.md` tổng hợp 2 đợt `a218af41` (tối ưu Rust/CLI) và `eec857cb` (ưu tiên native question UI), sửa dòng `L80` của `README.md` (gỡ câu cũ cấm popup để phản ánh ưu tiên native question UI) kèm badge test mới, chạy `graphify extract . --code-only` và `tdq_archify.py sync-master` đưa `docs/architecture/` về `current`.
  - Sau khi QC mức `full` (`tron-bo`, `smoke-e2e --changed`, `doc_lint`) đạt: merge `--no-ff` về `dev`, xuất `main` (`build_portable.py --sinh-main`) và `release/antigravity` (`--sinh-release-agy`), gắn annotated tag `v0.109.0` trên `main`, rồi `git push origin dev main release/antigravity v0.109.0`.
- **NGOÀI phạm vi:**
  - Không thay đổi logic nghiệp vụ hook, CLI Rust hay luồng `ask_question` đã nghiệm thu.
  - Không biên dịch cục bộ target `darwin-x64` (bàn giao GitHub Actions CI khi push qua `--allow-host-only-skew`).
  - Không ghi mật khẩu, token hoặc thông tin đăng nhập SSH vào bất kỳ tệp nào trong kho mã nguồn hay tài liệu `docs/tdq/`.
  - Không đẩy lên remote `upstream` hay `local-upstream`, và không chỉnh sửa cache `~/.claude/plugins/`.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ khóa phiên bản, quy trình build 3 OS, plumbing release và bản cài cục bộ đã xác minh trực tiếp trong mã nguồn repo. |
| Interview | CÓ | Đã hoàn tất chốt 6 câu hỏi chi tiết (`A1`–`A6`) và khóa `muc_qc=full`. |
| Spec & Plan | CÓ | Chế độ chuyên sâu (`full`): viết đặc tả + trang HTML Trước/Sau Archify → user duyệt spec → lập kế hoạch checkbox Red–Green → user duyệt plan. |
| Implement & Build | CÓ | Nâng version `0.109.0` toàn repo + `scripts/tdq_rust_cli.py`, build Rust 3 OS (Windows + SSH Linux `serverai` + SSH macOS `100.78.55.36`), đóng gói `plugins/tdq-workflow-agy/`, cập nhật `CHANGELOG`/`README*`/Graphify/Master Map, cài local `~/.gemini/`, merge `dev`, xuất `main` + `release/antigravity` + tag `v0.109.0` và push `origin`. |
| QC độc lập (agent) | BỎ | User chọn `muc_qc=full` (`A6`): chạy đủ DoD, `tron-bo`, `smoke-e2e --changed`, `agy plugin validate --strict`, kiểm tra kiến trúc và clean code (không gọi subagent `tdq-qc-tester` vốn chỉ bật ở `ultra`). |
| Report & Archify HTML | CÓ | Xuất báo cáo Markdown + Archify HTML, cập nhật `docs/workinglog/2026-11-28.md` và đóng `state.json` về `idle`. |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Khai báo `0.109.0`, tham chiếu động `PLUGIN_VERSION` và 3 binary Rust `0.109.0` | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.{toml,lock}`, `bin/tdq-dispatch*` | Mọi manifest/source giữ `"0.109.0"`, `cargo test --locked` pass `100%` trên Windows + Linux `serverai` + macOS `100.78.55.36`, `tdq-dispatch --version` trả `0.109.0`. |
| 2 | Gói biên dịch `plugins/tdq-workflow-agy/` `0.109.0` và đồng bộ máy cục bộ | `tools/build_agy_plugin.py`, `tools/patches/{__init__.py,agy_manifests.py}`, `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/`, `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` | `agy plugin validate --strict --json` trả `"findings": []`, binary 3 OS khớp SHA-256 `bin/` ↔ `plugins/`, `~/.gemini/config/plugins/tdq-workflow-agy/plugin.json` mang `"0.109.0"` kèm RTK/Caveman nguyên vẹn. |
| 3 | Tài liệu, Graphify và Master Architecture `current` | `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `graphify-out/`, `docs/architecture/` | `doc_lint.py` thoát `0` (`CHANGELOG.md <= 500` dòng), `README.md` mang `0.109.0` + badge test thực đo + mô tả native UI, `tdq_archify.py status` báo `status = current`. |
| 4 | Nhánh phát hành sạch, tag `v0.109.0` và push remote `origin` | Nhánh `dev`, `main`, `release/antigravity`, tag `v0.109.0` tại local và `origin` | `git ls-remote origin` khớp SHA của `dev`, `main`, `release/antigravity` và annotated tag `v0.109.0^{}` trỏ đúng đỉnh `main`. |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| `Version & Rust 3-OS` | `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/`, `bin/`, lớp kiểm định đóng gói AGY | không | 1 |
| `AGY Build & Local Sync` | `tools/build_agy_plugin.py`, `tools/patches/`, `plugins/tdq-workflow-agy/`, `tools/install_agy_plugin.py` | `Version & Rust 3-OS` | 2 |
| `Docs, Graphify & Master Map` | `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `graphify-out/`, `docs/architecture/` | `Version & Rust 3-OS`, `AGY Build & Local Sync` | 3 |
| `Git Release & Origin Push` | `scripts/build_portable.py` (chạy `--sinh-main`, `--sinh-release-agy`), nhánh `dev`, `main`, `release/antigravity`, tag `v0.109.0`, remote `origin` | `Docs, Graphify & Master Map`, `AGY Build & Local Sync` | 4 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    participant Branch as Nhánh chore/0.109.0
    participant Rust3OS as Rust 3 OS (Win/Linux/Mac)
    participant AGY as build_agy_plugin & Local
    participant Docs as CHANGELOG/README/Archify
    participant Git as dev -> main + release/agy
    participant Origin as Remote origin

    Branch->>Rust3OS: Nâng 0.109.0 ở Cargo/manifest/tdq_rust_cli
    Rust3OS-->>Branch: Build + cargo test --locked 3/3 OS thật
    Branch->>AGY: Build plugins/tdq-workflow-agy + install ~/.gemini/
    AGY-->>Docs: Validate 0 findings + SHA256 sync 3 OS
    Docs->>Docs: CHANGELOG + README + graphify extract + sync-master
    Docs->>Git: QC full -> merge dev -> --sinh-main + --sinh-release-agy + tag v0.109.0
    Git->>Origin: Push dev, main, release/antigravity và tag v0.109.0
```

Cơ chế hiện tại vs Sau update — trang HTML Trước/Sau đã dựng tại `docs/tdq/spec/2026-11-28-2141-bump-version-release-push-local-preview.html` làm nội dung trực quan chính, bảng dưới đây tóm tắt phụ trợ:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Phiên bản & Binary 3 OS | Host, `Cargo.toml`, `DEFAULT_PLUGIN_VERSION` và 3 binary đang ở `0.108.0`; fixture kiểm đóng gói hardcode `"0.108.0"` | Đồng bộ `"0.109.0"` xuyên suốt; 3 binary biên dịch thật trên Windows, Linux `serverai` (`100.89.204.103`), macOS `100.78.55.36`; fixture đọc `PLUGIN_VERSION` |
| Tài liệu & Master Map | `CHANGELOG.md` chưa có `0.109.0`; `README.md` còn dòng cũ cấm popup và badge `5012`; `docs/architecture/` đang `stale` `49` lý do | `CHANGELOG.md` có đầu mục `0.109.0` (`<= 500` dòng R6), `README.md` cập nhật native UI + badge mới, `graphify` & Master Map đạt `current` |
| Nhánh phát hành & Local | `dev` đi trước `origin/dev` `48` commit; `main` & `release/antigravity` & tag dừng ở `v0.108.0`; `~/.gemini/` ở `0.108.0` | Merge `dev`, xuất `main` + `release/antigravity`, tag `v0.109.0`, `origin` khớp SHA `100%`, Antigravity local chạy `0.109.0` |

## 3. Cách tiếp cận & lý do

- **Chọn:** Thực hiện đúng quy trình chuẩn có sẵn của dự án (`cargo test --locked` + `build --release` trên 3 OS thật → `tools/build_agy_plugin.py --allow-host-only-skew` → `tools/install_agy_plugin.py` → `graphify extract` + `tdq_archify.py sync-master` → QC `full` → merge `dev` → `build_portable.py --sinh-main` & `--sinh-release-agy` → annotated tag `v0.109.0` trên `main` → `git push origin`). Với bộ kiểm định đóng gói plugin Antigravity, tham chiếu động `agy_manifests.PLUGIN_VERSION` cho các fixture khớp phiên bản hiện tại (giữ nguyên các hằng kiểm âm tính cố ý như `"0.107.0"` hay chuỗi mismatch).
- **Vì:** `tools/build_agy_plugin.py` đọc version từ `.claude-plugin/plugin.json` / `agy_manifests.PLUGIN_VERSION` và chạy `_probe_host_binary_version()` kiểm `--version` nghiêm ngặt chống skew, đồng thời `scripts/tdq_rust_cli.py` đối chiếu `DEFAULT_PLUGIN_VERSION` (`"0.109.0"`). Tham chiếu động `PLUGIN_VERSION` giúp các lần bump version sau không gãy kiểm thử vô ích.
- **Đã loại:** Build Windows đơn lẻ — vì binary Linux/macOS sẽ mang version `0.108.0` gây sai lệch `--version` khi người dùng cài gói `release/antigravity` trên Linux/macOS. Đã loại ghi thông tin đăng nhập SSH vào file/script repo — luôn truyền xác thực trực tiếp trong phiên runtime qua `ssh`/`scp` không lưu dấu trên đĩa.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-lean`, `tdq-status`, `tdq-check-status`, `tdq-checkportable` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | NỀN | Quy trình phát hành chuẩn và kiểm tra đồng bộ gói |
| `tdq-browser-research`, `tdq-browser-test` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | KHÔNG | khác lĩnh vực |
| 19 skill khác trên đĩa | user / plugin ngoài | KHÔNG | khác lĩnh vực |
| `chrome-devtools`, `a11y-debugging`, `cookie-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`, `gdocs`, `gdrive`, `gsheets`, `gslides`, `gemini-api-*`, `generative_ui`, `mcp-app-development`, `automation`, `conversations`, `plugin`, `run-workflow`, `migrate-*`, `agy-customizations`, `antigravity-guide`, `google-antigravity-sdk`, `ui-plugin-navigation` | built-in / plugins | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 — Chốt nguồn version `0.109.0` & tham chiếu động:** Cập nhật `"0.109.0"` vào `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/Cargo.toml`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py` và `tools/build_agy_plugin.py`; chuyển fixture kiểm đóng gói AGY sang đọc `agy_manifests.PLUGIN_VERSION` cho các ca khớp chuẩn.
  2. **Bước 2 — Biên dịch & kiểm thử Rust `0.109.0` trên 3 OS thật:**
     - **Windows x64 cục bộ:** chạy `cargo test --locked` và `cargo build --release --locked` (dùng `CARGO_TARGET_DIR` ngoài repo để tránh làm bẩn workspace hoặc build release chuẩn phục vụ đóng gói), copy ra `bin/tdq-dispatch.exe`.
     - **Linux x86_64 musl (SSH mini server `serverai` `100.89.204.103` trong `sshinfo.md`):** đẩy mã nguồn crate `hooks/rust/tdq-dispatch/` qua phiên `ssh`/`scp` không lưu mật khẩu vào đĩa, chạy `cargo test --locked` và `cargo build --release --locked --target x86_64-unknown-linux-musl`, kéo binary về `bin/tdq-dispatch-linux-x86_64`, kiểm magic `\x7fELF`.
     - **macOS arm64 (SSH `tdq@100.78.55.36`):** đồng bộ mã nguồn crate `hooks/rust/tdq-dispatch/`, chạy `cargo test --locked` và `cargo build --release --locked`, kiểm `--version` trả `tdq-dispatch 0.109.0`, kéo binary về `bin/tdq-dispatch-darwin-arm64`, kiểm magic Mach-O.
  3. **Bước 3 — Đóng gói AGY, cập nhật Tài liệu, Graphify, Master Map & Máy cục bộ:**
     - Chạy `tools/build_agy_plugin.py --allow-host-only-skew`, đối chiếu SHA-256 3 binary giữa `bin/` và `plugins/tdq-workflow-agy/bin/`, chạy `agy plugin validate plugins/tdq-workflow-agy --strict --json`.
     - Chạy `tools/install_agy_plugin.py` (kèm kiểm tra `~/.gemini/GEMINI.md` và `~/.claude/CLAUDE.md` vẫn đồng bộ `tdq_setup.py`).
     - Bổ sung đầu mục `## 0.109.0 — 2026-11-28` vào `CHANGELOG.md` (giữ `<= 500` dòng), cập nhật `README.md` (badge `0.109.0`, badge test mới từ lần chạy thực, sửa `L80` sang ưu tiên native question UI, `L154` `v0.109.0`) và `README-Antigravity.md`.
     - Chạy `graphify extract . --code-only` và `tdq_archify.py sync-master --model docs/tdq/models/master.model.json --project . --out docs/architecture` đến khi `tdq_archify.py status` trả `current`.
  4. **Bước 4 — Kiểm thử QC `full`, Merge `dev`, Xuất bản 2 nhánh sạch, Tag & Push `origin`:**
     - Chạy trọn bộ kiểm thử mức `full` (`smoke-e2e --changed --workers auto`, `tdq_test.py tron-bo --workers auto --fresh --reuse off`, `doc_lint.py`, `tdq_meta_gate.py --files`).
     - Commit bản phát hành trên `chore/bump-version-release-push-local`, merge `--no-ff` về `dev`, xóa nhánh request cục bộ.
     - Kiểm tra chuẩn hóa LF trên `plugins/tdq-workflow-agy/` trước khi xuất nhánh `release/antigravity` qua `build_portable.py --sinh-release-agy --nguon dev --nhanh-dich release/antigravity` và `main` qua `build_portable.py --sinh-main --nguon dev --nhanh-dich main`; gắn annotated tag `v0.109.0` trực tiếp trên `main`.
     - Xin user nhắn xác nhận lượt chạy `git push origin` nếu cổng `TDQ:GIT` yêu cầu token lượt hiện tại, rồi chạy `git push origin dev main release/antigravity v0.109.0` và đối chiếu `git ls-remote origin`.
- **Độ phức tạp tính toán:**
  - Thời gian (Time Complexity): $O(N + B)$ — với $N \approx 8,150$ tệp git index khi plumbing `ls-tree` lọc nhánh sạch (`< 3` giây) và $B$ là thời gian build Rust trên 3 máy + `tron-bo` (`~370` giây ở `workers=auto`).
  - Không gian (Space Complexity): $O(F)$ — với $F < 120\text{ MB}$ cho bản staging/tarball build crate và index tạm git, tự dọn sau khi chạy.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - **Ca 1 — Lệch `core.autocrlf` Windows sau `git merge --no-ff` trên `plugins/tdq-workflow-agy/`:** Tiền lệ request `2026-11-28-1537` cho thấy checkout Windows đổi `LF` → `CRLF` ở `plugins/tdq-workflow-agy/` khiến SHA-256 thay đổi. Cần kiểm tra byte LF hoặc xuất nhánh sau bước merge sạch trước khi đồng bộ Master Map / report.
  - **Ca 2 — Khóa xác thực `git push` trong phiên thực thi (`TDQ:GIT`):** Bộ phân tích Rust `extract_git_grants` đòi hỏi từ khóa duyệt `push` trực tiếp từ câu người dùng ở lượt gần nhất (không tính câu mở đầu cách nhiều lượt nếu đã qua cổng trung gian). Nếu `git push` bị chặn `[TDQ:GIT]`, dừng đúng quy chuẩn để xin user gõ một câu xác nhận `"duyệt push origin"` rồi push sạch cả 4 ref.
  - **Ca 3 — Bảo mật thông tin SSH & Giới hạn `CHANGELOG.md <= 500` dòng:** Tuyệt đối không ghi mật khẩu hoặc chuỗi nhạy cảm vào file tạm trong workspace/tài liệu; đo lại số dòng `CHANGELOG.md` ngay sau khi viết để tách sang `docs/CHANGELOG-archive-4.md` nếu tiệm cận `500` dòng.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Đợt phát hành `0.109.0` giống như đóng dấu kiểm định cùng một mã lô lên ba nhà máy cơ khí (Windows, Linux, macOS), kiểm thử toàn bộ dây chuyền xong xuôi rồi đóng gói hai phiên bản hộp sản phẩm tinh gọn riêng biệt (`main` và `release/antigravity`), dán nhãn `v0.109.0`, giao lên kho trung tâm `origin` và thay hộp mới ngay trên bàn làm việc của kỹ sư.
- **Thuật ngữ dự án (Glossary):**
  - `Strict Version Lock`: Cơ chế trong `tools/build_agy_plugin.py` và `scripts/tdq_rust_cli.py` đối chiếu trực tiếp `--version` của nhị phân Rust với phiên bản manifest (`0.109.0`), chặn chạy ngầm nhị phân cũ lệch phiên bản.
  - `Git plumbing (--sinh-main / --sinh-release-agy)`: Sinh commit phát hành sạch trên `main` và `release/antigravity` bằng index Git tạm mà không checkout làm xáo trộn nhánh `dev`.
  - `TDQ:GIT per-turn grant`: Khóa an toàn chỉ mở quyền `git push` trong lượt được người dùng xác nhận trực tiếp, ngăn agent tự đẩy code ngoài ý muốn.

## 4. Yêu cầu bắt buộc

- **Log service mặc định (`TDQ_LOG=1` bật / `TDQ_LOG=0` tắt):** Mọi kịch bản chạm (`tools/build_agy_plugin.py`, `tools/install_agy_plugin.py`, `scripts/build_portable.py`, `scripts/tdq_rust_cli.py`, `bin/tdq-dispatch*`) giữ nguyên logging ISO-8601 chuẩn và kiểm lại hành vi `TDQ_LOG=0` ra `0B` stderr.
- **Không placeholder, không mật khẩu trong kho mã nguồn, không `Co-Authored-By:` / AI trailer:** Mọi commit và annotated tag chỉ chứa nội dung kỹ thuật thuần túy; bộ `eval` chỉ bật khi người dùng yêu cầu rõ (tắt ở request này).
- **Mỗi phần phải có 1 lệnh kiểm chạy được:** Unit/parity tests, `cargo test --locked`, `agy plugin validate --strict --json`, `doc_lint.py`, `tdq_archify.py status`, `tron-bo`, `smoke-e2e --changed` và `git ls-remote origin`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `CHANGELOG.md giữ dưới trần 500 dòng của doc_lint R6; phần cũ xoay vào docs/archive/CHANGELOG-*.md` (kho lưu trữ gần nhất là `docs/CHANGELOG-archive-4.md`) — chạm ở `CHANGELOG.md`.
- `mô hình 2 nhánh dev (develop) và main (release sạch). ... Lệnh scripts/build_portable.py --sinh-main lọc bỏ docs/, tests/, evals/...` — chạm ở bước xuất bản `main` và `release/antigravity`.
- `ngôn ngữ chia 3 tầng — luật trong skills/, agents/, chú thích/docstring của hooks/ + scripts/ và chuỗi máy in ra đều viết TIẾNG ANH cố định ... tài liệu sinh cho user và lời thoại viết theo doc_lang` — giữ nguyên docstring tiếng Anh của `tools/` và `scripts/tdq_rust_cli.py`.
- `Chỉ scripts/tdq_state.py được ghi docs/tdq/state.json; mọi nơi khác chỉ đọc qua CLI.`

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Lệch `--version` giữa `tdq_rust_cli.py`, `Cargo.toml` và binary 3 OS | `tdq_rust_cli` fallback chậm về Python hoặc `build_agy_plugin.py` từ chối build | Nâng đồng bộ `"0.109.0"` ở cả source pin lẫn 3 máy build thật (Windows, `serverai`, `100.78.55.36`) trước khi chạy `build_agy_plugin.py`. |
| Quá trình SSH build gặp gián đoạn mạng hoặc thiếu toolchain | Thiếu 1 trong 3 binary mục tiêu `0.109.0` | Dò kết nối SSH + target Rust sớm; nếu mất truy cập, ghi `pause --loai mat-truy-cap` báo user ngay, không tự đóng gói nhị phân lệch version. |
| Cổng `TDQ:GIT` chặn `git push` ở bước cuối | Không thể tự chạy `git push origin` từ chuỗi lệnh cũ | Thực hiện merge `dev`, `--sinh-main`, `--sinh-release-agy` và tag ở local trước; nếu hook yêu cầu xác nhận lượt mới cho `git push`, mời user nhắn `"duyệt push origin"` rồi push sạch 4 ref. |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Đồng bộ chuỗi phiên bản `0.109.0` đa host, `scripts/tdq_rust_cli.py`, tham chiếu động `PLUGIN_VERSION` và `CHANGELOG.md` R6 | Mọi manifest host, `Cargo.toml`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/` khớp `0.109.0`; fixture kiểm đóng gói đọc động `PLUGIN_VERSION`; `CHANGELOG.md <= 500` dòng | `CHANGELOG.md` hiện `425` dòng (dư `75` dòng trước trần `500`); toàn bộ manifest, `Cargo.toml` và `DEFAULT_PLUGIN_VERSION` đang ở `0.108.0` | Nếu `CHANGELOG.md` vượt `490` dòng thì chuyển mục cũ nhất ở cuối sang `docs/CHANGELOG-archive-4.md`; nếu có ca kiểm nào còn giữ chuỗi cứng `0.108.0` thì chuyển sang đọc `agy_manifests.PLUGIN_VERSION`. |
| Q2 | Biên dịch & `cargo test --locked` Rust `0.109.0` trên 3 OS thật và khớp SHA-256 `bin/` ↔ `plugins/` | Windows, SSH Linux (`serverai` `100.89.204.103`) và SSH macOS (`100.78.55.36`) cùng pass `cargo test --locked`, `clippy` 0 cảnh báo, `--version` báo `0.109.0` và khớp SHA-256 | 3 binary hiện mang `0.108.0` (`tdq-dispatch.exe` `2,684,928` B, `linux-x86_64` `3,143,928` B, `darwin-arm64` `2,403,264` B; `cargo test --locked` `55/55` pass) | Nếu host SSH thiếu target hoặc gián đoạn mạng, ghi `pause --loai mat-truy-cap` báo user xử lý hoặc đề xuất cài target user-level thay vì bỏ qua âm thầm. |
| Q3 | Đóng gói `plugins/tdq-workflow-agy/` và đồng bộ máy cục bộ | `build_agy_plugin.py --allow-host-only-skew` thoát `0`; `agy plugin validate --strict --json` trả `"findings": []`; `~/.gemini/config/plugins/tdq-workflow-agy/plugin.json` đạt `"0.109.0"` giữ nguyên RTK/Caveman; kiểm tra `~/.gemini/GEMINI.md` và `~/.claude/CLAUDE.md` khớp | `install_agy_plugin.py --dry-run` thoát `0` (`python_probe ok`, `rtk 1.2.0`, `caveman enabled` 3 server); bản Antigravity local đang `0.108.0` | Nếu `install_agy_plugin.py` gặp khóa tệp Windows, kiểm tra tiến trình giữ khóa và chạy cài lại; nếu `GEMINI.md`/`CLAUDE.md` lệch khối `TDQ:TOOLS`, chạy `tdq_setup.py` đồng bộ an toàn kèm backup `.bak`. |
| Q4 | Tài liệu `README*`, Graphify và Master Architecture `current` | `README.md` mang `0.109.0`, badge test mới và câu mới ưu tiên native UI ở `L80`; `README-Antigravity.md` mang `v0.109.0`; `tdq_archify.py status` trả `status = current` (`0` lý do); `doc_lint.py` thoát `0` | `README.md` đang `0.108.0`, `5012 passed` và câu cũ cấm popup ở `L80`; `docs/architecture/` đang `stale` với `49` lý do; `tdq_archify.py check` trả `ready = true` (`node v24.21.0`) | Nếu `sync-master` vướng node `planned` hoặc lệch digest sau thao tác hợp nhất, cập nhật đúng node registry rồi chạy lại `sync-master` + `verify` hoặc khai `lech add` có lý do rõ. |
| Q5 | Hồi quy `full` (`tron-bo` & `smoke-e2e --changed`), merge `dev`, xuất nhánh sạch, tag và `git push origin` | `tron-bo` và `smoke-e2e --changed` đạt `0` fail thực chất; merge `dev` sạch; `main` + `release/antigravity` + annotated tag `v0.109.0` xuất bản sạch; `git ls-remote origin` khớp SHA cả 4 ref | Dry-run `--sinh-main` giữ `220` tệp (bỏ `7929`), `--sinh-release-agy` giữ `222` tệp (bỏ `7927`), `dev` đi trước `origin/dev` `48` commit, `tron-bo` gần nhất đạt `5127 passed, 37 skipped` | Nếu kiểm thử toàn kho có 1 ca nhạy tải CPU ở chế độ song song thì tái chạy cô lập xác nhận xanh; nếu cổng `TDQ:GIT` yêu cầu xác nhận lượt mới trước `git push`, xin user nhắn `"duyệt push origin"` rồi đẩy đủ 4 ref. |

DoD: Mọi khai báo phiên bản, `scripts/tdq_rust_cli.py`, bộ kiểm định đóng gói AGY và 3 binary Rust OS thật đạt `0.109.0`; gói `plugins/tdq-workflow-agy/` (`0` findings `agy validate`) và cài đặt Antigravity cục bộ đồng bộ `0.109.0`; `CHANGELOG.md` (`<= 500` dòng), `README*`, `graphify-out/` và Master Map đạt `current`; bộ kiểm thử mức `full` (chạy toàn bộ unit suite, smoke thay đổi, `doc_lint`, `cargo test --locked`) xanh sạch; đã merge về `dev`, xuất `main` + `release/antigravity`, gắn annotated tag `v0.109.0` trên `main` và đẩy thành công 4 ref lên `origin` khớp `git ls-remote`.

## 7. Câu hỏi còn mở

(Không có — toàn bộ 6 quyết định đã chốt tại brief.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-2141-bump-version-release-push-local-preview.manifest.json -->
<!-- manifest_digest: abcd70da7ab19bdb8e120c1a564daca604a8b694d0aaac512d5685f963a85e51 -->
<!-- tdq-archify-binding:end -->