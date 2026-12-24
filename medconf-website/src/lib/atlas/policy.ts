// Location permission is decided per DOCUMENT (pure decision + a tiny browser read). Only /atlas is served with
// geolocation=(self) (next.config.ts); a visitor who reached the Atlas by an in-app link is still in the document of
// the page they first loaded, whose policy says geolocation=(), so "Use my location" would fail.
//
// Rule (F-A8 M4): nothing happens on entry. Only when the visitor taps "Use my location" AND the browser says location
// is blocked AND the document was NOT loaded at an /atlas address, the page reloads itself once with a one-shot
// `?near=ask` (it carries no position, only "reopen the Near me card"); the reloaded page removes it from the address
// at once (history.replaceState) and reopens the card so they can tap again. The reload loads /atlas itself, so the
// next check sees a document loaded at /atlas and never reloads again — at most one reload, with no stored marker.
// "Choose a town" never needs a reload.

type Policy = { allowsFeature(feature: string): boolean }

/** true / false when the browser can say (Chromium); null when it cannot (then nothing is reloaded). */
export function policyAllowsLocation(doc: Document | undefined = typeof document === 'undefined' ? undefined : document): boolean | null {
  if (!doc) return null
  const d = doc as Document & { permissionsPolicy?: Policy; featurePolicy?: Policy }
  const policy = d.permissionsPolicy ?? d.featurePolicy
  if (!policy || typeof policy.allowsFeature !== 'function') return null
  try {
    return policy.allowsFeature('geolocation')
  } catch {
    return null
  }
}

export function isAtlasPath(pathname: string): boolean {
  return /^\/atlas(\/|$)/.test(pathname)
}

/**
 * @param allows what the document's policy says (null = unknown)
 * @param loadedUrl the address the current document was loaded at (the navigation timing entry's `name`)
 */
export function shouldReloadForLocation(allows: boolean | null, loadedUrl: string | null | undefined): boolean {
  if (allows !== false || !loadedUrl) return false
  try {
    return !isAtlasPath(new URL(loadedUrl).pathname)
  } catch {
    return false
  }
}

/** The address the current document was loaded at (not where in-app navigation has taken it since). */
export function loadedDocumentUrl(): string | null {
  if (typeof performance === 'undefined') return null
  const nav = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined
  return nav?.name ?? null
}

/** What "Use my location" does: ask the browser, reload once into an /atlas document, or offer a town instead. */
export type LocationAction = 'ask' | 'reload' | 'town'

export function locationAction(allows: boolean | null, loadedUrl: string | null | undefined): LocationAction {
  if (allows !== false) return 'ask'
  return shouldReloadForLocation(allows, loadedUrl) ? 'reload' : 'town'
}

/** The one-shot flag: `near=ask` means "reopen the Near me card" (never a position). */
export const NEAR_ASK_PARAM = 'near'
const NEAR_ASK_VALUE = 'ask'

/** The address to reload to: this one (path + query) plus the flag. */
export function withNearAsk(pathAndQuery: string): string {
  const i = pathAndQuery.indexOf('?')
  const path = i < 0 ? pathAndQuery : pathAndQuery.slice(0, i)
  const params = new URLSearchParams(i < 0 ? '' : pathAndQuery.slice(i + 1))
  params.set(NEAR_ASK_PARAM, NEAR_ASK_VALUE)
  return `${path}?${params.toString()}`
}

/** Reads and removes the flag: `search` is the query without it (with its leading "?" when anything is left). */
export function takeNearAsk(search: string): { ask: boolean; search: string } {
  const params = new URLSearchParams(search.startsWith('?') ? search.slice(1) : search)
  if (!params.has(NEAR_ASK_PARAM)) return { ask: false, search }
  const ask = params.get(NEAR_ASK_PARAM) === NEAR_ASK_VALUE
  params.delete(NEAR_ASK_PARAM)
  const rest = params.toString()
  return { ask, search: rest ? `?${rest}` : '' }
}
