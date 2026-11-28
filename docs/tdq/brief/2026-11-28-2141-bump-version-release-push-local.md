# BRIEF — Nâng phiên bản, phát hành, đẩy Git và cập nhật máy cục bộ

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

Ngày mở: 2026-11-28 21:41 · Slug: `2026-11-28-2141-bump-version-release-push-local` · Nhánh: `chore/bump-version-release-push-local` (từ `dev`)

## Nguyên văn

> hãy bump version và release và push git và update cho local giúp tôi nha

**Đọc hiểu bước đầu:**
- **Mục tiêu:** Nâng phiên bản đồng bộ từ `0.108.0` lên `0.109.0` (tổng hợp 2 đợt nâng cấp lớn mới trên `dev`: tối ưu lõi Rust/CLI `a218af41` và ưu tiên giao diện câu hỏi native `eec857cb`), biên dịch lại nhị phân Rust đa nền tảng khớp khóa phiên bản, đóng gói plugin Antigravity, xuất bản nhánh sạch `main` và `release/antigravity` cùng tag `v0.109.0`, đẩy Git lên remote và đồng bộ cấu hình/plugin trên máy cục bộ.
- **Phạm vi dự kiến:** `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `hooks/rust/tdq-dispatch/Cargo.toml`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`, `tools/build_agy_plugin.py`, `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `bin/tdq-dispatch*`, `plugins/tdq-workflow-agy/`, nhánh `dev`, `main`, `release/antigravity`, tag `v0.109.0`, remote `origin` và cài đặt cục bộ (`~/.gemini/`, `~/.claude/`).
- **Điểm cần làm rõ sau khi chốt pipeline:** Số phiên bản đích (`0.109.0` hay khác), build Rust 3 OS (Windows + SSH Linux `serverai` + SSH macOS `100.78.55.36`, còn `darwin-x64` bàn giao CI), phạm vi cập nhật Master Architecture/Graphify, các nhánh/remote được phép `git push` (`origin`: `dev`, `main`, `release/antigravity`, tag `v0.109.0`), và phạm vi đồng bộ máy cục bộ.
- **Kiểm tra đầu vào (Step 1b):** `tdq_domains.py route` khớp từ khóa `ops-checklist`, nhưng do yêu cầu sửa mã/nhị phân/manifest nên `work_kind=build`, `domain_id=code-build`; `tdq_lsp.py check` đạt 5/8 bậc (smoke 3/3 tầng hoạt động; bậc 6/8 chưa đủ nên sẽ áp `--bo-qua-lsp` có lý do khi `init`).

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-28: 42 skill trên đĩa (23 khớp lọc, 19 ẩn khác lĩnh vực) + các skill built-in trong context.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-lean`, `tdq-status`, `tdq-check-status`, `tdq-checkportable` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | NỀN | Quy trình phát hành chuẩn và kiểm tra đồng bộ gói |
| `tdq-browser-research`, `tdq-browser-test` | `plugin:tdq-workflow` / `plugin:tdq-workflow-agy` | KHÔNG | khác lĩnh vực |
| 19 skill khác trên đĩa | user / plugin ngoài | KHÔNG | khác lĩnh vực |
| `chrome-devtools`, `a11y-debugging`, `cookie-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`, `gdocs`, `gdrive`, `gsheets`, `gslides`, `gemini-api-*`, `generative_ui`, `mcp-app-development`, `automation`, `conversations`, `plugin`, `run-workflow`, `migrate-*`, `agy-customizations`, `antigravity-guide`, `google-antigravity-sdk`, `ui-plugin-navigation` | built-in / plugins | KHÔNG | khác lĩnh vực |

### Khảo sát đối chiếu 3 chiều (Triangulation Code Exploration)

