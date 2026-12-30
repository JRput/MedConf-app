// src/lib/types.ts

export type EventType = 'conference' | 'workshop' | 'course' | 'degree'

export interface Conference {
  id: number
  source_id: number | null
  source_url: string
  conference_name: string
  specialty: string | null
  // 'conference' is the historical default; 'course' rows have child rows
  // in course_sessions for each scheduled run.
  event_type: EventType
  start_date: string | null // YYYY-MM-DD — for courses, this mirrors the
                            // SOONEST upcoming session for sort/list purposes
  end_date: string | null
  start_time: string | null // HH:MM:SS
  venue_name: string | null
  /** Street address of the venue; optional until the column is applied everywhere. */
  venue_address?: string | null
  city: string | null
  /** Canonical country name (conferences.country). */
  country?: string | null
  region: string | null
  event_format: 'in_person' | 'online' | 'hybrid' | null
  is_sold_out: boolean
  cpd_accredited: boolean
  cpd_points: number | null
  abstract_open: boolean
  abstract_deadline: string | null
  // Optional curator-set free text used when an organiser confirms
  // submissions are open but hasn't published a deadline date.
  // When non-null, the detail-page abstract panel renders this in place
  // of the date — e.g. "see event page for details".
  abstract_deadline_note: string | null
  /** The exact day submissions open (or opened). Optional: absent before migration 20261231000000. */
  abstract_opens?: string | null
  /** The organiser's words when there is no exact day ("in June 2027", "soon"). */
  abstract_opens_text?: string | null
  organiser_url: string | null
  booking_url: string | null
  description: string | null
  // On-demand catch-up content (recordings of past live events). When true:
  //   - start_date holds the "available until" deadline
  //   - on_demand_original_date is when the live session originally ran
  //   - event_format is always 'online'
  is_on_demand: boolean
  on_demand_original_date: string | null
  // International / national major conference (Annual Conference, World
  // Congress, etc). Distinct from regional/local conferences which keep
  // event_type='conference' but is_flagship=false. Used to split the
  // "Conferences" directory chip into Major + Regional.
  is_flagship: boolean
  archived: boolean
  // Brief F data-accuracy fields. All optional: absent until the Brief F migration is applied
  // (code treats a missing column as null and never relies on it).
  /** When the event's own page was last read successfully-or-not by the scraper (TIMESTAMPTZ). */
  last_detail_at?: string | null
  /** Outcome of that read: 'ok' | 'unchanged' | 'failed' | 'blocked' | 'error_page' | ... Only the last three hide the 'Checked' line. */
  last_detail_outcome?: string | null
  /** Per-field evidence, e.g. { abstract_deadline: { at: '2026-12-07T01:41:00Z', text: '...' } }. */
  field_evidence?: Record<string, FieldEvidence | null> | null
  /** The event's real organiser as named on its own page (may differ from the listing society). */
  organiser_name?: string | null
  // Course-hub display fields (migration 20261205000004). Optional: absent before the migration is applied.
  /** 'sessions' (dated runs), 'local_centres' (dates set by local centres), 'none_published', or null (ordinary event). */
  schedule_type?: 'sessions' | 'local_centres' | 'none_published' | null
  /** Distinct future-session cities, or the number of centres for 'local_centres'. */
  location_count?: number | null
  location_regions?: string[] | null
  /** Up to three towns/cities, most frequent first. */
  location_sample?: string[] | null
  location_region_counts?: Record<string, number> | null
  /**
   * Cancellation / postponement notice found on the event's own page (migration 20261213000006; written only by the
   * scraper). NULL = no notice. Optional: absent before the migration is applied (absent → no notice). See lib/cancel-notice.ts.
   */
  cancel_notice?: string | null
  created_at: string
  updated_at: string
}

/** One entry of conferences.field_evidence. */
export interface FieldEvidence {
  /** When this value was last confirmed on the organiser's page. */
  at?: string | null
  text?: string | null
  url?: string | null
}

export type AvailabilityStatus = 'available' | 'limited' | 'sold_out' | 'unknown'

