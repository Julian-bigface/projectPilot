import { fetchContentFactoryCoverStyleRevision } from "@/lib/content-factory-api"
import {
  diffStyleAgainstBaseline,
  styleFieldDiffIsEmpty,
  type ContentFactoryCoverStyleDraftField,
  type StyleFieldDiff,
} from "@/lib/cover-style-field-diff"
import { revisionDraftFromRead } from "@/lib/cover-style-revision-draft"
import type {
  ContentFactoryCoverStyle,
  CoverStyleRevisionSummary,
} from "@/types/content-factory"

const FIELD_LABELS: Record<ContentFactoryCoverStyleDraftField, string> = {
  label: "风格名称",
  style_report: "风格说明",
  design_analysis: "视觉解构",
  prompt_template: "提示词模板",
  prompt_prefix: "画面前缀",
  negative_prompt: "负向提示词",
  color_tokens: "颜色 token",
  font_tokens: "字体 token",
}

const DESIGN_ANALYSIS_ROW_LABELS: Record<string, string> = {
  design_category: "类别",
  design_system: "体系",
  overall_mood: "气质",
  layout_structure: "布局",
  title_ratio: "标题占比",
  information_density: "信息密度",
  whitespace_usage: "留白",
  visual_components: "组件",
  unique_memory_point: "记忆点",
}

export function previousUserSaveRevision(
  ordered: CoverStyleRevisionSummary[],
  current: CoverStyleRevisionSummary
): CoverStyleRevisionSummary | null {
  return (
    ordered
      .filter(
        (item) => item.source === "user_save" && item.revision_index < current.revision_index
      )
      .sort((a, b) => b.revision_index - a.revision_index)[0] ?? null
  )
}

export function formatRevisionDiffFieldEntries(
  diff: StyleFieldDiff
): Array<{ field: ContentFactoryCoverStyleDraftField; label: string }> {
  const entries: Array<{ field: ContentFactoryCoverStyleDraftField; label: string }> = []
  for (const key of diff.topLevelKeys) {
    if (key === "design_analysis" && diff.designAnalysisRowKeys.length > 0) {
      const rows = diff.designAnalysisRowKeys
        .map((rowKey) => DESIGN_ANALYSIS_ROW_LABELS[rowKey] ?? rowKey)
        .join("、")
      entries.push({
        field: "design_analysis",
        label: `${FIELD_LABELS.design_analysis}（${rows}）`,
      })
    } else {
      entries.push({ field: key, label: FIELD_LABELS[key] })
    }
  }
  return entries
}

export function formatRevisionDiffLines(diff: StyleFieldDiff): string[] {
  return formatRevisionDiffFieldEntries(diff).map((entry) => entry.label)
}

export function previewSequenceInOrder(
  ordered: CoverStyleRevisionSummary[],
  item: CoverStyleRevisionSummary
): number {
  const previews = ordered.filter((revision) => revision.source === "preview")
  const index = previews.findIndex((revision) => revision.id === item.id)
  return index >= 0 ? index + 1 : item.revision_index
}

export function userSaveSequenceInOrder(
  ordered: CoverStyleRevisionSummary[],
  item: CoverStyleRevisionSummary
): number {
  const saves = ordered.filter((revision) => revision.source === "user_save")
  const index = saves.findIndex((revision) => revision.id === item.id)
  return index >= 0 ? index + 1 : item.revision_index
}

export function aiAgentSequenceInOrder(
  ordered: CoverStyleRevisionSummary[],
  item: CoverStyleRevisionSummary
): number {
  const agents = ordered.filter((revision) => revision.source === "ai_agent")
  const index = agents.findIndex((revision) => revision.id === item.id)
  return index >= 0 ? index + 1 : item.revision_index
}

/** 版本轨可见点：不含独立 ai_agent（步骤挂到后续 user_save） */
export function railVisibleRevisions(
  ordered: CoverStyleRevisionSummary[]
): CoverStyleRevisionSummary[] {
  return ordered.filter((item) => item.source !== "ai_agent")
}

/**
 * 归属某次 user_save 的 AI 步骤：
 * 位于「上一次 user_save」与「本次 user_save」之间的 ai_agent。
 */
