-- MedConf Supabase Database Schema
-- Run this in your Supabase SQL editor to set up all tables

-- ============================================
-- SCRAPER TABLES
-- ============================================

-- Table: scraper_sources
-- Registry of websites to scrape for conference data
CREATE TABLE IF NOT EXISTS scraper_sources (
    id SERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    base_url TEXT NOT NULL UNIQUE,
    extraction_instructions TEXT NOT NULL,
    active BOOLEAN DEFAULT TRUE,
    last_scraped_at TIMESTAMPTZ,
    last_status TEXT,
    pagination_type TEXT DEFAULT 'single_page' CHECK (pagination_type IN ('single_page','page_query','next_link','infinite_scroll')),
    pagination_template TEXT,
    max_pages_hint INTEGER,
    last_full_walk_at TIMESTAMPTZ,
    -- TRUE when a source's detail "page" is actually the homepage of a small
    -- subsite (info split across /tickets, /programme, /abstracts, etc).
    -- Triggers browser.fetch_multi_page_text() instead of single-page read.
    detail_is_multipage BOOLEAN DEFAULT FALSE,
    -- Hint to the scraper for which event_type the source primarily emits.
    -- Per-source extractors can override per row; this just sets the default.
    -- Short organisation label (e.g. "RCEM", "RCSEng") used to fold
    -- multiple sources from the same society into a single chip on the
    -- directory's source filter row.
    society TEXT,
    default_event_type TEXT NOT NULL DEFAULT 'conference'
        CHECK (default_event_type IN ('conference','workshop','course','mixed')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Table: scraper_logs
-- Detailed logs of each scraper run
CREATE TABLE IF NOT EXISTS scraper_logs (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES scraper_sources(id) ON DELETE CASCADE,
    run_started_at TIMESTAMPTZ NOT NULL,
    run_ended_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    conferences_found INTEGER DEFAULT 0,
    conferences_inserted INTEGER DEFAULT 0,
    conferences_updated INTEGER DEFAULT 0,
    errors_encountered INTEGER DEFAULT 0,
    error_details TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================
-- CONFERENCE TABLES
-- ============================================

-- Table: conferences
-- Core conference information
CREATE TABLE IF NOT EXISTS conferences (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES scraper_sources(id) ON DELETE SET NULL,
    listing_hash TEXT,
    last_seen_at TIMESTAMPTZ,
    last_detail_at TIMESTAMPTZ,
    conference_name TEXT NOT NULL,
    specialty TEXT,
    start_date DATE,
    end_date DATE,
    start_time TIME,
    venue_name TEXT,
    venue_address TEXT,                  -- VP2 (2026-12-12, migration 20261212000000): street address of the venue read whole from the event's own page; NULL = not read
    city TEXT,
    region TEXT,
    event_format TEXT CHECK (event_format IS NULL OR event_format IN ('in_person', 'online', 'hybrid')),
    is_sold_out BOOLEAN DEFAULT FALSE,
    cpd_accredited BOOLEAN DEFAULT FALSE,
    cpd_points INTEGER,
    abstract_open BOOLEAN DEFAULT FALSE,
    -- Curator-set free text shown in place of the date when an organiser
    -- confirms abstract submissions are open but hasn't published a deadline
    -- (e.g. "see event page for details"). When NULL, the date governs.
    abstract_deadline_note TEXT,
    -- When submissions open (20261231000000): the exact day, or the organiser's words when there is no exact day.
    abstract_opens DATE,
    abstract_opens_text TEXT CONSTRAINT conferences_abstract_opens_text_len CHECK (abstract_opens_text IS NULL OR char_length(abstract_opens_text) BETWEEN 1 AND 200),
    abstract_deadline DATE,
    -- Evidence provenance (2026-10-31, migration 20261031000000): which page a venue /
    -- abstract fact came from; identity is own_page | strong | legacy, NULL = unknown.
    venue_evidence_url TEXT,
    venue_evidence_identity TEXT CONSTRAINT conferences_venue_evidence_identity_check CHECK (venue_evidence_identity IN ('own_page','strong','legacy')),
    abstract_evidence_url TEXT,
    abstract_evidence_identity TEXT CONSTRAINT conferences_abstract_evidence_identity_check CHECK (abstract_evidence_identity IN ('own_page','strong','legacy')),
    -- Brief F data accuracy (2026-12-08, migration 20261208000000); all NULL = unknown, never backfilled.
    detail_hash TEXT,                    -- sha256 of the extracted detail payload + CONTRACT_VERSION (unchanged => skip the write, bump last_detail_at)
    last_detail_attempt_at TIMESTAMPTZ,  -- last re-read attempt, successful or not (last_detail_at = last successful read)
    last_detail_outcome TEXT CONSTRAINT conferences_last_detail_outcome_check CHECK (last_detail_outcome IS NULL OR last_detail_outcome IN ('ok','failed','blocked','error_page')),
    field_evidence JSONB,                -- {field: {text (<=200 chars), url, identity (own_page|strong), method (extractor|structured|discovery|remediator|vision|llm), at}}
    organiser_name TEXT,                 -- the event's real organiser as named on its own page (not the listing source)
    -- Remediator round-robin stamp (when the last remediation attempt started)
    remediation_attempted_at TIMESTAMPTZ,
    organiser_url TEXT,
    booking_url TEXT,
    source_url TEXT UNIQUE NOT NULL,
    description TEXT,
    -- Three-way classification:
    --   'conference' — multi-day scheduled event with talks (default)
    --   'workshop'   — single-session practical learning event (CPD courses,
    --                  webinars, training sessions)
    --   'course'     — recurring offering with multiple bookable session dates
    --                  (see course_sessions for the per-date rows)
    event_type TEXT NOT NULL DEFAULT 'conference'
        CHECK (event_type IN ('conference','workshop','course')),
    -- On-demand catch-up content. When TRUE the event is a recording of a past
    -- live session that users can register to watch until the access deadline.
    -- start_date holds the access deadline (so the row ages out of the directory
    -- after it expires); on_demand_original_date is the date the live session
    -- actually ran (informational, surfaced in the UI as "Originally aired …").
    is_on_demand BOOLEAN NOT NULL DEFAULT FALSE,
    on_demand_original_date DATE,
    -- International / national flagship conference (Annual Conference,
    -- World Congress, etc). Distinct from regional/local events which
    -- keep event_type='conference' but is_flagship=FALSE. Drives the
    -- Major / Regional split on the directory's type filter.
    is_flagship BOOLEAN NOT NULL DEFAULT FALSE,
    -- UX Brief A (2026-12-04): leadership/management and social/membership events, kept current by trigger
    -- conferences_set_is_non_clinical (migration 20261204000001; rule = public.is_non_clinical, section at the end).
    is_non_clinical BOOLEAN NOT NULL DEFAULT FALSE,
    -- UX Brief A (2026-12-04, migration 20261204000002): canonical English short country name; NULL = unknown.
    country TEXT,
    -- Resus display (2026-12-05, migration 20261205000004): how a course-hub course is scheduled and where it runs.
    -- schedule_type: sessions | local_centres | none_published; NULL = ordinary event. location_count = distinct
    -- future-session cities (or the number of centres); location_regions = their canonical regions;
    -- location_sample = up to 3 most frequent towns; location_region_counts = {region: n}. All NULL until filled.
    schedule_type TEXT CONSTRAINT conferences_schedule_type_check CHECK (schedule_type IS NULL OR schedule_type IN ('sessions','local_centres','none_published')),
    location_count INTEGER,
    location_regions TEXT[],
    location_sample TEXT[],
    location_region_counts JSONB,
    -- Description quality (2026-12-05, migration 20261205000006): reason code of the stored description ('ok' or
    -- empty|junk_markup|wrong_edition|template|fees_admin|other_event|truncated|too_thin|contains_logistics);
    -- NULL = not checked. Internal: not in directory_events or any anon function.
    description_quality TEXT,
    description_checked_at TIMESTAMPTZ,
    -- D3 (2026-12-13, migration 20261213000006): cancellation / postponement notice text found on the event's own page
    -- (<= 300 chars; NULL = none). Scraper-written. A notice never archives: the row stays live and is flagged
    -- (directory_events.may_be_cancelled, event_preview.may_be_cancelled; the text itself is not exposed there).
    cancel_notice TEXT CONSTRAINT conferences_cancel_notice_len CHECK (cancel_notice IS NULL OR char_length(cancel_notice) BETWEEN 1 AND 300),
    -- D3-FX (2026-12-13, migration 20261213000007): Europe/London date of the FIRST error_page read (404 / 410 or a
    -- cancelled title / first h1); set once by the scraper's read bookkeeping, cleared by an ok read. The CPD functions
    -- drop an ARCHIVED row only when it went away BEFORE its start: public.cpd_gone_date(...) < COALESCE(start_date,
    -- end_date) (D3-FX2; a course hub is judged per session in course_sessions_attendable).
    gone_on DATE,
    archived BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Table: course_sessions
-- One row per scheduled run of a course. A course parent row in conferences
-- (event_type = 'course') has many of these; each session has its own date
-- range, availability state, and optionally its own booking URL and pricing.
-- Conferences (event_type = 'conference') do not use this table.
CREATE TABLE IF NOT EXISTS course_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    start_date DATE NOT NULL,
    end_date DATE,
    start_time TEXT,
    -- Free text when the source publishes duration as words rather than a
    -- precise date span (e.g. "3 days", "Half day", "6 evenings").
    duration_text TEXT,
    -- Source-truth booking status for THIS specific session
    availability_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (availability_status IN ('available','limited','sold_out','unknown')),
    -- Only set when the source publishes a number ("Only 3 spots left")
    spots_left INTEGER,
    -- Some sources expose a different booking URL per session
    booking_url TEXT,
    -- Per-session venue. Many course sources run the same course at multiple
    -- regional centres, so we keep these on the session rather than the parent.
    -- Parent (conferences) row's venue/city/region stays null when sessions vary.
    venue_name TEXT,
    city TEXT,
    region TEXT,
    -- UX Brief A (2026-12-04, migration 20261204000002): canonical country name; NULL = unknown.
    country TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_course_sessions_course ON course_sessions(course_id);
CREATE INDEX IF NOT EXISTS idx_course_sessions_start_date ON course_sessions(start_date);
CREATE INDEX IF NOT EXISTS idx_course_sessions_status ON course_sessions(availability_status);
CREATE INDEX IF NOT EXISTS idx_course_sessions_city ON course_sessions(city);

-- Table: pricing_tiers
-- Conference / course pricing information (multiple tiers per parent).
-- For courses with FLAT pricing across all sessions, session_id IS NULL.
-- For courses with per-session pricing (e.g. early-bird per session),
-- session_id references a specific course_sessions row.
CREATE TABLE IF NOT EXISTS pricing_tiers (
    id SERIAL PRIMARY KEY,
    conference_id INTEGER REFERENCES conferences(id) ON DELETE CASCADE,
    session_id UUID REFERENCES course_sessions(id) ON DELETE CASCADE,
    tier_label TEXT NOT NULL,
    -- `price_gbp` is a historical column name. The real currency for the
    -- amount is the `currency` column below; most rows are GBP (the
    -- default) but international events (RCOG World Congress, etc.) can be
    -- USD/EUR/etc.
    price_gbp DECIMAL(10,2) NOT NULL,
    currency TEXT NOT NULL DEFAULT 'GBP',
    is_early_bird BOOLEAN DEFAULT FALSE,
    early_bird_deadline DATE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    -- Evidence provenance (2026-10-31, migration 20261031000000); NULL = unknown (pre-provenance rows).
    evidence_url TEXT,
    evidence_identity TEXT CONSTRAINT pricing_tiers_evidence_identity_check CHECK (evidence_identity IN ('own_page','strong','legacy')),
    written_by TEXT,
    written_at TIMESTAMPTZ DEFAULT now(),  -- migration adds it default-less then SET DEFAULT, so pre-provenance rows stay NULL
    -- Brief F (2026-12-08, migration 20261208000000): the exact page text the price was read from; NULL = unknown.
    evidence_text TEXT CONSTRAINT pricing_tiers_evidence_text_check CHECK (evidence_text IS NULL OR char_length(evidence_text) <= 400)
);
CREATE INDEX IF NOT EXISTS idx_pricing_tiers_session ON pricing_tiers(session_id);
CREATE INDEX IF NOT EXISTS idx_conferences_event_type ON conferences(event_type);

-- ============================================
-- USER TABLES
-- ============================================

-- Table: user_profiles
-- Extended user information beyond Supabase auth
CREATE TABLE IF NOT EXISTS user_profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    full_name TEXT,
    role TEXT,
    specialty TEXT,
    -- (20261101000000) institution / region / country dropped: no longer collected or read.
    -- NULL = onboarding wizard not yet completed. Route guard uses this
    -- to bounce signed-in users to /onboarding until they finish the
    -- 3-step wizard. Set on the final wizard step's submit.
    profile_completed_at TIMESTAMPTZ,
    -- Watermark for the "new in your specialty" daily alerts cron.
    -- Each run finds conferences created AFTER this timestamp matching
    -- the user's specialty, fires one batched notification, and advances
    -- the watermark. Stamped to NOW() on onboarding completion so new
    -- users only get alerted about events added after they joined
    -- (rather than every match in the catalogue).
    last_specialty_alert_at TIMESTAMPTZ,
    -- Moderator flag for /admin/moderation. Only the service role / DB
    -- owner may set it (trg_user_profiles_guard_is_admin); clients that
    -- try are rejected. See COMMUNITY CONTRIBUTIONS below.
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    -- UX Brief D (2026-12-13, migration 20261213000000): month the user's CPD appraisal year starts (default April).
    -- Covered by the existing owner UPDATE policy; read by /cpd's year selector.
    cpd_year_start_month SMALLINT NOT NULL DEFAULT 4
        CONSTRAINT user_profiles_cpd_year_start_month_check CHECK (cpd_year_start_month BETWEEN 1 AND 12),
    -- UX Brief E §1 (2026-12-14, migration 20261214000001; CHECKs in the section at the end of this file):
    -- optional home UK region (canonical UK_REGIONS) OR home country outside the UK, and up to 3 additional
    -- specialty parent slugs of interest. All nullable, never required. Covered by the existing owner policies.
    home_region TEXT,
    home_country TEXT,
    extra_specialties TEXT[]
);
CREATE INDEX IF NOT EXISTS idx_user_profiles_role ON user_profiles(role);
CREATE INDEX IF NOT EXISTS idx_user_profiles_profile_completed ON user_profiles(profile_completed_at);

-- Table: saved_conferences
-- User's saved/bookmarked conferences
CREATE TABLE IF NOT EXISTS saved_conferences (
    id SERIAL PRIMARY KEY,
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    conference_id INTEGER REFERENCES conferences(id) ON DELETE CASCADE,
    saved_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, conference_id)
);

-- Table: notification_preferences
-- User notification settings
CREATE TABLE IF NOT EXISTS notification_preferences (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email_new_conferences BOOLEAN DEFAULT TRUE,
    email_abstract_deadlines BOOLEAN DEFAULT TRUE,
    email_price_changes BOOLEAN DEFAULT FALSE,
    email_frequency TEXT DEFAULT 'weekly',
    -- 20261205000000 (UX Brief B): automatic reminders on save; a user with no row has all three on
    auto_remind_abstract BOOLEAN NOT NULL DEFAULT TRUE,
    auto_remind_early_bird BOOLEAN NOT NULL DEFAULT TRUE,
    auto_remind_start BOOLEAN NOT NULL DEFAULT TRUE,
    -- 20261205000003 (UX Brief C) + 20261223000002: emails, on by default since 2026-12-23; unsubscribe token (UNIQUE), digest watermark
    email_digest BOOLEAN NOT NULL DEFAULT TRUE,
    email_reminders BOOLEAN NOT NULL DEFAULT TRUE,
    email_token UUID NOT NULL DEFAULT gen_random_uuid() CONSTRAINT notification_preferences_email_token_key UNIQUE,
    digest_last_sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- pgcrypto provides gen_random_uuid() used below.
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Table: user_reminders
-- Reminders a user has set on a saved conference. The daily reminder
-- cron looks for rows where scheduled_for <= today AND status = 'scheduled',
-- creates a notification row, and marks the reminder as sent.
CREATE TABLE IF NOT EXISTS user_reminders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    conference_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    reminder_type TEXT NOT NULL CHECK (reminder_type IN ('abstract_deadline','abstract_opens','conference_start','registration_deadline')),
    lead_time_days INTEGER NOT NULL,
    target_date DATE NOT NULL,
    scheduled_for DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','sent','cancelled')),
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    -- 20261205000000 (UX Brief B): 'auto' = created by the saved_conferences trigger
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual','auto')),
    UNIQUE (user_id, conference_id, reminder_type, lead_time_days)
);
CREATE INDEX IF NOT EXISTS idx_user_reminders_user ON user_reminders(user_id);
CREATE INDEX IF NOT EXISTS idx_user_reminders_scheduled ON user_reminders(scheduled_for) WHERE status = 'scheduled';
CREATE INDEX IF NOT EXISTS idx_user_reminders_status_source_scheduled ON user_reminders(status, source, scheduled_for);

-- Table: notifications
-- The in-app notification feed surfaced in the bell dropdown.
-- Only the cron (service role) writes here — there's no INSERT policy
-- for end users. Users can read/update/delete their own rows only.
CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    -- 'contribution_update' = to a submitter about their community contribution;
    -- 'moderation' = daily pending-count digest to admins.
    -- 'source_health' = weekly admin digest of red/amber sources (2026-12-08, migration 20261208000000; constraint notifications_type_check).
    type TEXT NOT NULL CONSTRAINT notifications_type_check CHECK (type IN ('reminder','new_in_specialty','conference_change','system','contribution_update','moderation','source_health')),
    title TEXT NOT NULL,
    body TEXT,
    conference_id INTEGER REFERENCES conferences(id) ON DELETE CASCADE,
    reminder_id UUID REFERENCES user_reminders(id) ON DELETE SET NULL,
    -- UX Brief A (2026-12-04, migration 20261204000000): ids a batched new_in_specialty alert counted; NULL = no list.
    conference_ids INTEGER[],
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notifications_user_unread ON notifications(user_id, read_at);
CREATE INDEX IF NOT EXISTS idx_notifications_user_created ON notifications(user_id, created_at DESC);

-- ============================================
-- INDEXES
-- ============================================

-- Performance indexes for common queries
CREATE INDEX IF NOT EXISTS idx_conferences_specialty ON conferences(specialty);
CREATE INDEX IF NOT EXISTS idx_conferences_region ON conferences(region);
CREATE INDEX IF NOT EXISTS idx_conferences_start_date ON conferences(start_date);
CREATE INDEX IF NOT EXISTS idx_conferences_archived ON conferences(archived);
CREATE INDEX IF NOT EXISTS idx_conferences_is_sold_out ON conferences(is_sold_out);
CREATE INDEX IF NOT EXISTS idx_conferences_event_format ON conferences(event_format);
CREATE INDEX IF NOT EXISTS idx_conferences_source_id ON conferences(source_id);
CREATE INDEX IF NOT EXISTS idx_conferences_source_url ON conferences(source_url);
CREATE INDEX IF NOT EXISTS idx_conferences_abstract_deadline ON conferences(abstract_deadline) WHERE archived = FALSE;
CREATE INDEX IF NOT EXISTS idx_conferences_created_at ON conferences(created_at) WHERE archived = FALSE;
CREATE INDEX IF NOT EXISTS idx_pricing_tiers_conference ON pricing_tiers(conference_id);
CREATE INDEX IF NOT EXISTS idx_saved_conferences_user ON saved_conferences(user_id);
CREATE INDEX IF NOT EXISTS idx_saved_conferences_conf ON saved_conferences(conference_id);
CREATE INDEX IF NOT EXISTS idx_scraper_logs_source ON scraper_logs(source_id);

-- ============================================
-- ROW LEVEL SECURITY (RLS)
-- ============================================

-- Enable RLS on all tables
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE saved_conferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_reminders ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE conferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE pricing_tiers ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE scraper_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE scraper_logs ENABLE ROW LEVEL SECURITY;

-- ============================================
-- RLS POLICIES - USER PROFILES
-- ============================================

-- Users can view their own profile
CREATE POLICY "Users can view own profile"
    ON user_profiles FOR SELECT
    USING (auth.uid() = id);

-- Users can insert their own profile
CREATE POLICY "Users can insert own profile"
    ON user_profiles FOR INSERT
    WITH CHECK (auth.uid() = id);

-- Users can update their own profile
CREATE POLICY "Users can update own profile"
    ON user_profiles FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

-- ============================================
-- RLS POLICIES - SAVED CONFERENCES
-- ============================================

-- Users can view their own saved conferences
CREATE POLICY "Users can view own saved conferences"
    ON saved_conferences FOR SELECT
    USING (auth.uid() = user_id);

-- Users can save conferences
CREATE POLICY "Users can save conferences"
    ON saved_conferences FOR INSERT
    WITH CHECK (auth.uid() = user_id);

-- Users can delete their saved conferences
CREATE POLICY "Users can delete own saved conferences"
    ON saved_conferences FOR DELETE
    USING (auth.uid() = user_id);

-- ============================================
-- RLS POLICIES - NOTIFICATION PREFERENCES
-- ============================================

-- Users can view their own notification preferences
CREATE POLICY "Users can view own notification preferences"
    ON notification_preferences FOR SELECT
    USING (auth.uid() = id);

-- Users can insert their own notification preferences
CREATE POLICY "Users can insert own notification preferences"
    ON notification_preferences FOR INSERT
    WITH CHECK (auth.uid() = id);

-- Users can update their own notification preferences
CREATE POLICY "Users can update own notification preferences"
    ON notification_preferences FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

-- ============================================
-- RLS POLICIES - USER REMINDERS (Owner-only)
-- ============================================

CREATE POLICY "Owner can select own user_reminders"
    ON user_reminders FOR SELECT
    USING (auth.uid() = user_id);

CREATE POLICY "Owner can insert own user_reminders"
    ON user_reminders FOR INSERT
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Owner can update own user_reminders"
    ON user_reminders FOR UPDATE
    USING (auth.uid() = user_id);

CREATE POLICY "Owner can delete own user_reminders"
    ON user_reminders FOR DELETE
    USING (auth.uid() = user_id);

-- ============================================
-- RLS POLICIES - NOTIFICATIONS (Owner read-only; cron writes via service key)
-- ============================================

CREATE POLICY "Owner can select own notifications"
    ON notifications FOR SELECT
    USING (auth.uid() = user_id);

CREATE POLICY "Owner can update own notifications"
    ON notifications FOR UPDATE
    USING (auth.uid() = user_id);

CREATE POLICY "Owner can delete own notifications"
    ON notifications FOR DELETE
    USING (auth.uid() = user_id);
-- No INSERT policy — only the service role (reminder cron) creates notifications.

-- ============================================
-- RLS POLICIES - CONFERENCES (Public Read)
-- ============================================

-- Signed-in users can view non-archived conferences (access gate Phase 2, 2026-10-24; anon reads go through home_preview/event_preview)
CREATE POLICY "Authenticated can view conferences"
    ON conferences FOR SELECT TO authenticated
    USING (archived = FALSE);

-- ============================================
-- RLS POLICIES - PRICING TIERS (Public Read)
-- ============================================

-- Anyone can view pricing tiers
CREATE POLICY "Authenticated can view pricing tiers"
    ON pricing_tiers FOR SELECT TO authenticated
    USING (TRUE);

-- Anyone can view course sessions
CREATE POLICY "Authenticated can view course sessions"
    ON course_sessions FOR SELECT TO authenticated
    USING (TRUE);

-- ============================================
-- RLS POLICIES - SCRAPER TABLES (Admin Only via Service Key)
-- ============================================

-- Scraper sources: writes are admin-only (service key bypasses RLS).
CREATE POLICY "Scraper sources are admin only"
    ON scraper_sources FOR ALL
    USING (FALSE);

-- ...but the public site needs to read source names/base URLs to label
-- conference cards and build the source filter. This SELECT-only policy is
-- OR'd with the admin-only one above, so reads are public while writes stay
-- blocked. The table holds no secrets (API keys live in env / GH secrets).
-- NOTE: this was lost in the 2026-05 project migration and had to be re-added,
-- which is why source labels briefly disappeared from the cards.
CREATE POLICY "Authenticated can view scraper sources"
    ON scraper_sources FOR SELECT TO authenticated
    USING (TRUE);

-- Scraper logs: no public access (use service key)
CREATE POLICY "Scraper logs are admin only"
    ON scraper_logs FOR ALL
    USING (FALSE);

-- ============================================
-- SEED DATA - EXAMPLE SCRAPER SOURCES
-- ============================================

-- Insert example scraper sources (adjust URLs as needed)
INSERT INTO scraper_sources (source_name, base_url, extraction_instructions) VALUES
(
    'RCGP Events',
    'https://www.rcgp.org.uk/events',
    'Navigate to the events page. Find all upcoming medical conferences and CPD events. For each event, extract: name, dates, location, CPD points if mentioned, pricing tiers, and registration links.'
),
(
    'BMJ Events',
    'https://events.bmj.com/',
    'Browse the events listing. Extract all medical conferences with dates, locations, specialties, CPD information, and pricing details. Follow links to individual event pages for complete information.'
),
(
    'Royal Society of Medicine',
    'https://www.rsm.ac.uk/events/',
    'Navigate through the RSM events calendar. Extract conference details including specialty, dates, venue, CPD points, abstract submission deadlines, and registration fees for different attendee categories.'
)
ON CONFLICT (base_url) DO NOTHING;

-- ============================================
-- FUNCTIONS
-- ============================================

-- Function to automatically update updated_at timestamp
-- ============================================
-- COMMUNITY CONTRIBUTIONS (2026-10-18)
-- Full definitions (triggers, RLS, RPC bodies) live in
-- supabase/migrations/20261018000000_community_contributions.sql.
-- Rule: scraped columns are never written by the community path for
-- scraped rows; community data is overlaid only where the scraped value
-- is missing. New community events are ordinary conferences rows under
-- the inactive source 1000 ('Community submissions', society 'Community'),
-- enriched by `python -m remediator --source 1000`, never scraped.
-- Re-publish rule (20261018000005): approving a new_event whose organiser URL
-- matches an ARCHIVED source-1000 row (a hidden community event) updates and
-- un-archives that row and rebuilds its pricing_tiers instead of returning
-- 'duplicate'. Any other existing row with that source_url is still a duplicate.
-- Dates (20261018000006): community_validate_payload() requires real YYYY-MM-DD dates
-- (community_safe_date) and end >= start; expiry uses the safe cast. Hiding archives
-- the conferences row only for a 'published' new_event whose source_url this
-- contribution created; 'merged' items never archive their target.
-- Publish gate (20261018000007): approve/merge need enrichment->>'_submitted_url' (proof the address check ran) unless overridden.
-- ============================================

-- One row per user submission. kind='add_info' targets an existing
-- conference; kind='new_event' gets conference_id on approval.
CREATE TABLE IF NOT EXISTS community_contributions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- NULL = submitter deleted their account (20261101000000): only published / merged rows survive,
    -- anonymised (note + evidence_url cleared); unpublished rows are deleted by delete_my_account().
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('new_event','add_info')),
    conference_id INTEGER REFERENCES conferences(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','needs_info','published','rejected','merged','expired','hidden')),
    payload JSONB NOT NULL,            -- user-entered; shapes in medconf-website/src/lib/community/schema.ts
    enrichment JSONB,                  -- {field: {value, method, agrees}} from enrich_submissions.py
    enrichment_status TEXT NOT NULL DEFAULT 'waiting'
        CHECK (enrichment_status IN ('waiting','fetched','blocked','failed','skipped')),
    enriched_at TIMESTAMPTZ,
    evidence_url TEXT,                 -- private, for the moderator
    note TEXT,                         -- private, for the moderator
    final_payload JSONB,               -- what the moderator approved
    moderator_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    moderator_note TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CHECK (kind <> 'add_info' OR conference_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_community_contributions_status ON community_contributions (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_community_contributions_user ON community_contributions (user_id);
CREATE INDEX IF NOT EXISTS idx_community_contributions_conf ON community_contributions (conference_id);

-- Published overlay values for a scraped conference (shown only where the
-- scraped column is empty). Written by moderate_contribution() only.
CREATE TABLE IF NOT EXISTS community_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contribution_id UUID NOT NULL REFERENCES community_contributions(id) ON DELETE CASCADE,
    conference_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    field TEXT NOT NULL CHECK (field IN ('start_date','end_date','start_time','venue_name','city','region','event_format',
        'abstract_deadline','abstract_open','abstract_deadline_note','cpd_accredited','cpd_points',
        'organiser_url','booking_url','description','note')),
    value JSONB NOT NULL,
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_community_facts_conf_published ON community_facts (conference_id) WHERE is_published;

-- Community-provided fee tiers for a scraped conference (used when it has
-- no pricing_tiers). Never attached to course sessions.
CREATE TABLE IF NOT EXISTS community_tiers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contribution_id UUID NOT NULL REFERENCES community_contributions(id) ON DELETE CASCADE,
    conference_id INTEGER NOT NULL REFERENCES conferences(id) ON DELETE CASCADE,
    tier_label TEXT NOT NULL,
    price DECIMAL(10,2) NOT NULL,
    currency TEXT NOT NULL DEFAULT 'GBP',
    is_early_bird BOOLEAN DEFAULT FALSE,
    early_bird_deadline DATE,
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_community_tiers_conf_published ON community_tiers (conference_id) WHERE is_published;

-- Functions (bodies in the migration):
--   is_privileged_caller()  service role or DB owner
--   is_admin()              SECURITY DEFINER read of user_profiles.is_admin for auth.uid()
--   moderate_contribution(p_id, p_action, p_note, p_final) -> jsonb   admin only;
--       actions approve | needs_info | reject | merge | hide; approve of a
--       new_event inserts conferences (source_id 1000) + pricing_tiers and
--       returns {ok:false, code:'duplicate', conference_id} on a source_url clash.
--       Since 20261206000002 it never writes conferences.description (insert or republish): the submitted text
--       goes to event_page_text.source_text (source_text_from 'community') for the description writer.
--   expire_stale_contributions() -> int   admin or service role; closes pending
--       items whose event date has passed
-- Triggers: trg_user_profiles_guard_is_admin (clients cannot set is_admin),
--   trg_community_contributions_before_insert (owner = auth.uid(), status pending,
--   max 10 pending per user, 32 KB payload cap),
--   trg_community_contributions_before_update (owner may only resubmit).
-- RLS: contributions SELECT owner or admin, INSERT owner, UPDATE owner only
--   needs_info -> pending; facts/tiers SELECT where is_published or admin;
--   no client writes on facts/tiers. Owner policies use auth.uid() = user_id, never true for a NULL owner.
-- Account deletion (20261101000000): public.delete_my_account() RETURNS void, SECURITY DEFINER
--   (search_path public, auth), EXECUTE for authenticated only. Deletes the caller's contributions whose
--   status is not published / merged, anonymises the rest (user_id, note, evidence_url -> NULL), then deletes
--   the auth.users row (cascades to user_profiles, notification_preferences, saved_conferences,
--   user_reminders, notifications, email_outbox, cpd_entries, cpd_prompt_dismissals, calendar_feed_tokens;
--   the last four are also deleted explicitly by the erase function). The erase logic lives in _erase_user_contributions(uid) (advisory lock,
--   no grants), called by delete_my_account() via a BEFORE DELETE trigger on auth.users, so dashboard / GoTrue
--   deletions behave identically. community_contributions_before_update() is SECURITY DEFINER and, when
--   medconf.account_deletion = 'on' or the referenced auth user is gone, lets only user_id / moderator_id /
--   note / evidence_url change (to NULL); trg_notifications_skip_orphan drops (and logs) 'contribution_update'
--   notification inserts whose user_id IS NULL.
-- Seed: scraper_sources id 1000 'Community submissions' (active FALSE, society 'Community').
-- Hardening (20261018000001): community_url_ok()/community_validate_payload()
--   enforce http(s) URLs, length caps and <= 12 tiers on insert, resubmit,
--   approve, merge and publish_facts; the insert trigger takes a per-user
--   advisory lock so the pending cap cannot be raced; policy "Admins can view
--   profiles" on user_profiles; moderate_contribution() also accepts the
--   service role (automation / end-to-end tests).

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Triggers for updated_at
CREATE TRIGGER update_conferences_updated_at
    BEFORE UPDATE ON conferences
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_user_profiles_updated_at
    BEFORE UPDATE ON user_profiles
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_notification_preferences_updated_at
    BEFORE UPDATE ON notification_preferences
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();


-- ============================================
-- Remediator conditional tier insert (2026-10-24; stores evidence_text since 20261208000000)
-- Inserts tiers only when none exist; serialised only against writers that take
-- the same conferences row lock (moderate_contribution does, database.py does not).
-- ============================================
CREATE OR REPLACE FUNCTION public.remediator_insert_tiers_if_empty(p_conference_id INTEGER, p_tiers JSONB)
RETURNS INTEGER LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
  t JSONB;
  n INTEGER := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;
  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN 0;
  END IF;
  IF EXISTS (SELECT 1 FROM pricing_tiers WHERE conference_id = p_conference_id) THEN
    RETURN 0;
  END IF;
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF NULLIF(t ->> 'tier_label', '') IS NULL OR NULLIF(t ->> 'price_gbp', '') IS NULL THEN
      CONTINUE;
    END IF;
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by, evidence_text)
    VALUES (p_conference_id, t ->> 'tier_label', (t ->> 'price_gbp')::numeric,
            COALESCE(NULLIF(t ->> 'currency', ''), 'GBP'),
            COALESCE((t ->> 'is_early_bird')::boolean, FALSE),
            NULLIF(t ->> 'early_bird_deadline', '')::date,
            NULLIF(t ->> 'evidence_url', ''), t ->> 'evidence_identity', NULLIF(t ->> 'written_by', ''),
            left(NULLIF(t ->> 'evidence_text', ''), 400));   -- 20261208000000: also stores evidence_text (cut at 400)
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) TO service_role;

-- ============================================
-- ACCESS GATE PHASE 2 (2026-10-24) - two migrations, apply in this order:
--   1. 20261024000001_access_gate_phase2a_functions.sql (additive: the three functions below) - BEFORE the website deploy
--   2. 20261024000002_access_gate_phase2b_revoke.sql (policies + anon revokes) - AFTER the website deploy is live
--   Rollback of step 2: 20261024000002_rollback.sql
-- Anonymous reads of directory data are closed. The four read policies above
-- are TO authenticated; community_facts/community_tiers read policies are
-- likewise TO authenticated (migration 20261018000000 section updated by the
-- Phase 2 migration) and anon SELECT on them is revoked.
-- Also revoked from anon: SELECT on directory_events (view) and EXECUTE on
-- directory_facets(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean)
-- (both live in 20261002000000_directory_query_layer.sql, not in this file).
-- The anonymous teaser is served only by these SECURITY DEFINER functions:
-- ============================================
-- Ticket R-T4 (2026-12-14, migration 20261214000020): the public specialty/society pages' date window, shared by
-- landing_events (UX Brief E §5 section below) and home_preview's landing_* keys, so a homepage tile equals its page total.
CREATE OR REPLACE FUNCTION public.landing_window(p_start date, p_end date, p_on_demand boolean)
RETURNS boolean
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
  SELECT COALESCE(
           p_start IS NOT NULL
           AND COALESCE(p_on_demand, FALSE) = FALSE
           AND (p_start >= current_date OR p_end >= current_date)
           AND p_start <= (current_date + interval '12 months')::date,
           FALSE)
$$;

REVOKE EXECUTE ON FUNCTION public.landing_window(date, date, boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.landing_window(date, date, boolean) TO service_role;

COMMENT ON FUNCTION public.landing_window(date, date, boolean) IS
  'Ticket R-T4: the public specialty/society pages'' date window (dated, not on-demand, upcoming or running, starts within 12 months). Shared by landing_events and home_preview (landing_* keys) so page totals and homepage tiles agree. Migration 20261214000020.';

-- UX Brief A (2026-12-04, migration 20261204000004): live set excludes is_non_clinical; counts.events = clinical
-- count; counts.non_clinical = live non-clinical events left out.
-- Ticket R-T4 (2026-12-14, migration 20261214000020): + landing_specialties (per raw value, LIMIT 400) and
-- landing_societies (LIMIT 200), counted with landing_events' clinical-page rules (landing_window); migration
-- 20261223000000/000001 add 'cities' (the homepage globe: live, clinical, dated upcoming in-person or hybrid events per
-- city and country, top 40); every other key
-- unchanged. The homepage tiles use them (tile = public page total); the hero chips keep specialties / societies.
CREATE OR REPLACE FUNCTION public.home_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH live AS (
    SELECT c.id, c.conference_name, c.specialty, c.event_format, c.start_date,
           c.end_date, c.abstract_open, c.abstract_deadline, s.society,
           c.schedule_type, c.location_count
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date)
  ),
  month_rows AS (
    SELECT * FROM live
    WHERE start_date IS NOT NULL
      AND start_date <= (date_trunc('month', current_date) + interval '1 month' - interval '1 day')::date
      AND (end_date >= current_date OR (end_date IS NULL AND start_date >= current_date))
  ),
  closing AS (
    SELECT * FROM live WHERE abstract_open IS TRUE AND abstract_deadline >= current_date
  ),
  closing_window AS (
    SELECT * FROM closing WHERE abstract_deadline <= current_date + 14
  ),
  closing_list AS (
    SELECT id, conference_name, society, abstract_deadline
    FROM (
      SELECT * FROM closing_window
      UNION ALL
      SELECT * FROM closing WHERE NOT EXISTS (SELECT 1 FROM closing_window)
    ) u
    ORDER BY abstract_deadline ASC, id ASC
    LIMIT 5
  ),
  spec AS (
    SELECT specialty, count(*) AS n FROM live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 200
  ),
  soc AS (
    SELECT society, count(*) AS n FROM live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 40
  ),
  -- Ticket R-T4: the public pages' rows (landing_events, clinical page): same table rules + landing_window.
  landing_live AS (
    SELECT c.specialty, s.society
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
  ),
  landing_spec AS (
    SELECT specialty, count(*) AS n FROM landing_live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 400
  ),
  landing_soc AS (
    SELECT society, count(*) AS n FROM landing_live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 500
  ),
  -- Migrations 20261223000000 + 20261223000001: the homepage globe's cities (aggregate counts only, no venues):
  -- live, clinical, DATED upcoming or running events that are in person or hybrid, grouped by city AND country (two
  -- Cambridges stay apart), top 40.
  city_live AS (
    SELECT btrim(c.city) AS city, c.country
    FROM public.conferences c
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND c.start_date IS NOT NULL
      AND (c.start_date >= current_date OR c.end_date >= current_date)
      AND c.event_format IN ('in_person', 'hybrid')
      AND NULLIF(btrim(c.city), '') IS NOT NULL
      AND lower(btrim(c.city)) NOT IN ('tbc', 'tba', 'to be confirmed', 'to be announced', 'online', 'virtual')
  ),
  city_rank AS (
    SELECT city, country, count(*) AS n FROM city_live
    GROUP BY city, country ORDER BY n DESC, city ASC, country ASC NULLS LAST LIMIT 40
  )
  SELECT jsonb_build_object(
    'counts', jsonb_build_object(
      'events', (SELECT count(*) FROM live),
      'societies', (SELECT count(DISTINCT society) FROM live WHERE society IS NOT NULL AND society <> ''),
      'specialties', (SELECT count(DISTINCT specialty) FROM live WHERE specialty IS NOT NULL AND specialty <> ''),
      'closing_soon', (SELECT count(*) FROM closing_window),
      'this_month', (SELECT count(*) FROM month_rows),
      'online_this_month', (SELECT count(*) FROM month_rows WHERE event_format = 'online'),
      'active_sources', (SELECT count(*) FROM public.scraper_sources WHERE active = TRUE),
      'non_clinical', (SELECT count(*) FROM public.conferences c
                       WHERE c.archived = FALSE AND c.is_non_clinical = TRUE
                         AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date))
    ),
    'closing_soon', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'days_left', (abstract_deadline - current_date))
             ORDER BY abstract_deadline ASC, id ASC)
      FROM closing_list), '[]'::jsonb),
    'this_month', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'start_date', start_date, 'end_date', end_date,
               'schedule_type', schedule_type, 'location_count', location_count)
             ORDER BY start_date ASC, id ASC)
      FROM (SELECT * FROM month_rows ORDER BY start_date ASC, id ASC LIMIT 12) m), '[]'::jsonb),
    'specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM spec), '[]'::jsonb),
    'societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM soc), '[]'::jsonb),
    'landing_specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM landing_spec), '[]'::jsonb),
    'landing_societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM landing_soc), '[]'::jsonb),
    'cities', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'count', n) ORDER BY n DESC, city ASC, country ASC NULLS LAST)
      FROM city_rank), '[]'::jsonb)
  );
