# SPEC — Kiểm toán CLI & Hợp nhất đa số lệnh sang Rust (`tdq`)

Ngày: 2026-12-01 · Bản: 1.0 · Brief: ../brief/2026-12-01-0029-chuyen-lenh-sang-rust.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Phần hook của hệ thống đã chạy rất nhanh bằng Rust, nhưng phần lớn lệnh hằng ngày vẫn phải gọi qua hàng chục tệp Python rời rạc. Một số lệnh thậm chí khởi động Python trước rồi mới gọi vòng sang Rust, gây chậm gấp hai mươi lần và kéo dài thời gian kết thúc mỗi lượt. Đợt này hợp nhất đa số lệnh nóng vào một cửa trước Rust duy nhất. Các tác vụ đặc thù nặng vẫn giữ ở Python hoặc Node và được chuyển tiếp ngầm hoàn toàn tự động.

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

- **Mục tiêu cho người dùng:** Thay việc gọi rải rác hàng chục công cụ rời bằng một lệnh duy nhất bằng Rust, giúp hệ thống phản hồi tức thì và gọn gàng trên cả Windows, Linux và macOS.
- **Mục tiêu cho lập trình viên:** Loại bỏ tình trạng khởi động thừa giữa Python và Rust, gom dây chuyền xử lý cuối lượt về một tiến trình duy nhất, đồng thời giữ nguyên tương thích với các bài kiểm thử và hệ thống cũ.
- **Kết quả kiểm toán hiện trạng:**
  - Qua thống kê hơn năm nghìn bốn trăm lần chạy lệnh từ hai mươi lăm phiên làm việc gần nhất, hơn chín mươi phần trăm lời gọi hằng ngày vẫn chưa chạy thuần trong Rust.
  - Bảy trên tám lệnh hiện có trong Rust mới xử lý phần đọc nhẹ, nên nhánh ghi trạng thái, kiểm tra chất lượng tài liệu, chốt cuối lượt, quét kỹ năng hay ghép nhóm vẫn rơi về Python.
  - Những lệnh đã có bản Rust vẫn chậm hơn tới hai mươi lần vì phải mở trình thông dịch Python trước khi chuyển sang Rust.
- **Trong phạm vi thiết kế kiến trúc mới:**
  - Dựng cửa trước hợp nhất đặt chung trong tệp nhị phân Rust sẵn có, nhận diện tên gọi ngắn mới để định tuyến tại chỗ hoặc chuyển tiếp ngầm sang kịch bản cũ khi cần.
  - Chia lộ trình đưa các nhóm lệnh phổ biến sang Rust theo ba đợt rõ ràng để phủ từ năm mươi tư phần trăm lên hơn chín mươi lăm phần trăm lời gọi hằng ngày.
  - Giữ lớp vỏ tương thích ngược cho toàn bộ các công cụ cũ cùng khóa dự phòng quay về Python khi phát hiện sai lệch.
  - Thiết lập bộ kiểm định đối chiếu một đổi một giữa đầu ra Rust và Python trên cả ba hệ điều hành.
- **NGOÀI phạm vi:**
  - Không viết lại sang Rust bộ dựng trang HTML tương tác nhiều tầng, bộ so sánh ảnh giao diện, bộ chạy kiểm thử pytest, bộ cài đặt môi trường hay bộ proxy chạy trên Node.
  - Không thay đổi hành vi các cổng hook tự động hiện hành của phiên bản hai chấm một chấm không.
  - Không phá vỡ đường dẫn gọi cũ trong giai đoạn chuyển tiếp.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Kiến trúc đa-lệnh nhị phân kiểu BusyBox và hợp đồng CLI đã nằm đầy đủ trong kho (`hooks/rust/tdq-dispatch/src/cli/`, `tdq_rust_cli.py`) và số liệu đo trực tiếp trên máy thật |
