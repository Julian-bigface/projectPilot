import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react"

import { DesktopSettingsDialog } from "@/components/settings/desktop-settings-dialog"
import { isDesktopShell } from "@/lib/open-external-url"

type DesktopSettingsDialogContextValue = {
  openDialog: () => void
}

const DesktopSettingsDialogContext =
  createContext<DesktopSettingsDialogContextValue | null>(null)

export function DesktopSettingsDialogProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const openDialog = useCallback(() => setOpen(true), [])
  const value = useMemo(() => ({ openDialog }), [openDialog])
  const desktop = isDesktopShell()

  return (
    <DesktopSettingsDialogContext.Provider value={value}>
      {children}
      {desktop ? <DesktopSettingsDialog open={open} onOpenChange={setOpen} /> : null}
    </DesktopSettingsDialogContext.Provider>
  )
}

export function useDesktopSettingsDialog(): DesktopSettingsDialogContextValue {
  const ctx = useContext(DesktopSettingsDialogContext)
  if (!ctx) {
    throw new Error(
      "useDesktopSettingsDialog must be used within DesktopSettingsDialogProvider"
    )
  }
  return ctx
}
