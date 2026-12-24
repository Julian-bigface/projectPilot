import { parseApiErrorMessage } from "@/lib/api-error"
import {
  joinReadmeBlocks,
  README_BLOCK_BATCH_SIZE,
  readmeBlockNeedsTranslation,
} from "@/lib/project-translate"

export async function fetchEphemeralReadmeBlocks(content: string): Promise<string[]> {
  const res = await fetch("/api/translation/readme-blocks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as { blocks: string[] }
  return data.blocks ?? []
}

export type CachedReadmeBlocks = {
  blocks: string[]
  /** 与 blocks 一一对应；null 表示本地尚无该段译文 */
  translated: Array<string | null>
}

/** 切分 README 段落并附带本地已缓存的译文（不触发翻译） */
export async function fetchCachedReadmeBlocks(content: string): Promise<CachedReadmeBlocks> {
  const res = await fetch("/api/translation/readme-blocks/cached", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as Partial<CachedReadmeBlocks>
  const blocks = data.blocks ?? []
  const translated = data.translated ?? []
  return { blocks, translated: blocks.map((_, i) => translated[i] ?? null) }
}

export async function translateEphemeralReadmeBlocks(contents: string[]): Promise<string[]> {
  const res = await fetch("/api/translation/translate-readme-blocks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contents }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as { translated?: string[] }
  const translated = data.translated ?? []
  if (translated.length !== contents.length) {
    throw new Error("段落翻译返回数量不匹配")
  }
  return translated
}

export async function translateEphemeralReadmeBlock(content: string): Promise<string> {
  const res = await fetch("/api/translation/translate-readme-block", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as { translated: string }
  return data.translated
}

export async function translateEphemeralReadmeBlockWithRetry(
  content: string,
  maxAttempts = 3
): Promise<string> {
  let lastError: Error | undefined
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      return await translateEphemeralReadmeBlock(content)
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err))
      if (attempt < maxAttempts - 1) {
        await new Promise((resolve) => {
          window.setTimeout(resolve, 900 * (attempt + 1))
        })
      }
    }
  }
  throw lastError ?? new Error("段落翻译失败")
}

export async function translateEphemeralReadmeBlocksWithRetry(
  contents: string[],
  maxAttempts = 3
): Promise<string[]> {
  let lastError: Error | undefined
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      return await translateEphemeralReadmeBlocks(contents)
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err))
      if (attempt < maxAttempts - 1) {
        await new Promise((resolve) => {
          window.setTimeout(resolve, 900 * (attempt + 1))
        })
      }
    }
  }
  throw lastError ?? new Error("段落翻译失败")
}

export { joinReadmeBlocks, README_BLOCK_BATCH_SIZE, readmeBlockNeedsTranslation }