| Interview | BỎ | User yêu cầu kiểm tra thực trạng + phân tích phương án thiết kế tổng thể; Spec trình bày rõ 3 đợt để user chọn phạm vi triển khai ngay tại cổng duyệt |
| QC độc lập (agent) | CÓ | Mức `full` mặc định: đối sánh byte-for-byte Rust vs Python, `cargo clippy` + `cargo test`, trọn bộ `pytest -n auto --dist=loadgroup`, kiểm thử 3 OS thật và `tdq-qc-tester` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Kiến trúc Cửa trước hợp nhất `tdq` (multi-call binary) & cầu nối chuyển tiếp Group C + cập nhật installer đa OS | `hooks/rust/tdq-dispatch/src/main.rs`, `src/cli/mod.rs`, `src/cli/passthrough.rs`, `install.py` | Gọi trực tiếp `tdq --version` (`<= 10 ms`), `argv[0]` nhận diện `tdq`/`tdq.exe`, cài link/bản sao vào `~/.local/bin/`, nhóm Group C (`tdq test`, `tdq setup`) chuyển tiếp mượt, `TDQ_RUST_CLI=0` giữ fallback |
| 2 | **Wave 1 — Vòng lặp lõi (~54% lời gọi):** `tdq state` (đủ `get`/`next` sửa lỗi `idle`/`set`/`init`/`approve`/`pause`/`resume`/`lech`/`modes`/`reset`), `tdq finish` (1 tiến trình hợp nhất không spawn 4–6 Python con), `tdq lint` (`R1–R18` + `--pair` + `skills`), `tdq mcp` (đủ 7 lệnh), `tdq budget` | `hooks/rust/tdq-dispatch/src/cli/{state_cmd,finish_cmd,doc_lint_cmd,scanners}.rs`, `hooks/rust/tdq-dispatch/Cargo.toml` | `tdq state`/`mcp`/`budget` `<= 15 ms`, `tdq finish` `<= 50 ms` với `0` child Python spawn, `100%` đối sánh byte-for-byte với Python trên toàn bộ fixture `tests/test_tdq_state*.py`, `test_doc_lint*.py`, `test_tdq_finish.py` |
| 3 | **Wave 2 — Tiện ích nóng hằng ngày (lũy kế ~85% lời gọi):** `tdq archify verify\|status`, `tdq skill` (`--match`, `--loc`, 4 gốc AGY), `tdq doc url\|status\|stop\|ensure`, `tdq timing` (`show`/`status`/`close`/`roles`), `tdq plan` (`--verify-plan`, `--check-wave`), `tdq domains` (gấp dấu tiếng Việt Unicode), `tdq config`/`lease`/`readiness` | `hooks/rust/tdq-dispatch/src/cli/{archify_status,skill_cmd,doc_cmd,timing_cmd,plan_cmd,domains_unicode,config_cmd}.rs` | Các lệnh nóng đạt `<= 25 ms` (giảm từ `102–375 ms`), xử lý đúng prompt tiếng Việt có dấu ở `domains`, sinh đúng cặp URL Tailscale/LAN ở `tdq doc url`, khớp 100% test tương ứng |
| 4 | **Wave 3 — Điều phối đa agent (lũy kế >95% lời gọi):** `tdq team` (`assign`, `audit`, `wave`, `check`, `evidence`, `packet`, `blackboard`, `validate-handoff`, `sweep`, `open`, `merge`, `clean`) & sổ worktree | `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/worktree_registry.rs` | Vượt qua toàn bộ `tests/test_tdq_team*.py`, loại bỏ khởi động `170 ms+` ở mọi lượt điều phối worktree/subagent |
| 5 | **Lớp tương thích ngược `scripts/*.py` & chuyển chỉ dẫn sang `tdq`:** Gắn `try_run_rust_cli(..., single_spawn=True)` cho các script mới di trú, giữ `scripts/*.py` chạy được ở chế độ fallback, cập nhật `rules/` + `skills/` + `agents/` gọi thẳng `tdq`, mở rộng kiểm cờ R10 cho `tdq`, và biên dịch 3 OS thật | `plugins/tdq-workflow-agy/{rules,skills,agents,scripts}/*.{md,py}`, `scripts/`, `hooks/rust/tdq-dispatch/bin`, `plugins/tdq-workflow-agy/bin/` | `AGENTS.md <= 2500 B`, `tdq-dispatch.exe <= 4.5 MB`, `sync_plugin_scripts.py --check` 0 sai lệch, `agy plugin validate --strict` 0 lỗi, `pytest` + `cargo test` xanh trên `Windows x64`, `Linux musl`, `macOS arm64` |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| M1: Bộ định tuyến `tdq` & Passthrough Group C | `hooks/rust/tdq-dispatch/src/main.rs`, `src/cli/{mod,passthrough}.rs`, `install.py` | không | 1 <!-- i18n-allow: canonical spec section names --> |
| M2: Lõi Turn Loop (Wave 1: State, Finish, DocLint, MCP, Budget) | `hooks/rust/tdq-dispatch/src/cli/{state_cmd,finish_cmd,doc_lint_cmd,scanners}.rs`, `src/lock.rs`, `src/storage.rs` | M1 | 2 <!-- i18n-allow: canonical spec section names --> |
| M3: Tiện ích nóng (Wave 2: Archify verify/status, Skill, Doc, Timing, Plan, Domains Unicode, Config) | `hooks/rust/tdq-dispatch/src/cli/{archify_status,skill_cmd,doc_cmd,timing_cmd,plan_cmd}.rs` | M1, M2 | 3 <!-- i18n-allow: canonical spec section names --> |
| M4: Điều phối Team & Worktree (Wave 3) | `hooks/rust/tdq-dispatch/src/cli/{team_cmd,worktree_registry}.rs` | M1, M2 | 4 <!-- i18n-allow: canonical spec section names --> |
| M5: Python Shim, Prompt Sync & 3-OS Release Parity | `plugins/tdq-workflow-agy/{scripts,rules,skills,agents}/`, `scripts/`, `tests/` | M1, M2, M3, M4 | 5 <!-- i18n-allow: canonical spec section names --> |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart TB
    subgraph before_box["Hiện trạng (Trước): Rời rạc & Double-Spawn"]
        direction TB
        b_ag["Agent gọi python3 scripts/tdq_*.py"] --> b_py1["Khởi động Python (~95–125 ms)"]
        b_py1 --> b_split{"Đã có mảnh Rust?"}
        b_split -->|"Có nhưng gọi vòng"| b_rs["Spawn Rust cli (~7 ms) rồi trả về Python"]
        b_split -->|"Chưa hoặc nhánh ghi"| b_py2["Chạy Python thuần (~100–375 ms)"]
        b_py2 --> b_fin["tdq_finish.py gọi tiếp 4–6 Python con (~600–1,200 ms)"]
    end

    subgraph after_box["Thiết kế mới (Sau): Cửa trước hợp nhất tdq"]
        direction TB
        a_ag["Agent gọi duy nhất: tdq nhóm lệnh"] --> a_bin["1 tiến trình Rust tdq / tdq-dispatch (~6 ms)"]
        a_bin --> a_route{"Phân loại lệnh theo bảng"}
        a_route -->|"85–95% lệnh nóng (Wave 1–3)"| a_fast["Chạy trực tiếp trong Rust\n(state, finish, lint, skill, doc, plan, team)"]
        a_route -->|"5–15% lệnh nặng đặc thù (Group C)"| a_pass["Chuyển tiếp ngầm Python / Node\n(archify render HTML, pytest, vision diff, setup)"]
        a_fast --> a_out["Trả JSON/Text chuẩn & thoát (1 tiến trình)"]
        a_pass --> a_out
    end
