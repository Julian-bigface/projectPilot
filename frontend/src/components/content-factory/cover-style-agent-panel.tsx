import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Loader2,
  Send,
  Sparkles,
} from "lucide-react"
import { useCallback, useEffect, useRef, useState } from "react"
import { flushSync } from "react-dom"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { CoverStyleAgentReplyContent } from "@/components/content-factory/cover-style-agent-reply"
import {
  fetchCoverStyleAgentMessages,
  streamCoverStyleAgentMessages,
} from "@/lib/content-factory-api"
import { cn } from "@/lib/utils"
import type {
  ContentFactoryCoverStyle,
  CoverStyleAgentHistoryMessage,
  CoverStyleAgentStreamEvent,
} from "@/types/content-factory"

type AgentStep = {
  content: string
  failed?: boolean
}

type AgentTurn = {
  id: string
  user: string
  reply?: string
  steps: AgentStep[]
  stepsExpanded: boolean
}

function hydrateTurnsFromMessages(items: CoverStyleAgentHistoryMessage[]): AgentTurn[] {
  const turns: AgentTurn[] = []
  let i = 0
  while (i < items.length) {
    const item = items[i]
    if (item.role === "user") {
      const next = items[i + 1]
      if (next?.role === "assistant") {
        turns.push({
          id: `hist-${i}-${item.created_at ?? i}`,
          user: item.content,
          reply: next.content,
          steps: [],
          stepsExpanded: false,
        })
        i += 2
      } else {
        turns.push({
          id: `hist-${i}-${item.created_at ?? i}`,
          user: item.content,
          steps: [],
          stepsExpanded: false,
        })
        i += 1
      }
    } else {
      i += 1
    }
  }
  return turns
}

function formatStreamEvent(event: CoverStyleAgentStreamEvent): string | null {
  switch (event.type) {
    case "status":
      return event.content
    case "turn_start":
      return `第 ${event.turn}/${event.max_turns} 轮：请求 LLM…`
    case "tool_call":
      return `调用 ${event.tool}${event.reason ? `：${event.reason}` : ""}`
    case "tool_result":
      if (event.ok && event.skipped) {
        return `${event.tool} 跳过（无变更）`
      }
      if (event.ok) {
        return `${event.tool} 已写入待确认草稿`
      }
      return `${event.tool} 失败：${event.error ?? "未知错误"}`
    case "assistant_delta":
      return event.content?.trim() ? event.content : null
    case "reply":
      return event.content ?? null
    default:
      return null
  }
}

