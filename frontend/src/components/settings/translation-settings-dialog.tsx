import { CircleHelp } from "lucide-react"
import { useState } from "react"

import { TranslationSettingsForm } from "@/components/settings/translation-settings-form"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"

const TRANSLATION_HELP_TEXT =
  "配置火山引擎后优先走官方翻译；接近每月免费额度时自动回退到免费 Google 通道。译文会缓存到本地数据库。"

type TranslationSettingsDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function TranslationSettingsDialog({ open, onOpenChange }: TranslationSettingsDialogProps) {
  const [helpOpen, setHelpOpen] = useState(false)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] gap-3 overflow-y-auto sm:max-w-lg">
        <DialogHeader className="space-y-1">
          <DialogTitle className="flex items-center gap-1.5 pr-6">
            翻译偏好
            <Tooltip open={helpOpen} onOpenChange={setHelpOpen}>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  className="text-muted-foreground hover:text-foreground inline-flex shrink-0 rounded-sm p-0.5 outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  aria-label="查看翻译说明"
                  onClick={() => setHelpOpen((value) => !value)}
                >
                  <CircleHelp className="size-4" aria-hidden />
                </button>
              </TooltipTrigger>
              <TooltipContent side="bottom" className="max-w-xs text-xs leading-relaxed">
                {TRANSLATION_HELP_TEXT}
              </TooltipContent>
            </Tooltip>
          </DialogTitle>
          <DialogDescription>
            设置目标语言、火山引擎密钥，并查看本月免费额度进度。
          </DialogDescription>
        </DialogHeader>
        <TranslationSettingsForm />
      </DialogContent>
    </Dialog>
  )
}
