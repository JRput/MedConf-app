// src/app/page.tsx
//
// The public homepage (signed out; signed-in visitors get their dashboard at "/" from the middleware). Built from
// the directory's own data so nothing on it is invented: every number comes from home_preview (or the direct-read
// fallback) at render time, and every event row is a real event you can click through to.
//
// Layout = homepage mockup E (UX_ROADMAP/mockups/homepage/e-combined.html, owner-approved 21 Dec 2026, ticket
// K-HOME): the poster hero with the route globe (graticule backdrop), the ink band of moving words, "How it works"
// (the 4-stop line driving an example demo), "Also with a free account" (3 tiles), "Live now" (counts, "Closing
// soon" ink band, the blurred "This month" teaser), the browse tiles and the closing call to action. Everything
// inside a demo or tile is example data, labelled Example.
//
// The anonymous guarantee is unchanged: only counts, names and relative deadlines reach the HTML; no fee, CPD
// value, exact deadline, venue or booking link of a real event. No new queries.
//
// Server component with ISR: directory data moves on a daily cron, so an hourly revalidate is generous and the page
// is HTML by the time it reaches the browser.

import { createServerClient } from '@supabase/ssr'
import { resolveDirectory } from '@/lib/directory-source'
import { daysUntil, formatDateRange } from '@/lib/format'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { societyInfo } from '@/lib/taxonomy/societies'
import type { DirectoryEvent } from '@/lib/directory'
import { teaserRowMeta } from '@/lib/courses/schedule'
import type { TeaserRow } from '@/components/home/TeaserRows'
import { InkBand, type InkRow } from '@/components/home/InkBand'
import { SITE_NAME } from '@/lib/site'
import { SiteNameJsonLd } from '@/components/home/SiteNameJsonLd'
import { GateProvider } from '@/components/auth/GateProvider'
import { CLOSING_SOON_DAYS, daysBetweenIso, deadlineTone, fillSocieties, homeStats, relativeDaysLeft, relativeDeadline, splitTeaser, sumByParent } from '@/lib/home-teaser'
import { fetchHomePreview, type HomePreview } from '@/lib/preview'
import type { BrowseTile } from '@/components/home/BrowseTiles'
import { societyPageFor, specialtyPagePath, landingSpecialty, landingTileCounts } from '@/lib/landing'
import { DEADLINES_DIRECTORY_HREF, DEADLINES_PATH } from '@/lib/abstract-deadlines'
import { selectGlobePlaces, type LiveCity } from '@/lib/home/globe'
import { HomeHero } from '@/components/home/HomeHero'
import { HomeMarquee } from '@/components/home/HomeMarquee'
import { HowItWorks } from '@/components/home/HowItWorks'
import { FreeAccountBento } from '@/components/home/FreeAccountBento'
import { StatsRow } from '@/components/home/StatsRow'
import { BrowseSection, FinalCta, MonthTeaser } from '@/components/home/HomeSections'

export const revalidate = 3600

export const metadata = {
  alternates: { canonical: '/' },
  openGraph: { siteName: SITE_NAME, type: 'website', url: '/' },
  title: `${SITE_NAME}: medical conferences, courses and CPD in the UK and worldwide`,
  description:
    'Search medical conferences, courses and CPD events from royal colleges, faculties and international societies. Create a free account to search the full directory by specialty, date, format, price and society.',
}

/** The society tiles shown first (when they have events), before the rest by count. */
const FEATURED_SOCIETIES = ['RCGP', 'RCP', 'RCSEng', 'RCPsych', 'ESMO', 'ASCO', 'RCPCH', 'RSM']

