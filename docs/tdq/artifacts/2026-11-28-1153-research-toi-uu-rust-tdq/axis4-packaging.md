# Trục 4 — Kiến trúc đóng gói Binary, CI 4 nền tảng, Hệ sinh thái Crate Rust & Ranh giới giữ lại Python (Giả thuyết H4)

Ngày: 2026-11-28 · Request: `2026-11-28-1153-research-toi-uu-rust-tdq` · Task: `T1.4`
Chế độ: `investigate` (chỉ đọc mã nguồn, mọi dẫn chứng xác minh trực tiếp trên đĩa và lịch sử Git)

> **Tóm tắt dễ hiểu:** Hiện tại TDQ chỉ mới phát hành 3 trên 4 binary Rust cho Antigravity (thiếu hẳn bản Intel Mac `darwin-x64`), còn 2 bản Linux và macOS ARM64 đã tụt sau bản Windows 9 commit bảo mật mà kiểm thử không phát hiện ra vì chỉ soát 4 byte đầu tệp. Để mở rộng Rust sang tầng CLI mà không nhân đôi rủi ro lệch bản hay phình gói phát hành, phương án tối ưu là tổ chức Cargo Workspace gồm thư viện dùng chung `tdq-core` nhưng trước mắt chỉ xuất **một binary multi-call duy nhất (`tdq-dispatch`)** cho Giỏ 1–2, chỉ tách thêm `tdq-cli` ở Giỏ 3 nếu nhúng thư viện AST nặng như `tree-sitter`. Song song đó, 13 nhóm script lõi (~23.038 dòng, chiếm 40,1% toàn bộ `scripts/`) bắt buộc giữ lại ở Python vì tần suất đổi luật rất cao và gắn chặt với bất biến kiến trúc.

---

## 1. Hiện trạng đóng gói đa nền tảng, CI 4 OS & Rủi ro Parity/Bảo mật thực tế

### 1.1. Ba kênh phát hành song song & Ngân sách `main` chạm trần (`0` slot dự phòng)

Khảo sát `scripts/build_portable.py`, `tools/build_agy_plugin.py` và `tests/test_build_portable.py` cho thấy kho mã đang duy trì **3 kênh đóng gói tách biệt** với độ phủ Rust hoàn toàn không đồng nhất (`[EV-A4-05]`, `[EV-A4-06]`):

| Kênh phát hành | Công cụ tạo | Đích xuất | Số tệp (HEAD) | Binary Rust đi kèm | Ràng buộc khóa kiểm thử |
|---|---|---|---:|---|---|
| **Nhánh `main`** (Claude Code, Codex, OpenCode) | `scripts/build_portable.py --sinh-main` (`build_portable.py:798-810`) | `refs/heads/main` | 215 tệp | **0 binary** (`plugins/`, `tools/`, `hooks/rust/**` bị lọc bỏ ở `build_portable.py:69,647-648`) | `len(paths - approved_paths) <= 161` — hiện **161/161 (`0` headroom)** (`tests/test_build_portable.py:710-713`) |
| **Nhánh `release/antigravity`** (AGY native plugin) | `tools/build_agy_plugin.py` → `scripts/build_portable.py --sinh-release-agy` (`build_portable.py:738-758,827-848`) | `refs/heads/release/antigravity` | 287 tệp trên đĩa (220 tệp theo git `ls-tree`) | **3/4 binary** trong `bin/` (`chmod 100755`), tổng 6,50 MB / 12,53 MB toàn gói (**51,9%**) | `agy plugin validate --strict --json`, `verify_binary_magic` (`tests/test_agy_plugin_validate.py:28-41,170-247`) |
| **Gói cục bộ `--sinh-agy`** (legacy) | `scripts/build_portable.py --sinh-agy` (`build_portable.py:249-257,500-632`) | `~/.gemini/config/plugins/tdq-workflow` | Bản sinh tại máy | **0 binary** (chỉ chép 3 hook Python `agy_pretooluse_gate.py`, `read_gate.py`, `agy_stop_gate.py`) | `tests/test_build_portable.py:254-389` |

- **Hệ quả tức thì đối với ngân sách `main` (`Verified`, `[EV-A4-06]`):** Tại commit HEAD (8.094 tệp), `main` giữ 215 tệp, trừ `APPROVED_RUNTIME_MODULES` (28 module) và `APPROVED_RELEASE_DOCS` (26 tệp) còn đúng **161 tệp** — bằng khít trần `161` tại `tests/test_build_portable.py:712`. Bất kỳ đề xuất nào đưa binary Rust hoặc wrapper mới lên nhánh `main` (để tăng tốc hook cho Claude Code) đều **bắt buộc** khai báo tường minh vào danh sách phê duyệt hoặc nâng cấu trúc ngân sách `bin/` riêng.

### 1.2. Hiện trạng thư mục `plugins/tdq-workflow-agy/bin/` & Phân tích section PE/ELF

Đo trực tiếp kích thước trên đĩa tại `plugins/tdq-workflow-agy/bin/` và đọc cấu trúc header PE/ELF (`Verified`, `[EV-A4-03]`, `[EV-A4-04]`):

