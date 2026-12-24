import { parseApiErrorMessage } from "@/lib/api-error"
import type { Project } from "@/types/project"

export type TranslateField = "description" | "readme"

export async function translateProject(
  projectId: number,
  fields: TranslateField[]
): Promise<Project> {
  const res = await fetch(`/api/projects/${projectId}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fields }),
  })
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  return res.json() as Promise<Project>
}

export async function fetchReadmeBlocks(projectId: number): Promise<string[]> {
  const res = await fetch(`/api/projects/${projectId}/readme/blocks`)
  if (!res.ok) {
    throw new Error(await parseApiErrorMessage(res))
  }
  const data = (await res.json()) as { blocks: string[] }
  return data.blocks ?? []
}

export async function translateReadmeBlocks(
  projectId: number,
  contents: string[]
): Promise<string[]> {
  const res = await fetch(`/api/projects/${projectId}/translate/readme-blocks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contents }),
  })
  if (!res.ok) {
    const message = await parseApiErrorMessage(res)
    const error = new Error(message) as Error & { httpStatus?: number }
    error.httpStatus = res.status
    throw error
  }
  const data = (await res.json()) as { translated?: string[] }
  const translated = data.translated ?? []
  if (translated.length !== contents.length) {
    throw new Error("段落翻译返回数量不匹配")
  }
  return translated
}

export async function translateReadmeBlock(
  projectId: number,
  content: string
): Promise<string> {
  const res = await fetch(`/api/projects/${projectId}/translate/readme-block`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    const message = await parseApiErrorMessage(res)
    const error = new Error(message) as Error & { httpStatus?: number }
    error.httpStatus = res.status
    throw error
  }
  const data = (await res.json()) as { translated: string }
  return data.translated
}

/** 一次提交给后端的 README 段落数；后端会再按翻译通道上限合并请求 */
export const README_BLOCK_BATCH_SIZE = 12

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function isRetryableTranslateError(err: unknown): boolean {
  const lastError = err instanceof Error ? err : new Error(String(err))
  const httpStatus = (err as Error & { httpStatus?: number }).httpStatus
  return (
    httpStatus !== 424 &&
    (lastError.message.includes("限流") ||
      lastError.message.includes("网络") ||
      lastError.message.includes("稍后重试"))
  )
}

/** 带退避重试的单段翻译（应对限流/瞬时网络错误） */
export async function translateReadmeBlockWithRetry(
  projectId: number,
  content: string,
  maxAttempts = 3
): Promise<string> {
  let lastError: Error | undefined
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      return await translateReadmeBlock(projectId, content)
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err))
      if (!isRetryableTranslateError(err) || attempt >= maxAttempts - 1) {
        break
      }
      await sleep(900 * (attempt + 1))
    }
  }
  throw lastError ?? new Error("段落翻译失败")
}

/** 带退避重试的多段翻译 */
export async function translateReadmeBlocksWithRetry(
  projectId: number,
  contents: string[],
  maxAttempts = 3
): Promise<string[]> {
  let lastError: Error | undefined
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      return await translateReadmeBlocks(projectId, contents)
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err))
      if (!isRetryableTranslateError(err) || attempt >= maxAttempts - 1) {
        break
      }
      await sleep(900 * (attempt + 1))
    }
  }
  throw lastError ?? new Error("段落翻译失败")
}

/** 与后端 block_needs_translation 一致：fenced 代码块不请求翻译 */
export function readmeBlockNeedsTranslation(block: string): boolean {
  const stripped = block.trim()
  if (!stripped) return false
  if (stripped.startsWith("```")) return false
  return true
}

export function joinReadmeBlocks(blocks: string[]): string {
  return blocks.join("\n\n")
}

/** 按保存时的 join 规则拆回分段；段数不一致时返回 null（如手动改过全文） */
export function splitReadmeTranslatedBlocks(
  translated: string,
  expectedCount: number
): string[] | null {
  const parts = translated.split("\n\n")
  if (parts.length !== expectedCount) return null
  return parts
}

/** 译文与原文完全相同的可译段落视为失败/未译 */
export function detectFailedReadmeBlockIndices(
  sources: string[],
  translatedParts: string[]
): number[] {
  const failed: number[] = []
  for (let i = 0; i < sources.length; i += 1) {
    const source = sources[i]!
    if (!readmeBlockNeedsTranslation(source)) continue
    const part = translatedParts[i]
    if (part === undefined || part.trim() === source.trim()) {
      failed.push(i)
    }
  }
  return failed
}
