import { useQuery } from "@tanstack/react-query"
import { Loader2, Star, X } from "lucide-react"

import {
  discoveryRankDeltaClassName,
  formatDiscoveryRankDelta,
} from "@/lib/discovery-delta"
import { fetchDiscoveryPage } from "@/lib/discovery-api"
import {
  requestDesktopHideDailyPopup,
  requestDesktopOpenDailyTrending,
  requestDesktopOpenDiscovery,
} from "@/lib/desktop-shell"
import { cn } from "@/lib/utils"

function splitFullName(fullName: string): { owner: string; repo: string } | null {
  const [owner, repo] = fullName.split("/")
  if (!owner || !repo) return null
  return { owner, repo }
}

export function DailyTrendingPopup() {
  const query = useQuery({
    queryKey: ["discovery", "trending", "daily", "popup"],
    queryFn: () =>
      fetchDiscoveryPage({
        channelId: "trending",
        range: "daily",
        page: 1,
        perPage: 10,
      }),
  })

  return (
    <div className="bg-background text-foreground flex h-svh flex-col overflow-hidden border shadow-lg">
      <header className="border-border flex items-center justify-between gap-2 border-b px-3 py-2">
        <div>
          <p className="text-sm font-semibold">今日趋势</p>
          <p className="text-muted-foreground text-xs">GitHub Daily Trending</p>
        </div>
        <button
          type="button"
          className="text-muted-foreground hover:text-foreground rounded-sm p-1"
          aria-label="关闭今日趋势"
          onClick={() => requestDesktopHideDailyPopup()}
        >
          <X className="size-4" />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {query.isLoading ? (
          <div className="text-muted-foreground flex h-full items-center justify-center gap-2 text-sm">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            正在加载…
          </div>
        ) : query.isError ? (
          <p className="text-destructive px-3 py-6 text-sm">
            {query.error instanceof Error ? query.error.message : "加载失败"}
          </p>
        ) : (
          <ol className="divide-border divide-y">
            {(query.data?.items ?? []).map((item) => {
              const rankDelta = item.delta?.rank
              return (
                <li key={item.full_name}>
                  <button
                    type="button"
                    className="hover:bg-accent flex w-full items-start gap-2 px-3 py-2 text-left"
                    onClick={() => {
                      const parts = splitFullName(item.full_name)
                      if (!parts) return
                      requestDesktopOpenDiscovery(parts.owner, parts.repo)
                    }}
                  >
                    <span className="text-muted-foreground w-5 shrink-0 pt-0.5 text-xs tabular-nums">
                      {item.rank}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{item.full_name}</span>
                      <span className="text-muted-foreground mt-0.5 flex items-center gap-2 text-xs">
                        <span className="inline-flex items-center gap-1">
                          <Star className="size-3" aria-hidden />
                          {item.stars.toLocaleString("zh-CN")}
                        </span>
                        {item.delta?.is_new ? (
                          <span className="text-amber-600 dark:text-amber-400">新上榜</span>
                        ) : rankDelta != null && rankDelta !== 0 ? (
                          <span className={cn(discoveryRankDeltaClassName(rankDelta))}>
                            {formatDiscoveryRankDelta(rankDelta)}
                          </span>
                        ) : null}
                      </span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ol>
        )}
      </div>

      <footer className="border-border border-t px-3 py-2">
        <button
          type="button"
          className="text-primary w-full text-sm font-medium"
          onClick={() => requestDesktopOpenDailyTrending()}
        >
          查看全部
        </button>
      </footer>
    </div>
  )
}
