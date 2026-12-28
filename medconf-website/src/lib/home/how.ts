// src/lib/home/how.ts
//
// "How it works" (mockup E, from C's route line + D's live demo): the four stops and the pure maths behind the
// sticky stage. Kept free of the DOM so it is unit-tested; the client island (HowStage) only feeds it numbers
// from IntersectionObserver entries.

export interface HowStop {
  num: string
  title: string
  /** Body copy; `{events}` is replaced with the live event count. */
  body: string
  /** Extra small print (MediConnect rules). */
  fine?: string
  /** Lead-in shown in bold before the body (MediConnect). */
  lead?: string
  /** A page that says more about this stop (MediConnect). */
  link?: { href: string; label: string }
  /** Not built yet: dashed segment + "Coming soon". */
  soon?: boolean
}

export const HOW_STOPS: readonly HowStop[] = [
  { num: '01', title: 'Find', body: 'Search {events} events by specialty, place, date and price.' },
  { num: '02', title: 'Track', body: 'Save it. Get reminders, and add the key dates to Google Calendar or Apple Calendar.' },
  { num: '03', title: 'Log', body: 'Record your CPD points and reflections, then export a PDF or CSV for appraisal.' },
  {
    num: '04',
    title: 'Connect',
    lead: 'MediConnect.',
    body: 'Mark Going or Interested, see who else is going and send a connect request with a note.',
    fine: 'Counts show from 3 people. Members only. No chat yet.',
    link: { href: '/mediconnect', label: 'See what’s coming' },
    soon: true,
  },
]

export function stopBody(stop: HowStop, events: number): string {
  return stop.body.replace('{events}', events.toLocaleString('en-GB'))
}

/** Screen-reader line for each demo step (announced only when the visitor picks a stop). */
export const HOW_STEP_SAY: readonly string[] = [
  'Step 1 of 4, Find: the filters Oncology, UK and Next 3 months narrow the list to 38 events. Illustration with invented events.',
  'Step 2 of 4, Track: the Oncology Congress is saved with the toast Saved, we will remind you before its key dates, with an Undo action, and Add to calendar offers Google Calendar, Apple Calendar and Download .ics.',
  'Step 3 of 4, Log: the key dates run from today to the start date, then I attended, add to CPD log, puts the event in your CPD log and shows the toast Added to your CPD log.',
  'Step 4 of 4, Connect, coming soon: MediConnect shows 12 colleagues going and the visitor marks Going.',
]

export type HowMode = 'sticky' | 'panel' | 'stacked'

/** Desktop + motion = sticky stage; desktop + reduced motion = still panel; phones and tablets = stacked frames. */
export function howMode(env: { desktop: boolean; reducedMotion: boolean }): HowMode {
  if (!env.desktop) return 'stacked'
  return env.reducedMotion ? 'panel' : 'sticky'
}

const clamp01 = (x: number) => (Number.isFinite(x) ? Math.max(0, Math.min(1, x)) : 0)

/**
 * The four sentinels are equal and contiguous, so ONE entry fixes the whole state: where the reading line sits in
 * the track. Returns each stop's progress (0..1). `top` and `height` are the observed sentinel's rect.
 */
export function progressFromSentinel(k: number, top: number, height: number, line: number, count = 4): number[] {
  const h = height > 0 ? height : 1
  const top0 = top - k * h
  return Array.from({ length: count }, (_, j) => clamp01((line - (top0 + j * h)) / h))
}

/** The lit stop: the last one whose segment the reading line has entered (0 before the first). */
export function stepFromProgress(prog: readonly number[]): number {
  let n = 0
  for (let k = 1; k < prog.length; k++) if (prog[k] > 0) n = k
  return n
}

/** Segment fills between the stops (three segments for four stops): segment k fills with stop k's progress. */
export function segmentFills(prog: readonly number[]): number[] {
  return prog.slice(0, Math.max(0, prog.length - 1)).map(clamp01)
}

/** Panel mode (no scroll driving): the segments before the picked stop are full. */
export function fillsForStep(step: number, count = 4): number[] {
  return Array.from({ length: count - 1 }, (_, j) => (j < step ? 1 : 0))
}
