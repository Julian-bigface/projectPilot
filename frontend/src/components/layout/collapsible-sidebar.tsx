import { useState, type ReactNode } from "react"

import { LibrarySidebarCollapseHandle } from "@/components/layout/library-sidebar-collapse-handle"
import { cn } from "@/lib/utils"

type CollapsibleSidebarProps = {
  open: boolean
  width: number
  onOpenChange: (open: boolean) => void
  onWidthChange: (width: number) => void
  children: ReactNode
}

export function CollapsibleSidebar({
  open,
  width,
  onOpenChange,
  onWidthChange,
  children,
}: CollapsibleSidebarProps) {
  const [resizing, setResizing] = useState(false)

  return (
    <div className="relative flex h-full min-h-0 shrink-0 overflow-visible">
      <aside
        className={cn(
          "border-border bg-muted/15 flex flex-col overflow-hidden border-r",
          !resizing && "transition-[width] duration-200 ease-out",
          !open && "border-r-0"
        )}
        style={{ width: open ? width : 0 }}
      >
        <div
          className={cn("flex h-full min-w-0 flex-col", !open && "invisible")}
          style={{ width }}
        >
          {children}
        </div>
      </aside>
      <LibrarySidebarCollapseHandle
        open={open}
        width={width}
        onOpenChange={onOpenChange}
        onWidthChange={onWidthChange}
        onResizingChange={setResizing}
      />
    </div>
  )
}
