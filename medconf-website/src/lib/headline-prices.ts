// src/lib/headline-prices.ts
// Brief F §F3 "Headline prices": pick up to three prices from an event's stored tiers for the short
// summary shown above the full fee table (event page) and on the directory card.
//
// Rules (every one is a refusal to guess):
//  - Only tiers of the whole event (session_id null) with a usable currency and a finite amount.
//  - A label must be FULLY understood. It is split into words; every word has to be a known
//    price-category word (consultant, trainee, student, member, early, late, ...) or a neutral word
//    (registration, fee, rate, ...). One unknown word ("Bronze", "Patient", "Industry", "Hotel",
//    "Dinner", "Day") and the tier is ignored. Nothing is inferred from the price itself.
//  - Three slots: standard/consultant, trainee/concession, student. Member vs non-member is shown
//    only when BOTH exist for the standard audience.
//  - The price of the CURRENT booking phase (early / late / regular) by today's date against the tier's
//    early_bird_deadline, or an "until 14 January 2027" / "from 15 January 2027" date in the label.
//    A tier whose window is known to have closed is dropped. When two phases remain and nothing in the
//    data says which one is current, that slot is left out.
//  - No standard price = no summary at all (a lone "Student £50" would mislead).
//  - Virtual-labelled tiers are ignored when in-person or unlabelled tiers exist.
//  - FW9 (BTOG #1628, owner ruling 2026-12-09): "<Full | Standard | Concessionary | Reduced> rate for <who>" is read
//    as that category with an eligibility list. Every word of the list must still be understood; a full / standard rate
//    must name doctors (consultants, Drs ...) and no nurse / AHP group, a concession must name doctors or trainees.
//    "Concessionary rate for ... Drs before CCT completion including Medical Students" -> trainee / concession slot;
//    "Full rate for Drs with CCT - Consultants, ..." -> standard. Day rates and industry rates stay unmapped.
// Output shows nothing (an empty array) whenever the tiers cannot be mapped.

import { formatMoney, parseIsoDate } from './format'
import { normaliseCurrency } from './conference-helpers'
import type { PricingTier } from './types'

export type HeadlineKey = 'standard' | 'member' | 'non_member' | 'trainee' | 'student'

export interface HeadlinePrice {
  key: HeadlineKey
  /** "Standard", "Member", "Non-member", "Trainee", "Trainee (member)", "Student". */
  label: string
  amount: number
  currency: string
  /** Money as displayed ("£450", "€1,200", "Free"). */
  text: string
  /** Booking phase of the chosen tier; null = the regular / unlabelled price. */
  phase: 'early' | 'late' | null
  /** "Early bird until 14 Jan" / "Early bird" / "Late registration"; null for the regular price. */
  note: string | null
}

export type HeadlineTier = Pick<PricingTier, 'tier_label' | 'price_gbp' | 'currency'> &
  Partial<Pick<PricingTier, 'session_id' | 'is_early_bird' | 'early_bird_deadline'>>

type Audience = 'standard' | 'trainee' | 'student'
type Membership = 'member' | 'non_member' | null
type Phase = 'early' | 'late' | 'regular'

interface Parsed {
  audience: Audience
  membership: Membership
  phase: Phase
  /** Last day the tier can be bought (YYYY-MM-DD), when known. */
  until: string | null
  /** First day the tier can be bought, when known. */
  from: string | null
  virtual: boolean
}

interface Candidate {
  tier: HeadlineTier
  amount: number
  currency: string
  p: Parsed
}

// Optional add-ons (lunch, dinner, workshop...) are never a headline price. Same word list as the
// fee table's "Optional add-ons" fold-away.
export const ADD_ON_TOKEN_RE = /\b(?:lunch|dinner|reception|banquet|gala|workshop|masterclass|networking|add[-\s]?on|extras?|social)\b|\(optional\)/i

const MONTHS: Record<string, number> = {
  jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12,
}
const DATE_SRC = String.raw`(\d{1,2})(?:st|nd|rd|th)?\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?,?\s+(\d{4})`
const UNTIL_RE = new RegExp(String.raw`\b(?:until|till|by|before|ends?|ending)\s+${DATE_SRC}`, 'i')
const FROM_RE = new RegExp(String.raw`\b(?:from|starting|opens?)\s+${DATE_SRC}`, 'i')