| Tệp binary | Target CI (`build-rust-hooks.yml`) | Trạng thái trên đĩa | Kích thước (bytes / MiB) | Phân bố section chính | Commit cập nhật cuối |
|---|---|---|---:|---|---|
| `tdq-dispatch.exe` | `x86_64-pc-windows-msvc` | Có mặt | 2.135.552 B (2,037 MiB) | `.text` 1,51 MB (70,8%) · `.rdata` 579 KB (27,1%) · `.pdata` 24 KB · `.reloc` 16 KB | `a60bf9d0` (2026-11-28) |
| `tdq-dispatch-linux-x86_64` | `x86_64-unknown-linux-musl` | Có mặt (**LỖI THỜI**) | 2.472.088 B (2,358 MiB) | `.text` 1,58 MB (63,9%) · `.rodata` 381 KB (15,4%) · `.rela.dyn` 200 KB (8,1%) · `.data.rel.ro` 156 KB (6,3%) | `49ab7f21` (2026-11-22) |
| `tdq-dispatch-darwin-arm64` | `aarch64-apple-darwin` | Có mặt (**LỖI THỜI**) | 1.895.696 B (1,808 MiB) | Mach-O ARM64 stripped | `49ab7f21` (2026-11-22) |
| `tdq-dispatch-darwin-x64` | `x86_64-apple-darwin` | **VẮNG MẶT (0 commit)** | 0 B (ước ~2,0 MiB nếu build) | Chưa từng được commit vào repo | Không tồn tại |
| **Tổng `bin/` hiện tại** | **3/4 nền tảng** | **Thiếu Intel Mac** | **6.503.336 B (6,202 MiB)** | Chiếm **51,9%** tổng 12.534.523 B của `plugins/tdq-workflow-agy/` | 32 commit chạm `bin/` |

### 1.3. Ba lỗ hổng vận hành & bảo mật đang tồn tại trong CI/Packaging (`Verified`)

1. **Lệch phiên bản chéo OS âm thầm (Cross-OS Binary Skew — rủi ro bảo mật cao, `[EV-A4-03]`):**
   - Từ sau commit `49ab7f21` (2026-11-22) đến `HEAD` (`a60bf9d0`, 2026-11-28), mã nguồn `hooks/rust/tdq-dispatch/src/` (15 tệp, 7.815 LOC) đã có thêm **9 commit lớn** gồm: `setupfully` resume (`43a5dcc5`), lease TTL cleanup (`cf06912a`), P0 MCP quarantine + circuit breaker (`f2616846`), chặn bypass shell nối chuỗi (`e5bf0171`), sửa parse MCP sớm (`80ce4f69`), P0 unlock + live telemetry budget (`d32b911b`), P1 zero-downgrade guard (`35769943`), 8 embedded domain packs + `append_*` MCP + CCR secret redaction (`f430f6ac`), và bản vá ReDoS/MCP baseline (`a60bf9d0`).
   - Toàn bộ 9 bản vá này **chỉ có mặt trong `tdq-dispatch.exe` (Windows)**; hai bản `tdq-dispatch-linux-x86_64` và `tdq-dispatch-darwin-arm64` đều đang cũ 9 commit.
   - Nguyên nhân gốc nằm ở `tools/build_agy_plugin.py:121-224`: `_resolve_binary_source` chỉ kiểm 4 byte magic header (`MZ` / `\x7fELF` / Mach-O) qua `verify_binary_magic` (`build_agy_plugin.py:65-80`) rồi âm thầm chép lại binary cũ trong `existing_output_bin` mà **không đối chiếu version hay source-hash**. Nhờ vậy `tests/test_agy_plugin_validate.py:170-247` vẫn PASS xanh dù Linux/macOS đang chạy luật bảo mật của 6 ngày trước.
2. **Đứt gãy quy trình CI 4 nền tảng (`[EV-A4-01]`, `[EV-A4-02]`):**
   - `.github/workflows/build-rust-hooks.yml:1-62` khai báo đủ 4 target nhưng **không có bước cache Cargo** (mỗi lần push biên dịch lại toàn bộ 25 crate phụ thuộc từ đầu), chỉ dừng ở `actions/upload-artifact@v4` (phải tải tay về `hooks/rust/tdq-dispatch/prebuilt/` — thư mục này hiện không tồn tại trên đĩa), và job `x86_64-apple-darwin` trên `macos-latest` chạy `cargo test` bản ARM64 native thay vì xác minh bản x64.
   - `.github/workflows/test.yml:13-44` (bị khóa khuôn bởi `tests/test_ci_matrix.py:18-72`) chạy `python -m unittest discover tests` trên 3 OS × 2 bản Python (`3.11`, `3.13`) và cấm `pip install` → bộ Golden Parity Suite dùng `pytest` (`tests/test_rust_dispatch_parity.py`, 1.422 LOC, phủ 23/23 `all_agy_codes` × 6 sự kiện, `[EV-A4-07]`) **không chạy tự động trên CI Linux/macOS**.
   - Trên Intel Mac (`darwin:x64`), `plugins/tdq-workflow-agy/scripts/tdq_hook_launcher.mjs:7-12,98-118` (`[EV-A4-04]`) tìm `tdq-dispatch-darwin-x64` nhưng tệp không tồn tại (`tools/build_agy_plugin.py:38-40` để ở `_OPTIONAL_BINARY_TARGETS`), nên máy Intel Mac luôn rơi về nhánh Python fallback.
