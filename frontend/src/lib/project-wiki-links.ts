export type ProjectWikiProvider = "zread" | "deepwiki"

export type ProjectWikiTarget = {
  provider: ProjectWikiProvider
  url: string
  detailLabel: string
  cardLabel: string
}

const WIKI_PROVIDER_PREF_KEY = "project-pilot:wiki-provider"
export const WIKI_PROVIDER_CHANGE_EVENT = "project-pilot:wiki-provider"

/** Zread AI Wiki（中文场景，与 GithubStarsManager 一致） */
export function zreadProjectUrl(fullName: string): string {
  const trimmed = fullName.trim()
  return `https://zread.ai/${trimmed}`
}

/** DeepWiki（英文场景） */
export function deepWikiProjectUrl(githubUrl: string): string {
  return githubUrl.replace("github.com", "deepwiki.com")
}

export function deepWikiProjectUrlFromFullName(fullName: string): string {
  const trimmed = fullName.trim()
  return `https://deepwiki.com/${trimmed}`
}

export function readWikiProviderPref(): ProjectWikiProvider {
  try {
    const raw = window.localStorage.getItem(WIKI_PROVIDER_PREF_KEY)
    if (raw === "deepwiki" || raw === "zread") return raw
  } catch {
    // localStorage 不可用时回到默认站点
  }
  return "zread"
}

export function writeWikiProviderPref(provider: ProjectWikiProvider): void {
  try {
    window.localStorage.setItem(WIKI_PROVIDER_PREF_KEY, provider)
  } catch {
    // ignore
  }
  window.dispatchEvent(new Event(WIKI_PROVIDER_CHANGE_EVENT))
}

export function projectWikiTarget(
  fullName: string,
  provider: ProjectWikiProvider = "zread"
): ProjectWikiTarget {
  if (provider === "deepwiki") {
    return {
      provider,
      url: deepWikiProjectUrlFromFullName(fullName),
      detailLabel: "在 DeepWiki 中查看 AI Wiki",
      cardLabel: "在 DeepWiki 查看",
    }
  }
  return {
    provider: "zread",
    url: zreadProjectUrl(fullName),
    detailLabel: "在 Zread 中查看 AI Wiki",
    cardLabel: "在 Zread 查看",
  }
}