$$;

REVOKE ALL ON FUNCTION public.home_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.home_preview() TO anon, authenticated;

-- Public search pages (migration 20261231000001).
CREATE OR REPLACE FUNCTION public.landing_shown(p_total bigint)
RETURNS integer LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
  SELECT GREATEST(10, LEAST(20, round(COALESCE(p_total, 0) / 5.0)))::integer
$$;
REVOKE ALL ON FUNCTION public.landing_shown(bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.landing_shown(bigint) TO service_role;

-- "Submission opens 1 January 2027; ..." -> 2027-01-01. Anything else -> NULL, never an error.
CREATE OR REPLACE FUNCTION public.abstract_opens_in_note(p_note text)
RETURNS date LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog AS $$
DECLARE
  m text[] := regexp_match(p_note, '^(?:abstract )?submissions? opens? (\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (20\d{2})\M', 'i');
BEGIN
  IF m IS NULL THEN RETURN NULL; END IF;
  RETURN make_date(m[3]::int, extract(month FROM to_date(m[2], 'Month'))::int, m[1]::int);
EXCEPTION WHEN others THEN
  RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION public.abstract_opens_in_note(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.abstract_opens_in_note(text) TO service_role;

CREATE OR REPLACE FUNCTION public.event_preview(p_id integer)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT jsonb_build_object(
    'id', c.id,
    'conference_name', c.conference_name,
    'specialty', c.specialty,
    'event_type', c.event_type,
    'event_format', c.event_format,
    'is_flagship', COALESCE(c.is_flagship, FALSE),
    'is_on_demand', COALESCE(c.is_on_demand, FALSE),
    'start_date', c.start_date,
    'end_date', c.end_date,
    'city', c.city,
    'region', c.region,
    'society', s.society,
    'schedule_type', c.schedule_type,
    'location_count', c.location_count,
    'location_sample', CASE WHEN c.schedule_type = 'sessions' THEN to_jsonb(c.location_sample) END,
    'description_excerpt', NULLIF(left(btrim(regexp_replace(COALESCE(c.description, ''), '\s+', ' ', 'g')), 300), ''),
    'may_be_cancelled', (c.cancel_notice IS NOT NULL),   -- 20261213000006: a flag only, never the notice text
    -- 20261231000001: the public abstract dates, the country, and whether a venue is stored (never which one).
    'country', c.country,
    'has_venue', (COALESCE(c.event_format, '') <> 'online' AND NULLIF(btrim(c.venue_name), '') IS NOT NULL),
    'abstract_deadline', c.abstract_deadline,
    'abstract_opens', COALESCE(c.abstract_opens, public.abstract_opens_in_note(c.abstract_deadline_note)),
    'abstract_opens_text', c.abstract_opens_text
  )
  FROM public.conferences c
  LEFT JOIN public.scraper_sources s ON s.id = c.source_id
  WHERE c.id = p_id AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.event_preview(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.event_preview(integer) TO anon, authenticated;

CREATE OR REPLACE FUNCTION public.public_abstract_deadlines()
RETURNS TABLE (
  id                integer,
  conference_name   text,
  specialty         text,
  society           text,
  start_date        date,
  end_date          date,
  city              text,
  country           text,
  event_format      text,
  abstract_deadline date,
  total_count       integer
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  WITH calls AS (
    SELECT c.id, c.conference_name, c.specialty, s.society, c.start_date, c.end_date, c.city, c.country,
           c.event_format, c.abstract_deadline,
           (count(*) OVER ())::integer AS total_count,
           row_number() OVER (ORDER BY c.abstract_deadline ASC, c.start_date ASC NULLS LAST, c.id ASC) AS rn
      FROM public.conferences c
      LEFT JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE c.archived = FALSE
       AND c.is_non_clinical = FALSE
       AND c.cancel_notice IS NULL
       AND c.abstract_open IS TRUE
       AND c.abstract_deadline >= current_date
       AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date)
  )
  SELECT k.id, k.conference_name, k.specialty, k.society, k.start_date, k.end_date, k.city, k.country,
         k.event_format, k.abstract_deadline, k.total_count
    FROM calls k
   WHERE k.rn <= public.landing_shown(k.total_count)
   ORDER BY k.rn
$$;
REVOKE ALL ON FUNCTION public.public_abstract_deadlines() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.public_abstract_deadlines() TO anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION public.sitemap_events()
RETURNS TABLE(id integer, updated_at timestamptz) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT c.id, c.updated_at FROM public.conferences c
  WHERE c.archived = FALSE
    -- 20261231000001: a page with no summary, no abstract dates and no date or place is noindex (lib/event-metadata.ts).
    AND NOT (NULLIF(btrim(c.description), '') IS NULL
             AND c.abstract_deadline IS NULL AND c.abstract_opens IS NULL AND NULLIF(btrim(c.abstract_opens_text), '') IS NULL
             AND c.schedule_type IS NULL
             AND (c.start_date IS NULL OR (COALESCE(c.event_format, '') <> 'online' AND NULLIF(btrim(c.city), '') IS NULL)))
  ORDER BY c.updated_at DESC NULLS LAST, c.id DESC
  LIMIT 5000;
$$;
REVOKE ALL ON FUNCTION public.sitemap_events() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.sitemap_events() TO anon, authenticated;

-- ============================================
-- event_type 'degree' + tier replacement (2026-10-27, migrations 20261027000000/1)
-- The inline CHECKs above still list three event types; the block below widens
-- them (idempotent), so a fresh bootstrap ends at the live shape:
--   conferences.event_type IN (conference, workshop, course, degree)
--   scraper_sources.default_event_type IN (conference, workshop, course, degree, mixed)
-- The title backfill and its audit table are data migration only (see the migration file).
-- ============================================
CREATE OR REPLACE FUNCTION public.is_degree_title(p_title text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT COALESCE(p_title, '') ~* '(\y(m\.?sc|b\.?sc|mres|mphil|phd|dphil|mba|mph|pgcert|pgdip)\y|\ypostgraduate\s+(certificate|diploma)\y|\ydiploma\s+in\y|\yadvanced\s+certificate\s+in\y|\ycertificate\s+in\y.*\ylevel\s*7\y|\ymaster''?s?\s+(of|in)\y|\ybachelors?\s+of\y|\ydoctorate\s+(in|of)\y)'
     AND COALESCE(p_title, '') !~* '(\y(ceremon\w*|graduation|awards?|prepar\w*|revision|exam\w*|mock|osce|symposium|congress|conference|webinar|lecture|open\s+day|viva|workshop|open\s+evening|info(rmation)?\s+(session|evening)|alumni|interview|live\s+20\d\d|networking|taster|masterclass)\y|\yfor\s+the\s+diploma\y|,\s*(md|do|mph|mba|phd|msc|mres|mphil|dphil|pgcert|pgdip|facs|frcp|frcs|frca|mrcp|mrcs|rn|bds)\y)'
$f$;
REVOKE EXECUTE ON FUNCTION public.is_degree_title(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_degree_title(text) TO service_role;

-- Widen the CHECKs. The inline CHECKs are unnamed in the baseline, so find them
-- by definition rather than by an assumed name. Skips when already widened.
DO $$
DECLARE
  r record;
  n integer;
BEGIN
  -- conferences.event_type
  SELECT count(*) INTO n FROM pg_constraint
   WHERE conrelid = 'public.conferences'::regclass AND contype = 'c'
     AND pg_get_constraintdef(oid) LIKE '%event_type = ANY%';
  IF n > 1 THEN RAISE EXCEPTION 'conferences: % event_type CHECKs found, expected at most 1', n; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.conferences'::regclass AND contype = 'c'
                    AND pg_get_constraintdef(oid) LIKE '%event_type = ANY%'
                    AND pg_get_constraintdef(oid) LIKE '%degree%') THEN
    FOR r IN SELECT conname FROM pg_constraint
              WHERE conrelid = 'public.conferences'::regclass AND contype = 'c'
                AND pg_get_constraintdef(oid) LIKE '%event_type = ANY%' LOOP
      EXECUTE format('ALTER TABLE public.conferences DROP CONSTRAINT %I', r.conname);
    END LOOP;
    ALTER TABLE public.conferences ADD CONSTRAINT conferences_event_type_check
      CHECK (event_type IN ('conference','workshop','course','degree'));
  END IF;

  -- scraper_sources.default_event_type
  SELECT count(*) INTO n FROM pg_constraint
   WHERE conrelid = 'public.scraper_sources'::regclass AND contype = 'c'
     AND pg_get_constraintdef(oid) LIKE '%default_event_type = ANY%';
  IF n > 1 THEN RAISE EXCEPTION 'scraper_sources: % default_event_type CHECKs found, expected at most 1', n; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.scraper_sources'::regclass AND contype = 'c'
                    AND pg_get_constraintdef(oid) LIKE '%default_event_type = ANY%'
                    AND pg_get_constraintdef(oid) LIKE '%degree%') THEN
    FOR r IN SELECT conname FROM pg_constraint
              WHERE conrelid = 'public.scraper_sources'::regclass AND contype = 'c'
                AND pg_get_constraintdef(oid) LIKE '%default_event_type = ANY%' LOOP
      EXECUTE format('ALTER TABLE public.scraper_sources DROP CONSTRAINT %I', r.conname);
    END LOOP;
    ALTER TABLE public.scraper_sources ADD CONSTRAINT scraper_sources_default_event_type_check
      CHECK (default_event_type IN ('conference','workshop','course','degree','mixed'));
  END IF;
END $$;

-- Remediator: replace all-zero / single-generic-label tiers under the row lock
-- (rules in 20261027000001_remediator_replace_tiers.sql; service_role only).
CREATE OR REPLACE FUNCTION public.remediator_replace_tiers_if_zero_or_generic(p_conference_id bigint, p_tiers jsonb)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_catalog AS $$
DECLARE
  t jsonb;
  v jsonb := '[]'::jsonb;
  n_exist integer;
  n_zero integer;
  one_label text;
  price numeric;
  cur text;
  dl date;
  any_pos boolean := FALSE;
  n integer := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;

  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN RETURN 0; END IF;

  SELECT count(*), count(*) FILTER (WHERE price_gbp = 0), min(tier_label)
    INTO n_exist, n_zero, one_label
    FROM pricing_tiers WHERE conference_id = p_conference_id;
  IF n_exist = 0 THEN RETURN 0; END IF;
  IF NOT (n_zero = n_exist
          OR (n_exist = 1 AND lower(regexp_replace(btrim(one_label), '\s+', ' ', 'g'))
              IN ('standard','registration','registration fee','fee','fees','price','course fee','delegate'))) THEN
    RETURN 0;
  END IF;

  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    BEGIN
      IF NULLIF(btrim(t ->> 'tier_label'), '') IS NULL THEN CONTINUE; END IF;
      IF COALESCE(t ->> 'price_gbp', '') !~ '^\d{1,8}(\.\d{1,2})?$' THEN CONTINUE; END IF;
      cur := upper(btrim(COALESCE(t ->> 'currency', '')));
      IF cur !~ '^[A-Z]{3}$' THEN CONTINUE; END IF;   -- no GBP default, ever
      price := (t ->> 'price_gbp')::numeric;
      dl := NULL;
      IF COALESCE(t ->> 'early_bird_deadline', '') ~ '^\d{4}-\d{2}-\d{2}$' THEN
        BEGIN
          dl := (t ->> 'early_bird_deadline')::date;
        EXCEPTION WHEN others THEN
          dl := NULL;   -- an impossible date (2027-02-31) drops the deadline, never the tier
        END;
      END IF;
      IF price > 0 THEN any_pos := TRUE; END IF;
      v := v || jsonb_build_array(jsonb_build_object(
             'l', btrim(t ->> 'tier_label'), 'p', price, 'c', cur,
             'e', COALESCE((t ->> 'is_early_bird')::boolean, FALSE), 'd', dl,
             'u', NULLIF(t ->> 'evidence_url', ''), 'i', t ->> 'evidence_identity',
             'w', NULLIF(t ->> 'written_by', ''),
             'x', left(NULLIF(t ->> 'evidence_text', ''), 400)));   -- 20261208000000
    EXCEPTION WHEN others THEN
      CONTINUE;   -- bad boolean: skip this tier only (a bad date only nulls the deadline)
    END;
  END LOOP;
  IF NOT any_pos THEN RETURN 0; END IF;

  DELETE FROM pricing_tiers WHERE conference_id = p_conference_id;
  FOR t IN SELECT * FROM jsonb_array_elements(v) LOOP
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by, evidence_text)
    VALUES (p_conference_id, t ->> 'l', (t ->> 'p')::numeric, t ->> 'c', (t ->> 'e')::boolean,
            NULLIF(t ->> 'd', 'null')::date, t ->> 'u', t ->> 'i', t ->> 'w', t ->> 'x');
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) TO service_role;

-- Account deletion (20261101000000; body in the migration)
REVOKE ALL ON FUNCTION public.delete_my_account() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.delete_my_account() TO authenticated;

-- ============================================
-- UX BRIEF A data layer (2026-12-04) - migrations 20261204000000 .. 0005
--   0000 notifications.conference_ids (column above)
--   0001 is_non_clinical function + column (above) + trigger + index (below)
--   0002 conferences.country / course_sessions.country (columns above) + indexes (below)
--   0003 fx_rates (below)
--   0005 is_non_clinical v2 (the function body below; backfill is in the migration only)
--   0004 directory_events view (+7 columns), directory_facets (16 parameters; 17 since UX Brief B), directory_relevance_ids,
--        home_preview (edited in place in the ACCESS GATE section above)
-- Access: everything below is signed-in only; anon still reaches directory data solely through
-- home_preview / event_preview / sitemap_events.
-- ============================================

-- 0001 + 0005 + 20261205000001 + 20261205000002: non-clinical rule v4 (Python twin: medconf-scraper/extractors/non_clinical_rule.py)
CREATE OR REPLACE FUNCTION public.is_non_clinical(p_title text, p_specialty text, p_event_type text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT (lower(COALESCE(p_specialty, '')) = ANY (ARRAY['leadership & management', 'medical leadership', 'faculty & networking', 'finance & pensions', 'risk management', 'medico-legal', 'professionalism & ethics', 'wellbeing', 'leadership, management & professional practice']::text[])
          AND COALESCE(p_title, '') !~* '\y(update\s+in\s+medicine|paces|h?mimms|major\s+incident|teach\w*|supervis\w*|educators?|trainers?|training|medicine|surgery|surgical|resuscitation|life\s+support|simulation|exam\w*|humanitarian)\y')
      OR (COALESCE(p_title, '') ~* '(\y(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\y|\yretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\y|\yretired\y.*\y(group|members?|social)\y|\yagm\y|\yannual\s+general\s+meeting\y|\ymembers?[''’]?s?[''’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\y|\ynetworking\s+(drinks|dinner|lunch|reception|social|breakfast)\y|\yreceptions?\y(?!\s+(meeting|talk|debate|symposi\w*))|\ygala\y|\y(annual|charity|summer|winter|gala|president[''’]?s?|hospital)\s+ball\y|\yball\s+(20\d\d|night)\y|\ycarol\s+(service|concert|celebration)\y|\ycarols\y|\ymince\s+pies?\y|\y(faculty\s+)?board\s+meetings?\y|\y(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\y|\yburns\s+(night|supper)\y|\y(wellbeing|charity|sponsored|fun)\s+(walk|run)\y|\yawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\y|\y(diploma|admissions?|graduation|degree|prize|medal)\s+ceremon(y|ies)\y|\ydinner\y(?!\s+(meeting|talk|debate|symposi\w*))|\ycelebration\y|\ysocial\y(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional)))'
          AND COALESCE(p_title, '') !~* '\y(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|updates?|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*|talk|debate|grand\s+rounds|guidance|nice|diagnos\w*|case|advances|managing|insulin|antibiotic\w*|tumou?r\s+board|mdt|multidisciplinary|case\s+(review|discussion))\y'
          AND (COALESCE(p_title, '') !~* '\ymeeting\y'
               OR COALESCE(p_title, '') ~* '\y(agm|annual\s+general\s+meeting|members?[''’]?s?[''’]?\s+meeting|board\s+meetings?|retired)\y')
          AND (COALESCE(p_title, '') !~* '\y(conference|congress)\y'
               OR COALESCE(p_title, '') ~* '\y(dinner|lunch|gala|ball|reception|drinks)\y'))
$f$;
REVOKE EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) TO service_role;

CREATE OR REPLACE FUNCTION public.conferences_set_is_non_clinical()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_catalog AS $t$
BEGIN
  NEW.is_non_clinical := public.is_non_clinical(NEW.conference_name, NEW.specialty, NEW.event_type);
  RETURN NEW;
END $t$;
REVOKE EXECUTE ON FUNCTION public.conferences_set_is_non_clinical() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.conferences_set_is_non_clinical() TO service_role;

DROP TRIGGER IF EXISTS conferences_set_is_non_clinical ON public.conferences;
CREATE TRIGGER conferences_set_is_non_clinical
  BEFORE INSERT OR UPDATE OF conference_name, specialty, event_type ON public.conferences
  FOR EACH ROW EXECUTE FUNCTION public.conferences_set_is_non_clinical();


CREATE INDEX IF NOT EXISTS conferences_archived_is_non_clinical_idx
  ON public.conferences (archived, is_non_clinical);

-- 0002: country indexes
CREATE INDEX IF NOT EXISTS conferences_country_idx ON public.conferences (country);
CREATE INDEX IF NOT EXISTS course_sessions_country_idx ON public.course_sessions (country);

-- 0003: currency conversion table for price bands (written weekly by medconf-scraper/fetch_fx_rates.py)
CREATE TABLE IF NOT EXISTS public.fx_rates (
  currency     text PRIMARY KEY CHECK (currency ~ '^[A-Z]{3}$'),
  rate_to_gbp  numeric(18,8) NOT NULL CHECK (rate_to_gbp > 0),   -- GBP per 1 unit of `currency`
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  source       text NOT NULL DEFAULT 'ECB'
);
ALTER TABLE public.fx_rates ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "fx_rates_select_authenticated" ON public.fx_rates;
CREATE POLICY "fx_rates_select_authenticated" ON public.fx_rates
  FOR SELECT TO authenticated USING (true);
REVOKE ALL ON public.fx_rates FROM anon, PUBLIC;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.fx_rates FROM authenticated;
GRANT SELECT ON public.fx_rates TO authenticated;

-- 0004 (prerequisite, created by 20261002000000): full-text column + index the view and RPCs read.
ALTER TABLE public.conferences
  ADD COLUMN IF NOT EXISTS search_vector tsvector
  GENERATED ALWAYS AS (
    to_tsvector('english',
      coalesce(conference_name, '') || ' ' || coalesce(description, '') || ' ' ||
      coalesce(specialty, '') || ' ' || coalesce(city, ''))
  ) STORED;
CREATE INDEX IF NOT EXISTS idx_conferences_search_vector ON public.conferences USING GIN (search_vector);

-- ------------------------------------------------------------
-- 1. directory_events view (+ next_early_bird_deadline)
-- ------------------------------------------------------------
-- price_from / price_currency / price_from_currency: the displayed "from" price, unchanged: the
-- lowest raw tier amount and the currency of that tier (ties on amount: alphabetical currency, so the
-- result is deterministic; before this it was arbitrary).
-- price_from_gbp: MIN over the event's tiers of amount * fx_rates.rate_to_gbp (tiers whose currency
-- has no rate are ignored); NULL when no tier is convertible.
-- price_band: 'unknown' when there is no priced tier; 'free' when the lowest raw tier amount is 0
-- (any currency, same order as price_bands.py); 'unknown' when no tier is convertible; else per GBP:
-- < 100 under-100, < 300 100-300, < 500 300-500, otherwise over-500.
-- place_scope: online | uk | international | unknown (unknown = no country yet, never guessed).
-- deadline_sort_key: abstract_deadline while abstracts are open and the deadline has not passed.
CREATE OR REPLACE VIEW public.directory_events
  WITH (security_invoker = true)
