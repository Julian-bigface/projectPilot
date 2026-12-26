import { useQuery } from "@tanstack/react-query"
import { ChevronDown, Loader2, Pin, X } from "lucide-react"
import { useEffect, useMemo, useRef, useState } from "react"

import { ProjectRepoAvatar } from "@/components/project/project-repo-avatar"
import { Skeleton } from "@/components/ui/skeleton"
import {
  discoveryRankDeltaClassName,
  formatDiscoveryRankDelta,
} from "@/lib/discovery-delta"
import { pickDiscoveryRepoDescription } from "@/lib/discovery-display"
import { enrichDiscoveryRepos, fetchDiscoveryPage } from "@/lib/discovery-api"
import {
  requestDesktopDragDailyPopup,
  requestDesktopHideDailyPopup,
  requestDesktopOpenDailyTrending,
  requestDesktopOpenDiscovery,
  requestDesktopPinDailyPopup,
} from "@/lib/desktop-shell"
import { parseGithubOwner } from "@/lib/project-display"
import {
  collectMissingDescriptionSources,
  translateDescriptionsBatch,
} from "@/lib/translate-plain-text-batch"
import { cn } from "@/lib/utils"
import {
  TRENDING_RANGES,
  type DiscoveryEnrichEntry,
  type DiscoveryRepo,
  type TrendingRange,
} from "@/types/discovery"

const DAILY_TRENDING_PAGE_SIZE = 50
const ENRICH_BATCH_SIZE = 5

function splitFullName(fullName: string): { owner: string; repo: string } | null {
  const [owner, repo] = fullName.split("/")
  if (!owner || !repo) return null
  return { owner, repo }
}

function toEnrichEntry(repo: DiscoveryRepo): DiscoveryEnrichEntry {
  return {
    full_name: repo.full_name,
    rank: repo.rank,
    name: repo.name,
    html_url: repo.html_url,
    description: repo.description,
    stars: repo.stars,
    forks: repo.forks,
  }
}

function mergeEnrichedRepo(base: DiscoveryRepo, enriched: DiscoveryRepo): DiscoveryRepo {
  return {
    ...base,
    language: enriched.language ?? base.language,
    topics: enriched.topics?.length ? enriched.topics : base.topics,
    stars: base.stars > 0 ? base.stars : enriched.stars,
    forks: base.forks > 0 ? base.forks : enriched.forks,
    owner_login: enriched.owner_login ?? base.owner_login,
    owner_avatar_url: enriched.owner_avatar_url ?? base.owner_avatar_url,
    pushed_at: enriched.pushed_at ?? base.pushed_at,
    description: pickDiscoveryRepoDescription(base.description, enriched.description),
    description_translated: enriched.description_translated ?? base.description_translated,
  }
}

function parsePopupTrendingRange(value: string): TrendingRange {
  if (value === "weekly" || value === "monthly") {
    return value
  }
  return "daily"
}

function popupRangeTitle(range: TrendingRange): string {
  if (range === "weekly") return "本周趋势"
  if (range === "monthly") return "本月趋势"
  return "今日趋势"
}

async function fetchCompleteTrending(range: TrendingRange): Promise<DiscoveryRepo[]> {
  const items: DiscoveryRepo[] = []
  let page = 1
  let hasMore = true
  while (hasMore && page <= 4) {
    const data = await fetchDiscoveryPage({
      channelId: "trending",
      range,
      page,
      perPage: DAILY_TRENDING_PAGE_SIZE,
    })
    items.push(...data.items)
    hasMore = data.has_more
    page += 1
  }
  return items
}

async function enrichDailyTrending(
  items: DiscoveryRepo[],
  onBatch: (merged: DiscoveryRepo[]) => void,
  isCancelled: () => boolean
): Promise<void> {
  const merged = items.map((item) => ({ ...item }))
  for (let i = 0; i < items.length; i += ENRICH_BATCH_SIZE) {
    if (isCancelled()) {
      return
    }
    const batch = items.slice(i, i + ENRICH_BATCH_SIZE)
    try {
      const result = await enrichDiscoveryRepos(batch.map(toEnrichEntry))
      if (isCancelled()) {
        return
      }
      const byName = new Map(result.items.map((repo) => [repo.full_name, repo]))
      for (let index = 0; index < batch.length; index += 1) {
        const base = batch[index]
        const enriched = byName.get(base.full_name)
        if (enriched) {
          merged[i + index] = mergeEnrichedRepo(base, enriched)
        }
      }
      onBatch(merged.map((item) => ({ ...item })))
    } catch {
      // 单批失败时保留 RSS 基础信息，后续批次继续补全。
    }
  }
}