function isoFromMatch(m: RegExpMatchArray): string | null {
  const day = Number(m[1])
  const month = MONTHS[m[2].slice(0, 3).toLowerCase()]
  const year = Number(m[3])
  if (!month || day < 1 || day > 31 || year < 2000 || year > 2100) return null
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

/** The closing date ("until / by / before 14 January 2027") written in a tier label, as ISO; null when there is none. */
export function labelUntil(label: string | null | undefined): string | null {
  const m = UNTIL_RE.exec(' ' + (label ?? '') + ' ')
  return m ? isoFromMatch(m) : null
}

const TRAINEE_WORDS = new Set([
  'trainee', 'trainees', 'training', 'registrar', 'registrars', 'resident', 'residents', 'junior', 'spr',
  'st', 'ct', 'fy', 'foundation', 'concession', 'concessions', 'concessionary', 'ecr',
])
const STUDENT_WORDS = new Set(['student', 'students', 'undergraduate', 'undergraduates', 'undergrad'])
const STANDARD_WORDS = new Set([
  'consultant', 'consultants', 'gp', 'gps', 'physician', 'physicians', 'doctor', 'doctors', 'surgeon', 'surgeons',
  'clinician', 'clinicians', 'professional', 'professionals',
])
const MEMBER_WORDS = new Set(['member', 'members'])
const NEUTRAL_WORDS = new Set([
  'registration', 'registrations', 'fee', 'fees', 'rate', 'rates', 'price', 'prices', 'ticket', 'tickets', 'pass',
  'delegate', 'delegates', 'attendee', 'attendees', 'participant', 'participants', 'general', 'standard', 'regular',
  'full', 'basic', 'medical', 'the', 'a', 'an', 'for', 'and', 'or', 'of', 'in', 'at', 'event', 'conference', 'congress',
])
// FW9: "<category> rate for <eligibility list>" (see the header). The list may also use these words.
const ELIGIBILITY_HEAD_RE = /^\s*(full|standard|concession(?:s|ary|al)?|reduced)\s+(?:rate|fee|price|registration)s?\s+for\s+(.+)$/
const ELIGIBILITY_WORDS = new Set([
  'all', 'other', 'senior', 'academic', 'professor', 'professors', 'personnel', 'staff', 'cct', 'before', 'after', 'with',
  'completion', 'including', 'screening', 'clinical', 'trial', 'trials', 'nurse', 'nurses', 'ahp', 'ahps', 'allied', 'health',
])
const DOCTOR_WORDS = new Set([...STANDARD_WORDS, 'dr', 'drs'])
const NON_DOCTOR_WORDS = new Set(['nurse', 'nurses', 'ahp', 'ahps', 'allied'])

/** FW9: the audience of an eligibility-list label, or null when any word is not understood. */
function eligibilityAudience(head: string, list: string): Audience | null {
  const concession = head !== 'full' && head !== 'standard'
  let doctor = false
  let trainee = false
  let nonDoctor = false
  for (const w of list.split(/[^a-z0-9]+/).filter(Boolean)) {
    if (TRAINEE_WORDS.has(w) || STUDENT_WORDS.has(w)) trainee = true
    else if (DOCTOR_WORDS.has(w)) doctor = true
    else if (NON_DOCTOR_WORDS.has(w)) nonDoctor = true
    else if (NEUTRAL_WORDS.has(w) || ELIGIBILITY_WORDS.has(w)) continue
    else return null // unknown word (incl. early / late / virtual / member markers): never guess
  }
  if (concession) return doctor || trainee ? 'trainee' : null
  return doctor && !trainee && !nonDoctor ? 'standard' : null
}

// Society acronyms sitting before "member" ("ESMO Member") carry no information, except these.
const KEEP_ACRONYMS = new Set(['gp', 'ecr', 'spr', 'ahp', 'nhs', 'st', 'ct', 'fy'])

/** Parse one tier label. null = at least one word is not understood, so the tier cannot be mapped. */
export function parseTierLabel(label: string): Parsed | null {
  let text = ' ' + (label ?? '').replace(/ · /g, ' ').replace(/[|/,;:()]/g, ' ') + ' '

  // "until 14 January 2027" / "from 15 January 2027" -> windows, then removed from the text.
  let until: string | null = null
  let from: string | null = null
  const um = UNTIL_RE.exec(text)
  if (um) {
    until = isoFromMatch(um)
    if (!until) return null
    text = text.replace(um[0], ' ')
  }
  const fm = FROM_RE.exec(text)
  if (fm) {
    from = isoFromMatch(fm)
    if (!from) return null
    text = text.replace(fm[0], ' ')
  }

  // Membership first, on the original case, so "Non ESMO Member" and "ESMO Member" lose the acronym.
  text = text.replace(/\b(?:[Nn]on|NON|[Nn]ot\s+a)[\s-]+(?:[A-Z]{2,10}\s+)?[Mm]embers?\b/g, ' nonmember ')
  text = text.replace(/\b([A-Z]{2,10})\s+(?=[Mm]embers?\b)/g, (all, a: string) => (KEEP_ACRONYMS.has(a.toLowerCase()) ? all : ' '))

  text = text.toLowerCase()
  text = text
    .replace(/early[\s-]career/g, ' trainee ')
    .replace(/doctors?[\s-]in[\s-]training/g, ' trainee ')
    .replace(/face[\s-]to[\s-]face|in[\s-]person/g, ' inperson ')
    .replace(/\b(?:virtual|online|livestream|live[\s-]stream|remote|on[\s-]demand)\b/g, ' virtual ')
    .replace(/super[\s-]?early[\s-]?bird|early[\s-]?bird|\bearly\b|\badvance\b/g, ' early ')
    .replace(/on[\s-]?site|at the door|on the door|walk[\s-]?in|\blate\b|\bfinal\b/g, ' late ')
    .replace(/non[\s-]members?/g, ' nonmember ')
    .replace(/[-–—]/g, ' ')

  const eh = ELIGIBILITY_HEAD_RE.exec(text)
  if (eh) {
    const audience = eligibilityAudience(eh[1], eh[2])
    return audience ? { audience, membership: null, phase: 'regular', until, from, virtual: false } : null
  }

  const words = text.split(/[^a-z0-9£€$]+/).filter(Boolean)
  let early = false
  let late = false
  let virtual = false
  let trainee = false
  let student = false
  let member = false
  let nonMember = false
  for (const w of words) {
    if (w === 'early') early = true
    else if (w === 'late') late = true
    else if (w === 'virtual') virtual = true
    else if (w === 'inperson') continue
    else if (w === 'nonmember') nonMember = true
    else if (MEMBER_WORDS.has(w)) member = true
    else if (TRAINEE_WORDS.has(w)) trainee = true
    else if (STUDENT_WORDS.has(w)) student = true
    else if (STANDARD_WORDS.has(w) || NEUTRAL_WORDS.has(w)) continue
    else if (/^20\d\d$/.test(w)) continue // a bare edition year
    else return null // unknown word: never guess
  }
  if (trainee && student) return null
  if (early && late) return null
  if (member && nonMember) return null
  return {
    audience: student ? 'student' : trainee ? 'trainee' : 'standard',
    membership: nonMember ? 'non_member' : member ? 'member' : null,
    phase: early ? 'early' : late ? 'late' : 'regular',
    until,
    from,
    virtual,
  }
}

function day(iso: string | null | undefined): string | null {
  if (!iso) return null
  return parseIsoDate(iso) ? String(iso).slice(0, 10) : null
}

function toCandidate(t: HeadlineTier): Candidate | null {
  if (t.session_id) return null // a tier scoped to one course session is not the event's price
  if (!t.tier_label || ADD_ON_TOKEN_RE.test(t.tier_label)) return null
  const currency = normaliseCurrency(t.currency)
  if (!currency) return null
  const amount = Number(t.price_gbp)
  if (t.price_gbp === null || t.price_gbp === undefined || (t.price_gbp as unknown) === '' || !Number.isFinite(amount) || amount < 0) return null
  const p = parseTierLabel(t.tier_label)
  if (!p) return null
  const deadline = day(t.early_bird_deadline)
  if (deadline) p.until = p.until ?? deadline
  if (t.is_early_bird && p.phase === 'regular') p.phase = 'early'
  return { tier: t, amount, currency, p }
}

/**
 * The tier of one (audience, membership) cell that is current today, or null when the data cannot say.
 */
function pickCurrent(cell: Candidate[], today: string): Candidate | null {
  const active = cell.filter((c) => (!c.p.until || c.p.until >= today) && (!c.p.from || c.p.from <= today))
  if (active.length === 0) return null
  if (active.length === 1) return active[0]

  // Tiers with a known closing date that is still ahead are definitely on sale; the soonest to close is
  // the earliest phase, i.e. the one on sale now.
  const closing = active.filter((c) => c.p.until).sort((a, b) => a.p.until!.localeCompare(b.p.until!))
  if (closing.length > 0) return closing[0]

  // A known opening date: the latest one already open supersedes the rest.
  const opened = active.filter((c) => c.p.from).sort((a, b) => b.p.from!.localeCompare(a.p.from!))
  if (opened.length > 0) return opened[0]

  // No dates at all. Identical prices are fine; anything else is a guess.
  const first = active[0]
  const same = active.every((c) => c.amount === first.amount && c.currency === first.currency)
  return same ? first : null
}

function shortDate(iso: string): string {
  const d = parseIsoDate(iso)
  if (!d) return iso
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${d.getDate()} ${MON[d.getMonth()]}`
}

function build(key: HeadlineKey, label: string, c: Candidate): HeadlinePrice {
  const phase = c.p.phase === 'regular' ? null : c.p.phase
  const note =
    phase === 'early' ? (c.p.until ? `Early bird until ${shortDate(c.p.until)}` : 'Early bird') : phase === 'late' ? 'Late registration' : null
  return {
    key,
    label,
    amount: c.amount,
    currency: c.currency,
    text: c.amount === 0 ? 'Free' : formatMoney(c.amount, c.currency),
    phase,
    note,
  }
}

/**
 * Up to three headline prices for an event, or [] when the tiers cannot be mapped with certainty.
 * `today` is a YYYY-MM-DD string (default: today, UTC, like the rest of the site's date checks).
 */
export function headlinePrices(tiers: readonly HeadlineTier[] | null | undefined, opts: { today?: string } = {}): HeadlinePrice[] {
  if (!tiers || tiers.length === 0) return []
  const today = opts.today ?? new Date().toISOString().slice(0, 10)

  let cands = tiers.map(toCandidate).filter((c): c is Candidate => c !== null)
  // Virtual tickets are an alternative to the in-person ones, not a second standard price.
  if (cands.some((c) => c.p.virtual) && cands.some((c) => !c.p.virtual)) cands = cands.filter((c) => !c.p.virtual)
  if (cands.length === 0) return []

  const cell = (audience: Audience, m: Membership) => cands.filter((c) => c.p.audience === audience && c.p.membership === m)
  const cellPick = (audience: Audience, m: Membership) => {
    const cs = cell(audience, m)
    return { exists: cs.length > 0, pick: cs.length ? pickCurrent(cs, today) : null }
  }

  const out: HeadlinePrice[] = []

  // Standard / consultant (with the member split when both sides exist).
  const sp = cellPick('standard', null)
  const sm = cellPick('standard', 'member')
  const sn = cellPick('standard', 'non_member')
  if (sm.pick && sn.pick) {
    out.push(build('member', 'Member', sm.pick), build('non_member', 'Non-member', sn.pick))
  } else if (sp.pick) {
    out.push(build('standard', 'Standard', sp.pick))
  } else if (!sp.exists && sn.pick && !sm.exists) {
    out.push(build('non_member', 'Non-member', sn.pick))
  } else {
    return []
  }

  // Trainee / concession and student: the plain price; else a lone member-qualified price; never a guess.
  const secondary = (audience: 'trainee' | 'student', label: string) => {
    const p = cellPick(audience, null)
    if (p.exists) {
      if (p.pick) out.push(build(audience, label, p.pick))
      return
    }
    const m = cellPick(audience, 'member')
    const n = cellPick(audience, 'non_member')
    if (m.exists && n.exists) return
    if (n.pick) out.push(build(audience, `${label} (non-member)`, n.pick))
    else if (m.pick) out.push(build(audience, `${label} (member)`, m.pick))
  }
  secondary('trainee', 'Trainee')
  secondary('student', 'Student')

  return out.slice(0, 3)
}

/** "Standard £450 · Trainee £300 · Student £150" — the one-line form used on directory cards. */
export function headlineSummaryText(items: readonly HeadlinePrice[]): string {
  return items.map((h) => `${h.label} ${h.text}`).join(' · ')
}

/**
 * One headline per event id from a flat list of tier rows (the directory's one extra query).
 * Rows are expected ordered by conference_id; `truncatedAfter` is the last conference id the query
 * may have cut off mid-way (when the row cap was hit) — that event gets no summary rather than a
 * partial one.
 */
export function headlinesByEvent(
  rows: readonly (HeadlineTier & { conference_id: number })[],
  opts: { today?: string; truncatedConferenceId?: number | null } = {},
): Map<number, HeadlinePrice[]> {
  const byEvent = new Map<number, HeadlineTier[]>()
  for (const r of rows) {
    if (opts.truncatedConferenceId != null && r.conference_id === opts.truncatedConferenceId) continue
    const list = byEvent.get(r.conference_id)
    if (list) list.push(r)
    else byEvent.set(r.conference_id, [r])
  }
  const out = new Map<number, HeadlinePrice[]>()
  for (const [id, tiers] of byEvent) {
    const h = headlinePrices(tiers, { today: opts.today })
    if (h.length > 0) out.set(id, h)
  }
  return out
}
