// Location permission is decided per DOCUMENT (pure decision + a tiny browser read). Only /atlas is served with
// geolocation=(self) (next.config.ts); a visitor who reached the Atlas by an in-app link is still in the document of
// the page they first loaded, whose policy says geolocation=(), so "Use my location" would fail.
//
// Rule: reload once when the browser says location is blocked AND the document was NOT loaded at an /atlas address.
// The reload loads /atlas itself, so the next check sees a document loaded at /atlas and never reloads again — at most
// one reload, with no stored marker (whatever happened before, e.g. an F5 on another page, does not matter).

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
