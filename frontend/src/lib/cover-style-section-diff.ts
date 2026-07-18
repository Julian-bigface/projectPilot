export type TextSegment = {
  index: number
  text: string
}

export type PromptTemplateSection = {
  index: number
  title: string | null
  text: string
}

export type SegmentReviewChange = {
  index: number
  kind: "modified" | "added"
  baselineText?: string
}

export type TextSegmentDiffResult = {
  changes: SegmentReviewChange[]
  removals: { baselineText: string }[]
}

const PROMPT_SECTION_HEADING = /【[^】]+】/g
const SENTENCE_SPLIT = /[^。！？；\n]+[。！？；]?/g

function splitByBlankLines(text: string): TextSegment[] {
  return text
    .split(/\n\n+/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part, index) => ({ index, text: part }))
}

function splitBySentences(text: string): TextSegment[] {
  const parts = text.match(SENTENCE_SPLIT)?.map((part) => part.trim()).filter(Boolean) ?? []
  if (parts.length === 0 && text.trim()) {
    return [{ index: 0, text: text.trim() }]
  }
  return parts.map((part, index) => ({ index, text: part }))
}

function splitByLines(text: string): TextSegment[] {
  return text
    .split("\n")
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part, index) => ({ index, text: part }))
}

/** 段内优先按句子，其次按行，最后整段 */
function splitIntoReviewChunks(text: string): string[] {
  const trimmed = text.trim()
  if (!trimmed) {
    return []
  }
  const sentences = splitBySentences(trimmed)
  if (sentences.length > 1) {
    return sentences.map((part) => part.text)
  }
  const lines = splitByLines(trimmed)
  if (lines.length > 1) {
    return lines.map((part) => part.text)
  }
  return [trimmed]
}

function assignSequentialIndices(texts: string[]): TextSegment[] {
  return texts.map((text, index) => ({ index, text }))
}

/** 风格说明：空行分段后，每段再按句子/行切，避免整段高亮 */
export function splitStyleReportParagraphs(text: string): TextSegment[] {
  const normalized = (text ?? "").trim()
  if (!normalized) {
    return []
  }
  const paragraphs = splitByBlankLines(normalized)
  const chunks: string[] = []
  for (const paragraph of paragraphs) {
    chunks.push(...splitIntoReviewChunks(paragraph.text))
  }
  if (chunks.length === 0) {
    return assignSequentialIndices(splitIntoReviewChunks(normalized))
  }
  return assignSequentialIndices(chunks)
}

function splitSectionBody(body: string, startIndex: number): TextSegment[] {
  const chunks = splitIntoReviewChunks(body)
  return chunks.map((text, offset) => ({
    index: startIndex + offset,
    text,
  }))
}

/** prompt_template：【分节】标题独立成块，节内再按空行/句子/行切分 */
export function splitPromptTemplateSections(text: string): PromptTemplateSection[] {
  const normalized = text ?? ""
  if (!normalized.trim()) {
    return []
  }

  const headings = [...normalized.matchAll(PROMPT_SECTION_HEADING)]
  if (headings.length === 0) {
    return splitStyleReportParagraphs(normalized).map((part) => ({
      index: part.index,
      title: null,
      text: part.text,
    }))
  }

  const sections: PromptTemplateSection[] = []
  let sectionIndex = 0

  const firstStart = headings[0].index ?? 0
  if (firstStart > 0) {
    const preamble = normalized.slice(0, firstStart).trimEnd()
    if (preamble.trim()) {
      sections.push({ index: sectionIndex++, title: null, text: preamble })
    }
  }

  for (let i = 0; i < headings.length; i += 1) {
    const match = headings[i]
    const start = match.index ?? 0
    const end =
      i + 1 < headings.length ? (headings[i + 1].index ?? normalized.length) : normalized.length
    sections.push({
      index: sectionIndex++,
      title: match[0],
      text: normalized.slice(start, end).trimEnd(),
    })
  }

  return sections
}

/** 审阅 diff 用：在分节基础上再拆成较小块 */
export function splitPromptTemplateForReview(text: string): TextSegment[] {
  const sections = splitPromptTemplateSections(text)
  const chunks: TextSegment[] = []
  let chunkIndex = 0

  for (const section of sections) {
    if (section.title) {
      chunks.push({ index: chunkIndex++, text: section.title })
      const body = section.text.slice(section.title.length).trim()
      const bodyChunks = splitSectionBody(body, chunkIndex)
      chunks.push(...bodyChunks)
      chunkIndex = chunks.length
      continue
    }
    const added = splitSectionBody(section.text, chunkIndex)
    chunks.push(...added)
    chunkIndex = chunks.length
  }

  return chunks
}

