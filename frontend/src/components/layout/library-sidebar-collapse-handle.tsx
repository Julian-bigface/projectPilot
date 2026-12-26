import { ChevronLeft, ChevronRight } from "lucide-react"
import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react"

import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { clampSidebarWidth } from "@/lib/sidebar-width"
import { cn } from "@/lib/utils"

const SIDEBAR_TOGGLE_SHORTCUT = "Ctrl+Alt+,"

type LibrarySidebarCollapseHandleProps = {
  open: boolean
  width: number
  onOpenChange: (open: boolean) => void
  onWidthChange: (width: number) => void
  onResizingChange?: (resizing: boolean) => void
}

export function LibrarySidebarCollapseHandle({
  open,
  width,
  onOpenChange,
  onWidthChange,
  onResizingChange,
}: LibrarySidebarCollapseHandleProps) {
  const [hovered, setHovered] = useState(false)
  const [resizing, setResizing] = useState(false)
  const dragRef = useRef<{ startX: number; startWidth: number } | null>(null)

  const stopResize = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragRef.current) {
      return
    }
    dragRef.current = null
    setResizing(false)
    onResizingChange?.(false)
    document.body.style.cursor = ""
    document.body.style.userSelect = ""
    try {
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId)
      }
    } catch {
      /* ignore */
    }
  }

  return (
    <div
      className={cn(
        "pointer-events-auto absolute inset-y-0 z-20 w-5",
        open ? "right-0 translate-x-1/2 cursor-col-resize" : "left-0 -translate-x-1/2"
      )}
      role={open ? "separator" : undefined}
      tabIndex={open ? 0 : undefined}
      aria-orientation={open ? "vertical" : undefined}
      aria-label={open ? "调整侧栏宽度" : undefined}
      aria-valuemin={open ? 200 : undefined}
      aria-valuemax={open ? 480 : undefined}
      aria-valuenow={open ? width : undefined}
      onKeyDown={(event) => {
        if (!open) {
          return
        }
        if (event.key === "ArrowLeft") {
          event.preventDefault()
          onWidthChange(clampSidebarWidth(width - 16))
        } else if (event.key === "ArrowRight") {
          event.preventDefault()
          onWidthChange(clampSidebarWidth(width + 16))
        }
      }}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onPointerDown={(event) => {
        if (!open || event.button !== 0) {
          return
        }
        if ((event.target as HTMLElement).closest("button")) {
          return
        }
        event.preventDefault()
        dragRef.current = { startX: event.clientX, startWidth: width }
        try {
          event.currentTarget.setPointerCapture(event.pointerId)
        } catch {
          /* 部分环境不支持 pointer capture，仍继续跟手调整宽度 */
        }
        setResizing(true)
        onResizingChange?.(true)
        document.body.style.cursor = "col-resize"
        document.body.style.userSelect = "none"
      }}
      onPointerMove={(event) => {
        if (!dragRef.current) {
          return
        }
        const next = dragRef.current.startWidth + (event.clientX - dragRef.current.startX)
        onWidthChange(clampSidebarWidth(next))
      }}
      onPointerUp={stopResize}
      onPointerCancel={stopResize}
    >
      <Tooltip delayDuration={300}>
        <TooltipTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className={cn(
              "border-border bg-background hover:bg-muted absolute top-1/4 left-1/2 h-14 w-3 min-w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border p-0 shadow-sm",
              "transition-opacity duration-150",
              hovered || resizing ? "opacity-100" : "opacity-0",
              "focus-visible:opacity-100"
            )}
            aria-label={open ? "收起资料库侧栏" : "展开资料库侧栏"}
            aria-expanded={open}
            onClick={(e) => {
              onOpenChange(!open)
              e.currentTarget.blur()
            }}
          >
            {open ? (
              <ChevronLeft className="size-2.5" aria-hidden />
            ) : (
              <ChevronRight className="size-2.5" aria-hidden />
            )}
          </Button>
        </TooltipTrigger>
        <TooltipContent side="right" className="text-center">
          <p>{open ? "收起" : "展开"}</p>
          {open ? <p className="text-muted-foreground text-[10px]">拖动边缘可调整宽度</p> : null}
          <p className="text-muted-foreground text-[10px]">{SIDEBAR_TOGGLE_SHORTCUT}</p>
        </TooltipContent>
      </Tooltip>
    </div>
  )
}

export { SIDEBAR_TOGGLE_SHORTCUT }
