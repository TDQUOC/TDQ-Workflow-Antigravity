# BRIEF — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Slug: 2026-12-15-0330-tdq-perf-optimization · Lane: full · Work kind: build · Domain: code-build · Persona: Principal Product & Software Engineer
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
> Yêu cầu #55: "okay mà có vẻ sau nâng cấp thì tdq-workflow có vẻ khiến mọi request hoạt động chậm hơn, hãy check giúp tôi xem có phải vậy không và lí do vì sao và report lại cho tôi chưa tự ý chỉnh sửa gì cả"
> Yêu cầu #56: "okay vậy hãy note vào project sau đó mở request deep swarm resreach và phân tích kĩ xem có phương án nào patch cho tdq-workflow để tối ưu lại performance nhanh nhưng vẫn đảm bảo đạt chuẩn và chất lượng không? hãy tổng hợp và self check kĩ và đề xuất full ra chat cho tôi"
> Phản hồi chốt Vòng 1: `1a 2a 3đúng 4 tự lùi mượt`
> Bổ sung tại Spec: "bổ sung thêm là trong tailscale có máy window và linux (100.67.252.79 [<REDACTED>], 100.70.184.78 [<REDACTED>]) hãy build và chạy simulation test kĩ càng và embed bản build rust vào release luôn nhằm đảm bảo hạn chế nhất fallback"

- **Mục tiêu:** Cắt triệt để các điểm nghẽn thời gian thực thi (verify lặp tuần tự, mất cache diff toàn cục, test 1 luồng, lệch bản plugin `2.8.0`/`2.8.1`, MCP `npx -y @latest` 2 lớp, Graphify băm cả `docs/`, worktree Rust thiếu `sccache` và kẹt `[TDQ:TICK]` ngoài repo chính, vòng lặp QC dư thừa và thừa lượt `phase="mode"`), đồng thời giữ nguyên 100% bất biến chất lượng (`soul.md`, `K-1..K-5`, `R1..R21`, `spec-ledger` SHA-bound, tương thích `caveman`/`rtk`/`lsp`/`archify`/`graphify` đa HĐH), và build/test simulation thực tế trên cả macOS, Linux Tailscale (`100.67.252.79`) lẫn Windows Tailscale (`100.70.184.78`), nhúng đủ 4 binary Rust (`darwin-arm64`, `darwin-x64`, `linux-x86_64`, `tdq-dispatch.exe`) cùng `bin-versions.json` vào release.
- **Ràng buộc cứng:** Không làm yếu bất kỳ cổng bảo mật/chất lượng nào; không trỏ chung một `CARGO_TARGET_DIR` giữa các worktree song song (dùng target riêng + `sccache`); phát hành nâng version mới đồng bộ repo + binary macOS/Windows + plugin cục bộ khi xong.

## Hiểu & kiến thức
- Touch table:

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` & `src/storage.rs` | `LSP` `find_references` + `Grep` + đọc trực tiếp | `run_verify_all` chạy tuần tự `M1..Mn`/`Q1..Qn`, lặp subcommand trùng từ `extract_plan_ledger_spec`, gọi diff per entry |
| `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs` & `approve.rs` | `LSP` `find_references` + đọc trực tiếp | `compute_worktree_diff_sha256` băm toàn cây; `approve plan` đứng ở `phase="mode"` nếu thiếu `Mode thực thi:` |
| `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs` & `src/sandbox.rs` | `Grep` + đọc trực tiếp | `target/` 7.9 GB; thiếu `sccache` + `SCCACHE_DIR` trong `collect_sandbox_rw_dirs` |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{guards.rs,rtk.rs}` & `src/cli/mod.rs` | `Grep` + đọc trực tiếp | `check_tick_gates` không miễn worktree Swarm ngoài `.tdq-worktrees/`; `rtk` bọc test fail ở `implement`; `cli/mod.rs` còn fallback exit 20 |
| `scripts/{tdq_test.py,tdq_rust_cli.py,tdq_graphify.py,tdq_mcp_launcher.mjs,tdq_lsp.py,tdq_setup.py,tdq_doc_server.py,rtk_integration.py}` | `Grep` + chạy đo trực tiếp | `workers=1`, `_read_expected_version` bỏ qua `PLUGIN_ROOT/plugin.json`, `tdq_graphify.py` băm `docs/`, `mcp_config.json` bọc `npx -y @latest` |
| `skills/{tdq-qc-report/references/qc.md,tdq-plan,tdq-spec/SKILL.md}` & `plugins/tdq-workflow-agy/` & `tools/build_agy_plugin.py` | Đọc trực tiếp + kiểm tra version | Chuẩn hoá tái sử dụng verify receipt ở `ultra` QC, điền sẵn `Mode thực thi:`, đóng gói & nhúng đủ 4 binary Rust + `bin-versions.json` không `--allow-host-only-skew`, test trên macOS + Linux (`100.67.252.79`) + Windows (`100.70.184.78`) |

