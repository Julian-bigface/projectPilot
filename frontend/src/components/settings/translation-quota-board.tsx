import type { ReactNode } from "react"

import { formatCharCount, type TranslationQuotaRead } from "@/lib/settings-translation"
import { cn } from "@/lib/utils"

type TranslationQuotaBoardProps = {
  quota: TranslationQuotaRead | undefined
  hasVolcengineKeys: boolean
  activeProvider: string | undefined
  channelAction?: ReactNode
}

export function TranslationQuotaBoard({
  quota,
  hasVolcengineKeys,
  activeProvider,
  channelAction,
}: TranslationQuotaBoardProps) {
  const usedRatio = Math.min(1, Math.max(0, quota?.used_ratio ?? 0))
  const thresholdRatio = quota?.fallback_threshold_ratio ?? 0.9
  const usedPercent = Math.round(usedRatio * 1000) / 10
  const nearLimit = usedRatio >= thresholdRatio
  const channelLabel =
    activeProvider === "volcengine"
      ? "火山引擎"
      : hasVolcengineKeys
        ? "免费 Google（已回退）"
        : "免费 Google"

  return (
    <div className="border-border space-y-3 rounded-lg border px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium">火山引擎本月额度</p>
          <p className="text-muted-foreground mt-0.5 text-xs">
            {quota?.period ?? "本月"} · 每月前 {formatCharCount(quota?.quota_chars ?? 2_000_000)}{" "}
            字符免费
          </p>
        </div>
        {channelAction ?? <p className="text-muted-foreground text-xs">{channelLabel}</p>}
      </div>

      <div className="relative h-2.5 overflow-hidden rounded-full bg-muted">
        <div
          className={cn(
            "h-full rounded-full transition-[width]",
            nearLimit ? "bg-amber-500" : "bg-primary"
          )}
          style={{ width: `${usedPercent}%` }}
        />
        <div
          className="bg-foreground/40 absolute top-0 h-full w-px"
          style={{ left: `${thresholdRatio * 100}%` }}
          title="回退阈值 90%"
        />
      </div>

      <div className="text-muted-foreground grid grid-cols-2 gap-2 text-xs">
        <p>
          已用 {formatCharCount(quota?.used_chars ?? 0)}（{usedPercent}%）
        </p>
        <p className="text-right">剩余 {formatCharCount(quota?.remaining_chars ?? 0)}</p>
      </div>

      <p className="text-muted-foreground text-xs leading-relaxed">
        用量达到 {Math.round(thresholdRatio * 100)}%（
        {formatCharCount(quota?.fallback_threshold_chars ?? 1_800_000)} 字符）后，后续翻译会改走免费
        Google 通道，避免超出每月 200 万免费额度。缓存命中不计入用量。
      </p>
    </div>
  )
}
