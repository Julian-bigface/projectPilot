export type TranslationQuotaRead = {
  period: string
  quota_chars: number
  used_chars: number
  remaining_chars: number
  used_ratio: number
  fallback_threshold_chars: number
  fallback_threshold_ratio: number
  fallback_active: boolean
}

export type TranslationSettingsRead = {
  provider: string
  target_lang: string
  supported_target_langs: string[]
  auto_translate_descriptions: boolean
  has_volcengine_keys: boolean
  volcengine_access_key_preview: string | null
  quota: TranslationQuotaRead
}

export type TranslationSettingsUpdate = {
  target_lang?: string
  auto_translate_descriptions?: boolean
  volcengine_access_key_id?: string
  volcengine_secret_access_key?: string
  clear_volcengine_keys?: boolean
}

export type TranslationTestResponse = {
  ok: boolean
  sample?: string | null
  message?: string | null
  provider?: string | null
}

export const TRANSLATION_TARGET_LANG_LABELS: Record<string, string> = {
  "zh-CN": "简体中文",
  "zh-TW": "繁体中文",
  en: "English",
  ja: "日本語",
  ko: "한국어",
}

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const data: unknown = await res.json()
    if (data && typeof data === "object" && "detail" in data) {
      const d = (data as { detail: unknown }).detail
      if (typeof d === "string") {
        return d
      }
      return JSON.stringify(d)
    }
  } catch {
    // ignore
  }
  return res.statusText || `HTTP ${res.status}`
}

export async function fetchTranslationSettings(): Promise<TranslationSettingsRead> {
  const res = await fetch("/api/settings/translation")
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res))
  }
  return res.json() as Promise<TranslationSettingsRead>
}

export async function putTranslationSettings(
  body: TranslationSettingsUpdate
): Promise<TranslationSettingsRead> {
  const res = await fetch("/api/settings/translation", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res))
  }
  return res.json() as Promise<TranslationSettingsRead>
}

export async function postTranslationTest(): Promise<TranslationTestResponse> {
  const res = await fetch("/api/settings/translation/test", { method: "POST" })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res))
  }
  return res.json() as Promise<TranslationTestResponse>
}

export function formatCharCount(value: number): string {
  return value.toLocaleString("zh-CN")
}
