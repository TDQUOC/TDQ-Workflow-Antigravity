# BRIEF — Phân tích gốc rễ nhiễu `lech_spec` & Thiết kế cơ chế lọc 2 làn SDD 2.0

Ngày: 2026-12-15 · Slug: `2026-12-15-2216-lech-spec-noise-rca` · Lane: full · Work kind: investigate · Domain: deep-research · Persona: Principal Research & Root-Cause Lead
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
"okay tôi muốn mở request phân tích và tổng hợp kĩ tại sao hay bị lỗi lệch spec như này và cần cho tôi biết nguyên nhân và đề xuất sửa để chỉ cần duyệt lệch spec với những cái thật sự lệch như đợt trên thấy báo thật sự chỉ có 2 mục lệch còn lại thì ko phải mà vẫn bị list ra rất nhiều" · kèm ảnh phân tích 4 nhóm nguyên nhân trước đó (`hooks/rust/tdq-dispatch/`, `spec-ledger`, `lech_spec`) và phản hồi Vòng 1 chốt phương án `1a 2a 3 đúng nhưng ý tôi là với log hoặc test file QC thì ko gây báo lỗi lệch spec chỉ warning thôi, còn lệch spec thật thì vẫn phải báo 4 auto commit backup và tự động đẩy mục đó lên danh sách lệch thật để duyệt ở cuối`.

