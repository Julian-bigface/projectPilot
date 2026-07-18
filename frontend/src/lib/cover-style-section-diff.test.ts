import { describe, expect, it } from "vitest"

import {
  diffPromptTemplateSections,
  diffStyleReportParagraphs,
  splitPromptTemplateForReview,
  splitPromptTemplateSections,
  splitStyleReportParagraphs,
  textSegmentDiffHasChanges,
} from "@/lib/cover-style-section-diff"

describe("splitStyleReportParagraphs", () => {
  it("splits on blank lines first", () => {
    const parts = splitStyleReportParagraphs("第一段\n\n第二段")
    expect(parts).toHaveLength(2)
    expect(parts[0]?.text).toBe("第一段")
    expect(parts[1]?.text).toBe("第二段")
  })

  it("splits paragraphs by sentences even when long", () => {
    const text = "第一句。第二句！第三句；"
    const parts = splitStyleReportParagraphs(`${text}\n\n第二段`)
    expect(parts).toHaveLength(4)
    expect(parts[0]?.text).toBe("第一句。")
    expect(parts[1]?.text).toBe("第二句！")
    expect(parts[3]?.text).toBe("第二段")
  })

  it("splits short single block by sentences", () => {
    const parts = splitStyleReportParagraphs("第一句。第二句！")
    expect(parts).toHaveLength(2)
    expect(parts[0]?.text).toBe("第一句。")
    expect(parts[1]?.text).toBe("第二句！")
  })
})

describe("splitPromptTemplateForReview", () => {
  it("splits on 【】 headings and sub-paragraphs", () => {
    const text = "【主视觉】段落A\n\n段落B\n【底栏】底栏内容"
    const chunks = splitPromptTemplateForReview(text)
    expect(chunks.some((c) => c.text === "【主视觉】")).toBe(true)
    expect(chunks.some((c) => c.text === "段落A")).toBe(true)
    expect(chunks.some((c) => c.text === "段落B")).toBe(true)
  })

  it("falls back to style report rules when no headings", () => {
    const sections = splitPromptTemplateSections("只有段落\n\n第二段")
    expect(sections).toHaveLength(2)
    expect(sections[0]?.title).toBeNull()
  })
})

describe("diff helpers", () => {
  it("detects changed style_report sentences without marking whole paragraph", () => {
    const baseline = "保持不变。旧句子。结尾句。"
    const current = "保持不变。新句子。结尾句。"
    const diff = diffStyleReportParagraphs(current, baseline)
    expect(diff.changes).toEqual([
      { index: 1, kind: "modified", baselineText: "旧句子。" },
    ])
    expect(textSegmentDiffHasChanges(diff)).toBe(true)
  })

  it("detects changed prompt_template sub-chunks", () => {
    const current = "【主视觉】新内容\n\n不变段\n【底栏】不变"
    const baseline = "【主视觉】旧内容\n\n不变段\n【底栏】不变"
    const diff = diffPromptTemplateSections(current, baseline)
    expect(diff.changes).toEqual([{ index: 1, kind: "modified", baselineText: "旧内容" }])
  })

  it("classifies added and removed segments", () => {
    const baseline = "A\n\nB\n\nC"
    const current = "A\n\nB改\n\nD"
    const diff = diffStyleReportParagraphs(current, baseline)
    expect(diff.changes.some((c) => c.kind === "modified" && c.baselineText === "B")).toBe(true)
    expect(diff.changes.some((c) => c.kind === "added")).toBe(true)
    expect(diff.removals.some((r) => r.baselineText === "C")).toBe(true)
  })
})
