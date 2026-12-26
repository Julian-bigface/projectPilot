import { afterEach, describe, expect, it, vi } from "vitest"

import {
  DESKTOP_AUTOSTART_DISABLE_PATH,
  DESKTOP_AUTOSTART_ENABLE_PATH,
  DESKTOP_DAILY_POPUP_DRAG_PATH,
  DESKTOP_DAILY_POPUP_HIDE_PATH,
  DESKTOP_DAILY_POPUP_PIN_PATH,
  DESKTOP_DAILY_POPUP_UNPIN_PATH,
  DESKTOP_CLOSE_CANCEL_PATH,
  DESKTOP_CLOSE_QUIT_PATH,
  DESKTOP_CLOSE_TRAY_PATH,
  DESKTOP_OPEN_DISCOVERY_PATH,
  DESKTOP_OPEN_TRENDING_PATH,
  isDailyTrendingPopupView,
  requestDesktopAutostart,
  requestDesktopCloseCancel,
  requestDesktopCloseQuit,
  requestDesktopCloseToTray,
  requestDesktopDragDailyPopup,
  requestDesktopHideDailyPopup,
  requestDesktopOpenDailyTrending,
  requestDesktopOpenDiscovery,
  requestDesktopPinDailyPopup,
} from "./desktop-shell"

describe("isDailyTrendingPopupView", () => {
  it("detects the popup query", () => {
    expect(isDailyTrendingPopupView("?view=daily-trending")).toBe(true)
    expect(isDailyTrendingPopupView("?view=other")).toBe(false)
    expect(isDailyTrendingPopupView("")).toBe(false)
  })
})

describe("desktop shell navigation", () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("navigates intercepted paths on the production sidecar origin", () => {
    const location = { hostname: "127.0.0.1", port: "38472", href: "http://127.0.0.1:38472/" }
    vi.stubGlobal("window", { location })
    requestDesktopAutostart(true)
    expect(location.href).toBe(DESKTOP_AUTOSTART_ENABLE_PATH)
    requestDesktopAutostart(false)
    expect(location.href).toBe(DESKTOP_AUTOSTART_DISABLE_PATH)
    requestDesktopOpenDiscovery("acme", "demo")
    expect(location.href).toBe(`${DESKTOP_OPEN_DISCOVERY_PATH}?owner=acme&repo=demo`)
    requestDesktopOpenDailyTrending()
    expect(location.href).toBe(`${DESKTOP_OPEN_TRENDING_PATH}?range=daily`)
    requestDesktopOpenDailyTrending("weekly")
    expect(location.href).toBe(`${DESKTOP_OPEN_TRENDING_PATH}?range=weekly`)
    requestDesktopHideDailyPopup()
    expect(location.href).toBe(DESKTOP_DAILY_POPUP_HIDE_PATH)
    requestDesktopPinDailyPopup(true)
    expect(location.href).toBe(DESKTOP_DAILY_POPUP_PIN_PATH)
    requestDesktopPinDailyPopup(false)
    expect(location.href).toBe(DESKTOP_DAILY_POPUP_UNPIN_PATH)
    requestDesktopDragDailyPopup()
    expect(location.href).toBe(DESKTOP_DAILY_POPUP_DRAG_PATH)
    requestDesktopCloseToTray()
    expect(location.href).toBe(DESKTOP_CLOSE_TRAY_PATH)
    requestDesktopCloseQuit()
    expect(location.href).toBe(DESKTOP_CLOSE_QUIT_PATH)
    requestDesktopCloseCancel()
    expect(location.href).toBe(DESKTOP_CLOSE_CANCEL_PATH)
  })

  it("does nothing in a normal browser", () => {
    const location = { hostname: "localhost", port: "5273", href: "http://localhost:5273/" }
    vi.stubGlobal("window", { location })
    requestDesktopAutostart(true)
    requestDesktopOpenDiscovery("acme", "demo")
    requestDesktopOpenDailyTrending()
    requestDesktopHideDailyPopup()
    requestDesktopPinDailyPopup(true)
    requestDesktopDragDailyPopup()
    requestDesktopCloseToTray()
    requestDesktopCloseQuit()
    requestDesktopCloseCancel()
    expect(location.href).toBe("http://localhost:5273/")
  })
})
