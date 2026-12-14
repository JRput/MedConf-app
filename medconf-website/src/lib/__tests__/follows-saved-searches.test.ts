// UX Brief E §3: saved-search normalisation, naming, limits (E3.3 friendly messages), follows, alert sections.
import { describe, it, expect } from 'vitest'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { parseDirectoryUrl } from '@/lib/directory-url'
import {
  SAVED_SEARCH_DUPLICATE_MESSAGE,
  SAVED_SEARCH_EMPTY_HINT,
  SAVED_SEARCH_LIMIT_MESSAGE,
  SAVED_SEARCH_NAME_MESSAGE,
  cleanSavedSearchName,
  createSavedSearch,
  defaultSavedSearchName,
  deleteSavedSearch,
  describeSavedSearchQuery,
  hasSavableFilters,
  normaliseSavedSearchQuery,
  renameSavedSearch,
  savedSearchErrorMessage,
  savedSearchHref,
  savedSearchProblem,
} from '@/lib/saved-searches'
import { FOLLOW_LIMIT_MESSAGE, followErrorMessage, followSociety, isFollowableSociety, unfollowSociety } from '@/lib/follows'
import { notificationHref, notificationSectionHref, parseNotificationSections } from '@/lib/notifications'
import { rewriteTitleWithLiveCount } from '@/lib/notifications/live-filter'

const f = (p: Partial<DirectoryFilters>): DirectoryFilters => ({ ...DEFAULT_FILTERS, ...p })

describe('normaliseSavedSearchQuery', () => {
  it('keeps the filters, drops sort / page / page size, trims the search text and unknown specialties', () => {
    const q = normaliseSavedSearchQuery(f({ q: '  sepsis  ', specialty: ['oncology', 'not-a-slug'], society: ['ESMO'], sort: 'price', page: 4, pageSize: 50 }))
    expect(q).toBe('q=sepsis&specialty=oncology&society=ESMO')
    expect(savedSearchProblem(q)).toBeNull()
  })
  it('is stable: normalising a stored query again gives the same string', () => {
    for (const raw of ['specialty=oncology%2Ccardiology&scope=uk', 'q=heart+failure&format=online', 'datePreset=this-month&society=RCP&cpd=1', 'region=London&nonclinical=1&price=free']) {
      const once = normaliseSavedSearchQuery(parseDirectoryUrl(raw))
      expect(normaliseSavedSearchQuery(parseDirectoryUrl(once))).toBe(once)
      expect(savedSearchProblem(once)).toBeNull()
    }
  })
  it('everything the website can store is accepted by the alert rule (printable ASCII, no leading ?)', () => {
    const q = normaliseSavedSearchQuery(f({ q: 'café “quotes” & more', region: ['North East'], countryName: ['Côte d’Ivoire'], scope: 'international' }))
    expect(q).toMatch(/^[!-~]+$/)
    expect(savedSearchProblem(q)).toBeNull()
  })
})

describe('hasSavableFilters', () => {
  it('false with nothing narrowing (the non-clinical switch alone does not count)', () => {
    expect(hasSavableFilters(f({}))).toBe(false)
    expect(hasSavableFilters(f({ nonClinical: true, sort: 'newest', page: 3 }))).toBe(false)
    expect(hasSavableFilters(f({ q: '   ' }))).toBe(false)
    expect(hasSavableFilters(f({ specialty: ['not-a-slug'] }))).toBe(false)
  })
  it('true with a search term or any filter', () => {
    expect(hasSavableFilters(f({ q: 'lung' }))).toBe(true)
    expect(hasSavableFilters(f({ society: ['ESMO'] }))).toBe(true)
    expect(hasSavableFilters(f({ price: 'free' }))).toBe(true)
    expect(hasSavableFilters(f({ earlyBirdSoon: true }))).toBe(true)
  })
})

describe('defaultSavedSearchName', () => {
  it('reads the active filters in plain English', () => {
    expect(defaultSavedSearchName(f({ specialty: ['oncology'], society: ['ESMO'], scope: 'uk' }))).toBe('Oncology · ESMO · UK')
    expect(defaultSavedSearchName(f({ q: 'sepsis', type: ['course'], datePreset: 'next-3-months' }))).toBe('“sepsis” · Courses · Next 3 months')
  })
  it('never longer than 80 characters', () => {
    const name = defaultSavedSearchName(f({ specialty: ['oncology', 'cardiology', 'paediatrics', 'general-practice'], region: ['London', 'North East', 'South West'], society: ['ESMO', 'RCP', 'RCGP'] }))
    expect(name.length).toBeLessThanOrEqual(80)
    expect(name.endsWith('…')).toBe(true)
  })
  it('describes a stored query for the Settings list', () => {
    expect(describeSavedSearchQuery('specialty=cardiology&cpd=1')).toBe('Cardiology · CPD accredited')
  })
  it('names: trimmed, single spaces, 1..80 characters', () => {
    expect(cleanSavedSearchName('  My   search ')).toBe('My search')
    expect(cleanSavedSearchName('   ')).toBeNull()
    expect(cleanSavedSearchName('x'.repeat(81))).toBeNull()
    expect(cleanSavedSearchName('x'.repeat(80))).toBe('x'.repeat(80))
  })
})

