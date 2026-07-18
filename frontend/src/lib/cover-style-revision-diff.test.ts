import { describe, expect, it } from "vitest"

import {
  aiAgentRevisionsUnderUserSave,
  formatRevisionDiffLines,
  previewSequenceInOrder,
  previousUserSaveRevision,
  railVisibleRevisions,
  revisionRailTooltipTitle,
} from "@/lib/cover-style-revision-diff"
import type { CoverStyleRevisionSummary } from "@/types/content-factory"

function rev(
  partial: Partial<CoverStyleRevisionSummary> &
    Pick<CoverStyleRevisionSummary, "id" | "revision_index" | "source">
): CoverStyleRevisionSummary {
  return {
    instruction: null,
    created_at: "2026-07-08T00:00:00Z",
    example_image_url: null,
    event_type: null,
    reason: null,
    ...partial,
  }
}

describe("previousUserSaveRevision", () => {
  const ordered = [
    rev({ id: 1, revision_index: 1, source: "preview" }),
    rev({ id: 2, revision_index: 2, source: "user_save" }),
    rev({ id: 3, revision_index: 3, source: "preview" }),
    rev({ id: 4, revision_index: 4, source: "user_save" }),
  ]

  it("returns latest user_save before current index", () => {
    expect(previousUserSaveRevision(ordered, ordered[3]!)?.id).toBe(2)
    expect(previousUserSaveRevision(ordered, ordered[2]!)?.id).toBe(2)
  })

  it("returns null for first user_save", () => {
    expect(previousUserSaveRevision(ordered, ordered[1]!)).toBeNull()
  })
})

describe("formatRevisionDiffLines", () => {
  it("expands design_analysis row labels", () => {
    const lines = formatRevisionDiffLines({
      topLevelKeys: ["prompt_template", "design_analysis"],
      designAnalysisRowKeys: ["layout_structure", "whitespace_usage"],
      styleReportDiff: { changes: [], removals: [] },
      promptTemplateDiff: { changes: [], removals: [] },
    })
    expect(lines).toEqual(["提示词模板", "视觉解构（布局、留白）"])
  })
})

describe("revisionRailTooltipTitle", () => {
  const ordered = [
    rev({ id: 1, revision_index: 1, source: "preview", instruction: "初始示例图" }),
    rev({ id: 2, revision_index: 2, source: "user_save" }),
    rev({ id: 3, revision_index: 3, source: "preview", instruction: "生成示例图" }),
    rev({ id: 4, revision_index: 4, source: "user_save" }),
    rev({
      id: 5,
      revision_index: 5,
      source: "ai_agent",
      event_type: "color_tokens_changed",
      reason: "调暖",
    }),
  ]

  it("numbers preview revisions independently", () => {
    expect(revisionRailTooltipTitle(ordered[0]!, ordered)).toBe("生成 #1")
    expect(revisionRailTooltipTitle(ordered[2]!, ordered)).toBe("生成 #2")
    expect(previewSequenceInOrder(ordered, ordered[2]!)).toBe(2)
  })

  it("numbers user_save revisions independently", () => {
    expect(revisionRailTooltipTitle(ordered[1]!, ordered)).toBe("已保存 #1")
    expect(revisionRailTooltipTitle(ordered[3]!, ordered)).toBe("已保存 #2")
  })

  it("numbers ai_agent revisions independently", () => {
    expect(revisionRailTooltipTitle(ordered[4]!, ordered)).toBe("AI #1 · 颜色")
  })
})

describe("railVisibleRevisions / aiAgentRevisionsUnderUserSave", () => {
  const ordered = [
    rev({ id: 1, revision_index: 1, source: "user_save" }),
    rev({
      id: 2,
      revision_index: 2,
      source: "ai_agent",
      event_type: "prompt_template_changed",
      reason: "改模板",
    }),
    rev({
      id: 3,
      revision_index: 3,
      source: "ai_agent",
      event_type: "design_analysis_changed",
      reason: "改解构",
    }),
    rev({ id: 4, revision_index: 4, source: "preview", instruction: "出图" }),
    rev({ id: 5, revision_index: 5, source: "user_save" }),
    rev({
      id: 6,
      revision_index: 6,
      source: "ai_agent",
      event_type: "color_tokens_changed",
      reason: "未保存前的 AI",
    }),
  ]

  it("hides ai_agent from rail dots", () => {
    expect(railVisibleRevisions(ordered).map((item) => item.id)).toEqual([1, 4, 5])
  })

  it("attaches intervening ai_agent steps to the next user_save", () => {
    expect(aiAgentRevisionsUnderUserSave(ordered, ordered[4]!).map((item) => item.id)).toEqual([
      2, 3,
    ])
    expect(aiAgentRevisionsUnderUserSave(ordered, ordered[0]!)).toEqual([])
  })
})
