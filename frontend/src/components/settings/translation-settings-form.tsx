import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { writeDiscoveryDescriptionTranslatePref } from "@/lib/discovery-translate-pref"
import {
  fetchTranslationSettings,
  postTranslationTest,
  putTranslationSettings,
  TRANSLATION_TARGET_LANG_LABELS,
} from "@/lib/settings-translation"
import { cn } from "@/lib/utils"

export function TranslationSettingsForm() {
  const queryClient = useQueryClient()
  const [targetLang, setTargetLang] = useState("zh-CN")
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null)

  const settingsQuery = useQuery({
    queryKey: ["settings", "translation"],
    queryFn: fetchTranslationSettings,
  })

  useEffect(() => {
    if (settingsQuery.data?.target_lang) {
      setTargetLang(settingsQuery.data.target_lang)
    }
  }, [settingsQuery.data?.target_lang])

  const saveMutation = useMutation({
    mutationFn: () => putTranslationSettings({ target_lang: targetLang }),
    onSuccess: async () => {
      setBanner({ type: "ok", text: "目标语言已保存。" })
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      setBanner({ type: "err", text: err.message })
    },
  })

  const autoTranslateMutation = useMutation({
    mutationFn: (enabled: boolean) => putTranslationSettings({ auto_translate_descriptions: enabled }),
    onSuccess: async (data) => {
      writeDiscoveryDescriptionTranslatePref(null)
      setBanner({
        type: "ok",
        text: data.auto_translate_descriptions
          ? "已开启：发现频道将自动翻译简介。"
          : "已关闭发现频道自动翻译。",
      })
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      setBanner({ type: "err", text: err.message })
    },
  })

  const testMutation = useMutation({
    mutationFn: postTranslationTest,
    onSuccess: (data) => {
      if (data.ok) {
        setBanner({
          type: "ok",
          text: data.sample
            ? `翻译通道可用。示例：Hello → ${data.sample}`
            : (data.message ?? "翻译通道可用"),
        })
      } else {
        setBanner({ type: "err", text: data.message ?? "翻译测试失败" })
      }
    },
    onError: (err: Error) => {
      setBanner({ type: "err", text: err.message })
    },
  })

  const supported =
    settingsQuery.data?.supported_target_langs ?? Object.keys(TRANSLATION_TARGET_LANG_LABELS)
  const dirty = settingsQuery.data ? targetLang !== settingsQuery.data.target_lang : false

  return (
    <div className="space-y-4">
      <p className="text-muted-foreground text-sm leading-relaxed">
        使用免费 Google 机器翻译通道（非官方 API，无需 Key）。译文会缓存到本地数据库，再次打开无需重新翻译。
      </p>

      {banner ? (
        <div
          role="status"
          className={cn(
            "rounded-lg border px-4 py-3 text-sm leading-relaxed",
            banner.type === "ok"
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-900 dark:text-emerald-100"
              : "border-destructive/40 bg-destructive/10 text-destructive"
          )}
        >
          {banner.text}
        </div>
      ) : null}

      <div className="grid gap-2">
        <Label htmlFor="translation-target-lang">目标语言</Label>
        <select
          id="translation-target-lang"
          value={targetLang}
          onChange={(e) => setTargetLang(e.target.value)}
          disabled={settingsQuery.isLoading || saveMutation.isPending}
          className="border-input bg-background focus-visible:ring-ring flex h-10 w-full rounded-md border px-3 text-sm focus-visible:ring-2 focus-visible:outline-none"
        >
          {supported.map((code) => (
            <option key={code} value={code}>
              {TRANSLATION_TARGET_LANG_LABELS[code] ?? code}
            </option>
          ))}
        </select>
        <p className="text-muted-foreground text-xs">
          Provider：{settingsQuery.data?.provider ?? "google"}（首版固定）
        </p>
      </div>

      <div className="flex items-start gap-3">
        <Checkbox
          id="translation-auto-descriptions"
          checked={settingsQuery.data?.auto_translate_descriptions ?? true}
          disabled={settingsQuery.isLoading || autoTranslateMutation.isPending}
          onCheckedChange={(checked) => autoTranslateMutation.mutate(checked === true)}
          className="mt-0.5"
        />
        <div className="grid gap-1">
          <Label htmlFor="translation-auto-descriptions">自动翻译发现频道简介</Label>
          <p className="text-muted-foreground text-xs">
            打开列表时自动翻译并默认显示译文；可随时在频道头部切换回原文。
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          disabled={!dirty || saveMutation.isPending || settingsQuery.isLoading}
          onClick={() => saveMutation.mutate()}
        >
          {saveMutation.isPending ? (
            <Loader2 className="mr-2 size-4 animate-spin" aria-hidden />
          ) : null}
          保存
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={testMutation.isPending || settingsQuery.isLoading}
          onClick={() => testMutation.mutate()}
        >
          {testMutation.isPending ? (
            <Loader2 className="mr-2 size-4 animate-spin" aria-hidden />
          ) : null}
          测试翻译
        </Button>
      </div>

      {settingsQuery.isError ? (
        <p className="text-destructive text-sm">
          {settingsQuery.error instanceof Error ? settingsQuery.error.message : "加载失败"}
        </p>
      ) : null}
    </div>
  )
}