describe('E3.3 friendly messages', () => {
  it('the 10-search limit (SQLSTATE MC010 from the trigger) reads as the brief asks', () => {
    expect(SAVED_SEARCH_LIMIT_MESSAGE).toBe('You can save up to 10 searches — delete one to save another.')
    expect(savedSearchErrorMessage({ code: 'MC010', message: 'saved_search_limit' })).toBe(SAVED_SEARCH_LIMIT_MESSAGE)
    expect(savedSearchErrorMessage({ code: 'P0001', message: 'saved_search_limit' })).toBe(SAVED_SEARCH_LIMIT_MESSAGE)
  })
  it('duplicate, bad name, table missing and anything else never show the raw database text', () => {
    expect(savedSearchErrorMessage({ code: '23505', message: 'duplicate key value violates unique constraint "saved_searches_user_query_key"' })).toBe(SAVED_SEARCH_DUPLICATE_MESSAGE)
    expect(savedSearchErrorMessage({ code: '23514', message: 'new row violates check constraint' })).toBe(SAVED_SEARCH_NAME_MESSAGE)
    expect(savedSearchErrorMessage({ code: 'PGRST205', message: 'Could not find the table' })).toMatch(/not available/)
    expect(savedSearchErrorMessage({ code: 'XX000', message: 'internal error at line 4' })).not.toMatch(/internal|line 4/)
  })
  it('follow limit (MC011) and missing table', () => {
    expect(followErrorMessage({ code: 'MC011' })).toBe(FOLLOW_LIMIT_MESSAGE)
    expect(followErrorMessage({ code: 'PGRST205' })).toMatch(/not available/)
  })
})

/** A tiny fake of the supabase-js chain used by the data functions. */
function fakeClient(result: { data?: unknown; error?: { code?: string; message?: string } | null }) {
  const calls: unknown[][] = []
  const chain: Record<string, (...a: unknown[]) => unknown> = {}
  for (const m of ['select', 'insert', 'update', 'delete', 'eq', 'order', 'single']) {
    chain[m] = (...a: unknown[]) => {
      calls.push([m, ...a])
      return chain
    }
  }
  ;(chain as unknown as { then: unknown }).then = (resolve: (v: unknown) => unknown) => resolve({ data: result.data ?? null, error: result.error ?? null })
  return {
    calls,
    client: {
      from: (t: string) => {
        calls.push(['from', t])
        return chain
      },
    },
  }
}

describe('saved-search data functions', () => {
  it('create stores the normalised query and the cleaned name for the signed-in user', async () => {
    const row = { id: 's1', name: 'Oncology', query: 'specialty=oncology', created_at: 'x', last_alerted_at: null }
    const { client, calls } = fakeClient({ data: row })
    const r = await createSavedSearch(client, 'u1', '  Oncology ', f({ specialty: ['oncology'], sort: 'price', page: 2 }))
    expect(r).toEqual({ data: row, error: null })
    expect(calls).toContainEqual(['insert', { user_id: 'u1', name: 'Oncology', query: 'specialty=oncology' }])
  })
  it('create maps the limit error and refuses empty searches / names before calling the database', async () => {
    const { client } = fakeClient({ error: { code: 'MC010', message: 'saved_search_limit' } })
    expect((await createSavedSearch(client, 'u1', 'x', f({ society: ['RCP'] }))).error).toBe(SAVED_SEARCH_LIMIT_MESSAGE)
    const spy = fakeClient({})
    expect((await createSavedSearch(spy.client, 'u1', 'x', f({}))).error).toBe(SAVED_SEARCH_EMPTY_HINT)
    expect((await createSavedSearch(spy.client, 'u1', '  ', f({ society: ['RCP'] }))).error).toBe(SAVED_SEARCH_NAME_MESSAGE)
    expect(spy.calls).toEqual([])
  })
  it('rename and delete are scoped to the owner', async () => {
    const a = fakeClient({})
    expect((await renameSavedSearch(a.client, 'u1', 's1', ' New name ')).error).toBeNull()
    expect(a.calls).toEqual([['from', 'saved_searches'], ['update', { name: 'New name' }], ['eq', 'id', 's1'], ['eq', 'user_id', 'u1']])
    const b = fakeClient({})
    expect((await deleteSavedSearch(b.client, 'u1', 's1')).error).toBeNull()
    expect(b.calls).toEqual([['from', 'saved_searches'], ['delete'], ['eq', 'id', 's1'], ['eq', 'user_id', 'u1']])
  })
  it('Open goes to the directory with the stored filters', () => {
    expect(savedSearchHref('specialty=oncology&society=ESMO')).toBe('/conferences?specialty=oncology&society=ESMO')
    expect(savedSearchHref('specialty=oncology', { sort: 'newest' })).toBe('/conferences?specialty=oncology&sort=newest')
  })
})

