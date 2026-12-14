// src/lib/grade-pricing.ts
// UX Brief E §2 "Your price (grade-aware)": the ONE place that decides whether a ticket (pricing tier label) is
// meant for the signed-in user's grade (`user_profiles.role`, values from components/account/GradeSelect.tsx).
// Pure: no I/O, no React. Used by the event page fee table ("Your grade" badge) and the directory rows
// ("from £X for Registrar").
//
// Owner rule: precision over coverage — "when unsure, match nothing". Built from a sample of 1,364 real labels
// (reports/ux/E/tier_label_patterns.md) and 103 judged cases (src/lib/__tests__/fixtures/grade_cases.json); tightened
// by E2-FX1 after a blind review over all 6,312 live tiers (src/lib/__tests__/grade-pricing-fx1.test.ts).
//
// How a label is read
//  1. Whole-label vetoes: a non-ticket audience or extra (industry, exhibitor, press, sponsor, guest, accompanying,
//     local, supervisor, nurse-led, dinner / lunch / hotel, billing, pharma rep, military, fellowship / residency,
//     "except", junk "available for" / "less the"). A veto word written as "non-X" ("Non-Industry") is not a veto.
//  2. Two fees run together in one string ("… Associate Fee Allied Healthcare Professional Fee") → nothing.
//  3. Segments (" · ", " | ") are split into a head and parenthetical glosses. Known phrases are matched first
//     (longest forms: "consultant nurse", "GP registrar", "physician in training", "PhD student" …), then single
//     words, always on word boundaries. A token written right after "non-" / "non " is a negation and is dropped.
//  4. Glosses (E2-FX1 H2): an inclusive gloss ("incl med students, FY, IMT, STR") is ignored; a gloss with "only"
//     that names a grade replaces the head ("SFO (Medical Students Only) Member Trainee fee" = Medical Student); a
//     gloss of training stages narrows a generic trainee head ("Trainees (ST1 – 8)" = Registrar, "Resident (FY)" =
//     Foundation Doctor — a bare FY / CT / IMT / ST in brackets is a stage); a gloss naming another family or stage
//     vetoes the label ("Trainee (Students/Fellows/Nurses)" = nothing).
//  5. Item vetoes (retired, emeritus, patient, carer, advocate, partner, director …) drop only the list item they
//     sit in ("Member student / retired" still matches Medical Student; "Retired Consultant" matches nothing).
//  6. Families: student · trainee (Foundation Doctor / Core Trainee / Registrar) · fellow · consultant (Consultant /
//     GP) · nurse (Nurse / Allied Health). A label hitting 3+ families, or mixing student/trainee with
//     consultant/GP, or holding a loose audience ("allied professional", "medical staff") next to another family,
//     matches nothing.
//  7. Fellow: only "clinical fellow", "fellow(s)-in-training", or a segment that is exactly "Fellow(s)" with no
//     other grade in the label and no college / membership wording in the label or (bare form) anywhere in the
//     event's other tiers, AND (E2-FX1 H3) another tier of the event naming a clinical grade — at ACOG, RCSEng, BCS …
//     "Fellow" is a membership class or college discount ({"Full price", "Fellow"}), at EuroPCR it is a trainee.
//  8. Words that are NOT grade signals and never match: "standard" (a timeframe), "full" (whole event), bare
//     "doctor(s)", "senior doctor", SAS / specialty doctor, early career, "young consultant", PhD / postdoc,
//     delegate, individual.
//  9. "Other" never matches.
// Event level (matchEventTiers — what the fee table and the directory use):
//  - a training stage named in some tier ("Student / foundation doctor / retired") wins over a generic "Trainee"
//    tier for that grade, unless the generic tier itself mentions the stage ("resident doctors (incl … FY …)");
//  - two or more training stages named across the event's tiers split the trainees by stage: a generic "Trainee" /
//    "Resident" tier then stands only for the stages it mentions;
//  - a tier that names residents / trainees but matches no grade (ESPID "Resident/Fellow") makes the event's trainee
//    rates ambiguous: the training grades match nothing there;
//  - a rate for another population (LMIC / eligible / developing countries, overseas, international, non-UK,
//    MCh/DNB) and a conditional rate (accepted abstract, presenter, speaker, faculty, participant, same institution,
//    "& current … participant") never match; a member-only £0 rate is never the directory's "from" on its own, and a
//    member-only "from" with no non-member rate for the grade is captioned "Member rate" (E2-FX1, E2-FX2).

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

