import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ArrowUpToLine,
  ChevronDown,
  ChevronUp,
  Copy,
  Eye,
  EyeOff,
  ImagePlus,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
  Wand2,
  X,
} from "lucide-react"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { Link } from "react-router"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuSeparator,
  ContextMenuTrigger,
} from "@/components/ui/context-menu"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { TooltipProvider } from "@/components/ui/tooltip"
import { CoverStyleAgentPanel } from "@/components/content-factory/cover-style-agent-panel"
import { CoverStyleRevisionRail } from "@/components/content-factory/cover-style-revision-rail"
import { CoverStyleDesignAnalysisEditor } from "@/components/content-factory/cover-style-design-analysis-editor"
import { CoverStyleFieldReviewChrome } from "@/components/content-factory/cover-style-field-review-chrome"
import { CoverStyleReviewTextField } from "@/components/content-factory/cover-style-review-text-field"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { useAutoScrollbarVisible } from "@/hooks/use-auto-scrollbar-visible"
import { useCoverStyleDisplayOrder } from "@/hooks/use-cover-style-display-order"
import {
  createContentFactoryCoverStyle,
  deleteContentFactoryCoverStyle,
  deleteContentFactoryCoverStyleRevision,
  fetchContentFactoryCoverStyleRevision,
  fetchContentFactoryCoverStyleRevisions,
  createContentFactoryCoverStyleRevision,
  fetchContentFactoryCoverStyles,
  forkContentFactoryCoverStyle,
  patchContentFactoryCoverStyle,
  previewContentFactoryCoverStyle,
  saveParsedContentFactoryCoverStyle,
  streamContentFactoryCoverStyleGenerate,
  uploadCoverStyleReference,
} from "@/lib/content-factory-api"
import {
  diffStyleAgainstBaseline,
  type ContentFactoryCoverStyleDraftField,
} from "@/lib/cover-style-field-diff"
import { revisionDraftFromRead } from "@/lib/cover-style-revision-draft"
import { clearRevisionDetailCache, railVisibleRevisions } from "@/lib/cover-style-revision-diff"
import { normalizeCoverStyleDesignAnalysis } from "@/lib/cover-style-design-analysis"
import { normalizeEscapedNewlines } from "@/lib/normalize-escaped-newlines"
import { joinPromptCapsules, splitPromptCapsules } from "@/lib/prompt-capsules"
import { fetchAiConfig } from "@/lib/settings-ai"
import {
  isRecommendCoverStyleReady,
  isRecommendCoverStyleVisionReady,
  getRecommendCoverStyleBinding,
  isRecommendImageReady,
} from "@/lib/recommend-image-ready"
import { cn } from "@/lib/utils"
import { topicPillClass } from "@/lib/topic-pill-palette"
import type {
  ContentFactoryCoverStyle,
  CoverStyleDesignAnalysis,
  CoverStyleRevisionSummary,
} from "@/types/content-factory"

const PROMPT_FIELDS = ["prompt_prefix", "prompt_template", "negative_prompt"] as const
type PromptField = (typeof PROMPT_FIELDS)[number]

/** 详情与 AI 解析区展示顺序：模板在上，前缀与负向为胶囊 */
const PROMPT_FIELD_ORDER: PromptField[] = ["prompt_template", "prompt_prefix", "negative_prompt"]
const CAPSULE_PROMPT_FIELDS = new Set<PromptField>(["prompt_prefix", "negative_prompt"])

const PROMPT_FIELD_LABELS: Record<PromptField, string> = {
  prompt_prefix: "画面前缀",
  prompt_template: "提示词模板",
  negative_prompt: "负向提示词",
}

function coverStyleDraftDiffersFromSaved(
  saved: ContentFactoryCoverStyle,
  draft: Partial<ContentFactoryCoverStyle> | undefined
): boolean {
  if (!draft) {
    return false
  }
  if (draft.label !== undefined && draft.label !== saved.label) {
    return true
  }
  if (draft.prompt_prefix !== undefined && draft.prompt_prefix !== saved.prompt_prefix) {
    return true
  }
  if (draft.prompt_template !== undefined && draft.prompt_template !== saved.prompt_template) {
    return true
  }
  if (draft.negative_prompt !== undefined && draft.negative_prompt !== saved.negative_prompt) {
    return true
  }
  if (
    draft.style_report !== undefined &&
    (draft.style_report ?? "") !== (saved.style_report ?? "")
  ) {
    return true
  }
  if (draft.design_analysis !== undefined) {
    const left = JSON.stringify(normalizeCoverStyleDesignAnalysis(draft.design_analysis))
    const right = JSON.stringify(normalizeCoverStyleDesignAnalysis(saved.design_analysis))
    if (left !== right) {
      return true
    }
  }
  if (
    draft.color_tokens !== undefined &&
    JSON.stringify(draft.color_tokens) !== JSON.stringify(saved.color_tokens)
  ) {
    return true
  }
  if (
    draft.font_tokens !== undefined &&
    JSON.stringify(draft.font_tokens) !== JSON.stringify(saved.font_tokens)
  ) {
    return true
  }
  return false
}

function draftFromSavedStyle(style: ContentFactoryCoverStyle): Partial<ContentFactoryCoverStyle> {
  return {
    label: style.label,
    prompt_prefix: style.prompt_prefix,
    prompt_template: style.prompt_template,
    negative_prompt: style.negative_prompt,
    style_report: style.style_report,
    design_analysis: style.design_analysis,
    color_tokens: style.color_tokens,
    font_tokens: style.font_tokens,
  }
}

type StyleDirtyBaseline = {
  draft: Partial<ContentFactoryCoverStyle>
  exampleImageUrl: string | null
  fromUserSave: boolean
  userSaveRevisionId?: number | null
}

function userSaveRevisionBodyFromDraft(
  draft: Partial<ContentFactoryCoverStyle>,
  instruction = "保存修改"
) {
  return {
    instruction,
    source: "user_save" as const,
    design_analysis: draft.design_analysis ?? null,
    prompt_prefix: draft.prompt_prefix ?? "",
    prompt_template: draft.prompt_template ?? "",
    negative_prompt: draft.negative_prompt,
    color_tokens: draft.color_tokens,
    font_tokens: draft.font_tokens,
    style_report: draft.style_report ?? null,
  }
}

function patchBodyFromDraft(draft: Partial<ContentFactoryCoverStyle>) {
  return {
    label: draft.label,
    prompt_prefix: draft.prompt_prefix,
    prompt_template: draft.prompt_template,
    negative_prompt: draft.negative_prompt,
    style_report: draft.style_report ?? undefined,
    design_analysis: draft.design_analysis ?? undefined,
    color_tokens: draft.color_tokens,
    font_tokens: draft.font_tokens,
  }
}

function latestUserSaveRevision(
  revisions: CoverStyleRevisionSummary[]
): CoverStyleRevisionSummary | null {
  return (
    revisions
      .filter((revision) => revision.source === "user_save")
      .sort((a, b) => b.revision_index - a.revision_index)[0] ?? null
  )
}

function nearestRevisionAfterDelete(
  revisions: CoverStyleRevisionSummary[],
  deletedId: number
): CoverStyleRevisionSummary | null {
  return (
    revisions
      .filter((r) => r.id !== deletedId)
      .sort((a, b) => b.revision_index - a.revision_index)[0] ?? null
  )
}

function promptCapsulePillClass(index: number): string {
  return cn(
    "group/capsule inline-flex max-w-full min-w-0 items-center rounded-full py-px pr-0.5 pl-2 text-[11px] font-medium leading-none",
    topicPillClass(index)
  )
}

function PromptCapsuleField({
  label,
  value,
  onChange,
  readOnly,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  readOnly?: boolean
}) {
  const [addDraft, setAddDraft] = useState("")
  const [editingIndex, setEditingIndex] = useState<number | null>(null)
  const segments = useMemo(() => splitPromptCapsules(value), [value])

  const commitSegments = (next: string[]) => {
    onChange(joinPromptCapsules(next))
  }

  const handleAdd = () => {
    const text = addDraft.trim()
    if (!text) return
    commitSegments([...segments, text])
    setAddDraft("")
  }

  return (
    <div>
      <Label className="text-sm font-medium">{label}</Label>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        {segments.length === 0 ? (
          <span className="text-muted-foreground text-[11px]">暂无条目</span>
        ) : null}
        {segments.map((segment, index) => (
          <span key={`${index}-${segment.slice(0, 16)}`} className={promptCapsulePillClass(index)}>
            {editingIndex === index && !readOnly ? (
              <input
                className="min-w-[2ch] max-w-[min(100%,240px)] border-0 bg-transparent p-0 font-medium outline-none"
                value={segment}
                autoFocus
                size={Math.max(segment.length, 2)}
                aria-label={`${label} ${index + 1}`}
                onChange={(e) => {
                  const next = [...segments]
                  next[index] = e.target.value
                  commitSegments(next)
                }}
                onBlur={() => setEditingIndex(null)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault()
                    setEditingIndex(null)
                  }
                  if (e.key === "Escape") {
                    e.preventDefault()
                    setEditingIndex(null)
                  }
                }}
              />
            ) : (
              <span
                className="max-w-[240px] truncate"
                title={segment}
                onDoubleClick={() => {
                  if (!readOnly) {
                    setEditingIndex(index)
                  }
                }}
              >
                {segment}
              </span>
            )}
            {!readOnly ? (
            <button
              type="button"
              className="text-muted-foreground hover:text-foreground ml-0.5 shrink-0 rounded-full p-0.5 opacity-0 transition-opacity group-hover/capsule:opacity-100 focus-visible:opacity-100"
              onClick={() => {
                commitSegments(segments.filter((_, i) => i !== index))
                if (editingIndex === index) setEditingIndex(null)
              }}
              aria-label={`移除${label} ${index + 1}`}
            >
              <X className="size-3" />
            </button>
            ) : null}
          </span>
        ))}
        {!readOnly ? (
        <input
          className="placeholder:text-muted-foreground h-5 min-w-[8ch] max-w-full border-0 bg-transparent px-1 text-[11px] outline-none"
          placeholder="输入后回车添加"
          value={addDraft}
          onChange={(e) => setAddDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault()
              handleAdd()
            }
          }}
          onBlur={() => {
            if (addDraft.trim()) handleAdd()
          }}
        />
        ) : null}
      </div>
    </div>
  )
}