AS
SELECT
  c.id,
  c.conference_name,
  c.specialty,
  c.event_type,
  c.start_date,
  c.end_date,
  c.start_time,
  c.venue_name,
  c.city,
  c.region,
  c.event_format,
  c.is_sold_out,
  c.cpd_accredited,
  c.cpd_points,
  c.abstract_open,
  c.abstract_deadline,
  c.abstract_deadline_note,
  c.organiser_url,
  c.booking_url,
  c.source_url,
  c.description,
  c.is_on_demand,
  c.on_demand_original_date,
  c.is_flagship,
  c.created_at,
  c.updated_at,
  c.source_id,
  s.society,
  s.source_name AS source_short_name,
  p.price_from,
  p.price_currency,
  CASE
    WHEN c.event_format = 'online' THEN 'unknown'
    WHEN c.region ~* '(england|scotland|wales|northern ireland|^uk$)' THEN 'uk'
    WHEN c.city ~* '^(london|glasgow|edinburgh|liverpool|manchester|birmingham|cardiff|sheffield|belfast|leeds|bristol)$' THEN 'uk'
    WHEN c.region IS NULL AND c.city IS NULL THEN 'unknown'
    ELSE 'international'
  END AS country_guess,
  c.search_vector,
  -- appended by 20261204000004 ------------------------------------------------
  c.is_non_clinical,
  c.country,
  CASE
    WHEN c.event_format = 'online' THEN 'online'
    WHEN c.country = 'United Kingdom' THEN 'uk'
    WHEN c.country IS NOT NULL THEN 'international'
    ELSE 'unknown'
  END AS place_scope,
  g.price_from_gbp,
  p.price_currency AS price_from_currency,
  CASE
    WHEN p.price_from IS NULL THEN 'unknown'
    WHEN p.price_from = 0 THEN 'free'
    WHEN g.price_from_gbp IS NULL THEN 'unknown'
    WHEN g.price_from_gbp < 100 THEN 'under-100'
    WHEN g.price_from_gbp < 300 THEN '100-300'
    WHEN g.price_from_gbp < 500 THEN '300-500'
    ELSE 'over-500'
  END AS price_band,
  CASE
    WHEN c.abstract_open IS TRUE AND c.abstract_deadline >= current_date THEN c.abstract_deadline
    ELSE NULL
  END AS deadline_sort_key,
  -- appended by 20261205000000 ------------------------------------------------
  eb.next_early_bird_deadline,
  -- appended by 20261205000004 ------------------------------------------------
  c.schedule_type,
  c.location_count,
  c.location_regions,
  c.location_sample,
  c.location_region_counts,
  -- appended by 20261213000006 (D3-T2) ----------------------------------------
  (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
  -- appended by 20261231000000 ------------------------------------------------
  c.abstract_opens,
  c.abstract_opens_text,
  COALESCE(
    c.abstract_open IS NOT TRUE
    AND (c.abstract_opens >= current_date OR (c.abstract_opens IS NULL AND c.abstract_opens_text IS NOT NULL))
    AND (c.abstract_deadline IS NULL OR c.abstract_deadline >= current_date)
    AND (c.start_date IS NULL OR c.start_date > current_date),
    FALSE) AS abstract_opening_soon
FROM public.conferences c
LEFT JOIN public.scraper_sources s ON s.id = c.source_id
LEFT JOIN LATERAL (
  SELECT
    MIN(pt.price_gbp) AS price_from,
    (array_agg(pt.currency ORDER BY pt.price_gbp ASC, pt.currency ASC))[1] AS price_currency
  FROM public.pricing_tiers pt
  WHERE pt.conference_id = c.id
    AND coalesce(pt.tier_label, '') !~* 'on request'   -- OB3: an on-request rate is never the "from" price
) p ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.price_gbp * fx.rate_to_gbp) AS price_from_gbp
  FROM public.pricing_tiers pt
  JOIN public.fx_rates fx ON fx.currency = pt.currency
  WHERE pt.conference_id = c.id
    AND coalesce(pt.tier_label, '') !~* 'on request'   -- OB3
) g ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
  FROM public.pricing_tiers pt
  WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
) eb ON true
WHERE c.archived = FALSE;

-- Posture as today: signed-in users read the view, anon nothing (CREATE OR REPLACE keeps the grants;
-- restated so a re-apply on a drifted database lands on the same posture).
REVOKE SELECT ON public.directory_events FROM PUBLIC, anon;
GRANT SELECT ON public.directory_events TO authenticated;

-- ------------------------------------------------------------
-- 2. directory_facets (+ p_early_bird_soon, facet key early_bird_soon)
-- ------------------------------------------------------------
-- Old signature dropped first: two overloads sharing a name make PostgREST named-argument calls ambiguous.
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
);
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text
);

-- Standard faceting as before: each facet applies every active filter except its own. Legacy
-- behaviour kept exactly: the legacy p_price filter is NOT applied to the region / country /
-- society / priceBucket / band facets; priceBucket and band ignore p_band too (they are price facets).
-- p_non_clinical: false (default) hides non-clinical events everywhere; true = no filter.
-- p_scope: uk | international | online (place_scope). p_country (legacy) still filters country_guess.
-- p_country_name: canonical country names (conferences.country). p_band: price_band value.
-- p_specialty_raw stays in the base set exactly as before.
-- Region (20261205000004): a course matches a region when its own region is in p_region OR any of its
-- location_regions is (multi-location courses carry region NULL). The region facet counts each course
-- once per region it covers (distinct ids; own region plus location_regions; 'unspecified' when none).
CREATE OR REPLACE FUNCTION public.directory_facets(
  p_q text DEFAULT NULL,
  p_date_from date DEFAULT NULL,
  p_date_to date DEFAULT NULL,
  p_format text[] DEFAULT NULL,
  p_type text[] DEFAULT NULL,
  p_specialty_raw text[] DEFAULT NULL,
  p_region text[] DEFAULT NULL,
  p_country text DEFAULT NULL,
  p_price text DEFAULT NULL,
  p_society text[] DEFAULT NULL,
  p_cpd boolean DEFAULT NULL,
  p_abstracts_open boolean DEFAULT NULL,
  p_non_clinical boolean DEFAULT false,
  p_scope text DEFAULT NULL,
  p_country_name text[] DEFAULT NULL,
  p_band text DEFAULT NULL,
  p_early_bird_soon boolean DEFAULT false,
  p_abstracts_opening boolean DEFAULT false
)
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public, pg_catalog
AS $$
  WITH f AS (
    SELECT d.*,
      (p_format IS NULL OR d.event_format = ANY(p_format)) AS ok_format,
      (p_type IS NULL OR d.event_type = ANY(p_type)) AS ok_type,
      (p_region IS NULL OR d.region = ANY(p_region) OR d.location_regions && p_region) AS ok_region,
      (p_country IS NULL OR d.country_guess = p_country) AS ok_country,
      (p_society IS NULL OR d.society = ANY(p_society)) AS ok_society,
      (p_cpd IS NULL OR d.cpd_accredited = p_cpd) AS ok_cpd,
      (
        p_price IS NULL OR p_price = 'any'
        OR (p_price = 'free' AND d.price_from = 0)
        OR (p_price = 'under-100' AND d.price_from IS NOT NULL AND d.price_from < 100)
        OR (p_price = 'under-300' AND d.price_from IS NOT NULL AND d.price_from < 300)
      ) AS ok_price,
      (p_scope IS NULL OR d.place_scope = p_scope) AS ok_scope,
      (p_country_name IS NULL OR d.country = ANY(p_country_name)) AS ok_cname,
      (p_band IS NULL OR d.price_band = p_band) AS ok_band,
      (p_non_clinical IS TRUE OR d.is_non_clinical = FALSE) AS ok_nc,
      (p_early_bird_soon IS NOT TRUE
        OR d.next_early_bird_deadline BETWEEN current_date AND current_date + 14) AS ok_eb
    FROM public.directory_events d
    WHERE (p_q IS NULL OR p_q = '' OR d.search_vector @@ websearch_to_tsquery('english', p_q))
      AND (p_date_from IS NULL OR d.start_date >= p_date_from)
      AND (p_date_to IS NULL OR d.start_date <= p_date_to)
      AND (p_specialty_raw IS NULL OR d.specialty = ANY(p_specialty_raw))
      AND (p_abstracts_open IS NULL OR d.abstract_open = p_abstracts_open)
      AND (p_abstracts_opening IS NOT TRUE OR d.abstract_opening_soon)
  ),
  by_format AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(event_format, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_type AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT event_type AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_region AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT r AS k, count(DISTINCT f.id) AS cnt FROM f
      CROSS JOIN LATERAL unnest(coalesce(
        nullif(array_remove(coalesce(f.location_regions, '{}'::text[]) || ARRAY[f.region], NULL), '{}'::text[]),
        ARRAY['unspecified'])) AS r
      WHERE ok_format AND ok_type AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY r) x
  ),
  by_country AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country_guess AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_society AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(society, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_price_bucket AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT
        CASE
          WHEN price_from IS NULL THEN 'unknown'
          WHEN price_from = 0 THEN 'free'
          WHEN price_from < 100 THEN 'under-100'
          WHEN price_from < 300 THEN 'under-300'
          ELSE 'over-300'
        END AS k,
        count(*) AS cnt
      FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_cpd AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(cpd_accredited, FALSE)::text AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_specialty_raw AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(specialty, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- new facets ---------------------------------------------------------
  by_scope AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT place_scope AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- International countries only, the 60 largest (ties: alphabetical).
  by_country_name AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country AS k, count(*) AS cnt FROM f
      WHERE place_scope = 'international' AND country IS NOT NULL
        AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_band AND ok_nc AND ok_eb
      GROUP BY country
      ORDER BY count(*) DESC, country ASC
      LIMIT 60) x
  ),
  by_band AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT price_band AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- Non-clinical events matching every OTHER active filter (label of the toggle).
  nc_count AS (
    SELECT count(*) AS n FROM f
    WHERE is_non_clinical
      AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
      AND ok_scope AND ok_cname AND ok_band AND ok_eb
  ),
  -- Distinct societies over the base set (query, dates, specialty, abstracts) honouring only the
  -- non-clinical switch: with default parameters this is the number of societies that have events.
  societies_live AS (
    SELECT count(DISTINCT society) AS n FROM f
    WHERE ok_nc AND society IS NOT NULL AND society <> ''
  ),
  -- Events whose next early-bird deadline falls in the next 14 days, honouring every OTHER active
  -- filter (the label of the "Early bird ending soon" chip); ok_eb itself is not applied here.
  early_bird_soon AS (
    SELECT count(*) AS n FROM f
    WHERE next_early_bird_deadline BETWEEN current_date AND current_date + 14
      AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
      AND ok_scope AND ok_cname AND ok_band AND ok_nc
  )
  SELECT jsonb_build_object(
    'format', (SELECT j FROM by_format),
    'type', (SELECT j FROM by_type),
    'region', (SELECT j FROM by_region),
    'country', (SELECT j FROM by_country),
    'society', (SELECT j FROM by_society),
    'priceBucket', (SELECT j FROM by_price_bucket),
    'cpd', (SELECT j FROM by_cpd),
    'specialtyRaw', (SELECT j FROM by_specialty_raw),
    'non_clinical', (SELECT n FROM nc_count),
    'scope', (SELECT j FROM by_scope),
    'country_name', (SELECT j FROM by_country_name),
    'band', (SELECT j FROM by_band),
    'societies_live', (SELECT n FROM societies_live),
    'early_bird_soon', (SELECT n FROM early_bird_soon)
  );
