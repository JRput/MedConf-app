import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  FLAG_FIELDS,
  flagDraftError,
  flagInsertRow,
  flagStatusPatch,
  flagsErrorMessage,
  groupFlags,
  canFlagSociety,
  parseFlags,
} from '../admin/flags'

const MIGRATION = join(__dirname, '../../../../supabase/migrations/20261215000000_event_flags.sql')

describe('FLAG_FIELDS', () => {
  it('matches the CHECK list in the migration', () => {
    const sql = readFileSync(MIGRATION, 'utf8')
    const m = sql.match(/fields <@ ARRAY\[([^\]]+)\]/)
    expect(m).not.toBeNull()
    const listed = [...m![1].matchAll(/'([a-z]+)'/g)].map((x) => x[1])
    expect(listed).toEqual([...FLAG_FIELDS])
  })
})

describe('flagDraftError', () => {
  it('needs at least one field', () => {
    expect(flagDraftError({ fields: [], note: 'x' })).toMatch(/at least one/)
  })
  it('needs a note when "other" is ticked', () => {
    expect(flagDraftError({ fields: ['other'], note: '  ' })).toMatch(/note/)
    expect(flagDraftError({ fields: ['other'], note: 'Wrong society' })).toBeNull()
  })
  it('accepts a field with no note', () => {
    expect(flagDraftError({ fields: ['pricing'], note: '' })).toBeNull()
  })
  it('refuses an over-long note', () => {
    expect(flagDraftError({ fields: ['pricing'], note: 'a'.repeat(2001) })).toMatch(/under/)
  })
})

describe('flagInsertRow', () => {
  it('orders and dedupes fields and blanks an empty note', () => {
    expect(flagInsertRow({ kind: 'event', conferenceId: 7 }, { fields: ['pricing', 'venue', 'pricing'], note: '  ' })).toEqual({
      conference_id: 7,
      society: null,
      fields: ['venue', 'pricing'],
      note: null,
    })
  })
  it('trims the note', () => {
    expect(flagInsertRow({ kind: 'event', conferenceId: 7 }, { fields: ['pricing'], note: ' fee is £450 ' }).note).toBe('fee is £450')
  })
})

describe('flagInsertRow for a society', () => {
  it('sets society and leaves conference_id null', () => {
    expect(flagInsertRow({ kind: 'society', society: 'RCEM' }, { fields: ['pricing'], note: 'most prices missing' })).toEqual({
      conference_id: null,
      society: 'RCEM',
      fields: ['pricing'],
      note: 'most prices missing',
    })
  })
  it('never offers the Community group', () => {
    expect(canFlagSociety('Community')).toBe(false)
    expect(canFlagSociety('RCEM')).toBe(true)
    expect(canFlagSociety(null)).toBe(false)
  })
})

describe('flagStatusPatch', () => {
  const now = new Date('2026-12-15T21:00:00Z')
  it('stamps resolved_at when closing', () => {
    expect(flagStatusPatch('fixed', ' map updated ', now)).toEqual({
      status: 'fixed',
      resolved_at: '2026-12-15T21:00:00.000Z',
      resolution_note: 'map updated',
    })
  })
  it('clears resolution on reopen', () => {
    expect(flagStatusPatch('open', 'x', now)).toEqual({ status: 'open', resolved_at: null, resolution_note: null })
  })
})

const row = (o: Record<string, unknown>) => ({
  id: 1,
  conference_id: 10,
  fields: ['pricing'],
  note: null,
  status: 'open',
  resolution_note: null,
  created_at: '2026-12-15T10:00:00Z',
  resolved_at: null,
  conference_name: 'ESMO 2027',
  start_date: '2027-10-01',
  archived: false,
  source_url: 'https://example.org/e',
  source_id: 17,
  source_name: 'ESMO',
  society: 'ESMO',
  ...o,
})

describe('parseFlags', () => {
  it('reads good rows and drops malformed ones', () => {
    const out = parseFlags([row({}), row({ id: 'x' }), row({ status: 'weird' }), null, row({ id: '2', fields: ['venue', 'bogus'] })])
    expect(out.map((f) => f.id)).toEqual([1, 2])
    expect(out[1].fields).toEqual(['venue'])
  })
  it('returns [] for non-arrays', () => {
    expect(parseFlags(null)).toEqual([])
  })
})

describe('parseFlags with society flags', () => {
  it('reads a society flag and drops target-less rows', () => {
    const out = parseFlags([
      row({ id: 5, kind: 'society', conference_id: null, flag_society: 'RCEM', society: 'RCEM', society_sources: ['6 RCEM events', '7 RCEM on-demand'], conference_name: null, source_id: null, source_name: null }),
      row({ id: 6, kind: 'society', conference_id: null, flag_society: null }),
      row({ id: 7, conference_id: null }),
    ])
    expect(out.map((f) => f.id)).toEqual([5])
    expect(out[0]).toMatchObject({ kind: 'society', conferenceId: null, flagSociety: 'RCEM', societySources: ['6 RCEM events', '7 RCEM on-demand'] })
  })
})

describe('groupFlags', () => {
  it('groups by society, puts society flags first, counts fields and sources', () => {
    const flags = parseFlags([
      row({ id: 1, source_id: 6, source_name: 'RCEM events', society: 'RCEM', fields: ['pricing'] }),
      row({ id: 2, source_id: 30, source_name: 'RCPE', society: 'RCPE', fields: ['venue'] }),
      row({ id: 3, source_id: 7, source_name: 'RCEM on-demand', society: 'RCEM', fields: ['pricing', 'venue'], created_at: '2026-12-15T11:00:00Z' }),
      row({ id: 4, kind: 'society', conference_id: null, flag_society: 'RCEM', society: 'RCEM', society_sources: ['6 RCEM events', '7 RCEM on-demand', '8 RCEM courses'], source_id: null, source_name: null, fields: ['pricing'] }),
    ])
    const g = groupFlags(flags)
    expect(g.map((x) => x.label)).toEqual(['RCEM', 'RCPE'])
    expect(g[0].societyFlags.map((f) => f.id)).toEqual([4])
    expect(g[0].eventFlags.map((f) => f.id)).toEqual([3, 1])
    expect(g[0].fieldCounts).toEqual({ pricing: 3, venue: 1 })
    expect(g[0].sources).toEqual(['6 RCEM events', '7 RCEM on-demand', '8 RCEM courses'])
  })
})

describe('society migration', () => {
  it('requires exactly one target and keeps the admin check', () => {
    const sql = readFileSync(join(__dirname, '../../../../supabase/migrations/20261216000000_event_flags_society.sql'), 'utf8')
    expect(sql).toMatch(/CHECK \(\(conference_id IS NULL\) <> \(society IS NULL\)\)/)
    expect(sql).toMatch(/IF NOT public\.is_admin\(\) THEN/)
    expect(sql).toMatch(/REVOKE EXECUTE ON FUNCTION public\.admin_event_flags\(text\) FROM PUBLIC, anon/)
    expect(sql).not.toMatch(/GRANT[^;]*TO[^;]*anon/)
  })
})

describe('flagsErrorMessage', () => {
  it('maps known codes and never leaks raw text', () => {
    expect(flagsErrorMessage({ code: '42501', message: 'admin only' })).toMatch(/Only admins/)
    expect(flagsErrorMessage({ code: 'PGRST202' })).toMatch(/not set up/)
    expect(flagsErrorMessage({ code: 'XX', message: 'secret detail' })).not.toMatch(/secret/)
  })
})
