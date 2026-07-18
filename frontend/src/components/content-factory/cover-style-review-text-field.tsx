import { useCallback, useMemo, useRef, useState } from "react"

import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { CoverStyleFieldReviewChrome } from "@/components/content-factory/cover-style-field-review-chrome"
import {
  CoverStyleReviewHoverTooltip,
  type ReviewHoverTooltipState,
} from "@/components/content-factory/cover-style-review-hover-tooltip"
import {
  splitPromptTemplateForReview,
  splitStyleReportParagraphs,
  textSegmentDiffHasChanges,
  type SegmentReviewChange,
  type TextSegment,
  type TextSegmentDiffResult,
} from "@/lib/cover-style-section-diff"
import { REVIEW_SEGMENT_HIGHLIGHT } from "@/lib/cover-style-review-segment-styles"
import { getTextareaCaretIndexFromCoords } from "@/lib/textarea-caret-from-point"
import { cn } from "@/lib/utils"

function segmentSeparator(
  mode: "paragraph" | "section",
  value: string,
  segments: TextSegment[],
  index: number
): string {
  if (index >= segments.length - 1) {
    return ""
  }
  if (mode === "section") {
    return segments[index + 1]?.text.startsWith("【") ? "\n" : "\n\n"
  }
  return value.includes("\n\n") ? "\n\n" : ""
}

function segmentIndexAtCaret(
  value: string,
  segments: TextSegment[],
  caret: number
): number | null {
  let searchFrom = 0
  for (const segment of segments) {
    const idx = value.indexOf(segment.text, searchFrom)
    if (idx < 0) {
      continue
    }
    const end = idx + segment.text.length
    if (caret >= idx && caret <= end) {
      return segment.index
    }
    searchFrom = end
  }
  return null
}

function tooltipForChange(
  change: SegmentReviewChange,
  segmentText: string
): Pick<ReviewHoverTooltipState, "label" | "content"> {
  if (change.kind === "added") {
    return { label: "新增", content: segmentText || "（空）" }
  }
  return {
    label: "修改前",
    content: change.baselineText?.trim() ? change.baselineText : "（空）",
  }
}