export function CoverStyleAgentPanel({
  libraryId,
  styleId,
  enabled,
  conversationId,
  panelHeight = 240,
  onPanelHeightChange,
  onConversationId,
  onStyleUpdated,
}: {
  libraryId: number
  styleId: string
  enabled: boolean
  conversationId?: string
  panelHeight?: number
  onPanelHeightChange?: (height: number) => void
  onConversationId: (id: string) => void
  onStyleUpdated: (
    style: ContentFactoryCoverStyle,
    reply: string,
    toolsApplied: number
  ) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const [input, setInput] = useState("")
  const [turns, setTurns] = useState<AgentTurn[]>([])
  const [pending, setPending] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const currentTurnIdRef = useRef<string | null>(null)
  const logEndRef = useRef<HTMLDivElement>(null)
  const onConversationIdRef = useRef(onConversationId)
  onConversationIdRef.current = onConversationId

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }, [turns, pending])

  useEffect(() => {
    abortRef.current?.abort()
    abortRef.current = null
    currentTurnIdRef.current = null
    setPending(false)
    setInput("")
    setTurns([])

    if (!styleId) {
      return
    }

    let cancelled = false
    ;(async () => {
      try {
        const history = await fetchCoverStyleAgentMessages(libraryId, styleId)
        if (cancelled) {
          return
        }
        onConversationIdRef.current(history.conversation_id)
        setTurns(hydrateTurnsFromMessages(history.items))
      } catch (err) {
        if (cancelled) {
          return
        }
        const message = err instanceof Error ? err.message : "加载 Agent 对话失败"
        if (message.includes("内置")) {
          return
        }
        toast.error(message)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [libraryId, styleId])

  const appendStep = useCallback((content: string, failed = false) => {
    const turnId = currentTurnIdRef.current
    if (!turnId) {
      return
    }
    flushSync(() => {
      setTurns((prev) =>
        prev.map((turn) =>
          turn.id === turnId
            ? { ...turn, steps: [...turn.steps, { content, failed }] }
            : turn
        )
      )
    })
  }, [])

  const setTurnReply = useCallback((content: string) => {
    const turnId = currentTurnIdRef.current
    if (!turnId) {
      return
    }
    flushSync(() => {
      setTurns((prev) =>
        prev.map((turn) => (turn.id === turnId ? { ...turn, reply: content } : turn))
      )
    })
  }, [])

  const failCurrentTurn = useCallback((message: string) => {
    const turnId = currentTurnIdRef.current
    if (!turnId) {
      return
    }
    flushSync(() => {
      setTurns((prev) =>
        prev.map((turn) =>
          turn.id === turnId
            ? {
                ...turn,
                steps: [...turn.steps, { content: `失败：${message}`, failed: true }],
                stepsExpanded: true,
                reply: `调用失败：${message}`,
              }
            : turn
        )
      )
    })
  }, [])

  const toggleTurnSteps = useCallback((turnId: string) => {
    setTurns((prev) =>
      prev.map((turn) =>
        turn.id === turnId ? { ...turn, stepsExpanded: !turn.stepsExpanded } : turn
      )
    )
  }, [])

  const handleResizeStart = useCallback(
    (event: React.MouseEvent<HTMLDivElement>) => {
      if (!onPanelHeightChange) {
        return
      }
      event.preventDefault()
      const startY = event.clientY
      const startHeight = panelHeight
      const onMove = (moveEvent: MouseEvent) => {
        const nextHeight = Math.min(520, Math.max(140, startHeight + (startY - moveEvent.clientY)))
        onPanelHeightChange(nextHeight)
      }
      const onUp = () => {
        document.removeEventListener("mousemove", onMove)
        document.removeEventListener("mouseup", onUp)
        document.body.style.cursor = ""
        document.body.style.userSelect = ""
      }
      document.body.style.cursor = "ns-resize"
      document.body.style.userSelect = "none"
      document.addEventListener("mousemove", onMove)
      document.addEventListener("mouseup", onUp)
    },
    [onPanelHeightChange, panelHeight]
  )

  const handleSend = useCallback(async () => {
    const trimmed = input.trim()
    if (!trimmed || pending || !enabled) {
      return
    }

    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    const turnId = `turn-${Date.now()}`
    currentTurnIdRef.current = turnId

    setPending(true)
    setExpanded(true)
    setTurns((prev) => [
      ...prev,
      {
        id: turnId,
        user: trimmed,
        steps: [{ content: "连接 Agent，开始处理…" }],
        stepsExpanded: false,
      },
    ])
    setInput("")

    try {
      const result = await streamCoverStyleAgentMessages(
        libraryId,
        styleId,
        { message: trimmed, conversation_id: conversationId },
        {
          signal: controller.signal,
          onEvent: (event) => {
            const line = formatStreamEvent(event)
            if (!line) {
              return
            }
            if (event.type === "reply") {
              setTurnReply(line)
            } else if (event.type === "tool_result") {
              appendStep(line, !event.ok)
            } else if (event.type !== "assistant_delta") {
              appendStep(line)
            }
          },
        }
      )

      if (result.conversation_id) {
        onConversationId(result.conversation_id)
      }

      const appliedCount = result.tools_applied.filter((s) => s.ok && !s.skipped).length
      const attemptedCount = result.tools_applied.length
      if (appliedCount === 0) {
        appendStep(
          attemptedCount > 0
            ? "未写入任何待确认修改（工具调用无实际变更）"
            : "未调用风格修改工具"
        )
        toast.info("本次未修改风格字段")
      }
      onStyleUpdated(result.style, result.reply, appliedCount)
      if (appliedCount > 0) {
        toast.success(`AI 已写入 ${appliedCount} 处待确认修改`)
      }
    } catch (err) {
      if (controller.signal.aborted) {
        appendStep("已取消")
        return
      }
      const message = err instanceof Error ? err.message : "Agent 调用失败"
      failCurrentTurn(message)
      toast.error(message)
    } finally {
      setPending(false)
      currentTurnIdRef.current = null
      abortRef.current = null
    }
  }, [
    appendStep,
    conversationId,
    enabled,
    failCurrentTurn,
    input,
    libraryId,
    onConversationId,
    onStyleUpdated,
    pending,
    setTurnReply,
    styleId,
  ])

  return (
    <div
      className="border-border flex shrink-0 flex-col border-t"
      style={expanded ? { height: panelHeight } : undefined}
    >
      {onPanelHeightChange ? (
        <div
          role="separator"
          aria-orientation="horizontal"
          aria-label="拖动调整 AI 助手高度"
          title="拖动调整高度"
          className="hover:bg-muted/80 active:bg-muted flex h-2 shrink-0 cursor-ns-resize items-center justify-center transition-colors"
          onMouseDown={handleResizeStart}
        >
          <span className="bg-border/80 h-0.5 w-10 rounded-full" />
        </div>
      ) : null}
      <div className="flex shrink-0 items-center justify-end gap-2 px-3 py-1.5">
        {pending ? (
          <span className="text-muted-foreground inline-flex shrink-0 items-center gap-1 text-[11px]">
            <Loader2 className="size-3 animate-spin" aria-hidden />
            调用中…
          </span>
        ) : null}
        {!enabled ? (
          <span className="text-muted-foreground truncate text-[11px]">
            请先保存自定义风格
          </span>
        ) : null}
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls="cover-style-agent-panel-body"
          disabled={!enabled}
          className={cn(
            "inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium transition-colors",
            "bg-primary/10 text-primary hover:bg-primary/15",
            "disabled:pointer-events-none disabled:opacity-50"
          )}
          onClick={() => setExpanded((prev) => !prev)}
        >
          <Sparkles className="size-3.5 shrink-0" aria-hidden />
          AI 助手
          {expanded ? (
            <ChevronDown className="size-3.5 shrink-0 opacity-70" aria-hidden />
          ) : (
            <ChevronUp className="size-3.5 shrink-0 opacity-70" aria-hidden />
          )}
        </button>
      </div>

      {expanded ? (
        <div
          id="cover-style-agent-panel-body"
          className="border-border flex min-h-0 flex-1 flex-col border-t"
        >
          <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            {turns.length > 0 ? (
              <ul className="space-y-3">
                {turns.map((turn) => {
                  const isActiveTurn = pending && turn.id === currentTurnIdRef.current
                  const latestStep = turn.steps[turn.steps.length - 1]
                  const hasFailedStep = turn.steps.some((step) => step.failed)
                  return (
                    <li key={turn.id} className="space-y-1.5">
                      <div className="bg-primary/10 ml-4 rounded-md px-2.5 py-2 text-xs leading-relaxed">
                        <p className="text-muted-foreground mb-0.5 text-[10px] font-medium uppercase tracking-wide">
                          你
                        </p>
                        <p className="whitespace-pre-wrap">{turn.user}</p>
                      </div>

                      {turn.steps.length > 0 ? (
                        <div className="mr-2 ml-2">
                          <button
                            type="button"
                            aria-expanded={turn.stepsExpanded}
                            className="text-muted-foreground hover:text-foreground flex w-full items-center gap-1 rounded px-1 py-0.5 text-left text-[11px] transition-colors"
                            onClick={() => toggleTurnSteps(turn.id)}
                          >
                            {turn.stepsExpanded ? (
                              <ChevronDown className="size-3 shrink-0" aria-hidden />
                            ) : (
                              <ChevronRight className="size-3 shrink-0" aria-hidden />
                            )}
                            <span className="min-w-0 flex-1 truncate">
                              {turn.stepsExpanded
                                ? "折叠推理过程"
                                : `展开推理过程（${turn.steps.length} 步）`}
                              {!turn.stepsExpanded && latestStep
                                ? ` · ${latestStep.content}`
                                : ""}
                            </span>
                            {hasFailedStep && !turn.stepsExpanded ? (
                              <span className="text-destructive shrink-0 text-[10px]">失败</span>
                            ) : null}
                            {isActiveTurn ? (
                              <Loader2 className="size-3 shrink-0 animate-spin" aria-hidden />
                            ) : null}
                          </button>
                          {turn.stepsExpanded ? (
                            <ul className="border-border/60 mt-1 space-y-1 border-l border-dashed pl-2.5">
                              {turn.steps.map((step, index) => (
                                <li
                                  key={`${turn.id}-step-${index}`}
                                  className={cn(
                                    "text-[11px] leading-relaxed",
                                    step.failed ? "text-destructive font-medium" : "text-muted-foreground"
                                  )}
                                >
                                  {step.content}
                                </li>
                              ))}
                            </ul>
                          ) : null}
                        </div>
                      ) : null}

                      {turn.reply ? (
                        <div className="bg-muted/60 mr-4 rounded-md px-2.5 py-2 text-xs leading-relaxed">
                          <p className="text-muted-foreground mb-0.5 text-[10px] font-medium uppercase tracking-wide">
                            AI
                          </p>
                          <CoverStyleAgentReplyContent content={turn.reply} />
                        </div>
                      ) : isActiveTurn ? (
                        <div className="text-muted-foreground mr-4 flex items-center gap-1.5 px-2 text-[11px]">
                          <Loader2 className="size-3 animate-spin" aria-hidden />
                          等待 AI 回复…
                        </div>
                      ) : null}
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="text-muted-foreground px-1 py-1 text-[11px]">
                描述修改意图，AI 将调整风格字段（保存后才会写入库）
              </p>
            )}
            <div ref={logEndRef} />
          </div>

          <div className="border-border shrink-0 space-y-2 border-t p-3">
            <Textarea
              className="min-h-[72px] resize-none text-xs"
              placeholder="描述修改意图…（Ctrl+Enter 发送）"
              value={input}
              disabled={!enabled || pending}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault()
                  void handleSend()
                }
              }}
            />
            <div className="flex justify-end">
              <Button
                type="button"
                size="sm"
                className="h-8 gap-1 text-xs"
                disabled={!enabled || !input.trim() || pending}
                onClick={() => void handleSend()}
              >
                {pending ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Send className="size-3.5" />
                )}
                发送
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
