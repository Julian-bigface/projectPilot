import { describe, expect, it } from "vitest"

import {
  SIDEBAR_WIDTH_DEFAULT,
  SIDEBAR_WIDTH_MAX,
  SIDEBAR_WIDTH_MIN,
  clampSidebarWidth,
} from "./sidebar-width"

describe("clampSidebarWidth", () => {
  it("keeps the default width", () => {
    expect(clampSidebarWidth(SIDEBAR_WIDTH_DEFAULT, 1280)).toBe(SIDEBAR_WIDTH_DEFAULT)
  })

  it("clamps to min and max", () => {
    expect(clampSidebarWidth(80, 1280)).toBe(SIDEBAR_WIDTH_MIN)
    expect(clampSidebarWidth(900, 1280)).toBe(SIDEBAR_WIDTH_MAX)
  })

  it("does not exceed half the viewport", () => {
    expect(clampSidebarWidth(480, 700)).toBe(350)
  })

  it("falls back when the value is invalid", () => {
    expect(clampSidebarWidth(Number.NaN, 1280)).toBe(SIDEBAR_WIDTH_DEFAULT)
  })
})
