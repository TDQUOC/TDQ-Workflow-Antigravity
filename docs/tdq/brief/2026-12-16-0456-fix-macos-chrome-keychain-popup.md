# BRIEF — Chặn hộp thoại macOS Chrome Keychain -25307 trong môi trường cô lập

> **Tóm tắt dễ hiểu:** Khi chạy bộ kiểm thử tự động hoặc dựng sơ đồ trên máy Mac trong thư mục người dùng tách biệt, trình duyệt ngầm mở lên bị thiếu kho khóa mặc định và làm bật hộp thoại hỏi mật khẩu chuỗi khóa. Đợt sửa này bổ sung vỏ bọc gắn cờ chuỗi khóa giả lập ngay trong kho mã, đồng thời đồng bộ công cụ khởi chạy và bản cài tại máy.

## Nguyên văn

- Yêu cầu người dùng: kiểm tra và sửa dứt điểm lỗi macOS Chrome Keychain `-25307 (errSecNoDefaultKeychain)` / hộp thoại `SecurityAgent` ("Không thể tìm thấy chuỗi khóa để lưu trữ 'Chrome'") khi chạy kiểm thử cô lập, Archify `visual-check.mjs` và khởi chạy trình duyệt qua `tdq_devtool_mcp.py`.
- Bằng chứng gốc từ ảnh chụp chẩn đoán trên máy:
  1. `scripts/tdq_test_process.py` (`_private_environment()`) gán `HOME` sang `<TDQ_TEST_JOB_ROOT>/workers/<worker>/home` (không có `Library/Keychains/login.keychain-db`) và symlink `~/.local/share/archify` để chạy được Archify thật.
  2. `~/.local/share/archify/archify/bin/visual-check.mjs` (`chromeVisualBrowserArgs()`) mở Google Chrome `--headless=new` mà thiếu `--use-mock-keychain` và `--password-store=basic`, khiến `SecItemAdd` lỗi `-25307` và kích hoạt popup `SecurityAgent`.
  3. `scripts/tdq_devtool_mcp.py` (`_chrome_launch_args()`) chưa gắn 2 cờ tương tự (khác với `chrome-devtools-mcp` đang gắn sẵn).

### B3

