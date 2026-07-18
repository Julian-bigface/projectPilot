import { useCallback, useMemo } from "react"

import { CoverStyleRevisionRailDot } from "@/components/content-factory/cover-style-revision-rail-dot"
import { TooltipProvider } from "@/components/ui/tooltip"
import { railVisibleRevisions } from "@/lib/cover-style-revision-diff"
import { cn } from "@/lib/utils"
import type { ContentFactoryCoverStyle, CoverStyleRevisionSummary } from "@/types/content-factory"

/** 纵向版本指示条：大点=生成，小点=保存；无常驻「当前编辑」；末节点=可写最新。 */
export function CoverStyleRevisionRail({
  items,
  activeRevisionId,
  libraryId,
  styleId,
  preSaveBaselineDraft,
  onSelect,
  onSelectLatest,
  onDeleteRevision,
  className,
}: {
  items: CoverStyleRevisionSummary[]
  /**
   * null = 可写最新（等同选中时间线最后一个可见节点）。
   * 其它 id = 历史回看（只读），除非 id 恰好是末节点。
   */
  activeRevisionId: number | null
  libraryId: number
  styleId: string
  preSaveBaselineDraft: Partial<ContentFactoryCoverStyle> | null
  onSelect: (revisionId: number) => void
  /** 回到可写最新（末节点） */
  onSelectLatest: () => void
  onDeleteRevision: (revisionId: number) => void
  className?: string
}) {
  const ordered = useMemo(
    () => [...items].sort((a, b) => a.revision_index - b.revision_index),
    [items]
  )
  const visible = useMemo(() => railVisibleRevisions(ordered), [ordered])
  const lastVisible = visible[visible.length - 1] ?? null
  const lastVisibleId = lastVisible?.id ?? null
  const isOnWritableLatest =
    lastVisibleId === null
      ? activeRevisionId === null
      : activeRevisionId === null || activeRevisionId === lastVisibleId

  const handleKeyDown = useCallback(
    (event: React.KeyboardEvent) => {
      if (visible.length === 0) {
        return
      }
      const currentId = isOnWritableLatest ? lastVisibleId : activeRevisionId
      const currentIdx =
        currentId === null ? -1 : visible.findIndex((item) => item.id === currentId)
      if (currentIdx < 0) {
        return
      }
      if (event.key === "ArrowUp") {
        event.preventDefault()
        if (currentIdx > 0) {
          onSelect(visible[currentIdx - 1]!.id)
        }
      } else if (event.key === "ArrowDown") {
        event.preventDefault()
        if (currentIdx < visible.length - 1) {
          const next = visible[currentIdx + 1]!
          if (next.id === lastVisibleId) {
            onSelectLatest()
          } else {
            onSelect(next.id)
          }
        }
      }
    },
    [
      activeRevisionId,
      isOnWritableLatest,
      lastVisibleId,
      onSelect,
      onSelectLatest,
      visible,
    ]
  )

  if (visible.length === 0) {
    return null
  }

  return (
    <TooltipProvider delayDuration={200}>
      <div
        className={cn(
          "flex max-h-full shrink-0 flex-col items-center justify-center gap-2 self-center overflow-y-auto py-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
          className
        )}
        role="tablist"
        aria-label="版本历史"
        tabIndex={0}
        onKeyDown={handleKeyDown}
      >
        {visible.map((item) => {
          const isLast = item.id === lastVisibleId
          const isActive = isOnWritableLatest ? isLast : activeRevisionId === item.id
          return (
            <CoverStyleRevisionRailDot
              key={item.id}
              item={item}
              ordered={ordered}
              libraryId={libraryId}
              styleId={styleId}
              preSaveBaselineDraft={preSaveBaselineDraft}
              isActive={isActive}
              onSelect={(id) => {
                if (id === lastVisibleId) {
                  onSelectLatest()
                } else {
                  onSelect(id)
                }
              }}
              onDeleteRevision={onDeleteRevision}
            />
          )
        })}
      </div>
    </TooltipProvider>
  )
}
