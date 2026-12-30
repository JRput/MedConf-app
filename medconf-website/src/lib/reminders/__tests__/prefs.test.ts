import { describe, it, expect, vi } from 'vitest'
import { autoRemindPrefsFromRow, saveAutoRemindPref, AUTO_REMIND_LABELS } from '../prefs'

describe('autoRemindPrefsFromRow', () => {
  it('treats a missing row as all on', () => {
    expect(autoRemindPrefsFromRow(null)).toEqual({ auto_remind_abstract: true, auto_remind_early_bird: true, auto_remind_start: true })
  })
  it('keeps explicit false and defaults null to on', () => {
    expect(autoRemindPrefsFromRow({ auto_remind_abstract: false, auto_remind_early_bird: null })).toEqual({
      auto_remind_abstract: false,
      auto_remind_early_bird: true,
      auto_remind_start: true,
    })
  })
})

describe('saveAutoRemindPref', () => {
  it('upserts only the one column, keyed by user id', async () => {
    const upsert = vi.fn().mockResolvedValue({ error: null })
    const client = { from: vi.fn(() => ({ upsert })) }
    const r = await saveAutoRemindPref(client, 'u1', 'auto_remind_start', false)
    expect(client.from).toHaveBeenCalledWith('notification_preferences')
    expect(upsert).toHaveBeenCalledWith({ id: 'u1', auto_remind_start: false }, { onConflict: 'id' })
    expect(r.ok).toBe(true)
  })
  it('reports failure on an error or a throw', async () => {
    expect((await saveAutoRemindPref({ from: () => ({ upsert: async () => ({ error: { message: 'x' } }) }) }, 'u1', 'auto_remind_start', true)).ok).toBe(false)
    expect((await saveAutoRemindPref({ from: () => ({ upsert: () => { throw new Error('x') } }) }, 'u1', 'auto_remind_start', true)).ok).toBe(false)
  })
})

describe('labels', () => {
  it('match the owner copy', () => {
    expect(Object.values(AUTO_REMIND_LABELS)).toEqual([
      'The day abstracts open, and 7 days before the deadline',
      '7 days before early-bird prices end',
      '3 days before the event starts',
    ])
  })
})
