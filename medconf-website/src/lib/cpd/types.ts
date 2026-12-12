// Brief D — CPD log types. Mirrors public.cpd_entries / cpd_prompt_dismissals (migration 20261213000000_cpd_log_calendar_feed).
// Shared by the /cpd page, the "I attended" entry points and the exports: change the table and this file together.

export const CPD_FORMATS = ['in_person', 'online', 'hybrid'] as const
export type CpdFormat = (typeof CPD_FORMATS)[number]

export const CPD_EVENT_TYPES = ['conference', 'course', 'workshop', 'webinar', 'other'] as const
export type CpdEventType = (typeof CPD_EVENT_TYPES)[number]

export const CPD_CATEGORIES = ['clinical', 'non_clinical', 'personal'] as const
export type CpdCategory = (typeof CPD_CATEGORIES)[number]

export type CpdPointsSource = 'event' | 'user'
export type CpdPointsStatus = 'confirmed' | 'needs_input'

/** One row of public.cpd_entries as the website reads it (RLS: the signed-in user's own rows only). */
export interface CpdEntry {
  id: string
  user_id: string
  /** NULL for an event added by hand, or once the linked event was deleted (snapshot fields keep the record). */
  conference_id: number | null
  title: string
  organiser: string | null
  start_date: string // YYYY-MM-DD
  end_date: string | null
  location: string | null
  format: CpdFormat | null
  event_type: CpdEventType | null
  specialty: string | null
  /** numeric(5,1): halves allowed (1.5). */
  cpd_points: number | null
  points_source: CpdPointsSource | null
  points_status: CpdPointsStatus
  cpd_category: CpdCategory | null
  /** <= 10,000 characters. */
  reflection: string | null
  /** <= 500 characters. */
  certificate_note: string | null
  created_at: string
  updated_at: string
}

/** Fields a client may send on insert / update (user_id defaults to auth.uid(); id / timestamps are set by the database). */
export type CpdEntryInput = Omit<CpdEntry, 'id' | 'user_id' | 'created_at' | 'updated_at'>

export const CPD_LIMITS = { title: 300, organiser: 300, location: 300, specialty: 100, reflection: 10_000, certificateNote: 500, maxPoints: 999.9 } as const

/** The reflection box's three prompts (shown as placeholder guidance; one free-text field is stored). */
export const REFLECTION_PROMPTS = [
  'What did you learn?',
  'How will it change your practice?',
  'Any further learning needed?',
] as const