export function aiAgentRevisionsUnderUserSave(
  ordered: CoverStyleRevisionSummary[],
  userSave: CoverStyleRevisionSummary
): CoverStyleRevisionSummary[] {
  if (userSave.source !== "user_save") {
    return []
  }
  const prev = previousUserSaveRevision(ordered, userSave)
  const lower = prev?.revision_index ?? Number.NEGATIVE_INFINITY
  return ordered.filter(
    (item) =>
      item.source === "ai_agent" &&
      item.revision_index > lower &&
      item.revision_index < userSave.revision_index
  )
}

const EVENT_TYPE_TO_FIELD: Record<string, ContentFactoryCoverStyleDraftField> = {
  color_tokens_changed: "color_tokens",
  font_tokens_changed: "font_tokens",
  prompt_template_changed: "prompt_template",
  prompt_prefix_changed: "prompt_prefix",
  negative_prompt_changed: "negative_prompt",
  design_analysis_changed: "design_analysis",
  label_changed: "label",
  style_report_changed: "style_report",
}

export function fieldFromAiAgentEventType(
  eventType: string | null | undefined
): ContentFactoryCoverStyleDraftField | null {
  if (!eventType) {
    return null
  }
  return EVENT_TYPE_TO_FIELD[eventType] ?? null
}

const EVENT_TYPE_LABELS: Record<string, string> = {
  color_tokens_changed: "颜色",
  font_tokens_changed: "字体",
  prompt_template_changed: "提示词模板",
  prompt_prefix_changed: "画面前缀",
  negative_prompt_changed: "负向提示词",
  design_analysis_changed: "视觉解构",
  label_changed: "风格名称",
  style_report_changed: "风格说明",
}

export function revisionRailTooltipTitle(
  item: CoverStyleRevisionSummary,
  ordered?: CoverStyleRevisionSummary[]
): string {
  if (item.source === "user_save") {
    const seq = ordered ? userSaveSequenceInOrder(ordered, item) : item.revision_index
    return `已保存 #${seq}`
  }
  if (item.source === "preview") {
    const seq = ordered ? previewSequenceInOrder(ordered, item) : item.revision_index
    return `生成 #${seq}`
  }
  if (item.source === "ai_agent") {
    const seq = ordered ? aiAgentSequenceInOrder(ordered, item) : item.revision_index
    const eventKey = item.event_type?.trim() || ""
    const detail =
      EVENT_TYPE_LABELS[eventKey] ||
      eventKey ||
      item.reason?.trim() ||
      "AI 调整"
    return `AI #${seq} · ${detail}`
  }
  const detail =
    item.event_type?.trim() ||
    item.reason?.trim() ||
    item.instruction?.trim() ||
    "AI 调整"
  return `#${item.revision_index} · ${detail}`
}

const revisionDetailCache = new Map<string, Awaited<ReturnType<typeof fetchContentFactoryCoverStyleRevision>>>()

function revisionCacheKey(styleId: string, revisionId: number): string {
  return `${styleId}:${revisionId}`
}

async function fetchRevisionCached(
  libraryId: number,
  styleId: string,
  revisionId: number
) {
  const key = revisionCacheKey(styleId, revisionId)
  const cached = revisionDetailCache.get(key)
  if (cached) {
    return cached
  }
  const rev = await fetchContentFactoryCoverStyleRevision(libraryId, styleId, revisionId)
  revisionDetailCache.set(key, rev)
  return rev
}

export function clearRevisionDetailCache(styleId?: string): void {
  if (!styleId) {
    revisionDetailCache.clear()
    return
  }
  for (const key of revisionDetailCache.keys()) {
    if (key.startsWith(`${styleId}:`)) {
      revisionDetailCache.delete(key)
    }
  }
}

export type RevisionSaveDiffFieldEntry = {
  field: ContentFactoryCoverStyleDraftField | null
  label: string
}

export type RevisionSaveDiffTooltip = {
  title: string
  entries: RevisionSaveDiffFieldEntry[]
  lines: string[]
  isFirstSave: boolean
  reason?: string | null
}

