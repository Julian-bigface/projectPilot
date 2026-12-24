import { SettingsSection } from "@/components/settings/settings-section"
import { TranslationSettingsForm } from "@/components/settings/translation-settings-form"

export function TranslationSettingsSection() {
  return (
    <SettingsSection
      id="translation"
      title="翻译"
      description="优先使用火山引擎官方翻译；接近每月免费额度时回退到免费 Google 通道。译文会保存到本地数据库。"
    >
      <TranslationSettingsForm />
    </SettingsSection>
  )
}
