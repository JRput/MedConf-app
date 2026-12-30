// src/app/conferences/[id]/page.tsx
// Server-rendered — public and indexable, so metadata/JSON-LD need real
// HTML on first response rather than a client-side fetch. Interactive bits
// (save, calendar, share, reminders) live in client components underneath.

import { SITE_NAME } from '@/lib/site'
import { cache } from 'react'
import { cookies } from 'next/headers'
import { notFound } from 'next/navigation'
import { createServerClient } from '@supabase/ssr'
import type { SupabaseClient } from '@supabase/supabase-js'
import Link from 'next/link'
import type { Metadata } from 'next'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { resolveDirectory, wantsFixture } from '@/lib/directory-source'
import { expandSpecialtyFilter, type DirectoryFilters } from '@/lib/directory-query'
import { canonicalSpecialty } from '@/lib/taxonomy/specialties'
import type { Conference, PricingTier, CourseSession, SourceSummary } from '@/lib/types'
import type { CommunityFact, CommunityTier } from '@/lib/community/types'
import { overlayConference, pickTiers } from '@/lib/community/overlay'
import { hasAbstractInfo, hasAbstractSection, isAbstractEffectivelyOpen, isCourseLike } from '@/lib/conference-helpers'
import { formatDateRange } from '@/lib/format'
import { excerpt, publicEventFields, type PublicEventFields } from '@/lib/event-public'
import { fetchEventPreview } from '@/lib/preview'
import { EventTeaser } from '@/components/event/EventTeaser'
import { specialtyPageForRaw } from '@/lib/landing'

import { AtlasReturnLink, Breadcrumb } from '@/components/event/Breadcrumb'
import { EventSidebar } from '@/components/event/EventSidebar'
import { AbstractsBlock } from '@/components/event/AbstractsBlock'
import { OrganiserBlock } from '@/components/event/OrganiserBlock'
import { HeaderAttribution } from '@/components/event/HeaderAttribution'
import { FollowButton } from '@/components/societies/FollowButton'
import { societyInfo } from '@/lib/taxonomy/societies'
import { RelatedEvents } from '@/components/event/RelatedEvents'
import { EventJsonLd } from '@/components/event/EventJsonLd'
import { EventTypeBadge } from '@/components/domain/EventTypeBadge'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { NoSummary, isBlankDescription, summaryLinkUrl } from '@/components/event/NoSummary'
import { PricingTable } from '@/components/conferences/PricingTable'
import { HeadlineSummary } from '@/components/event/HeadlineSummary'
import { CheckedLine, FieldCheckedNote } from '@/components/event/CheckedLine'
import { headlinePrices } from '@/lib/headline-prices'
import { feesCheckedDate } from '@/lib/checked-on'
import { SessionsTable } from '@/components/conferences/SessionsTable'
import { isMultiLocation, multiLocationLine, parseRegionParam, scheduleNotice as buildScheduleNotice } from '@/lib/courses/schedule'
import { ReminderPanel } from '@/components/conferences/ReminderPanel'
import { CommunityNotes } from '@/components/community/CommunityNotes'
import { AddInfoTrigger } from '@/components/community/AddInfoTrigger'
import { AttendedButton } from '@/components/event/AttendedButton'
import { showAttendControl } from '@/lib/cpd/attend-visibility'
import { todayIso } from '@/lib/calendar'
import { Reveal } from '@/components/motion/Reveal'
import { KeyDatesTimeline } from '@/components/event/KeyDatesTimeline'
import { EventSectionNav } from '@/components/event/EventSectionNav'
import { selectKeyDates } from '@/lib/event/key-dates'
import { nextCourseSession } from '@/lib/ics'
import type { EventSection } from '@/lib/event/section-spy'
import { cancelNoticeHref, hasCancelNotice } from '@/lib/cancel-notice'
import { CancelNotice } from '@/components/event/CancelNotice'
import { fetchUserGrade } from '@/lib/user-grade'
import { FlagEventButton } from '@/components/admin/FlagEventButton'
import { NotScrapableIcon } from '@/components/admin/NotScrapableIcon'