function HighlightedMirrorTextarea({
  value,
  onChange,
  segments,
  segmentDiff,
  mode,
  readOnly,
  className,
}: {
  value: string
  onChange: (value: string) => void
  segments: TextSegment[]
  segmentDiff: TextSegmentDiffResult
  mode: "paragraph" | "section"
  readOnly?: boolean
  className?: string
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const backdropRef = useRef<HTMLDivElement>(null)
  const changeByIndex = useMemo(() => {
    const map = new Map<number, SegmentReviewChange>()
    for (const change of segmentDiff.changes) {
      map.set(change.index, change)
    }
    return map
  }, [segmentDiff.changes])
  const [hoverTip, setHoverTip] = useState<ReviewHoverTooltipState | null>(null)

  const syncScroll = useCallback(() => {
    const ta = textareaRef.current
    const backdrop = backdropRef.current
    if (!ta || !backdrop) {
      return
    }
    backdrop.scrollTop = ta.scrollTop
    backdrop.scrollLeft = ta.scrollLeft
  }, [])

  const showTipAt = useCallback((clientX: number, clientY: number, label: string, content: string) => {
    setHoverTip({ x: clientX, y: clientY, label, content })
  }, [])

  const updateHoverTip = useCallback(
    (clientX: number, clientY: number) => {
      const ta = textareaRef.current
      if (!ta) {
        setHoverTip(null)
        return
      }
      const caret = getTextareaCaretIndexFromCoords(ta, clientX, clientY)
      const segmentIndex = segmentIndexAtCaret(value, segments, caret)
      if (segmentIndex === null) {
        setHoverTip(null)
        return
      }
      const change = changeByIndex.get(segmentIndex)
      if (!change) {
        setHoverTip(null)
        return
      }
      const segment = segments.find((item) => item.index === segmentIndex)
      const { label, content } = tooltipForChange(change, segment?.text ?? "")
      showTipAt(clientX, clientY, label, content)
    },
    [changeByIndex, segments, showTipAt, value]
  )

  return (
    <div className="relative mt-1.5">
      <div className="relative">
        <div
          ref={backdropRef}
          aria-hidden
          className={cn(
            className,
            "pointer-events-none absolute inset-0 overflow-hidden whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-foreground"
          )}
        >
          {segments.map((segment, index) => {
            const change = changeByIndex.get(segment.index)
            return (
              <span key={`${mode}-${segment.index}`}>
                <span
                  className={cn(change && REVIEW_SEGMENT_HIGHLIGHT[change.kind])}
                >
                  {segment.text}
                </span>
                {segmentSeparator(mode, value, segments, index)}
              </span>
            )
          })}
        </div>
        <Textarea
          ref={textareaRef}
          rows={1}
          className={cn(
            className,
            "relative z-[1] resize-none overflow-hidden whitespace-pre-wrap break-words bg-transparent font-mono text-xs leading-relaxed text-transparent caret-foreground selection:bg-primary/25"
          )}
          value={value}
          disabled={readOnly}
          onChange={(e) => onChange(e.target.value)}
          onScroll={syncScroll}
          onMouseMove={(e) => updateHoverTip(e.clientX, e.clientY)}
          onMouseLeave={() => setHoverTip(null)}
        />
      </div>
      {segmentDiff.removals.length > 0 ? (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {segmentDiff.removals.map((removal, index) => (
            <span
              key={`removed-${index}`}
              className={cn(
                "cursor-help px-1 py-0.5 font-mono text-[11px] leading-relaxed whitespace-pre-wrap",
                REVIEW_SEGMENT_HIGHLIGHT.removed
              )}
              onMouseEnter={(e) =>
                showTipAt(
                  e.clientX,
                  e.clientY,
                  "已删除",
                  removal.baselineText.trim() || "（空）"
                )
              }
              onMouseMove={(e) =>
                showTipAt(
                  e.clientX,
                  e.clientY,
                  "已删除",
                  removal.baselineText.trim() || "（空）"
                )
              }
              onMouseLeave={() => setHoverTip(null)}
            >
              {removal.baselineText.trim() || "（空）"}
            </span>
          ))}
        </div>
      ) : null}
      {hoverTip ? <CoverStyleReviewHoverTooltip tip={hoverTip} /> : null}
    </div>
  )
}

export function CoverStyleReviewTextField({
  label,
  value,
  mode,
  segmentDiff,
  highlighted,
  pendingReview,
  readOnly,
  onChange,
  onKeep,
  onRevert,
  reviewDisabled,
  textareaClassName,
}: {
  label: string
  value: string
  mode: "paragraph" | "section"
  segmentDiff: TextSegmentDiffResult
  highlighted?: boolean
  pendingReview?: boolean
  readOnly?: boolean
  onChange: (value: string) => void
  onKeep?: () => void
  onRevert?: () => void
  reviewDisabled?: boolean
  textareaClassName?: string
}) {
  const hasSegmentDiff = textSegmentDiffHasChanges(segmentDiff)
  const showInlineDiff =
    (pendingReview || highlighted) &&
    hasSegmentDiff &&
    (value.trim().length > 0 || segmentDiff.removals.length > 0)

  const segments =
    mode === "section"
      ? splitPromptTemplateForReview(value)
      : splitStyleReportParagraphs(value)

  return (
    <CoverStyleFieldReviewChrome
      highlighted={highlighted}
      pendingReview={pendingReview}
      disabled={reviewDisabled}
    >
      <div>
        <div className="flex items-center justify-between gap-2">
          <Label className="text-sm font-medium">{label}</Label>
          {pendingReview && !reviewDisabled && (onKeep || onRevert) ? (
            <div className="flex shrink-0 items-center gap-2">
              {onKeep ? (
                <button
                  type="button"
                  className="text-muted-foreground hover:text-foreground text-[10px] transition-colors"
                  onClick={onKeep}
                >
                  保留
                </button>
              ) : null}
              {onRevert ? (
                <button
                  type="button"
                  className="text-muted-foreground hover:text-destructive text-[10px] transition-colors"
                  onClick={onRevert}
                >
                  撤销此项
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
        {showInlineDiff ? (
          <HighlightedMirrorTextarea
            value={value}
            onChange={onChange}
            segments={segments}
            segmentDiff={segmentDiff}
            mode={mode}
            readOnly={readOnly}
            className={textareaClassName}
          />
        ) : (
          <Textarea
            rows={1}
            className={cn(textareaClassName, "mt-1.5")}
            value={value}
            disabled={readOnly}
            onChange={(e) => onChange(e.target.value)}
          />
        )}
      </div>
    </CoverStyleFieldReviewChrome>
  )
}
