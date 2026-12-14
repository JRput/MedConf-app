// src/lib/grade-pricing.ts
// UX Brief E §2 "Your price (grade-aware)": the ONE place that decides whether a ticket (pricing tier label) is
// meant for the signed-in user's grade (`user_profiles.role`, values from components/account/GradeSelect.tsx).
// Pure: no I/O, no React. Used by the event page fee table ("Your grade" badge) and the directory rows
// ("from £X for Registrar").
//
// Owner rule: precision over coverage — "when unsure, match nothing". Built from a sample of 1,364 real labels
// (reports/ux/E/tier_label_patterns.md) and 103 judged cases (src/lib/__tests__/fixtures/grade_cases.json).
//
// How a label is read
//  1. Whole-label vetoes: a non-ticket audience or extra (industry, exhibitor, press, sponsor, guest, accompanying,
//     local, supervisor, nurse-led, dinner / lunch / hotel, billing, pharma rep, military, fellowship / residency,
//     "except", junk "available for" / "less the"). A veto word written as "non-X" ("Non-Industry") is not a veto.
//  2. Two fees run together in one string ("… Associate Fee Allied Healthcare Professional Fee") → nothing.
//  3. Segments (" · ", " | ") are split into a head and parenthetical glosses. Known phrases are matched first
//     (longest forms: "consultant nurse", "GP registrar", "physician in training", "PhD student" …), then single
//     words, always on word boundaries. A token written right after "non-" / "non " is a negation and is dropped.
//  4. A head that already names a grade ignores its gloss ("Trainee (Students/Fellows/Nurses)" = trainee only),
//     except that a training-stage gloss narrows a generic trainee head ("Trainees (ST1 – 8)" = Registrar only).
//  5. Item vetoes (retired, emeritus, patient, carer, advocate, partner, director …) drop only the list item they
//     sit in ("Member student / retired" still matches Medical Student; "Retired Consultant" matches nothing).
//  6. Families: student · trainee (Foundation Doctor / Core Trainee / Registrar) · fellow · consultant (Consultant /
//     GP) · nurse (Nurse / Allied Health). A label hitting 3+ families, or mixing student/trainee with
//     consultant/GP, or holding a loose audience ("allied professional", "medical staff") next to another family,
//     matches nothing.
//  7. Fellow: only "clinical fellow", "fellow(s)-in-training", or a segment that is exactly "Fellow(s)" with no
//     other grade in the label and no college / membership wording in the label or (bare form) anywhere in the
//     event's other tiers — at ACOG, RCSEng, BCS … "Fellow" is a membership class, at EuroPCR it is a trainee.
//  8. Words that are NOT grade signals and never match: "standard" (a timeframe), "full" (whole event), bare
//     "doctor(s)", "senior doctor", SAS / specialty doctor, early career, PhD / postdoc, delegate, individual.
//  9. "Other" never matches.
// Event level (matchEventTiers — what the fee table and the directory use):
//  - a training stage named in some tier ("Student / foundation doctor / retired") wins over a generic "Trainee"
//    tier for that grade, unless the generic tier itself mentions the stage ("resident doctors (incl … FY …)");
//  - a low / middle-income-country rate is dropped when the grade also has an unrestricted rate, and never
//    counts toward the directory's "from £X for <grade>".

export const GRADE_VALUES = [
  'Medical Student',
  'Foundation Doctor',
  'Core Trainee',
  'Registrar',
  'Fellow',
  'Consultant',
  'GP',
  'Nurse',
  'Allied Health',
  'Other',
] as const

export type Grade = (typeof GRADE_VALUES)[number]
export type GradeFamily = 'student' | 'trainee' | 'fellow' | 'consultant' | 'nurse'

const FAMILY_OF: Record<Grade, GradeFamily | null> = {
  'Medical Student': 'student',
  'Foundation Doctor': 'trainee',
  'Core Trainee': 'trainee',
  Registrar: 'trainee',
  Fellow: 'fellow',
  Consultant: 'consultant',
  GP: 'consultant',
  Nurse: 'nurse',
  'Allied Health': 'nurse',
  Other: null,
}