/**
 * `full: false` (anonymous render and metadata) fetches the conference row and
 * its society only. Pricing, sessions and community data are not even
 * requested, so there is nothing to leak into the anonymous tree.
 */
/** One cookieless client per request, so generateMetadata and the page share a cached preview call. */
const anonClient = cache(() => createSupabaseServerClient())

async function fetchConferenceData(id: number, supabase: SupabaseClient = createSupabaseServerClient(), full = true) {
  const [confResp, pricingResp, sessionsResp] = await Promise.all([
    supabase.from('conferences').select('*').eq('id', id).eq('archived', false).single(),
    full ? supabase.from('pricing_tiers').select('*').eq('conference_id', id) : Promise.resolve({ data: [] }),
    full
      ? supabase.from('course_sessions').select('*').eq('course_id', id).order('start_date', { ascending: true })
      : Promise.resolve({ data: [] }),
  ])

  if (!confResp.data) return null

  const conference = confResp.data as Conference
  const tiers = (pricingResp.data ?? []) as PricingTier[]
  const sessions = (sessionsResp.data ?? []) as CourseSession[]

  let society: SourceSummary['society'] = null
  if (conference.source_id) {
    const { data } = await supabase
      .from('scraper_sources')
      .select('society')
      .eq('id', conference.source_id)
      .single()
    society = data?.society ?? null
  }

  // Community layer: published facts/tiers only (RLS exposes nothing else to
  // anon, and we filter explicitly). A missing table or any error must never
  // break the page, so failures degrade to "no community data".
  let facts: CommunityFact[] = []
  let communityTiers: CommunityTier[] = []
  if (full) try {
    const [f, t] = await Promise.all([
      supabase.from('community_facts').select('*').eq('conference_id', id).eq('is_published', true),
      supabase.from('community_tiers').select('*').eq('conference_id', id).eq('is_published', true),
    ])
    if (!f.error) facts = (f.data ?? []) as CommunityFact[]
    if (!t.error) communityTiers = (t.data ?? []) as CommunityTier[]
  } catch {
    // ignore
  }

  return { conference, tiers, sessions, society, facts, communityTiers }
}

async function fetchRelatedEvents(conference: Conference, supabase: SupabaseClient) {
  if (!conference.start_date) return []

  const { parent } = canonicalSpecialty(conference.specialty)
  const rawSpecialty = expandSpecialtyFilter([parent])
  if (rawSpecialty.length === 0) return []

  const start = new Date(conference.start_date)
  const from = new Date(start)
  from.setDate(from.getDate() - 45)
  const to = new Date(start)
  to.setDate(to.getDate() + 45)
  const iso = (d: Date) => d.toISOString().slice(0, 10)

  const filters: Partial<DirectoryFilters> = {
    specialty: [parent],
    dateFrom: iso(from),
    dateTo: iso(to),
    sort: 'date',
    page: 1,
    pageSize: 5,
  }

  try {
    const { page } = await resolveDirectory(supabase, filters, { fixture: wantsFixture(new URLSearchParams()), wantFacets: false })
    return page.rows.filter((r) => r.id !== conference.id).slice(0, 4)
  } catch (err) {
    console.error('[conferences/[id]] related events query failed', err)
    return []
  }
}

function metadataFor(c: { conference_name: string; description: string | null; start_date: string | null; end_date: string | null; event_format: Conference['event_format']; city: string | null; region: string | null }): Metadata {
  const when = formatDateRange(c.start_date, c.end_date)
  const where = c.event_format === 'online' ? 'Online' : [c.city, c.region].filter(Boolean).join(', ')
  const description =
    c.description?.slice(0, 160) ??
    [c.conference_name, when, where].filter(Boolean).join(' · ')

  return {
    title: `${c.conference_name} — ${SITE_NAME}`,
    description,
    openGraph: {
      title: c.conference_name,
      description,
      type: 'website',
    },
    twitter: {
      card: 'summary',
      title: c.conference_name,
      description,
    },
  }
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params
  // Public fields only, through the narrow function (works after anonymous
  // table reads are revoked). Falls back to the direct read while the
  // function is missing.
  const preview = await fetchEventPreview(anonClient(), Number(id))
  if (preview.status === 'not_found') return { title: `Event not found — ${SITE_NAME}` }
  if (preview.status === 'error') return { title: SITE_NAME } // the page itself throws; no data here
  if (preview.status === 'ok') return metadataFor({ ...preview.data, description: preview.data.description_excerpt })

  // TODO(access-gate): remove after Phase 2b is applied
  const data = await fetchConferenceData(Number(id), undefined, false)
  if (!data) return { title: `Event not found — ${SITE_NAME}` }
  return metadataFor(data.conference)
}