3. **Phình lịch sử kho Git do commit trực tiếp binary (`Verified`):**
   - Trong 1.182 commit của repo, đã có **32 commit** sửa tệp trong `plugins/tdq-workflow-agy/bin/`, tạo ra **45 binary blob** tổng cộng **87,16 MiB chưa nén / 9,76 MiB nén trong `.git` pack** (trên tổng 163,17 MiB `.git` pack). Nếu tăng gấp đôi số binary mà vẫn commit trực tiếp mỗi lần sửa code, tốc độ phình repo sẽ nhân đôi theo cấp số nhân.

---

## 2. So sánh kiến trúc đóng gói: Phương án A vs Phương án B

Bối cảnh ràng buộc đã chốt với người dùng (`spec §5`): **không áp trần cứng 4 MB/binary**, nhưng phải báo cáo trung thực dung lượng, độ trễ nạp/cold-start, chi phí CI 4 nền tảng và khả năng bảo trì song song 2 host. Các ngưỡng độ trễ hook đang bị khóa cứng tại `tests/test_rust_latency_benchmark.py:214-218` (`hot_direct <= 25,0 ms`, `hot_shell <= 32,0 ms`, `weighted_ms <= 40,0 ms`, `[EV-A4-08]`).

- **Phương án A — Một Multi-call Binary thống nhất (`tdq-dispatch`)**: giữ nguyên cú pháp cũ `tdq-dispatch --event <Event>` cho tầng hook (tương thích ngược 100%), bổ sung subcommand rõ ràng như `tdq-dispatch state-get`, `tdq-dispatch next`, `tdq-dispatch domains`, `tdq-dispatch mcp-policy`, `tdq-dispatch lint`, `tdq-dispatch i18n`, `tdq-dispatch ccr`, `tdq-dispatch timing`, `tdq-dispatch transcript` (không dùng cơ chế symlink `argv[0]` vì trên Windows `core.symlinks=false` mặc định và `shutil.copy2` không bảo toàn symlink khi thiếu quyền admin/Developer Mode).
- **Phương án B — Cargo Workspace (`tdq-core`) + 2 Binary tách biệt (`tdq-dispatch` + `tdq-cli`)**: `tdq-core` chứa chung schema `state.json`, `protocol`, `lock`, `storage`, `mcp_policy`, `domains`; `tdq-dispatch` chỉ giữ nhánh hook siêu gọn; `tdq-cli` đóng gói các lệnh quét/lint/timing/index/AST nặng.

### 2.1. Bảng đối chiếu 6 tiêu chí định lượng