export const FAMILY_GRADES: Record<GradeFamily, readonly Grade[]> = {
  student: ['Medical Student'],
  trainee: ['Foundation Doctor', 'Core Trainee', 'Registrar'],
  fellow: ['Fellow'],
  consultant: ['Consultant', 'GP'],
  nurse: ['Nurse', 'Allied Health'],
}

export function isGrade(value: unknown): value is Grade {
  return typeof value === 'string' && (GRADE_VALUES as readonly string[]).includes(value)
}

/** The stored profile value as a grade, or null (unknown values, empty, "Other" kept as "Other"). */
export function toGrade(value: unknown): Grade | null {
  return isGrade(value) ? value : null
}

export function gradeFamily(grade: Grade): GradeFamily | null {
  return FAMILY_OF[grade]
}

/** Short form used in copy: "for Registrar", "for Medical Student". */
export function gradeShortName(grade: Grade): string {
  return grade
}

// ---------------------------------------------------------------------------------------------------------------
// Rules
// ---------------------------------------------------------------------------------------------------------------

type HitKind =
  | 'grade' // gives `grades` directly
  | 'trainee-generic' // all three training grades
  | 'trainee-specific' // a named training stage
  | 'resident' // bare "resident(s)": generic trainee, but never next to fellow / fellowship
  | 'student-bare' // bare "student(s)": dropped when the label is about PhD / postdoctoral students
  | 'fellow' // a narrow fellow form
  | 'none' // a known phrase that is NOT a grade (consumed so its words cannot match on their own)
  | 'loose' // an audience too loose to match that makes a mixed label ambiguous

interface Rule {
  re: RegExp
  kind: HitKind
  grades?: readonly Grade[]
  /** Family a loose audience belongs to (null = none). */
  looseFamily?: GradeFamily | null
}

const TRAINEES: readonly Grade[] = FAMILY_GRADES.trainee
const ST_RANGE = String.raw`(?:\s*(?:-|to|/)\s*(?:st)?\s*\d)?\+?`

