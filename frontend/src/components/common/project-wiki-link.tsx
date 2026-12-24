import { type MouseEvent, type PointerEvent, type ReactNode } from "react"

import { ExternalLink, type ExternalLinkProps } from "@/components/common/external-link"
import { Button, type ButtonProps } from "@/components/ui/button"
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuLabel,
  ContextMenuRadioGroup,
  ContextMenuRadioItem,
  ContextMenuTrigger,
} from "@/components/ui/context-menu"
import { useProjectWikiTarget } from "@/hooks/use-project-wiki-target"
import { writeWikiProviderPref, type ProjectWikiProvider } from "@/lib/project-wiki-links"

export type ProjectWikiLinkProps = Omit<ExternalLinkProps, "href" | "title" | "aria-label"> & {
  fullName: string
  labelStyle?: "detail" | "card"
  buttonVariant?: ButtonProps["variant"]
  buttonClassName?: string
  children: ReactNode
}

function stopCardActivation(event: MouseEvent | PointerEvent) {
  event.stopPropagation()
}

/** AI Wiki 入口：左键打开当前站点，右键切换 Zread / DeepWiki。 */
export function ProjectWikiLink({
  fullName,
  labelStyle = "detail",
  buttonVariant = "outline",
  buttonClassName = "size-8 shrink-0 shadow-none",
  onClick,
  onContextMenu,
  children,
  ...props
}: ProjectWikiLinkProps) {
  const target = useProjectWikiTarget(fullName)
  const label = labelStyle === "card" ? target.cardLabel : target.detailLabel
  const title = `${label}（右键切换网站）`

  const handleContextMenu = (event: MouseEvent<HTMLAnchorElement>) => {
    onContextMenu?.(event)
    event.stopPropagation()
  }

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <Button variant={buttonVariant} size="icon" className={buttonClassName} asChild>
          <ExternalLink
            {...props}
            href={target.url}
            title={title}
            aria-label={title}
            onClick={onClick}
            onContextMenu={handleContextMenu}
          >
            {children}
          </ExternalLink>
        </Button>
      </ContextMenuTrigger>
      <ContextMenuContent
        className="w-44"
        onClick={stopCardActivation}
        onPointerDown={stopCardActivation}
      >
        <ContextMenuLabel>切换 Wiki 网站</ContextMenuLabel>
        <ContextMenuRadioGroup
          value={target.provider}
          onValueChange={(value) => writeWikiProviderPref(value as ProjectWikiProvider)}
        >
          <ContextMenuRadioItem value="zread">Zread</ContextMenuRadioItem>
          <ContextMenuRadioItem value="deepwiki">DeepWiki</ContextMenuRadioItem>
        </ContextMenuRadioGroup>
      </ContextMenuContent>
    </ContextMenu>
  )
}
