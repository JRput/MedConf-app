// src/lib/courses/session-filter.ts
// Pure logic behind the long-session-list controls on a course page (> 20 future sessions): region
// select, town search, paging and "next session in {region}". Runs in the browser over the sessions the
// page already fetched; nothing here talks to the database.

import type { CourseSession } from '../types'

/** More future sessions than this turns the filter controls on. */
export const SESSION_FILTER_THRESHOLD = 20
/** Rows shown before "Show more", and added by each click. */
export const SESSION_PAGE_SIZE = 20

type S = Pick<CourseSession, 'start_date' | 'city' | 'region' | 'venue_name' | 'availability_status'>

/** The course's own session regions, alphabetical, no blanks. */
export function sessionRegions(sessions: readonly Pick<CourseSession, 'region'>[]): string[] {
  const set = new Set<string>()
  for (const s of sessions) if (s.region && s.region.trim()) set.add(s.region.trim())
  return [...set].sort((a, b) => a.localeCompare(b))
}

export interface SessionFilter {
  region: string | null
  town: string
}

/** Region equals (case-insensitive) AND town text appears in the city or venue. Order is preserved. */
export function filterSessions<T extends S>(sessions: readonly T[], f: SessionFilter): T[] {
  const town = f.town.trim().toLowerCase()
  const region = f.region?.trim().toLowerCase() || null
  return sessions.filter((s) => {
    if (region && (s.region ?? '').trim().toLowerCase() !== region) return false
    if (town) {
      const hay = `${s.city ?? ''} ${s.venue_name ?? ''}`.toLowerCase()
      if (!hay.includes(town)) return false
    }
    return true
  })
}

/** The first `shown` rows of a list. */
export function visibleSessions<T>(list: readonly T[], shown: number): T[] {
  return list.slice(0, Math.max(0, shown))
}

/** Soonest session in a region, preferring one that is not sold out. `sessions` must be date-ordered. */
export function nextSessionInRegion<T extends S>(sessions: readonly T[], region: string | null): T | null {
  if (!region) return null
  const inRegion = filterSessions(sessions, { region, town: '' })
  if (!inRegion.length) return null
  return inRegion.find((s) => s.availability_status !== 'sold_out') ?? inRegion[0]
}