function isPopupInteractiveTarget(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && Boolean(target.closest("button, [data-popup-interactive]"))
}

export function DailyTrendingPopup() {
  const [range, setRange] = useState<TrendingRange>("daily")
  const [rangeOpen, setRangeOpen] = useState(false)
  const rangeMenuRef = useRef<HTMLDivElement>(null)
  const [pinned, setPinned] = useState(false)
  const query = useQuery({
    queryKey: ["discovery", "trending", range, "popup", "all"],
    queryFn: () => fetchCompleteTrending(range),
  })
  const [items, setItems] = useState<DiscoveryRepo[]>([])
  const [enriching, setEnriching] = useState(false)
  const [translatedBySource, setTranslatedBySource] = useState<Map<string, string>>(new Map())
  const [translatingSources, setTranslatingSources] = useState<Set<string>>(new Set())
  const [failedSources, setFailedSources] = useState<Set<string>>(new Set())

  useEffect(() => {
    const baseItems = query.data ?? []
    setItems(baseItems)
    setTranslatedBySource(new Map())
    setTranslatingSources(new Set())
    setFailedSources(new Set())
    if (baseItems.length === 0) {
      setEnriching(false)
      return
    }

    let cancelled = false
    setEnriching(true)
    void enrichDailyTrending(
      baseItems,
      (merged) => {
        if (!cancelled) {
          setItems(merged)
        }
      },
      () => cancelled
    ).finally(() => {
      if (!cancelled) {
        setEnriching(false)
      }
    })
    return () => {
      cancelled = true
    }
  }, [query.data])

  const missingSources = useMemo(() => {
    return collectMissingDescriptionSources(
      items.map((repo) => pickDiscoveryRepoDescription(repo.description)),
      (source) =>
        translatedBySource.has(source) ||
        items.some(
          (repo) =>
            pickDiscoveryRepoDescription(repo.description) === source &&
            Boolean(repo.description_translated?.trim())
        ),
      new Set([...translatingSources, ...failedSources])
    )
  }, [failedSources, items, translatedBySource, translatingSources])

  useEffect(() => {
    if (missingSources.length === 0) {
      return
    }
    const sources = missingSources
    setTranslatingSources((prev) => new Set([...prev, ...sources]))
    void translateDescriptionsBatch(sources, {
      onSourceComplete: (source, translated) => {
        setTranslatedBySource((prev) => new Map(prev).set(source, translated))
        setTranslatingSources((prev) => {
          const next = new Set(prev)
          next.delete(source)
          return next
        })
      },
      onSourceFailed: (source) => {
        setFailedSources((prev) => new Set(prev).add(source))
        setTranslatingSources((prev) => {
          const next = new Set(prev)
          next.delete(source)
          return next
        })
      },
    })
  }, [missingSources])

  useEffect(() => {
    if (!rangeOpen) return
    const onPointerDown = (event: PointerEvent) => {
      if (rangeMenuRef.current?.contains(event.target as Node)) return
      setRangeOpen(false)
    }
    window.addEventListener("pointerdown", onPointerDown)
    return () => window.removeEventListener("pointerdown", onPointerDown)
  }, [rangeOpen])

  return (
    <div className="bg-background text-foreground flex h-svh flex-col overflow-hidden border shadow-lg">
      <header
        className="border-border relative z-20 flex cursor-move items-center justify-between gap-2 overflow-visible border-b px-3 py-2"
        onPointerDown={(event) => {
          if (event.button !== 0) return
          if (isPopupInteractiveTarget(event.target)) return
          requestDesktopDragDailyPopup()
        }}
      >
        <div className="flex min-w-0 items-center gap-2">
          <p className="text-sm font-semibold">{popupRangeTitle(range)}</p>
          <div ref={rangeMenuRef} className="relative" data-popup-interactive="">
            <button
              type="button"
              className="text-muted-foreground hover:text-foreground inline-flex items-center gap-0.5 text-xs outline-none focus:outline-none focus-visible:outline-none"
              aria-label="选择趋势时间范围"
              aria-expanded={rangeOpen}
              aria-haspopup="listbox"
              onPointerDown={(event) => event.stopPropagation()}
              onClick={() => setRangeOpen((open) => !open)}
            >
              {TRENDING_RANGES.find((item) => item.id === range)?.label ?? "今日"}
              <ChevronDown className="size-3" aria-hidden />
            </button>
            {rangeOpen ? (
              <div
                role="listbox"
                aria-label="趋势时间范围"
                className="bg-popover text-popover-foreground absolute top-full left-0 z-30 mt-1 min-w-[7rem] rounded-md border p-1 shadow-md"
              >
                {TRENDING_RANGES.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="option"
                    aria-selected={item.id === range}
                    className={cn(
                      "hover:bg-accent flex w-full items-center rounded-sm px-2 py-1.5 text-left text-sm",
                      item.id === range && "bg-accent"
                    )}
                    onPointerDown={(event) => event.stopPropagation()}
                    onClick={() => {
                      setRange(parsePopupTrendingRange(item.id))
                      setRangeOpen(false)
                    }}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        </div>
        <div className="flex items-center" data-popup-interactive="">
          <button
            type="button"
            className={cn(
              "rounded-sm p-1",
              pinned
                ? "text-foreground"
                : "text-muted-foreground hover:text-foreground"
            )}
            aria-label={pinned ? "取消钉住趋势弹窗" : "钉住趋势弹窗"}
            aria-pressed={pinned}
            onPointerDown={(event) => event.stopPropagation()}
            onClick={() => {
              const next = !pinned
              setPinned(next)
              requestDesktopPinDailyPopup(next)
            }}
          >
            <Pin className={cn("size-4", pinned && "fill-current")} />
          </button>
          <button
            type="button"
            className="text-muted-foreground hover:text-foreground rounded-sm p-1"
            aria-label="关闭趋势弹窗"
            onPointerDown={(event) => event.stopPropagation()}
            onClick={() => {
              setPinned(false)
              requestDesktopHideDailyPopup()
            }}
          >
            <X className="size-4" />
          </button>
        </div>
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
            {items.map((item) => {
              const rankDelta = item.delta?.rank
              const owner = parseGithubOwner(item.full_name) ?? item.owner_login
              const sourceDescription = pickDiscoveryRepoDescription(item.description)
              const translatedDescription =
                (sourceDescription && translatedBySource.get(sourceDescription)) ||
                item.description_translated?.trim() ||
                null
              const translationFailed = Boolean(
                sourceDescription && failedSources.has(sourceDescription)
              )
              const displayDescription =
                translatedDescription || (translationFailed ? sourceDescription : null)
              const descriptionPending =
                Boolean(sourceDescription) &&
                !translatedDescription &&
                !translationFailed
              return (
                <li key={`${item.full_name}-${item.rank}`}>
                  <button
                    type="button"
                    className="hover:bg-accent flex w-full items-start gap-2 px-3 py-1.5 text-left"
                    onClick={() => {
                      const parts = splitFullName(item.full_name)
                      if (!parts) return
                      requestDesktopOpenDiscovery(parts.owner, parts.repo)
                    }}
                  >
                    <span className="text-muted-foreground w-5 shrink-0 pt-0.5 text-xs tabular-nums">
                      {item.rank}
                    </span>
                    <ProjectRepoAvatar
                      owner={owner}
                      displayName={item.name}
                      fullName={item.full_name}
                      size="sm"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="flex min-w-0 items-baseline gap-1.5">
                        <span className="truncate text-sm font-semibold">{item.name}</span>
                        {item.delta?.is_new ? (
                          <span className="shrink-0 text-[11px] text-amber-600 dark:text-amber-400">
                            新上榜
                          </span>
                        ) : rankDelta != null && rankDelta !== 0 ? (
                          <span
                            className={cn(
                              "shrink-0 text-[11px] tabular-nums",
                              discoveryRankDeltaClassName(rankDelta)
                            )}
                          >
                            {formatDiscoveryRankDelta(rankDelta)}
                          </span>
                        ) : null}
                      </span>
                      <span className="text-muted-foreground block truncate text-[11px]">
                        {item.full_name}
                      </span>
                      {descriptionPending || (enriching && !displayDescription) ? (
                        <Skeleton className="mt-1 h-7 w-full" aria-label="简介加载中" />
                      ) : displayDescription ? (
                        <span className="text-muted-foreground mt-1 line-clamp-2 text-xs leading-snug">
                          {displayDescription}
                        </span>
                      ) : null}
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
          onClick={() => requestDesktopOpenDailyTrending(range)}
        >
          查看全部
        </button>
      </footer>
    </div>
  )
}
