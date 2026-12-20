// src/app/page.tsx
//
// The homepage. A separate surface from the directory (owner's W5 decision),
// but built from the directory's own data and primitives so nothing on it is
// decorative or invented: every number comes from queryFacets/queryDirectory
// at render time, and every row is a real event you can click through to.
//
// What this replaced (see reports/website-audit/ux.md #5 and its "AI-look
// removal list"): two blur-3xl gradient orbs, a cyan→teal .gradient-text
// headline, three rotated "floating" cards containing fabricated events, a
// "UK's #1 Medical Conference Directory" badge, gradient CTA buttons with
// colour-matched glow shadows, a fake filter-panel mock-up, and centred
// marketing copy throughout.
//
// Kinetic layout (KINETIC_PLAN §5.1, owner-approved 2026-12-20): hero, stats, "How it works" as the thread,
// "Closing soon" in the ink band, "This month" (blurred teaser + sign-in card), society marquee, then the two
// "Browse by" sections. Signed-in visitors never see this page at "/": the middleware serves them the dashboard
// there (lib/auth/home-rewrite.ts). The anonymous guarantee is unchanged: only counts, names and relative deadlines.
//
// Server component with ISR: directory data moves on a daily cron (02:00 UTC
// scrape, 04:00 UTC remediator — see CLAUDE.md §3), so an hourly revalidate is
// generous and means no spinner and no skeleton: the page is HTML by the time
// it reaches the browser.

import { createServerClient } from '@supabase/ssr'
import { resolveDirectory } from '@/lib/directory-source'
import { daysUntil, formatDateRange } from '@/lib/format'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { societyInfo } from '@/lib/taxonomy/societies'
import type { DirectoryEvent } from '@/lib/directory'
import { HomeHero, type QuickEntry } from '@/components/home/HomeHero'
import { HomeSection } from '@/components/home/HomeSection'
import { teaserRowMeta } from '@/lib/courses/schedule'
import { TeaserRows, type TeaserRow } from '@/components/home/TeaserRows'
import { InkBand, type InkRow } from '@/components/home/InkBand'
import { MARQUEE_MIN_ITEMS, SocietyMarquee } from '@/components/home/SocietyMarquee'
import { SITE_NAME } from '@/lib/site'
import { StatsRow } from '@/components/home/StatsRow'
import { GateProvider } from '@/components/auth/GateProvider'
import { TeaserBlur } from '@/components/auth/TeaserBlur'
import { CLOSING_SOON_DAYS, daysBetweenIso, deadlineTone, homeStats, pickSocieties, relativeDaysLeft, relativeDeadline, splitTeaser, sumByParent } from '@/lib/home-teaser'
import { fetchHomePreview, type HomePreview } from '@/lib/preview'
import { BrowseTiles, type BrowseTile } from '@/components/home/BrowseTiles'
import { HowItWorks } from '@/components/home/HowItWorks'
import { societyPageFor, specialtyPagePath, landingSpecialty, landingTileCounts } from '@/lib/landing'

export const revalidate = 3600

export const metadata = {
  title: `${SITE_NAME}: medical conferences, courses and CPD in one directory`,
  description:
    'Search medical conferences, courses and CPD events from royal colleges, faculties and international societies. Create a free account to search the full directory by specialty, date, format, price and society.',
}

/** How many featured society tiles the "Browse by society" band shows. */
const FEATURED_SOCIETIES = ['RCGP', 'RCP', 'RCSEng', 'RCPsych', 'ESMO', 'ASCO', 'RCPCH', 'RSM']

/**
 * Hero-chip labels for the handful of taxonomy parents whose full label is a
 * mouthful in a 390px-wide chip row. Same slug, same filter, shorter name —
 * the full label is still what the "Browse by specialty" tiles and the
 * directory's own filter panel show, so nothing is being renamed, only
 * abbreviated in the one place width is scarce.
 */
const CHIP_LABEL: Record<string, string> = {
  'leadership-management': 'Leadership & Management',
  'obgyn-womens-health': 'Obstetrics & Gynaecology',
  'msk-trauma-orthopaedics': 'Trauma & Orthopaedics',
  'pathology-laboratory-medicine': 'Pathology',
  'anaesthetics-critical-care': 'Anaesthetics & ICU',
  'medicine-general': 'Internal Medicine',
  'surgery-general': 'General Surgery',
  'psychiatry-mental-health': 'Psychiatry',
  'medical-education': 'Medical Education',
  'radiology-imaging': 'Radiology',
}

