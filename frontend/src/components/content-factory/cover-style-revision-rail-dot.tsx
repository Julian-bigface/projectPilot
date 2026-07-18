import { Loader2 } from "lucide-react"
import { useCallback, useMemo, useState } from "react"

import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuTrigger,
} from "@/components/ui/context-menu"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import {
  aiAgentRevisionsUnderUserSave,
  loadRevisionSaveDiffTooltip,
  loadUserSaveAiStepsTooltip,
  previewSequenceInOrder,
  revisionRailTooltipTitle,
  userSaveSequenceInOrder,
  type RevisionSaveDiffTooltip,
  type UserSaveAiStepTooltip,
} from "@/lib/cover-style-revision-diff"
import type { ContentFactoryCoverStyleDraftField } from "@/lib/cover-style-field-diff"
import { cn } from "@/lib/utils"
import type {
  ContentFactoryCoverStyle,
  CoverStyleRevisionSummary,
} from "@/types/content-factory"

function revisionDotClass(source: string, isActive: boolean): string {
  if (source === "user_save") {
    return cn(
      "block rounded-full transition-all",
      isActive
        ? "bg-primary h-1 w-3.5"
        : "bg-muted-foreground/35 h-1 w-2.5 hover:bg-muted-foreground/50"
    )
  }
  if (source === "preview") {
    return cn(
      "block rounded-full transition-all",
      isActive
        ? "bg-primary h-1.5 w-5"
        : "bg-muted-foreground/40 h-1.5 w-4 hover:bg-muted-foreground/55"
    )
  }
  return cn(
    "block rounded-full transition-all",
    isActive ? "bg-primary h-1 w-3.5" : "bg-muted-foreground/20 h-1 w-2.5 hover:bg-muted-foreground/40"
  )
}

function stepsForField(
  steps: UserSaveAiStepTooltip[] | null,
  field: ContentFactoryCoverStyleDraftField | null
): UserSaveAiStepTooltip[] {
  if (!steps || !field) {
    return []
  }
  return steps.filter((step) => step.field === field)
}

