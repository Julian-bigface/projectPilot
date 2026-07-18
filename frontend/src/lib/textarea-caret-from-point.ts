/** 根据鼠标坐标估算 textarea 内字符索引（用于 hover 高亮段 tooltip） */
export function getTextareaCaretIndexFromCoords(
  textarea: HTMLTextAreaElement,
  _clientX: number,
  clientY: number
): number {
  const text = textarea.value
  if (!text) {
    return 0
  }

  const style = window.getComputedStyle(textarea)
  const rect = textarea.getBoundingClientRect()
  const padL = parseFloat(style.paddingLeft) || 0
  const padT = parseFloat(style.paddingTop) || 0
  const padR = parseFloat(style.paddingRight) || 0

  const targetY =
    clientY - rect.top - padT + textarea.scrollTop + parseFloat(style.lineHeight || "16") / 2

  const mirror = document.createElement("div")
  const props = [
    "fontFamily",
    "fontSize",
    "fontWeight",
    "fontStyle",
    "letterSpacing",
    "lineHeight",
    "textTransform",
    "wordSpacing",
    "tabSize",
  ] as const

  for (const prop of props) {
    mirror.style[prop] = style[prop]
  }

  mirror.style.position = "absolute"
  mirror.style.visibility = "hidden"
  mirror.style.whiteSpace = "pre-wrap"
  mirror.style.wordBreak = "break-word"
  mirror.style.width = `${Math.max(textarea.clientWidth - padL - padR, 1)}px`
  mirror.style.padding = "0"
  mirror.style.border = "0"
  mirror.style.margin = "0"

  document.body.appendChild(mirror)

  let low = 0
  let high = text.length
  while (low < high) {
    const mid = Math.ceil((low + high) / 2)
    mirror.textContent = text.slice(0, mid)
    if (mirror.offsetHeight <= targetY) {
      low = mid
    } else {
      high = mid - 1
    }
  }

  document.body.removeChild(mirror)
  return Math.min(Math.max(low, 0), text.length)
}
