import { parseApiErrorMessage } from "@/lib/api-error"

/**
 * 每批条数（后端上限 50）。后端对未命中缓存的条目以 3 并发翻译，
 * 批次取小一些可以让译文逐批出现，而不是整页等全部翻完。
 */
export const TRANSLATE_TEXTS_BATCH_SIZE = 6

/**
 * 去重收集仍需翻译的简介原文：跳过空文本、已有译文、正在翻译或本轮已失败的原文。
 */
export function collectMissingDescriptionSources(
  sources: Array<string | null | undefined>,
  hasTranslation: (source: string) => boolean,
  skip: ReadonlySet<string> = new Set()
): string[] {
  const seen = new Set<string>()
  const missing: string[] = []
  for (const raw of sources) {
    const source = raw?.trim() ?? ""
    if (!source || seen.has(source) || skip.has(source) || hasTranslation(source)) {
      continue
    }
    seen.add(source)
    missing.push(source)
  }
  return missing
}

type TranslateTextsResponse = {
  items: Array<{ source: string; translated: string | null }>
}

export async function translateTexts(contents: string[]): Promise<Array<string | null>> {
  const res = await fetch("/api/translation/translate-texts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contents }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as TranslateTextsResponse
  return data.items.map((item) => item.translated)
}

export type TranslateDescriptionsBatchOptions = {
  batchSize?: number
  onSourceComplete?: (source: string, translated: string) => void
  onSourceFailed?: (source: string) => void
  signal?: AbortSignal
}

/** 按批调用 /translate-texts（后端先查本地缓存），逐批回调结果。 */
export async function translateDescriptionsBatch(
  uniqueSources: string[],
  options: TranslateDescriptionsBatchOptions = {}
): Promise<void> {
  const batchSize = options.batchSize ?? TRANSLATE_TEXTS_BATCH_SIZE
  for (let i = 0; i < uniqueSources.length; i += batchSize) {
    if (options.signal?.aborted) {
      return
    }
    const batch = uniqueSources.slice(i, i + batchSize)
    let results: Array<string | null>
    try {
      results = await translateTexts(batch)
    } catch {
      results = batch.map(() => null)
    }
    if (options.signal?.aborted) {
      return
    }
    batch.forEach((source, index) => {
      const translated = results[index]
      if (translated) {
        options.onSourceComplete?.(source, translated)
      } else {
        options.onSourceFailed?.(source)
      }
    })
  }
}