function RevisionDiffTooltipBody({
  loading,
  diff,
  canExpandFields,
  expandedField,
  aiLoading,
  aiSteps,
  onToggleField,
}: {
  loading: boolean
  diff: RevisionSaveDiffTooltip | null
  canExpandFields: boolean
  expandedField: ContentFactoryCoverStyleDraftField | null
  aiLoading: boolean
  aiSteps: UserSaveAiStepTooltip[] | null
  onToggleField: (field: ContentFactoryCoverStyleDraftField) => void
}) {
  if (loading || !diff) {
    return (
      <div className="flex items-center gap-1.5 text-[11px]">
        <Loader2 className="size-3 animate-spin" aria-hidden />
        加载变更…
      </div>
    )
  }

  return (
    <div className="max-w-[240px] space-y-1.5">
      <p className="text-foreground font-medium">{diff.title}</p>
      <p className="text-muted-foreground text-[10px]">
        {diff.isFirstSave ? "相对保存前基准" : "相对上次保存"}
      </p>
      <ul className="space-y-1">
        {diff.entries.map((entry) => {
          const expandable = canExpandFields && entry.field !== null
          const isExpanded = expandable && expandedField === entry.field
          const fieldSteps = isExpanded ? stepsForField(aiSteps, entry.field) : []

          return (
            <li key={entry.label} className="space-y-0.5">
              {expandable ? (
                <button
                  type="button"
                  className={cn(
                    "text-left text-[11px] leading-snug underline-offset-2",
                    isExpanded
                      ? "text-foreground font-medium"
                      : "text-muted-foreground hover:text-foreground hover:underline"
                  )}
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    onToggleField(entry.field!)
                  }}
                >
                  · {entry.label}
                </button>
              ) : (
                <p className="text-muted-foreground text-[11px] leading-snug">· {entry.label}</p>
              )}

              {isExpanded ? (
                <div className="border-border/50 ml-2 space-y-1 border-l border-dashed pl-2">
                  {aiLoading && aiSteps === null ? (
                    <div className="flex items-center gap-1.5 text-[10px]">
                      <Loader2 className="size-3 animate-spin" aria-hidden />
                      加载详情…
                    </div>
                  ) : fieldSteps.length === 0 ? (
                    <p className="text-muted-foreground text-[10px] leading-snug">
                      无该字段的逐步 AI 记录
                    </p>
                  ) : (
                    fieldSteps.map((step, index) => (
                      <div key={`${step.title}-${index}`} className="space-y-0.5">
                        {step.reason ? (
                          <p className="text-muted-foreground text-[10px] leading-snug">
                            {step.reason}
                          </p>
                        ) : null}
                        {step.lines.length > 0 &&
                        !(step.lines.length === 1 && step.lines[0] === entry.label) ? (
                          <ul className="text-muted-foreground list-inside list-disc text-[10px] leading-snug">
                            {step.lines.map((line) => (
                              <li key={line}>{line}</li>
                            ))}
                          </ul>
                        ) : null}
                      </div>
                    ))
                  )}
                </div>
              ) : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function PreviewRevisionTooltipBody({ title }: { title: string }) {
  return (
    <div className="max-w-[220px]">
      <p className="text-foreground text-[11px] font-medium">{title}</p>
      <p className="text-muted-foreground mt-1 text-[10px] leading-snug">
        出图世代；其下小点为基于本次生成的「保存修改」
      </p>
    </div>
  )
}

export function CoverStyleRevisionRailDot({
  item,
  ordered,
  libraryId,
  styleId,
  preSaveBaselineDraft,
  isActive,
  onSelect,
  onDeleteRevision,
}: {
  item: CoverStyleRevisionSummary
  ordered: CoverStyleRevisionSummary[]
  libraryId: number
  styleId: string
  preSaveBaselineDraft: Partial<ContentFactoryCoverStyle> | null
  isActive: boolean
  onSelect: (revisionId: number) => void
  onDeleteRevision: (revisionId: number) => void
}) {
  const isPreview = item.source === "preview"
  const isUserSave = item.source === "user_save"
  const ariaLabel = revisionRailTooltipTitle(item, ordered)
  const nestedAiCount = useMemo(
    () => (isUserSave ? aiAgentRevisionsUnderUserSave(ordered, item).length : 0),
    [isUserSave, item, ordered]
  )

  const [tooltipOpen, setTooltipOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [diff, setDiff] = useState<RevisionSaveDiffTooltip | null>(null)
  const [expandedField, setExpandedField] = useState<ContentFactoryCoverStyleDraftField | null>(
    null
  )
  const [aiLoading, setAiLoading] = useState(false)
  const [aiSteps, setAiSteps] = useState<UserSaveAiStepTooltip[] | null>(null)

  const loadSaveDiff = useCallback(async () => {
    setLoading(true)
    try {
      const result = await loadRevisionSaveDiffTooltip(
        libraryId,
        styleId,
        ordered,
        item,
        preSaveBaselineDraft
      )
      setDiff(result)
    } catch {
      setDiff({
        title: revisionRailTooltipTitle(item, ordered),
        entries: [{ field: null, label: "无法加载变更详情" }],
        lines: ["无法加载变更详情"],
        isFirstSave: false,
      })
    } finally {
      setLoading(false)
    }
  }, [item, libraryId, ordered, preSaveBaselineDraft, styleId])

  const loadAiSteps = useCallback(async () => {
    setAiLoading(true)
    try {
      const steps = await loadUserSaveAiStepsTooltip(libraryId, styleId, ordered, item)
      setAiSteps(steps)
    } catch {
      setAiSteps([])
    } finally {
      setAiLoading(false)
    }
  }, [item, libraryId, ordered, styleId])

  const handleOpenChange = useCallback(
    (open: boolean) => {
      setTooltipOpen(open)
      if (!open) {
        setExpandedField(null)
        return
      }
      if (isPreview) {
        return
      }
      if (diff === null && !loading) {
        void loadSaveDiff()
      }
    },
    [diff, isPreview, loadSaveDiff, loading]
  )

  const handleToggleField = useCallback(
    (field: ContentFactoryCoverStyleDraftField) => {
      setExpandedField((prev) => (prev === field ? null : field))
      if (aiSteps === null && !aiLoading) {
        void loadAiSteps()
      }
    },
    [aiLoading, aiSteps, loadAiSteps]
  )

  const dotButton = (
    <button
      type="button"
      role="tab"
      aria-selected={isActive}
      aria-label={ariaLabel}
      className="rounded-full p-1.5 transition-transform hover:scale-105"
      onClick={() => onSelect(item.id)}
    >
      <span className={revisionDotClass(item.source, isActive)} />
    </button>
  )

  return (
    <ContextMenu>
      <Tooltip open={tooltipOpen} onOpenChange={handleOpenChange}>
        <TooltipTrigger asChild>
          <ContextMenuTrigger asChild>{dotButton}</ContextMenuTrigger>
        </TooltipTrigger>
        <TooltipContent
          side="right"
          className={cn("px-2.5 py-2", isUserSave && nestedAiCount > 0 && "pointer-events-auto")}
          onPointerDownOutside={(e) => {
            if (isUserSave && expandedField) {
              e.preventDefault()
            }
          }}
        >
          {isPreview ? (
            <PreviewRevisionTooltipBody title={ariaLabel} />
          ) : (
            <RevisionDiffTooltipBody
              loading={loading}
              diff={diff}
              canExpandFields={nestedAiCount > 0}
              expandedField={expandedField}
              aiLoading={aiLoading}
              aiSteps={aiSteps}
              onToggleField={handleToggleField}
            />
          )}
        </TooltipContent>
      </Tooltip>
      <ContextMenuContent className="w-40">
        <ContextMenuItem
          className="text-destructive focus:text-destructive"
          onClick={() => onDeleteRevision(item.id)}
        >
          删除
          {isPreview
            ? `生成 #${previewSequenceInOrder(ordered, item)}`
            : `已保存 #${userSaveSequenceInOrder(ordered, item)}`}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  )
}
