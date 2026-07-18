import { createPortal } from "react-dom"

export type ReviewHoverTooltipState = {
  x: number
  y: number
  label: string
  content: string
}

export function CoverStyleReviewHoverTooltip({ tip }: { tip: ReviewHoverTooltipState }) {
  return createPortal(
    <div
      role="tooltip"
      className="bg-popover text-popover-foreground pointer-events-none fixed z-[200] max-w-md rounded-md border px-2.5 py-1.5 text-xs shadow-md"
      style={{ left: tip.x + 10, top: tip.y + 14 }}
    >
      <p className="text-muted-foreground mb-1 text-[10px] font-medium">{tip.label}</p>
      <p className="font-mono leading-relaxed whitespace-pre-wrap">{tip.content}</p>
    </div>,
    document.body
  )
}
