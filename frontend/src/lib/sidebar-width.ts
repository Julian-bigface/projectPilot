export const SIDEBAR_WIDTH_DEFAULT = 288
export const SIDEBAR_WIDTH_MIN = 200
export const SIDEBAR_WIDTH_MAX = 480

export const LIBRARY_SIDEBAR_WIDTH_KEY = "projectPilot.librarySidebarWidth"
export const DISCOVERY_SIDEBAR_WIDTH_KEY = "projectPilot.discoverySidebarWidth"
export const CONTENT_FACTORY_SIDEBAR_WIDTH_KEY = "projectPilot.contentFactorySidebarWidth"

export function clampSidebarWidth(
  width: number,
  viewportWidth = typeof window === "undefined" ? 1280 : window.innerWidth
): number {
  const maxByViewport = Math.max(SIDEBAR_WIDTH_MIN, Math.round(viewportWidth * 0.5))
  const max = Math.min(SIDEBAR_WIDTH_MAX, maxByViewport)
  if (!Number.isFinite(width)) {
    return SIDEBAR_WIDTH_DEFAULT
  }
  return Math.min(max, Math.max(SIDEBAR_WIDTH_MIN, Math.round(width)))
}

export function readSidebarWidth(storageKey: string): number {
  if (typeof window === "undefined") {
    return SIDEBAR_WIDTH_DEFAULT
  }
  try {
    const raw = window.localStorage.getItem(storageKey)
    if (raw == null || raw === "") {
      return SIDEBAR_WIDTH_DEFAULT
    }
    return clampSidebarWidth(Number(raw))
  } catch {
    return SIDEBAR_WIDTH_DEFAULT
  }
}

export function writeSidebarWidth(storageKey: string, width: number): void {
  try {
    window.localStorage.setItem(storageKey, String(clampSidebarWidth(width)))
  } catch {
    /* ignore */
  }
}
