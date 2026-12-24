import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { useEffect, useState } from "react"
import { toast } from "sonner"

import { TranslationQuotaBoard } from "@/components/settings/translation-quota-board"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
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
  const [accessKeyId, setAccessKeyId] = useState("")
  const [secretAccessKey, setSecretAccessKey] = useState("")
  const [keysOpen, setKeysOpen] = useState(false)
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

  const saveLangMutation = useMutation({
    mutationFn: (lang: string) => putTranslationSettings({ target_lang: lang }),
    onSuccess: async () => {
      toast.success("目标语言已保存。")
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      if (settingsQuery.data?.target_lang) {
        setTargetLang(settingsQuery.data.target_lang)
      }
      toast.error(err.message)
    },
  })

  const saveKeysMutation = useMutation({
    mutationFn: () =>
      putTranslationSettings({
        volcengine_access_key_id: accessKeyId.trim(),
        volcengine_secret_access_key: secretAccessKey.trim(),
      }),
    onSuccess: async () => {
      setAccessKeyId("")
      setSecretAccessKey("")
      setKeysOpen(false)
      toast.success("火山引擎密钥已保存到本地。")
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      setBanner({ type: "err", text: err.message })
    },
  })

  const clearKeysMutation = useMutation({
    mutationFn: () => putTranslationSettings({ clear_volcengine_keys: true }),
    onSuccess: async () => {
      setAccessKeyId("")
      setSecretAccessKey("")
      setKeysOpen(false)
      toast.success("已清除火山引擎密钥，翻译改回免费 Google 通道。")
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
      toast.success(
        data.auto_translate_descriptions
          ? "已开启：发现频道将自动翻译简介。"
          : "已关闭发现频道自动翻译。"
      )
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      setBanner({ type: "err", text: err.message })
    },
  })

  const testMutation = useMutation({
    mutationFn: postTranslationTest,
    onSuccess: async (data) => {
      if (data.ok) {
        toast.success(
          data.sample
            ? `${data.message ?? "翻译通道可用"}。示例：Hello → ${data.sample}`
            : (data.message ?? "翻译通道可用")
        )
      } else {
        toast.error(data.message ?? "翻译测试失败")
      }
      await queryClient.invalidateQueries({ queryKey: ["settings", "translation"] })
    },
    onError: (err: Error) => {
      toast.error(err.message)
    },
  })

  const supported =
    settingsQuery.data?.supported_target_langs ?? Object.keys(TRANSLATION_TARGET_LANG_LABELS)
  const canSaveKeys = accessKeyId.trim().length > 0 && secretAccessKey.trim().length > 0
  const hasKeys = settingsQuery.data?.has_volcengine_keys ?? false
  const keysBusy = saveKeysMutation.isPending || clearKeysMutation.isPending

  return (
    <div className="space-y-4">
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

      <TranslationQuotaBoard
        quota={settingsQuery.data?.quota}
        hasVolcengineKeys={hasKeys}
        activeProvider={settingsQuery.data?.provider}
        channelAction={
          <Popover open={keysOpen} onOpenChange={setKeysOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                className="text-primary hover:text-primary/80 text-xs underline-offset-4 hover:underline"
              >
                配置火山引擎
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="z-[100] w-80 space-y-3">
              <div className="grid gap-2">
                <Label htmlFor="volcengine-access-key-id">火山引擎 AccessKey ID</Label>
                <Input
                  id="volcengine-access-key-id"
                  type="password"
                  autoComplete="off"
                  placeholder={
                    hasKeys
                      ? `已保存，末四位 ${settingsQuery.data?.volcengine_access_key_preview ?? "****"}`
                      : "AKLT…"
                  }
                  value={accessKeyId}
                  onChange={(e) => setAccessKeyId(e.target.value)}
                  disabled={settingsQuery.isLoading || keysBusy}
                />
                <Label htmlFor="volcengine-secret-access-key">Secret Access Key</Label>
                <Input
                  id="volcengine-secret-access-key"
                  type="password"
                  autoComplete="off"
                  placeholder={hasKeys ? "已保存，留空则不修改" : "密钥仅保存在本机"}
                  value={secretAccessKey}
                  onChange={(e) => setSecretAccessKey(e.target.value)}
                  disabled={settingsQuery.isLoading || keysBusy}
                />
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {hasKeys ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={keysBusy || settingsQuery.isLoading}
                    onClick={() => clearKeysMutation.mutate()}
                  >
                    清除密钥
                  </Button>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  disabled={!canSaveKeys || keysBusy || settingsQuery.isLoading}
                  onClick={() => saveKeysMutation.mutate()}
                >
                  {saveKeysMutation.isPending ? (
                    <Loader2 className="mr-2 size-4 animate-spin" aria-hidden />
                  ) : null}
                  保存密钥
                </Button>
              </div>
            </PopoverContent>
          </Popover>
        }
      />

      <div className="grid gap-2">
        <Label htmlFor="translation-target-lang">目标语言</Label>
        <select
          id="translation-target-lang"
          value={targetLang}
          onChange={(e) => {
            const next = e.target.value
            setTargetLang(next)
            if (next !== settingsQuery.data?.target_lang) {
              saveLangMutation.mutate(next)
            }
          }}
          disabled={settingsQuery.isLoading || saveLangMutation.isPending}
          className="border-input bg-background focus-visible:ring-ring flex h-10 w-full rounded-md border px-3 text-sm focus-visible:ring-2 focus-visible:outline-none"
        >
          {supported.map((code) => (
            <option key={code} value={code}>
              {TRANSLATION_TARGET_LANG_LABELS[code] ?? code}
            </option>
          ))}
        </select>
        <p className="text-muted-foreground text-xs">
          当前通道：{settingsQuery.data?.provider === "volcengine" ? "火山引擎" : "免费 Google"}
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

      <div className="flex flex-wrap justify-end gap-2">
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
