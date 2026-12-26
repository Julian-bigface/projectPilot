import { isDesktopShell } from "@/lib/open-external-url"

/** 与 src-tauri/src/desktop.rs 路径保持一致。 */
export const DESKTOP_AUTOSTART_ENABLE_PATH = "/__desktop/autostart/enable"
export const DESKTOP_AUTOSTART_DISABLE_PATH = "/__desktop/autostart/disable"
export const DESKTOP_OPEN_DISCOVERY_PATH = "/__desktop/open-discovery"
export const DESKTOP_OPEN_TRENDING_PATH = "/__desktop/open-trending"
export const DESKTOP_DAILY_POPUP_HIDE_PATH = "/__desktop/daily-popup/hide"
export const DESKTOP_DAILY_POPUP_PIN_PATH = "/__desktop/daily-popup/pin"
export const DESKTOP_DAILY_POPUP_UNPIN_PATH = "/__desktop/daily-popup/unpin"
export const DESKTOP_DAILY_POPUP_DRAG_PATH = "/__desktop/daily-popup/drag"
export const DESKTOP_CLOSE_TRAY_PATH = "/__desktop/close/tray"
export const DESKTOP_CLOSE_QUIT_PATH = "/__desktop/close/quit"
export const DESKTOP_CLOSE_CANCEL_PATH = "/__desktop/close/cancel"
export const DESKTOP_CLOSE_PROMPT_EVENT = "project-pilot:close-prompt"

export function isDailyTrendingPopupView(search = window.location.search): boolean {
  return new URLSearchParams(search).get("view") === "daily-trending"
}

function navigateDesktopShell(path: string): void {
  if (!isDesktopShell()) return
  window.location.href = path
}

export function requestDesktopAutostart(enabled: boolean): void {
  navigateDesktopShell(enabled ? DESKTOP_AUTOSTART_ENABLE_PATH : DESKTOP_AUTOSTART_DISABLE_PATH)
}

export function requestDesktopOpenDiscovery(owner: string, repo: string): void {
  const params = new URLSearchParams({ owner, repo })
  navigateDesktopShell(`${DESKTOP_OPEN_DISCOVERY_PATH}?${params.toString()}`)
}

export function requestDesktopOpenDailyTrending(range: "daily" | "weekly" | "monthly" = "daily"): void {
  const params = new URLSearchParams({ range })
  navigateDesktopShell(`${DESKTOP_OPEN_TRENDING_PATH}?${params.toString()}`)
}

export function requestDesktopHideDailyPopup(): void {
  navigateDesktopShell(DESKTOP_DAILY_POPUP_HIDE_PATH)
}

export function requestDesktopPinDailyPopup(pinned: boolean): void {
  navigateDesktopShell(pinned ? DESKTOP_DAILY_POPUP_PIN_PATH : DESKTOP_DAILY_POPUP_UNPIN_PATH)
}

export function requestDesktopDragDailyPopup(): void {
  navigateDesktopShell(DESKTOP_DAILY_POPUP_DRAG_PATH)
}

export function requestDesktopCloseToTray(): void {
  navigateDesktopShell(DESKTOP_CLOSE_TRAY_PATH)
}

export function requestDesktopCloseQuit(): void {
  navigateDesktopShell(DESKTOP_CLOSE_QUIT_PATH)
}

export function requestDesktopCloseCancel(): void {
  navigateDesktopShell(DESKTOP_CLOSE_CANCEL_PATH)
}