- Thiết kế đã chốt: Triển khai đầy đủ cả 3 đợt (`P0 + P1 + P2`), xem chi tiết chứng cứ & ma trận xung đột tại `docs/tdq/research/2026-12-15-0330-tdq-perf-optimization.md` (`mem-d8c87485`).

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | `NỀN` | Quy trình gốc dẫn `analyze -> spec -> plan -> implement -> qc -> report` |
| `tdq-spec` | `plugin:tdq-workflow-agy` | `NỀN` | Lập Đặc tả `§1..§7` chuẩn `R14/R16/R18/R19/R20` + Archify BA preview |
| `tdq-plan` | `plugin:tdq-workflow-agy` | `NỀN` | Lập Plan 1-1 `M1..Mn` + phân tích wave & benchmark |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Chạy `QC-CODE`, `tdq_verify`, Dual-Surface Report & `TDQ-PRES` |
| `tdq-setup` | `plugin:tdq-workflow-agy` | `NỀN` | Tham chiếu cơ chế kiểm tra MCP/LSP/công cụ cài đặt trên máy |
| `swarm` | `builtin` | `DÙNG` | Đã chạy Swarm research 3 luồng đọc & có thể tái dùng khi thực thi song song theo nhánh |
| `swarm_pane` | `builtin` | `DÙNG` | Đồng bộ Overview UI trong phiên Swarm đang chạy |
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | `DÙNG` | Kiểm tra Archify HTML preview & báo cáo trực quan ở pha Spec/QC |
| `inspect-in-devtools` | `plugin:chrome-devtools-plugin` | `DÙNG` | Hỗ trợ inspect giao diện Archify HTML nếu cần ở bước QC UI |
| `a11y-debugging` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — tối ưu CLI/hook/test harness, không sửa UI cần kiểm toán WCAG chuyên sâu |
| `cookie-debugging` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — không xử lý cookie/auth trình duyệt |
| `debug-optimize-lcp` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — tối ưu Core Web Vitals trang web chứ không phải Rust/Python CLI |
| `memory-leak-debugging` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — không truy vết JS heap/OOM trình duyệt |
| `troubleshooting` | `plugin:chrome-devtools-plugin` | `KHÔNG` | `khác lĩnh vực` — chỉ dùng khi kết nối Chrome DevTools MCP gặp lỗi |
| `google-antigravity-sdk` | `plugin:google-antigravity-sdk` | `KHÔNG` | `khác lĩnh vực` — dự án thuần CLI/hooks nội bộ TDQ, không dùng Python ADK/AGY SDK |
| `agy-customizations`, `antigravity-guide`, `automation`, `conversations`, `generative_ui`, `mcp-app-development`, `migrate-agent-settings`, `migrate-workflows`, `permissioned-github`, `plugin`, `run-workflow`, `swarm_monitor`, `swarm_narrator`, `ui-plugin-navigation` | `builtin` | `KHÔNG` | `khác lĩnh vực` — không nằm trong phạm vi tối ưu Rust/Python hooks, verify, test, MCP launcher và tài liệu chuẩn TDQ |

### Phạm vi đã chốt
- B3 & Archetype (`L3`, `A3 pipeline-cli + A5 internal-refactor`):
  - **Bucket 1 — Core Ask (`Now`):** Khử trùng lặp & song song hoá `tdq verify`, băm phạm vi cone `M<k>` (giữ global hash cho `Q<n>`), mặc định `pytest -n auto`, sửa `_read_expected_version` + đồng bộ version, ghim MCP local bin bỏ nested `npx -y @latest`, sửa `.graphifyignore` trong `tdq_graphify.py`.
  - **Bucket 2 — MVP+ Recommended (`Now`):** `RUSTC_WRAPPER=sccache` với target riêng theo worktree/slot + sandbox RW cho `SCCACHE_DIR` (fallback mượt khi thiếu), miễn `[TDQ:TICK]` cho Swarm `branch` tách biệt có `Chạm:` rời nhau, tắt `rtk` nén test failures ở `implement` + đồng bộ Rust/Py, tối ưu `ultra` QC bằng truyền verified receipts + pre-fill `Mode thực thi:`, cache Tailscale 60s + `win32` guard + dedup LSP doctor.
  - **Bucket 3 — Deferred & Traps (`Later / Mitigated`):** Loại trừ hoàn toàn phương án gộp chung một `CARGO_TARGET_DIR` toàn cục (gây `.cargo-lock`/`.rlib` race), chưa chuyển test sang `pytest-testmon` ép buộc để tránh sai phụ thuộc động (ưu tiên cone + `xdist` ổn định trước), chưa bỏ `cargo test` toàn kho ở cổng `Q<n>`.
