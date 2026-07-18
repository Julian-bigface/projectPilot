export type ReviewSegmentKind = "modified" | "added" | "removed"

export const REVIEW_SEGMENT_HIGHLIGHT: Record<ReviewSegmentKind, string> = {
  modified: "bg-amber-400/30 rounded-sm",
  added: "bg-green-500/25 rounded-sm",
  removed: "bg-red-500/25 rounded-sm line-through opacity-90",
}

export function reviewRowChangeKind(
  current: string,
  baseline: string
): ReviewSegmentKind | null {
  const left = current.trim()
  const right = baseline.trim()
  if (left === right) {
    return null
  }
  if (!right && left) {
    return "added"
  }
  if (right && !left) {
    return "removed"
  }
  return "modified"
}
