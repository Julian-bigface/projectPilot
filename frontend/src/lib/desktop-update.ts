import { isDesktopShell } from "@/lib/open-external-url"

/** 与 src-tauri/src/updater.rs 的 CHECK_UPDATE_PATH 保持一致。 */
export const DESKTOP_CHECK_UPDATE_PATH = "/__desktop/check-update"

/** 桌面壳才支持在线更新；浏览器访问时隐藏入口。 */
export function canCheckDesktopUpdate(): boolean {
  return isDesktopShell()
}

/**
 * 触发桌面壳手动检查更新。
 * 生产态页面来自 sidecar（http://127.0.0.1:38472），Tauri IPC 不可靠；
 * 改为发起一次同源导航，由 Rust on_navigation 拦截后执行检查并弹出原生对话框，页面本身不会跳转。
 */
export function requestDesktopUpdateCheck(): void {
  if (!canCheckDesktopUpdate()) return
  window.location.href = DESKTOP_CHECK_UPDATE_PATH
}