/** Everything the page renders, independent of where it was read from. */
interface HomeData {
  usedFixture: boolean
  /** Clinical events only (non-clinical are hidden by default everywhere). */
  eventCount: number
  /** Non-clinical events hidden from the counts, tiles and chips. */
  nonClinicalCount: number
  societyCount: number
  societyCounts: Record<string, number>
  specialtyCounts: Record<string, number>
  /**
   * "Browse by" tile counts (ticket R-T4): the total the public specialty / society page shows (landing_events'
   * rules: dated, upcoming, next 12 months). The hero chips keep specialtyCounts: they open the directory.
   */
  specialtyTileCounts: Record<string, number>
  societyTileCounts: Record<string, number>
  onlineThisMonth: number
  freeCount: number | null
  closingTeaser: InkRow[]
  closingWithin14: number
  monthTeaser: TeaserRow[]
  monthTotal: number
  deadlineStat: number
  sourceCount: number | null
  /** The globe's live cities (home_preview().cities); empty on the fixture or an older database. */
  cities: LiveCity[]
}

/** The hero's "Browse by specialty" jumps to this section. */
const BROWSE_ID = 'specialties'

/** Non-clinical by definition (UX Brief A section 2): never a homepage chip or tile, whatever the counts say. */
const NON_CLINICAL_SPECIALTY = 'leadership-management'

const societyName = (code: string | null) => (code ? (societyInfo(code)?.name ?? code) : null)

/** Anonymous path: three narrow database functions, no table reads. */
function fromPreview(p: HomePreview): HomeData {
  const specialtyCounts = sumByParent(p.specialties, (raw) => canonicalSpecialty(raw === 'unspecified' ? null : raw).parent)
  const societyCounts = Object.fromEntries(p.societies.map((x) => [x.society, x.count]))
  // A database without the landing_* keys (before migration 20261214000020): the tiles keep the old counts.
  const specialtyTileCounts = Array.isArray(p.landing_specialties)
    ? landingTileCounts(p.landing_specialties, SPECIALTY_PARENTS.map((x) => x.slug))
    : specialtyCounts
  const societyTileCounts = Array.isArray(p.landing_societies)
    ? Object.fromEntries(p.landing_societies.map((x) => [x.society, x.count]))
    : societyCounts
  return {
    usedFixture: false,
    eventCount: p.counts.events,
    nonClinicalCount: p.counts.non_clinical ?? 0,
    societyCount: p.counts.societies,
    societyCounts,
    specialtyCounts,
    specialtyTileCounts,
    societyTileCounts,
    onlineThisMonth: p.counts.online_this_month,
    freeCount: null, // the preview carries no price facet; the chip shows no count
    closingTeaser: p.closing_soon.flatMap((e) => {
      const meta = relativeDaysLeft(e.days_left)
      return meta ? [{ id: e.id, name: e.name, society: societyName(e.society), meta, tone: deadlineTone(e.days_left) }] : []
    }),
    closingWithin14: p.counts.closing_soon,
    monthTeaser: p.this_month.map((e) => ({
      id: e.id,
      name: e.name,
      society: societyName(e.society),
      meta: teaserRowMeta(formatDateRange(e.start_date, e.end_date), e),
    })),
    monthTotal: p.counts.this_month,
    deadlineStat: p.counts.closing_soon,
    sourceCount: p.counts.active_sources ?? null,
    cities: Array.isArray(p.cities) ? p.cities : [],
  }
}

