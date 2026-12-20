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
 * The active section: the last one whose top has passed the reading line (a fraction of the viewport height);
 * the first section before any has; the last one when the page is scrolled to its end.
 */
export function activeSectionId(
  tops: readonly { id: string; top: number }[],
  viewportHeight: number,
  atBottom: boolean,
  line = 0.35,
): string | null {
  if (tops.length === 0) return null
  if (atBottom) return tops[tops.length - 1].id
  let active = tops[0].id
  for (const t of tops) if (t.top <= viewportHeight * line) active = t.id
  return active
}