$$;

REVOKE ALL ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean, boolean
) TO authenticated, service_role;

-- ------------------------------------------------------------
-- 3. directory_relevance_ids (+ p_early_bird_soon): ids of one page, best match first
-- ------------------------------------------------------------
-- Same filters as directory_facets (every one applied). Ordered by relevance: a hit in the event's
-- own name counts first (+1, so "ESMO" lists the ESMO congresses before a society page that merely
-- mentions ESMO), then ts_rank on search_vector, then the soonest start date, then id.
-- `total` is the number of matching rows (same on every returned row). Blank query = no rows.
-- p_limit is clamped to 0..200.
DROP FUNCTION IF EXISTS public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer
);

CREATE OR REPLACE FUNCTION public.directory_relevance_ids(
  p_q text,
  p_date_from date DEFAULT NULL,
  p_date_to date DEFAULT NULL,
  p_format text[] DEFAULT NULL,
  p_type text[] DEFAULT NULL,
  p_specialty_raw text[] DEFAULT NULL,
  p_region text[] DEFAULT NULL,
  p_country text DEFAULT NULL,
  p_price text DEFAULT NULL,
  p_society text[] DEFAULT NULL,
  p_cpd boolean DEFAULT NULL,
  p_abstracts_open boolean DEFAULT NULL,
  p_non_clinical boolean DEFAULT false,
  p_scope text DEFAULT NULL,
  p_country_name text[] DEFAULT NULL,
  p_band text DEFAULT NULL,
  p_limit integer DEFAULT 30,
  p_offset integer DEFAULT 0,
  p_early_bird_soon boolean DEFAULT false,
  p_abstracts_opening boolean DEFAULT false
)
RETURNS TABLE(id integer, total bigint)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public, pg_catalog
AS $$
  WITH q AS (
    SELECT websearch_to_tsquery('english', p_q) AS tsq
    WHERE btrim(coalesce(p_q, '')) <> ''
  ),
  hits AS (
    SELECT d.id AS hit_id, d.start_date AS hit_start,
           ts_rank(d.search_vector, q.tsq)
             + CASE WHEN to_tsvector('english', coalesce(d.conference_name, '')) @@ q.tsq THEN 1 ELSE 0 END AS score
    FROM public.directory_events d
    CROSS JOIN q
    WHERE d.search_vector @@ q.tsq
      AND (p_date_from IS NULL OR d.start_date >= p_date_from)
      AND (p_date_to IS NULL OR d.start_date <= p_date_to)
      AND (p_specialty_raw IS NULL OR d.specialty = ANY(p_specialty_raw))
      AND (p_abstracts_open IS NULL OR d.abstract_open = p_abstracts_open)
      AND (p_abstracts_opening IS NOT TRUE OR d.abstract_opening_soon)
      AND (p_format IS NULL OR d.event_format = ANY(p_format))
      AND (p_type IS NULL OR d.event_type = ANY(p_type))
      AND (p_region IS NULL OR d.region = ANY(p_region) OR d.location_regions && p_region)
      AND (p_country IS NULL OR d.country_guess = p_country)
      AND (p_society IS NULL OR d.society = ANY(p_society))
      AND (p_cpd IS NULL OR d.cpd_accredited = p_cpd)
      AND (
        p_price IS NULL OR p_price = 'any'
        OR (p_price = 'free' AND d.price_from = 0)
        OR (p_price = 'under-100' AND d.price_from IS NOT NULL AND d.price_from < 100)
        OR (p_price = 'under-300' AND d.price_from IS NOT NULL AND d.price_from < 300)
      )
      AND (p_scope IS NULL OR d.place_scope = p_scope)
      AND (p_country_name IS NULL OR d.country = ANY(p_country_name))
      AND (p_band IS NULL OR d.price_band = p_band)
      AND (p_non_clinical IS TRUE OR d.is_non_clinical = FALSE)
      AND (p_early_bird_soon IS NOT TRUE
           OR d.next_early_bird_deadline BETWEEN current_date AND current_date + 14)
  )
  SELECT hit_id AS id, count(*) OVER () AS total
  FROM hits
  ORDER BY score DESC, hit_start ASC NULLS LAST, hit_id ASC
  LIMIT LEAST(GREATEST(coalesce(p_limit, 30), 0), 200)
  OFFSET GREATEST(coalesce(p_offset, 0), 0);
$$;

REVOKE ALL ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean, boolean
) TO authenticated, service_role;

-- ============================================
-- UX BRIEF B data layer (2026-12-05) - migration 20261205000000_auto_reminders.sql
--   columns: notification_preferences.auto_remind_* and user_reminders.source (tables above); index (above)
--   view: directory_events.next_early_bird_deadline (last column) and directory_facets(p_early_bird_soon,
--   facet key early_bird_soon) are edited in place in the Brief A section above.
--   Rules: reminder_target() is the single home of the target-date rules; event archived -> NULL;
--   abstract_deadline (call open, today or later, lead 7); registration_deadline (earliest early-bird deadline today or later, lead 7);
--   conference_start (start_date today or later, lead 3 [20261205000002: today counts]; course sessions: next future session; on-demand: none).
--   scheduled_for = GREATEST(target - lead, today). All functions EXECUTE service_role only.
-- ============================================

