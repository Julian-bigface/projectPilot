import { cn } from "@/lib/utils"

export function CoverStyleFieldReviewChrome({
  children,
  highlighted,
  pendingReview,
  onKeep,
  onRevert,
  disabled,
  className,
}: {
  children: React.ReactNode
  highlighted?: boolean
  pendingReview?: boolean
  onKeep?: () => void
  onRevert?: () => void
  disabled?: boolean
  className?: string
}) {
  const showChrome = highlighted || pendingReview
  if (!showChrome) {
    return <div className={className}>{children}</div>
  }

  const showActions = pendingReview && !disabled && (onKeep || onRevert)

  return (
    <div
      className={cn(
        "rounded-md transition-colors",
        highlighted && "ring-1 ring-amber-500/50 bg-amber-500/5",
        pendingReview && highlighted && "ring-amber-500/70",
        className
      )}
    >
      {showActions ? (
        <div className="flex items-center justify-end gap-2 px-1 pt-1">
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
      {children}
    </div>
  )
}