/** 相对上次 user_save（或 preSave 基准）的字段 diff，供版本轨 tooltip 使用 */
export async function loadRevisionSaveDiffTooltip(
  libraryId: number,
  styleId: string,
  ordered: CoverStyleRevisionSummary[],
  item: CoverStyleRevisionSummary,
  preSaveBaselineDraft: Partial<ContentFactoryCoverStyle> | null
): Promise<RevisionSaveDiffTooltip> {
  const title = revisionRailTooltipTitle(item, ordered)
  const baselineRevision = previousUserSaveRevision(ordered, item)
  const currentRev = await fetchRevisionCached(libraryId, styleId, item.id)
  const currentDraft = revisionDraftFromRead(currentRev)

  let baselineDraft: Partial<ContentFactoryCoverStyle>
  let isFirstSave = false
  if (baselineRevision) {
    const baselineRev = await fetchRevisionCached(libraryId, styleId, baselineRevision.id)
    baselineDraft = revisionDraftFromRead(baselineRev)
  } else if (item.source === "user_save") {
    isFirstSave = true
    baselineDraft = preSaveBaselineDraft ?? {}
  } else {
    baselineDraft = preSaveBaselineDraft ?? {}
  }

  const diff = diffStyleAgainstBaseline(currentDraft, baselineDraft)
  if (styleFieldDiffIsEmpty(diff)) {
    const label = isFirstSave ? "首次保存里程碑，字段与基准一致" : "相对上次保存无字段变更"
    return {
      title,
      entries: [{ field: null, label }],
      lines: [label],
      isFirstSave,
    }
  }

  const entries = formatRevisionDiffFieldEntries(diff)
  return {
    title,
    entries,
    lines: entries.map((entry) => entry.label),
    isFirstSave,
  }
}

/** ai_agent：before → after 字段 diff，供点击展开详情 */
export async function loadAiAgentDiffTooltip(
  libraryId: number,
  styleId: string,
  ordered: CoverStyleRevisionSummary[],
  item: CoverStyleRevisionSummary
): Promise<RevisionSaveDiffTooltip> {
  const title = revisionRailTooltipTitle(item, ordered)
  const rev = await fetchRevisionCached(libraryId, styleId, item.id)
  const afterDraft = revisionDraftFromRead(rev)
  const before = rev.before_snapshot
  const beforeDraft = before
    ? {
        prompt_prefix: before.prompt_prefix,
        prompt_template: before.prompt_template,
        negative_prompt: before.negative_prompt,
        style_report: before.style_report ?? undefined,
        design_analysis: before.design_analysis ?? undefined,
        color_tokens: before.color_tokens,
        font_tokens: before.font_tokens,
      }
    : {}

  const diff = diffStyleAgainstBaseline(afterDraft, beforeDraft)
  if (styleFieldDiffIsEmpty(diff)) {
    return {
      title,
      entries: [{ field: null, label: "无字段变更" }],
      lines: ["无字段变更"],
      isFirstSave: false,
      reason: rev.reason ?? item.reason,
    }
  }

  const entries = formatRevisionDiffFieldEntries(diff)
  return {
    title,
    entries,
    lines: entries.map((entry) => entry.label),
    isFirstSave: false,
    reason: rev.reason ?? item.reason,
  }
}

export type UserSaveAiStepTooltip = {
  title: string
  field: ContentFactoryCoverStyleDraftField | null
  reason?: string | null
  lines: string[]
}

/** 某次 user_save 下挂的 AI 步骤详情（点击字段标题展开） */
export async function loadUserSaveAiStepsTooltip(
  libraryId: number,
  styleId: string,
  ordered: CoverStyleRevisionSummary[],
  userSave: CoverStyleRevisionSummary
): Promise<UserSaveAiStepTooltip[]> {
  const agents = aiAgentRevisionsUnderUserSave(ordered, userSave)
  return Promise.all(
    agents.map(async (agent) => {
      const detail = await loadAiAgentDiffTooltip(libraryId, styleId, ordered, agent)
      return {
        title: detail.title,
        field: fieldFromAiAgentEventType(agent.event_type),
        reason: detail.reason,
        lines: detail.lines,
      }
    })
  )
}