function renderPromptField(
  field: PromptField,
  value: string,
  onChange: (value: string) => void,
  fieldKey?: string,
  readOnly?: boolean
) {
  const label = PROMPT_FIELD_LABELS[field]
  const key = fieldKey ?? field
  if (CAPSULE_PROMPT_FIELDS.has(field)) {
    return (
      <PromptCapsuleField
        key={key}
        label={label}
        value={value}
        onChange={onChange}
        readOnly={readOnly}
      />
    )
  }
  return (
    <div key={key}>
      <Label className="text-sm font-medium">{label}</Label>
      <Textarea
        rows={1}
        className={STYLE_DETAIL_TEXTAREA_CLASS}
        value={normalizeEscapedNewlines(value)}
        disabled={readOnly}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

type AiParseDraft = {
  name: string
  style_report: string
  design_analysis: CoverStyleDesignAnalysis | null
  prompt_prefix: string
  prompt_template: string
  negative_prompt: string
}

const STYLE_DETAIL_TEXTAREA_CLASS =
  "mt-1.5 min-h-[3rem] resize-none overflow-hidden whitespace-pre-wrap [field-sizing:content] rounded-md border border-border/50 bg-background px-3 py-2 font-mono text-xs leading-relaxed shadow-none transition-[border-color,box-shadow] focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25 focus-visible:ring-offset-0"

const DETAIL_PANEL_FLOATING_BAR_CLASS =
  "border-border bg-background/92 pointer-events-auto rounded-md border px-3 py-1.5 shadow-sm backdrop-blur-sm"

const STYLE_LIBRARY_DIALOG_CLASS =
  "flex h-[min(calc(70vh*1.25),630px)] max-h-[min(calc(92vh*1.25),968px)] w-[min(96vw,72rem)] max-w-6xl flex-col gap-0 overflow-hidden p-0"

function sourceLabel(source: ContentFactoryCoverStyle["source"]): string {
  switch (source) {
    case "builtin":
      return "内置"
    case "ai_generated":
      return "AI"
    case "manual":
      return "手工"
    default:
      return source
  }
}

const DEFAULT_MANUAL_FORM = {
  label: "",
  prompt_prefix:
    "1242x1660, 3:4 vertical portrait cover, strict margins, premium social poster aesthetic.",
  prompt_template:
    "主视觉：{project_name} 开源项目推广，简介 {project_description}。" +
    "主标题「{headline}」；副文案「{cover_texts}」；标签 {highlight_tags}；" +
    "语言 {project_language}；Star {project_stars}。",
  negative_prompt:
    "cheap gradient, garbled text, watermark, cluttered layout, low resolution",
}

export function CoverStyleManageDialog({
  open,
  onOpenChange,
  libraryId,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  libraryId: number
}) {
  const queryClient = useQueryClient()
  const [mainTab, setMainTab] = useState<"list" | "create">("list")
  const [createTab, setCreateTab] = useState<"ai" | "manual" | "fork">("ai")
  const [detailStyleId, setDetailStyleId] = useState<string | null>(null)
  const [agentConversationId, setAgentConversationId] = useState<string | undefined>()
  const [detailImageView, setDetailImageView] = useState<"reference" | "example">("example")
  const [referenceId, setReferenceId] = useState<string | null>(null)
  const [referencePreviewUrl, setReferencePreviewUrl] = useState<string | null>(null)
  const [aiParseDraft, setAiParseDraft] = useState<AiParseDraft | null>(null)
  const [isAiParsing, setIsAiParsing] = useState(false)
  const [isAiSaving, setIsAiSaving] = useState(false)
  const [aiSaveSteps, setAiSaveSteps] = useState<
    Array<{ id: string; label: string; status: "pending" | "active" | "done" | "error" | "skipped" }>
  >([])
  const aiParseAbortRef = useRef<AbortController | null>(null)
  const [forkSourceId, setForkSourceId] = useState("")
  const [forkLabel, setForkLabel] = useState("")
  const [forkHideSource, setForkHideSource] = useState(false)
  const [manualForm, setManualForm] = useState(DEFAULT_MANUAL_FORM)
  const [editDrafts, setEditDrafts] = useState<
    Record<string, Partial<ContentFactoryCoverStyle>>
  >({})
  const [showHiddenStyles, setShowHiddenStyles] = useState(false)
  const [deleteStyleOpen, setDeleteStyleOpen] = useState(false)
  const [deleteStyleTarget, setDeleteStyleTarget] = useState<ContentFactoryCoverStyle | null>(
    null
  )
  const [activeRevisionId, setActiveRevisionId] = useState<number | null>(null)
  const [detailEditBarExpanded, setDetailEditBarExpanded] = useState(false)
  const [revisionPreviewUrl, setRevisionPreviewUrl] = useState<string | null>(null)
  const [revisionDraftCache, setRevisionDraftCache] = useState<
    Record<number, Partial<ContentFactoryCoverStyle>>
  >({})
  /** 风格库卡片示例图：跟随详情内选中的版本 */
  const [styleExampleOverride, setStyleExampleOverride] = useState<Record<string, string>>(
    {}
  )
  /** AI 调整后的最新编辑态；查看历史版本时不覆盖，用于「回到最新」 */
  const liveLatestDraftRef = useRef<
    Record<string, Partial<ContentFactoryCoverStyle>>
  >({})
  /** 脏检查基准：默认取上次生成示例图时的快照，无示例图版本则取已保存风格 */
  const [dirtyBaselineByStyleId, setDirtyBaselineByStyleId] = useState<
    Record<string, StyleDirtyBaseline>
  >({})
  const baselineSyncKeyRef = useRef<string>("")
  const baselineCommittedStyleIdRef = useRef<string | null>(null)
  const lastSyncedUserSaveIdRef = useRef<number | null>(null)
  const handleSelectRevisionRef = useRef<(revisionId: number) => Promise<void>>(
    async () => {}
  )
  const [agentPanelHeight, setAgentPanelHeight] = useState(240)
  const [leaveConfirmOpen, setLeaveConfirmOpen] = useState(false)
  const pendingCloseRef = useRef(false)
  const [pendingReviewByStyleId, setPendingReviewByStyleId] = useState<
    Record<string, ContentFactoryCoverStyleDraftField[]>
  >({})

  const stylesQuery = useQuery({
    queryKey: ["cover-styles", "global", { includeHidden: showHiddenStyles }],
    queryFn: () =>
      fetchContentFactoryCoverStyles(libraryId, { includeHidden: showHiddenStyles }),
    enabled: open && Number.isFinite(libraryId),
  })

  const aiConfigQuery = useQuery({
    queryKey: ["settings", "ai", "config"],
    queryFn: fetchAiConfig,
    enabled: open,
  })

  const styles = stylesQuery.data?.items ?? []
  const { pinToFront, sortByDisplayOrder } = useCoverStyleDisplayOrder()
  const sortedStyles = useMemo(() => sortByDisplayOrder(styles), [sortByDisplayOrder, styles])
  const detailStyle = useMemo(
    () => styles.find((s) => s.id === detailStyleId) ?? null,
    [detailStyleId, styles]
  )
  const detailHasReference = Boolean(detailStyle?.reference_image_url)
  const detailHasExample = Boolean(detailStyle?.example_image_url)
  const detailShowImageToggle = detailHasReference && detailHasExample

  const revisionsQuery = useQuery({
    queryKey: ["cover-styles", detailStyleId, "revisions"],
    queryFn: () => fetchContentFactoryCoverStyleRevisions(libraryId, detailStyleId!),
    enabled: open && detailStyleId !== null && Number.isFinite(libraryId),
  })
  const styleRevisions = revisionsQuery.data?.items ?? []
  const lastRailRevisionId = useMemo(() => {
    const ordered = [...styleRevisions].sort((a, b) => a.revision_index - b.revision_index)
    const visible = railVisibleRevisions(ordered)
    return visible[visible.length - 1]?.id ?? null
  }, [styleRevisions])
  const isOnWritableLatest =
    lastRailRevisionId === null
      ? activeRevisionId === null
      : activeRevisionId === null || activeRevisionId === lastRailRevisionId

  useEffect(() => {
    if (detailStyleId) {
      clearRevisionDetailCache(detailStyleId)
    }
  }, [detailStyleId, styleRevisions])

  const revisionRailPreSaveBaseline = useMemo((): Partial<ContentFactoryCoverStyle> | null => {
    if (!detailStyle) {
      return null
    }
    const baseline = dirtyBaselineByStyleId[detailStyle.id]
    if (baseline && !baseline.fromUserSave) {
      return baseline.draft
    }
    return draftFromSavedStyle(detailStyle)
  }, [detailStyle, dirtyBaselineByStyleId])

  const panelStyle = useMemo((): ContentFactoryCoverStyle | null => {
    if (!detailStyle) {
      return null
    }
    if (activeRevisionId !== null) {
      const cached = revisionDraftCache[activeRevisionId]
      if (cached) {
        return { ...detailStyle, ...cached }
      }
      return detailStyle
    }
    const live = liveLatestDraftRef.current[detailStyle.id] ?? {}
    const edits = editDrafts[detailStyle.id] ?? {}
    return { ...detailStyle, ...live, ...edits }
  }, [activeRevisionId, detailStyle, editDrafts, revisionDraftCache])
  const detailExamplePreviewUrl =
    revisionPreviewUrl ?? detailStyle?.example_image_url ?? null
  const detailShowExamplePreview = Boolean(
    detailExamplePreviewUrl && (detailImageView === "example" || !detailHasReference)
  )

  useEffect(() => {
    setDetailEditBarExpanded(false)
  }, [detailStyleId])

  useEffect(() => {
    if (!detailStyle) {
      return
    }
    if (detailStyle.reference_image_url && !detailStyle.example_image_url) {
      setDetailImageView("reference")
    } else {
      setDetailImageView("example")
    }
  }, [detailStyleId, detailStyle?.example_image_url, detailStyle?.reference_image_url])

  const prevDetailStyleIdRef = useRef<string | null>(null)

  useEffect(() => {
    setActiveRevisionId(null)
    setRevisionPreviewUrl(null)
    setRevisionDraftCache({})
    if (!detailStyle || detailStyle.id !== detailStyleId) {
      return
    }
    if (prevDetailStyleIdRef.current !== detailStyleId) {
      prevDetailStyleIdRef.current = detailStyleId
      liveLatestDraftRef.current[detailStyle.id] = {
        label: detailStyle.label,
        prompt_prefix: detailStyle.prompt_prefix,
        prompt_template: detailStyle.prompt_template,
        negative_prompt: detailStyle.negative_prompt,
        style_report: detailStyle.style_report,
        design_analysis: detailStyle.design_analysis,
        color_tokens: detailStyle.color_tokens,
        font_tokens: detailStyle.font_tokens,
      }
    }
  }, [detailStyleId, detailStyle])

  const coverStyleReady = isRecommendCoverStyleReady(aiConfigQuery.data)
  const coverStyleVisionReady = isRecommendCoverStyleVisionReady(aiConfigQuery.data)
  const coverStyleBinding = getRecommendCoverStyleBinding(aiConfigQuery.data)
  const imageReady = isRecommendImageReady(aiConfigQuery.data)
  const detailScroll = useAutoScrollbarVisible()

  const invalidate = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["cover-styles"] })
  }, [queryClient])

  const syncDirtyBaseline = useCallback(
    async (style: ContentFactoryCoverStyle, revisions: CoverStyleRevisionSummary[]) => {
      const userSaveRevision = latestUserSaveRevision(revisions)
      if (userSaveRevision) {
        const rev = await fetchContentFactoryCoverStyleRevision(
          libraryId,
          style.id,
          userSaveRevision.id
        )
        setDirtyBaselineByStyleId((prev) => ({
          ...prev,
          [style.id]: {
            draft: revisionDraftFromRead(rev),
            exampleImageUrl: rev.example_image_url ?? style.example_image_url ?? null,
            fromUserSave: true,
            userSaveRevisionId: userSaveRevision.id,
          },
        }))
        return userSaveRevision.id
      }
      setDirtyBaselineByStyleId((prev) => ({
        ...prev,
        [style.id]: {
          draft: draftFromSavedStyle(style),
          exampleImageUrl: style.example_image_url ?? null,
          fromUserSave: false,
          userSaveRevisionId: null,
        },
      }))
      return null
    },
    [libraryId]
  )

  const rememberBaselineSyncKey = useCallback(
    (styleId: string, userSaveRevisionId: number | null) => {
      baselineSyncKeyRef.current = userSaveRevisionId
        ? `${styleId}:user_save:${userSaveRevisionId}`
        : `${styleId}:saved`
    },
    []
  )

  useEffect(() => {
    if (!open || !detailStyle) {
      return
    }
    if (baselineCommittedStyleIdRef.current === detailStyle.id) {
      return
    }
    const userSaveRevision = latestUserSaveRevision(styleRevisions)
    const userSaveId = userSaveRevision?.id ?? null
    if (
      lastSyncedUserSaveIdRef.current === userSaveId &&
      baselineSyncKeyRef.current !== ""
    ) {
      return
    }
    lastSyncedUserSaveIdRef.current = userSaveId
    const syncKey = userSaveRevision
      ? `${detailStyle.id}:user_save:${userSaveRevision.id}`
      : `${detailStyle.id}:saved`
    baselineSyncKeyRef.current = syncKey
    void syncDirtyBaseline(detailStyle, styleRevisions).catch((err: unknown) => {
      toast.error(err instanceof Error ? err.message : "无法加载修改基准")
    })
  }, [detailStyle, open, styleRevisions, syncDirtyBaseline])

  useEffect(() => {
    baselineSyncKeyRef.current = ""
    baselineCommittedStyleIdRef.current = null
    lastSyncedUserSaveIdRef.current = null
    setAgentConversationId(undefined)
  }, [detailStyleId])

  useEffect(() => {
    if (!open) {
      setMainTab("list")
      setCreateTab("ai")
      setDetailStyleId(null)
      setActiveRevisionId(null)
      setRevisionPreviewUrl(null)
      setEditDrafts({})
      setDirtyBaselineByStyleId({})
      setPendingReviewByStyleId({})
      setLeaveConfirmOpen(false)
      setAgentPanelHeight(240)
      setAgentConversationId(undefined)
      setShowHiddenStyles(false)
      setDeleteStyleOpen(false)
      setDeleteStyleTarget(null)
      setReferenceId(null)
      setReferencePreviewUrl(null)
      setAiParseDraft(null)
      setIsAiParsing(false)
      aiParseAbortRef.current?.abort()
      aiParseAbortRef.current = null
    }
  }, [open])

  const openStyleDetail = (styleId: string) => {
    setDetailStyleId(styleId)
  }

  const canParseAiStyle =
    coverStyleReady && Boolean(referenceId) && coverStyleVisionReady

  const patchAiSaveStep = useCallback(
    (
      id: string,
      patch: Partial<{
        label: string
        status: "pending" | "active" | "done" | "error" | "skipped"
      }>
    ) => {
      setAiSaveSteps((prev) =>
        prev.map((step) => (step.id === id ? { ...step, ...patch } : step))
      )
    },
    []
  )

  const handleAiSave = useCallback(async () => {
    if (!aiParseDraft || isAiSaving || isAiParsing) {
      return
    }
    const willGenerateExample = imageReady
    setIsAiSaving(true)
    setAiSaveSteps([
      { id: "save", label: "风格落库中…", status: "active" },
      {
        id: "example",
        label: willGenerateExample ? "等待生成示例图" : "跳过示例图（未配置配图）",
        status: "pending",
      },
      { id: "revision", label: "等待整理版本轨", status: "pending" },
    ])

    try {
      const style = await saveParsedContentFactoryCoverStyle(libraryId, {
        name: aiParseDraft.name.trim(),
        prompt_prefix: aiParseDraft.prompt_prefix.trim(),
        prompt_template: aiParseDraft.prompt_template.trim(),
        negative_prompt: aiParseDraft.negative_prompt.trim(),
        style_report: aiParseDraft.style_report.trim() || null,
        design_analysis: aiParseDraft.design_analysis,
        reference_id: referenceId,
        fork_from_style_id: null,
        generate_example: false,
      })
      patchAiSaveStep("save", { status: "done", label: "风格已落库" })

      if (willGenerateExample) {
        patchAiSaveStep("example", { status: "active", label: "生成示例图中…" })
        // 写入第一次生成大点；轨上选中态落在该点（可写最新）。
        await previewContentFactoryCoverStyle(libraryId, style.id, {
          force: true,
          record_revision: true,
        })
        patchAiSaveStep("example", { status: "done", label: "示例图已生成" })
      } else {
        patchAiSaveStep("example", { status: "skipped", label: "已跳过示例图" })
      }

      patchAiSaveStep("revision", {
        status: "done",
        label: willGenerateExample ? "已写入第一次生成" : "无版本点（未出图）",
      })

      toast.success(`已保存风格「${style.label}」`)
      setReferenceId(null)
      setReferencePreviewUrl(null)
      setAiParseDraft(null)
      setAiSaveSteps([])
      invalidate()
      setMainTab("list")
      setDetailStyleId(style.id)
    } catch (err) {
      const message = err instanceof Error ? err.message : "保存失败"
      setAiSaveSteps((prev) =>
        prev.map((step) =>
          step.status === "active" ? { ...step, status: "error", label: message } : step
        )
      )
      toast.error(message)
    } finally {
      setIsAiSaving(false)
    }
  }, [
    aiParseDraft,
    imageReady,
    invalidate,
    isAiParsing,
    isAiSaving,
    libraryId,
    patchAiSaveStep,
    referenceId,
  ])

  const runAiParse = useCallback(async () => {
    if (!canParseAiStyle) {
      return
    }
    aiParseAbortRef.current?.abort()
    const controller = new AbortController()
    aiParseAbortRef.current = controller
    setAiParseDraft(null)
    setAiSaveSteps([])
    setIsAiParsing(true)
    try {
      await streamContentFactoryCoverStyleGenerate(
        libraryId,
        {
          generation_brief: null,
          reference_id: referenceId,
          fork_from_style_id: null,
        },
        {
          signal: controller.signal,
          onEvent: (event) => {
            if (event.event === "error") {
              toast.error(event.detail || "风格解析失败")
            }
            if (event.event === "done") {
              setAiParseDraft({
                name: event.payload.name,
                style_report: event.payload.style_report ?? "",
                design_analysis: event.payload.design_analysis ?? null,
                prompt_prefix: event.payload.prompt_prefix,
                prompt_template: event.payload.prompt_template,
                negative_prompt: event.payload.negative_prompt,
              })
            }
          },
        }
      )
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        toast.error((err as Error).message)
      }
    } finally {
      setIsAiParsing(false)
      aiParseAbortRef.current = null
    }
  }, [canParseAiStyle, libraryId, referenceId])

  const referenceUploadMutation = useMutation({
    mutationFn: (file: File) => uploadCoverStyleReference(libraryId, file),
    onSuccess: (data) => {
      setReferenceId(data.reference_id)
      setReferencePreviewUrl(data.preview_url)
      setAiParseDraft(null)
      toast.success("参考图已上传")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const clearReference = () => {
    setReferenceId(null)
    setReferencePreviewUrl(null)
    setAiParseDraft(null)
  }

  const setAiParseField = <K extends keyof AiParseDraft>(field: K, value: AiParseDraft[K]) => {
    setAiParseDraft((prev) => (prev ? { ...prev, [field]: value } : prev))
  }

  const handleReferenceFile = (file: File | undefined) => {
    if (!file) {
      return
    }
    if (!coverStyleVisionReady) {
      toast.error("上传参考图需配置支持视觉的模型")
      return
    }
    referenceUploadMutation.mutate(file)
  }

  const manualCreateMutation = useMutation({
    mutationFn: () =>
      createContentFactoryCoverStyle(libraryId, {
        label: manualForm.label.trim(),
        prompt_prefix: manualForm.prompt_prefix.trim(),
        prompt_template: manualForm.prompt_template.trim(),
        negative_prompt: manualForm.negative_prompt.trim(),
      }),
    onSuccess: (style) => {
      toast.success(`已创建风格「${style.label}」`)
      setManualForm(DEFAULT_MANUAL_FORM)
      invalidate()
      setMainTab("list")
      setDetailStyleId(style.id)
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const forkMutation = useMutation({
    mutationFn: () =>
      forkContentFactoryCoverStyle(libraryId, forkSourceId, {
        label: forkLabel.trim() || undefined,
        hidden_source: forkHideSource,
      }),
    onSuccess: (style) => {
      toast.success(`已 Fork 风格「${style.label}」`)
      invalidate()
      setMainTab("list")
      setDetailStyleId(style.id)
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const deleteMutation = useMutation({
    mutationFn: (styleId: string) => deleteContentFactoryCoverStyle(libraryId, styleId),
    onSuccess: () => {
      toast.success("已删除风格")
      setDeleteStyleOpen(false)
      setDeleteStyleTarget(null)
      setDetailStyleId(null)
      invalidate()
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const hideStyleMutation = useMutation({
    mutationFn: ({ styleId, hidden }: { styleId: string; hidden: boolean }) =>
      patchContentFactoryCoverStyle(libraryId, styleId, { hidden }),
    onSuccess: (_, { hidden }) => {
      toast.success(hidden ? "已隐藏风格" : "已取消隐藏")
      invalidate()
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const getStyleCardExampleUrl = useCallback(
    (style: ContentFactoryCoverStyle): string | null => {
      if (detailStyleId === style.id) {
        return detailExamplePreviewUrl ?? style.example_image_url ?? null
      }
      const overridden = styleExampleOverride[style.id]
      if (overridden) {
        return overridden
      }
      return style.example_image_url ?? null
    },
    [detailExamplePreviewUrl, detailStyleId, styleExampleOverride]
  )

  const buildPreviewPromptOverride = useCallback(
    (styleId: string) => {
      if (detailStyleId !== styleId || !panelStyle) {
        return {}
      }
      return {
        prompt_prefix: panelStyle.prompt_prefix,
        prompt_template: panelStyle.prompt_template,
        negative_prompt: panelStyle.negative_prompt,
        design_analysis: panelStyle.design_analysis ?? null,
        color_tokens: panelStyle.color_tokens,
        font_tokens: panelStyle.font_tokens,
      }
    },
    [detailStyleId, panelStyle]
  )

  const previewMutation = useMutation({
    mutationFn: ({ styleId }: { styleId: string }) =>
      previewContentFactoryCoverStyle(libraryId, styleId, {
        force: true,
        ...buildPreviewPromptOverride(styleId),
      }),
    onSuccess: (data) => {
      queryClient.setQueryData<{ items: ContentFactoryCoverStyle[] }>(
        ["cover-styles", "global"],
        (prev) => {
          if (!prev) {
            return prev
          }
          return {
            items: prev.items.map((item) =>
              item.id === data.style_id
                ? { ...item, example_image_url: data.example_image_url }
                : item
            ),
          }
        }
      )
      if (detailStyleId === data.style_id) {
        setRevisionPreviewUrl(data.example_image_url)
      }
      setStyleExampleOverride((prev) => ({
        ...prev,
        [data.style_id]: data.example_image_url,
      }))
      toast.success("示例图已更新")
      setActiveRevisionId(null)
      void queryClient.invalidateQueries({ queryKey: ["cover-styles"] })
      void queryClient.invalidateQueries({
        queryKey: ["cover-styles", data.style_id, "revisions"],
      })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const saveEditsMutation = useMutation({
    mutationFn: async (style: ContentFactoryCoverStyle) => {
      const current = panelStyle ?? style
      const body = patchBodyFromDraft(draftFromSavedStyle(current))
      if (style.source === "builtin") {
        const forked = await forkContentFactoryCoverStyle(libraryId, style.id, {
          label: `${style.label}（副本）`,
        })
        const saved = await patchContentFactoryCoverStyle(libraryId, forked.id, body)
        const savedDraft = draftFromSavedStyle(saved)
        const revision = await createContentFactoryCoverStyleRevision(
          libraryId,
          forked.id,
          userSaveRevisionBodyFromDraft(savedDraft)
        )
        return { saved, sourceStyle: style, revision }
      }
      const saved = await patchContentFactoryCoverStyle(libraryId, style.id, body)
      const savedDraft = draftFromSavedStyle(saved)
      const revision = await createContentFactoryCoverStyleRevision(
        libraryId,
        style.id,
        userSaveRevisionBodyFromDraft(savedDraft)
      )
      return { saved, sourceStyle: style, revision }
    },
    onSuccess: ({ saved, sourceStyle, revision }) => {
      const savedDraft = draftFromSavedStyle(saved)
      liveLatestDraftRef.current[saved.id] = savedDraft
      setEditDrafts((prev) => {
        const next = { ...prev }
        delete next[sourceStyle.id]
        delete next[saved.id]
        return next
      })
      setDirtyBaselineByStyleId((prev) => ({
        ...prev,
        [saved.id]: {
          draft: savedDraft,
          exampleImageUrl: revision.example_image_url ?? saved.example_image_url ?? null,
          fromUserSave: true,
          userSaveRevisionId: revision.id,
        },
      }))
      setPendingReviewByStyleId((prev) => {
        const next = { ...prev }
        delete next[saved.id]
        delete next[sourceStyle.id]
        return next
      })
      baselineCommittedStyleIdRef.current = saved.id
      rememberBaselineSyncKey(saved.id, revision.id)
      lastSyncedUserSaveIdRef.current = revision.id
      if (sourceStyle.source === "builtin") {
        setDetailStyleId(saved.id)
        toast.success(`已 Fork 并保存为「${saved.label}」`)
      } else {
        toast.success("已保存修改")
      }
      setActiveRevisionId(null)
      setRevisionPreviewUrl(revision.example_image_url ?? saved.example_image_url ?? null)
      invalidate()
      void queryClient.invalidateQueries({
        queryKey: ["cover-styles", saved.id, "revisions"],
      })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const discardEditsMutation = useMutation({
    mutationFn: async (style: ContentFactoryCoverStyle) => {
      const baseline = dirtyBaselineByStyleId[style.id]
      if (!baseline) {
        throw new Error("无法确定回退基准")
      }
      return { style, baseline }
    },
    onSuccess: ({ style, baseline }) => {
      liveLatestDraftRef.current[style.id] = { ...baseline.draft }
      setEditDrafts((prev) => {
        const next = { ...prev }
        delete next[style.id]
        return next
      })
      rememberBaselineSyncKey(
        style.id,
        baseline.fromUserSave ? (baseline.userSaveRevisionId ?? null) : null
      )
      baselineCommittedStyleIdRef.current = null
      setPendingReviewByStyleId((prev) => {
        const next = { ...prev }
        delete next[style.id]
        return next
      })
      setActiveRevisionId(null)
      setRevisionPreviewUrl(baseline.exampleImageUrl)
      setDetailImageView("example")
      if (baseline.exampleImageUrl) {
        setStyleExampleOverride((prev) => ({
          ...prev,
          [style.id]: baseline.exampleImageUrl!,
        }))
      } else {
        setStyleExampleOverride((prev) => {
          const next = { ...prev }
          delete next[style.id]
          return next
        })
      }
      toast.success(
        baseline.fromUserSave
          ? "已放弃修改，回退到上次保存"
          : "已回退到已保存版本"
      )
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const detailPreviewing =
    detailStyle !== null &&
    previewMutation.isPending &&
    previewMutation.variables?.styleId === detailStyle.id

  const startForkStyle = (style: ContentFactoryCoverStyle) => {
    setForkSourceId(style.id)
    setForkLabel(`${style.label}（副本）`)
    setMainTab("create")
    setCreateTab("fork")
  }

  const requestDeleteStyle = (style: ContentFactoryCoverStyle) => {
    setDeleteStyleTarget(style)
    setDeleteStyleOpen(true)
  }

  const renderStyleListCard = (style: ContentFactoryCoverStyle) => {
    const previewingThisStyle =
      previewMutation.isPending && previewMutation.variables?.styleId === style.id
    const cardExampleUrl = getStyleCardExampleUrl(style)

    return (
      <ContextMenu key={style.id}>
        <ContextMenuTrigger asChild>
          <li className="border-border flex flex-col overflow-hidden rounded-lg border bg-card">
            <button
              type="button"
              className={cn(
                "hover:bg-muted/40 flex flex-col text-left transition-colors",
                style.hidden && "opacity-60"
              )}
              onDoubleClick={() => openStyleDetail(style.id)}
            >
              <div className="bg-muted/30 relative aspect-[3/4] max-h-52 w-full overflow-hidden">
                {cardExampleUrl ? (
                  <img
                    key={cardExampleUrl}
                    src={cardExampleUrl}
                    alt={`${style.label} 示例图`}
                    title="双击查看详情"
                    className="size-full cursor-zoom-in object-contain object-center"
                    onDoubleClick={(e) => {
                      e.stopPropagation()
                      openStyleDetail(style.id)
                    }}
                  />
                ) : (
                  <div className="text-muted-foreground flex size-full items-center justify-center text-xs">
                    无示例图 · 双击查看详情
                  </div>
                )}
              </div>
              <div className="flex items-start justify-between gap-2 p-3">
                <div>
                  <p className="text-sm font-medium">{style.label}</p>
                  <p className="text-muted-foreground mt-0.5 font-mono text-[10px]">{style.id}</p>
                </div>
                <span className="bg-muted text-muted-foreground shrink-0 rounded px-1.5 py-0.5 text-[10px]">
                  {style.hidden ? "已隐藏" : sourceLabel(style.source)}
                </span>
              </div>
            </button>
          </li>
        </ContextMenuTrigger>
        <ContextMenuContent className="w-48">
          <ContextMenuItem onSelect={() => openStyleDetail(style.id)}>
            <Eye className="mr-2 size-3.5" aria-hidden />
            查看详情
          </ContextMenuItem>
          <ContextMenuItem
            onSelect={() => {
              pinToFront(style.id)
              toast.success(`「${style.label}」已置于最前`)
            }}
          >
            <ArrowUpToLine className="mr-2 size-3.5" aria-hidden />
            置于最前
          </ContextMenuItem>
          <ContextMenuSeparator />
          <ContextMenuItem onSelect={() => startForkStyle(style)}>
            <Copy className="mr-2 size-3.5" aria-hidden />
            Fork
          </ContextMenuItem>
          <ContextMenuItem
            disabled={!imageReady || previewMutation.isPending}
            onSelect={() => previewMutation.mutate({ styleId: style.id })}
          >
            {previewingThisStyle ? (
              <Loader2 className="mr-2 size-3.5 animate-spin" aria-hidden />
            ) : (
              <RefreshCw className="mr-2 size-3.5" aria-hidden />
            )}
            生成示例图
          </ContextMenuItem>
          {!style.hidden ? (
            <ContextMenuItem
              disabled={hideStyleMutation.isPending}
              onSelect={() => hideStyleMutation.mutate({ styleId: style.id, hidden: true })}
            >
              <EyeOff className="mr-2 size-3.5" aria-hidden />
              隐藏
            </ContextMenuItem>
          ) : (
            <ContextMenuItem
              disabled={hideStyleMutation.isPending}
              onSelect={() => hideStyleMutation.mutate({ styleId: style.id, hidden: false })}
            >
              <Eye className="mr-2 size-3.5" aria-hidden />
              取消隐藏
            </ContextMenuItem>
          )}
          {style.is_deletable ? (
            <>
              <ContextMenuSeparator />
              <ContextMenuItem
                className="text-destructive focus:text-destructive"
                disabled={deleteMutation.isPending}
                onSelect={() => requestDeleteStyle(style)}
              >
                <Trash2 className="mr-2 size-3.5" aria-hidden />
                删除
              </ContextMenuItem>
            </>
          ) : null}
        </ContextMenuContent>
      </ContextMenu>
    )
  }

  const forkOptions = useMemo(
    () => styles.filter((s) => s.id !== "native-readme"),
    [styles]
  )

  const patchPanelDraft = (
    styleId: string,
    patch: Partial<ContentFactoryCoverStyle>
  ) => {
    if (!isOnWritableLatest && activeRevisionId !== null) {
      setRevisionDraftCache((prev) => ({
        ...prev,
        [activeRevisionId]: { ...prev[activeRevisionId], ...patch },
      }))
      return
    }
    liveLatestDraftRef.current[styleId] = {
      ...liveLatestDraftRef.current[styleId],
      ...patch,
    }
    setEditDrafts((prev) => ({
      ...prev,
      [styleId]: { ...prev[styleId], ...patch },
    }))
  }

  const setEditValue = (styleId: string, field: string, value: string) => {
    patchPanelDraft(styleId, { [field]: value })
  }

  const setEditDesignAnalysis = (styleId: string, value: CoverStyleDesignAnalysis) => {
    patchPanelDraft(styleId, { design_analysis: value })
  }

  const revertFieldMutation = useMutation({
    mutationFn: async ({
      styleId,
      fieldKey,
    }: {
      styleId: string
      fieldKey: ContentFactoryCoverStyleDraftField
    }) => {
      const baseline = dirtyBaselineByStyleId[styleId]?.draft
      if (!baseline) {
        throw new Error("无法确定回退基准")
      }
      return { styleId, fieldKey, baseline }
    },
    onSuccess: ({ styleId, fieldKey, baseline }) => {
      let patch: Partial<ContentFactoryCoverStyle>
      if (fieldKey === "design_analysis") {
        patch = { design_analysis: baseline.design_analysis }
      } else if (fieldKey === "style_report") {
        patch = { style_report: baseline.style_report }
      } else {
        patch = { [fieldKey]: baseline[fieldKey] }
      }
      patchPanelDraft(styleId, patch)
      setPendingReviewByStyleId((prev) => ({
        ...prev,
        [styleId]: (prev[styleId] ?? []).filter((key) => key !== fieldKey),
      }))
      liveLatestDraftRef.current[styleId] = {
        ...liveLatestDraftRef.current[styleId],
        ...patch,
      }
      toast.success("已撤销此项修改")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const keepReviewField = useCallback((styleId: string, fieldKey: ContentFactoryCoverStyleDraftField) => {
    setPendingReviewByStyleId((prev) => ({
      ...prev,
      [styleId]: (prev[styleId] ?? []).filter((key) => key !== fieldKey),
    }))
  }, [])

  const revertReviewField = useCallback(
    (styleId: string, fieldKey: ContentFactoryCoverStyleDraftField) => {
      revertFieldMutation.mutate({ styleId, fieldKey })
    },
    [revertFieldMutation]
  )

  const handleAgentStyleUpdated = useCallback(
    (style: ContentFactoryCoverStyle, _reply: string, _toolsApplied: number) => {
      const nextDraft: Partial<ContentFactoryCoverStyle> = {
        label: style.label,
        prompt_prefix: style.prompt_prefix,
        prompt_template: style.prompt_template,
        negative_prompt: style.negative_prompt,
        style_report: style.style_report,
        design_analysis: style.design_analysis,
        color_tokens: style.color_tokens,
        font_tokens: style.font_tokens,
      }
      liveLatestDraftRef.current[style.id] = {
        ...liveLatestDraftRef.current[style.id],
        ...nextDraft,
      }
      setEditDrafts((prev) => ({
        ...prev,
        [style.id]: {
          ...prev[style.id],
          ...nextDraft,
        },
      }))
      const baselineDraft =
        dirtyBaselineByStyleId[style.id]?.draft ?? draftFromSavedStyle(style)
      const diff = diffStyleAgainstBaseline(
        draftFromSavedStyle(style),
        baselineDraft
      )
      setPendingReviewByStyleId((prev) => ({
        ...prev,
        [style.id]: diff.topLevelKeys,
      }))
      setActiveRevisionId(null)
      setRevisionPreviewUrl(null)
      void queryClient.invalidateQueries({
        queryKey: ["cover-styles", style.id, "revisions"],
      })
      clearRevisionDetailCache(style.id)
    },
    [dirtyBaselineByStyleId, queryClient]
  )

  const handleSelectLatest = useCallback(() => {
    if (!detailStyle || activeRevisionId === null) {
      return
    }
    const draft = liveLatestDraftRef.current[detailStyle.id]
    if (!draft) {
      return
    }
    setActiveRevisionId(null)
    setRevisionPreviewUrl(null)
    setDetailImageView("example")
    setStyleExampleOverride((prev) => {
      const next = { ...prev }
      delete next[detailStyle.id]
      return next
    })
    setEditDrafts((prev) => ({
      ...prev,
      [detailStyle.id]: {
        ...prev[detailStyle.id],
        ...draft,
      },
    }))
  }, [activeRevisionId, detailStyle])

  const handleSelectRevision = useCallback(
    async (revisionId: number) => {
      if (!detailStyle) {
        return
      }
      try {
        const rev = await fetchContentFactoryCoverStyleRevision(
          libraryId,
          detailStyle.id,
          revisionId
        )
        const draft = revisionDraftFromRead(rev)
        setRevisionDraftCache((prev) => ({ ...prev, [revisionId]: draft }))
        setActiveRevisionId(revisionId)
        setRevisionPreviewUrl(rev.example_image_url ?? null)
        setDetailImageView("example")
        const exampleUrl = rev.example_image_url ?? detailStyle.example_image_url
        if (exampleUrl) {
          setStyleExampleOverride((prev) => ({
            ...prev,
            [detailStyle.id]: exampleUrl,
          }))
        }
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "无法加载版本")
      }
    },
    [detailStyle, libraryId]
  )

  handleSelectRevisionRef.current = handleSelectRevision

  const handleDeleteRevision = useCallback(
    async (revisionId: number) => {
      if (!detailStyle) {
        return
      }
      const wasViewingDeleted = activeRevisionId === revisionId

      try {
        await deleteContentFactoryCoverStyleRevision(
          libraryId,
          detailStyle.id,
          revisionId
        )
        setRevisionDraftCache((prev) => {
          const next = { ...prev }
          delete next[revisionId]
          return next
        })

        const nearest = nearestRevisionAfterDelete(styleRevisions, revisionId)

        await queryClient.invalidateQueries({
          queryKey: ["cover-styles", detailStyle.id, "revisions"],
        })

        if (wasViewingDeleted) {
          if (nearest) {
            await handleSelectRevision(nearest.id)
          } else {
            handleSelectLatest()
          }
        }

        toast.success("已删除版本")
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "无法删除版本")
      }
    },
    [
      activeRevisionId,
      detailStyle,
      handleSelectLatest,
      handleSelectRevision,
      libraryId,
      queryClient,
      styleRevisions,
    ]
  )

  const saveEdits = (style: ContentFactoryCoverStyle) => {
    saveEditsMutation.mutate(style)
  }

  const discardEdits = (style: ContentFactoryCoverStyle) => {
    discardEditsMutation.mutate(style)
  }

  const detailHasUnsavedEdits = useMemo(() => {
    if (!detailStyle || !isOnWritableLatest) {
      return false
    }
    const display = panelStyle ?? detailStyle
    const dirtyBaseline = dirtyBaselineByStyleId[detailStyle.id]
    const baselineStyle = dirtyBaseline
      ? ({ ...detailStyle, ...dirtyBaseline.draft } as ContentFactoryCoverStyle)
      : detailStyle
    return coverStyleDraftDiffersFromSaved(baselineStyle, draftFromSavedStyle(display))
  }, [detailStyle, dirtyBaselineByStyleId, isOnWritableLatest, panelStyle])

  const closeDetailDialog = useCallback(() => {
    setDetailStyleId(null)
    setActiveRevisionId(null)
    setRevisionPreviewUrl(null)
    setAgentConversationId(undefined)
    setLeaveConfirmOpen(false)
    pendingCloseRef.current = false
  }, [])

  const renderStyleDetailPanel = (style: ContentFactoryCoverStyle) => {
    const display = panelStyle ?? style
    const dirtyBaseline = dirtyBaselineByStyleId[style.id]
    const baselineStyle = dirtyBaseline
      ? ({ ...style, ...dirtyBaseline.draft } as ContentFactoryCoverStyle)
      : style
    const fieldDiff = diffStyleAgainstBaseline(
      draftFromSavedStyle(display),
      dirtyBaseline?.draft ?? draftFromSavedStyle(style)
    )
    const pendingReview = new Set(pendingReviewByStyleId[style.id] ?? [])
    const isHistoryReadOnly = !isOnWritableLatest
    const hasEdits =
      isOnWritableLatest &&
      coverStyleDraftDiffersFromSaved(baselineStyle, draftFromSavedStyle(display))
    const hasPendingReview = pendingReview.size > 0
    const hasManualEditsOnly = hasEdits && !hasPendingReview
    const savingEdits = saveEditsMutation.isPending
    const styleReport = normalizeEscapedNewlines(display.style_report ?? "")
    const panelRevisionKey = isOnWritableLatest ? "live" : String(activeRevisionId)
    const reviewDisabled =
      isHistoryReadOnly || revertFieldMutation.isPending || savingEdits

    const fieldHighlighted = (field: ContentFactoryCoverStyleDraftField | PromptField) =>
      fieldDiff.topLevelKeys.includes(field as ContentFactoryCoverStyleDraftField)

    const fieldPending = (field: ContentFactoryCoverStyleDraftField | PromptField) =>
      pendingReview.has(field as ContentFactoryCoverStyleDraftField)

    return (
      <div className="relative flex min-h-0 flex-1 flex-col overflow-hidden">
        {hasEdits ? (
          <div
            className="pointer-events-none absolute inset-x-0 top-0 z-10 px-3 pt-2"
            role="status"
            aria-live="polite"
          >
            {detailEditBarExpanded ? (
              <div
                className={cn(
                  DETAIL_PANEL_FLOATING_BAR_CLASS,
                  "flex items-center justify-between gap-2"
                )}
              >
                <button
                  type="button"
                  className="text-muted-foreground hover:text-foreground flex min-w-0 flex-1 items-center gap-1 text-left text-[11px] transition-colors"
                  onClick={() => setDetailEditBarExpanded(false)}
                >
                  <ChevronUp className="size-3 shrink-0 opacity-70" aria-hidden />
                  <span className="truncate">
                    {hasPendingReview
                      ? "AI 待确认 · 请保留或撤销各字段修改"
                      : hasManualEditsOnly
                        ? "手改未保存"
                        : "有未确认修改"}
                  </span>
                </button>
                <div className="flex shrink-0 items-center gap-1.5">
                  <button
                    type="button"
                    className="text-muted-foreground hover:text-foreground disabled:opacity-50 text-[11px] transition-colors"
                    disabled={savingEdits || discardEditsMutation.isPending}
                    onClick={() => discardEdits(style)}
                  >
                    {discardEditsMutation.isPending ? "回退中…" : "放弃修改"}
                  </button>
                  <Button
                    type="button"
                    size="sm"
                    className="h-6 rounded-md px-2.5 text-[11px]"
                    disabled={savingEdits || discardEditsMutation.isPending}
                    onClick={() => saveEdits(style)}
                  >
                    {savingEdits ? (
                      <Loader2 className="mr-1 size-3 animate-spin" />
                    ) : null}
                    {style.source === "builtin" ? "Fork 并保存" : "保存修改"}
                  </Button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                className={cn(
                  DETAIL_PANEL_FLOATING_BAR_CLASS,
                  "text-muted-foreground hover:text-foreground pointer-events-auto flex w-full items-center justify-between gap-2 text-[11px] transition-colors"
                )}
                onClick={() => setDetailEditBarExpanded(true)}
              >
                <span className="truncate">
                  {hasPendingReview
                    ? `AI 待确认（${pendingReview.size} 项）· 点此展开全局操作`
                    : hasManualEditsOnly
                      ? "手改未保存 · 点此展开"
                      : "有未确认修改 · 点此展开"}
                </span>
                <ChevronDown className="size-3 shrink-0 opacity-70" aria-hidden />
              </button>
            )}
          </div>
        ) : null}
        {isHistoryReadOnly ? (
          <div
            className="pointer-events-none absolute inset-x-0 top-0 z-10 px-3 pt-2"
            role="status"
          >
            <p
              className={cn(
                DETAIL_PANEL_FLOATING_BAR_CLASS,
                "text-muted-foreground border-dashed text-[11px]"
              )}
            >
              查看历史中，点击版本轨最后一个节点继续修改
            </p>
          </div>
        ) : null}
        <TooltipProvider delayDuration={200}>
        <div
          key={`${style.id}-${panelRevisionKey}`}
          className={cn(
            "main-auto-scrollbar min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain p-4",
            detailScroll.scrollbarVisible && "main-auto-scrollbar--visible",
            hasEdits && detailEditBarExpanded && "pt-12",
            hasEdits && !detailEditBarExpanded && "pt-9"
          )}
          onScroll={detailScroll.onScroll}
        >
          <CoverStyleReviewTextField
            label="风格说明"
            value={styleReport}
            mode="paragraph"
            segmentDiff={fieldDiff.styleReportDiff}
            highlighted={fieldHighlighted("style_report")}
            pendingReview={fieldPending("style_report")}
            readOnly={isHistoryReadOnly}
            reviewDisabled={reviewDisabled}
            textareaClassName={STYLE_DETAIL_TEXTAREA_CLASS}
            onChange={(value) => setEditValue(style.id, "style_report", value)}
            onKeep={() => keepReviewField(style.id, "style_report")}
            onRevert={() => revertReviewField(style.id, "style_report")}
          />
          <CoverStyleDesignAnalysisEditor
            key={`da-${panelRevisionKey}`}
            analysis={normalizeCoverStyleDesignAnalysis(display.design_analysis)}
            baselineAnalysis={normalizeCoverStyleDesignAnalysis(baselineStyle.design_analysis)}
            onChange={(value) => setEditDesignAnalysis(style.id, value)}
            readOnly={isHistoryReadOnly}
            highlightRowKeys={fieldDiff.designAnalysisRowKeys}
            highlighted={fieldHighlighted("design_analysis")}
            pendingReview={fieldPending("design_analysis")}
            reviewDisabled={reviewDisabled}
            onKeep={() => keepReviewField(style.id, "design_analysis")}
            onRevert={() => revertReviewField(style.id, "design_analysis")}
          />
          {PROMPT_FIELD_ORDER.map((field) =>
            field === "prompt_template" ? (
              <CoverStyleReviewTextField
                key={`${field}-${panelRevisionKey}`}
                label={PROMPT_FIELD_LABELS[field]}
                value={normalizeEscapedNewlines((display[field] as string | undefined) ?? "")}
                mode="section"
                segmentDiff={fieldDiff.promptTemplateDiff}
                highlighted={fieldHighlighted(field)}
                pendingReview={fieldPending(field)}
                readOnly={isHistoryReadOnly}
                reviewDisabled={reviewDisabled}
                textareaClassName={STYLE_DETAIL_TEXTAREA_CLASS}
                onChange={(value) => setEditValue(style.id, field, value)}
                onKeep={() => keepReviewField(style.id, field)}
                onRevert={() => revertReviewField(style.id, field)}
              />
            ) : (
              <CoverStyleFieldReviewChrome
                key={`${field}-${panelRevisionKey}`}
                highlighted={fieldHighlighted(field)}
                pendingReview={fieldPending(field)}
                onKeep={() => keepReviewField(style.id, field)}
                onRevert={() => revertReviewField(style.id, field)}
                disabled={reviewDisabled}
              >
                {renderPromptField(
                  field,
                  (display[field] as string | undefined) ?? "",
                  (value) => setEditValue(style.id, field, value),
                  `${field}-${panelRevisionKey}`,
                  isHistoryReadOnly
                )}
              </CoverStyleFieldReviewChrome>
            )
          )}
        </div>
        </TooltipProvider>
      </div>
    )
  }

  return (
    <>
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className={STYLE_LIBRARY_DIALOG_CLASS}>
        <DialogHeader className="border-border shrink-0 border-b px-6 py-4">
          <DialogTitle>风格库</DialogTitle>
          <DialogDescription>
            全库共享一份 AI 风格：陈列示例图与 prompt，支持 AI 生成、手工创建与 Fork；任意资料库的内容工厂共用。
          </DialogDescription>
        </DialogHeader>

        <Tabs
          value={mainTab}
          onValueChange={(v) => setMainTab(v as "list" | "create")}
          className="flex min-h-0 flex-1 flex-col"
        >
          <div className="border-border shrink-0 border-b px-6 pt-2">
            <TabsList className="h-9">
              <TabsTrigger value="list" className="text-xs">
                全部风格
              </TabsTrigger>
              <TabsTrigger value="create" className="gap-1 text-xs">
                <Plus className="size-3.5" aria-hidden />
                新增
              </TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="list" className="mt-0 min-h-0 flex-1 overflow-y-auto p-4">
            <div className="mb-3 flex items-center justify-end">
              <Button
                type="button"
                variant={showHiddenStyles ? "secondary" : "outline"}
                size="sm"
                className="h-7 gap-1.5 text-xs"
                onClick={() => setShowHiddenStyles((v) => !v)}
              >
                <EyeOff className="size-3.5" aria-hidden />
                {showHiddenStyles ? "隐藏已隐藏项" : "显示已隐藏"}
              </Button>
            </div>
            {stylesQuery.isLoading ? (
              <div className="text-muted-foreground flex items-center justify-center gap-2 py-12 text-sm">
                <Loader2 className="size-4 animate-spin" aria-hidden />
                加载风格…
              </div>
            ) : styles.length === 0 ? (
              <p className="text-muted-foreground py-12 text-center text-sm">暂无风格</p>
            ) : (
              <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {sortedStyles.map((style) => renderStyleListCard(style))}
              </ul>
            )}
          </TabsContent>

          <TabsContent value="create" className="mt-0 flex min-h-0 flex-1 flex-col overflow-hidden p-4">
            <Tabs
              value={createTab}
              onValueChange={(v) => setCreateTab(v as typeof createTab)}
              className="flex min-h-0 flex-1 flex-col"
            >
              <TabsList className="mb-4 h-8 shrink-0">
                <TabsTrigger value="ai" className="text-xs">
                  AI 生成
                </TabsTrigger>
                <TabsTrigger value="manual" className="text-xs">
                  手工创建
                </TabsTrigger>
                <TabsTrigger value="fork" className="text-xs">
                  Fork
                </TabsTrigger>
              </TabsList>

              <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
              <TabsContent
                value="ai"
                className="mt-0 flex min-h-0 flex-1 flex-col gap-3 data-[state=inactive]:hidden"
              >
                {!coverStyleReady ? (
                  <p className="text-muted-foreground shrink-0 text-xs">
                    请先在{" "}
                    <Link
                      to="/settings/ai"
                      className="text-primary underline-offset-2 hover:underline"
                    >
                      AI 工作室
                    </Link>{" "}
                    配置「封面风格生成」场景。
                  </p>
                ) : null}
                <div className="border-border flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border md:flex-row">
                  <div className="bg-muted/40 flex min-h-[220px] flex-1 flex-col p-4 md:min-h-0 md:basis-[40%]">
                    {!coverStyleVisionReady ? (
                      <p className="text-muted-foreground mb-2 shrink-0 text-[10px] leading-relaxed">
                        {coverStyleBinding ? (
                          <>
                            当前绑定{" "}
                            <span className="text-foreground font-medium">
                              {coverStyleBinding.model}
                            </span>
                            ，不支持参考图。请改用 MiniMax-M3 等视觉模型。
                          </>
                        ) : (
                          <>上传参考图需 vision 模型。</>
                        )}{" "}
                        <Link to="/settings/ai" className="text-primary underline-offset-2 hover:underline">
                          设置 → AI
                        </Link>
                      </p>
                    ) : null}
                    <div
                      className={cn(
                        "relative flex min-h-0 flex-1 flex-col items-center justify-center overflow-hidden rounded-md",
                        !coverStyleVisionReady && !referencePreviewUrl && "pointer-events-none opacity-50"
                      )}
                    >
                      {referencePreviewUrl ? (
                        <>
                          <img
                            src={referencePreviewUrl}
                            alt="灵感参考图"
                            className={cn(
                              "max-h-full w-full object-contain object-center transition-opacity",
                              isAiParsing && "animate-pulse opacity-70"
                            )}
                          />
                          <Button
                            type="button"
                            variant="secondary"
                            size="icon"
                            className="absolute top-1 right-1 size-7"
                            onClick={clearReference}
                            disabled={
                              referenceUploadMutation.isPending ||
                              isAiParsing ||
                              isAiSaving
                            }
                          >
                            <X className="size-3.5" />
                          </Button>
                        </>
                      ) : (
                        <label className="border-border text-muted-foreground flex size-full cursor-pointer flex-col items-center justify-center gap-2 rounded-md border border-dashed p-4 text-center text-xs">
                          {referenceUploadMutation.isPending ? (
                            <Loader2 className="size-6 animate-spin" />
                          ) : (
                            <ImagePlus className="size-6" aria-hidden />
                          )}
                          <span>点击上传灵感参考图</span>
                          <span className="text-[10px]">PNG / JPEG / WebP，≤4MB</span>
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/webp"
                            className="sr-only"
                            disabled={
                              !coverStyleVisionReady ||
                              referenceUploadMutation.isPending ||
                              isAiParsing
                            }
                            onChange={(e) => {
                              handleReferenceFile(e.target.files?.[0])
                              e.target.value = ""
                            }}
                          />
                        </label>
                      )}
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        className="absolute right-2 bottom-2 z-10 h-8 gap-1.5 px-2.5 text-xs shadow-md"
                        disabled={!canParseAiStyle || isAiParsing || isAiSaving}
                        onClick={() => void runAiParse()}
                      >
                        {isAiParsing ? (
                          <Loader2 className="size-3.5 animate-spin" />
                        ) : (
                          <Wand2 className="size-3.5" />
                        )}
                        {isAiParsing ? "解析中…" : "解析风格"}
                      </Button>
                    </div>
                  </div>
                  <div className="border-border flex min-h-0 flex-1 flex-col md:basis-[60%] md:border-l">
                    <div className="main-auto-scrollbar min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
                      {isAiParsing ? (
                        <>
                          <Skeleton className="h-14 w-full" />
                          {PROMPT_FIELD_ORDER.map((field) => (
                            <div key={field}>
                              <Skeleton className="mb-1.5 h-3 w-16" />
                              <Skeleton
                                className={cn(
                                  "w-full",
                                  CAPSULE_PROMPT_FIELDS.has(field) ? "h-16" : "h-20"
                                )}
                              />
                            </div>
                          ))}
                        </>
                      ) : aiParseDraft ? (
                        <>
                          {aiParseDraft.style_report ? (
                            <p className="text-muted-foreground text-xs leading-relaxed">
                              {aiParseDraft.style_report}
                            </p>
                          ) : null}
                          <CoverStyleDesignAnalysisEditor
                            analysis={aiParseDraft.design_analysis}
                            onChange={(value) => setAiParseField("design_analysis", value)}
                          />
                          <div>
                            <Label htmlFor="ai-parse-name" className="text-sm font-medium">
                              风格名称
                            </Label>
                            <Input
                              id="ai-parse-name"
                              className="mt-1.5 h-8 text-sm"
                              value={aiParseDraft.name}
                              onChange={(e) => setAiParseField("name", e.target.value)}
                            />
                          </div>
                          {PROMPT_FIELD_ORDER.map((field) =>
                            renderPromptField(field, aiParseDraft[field], (value) =>
                              setAiParseField(field, value)
                            )
                          )}
                        </>
                      ) : (
                        <p className="text-muted-foreground py-8 text-center text-xs leading-relaxed">
                          上传参考图后点击右下角「解析风格」，AI 将在此展示配色、构图与 prompt 分析结果。
                        </p>
                      )}
                    </div>
                  </div>
                </div>
                <div className="border-border shrink-0 space-y-3 border-t pt-3">
                  {!imageReady ? (
                    <p className="text-muted-foreground text-[10px]">
                      未配置「推荐配图」时将跳过示例图生成，可稍后在列表中补生成。
                    </p>
                  ) : null}
                  <div className="flex items-center justify-end gap-3">
                    {aiSaveSteps.length > 0
                      ? (() => {
                          const activeIdx = aiSaveSteps.findIndex((s) => s.status === "active")
                          const errorIdx = aiSaveSteps.findIndex((s) => s.status === "error")
                          const doneCount = aiSaveSteps.filter((s) =>
                            s.status === "done" || s.status === "skipped"
                          ).length
                          const displayIdx =
                            activeIdx >= 0
                              ? activeIdx
                              : errorIdx >= 0
                                ? errorIdx
                                : Math.min(doneCount, aiSaveSteps.length - 1)
                          const step = aiSaveSteps[displayIdx]!
                          return (
                            <p
                              className={cn(
                                "flex max-w-[min(420px,55vw)] items-center gap-1.5 text-xs leading-snug",
                                step.status === "error"
                                  ? "text-destructive"
                                  : step.status === "active"
                                    ? "text-foreground"
                                    : "text-muted-foreground"
                              )}
                              aria-live="polite"
                            >
                              <span className="shrink-0 tabular-nums">
                                {displayIdx + 1}/{aiSaveSteps.length}
                              </span>
                              <span className="min-w-0 truncate">{step.label}</span>
                              {step.status === "active" ? (
                                <Loader2 className="size-3 shrink-0 animate-spin" />
                              ) : null}
                            </p>
                          )
                        })()
                      : null}
                    <Button
                      type="button"
                      className="shrink-0"
                      disabled={
                        !aiParseDraft?.name.trim() ||
                        !aiParseDraft?.prompt_prefix.trim() ||
                        !aiParseDraft?.prompt_template.trim() ||
                        isAiSaving ||
                        isAiParsing
                      }
                      onClick={() => void handleAiSave()}
                    >
                      {isAiSaving ? (
                        <Loader2 className="mr-1.5 size-4 animate-spin" />
                      ) : (
                        <Plus className="mr-1.5 size-4" />
                      )}
                      保存风格
                    </Button>
                  </div>
                </div>
              </TabsContent>

              <TabsContent
                value="manual"
                className="mt-0 min-h-0 flex-1 overflow-y-auto data-[state=inactive]:hidden"
              >
                <div className="space-y-3">
                <div>
                  <Label htmlFor="manual-label">风格名称</Label>
                  <Input
                    id="manual-label"
                    className="mt-1.5"
                    value={manualForm.label}
                    onChange={(e) =>
                      setManualForm((f) => ({ ...f, label: e.target.value }))
                    }
                  />
                </div>
                {(["prompt_prefix", "prompt_template", "negative_prompt"] as const).map(
                  (field) => (
                    <div key={field}>
                      <Label htmlFor={`manual-${field}`}>{field}</Label>
                      <Textarea
                        id={`manual-${field}`}
                        className="mt-1.5 min-h-[72px] font-mono text-xs"
                        value={manualForm[field]}
                        onChange={(e) =>
                          setManualForm((f) => ({ ...f, [field]: e.target.value }))
                        }
                      />
                    </div>
                  )
                )}
                <Button
                  type="button"
                  disabled={
                    !manualForm.label.trim() ||
                    !manualForm.prompt_prefix.trim() ||
                    !manualForm.prompt_template.trim() ||
                    manualCreateMutation.isPending
                  }
                  onClick={() => manualCreateMutation.mutate()}
                >
                  {manualCreateMutation.isPending ? (
                    <Loader2 className="mr-1.5 size-4 animate-spin" />
                  ) : (
                    <Plus className="mr-1.5 size-4" />
                  )}
                  保存风格
                </Button>
                </div>
              </TabsContent>

              <TabsContent
                value="fork"
                className="mt-0 min-h-0 flex-1 overflow-y-auto data-[state=inactive]:hidden"
              >
                <div className="space-y-3">
                <div>
                  <Label htmlFor="fork-source">源风格</Label>
                  <select
                    id="fork-source"
                    className="border-input bg-background mt-1.5 flex h-9 w-full rounded-md border px-2 text-sm"
                    value={forkSourceId}
                    onChange={(e) => setForkSourceId(e.target.value)}
                  >
                    <option value="">请选择</option>
                    {forkOptions.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <Label htmlFor="fork-label">新名称（可选）</Label>
                  <Input
                    id="fork-label"
                    className="mt-1.5"
                    value={forkLabel}
                    onChange={(e) => setForkLabel(e.target.value)}
                  />
                </div>
                <label className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={forkHideSource}
                    onChange={(e) => setForkHideSource(e.target.checked)}
                  />
                  Fork 内置风格时隐藏原内置项
                </label>
                <Button
                  type="button"
                  disabled={!forkSourceId || forkMutation.isPending}
                  onClick={() => forkMutation.mutate()}
                >
                  {forkMutation.isPending ? (
                    <Loader2 className="mr-1.5 size-4 animate-spin" />
                  ) : (
                    <Copy className="mr-1.5 size-4" />
                  )}
                  Fork 并保存
                </Button>
                </div>
              </TabsContent>
              </div>
            </Tabs>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>

    <Dialog
      open={detailStyle !== null}
      onOpenChange={(next) => {
        if (next) {
          return
        }
        if (detailHasUnsavedEdits) {
          pendingCloseRef.current = true
          setLeaveConfirmOpen(true)
          return
        }
        closeDetailDialog()
      }}
    >
      <DialogContent className="flex max-h-[min(92vh,860px)] w-[min(96vw,72rem)] max-w-6xl flex-col gap-0 overflow-hidden p-0">
        {detailStyle ? (
          <div className="flex min-h-0 flex-1 flex-col md:flex-row">
            <div className="bg-muted/40 relative flex min-h-[240px] min-w-0 flex-1 flex-col overflow-hidden p-4 md:min-h-0 md:basis-[58%]">
              {detailShowImageToggle ? (
                <div
                  className="border-border bg-background/80 mb-3 flex shrink-0 gap-1 self-start rounded-md border p-0.5"
                  role="tablist"
                  aria-label="详情图片视图"
                >
                  <Button
                    type="button"
                    role="tab"
                    aria-selected={detailImageView === "reference"}
                    variant={detailImageView === "reference" ? "secondary" : "ghost"}
                    size="sm"
                    className="h-7 px-2.5 text-xs"
                    onClick={() => setDetailImageView("reference")}
                  >
                    灵感参考
                  </Button>
                  <Button
                    type="button"
                    role="tab"
                    aria-selected={detailImageView === "example"}
                    variant={detailImageView === "example" ? "secondary" : "ghost"}
                    size="sm"
                    className="h-7 px-2.5 text-xs"
                    onClick={() => setDetailImageView("example")}
                  >
                    风格示例
                  </Button>
                </div>
              ) : detailHasReference || detailHasExample || revisionPreviewUrl ? (
                <p className="text-muted-foreground mb-2 shrink-0 text-xs font-medium">
                  {detailHasReference && detailImageView === "reference"
                    ? "灵感参考"
                    : "风格示例"}
                </p>
              ) : null}
              <div className="relative flex min-h-0 flex-1 flex-row items-stretch gap-2 overflow-hidden">
                {styleRevisions.length > 0 ? (
                  <CoverStyleRevisionRail
                    items={styleRevisions}
                    activeRevisionId={activeRevisionId}
                    libraryId={libraryId}
                    styleId={detailStyle.id}
                    preSaveBaselineDraft={revisionRailPreSaveBaseline}
                    onSelect={(id) => void handleSelectRevision(id)}
                    onSelectLatest={() => handleSelectLatest()}
                    onDeleteRevision={(id) => void handleDeleteRevision(id)}
                  />
                ) : null}
                <div className="relative flex min-h-0 min-w-0 flex-1 items-center justify-center overflow-hidden">
                {detailImageView === "reference" && detailHasReference ? (
                  <img
                    key={detailStyle.reference_image_url}
                    src={detailStyle.reference_image_url!}
                    alt={`${detailStyle.label} 灵感参考图`}
                    className="max-h-full max-w-full object-contain object-center"
                  />
                ) : detailShowExamplePreview ? (
                  <img
                    key={detailExamplePreviewUrl}
                    src={detailExamplePreviewUrl!}
                    alt={`${detailStyle.label} 示例图`}
                    className={cn(
                      "max-h-full max-w-full object-contain object-center transition-opacity",
                      detailPreviewing && "opacity-35"
                    )}
                  />
                ) : !detailPreviewing ? (
                  <div className="text-muted-foreground flex flex-col items-center justify-center gap-2 text-sm">
                    <p>暂无示例图</p>
                    <p className="text-xs">点击右下角按钮生成示例图</p>
                  </div>
                ) : null}
                {detailPreviewing && detailImageView === "example" ? (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 px-4 text-center">
                    <Loader2 className="text-primary size-9 animate-spin" aria-hidden />
                    <p className="text-foreground text-sm font-medium">正在生成示例图…</p>
                    <p className="text-muted-foreground text-xs">AI 配图生成中，请稍候</p>
                  </div>
                ) : null}
                <Button
                  type="button"
                  size="icon"
                  variant="secondary"
                    className={cn(
                    "absolute bottom-3 right-3 z-10 size-11 rounded-full",
                    "border border-border/70 bg-background/90 text-muted-foreground shadow-md backdrop-blur-sm",
                    "transition-colors duration-200",
                    "hover:border-border hover:bg-muted hover:text-foreground",
                    "focus-visible:bg-muted focus-visible:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                    "disabled:hover:border-border/70 disabled:hover:bg-background/90 disabled:hover:text-muted-foreground"
                  )}
                  disabled={!imageReady || detailPreviewing}
                  title="生成示例图"
                  aria-label="生成示例图"
                  onClick={() => previewMutation.mutate({ styleId: detailStyle.id })}
                >
                  {detailPreviewing ? (
                    <Loader2 className="size-5 animate-spin" aria-hidden />
                  ) : (
                    <RefreshCw className="size-5" aria-hidden />
                  )}
                </Button>
                </div>
              </div>
            </div>
            <div className="border-border flex min-h-0 w-full flex-col border-t md:w-[42%] md:max-w-xl md:border-t-0 md:border-l">
              <div className="border-border shrink-0 space-y-1 border-b px-4 py-3">
                <DialogTitle className="text-base leading-snug">{detailStyle.label}</DialogTitle>
                <DialogDescription className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
                  <span className="font-mono">{detailStyle.id}</span>
                  <span aria-hidden>·</span>
                  <span>{sourceLabel(detailStyle.source)}</span>
                </DialogDescription>
              </div>
              <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
                {renderStyleDetailPanel(detailStyle)}
              </div>
              <CoverStyleAgentPanel
                libraryId={libraryId}
                styleId={detailStyle.id}
                enabled={
                  coverStyleReady &&
                  detailStyle.is_deletable !== false &&
                  isOnWritableLatest
                }
                conversationId={agentConversationId}
                panelHeight={agentPanelHeight}
                onPanelHeightChange={setAgentPanelHeight}
                onConversationId={setAgentConversationId}
                onStyleUpdated={handleAgentStyleUpdated}
              />
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>

    <AlertDialog
      open={deleteStyleOpen}
      onOpenChange={(nextOpen) => {
        setDeleteStyleOpen(nextOpen)
        if (!nextOpen) {
          setDeleteStyleTarget(null)
        }
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>删除风格？</AlertDialogTitle>
          <AlertDialogDescription>
            将永久删除「{deleteStyleTarget?.label ?? ""}」（{deleteStyleTarget?.id ?? ""}），此操作不可撤销。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={deleteMutation.isPending}>取消</AlertDialogCancel>
          <AlertDialogAction
            className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            disabled={deleteMutation.isPending || deleteStyleTarget == null}
            onClick={(e) => {
              e.preventDefault()
              if (deleteStyleTarget) {
                deleteMutation.mutate(deleteStyleTarget.id)
              }
            }}
          >
            {deleteMutation.isPending ? "删除中…" : "删除"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>

    <AlertDialog open={leaveConfirmOpen} onOpenChange={setLeaveConfirmOpen}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>有未保存的修改</AlertDialogTitle>
          <AlertDialogDescription>
            有未保存的修改，离开将丢失当前编辑（已保存里程碑不受影响）。
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel
            onClick={() => {
              pendingCloseRef.current = false
            }}
          >
            继续编辑
          </AlertDialogCancel>
          <AlertDialogAction
            onClick={(e) => {
              e.preventDefault()
              closeDetailDialog()
            }}
          >
            离开
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
    </>
  )
}
