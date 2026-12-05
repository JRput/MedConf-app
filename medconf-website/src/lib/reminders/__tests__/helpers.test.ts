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

describe('partitionReminders with the saved flag', () => {
  const autoScheduled = row({ id: 'as', source: 'auto', status: 'scheduled' })
  const autoCancelled = row({ id: 'ac', source: 'auto', status: 'cancelled' })
  const autoSent = row({ id: 'asent', source: 'auto', status: 'sent' })
  const manualCancelled = row({ id: 'mc', source: 'manual', status: 'cancelled' })
  const all = [autoScheduled, autoCancelled, autoSent, manualCancelled]

  it('saved: unchanged (auto-scheduled up top, everything else in own)', () => {
    const { auto, own } = partitionReminders(all, true)
    expect(auto.map((r) => r.id)).toEqual(['as'])
    expect(own.map((r) => r.id)).toEqual(['ac', 'asent', 'mc'])
  })
  it('defaults to saved', () => {
    expect(partitionReminders(all)).toEqual(partitionReminders(all, true))
  })
  it('unsaved: auto-cancelled and auto-scheduled rows are hidden', () => {
    const { auto, own } = partitionReminders(all, false)
    expect(auto).toEqual([])
    expect(own.map((r) => r.id)).not.toContain('ac')
    expect(own.map((r) => r.id)).not.toContain('as')
  })
  it('unsaved: manual switched-off rows and sent history stay', () => {
    const { own } = partitionReminders(all, false)
    expect(own.map((r) => r.id)).toEqual(['asent', 'mc'])
  })
})

describe('unsave without a reload', () => {
  it('the same rows re-partition when saved flips true -> false (stale auto row hidden at once)', () => {
    const rows = [row({ id: 'as', source: 'auto', status: 'scheduled' }), row({ id: 'm', source: 'manual', status: 'scheduled', lead_time_days: 3 })]
    expect(partitionReminders(rows, true).auto.map((r) => r.id)).toEqual(['as'])
    const after = partitionReminders(rows, false)
    expect(after.auto).toEqual([])
    expect(after.own.map((r) => r.id)).toEqual(['m'])
  })
})
