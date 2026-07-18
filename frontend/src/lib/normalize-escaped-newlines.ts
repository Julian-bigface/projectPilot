/** 将 JSON/LLM 输出中字面量 `\\n` 转为真实换行，便于 textarea 展示。 */
export function normalizeEscapedNewlines(text: string): string {
  if (!text || !text.includes("\\n")) {
    return text
  }
  return text.replace(/\\n/g, "\n").replace(/\\t/g, "\t")
}
