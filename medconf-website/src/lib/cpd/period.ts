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

function dayBefore(date: string): string {
  const d = new Date(Date.UTC(Number(date.slice(0, 4)), Number(date.slice(5, 7)) - 1, Number(date.slice(8, 10)) - 1))
  return d.toISOString().slice(0, 10)
}

/** Entry dates outside this range (only possible in rows written before the form checked it) never widen the list. */
const LIST_MIN = '1990-01-01'
const LIST_MAX = '2100-12-31'
/** 1990..2100 is 111 calendar years (112 appraisal years); the cap only guards against a logic error. */
const MAX_PERIODS = 120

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
 * Selectable periods, newest first: built backwards from the latest period (the one containing today, or a later
 * entry) to the period of the earliest entry, so the current period is always in the list. Only entry dates within
 * 1990–2100 count towards the range.
 */
export function listPeriods(entries: Pick<CpdEntry, 'start_date'>[], mode: CpdPeriodMode, startMonth: number, today: string): CpdPeriod[] {
  const dates = entries
    .map(e => e.start_date)
    .filter((d): d is string => typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) && d >= LIST_MIN && d <= LIST_MAX)
    .sort()
  const firstDate = dates.length && dates[0] < today ? dates[0] : today
  const lastDate = dates.length && dates[dates.length - 1] > today ? dates[dates.length - 1] : today
  const first = periodContaining(firstDate, mode, startMonth)
  const out: CpdPeriod[] = []
  let cursor = periodContaining(lastDate, mode, startMonth)
  for (let i = 0; i < MAX_PERIODS; i++) {
    out.push(cursor)
    if (cursor.key <= first.key) break
    cursor = periodContaining(dayBefore(cursor.start), mode, startMonth)
  }
  return out
}

export function entriesInPeriod<T extends Pick<CpdEntry, 'start_date'>>(entries: T[], period: Pick<CpdPeriod, 'start' | 'end'>): T[] {
  return entries.filter(e => e.start_date >= period.start && e.start_date <= period.end)
}

/** "2026/27" -> "2026-27" for file names. */
export function periodSlug(period: Pick<CpdPeriod, 'label'>): string {
  return period.label.replace(/[^0-9A-Za-z]+/g, '-')
}
