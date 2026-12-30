// Pure helpers for the societies list (A–Z index + kind filter). The list on the page is the same data as before
// (taxonomy `societies.ts` + the directory facet counts); these only group, filter and label it on the client.

import type { SocietyKind } from '@/lib/taxonomy/societies'

/** Filter groups. 'faculty' folds into the royal colleges, exactly as the page's old section headings did. */
export type KindGroup = 'royal-college' | 'international' | 'specialist' | 'defence' | 'other'
export type KindFilter = 'all' | KindGroup

export const KIND_GROUP_LABEL: Record<KindGroup, string> = {
  'royal-college': 'Royal colleges and faculties',
  international: 'International',
  specialist: 'Specialist',
  defence: 'Medical defence',
  other: 'Other',
}

/** Order of the filter chips. Groups with no societies are left out by `presentGroups`. */
export const KIND_GROUP_ORDER: readonly KindGroup[] = ['royal-college', 'specialist', 'international', 'defence', 'other']

export function kindGroup(kind: SocietyKind): KindGroup {
  return kind === 'faculty' ? 'royal-college' : kind
}

export interface BrowseSociety {
  short: string
  name: string
  country: string
  group: KindGroup
  count: number
  /** "12–14 Mar 2027", formatted on the server, or null. */
  next: string | null
  /** The society's public page (signed-out list); without it the card opens the filtered directory. */
  href?: string
}

export const OTHER_LETTER = '#'
export const ALPHABET: readonly string[] = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', OTHER_LETTER]

/** The index letter for a society name: its first A–Z letter (accents folded), else '#'. */
export function indexLetter(name: string): string {
  const first = name.trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '').charAt(0).toUpperCase()
  return first >= 'A' && first <= 'Z' ? first : OTHER_LETTER
}

export function filterSocieties(items: readonly BrowseSociety[], filter: KindFilter): BrowseSociety[] {
  return filter === 'all' ? [...items] : items.filter((s) => s.group === filter)
}

/** A–Z groups (only letters that have a society), names sorted within each. */
export function groupByLetter(items: readonly BrowseSociety[]): Array<{ letter: string; items: BrowseSociety[] }> {
  const map = new Map<string, BrowseSociety[]>()
  for (const s of items) {
    const l = indexLetter(s.name)
    const list = map.get(l) ?? []
    list.push(s)
    map.set(l, list)
  }
  return ALPHABET.filter((l) => map.has(l)).map((letter) => ({
    letter,
    items: [...map.get(letter)!].sort((a, b) => a.name.localeCompare(b.name)),
  }))
}

/** Filter chips: 'all' plus every group that has at least one society, each with its count. */
export function presentGroups(items: readonly BrowseSociety[]): Array<{ id: KindFilter; label: string; count: number }> {
  const out: Array<{ id: KindFilter; label: string; count: number }> = [{ id: 'all', label: 'All', count: items.length }]
  for (const g of KIND_GROUP_ORDER) {
    const count = items.filter((s) => s.group === g).length
    if (count > 0) out.push({ id: g, label: KIND_GROUP_LABEL[g], count })
  }
  return out
}