Hồ sơ kiến trúc `docs/kien-truc.md` đã đọc đầy đủ. Bảng đối chiếu vùng chạm:

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `.claude-plugin/plugin.json:4`, `.codex-plugin/plugin.json:3`, `docs/tdq/.tdq-phat-hanh.json:2` | Grep (`git grep 0.108.0`) | Đang giữ `"0.108.0"`; nguồn sự thật phiên bản cho `build_portable.py --sinh-main` và runtime state |
| `hooks/rust/tdq-dispatch/Cargo.toml:3` + `Cargo.lock` + `scripts/tdq_rust_cli.py:34` + `tests/test_agy_plugin_validate.py` | Grep + đối chiếu mã Rust & test | `Cargo.toml` và `DEFAULT_PLUGIN_VERSION` đang là `"0.108.0"`; `tools/build_agy_plugin.py:194-210` và `tdq_rust_cli.py` kiểm khớp `--version` nghiêm ngặt nên nâng lên `0.109.0` đòi hỏi biên dịch lại `tdq-dispatch`; cập nhật `test_agy_plugin_validate.py` đọc `agy_manifests.PLUGIN_VERSION` |
| `tools/patches/agy_manifests.py:7`, `tools/patches/__init__.py:1`, `tools/build_agy_plugin.py:2,595`, `plugins/tdq-workflow-agy/` | Grep + đọc `build_agy_plugin.py` | Đóng gói `plugins/tdq-workflow-agy/` với 3 binary (`bin/tdq-dispatch{.exe,-linux-x86_64,-darwin-arm64}`), cần `--allow-host-only-skew` nếu thiếu `darwin-x64` |
| `CHANGELOG.md` (`425` dòng <= `500` trần R6), `README.md` (`L3`, `L4` badge `5012 passed`, `L80` câu cũ cấm popup, `L154`), `README-Antigravity.md:3`, `docs/architecture/` (`stale`, `49` lý do) | Grep + `tdq_archify.py status` | Cần tổng hợp 2 đợt `a218af41` (tối ưu Rust/CLI) và `eec857cb` (ưu tiên native question UI) vào mục `0.109.0`, cập nhật `README*` và chạy `graphify extract` + `sync-master` |
| `scripts/build_portable.py` (`--sinh-main`, `--sinh-release-agy`), `tools/install_agy_plugin.py`, `~/.gemini/config/plugins/tdq-workflow-agy/` (`0.108.0`), `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` | Đọc mã nguồn + kiểm tra cục bộ | Xuất bản 2 nhánh sạch `main` và `release/antigravity` qua Git plumbing, gắn tag `v0.109.0` trên `main`, đẩy `origin`, cài mới bản Antigravity cục bộ |

Bỏ qua vòng phạm vi (scope round) vì mục tiêu, tiền lệ phát hành v0.108.0 (`89e9f159`, `bb9af8e6`, `b2c0183b`) và bộ công cụ nội bộ đã xác minh trực tiếp trong mã nguồn; chuyển thẳng sang vòng phỏng vấn chi tiết 6 câu.

### Quyết định đã chốt

- **Phiên bản đích:** `0.109.0` (minor), tổng hợp 2 đợt `a218af41` (tối ưu Rust/CLI) và `eec857cb` (ưu tiên native question UI).
- **Biên dịch Rust 3 OS thật:** Biên dịch `tdq-dispatch` `0.109.0` trên Windows x64 cục bộ, Linux `x86_64` musl qua SSH mini server (khai báo tại `sshinfo.md` trên Desktop, host `serverai` `100.89.204.103`), và macOS `arm64` qua SSH `100.78.55.36` (user `tdq`, xác thực cục bộ không ghi vào repo); `darwin-x64` bàn giao CI (`--allow-host-only-skew`). Cập nhật `tests/test_agy_plugin_validate.py` dùng `agy_manifests.PLUGIN_VERSION` thay cho chuỗi cứng `"0.108.0"`.
- **Tài liệu & Bản đồ kiến trúc:** Cập nhật trọn bộ `CHANGELOG.md`, `README.md` (badge `0.109.0`, badge số test mới và cập nhật dòng `L80` ưu tiên native question UI thay cho dòng cấm popup), `README-Antigravity.md`, chạy `graphify extract . --code-only` và `tdq_archify.py sync-master` đưa `docs/architecture/` về `current`.
- **Git, Tag & Push remote:** Merge `--no-ff` về `dev`, xuất `main` (`--sinh-main`) và `release/antigravity` (`--sinh-release-agy`), gắn annotated tag `v0.109.0` trên `main`, rồi `git push origin dev main release/antigravity v0.109.0` (không chạm `upstream`/`local-upstream`).
- **Cập nhật máy cục bộ:** Cài mới `~/.gemini/config/plugins/tdq-workflow-agy` (`tools/install_agy_plugin.py`, binary `0.109.0`, giữ nguyên RTK/Caveman) và kiểm tra đồng bộ `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`; không động `~/.claude/plugins/` cache.
- **Mức QC:** `muc_qc = full`.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Toàn bộ khóa phiên bản, quy trình build 3 OS, plumbing release và bản cài cục bộ đã xác minh trực tiếp trong mã nguồn repo. |
| Interview | CÓ | Đã hoàn tất chốt 6 câu hỏi chi tiết (`A1`–`A6`) và khóa `muc_qc=full`. |
| Spec & Plan | CÓ | Chế độ chuyên sâu (`full`): viết đặc tả + trang HTML Trước/Sau Archify → user duyệt spec → lập kế hoạch checkbox Red–Green → user duyệt plan. |
| Implement & Build | CÓ | Nâng version `0.109.0` toàn repo + `scripts/tdq_rust_cli.py`, build Rust 3 OS (Windows + SSH Linux `serverai` + SSH macOS `100.78.55.36`), đóng gói `plugins/tdq-workflow-agy/`, cập nhật `CHANGELOG`/`README*`/Graphify/Master Map, cài local `~/.gemini/`, merge `dev`, xuất `main` + `release/antigravity` + tag `v0.109.0` và push `origin`. |
| QC độc lập (agent) | BỎ | User chọn `muc_qc=full` (`A6`): chạy đủ DoD, `tron-bo`, `smoke-e2e --changed`, `agy plugin validate --strict`, kiểm tra kiến trúc và clean code (không gọi subagent `tdq-qc-tester` vốn chỉ bật ở `ultra`). |
| Report & Archify HTML | CÓ | Xuất báo cáo Markdown + Archify HTML, cập nhật `docs/workinglog/2026-11-28.md` và đóng `state.json` về `idle`. |