| # | Tiêu chí | Phương án A: 1 Multi-call Binary (`tdq-dispatch` + subcommands) | Phương án B: Cargo Workspace (`tdq-core` + `tdq-dispatch` + `tdq-cli`) | Ghi chú & nhãn tin cậy |
|---|---|---|---|---|
| **1** | **Cold-start & Page-fault tầng Hook (Win/Mac/Linux)** | OS dùng `mmap`/demand-paging chỉ nạp các trang 4 KB được thực thi. Khi chỉ bổ sung CLI nhẹ dùng chung 4 crate sẵn có (`serde`, `serde_json`, `regex`, `sha2` + `ignore`/`lexopt`), binary tăng nhẹ ~2,1 → **2,4–3,2 MB**: tác động page-fault < 0,3 ms. **Rủi ro:** nếu nhồi crate nặng (`tree-sitter` grammars +4–12 MB hoặc `clap` +1–3 MB), `.rela.dyn` (đã 200 KB trên Linux musl) và thời gian Windows Defender/macOS AMFI băm toàn tệp sẽ phình theo kích thước file, đe dọa ngưỡng `hot_direct <= 25 ms`. | `tdq-dispatch` bị cô lập hoàn toàn khỏi dependency CLI nặng: kích thước cố định ~2,0–2,5 MB, `.rela.dyn` và thời gian quét Defender/AMFI của hook giữ ở mức tối thiểu bất kể `tdq-cli` phình tới 8–15 MB. | Cấu trúc PE/ELF & ngưỡng benchmark: `Verified` (`[EV-A4-08]`); tác động Defender/crate mới: `Inferred`. |
| **2** | **Tổng dung lượng repo & gói phát hành (nhân hệ số 4 OS)** | **4 tệp binary** (Win/Linux/Mac-arm64/Mac-x64). Ước lượng Giỏ 1–2: **~2,4–3,2 MB/tệp → tổng ~9,6–12,8 MB** (tăng ~1,1–4,3 MB so với mức 4 OS chuẩn hiện tại ~8,5 MB). Không nhân đôi phần lõi `std` + `serde_json` + `regex` (~1,5–1,9 MB/binary). | **8 tệp binary** (4 × `tdq-dispatch` + 4 × `tdq-cli`). Do liên kết tĩnh lặp lại `std` + `serde_json` + `regex` ở cả 2 binary: Giỏ 1–2 tốn **~18–23 MB** (4 × 2,1 MB + 4 × 2,5–3,5 MB) — **nặng gấp ~1,8–2,0× Phương án A** cho cùng tính năng; nếu thêm `tree-sitter` lên tới **32–56 MB**. | Đo hiện trạng 3 OS = 6,50 MB (`Verified`); ước lượng mở rộng (`Inferred`). |
| **3** | **Thời gian build CI & Độ phức tạp workflow (4 OS)** | 1 bước `cargo build --release --locked` / target, 1 lần chạy thin-LTO + link, **4 artifact**. Khi bổ sung `Swatinem/rust-cache`, build gia tăng nhanh (~20–45 giây/OS). Sửa hook không bắt buộc đồng bộ cặp artifact thứ 2. | 2 lần chạy LTO + link (`--bins` hoặc 2 crate binary) → tốn thêm ~35–60% thời gian link ở mỗi runner CI; **8 artifact** phải tải, kiểm `verify_binary_magic`, kiểm version-hash và đồng bộ `bin/`. Nhân đôi nguy cơ **Cross-OS Skew** đã phát hiện ở §1.3 nếu chưa tự động hóa CI release. | Workflow hiện tại (`Verified`, `[EV-A4-01]`); biên độ thời gian link (`Inferred`). |
| **4** | **Chia sẻ mã nguồn (`protocol`, `state`, `lock`, `config`)** | Chia sẻ tự nhiên 100% trong cùng crate/workspace (không cần ranh giới FFI/IPC); `tdq-dispatch` dùng thẳng `storage.rs`, `lock.rs` (`File::try_lock`), `protocol.rs`, 8 embedded domain packs và `mcp_policy`. | Chia sẻ tốt **nhưng** đòi hỏi bước refactor trích tách `crates/tdq-core` riêng trước khi xây binary thứ 2 để tránh nhân bản logic giữa `tdq-dispatch` và `tdq-cli`. | `hooks/rust/tdq-dispatch/src/lib.rs:1-21` (`Verified`). |
| **5** | **Đóng gói Portable & Fallback cho AGY + Claude Code** | Chỉ 1 tên binary cần tra cứu trong `tdq_hook_launcher.mjs`, `tools/build_agy_plugin.py`, `tools/install_agy_plugin.py` và wrapper Python CLI fallback. Nếu mở rộng sang nhánh `main` cho Claude Code, chỉ chiếm **4 slot tệp** (hoặc tải theo OS từ GitHub Release). | Phải nhân đôi bảng ánh xạ target trong launcher, `_BINARY_TARGETS` trong `build_agy_plugin.py`, `_prepare_unix_binary` trong `install_agy_plugin.py` (`install_agy_plugin.py:89-102`), và tốn **8 slot tệp** nếu đóng gói trực tiếp vào `main`. | `build_agy_plugin.py:33-40`, `install_agy_plugin.py:69-145` (`Verified`). |
| **6** | **Ergonomics cho Skill/Agent (`skills/` chỉ gọi tên lệnh)** | Agent hoặc wrapper Python gọi `tdq-dispatch lint ...` hoặc Python shim mỏng (`scripts/doc_lint.py` tự `exec` sang `bin/tdq-dispatch lint` nếu binary khớp version, rơi về Python nếu thiếu) → **0 thay đổi** văn bản trong `skills/` và bảo toàn bất biến `docs/kien-truc.md:23-24`. Tên `tdq-dispatch` hơi thiên về "hook" nếu lộ thẳng cho người dùng, khắc phục bằng Python shim hoặc đặt alias CLI `tdq`. | Tên `tdq-cli <subcmd>` rõ nghĩa trực tiếp hơn nếu lộ ra trong tài liệu skill; nhưng với mô hình Python shim tự ủy quyền (transparent acceleration), người dùng và `skills/` không thấy khác biệt giữa A và B. | `docs/kien-truc.md:23-24` (`Verified`, `[EV-A4-11]`). |

### 2.2. Khuyến nghị kiến trúc: "Workspace Multi-call theo giai đoạn" (Kết hợp ưu điểm A + đường thoát B)

1. **Thiết kế chuẩn cho Giỏ 1 & Giỏ 2 → Chọn Phương án A trên nền Cargo Workspace (`crates/tdq-core` + `crates/tdq-dispatch`):**
   - Tách logic dùng chung (`state` read-only, `lock`, `mcp_policy`, `domains`, `ccr`, `protocol`) vào library crate nội bộ `tdq-core`, nhưng **chỉ phát hành 1 multi-call binary duy nhất `tdq-dispatch`** (4 tệp/4 OS) dùng phân nhánh subcommand tường minh (`--event <E>` giữ nguyên cho hook; `cli <subcmd>` cho tầng CLI tăng tốc).
   - **Lý do định lượng:** Tiết kiệm ~8–10 MB dung lượng đóng gói (tránh lặp 4× bộ `std` + `serde_json` + `regex`), giảm một nửa số artifact CI và diện tích lỗi lệch phiên bản chéo OS, đồng thời vẫn giữ nguyên cấu trúc module sạch để tách `tdq-cli` trong 1 buổi mà không phải viết lại code.
   - **Lớp gọi minh bạch (Transparent Python Shim):** Giữ nguyên các điểm vào `scripts/*.py` mà `skills/` đang gọi; khi binary tồn tại và khớp mã phiên bản/hash, script Python (hoặc lệnh trực tiếp ở các bước nóng như `tdq_state.py get`) có thể ủy quyền sang Rust, còn nếu thiếu binary hoặc có `TDQ_RUST_CLI=0` thì chạy Python gốc 100% — bảo toàn tuyệt đối zero-toolchain fallback cho cả Antigravity lẫn Claude Code.
