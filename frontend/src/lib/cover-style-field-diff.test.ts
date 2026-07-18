import { describe, expect, it } from "vitest"

import { diffStyleAgainstBaseline, styleFieldDiffIsEmpty } from "@/lib/cover-style-field-diff"
import { emptyCoverStyleDesignAnalysis } from "@/lib/cover-style-design-analysis"

describe("diffStyleAgainstBaseline", () => {
  it("detects prompt and design_analysis row changes", () => {
    const baseline = {
      prompt_template: "A",
      design_analysis: emptyCoverStyleDesignAnalysis(),
    }
    const current = {
      prompt_template: "B",
      design_analysis: {
        ...emptyCoverStyleDesignAnalysis(),
        whitespace_usage: "generous",
      },
    }
    const diff = diffStyleAgainstBaseline(current, baseline)
    expect(diff.topLevelKeys).toContain("prompt_template")
    expect(diff.topLevelKeys).toContain("design_analysis")
    expect(diff.designAnalysisRowKeys).toEqual(["whitespace_usage"])
    expect(styleFieldDiffIsEmpty(diff)).toBe(false)
  })

  it("returns empty when drafts match", () => {
    const draft = {
      prompt_prefix: "p",
      design_analysis: emptyCoverStyleDesignAnalysis(),
    }
    const diff = diffStyleAgainstBaseline(draft, draft)
    expect(styleFieldDiffIsEmpty(diff)).toBe(true)
  })
})
