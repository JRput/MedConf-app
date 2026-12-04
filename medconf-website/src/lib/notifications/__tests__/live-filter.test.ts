import { describe, it, expect, vi } from 'vitest'
import { createLiveCache, displayTitle, fetchLiveEvents, filterLiveNotifications, referencedConferenceIds, rewriteTitleWithLiveCount } from '../live-filter'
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

describe('rewriteTitleWithLiveCount', () => {
  it('restates the count and pluralises', () => {
    expect(rewriteTitleWithLiveCount('50 new Oncology conferences', 1)).toBe('1 new Oncology conference')
    expect(rewriteTitleWithLiveCount('1 new Oncology conference', 4)).toBe('4 new Oncology conferences')
    expect(rewriteTitleWithLiveCount('3 new Oncology events', 2)).toBe('2 new Oncology events')
    expect(rewriteTitleWithLiveCount('3 new Critical Care courses', 1)).toBe('1 new Critical Care course')
  })
  it('leaves other titles untouched', () => {
    expect(rewriteTitleWithLiveCount('Reminder: RCGP Annual', 2)).toBe('Reminder: RCGP Annual')
    expect(rewriteTitleWithLiveCount('Your submission was approved', 1)).toBe('Your submission was approved')
  })
  it('displayTitle uses the live count only when the row has ids', () => {
    const live = { ...row('a', [1, 2, 3]), title: '50 new Oncology conferences', liveConferenceIds: [2] }
    expect(displayTitle(live)).toBe('1 new Oncology conference')
    expect(displayTitle(row('b', null))).toBe('3 new Oncology events')
  })
})

describe('createLiveCache', () => {
  it('returns the same set regardless of id order and expires after the ttl', () => {
    let t = 0
    const c = createLiveCache(100, () => t)
    const m = new Map([[1, { id: 1, conference_name: 'A' }]])
    c.set([2, 1], m)
    expect(c.get([1, 2])).toBe(m)
    t = 101
    expect(c.get([1, 2])).toBeNull()
  })
  it('clear empties it', () => {
    const c = createLiveCache(100)
    c.set([1], new Map())
    c.clear()
    expect(c.get([1])).toBeNull()
  })
})

describe('fetchLiveEvents failure', () => {
  it('returns null and warns with the error code only', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const client = { from: () => ({ select: () => ({ in: () => ({ eq: async () => ({ data: null, error: { code: '42501' } }) }) }) }) }
    expect(await fetchLiveEvents(client, [7, 8])).toBeNull()
    expect(warn).toHaveBeenCalledWith('[notifications] live-event check failed', '42501')
    warn.mockRestore()
  })
})
