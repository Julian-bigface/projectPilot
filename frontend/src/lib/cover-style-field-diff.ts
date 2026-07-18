import { normalizeCoverStyleDesignAnalysis } from "@/lib/cover-style-design-analysis"
import {
  diffPromptTemplateSections,
  diffStyleReportParagraphs,
  type TextSegmentDiffResult,
} from "@/lib/cover-style-section-diff"
import type { ContentFactoryCoverStyle, CoverStyleDesignAnalysis } from "@/types/content-factory"

export type ContentFactoryCoverStyleDraftField =
  | "label"
  | "prompt_prefix"
  | "prompt_template"
  | "negative_prompt"
  | "style_report"
  | "design_analysis"
  | "color_tokens"
  | "font_tokens"

export type StyleFieldDiff = {
  topLevelKeys: ContentFactoryCoverStyleDraftField[]
  designAnalysisRowKeys: string[]
  styleReportDiff: TextSegmentDiffResult
  promptTemplateDiff: TextSegmentDiffResult
}

const DESIGN_ANALYSIS_ROW_KEYS = [
  "design_category",
  "design_system",
  "overall_mood",
  "layout_structure",
  "title_ratio",
  "information_density",
  "whitespace_usage",
  "visual_components",
  "unique_memory_point",
] as const

function designAnalysisRowValue(
  analysis: CoverStyleDesignAnalysis,
  key: (typeof DESIGN_ANALYSIS_ROW_KEYS)[number]
): string {
  switch (key) {
    case "layout_structure":
      return analysis.layout_system.structure
    case "title_ratio":
      return analysis.typography_strategy.title_ratio
    case "visual_components":
      return analysis.visual_components.join("\n")
    default:
      return String(analysis[key as keyof CoverStyleDesignAnalysis] ?? "")
  }
}

function diffDesignAnalysisRows(
  current: CoverStyleDesignAnalysis | null | undefined,
  baseline: CoverStyleDesignAnalysis | null | undefined
): string[] {
  const left = normalizeCoverStyleDesignAnalysis(current)
  const right = normalizeCoverStyleDesignAnalysis(baseline)
  return DESIGN_ANALYSIS_ROW_KEYS.filter(
    (key) => designAnalysisRowValue(left, key) !== designAnalysisRowValue(right, key)
  )
}

export function diffStyleAgainstBaseline(
  current: Partial<ContentFactoryCoverStyle>,
  baseline: Partial<ContentFactoryCoverStyle>
): StyleFieldDiff {
  const topLevelKeys: ContentFactoryCoverStyleDraftField[] = []

  if (current.label !== undefined && current.label !== baseline.label) {
    topLevelKeys.push("label")
  }
  if (
    current.prompt_prefix !== undefined &&
    current.prompt_prefix !== baseline.prompt_prefix
  ) {
    topLevelKeys.push("prompt_prefix")
  }
  if (
    current.prompt_template !== undefined &&
    current.prompt_template !== baseline.prompt_template
  ) {
    topLevelKeys.push("prompt_template")
  }
  if (
    current.negative_prompt !== undefined &&
    current.negative_prompt !== baseline.negative_prompt
  ) {
    topLevelKeys.push("negative_prompt")
  }
  if (
    current.style_report !== undefined &&
    (current.style_report ?? "") !== (baseline.style_report ?? "")
  ) {
    topLevelKeys.push("style_report")
  }
  if (
    current.color_tokens !== undefined &&
    JSON.stringify(current.color_tokens) !== JSON.stringify(baseline.color_tokens)
  ) {
    topLevelKeys.push("color_tokens")
  }
  if (
    current.font_tokens !== undefined &&
    JSON.stringify(current.font_tokens) !== JSON.stringify(baseline.font_tokens)
  ) {
    topLevelKeys.push("font_tokens")
  }

  const designAnalysisRowKeys = diffDesignAnalysisRows(
    current.design_analysis,
    baseline.design_analysis
  )
  if (designAnalysisRowKeys.length > 0) {
    topLevelKeys.push("design_analysis")
  }

  const styleReportDiff =
    topLevelKeys.includes("style_report")
      ? diffStyleReportParagraphs(current.style_report ?? "", baseline.style_report ?? "")
      : { changes: [], removals: [] }

  const promptTemplateDiff =
    topLevelKeys.includes("prompt_template")
      ? diffPromptTemplateSections(
          current.prompt_template ?? "",
          baseline.prompt_template ?? ""
        )
      : { changes: [], removals: [] }

  return {
    topLevelKeys,
    designAnalysisRowKeys,
    styleReportDiff,
    promptTemplateDiff,
  }
}

export function styleFieldDiffIsEmpty(diff: StyleFieldDiff): boolean {
  return diff.topLevelKeys.length === 0
}