## Hiểu & kiến thức
- Bảng vùng đọc mã nguồn & bằng chứng đối chiếu (chỉ đọc ở `investigate`):

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/storage.rs` | `Grep` + đọc trực tiếp (`L1753-2587, L2915-2941`) | Định nghĩa `SDD2_MIRROR_PAIRS`, `CORE_HUB_FILES`, `is_exempt_scope_path`, `iter_plan_tasks_and_dod` bỏ qua `## QC vòng N`, `check_git_diff_scope` |
| `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs` & `lifecycle.rs` | `Grep` + đọc trực tiếp (`gates:444-565,620`, `lifecycle:420-555`) | `check_git_diff_scope_state` & `check_report_ledger_gate` tách rời `lech_spec`; `cmd_lech` gộp `scope/metric/behavior` vào 1 danh sách chặn `idle` |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` | `Grep` + đọc trực tiếp (`L1575-1617`) | `check_cham_scope_guard` chặn sửa tệp ở `implement`/`qc` nếu thiếu trong `Chạm:` hoặc `lech_spec(scope)` |
| `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` & `plan_cmd.rs` | `Grep` + đọc trực tiếp (`verify_cmd:298`, `plan_cmd:3687-3715`) | `split_safe_and_subcommands` tách lệnh `&&` khi thực thi, nhưng `plan --check-all` chưa tiền kiểm khô cú pháp/đường dẫn/cờ `Test:` trước khi khóa `spec-ledger` |
| `scripts/{tdq_verify,tdq_state_gates,tdq_plan_scaffold,tdq_meta_gate}.py` | `Grep` + đọc trực tiếp | Bản parity Python của `storage.rs`/`gates.rs` và cổng `tdq_meta_gate` trần quét `~637` dòng Việt cũ |
| `docs/tdq/reports/2026-12-*.md` | Đọc trực tiếp (`19` báo cáo trọng tâm trong `24` báo cáo tháng 12 / `239` tổng lịch sử) | Thống kê thực nghiệm trước vs sau `SDD2_MOC`: `39/41` (`95.1%`) mục sau SDD 2.0 là nhiễu phạm vi `--kind scope`, chỉ `2/41` (`4.9%`) là lệch thật |

- **Thiết kế đã chốt (`investigate` -> sẵn sàng `escalate-to-build`):** Phân 2 làn rạch ròi giữa **lệch đặc tả thật** (chặn & bắt buộc user duyệt: đổi ngưỡng `metric`, đổi yêu cầu `behavior`, bỏ qua cổng, chạm tệp lõi `CORE_HUB_FILES` mở rộng gồm cả `plan_cmd`/`lifecycle`/`approve`/`verify_cmd`/`tdq_meta_gate`/`doc_lint`/`bin/*`/`prebuilt/**`/`tools/patches/agy_*` ngoài `Chạm:`, hoặc sửa file sản phẩm ngoài luồng) và **phát sinh vận hành / log / test file QC** (chỉ ghi `scope_audit_warnings` mức cảnh báo không chặn `idle`, gồm test Python `tests/**` / Rust `hooks/rust/**/tests/**` hoặc module `#[cfg(test)]`, file `log` trong `docs/tdq/logs/**` + `artifacts/**`, tệp dẫn xuất SSOT xác thực `docs/architecture/` + `scripts/defaults/token-budget.json`, và vá `QC vòng N` không chạm Hub). Khi vá QC buộc chạm tệp lõi `Hub` ngoài `Chạm:`, CLI ngoài `PreToolUse` thực hiện **auto-commit backup cô lập** qua `GIT_INDEX_FILE` + `update-ref` trước khi sửa và tự động thăng cấp mục đó vào danh sách `lech_spec` thật chờ duyệt ở cuối. Bổ sung tiền kiểm lệnh `Test:` lúc `plan --check-all` (`split_safe_and_subcommands`) và nối `check_report_ledger_gate` với `lech_spec` đã duyệt gắn `entry.id` + `git_head`/`diff_sha256` tươi. Chi tiết nguồn trích dẫn: [research.md](../research/2026-12-15-2216-lech-spec-noise-rca.md) và [sources.jsonl](../artifacts/2026-12-15-2216-lech-spec-noise-rca/sources.jsonl).

### Năng lực dùng được
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | plugin:`tdq-workflow-agy` | `NỀN` | Điều phối phân tích, phỏng vấn bảng thuần và memory `deep-research` |
| `tdq-spec` | plugin:`tdq-workflow-agy` | `NỀN` | Soạn Spec `investigate` theo chuẩn `R16`/`R18`/`R19` và `QC-RES` |
| `tdq-qc-report` | plugin:`tdq-workflow-agy` | `NỀN` | Kiểm định `QC-RES`, xuất báo cáo HTML `archify-drilldown` và trình bày `TDQ-PRES` |
| `26 skills khác` (`chrome-devtools`, `a11y-debugging`, `swarm`, `plugin`, v.v.) | built-in / plugin | `KHÔNG` | khác lĩnh vực |

### Phạm vi đã chốt
- **B3 & Archetype (`L2`, `non-code: deep-research`):**
  - *Core Ask (`Now`):* Phân tích thực nghiệm tại sao `lech_spec` phát sinh ồ ạt sau SDD 2.0 (`16`, `5`, `20` mục) và thiết kế chuẩn lọc để chỉ giữ lại các lệch thật cần duyệt.
  - *MVP+ Recommended (`Now`):* `[H|S|M]` Thiết kế phân 2 làn cảnh báo (`warning`) vs chặn (`block`) kèm bộ chống lách giả mạo đường dẫn test/log; `[H|M|M]` Thiết kế `auto-commit backup` trước khi vá `Hub` ngoài `Chạm:` + thăng cấp tự động lên `lech_spec`; `[M|S|L]` Thiết kế tiền kiểm lệnh `Test:` lúc `plan --check-all` và rà sàn vật lý `R14`.
  - *Deferred & Rabbit Holes (`Later`):* Toàn bộ chỉnh sửa mã nguồn Rust/Python (`hooks/rust/`, `scripts/`, `tests/`) hoãn sang nhánh `build` sau khi người dùng xem báo cáo thiết kế và cho phép `escalate-to-build`.
- **Mặt CHỌN:** Đọc/đối chiếu mã nguồn Rust-Python, thống kê báo cáo lịch sử, nghiên cứu chuẩn Policy-as-Code (`warn` vs `deny`, `CODEOWNERS`, `linguist-generated`, `NIST SP 800-204D`), xuất tài liệu phân tích + bản thiết kế kiến trúc sẵn sàng triển khai (`docs/tdq/{research,artifacts,spec,plan,qc,reports}/`).
- **Mặt LOẠI:** Tuyệt đối không sửa tệp mã nguồn sản phẩm, cấu hình hook, nhị phân, hay test trong suốt pha `investigate` khi chưa có lệnh nâng cấp sang `build`.
- **Bối cảnh:** Dữ liệu nội bộ kiểm kê từ `19` báo cáo tiêu biểu trong `24` báo cáo tháng 12/`239` báo cáo lịch sử (trong đó `39/41 = 95.1%` mục hậu-SDD2 là nhiễu `--kind scope`), đối chiếu với `>= 9` nguồn web độc lập bên ngoài.
- **Mức đầu tư suy ra:** đầy đủ — vì đây là thiết kế sửa lỗi mang tính hệ thống của bộ máy `SDD 2.0`, nếu nới lỏng thiếu hàng rào chống giả mạo sẽ phá vỡ bảo mật `Chạm:` Fail-Closed.

### Giả định & Bẫy
- **Bẫy 1 (Giả mạo đường dẫn miễn kiểm `log`/`test`):** Nếu cho tệp log hoặc bài test QC đi qua cảnh báo (`warning`) chỉ dựa vào đuôi tên file (ví dụ tạo file thực thi trong `scripts/` mang tên `*test*` hoặc `.log` chứa logic import), tác nhân có thể lách `Chạm:` guard. Cách chặn: quy chuẩn chặt theo cấu trúc thư mục test hợp lệ (`tests/`, `hooks/rust/**/tests/`, `#[cfg(test)]` hoặc phần tử `mod tests`), khóa riêng `docs/tdq/logs/` + `docs/tdq/artifacts/` cho log/chứng cứ, và tuyệt đối không miễn cho file mã nguồn runtime hay `CORE_HUB_FILES`.
- **Bẫy 2 (Auto-commit backup trên cây làm việc bẩn hoặc `detached`/`worktree`):** Nếu `auto-commit backup` chạy `git add -A` bừa khi đang có tệp tạm/bí mật (`.env`, `.lock`, hoặc sửa dở ở nhánh chính), sẽ vô tình đóng gói rác hoặc làm lệch `worktree_diff_sha256` trước khi sửa Hub. Cách chặn: sao lưu bằng nhánh/tag git nhẹ hoặc commit cô lập chỉ trên working tree đã lọc bí mật (`is_secret_blocked_path`) và gắn mã `backup_ref` vào bản ghi `lech_spec` để hoàn tác 1 bước (`lech bac`).
- **Bẫy 3 (Mâu thuẫn chuẩn `warn` vs `deny` với mệt mỏi duyệt):** Nếu giữ quá nhiều ngoại lệ trong danh sách duyệt chính, người dùng tiếp tục duyệt theo thói quen ("rubber-stamp") làm mất tác dụng phát hiện lệch thật; ngược lại nếu hạ tiêu chí lệch ngưỡng hoặc chạm `Hub` xuống `warning`, hệ thống mất tính Fail-Closed. Cách chặn: chia cứng theo ma trận 2 làn và buộc `lech list` chỉ đếm các mục `blocking` khi gác cổng `idle`.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Cần đối chiếu đa nguồn chuẩn Policy-as-Code (`warn` vs `deny`), quản trị monorepo (`CODEOWNERS`, `linguist-generated`) và chống mỏi cảnh báo |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần (`analyze_chat_turns >= 1`), chốt xong ranh giới `warning` cho log/test QC và `auto-commit backup` cho `Hub` |
| QC độc lập (agent) | CÓ | Yêu cầu bật `muc_qc=ultra` (`QC-RES`), chạy phản biện `PRE-SPEC-UX-AUDIT` và kiểm định độc lập `tdq-qc-tester` + `tdq-reviewer` trước báo cáo |

