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

function logInfo(message, env = process.env) {
  if (env?.TDQ_LOG === "0" || process.env.TDQ_LOG === "0") return;
  const stamp = new Date().toISOString().slice(0, 19);
  process.stderr.write(`[${stamp}] tdq_hook_exec: ${message}\n`);
}

export function resolvePluginRoot(env = process.env) {
  for (const key of ["PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT"]) {
    const val = String(env?.[key] || "").trim();
    if (val) return val;
  }
  const here = path.dirname(fileURLToPath(import.meta.url));
  return path.resolve(here, "..");
}

export function nativeBinaryName(platform = process.platform, arch = process.arch) {
  return BINARY_BY_TARGET[`${platform}:${arch}`] ?? null;
}

function isSymlinkToTdqCli(candidatePath) {
  try {
    const lstat = fs.lstatSync(candidatePath);
    if (!lstat.isSymbolicLink()) return false;
    const realBase = path.basename(fs.realpathSync(candidatePath)).toLowerCase();
    return realBase === "tdq" || realBase === "tdq.exe";
  } catch {
    return false;
  }
}

function isValidDispatchFile(candidatePath) {
  if (!candidatePath || isSymlinkToTdqCli(candidatePath)) return false;
  try {
    const st = fs.statSync(candidatePath);
    return st.isFile() && st.size > 0;
  } catch {
    return false;
  }
}

export function resolveNativeDispatchPath(
  pluginRoot,
  platform = process.platform,
  arch = process.arch
) {
  const root = String(pluginRoot || "").trim() || resolvePluginRoot(process.env);
  const binDir = path.join(root, "bin");
  const primary = nativeBinaryName(platform, arch);
  const candidates = primary ? [path.join(binDir, primary)] : [];
  if (platform !== "win32") candidates.push(path.join(binDir, "tdq-dispatch"));
  for (const cand of candidates) {
    if (isValidDispatchFile(cand)) return cand;
  }
  return null;
}

function failClosed(reason, env = process.env) {
  logInfo(reason, env);
  process.stdout.write('{"continue":false}\n');
  return 1;
}

export function main(argv = process.argv.slice(2)) {
  const pluginRoot = resolvePluginRoot(process.env);
  const binPath = resolveNativeDispatchPath(pluginRoot, process.platform, process.arch);
  if (!binPath) {
    return failClosed(`missing or invalid tdq-dispatch binary under ${pluginRoot}`);
  }
  if (process.platform !== "win32") {
    try {
      fs.chmodSync(binPath, 0o755);
    } catch {}
  }
  const res = spawnSync(binPath, argv, {
    env: { ...process.env, PLUGIN_ROOT: pluginRoot },
    stdio: "inherit",
    windowsHide: true,
  });
  if (res.error || typeof res.status !== "number") {
    return failClosed(`spawn failed for ${binPath}: ${res.error?.message || "unknown"}`);
  }
  return res.status;
}

const isCli =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));
if (isCli) process.exit(main());
