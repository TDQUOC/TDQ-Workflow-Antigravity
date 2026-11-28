#!/usr/bin/env node
/**
 * Claude Code hook launcher for TDQ Workflow.
 * Fast-path executes native `bin/tdq-dispatch* --host claude --event <Event>`,
 * and transparently falls back to original `hooks/scripts/*.py` on exit 20,
 * missing/corrupt binary, or `TDQ_HOOK_ENGINE=python`.
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const BINARY_BY_TARGET = Object.freeze({
  "win32:x64": "tdq-dispatch.exe",
  "darwin:arm64": "tdq-dispatch-darwin-arm64",
  "darwin:x64": "tdq-dispatch-darwin-x64",
  "linux:x64": "tdq-dispatch-linux-x86_64",
});
const DELEGATE_EXIT_CODE = 20;

function logInfo(msg) {
  if (process.env.TDQ_LOG === "0") return;
  const stamp = new Date().toISOString().slice(0, 19);
  process.stderr.write(`[${stamp}] tdq_claude_hook_launcher: ${msg}\n`);
}

export function resolveBinaryName(platform = process.platform, arch = process.arch) {
  return BINARY_BY_TARGET[`${platform}:${arch}`] ?? null;
}

export function isWindowsAppsStub(execPath) {
  return String(execPath || "").toLowerCase().includes("windowsapps");
}

function selectPythonCandidates(platform = process.platform) {
  if (platform === "win32") {
    return [
      { cmd: "py", prefix: ["-3", "-X", "utf8"] },
      { cmd: "python", prefix: ["-X", "utf8"] },
    ];
  }
  return [
    { cmd: "python3", prefix: ["-X", "utf8"] },
    { cmd: "python", prefix: ["-X", "utf8"] },
  ];
}

function resolveExecutableOnPath(cmd, envPath, platform) {
  const sep = platform === "win32" ? ";" : ":";
  const exts = platform === "win32" ? [".exe", ".cmd", ".bat", ""] : [""];
  for (const dir of String(envPath || "").split(sep)) {
    if (!dir) continue;
    for (const ext of exts) {
      const cand = path.join(dir, cmd.endsWith(ext) ? cmd : `${cmd}${ext}`);
      try {
        if (fs.statSync(cand).isFile()) return cand;
      } catch {}
    }
  }
  return null;
}

function resolveWorkingPython(platform) {
  for (const cand of selectPythonCandidates(platform)) {
    const resolved = resolveExecutableOnPath(cand.cmd, process.env.PATH, platform);
    if (!resolved || isWindowsAppsStub(resolved)) continue;
    return { resolved, prefix: cand.prefix };
  }
  return null;
}

export function parseLauncherArgs(argv) {
  let eventName = "";
  let fallback = [];
  let fallbackArgs = [];
  let i = 0;
  while (i < argv.length) {
    const arg = argv[i];
    if (arg === "--event" && i + 1 < argv.length) {
      eventName = argv[++i];
    } else if (arg === "--fallback" && i + 1 < argv.length) {
      fallback = argv[++i].split(",").map((s) => s.trim()).filter(Boolean);
    } else if (arg === "--fallback-args" && i + 1 < argv.length) {
      fallbackArgs = argv[++i].split(/\s+/).filter(Boolean);
    }
    i += 1;
  }
  return { eventName, fallback, fallbackArgs };
}

function tryRustHook(pluginRoot, eventName, rawStdin) {
  if (process.env.TDQ_HOOK_ENGINE === "python") return null;
  const primary = resolveBinaryName();
  const names = [primary, process.platform === "win32" ? null : "tdq-dispatch"]
    .filter((v, idx, arr) => v && arr.indexOf(v) === idx);
  for (const name of names) {
    const binPath = path.join(pluginRoot, "bin", name);
    if (!fs.existsSync(binPath)) continue;
    if (process.platform !== "win32") {
      try { fs.chmodSync(binPath, 0o755); } catch {}
    }
    const res = spawnSync(binPath, ["--host", "claude", "--event", eventName], {
      input: rawStdin,
      cwd: pluginRoot,
      env: { ...process.env, PLUGIN_ROOT: pluginRoot, TDQ_HOST: "claude", TDQ_DELEGATE_ON_COLD: "1" },
      encoding: "utf8",
      windowsHide: true,
    });
    if (res.stderr) process.stderr.write(res.stderr);
    if (res.error || typeof res.status !== "number") {
      logInfo(`binary ${name} error (${res.error?.code || "unknown"}), using fallback`);
      continue;
    }
    if (res.status === DELEGATE_EXIT_CODE) {
      logInfo(`binary ${name} delegated event=${eventName} -> python fallback`);
      return null;
    }
    if (res.stdout) process.stdout.write(res.stdout);
    return res.status;
  }
  return null;
}

function runPythonFallbacks(pluginRoot, scripts, extraArgs, rawStdin) {
  const py = resolveWorkingPython(process.platform);
  if (!py) return null;
  const env = { ...process.env, PLUGIN_ROOT: pluginRoot, CLAUDE_PLUGIN_ROOT: pluginRoot };
  let lastStdout = "";
  for (const rel of scripts) {
    const scriptPath = path.isAbsolute(rel)
      ? rel
      : path.join(pluginRoot, "hooks", "scripts", rel);
    if (!fs.existsSync(scriptPath)) continue;
    logInfo(`python fallback ${path.basename(scriptPath)}`);
    const res = spawnSync(py.resolved, [...py.prefix, scriptPath, ...extraArgs], {
      input: rawStdin,
      cwd: pluginRoot,
      env,
      encoding: "utf8",
      windowsHide: true,
    });
    if (res.stderr) process.stderr.write(res.stderr);
    const out = res.stdout || "";
    if (typeof res.status === "number" && res.status !== 0) {
      if (out) process.stdout.write(out);
      return res.status;
    }
    if (out.trim()) {
      if (out.includes('"deny"') || out.includes('"block"')) {
        process.stdout.write(out);
        return 0;
      }
      lastStdout = out;
    }
  }
  if (lastStdout) process.stdout.write(lastStdout);
  return 0;
}

export function main(argv = process.argv.slice(2), rawStdinOverride = null) {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const pluginRoot = path.resolve(process.env.CLAUDE_PLUGIN_ROOT || path.join(here, ".."));
  const { eventName, fallback, fallbackArgs } = parseLauncherArgs(argv);
  if (!eventName) {
    logInfo("missing --event flag; fail-open {}");
    process.stdout.write("{}\n");
    return 0;
  }
  let rawStdin = rawStdinOverride;
  if (rawStdin === null) {
    try { rawStdin = fs.readFileSync(0, "utf8"); } catch { rawStdin = ""; }
  }
  const rustRc = tryRustHook(pluginRoot, eventName, rawStdin);
  if (rustRc !== null) return rustRc;
  const pyRc = runPythonFallbacks(pluginRoot, fallback, fallbackArgs, rawStdin);
  if (pyRc !== null) return pyRc;
  logInfo("no binary or python fallback found; fail-open {}");
  process.stdout.write("{}\n");
  return 0;
}

const isCli =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isCli) process.exit(main());