2. **Ngưỡng kích hoạt chuyển sang Phương án B (Tách `crates/tdq-cli` ở Giỏ 3):**
   - CHỈ tách thêm binary thứ 2 `tdq-cli` khi và chỉ khi có ít nhất 1 trong 3 điều kiện: (a) đưa thư viện C/grammar nặng như `tree-sitter` (+4–12 MB) vào build, (b) kích thước `tdq-dispatch` vượt ~6 MB làm `.rela.dyn` hoặc cold-start hook tiến gần trần `hot_direct <= 25 ms`, hoặc (c) cần chuỗi biên dịch C/LLVM khác biệt không an toàn cho target `x86_64-unknown-linux-musl`.
3. **Điều kiện tiên quyết về CI & Phân phối phải làm TRƯỚC khi thêm tính năng Rust mới:**
   - Thêm `Swatinem/rust-cache@v2` vào `.github/workflows/build-rust-hooks.yml`.
   - Khóa kiểm chứng nguồn tại `tools/build_agy_plugin.py`: nhúng `git_sha` / `CARGO_PKG_VERSION` vào cờ `tdq-dispatch --version` và bắt buộc 4/4 binary (gồm cả `tdq-dispatch-darwin-x64`) phải cùng version/hash trước khi đóng gói — **chấm dứt triệt để lỗi lệch 9 commit giữa Windows với Linux/macOS**.
   - Bổ sung job `pytest tests/test_rust_dispatch_parity.py` chạy trực tiếp trên artifact vừa biên dịch ở cả 3 OS trong `build-rust-hooks.yml`.
   - Đánh giá chuyển lưu trữ binary phát hành từ commit trực tiếp vào Git (đã tốn 87,16 MiB blob) sang **GitHub Release assets + bảng `SHA256SUMS`** (tải tự động lúc `install` / đóng gói `release/antigravity`) để giữ nhánh `dev` nhẹ bền vững.

---

## 3. Đánh giá hệ sinh thái Crate Rust cho TDQ-Workflow

Môi trường hiện tại đang dùng `rustc 1.99.0` / `cargo 1.99.0` với `Cargo.toml` siêu tinh gọn: chỉ **4 dependency trực tiếp** (`serde`, `serde_json`, `regex`, `sha2`) → **25 external crates** trong `Cargo.lock` (`[EV-A4-09]`, `[EV-A4-10]`).

