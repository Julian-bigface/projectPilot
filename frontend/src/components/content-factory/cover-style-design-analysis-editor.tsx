import { useCallback, useState } from "react"

import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { CoverStyleFieldReviewChrome } from "@/components/content-factory/cover-style-field-review-chrome"
import {
  CoverStyleReviewHoverTooltip,
  type ReviewHoverTooltipState,
} from "@/components/content-factory/cover-style-review-hover-tooltip"
import { normalizeCoverStyleDesignAnalysis } from "@/lib/cover-style-design-analysis"
import {
  REVIEW_SEGMENT_HIGHLIGHT,
  reviewRowChangeKind,
  type ReviewSegmentKind,
} from "@/lib/cover-style-review-segment-styles"
import { cn } from "@/lib/utils"
import type { CoverStyleDesignAnalysis } from "@/types/content-factory"

const EDITOR_TEXTAREA_CLASS = cn(
  "w-full min-w-0 rounded-sm border-0 bg-transparent px-2 py-1 text-xs shadow-none outline-none",
  "transition-[box-shadow] focus-visible:ring-1 focus-visible:ring-ring focus-visible:ring-offset-0",
  "min-h-[1.5rem] resize-none overflow-hidden whitespace-pre-wrap [field-sizing:content] leading-relaxed"
)

type RowDef = {
  key: string
  label: string
  value: string
  onChange: (value: string) => void
}

function tooltipForRowKind(
  kind: ReviewSegmentKind,
  baselineValue: string,
  currentValue: string
): Pick<ReviewHoverTooltipState, "label" | "content"> {
  if (kind === "added") {
    return { label: "新增", content: currentValue.trim() || "（空）" }
  }
  if (kind === "removed") {
    return { label: "已删除", content: baselineValue.trim() || "（空）" }
  }
  return {
    label: "修改前",
    content: baselineValue.trim() || "（空）",
  }
}

function ReviewHoverTextarea({
  value,
  onChange,
  readOnly,
  className,
  placeholder,
  changeKind,
  baselineValue,
}: {
  value: string
  onChange: (value: string) => void
  readOnly?: boolean
  className?: string
  placeholder?: string
  changeKind: ReviewSegmentKind | null
  baselineValue: string
}) {
  const [hoverTip, setHoverTip] = useState<ReviewHoverTooltipState | null>(null)

  const showTip = useCallback(
    (clientX: number, clientY: number) => {
      if (!changeKind) {
        setHoverTip(null)
        return
      }
      const { label, content } = tooltipForRowKind(changeKind, baselineValue, value)
      setHoverTip({ x: clientX, y: clientY, label, content })
    },
    [baselineValue, changeKind, value]
  )

  return (
    <>
      <Textarea
        rows={1}
        className={className}
        placeholder={placeholder}
        value={value}
        disabled={readOnly}
        onChange={(e) => onChange(e.target.value)}
        onMouseMove={(e) => showTip(e.clientX, e.clientY)}
        onMouseLeave={() => setHoverTip(null)}
      />
      {hoverTip ? <CoverStyleReviewHoverTooltip tip={hoverTip} /> : null}
    </>
  )
}

function EditableRow({
  label,
  value,
  onChange,
  highlighted,
  readOnly,
  baselineValue,
}: RowDef & {
  highlighted?: boolean
  readOnly?: boolean
  baselineValue?: string
}) {
  const changeKind =
    highlighted && baselineValue !== undefined
      ? reviewRowChangeKind(value, baselineValue)
      : null

  return (
    <div className="flex gap-2 rounded-sm">
      <dt className="text-muted-foreground w-14 shrink-0 pt-0.5">{label}</dt>
      <dd
        className={cn(
          "min-w-0 flex-1 rounded-sm",
          changeKind && REVIEW_SEGMENT_HIGHLIGHT[changeKind]
        )}
      >
        <ReviewHoverTextarea
          className={EDITOR_TEXTAREA_CLASS}
          value={value}
          readOnly={readOnly}
          onChange={onChange}
          changeKind={changeKind}
          baselineValue={baselineValue ?? ""}
        />
      </dd>
    </div>
  )
}