- **Archetype:** `A3 pipeline-cli` (bọc tiến trình trình duyệt đa hệ điều hành, idempotency wrapper, fail-closed `ARCHIFY_CHROME`, parity `scripts/`).
- **Bucket 1 — Core Ask (`1C + 2A + 3`):** Bọc `ARCHIFY_CHROME` trên macOS ngay trong `scripts/archify_delivery.py` và `scripts/tdq_test_process.py`, gắn cờ trong `scripts/tdq_devtool_mcp.py`, vá trực tiếp bản local `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, đồng bộ `plugins/tdq-workflow-agy/scripts/` và chạy kiểm chứng thật `tests/test_archify_e2e.py` đối chiếu macOS unified log.
- **Bucket 2 — MVP+ Recommended (`[H|S|L]`):**
  - Chống lặp vô hạn bằng biến môi trường `TDQ_ARCHIFY_CHROME_WRAPPED=1` và giữ đường dẫn thật qua `TDQ_ARCHIFY_CHROME_REAL` (`0` nội suy shell).
  - Bọc tiếp cả khi người dùng đặt sẵn `ARCHIFY_CHROME` hợp lệ trên macOS, nhưng giữ nguyên fail-closed nếu `ARCHIFY_CHROME` rỗng hoặc không tồn tại; bỏ qua hoàn toàn trên Linux/Windows.
  - Dọn dẹp thư mục tạm `0700` của wrapper và giữ nguyên file descriptors `fd 3/4` cho `--remote-debugging-pipe`.
- **Bucket 3 — Deferred:** Không gửi PR ngược lên upstream `tt-a1i/archify`, không sửa mã Rust hay dựng lại 4 nhị phân (`K-1` / phạm vi Python+local MJS), không thêm cờ Keychain macOS cho Windows.

### Phạm vi đã chốt

- **Phương án đã chọn:** `1C` (wrapper `ARCHIFY_CHROME` trong repo TDQ + vá thêm bản local `visual-check.mjs`) + `2A` (gắn luôn `--use-mock-keychain` và `--password-store=basic` trên macOS, `--password-store=basic` trên Linux trong `_chrome_launch_args`) + `3 đúng, bọc tiếp ARCHIFY_CHROME trên macOS`.
- **Nhánh & điểm dừng:** Làm việc trên nhánh `feat/fix-macos-chrome-keychain-popup` tách từ `b98e4bb7`, dừng chưa merge/bump/push để người dùng rà soát cuối.
- **Mức QC:** `full` (tác động test runner cô lập đa tiến trình, Archify subprocess delivery, MCP launcher và bản vá MJS tại máy).

### Giả định & Bẫy

1. **Repo ngoài `~/.local/share/archify` bị dirty sau bản vá local (`1C`):** Vá trực tiếp `visual-check.mjs` giúp chặn cả khi chạy tay `node archify.mjs` ngoài TDQ, nhưng sẽ để dirty worktree ở repo ngoài và có thể cần stash/reset khi `tdq_setup.py` chạy `git pull --ff-only`; giảm thiểu bằng wrapper bền vững ngay trong `scripts/`.
2. **Cookie cũ trong `chrome-dev-profile` (`2A`):** Gắn `--use-mock-keychain` và `--password-store=basic` khi mở Chrome DevTools trên macOS giúp đồng bộ với `chrome-devtools-mcp` và dứt hẳn popup, nhưng phiên đăng nhập cũ lưu bằng Keychain thật trước đây có thể phải đăng nhập lại 1 lần.
3. **Bảo toàn `fd 3/4` và quyền `0700` trên `exec` wrapper:** `visual-check.mjs` giao tiếp CDP qua `--remote-debugging-pipe` (`stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe']`), nên wrapper shell `#!/bin/sh` bắt buộc dùng `exec` trực tiếp trên `$TDQ_ARCHIFY_CHROME_REAL` không mở subshell nuốt fd, dọn sạch file tạm và chịu tải chạy song song nhiều worker pytest.
4. **Fail-closed với `ARCHIFY_CHROME` tùy biến không hợp lệ:** Khi caller hoặc test cố tình đặt `ARCHIFY_CHROME=""` hay đường dẫn không tồn tại để test fail-closed, wrapper không được tự ý fallback sang `/Applications/Google Chrome.app/...` mà phải giữ nguyên lỗi giải quyết trình duyệt.

## Hỏi đáp

1. **Nơi đặt bản vá cho Archify (`1A`/`1B`/`1C`):** Chọn **`1C`** — vừa bọc `ARCHIFY_CHROME` trong repo TDQ (`archify_delivery.py` & `tdq_test_process.py`) để bảo vệ mọi máy Mac và sống sót qua update Archify, vừa vá thêm `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs` cho chạy tay cục bộ. *(Loại chỉ làm `1A` hoặc chỉ `1B`.)*
2. **Chính sách cờ mock keychain trong `tdq_devtool_mcp.py::_chrome_launch_args` (`2A`/`2B`):** Chọn **`2A`** — gắn `--use-mock-keychain` + `--password-store=basic` trên macOS và `--password-store=basic` trên Linux khớp với `chrome-devtools-mcp`. *(Loại `2B` chỉ gắn khi phát hiện `HOME` cô lập.)*
3. **Giả định nhánh, kiểm chứng & `ARCHIFY_CHROME` tùy biến:** Xác nhận tiếp tục nhánh `feat/fix-macos-chrome-keychain-popup` từ `b98e4bb7`, kiểm chứng cuối bằng chạy thật `tests/test_archify_e2e.py` kèm đối chiếu unified log macOS (`0` lỗi `-25307`), và **tự bọc tiếp `ARCHIFY_CHROME` hợp lệ trên macOS** (bỏ qua hoàn toàn trên Linux/Windows).