/** The page's content column; the ink band and the marquee are full-bleed and sit between these columns. */
const WRAP = 'mx-auto max-w-[1180px] px-4 sm:px-6'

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
}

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
  const sourceCount = data.sourceCount

  const { usedFixture, eventCount, societyCount, specialtyCounts, closingTeaser, closingWithin14 } = data

  const rankedSpecialties = SPECIALTY_PARENTS.filter((p) => p.slug !== 'other' && p.slug !== NON_CLINICAL_SPECIALTY && (specialtyCounts[p.slug] ?? 0) > 0).sort(
    (a, b) => (specialtyCounts[b.slug] ?? 0) - (specialtyCounts[a.slug] ?? 0)
  )

  const quickEntries: QuickEntry[] = [
    ...rankedSpecialties.slice(0, 4).map((p) => ({
      label: CHIP_LABEL[p.slug] ?? p.label,
      href: `/conferences?specialty=${encodeURIComponent(p.slug)}`,
      count: specialtyCounts[p.slug] ?? null,
    })),
    {
      label: 'Online this month',
      href: '/conferences?datePreset=this-month&format=online',
      count: data.onlineThisMonth || null,
    },
    { label: 'Free', href: '/conferences?price=free', count: data.freeCount },
  ]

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

  const societyTiles: BrowseTile[] = pickSocieties(
    Object.entries(societyTileCounts).map(([society, count]) => ({ society, count })),
    { featured: FEATURED_SOCIETIES, limit: 8 }
  ).map(({ society, count }) => ({
    label: society,
    sub: societyInfo(society)?.name,
    href: `/conferences?society=${encodeURIComponent(society)}`,
    // Signed out: the public society page (UX Brief E §5) instead of the sign-in gate.
    publicHref: societyPageFor(society),
    count,
  }))

  const { visible: monthVisible, blurred: monthBlurred } = splitTeaser(data.monthTeaser, 6)
  const monthTotal = data.monthTotal

  const stats = {
    events: eventCount,
    societies: societyCount,
    specialties: rankedSpecialties.length,
    closingSoon: data.deadlineStat,
  }

  // The strip shows the biggest societies by their landing-page totals (the same numbers as the tiles).
  const marqueeItems = pickSocieties(
    Object.entries(societyTileCounts).map(([society, count]) => ({ society, count })),
    { limit: 16 }
  ).map(({ society, count }) => ({ code: society, count }))
  const hasMarquee = marqueeItems.length >= MARQUEE_MIN_ITEMS

  return (
    <GateProvider>
      <div className={WRAP}>
        {usedFixture && (
          <p className="type-mono-label pt-4 text-warn-text">
            Showing sample data — live counts will appear once the database is reachable.
          </p>
        )}

        <HomeHero eventCount={eventCount} societyCount={societyCount} quickEntries={quickEntries} />

        <StatsRow stats={stats} nonClinicalCount={data.nonClinicalCount} />

        <HowItWorks sourceCount={sourceCount} eventCount={eventCount} />
      </div>

      <InkBand
        title="Closing soon"
        note={
          closingWithin14
            ? `${closingWithin14} deadline${closingWithin14 === 1 ? '' : 's'} in ${CLOSING_SOON_DAYS} days`
            : 'Next abstract deadlines'
        }
        link={{ href: '/conferences?abstractsOpen=1', label: 'All with abstracts open' }}
        rows={closingTeaser}
      />

      <div className={WRAP}>
        {monthVisible.length > 0 && (
          <HomeSection
            title="This month"
            note={`${monthTotal.toLocaleString('en-GB')} events`}
            link={{ href: '/conferences?datePreset=this-month', label: 'All this month' }}
            bare={closingTeaser.length > 0}
          >
            <TeaserRows rows={monthVisible} stagger />
            {monthBlurred.length > 0 && (
              <div className="mt-2.5">
                <TeaserBlur total={monthTotal} next="/conferences?datePreset=this-month">
                  <TeaserRows rows={monthBlurred} />
                </TeaserBlur>
              </div>
            )}
          </HomeSection>
        )}
      </div>

      <SocietyMarquee items={marqueeItems} societyCount={societyCount} />

      <div className={`${WRAP} pb-8`}>
        {specialtyTiles.length > 0 && (
          <HomeSection
            title="Browse by specialty"
            note={`${specialtyTiles.length} specialties`}
            link={{ href: '/conferences', label: 'All specialties' }}
            bare={hasMarquee}
          >
            <BrowseTiles tiles={specialtyTiles} />
          </HomeSection>
        )}

        {societyTiles.length > 0 && (
          <HomeSection
            title="Browse by society"
            note={`${societyCount} societies`}
            link={{ href: '/societies', label: 'All societies' }}
          >
            <BrowseTiles tiles={societyTiles} />
          </HomeSection>
        )}
      </div>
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