```

Bản xem trước tương tác 4 tầng (Before / After + Người dùng / Dev) được gắn tại [preview.html](2026-12-01-0029-chuyen-lenh-sang-rust-preview.html). Đối chiếu tổng quát:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Cách gọi lệnh từ Agent | Gọi 52 đường dẫn Python khác nhau, nhiều lệnh phải khởi động Python chỉ để gọi tiếp Rust | Gọi thống nhất 1 cửa trước `tdq` (tối đa 1 lần khởi động tiến trình, bỏ Double-Spawn) |
| Độ trễ lệnh lõi & cuối turn | 96–126 ms cho lệnh đọc đã có Rust; 375 ms quét skill; ~600–1,200 ms khi chạy `tdq_finish.py` | `<= 15 ms` cho lệnh lõi; `<= 25 ms` cho quét skill/lint/url; `<= 50 ms` cho `tdq finish` trong 1 tiến trình |
| Phủ sóng lệnh trong Rust | Mới 8 subcommand đọc nhẹ (~8–15% lời gọi); nhánh ghi & tiện ích hay dùng đều rớt `rc=20` | Phủ `~54%` (Wave 1), `~85%` (Wave 2), `> 95%` (Wave 3) tổng lời gọi thật hằng ngày |
| Xử lý lệnh đặc thù nặng | Lẫn lộn giữa thư viện thuần và lệnh nặng Node/Pillow/pytest trong cùng hệ quy chiếu | Tách Group C rõ ràng: Rust giữ nguyên lớp chuyển tiếp ngầm không đứt mạch |

## 3. Cách tiếp cận & lý do

- **Chọn:** Mô hình **Multi-call binary kiểu BusyBox (`tdq` + `tdq-dispatch`) đảo chiều Python → Rust thành Rust-first**: giữ một nhị phân duy nhất (`tdq-dispatch` kèm alias `tdq` qua symlink/hardlink ở `~/.local/bin/` và `plugins/tdq-workflow-agy/bin/`), kiểm tra `argv[0]` trước khi parse `cli`, thực thi tại chỗ mọi lệnh Group A+B và chỉ chạy tiến trình con `py -3 -B -X utf8` khi rơi vào Group C hoặc khi bật cờ thoát `TDQ_RUST_CLI=0`.
  - **Vì sao:** Đo thực tế cho thấy `tdq-dispatch.exe` khởi động chỉ **6.5 ms** vs **~95–125 ms** của CPython trên Windows. Nhồi thêm subcommand vào cùng 1 binary tránh nhân bản phụ thuộc và tăng dung lượng phát hành không đáng kể (`~2.96 MB -> ~3.8–4.2 MB`, vẫn dưới trần 4.5 MB).
- **Đã loại 1:** Viết lại 100% cả 52 file gồm `archify_portal.py`, `tdq_vision_diff.py`, `tdq_mcp_launcher.mjs`, `tdq_test.py`, `tdq_setup.py` sang Rust.
  - **Vì sao:** Nhóm Group C chỉ chiếm `< 5%` thời gian chờ do chính `pytest` / `Node` / `Pillow` chi phối, nhưng viết lại phần render HTML 1,559 LOC hay xử lý ảnh/JSON-RPC stream sẽ đội kích thước binary, tăng rủi ro lệch giao diện và tốn công bảo trì gấp 4 lần không tương xứng lợi ích.
- **Đã loại 2:** Bắt agent vẫn gọi `py -3 scripts/tdq_*.py` rồi nhờ `tdq_rust_cli.py` bọc sang Rust.
  - **Vì sao:** Thực đo chứng minh mô hình đó gây **Double-Spawn penalty +118 ms** mỗi lệnh (`124.8 ms` vs `6.3 ms` cho `state-get`), triệt tiêu 95% tốc độ của Rust.

## 3b. Năng lực & công cụ

Kết quả đối chiếu từ `skill_inventory.py --match` (`36` skill hoạt động trên `4` gốc Antigravity):

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | DÙNG | Điều phối mở request, chuyển pha và triển khai theo Wave |
| `tdq-spec` | `plugin:tdq-workflow-agy` | DÙNG | Chuẩn hóa Spec 2 vùng, `R14`/`R16`/`R18` và Archify Drill-Down preview |
| `tdq-plan` | `plugin:tdq-workflow-agy` | DÙNG | Lập checkbox plan và kiểm tra DAG wave trước pha `implement` |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | DÙNG | Chạy QC độc lập và xuất báo cáo 4 mục kèm Archify HTML |
| Đã xét 32 skill khác | `builtin` / `plugin` / `user` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước (Step-by-step) ở cửa trước `tdq`:**
  1. **Nhận diện chế độ gọi (`argv[0]` / `argv[1]`):** Nếu `argv[0]` có gốc là `tdq` (bỏ `.exe`), ánh xạ `argv[1]` theo bảng nhóm lệnh (`state`, `finish`, `lint`, `mcp`, `budget`, `archify`, `skill`, `doc`, `timing`, `plan`, `domains`, `config`, `team`, `ccr`, `test`, `setup`, `vision-diff`, ...); nếu là `tdq-dispatch` và `argv[1] != "cli"`, giữ nguyên đường nóng Hook (< 7 ms).
  2. **Đường nóng khóa đọc/ghi nguyên tử (Wave 1–3):** Đọc cấu hình từ `embed`/`~/.tdq`/`docs/tdq`, dùng `fs2`/`FileLock` + ghi tạm + `rename` nguyên tử cho `state.json`, `mcp-policy.json`, `worktrees.json`, tổng hợp `tdq finish` bằng gọi hàm thư viện Rust trực tiếp (`lint_files -> update_worklog -> token_lock_or_verify -> archify_status -> timing_close -> phase_set -> urls_format`) thay vì spawn subprocess.
  3. **Kiểm soát tương thích & chuyển tiếp ngầm (Group C + Break-glass):** Nếu lệnh thuộc Group C (ví dụ `tdq archify render`, `tdq test`, `tdq setup`) hoặc `TDQ_RUST_CLI=0`, xác định `<PLUGIN_ROOT>/scripts/<script>.py` theo thứ tự ưu tiên workspace/plugin đã cài và kế thừa trực tiếp `stdin/stdout/stderr` cùng mã thoát.
- **Độ phức tạp:**
  - Khởi động & định tuyến `tdq`: Time $O(1)$, Space $O(1)$ (`~6.5 ms`).
  - `tdq finish` (N tệp thay đổi): Time $O(\sum \text{bytes}(f))$ một pass trong RAM thay vì $O(K \cdot T_{\text{boot\_python}})$ với $K \in [4, 6]$.
  - `tdq skill --match`: Time $O(S + M)$ quét 4 thư mục gốc `SKILL.md` trực tiếp qua `ignore::WalkBuilder`, không khởi động Python/subprocess thừa trừ khi cần `agy plugin list --json` cache theo `mtime_ns`.
- **Ca góc hiểm:**
  - Đường dẫn Unicode tiếng Việt trên Windows (`core.quotepath=false`, UTF-8 console mode).
  - Binary `tdq-dispatch.exe` đang bị Antigravity khóa file khi nâng cấp (`install.py` xoay `.old.<pid>` + đồng bộ lại `tdq.exe` / hardlink).
  - `tdq state next --brief` khi `phase=idle` nhưng còn `active_request`: phải giữ đúng định dạng `[TDQ:NEXT]` thay vì trả `rc=20`.
  - Lệch hành vi giữa Python shim và Rust mới: giữ `scripts/*.py` làm fallback `single_spawn=True` và chạy ma trận parity test tự động cho cả `stdin/stdout/stderr/exit_code/state.json`.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Trước đây hệ thống giống một quầy tiếp tân Python mất một trăm mili-giây để mở cửa, rồi nhiều việc lại gọi anh thợ Rust phòng trong làm trong sáu mili-giây.
- **Hướng mới:** Kiến trúc mới đặt anh Rust làm quầy một cửa, xử lý chín mươi lăm phần trăm việc hằng ngày tại chỗ, chỉ chuyển việc đặc biệt nặng cho Python hay Node.
- **Thuật ngữ:**
  - **Cửa trước đa năng (Multi-call binary):** Một tệp chạy duy nhất đổi hành vi tùy theo tên gọi hoặc tham số đầu tiên (giống BusyBox hay Git), tránh phình nhiều tệp thực thi.
  - **Double-Spawn (Khởi động kép):** Lỗi tốn thời gian khi một script Python được gọi chỉ để gọi tiếp xuống một tệp Rust qua tiến trình con.
  - **Group C (Chuyển tiếp ngầm):** Nhóm tác vụ ít dùng hoặc phụ thuộc nặng vào thư viện Python/Node mà cửa trước `tdq` tự động đẩy lại về script cũ mà người gọi không cần đổi cú pháp.

## 4. Yêu cầu bắt buộc

- Mọi subcommand Rust mới đều tôn trọng `TDQ_LOG=0` (tắt log ISO-8601 stderr) và `TDQ_PROJECT_DIR`.
- Duy trì 100% tương thích ngược CLI cho `scripts/*.py` thông qua `tdq_rust_cli.py` (`single_spawn=True`), không làm hỏng bất kỳ test hiện hữu nào trong `tests/`.
- Chuẩn hóa đường dẫn & ghi file nguyên tử (UTF-8 without BOM, LF khi ghi Markdown/JSON, lock `state.json` an toàn đa luồng).
- Giữ ngân sách token quy tắc: `plugins/tdq-workflow-agy/rules/AGENTS.md <= 2500 B`, tổng `always-on <= 5000 B`, và cập nhật `docs/tdq/token-budget.json`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- `Chỉ scripts/tdq_state.py được ghi docs/tdq/state.json; mọi nơi khác chỉ đọc qua CLI.` — nay hợp nhất quyền ghi nguyên tử vào Rust `tdq state` kèm lớp shim `tdq_state.py` cùng chung cơ chế lock; chạm ở `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` và `scripts/tdq_state.py`.
- `skills/ chỉ được nhắc tên lệnh của scripts/, cấm chép nội dung script vào skill` — chỉ dẫn mới trong `skills/` dùng ngắn gọn cú pháp `tdq <nhóm> <lệnh>`, không sao chép logic vào Markdown; chạm ở `plugins/tdq-workflow-agy/skills/**`.
- `Changelog giữ dưới trần 500 dòng; mỗi plugin giữ 0 tệp .pyc; giữ log TDQ_LOG=0`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Sai lệch nhỏ về format JSON/text hoặc thứ tự dòng giữa Rust và Python cũ | Gãy caller/parser hoặc rớt test cũ đang assert từng ký tự | Viết bộ **Golden Parity Test** chạy song song bản Rust (`TDQ_RUST_CLI=1`) và bản Python (`TDQ_RUST_CLI=0`), so sánh từng byte `stdout`, `exit_code`, và nội dung `state.json` |
| Nhị phân `tdq-dispatch` vượt 4.5 MB khi nhét nhiều crate mới (ví dụ `http` hay `regex` nặng) | Phình kích thước gói git/plugin trên 3 OS | Không kéo dependency `reqwest`/`tokio`/`hyper`; tái dùng tối đa `serde`, `serde_json`, `regex`, `sha2`, `ignore`, `memchr`, `lexopt` đang có sẵn (chỉ dùng `std::net` gọn cho health check) |
| Luật `doc_lint` `R10` chỉ biết kiểm tra `--flag` trên `.py`, có thể báo giả hoặc bỏ sót cờ sai trên lệnh `tdq` | Đỏ `doc_lint` khi cập nhật `skills/`/`rules/` sang `tdq` | Nâng cấp `doc_lint.py` R10 (và bản `tdq lint` trong Rust) nhận diện hợp đồng trợ giúp cờ từ `tdq --help` / bảng subcommand khai báo tường minh |
| Tốn công build lại nhị phân trên cả 3 hệ điều hành (`Windows`, `Linux`, `macOS`) | Chậm vòng lặp sửa lỗi nếu build đa OS liên tục | Phát triển & chốt parity hoàn chỉnh từng Wave trên Windows trước, sau đó build 1 lượt đồng bộ lên `ubuntu-100-95` (`linux-x86_64` musl) và `mbair` (`darwin-arm64`) |

## 6. QC & Definition of Done

Ngưỡng đo được xác lập theo benchmark thực tế tại `2026-12-01T00:32+07:00` (Windows 11 x64, `N=5` median, `TDQ_LOG=0`).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Độ trễ nhóm lệnh lõi (`tdq state get/next`, `tdq mcp check`, `tdq budget --kiem`) | Trung vị `<= 15 ms` | `tdq_state.py get`: `124.8 ms`; `next --brief`: `126.1 ms`; `token_budget.py`: `96.9 ms` (`tdq-dispatch cli` thô: `6.1–11.4 ms`) | Kiểm tra xem có spawn nhầm subprocess con hoặc lock timeout thừa; cấu hình fast-path skip scan |
| Q2 | Độ trễ nhóm tiện ích nóng (`tdq skill match`, `tdq archify status`, `tdq doc url`, `tdq lint`, `tdq timing status`) | Trung vị `<= 25 ms` | `skill_inventory.py`: `375.5 ms`; `tdq_archify.py status`: `312.9 ms`; `tdq_doc_server.py url`: `162.6 ms`; `tdq_timing.py status`: `124.1 ms`; `doc_lint.py`: `102.2 ms` | Thêm cache theo `mtime_ns` trong `.tdq-runtime/` cho danh sách plugin/transcript hoặc hạ mức gọi `agy plugin list` |
| Q3 | Độ trễ chốt cuối lượt (`tdq finish --files ... --phase ...`) | Trung vị `<= 50 ms`, `0` tiến trình Python con | `tdq_finish.py --help`: `75.2 ms`; chạy thật 4–6 Python con: `600–1,200 ms` | Biến bước `graphify extract` thành tùy chọn không chặn hoặc gộp mọi kiểm lint/budget/phase vào luồng nội bộ Rust |
| Q4 | Độ phủ lời gọi hằng ngày chạy thuần trong Rust | `>= 85%` sau Wave 1+2; `>= 95%` sau Wave 3 (trên tập 5,431 lời gọi mẫu) | `~8%` chạy được một phần trong Rust (chủ yếu vẫn phải qua vỏ Python) | Rà thêm lệnh kế tiếp ở đỉnh Pareto (`tdq_plan_scaffold`, `tdq_team`) đưa vào danh sách kế tiếp |
| Q5 | Đối sánh 1:1 & hồi quy kiểm thử | `100%` khớp giữa Rust và Python trên Golden Parity Tests; `cargo clippy` `0` cảnh báo, `cargo test` `100%` PASS, trọn bộ `pytest` `100%` PASS | Hiện có `76/76` `cargo test` và `2,874 passed` `pytest` trên v2.1.0 | Bật cờ `DELEGATE_EXIT=20` cho đúng nhánh cạnh biên lỗi để rơi mượt về Python không làm gãy người dùng |
| Q6 | Ngân sách kích thước nhị phân & quy tắc gói | `tdq-dispatch.exe <= 4.5 MB`, `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, `0 .pyc`, `agy plugin validate --strict` `0` lỗi | `tdq-dispatch.exe`: `2.96 MB` (`2,964,992 B`); `AGENTS.md`: `2,437 B`; `PYC_COUNTS=0` | Tinh gọn chuỗi embed, gỡ biểu thức regex trùng, tách bảng phụ sang tệp JSON ngoài nếu tiệm cận trần |
| Q7 | Chuyển tiếp ngầm Group C & khóa thoát `TDQ_RUST_CLI=0` | `100%` lệnh Group C (`tdq test`, `tdq archify render`, `tdq setup`, `tdq vision-diff`) chạy đúng khi gọi qua `tdq` trên Windows/Linux/macOS | `0%` qua cửa trước `tdq` (`170.7–312.9 ms` gọi trực tiếp Python) | Sửa resolver tìm `<PLUGIN_ROOT>/scripts/` qua đường dẫn tương đối cạnh nhị phân `../scripts/` hoặc biến môi trường |

DoD: Hoàn thành các Wave mà người dùng duyệt trong §2, đạt đủ `Q1–Q7`, đồng bộ `scripts/` <-> `plugins/tdq-workflow-agy/scripts/` (`0` drift), `docs/architecture/index.html` ở trạng thái `current`, build đủ 3 OS thật và vượt qua QC độc lập + `tdq_simulate_verify.py`.

## 7. Câu hỏi còn mở
(Không còn câu hỏi mở — người dùng chọn phạm vi triển khai Wave 1 / Wave 1+2 / cả 3 Wave và mức QC ngay tại bước duyệt Spec.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-0029-chuyen-lenh-sang-rust-preview.manifest.json -->
<!-- manifest_digest: 5d4ad1e4cb6a7e451ed439107f4e237d460ab18694bbf9aacc1d4d7c25bad49c -->
<!-- tdq-archify-binding:end -->