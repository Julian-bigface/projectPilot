import { afterEach, describe, expect, it, vi } from "vitest"

import {
  deepWikiProjectUrl,
  deepWikiProjectUrlFromFullName,
  projectWikiTarget,
  readWikiProviderPref,
  writeWikiProviderPref,
  zreadProjectUrl,
} from "@/lib/project-wiki-links"

function stubWikiStorage(initial?: string) {
  const store = new Map<string, string>()
  if (initial) store.set("project-pilot:wiki-provider", initial)
  vi.stubGlobal("window", {
    localStorage: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        store.set(key, value)
      },
      removeItem: (key: string) => {
        store.delete(key)
      },
    },
    dispatchEvent: vi.fn(),
  })
}

describe("project-wiki-links", () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it("builds zread url from full_name", () => {
    expect(zreadProjectUrl("octocat/Hello-World")).toBe("https://zread.ai/octocat/Hello-World")
  })

  it("builds deepwiki url from github url", () => {
    expect(deepWikiProjectUrl("https://github.com/octocat/Hello-World")).toBe(
      "https://deepwiki.com/octocat/Hello-World"
    )
  })

  it("builds deepwiki url from full_name", () => {
    expect(deepWikiProjectUrlFromFullName("octocat/Hello-World")).toBe(
      "https://deepwiki.com/octocat/Hello-World"
    )
  })

  it("defaults wiki provider to zread", () => {
    stubWikiStorage()
    expect(readWikiProviderPref()).toBe("zread")
  })

  it("reads a saved deepwiki preference", () => {
    stubWikiStorage("deepwiki")
    expect(readWikiProviderPref()).toBe("deepwiki")
  })

  it("builds the selected provider target", () => {
    expect(projectWikiTarget("deepseek-ai/3FS", "zread")).toEqual({
      provider: "zread",
      url: "https://zread.ai/deepseek-ai/3FS",
      detailLabel: "在 Zread 中查看 AI Wiki",
      cardLabel: "在 Zread 查看",
    })
    expect(projectWikiTarget("deepseek-ai/3FS", "deepwiki")).toEqual({
      provider: "deepwiki",
      url: "https://deepwiki.com/deepseek-ai/3FS",
      detailLabel: "在 DeepWiki 中查看 AI Wiki",
      cardLabel: "在 DeepWiki 查看",
    })
  })

  it("persists a manual provider switch", () => {
    stubWikiStorage()
    writeWikiProviderPref("deepwiki")
    expect(readWikiProviderPref()).toBe("deepwiki")
  })
})
