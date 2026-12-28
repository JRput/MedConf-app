// src/components/mediconnect-teaser/seating.ts
//
// The seating plan behind the "MediConnect, coming soon" illustration: three curved rows round an event, and the
// invented people who sit in them (initials only, as on the homepage's MediConnect frame). Pure data and geometry, no
// DOM, so it is unit-tested. Every length is a share of the hall's own width (1 unit = 1cqw in teaser.module.css).

export const HALL_CENTRE = { x: 50, y: 64 }
/** Height of the seating above the event card. */
export const HALL_HEIGHT = 60

interface Row {
  r: number
  from: number
  to: number
  seats: number
}

/** Inner to outer. Angles in degrees, measured from the left-hand end of the row. */
export const ROWS: readonly Row[] = [
  { r: 27, from: 15, to: 165, seats: 6 },
  { r: 40, from: 20, to: 160, seats: 8 },
  { r: 53, from: 30, to: 150, seats: 10 },
]

export interface Seat {
  key: string
  x: number
  y: number
}

const round = (n: number) => Math.round(n * 100) / 100

export function seatAt(row: number, index: number): Seat {
  const { r, from, to, seats } = ROWS[row]
  const a = ((from + ((to - from) * index) / (seats - 1)) * Math.PI) / 180
  return { key: `${row}-${index}`, x: round(HALL_CENTRE.x - r * Math.cos(a)), y: round(HALL_CENTRE.y - r * Math.sin(a)) }
}

export const SEATS: readonly Seat[] = ROWS.flatMap((row, i) => Array.from({ length: row.seats }, (_, j) => seatAt(i, j)))

export interface HallPerson extends Seat {
  initials: string
  /** Avatar tint, 1 to 4 (the homepage illustration's set). */
  tint: 1 | 2 | 3 | 4
  /** Matches the two filters picked in the third step. */
  match: boolean
  role: 'you' | 'met' | 'other'
}

type Raw = [initials: string, row: number, index: number, tint: 1 | 2 | 3 | 4, match?: boolean]

// AK, RM, SO and JP are the four faces of the homepage frame; with the other eight they are its "12 colleagues going".
const OTHERS: Raw[] = [
  ['RM', 0, 3, 2],
  ['AK', 1, 2, 1],
  ['SO', 1, 5, 3, true],
  ['JP', 2, 4, 4],
  ['LB', 0, 0, 3],
  ['MC', 1, 3, 2],
  ['NT', 2, 1, 1, true],
  ['DW', 1, 7, 4],
  ['FH', 2, 6, 1],
  ['TP', 0, 5, 2],
  ['EG', 2, 8, 4, true],
  ['HS', 1, 0, 1],
]

export const YOU: HallPerson = { ...seatAt(0, 2), initials: 'You', tint: 1, match: false, role: 'you' }

export const COLLEAGUES: readonly HallPerson[] = OTHERS.map(([initials, row, index, tint, match]) => ({
  ...seatAt(row, index),
  initials,
  tint,
  match: match ?? false,
  role: initials === 'SO' ? 'met' : 'other',
}))

export const PEOPLE: readonly HallPerson[] = [YOU, ...COLLEAGUES]

/** Where the two people meet in the last step: in front of the inner row, just above the event card. */
const MEET: Record<'you' | 'met', { x: number; y: number }> = { you: { x: 39.5, y: 50.5 }, met: { x: 60.5, y: 50.5 } }

/** Offsets each face moves by (cqw): out of the hall, and to the meeting point. */
export function faceOffsets(p: HallPerson) {
  const dx = p.x - HALL_CENTRE.x
  const dy = p.y - HALL_CENTRE.y
  const len = Math.hypot(dx, dy) || 1
  const meet = p.role === 'other' ? p : MEET[p.role]
  return {
    outX: round((dx / len) * 24),
    outY: round((dy / len) * 14),
    meetX: round(meet.x - p.x),
    meetY: round(meet.y - p.y),
  }
}

/** Furthest a face drifts from its seat in the hero, either way on each axis (cqw). */
export const DRIFT_MAX = 1.3

/**
 * The hero's idle movement: each face shifts a little about its own seat, side to side and up and down at two different
 * speeds, so the path never looks like a loop and no two people move together. Fixed numbers, not random: the server
 * and the browser must agree. A negative start puts everyone mid-movement from the first frame.
 */
export function driftOf(i: number) {
  return {
    x: round((i % 2 ? 1 : -1) * (0.7 + ((i * 5) % 4) * 0.12)),
    y: round((i % 3 ? 1 : -1) * (0.85 + ((i * 7) % 4) * 0.15)),
    xSeconds: round(4.6 + ((i * 3) % 7) * 0.45),
    ySeconds: round(3.7 + ((i * 5) % 6) * 0.4),
    startSeconds: round(-((i * 1.9) % 7)),
  }
}