// Ordered: compound phrases first, single words last. Every pattern is word-bounded and run on lower case.
const RULES: readonly Rule[] = [
  // Phrases that are not grades (consumed first so their words cannot match alone).
  { re: /\bphysicians?['’]?\s*(?:associates?|assistants?)\b/g, kind: 'none' },
  { re: /\bphysician['’]s assistants?\b/g, kind: 'none' },
  { re: /\byoung physicians?\b/g, kind: 'none' },
  { re: /\b(?:student|trainee)\s+nurses?\b|\bnursing students?\b/g, kind: 'none' },
  { re: /\b(?:phd|doctoral|pre-?doctoral|post-?doctoral|graduate|postgraduate|post-graduate|pharmacy|nursing|non-medical|high school)\s+students?\b/g, kind: 'none' },
  { re: /\bsenior (?:doctors?|fellows?)\b/g, kind: 'none' },
  { re: /\b(?:specialty|specialist|sas|staff grade|associate specialist|trust grade)\s+doctors?\b/g, kind: 'none' },
  { re: /\bjunior fellows?\b/g, kind: 'none' },
  { re: /\bfellows? of\b|\bfellows? trainees?\b/g, kind: 'none' },
  { re: /\bpost-?doctoral fellows?\b|\bresearch fellows?\b/g, kind: 'none' },
  { re: /\bnurse-led\b/g, kind: 'none' },
  // Loose audiences.
  { re: /\ballied professionals?\b/g, kind: 'loose', looseFamily: 'nurse' },
  { re: /\bmedical staff\b/g, kind: 'loose', looseFamily: null },
  // Nurse / allied.
  { re: /\b(?:consultant nurses?|nurse consultants?|nurse practitioners?|nurse specialists?|specialist nurses?|breast care nurses?|midwi(?:fe|ves))\b/g, kind: 'grade', grades: ['Nurse'] },
  { re: /\bn\s*&\s*ahps?\b/g, kind: 'grade', grades: ['Nurse', 'Allied Health'] },
  { re: /\ballied health(?:care)?(?: professionals?| personnel| members?)?\b/g, kind: 'grade', grades: ['Allied Health'] },
  { re: /\bhealth\s?care professionals?\b|\bhealth professionals?\b|\bhcps?\b/g, kind: 'grade', grades: ['Nurse', 'Allied Health'] },
  { re: /\bspeech (?:and|&) language therapists?\b|\boccupational therapists?\b/g, kind: 'grade', grades: ['Allied Health'] },
  // Training grades.
  { re: /\bgp\s*(?:registrars?|trainees?|specialty trainees?|st\d?)\b|\bgpst\d?\b/g, kind: 'trainee-specific', grades: ['Registrar'] },
  { re: /\b(?:physicians?|doctors?|drs|members?|anaesthetists?|anesthetists?|surgeons?)[\s-]+in[\s-]+training\b/g, kind: 'trainee-generic' },
  { re: /\b(?:resident|junior)\s+doctors?\b/g, kind: 'trainee-generic' },
  { re: /\bfoundation (?:year )?(?:doctors?|trainees?|years?|programme doctors?)\b|\bfy\s?[12](?:\s*(?:-|to|\/)\s*(?:fy)?\s*[12])?\b|\bfy doctors?\b/g, kind: 'trainee-specific', grades: ['Foundation Doctor'] },
  { re: /\bcore (?:surgical |medical )?(?:trainees?|training|residents?)\b|\bct\s?[1-3](?:\s*(?:-|to|\/)\s*(?:ct)?\s*[1-3])?\b/g, kind: 'trainee-specific', grades: ['Core Trainee'] },
  { re: new RegExp(String.raw`\b(?:specialty|specialist) (?:trainees?|registrars?)\b|\bhigher (?:specialty )?(?:trainees?|training|residents?)\b|\bst\s?[1-9]${ST_RANGE}(?![\d])`, 'g'), kind: 'trainee-specific', grades: ['Registrar'] },
  { re: /\bregistrars?\b|\bspr\b|\bstr\b/g, kind: 'trainee-specific', grades: ['Registrar'] },
  // Fellow (narrow forms only).
  { re: /\bclinical fellows?\b|\bfellows?[\s-]+in[\s-]+training\b/g, kind: 'fellow', grades: ['Fellow'] },
  // Students.
  { re: /\bmedical students?\b|\bmed students?\b|\bundergraduates?\b|\bfull-time students?\b/g, kind: 'grade', grades: ['Medical Student'] },
  // Consultant / GP.
  { re: /\bgeneral practitioners?\b/g, kind: 'grade', grades: ['GP'] },
  // Single words.
  { re: /\bin[\s-]training\b/g, kind: 'trainee-generic' },
  { re: /\btrainees?\b/g, kind: 'trainee-generic' },
  { re: /\bresidents?\b/g, kind: 'resident' },
  { re: /\bstudents?\b/g, kind: 'student-bare' },
  { re: /\bconsultants?\b/g, kind: 'grade', grades: ['Consultant'] },
  { re: /\bgp\b/g, kind: 'grade', grades: ['GP'] },
  { re: /\bphysicians?\b/g, kind: 'grade', grades: ['Consultant', 'GP'] },
  { re: /\bnurses?\b/g, kind: 'grade', grades: ['Nurse'] },
  { re: /\bahps?\b|\b(?:radiographers?|physiotherapists?|pharmacists?|dietitians?|dieticians?|sonographers?|paramedics?|technologists?|podiatrists?|orthoptists?)\b/g, kind: 'grade', grades: ['Allied Health'] },
]

/** Whole-label vetoes: the ticket is for a non-clinical audience, an extra, or the label is junk. */
const LABEL_VETO_RE =
  /\b(?:except|excluding|industry|industrial|exhibitors?|exhibition|press|media|journalists?|sponsors?|sponsoring|sponsored|guests?|accompanying|companions?|local|supervisors?|nurse-led|dinner|lunch|reception|banquet|gala|hotel|accommodation|billing|reimbursement|pharma|pharmaceutical|commercial|corporate|representatives?|reps?|military|fellowship|residency|post-residency|residents? of|all grades|available for|less the)\b/g

/** Item vetoes: drop the hits of the list item the word sits in. */
const ITEM_VETO_RE = /\b(?:retired|emeritus|patients?|carers?|caregivers?|advocates?|partners?|spouses?|directors?|coordinators?|administrators?|managers?|executives?)\b/

/** "Non-medical" / "non-clinical" audiences: no doctor-family match. */
const NON_MEDICAL_RE = /\bnon[\s-]?(?:medical|clinical|doctors?)\b/
/** Bare "student" in a PhD / postdoctoral context is not a medical student. */
const DOCTORAL_RE = /\b(?:phd|doctoral|pre-?doctoral|post-?doctoral|postdocs?|philosophy|high school)\b/
/** College / membership wording: "Fellow" is then a membership class. */
const COLLEGE_RE =
  /\b(?:rsm|rcp|rcpe|rcpsg|rcpch|rcpsych|rcpath|rcs|rcse|rcsed|rcseng|rcsi|rcog|rcr|rcem|rcgp|rcoa|rcophth|college|collegiate|royal|faculty|frc\w*|fellowship|members?\s*\/\s*fellows?|fellows?\s*\/\s*members?|fellows? and members|members and fellows)\b/
/** Membership-class wording among an event's tiers (bare-"Fellow" context). */
const MEMBERSHIP_CLASS_RE = /\b(?:members?|membership|affiliates?|associates?|faculty|college|collegiate|junior fellows?)\b/
const FELLOW_WORD_RE = /\bfellows?\b/
const BARE_FELLOW_RE = /^\s*fellows?\s*$/
const FEE_WORD_RE = /\b(?:fee|fees|rate|rates|price)\b/g
const AMOUNT_RE = /(?:[£$€]\s?\d|\b\d[\d,.]*\s?(?:gbp|usd|eur|chf|hkd|sek|aud)\b|\b(?:gbp|usd|eur|chf|hkd|sek|aud)\s?\d)/g

const NEGATION_BEFORE_RE = /\bnon[\s-]?$/

// ---------------------------------------------------------------------------------------------------------------
// Analysis
// ---------------------------------------------------------------------------------------------------------------

interface Hit {
  kind: HitKind
  grades: readonly Grade[]
  looseFamily?: GradeFamily | null
  /** The matched words, lower case (used to quote the label in the explanation). */
  text: string
  segment: number
  part: 'head' | 'gloss'
  /** List item the hit sits in (segment / part / item), for same-item narrowing. */
  item: string
}

export interface LabelAnalysis {
  /** Each matched grade with the words of the label that triggered it (original case). */
  grades: Partial<Record<Grade, string>>
  families: GradeFamily[]
  /** Training grades named by their own stage ("FY1", "Core Trainee", "ST4-6", "Registrar"), not a generic word. */
  explicit: Partial<Record<Grade, true>>
  /** Why nothing matched, when a rule blocked the whole label (for tests and the report). */
  blocked: string | null
}

function normalise(label: string): string {
  return label
    .toLowerCase()
    .replace(/[‐‑]/g, '-')
    .replace(/\s*[–—]\s*/g, ' - ')
    .replace(/&nbsp;/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function firstUnnegated(re: RegExp, text: string): string | null {
  const g = new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g')
  let m: RegExpExecArray | null
  while ((m = g.exec(text)) !== null) {
    if (!NEGATION_BEFORE_RE.test(text.slice(0, m.index))) return m[0]
    if (m[0].length === 0) g.lastIndex++
  }
  return null
}

/** Split a segment into its head (outside brackets) and glosses (inside). */
function splitGloss(segment: string): { head: string; glosses: string[] } {
  const glosses: string[] = []
  const head = segment.replace(/\(([^()]*)\)|\[([^[\]]*)\]/g, (_all, a?: string, b?: string) => {
    glosses.push((a ?? b ?? '').trim())
    return ' ; '
  })
  // An unclosed bracket: treat the rest as a gloss.
  const open = head.search(/[([]/)
  if (open >= 0) {
    glosses.push(head.slice(open + 1))
    return { head: head.slice(0, open), glosses }
  }
  return { head, glosses }
}

const ITEM_SPLIT_RE = /\s*(?:\/|,|;|&|\+|\band\b|\bor\b|\s-\s|:|\*)\s*/

/**
 * Find the rule hits in one piece of text, honouring negation and item vetoes. `pure` = the text holds nothing
 * but matched phrases and separators ("st1 - 8", "fy1-2"), i.e. a gloss that only restates the stage.
 */
function hitsIn(text: string, segment: number, part: 'head' | 'gloss', partKey: string): { hits: Hit[]; pure: boolean } {
  const found: { hit: Hit; marker: string }[] = []
  let work = text
  RULES.forEach((rule) => {
    const re = new RegExp(rule.re.source, 'g')
    work = work.replace(re, (m: string, ...rest: unknown[]) => {
      const offset = rest[rest.length - 2] as number
      const whole = rest[rest.length - 1] as string
      const negated = NEGATION_BEFORE_RE.test(whole.slice(0, offset))
      const marker = `\u0001${found.length}\u0002`
      found.push({
        hit: {
          kind: negated ? 'none' : rule.kind,
          grades: negated ? [] : (rule.grades ?? []),
          looseFamily: rule.looseFamily,
          text: m.trim(),
          segment,
          part,
          item: '',
        },
        marker,
      })
      return ` ${marker} `
    })
  })
  if (found.length === 0) return { hits: [], pure: false }
  // Item vetoes: drop the hits whose list item carries a veto word. Record each hit's item.
  const vetoed = new Set<string>()
  const itemOf = new Map<string, string>()
  work.split(ITEM_SPLIT_RE).forEach((item, idx) => {
    const markers = item.match(/\u0001\d+\u0002/g) ?? []
    markers.forEach((mk) => itemOf.set(mk, `${segment}:${partKey}:${idx}`))
    if (ITEM_VETO_RE.test(item)) markers.forEach((mk) => vetoed.add(mk))
  })
  const pure = work.replace(/\u0001\d+\u0002/g, ' ').replace(/[\s\/,;&+:*-]+|\band\b|\bor\b|\bto\b/g, '').length === 0
  const hits = found
    .filter((f) => !vetoed.has(f.marker) && f.hit.kind !== 'none')
    .map((f) => ({ ...f.hit, item: itemOf.get(f.marker) ?? `${segment}:${partKey}:?` }))
  return { hits, pure }
}

/** The words of the ORIGINAL label that a (normalised, lower-case) match came from — for the explanation. */
function originalSnippet(label: string, lower: string): string {
  const idx = label.toLowerCase().indexOf(lower)
  if (idx >= 0) return label.slice(idx, idx + lower.length)
  // The match crossed a normalised dash or space ("ST1 – 8" became "st1 - 8").
  const pattern = lower
    .split(/\s*-\s*|\s+/)
    .filter(Boolean)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join(String.raw`[\s\-\u2010-\u2014]+`)
  const m = pattern ? new RegExp(pattern, 'i').exec(label) : null
  return m ? m[0] : lower
}

const EMPTY = (blocked: string | null): LabelAnalysis => ({ grades: {}, families: [], explicit: {}, blocked })

/**
 * Read one tier label. `eventLabels` = every tier label of the same event (used only for the bare "Fellow(s)"
 * check); when absent, the label is judged on its own.
 */
export function analyseTierLabel(label: string | null | undefined, opts: { eventLabels?: readonly (string | null | undefined)[] } = {}): LabelAnalysis {
  const raw = (label ?? '').trim()
  if (!raw) return EMPTY('empty')
  const text = normalise(raw)

  // 1. Whole-label vetoes.
  const veto = firstUnnegated(LABEL_VETO_RE, text)
  if (veto) return EMPTY(`veto:${veto}`)

  // 3. Segments, heads and glosses.
  const segments = text.split(/\s*(?:·|\||\t)\s*/).filter(Boolean)

  // 2. Run-together fees: two fee words in one segment, or two amounts in the label.
  if (segments.some((s) => (s.match(FEE_WORD_RE) ?? []).length >= 2) || (text.match(AMOUNT_RE) ?? []).length >= 2) {
    return EMPTY('run-together')
  }

  let hits: Hit[] = []
  let bareFellow = null as Hit | null
  for (const [i, seg] of segments.entries()) {
    const { head, glosses } = splitGloss(seg)
    if (BARE_FELLOW_RE.test(head) && glosses.every((g) => g.trim() === '')) {
      bareFellow = { kind: 'fellow', grades: ['Fellow'], text: head.trim(), segment: i, part: 'head', item: `${i}:h:0` }
      continue
    }
    const headHits = hitsIn(head, i, 'head', 'h').hits
    const glossParts = glosses.map((g, gi) => hitsIn(g, i, 'gloss', `g${gi}`))
    const glossHits = glossParts.flatMap((g) => g.hits)
    const headGrades = headHits.filter((h) => h.kind !== 'loose')
    if (headGrades.length === 0) {
      hits.push(...headHits, ...glossHits)
      continue
    }
    hits.push(...headHits)
    // A gloss that only names training stages narrows a generic trainee head ("Trainees (ST1 – 8)"); a gloss
    // with other words ("resident doctors (incl med students, FY, IMT, STR)") is ignored like any other.
    const stageGloss = glossParts.filter((g) => g.pure).flatMap((g) => g.hits.filter((h) => h.kind === 'trainee-specific'))
    if (stageGloss.length > 0 && headHits.some((h) => h.kind === 'trainee-generic' || h.kind === 'resident')) {
      hits = hits.filter((h) => !(h.segment === i && (h.kind === 'trainee-generic' || h.kind === 'resident')))
      hits.push(...stageGloss)
    }
  }

  // A training stage in the SAME list item narrows a generic word ("Resident in Core Training",
  // "ST4-6 Member Trainee fee", "trainee CT1/ST9"); in separate items both stand ("trainee / SAS / SpR").
  const stageItems = new Set(hits.filter((h) => h.kind === 'trainee-specific').map((h) => h.item))
  hits = hits.filter((h) => !((h.kind === 'trainee-generic' || h.kind === 'resident') && stageItems.has(h.item)))

  // Context drops.
  if (DOCTORAL_RE.test(text)) hits = hits.filter((h) => h.kind !== 'student-bare')
  if (FELLOW_WORD_RE.test(text) || bareFellow) hits = hits.filter((h) => h.kind !== 'resident')
  if (COLLEGE_RE.test(text)) hits = hits.filter((h) => h.kind !== 'fellow')
  if (NON_MEDICAL_RE.test(text)) {
    hits = hits.filter((h) => !h.grades.some((g) => FAMILY_OF[g] !== 'nurse') && h.kind !== 'trainee-generic' && h.kind !== 'resident' && h.kind !== 'student-bare')
  }

  // Bare "Fellow(s)": only alone, with no college wording in the label and no membership classes in the event.
  if (bareFellow) {
    const others = hits.filter((h) => h.kind !== 'loose')
    const eventHasClasses = (opts.eventLabels ?? []).some((l) => l && l !== label && MEMBERSHIP_CLASS_RE.test(normalise(l)))
    if (others.length === 0 && !COLLEGE_RE.test(text) && !MEMBERSHIP_CLASS_RE.test(text) && !eventHasClasses) hits.push(bareFellow)
  }

  // Grades per hit.
  const gradeHits: { grade: Grade; hit: Hit }[] = []
  for (const h of hits) {
    if (h.kind === 'loose') continue
    const gs =
      h.kind === 'trainee-generic' || h.kind === 'resident'
        ? TRAINEES
        : h.kind === 'student-bare'
          ? (['Medical Student'] as const)
          : h.grades
    for (const g of gs) gradeHits.push({ grade: g, hit: h })
  }
  // A named training stage elsewhere in the label narrows nothing: a list "trainee / SAS / SpR" names trainees
  // generally AND registrars. (Narrowing happens only through a gloss, above.)

  const families = new Set<GradeFamily>()
  for (const { grade } of gradeHits) families.add(FAMILY_OF[grade]!)

  // Loose audiences next to another family make the label ambiguous.
  for (const h of hits) {
    if (h.kind !== 'loose') continue
    const otherFamilies = [...families].filter((f) => f !== h.looseFamily)
    if (otherFamilies.length > 0) return EMPTY('loose-mixed')
  }
  if (families.size >= 3) return EMPTY('three-families')
  if (families.has('consultant') && (families.has('trainee') || families.has('student'))) return EMPTY('mixed-seniority')
  if (families.size === 0) return EMPTY(null)

  const grades: Partial<Record<Grade, string>> = {}
  const explicit: Partial<Record<Grade, true>> = {}
  for (const { grade, hit } of gradeHits) {
    if (!grades[grade]) grades[grade] = originalSnippet(raw, hit.text)
    if (hit.kind === 'trainee-specific') explicit[grade] = true
  }
  return { grades, families: [...families], explicit, blocked: null }
}

export type GradeMatch = { match: true; token: string; reason: string } | { match: false; reason: string }

/** The tooltip line: Matched because the ticket says “Trainee”. */
export function matchReason(token: string): string {
  return `Matched because the ticket says “${token}”.`
}

/** Does this tier label match the grade? "Other" (and an unknown grade) never matches. */
export function matchTierLabel(
  grade: Grade | string | null | undefined,
  label: string | null | undefined,
  opts: { eventLabels?: readonly (string | null | undefined)[] } = {},
): GradeMatch {
  if (!isGrade(grade) || grade === 'Other') return { match: false, reason: 'no-grade' }
  const a = analyseTierLabel(label, opts)
  const token = a.grades[grade]
  if (token) return { match: true, token, reason: matchReason(token) }
  return { match: false, reason: a.blocked ?? 'no-signal' }
}

/** Family-level check (the judged cases are written per family: student / trainee / fellow / consultant / nurse). */
export function matchesFamily(label: string, family: GradeFamily, opts: { eventLabels?: readonly (string | null | undefined)[] } = {}): boolean {
  const a = analyseTierLabel(label, opts)
  return FAMILY_GRADES[family].some((g) => !!a.grades[g])
}

// ---------------------------------------------------------------------------------------------------------------
// Event level
// ---------------------------------------------------------------------------------------------------------------

export interface GradeTier {
  id?: number | string
  tier_label: string | null
  price_gbp?: number | string | null
  currency?: string | null
}

/** Words that tie a generic trainee tier to a stage anyway ("resident doctors (incl Med students, FY, IMT, STR)"). */
const STAGE_MENTION: Partial<Record<Grade, RegExp>> = {
  'Foundation Doctor': /\b(?:fy\d?|f[12]|foundation)\b/i,
  'Core Trainee': /\b(?:ct\d?|core|imt\d?)\b/i,
  Registrar: /\b(?:st\d?|str|spr|registrars?|higher|specialty)\b/i,
}

/** A rate restricted to attendees from low / middle-income countries (not the user's own rate by default). */
const INCOME_RESTRICTED_RE = /\blmics?\b|\blow[\s-]+income\b|\blower[\s-]+middle\b|\bmiddle[\s-]+income\b|\blow\/middle\b|\bdeveloping countr/i

export function isIncomeRestricted(label: string | null | undefined): boolean {
  return INCOME_RESTRICTED_RE.test(label ?? '')
}

/**
 * The tiers of ONE event that match the grade, keyed by their index in `tiers`. Event-level rules on top of the
 * label matcher:
 *  - a training stage named explicitly in some tier ("Student / foundation doctor / retired") wins over a generic
 *    "Trainee" tier for that grade, unless the generic tier mentions the stage itself ("incl … FY …");
 *  - a low / middle-income-country rate is dropped when the same grade also has an unrestricted rate.
 */
export function matchEventTiers<T extends GradeTier>(grade: Grade | string | null | undefined, tiers: readonly T[]): Map<number, { token: string; reason: string }> {
  const out = new Map<number, { token: string; reason: string }>()
  if (!isGrade(grade) || grade === 'Other' || tiers.length === 0) return out
  const eventLabels = tiers.map((t) => t.tier_label)
  const found: { i: number; token: string; explicit: boolean }[] = []
  tiers.forEach((t, i) => {
    const a = analyseTierLabel(t.tier_label, { eventLabels })
    const token = a.grades[grade]
    if (token) found.push({ i, token, explicit: !!a.explicit[grade] })
  })
  let kept = found
  const stage = STAGE_MENTION[grade]
  if (stage && kept.some((f) => f.explicit)) {
    kept = kept.filter((f) => f.explicit || stage.test(tiers[f.i].tier_label ?? ''))
  }
  if (kept.some((f) => !isIncomeRestricted(tiers[f.i].tier_label))) {
    kept = kept.filter((f) => !isIncomeRestricted(tiers[f.i].tier_label))
  }
  for (const f of kept) out.set(f.i, { token: f.token, reason: matchReason(f.token) })
  return out
}

export interface GradePrice {
  grade: Grade
  min: number
  max: number
  currency: string
  /** Number of matching tiers the range was built from. */
  count: number
  /** Lowest member / non-member price among the matches when both kinds exist ("show both"). */
  memberMin: number | null
  nonMemberMin: number | null
}

const NON_MEMBER_RE = /\bnon[\s-]?members?\b|\bnonmembers?\b|\bnot a member\b/i
const MEMBER_RE = /\bmembers?\b/i

/**
 * "from £X for <grade>" for the directory. Mirrors the directory's own "from" price (directory_events view,
 * migration 20261212000001): on-request tiers never count; a £0 tier counts like any other (the view does the same,
 * so a member-only free trainee tier reads "Free for Registrar" exactly as the overall price would read "Free").
 * Tiers in more than one currency → null (never mix money). No match → null.
 */
export function gradePriceFrom(grade: Grade | string | null | undefined, tiers: readonly GradeTier[]): GradePrice | null {
  if (!isGrade(grade) || grade === 'Other') return null
  // On-request rates never count (as in the view); nor do low / middle-income-country rates (not the user's own).
  const usable = tiers.filter((t) => !/on request/i.test(t.tier_label ?? '') && !isIncomeRestricted(t.tier_label))
  const matched = matchEventTiers(grade, tiers)
  const rows: { amount: number; currency: string; label: string }[] = []
  tiers.forEach((t, i) => {
    if (!matched.has(i) || !usable.includes(t)) return
    if (t.price_gbp === null || t.price_gbp === undefined || t.price_gbp === '') return
    const amount = Number(t.price_gbp)
    const currency = (t.currency ?? '').trim().toUpperCase()
    if (!Number.isFinite(amount) || amount < 0 || !/^[A-Z]{3}$/.test(currency)) return
    rows.push({ amount, currency, label: t.tier_label ?? '' })
  })
  if (rows.length === 0) return null
  const currencies = new Set(rows.map((r) => r.currency))
  if (currencies.size !== 1) return null
  const amounts = rows.map((r) => r.amount)
  const nonMember = rows.filter((r) => NON_MEMBER_RE.test(r.label)).map((r) => r.amount)
  const member = rows.filter((r) => !NON_MEMBER_RE.test(r.label) && MEMBER_RE.test(r.label)).map((r) => r.amount)
  const both = member.length > 0 && nonMember.length > 0
  return {
    grade,
    min: Math.min(...amounts),
    max: Math.max(...amounts),
    currency: rows[0].currency,
    count: rows.length,
    memberMin: both ? Math.min(...member) : null,
    nonMemberMin: both ? Math.min(...nonMember) : null,
  }
}

/** Per-grade positive tokens, independent of the rules above: every match must contain one (precision test). */
export const POSITIVE_TOKENS: Record<Exclude<Grade, 'Other'>, RegExp> = {
  'Medical Student': /\b(?:students?|undergraduates?)\b/i,
  'Foundation Doctor': /\b(?:trainees?|in[\s-]training|resident|residents|foundation|fy\s?[12]|fy)\b/i,
  'Core Trainee': /\b(?:trainees?|in[\s-]training|resident|residents|core|ct\s?[1-3])\b/i,
  Registrar: /\b(?:trainees?|in[\s-]training|resident|residents|registrars?|spr|str|st\s?[1-9]|gpst\d?|higher|specialty trainees?)\b/i,
  Fellow: /\bfellows?\b/i,
  Consultant: /\b(?:consultants?|physicians?)\b/i,
  GP: /\b(?:gp|general practitioners?|physicians?)\b/i,
  Nurse: /\b(?:nurses?|midwi(?:fe|ves)|health\s?care professionals?|health professionals?|hcps?|n\s*&\s*ahps?)\b/i,
  'Allied Health': /\b(?:ahps?|allied health(?:care)?|health\s?care professionals?|health professionals?|hcps?|radiographers?|physiotherapists?|pharmacists?|dietitians?|dieticians?|sonographers?|paramedics?|technologists?|podiatrists?|orthoptists?|occupational therapists?|speech (?:and|&) language therapists?)\b/i,
}
