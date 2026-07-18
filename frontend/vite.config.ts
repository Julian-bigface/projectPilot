import path from "node:path"
import { fileURLToPath } from "node:url"

import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

import pkg from "./package.json"

const __dirname = path.dirname(fileURLToPath(import.meta.url))

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: {
    "import.meta.env.VITE_APP_VERSION": JSON.stringify(
      process.env.VITE_APP_VERSION ?? pkg.version
    ),
    "import.meta.env.VITE_APP_BUILD_TIME": JSON.stringify(
      process.env.VITE_APP_BUILD_TIME ?? ""
    ),
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
  server: {
    // Windows Hyper-V 等可能保留 5136–5235，默认 5173 会 EACCES
    host: "127.0.0.1",
    port: 5273,
    strictPort: false,
    // 流式 NDJSON 禁用代理缓冲，否则 Agent 过程无法实时展示
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on("proxyRes", (proxyRes, req) => {
            const contentType = proxyRes.headers["content-type"] ?? ""
            const isStream =
              contentType.includes("ndjson") ||
              contentType.includes("text/event-stream") ||
              req.url?.includes("/agent/messages/stream")
            if (isStream) {
              proxyRes.headers["cache-control"] = "no-cache, no-transform"
              proxyRes.headers["x-accel-buffering"] = "no"
            }
          })
        },
      },
    },
  },
})
