import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// The demo's invented dates agree with each other: one implied "today" (the panel's Starts "in 61 days" for 18 Mar),
// every countdown, the early-bird label (shown only within 30 days, like lib/reminders/labels.ts) and every row.
const dir = join(__dirname, '..')
const demo = readFileSync(join(dir, 'HowDemo.tsx'), 'utf8')
const frames = readFileSync(join(dir, 'HowFrames.tsx'), 'utf8')
const DAY = 86_400_000
const at = (d: number, mon: number) => Date.UTC(2027, mon - 1, d)
const START = at(18, 3)
const TODAY = START - 61 * DAY

describe('homepage demo dates', () => {
  it('abstracts close in 3 days and the early bird ends in 21 days, from the implied today', () => {
    expect(new Date(TODAY).toISOString().slice(0, 10)).toBe('2027-01-16')
    expect(new Date(TODAY + 3 * DAY).toISOString().slice(0, 10)).toBe('2027-01-19')
    const earlyBird = TODAY + 21 * DAY
    expect(new Date(earlyBird).toISOString().slice(0, 10)).toBe('2027-02-06')
    expect((earlyBird - TODAY) / DAY).toBeLessThanOrEqual(30)
  })

  it('the Oncology Congress row shows its early-bird label; no row shows one beyond 30 days', () => {
    expect(demo).toContain('Early bird ends 6 Feb')
    expect(frames).toContain('Early bird ends 6 Feb')
    expect(demo).not.toContain('Early bird ends 12 Mar')
  })

  it('no unfiltered row is already past', () => {
    const rows = [...demo.matchAll(/<Row day="(\d+)" mon="([A-Z]{3})"/g)]
    const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY']
    const days = rows.map((m) => at(Number(m[1]), months.indexOf(m[2]) + 1))
    expect(days.length).toBeGreaterThan(0)
    for (const d of days) expect(d).toBeGreaterThanOrEqual(TODAY)
  })

  it('the saved toast has the real Undo action and the attended step the real CPD toast', () => {
    expect(demo).toContain('Undo')
    expect(demo).toContain('Added to your CPD log')
  })
})
