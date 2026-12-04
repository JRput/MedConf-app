// src/lib/notifications/live-filter.ts
// Pure helpers: hide specialty-alert notifications whose events are all gone (deleted or archived).
import type { NotificationItem } from '@/lib/types'

export type DisplayNotification = NotificationItem & {
  /** Present only when the row carries conference_ids: the ones still live, in the stored order. */
  liveConferenceIds?: number[]
}

/** Every conference id the rows reference, de-duplicated, for the single "which are live" query. */
export function referencedConferenceIds(rows: Pick<NotificationItem, 'conference_ids'>[]): number[] {
  const seen = new Set<number>()
  for (const r of rows) for (const id of r.conference_ids ?? []) seen.add(id)
  return [...seen]
}

/**
 * Rows to display.
 * - conference_ids null/undefined: unchanged (reminders, system rows, alerts from before the column).
 * - conference_ids with at least one live id: kept, with `liveConferenceIds`.
 * - conference_ids with none live (an empty list included): dropped.
 */
export function filterLiveNotifications(rows: NotificationItem[], liveIds: ReadonlySet<number>): DisplayNotification[] {
  const out: DisplayNotification[] = []
  for (const r of rows) {
    if (r.conference_ids == null) {
      out.push(r)
      continue
    }
    const live = r.conference_ids.filter((id) => liveIds.has(id))
    if (live.length > 0) out.push({ ...r, liveConferenceIds: live })
  }
  return out
}

export type LiveEvent = { id: number; conference_name: string }

// Minimal structural types so this file does not depend on the generated supabase client type.
type EventsQuery = {
  select: (cols: string) => {
    in: (col: string, vals: number[]) => {
      eq: (col: string, val: boolean) => PromiseLike<{ data: LiveEvent[] | null; error: unknown }>
    }
  }
}
type EventsClient = { from: (table: string) => unknown }

const ID_CHUNK = 400 // keeps the request URL short; one request for any realistic inbox

/**
 * One query (chunked only past 400 ids) for the referenced conferences that still exist and are not
 * archived. Signed-in RLS allows it. Returns null on error so callers can fall back to showing rows as they are.
 */
export async function fetchLiveEvents(client: EventsClient, ids: number[]): Promise<Map<number, LiveEvent> | null> {
  const live = new Map<number, LiveEvent>()
  for (let i = 0; i < ids.length; i += ID_CHUNK) {
    const { data, error } = await (client.from('conferences') as EventsQuery)
      .select('id, conference_name')
      .in('id', ids.slice(i, i + ID_CHUNK))
      .eq('archived', false)
    if (error || !data) return null
    for (const e of data) live.set(e.id, e)
  }
  return live
}
