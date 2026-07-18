import { describe, expect, it } from "vitest"

import { normalizeEscapedNewlines } from "@/lib/normalize-escaped-newlines"

describe("normalizeEscapedNewlines", () => {
  it("leaves real newlines unchanged", () => {
    expect(normalizeEscapedNewlines("a\nb")).toBe("a\nb")
  })

  it("converts literal backslash-n sequences", () => {
    expect(normalizeEscapedNewlines("line1\\nline2")).toBe("line1\nline2")
  })

  it("returns empty string as-is", () => {
    expect(normalizeEscapedNewlines("")).toBe("")
  })
})
