import { describe, it, expect } from 'vitest'
import { filterLiveNotifications, referencedConferenceIds } from '../live-filter'
import type { NotificationItem } from '@/lib/types'

const row = (id: string, conference_ids: number[] | null | undefined): NotificationItem => ({
  id,
  user_id: 'u',
  type: 'new_in_specialty',
  title: '3 new Oncology events',
  body: 'A, B, C',
  conference_id: null,
  conference_ids,
  reminder_id: null,
  read_at: null,
  created_at: '2026-12-01T00:00:00Z',
})

describe('filterLiveNotifications', () => {
  it('leaves rows without an id list unchanged', () => {
    const rows = [row('a', null), row('b', undefined)]
    const out = filterLiveNotifications(rows, new Set())
    expect(out).toEqual(rows)
    expect(out[0]).toBe(rows[0])
  })
  it('keeps a row with at least one live id and lists only the live ones', () => {
    const out = filterLiveNotifications([row('a', [1, 2, 3])], new Set([2, 3, 99]))
    expect(out).toHaveLength(1)
    expect(out[0].liveConferenceIds).toEqual([2, 3])
  })
  it('drops a row whose ids are all gone, and one with an empty list', () => {
    expect(filterLiveNotifications([row('a', [1, 2]), row('b', [])], new Set([5]))).toEqual([])
  })
  it('keeps order and mixes kinds', () => {
    const out = filterLiveNotifications([row('a', null), row('b', [1]), row('c', [2]), row('d', [3])], new Set([1, 3]))
    expect(out.map((r) => r.id)).toEqual(['a', 'b', 'd'])
  })
})

describe('referencedConferenceIds', () => {
  it('de-duplicates and ignores null lists', () => {
    expect(referencedConferenceIds([row('a', [1, 2]), row('b', [2, 3]), row('c', null)]).sort()).toEqual([1, 2, 3])
  })
})
