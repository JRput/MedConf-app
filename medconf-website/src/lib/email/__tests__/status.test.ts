import { describe, it, expect, vi } from 'vitest'
import { emailStatus, emailSwitchState, emailPrefsFromRow, saveEmailPref, EMAIL_TEST_NOTE } from '../status'

describe('emailStatus', () => {
  it('defaults to coming_soon', () => {
    expect(emailStatus(undefined)).toBe('coming_soon')
    expect(emailStatus('')).toBe('coming_soon')
    expect(emailStatus('yes')).toBe('coming_soon')
  })
  it('is live only for "live"', () => {
    expect(emailStatus('live')).toBe('live')
    expect(emailStatus(' LIVE ')).toBe('live')
  })
})

describe('emailSwitchState', () => {
  it('disables the switches for non-admins and while the admin check loads when not live', () => {
    expect(emailSwitchState('coming_soon', false)).toEqual({ disabled: true, note: 'Coming soon' })
    expect(emailSwitchState('coming_soon', null).disabled).toBe(true)
  })
  it('lets admins toggle in test mode with the note', () => {
    expect(emailSwitchState('coming_soon', true)).toEqual({ disabled: false, note: EMAIL_TEST_NOTE })
  })
  it('enables everyone when live, with no note', () => {
    expect(emailSwitchState('live', false)).toEqual({ disabled: false, note: null })
  })
})

describe('emailPrefsFromRow', () => {
  it('is off for a missing row or null columns', () => {
    expect(emailPrefsFromRow(null)).toEqual({ email_digest: false, email_reminders: false })
    expect(emailPrefsFromRow({ email_digest: null })).toEqual({ email_digest: false, email_reminders: false })
    expect(emailPrefsFromRow({ email_digest: true, email_reminders: false })).toEqual({ email_digest: true, email_reminders: false })
  })
})

describe('saveEmailPref', () => {
  it('upserts keyed by the user id only', async () => {
    const upsert = vi.fn().mockResolvedValue({ error: null })
    const from = vi.fn().mockReturnValue({ upsert })
    const r = await saveEmailPref({ from }, 'u1', 'email_digest', true)
    expect(r.ok).toBe(true)
    expect(from).toHaveBeenCalledWith('notification_preferences')
    expect(upsert).toHaveBeenCalledWith({ id: 'u1', email_digest: true }, { onConflict: 'id' })
  })
  it('reports failure on error or throw', async () => {
    const bad = { from: () => ({ upsert: async () => ({ error: { code: 'x' } }) }) }
    expect((await saveEmailPref(bad, 'u', 'email_reminders', true)).ok).toBe(false)
    const boom = { from: () => ({ upsert: () => { throw new Error('x') } }) }
    expect((await saveEmailPref(boom, 'u', 'email_reminders', true)).ok).toBe(false)
  })
})
