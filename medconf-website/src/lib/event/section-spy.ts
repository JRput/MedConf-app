// Pure helpers for the event page's section rail / chip row.

export interface EventSection {
  id: string
  label: string
}

/** Keep only the sections whose element exists (the page declares them; a few render conditionally on the client). */
export function presentSections(sections: readonly EventSection[], exists: (id: string) => boolean): EventSection[] {
  return sections.filter((s) => exists(s.id))
}

/**
 * The active section, decided by MEASURED position (never by array order, so a list that is not in page order cannot
 * stick the marker): the section with the greatest top that has passed the reading line (a fraction of the viewport
 * height); the topmost section before any has; the bottom-most one when the page is scrolled to its end.
 */
export function activeSectionId(
  tops: readonly { id: string; top: number }[],
  viewportHeight: number,
  atBottom: boolean,
  line = 0.35,
): string | null {
  if (tops.length === 0) return null
  const sorted = [...tops].sort((a, b) => a.top - b.top)
  if (atBottom) return sorted[sorted.length - 1].id
  let active = sorted[0].id
  for (const t of sorted) if (t.top <= viewportHeight * line) active = t.id
  return active
}