| Nhóm | Crate / API | Trạng thái trong `Cargo.lock` | Tác động dung lượng & CI | Phán quyết cho TDQ | Lý do kỹ thuật cụ thể |
|---|---|---|---|---|---|
| **Chuẩn Rust `std` (0 dep)** | `std::sync::OnceLock` | Có sẵn (`std`, 0 dep) | +0 KB · +0s CI | **BẮT BUỘC DÙNG** | Loại bỏ mọi lần biên dịch lại `Regex::new` trên hot-path (thay thế hoàn toàn `once_cell`/`lazy_static`). |
| **Chuẩn Rust `std` (0 dep)** | `std::fs::File::try_lock()` | Đang dùng tại `src/lock.rs:69` | +0 KB · +0s CI | **GIỮ NGUYÊN (KHÔNG thêm `fs2`/`fs4`)** | Đã chứng minh tương thích NTFS `.lock` anchor với Python `msvcrt.locking()` và 20 tiến trình song song (`tests/test_rust_lock_safety.py:14-78`, `[EV-A4-10]`). |
| **Lõi đang dùng** | `serde` + `serde_json` + `sha2` | `serde@1.0.229`, `serde_json@1.0.154`, `sha2@0.10.9` | Đã trả chi phí | **GIỮ NGUYÊN** | Phủ toàn bộ parse `state.json`, JSONL transcript/turn, MCP policy, hash SHA256 spec/plan/CCR. |
| **Tìm chuỗi / Regex** | `regex` vs `regex-lite` | `regex@1.13.2` đang dùng | Giữ `regex` ~400–600 KB (đã nằm trong 2,1 MB hiện tại) | **GIỮ `regex`, KHÔNG hạ xuống `regex-lite`** | TDQ xử lý văn bản tiếng Việt UTF-8 (3-byte, case-folding, `\p{...}` ở `i18n_check`, `doc_lint`, `git_grants`) và cần tốc độ DFA/prefilter của `regex`; `regex-lite` bỏ Unicode case-folding và chạy chậm hơn đáng kể trong khi trần 4 MB đã được gỡ. |
| **Tìm chuỗi nhanh** | `memchr` + `aho-corasick` | **ĐÃ CÓ SẴN** (`memchr@2.8.3`, `aho-corasick@1.1.5` ở `Cargo.lock:5-12,80-85`) | **+0 crate mới** · ~0–20 KB | **ƯU TIÊN KHAI THÁC** | Đã là transitive dep của `regex`; gọi trực tiếp cho bộ lọc chuỗi nhiều mẫu (`doc_lint`, `tdq_ccr` secret redaction, quét từ khóa `skills/`) nhanh gấp nhiều lần vòng lặp regex rời. |
| **CLI parser** | `lexopt` hoặc `pico-args` vs `clap` | Chưa có | `lexopt`/`pico-args`: **0 dep, ~5–15 KB** · `clap` derive: **+1–3 MB** + proc-macro build chậm | **CHỌN `lexopt` (hoặc parser tay mở rộng từ `main.rs:25-38`)** | CLI TDQ là công cụ nội bộ do agent/shim gọi, số cờ gọn. Dùng `lexopt` đạt chuẩn POSIX/GNU chính xác mà không gánh proc-macro và 1–3 MB của `clap`. |
| **Duyệt thư mục** | `walkdir` / `ignore` | Chưa có | `walkdir` ~30–60 KB · `ignore` ~100–180 KB (tái dùng `regex`/`memchr`) | **DÙNG `ignore` (cho Giỏ 2)** | `ignore` (của BurntSushi/ripgrep) tôn trọng `.gitignore`, lọc thư mục rác (`node_modules`, `.git`, `.venv`) chuẩn xác và có sẵn `WalkParallel` cho `doc_lint`, `i18n_check`, `tdq_meta_gate`. |
| **Song song hóa** | `rayon` | Chưa có | ~200–350 KB, ~10 crate nhỏ | **CHỈ THÊM KHI CÓ CHỨNG CỨ** | Repo TDQ hiện có ~200–500 tệp nguồn/docs cần quét (trừ `docs/tdq` cũ); nhiều lệnh quét dưới 10 ms ở đơn luồng với `memchr`/`ignore`. Chỉ thêm `rayon` nếu benchmark thực vượt 50 ms ở đơn luồng. |
| **Phân tích AST** | `tree-sitter` + grammars C | Chưa có | **+4–12 MB**, đòi hỏi toolchain C (`musl-gcc`/MSVC/Clang) trên 4 OS | **LOẠI Ở GIỎ 1–2; CHỈ XÉT Ở GIỎ 3 + TÁCH `tdq-cli`** | Phá vỡ tính thuần-Rust dễ cross-compile trên `x86_64-unknown-linux-musl` (`build-rust-hooks.yml:26,42-44`) và trùng lặp công việc với `agent-lsp` / `graphify` / Python `ast` stdlib. ROI rất thấp so với chi phí CI. |

---

## 4. Ranh giới giữ lại ở Python — Kiểm chứng Giả thuyết H4

### 4.1. Tiêu chuẩn định lượng để giữ mã ở Python

Đối chiếu bất biến kiến trúc tại `docs/kien-truc.md:19-30,110-118` (`[EV-A4-11]`) cùng thống kê thực tế toàn bộ **82 tệp `scripts/*.py` (tổng 57.383 LOC)** và lịch sử **1.182 commit** trên nhánh hiện tại, một script/subsystem **PHẢI GIỮ LẠI Ở PYTHON** khi thỏa ít nhất 2 trong 4 tiêu chí sau:

1. **Tần suất thay đổi luật nghiệp vụ rất cao (high churn):** nhiều commit sửa quy trình/schema, dễ phát sinh `parity drift` khi phải bảo trì đồng thời 2 bản Rust + Python (bằng chứng thực tế: riêng tầng hook đã cần 3 vòng bảo mật QC1–QC3 và 1.422 LOC test đối xứng tại `tests/test_rust_dispatch_parity.py` để giữ 2 bản khớp nhau).
2. **Bị khóa bởi bất biến kiến trúc đơn chủ ghi:** chỉ `scripts/tdq_state.py` được quyền ghi `docs/tdq/state.json` và tái sinh `STATE.md` (`docs/kien-truc.md:25`).
3. **Bản chất I/O-bound / Subprocess-bound / Network-bound:** phần lớn thời gian nằm ở tiến trình con (`git`, `pytest`, `agy`, `agent-lsp`, `claude`, HTTP API) nên viết lại bằng Rust gần như không rút ngắn tổng thời gian chờ.
4. **Phụ thuộc sâu vào Python stdlib `ast` hoặc sinh tài liệu/template HTML/Markdown giàu chữ tiếng Việt:** chi phí viết lại lớn nhưng chạy rất ít lần mỗi request (1–2 lần/request hoặc dev-only).

### 4.2. Danh sách 13 script / subsystem PHẢI GIỮ LẠI Ở PYTHON (`Verified`, `[EV-A4-12]`, `[EV-A4-13]`)

