# SPEC — Chặn hộp thoại macOS Chrome Keychain -25307 trong môi trường cô lập

Ngày: 2026-12-16 · Bản: 1.0 · Brief: ../brief/2026-12-16-0456-fix-macos-chrome-keychain-popup.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Khi chạy kiểm thử trong thư mục tách biệt trên máy Mac, trình duyệt ngầm thiếu chuỗi khóa mặc định nên bật hộp thoại hỏi mật khẩu. Đợt nâng cấp này bọc sẵn công cụ mở trình duyệt với cờ kho khóa giả lập ngay trong kho mã. Đồng thời bộ gỡ lỗi và bản cài tại máy cũng được đồng bộ để mọi hệ điều hành chạy mượt không vướng hộp thoại.

## 1. Mục tiêu & phạm vi
- **Mục tiêu:** Triệt tiêu 100% lỗi macOS Security `-25307 (errSecNoDefaultKeychain)` và hộp thoại `SecurityAgent` khi chạy kiểm thử cô lập `HOME`, sinh sơ đồ qua Archify hoặc khởi chạy Chrome từ `tdq_devtool_mcp.py`, bảo đảm giữ nguyên cơ chế fail-closed cho biến `ARCHIFY_CHROME` tùy biến và đồng bộ sạch giữa các bề mặt script.
- **Trong phạm vi:** Bổ sung wrapper `ARCHIFY_CHROME` trên macOS ở `scripts/archify_delivery.py` và `scripts/tdq_test_process.py`, cập nhật `_chrome_launch_args` ở `scripts/tdq_devtool_mcp.py`, đồng bộ bản sao `plugins/tdq-workflow-agy/scripts/`, vá cục bộ `chromeVisualBrowserArgs()` tại `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, và bổ sung bộ kiểm thử hồi quy đa HĐH cùng kiểm chứng thực tế E2E cô lập `HOME`.
- **NGOÀI phạm vi (`Mặt LOẠI`):** Không sửa mã Rust hay dựng lại 4 nhị phân `tdq-dispatch`, không gửi pull request lên repo thượng nguồn `tt-a1i/archify`, không đổi cờ khởi chạy trình duyệt trên Windows, và không tự ý merge, bump version, tạo tag hay push git.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã có bằng chứng unified log macOS trực tiếp (`-25307`) và xác minh mã nguồn cục bộ (`_private_environment`, `chromeVisualBrowserArgs`, `_chrome_launch_args`) |
| Interview | CÓ | Hoàn tất Vòng 1 trong chat thường, chốt rõ `1C 2A 3 đúng, bọc tiếp ARCHIFY_CHROME trên macOS` tại Brief |
| PRE-SPEC-UX-AUDIT | BỎ | Yêu cầu mức `L2` (`muc_qc=full`), thuộc archetype `A3 pipeline-cli`, không thay đổi giao diện người dùng hay máy trạng thái |
| QC độc lập (agent) | CÓ | `muc_qc=full` — tác động test runner cô lập đa luồng, subprocess delivery giữ pipe `fd 3/4` và cấu hình trình duyệt đa HĐH |

## 1c. Hoàn chỉnh MVP
Archetype: A3 pipeline-cli
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Bọc `ARCHIFY_CHROME` cô lập `HOME` trên macOS | INCLUDED | KHI chạy `_execute_finalize_process` hoặc `_private_environment` trên macOS, hệ thống PHẢI tạo wrapper thực thi `0700` truyền `--use-mock-keychain` và `--password-store=basic` trước `"$@"`, giữ nguyên `fd 3/4`, đọc trình duyệt đích qua biến `TDQ_ARCHIFY_CHROME_REAL` không nội suy shell, gắn cờ chống lặp `TDQ_ARCHIFY_CHROME_WRAPPED=1`; KHI người dùng đặt `ARCHIFY_CHROME` hợp lệ thì bọc tiếp đúng tệp đó; NẾU LỖI `ARCHIFY_CHROME` rỗng hoặc không tồn tại thì giữ fail-closed không lùi về Chrome hệ thống; NƠI chạy Linux/Windows thì bỏ qua hoàn toàn. | Example-GWT: Given môi trường `darwin` có `HOME` cô lập thiếu `login.keychain-db` When chạy finalize hoặc test worker Then wrapper chạy trình duyệt thật kèm 2 cờ, dọn tệp tạm sau khi xong và wrapper không gọi lặp lại chính nó. | §2#1, §2#2 |
| M2 | Đồng bộ cờ mock keychain ở `tdq_devtool_mcp.py` | INCLUDED | Luôn cập nhật `_chrome_launch_args` của `scripts/tdq_devtool_mcp.py` để chèn `--use-mock-keychain` và `--password-store=basic` trên macOS (`darwin`), chỉ chèn `--password-store=basic` trên Linux, giữ nguyên hoàn toàn danh sách cờ trên Windows (`win32`), giữ mọi hàm dưới trần `<= 50` dòng (`cyc <= 10`, `cog <= 15`, `K-3`) và xuất `0 B` stderr khi `TDQ_LOG=0`. | Property: 100% lần gọi `_chrome_launch_args` qua giả lập 3 hệ điều hành sinh đúng bộ cờ mục tiêu, không vỡ flag `0x08000000` hay kiểm tra phức tạp AST. | §2#3 |
| M3 | Vá cục bộ `visual-check.mjs` (`1C`) & đồng bộ mirror LF | INCLUDED | KHI hoàn thiện bản sửa trong kho, PHẢI bổ sung `--use-mock-keychain` và `--password-store=basic` vào `chromeVisualBrowserArgs()` tại `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, đồng bộ 0 sai lệch LF giữa `scripts/` và `plugins/tdq-workflow-agy/scripts/`, giữ Master Archify `current` và không để sót tệp `.pyc`. | Metric: Bộ kiểm thử Node của Archify `visual-check` đạt `exit=0`, `sync_plugin_scripts.py --check` báo `0 drift item(s)`, `tdq_archify.py status` đạt `current`, `pyc=0`. | §2#4, §2#5 |
| M4 | Kiểm thử hồi quy 3 HĐH & xác nhận thực địa unified log | INCLUDED | KHI kiểm chứng đầu ra cuối, PHẢI bổ sung kiểm thử đơn vị cho mọi nhánh `ARCHIFY_CHROME` (mặc định, tùy biến hợp lệ, rỗng/hỏng fail-closed, idempotent wrapped, `fd 3/4`, no-op Linux/Windows) và `_chrome_launch_args` 3 HĐH, đồng thời chạy thật luồng E2E Archify qua `tdq_test.py` trong `HOME` cô lập và đối chiếu unified log macOS đạt `0` lỗi `-25307`. | Example-GWT: Given chạy toàn bộ suite E2E Archify dưới `TDQ_TEST_JOB_ROOT` cô lập `HOME` When quét log `SecurityAgent` và `SecItemAdd` trong khoảng thời gian chạy Then thu về `exit=0` và `0` lỗi `-25307` (`errSecNoDefaultKeychain`). | §2#6 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Helper bọc `ARCHIFY_CHROME` trên macOS khi giao hàng | `scripts/archify_delivery.py` | `_execute_finalize_process` & helper mới `<= 50` dòng/hàm, dọn thư mục tạm `0700` sạch |
| 2 | Bọc `ARCHIFY_CHROME` trong môi trường test cô lập | `scripts/tdq_test_process.py` | `_private_environment` gán wrapper dưới thư mục `tmp` của worker trên `darwin` |
| 3 | Cờ mock keychain khi mở Chrome DevTools MCP | `scripts/tdq_devtool_mcp.py` | `_chrome_launch_args` thêm đúng cờ macOS/Linux, pass test AST `<= 50` LOC & `TDQ_LOG=0` |
| 4 | Bản vá cục bộ tại máy cho Archify `visual-check.mjs` | `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs` | Chứa `--use-mock-keychain`, `--password-store=basic` và pass `visual-check.test.mjs` |
| 5 | Đồng bộ mirror plugin & chỉ mục kiến trúc | `plugins/tdq-workflow-agy/scripts/`, `docs/tdq/models/registry/` | `sync_plugin_scripts.py --check` `0 drift`, `tdq_archify.py status` `current`, `pyc=0` |
| 6 | Bộ kiểm thử hồi quy đa HĐH & xác nhận thực tế E2E | Bộ kiểm thử tự động trong kho (`tests/`) | Toàn bộ kiểm thử mới/cũ `exit=0`, unified log macOS ghi nhận `0` lỗi `-25307` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Archify Delivery Wrapper | `scripts/archify_delivery.py`, `plugins/tdq-workflow-agy/scripts/archify_delivery.py` | Thư viện chuẩn Python (`os`, `platform`, `shutil`, `tempfile`) | §2#1, §2#5 |
| Isolated Test Runner Env | `scripts/tdq_test_process.py`, `plugins/tdq-workflow-agy/scripts/tdq_test_process.py` | `scripts/archify_delivery.py` (helper dùng chung trong `scripts/`) | §2#2, §2#5 |
| DevTools Chrome Launcher | `scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` | Thư viện chuẩn (`platform`), độc lập | §2#3, §2#5 |
| Local Visual-Check & Archify Master | `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, `docs/architecture/`, `docs/architecture/**` | Tham số khởi chạy `chromeVisualBrowserArgs` & đồng bộ `tdq_archify.py` | §2#4, §2#5, §2#6 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    TestStart["Khởi chạy kiểm thử hoặc xuất sơ đồ"] --> CheckOS["Kiểm tra hệ điều hành đang chạy"]
    CheckOS -->|"Trên Linux hoặc Windows"| DirectRun["Giữ nguyên lệnh mở trình duyệt mặc định"]
    CheckOS -->|"Trên macOS"| CheckEnv["Kiểm tra biến chọn trình duyệt tùy biến"]
    CheckEnv -->|"Trống hoặc đường dẫn hỏng"| FailClosed["Giữ nguyên lỗi không tự lùi về mặc định"]
    CheckEnv -->|"Hợp lệ hoặc mặc định hệ thống"| WrapRun["Chạy lớp bọc gắn cờ kho khóa giả lập"]
    WrapRun --> CleanEnd["Chạy trình duyệt không bật hộp thoại và dọn tệp tạm"]
```

| Khía cạnh | Trước | Sau |
|---|---|---|
| Chạy kiểm thử và dựng sơ đồ trong thư mục tách biệt | Trình duyệt thiếu cờ kho khóa giả lập nên làm bật hộp thoại lỗi hệ thống | Lớp bọc tự gắn bộ cờ kho khóa giả lập và giữ nguyên đường ống điều khiển |
| Mở trình duyệt gỡ lỗi và bản cài sẵn tại máy | Bộ mở trình duyệt và bản cài tại máy chưa đồng nhất bộ cờ khởi chạy | Cả trong kho lẫn bản cài tại máy đều đồng bộ cờ khởi chạy sạch hộp thoại |

## 3. Cách tiếp cận & lý do
- **Delta:** `MODIFIES` cơ chế thiết lập môi trường chạy trình duyệt ở `archify_delivery.py`, `tdq_test_process.py`, `tdq_devtool_mcp.py` và bổ sung bản vá cục bộ cho `visual-check.mjs` (`1C + 2A`).
- **Drivers:** Giữ repo ngoài `~/.local/share/archify` vẫn có thể cập nhật `git pull --ff-only`, bảo vệ mọi máy Mac chỉ bằng code trong repo TDQ, vẫn chặn chạy tay `node archify.mjs` tại máy này và giữ không vỡ test Windows/Linux.
- **Options & Outcome (MADR-lite):** Chọn **`1C + 2A`** (loại chỉ vá `1B` vì mất bảo vệ đa máy và dễ trôi khi update Archify; loại chỉ làm `1A` vì người dùng muốn chặn cả chạy tay cục bộ; loại `2B` vì kiểm tra `login.keychain-db` vẫn có thể trượt khi keychain bị khóa). Dùng vỏ bọc `exec "$TDQ_ARCHIFY_CHROME_REAL" --use-mock-keychain --password-store=basic "$@"` kèm `TDQ_ARCHIFY_CHROME_WRAPPED=1` để giữ nguyên `fd 3/4` của `--remote-debugging-pipe`.
- **Consequences:** Repo `~/.local/share/archify` trên máy hiện tại sẽ có 1 chỉnh sửa cục bộ ở `visual-check.mjs`; phiên đăng nhập cũ mã hóa bằng Keychain thật trong `chrome-dev-profile` có thể cần đăng nhập lại 1 lần.

## 3b. Năng lực & công cụ
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Khung điều phối vòng đời `analyze -> spec -> plan -> implement -> qc -> report` |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Kiểm tra hiển thị BA preview và báo cáo HTML qua trình duyệt |
| `swarm` | `builtin` | KHÔNG | khác lĩnh vực — người dùng không yêu cầu `/swarm` trong phiên này |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước:** 1) Ở `darwin`, kiểm tra `TDQ_ARCHIFY_CHROME_WRAPPED == "1"`; nếu đã bọc thì trả ngay không bọc lặp; 2) Xác định `real_chrome`: nếu `ARCHIFY_CHROME` có mặt trong môi trường thì chỉ nhận khi chuỗi khác rỗng và là tệp thực thi hợp lệ (ngược lại trả nguyên không fallback), còn nếu vắng mặt thì tìm lần lượt Google Chrome, Chromium, Microsoft Edge hoặc `PATH`; 3) Tạo script `#!/bin/sh` quyền `0700` gọi `exec` truyền biến môi trường `TDQ_ARCHIFY_CHROME_REAL` (không ghép chuỗi vào nội dung script), đặt `ARCHIFY_CHROME`, `TDQ_ARCHIFY_CHROME_REAL`, `TDQ_ARCHIFY_CHROME_WRAPPED=1`, và dọn thư mục tạm trong `finally` của `_execute_finalize_process`.
- **Hợp đồng:** Time $O(1)$ (tạo tối đa `1` tệp wrapper ~120 byte mỗi worker/lượt chạy), Space $O(1)$ · **Ca góc hiểm:** `ARCHIFY_CHROME` chứa dấu cách, biến rỗng, symlink hỏng, hoặc được gọi lồng nhiều tầng từ test runner vào `archify_delivery`.

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| Linux hoặc Windows | `platform.system() != "Darwin"` | Không tạo wrapper, không sửa `ARCHIFY_CHROME` | Bỏ qua nhanh `0ms` |
| `TDQ_ARCHIFY_CHROME_WRAPPED == "1"` | Đã qua lớp bọc trước đó | Không bọc chồng nhiều lớp | Giữ nguyên env hiện tại |
| `ARCHIFY_CHROME=""` hoặc trỏ tới file không thực thi | Biến có key trong env nhưng invalid | Không tự fallback sang Chrome hệ thống | Giữ nguyên env để Archify fail-closed |
| Wrapper thực thi bị gọi tới | Khởi chạy từ Node `spawn` có `fd 3/4` | `exec` thế chỗ tiến trình giữ nguyên mọi fd | Không mở subshell trung gian |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Hãy tưởng tượng trình duyệt là vị khách bước vào phòng thí nghiệm tạm không có chùm chìa khóa riêng; nếu không trao sẵn chiếc thẻ khách giả lập, bảo vệ sẽ chặn cửa hỏi mật khẩu mỗi lần gõ cửa.
- **Thuật ngữ:** Cờ kho khóa giả lập: cặp tham số khởi chạy bảo trình duyệt dùng kho lưu tạm cơ bản thay cho kho khóa đăng nhập hệ thống.

## 4. Yêu cầu bắt buộc
- Tuân thủ `K-3` (`<= 50` LOC/hàm, `cyc <= 10`, `cog <= 15`, `TDQ_LOG=0` không xuất stderr, fail-closed, viết test `red->green` trước khi vá chính).
- Sử dụng `PYTHONDONTWRITEBYTECODE=1` và `python3 -B` suốt quá trình kiểm thử để giữ `0` tệp `.pyc` và `__pycache__`.

## 5. Ràng buộc & rủi ro
- `K-1` (`scripts/` <-> `plugins/tdq-workflow-agy/scripts/` giữ 0 drift LF), `K-3` (Clean Code & TDD), `K-5` (cập nhật Master Registry Archify khi sửa module cốt lõi) theo `docs/kien-truc.md`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Repo ngoài `~/.local/share/archify` bị kẹt `git pull --ff-only` về sau | Không tự cập nhật Archify ở máy này nếu xung đột dòng | Chỉ sửa đúng 2 phần tử trong `chromeVisualBrowserArgs()`, đồng thời wrapper trong kho TDQ vẫn bảo vệ 100% |
| Wrapper shell làm gãy pipe `fd 3/4` trên `--remote-debugging-pipe` | `ChromeVisualBrowser` timeout khi kết nối CDP | Dùng đúng lệnh `exec` cuối script, kiểm chứng bằng chạy thật Archify E2E trên `HOME` cô lập |
| Ký tự đặc biệt / khoảng trắng trong `ARCHIFY_CHROME` gây lỗi sh | Lỗi không chạy được Chrome khi path tùy chỉnh có khoảng trắng | Truyền đường dẫn qua biến môi trường `TDQ_ARCHIFY_CHROME_REAL` và bọc ngoặc kép `"$TDQ_ARCHIFY_CHROME_REAL"` |
| Chạy trùng worker hoặc quên xóa file tạm trong `archify_delivery` | Rò rỉ thư mục tạm ở `/tmp` | Mỗi lần `_execute_finalize_process` dùng `tempfile.TemporaryDirectory` (`try/finally` tự dọn sạch) |

## 6. QC & Definition of Done
| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Kiểm thử wrapper macOS & cờ launcher MCP | Toàn bộ bộ test wrapper mới và bộ test flag/MCP pass `0` lỗi (`<= 15s`) | `57 passed in 3.22s` (3 suite cũ; chưa có suite wrapper macOS) | Khoanh vùng case rẽ nhánh qua mock env macOS/Linux/Win và chia test cô lập `fd 3/4` |
| Q2 | Clean Code AST, `TDQ_LOG=0`, mirror LF & `0 .pyc` | Tất cả hàm trong các tệp Python sửa/thêm đạt `<= 50` dòng (`cyc <= 10`, `cog <= 15`), `TDQ_LOG=0` xuất `0 B` stderr, `sync_plugin_scripts --check` `0` drift, `pyc=0` | `0 drift`, `0 B` stderr tại gốc nhánh `b98e4bb7` | Tách helper nhỏ `<= 30` dòng và chạy `sync_plugin_scripts.py` lại trước `qc` |
| Q3 | Vá cục bộ `visual-check.mjs` & bộ kiểm thử Node của Archify | `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs` có đủ 2 cờ và `node --test` cho `visual-check` đạt `exit=0` (`0` fail) | File chưa có `--use-mock-keychain` và `--password-store=basic` | Kiểm tra hàm assertion so sánh args trong suite Node và giữ điều kiện nhất quán với `ChromeVisualBrowser` |
| Q4 | Chạy thật luồng E2E Archify cô lập `HOME` & unified log macOS `0` lỗi `-25307` | Chạy `tdq_test.py` trên luồng E2E Archify (`exit=0`) kèm truy vấn `log show` cho `SecurityAgent`/`SecItemAdd` ra `0` bản ghi `-25307` (`errSecNoDefaultKeychain`), kèm `tdq_archify.py status` `current` | Ảnh chụp thống nhất lỗi `-25307` lúc `01:28:37`, `01:33:50`, `01:36:56` khi chạy E2E | Bắt chính xác lệnh `visual-check` spawn Chrome từ log stderr để rà biến môi trường thực tế truyền tới con |

DoD: Đủ 4 cổng `Q1..Q4` đạt `PASS`, `cli lint` `0` vi phạm trên mọi tài liệu, `cli finish --phase qc/report` sạch `0` lỗi, và dừng uncommitted trên nhánh `feat/fix-macos-chrome-keychain-popup` chờ lệnh người dùng.

## 7. Câu hỏi còn mở
(RỖNG — toàn bộ quyết định kiến trúc và phạm vi đã chốt xong tại Brief Vòng 1.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-16-0456-fix-macos-chrome-keychain-popup-preview.manifest.json -->
<!-- manifest_digest: c5c45e68f5b6f279462be7077292cbcf7804e08582a74a5d104f629c27c75be3 -->
<!-- tdq-archify-binding:end -->