// TODO(access-gate): remove after Phase 2b is applied — direct reads are the
// fallback for a database where home_preview() does not exist yet.
async function fromDirectReads(supabase: ReturnType<typeof createServerClient>): Promise<HomeData> {
  const opts = { fixture: false, wantFacets: false }
  const [overview, thisMonth, abstractsOpen, onlineThisMonth, sourceCount] = await Promise.all([
    // pageSize 1 — we want `total` and the facet counts, not rows.
    resolveDirectory(supabase, { pageSize: 1 }, { fixture: false, wantFacets: true }),
    resolveDirectory(supabase, { datePreset: 'this-month', pageSize: 12 }, opts),
    // Only ~55 events have abstracts open at any time (data.md §1), so one
    // page covers the lot; the 14-day window and the deadline sort are then
    // applied here rather than in SQL.
    resolveDirectory(supabase, { abstractsOpen: true, pageSize: 100 }, opts),
    resolveDirectory(supabase, { datePreset: 'this-month', format: ['online'], pageSize: 1 }, opts),
    countSources(supabase),
  ])

  const facets = overview.facets
  const societyCounts = facets?.society ?? {}
  const closingSoon = sortByDeadline(abstractsOpen.page.rows)
  const closingWithin14 = closingSoon.filter((e) => {
    const d = daysUntil(e.abstractDeadline)
    return d !== null && d >= 0 && d <= CLOSING_SOON_DAYS
  })
  // Prefer genuinely-urgent rows; if none are inside the window today, fall
  // back to the next deadlines rather than showing an empty band.
  const closingRows = (closingWithin14.length ? closingWithin14 : closingSoon).slice(0, 5)
  const today = new Date()

  return {
    usedFixture: overview.usedFixture,
    eventCount: overview.page.total,
    nonClinicalCount: overview.facets?.nonClinical ?? 0,
    societyCount: Object.keys(societyCounts).length,
    societyCounts,
    specialtyCounts: facets?.specialty ?? {},
    // Fallback path only (home_preview missing): the directory's own counts.
    specialtyTileCounts: facets?.specialty ?? {},
    societyTileCounts: societyCounts,
    onlineThisMonth: onlineThisMonth.page.total,
    freeCount: facets?.band.free ?? null,
    closingTeaser: closingRows.flatMap((e) => {
      const meta = relativeDeadline(e.abstractDeadline, today)
      return meta
        ? [{ id: e.id, name: e.name, society: societyName(e.society), meta, tone: deadlineTone(daysBetweenIso(e.abstractDeadline, today)) }]
        : []
    }),
    closingWithin14: closingWithin14.length,
    monthTeaser: thisMonth.page.rows.map((e) => ({
      id: e.id,
      name: e.name,
      society: societyName(e.society),
      meta: formatDateRange(e.startDate, e.endDate),
    })),
    monthTotal: thisMonth.page.total,
    deadlineStat: homeStats({
      total: 0,
      societyCounts: {},
      specialtyCounts: {},
      deadlines: abstractsOpen.page.rows.map((e) => e.abstractDeadline),
      today,
      windowDays: CLOSING_SOON_DAYS,
    }).closingSoon,
    sourceCount,
    cities: [], // the fixture / table fallback has no city list: the globe shows its labelled example routes
  }
}