| # | Script / Subsystem | LOC (đĩa) | Số commit (toàn lịch sử / 50 commit cuối) | Vai trò cốt lõi (đọc trực tiếp trên đĩa) | Lý do bắt buộc giữ lại ở Python & Rủi ro nếu chuyển Rust |
|---|---|---:|---:|---|---|
| **1** | `scripts/tdq_state.py` **(nhánh ghi: `init`, `set`, `approve`, `pause`, `resume`, `lech`, `escalate-to-build`, `hotfix`, `reset`, `reset-breaker`)** | 3.800 | **78** / 3 | Máy trạng thái trung tâm & tái sinh `STATE.md` (`tdq_state.py:1-13,3594-3797`). | **Hạng #1 LOC và #1 churn toàn repo.** Bất biến `docs/kien-truc.md:25` quy định chỉ `tdq_state.py` được ghi `state.json`. Chứa dày đặc luật kiểm cổng (R14/R15, `downgrade_locked`, `domain_id`, `work_kind`, `muc_qc`, `lsp_bo_qua`). Chỉ tách **đọc nhanh (`get`, `next` read-only)** sang Rust; 100% write transitions phải ở Python. |
| **2** | `scripts/tdq_setup.py` | 3.230 | **44** / 7 | Cài đặt 8 bậc công cụ tìm kiếm, sửa `~/.claude.json`, đăng ký MCP Codex, `--nen` nền (`tdq_setup.py:1-30`). | **Hạng #2 churn (7 lần đổi trong 50 commit gần nhất).** 99% là gọi tiến trình ngoài (`winget`/`uv`/`npm`/`curl`/`agent-lsp`), khóa `TDQ_KHONG_CHAM_MAY=1` và xử lý đặc thù OS. Chuyển Rust tốn công bảo trì cực lớn mà tốc độ không đổi vì bị nghẽn mạng/installer. |
| **3** | `scripts/tdq_team.py` | 3.316 | **25** / 5 | Điều phối subagent: `assign`, `audit`, `wave`, `open`, `sweep`, `check`, `merge`, `clean`, `simulate`, `evidence` (`tdq_team.py:1-38`). | **Hạng #2 LOC, churn cao.** Bị nghẽn bởi `git worktree` / `git merge-tree` (timeout 120s) và luật chia đợt/file nóng thay đổi theo từng nâng cấp workflow. |
| **4** | `scripts/tdq_archify.py` (+ cụm `archify_artifacts`, `archify_portal`, `archify_model`, `archify_delivery` = **6.118 LOC**) | 2.100 | 8 / 3 | Sinh/gắn kết HTML tương tác Archify, SVG/Mermaid, loopback server, kiểm binding (`tdq_archify.py:1-50`). | Sinh HTML/CSS/JS template phức tạp và chạy 1–2 lần/request (chủ yếu ở `spec`/`report`). Viết template HTML bằng Rust cứng nhắc, khó bảo trì UI, ROI gần bằng 0. |
| **5** | `scripts/tdq_eval.py` | 1.922 | 7 / 0 | Bộ đo tuân thủ A/B chạy `claude -p --plugin-dir` trong git worktree tạm (`tdq_eval.py:1-19`). | **Dev-only** (`RELEASE_EXCLUDE_SCRIPTS` ở `build_portable.py:80`), không ship tới người dùng; thời gian chạy hàng chục phút phụ thuộc 100% vào LLM API. |
| **6** | `scripts/tdq_test.py` | 1.836 | **15** / 1 | Tính bán kính ảnh hưởng (`vung-cham`) bằng Python `ast`, điều phối chạy `pytest`/`unittest` (`tdq_test.py:1-40`). | Dựa sâu vào `ast.walk` của chính Python để lần theo biến cục bộ, hàm bao đóng và import bắc cầu (`docs/kien-truc.md:72-73`); phần tốn thời gian nhất là chạy `pytest` con (hàng chục giây). |
| **7** | `scripts/tdq_simulate_verify.py` | 1.372 | 3 / 3 | Bộ kiểm thử giả lập 6 tầng T1–T6 cho Antigravity sau cài đặt (`tdq_simulate_verify.py:1-19`). | Điều phối tiến trình con (`agy`, `node`, pipe JSON-RPC `lsp`/`caveman`, `rtk`, `archify_delivery`), chỉ chạy lúc setup/verify, hay đổi cùng giao thức host. |
| **8** | `scripts/tdq_plan_scaffold.py` | 1.175 | 2 / 1 | Khung tĩnh phân tích AST Python + sinh thẻ công việc tiếng Việt & kiểm wave (`tdq_plan_scaffold.py:1-29`). | Kết hợp Python `ast` + template Markdown tiếng Việt, chỉ chạy 1 lần ở pha `plan`. |
| **9** | `scripts/rtk_integration.py` | 1.049 | 3 / 0 | Probe phiên bản, tải phát hành GitHub + kiểm SHA256 cài `rtk`/`rg`, vá TOML (`rtk_integration.py:1-33`). | I/O mạng GitHub API + đặc thù đóng gói cài đặt từng OS; chạy rất hiếm (khi setup). |
| **10** | `scripts/tdq_lsp.py` | 1.021 | **19** / 2 | Chẩn đoán 8 bậc `agent-lsp`, gọi `doctor`, sinh kịch bản MCP rung 8, smoke 3 tầng (`tdq_lsp.py:1-40`). | **Churn rất cao (19 commit).** 100% bị nghẽn bởi `agent-lsp doctor`, khởi động language server (pyright/rust-analyzer) và `graphify` — Rust không làm language server chạy nhanh hơn. |
| **11** | `scripts/build_portable.py` | 930 | **23** / 4 | Sinh layout AGY cục bộ, viết lại `hooks/hooks.json`, xuất bản nhánh `main` & `release/antigravity` bằng Git plumbing (`build_portable.py:1-21`). | **Hạng #5 churn (23 commit).** Gọi chuỗi `git ls-tree`/`update-index`/`write-tree`/`commit-tree` và Python `ast` kiểm bao đóng import (`tinh_bao_dong_import`, dòng 657-698); chỉ chạy lúc release. |
| **12** | `scripts/tdq_checkportable.py` | 747 | **12** / 1 | Kiểm SHA256 `manifest.json` tại máy đích, tự vá `.mcp.json` / `.claude/settings.json` / Codex trust (`tdq_checkportable.py:1-27`). | Chạy 1 lần khi cài bundle trên máy đích; chia sẻ hằng số trực tiếp với `build_portable.py:39` để tránh drift. |
| **13** | `scripts/tdq_paperclip_bridge.py` | 540 | 1 / 0 | Cầu nối HTTP 1 chiều Paperclip (`status`/`pull`/`push-report`, mặc định tắt `enabled=false`, `tdq_paperclip_bridge.py:1-14`). | 100% mạng `urllib` + gọi `tdq_state.py` con; viết bằng Rust sẽ phải kéo thêm stack HTTP/TLS (`reqwest`/`rustls` +2–4 MB) cho một tính năng opt-in hiếm chạy. |