type DiffOp =
  | { type: "equal"; currentIndex: number; baselineIndex: number }
  | { type: "insert"; currentIndex: number }
  | { type: "delete"; baselineIndex: number }

function buildLcsOps(current: TextSegment[], baseline: TextSegment[]): DiffOp[] {
  const n = current.length
  const m = baseline.length
  const dp: number[][] = Array.from({ length: n + 1 }, () => Array(m + 1).fill(0))

  for (let i = 1; i <= n; i += 1) {
    for (let j = 1; j <= m; j += 1) {
      if (current[i - 1]?.text === baseline[j - 1]?.text) {
        dp[i][j] = dp[i - 1][j - 1] + 1
      } else {
        dp[i][j] = Math.max(dp[i - 1][j], dp[i][j - 1])
      }
    }
  }

  const raw: DiffOp[] = []
  let i = n
  let j = m
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && current[i - 1]?.text === baseline[j - 1]?.text) {
      raw.push({ type: "equal", currentIndex: i - 1, baselineIndex: j - 1 })
      i -= 1
      j -= 1
    } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
      raw.push({ type: "delete", baselineIndex: j - 1 })
      j -= 1
    } else {
      raw.push({ type: "insert", currentIndex: i - 1 })
      i -= 1
    }
  }

  return raw.reverse()
}

function coalesceReplaceOps(ops: DiffOp[]): DiffOp[] {
  const merged: DiffOp[] = []
  for (let index = 0; index < ops.length; index += 1) {
    const op = ops[index]!
    const next = ops[index + 1]
    if (op.type === "delete" && next?.type === "insert") {
      merged.push({
        type: "equal",
        currentIndex: next.currentIndex,
        baselineIndex: op.baselineIndex,
      })
      index += 1
      continue
    }
    if (op.type === "insert" && next?.type === "delete") {
      merged.push({
        type: "equal",
        currentIndex: op.currentIndex,
        baselineIndex: next.baselineIndex,
      })
      index += 1
      continue
    }
    merged.push(op)
  }
  return merged
}

function diffSegmentLists(current: TextSegment[], baseline: TextSegment[]): TextSegmentDiffResult {
  const ops = coalesceReplaceOps(buildLcsOps(current, baseline))
  const changes: SegmentReviewChange[] = []
  const removals: { baselineText: string }[] = []

  for (const op of ops) {
    if (op.type === "equal") {
      const currentText = current[op.currentIndex]?.text ?? ""
      const baselineText = baseline[op.baselineIndex]?.text ?? ""
      if (currentText !== baselineText) {
        changes.push({
          index: current[op.currentIndex]?.index ?? op.currentIndex,
          kind: "modified",
          baselineText,
        })
      }
      continue
    }
    if (op.type === "insert") {
      changes.push({
        index: current[op.currentIndex]?.index ?? op.currentIndex,
        kind: "added",
      })
      continue
    }
    removals.push({
      baselineText: baseline[op.baselineIndex]?.text ?? "",
    })
  }

  return { changes, removals }
}

export function diffTextSegments(current: TextSegment[], baseline: TextSegment[]): TextSegmentDiffResult {
  return diffSegmentLists(current, baseline)
}

export function diffStyleReportParagraphs(current: string, baseline: string): TextSegmentDiffResult {
  return diffSegmentLists(splitStyleReportParagraphs(current), splitStyleReportParagraphs(baseline))
}

export function diffPromptTemplateSections(current: string, baseline: string): TextSegmentDiffResult {
  return diffSegmentLists(
    splitPromptTemplateForReview(current),
    splitPromptTemplateForReview(baseline)
  )
}

export function textSegmentDiffHasChanges(result: TextSegmentDiffResult): boolean {
  return result.changes.length > 0 || result.removals.length > 0
}

/** @deprecated 兼容旧调用：返回有变更的 current segment index 列表 */
export function changedIndicesFromDiff(result: TextSegmentDiffResult): number[] {
  return result.changes.map((change) => change.index)
}
