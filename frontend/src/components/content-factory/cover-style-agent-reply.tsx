import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"

import { cn } from "@/lib/utils"

/** Agent 回复区 Markdown（紧凑排版，适配侧栏宽度） */
export function CoverStyleAgentReplyContent({
  content,
  className,
}: {
  content: string
  className?: string
}) {
  return (
    <div
      className={cn(
        "text-xs leading-relaxed [&>*:first-child]:mt-0 [&>*:last-child]:mb-0",
        "[&_h2]:text-foreground [&_h2]:mt-2.5 [&_h2]:mb-1 [&_h2]:text-[11px] [&_h2]:font-semibold",
        "[&_h3]:text-foreground [&_h3]:mt-2 [&_h3]:mb-0.5 [&_h3]:text-[11px] [&_h3]:font-semibold",
        "[&_p]:text-foreground/90 [&_p]:my-1",
        "[&_strong]:text-foreground [&_strong]:font-semibold",
        "[&_ul]:my-1 [&_ul]:list-disc [&_ul]:pl-4",
        "[&_ol]:my-1 [&_ol]:list-decimal [&_ol]:pl-4",
        "[&_li]:my-0.5",
        "[&_code]:bg-muted/70 [&_code]:rounded [&_code]:px-1 [&_code]:font-mono [&_code]:text-[10px]",
        className
      )}
    >
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  )
}
