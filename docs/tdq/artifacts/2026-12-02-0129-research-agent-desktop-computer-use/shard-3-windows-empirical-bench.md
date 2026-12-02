# Shard 3: Windows Non-Invasive Read-Only Empirical Benchmark (`agent-desktop` v1.1.0)

- **Request:** `2026-12-02-0129-research-agent-desktop-computer-use`
- **Task:** T1.3 (Shard 3) — Non-Invasive Read-Only Windows Empirical Benchmark
- **Target Binary:** `<APPDATA_NPM>\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe` (`3,701,248` bytes; CLI `1.1.0`, JSON envelope `2.6`)
- **Methodology:** `warmup=1` + `runs=5` per command family via Python `subprocess.run()` timed with `time.perf_counter_ns()`. Percentiles use linear interpolation (`idx = 0.95 * (n - 1)`). Token estimates use `ceil(stdout_bytes / 4)`.
- **Safety & PII:** `mutating_commands_run = 0` (`--headed` never passed; zero input/window-mutation commands run). All user/machine paths and identifiers redacted prior to disk write (`pii_redacted = true`).
- **Machine-Readable Data:** `win-bench.json` (17 benchmark entries) and `shard-3.ev.jsonl` (12 evidence records).

---

## 1. Execution Environment & Structural Findings

Before interpreting latency numbers, three host-level empirical constraints on this Windows x86_64 execution environment shape every observation:

1. **Isolated Sandbox Desktop (`WinSta0\exebox-<REDACTED_ID>`):**
   - `GetProcessWindowStation()` returns `WinSta0`, while `GetThreadDesktop()` returns `exebox-<REDACTED_ID>` rather than the interactive `Default` desktop.
   - A read-only `ctypes` `EnumWindows` probe returned `res=0`, `GetLastError()=0`, `hwnd_count=0`.
   - Consequently, commands backed by `EnumWindows` (`list-apps`, `list-windows`, `list-surfaces`, and window-scoped `snapshot` variants) fail fast and cleanly with exit code `1`, `error.code = "INTERNAL"`, `"EnumWindows failed to enumerate top-level windows"`, and `disposition = {"delivery":"not_delivered","retry":"safe"}`.
   - Shell-surface queries reflect the same isolation: `snapshot -i --surface taskbar` fails with `WINDOW_NOT_FOUND` (`"The 'taskbar' shell surface is not open on this desktop"`), and `snapshot -i --surface desktop` returns `INVALID_ARGS` listing the 9 Windows-supported surfaces: `window`, `focused`, `sheet`, `menu`, `start-menu`, `taskbar`, `system-tray`, `system-tray-overflow`, `action-center`.
2. **Default State-Root Foreign-Principal ACL Guard (`PERM_DENIED`):**
   - In `<HOME>\.agent-desktop`, `snapshots` and `refstore.lock` are owned by `<HOST>\<USER>`, whereas `latest_snapshot_id` is owned by `BUILTIN\Administrators` (artifact of an earlier elevated invocation).
   - Under a standard UAC split token (`Medium Mandatory Level`, where `BUILTIN\Administrators` is marked `Group used for deny only`), `agent-desktop-win32-x64.exe status` fails with exit code `1` and `error.code = "PERM_DENIED"`, advising callers to relocate the state root via `AGENT_DESKTOP_HOME`.
   - Setting `AGENT_DESKTOP_HOME=<TEMP>` immediately restores `status` (`exit_code = 0`, `ok = true`, `499` bytes).
3. **Display Enumeration & Permissions Succeed Cross-Desktop:**
   - `permissions` reports `accessibility: "granted"`, `automation: "not_required"`, `screen_recording: "not_required"` (`exit_code = 0`).
   - `list-displays` enumerates all 3 attached 1920x1080 monitors (`monitor-65649` primary at `x=0`, `monitor-131073` at `x=1920`, `monitor-65651` at `x=3840`) in `16.32 ms` median.

---

## 2. Invocation Overhead Comparison (`version` on Windows v1.1.0)

