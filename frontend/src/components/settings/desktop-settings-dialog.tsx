import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { requestDesktopAutostart } from "@/lib/desktop-shell"
import { fetchDesktopSettings, putDesktopSettings } from "@/lib/settings-desktop"

type DesktopSettingsDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function DesktopSettingsDialog({ open, onOpenChange }: DesktopSettingsDialogProps) {
  const queryClient = useQueryClient()
  const settingsQuery = useQuery({
    queryKey: ["settings", "desktop"],
    queryFn: fetchDesktopSettings,
    enabled: open,
  })

  const [autostart, setAutostart] = useState(false)
  const [dailyEnabled, setDailyEnabled] = useState(true)
  const [dailyTime, setDailyTime] = useState("09:00")
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!settingsQuery.data) return
    setAutostart(settingsQuery.data.autostart_enabled)
    setDailyEnabled(settingsQuery.data.daily_trending_enabled)
    setDailyTime(settingsQuery.data.daily_trending_time)
  }, [settingsQuery.data])

  const saveMutation = useMutation({
    mutationFn: async () => {
      requestDesktopAutostart(autostart)
      return putDesktopSettings({
        daily_trending_enabled: dailyEnabled,
        daily_trending_time: dailyTime.slice(0, 5),
      })
    },
    onSuccess: async () => {
      setError(null)
      await queryClient.invalidateQueries({ queryKey: ["settings", "desktop"] })
      window.setTimeout(() => {
        void queryClient.invalidateQueries({ queryKey: ["settings", "desktop"] })
      }, 800)
      onOpenChange(false)
    },
    onError: (err: unknown) => {
      setError(err instanceof Error ? err.message : "保存失败")
    },
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="gap-4 sm:max-w-md">
        <DialogHeader>
          <DialogTitle>桌面偏好</DialogTitle>
          <DialogDescription>
            最小化会收到任务栏。关闭窗口时可选择缩小到托盘或退出。开机自启默认关闭，开启后登录 Windows 时静默进入托盘。界面可用 Ctrl + 滚轮缩放。
          </DialogDescription>
        </DialogHeader>

        {settingsQuery.isLoading ? (
          <div className="text-muted-foreground flex items-center gap-2 text-sm">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            正在加载…
          </div>
        ) : (
          <div className="space-y-4">
            <label className="flex items-start gap-3 text-sm">
              <Checkbox
                checked={autostart}
                onCheckedChange={(value) => setAutostart(value === true)}
                aria-label="开机自启"
              />
              <span>
                <span className="font-medium">开机自启</span>
                <span className="text-muted-foreground mt-0.5 block text-xs">
                  登录后不弹出主窗口，只保留托盘图标。
                </span>
              </span>
            </label>

            <label className="flex items-start gap-3 text-sm">
              <Checkbox
                checked={dailyEnabled}
                onCheckedChange={(value) => setDailyEnabled(value === true)}
                aria-label="每日趋势弹窗"
              />
              <span>
                <span className="font-medium">每日趋势弹窗</span>
                <span className="text-muted-foreground mt-0.5 block text-xs">
                  每天在设定时间于托盘图标上方弹出今日趋势榜。
                </span>
              </span>
            </label>

            <div className="space-y-1.5">
              <Label htmlFor="desktop-daily-time">弹出时间</Label>
              <Input
                id="desktop-daily-time"
                type="time"
                value={dailyTime}
                onChange={(event) => setDailyTime(event.target.value)}
                disabled={!dailyEnabled}
              />
            </div>

            {error ? <p className="text-destructive text-sm">{error}</p> : null}

            <div className="flex justify-end">
              <Button
                type="button"
                onClick={() => saveMutation.mutate()}
                disabled={saveMutation.isPending || !dailyTime}
              >
                {saveMutation.isPending ? (
                  <Loader2 className="mr-1.5 size-4 animate-spin" aria-hidden />
                ) : null}
                保存
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
