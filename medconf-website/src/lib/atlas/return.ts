// src/lib/atlas/return.ts
//
// "Back to Atlas" from an event page. The Atlas remembers its own address (the public, shareable one that
// replaceState writes: filters, month, open city, camera) in this module's memory, so an event page opened
// from it in the same tab can link straight back to the same view. Memory only: no storage, no cookie, gone
// on reload or in a new tab (then the link is plain /atlas). The Near me point never reaches the address,
// so it never reaches this either.

let lastAtlasUrl: string | null = null

/** Accepts only an /atlas path on this site (with or without a query). */
export function isAtlasPath(url: string): boolean {
  return /^\/atlas(?:\?[^#\s]*)?$/.test(url)
}

export function rememberAtlasReturn(url: string): void {
  if (isAtlasPath(url)) lastAtlasUrl = url
}

export function atlasReturnHref(): string {
  return lastAtlasUrl ?? '/atlas'
}

/** Marker the Atlas puts on its event links so the event page knows where the reader came from. */
export const FROM_ATLAS = 'atlas'