`npm install -g agent-desktop` ships `<APPDATA_NPM>\agent-desktop.ps1`, `<APPDATA_NPM>\agent-desktop.cmd`, and the Node.js fallback launcher `<APPDATA_NPM>\node_modules\agent-desktop\bin\agent-desktop` (`5,041` bytes), alongside the linked native binary `agent-desktop-win32-x64.exe`. Both `.ps1` and `.cmd` invoke the native `.exe` directly rather than going through Node.js; `bin\agent-desktop` exists for unlinked installs (and logs a notice recommending `--allow-scripts=agent-desktop` because Node spawn adds startup latency).

| Benchmark | Invocation Path | Median (ms) | Min (ms) | Max (ms) | P95 (ms) | Delta vs Direct `.exe` | Stdout (B) | Est. Tokens | Exit / `ok` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `version_direct_exe` | `agent-desktop-win32-x64.exe version` | **16.57** | 15.30 | 17.64 | 17.53 | baseline (`0.00`) | 108 | 27 | `0` / `true` |
| `version_cmd_wrapper` | `cmd.exe /c <APPDATA_NPM>\agent-desktop.cmd version` | **34.87** | 33.34 | 37.02 | 36.98 | `+18.30 ms` (`2.10x`) | 108 | 27 | `0` / `true` |
| `version_node_launcher` | `node <APPDATA_NPM>\node_modules\agent-desktop\bin\agent-desktop version` | **74.63** | 71.51 | 76.32 | 76.01 | `+58.06 ms` (`4.50x`) | 108 | 27 | `0` / `true` |
| `version_ps1_powershell` | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File agent-desktop.ps1 version` | **138.56** | 137.20 | 141.95 | 141.54 | `+121.99 ms` (`8.36x`) | 108 | 27 | `0` / `true` |
| `version_ps1_path_cmd` | `powershell.exe -NoProfile -Command "agent-desktop version"` | **150.46** | 147.61 | 153.43 | 153.18 | `+133.89 ms` (`9.08x`) | 108 | 27 | `0` / `true` |

**Takeaway:** Calling `agent-desktop` via `powershell.exe` on Windows adds **~122–134 ms** per command (~8.4x–9.1x total wall time for trivial commands) purely from PowerShell CLR startup and `.ps1` resolution—nearly 7x the native binary's own execution time (`16.57 ms`). Even `node bin/agent-desktop` (`74.63 ms`) is ~2x faster than `powershell.exe -File agent-desktop.ps1`, and direct `agent-desktop-win32-x64.exe` (`16.57 ms`) or `cmd.exe /c` (`34.87 ms`) avoids PowerShell overhead entirely.

---

## 3. Command Family Benchmarks (Direct Native `.exe`, v1.1.0)

| Benchmark | Command | Median (ms) | Min (ms) | Max (ms) | P95 (ms) | Stdout (B) | Est. Tokens | Exit / `ok` | Outcome / Observed Edge |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `version_direct_exe` | `version` | 16.57 | 15.30 | 17.64 | 17.53 | 108 | 27 | `0` / `true` | `windows` / `x86_64` / `1.1.0` |
| `skills_get_desktop` | `skills get desktop` | 15.69 | 15.11 | 16.68 | 16.59 | 7,385 | 1,847 | `0` / `true` | Embedded markdown skill payload |
| `list_displays` | `list-displays` | 16.32 | 16.03 | 17.58 | 17.33 | 405 | 102 | `0` / `true` | 3 x `1920x1080` monitors enumerated |
| `list_apps` | `list-apps` | 18.00 | 16.90 | 18.37 | 18.30 | 199 | 50 | `1` / `false` | `INTERNAL`: `EnumWindows` failed on `exebox` desktop |
| `list_windows` | `list-windows` | 17.81 | 16.81 | 19.58 | 19.30 | 202 | 51 | `1` / `false` | `INTERNAL`: `EnumWindows` failed on `exebox` desktop |
| `status_default_home` | `status` | 46.06 | 45.83 | 47.45 | 47.45 | 408 | 102 | `1` / `false` | `PERM_DENIED`: foreign-principal owner on `latest_snapshot_id` |
| `status_isolated_home` | `status` (`AGENT_DESKTOP_HOME=<TEMP>`) | 45.53 | 45.01 | 46.31 | 46.27 | 499 | 125 | `0` / `true` | Reports 9 surfaces, `ref_count: null`, `tracing: false` |
| `permissions` | `permissions` | 48.11 | 45.26 | 48.79 | 48.76 | 179 | 45 | `0` / `true` | `accessibility: granted`; others `not_required` |
| `snapshot_interactive` | `snapshot -i` | 45.78 | 45.43 | 46.73 | 46.64 | 198 | 50 | `1` / `false` | `INTERNAL`: `EnumWindows` failed (`ref_count: null`) |
| `snapshot_interactive_compact` | `snapshot -i --compact` | 48.32 | 46.61 | 50.38 | 50.21 | 198 | 50 | `1` / `false` | `INTERNAL`: `EnumWindows` failed (`ref_count: null`) |
| `snapshot_interactive_skeleton` | `snapshot -i --skeleton` | 46.22 | 45.26 | 46.39 | 46.38 | 198 | 50 | `1` / `false` | `INTERNAL`: `EnumWindows` failed (`ref_count: null`) |
| `snapshot_raw_max_depth_2` | `snapshot --max-depth 2` | 45.64 | 45.44 | 45.99 | 45.98 | 198 | 50 | `1` / `false` | `INTERNAL`: `EnumWindows` failed (`ref_count: null`) |
| `snapshot_surface_taskbar` | `snapshot -i --surface taskbar` | 46.22 | 44.95 | 47.56 | 47.38 | 295 | 74 | `1` / `false` | `WINDOW_NOT_FOUND`: taskbar not open on `exebox` desktop |

### Observed Latency Tiers
1. **Non-UIA Fast Path (~15.7–18.0 ms median):** `skills get desktop` (`15.69 ms`), `list-displays` (`16.32 ms`), `version` (`16.57 ms`), `list-windows` (`17.81 ms`), and `list-apps` (`18.00 ms`). Notice `list-apps` and `list-windows` hit the `EnumWindows` failure in under `2 ms` above bare process startup.
2. **Adapter / UIA-Initialized Path (~45.5–48.3 ms median):** `status` (`45.53–46.06 ms`), `permissions` (`48.11 ms`), and all `snapshot` invocations (`45.64–48.32 ms`) exhibit a consistent **~29–30 ms** baseline floor above `version`/`list-displays`, even when failing immediately on `EnumWindows`, `WINDOW_NOT_FOUND`, or `PERM_DENIED`. This ~30 ms fixed startup cost represents the Windows adapter / COM initialization floor per CLI process invocation before any tree traversal occurs.

### Snapshot & Payload Notes
- Because the sandboxed thread desktop (`exebox-<REDACTED_ID>`) contains zero top-level windows, no live UIA accessibility tree could be captured non-invasively in this session; `ref_count` and `complete` remain `null` across all five `snapshot` variants, and error envelopes are compact (`198` bytes / `50` est. tokens for `INTERNAL`; `295` bytes / `74` est. tokens for `WINDOW_NOT_FOUND`).
- Embedded documentation via `skills get desktop` returned cleanly in `15.69 ms` (`7,385` bytes, `1,847` est. tokens), confirming zero-I/O bundled skill delivery.

---

## 4. Operational Implications for Windows Agent Loops

1. **Avoid `powershell.exe` per-step wrappers:** Invoking the `.ps1` shim adds `~122–134 ms` per step; harnesses on Windows should invoke `agent-desktop-win32-x64.exe` directly (`16.57 ms` floor) or use `cmd.exe /c` (`34.87 ms`) when direct `.exe` resolution is unavailable.
2. **Pin `AGENT_DESKTOP_HOME` per privilege level:** Sharing `<HOME>\.agent-desktop` across elevated (`BUILTIN\Administrators`) and non-elevated (`Medium Mandatory Level`) tokens triggers `PERM_DENIED` on `status` and refstore reads due to strict private-file owner checks.
3. **Desktop isolation breaks `EnumWindows` cleanly:** Headless agent sandboxes pinned to an auxiliary desktop (`WinSta0\exebox-*`) fail safely with `INTERNAL` / `WINDOW_NOT_FOUND` rather than leaking cross-desktop windows, while `list-displays`, `permissions`, `status` (with isolated `AGENT_DESKTOP_HOME`), `version`, and `skills` remain functional.
