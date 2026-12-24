import { useSyncExternalStore } from "react"

import {
  projectWikiTarget,
  readWikiProviderPref,
  WIKI_PROVIDER_CHANGE_EVENT,
  type ProjectWikiProvider,
  type ProjectWikiTarget,
} from "@/lib/project-wiki-links"

function subscribe(onStoreChange: () => void): () => void {
  window.addEventListener("storage", onStoreChange)
  window.addEventListener(WIKI_PROVIDER_CHANGE_EVENT, onStoreChange)
  return () => {
    window.removeEventListener("storage", onStoreChange)
    window.removeEventListener(WIKI_PROVIDER_CHANGE_EVENT, onStoreChange)
  }
}

export function useProjectWikiTarget(fullName: string): ProjectWikiTarget {
  const provider = useSyncExternalStore(
    subscribe,
    readWikiProviderPref,
    (): ProjectWikiProvider => "zread"
  )
  return projectWikiTarget(fullName, provider)
}
