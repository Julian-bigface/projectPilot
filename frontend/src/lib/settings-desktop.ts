export type DesktopSettingsRead = {
  autostart_enabled: boolean
  daily_trending_enabled: boolean
  daily_trending_time: string
  daily_trending_last_shown_on: string | null
}

export type DesktopSettingsUpdate = {
  autostart_enabled?: boolean
  daily_trending_enabled?: boolean
  daily_trending_time?: string
  daily_trending_last_shown_on?: string | null
}

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const data: unknown = await res.json()
    if (data && typeof data === "object" && "detail" in data) {
      const d = (data as { detail: unknown }).detail
      if (typeof d === "string") {
        return d
      }
      return JSON.stringify(d)
    }
  } catch {
    // ignore
  }
  return res.statusText || `HTTP ${res.status}`
}

export async function fetchDesktopSettings(): Promise<DesktopSettingsRead> {
  const res = await fetch("/api/settings/desktop")
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res))
  }
  return res.json() as Promise<DesktopSettingsRead>
}

export async function putDesktopSettings(
  body: DesktopSettingsUpdate
): Promise<DesktopSettingsRead> {
  const res = await fetch("/api/settings/desktop", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res))
  }
  return res.json() as Promise<DesktopSettingsRead>
}