/**
 * Short form for the directory's narrow price column (E2-FX1 L3): "for FY doctor", "for Med student" fit a 112 px
 * column on one line; the other grades are already short.
 */
const SHORT_NAME: Partial<Record<Grade, string>> = {
  'Foundation Doctor': 'FY doctor',
  'Medical Student': 'Med student',
  'Core Trainee': 'Core trainee',
  'Allied Health': 'Allied health',
}
export function gradeShortName(grade: Grade): string {
  return SHORT_NAME[grade] ?? grade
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
  // E2-R3: "Any other student / trainee / participant" is a catch-all of a course's own audience, not a grade.
  { re: /\b(?:any )?other (?:students?|trainees?|participants?|delegates?)\b/g, kind: 'none' },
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
  { re: /\bcore (?:surgical |medical )?(?:trainees?|training|residents?)\b|\bct\s?[1-3](?:\s*(?:-|to|\/)\s*(?:ct)?\s*[1-3])?\b|\bimt\s?[1-3]?\b/g, kind: 'trainee-specific', grades: ['Core Trainee'] },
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

/**
 * Bare stage abbreviations ("Resident (FY)", "Resident Doctor (CT)", "Resident Doctor (ST)") are stages only when they
 * are the WHOLE bracket — elsewhere "CT" / "ST" can be a scan or a saint (E2-FX1 H1).
 */
const GLOSS_STAGE: readonly [RegExp, Grade][] = [
  [/^(?:fy|f1|f2|foundation)s?$/, 'Foundation Doctor'],
  [/^(?:ct|imt|core)s?$/, 'Core Trainee'],
  [/^(?:st|str|spr|higher)s?$/, 'Registrar'],
]

/** A gloss that lists who is INCLUDED ("incl med students, FY, IMT, STR") rather than restricting the head. */
const INCLUSIVE_GLOSS_RE = /^(?:incl\b|incl\.|including|inc\.|e\.g\.?|eg\b|such as)/
/** A gloss that restricts the ticket ("Medical Students Only"). */
const ONLY_RE = /\bonly\b/

/** Whole-label vetoes: the ticket is for a non-clinical audience, an extra, or the label is junk. */
const LABEL_VETO_RE =
  /\b(?:except|excluding|industry|industrial|exhibitors?|exhibition|press|media|journalists?|sponsors?|sponsoring|sponsored|guests?|accompanying|companions?|local|supervisors?|nurse-led|dinner|lunch|reception|banquet|gala|hotel|accommodation|billing|reimbursement|pharma|pharmaceutical|commercial|corporate|representatives?|reps?|military|fellowship|residency|post-residency|residents? of|all grades|available for|less the)\b/g

/**
 * Age- or career-stage-limited sub-rates ("Young Consultant", "Young Trainee", "Junior … (under 35)", "36 or younger"):
 * not a rate every holder of the grade can buy, so the whole label matches nothing (E2-FX1 / FX2 LOW).
 */
const AGE_LIMITED_RE =
  /\byoung (?:consultants?|trainees?|residents?|doctors?|physicians?|surgeons?|investigators?|radiologists?|members?|professionals?|scientists?)\b|\bunder \d{2}\b|\b\d{2} (?:years? )?(?:or|and) (?:younger|under)\b|\baged? (?:under|below|up to) \d{2}\b|[≤<]\s?\d{2}\b/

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
/** A clinical grade named in a sibling tier (bare-"Fellow" context). */
const CLINICAL_GRADE_RE = /\b(?:physicians?|residents?|students?|nurses?|trainees?|in[\s-]training|registrars?|consultants?)\b/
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
function hitsIn(
  text: string,
  segment: number,
  part: 'head' | 'gloss',
  partKey: string,
  bareStage = false,
): { hits: Hit[]; pure: boolean } {
  // A bare "(FY)" / "(CT)" / "(ST)" / "(Core)" / "(Higher)" is a stage only under a generic trainee / resident head
  // ("Resident Doctor (CT)"); "Registration (Core)", "Fee (Higher)", "Workshop (CT)" are not grades (E2-FX2 MED-2).
  if (part === 'gloss' && bareStage) {
    const bare = text.trim()
    for (const [re, grade] of GLOSS_STAGE) {
      if (re.test(bare)) {
        return { hits: [{ kind: 'trainee-specific', grades: [grade], text: bare, segment, part, item: `${segment}:${partKey}:0` }], pure: true }
      }
    }
  }
  const found: { hit: Hit; marker: string }[] = []
  let work = text
  RULES.forEach((rule) => {
    const re = new RegExp(rule.re.source, 'g')
    work = work.replace(re, (m: string, ...rest: unknown[]) => {
      const offset = rest[rest.length - 2] as number
      const whole = rest[rest.length - 1] as string
      // "Non-member in training": the "non-" negates "member", not "in training".
      const negated = NEGATION_BEFORE_RE.test(whole.slice(0, offset)) && !/^members?[\s-]+in[\s-]+training$/.test(m.trim())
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
  // Whole words first ("CT" in "Resident Doctor (CT)", not the "ct" inside "Doctor").
  const esc = lower.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const word = new RegExp(`(?<![a-z0-9])${esc}(?![a-z0-9])`, 'i').exec(label)
  if (word) return word[0]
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

/** The families a set of hits names (generic trainee / resident → trainee, bare student → student). */
function familiesOf(hits: readonly Hit[]): Set<GradeFamily> {
  return new Set(
    hits.flatMap((h) =>
      h.kind === 'trainee-generic' || h.kind === 'resident' ? ['trainee' as const] : h.kind === 'student-bare' ? ['student' as const] : h.grades.map((g) => FAMILY_OF[g]!),
    ),
  )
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
  const age = AGE_LIMITED_RE.exec(text)
  if (age) return EMPTY(`veto:${age[0]}`)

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
    const headGenericWord = headHits.some((h) => h.kind === 'trainee-generic' || h.kind === 'resident')
    const glossParts = glosses.map((g, gi) => ({ ...hitsIn(g, i, 'gloss', `g${gi}`, headGenericWord), text: g.trim() }))
    const glossHits = glossParts.flatMap((g) => g.hits)
    const headGrades = headHits.filter((h) => h.kind !== 'loose')
    // E2-R3: a bracketed "only" gloss over two families ("SFO (Student Foundation Doctors Only)") matches nothing,
    // whatever the head says (same rule as the unbracketed E2-FX2 HIGH-2 case).
    const onlyGlossHits = glossParts.filter((g) => !INCLUSIVE_GLOSS_RE.test(g.text) && ONLY_RE.test(g.text)).flatMap((g) => g.hits.filter((h) => h.kind !== 'loose'))
    if (familiesOf(onlyGlossHits).size >= 2) return EMPTY('only-ambiguous')
    if (headGrades.length === 0) {
      hits.push(...headHits, ...glossHits)
      continue
    }
    // E2-FX2 HIGH-2: an unbracketed "… Only" over two families ("Member - SFO Student Foundation Doctors Only") —
    // only students? only foundation doctors? — matches nothing.
    if (ONLY_RE.test(head) && familiesOf(headGrades).size >= 2) return EMPTY('only-ambiguous')
    // E2-FX1 H2: the bracket that restricts a head beats the head.
    //  - an inclusive gloss ("incl med students, FY, IMT, STR") is ignored (it lists who else may book);
    //  - a gloss with "only" that names a grade replaces the head ("SFO (Medical Students Only) … Trainee fee");
    //  - a gloss naming only training stages narrows a generic trainee head ("Trainees (ST1 – 8)", "Resident (FY)");
    //  - any other gloss naming a family or a stage the head does not have vetoes the label
    //    ("Trainee (Students/Fellows/Nurses)": who exactly is the "trainee" rate for? — nothing).
    const restricting = glossParts.filter((g) => !INCLUSIVE_GLOSS_RE.test(g.text))
    const onlyGloss = restricting.filter((g) => ONLY_RE.test(g.text)).flatMap((g) => g.hits.filter((h) => h.kind !== 'loose'))
    if (onlyGloss.length > 0) {
      hits.push(...onlyGloss)
      continue
    }
    hits.push(...headHits)
    const headGeneric = headHits.some((h) => h.kind === 'trainee-generic' || h.kind === 'resident')
    const headStages = new Set(headHits.filter((h) => h.kind === 'trainee-specific').flatMap((h) => h.grades))
    const headFamilies = familiesOf(headGrades)
    const glossGrades = restricting.flatMap((g) => g.hits.filter((h) => h.kind !== 'loose'))
    const stageGloss = glossGrades.filter((h) => h.kind === 'trainee-specific')
    if (glossGrades.length > 0 && stageGloss.length === glossGrades.length && headGeneric) {
      hits = hits.filter((h) => !(h.segment === i && (h.kind === 'trainee-generic' || h.kind === 'resident')))
      hits.push(...stageGloss)
      continue
    }
    for (const h of glossGrades) {
      const fams = h.kind === 'trainee-generic' || h.kind === 'resident' ? ['trainee' as const] : h.kind === 'student-bare' ? ['student' as const] : h.grades.map((g) => FAMILY_OF[g]!)
      if (fams.some((f) => !headFamilies.has(f))) return EMPTY('gloss-conflict')
      if (h.kind === 'trainee-specific' && headStages.size > 0 && h.grades.some((g) => !headStages.has(g))) return EMPTY('gloss-conflict')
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
    const siblings = (opts.eventLabels ?? []).filter((l): l is string => !!l && l !== label).map(normalise)
    const eventHasClasses = siblings.some((l) => MEMBERSHIP_CLASS_RE.test(l))
    // E2-FX1 H3: at RCSEng a course priced {"Full price", "Fellow"} is a college discount, not a clinical grade. In an
    // event context, bare "Fellow" stands only when another tier names a clinical grade (EuroPCR: "Physicians").
    const eventHasGrades = opts.eventLabels === undefined || siblings.some((l) => CLINICAL_GRADE_RE.test(l))
    if (others.length === 0 && !COLLEGE_RE.test(text) && !MEMBERSHIP_CLASS_RE.test(text) && !eventHasClasses && eventHasGrades) hits.push(bareFellow)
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
  // Shaped like the stage rules (E2-FX2 LOW): a bare "core" / "st" / "specialty" / "higher" is not a stage.
  'Foundation Doctor': /\b(?:fy\s?[12]?|f[12]|foundation (?:year |programme )?(?:doctors?|trainees?|years?))\b/i,
  'Core Trainee': /\b(?:ct\s?[1-3]|imt\s?[1-3]?|core (?:surgical |medical )?(?:trainees?|training|residents?))\b/i,
  Registrar: /\b(?:st\s?[1-9]|str|spr|registrars?|gpst\d?|higher (?:specialty )?(?:trainees?|training|residents?)|(?:specialty|specialist) (?:trainees?|registrars?))\b/i,
}

/**
 * A rate restricted to another population — attendees from low / middle-income or "eligible" countries, developing
 * countries ("- DC"), overseas / international / foreign attendees, or one country's own training schemes (India's
 * MCh / DNB) — not the user's own rate by default (E2-FX1 H5 widened the LMIC rule).
 */
const INCOME_RESTRICTED_RE =
  /\blmics?\b|\blow[\s-]+income\b|\blower[\s-]+middle\b|\bmiddle[\s-]+income\b|\blow\/middle\b|\bdeveloping\b|\beligible countr|\bdc\b|\boverseas\b|\binternational\b|\bforeign\b|\bmch\b|\bdnb\b|\bnon[\s-]?uk\b|\boutside (?:the )?uk\b/i

export function isIncomeRestricted(label: string | null | undefined): boolean {
  return INCOME_RESTRICTED_RE.test(label ?? '')
}

/**
 * A rate the user cannot simply buy: accepted-abstract / presenter / speaker / faculty / invited rates (E2-FX1 H5), a
 * participant / same-institution / second-registrant / group rate (E2-FX2 HIGH-1). Never badged (E2-FX2 MED-3) and
 * never the directory's "from £X for <grade>".
 */
const NOT_OPEN_RATE_RE =
  /\b(?:abstracts?|presenters?|presenting|speakers?|invited|authors?|faculty(?!\s+of\b))\b|(?<!\bfull |\bother )\bparticipants?\b|\bsame (?:institution|hospital|trust|department|organi[sz]ation|centre|center)\b|\b(?:second|additional|accompanying|extra) (?:registrants?|delegates?|attendees?|persons?|participants?|people)\b|\bgroups? (?:rates?|bookings?|registrations?|discounts?)\b|\bgroups? of \d/i

/**
 * A grade joined to a non-grade condition with "&" / "and" / "+" ("ESICM Member … & Current Datathon Participant"):
 * the rate needs the condition too (E2-FX2 HIGH-1).
 */
const CONDITION_JOIN_RE =
  /(?:\s&\s|\sand\s|\s\+\s)(?:\w+\s){0,3}?(?:current|existing|previous|past|returning|alumni|holders?|subscribers?|attendees?|participants?|registrants?)\b/i

export function isConditionalRate(label: string | null | undefined): boolean {
  const l = label ?? ''
  return NOT_OPEN_RATE_RE.test(l) || CONDITION_JOIN_RE.test(l)
}

/** Resident / trainee wording (minus "fellow in training", a fellow grade of its own) — E2-FX1 H4. */
const TRAINING_WORD_RE = /\b(?:residents?|trainees?|in[\s-]training|junior doctors?)\b/
const FELLOW_IN_TRAINING_RE = /\bfellows?[\s-]+in[\s-]+training\b/g
const TRAINEE_NURSE_RE = /\btrainee\s+nurses?\b/g

/**
 * The tiers of ONE event that match the grade, keyed by their index in `tiers`. Event-level rules on top of the
 * label matcher:
 *  - a training stage named explicitly in some tier ("Student / foundation doctor / retired") wins over a generic
 *    "Trainee" tier for that grade, unless the generic tier mentions the stage itself ("incl … FY …");
 *  - two or more stages named across the event split the trainees by stage (generic tiers then need the stage);
 *  - an unmatched tier naming residents / trainees makes the training grades match nothing on the event;
 *  - a rate for another population (`isIncomeRestricted`) never matches.
 */
export function matchEventTiers<T extends GradeTier>(grade: Grade | string | null | undefined, tiers: readonly T[]): Map<number, { token: string; reason: string }> {
  const out = new Map<number, { token: string; reason: string }>()
  if (!isGrade(grade) || grade === 'Other' || tiers.length === 0) return out
  const eventLabels = tiers.map((t) => t.tier_label)
  const analyses = tiers.map((t) => analyseTierLabel(t.tier_label, { eventLabels }))
  const training = FAMILY_OF[grade] === 'trainee'
  if (training && analyses.some((a, i) => ambiguousForTraining(tiers[i].tier_label, a))) return out
  const found: { i: number; token: string; explicit: boolean }[] = []
  analyses.forEach((a, i) => {
    const token = a.grades[grade]
    if (token) found.push({ i, token, explicit: !!a.explicit[grade] })
  })
  let kept = found
  const stage = STAGE_MENTION[grade]
  // Two or more training stages named explicitly across the event ("Resident (FY)", "Resident Doctor (CT)",
  // "Resident Doctor (ST)") mean the event splits its trainees by stage: a generic "Trainee" / "Resident" tier then
  // stands for this grade only if it mentions this grade's stage (E2-FX1 H1; before, only a stage of the SAME grade
  // did this).
  const eventSplitsStages = TRAINEES.filter((g) => analyses.some((a) => a.explicit[g])).length >= 2
  if (stage && (kept.some((f) => f.explicit) || eventSplitsStages)) {
    kept = kept.filter((f) => f.explicit || stage.test(tiers[f.i].tier_label ?? ''))
  }
  // A rate for another population (LMIC / eligible / developing countries, overseas, MCh/DNB …) is never marked:
  // the profile does not say where the user trains, so "Your grade" on "Overseas Trainee" would be a guess (E2-FX1 H5;
  // before, it was kept when the grade had no unrestricted rate).
  kept = kept.filter((f) => !isIncomeRestricted(tiers[f.i].tier_label))
  // Nor is a conditional rate (accepted abstract, presenter, speaker, faculty, same institution, "& current … participant"):
  // the user cannot simply buy it (E2-FX2 MED-3, foreman decision — before, it kept a badge when the grade was right).
  kept = kept.filter((f) => !isConditionalRate(tiers[f.i].tier_label))
  for (const f of kept) out.set(f.i, { token: f.token, reason: matchReason(f.token) })
  return out
}

/**
 * E2-FX1 H4: a tier that names residents / trainees but matches no grade for a reason other than a whole-label veto
 * (ESPID "Resident/Fellow", "Trainee (Students/Fellows/Nurses)", a mixed list) leaves the event's trainee rates
 * ambiguous — the trainee grades then match nothing on that event.
 */
function ambiguousForTraining(label: string | null | undefined, a: LabelAnalysis): boolean {
  if (a.blocked === 'empty' || (a.blocked ?? '').startsWith('veto:')) return false
  if (Object.keys(a.grades).length > 0) return false
  const text = normalise(label ?? '').replace(FELLOW_IN_TRAINING_RE, ' ').replace(TRAINEE_NURSE_RE, ' ')
  return firstUnnegated(TRAINING_WORD_RE, text) !== null
}

export interface GradePrice {
  grade: Grade
  /** The "from" price. A member-only £0 rate is never this on its own (see `memberFree`). */
  min: number
  max: number
  currency: string
  /** Number of matching tiers the range was built from. */
  count: number
  /** Lowest member / non-member price among the matches when both kinds exist ("show both"). */
  memberMin: number | null
  nonMemberMin: number | null
  /**
   * E2-FX1 M2: a matching member-only rate is free. `min`/`max` then come from the other matching rates and the caption
   * says "Members: free"; when ONLY member rates are free (no paid match), `membersOnly` is true and min = max = 0 —
   * shown as "Members: free", never a bare "Free for <grade>".
   */
  memberFree?: boolean
  membersOnly?: boolean
  /** A matching rate that is not member-only is free too (e.g. a free second day); `min` is still the lowest paid rate. */
  someFree?: boolean
  /**
   * E2-FX2 MED-1: every matching rate at `min` is a member-only rate and no non-member rate matched the grade — the
   * caption says "Member rate" so "£120 for Registrar" is not read as the price a non-member pays.
   */
  memberRate?: boolean
  /** Pound value of `min` (directory "approx. £" hint for a non-GBP grade price); set by the directory loader. */
  approxGbp?: number | null
}

// "Non-member", "Nonmember", "Non ACNAP Members", "Non-BSIR Consultant Member" (one society word in between).
const NON_MEMBER_RE = /\bnon[\s-]?(?:[a-z]{2,10}[\s-]+)?members?\b|\bnonmembers?\b|\bnot a member\b/i
const MEMBER_RE = /\bmembers?\b/i

function isMemberOnly(label: string): boolean {
  return MEMBER_RE.test(label) && !NON_MEMBER_RE.test(label)
}

/**
 * "from £X for <grade>" for the directory. Mirrors the directory's own "from" price (directory_events view,
 * migration 20261212000001): on-request tiers never count. On top of that (E2-FX1):
 *  - rates the user cannot simply buy never count: another population (LMIC / eligible / developing countries,
 *    overseas, international, MCh/DNB — `isIncomeRestricted`) and accepted-abstract / presenter / speaker / faculty
 *    rates (`isConditionalRate`);
 *  - a member-only £0 rate is never the "from" on its own: the other matching rates give the price and the caption
 *    says members go free; with no other rate the price reads "Members: free" (`membersOnly`).
 * Tiers in more than one currency → null (never mix money). No match → null.
 */
export function gradePriceFrom(grade: Grade | string | null | undefined, tiers: readonly GradeTier[]): GradePrice | null {
  if (!isGrade(grade) || grade === 'Other') return null
  const usable = tiers.filter(
    (t) => !/on request/i.test(t.tier_label ?? '') && !isIncomeRestricted(t.tier_label) && !isConditionalRate(t.tier_label),
  )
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
  const currency = rows[0].currency
  const free = rows.filter((r) => r.amount === 0)
  const paid = rows.filter((r) => r.amount > 0)
  const memberFree = free.some((r) => isMemberOnly(r.label))
  if (paid.length === 0) {
    // Every matching rate is free: "Free for <grade>" only when a non-member rate says so; member-only → "Members: free".
    const membersOnly = free.every((r) => isMemberOnly(r.label))
    return membersOnly
      ? { grade, min: 0, max: 0, currency, count: rows.length, memberMin: 0, nonMemberMin: null, memberFree: true, membersOnly: true }
      : { grade, min: 0, max: 0, currency, count: rows.length, memberMin: null, nonMemberMin: null }
  }
  // Some matching rates are paid: the "from" is the lowest PAID rate (E2-FX1 M2 / L2 — never "from £0 for <grade>");
  // the free ones go in the caption.
  const amounts = paid.map((r) => r.amount)
  const member = paid.filter((r) => isMemberOnly(r.label)).map((r) => r.amount)
  const nonMember = paid.filter((r) => NON_MEMBER_RE.test(r.label)).map((r) => r.amount)
  const out: GradePrice = {
    grade,
    min: Math.min(...amounts),
    max: Math.max(...amounts),
    currency,
    count: rows.length,
    memberMin: member.length > 0 && nonMember.length > 0 ? Math.min(...member) : null,
    nonMemberMin: member.length > 0 && nonMember.length > 0 ? Math.min(...nonMember) : null,
  }
  const atMin = paid.filter((r) => r.amount === out.min)
  if (free.length === 0 && atMin.every((r) => isMemberOnly(r.label)) && !rows.some((r) => NON_MEMBER_RE.test(r.label))) {
    out.memberRate = true
  }
  if (free.length > 0) {
    if (memberFree) out.memberFree = true
    if (free.some((r) => !isMemberOnly(r.label))) out.someFree = true
    out.memberMin = memberFree ? 0 : out.memberMin
    out.nonMemberMin = nonMember.length > 0 ? Math.min(...nonMember) : null
  }
  return out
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