## Hỏi đáp
- Round 1 (2026-12-15T22:18:00+07:00): Hỏi 4 điểm: (1) Tách 2 làn rạch ròi (`1A Đề xuất`) vs giữ gom nhóm (`1B`); (2) Mức độ sâu (`2A Đề xuất`: RCA + thiết kế kiến trúc sẵn sàng nâng cấp `build` vs `2B`: định hướng cấp cao); (3) Giả định miễn cho log/test/mirror/QC không chạm Hub; (4) Kịch bản hỏng khi QC buộc chạm `Hub` ngoài `Chạm:` (`auto-push lên lệch thật` vs `dừng giữa QC`) · Lựa chọn nguyên văn của user: `"1a 2a 3 đúng nhưng ý tôi là với log hoặc test file QC thì ko gây báo lỗi lệch spec chỉ warning thôi, còn lệch spec thật thì vẫn phải báo 4 auto commit backup và tự động đẩy mục đó lên danh sách lệch thật để duyệt ở cuối"` · Hệ quả đã chốt: giữ `lech_spec` chặn duyệt cho lệch thật + `Hub` (kèm auto-commit backup trước khi sửa `Hub`), tách `log` và `test file QC` sang làn cảnh báo (`warning`) không gây lỗi chặn `lech_spec`, và thiết kế đầy đủ sẵn sàng nâng cấp sang `build`.
