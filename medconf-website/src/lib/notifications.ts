// src/lib/notifications.ts
// Single source of truth for where a notification click should go.
import type { NotificationItem } from '@/lib/types'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { DEFAULT_FILTERS } from '@/lib/directory-query'
import { serializeDirectoryFilters } from '@/lib/directory-url'
import { savedSearchHref } from '@/lib/saved-searches'
import { societyInfo } from '@/lib/taxonomy/societies'

/**
 * The specialty cron emits titles like "3 new Cardiology events" or
 * "2 new Emergency Medicine events". The specialty is the slice between
 * "N new" and the trailing noun.
 */
export function specialtyFromAlertTitle(title: string): string {
  const parts = title.split(' ')
  if (parts.length < 4) return ''
  return parts.slice(2, -1).join(' ')
}

/**
 * Resolve free text (a display label or a slug, any case) to a canonical
 * parent specialty slug, or null if it is not a known specialty.
 */
export function resolveSpecialtySlug(text: string): string | null {
  const t = text.trim().toLowerCase()
  if (!t) return null
  const bySlug = SPECIALTY_PARENTS.find((p) => p.slug.toLowerCase() === t)
  if (bySlug) return bySlug.slug
  const byLabel = SPECIALTY_PARENTS.find((p) => p.label.toLowerCase() === t)
  if (byLabel) return byLabel.slug
  const parent = canonicalSpecialty(text.trim()).parent
  return parent !== 'other' ? parent : null
}

/** One section of a batched new-events alert (UX Brief E §3), validated. */
export interface NotificationSection {
  kind: 'specialty' | 'society' | 'saved_search'
  label: string
  /** specialty: parent slugs; society: society codes; saved_search: the stored directory query. */
  key: string[] | string
  count: number
  names: string[]
}

const MAX_SECTIONS = 20
const isShortString = (v: unknown, max: number): v is string => typeof v === 'string' && v.length > 0 && v.length <= max

/**
 * The `sections` column as written by fire_specialty_alerts.py, with anything malformed dropped. The links are
 * always rebuilt here from the keys (never taken from the row), so a section can only ever lead to the directory.
 */
export function parseNotificationSections(raw: unknown): NotificationSection[] {
  if (!Array.isArray(raw)) return []
  const out: NotificationSection[] = []
  for (const s of raw.slice(0, MAX_SECTIONS)) {
    if (!s || typeof s !== 'object') continue
    const r = s as Record<string, unknown>
    const count = typeof r.count === 'number' && Number.isFinite(r.count) && r.count > 0 ? Math.floor(r.count) : 0
    const names = Array.isArray(r.names) ? r.names.filter((n): n is string => isShortString(n, 300)).slice(0, 3) : []
    const label = isShortString(r.label, 200) ? r.label : ''
    if (!count) continue
    if (r.kind === 'specialty' || r.kind === 'society') {
      const key = Array.isArray(r.key) ? r.key.filter((k): k is string => isShortString(k, 64)).slice(0, 50) : []
      if (!key.length) continue
      out.push({ kind: r.kind, label: label || key.join(', '), key, count, names })
    } else if (r.kind === 'saved_search' && isShortString(r.key, 2000)) {
      out.push({ kind: 'saved_search', label: label || 'Saved search', key: r.key, count, names })
    }
  }
  return out
}

/** Where a section leads: the directory filtered the same way, newest first. */
export function notificationSectionHref(s: NotificationSection): string {
  if (s.kind === 'saved_search') return savedSearchHref(String(s.key), { sort: 'newest' })
  const key = Array.isArray(s.key) ? s.key : [s.key]
  const filters =
    s.kind === 'specialty'
      ? { ...DEFAULT_FILTERS, specialty: key.map((k) => resolveSpecialtySlug(k)).filter((k): k is string => !!k), sort: 'newest' as const }
      : { ...DEFAULT_FILTERS, society: key, sort: 'newest' as const }
  const qs = serializeDirectoryFilters(filters).toString()
  return qs ? `/conferences?${qs}` : '/conferences?sort=newest'
}

/** Heading for a section on the notifications page. */
export function notificationSectionTitle(s: NotificationSection): string {
  if (s.kind === 'society') {
    const codes = Array.isArray(s.key) ? s.key : [s.key]
    return `From societies you follow: ${codes.map((c) => societyInfo(c)?.short ?? c).join(', ')}`
  }
  if (s.kind === 'saved_search') return `Your saved search \u201c${s.label}\u201d`
  return `In your specialty: ${s.label}`
}

export function notificationHref(item: Pick<NotificationItem, 'type' | 'conference_id' | 'title'> & { sections?: unknown }): string {
  if (item.type === 'contribution_update') return '/dashboard/contributions'
  if (item.type === 'moderation') return '/admin/moderation'
  if (item.type === 'source_health') return '/admin/sources'
  if (item.conference_id) return `/conferences/${item.conference_id}`
  if (item.type === 'new_in_specialty') {
    const sections = parseNotificationSections(item.sections)
    // One section: straight to its filtered directory. Several: the notifications page lists a link per section.
    if (sections.length === 1) return notificationSectionHref(sections[0])
    if (sections.length > 1) return '/dashboard/notifications'
    const slug = resolveSpecialtySlug(specialtyFromAlertTitle(item.title))
    return slug
      ? `/conferences?specialty=${encodeURIComponent(slug)}&sort=newest`
      : '/conferences?sort=newest'
  }
  return '/dashboard/notifications'
}