function renderTeaser(pub: PublicEventFields) {
  return (
    <div className="min-h-[calc(100vh-4rem)] bg-bg">
      <div className="mx-auto max-w-[1180px] px-4 py-6 sm:px-6 sm:py-10">
        <Breadcrumb specialty={pub.specialty} title={pub.conference_name} anonymous specialtyHref={specialtyPageForRaw(pub.specialty)} />
        <div className="mt-6">
          <EventTeaser event={pub} />
        </div>
        <div className="mt-10 border-t border-border-subtle pt-4">
          <Link href="/" className="inline-flex min-h-11 items-center rounded-sm type-mono-label text-fg-muted outline-none focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:text-brand-text">
            ← Back to home
          </Link>
        </div>
      </div>
      <EventJsonLd
        anonymous
        conference={{
          conference_name: pub.conference_name,
          description: pub.description_excerpt,
          start_date: pub.start_date,
          end_date: pub.end_date,
          event_format: pub.event_format,
          is_sold_out: false,
          city: pub.city,
          region: pub.region,
        }}
      />
    </div>
  )
}

export default async function ConferenceDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>
  searchParams?: Promise<{ region?: string | string[]; from?: string | string[] }>
}) {
  const { id } = await params
  // The directory's region filter, carried on the event link for course hubs (never stored anywhere).
  const sp = await searchParams
  const selectedRegions = parseRegionParam(sp?.region)
  // Opened from the Atlas: the back links return there instead of the directory.
  const fromAtlas = sp?.from === 'atlas'
  // Cookie-aware client so the session (and RLS) is the visitor's own. The
  // page is dynamic because of this; the anonymous branch below is the
  // teaser and is built only from publicEventFields().
  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  )
  const {
    data: { user },
    error: userError,
  } = await supabase.auth.getUser()
  // A real failure (not just "no session") means a signed-in visitor may be
  // served the teaser; leave a trace without logging the token or user.
  if (userError && userError.name !== 'AuthSessionMissingError') {
    console.warn('[gate] getUser failed', userError.status, userError.name)
  }

  // Anonymous: read only the public fields, through the narrow function.
  // null means the function is missing (fall back to the direct read below).
  let pub: PublicEventFields | null = null
  if (!user) {
    const preview = await fetchEventPreview(anonClient(), Number(id))
    if (preview.status === 'not_found') notFound()
    // A real error (not "function missing") must not fall back to table reads
    // or render an empty teaser: throw to Next's error boundary.
    if (preview.status === 'error') throw new Error('event_preview failed')
    if (preview.status === 'ok') {
      // The SQL excerpt is a plain 300-character cut; re-trim at a word boundary with an ellipsis.
      const d = preview.data.description_excerpt
      pub = { ...preview.data, description_excerpt: d && d.length >= 300 ? excerpt(d, 299) : excerpt(d) }
    }
  }

  // TODO(access-gate): the direct-read branch for anonymous visitors goes
  // away after Phase 2b; signed-in visitors always take it.
  // UX Brief E §2: the signed-in user's grade, read alongside the event (never blocks or breaks the page).
  const gradePromise = user ? fetchUserGrade(supabase, user.id) : Promise.resolve(null)
  const data = pub ? null : await fetchConferenceData(Number(id), supabase, !!user)
  if (!pub && !data) notFound()

  if (!user) {
    if (!pub) pub = publicEventFields(data!.conference, data!.society)
    return renderTeaser(pub)
  }
  if (!data) notFound()
  const { conference: scraped, tiers: scrapedTiers, sessions, society, facts, communityTiers } = data
  // Scraped data always wins; community values only fill what is empty.
  const { conference: c, communityFields } = overlayConference(scraped, facts)
  const tiers = pickTiers(scrapedTiers, communityTiers)
  const communityFieldList = [...communityFields]
  const [related, grade] = await Promise.all([fetchRelatedEvents(c, supabase), gradePromise])
  const notice = buildScheduleNotice(c, sessions.length > 0, selectedRegions)
  const locationOverride = isMultiLocation(c) && c.location_count ? multiLocationLine(c.location_count, c.location_sample) : null
  // Brief F: headline prices from the scraped tiers only (community-reported fees are unconfirmed, so no summary for them).
  const scrapedOnly = tiers.length > 0 && tiers.every((t) => !('fromCommunity' in t && t.fromCommunity))
  const headline = scrapedOnly && notice?.kind !== 'local_centres' ? headlinePrices(tiers) : []
  const feesChecked = scrapedOnly ? feesCheckedDate(c, tiers) : null
  const today = todayIso()
  // Key dates: a course hub's "Starts" is its next session; a hub with a schedule notice or an on-demand event has none.
  const startsOn = notice || c.is_on_demand ? null : (nextCourseSession(c, sessions, today)?.start_date ?? c.start_date)
  const keyDates = selectKeyDates({
    today,
    abstractOpens: c.abstract_opens,
    abstractDeadline: c.abstract_deadline,
    abstractOpen: hasAbstractInfo(c) && isAbstractEffectivelyOpen(c),
    tiers,
    startsOn,
  })
  const hasSessionsSection = isCourseLike(c.event_type) && sessions.length > 0
  // In DOM order: the key-dates timeline renders above the overview, then fees / sessions, abstracts, organiser, ...
  const sections: EventSection[] = [
    ...(keyDates.length > 0 ? [{ id: 'ev-dates', label: 'Key dates' }] : []),
    { id: 'ev-overview', label: 'Overview' },
    hasSessionsSection ? { id: 'ev-sessions', label: 'Sessions' } : { id: 'ev-fees', label: 'Fees' },
    ...(hasAbstractSection(c) ? [{ id: 'ev-abstracts', label: 'Abstracts' }] : []),
    { id: 'ev-organiser', label: 'Organiser' },
    { id: 'ev-reminders', label: 'Reminders' },
    ...(related.length > 0 ? [{ id: 'ev-related', label: 'Related' }] : []),
  ]
  const abstractsMissing = !hasAbstractSection(c) && !isCourseLike(c.event_type) && !c.is_on_demand

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-bg">
      <div className="mx-auto max-w-[1180px] px-4 py-6 sm:px-6 sm:py-8 xl:max-w-[1360px]">
        <Breadcrumb specialty={c.specialty} title={c.conference_name} fromAtlas={fromAtlas} />

        {/* Mobile summary card sits above the fold, before the body content */}
        <EventSidebar conference={c} tiers={tiers} sessions={sessions} communityFields={communityFieldList} scheduleNotice={notice} locationOverride={locationOverride} className="mb-6 lg:hidden" />

        {/* Below 1280 px: sticky chip row; from 1280 px the same links sit in the left rail. */}
        <EventSectionNav sections={sections} variant="chips" className="xl:hidden" />

        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[168px_minmax(0,1fr)_320px]">
          <div className="hidden xl:block">
            <EventSectionNav sections={sections} variant="rail" />
          </div>
          <main className="min-w-0 space-y-8">
            <header className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <EventTypeBadge type={c.event_type} isFlagship={c.is_flagship} isOnDemand={c.is_on_demand} />
                {c.event_format && <FormatBadge format={c.event_format} />}
                <HeaderAttribution organiserName={c.organiser_name} society={society} />
                {/* Brief E §3: follow the listing society (signed-in page; renders nothing for 'Community'). */}
                {society && <FollowButton code={society} name={societyInfo(society)?.name ?? society} next={`/conferences/${c.id}`} size="xs" />}
              </div>
              <h1 className="type-title text-fg-strong">{c.conference_name}</h1>
              {/* D3-T2: a cancellation notice on the organiser's page never archives the event; it is flagged here.
                  Notice and link both come from the scraped row (never a community-supplied URL). */}
              {hasCancelNotice(scraped.cancel_notice) && <CancelNotice href={cancelNoticeHref(scraped)} />}
              <CheckedLine conference={c} />
              {/* Admin-only (renders nothing for everyone else): flag wrong details for review. */}
              <NotScrapableIcon sourceId={c.source_id} conferenceId={c.id} showLabel />
              <FlagEventButton conferenceId={c.id} conferenceName={c.conference_name} />
            </header>

            {keyDates.length > 0 && (
              <KeyDatesTimeline dates={keyDates} eventId={c.id} eventName={c.conference_name} eventPath={`/conferences/${c.id}`} mayBeCancelled={hasCancelNotice(scraped.cancel_notice)} />
            )}

            <div id="ev-overview" className="scroll-mt-32 xl:scroll-mt-24">
              {isBlankDescription(c.description) ? (
                <NoSummary href={summaryLinkUrl(c)} />
              ) : (
                <section className="space-y-2">
                  <Reveal as="h2" className="type-poster-xs text-fg-strong">About this event</Reveal>
                  <p className="type-body whitespace-pre-line text-fg-muted">{c.description}</p>
                </section>
              )}
            </div>

            {hasSessionsSection ? (
              <section id="ev-sessions" className="scroll-mt-32 space-y-3 xl:scroll-mt-24">
                <div className="flex items-center justify-between">
                  <Reveal as="h2" className="type-poster-xs text-fg-strong">Programme &amp; sessions</Reveal>
                  <span className="type-caption text-fg-subtle">
                    {sessions.filter((s) => s.availability_status !== 'sold_out').length} of {sessions.length} available
                  </span>
                </div>
                <SessionsTable
                  sessions={sessions}
                  pricingTiers={tiers}
                  parentBookingUrl={c.booking_url ?? c.organiser_url}
                  courseUrl={c.source_url ?? c.booking_url}
                  initialRegion={selectedRegions[0] ?? null}
                />
              </section>
            ) : (
              <section id="ev-fees" className="scroll-mt-32 space-y-3 xl:scroll-mt-24">
                <Reveal as="h2" className="type-poster-xs text-fg-strong">Fees</Reveal>
                <HeadlineSummary items={headline} />
                <PricingTable
                  tiers={tiers}
                  organiserUrl={c.organiser_url ?? c.booking_url ?? c.source_url}
                  conference={c}
                  localCentresHref={notice?.kind === 'local_centres' ? (notice.cta?.href ?? null) : undefined}
                  grade={grade}
                />
                <FieldCheckedNote label="Fees" date={feesChecked} />
              </section>
            )}

            {hasAbstractSection(c) ? (
              <AbstractsBlock conference={c} communityFields={communityFieldList} />
            ) : (
              abstractsMissing && (
                <div className="flex flex-wrap items-center justify-between gap-x-4 rounded-lg border border-dashed border-border px-4 py-1.5">
                  <p className="type-small text-fg-muted">No abstract submission details listed.</p>
                  <AddInfoTrigger conference={c} tiers={tiers} section="abstracts" variant="link">
                    Know the abstract deadline? Add it
                  </AddInfoTrigger>
                </div>
              )
            )}

            <OrganiserBlock conference={c} society={society} />

            <CommunityNotes facts={facts} hasDescription={!!c.description} />

            {showAttendControl(c, todayIso(), !!user) && <AttendedButton conference={c} society={society} today={todayIso()} />}

            <ReminderPanel conference={c} sessions={sessions} />

            <RelatedEvents events={related} />
          </main>

          <EventSidebar
            conference={c}
            tiers={tiers}
            sessions={sessions}
            communityFields={communityFieldList}
            scheduleNotice={notice}
            locationOverride={locationOverride}
            className="hidden self-start lg:sticky lg:top-[8.5rem] lg:block xl:top-20"
          />
        </div>

        <div className="mt-8 border-t border-border-subtle pt-4">
          {fromAtlas ? (
            <AtlasReturnLink className="type-small text-fg-muted hover:text-brand-text" />
          ) : (
            <Link href="/conferences" className="type-small text-fg-muted hover:text-brand-text">
              ← Back to directory
            </Link>
          )}
        </div>
      </div>

      <EventJsonLd conference={c} tiers={tiers} sessions={sessions} />
    </div>
  )
}