describe('follows', () => {
  it('Community and malformed codes cannot be followed', () => {
    expect(isFollowableSociety('ESMO')).toBe(true)
    expect(isFollowableSociety('Resus Council UK')).toBe(true)
    expect(isFollowableSociety('Community')).toBe(false)
    expect(isFollowableSociety(' ESMO')).toBe(false)
    expect(isFollowableSociety('x'.repeat(65))).toBe(false)
    expect(isFollowableSociety(null)).toBe(false)
  })
  it('following twice is not an error; unfollow is owner-scoped', async () => {
    const dup = fakeClient({ error: { code: '23505' } })
    expect((await followSociety(dup.client, 'u1', 'ESMO')).error).toBeNull()
    expect(dup.calls).toContainEqual(['insert', { user_id: 'u1', society_code: 'ESMO' }])
    const un = fakeClient({})
    expect((await unfollowSociety(un.client, 'u1', 'ESMO')).error).toBeNull()
    expect(un.calls).toEqual([['from', 'user_follows'], ['delete'], ['eq', 'user_id', 'u1'], ['eq', 'society_code', 'ESMO']])
  })
})

describe('alert sections in notifications', () => {
  const sections = [
    { kind: 'specialty', label: 'Oncology', key: ['oncology'], count: 2, names: ['A', 'B'] },
    { kind: 'society', label: 'From societies you follow', key: ['ESMO'], count: 1, names: ['C'] },
    { kind: 'saved_search', label: 'Lung', key: 'society=BTOG', count: 1, names: ['D'], id: 's1' },
  ]
  it('parses what the job writes and drops anything malformed', () => {
    expect(parseNotificationSections(sections)).toHaveLength(3)
    expect(parseNotificationSections(null)).toEqual([])
    expect(parseNotificationSections({ kind: 'society' })).toEqual([])
    expect(parseNotificationSections([{ kind: 'evil', key: ['x'], count: 1 }, { kind: 'society', key: [], count: 1 }, { kind: 'society', key: ['X'], count: 0 }])).toEqual([])
  })
  it('each section links to the directory filtered the same way, newest first', () => {
    const [a, b, c] = parseNotificationSections(sections)
    expect(notificationSectionHref(a)).toBe('/conferences?specialty=oncology&sort=newest')
    expect(notificationSectionHref(b)).toBe('/conferences?society=ESMO&sort=newest')
    expect(notificationSectionHref(c)).toBe('/conferences?society=BTOG&sort=newest')
  })
  it('a section can never lead off the directory, whatever the row holds', () => {
    const [s] = parseNotificationSections([{ kind: 'saved_search', label: 'x', key: '//evil.example/?a=1', count: 1 }])
    expect(notificationSectionHref(s).startsWith('/conferences')).toBe(true)
  })
  it('one section links straight to it; several open the notifications page; old rows unchanged', () => {
    expect(notificationHref({ type: 'new_in_specialty', conference_id: null, title: '2 new events for you', sections })).toBe('/dashboard/notifications')
    expect(notificationHref({ type: 'new_in_specialty', conference_id: null, title: '1 new conference for you', sections: [sections[1]] })).toBe('/conferences?society=ESMO&sort=newest')
    expect(notificationHref({ type: 'new_in_specialty', conference_id: null, title: '3 new Oncology events' })).toBe('/conferences?specialty=oncology&sort=newest')
  })
  it('"for you" titles restate the live count', () => {
    expect(rewriteTitleWithLiveCount('5 new events for you', 2)).toBe('2 new events for you')
    expect(rewriteTitleWithLiveCount('5 new courses for you', 1)).toBe('1 new course for you')
    expect(rewriteTitleWithLiveCount('5 new Oncology events', 3)).toBe('3 new Oncology events')
  })
})