export interface CourseSession {
  id: string
  course_id: number
  start_date: string // YYYY-MM-DD
  end_date: string | null
  start_time: string | null
  duration_text: string | null
  availability_status: AvailabilityStatus
  spots_left: number | null
  booking_url: string | null
  venue_name: string | null
  city: string | null
  region: string | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface PricingTier {
  id: number
  conference_id: number
  // NULL = the tier applies to the whole course (or to the conference).
  // Non-null = the tier is scoped to one specific course session.
  session_id: string | null
  tier_label: string
  // `price_gbp` is a historical column name; the actual currency is in
  // `currency`. Most rows are GBP — the column default — but international
  // events (e.g. RCOG World Congress 2027) can be USD/EUR etc.
  price_gbp: number
  currency: string
  is_early_bird: boolean
  early_bird_deadline: string | null
  // Provenance (nullable; absent until the migration is applied / on old rows).
  evidence_url?: string | null
  evidence_identity?: string | null
  // Brief F: the snippet of the organiser's page the price came from, and when the tier row was written.
  evidence_text?: string | null
  written_at?: string | null
}

export interface UserProfile {
  id: string
  email: string
  full_name: string | null
  role: string | null
  specialty: string | null
  profile_completed_at: string | null
  last_specialty_alert_at: string | null
  created_at: string
  updated_at: string
}

export interface SavedConference {
  id: number
  user_id: string
  conference_id: number
  saved_at: string
}

// Matches the actual notification_preferences columns in supabase_schema.sql.
export interface NotificationPreferences {
  id: string
  email_new_conferences: boolean
  email_abstract_deadlines: boolean
  email_price_changes: boolean
  email_frequency: string // 'immediate' | 'daily' | 'weekly'
  created_at: string
  updated_at: string
}

export type ReminderType = 'abstract_deadline' | 'abstract_opens' | 'conference_start' | 'registration_deadline'
export type ReminderStatus = 'scheduled' | 'sent' | 'cancelled'

export interface UserReminder {
  id: string
  user_id: string
  conference_id: number
  reminder_type: ReminderType
  lead_time_days: number
  target_date: string // YYYY-MM-DD
  scheduled_for: string // YYYY-MM-DD
  status: ReminderStatus
  /** 'auto' rows are created by the save trigger; 'manual' by the user. Absent before the UX Brief B migration. */
  source?: 'manual' | 'auto'
  sent_at: string | null
  created_at: string
  updated_at: string
}

export type NotificationType = 'reminder' | 'new_in_specialty' | 'conference_change' | 'system' | 'contribution_update' | 'moderation' | 'source_health'

export interface NotificationItem {
  id: string
  user_id: string
  type: NotificationType
  title: string
  body: string | null
  conference_id: number | null
  /** Ids a batched specialty alert advertises; null/absent on every other row. */
  conference_ids?: number[] | null
  /**
   * Sections of a batched new-events alert (UX Brief E §3, fire_specialty_alerts.py): specialty, societies you
   * follow, saved searches. Absent before migration 20261214000000 and on every other row. Read through
   * parseNotificationSections() (lib/notifications.ts), never trusted as-is.
   */
  sections?: unknown
  reminder_id: string | null
  read_at: string | null
  created_at: string
}

// Scraper types
export interface ScraperSource {
  id: number
  source_name: string
  base_url: string
  extraction_instructions: string
  active: boolean
  last_scraped_at: string | null
  last_status: string
  // What the source primarily produces. Per-event extractors can override.
  default_event_type: 'conference' | 'course' | 'mixed'
  created_at: string
  updated_at: string
}

// Lightweight version exposed to the public frontend for filtering/badges.
// Pulled from `scraper_sources` via a public-read RLS policy (added by migration).
export interface SourceSummary {
  id: number
  source_name: string
  base_url: string
  // Short organisation label so multiple sources from the same society
  // (e.g. RCEM events + on-demand + Annual Conference) can be folded into
  // one chip on the directory. Null for sources not yet tagged.
  society: string | null
}

export interface ScraperLog {
  id: number
  source_id: number
  run_started_at: string
  run_ended_at: string | null
  status: string
  conferences_found: number
  conferences_inserted: number
  conferences_updated: number
  errors_encountered: number
  error_details: string | null
  created_at: string
}


