const DESCRIPTION_PREF_KEY = "project-pilot:discovery:show-translated-descriptions"
const README_VIEW_PREF_KEY = "project-pilot:discovery:readme-view"

function readFlag(key: string): boolean | null {
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === "1") return true
    if (raw === "0") return false
  } catch {
    // localStorage 不可用时按无偏好处理
  }
  return null
}

function writeFlag(key: string, value: boolean | null) {
  try {
    if (value === null) {
      window.localStorage.removeItem(key)
    } else {
      window.localStorage.setItem(key, value ? "1" : "0")
    }
  } catch {
    // ignore
  }
}

/** 发现列表头部「原文/译文」切换的用户偏好；null 表示跟随设置里的自动翻译开关 */
export function readDiscoveryDescriptionTranslatePref(): boolean | null {
  return readFlag(DESCRIPTION_PREF_KEY)
}

export function writeDiscoveryDescriptionTranslatePref(value: boolean | null) {
  writeFlag(DESCRIPTION_PREF_KEY, value)
}

export function readDiscoveryReadmePrefersTranslated(): boolean {
  return readFlag(README_VIEW_PREF_KEY) === true
}

export function writeDiscoveryReadmePrefersTranslated(value: boolean) {
  writeFlag(README_VIEW_PREF_KEY, value)
}
