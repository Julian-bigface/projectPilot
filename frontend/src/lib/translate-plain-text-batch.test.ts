import { describe, expect, it } from "vitest"

import { collectMissingDescriptionSources } from "./translate-plain-text-batch"

describe("collectMissingDescriptionSources", () => {
  it("skips empty, translated and skipped sources", () => {
    const translated = new Set(["Done"])
    const result = collectMissingDescriptionSources(
      ["Hello", "   ", null, "Done", "Failed", undefined],
      (source) => translated.has(source),
      new Set(["Failed"])
    )
    expect(result).toEqual(["Hello"])
  })

  it("dedupes identical descriptions and trims", () => {
    const result = collectMissingDescriptionSources(
      ["Same text", " Same text ", "Other"],
      () => false
    )
    expect(result).toEqual(["Same text", "Other"])
  })
})