-- ------------------------------------------------------------
-- 3a. reminder_target: the single definition of "what date is this reminder about"
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.reminder_target(p_conference integer, p_type text)
RETURNS date
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
  SELECT CASE p_type
    WHEN 'abstract_deadline' THEN
      CASE WHEN c.abstract_open IS TRUE AND c.abstract_deadline >= current_date
           THEN c.abstract_deadline END
    -- The day submissions open. On the day itself the page may already say "open", so today counts either way.
    WHEN 'abstract_opens' THEN
      CASE WHEN c.abstract_opens = current_date
             OR (c.abstract_opens > current_date AND c.abstract_open IS NOT TRUE)
           THEN c.abstract_opens END
    WHEN 'registration_deadline' THEN
      (SELECT MIN(pt.early_bird_deadline) FROM public.pricing_tiers pt
        WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date)
    WHEN 'conference_start' THEN
      CASE
        WHEN c.is_on_demand IS TRUE THEN NULL
        WHEN EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
          THEN (SELECT MIN(cs.start_date) FROM public.course_sessions cs
                 WHERE cs.course_id = c.id AND cs.start_date >= current_date)
        WHEN c.start_date >= current_date THEN c.start_date
      END
  END
  FROM public.conferences c
  WHERE c.id = p_conference AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.reminder_target(integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.reminder_target(integer, text) TO service_role;

-- ------------------------------------------------------------
-- 3b. auto_reminders_for_save
-- ------------------------------------------------------------
-- Returns the number of auto rows created or updated. A row that already exists with source='manual'
-- (same user, event, type, lead) is never touched. An 'auto' row is re-targeted; one cancelled by an
-- earlier unsave goes back to 'scheduled'; a 'sent' one stays sent.
CREATE OR REPLACE FUNCTION public.auto_reminders_for_save(p_user uuid, p_conference integer)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
  v_abs  boolean := true;
  v_eb   boolean := true;
  v_st   boolean := true;
  r      record;
  v_target date;
  v_n    integer;
  v_total integer := 0;
BEGIN
  SELECT np.auto_remind_abstract, np.auto_remind_early_bird, np.auto_remind_start
    INTO v_abs, v_eb, v_st
    FROM public.notification_preferences np WHERE np.id = p_user;
  IF NOT FOUND THEN v_abs := true; v_eb := true; v_st := true; END IF;

  FOR r IN
    SELECT * FROM (VALUES
      ('abstract_deadline',     7, v_abs),
      ('abstract_opens',        0, v_abs),
      ('registration_deadline', 7, v_eb),
      ('conference_start',      3, v_st)
    ) AS t(rtype, lead, enabled)
  LOOP
    CONTINUE WHEN NOT r.enabled;
    v_target := public.reminder_target(p_conference, r.rtype);
    CONTINUE WHEN v_target IS NULL;

    INSERT INTO public.user_reminders AS ur
      (user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status, source)
    VALUES
      (p_user, p_conference, r.rtype, r.lead, v_target, GREATEST(v_target - r.lead, current_date), 'scheduled', 'auto')
    ON CONFLICT (user_id, conference_id, reminder_type, lead_time_days) DO UPDATE
      SET target_date   = EXCLUDED.target_date,
          scheduled_for = EXCLUDED.scheduled_for,
          status        = CASE WHEN ur.status = 'cancelled' THEN 'scheduled' ELSE ur.status END,
          updated_at    = now()
      WHERE ur.source = 'auto' AND ur.status IN ('scheduled','cancelled')
        AND (ur.target_date IS DISTINCT FROM EXCLUDED.target_date OR ur.status = 'cancelled');
    GET DIAGNOSTICS v_n = ROW_COUNT;
    v_total := v_total + v_n;
  END LOOP;
  RETURN v_total;
END $$;
REVOKE ALL ON FUNCTION public.auto_reminders_for_save(uuid, integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.auto_reminders_for_save(uuid, integer) TO service_role;

-- ------------------------------------------------------------
-- 3c. resync_auto_reminders (daily, before fire_reminders)
-- ------------------------------------------------------------
-- Same rules through reminder_target. Scheduled auto rows only. Target changed -> target_date and
-- scheduled_for move; target gone (date removed, call closed, event archived) -> cancelled.
CREATE OR REPLACE FUNCTION public.resync_auto_reminders()
RETURNS TABLE(updated integer, cancelled integer, created integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
  v_updated integer := 0;
  v_cancelled integer := 0;
  v_created integer := 0;
BEGIN
  WITH cur AS (
    SELECT ur.id, ur.lead_time_days, ur.target_date AS old_target,
           public.reminder_target(ur.conference_id, ur.reminder_type) AS new_target
    FROM public.user_reminders ur
    WHERE ur.status = 'scheduled' AND ur.source = 'auto'
  ),
  upd AS (
    UPDATE public.user_reminders ur
       SET target_date   = cur.new_target,
           scheduled_for = GREATEST(cur.new_target - cur.lead_time_days, current_date),
           updated_at    = now()
      FROM cur
     WHERE ur.id = cur.id AND cur.new_target IS NOT NULL AND cur.new_target <> cur.old_target
    RETURNING 1
  ),
  can AS (
    UPDATE public.user_reminders ur
       SET status = 'cancelled', updated_at = now()
      FROM cur
     WHERE ur.id = cur.id AND cur.new_target IS NULL
    RETURNING 1
  )
  SELECT (SELECT count(*) FROM upd), (SELECT count(*) FROM can) INTO v_updated, v_cancelled;

  -- Abstract dates are often published after the event was saved: give those saves their two abstract reminders
  -- now. A row the user made or switched off (source 'manual') and a sent one are never touched; a cancelled
  -- auto row comes back when its date does.
  WITH wanted AS (
    SELECT sc.user_id, sc.conference_id, k.rtype, k.lead,
           public.reminder_target(sc.conference_id, k.rtype) AS target
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id AND c.archived = FALSE
     AND (c.abstract_deadline >= current_date OR c.abstract_opens >= current_date)
    LEFT JOIN public.notification_preferences np ON np.id = sc.user_id
    CROSS JOIN (VALUES ('abstract_deadline', 7), ('abstract_opens', 0)) AS k(rtype, lead)
    WHERE COALESCE(np.auto_remind_abstract, true)
  ),
  ins AS (
    INSERT INTO public.user_reminders AS ur
      (user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status, source)
    SELECT w.user_id, w.conference_id, w.rtype, w.lead, w.target, GREATEST(w.target - w.lead, current_date),
           'scheduled', 'auto'
    FROM wanted w WHERE w.target IS NOT NULL
    ON CONFLICT (user_id, conference_id, reminder_type, lead_time_days) DO UPDATE
      SET target_date = EXCLUDED.target_date, scheduled_for = EXCLUDED.scheduled_for,
          status = 'scheduled', updated_at = now()
      WHERE ur.source = 'auto' AND ur.status = 'cancelled'
    RETURNING 1
  )
  SELECT count(*) FROM ins INTO v_created;
  RETURN QUERY SELECT v_updated, v_cancelled, v_created;
END $$;
REVOKE ALL ON FUNCTION public.resync_auto_reminders() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.resync_auto_reminders() TO service_role;

-- ------------------------------------------------------------
-- 4. triggers on saved_conferences
-- ------------------------------------------------------------
-- A failure inside the reminder logic must never block a save: it is logged as a WARNING instead.
CREATE OR REPLACE FUNCTION public.saved_conferences_after_insert()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
BEGIN
  BEGIN
    PERFORM public.auto_reminders_for_save(NEW.user_id, NEW.conference_id);
  EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'auto_reminders_for_save failed for user %, conference %: %', NEW.user_id, NEW.conference_id, SQLERRM;
  END;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.saved_conferences_after_insert() FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.saved_conferences_after_delete()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
BEGIN
  UPDATE public.user_reminders
     SET status = 'cancelled', updated_at = now()
   WHERE user_id = OLD.user_id AND conference_id = OLD.conference_id
     AND source = 'auto' AND status = 'scheduled';
  RETURN OLD;
END $$;
REVOKE ALL ON FUNCTION public.saved_conferences_after_delete() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS saved_conferences_auto_reminders_ins ON public.saved_conferences;
CREATE TRIGGER saved_conferences_auto_reminders_ins
  AFTER INSERT ON public.saved_conferences
  FOR EACH ROW EXECUTE FUNCTION public.saved_conferences_after_insert();

DROP TRIGGER IF EXISTS saved_conferences_auto_reminders_del ON public.saved_conferences;
CREATE TRIGGER saved_conferences_auto_reminders_del
  AFTER DELETE ON public.saved_conferences
  FOR EACH ROW EXECUTE FUNCTION public.saved_conferences_after_delete();

-- ============================================
-- UX BRIEF C data layer (2026-12-05) - migration 20261205000003_email.sql
--   notification_preferences.email_digest / email_reminders / email_token / digest_last_sent_at (table above).
--   email_outbox: service-role only (RLS on, NO policy, all privileges revoked from PUBLIC/anon/authenticated).
--   NO recipient address is ever stored; the sender resolves it from auth.users at send time.
--   email_unsubscribe: the only thing anon gets; returns 'ok' | 'invalid' text, never row data.
--   _erase_user_contributions (account deletion, internal) also deletes the user's outbox rows.
-- ============================================

CREATE TABLE IF NOT EXISTS public.email_outbox (
  id                  UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             UUID        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  kind                TEXT        NOT NULL CHECK (kind IN ('digest','reminder')),
  period_key          TEXT        NOT NULL,   -- ISO week for digests, reminder id for reminders
  subject             TEXT        NOT NULL,
  payload             JSONB       NOT NULL,   -- {html, text, unsubscribe_url}; never an address
  status              TEXT        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed','skipped')),
  mode                TEXT        NOT NULL CHECK (mode IN ('test','live')),
  attempts            INTEGER     NOT NULL DEFAULT 0,
  provider_message_id TEXT,
  error               TEXT,
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  sent_at             TIMESTAMPTZ,
  UNIQUE (user_id, kind, period_key)
);
ALTER TABLE public.email_outbox ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.email_outbox FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.email_outbox TO service_role;

CREATE OR REPLACE FUNCTION public.email_unsubscribe(p_token uuid, p_kind text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_id       uuid;
  v_digest   boolean;
  v_reminders boolean;
BEGIN
  IF p_token IS NULL OR p_kind IS NULL OR p_kind NOT IN ('digest', 'reminders', 'all') THEN
    RETURN 'invalid';
  END IF;

  SELECT np.id, np.email_digest, np.email_reminders
    INTO v_id, v_digest, v_reminders
    FROM public.notification_preferences np
   WHERE np.email_token = p_token;
  IF v_id IS NULL THEN
    RETURN 'invalid';
  END IF;

  IF (p_kind IN ('digest', 'all') AND v_digest) OR (p_kind IN ('reminders', 'all') AND v_reminders) THEN
    UPDATE public.notification_preferences
       SET email_digest    = CASE WHEN p_kind IN ('digest', 'all')    THEN false ELSE email_digest END,
           email_reminders = CASE WHEN p_kind IN ('reminders', 'all') THEN false ELSE email_reminders END
     WHERE id = v_id;
  END IF;
  RETURN 'ok';
END $$;
REVOKE ALL ON FUNCTION public.email_unsubscribe(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.email_unsubscribe(uuid, text) TO anon, authenticated;

-- Account deletion (20261101000000 + 20261205000003 + 20261213000000): the internal erase function, now with the
-- outbox delete and the Brief D deletes (tables in the UX BRIEF D section at the end of this file; the function is
-- created by that migration after those tables exist).
CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Queued / sent emails for this user (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.email_outbox WHERE user_id = uid;

  -- Brief D: CPD log (with reflections), "did you attend?" dismissals and the calendar feed token
  -- (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.cpd_entries WHERE user_id = uid;
  DELETE FROM public.cpd_prompt_dismissals WHERE user_id = uid;
  DELETE FROM public.calendar_feed_tokens WHERE user_id = uid;

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;
REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- ============================================
-- RESUS DISPLAY data layer (2026-12-05) - migration 20261205000004_course_locations.sql
--   conferences.schedule_type / location_count / location_regions / location_sample / location_region_counts
--   (columns above); directory_events carries them as its last five columns; directory_facets (17 parameters)
--   and directory_relevance_ids (19 parameters) keep their signatures and grants, with the region filter
--   "region = ANY(p_region) OR location_regions && p_region" (above) and the region facet counting each
--   course once per region it covers.
--   course_centres: one row per local course centre of a 'local_centres' course; town / region / country
--   ONLY (no centre name, organiser, email or phone, by design). Service-role only: RLS on, no policy,
--   nothing granted to anon / authenticated. home_preview / event_preview / sitemap_events unchanged.
-- ============================================

CREATE TABLE IF NOT EXISTS public.course_centres (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id   INTEGER     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  town        TEXT,
  region      TEXT,
  country     TEXT,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_course_centres_course ON public.course_centres (course_id);
ALTER TABLE public.course_centres ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.course_centres FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.course_centres TO service_role;

-- Table: description_backups (2026-12-05, migration 20261205000007)
-- 30-day backup of descriptions replaced by the rewrite (description_backup.py); restore with tools/restore_descriptions.py.
-- Service role only: RLS on, no policy.
CREATE TABLE IF NOT EXISTS public.description_backups (
  id              bigserial PRIMARY KEY,
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  run_id          text NOT NULL,
  old_description text,
  old_quality     text,
  new_description text,
  new_quality     text,
  reason          text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL DEFAULT now() + interval '30 days',
  restored_at     timestamptz
);
CREATE INDEX IF NOT EXISTS idx_description_backups_conference ON public.description_backups (conference_id);
CREATE INDEX IF NOT EXISTS idx_description_backups_run ON public.description_backups (run_id);
ALTER TABLE public.description_backups ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.description_backups FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.description_backups_id_seq FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.description_backups TO service_role;
GRANT ALL ON SEQUENCE public.description_backups_id_seq TO service_role;

-- Table: event_page_text (2026-12-06, migration 20261206000000) — cleaned main text + fingerprint of each event's
-- own page; the description writer reads it and rewrites only when the fingerprint moves. Service role only.
CREATE TABLE IF NOT EXISTS public.event_page_text (
  conference_id    integer PRIMARY KEY REFERENCES public.conferences(id) ON DELETE CASCADE,
  url              text,
  how              text,                      -- scrape | httpx | browser | extractor:<Class> ...
  outcome          text NOT NULL,             -- last read: ok | no_usable_text | refused | fetch_failed
  detail           text,                      -- refusal / failure reason of the last read
  main_text        text,                      -- cleaned main content of the event's own page (last GOOD read)
  fingerprint      text,                      -- sha256 of the normalised main_text
  fetched_at       timestamptz NOT NULL DEFAULT now(),
  text_changed_at  timestamptz,               -- when the fingerprint last changed
  desc_fingerprint text,                      -- fingerprint the stored description was last decided against
  desc_outcome     text,                      -- rewritten | unchanged_ok | baseline_ok | blank | left:<code> | queued:<why> | flagged:<why>
  desc_decided_at  timestamptz,
  desc_attempts    smallint NOT NULL DEFAULT 0,  -- failed description attempts on this fingerprint (20261206000001; retry after ~1 night, max 3)
  -- 20261206000002: SOURCE TEXT = what an extractor / the community path / a tool found as the event's description. INPUT to the
  -- description writer, never published as it is (only description_backup.write_with_backup writes conferences.description).
  source_text      text,
  source_text_from text,                      -- extractor | community | ...
  source_text_at   timestamptz
);
CREATE INDEX IF NOT EXISTS idx_event_page_text_desc_outcome ON public.event_page_text (desc_outcome);
ALTER TABLE public.event_page_text ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.event_page_text FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.event_page_text TO service_role;

-- ============================================
-- Brief F data accuracy (2026-12-08, migration 20261208000000) — measurement + safety-net tables, all service role only
-- (RLS on, NO policy, no grant to PUBLIC/anon/authenticated; website reads source_health only through admin_source_health()).
-- Also in this migration: conferences.{detail_hash,last_detail_attempt_at,last_detail_outcome,field_evidence,organiser_name},
-- pricing_tiers.evidence_text and the two tier RPCs above (evidence_text), notifications_type_check + 'source_health'.
-- ============================================
-- Table: data_quarantine — every value the data contract removed or replaced, kept 30 days; tools/restore_quarantine.py restores per source / reason / run.
-- RD4: also the mass-change brake's HELD changes (held_at set; never purged before decided_at; tools/held_changes.py approve / reject).
CREATE TABLE IF NOT EXISTS public.data_quarantine (
  id            bigserial PRIMARY KEY,
  run_id        text NOT NULL,
  source_id     integer,
  table_name    text NOT NULL CHECK (table_name IN ('conferences','pricing_tiers','course_sessions')),
  row_id        text,                -- conferences / pricing_tiers: the id as text; course_sessions: the session's UUID
  conference_id integer,
  field         text,
  old_value     jsonb,
  new_value     jsonb,
  reason_code   text NOT NULL,
  writer        text,
  removed_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL DEFAULT now() + interval '30 days',
  restored_at   timestamptz,
  -- 20261211000001 (RD4 mass-change brake): a change HELD for the owner's approval (not applied); decided by tools/held_changes.py
  -- (RD6: 'superseded' = closed without applying: the row changed since the hold, or a duplicate of another open entry)
  held_at       timestamptz,
  decided_at    timestamptz,
  decision      text CONSTRAINT data_quarantine_decision_check CHECK (decision IS NULL OR decision IN ('approved','rejected','superseded')),
  CONSTRAINT data_quarantine_decided_check
    CHECK ((decision IS NULL) = (decided_at IS NULL) AND (decided_at IS NULL OR held_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_held_open ON public.data_quarantine (source_id, field)
  WHERE held_at IS NOT NULL AND decided_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_data_quarantine_source_removed ON public.data_quarantine (source_id, removed_at);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_reason ON public.data_quarantine (reason_code);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_run ON public.data_quarantine (run_id);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_conference ON public.data_quarantine (conference_id);

-- Table: field_checks — nightly accuracy sample: one verdict per checked field per event.
CREATE TABLE IF NOT EXISTS public.field_checks (
  id            bigserial PRIMARY KEY,
  run_id        text NOT NULL,
  checked_at    timestamptz NOT NULL DEFAULT now(),
  conference_id integer,
  source_id     integer,
  field         text NOT NULL,
  verdict       text NOT NULL CHECK (verdict IN ('match','mismatch','unverifiable')),
  stored_value  text,
  page_value    text,
  detail        text,
  method        text
);
CREATE INDEX IF NOT EXISTS idx_field_checks_source_checked ON public.field_checks (source_id, checked_at);
CREATE INDEX IF NOT EXISTS idx_field_checks_conference_checked ON public.field_checks (conference_id, checked_at);

-- Table: contradiction_runs — nightly whole-DB contradiction scan, one row per reason code (and source) with the row ids.
CREATE TABLE IF NOT EXISTS public.contradiction_runs (
  id          bigserial PRIMARY KEY,
  run_id      text NOT NULL,
  run_at      timestamptz NOT NULL DEFAULT now(),
  reason_code text NOT NULL,
  source_id   integer,
  count       integer NOT NULL,
  row_ids     integer[]
);
CREATE INDEX IF NOT EXISTS idx_contradiction_runs_run_at ON public.contradiction_runs (run_at);
CREATE INDEX IF NOT EXISTS idx_contradiction_runs_reason_source ON public.contradiction_runs (reason_code, source_id);

-- Table: source_shape_runs — per source per run website shape fingerprint (shells, details, sessions, header signatures, alarms).
CREATE TABLE IF NOT EXISTS public.source_shape_runs (
  id                bigserial PRIMARY KEY,
  run_id            text NOT NULL,
  run_at            timestamptz NOT NULL DEFAULT now(),
  source_id         integer NOT NULL,
  shells            integer,
  details_parsed    integer,
  details_failed    integer,
  sessions_parsed   integer,
  header_signatures text[],
  fields_filled     jsonb,
  stats             jsonb,
  alarms            text[]
);
CREATE INDEX IF NOT EXISTS idx_source_shape_runs_source_run ON public.source_shape_runs (source_id, run_at);

-- Table: source_health — one row per source per day, red/amber/green/grey + payload for the owner's /admin/sources page.
CREATE TABLE IF NOT EXISTS public.source_health (
  source_id  integer NOT NULL,
  run_date   date NOT NULL,
  rag        text NOT NULL CHECK (rag IN ('red','amber','green','grey')),
  payload    jsonb NOT NULL,
  updated_at timestamptz DEFAULT now(),
  PRIMARY KEY (source_id, run_date)
);

ALTER TABLE public.data_quarantine    ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
ALTER TABLE public.field_checks       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contradiction_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_shape_runs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_health      ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.data_quarantine, public.field_checks, public.contradiction_runs,
                    public.source_shape_runs, public.source_health FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.data_quarantine_id_seq, public.field_checks_id_seq, public.contradiction_runs_id_seq,
                       public.source_shape_runs_id_seq FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.data_quarantine, public.field_checks, public.contradiction_runs,
                   public.source_shape_runs, public.source_health TO service_role;
GRANT ALL ON SEQUENCE public.data_quarantine_id_seq, public.field_checks_id_seq, public.contradiction_runs_id_seq,
                      public.source_shape_runs_id_seq TO service_role;

-- Function: admin_source_health() — the website's only read path of source_health (admin-only, SECURITY DEFINER).
-- Latest source_health row per scraper_sources row; a source with no health row yet shows NULLs.
CREATE OR REPLACE FUNCTION public.admin_source_health()
RETURNS TABLE (source_id integer, source_name text, society text, is_active boolean,
               run_date date, rag text, payload jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF NOT public.is_admin() THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN QUERY
    SELECT s.id, s.source_name, s.society, s.active, h.run_date, h.rag, h.payload
    FROM public.scraper_sources s
    LEFT JOIN LATERAL (
      SELECT sh.run_date, sh.rag, sh.payload
      FROM public.source_health sh
      WHERE sh.source_id = s.id
      ORDER BY sh.run_date DESC
      LIMIT 1
    ) h ON TRUE
    ORDER BY s.id;
END $$;
REVOKE EXECUTE ON FUNCTION public.admin_source_health() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_source_health() TO authenticated;

-- ============================================
-- Brief F, ticket OR-TD (2026-12-10, migration 20261210000000) — persistent "kept unconfirmed" flags.
-- Written by database.py (ticket OR-TA) when the data contract keeps a stored value it could not confirm; the row is deleted when a
-- later read confirms the value. source_health_report.py counts rows flagged for 7+ days (admin health page + admin notice).
-- Service role only: RLS on, NO policy, no grant to PUBLIC/anon/authenticated.
-- ============================================
CREATE TABLE IF NOT EXISTS public.contract_flags (
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  field           text NOT NULL,                       -- 'tiers' for prices, else the conference column / evidence field name
  source_id       integer NOT NULL,
  reason_code     text NOT NULL,                       -- e.g. stored_tiers_kept_unconfirmed, stored_value_kept_unconfirmed
  detail          text,
  stored_value    text,                                -- the value that was kept (service role only; never copied into the health payload)
  first_flagged_on date NOT NULL,                      -- unchanged while the flag stays open: the 7-night alarm counts from here
  last_flagged_on  date NOT NULL,
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (conference_id, field)
);
CREATE INDEX IF NOT EXISTS idx_contract_flags_source ON public.contract_flags (source_id);
ALTER TABLE public.contract_flags ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.contract_flags FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.contract_flags TO service_role;

-- ============================================
-- UX BRIEF D data layer (2026-12-13) - migration 20261213000000_cpd_log_calendar_feed.sql
--   cpd_entries: the user's CPD / attendance log with snapshot fields; owner-only RLS (select/insert/update/delete,
--     TO authenticated, user_id = auth.uid()); no anon privilege. conference_id ON DELETE SET NULL (entry survives).
--   cpd_prompt_dismissals: "Did you attend? -- Dismiss" per (user, event); owner-only select/insert/delete.
--   user_profiles.cpd_year_start_month: table definition above.
--   calendar_feed_tokens: one secret feed token per user; owner SELECT only; written only by
--     calendar_feed_token() / reset_calendar_feed_token() (SECURITY DEFINER, authenticated only).
--   calendar_feed_events(p_token): the only thing anon gets; <= 500 of the token owner's saved events (live, or archived
--     and saved while live; 12-month retention since 20261213000004), ICS columns only (no fees / tiers / currency /
--     user ids); unknown token -> 0 rows.
--   Account deletion: _erase_user_contributions (Brief C section above) deletes the three tables' rows;
--     auth.users ON DELETE CASCADE covers them too. delete_my_account() unchanged.
-- ============================================
-- ------------------------------------------------------------
-- 1. cpd_entries
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cpd_entries (
  id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid          NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  conference_id    integer       REFERENCES public.conferences(id) ON DELETE SET NULL,
  -- snapshot of the event when it was logged (or what the user typed for a manual entry)
  title            text          NOT NULL CONSTRAINT cpd_entries_title_check
                                   CHECK (char_length(btrim(title)) >= 1 AND char_length(title) <= 300),
  organiser        text          CONSTRAINT cpd_entries_organiser_check CHECK (organiser IS NULL OR char_length(organiser) <= 300),
  start_date       date          NOT NULL,
  end_date         date,
  location         text          CONSTRAINT cpd_entries_location_check CHECK (location IS NULL OR char_length(location) <= 300),
  format           text          CONSTRAINT cpd_entries_format_check CHECK (format IS NULL OR format IN ('in_person','online','hybrid')),
  event_type       text          CONSTRAINT cpd_entries_event_type_check
                                   CHECK (event_type IS NULL OR event_type IN ('conference','course','workshop','webinar','other')),
  specialty        text          CONSTRAINT cpd_entries_specialty_check CHECK (specialty IS NULL OR char_length(specialty) <= 100),
  -- points (halves allowed: certificates often say 1.5)
  cpd_points       numeric(5,1)  CONSTRAINT cpd_entries_cpd_points_check CHECK (cpd_points IS NULL OR cpd_points BETWEEN 0 AND 999.9),
  points_source    text          CONSTRAINT cpd_entries_points_source_check CHECK (points_source IS NULL OR points_source IN ('event','user')),
  points_status    text          NOT NULL CONSTRAINT cpd_entries_points_status_check CHECK (points_status IN ('confirmed','needs_input')),
  cpd_category     text          CONSTRAINT cpd_entries_cpd_category_check
                                   CHECK (cpd_category IS NULL OR cpd_category IN ('clinical','non_clinical','personal')),
  reflection       text          CONSTRAINT cpd_entries_reflection_check CHECK (reflection IS NULL OR char_length(reflection) <= 10000),
  certificate_note text          CONSTRAINT cpd_entries_certificate_note_check CHECK (certificate_note IS NULL OR char_length(certificate_note) <= 500),
  created_at       timestamptz   NOT NULL DEFAULT now(),
  updated_at       timestamptz   NOT NULL DEFAULT now(),
  CONSTRAINT cpd_entries_dates_check CHECK (end_date IS NULL OR end_date >= start_date),
  -- 20261213000004: the website's date bounds (added NOT VALID + VALIDATE in the migration)
  CONSTRAINT cpd_entries_start_date_range_check CHECK (start_date BETWEEN DATE '1990-01-01' AND DATE '2100-12-31'),
  CONSTRAINT cpd_entries_end_date_range_check CHECK (end_date IS NULL OR end_date BETWEEN DATE '1990-01-01' AND DATE '2100-12-31'),
  CONSTRAINT cpd_entries_confirmed_needs_points CHECK (points_status <> 'confirmed' OR cpd_points IS NOT NULL),
  -- One entry per (user, event). NULLs are distinct, so manual entries (conference_id NULL) are unlimited and
  -- an entry whose event was deleted (SET NULL) never collides. A plain constraint rather than a partial index
  -- so PostgREST / supabase-js on_conflict=user_id,conference_id can target it.
  CONSTRAINT cpd_entries_user_conference_key UNIQUE (user_id, conference_id)
);

CREATE INDEX IF NOT EXISTS idx_cpd_entries_user_start ON public.cpd_entries (user_id, start_date);
-- ON DELETE SET NULL from conferences scans by conference_id
CREATE INDEX IF NOT EXISTS idx_cpd_entries_conference ON public.cpd_entries (conference_id) WHERE conference_id IS NOT NULL;

-- updated_at on every update; created_at can never be rewritten by a client.
CREATE OR REPLACE FUNCTION public.cpd_entries_before_update()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := OLD.created_at;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_cpd_entries_before_update ON public.cpd_entries;
CREATE TRIGGER trg_cpd_entries_before_update
  BEFORE UPDATE ON public.cpd_entries
  FOR EACH ROW EXECUTE FUNCTION public.cpd_entries_before_update();

ALTER TABLE public.cpd_entries ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can select own cpd_entries" ON public.cpd_entries
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can insert own cpd_entries" ON public.cpd_entries
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can update own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can update own cpd_entries" ON public.cpd_entries
  FOR UPDATE TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can delete own cpd_entries" ON public.cpd_entries
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Supabase's default privileges hand new tables to anon too: take that away explicitly.
REVOKE ALL ON TABLE public.cpd_entries FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.cpd_entries TO authenticated;
GRANT ALL ON TABLE public.cpd_entries TO service_role;

-- ------------------------------------------------------------
-- 2. cpd_prompt_dismissals
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cpd_prompt_dismissals (
  user_id        uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  conference_id  integer     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  dismissed_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, conference_id)
);
CREATE INDEX IF NOT EXISTS idx_cpd_prompt_dismissals_conference ON public.cpd_prompt_dismissals (conference_id);

ALTER TABLE public.cpd_prompt_dismissals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can select own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can insert own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can delete own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR DELETE TO authenticated USING (user_id = auth.uid());

REVOKE ALL ON TABLE public.cpd_prompt_dismissals FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.cpd_prompt_dismissals TO authenticated;
GRANT ALL ON TABLE public.cpd_prompt_dismissals TO service_role;

-- ------------------------------------------------------------
-- 3. user_profiles.cpd_year_start_month: in the user_profiles table definition above (edited in place).

-- ------------------------------------------------------------
-- 4. calendar_feed_tokens + the two token functions
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.calendar_feed_tokens (
  user_id       uuid        PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  token         uuid        NOT NULL DEFAULT gen_random_uuid() CONSTRAINT calendar_feed_tokens_token_key UNIQUE,
  created_at    timestamptz NOT NULL DEFAULT now(),   -- when the CURRENT token was issued (reset renews it)
  last_used_at  timestamptz
);

ALTER TABLE public.calendar_feed_tokens ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own calendar_feed_tokens" ON public.calendar_feed_tokens;
CREATE POLICY "Owner can select own calendar_feed_tokens" ON public.calendar_feed_tokens
  FOR SELECT TO authenticated USING (user_id = auth.uid());
-- No INSERT / UPDATE / DELETE policy and no such privilege: writes go through the functions below.

REVOKE ALL ON TABLE public.calendar_feed_tokens FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.calendar_feed_tokens TO authenticated;
GRANT ALL ON TABLE public.calendar_feed_tokens TO service_role;

-- The caller's token; the row is created on the first call. Concurrent first calls are safe (ON CONFLICT).
CREATE OR REPLACE FUNCTION public.calendar_feed_token()
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_uid   uuid := auth.uid();
  v_token uuid;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.calendar_feed_tokens (user_id) VALUES (v_uid)
  ON CONFLICT (user_id) DO NOTHING;
  SELECT t.token INTO v_token FROM public.calendar_feed_tokens t WHERE t.user_id = v_uid;
  RETURN v_token;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_token() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.calendar_feed_token() TO authenticated;

-- A new token for the caller (creates the row when there is none). The old token matches nothing from the
-- moment this commits, so the old feed URL starts answering 404.
CREATE OR REPLACE FUNCTION public.reset_calendar_feed_token()
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_uid   uuid := auth.uid();
  v_token uuid;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.calendar_feed_tokens AS t (user_id, token) VALUES (v_uid, gen_random_uuid())
  ON CONFLICT (user_id) DO UPDATE
    SET token = EXCLUDED.token, created_at = now(), last_used_at = NULL
  RETURNING t.token INTO v_token;
  RETURN v_token;
END $$;

REVOKE ALL ON FUNCTION public.reset_calendar_feed_token() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.reset_calendar_feed_token() TO authenticated;

-- ------------------------------------------------------------
-- 5. calendar_feed_events: the feed body for GET /api/calendar/<token>.ics
-- ------------------------------------------------------------
-- Column names match directory_events, so the route maps a row onto DirectoryEvent exactly as
-- directoryEventFromRow does for these fields:
--   id -> id (UIDs medconf-<id>@medconf / medconf-<id>-abstract@medconf; href = /conferences/<id>)
--   conference_name -> name; start_date -> startDate; end_date -> endDate; city -> city; region -> region;
--   event_format -> format (LOCATION falls back to 'Online'); abstract_deadline -> abstractDeadline;
--   next_early_bird_deadline -> nextEarlyBirdDeadline (date only: the earliest early_bird_deadline that is
--   today or later -- the same rule as directory_events / reminder_target; no amount, label or currency).
-- Rows (20261213000004, owner decision 2026-12-13 "keep past saved events for 12 months"): the owner's saved_conferences
-- joined to conferences that are live (archived = FALSE; undated, or COALESCE(end_date, start_date) within the last
-- 12 months) or archived AND ended AND saved while live (saved_at::date <= COALESCE(end_date, start_date) + 1, the
-- my_attendable_events rule) and ended within the last 12 months. Order: latest relevant date first, so a user with
-- more than 500 saves keeps the upcoming ones (past events fall off first).
-- 20261214000010 (wave D4): + may_be_cancelled boolean (= cancel_notice IS NOT NULL) as the last column; return type
-- change => DROP + CREATE; grants re-applied below unchanged.
DROP FUNCTION IF EXISTS public.calendar_feed_events(uuid);
CREATE FUNCTION public.calendar_feed_events(p_token uuid)
RETURNS TABLE (
  id                       integer,
  conference_name          text,
  start_date               date,
  end_date                 date,
  city                     text,
  region                   text,
  event_format             text,
  abstract_deadline        date,
  next_early_bird_deadline date,
  may_be_cancelled         boolean
)
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_user   uuid;
  v_last   timestamptz;
  v_cutoff date := (current_date - interval '12 months')::date;
BEGIN
  IF p_token IS NULL THEN
    RETURN;
  END IF;

  SELECT t.user_id, t.last_used_at INTO v_user, v_last
    FROM public.calendar_feed_tokens t
   WHERE t.token = p_token;
  IF v_user IS NULL THEN
    RETURN;   -- unknown token: zero rows, nothing written
  END IF;

  -- At most one write per call, and none when the stamp is under 5 minutes old (feed readers poll).
  IF v_last IS NULL OR v_last < now() - interval '5 minutes' THEN
    BEGIN
      UPDATE public.calendar_feed_tokens t
         SET last_used_at = now()
       WHERE t.user_id = v_user
         AND t.token = p_token
         AND (t.last_used_at IS NULL OR t.last_used_at < now() - interval '5 minutes');
    EXCEPTION WHEN read_only_sql_transaction THEN
      NULL;   -- called through a read-only (GET) RPC: serve the feed, skip the stamp
    END;
  END IF;

  RETURN QUERY
  SELECT c.id,
         c.conference_name,
         c.start_date,
         c.end_date,
         c.city,
         c.region,
         c.event_format,
         c.abstract_deadline,
         eb.next_early_bird_deadline,
         (c.cancel_notice IS NOT NULL)
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id
    LEFT JOIN LATERAL (
      SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
        FROM public.pricing_tiers pt
       WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
    ) eb ON true
   WHERE sc.user_id = v_user
     AND (
           -- live: undated, or dated within the 12-month window
           (c.archived = FALSE
            AND (COALESCE(c.end_date, c.start_date) IS NULL
                 OR COALESCE(c.end_date, c.start_date) >= v_cutoff))
           -- archived: ended within the window AND saved while it was live (20261213000002 rule)
        OR (c.archived = TRUE
            AND COALESCE(c.end_date, c.start_date) < current_date
            AND COALESCE(c.end_date, c.start_date) >= v_cutoff
            -- 20261213000007 (D3-FX2): excluded only when the page went away BEFORE the event's start (gone on the
            -- start day, mid-event or after the end = attended); error_page with no date = excluded (safety net)
            AND NOT COALESCE(public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at,
                                                  c.last_detail_at) < COALESCE(c.start_date, c.end_date), FALSE)
            AND sc.saved_at IS NOT NULL
            AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1)
         )
   ORDER BY GREATEST(c.start_date, c.end_date, c.abstract_deadline, eb.next_early_bird_deadline) DESC NULLS LAST,
            c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_events(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_events(uuid) TO anon, authenticated;

-- ============================================
-- UX BRIEF D fix wave D-FX1 (2026-12-13) - migration 20261213000001_cpd_attendable_and_feed_exists.sql
--   my_attendable_events(p_days = 365): the caller's saved events INCLUDING archived ones, started (start_date <=
--     today), not on-demand, ended within p_days (NULL -> 365, clamped 0..730), <= 500 rows, latest end first.
--     CPD-snapshot columns + society code + archived flag only; no fees / tiers / currency / user ids.
--     SECURITY DEFINER, auth.uid() (NULL -> 'Sign in required'), EXECUTE authenticated only. Feeds /saved
--     "Did you attend?" and the dashboard "Log your CPD" card (the live-only conferences RLS is unchanged).
--   calendar_feed_token_exists(p_token): boolean only, anon + authenticated; the feed route uses it to answer 200
--     with an empty calendar for a valid token with no saved live events (404 stays for unknown / reset tokens).
-- ============================================

-- ------------------------------------------------------------
-- 1. my_attendable_events
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.my_attendable_events(p_days integer DEFAULT 365)
RETURNS TABLE (
  id               integer,
  conference_name  text,
  start_date       date,
  end_date         date,
  venue_name       text,
  city             text,
  country          text,
  event_format     text,
  event_type       text,
  specialty        text,
  cpd_points       integer,
  organiser_name   text,
  society          text,
  archived         boolean
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_uid  uuid := auth.uid();
  v_days integer := LEAST(GREATEST(COALESCE(p_days, 365), 0), 730);
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;

  RETURN QUERY
  -- explicit casts: the result type is the contract, whatever width the live columns carry
  SELECT c.id::integer,
         c.conference_name::text,
         c.start_date::date,
         c.end_date::date,
         c.venue_name::text,
         c.city::text,
         c.country::text,
         c.event_format::text,
         c.event_type::text,
         c.specialty::text,
         c.cpd_points::integer,
         c.organiser_name::text,
         s.society::text,
         COALESCE(c.archived, FALSE)::boolean
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE sc.user_id = v_uid
     AND c.start_date IS NOT NULL
     AND c.start_date <= current_date
     AND c.is_on_demand IS NOT TRUE
     AND COALESCE(c.end_date, c.start_date) >= current_date - v_days
     -- 20261213000002 + 20261213000007: an ARCHIVED row only when ended, saved while live and its page did not go away
     -- BEFORE its start (D3-FX2: public.cpd_gone_date; error_page with no date = gone)
     AND (c.archived IS NOT TRUE
          OR (COALESCE(c.end_date, c.start_date) < current_date
              AND NOT COALESCE(public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at,
                                                    c.last_detail_at) < COALESCE(c.start_date, c.end_date), FALSE)
              AND sc.saved_at IS NOT NULL
              AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1))
   ORDER BY COALESCE(c.end_date, c.start_date) DESC, c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.my_attendable_events(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.my_attendable_events(integer) TO authenticated;

-- ------------------------------------------------------------
-- 2. calendar_feed_token_exists
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.calendar_feed_token_exists(p_token uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
  SELECT p_token IS NOT NULL
     AND EXISTS (SELECT 1 FROM public.calendar_feed_tokens t WHERE t.token = p_token);
$$;

REVOKE ALL ON FUNCTION public.calendar_feed_token_exists(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_token_exists(uuid) TO anon, authenticated;

-- 20261213000002 (security review): public.my_attendable_events(p_days) additionally requires, for an ARCHIVED saved row,
--   COALESCE(c.end_date, c.start_date) < current_date AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1
-- (saved while the event was live; saving an old / hidden event id later reveals nothing; events archived before their
-- end - cancelled / hidden - never prompt "Did you attend?"). Full text: supabase/migrations/20261213000002_*.sql.

-- 20261213000005 (D2-FXB M1): calendar_feed_events, my_attendable_events and course_sessions_attendable also exclude an
-- ARCHIVED row whose last_detail_outcome = 'error_page' (page gone / cancelled). Full text: migrations/20261213000005_*.sql.
-- Superseded by 20261213000007 (D3-T2 + D3-FX + D3-FX2, section at the end): only when the page went away before its start.

-- 20261213000003 (security review): BEFORE INSERT trigger saved_conferences_server_saved_at stamps saved_at = now() for every
-- request that is not the service role, so my_attendable_events can trust saved_at. Full text in the migration file.

-- ============================================
-- UX BRIEF D2 (2026-12-13) - migration 20261213000004_cpd_feed_history_sessions.sql
--   calendar_feed_events: 12-month retention of past saved events (edited in place in the Brief D section above).
--   cpd_entries: start_date / end_date CHECKs 1990-01-01 .. 2100-12-31 (in the table definition above).
--   course_session_history: past course-hub sessions, copied by an AFTER DELETE trigger on course_sessions when
--     OLD.start_date <= current_date (the nightly hub sync deletes past sessions). One row per real session (natural-key
--     UNIQUE index, first capture kept); never blocks the delete. RLS on, no policies, service_role only.
--   course_sessions_attendable(p_conference_id): <= 100 past sessions (last 365 days) of a live hub, or of an archived
--     hub the caller saved while live; history UNION current, deduplicated; authenticated only; no fees, no user data.
-- ============================================
CREATE TABLE IF NOT EXISTS public.course_session_history (
  session_id   uuid        PRIMARY KEY,   -- the deleted course_sessions.id (first capture of this session)
  course_id    integer     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  start_date   date        NOT NULL,
  end_date     date,
  start_time   text,
  venue_name   text,
  city         text,
  region       text,
  country      text,
  captured_at  timestamptz NOT NULL DEFAULT now()
);

-- One row per real session (the replace path deletes and re-inserts the same session under a new id); the leading
-- (course_id, start_date) columns also serve the per-course lookups and the ON DELETE CASCADE from conferences.
CREATE UNIQUE INDEX IF NOT EXISTS course_session_history_natural_key
  ON public.course_session_history (course_id, start_date, (COALESCE(end_date, start_date)),
                                    (COALESCE(start_time, '')), (COALESCE(venue_name, '')), (COALESCE(city, '')));

ALTER TABLE public.course_session_history ENABLE ROW LEVEL SECURITY;
-- No policies: service role and the definer functions below only.
REVOKE ALL ON TABLE public.course_session_history FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.course_session_history TO service_role;

CREATE OR REPLACE FUNCTION public.course_sessions_capture_history()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
  IF OLD.start_date IS NOT NULL AND OLD.start_date <= current_date THEN
    BEGIN
      INSERT INTO public.course_session_history
             (session_id, course_id, start_date, end_date, start_time, venue_name, city, region, country)
      SELECT OLD.id, OLD.course_id, OLD.start_date, OLD.end_date, OLD.start_time::text, OLD.venue_name::text,
             OLD.city::text, OLD.region::text, OLD.country::text
       WHERE EXISTS (SELECT 1 FROM public.conferences c WHERE c.id = OLD.course_id)   -- course not being deleted
      ON CONFLICT DO NOTHING;
    EXCEPTION WHEN OTHERS THEN
      -- never block the delete; no row content in the message
      RAISE WARNING 'course_session_history: capture skipped for a session of course % (SQLSTATE %)', OLD.course_id, SQLSTATE;
    END;
  END IF;
  RETURN OLD;
END $$;

REVOKE ALL ON FUNCTION public.course_sessions_capture_history() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS course_sessions_capture_history ON public.course_sessions;
CREATE TRIGGER course_sessions_capture_history
  AFTER DELETE ON public.course_sessions
  FOR EACH ROW EXECUTE FUNCTION public.course_sessions_capture_history();

-- ------------------------------------------------------------
-- 4. course_sessions_attendable: the past sessions of one hub course, for "I attended"
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.course_sessions_attendable(p_conference_id integer)
RETURNS TABLE (
  session_key  text,
  start_date   date,
  end_date     date,
  start_time   text,
  venue_name   text,
  city         text,
  region       text,
  country      text
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_uid  uuid := auth.uid();
  v_gone date;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  IF p_conference_id IS NULL THEN
    RETURN;
  END IF;

  -- D3-FX2 (M1): an ARCHIVED hub is judged per session against the date its page went away (NULL = it did not)
  SELECT CASE WHEN c.archived IS TRUE
              THEN public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at, c.last_detail_at)
         END
    INTO v_gone
    FROM public.conferences c
   WHERE c.id = p_conference_id;

  -- Gate: the conference exists, is a course hub, and is live or was saved by the caller while live.
  IF NOT EXISTS (
    SELECT 1
      FROM public.conferences c
     WHERE c.id = p_conference_id
       AND (EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
            OR EXISTS (SELECT 1 FROM public.course_session_history h WHERE h.course_id = c.id))
       AND (c.archived IS NOT TRUE
            OR EXISTS (SELECT 1
                         FROM public.saved_conferences sc
                        WHERE sc.user_id = v_uid
                          AND sc.conference_id = c.id
                          AND sc.saved_at IS NOT NULL
                          AND ((COALESCE(c.end_date, c.start_date) < current_date
                                AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1)
                               -- D3-FX2 (M1): a hub whose page went away while sessions were still ahead: saved no
                               -- later than the day it went away (its earlier sessions stay attendable)
                               OR (v_gone IS NOT NULL AND v_gone > '-infinity'::date
                                   AND sc.saved_at::date <= v_gone))))
  ) THEN
    RETURN;   -- unknown, not a hub, or archived and not saved while live: same empty answer
  END IF;

  RETURN QUERY
  WITH s AS (
    SELECT h.session_id::text AS k, h.start_date AS sd, h.end_date AS ed, h.start_time AS st,
           h.venue_name AS vn, h.city AS ct, h.region AS rg, h.country AS cn, 0 AS pri, h.captured_at AS seen
      FROM public.course_session_history h
     WHERE h.course_id = p_conference_id
       AND h.start_date <= current_date
       AND h.start_date >= current_date - 365
       AND (v_gone IS NULL OR h.start_date <= v_gone)      -- D3-FX2 (M1) / D3-FX3: started no later than the day the
                                                           -- page went away (same rule as the event: gone on the start day = attended)
    UNION ALL
    SELECT cs.id::text, cs.start_date::date, cs.end_date::date, cs.start_time::text,
           cs.venue_name::text, cs.city::text, cs.region::text, cs.country::text, 1, NULL::timestamptz
      FROM public.course_sessions cs
     WHERE cs.course_id = p_conference_id
       AND cs.start_date <= current_date
       AND cs.start_date >= current_date - 365
       AND (v_gone IS NULL OR cs.start_date <= v_gone)
  ),
  by_id AS (       -- one row per session id, history first
    SELECT DISTINCT ON (s.k) s.*
      FROM s
     ORDER BY s.k, s.pri, s.seen NULLS LAST
  ),
  by_key AS (      -- one row per real session (the history table's natural key), history first, then first captured
    SELECT DISTINCT ON (b.sd, COALESCE(b.ed, b.sd), COALESCE(b.st, ''), COALESCE(b.vn, ''), COALESCE(b.ct, '')) b.*
      FROM by_id b
     ORDER BY b.sd, COALESCE(b.ed, b.sd), COALESCE(b.st, ''), COALESCE(b.vn, ''), COALESCE(b.ct, ''),
              b.pri, b.seen NULLS LAST, b.k
  )
  SELECT r.k, r.sd, r.ed, r.st, r.vn, r.ct, r.rg, r.cn
    FROM by_key r
   ORDER BY r.sd DESC, COALESCE(r.st, '') DESC, r.k
   LIMIT 100;
END $$;

REVOKE ALL ON FUNCTION public.course_sessions_attendable(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.course_sessions_attendable(integer) TO authenticated;

-- ============================================
-- UX BRIEF D3 (2026-12-13) - migrations 20261213000006_cancel_notice.sql + 20261213000007_cpd_gone_after_end.sql
--   Owner (2026-12-13): "a notice banner never archives. The event stays live, is flagged, and is listed in the nightly
--   report"; "An event whose page went away (or was marked gone) after it ended still counts as attended and stays in
--   the calendar feed for its 12 months. Only an event cancelled before its date drops out."
--   000006: conferences.cancel_notice (+ CHECK conferences_cancel_notice_len, column above); directory_events.
--     may_be_cancelled (= cancel_notice IS NOT NULL, last column, edited in place above); event_preview key
--     may_be_cancelled (edited in place above; a flag only, never the text). No grant / policy change.
--   000007: conferences.gone_on (column above; backfill (D3-FX2) = LEAST(London date of the last read, London date of
--     the last ok read + 1) for rows whose last read was error_page); public.cpd_gone_date(gone_on, last_detail_outcome,
--     last_detail_attempt_at, last_detail_at) (below); calendar_feed_events / my_attendable_events /
--     course_sessions_attendable (edited in place above) exclude an ARCHIVED row only when it went away BEFORE its start
--     (cpd_gone_date < COALESCE(start_date, end_date); error_page with no date = -infinity = excluded);
--     course_sessions_attendable judges a hub PER SESSION (a session that started before the page went away stays
--     attendable). Same signatures, columns, grants and caps. Full text in the migration files; rollbacks beside them.
-- ============================================

CREATE OR REPLACE FUNCTION public.cpd_gone_date(p_gone_on date, p_outcome text, p_attempt timestamptz,
                                                p_last_ok timestamptz)
RETURNS date
LANGUAGE sql
STABLE
SET search_path = public, pg_temp
AS $$
  SELECT CASE
           WHEN p_gone_on IS NOT NULL THEN p_gone_on
           WHEN p_outcome IS NOT DISTINCT FROM 'error_page'
             THEN COALESCE(LEAST((p_attempt AT TIME ZONE 'Europe/London')::date,
                                 (p_last_ok AT TIME ZONE 'Europe/London')::date + 1),
                           '-infinity'::date)
         END
$$;

REVOKE ALL ON FUNCTION public.cpd_gone_date(date, text, timestamptz, timestamptz) FROM PUBLIC, anon, authenticated;

-- ============================================================
-- UX Brief E §5 (2026-12-13, migration 20261213000008_landing_events): public specialty / society landing pages.
-- Anonymous-callable, bounded (at most the next 10 rows since ticket R-T4 / migration 20261214000020, plus total_count =
-- how many match; next 12 months via landing_window), 13 public columns only (no fees, CPD points or deadlines).
-- The website passes expandSpecialtyFilter([slug]) as p_specialty_raw (the taxonomy lives only in TypeScript, the
-- same mechanism as directory_facets(p_specialty_raw)). Non-clinical rows only on the leadership-management parent.
-- ============================================================
DROP FUNCTION IF EXISTS public.landing_events(text, text, text[]);

CREATE OR REPLACE FUNCTION public.landing_events(p_kind text, p_key text, p_specialty_raw text[] DEFAULT NULL)
RETURNS TABLE (
  id               integer,
  conference_name  text,
  start_date       date,
  end_date         date,
  city             text,
  country          text,
  event_format     text,
  event_type       text,
  society          text,
  schedule_type    text,
  location_count   integer,
  location_sample  text[],
  may_be_cancelled boolean,
  total_count      integer
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_leader  boolean := FALSE;
BEGIN
  -- Input validation: anything unexpected is zero rows, never an error.
  IF p_kind IS NULL OR p_kind NOT IN ('specialty', 'society') THEN
    RETURN;
  END IF;
  IF p_key IS NULL OR length(p_key) < 1 OR length(p_key) > 100 THEN
    RETURN;
  END IF;

  IF p_kind = 'society' THEN
    RETURN QUERY
    SELECT x.id, x.conference_name, x.start_date, x.end_date, x.city, x.country, x.event_format, x.event_type,
           x.society, x.schedule_type, x.location_count, x.location_sample, x.may_be_cancelled, x.total_count
      FROM (
      SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
             c.event_format, c.event_type, s.society,
             c.schedule_type, c.location_count,
             CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END AS location_sample,
             (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
             (count(*) OVER ())::integer AS total_count,
             row_number() OVER (ORDER BY c.start_date ASC, c.id ASC) AS rn
        FROM public.conferences c
        JOIN public.scraper_sources s ON s.id = c.source_id
       WHERE s.society = p_key
         AND c.archived = FALSE
         AND c.is_non_clinical = FALSE
         AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
      ) x
     WHERE x.rn <= public.landing_shown(x.total_count)
     ORDER BY x.rn;
    RETURN;
  END IF;

  -- p_kind = 'specialty'
  IF p_key !~ '^[a-z][a-z0-9-]{0,63}$' THEN
    RETURN;
  END IF;
  IF p_specialty_raw IS NULL OR cardinality(p_specialty_raw) < 1 OR cardinality(p_specialty_raw) > 400 THEN
    RETURN;
  END IF;
  IF EXISTS (SELECT 1 FROM unnest(p_specialty_raw) AS r(v) WHERE r.v IS NULL OR length(r.v) < 1 OR length(r.v) > 200) THEN
    RETURN;
  END IF;
  v_leader := (p_key = 'leadership-management');

  RETURN QUERY
  SELECT x.id, x.conference_name, x.start_date, x.end_date, x.city, x.country, x.event_format, x.event_type,
         x.society, x.schedule_type, x.location_count, x.location_sample, x.may_be_cancelled, x.total_count
    FROM (
    SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
           c.event_format, c.event_type, s.society,
           c.schedule_type, c.location_count,
           CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END AS location_sample,
           (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
           (count(*) OVER ())::integer AS total_count,
           row_number() OVER (ORDER BY c.start_date ASC, c.id ASC) AS rn
      FROM public.conferences c
      LEFT JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE c.specialty = ANY (p_specialty_raw)
       AND c.archived = FALSE
       AND (v_leader OR c.is_non_clinical = FALSE)
       AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
    ) x
   WHERE x.rn <= public.landing_shown(x.total_count)
   ORDER BY x.rn;
END $$;

REVOKE ALL ON FUNCTION public.landing_events(text, text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.landing_events(text, text, text[]) TO anon, authenticated, service_role;

COMMENT ON FUNCTION public.landing_events(text, text, text[]) IS
  'UX Brief E §5 + ticket R-T4: public specialty/society landing pages. 13 public columns only (names, dates, places, society, format, type, location count/sample, may-be-cancelled flag; no fees, CPD, deadlines) plus total_count; at most 10 rows (the next 10), next 12 months (landing_window), clinical only except the leadership-management parent. Migrations 20261213000008, 20261214000020.';

-- ============================================================
-- UX Brief E §3 (2026-12-14, migration 20261214000000_follows_saved_searches): follow societies + saved searches.
--   user_follows (PK user_id, society_code): owner-only select / insert / delete; <= 200 per user (SQLSTATE MC011).
--   saved_searches: named normalised directory query (printable ASCII, <= 2000), name <= 80, UNIQUE (user_id, query),
--     <= 10 per user by trigger (SQLSTATE MC010 'saved_search_limit'); owner-only RLS; clients UPDATE name only;
--     created_at / last_alerted_at server-controlled (last_alerted_at written by fire_specialty_alerts.py).
--   notifications.sections jsonb: sections of a batched new-events alert (specialty / societies / saved searches).
--   Account deletion: _erase_user_contributions deletes both tables' rows (the definition below supersedes the
--     Brief D one above); auth.users ON DELETE CASCADE covers them too. delete_my_account() unchanged.
--   Anon: nothing. The header comments of the migration file are the full description.
-- ============================================================

-- ------------------------------------------------------------
-- 1. user_follows
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_follows (
  user_id       uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  society_code  text        NOT NULL CONSTRAINT user_follows_society_code_check
                              CHECK (char_length(society_code) BETWEEN 1 AND 64 AND society_code = btrim(society_code)),
  created_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT user_follows_pkey PRIMARY KEY (user_id, society_code)
);

-- The alert job reads followers per society code as well as per user.
CREATE INDEX IF NOT EXISTS idx_user_follows_society ON public.user_follows (society_code);

CREATE OR REPLACE FUNCTION public.user_follows_before_insert()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := now();
  -- Serialise this user's inserts so two concurrent requests cannot both pass the count.
  PERFORM pg_advisory_xact_lock(hashtext('user_follows:' || NEW.user_id::text));
  IF (SELECT count(*) FROM public.user_follows WHERE user_id = NEW.user_id) >= 200 THEN
    RAISE EXCEPTION 'follow_limit' USING ERRCODE = 'MC011', HINT = 'You can follow up to 200 societies.';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_user_follows_before_insert ON public.user_follows;
CREATE TRIGGER trg_user_follows_before_insert
  BEFORE INSERT ON public.user_follows
  FOR EACH ROW EXECUTE FUNCTION public.user_follows_before_insert();

ALTER TABLE public.user_follows ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own user_follows" ON public.user_follows;
CREATE POLICY "Owner can select own user_follows" ON public.user_follows
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own user_follows" ON public.user_follows;
CREATE POLICY "Owner can insert own user_follows" ON public.user_follows
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own user_follows" ON public.user_follows;
CREATE POLICY "Owner can delete own user_follows" ON public.user_follows
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Supabase's default privileges hand new tables to anon too: take that away explicitly.
REVOKE ALL ON TABLE public.user_follows FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.user_follows TO authenticated;
GRANT ALL ON TABLE public.user_follows TO service_role;

-- ------------------------------------------------------------
-- 2. saved_searches
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.saved_searches (
  id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  name             text        NOT NULL CONSTRAINT saved_searches_name_check
                                 CHECK (char_length(btrim(name)) >= 1 AND char_length(name) <= 80),
  -- Normalised directory URL params, e.g. 'specialty=oncology&society=ESMO'. Printable ASCII only (the
  -- website percent-encodes everything else), so the unique index entry stays small.
  query            text        NOT NULL CONSTRAINT saved_searches_query_check
                                 CHECK (char_length(query) BETWEEN 1 AND 2000 AND query ~ '^[!-~]+$' AND left(query, 1) <> '?'),
  created_at       timestamptz NOT NULL DEFAULT now(),
  last_alerted_at  timestamptz,
  CONSTRAINT saved_searches_user_query_key UNIQUE (user_id, query)
);

CREATE OR REPLACE FUNCTION public.saved_searches_before_insert()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := now();
  NEW.last_alerted_at := NULL;
  -- Serialise this user's inserts so two concurrent requests cannot both pass the count.
  PERFORM pg_advisory_xact_lock(hashtext('saved_searches:' || NEW.user_id::text));
  IF (SELECT count(*) FROM public.saved_searches WHERE user_id = NEW.user_id) >= 10 THEN
    RAISE EXCEPTION 'saved_search_limit' USING ERRCODE = 'MC010', HINT = 'You can save up to 10 searches.';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_saved_searches_before_insert ON public.saved_searches;
CREATE TRIGGER trg_saved_searches_before_insert
  BEFORE INSERT ON public.saved_searches
  FOR EACH ROW EXECUTE FUNCTION public.saved_searches_before_insert();

ALTER TABLE public.saved_searches ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can select own saved_searches" ON public.saved_searches
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can insert own saved_searches" ON public.saved_searches
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can update own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can update own saved_searches" ON public.saved_searches
  FOR UPDATE TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can delete own saved_searches" ON public.saved_searches
  FOR DELETE TO authenticated USING (user_id = auth.uid());

REVOKE ALL ON TABLE public.saved_searches FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.saved_searches TO authenticated;
-- Rename only: the query, the dates and the owner are not client-writable after insert.
GRANT UPDATE (name) ON TABLE public.saved_searches TO authenticated;
GRANT ALL ON TABLE public.saved_searches TO service_role;

-- ------------------------------------------------------------
-- 3. notifications.sections (batched alert sections; written by the service role only)
-- ------------------------------------------------------------
ALTER TABLE public.notifications ADD COLUMN IF NOT EXISTS sections jsonb;
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_sections_check;
ALTER TABLE public.notifications ADD CONSTRAINT notifications_sections_check
  CHECK (sections IS NULL OR (jsonb_typeof(sections) = 'array' AND jsonb_array_length(sections) <= 20
                              AND pg_column_size(sections) <= 16384));

-- ------------------------------------------------------------
-- 4. account deletion: the internal erase function also removes follows and saved searches
-- ------------------------------------------------------------
-- Same text as 20261213000000_cpd_log_calendar_feed.sql plus the two Brief E §3 deletes. Runs from the BEFORE
-- DELETE trigger on auth.users, so delete_my_account() and dashboard / GoTrue deletions both reach it.
CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Queued / sent emails for this user (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.email_outbox WHERE user_id = uid;

  -- Brief D: CPD log (with reflections), "did you attend?" dismissals and the calendar feed token
  -- (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.cpd_entries WHERE user_id = uid;
  DELETE FROM public.cpd_prompt_dismissals WHERE user_id = uid;
  DELETE FROM public.calendar_feed_tokens WHERE user_id = uid;

  -- Brief E §3: followed societies and saved searches (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.user_follows WHERE user_id = uid;
  DELETE FROM public.saved_searches WHERE user_id = uid;

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- ============================================================
-- UX BRIEF E §1 — HOME REGION + ADDITIONAL SPECIALTIES (migration 20261214000001_profile_home_region.sql, 2026-12-14)
-- ============================================================
-- user_profiles.home_region / home_country / extra_specialties: columns in the user_profiles table definition above.
-- Read by the directory's "For you" tab (home region / UK first) and medconf-scraper/fire_specialty_alerts.py
-- (extra_specialties = extra specialty keys of the new-event alert). No policy, grant or function change: the
-- existing owner policies (and the moderator "Admins can view profiles" read) cover them; delete_my_account()
-- removes them with the profile row (auth.users ON DELETE CASCADE).
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_region_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_region_check
  CHECK (home_region IS NULL OR home_region IN (
    'London', 'South East', 'South West', 'East of England', 'East Midlands', 'West Midlands',
    'Yorkshire and the Humber', 'North West', 'North East', 'Wales', 'Scotland', 'Northern Ireland'));

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_country_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_country_check
  CHECK (home_country IS NULL OR (char_length(home_country) BETWEEN 1 AND 80
                                  AND home_country = btrim(home_country)
                                  AND home_country <> 'United Kingdom'));

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_one_place_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_one_place_check
  CHECK (home_region IS NULL OR home_country IS NULL);

-- array_to_string() skips NULL elements, so NULLs are refused separately (array_position(.., NULL)); the comma count
-- stops one element like 'a,b' from passing as two.
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_extra_specialties_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_extra_specialties_check
  CHECK (extra_specialties IS NULL
         OR cardinality(extra_specialties) = 0
         OR (array_ndims(extra_specialties) = 1
             AND cardinality(extra_specialties) <= 3
             AND array_position(extra_specialties, NULL) IS NULL
             AND array_to_string(extra_specialties, ',') ~ '^[a-z0-9-]{1,48}(,[a-z0-9-]{1,48}){0,2}$'
             -- exactly one separator per boundary: no element may itself contain a comma
             AND char_length(array_to_string(extra_specialties, ','))
                 - char_length(replace(array_to_string(extra_specialties, ','), ',', '')) = cardinality(extra_specialties) - 1));

-- ============================================================
-- Admin event flags (2026-12-15) -- full definition, RLS and the admin_event_flags(p_status) read function in
-- supabase/migrations/20261215000000_event_flags.sql. Admin-only (every policy requires is_admin()); the owner flags
-- wrong event details from the event page; /admin/flags lists them grouped by source. The scraper never touches it.
-- ============================================================
CREATE TABLE IF NOT EXISTS public.event_flags (
  id              bigserial    PRIMARY KEY,
  conference_id   integer      NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  fields          text[]       NOT NULL,   -- title|description|dates|venue|format|pricing|abstracts|cpd|links|specialty|other
  note            text,                    -- <= 2000
  status          text         NOT NULL DEFAULT 'open',   -- open|fixed|dismissed
  resolution_note text,
  created_by      uuid         DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE SET NULL,
  created_at      timestamptz  NOT NULL DEFAULT now(),
  resolved_at     timestamptz              -- set exactly when status <> 'open'
);

-- =====================================================================
-- ATLAS (2026-12-23): map positions + the signed-in Atlas payload. Verbatim from
-- supabase/migrations/20261223000002_atlas_places.sql (APPLIED 2026-12-23; GeoNames cities1000 loaded: 172,478 towns,
-- 252 countries, 51 US states; data rows are not in this file).
-- =====================================================================
-- Migration 20261223000002_atlas_places  (Atlas, ticket A1)
--
-- Map positions for events, resolved from their city + country against the GeoNames town list (cities1000, CC BY 4.0,
-- credit "GeoNames, https://www.geonames.org/"). The scraper is untouched: a new city the scraper adds tomorrow is
-- positioned by the lookup automatically; a city that cannot be matched gets NO position (never 0,0) and is listed by
-- atlas_unplaced_cities() for an admin to add to geo_place_overrides.
--
-- Tables (RLS on; signed-in users may read the public place facts, nobody may write through the API):
--   geo_places          one row per GeoNames town (name, ascii name, Latin alternate names, country, lat/lon, population)
--   geo_countries       ISO code -> GeoNames country name -> the country name our data uses
--   geo_admin1          US state or UK region name -> GeoNames admin1 code (UK rows: 20261231000002)
--   geo_place_overrides hand-made positions that win over GeoNames (key = geo_norm(city) + our country name)
-- Functions:
--   geo_norm(text)                 the ONE normaliser (lower case, common accents folded, punctuation -> space, squeezed)
--   geo_resolve(city, country, region) best match: override > same-country town (US: same state first; exact name
--                                  before alternate name, then biggest population; a missing country is taken from
--                                  the region when it names a US state, a UK region/nation or a country) > no country given: the biggest town only when it dominates
--                                  (5x the next) — an ambiguous name gets no pin
--   atlas_data()                   signed-in only (SECURITY INVOKER over directory_events + course_sessions, whose
--                                  grants already exclude anon): every upcoming or running event with its map position,
--                                  plus each upcoming course session with its own position; one jsonb payload
--   atlas_unplaced_cities()        signed-in only: cities with upcoming events and no position (for review)
-- Undo: 20261223000002_atlas_places_rollback.sql.

-- ------------------------------------------------------------------ normaliser
CREATE OR REPLACE FUNCTION public.geo_norm(t text)
RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT btrim(regexp_replace(
           regexp_replace(
             translate(lower(coalesce(t, '')),
               'àáâãäåāăąçćĉċčďđèéêëēĕėęěĝğġģĥħìíîïĩīĭįıĵķĺļľŀłñńņňŉòóôõöøōŏőŕŗřśŝşšţťŧùúûüũūŭůűųŵýÿŷźżžß',
               'aaaaaaaaacccccddeeeeeeeeegggghhiiiiiiiiijklllllnnnnnooooooooorrrsssstttuuuuuuuuuuwyyyzzzs'),
             '[^a-z0-9]+', ' ', 'g'),
           '\s+', ' ', 'g'))
$$;

-- ------------------------------------------------------------------ tables
CREATE TABLE IF NOT EXISTS public.geo_places (
  geonameid    integer PRIMARY KEY,
  name         text NOT NULL,
  ascii        text NOT NULL,
  country_code char(2) NOT NULL,
  admin1       text,
  lat          double precision NOT NULL,
  lon          double precision NOT NULL,
  population   integer NOT NULL DEFAULT 0,
  feature_code text,
  keys         text[] NOT NULL DEFAULT '{}'   -- geo_norm of name, ascii and Latin alternate names
);
CREATE INDEX IF NOT EXISTS geo_places_keys_gin ON public.geo_places USING gin (keys);
CREATE INDEX IF NOT EXISTS geo_places_country ON public.geo_places (country_code);

CREATE TABLE IF NOT EXISTS public.geo_countries (
  iso2     char(2) PRIMARY KEY,
  name     text NOT NULL,          -- GeoNames' name
  our_name text                    -- the name our conferences.country uses (location_vocab.json), when it differs or matches
);
CREATE UNIQUE INDEX IF NOT EXISTS geo_countries_our_name ON public.geo_countries (our_name) WHERE our_name IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.geo_place_overrides (
  city_key text NOT NULL,          -- geo_norm(city)
  country  text NOT NULL DEFAULT '',-- our country name ('' = any)
  lat      double precision NOT NULL,
  lon      double precision NOT NULL,
  note     text,
  place_name    text,              -- the town's proper name when the stored one is not (20261231000004)
  place_country text,              -- its country when the key has none
  PRIMARY KEY (city_key, country)
);

CREATE TABLE IF NOT EXISTS public.geo_admin1 (
  country_iso char(2) NOT NULL,
  name        text NOT NULL,     -- our region name (US state, e.g. 'Pennsylvania')
  code        text NOT NULL,     -- GeoNames admin1 code (US: the postal code, e.g. 'PA')
  PRIMARY KEY (country_iso, name)
);

ALTER TABLE public.geo_admin1          ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS geo_admin1_read ON public.geo_admin1;
CREATE POLICY geo_admin1_read ON public.geo_admin1 FOR SELECT TO authenticated USING (true);
REVOKE ALL ON public.geo_admin1 FROM anon;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.geo_admin1 FROM authenticated;
GRANT SELECT ON public.geo_admin1 TO authenticated;

ALTER TABLE public.geo_places          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.geo_countries       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.geo_place_overrides ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS geo_places_read ON public.geo_places;
DROP POLICY IF EXISTS geo_countries_read ON public.geo_countries;
DROP POLICY IF EXISTS geo_place_overrides_read ON public.geo_place_overrides;
CREATE POLICY geo_places_read          ON public.geo_places          FOR SELECT TO authenticated USING (true);
CREATE POLICY geo_countries_read       ON public.geo_countries       FOR SELECT TO authenticated USING (true);
CREATE POLICY geo_place_overrides_read ON public.geo_place_overrides FOR SELECT TO authenticated USING (true);
REVOKE ALL ON public.geo_places, public.geo_countries, public.geo_place_overrides FROM anon;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.geo_places, public.geo_countries, public.geo_place_overrides FROM authenticated;
GRANT SELECT ON public.geo_places, public.geo_countries, public.geo_place_overrides TO authenticated;

-- ------------------------------------------------------------------ resolver
CREATE OR REPLACE FUNCTION public.geo_resolve(p_city text, p_country text, p_region text DEFAULT NULL)
RETURNS TABLE (lat double precision, lon double precision, geonameid integer, how text)
LANGUAGE plpgsql STABLE SET search_path = public AS $$
DECLARE
  k text := geo_norm(p_city);
  ctry text := NULLIF(btrim(coalesce(p_country, '')), '');
  iso char(2);
  st text;
  r record;
  r2 record;
BEGIN
  IF k = '' THEN RETURN; END IF;
  -- A hand-set position wins, unless the region names a state / UK nation that has its own town of that name
  -- ('Glendale' + Arizona, 'Newcastle' + Northern Ireland): then the normal lookup below finds that town.
  SELECT o.lat, o.lon INTO r FROM geo_place_overrides o
   WHERE o.city_key = k AND o.country IN (coalesce(ctry, ''), '')
     AND NOT EXISTS (SELECT 1 FROM geo_admin1 a JOIN geo_places g ON g.country_code = a.country_iso AND g.admin1 = a.code
                      WHERE a.name = p_region AND g.keys @> ARRAY[k])
   ORDER BY (o.country = coalesce(ctry, '')) DESC LIMIT 1;
  IF FOUND THEN lat := r.lat; lon := r.lon; geonameid := NULL; how := 'override'; RETURN NEXT; RETURN; END IF;

  -- The region can carry what the country lacks: a US state ('Colorado'), a UK region/nation ('England'), or the
  -- country itself ('United States').
  IF ctry IS NULL AND p_region IS NOT NULL THEN
    SELECT CASE WHEN a.country_iso = 'US' THEN 'United States' END INTO ctry FROM geo_admin1 a WHERE a.name = p_region LIMIT 1;
    IF ctry IS NULL AND p_region IN ('England', 'Scotland', 'Wales', 'Northern Ireland', 'London', 'South East', 'South West',
        'East of England', 'East Midlands', 'West Midlands', 'Yorkshire and the Humber', 'North East', 'North West') THEN
      ctry := 'United Kingdom';
    END IF;
    IF ctry IS NULL THEN SELECT c.our_name INTO ctry FROM geo_countries c WHERE c.our_name = p_region LIMIT 1; END IF;
  END IF;

  IF ctry IS NOT NULL THEN
    SELECT c.iso2 INTO iso FROM geo_countries c WHERE c.our_name = ctry OR c.name = ctry
     ORDER BY (c.our_name = ctry) DESC LIMIT 1;
    IF iso IS NULL THEN RETURN; END IF;
    SELECT a.code INTO st FROM geo_admin1 a WHERE a.country_iso = iso AND a.name = p_region;
    SELECT g.lat, g.lon, g.geonameid INTO r FROM geo_places g
     WHERE g.keys @> ARRAY[k] AND g.country_code = iso
     ORDER BY (st IS NOT NULL AND g.admin1 = st) DESC, (geo_norm(g.name) = k OR geo_norm(g.ascii) = k) DESC,
              g.population DESC, g.geonameid
     LIMIT 1;
    IF FOUND THEN lat := r.lat; lon := r.lon; geonameid := r.geonameid; how := 'country'; RETURN NEXT; END IF;
    RETURN;
  END IF;

  -- Nothing to go on but the name: only a dominant match (exact names, 5x the next biggest town).
  SELECT g.lat, g.lon, g.geonameid, g.population INTO r FROM geo_places g
   WHERE g.keys @> ARRAY[k] AND (geo_norm(g.name) = k OR geo_norm(g.ascii) = k)
   ORDER BY g.population DESC, g.geonameid LIMIT 1;
  IF NOT FOUND THEN RETURN; END IF;
  SELECT g.population INTO r2 FROM geo_places g
   WHERE g.keys @> ARRAY[k] AND (geo_norm(g.name) = k OR geo_norm(g.ascii) = k) AND g.geonameid <> r.geonameid
   ORDER BY g.population DESC LIMIT 1;
  IF FOUND AND r.population < 5 * greatest(r2.population, 1) THEN RETURN; END IF;
  lat := r.lat; lon := r.lon; geonameid := r.geonameid; how := 'global'; RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION public.geo_resolve(text, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.geo_resolve(text, text, text) TO authenticated, service_role;

-- Hand-set positions (town centres; places too small for the 1,000-person list, or names that are venues):
INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note) VALUES
  ('lake buena vista', 'United States', 28.3772, -81.5197, 'Florida; under 1,000 residents'),
  ('boyne falls', 'United States', 45.1683, -84.9156, 'Michigan; under 1,000 residents'),
  ('breckenridge', '', 39.4817, -106.0384, 'Colorado ski resort (medical meetings); stored with region United States'),
  ('bali', 'Indonesia', -8.4095, 115.1889, 'island, not a town'),
  ('hong kong sar', 'Hong Kong', 22.3193, 114.1694, 'name variant'),
  ('rodney bay', 'Saint Lucia', 14.0767, -60.9533, 'resort area'),
  ('messe erfurt', 'Germany', 50.9800, 10.9690, 'venue name stored as city -> Erfurt fairground'),
  ('east malling', '', 51.2878, 0.4396, 'Kent, UK; stored without country'),
  ('newcastle', 'United Kingdom', 54.97328, -1.61396, 'Newcastle upon Tyne; the exact name alone is a small town in Northern Ireland'),
  ('glendale', 'United States', 34.14251, -118.25508, 'California; used only when no state is stored (USC Verdugo Hills Hospital event)'),
  ('poertschach', 'Austria', 46.63639, 14.14639, 'Portschach am Worthersee; GeoNames lists the short name without the e'),
  ('lost pines', 'United States', 30.1399, -97.4661, 'Texas; resort near Bastrop (Hyatt Lost Pines)'),
  -- 20261231000003: names the lookup cannot match
  (public.geo_norm('Salen'), '', 61.15572, 13.26941, 'Salen, Sweden (ski resort); stored without country'),
  (public.geo_norm('Stonehouse'), '', 51.75, -2.28333, 'Gloucestershire; stored without country (Woodchester Park event)'),
  (public.geo_norm('Bahgad'), '', 33.34058, 44.40088, 'Baghdad, misspelt on the organiser''s list'),
  (public.geo_norm('Gujarat'), '', 20.37175, 72.90493, 'Vapi: Meril Academy, Muktanand Marg; the state is stored as the town'),
  (public.geo_norm('Larissa'), '', 39.62847, 22.42112, 'Larisa, Greece'),
  (public.geo_norm('CorK City Ireland'), '', 51.89797, -8.47061, 'Cork'),
  (public.geo_norm('Limerick Ireland'), '', 52.66472, -8.62306, 'Limerick'),
  (public.geo_norm('Portlaosie Co Laois'), '', 53.03441, -7.29979, 'Portlaoise, misspelt on the organiser''s list'),
  (public.geo_norm('High Wycome'), '', 51.62907, -0.74934, 'High Wycombe, misspelt on the organiser''s list'),
  (public.geo_norm('Lambda Medical'), '', 53.79648, -1.54785, 'training company stored as the town; its other dates on the same list are in Leeds'),
  (public.geo_norm('Barnham Broom Norfolk'), 'United Kingdom', 52.62465, 1.07505, 'Barnham Broom village'),
  (public.geo_norm('Cosford'), 'United Kingdom', 52.64381, -2.30232, 'Midlands Air Ambulance base'),
  (public.geo_norm('Gatwick'), 'United Kingdom', 51.15408, -0.18232, 'Gatwick Airport'),
  (public.geo_norm('Greater London (Chelmsford)'), 'United Kingdom', 51.73575, 0.46958, 'Chelmsford'),
  (public.geo_norm('West London'), 'United Kingdom', 51.5131, -0.3044, 'area, not a town (Ealing used as its centre); the organiser gives no venue'),
  (public.geo_norm('Wirral'), 'United Kingdom', 53.36988, -3.09568, 'borough, not a town; Arrowe Park Hospital')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note;

-- 20261231000004: proper names and countries, Keystone and Madeira
UPDATE public.geo_place_overrides o SET place_name = v.name, place_country = v.country
  FROM (VALUES
  (public.geo_norm('Breckenridge'), NULL, 'United States'),
  (public.geo_norm('East Malling'), NULL, 'United Kingdom'),
  (public.geo_norm('Salen'), NULL, 'Sweden'),
  (public.geo_norm('Stonehouse'), NULL, 'United Kingdom'),
  (public.geo_norm('Bahgad'), 'Baghdad', 'Iraq'),
  (public.geo_norm('Gujarat'), 'Vapi', 'India'),
  (public.geo_norm('Larissa'), NULL, 'Greece'),
  (public.geo_norm('CorK City Ireland'), 'Cork', 'Ireland'),
  (public.geo_norm('Limerick Ireland'), 'Limerick', 'Ireland'),
  (public.geo_norm('Portlaosie Co Laois'), 'Portlaoise', 'Ireland'),
  (public.geo_norm('High Wycome'), 'High Wycombe', 'United Kingdom'),
  (public.geo_norm('Lambda Medical'), 'Leeds', 'United Kingdom'),
  (public.geo_norm('Barnham Broom Norfolk'), 'Barnham Broom', 'United Kingdom'),
  (public.geo_norm('Greater London (Chelmsford)'), 'Chelmsford', 'United Kingdom')
  ) AS v(key, name, country)
 WHERE o.city_key = v.key AND o.country IN ('', v.country);
INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note, place_name, place_country) VALUES
  ('keystone', '', 39.6069, -105.9497, 'Colorado ski resort (Keystone Symposia); stored with region United States', NULL, 'United States'),
  ('madeira', '', 32.66568, -16.92547, 'the Portuguese island (Funchal), not Madeira, Ohio', NULL, 'Portugal')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note,
  place_name = EXCLUDED.place_name, place_country = EXCLUDED.place_country;

-- ------------------------------------------------------------------ the Atlas payload (signed-in only)
CREATE OR REPLACE FUNCTION public.atlas_data()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
  WITH ev AS (
    SELECT d.* FROM directory_events d
    WHERE d.start_date IS NULL OR d.start_date >= current_date OR d.end_date >= current_date
  ),
  sess AS (
    SELECT s.id, s.course_id, s.start_date, s.end_date, btrim(s.city) AS city, s.region, s.country
    FROM course_sessions s JOIN ev ON ev.id = s.course_id
    WHERE s.start_date >= current_date AND NULLIF(btrim(s.city), '') IS NOT NULL
  ),
  places AS (
    SELECT DISTINCT btrim(city) AS city, country, region FROM ev WHERE NULLIF(btrim(city), '') IS NOT NULL
    UNION
    SELECT DISTINCT city, country, region FROM sess
  ),
  pos AS (
    SELECT p.city, p.country, p.region, r.lat, r.lon
    FROM places p LEFT JOIN LATERAL geo_resolve(p.city, p.country, p.region) r ON true
  )
  SELECT jsonb_build_object(
    'generated', current_date,
    'events', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', ev.id, 'name', ev.conference_name, 'specialty', ev.specialty, 'type', ev.event_type,
        'start', ev.start_date, 'end', ev.end_date, 'format', ev.event_format,
        'city', NULLIF(btrim(ev.city), ''), 'region', ev.region, 'country', ev.country,
        'lat', pos.lat, 'lon', pos.lon,
        'society', ev.society, 'sourceShortName', ev.source_short_name,
        'cpd', ev.cpd_accredited, 'cpdPoints', ev.cpd_points,
        'abstractOpen', ev.abstract_open, 'abstractDeadline', ev.abstract_deadline,
        'abstractNote', ev.abstract_deadline_note,
        'priceBand', ev.price_band, 'priceFrom', ev.price_from, 'priceCurrency', ev.price_currency,
        'nextEarlyBird', ev.next_early_bird_deadline,
        'nonClinical', ev.is_non_clinical, 'flagship', ev.is_flagship, 'onDemand', ev.is_on_demand,
        'scheduleType', ev.schedule_type, 'locationCount', ev.location_count,
        'mayBeCancelled', ev.may_be_cancelled, 'organiserUrl', ev.organiser_url)
      ORDER BY ev.start_date NULLS LAST, ev.id)
      FROM ev LEFT JOIN pos ON pos.city = btrim(ev.city) AND pos.country IS NOT DISTINCT FROM ev.country
        AND pos.region IS NOT DISTINCT FROM ev.region), '[]'::jsonb),
    'sessions', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', sess.id, 'courseId', sess.course_id, 'start', sess.start_date, 'end', sess.end_date,
        'city', sess.city, 'region', sess.region, 'country', sess.country, 'lat', pos.lat, 'lon', pos.lon)
      ORDER BY sess.start_date, sess.id)
      FROM sess LEFT JOIN pos ON pos.city = sess.city AND pos.country IS NOT DISTINCT FROM sess.country
        AND pos.region IS NOT DISTINCT FROM sess.region), '[]'::jsonb)
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_data() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_data() TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.atlas_unplaced_cities()
RETURNS TABLE (city text, country text, events bigint) LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
  WITH ev AS (
    SELECT btrim(d.city) AS city, d.country, d.region FROM directory_events d
    WHERE (d.start_date IS NULL OR d.start_date >= current_date OR d.end_date >= current_date)
      AND NULLIF(btrim(d.city), '') IS NOT NULL AND COALESCE(d.event_format, '') <> 'online'
  )
  , grp AS (SELECT ev.city, ev.country, ev.region, count(*) AS n FROM ev GROUP BY ev.city, ev.country, ev.region)
  SELECT grp.city, grp.country, grp.n FROM grp
  WHERE NOT EXISTS (SELECT 1 FROM geo_resolve(grp.city, grp.country, grp.region))
  ORDER BY grp.n DESC, grp.city
$$;
REVOKE ALL ON FUNCTION public.atlas_unplaced_cities() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_unplaced_cities() TO authenticated, service_role;

-- 20261223000003_atlas_geo_grants (APPLIED 2026-12-23): geo tables keep only SELECT for authenticated, nothing for anon.
REVOKE ALL ON public.geo_places, public.geo_countries, public.geo_place_overrides, public.geo_admin1 FROM anon, authenticated;
GRANT SELECT ON public.geo_places, public.geo_countries, public.geo_place_overrides, public.geo_admin1 TO authenticated;

-- 20261224000000_atlas_preview (APPLIED 2026-12-24)
-- Migration 20261224000000_atlas_preview — the public Atlas teaser (ATLAS_PLAN.md §9 decision 2, owner: "recommended").
--
-- atlas_preview() is the ONLY Atlas data a signed-out visitor can reach. It returns, for the directory's default view
-- (upcoming or still running, non-clinical hidden), one row per pinned place: city, country, rounded position and the
-- number of events there, plus three totals. Nothing else: no event names, ids, dates, fees, CPD, abstract status,
-- venues or links (the anonymous guarantee). Same bounded, aggregate shape as home_preview().cities.
--
-- Counting rules mirror the signed-in Atlas exactly (medconf-website/src/lib/atlas/filters.ts selectAtlas with the
-- default state, and data.ts compactAtlas place keys):
--   * online events are counted in `online`, never pinned;
--   * a course with any upcoming session in a placed town is pinned at each such town (once per town);
--   * otherwise an event is pinned at its own city when that city has a position;
--   * an event with neither is counted in `unplaced`;
--   * places are grouped by lower(city) + lower(country) + position rounded to 2 decimals.
-- SECURITY DEFINER because anon has no read on directory_events / course_sessions / geo tables; it calls the existing
-- atlas_data() (SECURITY INVOKER, so it runs with this function owner's rights) and aggregates it, so the two can
-- never drift apart. Rollback: 20261224000000_atlas_preview_rollback.sql.

CREATE OR REPLACE FUNCTION public.atlas_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH raw AS (SELECT public.atlas_data() AS j),
  ev AS (
    SELECT (e->>'id')::bigint AS id, e->>'format' AS format, NULLIF(btrim(e->>'city'), '') AS city,
           NULLIF(btrim(e->>'country'), '') AS country, (e->>'lat')::float8 AS lat, (e->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'events') e
    WHERE NOT COALESCE((e->>'nonClinical')::boolean, false)
  ),
  ss AS (
    SELECT (s->>'courseId')::bigint AS course_id, NULLIF(btrim(s->>'city'), '') AS city,
           NULLIF(btrim(s->>'country'), '') AS country, (s->>'lat')::float8 AS lat, (s->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'sessions') s
    WHERE s->>'lat' IS NOT NULL AND s->>'lon' IS NOT NULL AND NULLIF(btrim(s->>'city'), '') IS NOT NULL
  ),
  inperson AS (SELECT * FROM ev WHERE COALESCE(format, '') <> 'online'),
  pins AS (
    -- courses with placed sessions: one pin per distinct town
    SELECT DISTINCT i.id, ss.city, ss.country, round(ss.lat::numeric, 2) AS la, round(ss.lon::numeric, 2) AS lo
    FROM inperson i JOIN ss ON ss.course_id = i.id
    UNION ALL
    -- everything else: its own city, when placed
    SELECT i.id, i.city, i.country, round(i.lat::numeric, 2), round(i.lon::numeric, 2)
    FROM inperson i
    WHERE NOT EXISTS (SELECT 1 FROM ss WHERE ss.course_id = i.id)
      AND i.city IS NOT NULL AND i.lat IS NOT NULL AND i.lon IS NOT NULL
  ),
  grouped AS (
    SELECT min(city) AS city, min(country) AS country, la, lo, count(DISTINCT id) AS n
    FROM pins GROUP BY lower(city), lower(COALESCE(country, '')), la, lo
  )
  SELECT jsonb_build_object(
    'generated', current_date,
    'places', COALESCE((SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'lat', la, 'lon', lo, 'n', n)
                        ORDER BY n DESC, city) FROM grouped), '[]'::jsonb),
    'placed', (SELECT count(DISTINCT id) FROM pins),
    'online', (SELECT count(*) FROM ev WHERE format = 'online'),
    'unplaced', (SELECT count(*) FROM inperson i WHERE NOT EXISTS (SELECT 1 FROM pins p WHERE p.id = i.id))
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.atlas_preview() TO anon, authenticated, service_role;

-- ===================================================================== 20261224000001_atlas_hardening (APPLIED 2026-12-24)
-- Migration 20261224000001_atlas_hardening — final Atlas review (ticket UX_ROADMAP/kinetic-tickets/ATLAS-A8.md, lens B).
--
-- MEDIUM: atlas_preview() (anon) and atlas_data() (any signed-in account) rebuilt the whole Atlas payload on every
-- call (~0.5 s of database time; the website's 10-minute page cache does not protect a direct RPC call). Both now
-- return a shared copy kept in public.atlas_cache, rebuilt at most once per 10 minutes (and on a new day, so the
-- "upcoming" boundary stays right). One caller rebuilds at a time (advisory lock); the others get the last copy.
-- A read-only call (PostgREST GET) never rebuilds when a copy exists: it gets the last copy.
-- What each caller receives is unchanged: the payloads are built by the same queries as before
-- (atlas_data_live = the old atlas_data body, atlas_preview_live = the old atlas_preview body), and the cache is only
-- reachable through atlas_data() (signed-in) and atlas_preview() (anyone), with the same grants as before.
-- atlas_data() becomes SECURITY DEFINER so it can read the cache; it already ran as the owner whenever atlas_preview()
-- called it, and the dry run proves the definer build equals the old signed-in result byte for byte.
--
-- LOW: geo_norm() no longer executable by anon / PUBLIC and pinned to pg_catalog; atlas_unplaced_cities() is
-- service-role only (it is an admin tool; the website never calls it); every Atlas function's search_path lists
-- pg_temp last explicitly.
-- Undo: 20261224000001_atlas_hardening_rollback.sql.

-- ------------------------------------------------------------------ the shared copy (no client role can read it)
CREATE TABLE IF NOT EXISTS public.atlas_cache (
  key      text PRIMARY KEY CHECK (key IN ('data', 'preview')),
  payload  jsonb NOT NULL,
  built_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.atlas_cache ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.atlas_cache FROM PUBLIC, anon, authenticated;

-- ------------------------------------------------------------------ the live builders (the old bodies, unchanged)
CREATE OR REPLACE FUNCTION public.atlas_data_live()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
  WITH ev AS (
    SELECT d.* FROM directory_events d
    WHERE d.start_date IS NULL OR d.start_date >= current_date OR d.end_date >= current_date
  ),
  sess AS (
    SELECT s.id, s.course_id, s.start_date, s.end_date, btrim(s.city) AS city, s.region, s.country
    FROM course_sessions s JOIN ev ON ev.id = s.course_id
    WHERE s.start_date >= current_date AND NULLIF(btrim(s.city), '') IS NOT NULL
  ),
  places AS (
    SELECT DISTINCT btrim(city) AS city, country, region FROM ev WHERE NULLIF(btrim(city), '') IS NOT NULL
    UNION
    SELECT DISTINCT city, country, region FROM sess
  ),
  raw AS (                             -- where each stored place is, and its country when none is stored
    SELECT p.city, p.country, p.region, r.lat, r.lon, o.place_name,
           COALESCE(NULLIF(btrim(p.country), ''), o.place_country, gc.our_name, gc.name) AS pin_country
    FROM places p LEFT JOIN LATERAL geo_resolve(p.city, p.country, p.region) r ON true
    LEFT JOIN LATERAL (SELECT x.place_name, x.place_country FROM geo_place_overrides x
                        WHERE r.how = 'override' AND x.city_key = geo_norm(p.city) AND x.lat = r.lat AND x.lon = r.lon
                          AND x.country IN (COALESCE(p.country, ''), '')
                        ORDER BY x.country DESC LIMIT 1) o ON true
    LEFT JOIN geo_places g ON g.geonameid = r.geonameid
    LEFT JOIN geo_countries gc ON gc.iso2 = g.country_code
  ),
  uses AS (
    SELECT city, country, region, count(*) AS n
    FROM (SELECT btrim(city) AS city, country, region FROM ev WHERE NULLIF(btrim(city), '') IS NOT NULL
          UNION ALL SELECT city, country, region FROM sess) x GROUP BY 1, 2, 3
  ),
  names AS (
    SELECT raw.lat, raw.lon, raw.pin_country, COALESCE(raw.place_name, raw.city) AS name, sum(uses.n) AS n
    FROM raw JOIN uses ON uses.city = raw.city AND uses.country IS NOT DISTINCT FROM raw.country
      AND uses.region IS NOT DISTINCT FROM raw.region
    WHERE raw.lat IS NOT NULL GROUP BY 1, 2, 3, 4
  ),
  best AS (                            -- one name per spot: the one most listings use; a fuller name also counts for its
    SELECT DISTINCT ON (a.lat, a.lon, a.pin_country) a.lat, a.lon, a.pin_country, a.name   -- short form ('Washington DC')
    FROM names a JOIN names z ON z.lat = a.lat AND z.lon = a.lon AND z.pin_country IS NOT DISTINCT FROM a.pin_country
      AND starts_with(lower(a.name), lower(z.name))
    GROUP BY a.lat, a.lon, a.pin_country, a.name
    ORDER BY a.lat, a.lon, a.pin_country, sum(z.n) DESC, a.name
  ),
  pos AS (
    SELECT raw.city, raw.country, raw.region, raw.lat, raw.lon, raw.pin_country, COALESCE(best.name, raw.city) AS pin_city
    FROM raw LEFT JOIN best ON best.lat = raw.lat AND best.lon = raw.lon AND best.pin_country IS NOT DISTINCT FROM raw.pin_country
  )
  SELECT jsonb_build_object(
    'generated', current_date,
    'events', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', ev.id, 'name', ev.conference_name, 'specialty', ev.specialty, 'type', ev.event_type,
        'start', ev.start_date, 'end', ev.end_date, 'format', ev.event_format,
        'city', COALESCE(pos.pin_city, NULLIF(btrim(ev.city), '')), 'region', ev.region, 'country', COALESCE(pos.pin_country, ev.country),
        'lat', pos.lat, 'lon', pos.lon,
        'society', ev.society, 'sourceShortName', ev.source_short_name,
        'cpd', ev.cpd_accredited, 'cpdPoints', ev.cpd_points,
        'abstractOpen', ev.abstract_open, 'abstractDeadline', ev.abstract_deadline,
        'abstractNote', ev.abstract_deadline_note,
        'priceBand', ev.price_band, 'priceFrom', ev.price_from, 'priceCurrency', ev.price_currency,
        'nextEarlyBird', ev.next_early_bird_deadline,
        'nonClinical', ev.is_non_clinical, 'flagship', ev.is_flagship, 'onDemand', ev.is_on_demand,
        'scheduleType', ev.schedule_type, 'locationCount', ev.location_count,
        'mayBeCancelled', ev.may_be_cancelled, 'organiserUrl', ev.organiser_url)
      ORDER BY ev.start_date NULLS LAST, ev.id)
      FROM ev LEFT JOIN pos ON pos.city = btrim(ev.city) AND pos.country IS NOT DISTINCT FROM ev.country
        AND pos.region IS NOT DISTINCT FROM ev.region), '[]'::jsonb),
    'sessions', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', sess.id, 'courseId', sess.course_id, 'start', sess.start_date, 'end', sess.end_date,
        'city', COALESCE(pos.pin_city, sess.city), 'region', sess.region, 'country', COALESCE(pos.pin_country, sess.country), 'lat', pos.lat, 'lon', pos.lon)
      ORDER BY sess.start_date, sess.id)
      FROM sess LEFT JOIN pos ON pos.city = sess.city AND pos.country IS NOT DISTINCT FROM sess.country
        AND pos.region IS NOT DISTINCT FROM sess.region), '[]'::jsonb)
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_data_live() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_data_live() TO service_role;

CREATE OR REPLACE FUNCTION public.atlas_preview_live(j jsonb)
RETURNS jsonb LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = public, pg_temp AS $$
  WITH raw AS (SELECT j),
  ev AS (
    SELECT (e->>'id')::bigint AS id, e->>'format' AS format, NULLIF(btrim(e->>'city'), '') AS city,
           NULLIF(btrim(e->>'country'), '') AS country, (e->>'lat')::float8 AS lat, (e->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'events') e
    WHERE NOT COALESCE((e->>'nonClinical')::boolean, false)
  ),
  ss AS (
    SELECT (s->>'courseId')::bigint AS course_id, NULLIF(btrim(s->>'city'), '') AS city,
           NULLIF(btrim(s->>'country'), '') AS country, (s->>'lat')::float8 AS lat, (s->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'sessions') s
    WHERE s->>'lat' IS NOT NULL AND s->>'lon' IS NOT NULL AND NULLIF(btrim(s->>'city'), '') IS NOT NULL
  ),
  inperson AS (SELECT * FROM ev WHERE COALESCE(format, '') <> 'online'),
  pins AS (
    SELECT DISTINCT i.id, ss.city, ss.country, round(ss.lat::numeric, 2) AS la, round(ss.lon::numeric, 2) AS lo
    FROM inperson i JOIN ss ON ss.course_id = i.id
    UNION ALL
    SELECT i.id, i.city, i.country, round(i.lat::numeric, 2), round(i.lon::numeric, 2)
    FROM inperson i
    WHERE NOT EXISTS (SELECT 1 FROM ss WHERE ss.course_id = i.id)
      AND i.city IS NOT NULL AND i.lat IS NOT NULL AND i.lon IS NOT NULL
  ),
  grouped AS (
    SELECT min(city) AS city, min(country) AS country, la, lo, count(DISTINCT id) AS n
    FROM pins GROUP BY lower(city), lower(COALESCE(country, '')), la, lo
  )
  SELECT jsonb_build_object(
    'generated', j->'generated',
    'places', COALESCE((SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'lat', la, 'lon', lo, 'n', n)
                        ORDER BY n DESC, city) FROM grouped), '[]'::jsonb),
    'placed', (SELECT count(DISTINCT id) FROM pins),
    'online', (SELECT count(*) FROM ev WHERE format = 'online'),
    'unplaced', (SELECT count(*) FROM inperson i WHERE NOT EXISTS (SELECT 1 FROM pins p WHERE p.id = i.id))
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_preview_live(jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_preview_live(jsonb) TO service_role;

-- ------------------------------------------------------------------ the cache reader (internal)
CREATE OR REPLACE FUNCTION public.atlas_cache_get(p_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  c_payload jsonb;
  c_built   timestamptz;
  v         jsonb;
  lock_key  bigint := hashtextextended('atlas_cache:' || p_key, 0);
BEGIN
  IF p_key NOT IN ('data', 'preview') THEN
    RAISE EXCEPTION 'unknown atlas cache key';
  END IF;

  SELECT payload, built_at INTO c_payload, c_built FROM atlas_cache WHERE key = p_key;
  IF c_payload IS NOT NULL
     AND c_built > now() - interval '10 minutes'
     AND c_payload->>'generated' = current_date::text THEN
    RETURN c_payload;                                       -- fresh copy
  END IF;

  IF c_payload IS NOT NULL THEN
    -- Stale. A read-only call never rebuilds; while someone else rebuilds, hand out the last copy.
    IF current_setting('transaction_read_only') = 'on' OR NOT pg_try_advisory_xact_lock(lock_key) THEN
      RETURN c_payload;
    END IF;
  ELSE
    -- No copy yet: wait for whoever is building it, then use theirs.
    PERFORM pg_advisory_xact_lock(lock_key);
    SELECT payload INTO c_payload FROM atlas_cache WHERE key = p_key;
    IF c_payload IS NOT NULL AND c_payload->>'generated' = current_date::text THEN
      RETURN c_payload;
    END IF;
  END IF;

  IF p_key = 'data' THEN
    v := atlas_data_live();
  ELSE
    v := atlas_preview_live(atlas_cache_get('data'));
  END IF;

  IF current_setting('transaction_read_only') <> 'on' THEN
    INSERT INTO atlas_cache AS t (key, payload, built_at) VALUES (p_key, v, now())
    ON CONFLICT (key) DO UPDATE SET payload = EXCLUDED.payload, built_at = EXCLUDED.built_at;
  END IF;
  RETURN v;
END
$$;
REVOKE ALL ON FUNCTION public.atlas_cache_get(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_get(text) TO service_role;

-- ------------------------------------------------------------------ the public entry points (same names, same grants)
CREATE OR REPLACE FUNCTION public.atlas_data()
RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT public.atlas_cache_get('data')
$$;
REVOKE ALL ON FUNCTION public.atlas_data() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_data() TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.atlas_preview()
RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT public.atlas_cache_get('preview')
$$;
REVOKE ALL ON FUNCTION public.atlas_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.atlas_preview() TO anon, authenticated, service_role;

-- ------------------------------------------------------------------ LOW findings
ALTER FUNCTION public.geo_norm(text) SET search_path = pg_catalog;
REVOKE ALL ON FUNCTION public.geo_norm(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.geo_norm(text) TO authenticated, service_role;

ALTER FUNCTION public.geo_resolve(text, text, text) SET search_path = public, pg_temp;

ALTER FUNCTION public.atlas_unplaced_cities() SET search_path = public, pg_temp;
REVOKE ALL ON FUNCTION public.atlas_unplaced_cities() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_unplaced_cities() TO service_role;

-- ===================================================================== 20261224000002_atlas_cache_utc (APPLIED 2026-12-24)
-- Migration 20261224000002_atlas_cache_utc — follow-up to 20261224000001_atlas_hardening (automated security review).
-- A caller can set its own session time zone (PostgREST `Prefer: timezone=…`), which moves current_date. The shared
-- Atlas copy checks `generated = current_date`, so alternating time zones could force a rebuild on every call or store
-- a copy built for another day. Every function in the chain now runs in UTC, whatever the caller's setting
-- (a function's SET applies to everything it runs, including the directory_events view).
-- Undo: 20261224000002_atlas_cache_utc_rollback.sql.
ALTER FUNCTION public.atlas_cache_get(text) SET timezone = 'UTC';
ALTER FUNCTION public.atlas_data_live()     SET timezone = 'UTC';
ALTER FUNCTION public.atlas_data()          SET timezone = 'UTC';
ALTER FUNCTION public.atlas_preview()       SET timezone = 'UTC';

-- ============================================================================
-- supabase/migrations/20270101000001_atlas_places_and_refresh.sql (APPLIED 2027-01-01)
-- Migration 20270101000001_atlas_places_and_refresh
--
-- 1. Hand-set positions for 10 more places (12 events but San Jose, whose country is corrected on the event) the Atlas could not place (checked 2027-01-01). Pins only: no event changes.
-- 2. The Atlas copy is prepared in the background. Until now a visitor's request rebuilt it when it was older than 10
--    minutes: 7.0 and 7.5 s on 2027-01-01 with 3,500 events, against limits of 8 s (signed in) and 3 s (signed out).
--    Now pg_cron runs atlas_refresh() every 10 minutes and visitors read the ready copy. If the job ever stops:
--      - signed in: the first call after 30 minutes rebuilds, as before;
--      - signed out: the teaser is built from the last copy, whatever its age (0.3 s), and never triggers the long rebuild
--        while a copy exists.
-- Undo: 20270101000001_atlas_places_and_refresh_rollback.sql.

INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note, place_name, place_country) VALUES
  (public.geo_norm('Fajardo'), 'United States', 18.32579, -65.65238, 'Puerto Rico; GeoNames files it under PR, events store United States', NULL, NULL),
  (public.geo_norm('Umhlanga'), 'South Africa', -29.73333, 31.07083, 'north of Durban', NULL, NULL),
  (public.geo_norm('Torbay'), 'United Kingdom', 50.45222, -3.55694, 'Devon borough, not a town; its centre', NULL, NULL),
  (public.geo_norm('Portmeirion'), 'United Kingdom', 52.9118, -4.1012, 'village, OS grid SH588370', NULL, NULL),
  (public.geo_norm('Hinxton'), 'United Kingdom', 52.0831, 0.1819, 'village, OS grid TL496450', NULL, NULL),
  (public.geo_norm('Mawgan Porth'), 'United Kingdom', 50.4661, -5.0268, 'village, OS grid SW853673', NULL, NULL),
  (public.geo_norm('Sutton Scotney'), 'United Kingdom', 51.1529, -1.3394, 'village, OS grid SU463395', NULL, NULL),
  (public.geo_norm('Glasson'), 'Ireland', 53.4706, -7.8639, 'Co. Westmeath village near Athlone (also spelt Glassan)', NULL, NULL),
  (public.geo_norm('Buenos Aires and Mendoza'), 'Argentina', -34.61315, -58.37723, 'event in two towns: pinned at the first named', 'Buenos Aires', 'Argentina'),
  (public.geo_norm('Edinburgh and Birmingham'), 'United Kingdom', 55.95206, -3.19648, 'event in two towns: pinned at the first named', 'Edinburgh', 'United Kingdom')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note,
  place_name = EXCLUDED.place_name, place_country = EXCLUDED.place_country;

-- ------------------------------------------------------------------ the background job
-- The payload is only rewritten when it changed (it is about 3 MB); built_at always moves.
CREATE OR REPLACE FUNCTION public.atlas_cache_put(p_key text, p_payload jsonb)
RETURNS void LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path = public, pg_temp AS $$
BEGIN
  UPDATE atlas_cache SET built_at = now() WHERE key = p_key AND payload = p_payload;
  IF NOT FOUND THEN
    INSERT INTO atlas_cache AS t (key, payload, built_at) VALUES (p_key, p_payload, now())
    ON CONFLICT (key) DO UPDATE SET payload = EXCLUDED.payload, built_at = EXCLUDED.built_at;
  END IF;
END
$$;
REVOKE ALL ON FUNCTION public.atlas_cache_put(text, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_put(text, jsonb) TO service_role;

CREATE OR REPLACE FUNCTION public.atlas_refresh()
RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
DECLARE
  v jsonb;
BEGIN
  -- the same lock as atlas_cache_get('data'): one rebuild at a time, a visitor meanwhile gets the last copy
  IF NOT pg_try_advisory_xact_lock(hashtextextended('atlas_cache:data', 0)) THEN RETURN; END IF;
  v := atlas_data_live();
  PERFORM atlas_cache_put('data', v);
  PERFORM atlas_cache_put('preview', atlas_preview_live(v));
END
$$;
REVOKE ALL ON FUNCTION public.atlas_refresh() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_refresh() TO service_role;

-- ------------------------------------------------------------------ the cache reader
CREATE OR REPLACE FUNCTION public.atlas_cache_get(p_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
DECLARE
  c_payload jsonb;
  c_built   timestamptz;
  d_payload jsonb;
  v         jsonb;
  lock_key  bigint := hashtextextended('atlas_cache:' || p_key, 0);
BEGIN
  IF p_key NOT IN ('data', 'preview') THEN
    RAISE EXCEPTION 'unknown atlas cache key';
  END IF;

  SELECT payload, built_at INTO c_payload, c_built FROM atlas_cache WHERE key = p_key;
  IF c_payload IS NOT NULL
     AND c_built > now() - interval '30 minutes'            -- the job refreshes every 10
     AND c_payload->>'generated' = current_date::text THEN
    RETURN c_payload;                                       -- fresh copy
  END IF;

  IF c_payload IS NOT NULL THEN
    -- Stale. A read-only call never rebuilds; while someone else rebuilds, hand out the last copy.
    IF current_setting('transaction_read_only') = 'on' OR NOT pg_try_advisory_xact_lock(lock_key) THEN
      RETURN c_payload;
    END IF;
  ELSE
    -- No copy yet: wait for whoever is building it, then use theirs.
    PERFORM pg_advisory_xact_lock(lock_key);
    SELECT payload INTO c_payload FROM atlas_cache WHERE key = p_key;
    IF c_payload IS NOT NULL AND c_payload->>'generated' = current_date::text THEN
      RETURN c_payload;
    END IF;
  END IF;

  IF p_key = 'data' THEN
    v := atlas_data_live();
  ELSE
    -- signed-out callers have 3 s: never start the long rebuild for them while a copy of the data exists
    SELECT payload INTO d_payload FROM atlas_cache WHERE key = 'data';
    v := atlas_preview_live(COALESCE(d_payload, atlas_cache_get('data')));
  END IF;

  IF current_setting('transaction_read_only') <> 'on' THEN
    PERFORM atlas_cache_put(p_key, v);
  END IF;
  RETURN v;
END
$$;
REVOKE ALL ON FUNCTION public.atlas_cache_get(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_get(text) TO service_role;

-- ------------------------------------------------------------------ the schedule (UTC)
CREATE EXTENSION IF NOT EXISTS pg_cron WITH SCHEMA pg_catalog;
SELECT cron.schedule('atlas-refresh', '*/10 * * * *', 'SELECT public.atlas_refresh()');
SELECT cron.schedule('atlas-refresh-log-cleanup', '25 3 * * *',
  $$DELETE FROM cron.job_run_details WHERE end_time < now() - interval '7 days'$$);
