// Brief D — CPD year periods. Pure: dates are YYYY-MM-DD strings, no timezone maths.
import type { CpdEntry } from './types'

export type CpdPeriodMode = 'calendar' | 'appraisal'

export interface CpdPeriod {
  /** Start date, YYYY-MM-DD. Unique per mode + start month, so it doubles as a React key. */
  key: string
  /** "2026" (calendar year) or "2026/27" (appraisal year). */
  label: string
  start: string
  end: string
}

export const DEFAULT_YEAR_START_MONTH = 4

const pad = (n: number) => String(n).padStart(2, '0')

export function normaliseStartMonth(m: unknown): number {
  const n = typeof m === 'number' ? m : Number(m)
  return Number.isInteger(n) && n >= 1 && n <= 12 ? n : DEFAULT_YEAR_START_MONTH
}

function lastDay(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

function dayAfter(date: string): string {
  const d = new Date(Date.UTC(Number(date.slice(0, 4)), Number(date.slice(5, 7)) - 1, Number(date.slice(8, 10)) + 1))
  return d.toISOString().slice(0, 10)
}

function periodStartingIn(startYear: number, month: number): CpdPeriod {
  if (month === 1) {
    return { key: `${startYear}-01-01`, label: String(startYear), start: `${startYear}-01-01`, end: `${startYear}-12-31` }
  }
  const endYear = startYear + 1
  const endMonth = month - 1
  return {
    key: `${startYear}-${pad(month)}-01`,
    label: `${startYear}/${pad(endYear % 100)}`,
    start: `${startYear}-${pad(month)}-01`,
    end: `${endYear}-${pad(endMonth)}-${pad(lastDay(endYear, endMonth))}`,
  }
}

/** The period of the given mode that contains `date` (YYYY-MM-DD). */
export function periodContaining(date: string, mode: CpdPeriodMode, startMonth: number): CpdPeriod {
  const y = Number(date.slice(0, 4))
  const m = Number(date.slice(5, 7))
  if (mode === 'calendar') return periodStartingIn(y, 1)
  const sm = normaliseStartMonth(startMonth)
  return periodStartingIn(m >= sm ? y : y - 1, sm)
}

/**
 * Selectable periods, newest first: from the period of the earliest entry (or
 * the current one) to the period containing today (or a later entry).
 */
export function listPeriods(entries: Pick<CpdEntry, 'start_date'>[], mode: CpdPeriodMode, startMonth: number, today: string): CpdPeriod[] {
  const dates = entries.map(e => e.start_date).filter(Boolean).sort()
  const first = periodContaining(dates.length && dates[0] < today ? dates[0] : today, mode, startMonth)
  const lastDate = dates.length && dates[dates.length - 1] > today ? dates[dates.length - 1] : today
  const last = periodContaining(lastDate, mode, startMonth)
  const out: CpdPeriod[] = []
  let cursor = first
  for (let i = 0; i < 100; i++) {
    out.push(cursor)
    if (cursor.key >= last.key) break
    cursor = periodContaining(dayAfter(cursor.end), mode, startMonth)
  }
  return out.reverse()
}

export function entriesInPeriod<T extends Pick<CpdEntry, 'start_date'>>(entries: T[], period: Pick<CpdPeriod, 'start' | 'end'>): T[] {
  return entries.filter(e => e.start_date >= period.start && e.start_date <= period.end)
}

/** "2026/27" -> "2026-27" for file names. */
export function periodSlug(period: Pick<CpdPeriod, 'label'>): string {
  return period.label.replace(/[^0-9A-Za-z]+/g, '-')
}