**Tổng kết định lượng ranh giới Python (H4 được XÁC NHẬN mạnh mẽ):**
- Riêng **13 script lõi trên chiếm 23.038 LOC (~40,15% tổng 57.383 LOC của 82 script `scripts/*.py`)** — và nếu gộp thêm 4 module phụ trợ của cụm Archify (`archify_artifacts/portal/model/delivery`, +4.018 LOC) cùng các script ít chạy/dev-only khác (`canvas_*`, `tdq_codex.py`, `tdq_vision_diff.py`, `tdq_setup_state.py`), **hơn 55% khối lượng mã tầng CLI nên ở lại Python vĩnh viễn**.
- Giữ nhóm này ở Python giúp loại bỏ **78+44+25+23+19+15+12 = 216 lượt thay đổi lịch sử** khỏi gánh nặng đồng bộ song song 2 ngôn ngữ (parity drift), tập trung 100% nguồn lực Rust vào ~10–15% bề mặt thực thi nhưng chiếm phần lớn độ trễ cộng dồn (tầng hook + đọc state nóng + quét/lint/timing/transcript CPU-bound).

---

## 5. Phản biện rủi ro (`QC-I3`) & Tóm tắt độ tin cậy (`QC-I4`)

- **Phản biện 1 (Chống thiên kiến Phương án A):** Nếu đội ngũ không giữ kỷ luật `Cargo.toml` và dần thêm `clap` + `reqwest` + `tree-sitter` vào `tdq-dispatch`, lợi thế của Phương án A sẽ phản tác dụng — làm chậm cold-start hook và hỏng ngân sách `hot_direct <= 25 ms`. *Biện pháp khóa cứng:* thêm một bài kiểm tra CI tự động khóa danh sách crate trực tiếp của `tdq-dispatch` và chạy `test_rust_latency_benchmark.py` trên mỗi PR chạm `hooks/rust/`.
- **Phản biện 2 (Chống bỏ sót Claude Code):** Nhánh `main` hiện có `0` slot headroom trên trần `161` tệp (`tests/test_build_portable.py:712`) và không mang binary Rust. Nếu chỉ tối ưu trong `plugins/tdq-workflow-agy/bin/` mà không thiết kế cơ chế phân phối binary (qua GitHub Release installer hoặc mở ngân sách `bin/` cho `main`), người dùng host Claude Code sẽ không nhận được lợi ích giảm độ trễ hook.
- **Phản biện 3 (Chống hiểu nhầm ranh giới `tdq_state.py`):** Giữ toàn bộ write transitions của `tdq_state.py` ở Python nhưng tăng tốc `get`/`next` bằng Rust có thể gây lệch nếu `schema_version` tăng hoặc `load(..., heal=True)` có logic tự vá (`tdq_state.py:507`). *Biện pháp khóa cứng:* nhánh đọc nhanh Rust chỉ phục vụ khi `schema_version == 6` và `state.json` sạch; gặp schema lạ hoặc file hỏng lập tức trả về ủy quyền Python `tdq_state.py` (fail-safe).
- **Nhãn tin cậy (`QC-I4`):**
  - `Verified`: Toàn bộ kích thước binary trên đĩa, cấu trúc PE/ELF, số lượng crate `Cargo.lock` (25), 9 commit cross-OS skew, 0 commit `darwin-x64`, 87,16 MiB git blob, ngân sách `161/161` trên `main`, số LOC và git churn của 82 script Python, và mọi dẫn chứng `file:line` trong `axis4-packaging.ev.jsonl`.
  - `Inferred`: Ước lượng dung lượng sau khi thêm CLI subcommand (~2,4–3,2 MB ở A vs ~18–23 MB ở B cho 4 OS), tác động quét Windows Defender/AMFI ở binary > 10 MB, và biên độ thời gian link CI với `Swatinem/rust-cache` (cần đo thực nghiệm khi mở request `build`).