- Mặt CHỌN: Làm trọn gói 3 đợt `P0 + P1 + P2`, đa luồng mặc định + cone `M<k>` (giữ `Q<n>` toàn kho), giữ `rtk` tắt khi test thất bại, fallback mượt nếu thiếu công cụ ngoài, đồng bộ release macOS/Windows + plugin cục bộ.
- Mặt LOẠI: Không chia sẻ một `CARGO_TARGET_DIR` chung giữa các nhánh song song; không bỏ cổng `tron-bo` ở `Q<n>`, không hạ chuẩn `spec-ledger` hay `Chạm:`, không chạm tính năng mở rộng ngoài hệ TDQ.
- Bối cảnh: Kho mã TDQ Workflow v2.8.1 (`timing.jsonl` `v2.5-v2.6` 49.8m -> `v2.7-v2.8` 184.6m; `target/` 7.9 GB; plugin local đang lệch `2.8.0`).
- Mức đầu tư suy ra: `đầy đủ` (`muc_qc=ultra`) — vì chạm lõi Rust `PreToolUse`/state gates/sandbox và đường ống `verify`/QC.

### Giả định & Bẫy
- Giả định 1 (đã xác nhận): Đợt nâng cấp này sẽ bump version mới, rebuild binary macOS/Windows, đồng bộ plugin cài trên máy (`~/.gemini/config/plugins/tdq-workflow-agy/`) và tắt `rtk` nén cho lỗi test ở cả `implement` lẫn `qc`.
- Giả định 2 (bẫy công cụ): `sccache`, `cargo-nextest` hoặc `pytest-xdist` có thể chưa cài sẵn trên mọi máy -> mọi tối ưu dựa trên công cụ ngoài PHẢI phát hiện khả dụng và tự lùi mượt về runner gốc kèm một dòng log/cảnh báo chuẩn (`TDQ_LOG=0` tôn trọng).
- Bẫy 3 (`CARGO_TARGET_DIR` race): Tuyệt đối không trỏ chung một `CARGO_TARGET_DIR` qua biến môi trường cho các Swarm branch song song; dùng per-slot `target/` + `sccache` (`SCCACHE_BASEDIRS`).
- Bẫy 4 (Cone under-approximation): Băm diff hẹp theo `M<k>` chỉ áp dụng cho `M<k>` và PHẢI kéo thêm file test liên quan + danh sách hub lõi (`Cargo.toml`, `hooks.json`, `storage.rs`, `tdq_state.py`, `guards.rs`, `gates.rs`), trong khi `Q<n>` luôn khóa bằng `worktree_diff_sha256` toàn kho.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã đối chiếu SOTA (`cargo-nextest`, `sccache`, Turborepo/Bazel, `pytest-testmon/xdist`, Anthropic Context Eng & MCP) tại `docs/tdq/research/2026-12-15-0330-tdq-perf-optimization.md` |
| Interview | BỎ | Miễn qua `--no-ask-reason followup`: Vòng 1 đã trả lời verbatim trong chat (`1a 2a 3đúng 4 tự lùi mượt`), nhưng Antigravity Stop hook chưa đọc schema `source="MODEL"` (`analyze_chat_turns=0`) nên vá trong Spec |
| QC độc lập (agent) | CÓ | `muc_qc=ultra` — chạm lõi Rust `PreToolUse`, `verify_cmd`, `sandbox`, `tdq_test`, launcher đa HĐH |

## Hỏi đáp
<!-- interview-skip: followup — Round 1 discovery completed verbatim in plain chat (`1a 2a 3đúng 4 tự lùi mượt`); Antigravity Stop hook did not parse `source=MODEL` / `PLANNER_RESPONSE` transcript (`analyze_chat_turns == 0`), documented as in-scope fix. -->
- Round 1 (`2026-12-15T03:49:00+07:00`):
  - Q1 Phạm vi vá (`1A` trọn gói 3 đợt vs `1B` chỉ đợt P0) -> User chọn **`1A`** (triển khai đầy đủ P0 + P1 + P2).
  - Q2 Song song test & băm vùng (`2A` đa luồng + cone `M<k>`, `Q<n>` toàn kho vs `2B` tuần tự) -> User chọn **`2A`**.
  - Q3 Giả định bump version + sync plugin/binary macOS/Windows + giữ tắt `rtk` nén test fail ở `implement` -> User xác nhận **`đúng`**.
  - Q4 Kịch bản hỏng thiếu `sccache`/`xdist`/`nextest` -> User chọn **`tự lùi mượt`** (auto fallback về biên dịch/test gốc kèm cảnh báo thay vì chặn dừng).