## Hỏi đáp

1. **Phiên bản phát hành đích lần này là số nào?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): 0.109.0 (minor)` / `B: 0.108.1 (patch)`
   - User trả lời: `(Recommended) 0.109.0 (minor) — chuẩn theo tiền lệ phát hành tính năng mới (tối ưu Rust/CLI và ưu tiên native question UI)`
2. **Bạn muốn biên dịch nhị phân Rust `tdq-dispatch` cho phiên bản mới tới phạm vi hệ điều hành nào?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): Build đủ 3 OS thật, darwin-x64 bàn giao CI` / `B: Chỉ build Windows cục bộ`
   - User trả lời: `chọn 1 — dùng SSH Linux mini server trong sshinfo.md trên Desktop (100.89.204.103) và SSH macOS 100.78.55.36 (user tdq, mật khẩu xác thực cục bộ không lưu trong repo)`
3. **Phạm vi đồng bộ tài liệu và bản đồ kiến trúc kèm đợt phát hành?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): Cập nhật trọn bộ CHANGELOG, README, README-Antigravity, graphify extract và tdq_archify.py sync-master` / `B: Chỉ cập nhật version, CHANGELOG và badge README`
   - User trả lời: `(Recommended) Cập nhật trọn bộ: CHANGELOG.md, README.md (gồm badge test mới và cập nhật dòng ưu tiên native question UI), README-Antigravity.md, graphify extract và tdq_archify.py sync-master về current`
4. **Phạm vi phát hành nhánh Git, tag và push remote?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): Merge dev, sinh main + release/antigravity, tag v0.109.0 trên main, push origin` / `B: Chỉ local chưa push` / `C: Push thêm local-upstream`
   - User trả lời: `(Recommended) Merge về dev, xuất nhánh sạch main + release/antigravity, gắn annotated tag v0.109.0 trên main và push cả 4 ref lên origin (không chạm upstream/local-upstream)`
5. **Phạm vi cập nhật máy cục bộ (update local) sau khi đóng gói?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): Cập nhật Antigravity (~/.gemini/config/plugins/tdq-workflow-agy) + kiểm tra ~/.gemini/GEMINI.md và ~/.claude/CLAUDE.md` / `B: Cập nhật thêm cache ~/.claude/plugins/`
   - User trả lời: `(Recommended) Cập nhật đầy đủ Antigravity: cài mới ~/.gemini/config/plugins/tdq-workflow-agy (binary 0.109.0, giữ RTK/Caveman) + kiểm tra đồng bộ ~/.gemini/GEMINI.md và ~/.claude/CLAUDE.md`
6. **Request phát hành này bạn muốn QC tới mức nào?** (`2026-11-28T22:01:18+07:00`)
   - Lựa chọn: `A (đề xuất): full` / `B: lite` / `C: ultra`
   - User trả lời: `(Recommended) full — DoD + trọn bộ unit test (tron-bo) + smoke-e2e vùng chạm + agy plugin validate + kiểm tra kiến trúc và clean code`
