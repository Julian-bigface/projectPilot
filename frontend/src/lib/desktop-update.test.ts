import { afterEach, describe, expect, it, vi } from "vitest"

import {
  DESKTOP_CHECK_UPDATE_PATH,
  canCheckDesktopUpdate,
  requestDesktopUpdateCheck,
} from "./desktop-update"

describe("requestDesktopUpdateCheck", () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("navigates to the shell-intercepted path on production sidecar origin", () => {
    const location = { hostname: "127.0.0.1", port: "38472", href: "http://127.0.0.1:38472/" }
    vi.stubGlobal("window", { location })
    expect(canCheckDesktopUpdate()).toBe(true)
    requestDesktopUpdateCheck()
    expect(location.href).toBe(DESKTOP_CHECK_UPDATE_PATH)
  })

  it("does nothing in a normal browser", () => {
    const location = { hostname: "localhost", port: "5273", href: "http://localhost:5273/" }
    vi.stubGlobal("window", { location })
    expect(canCheckDesktopUpdate()).toBe(false)
    requestDesktopUpdateCheck()
    expect(location.href).toBe("http://localhost:5273/")
  })
})