function HighlightedMultiLineField({
  label,
  value,
  baselineValue,
  highlighted,
  readOnly,
  placeholder,
  onChange,
}: {
  label: string
  value: string
  baselineValue: string
  highlighted?: boolean
  readOnly?: boolean
  placeholder?: string
  onChange: (value: string) => void
}) {
  const changeKind = highlighted ? reviewRowChangeKind(value, baselineValue) : null

  return (
    <div className="mt-2 flex gap-2 rounded-sm">
      <Label className="text-muted-foreground w-14 shrink-0 pt-0.5 text-xs font-normal">
        {label}
      </Label>
      <div
        className={cn(
          "min-w-0 flex-1 rounded-sm",
          changeKind && REVIEW_SEGMENT_HIGHLIGHT[changeKind]
        )}
      >
        <ReviewHoverTextarea
          className={EDITOR_TEXTAREA_CLASS}
          placeholder={placeholder}
          value={value}
          readOnly={readOnly}
          onChange={onChange}
          changeKind={changeKind}
          baselineValue={baselineValue}
        />
      </div>
    </div>
  )
}

export function CoverStyleDesignAnalysisEditor({
  analysis,
  baselineAnalysis,
  onChange,
  className,
  highlightRowKeys,
  readOnly,
  highlighted,
  pendingReview,
  onKeep,
  onRevert,
  reviewDisabled,
}: {
  analysis: CoverStyleDesignAnalysis | null | undefined
  baselineAnalysis?: CoverStyleDesignAnalysis | null | undefined
  onChange: (value: CoverStyleDesignAnalysis) => void
  className?: string
  highlightRowKeys?: string[]
  readOnly?: boolean
  highlighted?: boolean
  pendingReview?: boolean
  onKeep?: () => void
  onRevert?: () => void
  reviewDisabled?: boolean
}) {
  const value = normalizeCoverStyleDesignAnalysis(analysis)
  const baseline = normalizeCoverStyleDesignAnalysis(baselineAnalysis)
  const highlightSet = new Set(highlightRowKeys ?? [])

  const baselineForKey = (key: string): string | undefined => {
    switch (key) {
      case "layout_structure":
        return baseline.layout_system.structure
      case "title_ratio":
        return baseline.typography_strategy.title_ratio
      case "visual_components":
        return baseline.visual_components.join("、")
      default:
        return String(baseline[key as keyof CoverStyleDesignAnalysis] ?? "")
    }
  }

  const patch = (partial: Partial<CoverStyleDesignAnalysis>) => {
    onChange({ ...value, ...partial })
  }

  const rows: RowDef[] = []
  const push = (key: string, label: string, fieldValue: string, onFieldChange: (v: string) => void) => {
    rows.push({ key, label, value: fieldValue, onChange: onFieldChange })
  }

  push("design_category", "类别", value.design_category, (v) => patch({ design_category: v }))
  push("design_system", "体系", value.design_system, (v) => patch({ design_system: v }))
  push("overall_mood", "气质", value.overall_mood, (v) => patch({ overall_mood: v }))
  push("layout_structure", "布局", value.layout_system.structure, (v) =>
    patch({ layout_system: { ...value.layout_system, structure: v } })
  )
  push("title_ratio", "标题占比", value.typography_strategy.title_ratio, (v) =>
    patch({ typography_strategy: { ...value.typography_strategy, title_ratio: v } })
  )
  push("information_density", "信息密度", value.information_density, (v) =>
    patch({ information_density: v })
  )
  push("whitespace_usage", "留白", value.whitespace_usage, (v) => patch({ whitespace_usage: v }))

  return (
    <CoverStyleFieldReviewChrome
      highlighted={highlighted}
      pendingReview={pendingReview}
      disabled={reviewDisabled}
      className={cn(
        "border-border bg-muted/20 rounded-md border p-3 text-xs leading-relaxed",
        className
      )}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-foreground font-medium">视觉解构</p>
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
      <dl className="grid gap-1.5">
        {rows.map(({ key, ...row }) => (
          <EditableRow
            key={key}
            {...row}
            readOnly={readOnly}
            highlighted={highlightSet.has(key)}
            baselineValue={baselineForKey(key)}
          />
        ))}
      </dl>
      <HighlightedMultiLineField
        label="组件"
        placeholder="每行一个，或用顿号分隔"
        value={value.visual_components.join("、")}
        baselineValue={baselineForKey("visual_components") ?? ""}
        highlighted={highlightSet.has("visual_components")}
        readOnly={readOnly}
        onChange={(nextValue) => {
          const next = nextValue
            .split(/\n|[；;、]/)
            .map((item) => item.trim())
            .filter(Boolean)
          patch({ visual_components: next })
        }}
      />
      <HighlightedMultiLineField
        label="记忆点"
        value={value.unique_memory_point}
        baselineValue={baselineForKey("unique_memory_point") ?? ""}
        highlighted={highlightSet.has("unique_memory_point")}
        readOnly={readOnly}
        onChange={(nextValue) => patch({ unique_memory_point: nextValue })}
      />
    </CoverStyleFieldReviewChrome>
  )
}
