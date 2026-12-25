import { spawn } from "node:child_process"
import path from "node:path"
import { fileURLToPath } from "node:url"

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
const root = path.resolve(frontendDir, "..")
const config = path.join(root, "src-tauri", "tauri.conf.json")
const tauriJs = path.join(frontendDir, "node_modules", "@tauri-apps", "cli", "tauri.js")

const args = process.argv.slice(2)
if (args.length === 0) {
  console.error("Usage: node ./run-tauri.mjs <dev|build|...> [tauri args]")
  process.exit(1)
}

// Tauri CLI 只在 cwd 及其子目录查找配置；frontend/ 看不到 ../src-tauri。
const child = spawn(process.execPath, [tauriJs, ...args, "--config", config], {
  cwd: root,
  stdio: "inherit",
})

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal)
    return
  }
  process.exit(code ?? 1)
})
