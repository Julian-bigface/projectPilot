import { useEffect, useRef, useState } from "react"

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import {
  DESKTOP_CLOSE_PROMPT_EVENT,
  requestDesktopCloseCancel,
  requestDesktopCloseQuit,
  requestDesktopCloseToTray,
} from "@/lib/desktop-shell"

type ClosePromptWindow = Window & {
  __PROJECT_PILOT_CLOSE_PROMPT__?: boolean
}

export function ClosePromptDialog() {
  const [open, setOpen] = useState(false)
  const actedRef = useRef(false)

  useEffect(() => {
    const win = window as ClosePromptWindow
    const show = () => {
      win.__PROJECT_PILOT_CLOSE_PROMPT__ = false
      actedRef.current = false
      setOpen(true)
    }
    window.addEventListener(DESKTOP_CLOSE_PROMPT_EVENT, show)
    if (win.__PROJECT_PILOT_CLOSE_PROMPT__) {
      show()
    }
    return () => window.removeEventListener(DESKTOP_CLOSE_PROMPT_EVENT, show)
  }, [])

  const choose = (action: () => void) => {
    actedRef.current = true
    setOpen(false)
    action()
  }

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (!next && !actedRef.current) {
          requestDesktopCloseCancel()
        }
        if (!next) {
          actedRef.current = false
        }
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>关闭 Project Pilot</AlertDialogTitle>
          <AlertDialogDescription>
            关闭窗口后要如何处理？缩小到托盘后，程序会继续在后台运行。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>取消</AlertDialogCancel>
          <Button type="button" variant="outline" onClick={() => choose(requestDesktopCloseQuit)}>
            退出
          </Button>
          <Button type="button" onClick={() => choose(requestDesktopCloseToTray)}>
            缩小到托盘
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
