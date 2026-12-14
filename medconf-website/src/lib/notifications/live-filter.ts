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
    if (error || !data) {
      // Code only: never ids or user data in the console.
      console.warn('[notifications] live-event check failed', (error as { code?: string } | null)?.code ?? 'no-data')
      return null
    }
    for (const e of data) live.set(e.id, e)
  }
  return live
}

/**
 * Alert titles are written when the alert fires ("50 new Oncology conferences"). Once some events are gone the
 * count is stale, so restate it with the live count. Only the shape "N new X conferences|events|courses|workshops"
 * is rewritten (singular when 1); anything else is returned untouched.
 */
const TITLE_SHAPE = /^(\d+)( new .+?)\s(conferences?|events?|courses?|workshops?)$/i
/** The batched alert with several sections (UX Brief E §3): "N new events for you". */
const FOR_YOU_SHAPE = /^(\d+) new (conferences?|events?|courses?|workshops?) for you$/i
export function rewriteTitleWithLiveCount(title: string, liveCount: number): string {
  if (liveCount < 1) return title
  const f = FOR_YOU_SHAPE.exec(title)
  if (f) {
    const noun = f[2].toLowerCase().replace(/s$/, '')
    return `${liveCount} new ${liveCount === 1 ? noun : `${noun}s`} for you`
  }
  const m = TITLE_SHAPE.exec(title)
  if (!m) return title
  const noun = m[3].toLowerCase().replace(/s$/, '')
  return `${liveCount}${m[2]} ${liveCount === 1 ? noun : `${noun}s`}`
}

/** Title to show for a row: live count when the row carries ids, the stored title otherwise. */
export function displayTitle(item: DisplayNotification): string {
  return item.liveConferenceIds ? rewriteTitleWithLiveCount(item.title, item.liveConferenceIds.length) : item.title
}

/** Remembers which conferences were live for a given id set, so the 60 s poll does not re-ask for unchanged sets. */
export function createLiveCache(ttlMs: number, now: () => number = Date.now) {
  const entries = new Map<string, { at: number; live: Map<number, LiveEvent> }>()
  const key = (ids: number[]) => [...ids].sort((a, b) => a - b).join(',')
  return {
    get(ids: number[]): Map<number, LiveEvent> | null {
      const e = entries.get(key(ids))
      if (!e) return null
      if (now() - e.at > ttlMs) {
        entries.delete(key(ids))
        return null
      }
      return e.live
    },
    set(ids: number[], live: Map<number, LiveEvent>) {
      entries.set(key(ids), { at: now(), live })
    },
    clear() {
      entries.clear()
    },
  }
}