export default async function HomePage() {
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => [], setAll: () => {} } }
  )

  const preview = await fetchHomePreview(supabase)
  // A real error (not "function missing") must not become a cached page:
  // throwing makes ISR keep serving the last good copy.
  if (preview.status === 'error') throw new Error('home_preview failed')
  // Everything below is reduced to plain strings on the server, so a fee, CPD
  // value or exact deadline cannot reach the anonymous HTML or RSC payload.
  const data = preview.status === 'ok' ? fromPreview(preview.data) : await fromDirectReads(supabase)

  const { usedFixture, eventCount, societyCount, specialtyCounts, closingTeaser, closingWithin14 } = data

  const rankedSpecialties = SPECIALTY_PARENTS.filter((p) => p.slug !== 'other' && p.slug !== NON_CLINICAL_SPECIALTY && (specialtyCounts[p.slug] ?? 0) > 0)

  // Tiles open the public page (signed out), so they count and rank by what that page totals (ticket R-T4).
  const { specialtyTileCounts, societyTileCounts } = data
  const tileSpecialties = SPECIALTY_PARENTS.filter(
    (p) => p.slug !== 'other' && p.slug !== NON_CLINICAL_SPECIALTY && (specialtyTileCounts[p.slug] ?? 0) > 0
  ).sort((a, b) => (specialtyTileCounts[b.slug] ?? 0) - (specialtyTileCounts[a.slug] ?? 0))

  const specialtyTiles: BrowseTile[] = tileSpecialties.slice(0, 12).map((p) => ({
    label: p.label,
    href: `/conferences?specialty=${encodeURIComponent(p.slug)}`,
    // Signed out: the public specialty page (UX Brief E §5) instead of the sign-in gate.
    publicHref: landingSpecialty(p.slug) ? specialtyPagePath(p.slug) : null,
    count: specialtyTileCounts[p.slug] ?? 0,
  }))

  const societyTiles: BrowseTile[] = fillSocieties(
    Object.entries(societyTileCounts).map(([society, count]) => ({ society, count })),
    { featured: FEATURED_SOCIETIES, limit: 12 }
  ).map(({ society, count }) => ({
    label: society,
    sub: societyInfo(society)?.name,
    href: `/conferences?society=${encodeURIComponent(society)}`,
    // Signed out: the public society page (UX Brief E §5) instead of the sign-in gate.
    publicHref: societyPageFor(society),
    count,
  }))

  const { visible: monthVisible, blurred: monthBlurred } = splitTeaser(data.monthTeaser, 6)

  const stats = {
    events: eventCount,
    societies: societyCount,
    specialties: rankedSpecialties.length,
    closingSoon: data.deadlineStat,
  }

  // The globe draws routes to the cities with the most upcoming in-person events (home_preview().cities, migration
  // 20261223000000); without that list (fixture, older database) it falls back to example routes, labelled as such.
  const globe = selectGlobePlaces(data.cities)

  return (
    <GateProvider>
      <SiteNameJsonLd />
      {usedFixture && (
        <p className="type-mono-label mx-auto max-w-[1320px] px-4 pt-4 sm:px-6 text-warn-text">
          Showing sample data: live counts will appear once the database is reachable.
        </p>
      )}

      <HomeHero eventCount={eventCount} societyCount={societyCount} globe={globe} browseTargetId={BROWSE_ID} />

      <HomeMarquee label={`What ${SITE_NAME} lists`} />

      <HowItWorks eventCount={eventCount} societyCount={societyCount} />

      <FreeAccountBento societyCounts={societyTileCounts} specialtyCounts={specialtyTileCounts} />

      <StatsRow stats={stats} nonClinicalCount={data.nonClinicalCount} sourceCount={data.sourceCount} />

      <InkBand
        title="Closing soon"
        note={
          closingWithin14
            ? `${closingWithin14} deadline${closingWithin14 === 1 ? '' : 's'} in ${CLOSING_SOON_DAYS} days`
            : 'Next abstract deadlines'
        }
        link={{ href: DEADLINES_DIRECTORY_HREF, publicHref: DEADLINES_PATH, label: 'All abstract deadlines' }}
        rows={closingTeaser}
      />

      <MonthTeaser visible={monthVisible} blurred={monthBlurred} total={data.monthTotal} />

      <BrowseSection id={BROWSE_ID} specialties={specialtyTiles} societies={societyTiles} />

      <FinalCta />
    </GateProvider>
  )
}

/** Soonest abstract deadline first; rows with no published deadline last. */
function sortByDeadline(rows: DirectoryEvent[]): DirectoryEvent[] {
  return [...rows].sort((a, b) => {
    if (a.abstractDeadline && b.abstractDeadline) return a.abstractDeadline.localeCompare(b.abstractDeadline)
    if (a.abstractDeadline) return -1
    if (b.abstractDeadline) return 1
    return 0
  })
}

/**
 * How many organiser feeds the scraper tracks — the one number on this page
 * that isn't a directory facet. `scraper_sources` has a public-read RLS
 * policy (supabase_schema.sql), so the anon key can count it. If that ever
 * changes, fall back to the figure in reports/website-audit/data.md rather
 * than failing the page render.
 */
async function countSources(supabase: ReturnType<typeof createServerClient>): Promise<number | null> {
  try {
    const { count, error } = await supabase.from('scraper_sources').select('id', { count: 'exact', head: true }).eq('active', true)
    if (error) throw error
    return count ?? null
  } catch {
    return null
  }
}
