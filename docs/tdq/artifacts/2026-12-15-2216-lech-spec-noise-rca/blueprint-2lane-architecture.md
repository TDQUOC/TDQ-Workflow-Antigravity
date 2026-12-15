# Architecture Blueprint — SDD 2.0 2-Lane `lech_spec` Governance & Isolated Hub Backup (`escalate-to-build` Ready)

Ngày: 2026-12-15 · Request: `2026-12-15-2216-lech-spec-noise-rca` · Spec: `../spec/2026-12-15-2216-lech-spec-noise-rca.md` (v1.1)
Target Baseline: `SDD 2.0` (`v2.8.1`, Charter `K-1..K-5`) · Readiness: Sẵn sàng chuyển pha `escalate-to-build` (đã vá `QC vòng 1`)

---

## 1. Kiến trúc Phân loại Phạm vi 4 Tầng (`Orderly Precedence Classifier`)

Mọi kiểm tra tệp tại `PreToolUse` (`guards.rs`) và `check_git_diff_scope` (`storage.rs` / `tdq_verify.py`) chạy qua **một hàm phân loại thống nhất theo thứ tự từ trên xuống (Resolve+Fold -> Tier 0 -> Tier 3 -> Tier 2a -> Tier 1 -> Tier 2b/2c/2d -> Approved `Chạm:` -> Tier 4)** để luật bảo vệ tầng cao không bao giờ bị ngoại lệ tầng thấp phủ bóng:

