import { describe, it, expect } from 'vitest'
import { switchOffPatch, partitionReminders, findSlot } from '../helpers'
import { reminderErrorMessage, REMINDER_DUPLICATE, REMINDER_SAVE_FAILED } from '../errors'
import type { UserReminder } from '@/lib/types'

const row = (o: Partial<UserReminder>): UserReminder => ({
  id: 'r', user_id: 'u', conference_id: 1, reminder_type: 'conference_start', lead_time_days: 7,
  target_date: '2027-01-20', scheduled_for: '2027-01-13', status: 'scheduled', source: 'auto',
  sent_at: null, created_at: '', updated_at: '', ...o,
})

describe('switchOffPatch', () => {
  it('cancels and hands the row to the user so the auto upsert never revives it', () => {
    const p = switchOffPatch(new Date('2026-12-05T10:00:00Z'))
    expect(p.status).toBe('cancelled')
    expect(p.source).toBe('manual')
    expect(p.updated_at).toBe('2026-12-05T10:00:00.000Z')
  })
})

describe('partitionReminders', () => {
  it('lists a switched-off row under the user\'s own reminders, not "Set automatically"', () => {
    const live = row({ id: 'a' })
    const off = row({ id: 'b', ...switchOffPatch() })
    const { auto, own } = partitionReminders([live, off])
    expect(auto.map((r) => r.id)).toEqual(['a'])
    expect(own.map((r) => r.id)).toEqual(['b'])
  })
})

describe('findSlot', () => {
  it('matches on type and lead time even when the target date differs', () => {
    const cancelled = row({ id: 'c', status: 'cancelled', source: 'manual', target_date: '2027-02-01' })
    expect(findSlot([cancelled], 'conference_start', 7)?.id).toBe('c')
  })
  it('does not match a different type or lead time', () => {
    const r = row({})
    expect(findSlot([r], 'abstract_deadline', 7)).toBeUndefined()
    expect(findSlot([r], 'conference_start', 3)).toBeUndefined()
  })
})

describe('reminderErrorMessage', () => {
  it('maps a unique violation to the duplicate copy', () => expect(reminderErrorMessage({ code: '23505' })).toBe(REMINDER_DUPLICATE))
  it('never returns raw text for anything else', () => {
    expect(reminderErrorMessage({ code: '42501', message: 'new row violates row-level security policy' } as never)).toBe(REMINDER_SAVE_FAILED)
    expect(reminderErrorMessage(null)).toBe(REMINDER_SAVE_FAILED)
  })
})
