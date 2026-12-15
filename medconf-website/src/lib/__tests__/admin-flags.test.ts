import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  FLAG_FIELDS,
  flagDraftError,
  flagInsertRow,
  flagStatusPatch,
  flagsErrorMessage,
  groupFlagsBySource,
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
    expect(flagInsertRow(7, { fields: ['pricing', 'venue', 'pricing'], note: '  ' })).toEqual({
      conference_id: 7,
      fields: ['venue', 'pricing'],
      note: null,
    })
  })
  it('trims the note', () => {
    expect(flagInsertRow(7, { fields: ['pricing'], note: ' fee is £450 ' }).note).toBe('fee is £450')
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

describe('groupFlagsBySource', () => {
  it('groups, counts fields and sorts busiest source first', () => {
    const flags = parseFlags([
      row({ id: 1, source_id: 17, source_name: 'ESMO', fields: ['pricing'] }),
      row({ id: 2, source_id: 30, source_name: 'RCPE', fields: ['venue'] }),
      row({ id: 3, source_id: 17, source_name: 'ESMO', fields: ['pricing', 'venue'], created_at: '2026-12-15T11:00:00Z' }),
    ])
    const g = groupFlagsBySource(flags)
    expect(g.map((x) => x.sourceName)).toEqual(['ESMO', 'RCPE'])
    expect(g[0].flags.map((f) => f.id)).toEqual([3, 1])
    expect(g[0].fieldCounts).toEqual({ pricing: 2, venue: 1 })
  })
})

describe('flagsErrorMessage', () => {
  it('maps known codes and never leaks raw text', () => {
    expect(flagsErrorMessage({ code: '42501', message: 'admin only' })).toMatch(/Only admins/)
    expect(flagsErrorMessage({ code: 'PGRST202' })).toMatch(/not set up/)
    expect(flagsErrorMessage({ code: 'XX', message: 'secret detail' })).not.toMatch(/secret/)
  })
})