```text
classify_scope_path(raw_rel, phase, req_ctx, op_kind[pre_tool_use | git_diff], cwd)
  1. [Resolve Workspace-Confined & Canonical Fold FIRST (before Tier 0/2a/1)]
     - Reject empty, NUL, leading '/', backslash escapes outside repo, drive prefixes.
     - Run `resolve_rel_within_workspace` FIRST so intra-workspace dot-dots like `./src/../src/a.py`
       (verified by `tests/test_sdd2_p1_ledger.py:502-503`) collapse cleanly to `src/a.py` -> ALLOW;
       FAIL-CLOSED immediately if `..` escapes workspace root OR climbs out of an exempt directory (`docs/tdq/../../scripts/...`).
     - Apply unified `fold_scope_case` across BOTH Rust (`cfg!(any(windows, target_os = "macos"))`) and Python (`_CASE_INSENSITIVE`),
       AND lowercase extension matching (`.to_ascii_lowercase()`) on ALL OSes including Linux (`storage.rs:1990`) before Tier 0/2a!

  2. [Tier 0 — Fail-Closed Security & Protected TDQ Internals]
     - Reject ANY symlink component (`fs::symlink_metadata().file_type().is_symlink()` / `lstat` / git mode `120000`).
     - Reject secret patterns (`is_secret_blocked_path`: `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`).
     - Reject direct agent writes to single-writer TDQ/VCS internals:
       `docs/tdq/state.json`, `docs/tdq/STATE.md`, `docs/tdq/mcp-policy.json`,
       `docs/tdq/.tdq-runtime/**`, `docs/tdq/memory/**`, `.git/**`,
       `.tdq-runtime/**`, `memory/**`, `docs/tdq/artifacts/*/scope-warnings.jsonl`.
     -> Return: DENY (PreToolUse) / BLOCKING_VIOLATION (git_diff).

  3. [Tier 3 — Expanded CORE_HUB_FILES (Evaluated BEFORE Tier 1 & Tier 2)]
     - Match expanded anchored CORE_HUB_FILES + SDD2 mirror_variants + glob prefixes (`bin/*`, `plugins/tdq-workflow-agy/bin/*`, `prebuilt/**`, `tools/patches/agy_*`).
     - If declared in approved `plan.md` `Chạm:` across `implement | qc | report`:
       -> ALLOW in `git_diff` (`gates.rs:470` diffs `nhanh_goc..HEAD` + worktree, so declared `Chạm:` Hubs edited during `implement` MUST stay valid across `implement | qc | report`);
       -> PreToolUse: ALLOW when `phase == "implement"` (and when already declared in approved `plan.md` `Chạm:` or bounded `Chạm:`); DENY in `qc` ONLY when UNDECLARED in approved `plan.md` `Chạm:`.
     - Else if active `lech_spec` has `kind == "hub_scope"`, `target == norm_rel`, `trang_thai in ("cho", "duyet")`, valid `backup_ref`:
       -> PreToolUse: ALLOW single target; git_diff: TRACKED_BLOCKING_DEVIATION (`cho` still blocks `phase=idle`).
     - Else (undeclared Hub edit):
       -> PreToolUse: DENY with remediation `tdq state lech hub-backup --file <rel_path> --reason "<why>"` (`0` git spawn in hook, `<= 15 ms` `K-3`).
       -> git_diff: BLOCKING (`requires_hub_backup_and_lech_spec`).

  4. [Tier 2a — Log & Artifact Streams Under `docs/tdq/{logs,artifacts}/**` (BEFORE Tier 1 `docs/tdq/**`)]
     - Any file under `docs/tdq/logs/**` or `docs/tdq/artifacts/**` is intercepted here so upper-case `.LOG` / `.JSONL` or `.sh`/`.py` on Linux NEVER leaks into Tier 1 `docs/tdq/**` Free Exempt!
     - Under `docs/tdq/logs/**`: accept ONLY clean `{.log, .jsonl}` (checked via `.to_ascii_lowercase()`): reject NUL, `#!`, broken JSONL, or code signatures (`import `, `from ... import`, `def `, `fn `, `pub fn `, `use ...::`, `<script`, `eval(`, `exec(`). Valid -> `WARNING_ONLY` (`scope_audit_warnings`); invalid/executable (e.g. `.sh`/`.py`/forged `.LOG`) -> DENY / Tier 4 BLOCKING.
     - Under `docs/tdq/artifacts/**`: `{.log, .jsonl}` undergo identical payload validation (`WARNING_ONLY` when clean, `DENY` if forged), while declared non-log artifact docs (`.md`, `.json`, `.ev.jsonl`, `.py` read-only audit scripts outside runtime dirs when clean) pass Tier 2a validation to Tier 1.

  5. [Tier 1 — Free Exempt]
     - Match remaining `docs/tdq/**` (excluding Tier 0 `.tdq-runtime/**`, `memory/**`, `state.json`, `STATE.md`, `scope-warnings.jsonl` & Tier 2a `{logs,artifacts}`) or `docs/workinglog/**`.
     - Return: ALLOW_FREE_EXEMPT (`0` warning, `0` `lech_spec`).

  6. [Tier 2b/2c/2d — Warning-Only (`scope_audit_warnings`, Non-Blocking for `phase=idle`)]
     - Note: Declared `implement` `Chạm:` or `related_tests` during `implement` continues as ALLOW_DECLARED.
     - (2b) Valid QC Test Files (NEVER general `is_test_rel_path` / `*test*` wildcard):
          - Python: `^tests/.*\.py$` (excluding `__pycache__`/`.pyc`).
          - Rust integration tests: `^hooks/rust/[^/]+/tests/.*\.rs$`.
          - Rust module test files: `^hooks/rust/.*/src/.*/tests\.rs$` verified with:
            (i) file-top `#![cfg(test)]` OR comment-stripped active `#[cfg(test)] mod tests;` in sibling `mod.rs` (ignoring `//` & `/* */` comments; zero un-gated `mod tests;` / `pub mod tests;`), AND
            (ii) zero un-gated runtime export items inside `tests.rs` itself when sibling `mod.rs` lacks `#[cfg(test)]`.
          -> PreToolUse: ALLOW (`tests/test_sdd2_p1_ledger.py:506`); git_diff (undeclared or `qc`): `WARNING_ONLY` (`scope_audit_warnings`).
     - (2c) SSOT-Derived Outputs (`docs/architecture/**`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`):
          -> PreToolUse manual edits during `qc` or undeclared `implement`: DENY; git_diff: `WARNING_ONLY` ONLY IF `archify_status::check_master_status == "current"` or `token-budget --kiem` + 3-way LF match passes; else TIER 4 BLOCKING.
     - (2d) Bounded Non-Hub Fixes Declared Under `## QC vòng N`:
          -> Extracted strictly from explicit `- Chạm:` / `- Files:` lines inside `## QC vòng N` ONLY when `!is_core_hub_file`, passes `validate_lech_scope_target`, count `<= 10`/round, non-Hub. Also update `read_plan_allowed_files_for_guard` (`storage.rs:2798-2808`) so during `phase == "qc"` when `spec-ledger.json` already exists, it merges `ledger.allowed_files` with bounded non-Hub `## QC vòng N` files from `plan_file` (instead of returning before reading `## QC vòng N`).
          -> `WARNING_ONLY` (`scope_audit_warnings`) in `qc`/`idle`.

  7. [Tier 4 — Hard-Blocking `lech_spec`]
     - Everything else: `metric` threshold deviations, `behavior`/`gate` deviations, undeclared runtime files in `implement`, `*test*` inside `scripts/`/`plugins/**/scripts/`/`src/*_test.rs`, un-gated `*/tests.rs`, unverified SSOT edits, forged logs/sh under `docs/tdq/logs/**`.
     - Return: DENY (PreToolUse) / BLOCKING `lech_spec` (`cho`).
```

---

## 2. Bản đồ Đồng bộ Rust <-> Python (`K-1` 100% Parity Map)

| Khối chức năng | Rust Authoritative (`hooks/rust/tdq-dispatch/src/`) | Python Mirror (`scripts/`) | Thay đổi cốt lõi khi nâng cấp `build` |
|---|---|---|---|
| Hub & Mirror Definitions | `storage.rs:1753-1772, 2944-2962` | `tdq_verify.py:45-64, 885-899` | Mở rộng `CORE_HUB_FILES` phủ đủ cả mô-đun chia tách (`33+` mục), nâng cấp glob matcher (`*`, `**`) và bảo vệ cả `plugins/tdq-workflow-agy/bin/*` |
| Unified Resolve & Case Normalization | `storage.rs:1962-1995, 2706, 2916-2941, 3080-3086` | `tdq_verify.py:187-190, 678, 859-877, 983-987` | Gọi `resolve_rel_within_workspace` trước để giữ `./src/../src/a.py` (`test_sdd2_p1_ledger.py:503`), thêm `fold_scope_case` (`windows \|\| macos`), hạ chữ thường đuôi `.log`/`.jsonl` trên cả Linux, chặn `..` thoát kho & `symlink_metadata()` / mode `120000` |
| Test Classifier Hardening | `storage.rs:2964-2986` (`is_test_rel_path`) + `mod.rs` AST strip | `tdq_verify.py:901-914` | Tách hẳn `is_valid_qc_test_file`; bỏ comment `//`/`/* */` ở `mod.rs` anh em trước khi kiểm `#[cfg(test)] mod tests;` và cấm export runtime thô trong `tests.rs` |
| Extractors (`Chạm:` & `QC vòng N`) | `storage.rs:1743-1751, 2155-2268, 2462-2587, 2798-2822` | `tdq_verify.py:44, 323-386, 486-588`, `tdq_state_gates.py:1148` | Thêm `extract_paths_from_scope_line` cho tệp gốc (`is_file()`), mở rộng `extract_lech_scope_targets` cho `hub_scope`, hợp nhất bounded non-Hub `## QC vòng N` trong `read_plan_allowed_files_for_guard` khi `qc` |
| PreToolUse Guard | `events/pre_tool_use/guards.rs:1575-1689` | N/A (gọi qua Rust) | Giữ tra cứu `O(1)` `<= 15 ms` (`K-3`), miễn Hub đã khai `Chạm:`, từ chối Hub ngoài `Chạm:` kèm `tdq state lech hub-backup` |
| `lech` CLI, `hub-backup` & `lech bac` | `cli/state_cmd/lifecycle.rs:418-577`, `schema.rs` | `tdq_state_lifecycle.py:863-955, 1319-1328`, `tdq_state_io.py` | Dùng `id` số nguyên (`u64`/`int`), thêm `cmd_lech_hub_backup` (hỗ trợ cả file mới `pre_edit_blob_sha=null` & giữ mode `100644/100755`), `build_lech_item` mang `entry.id`/`waiver_kind`/`target`, và `lech bac` khôi phục 1 tệp + xóa sạch receipt |
| Gates (`report`, `diff`, `idle`) | `cli/state_cmd/gates.rs:376-623` | `tdq_state_gates.py:1148-1280` | Giữ `Chạm:` Hub hợp lệ qua `implement \| qc \| report`, ghi `scope_audit_warnings` vào JSONL, giữ `phase=idle` chặn chỉ `cho`, xử lý `snap.is_none()` và đối soát 4 điều kiện ở `check_report_ledger_gate` |
| Plan `Test:` Dry-Validator & `--waiver` | `cli/plan_cmd.rs:3687-3716`, `cli/verify_cmd.rs:298-357`, `cli/state_cmd/approve.rs:725-850` | `tdq_plan_scaffold.py:1582-2123`, `tdq_verify.py:1335-1393` | Hàm `extract_plan_dry_check_entries` giữ nguyên 1-arg `extract_plan_ledger_spec`, skip cờ Python (`-B/-X/-u/-E/-s`), bắt `--files` khác rỗng, kiểm sàn `R14`, đóng băng `fallback_cmd_sha256` ở `approve plan` cho `tdq verify --waiver` |

---

## 3. Danh mục `CORE_HUB_FILES` Mở rộng & Chống giả mạo

### 3.1 Mở rộng `CORE_HUB_FILES` (Rust & Python Đồng nhất)
Giữ 11 mục hiện có (neo chuẩn) + bổ sung đầy đủ cả các **mô-đun chia tách thực thi**, kiểm chuẩn, nhị phân và bộ sinh mã đang có trên đĩa:
- **Hiện có (neo chuẩn `11` mục):** `hooks/rust/tdq-dispatch/Cargo.toml` (`+ Cargo.toml`), `hooks.json`, `plugins/tdq-workflow-agy/hooks.json`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `scripts/tdq_verify.py`, `scripts/tdq_state_gates.py`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `scripts/tdq_sandbox.py`.
- **Bổ sung đầy đủ (`23` mục/nhóm thực tế):**
  1. `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`
  2. `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs`
  3. `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs`
  4. `hooks/rust/tdq-dispatch/src/cli/state_cmd/schema.rs`
  5. `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`
  6. `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`
  7. `hooks/rust/tdq-dispatch/src/cli/archify_status.rs`
  8. `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/**`
  9. `hooks/rust/tdq-dispatch/src/cli/team_cmd/**`
  10. `hooks/rust/tdq-dispatch/src/events/pre_tool_use/swarm_scope.rs`
  11. `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`
  12. `hooks/rust/tdq-dispatch/src/events/pre_tool_use/plan_grants.rs`
  13. `scripts/tdq_state_lifecycle.py` (+ mirror plugin)
  14. `scripts/tdq_state_io.py` (+ mirror plugin)
  15. `scripts/tdq_plan_scaffold.py` (+ mirror plugin)
  16. `scripts/tdq_meta_gate.py` (root-only; phòng thủ cả copy plugin)
  17. `scripts/doc_lint.py` (+ mirror plugin)
  18. `scripts/tdq_finish.py` (+ mirror plugin)
  19. `scripts/tdq_archify.py` (+ mirror plugin)
  20. `tools/build_agy_plugin.py`
  21. `tools/patches/agy_*` (`agy_dispatch.py`, `agy_hooks.py`, `agy_launchers.py`, `agy_manifests.py`)
  22. `bin/*` **và** `plugins/tdq-workflow-agy/bin/*` (bịt khe `SDD2_MIRROR_PAIRS` thiếu `bin/`)
  23. `hooks/rust/tdq-dispatch/prebuilt/**`
- **Nâng cấp bộ khớp `is_core_hub_file`:** Hỗ trợ pattern glob (`*` trong một cấp, `**` đệ quy thư mục) thay cho phép so sánh bằng đơn thuần `folded == h` khi chuỗi chứa `'/'`.

### 3.2 Tổng hợp 7 Lớp Chống Giả mạo (`Fail-Closed`)
1. **Symlink Traversal (`A1`):** Kiểm `symlink_metadata()` từng đoạn đường dẫn và `git ls-files -s` mode `120000` ở Tier 0 trước mọi miễn trừ.
2. **Workspace-Bounded `..` Normalization (`A2`):** Gọi `resolve_rel_within_workspace` trước để `./src/../src/a.py` (`tests/test_sdd2_p1_ledger.py:502-503`) vẫn hợp lệ, đồng thời từ chối ngay `..` thoát kho hoặc thoát khỏi tiền tố miễn trừ (tham chiếu hàm sản xuất `validate_child_rel_path` tại `archify_status.rs:626-641`).
3. **Cross-OS Case-Folding & Linux `.LOG` Containment (`A3`):** Gộp `fold_scope_case` cho cả `windows` và `macos` trong Rust (`storage.rs:2706`) khớp `_CASE_INSENSITIVE` Python (`tdq_verify.py:678`), VÀ ép `.to_ascii_lowercase()` ở Tier 2a trên **mọi HĐH kể cả Linux** để `.LOG`/`.sh`/`.py` trong `docs/tdq/logs/**` không bao giờ lọt xuống Tier 1 `docs/tdq/**`.
4. **`*test*` trong `scripts/`/`src/` (`A4`):** Cấm `Tier 2b` gọi `is_test_rel_path`; chỉ nhận `tests/**/*.py`, `hooks/rust/*/tests/**/*.rs`, và `hooks/rust/**/src/**/tests.rs`.
5. **Hardened `*/tests.rs` `#[cfg(test)]` Check (`A5`):** Bỏ toàn bộ comment `//` và `/* ... */` trong sibling `mod.rs` trước khi kiểm chuỗi active `#[cfg(test)] mod tests;` (khớp thực tế `pre_tool_use/mod.rs:486-487`, `team_cmd/mod.rs:28-29`, `state_cmd/mod.rs:90-91`), đồng thời kiểm tra nội dung `tests.rs` không chứa export `pub fn`/`pub struct` ngoài `#![cfg(test)]`.
6. **Fake `.log`/`.jsonl` chứa code (`A6`):** Tier 2a chạy trước Tier 1, từ chối `#!`, NUL, JSON hỏng, từ khóa code thực thi và mọi phần mở rộng không thuộc `{.log, .jsonl}` trong `docs/tdq/logs/**`.
7. **Sửa tay tệp SSOT (`A7`):** Chặn sửa tay ở `PreToolUse` trong `qc`; chỉ hạ sang `scope_audit_warnings` khi `check_master_status == "current"` (`archify_status.rs:1661-1734`) hoặc `token-budget --kiem` PASS (`finish_cmd.rs:1553-1586`).

---

## 4. Lưu trữ Cảnh báo & Mở rộng `lech_spec` (`schema_version = 6`, `K-2`)

- **Kênh cảnh báo phi-chặn (`scope_audit_warnings`):** Lưu nối tiếp theo dòng JSON vào **`docs/tdq/artifacts/<slug>/scope-warnings.jsonl`** (được bảo vệ trong Tier 0; schema thống nhất `ts, phase, req_id, tier, subrule, path, rule_id, blocking, message`). Trường tùy chọn `#[serde(default)] scope_audit_warnings_count` trong `state.json` giữ nguyên `schema_version = 6` (`schema.rs:763`, `tdq_state_io.py:399`).
  ```json
  {"ts":"2026-12-15T22:30:00+07:00","phase":"qc","req_id":"2026-12-15-2216-lech-spec-noise-rca","tier":"tier2_warning","subrule":"2b_verified_test","path":"tests/test_new.py","rule_id":"TDQ-T2-TEST","blocking":false,"message":"Test path logged as non-blocking warning"}
  ```
- **Mở rộng bản ghi `lech_spec` (BẮT BUỘC `id` là số nguyên `u64`/`int` để tương thích `tdq_state_lifecycle.py:909` `max((m.get("id") or 0 ...)) + 1` và `lifecycle.rs`):**
  ```json
  {
    "id": 12,
    "kind": "hub_scope | metric | behavior | scope",
    "trang_thai": "cho | duyet | bac",
    "target": "hooks/rust/tdq-dispatch/src/storage.rs",
    "ledger_entry_id": "Q4",
    "waiver_kind": "hub_scope | threshold_delta | scope_filter",
    "existed_at_backup": true,
    "pre_edit_blob_sha": "<40-hex|null>",
    "pre_edit_mode": "100644 | 100755 | null",
    "backup_ref": "refs/tdq-backups/<slug>/12",
    "git_head": "<40-hex>",
    "fallback_receipt": {
      "cmd": "...",
      "cmd_sha256": "<64-hex>",
      "exit": 0,
      "output_sha256": "<64-hex>",
      "git_head": "<40-hex|empty>",
      "worktree_diff_sha256": "<64-hex|null>",
      "cone_diff_sha256": "<64-hex|null>"
    }
  }
  ```

---

## 5. Hợp đồng CLI `hub-backup` (`GIT_INDEX_FILE`) & Hoàn tác 1 tệp `lech bac`

1. **`PreToolUse` giữ thuần tra cứu (`<= 15 ms`):** Nếu tệp `CORE_HUB_FILES` không nằm trong `Chạm:` đã duyệt và chưa có bản ghi `hub_scope` hợp lệ, hook từ chối ngay (`0` gọi git) và yêu cầu chạy:
   `tdq state lech hub-backup --file <rel_path> --reason "<why>"`
2. **Preflight bắt buộc trước plumbing:** Từ chối ngay nếu rỗng/`..` thoát kho/symlink, khớp `is_secret_blocked_path`, có `MERGE_HEAD`/`rebase-merge`/`rebase-apply`/`CHERRY_PICK_HEAD`/`REVERT_HEAD`, `git ls-files --unmerged` khác rỗng, hoặc thiếu `HEAD^{commit}`/`HEAD^{tree}`. Nếu đã tồn tại `hub_scope` `cho` cho cùng `target`, trả lại idempotent.
3. **Plumbing trên `GIT_INDEX_FILE` tạm (Hỗ trợ cả tệp cũ lẫn tệp mới chưa theo dõi & giữ Mode `100644`/`100755`):**
   - **Trường hợp A (tệp đã tồn tại trên đĩa hoặc trong `HEAD`):** Lấy `pre_edit_mode` từ `git ls-files -s -- <target>` (trên Windows tránh mất bit `100755` của NTFS) hoặc metadata Unix `PermissionsExt`; tạo thư mục tạm `0700`, `<tmp>/hub.idx` (**không tạo trước tệp 0-byte**):
     - `GIT_INDEX_FILE=<tmp> git read-tree HEAD`
     - `blob = git hash-object -w --path=<norm_rel> -- <abs_target>`
     - `GIT_INDEX_FILE=<tmp> git update-index --add --cacheinfo <mode>,<blob>,<norm_rel>`
     - `tree = GIT_INDEX_FILE=<tmp> git write-tree`
     - `commit = git commit-tree <tree> -p <git_head> -m "tdq hub-backup: <id> <norm_rel>"`
     - `git update-ref refs/tdq-backups/<slug>/<id> <commit> ""`
   - **Trường hợp B (tệp Hub mới hoàn toàn, chưa tồn tại trên đĩa lẫn trong `HEAD`, ví dụ tạo script mới trong `bin/` hay `src/`):** Tạo commit snapshot phản ánh trạng thái vắng mặt từ `HEAD` (`existed_at_backup: false`, `pre_edit_blob_sha: null`, `pre_edit_mode: null`, `backup_ref` neo vào `HEAD` tree hoặc `git update-index --force-remove -- <norm_rel>`), không lỗi `!is_file()`.
   - `Drop`/`finally`: chạy `git reset -q` trên `<tmp>` và xóa thư mục tạm; `.git/index`, `HEAD` (`git_head` ở `gates.rs:434`), và các file sửa dở khác **không thay đổi 1 byte**.
4. **Hoàn tác đúng 1 tệp (`cmd_lech_decide` / `tdq state lech bac <id> --by "..."`):**
   - Nếu `existed_at_backup == false` (`pre_edit_blob_sha == null`): xóa sạch tệp mới tạo trên đĩa (`fs::remove_file`), không tra blob rỗng.
   - Nếu `existed_at_backup == true`: kiểm tra `backup_ref^{tree}` + `git ls-tree` khớp `pre_edit_blob_sha`; đọc `git cat-file blob <pre_edit_blob_sha>` -> ghi tệp tạm cùng thư mục + đặt `pre_edit_mode` (`100755`/`100644`) -> `rename` nguyên tử đè **chỉ đúng `target`** (không chạy `git checkout` đè `.git/index` hay `git reset --hard`).
   - **Vô hiệu hóa receipt an toàn (`has_dirty_hub` + `allowed_files`/`related_tests`):** Không dùng trường không tồn tại; kiểm tra `SpecLedgerEntry.allowed_files` & `related_tests`, VÀ khi hoàn tác bất kỳ tệp `CORE_HUB_FILES` nào (`is_core_hub_file(target)`), **xóa sạch `receipt = None` cho TOÀN BỘ `ledger.entries`** vì tệp lõi bảo vệ ảnh hưởng tới ngữ nghĩa mọi kiểm định. Đổi `trang_thai = "bac"`, giữ `refs/tdq-backups/<slug>/<id>`, chuyển `qc`/`report` về `implement`, và báo `tdq verify --all`.

---

## 6. Tiền kiểm `plan --check-all`, Khớp Cổng `spec-ledger` & `--waiver` An toàn

1. **Tiền kiểm khô lệnh `Test:` trong `plan_cmd.rs::check_all` + `tdq_plan_scaffold.py`:**
   - Thêm hàm phụ **`extract_plan_dry_check_entries(&raw)`** (giữ nguyên chữ ký 1 tham số của `extract_plan_ledger_spec(&raw)` để không phá các caller cũ).
   - Gọi `verify_cmd::split_safe_and_subcommands` (`verify_cmd.rs:298`, parity `tdq_verify.py:1335`), `split_shell_words` (`verify_cmd.rs:318`), và `strip_env_and_uv_prefix` (`verify_cmd.rs:342`, đổi thành `pub` để `plan_cmd` dùng chung).
   - **Xử lý chuẩn cờ Python (`-B`, `-X <arg>`, `-u`, `-E`, `-s`, `-O`):** Bỏ qua lần lượt các cờ Python trước khi xác định `-m <mod>`, `-c <code>`, hay đường dẫn tệp script (tránh báo lỗi giả khi gặp `python3 -B -X utf8 scripts/tdq_meta_gate.py`).
   - Kiểm tra `uv run` -> `pyproject.toml` (trừ `--no-project`); `cargo` -> `Cargo.toml` / `--manifest-path`; script `python`/`bash`/`./scripts/...` -> tồn tại trên đĩa hoặc có trong `Sinh ra:`.
   - **Kiểm tra cờ bắt buộc:** `tdq_meta_gate.py` PHẢI có `--files` đi kèm **ít nhất 1 đường dẫn tệp khác rỗng** (cấm `tdq_meta_gate.py --files` rỗng dẫn tới bỏ qua kiểm tra tại `tdq_meta_gate.py:484`), hoặc `--changed`/`--staged`; `i18n_check.py` phải có ít nhất 1 đường dẫn vị trí. Kiểm sàn phần cứng `R14` cấm đặt SLA `< 0.5s` lên bài test cold-spawn/không-cache (`tests/test_tdq_readiness.py:119-131`).
2. **Sửa `extract_paths_from_text` & `iter_plan_tasks_and_dod`:**
   - Giữ `extract_paths_from_text` bảo thủ với văn xuôi; dùng `extract_paths_from_scope_line` cho dòng `Chạm:`/`Sinh ra:` để nhận tệp gốc không `/` (`install.py`, `Makefile`) chỉ khi `symlink_metadata(repo_root.join(tok)).is_file()` (hoặc có đuôi tệp hợp lệ trên `Sinh ra:`), tránh bắt nhầm `related_tests`.
   - Đọc `Chạm:`/`Sinh ra:` trong `## QC vòng N` khi `!is_core_hub_file` và số tệp `<= 10`/vòng (chuyển vào `scope_audit_warnings`), đồng thời phát cảnh báo ngay nếu có `CORE_HUB_FILES`.
3. **Đóng băng `fallback_cmd_sha256` ở `approve plan` & Đối soát `check_report_ledger_gate` (`gates.rs:421-442, 493-535`, `tdq_state_gates.py:1218-1280`):**
   - **Giải quyết lệnh cấm `--cmd` (`verify_cmd.rs:59-62`):** Tuyệt đối KHÔNG mở lại cờ `--cmd` tự do trên dòng lệnh `tdq verify`. Thay vào đó:
     - Cho phép khai báo dòng `- Dự phòng:` / `Fallback:` (cho ngưỡng `Q*` hoặc phạm vi `tdq_meta_gate.py --files ...`) ngay trong Spec `§6` / Plan trước khi duyệt;
     - Khi `approve plan` gọi `mint_sdd2_ledger_for_approve`, đồng thời băm và đóng băng cả `cmd_sha256` lẫn tùy chọn `fallback_cmd` + `fallback_cmd_sha256` vào `SpecLedgerEntry` (đã qua bộ tiền kiểm khô `check_all`).
     - Khi user duyệt `lech duyet <id>` (gắn `ledger_entry_id = entry.id`) và tác nhân chạy `tdq verify <entry.id> --waiver <id>`, `verify_cmd.rs` chỉ cho phép thực thi **chính `entry.fallback_cmd` khớp `entry.fallback_cmd_sha256`** đã khóa từ lúc duyệt Plan (0 khả năng RCE/tùy biến lệnh lúc runtime), rồi ghi `w.fallback_receipt`.
   - `verify_ledger_against_state_and_plan` chạy trước và **không bao giờ miễn**.
   - Nếu `entry_receipt_valid` trả `false`, chỉ mở khóa khi có mục `w` trong `state.lech_spec` thỏa đồng thời **4 điều kiện**:
     1. `w.trang_thai == "duyet"` & `w.ledger_entry_id == entry.id` & `w.waiver_kind in ("threshold_delta", "scope_filter")`;
     2. **Xử lý cả `snap.is_some()` và `snap.is_none()` (`gates.rs:432-440`):** Khi `snap.is_some()` & `cur_head` khác rỗng, bắt buộc `w.fallback_receipt.git_head == snap.git_head` & `w.fallback_receipt.worktree_diff_sha256 == snap.global_diff_sha256` (kèm `cone_diff_sha256` nếu áp dụng); khi `snap.is_none()` (thư mục kiểm thử không có git), yêu cầu `w.fallback_receipt.git_head == ""` và bỏ qua đối chiếu diff snapshot khớp với `entry_diff_valid`;
     3. `w.fallback_receipt.cmd_sha256 == entry.fallback_cmd_sha256`;
     4. `w.fallback_receipt.exit == 0` với `output_sha256` hợp lệ.

---

## 7. Bản đồ Nâng cấp Pha `build` (`escalate-to-build` `Chạm:` & Thứ tự Triển khai)

Khi người dùng xem báo cáo cuối và kích hoạt `escalate-to-build`, lộ trình đề xuất chia làm **3 đợt triển khai an toàn**:
1. **Đợt 1 — Chuẩn hóa Phân loại 4 Tầng, `CORE_HUB_FILES` & Chống giả mạo (Rust + Python Parity):**
   - `Chạm:`: `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`.
2. **Đợt 2 — CLI `hub-backup`, Rollback `lech bac`, `check-all`, `verify --waiver` & Cổng `spec-ledger`:**
   - `Chạm:`: `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs`, `scripts/tdq_state_lifecycle.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs`, `scripts/tdq_state_gates.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/schema.rs`, `scripts/tdq_state_io.py`, `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs`, `scripts/tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs`, `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`.
3. **Đợt 3 — Bộ Test Chống Giả mạo, Rollback Cô lập (`HEAD` + Tệp mới) & Đồng bộ Build/Mirror (`4/4` OS):**
   - `Chạm:`: `tests/test_sdd2_2lane_classification.py` (`Sinh ra:`), `tests/test_sdd2_p1_ledger.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd/tests.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, sau đó `cargo test --locked` và `tools/build_agy_plugin.py --verify`.
