// src/app/societies/[code]/page.tsx
//
// Public society page (UX Brief E §5, owner decision 6): one society's upcoming events for the next 12
// months, names, dates and places only. Public, unlike /societies (the full list), which stays gated
// (src/lib/auth/gate.ts isPublicSocietyPage). Rendered on each visit and a cookieless client: the only read
// is public.landing_events() (lib/landing.ts). A code that is not in src/lib/taxonomy/societies.ts -> 404.

import { cache } from 'react'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { todayIso } from '@/lib/calendar'
import { SITE_NAME, SITE_URL } from '@/lib/site'
import {
  buildLandingModel,
  directoryHrefFor,
  fetchLandingEventsCached,
  landingSociety,
  societySubtitle,
  type LandingEvent,
} from '@/lib/landing'
import { LandingView } from '@/components/landing/LandingView'
import { FollowButton } from '@/components/societies/FollowButton'
import { FlagSocietyButton } from '@/components/admin/FlagEventButton'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'

/**
 * Rendered on each visit (one bounded database read). An hourly cached copy goes out once more after it has expired,
 * so a quiet page could greet its next visitor with deadlines or events that had passed days ago (owner, 30 Dec 2026).
 */
export const dynamic = 'force-dynamic'

const anonClient = cache(() => createSupabaseServerClient())

/** Route params may arrive percent-encoded ("Resus%20Council%20UK"); accept either form. */
function resolveCode(raw: string): string | null {
  let decoded = raw
  try {
    decoded = decodeURIComponent(raw)
  } catch {
    // malformed escape: fall through to the raw value
  }
  if (landingSociety(decoded)) return decoded
  if (landingSociety(raw)) return raw
  return null
}

async function load(rawCode: string) {
  const code = resolveCode(rawCode)
  const info = code ? landingSociety(code) : null
  if (!code || !info) return null
  const r = await fetchLandingEventsCached(anonClient(), 'society', code)
  // A real error must not look like an empty page to search engines: throw.
  if (r.status === 'error') throw new Error('landing_events failed')
  const events: LandingEvent[] = r.status === 'ok' ? r.data : []
  // Ticket R-T4: the function returns at most the next 10 rows plus how many there are in all.
  const total = r.status === 'ok' ? r.total : 0
  const unavailable = r.status === 'missing'
  const today = todayIso()
  const named = info.name !== info.short ? `${info.name} (${info.short})` : info.name
  const model = buildLandingModel({
    kind: 'society',
    key: code,
    subject: info.short,
    introSubject: `from ${info.short}`,
    describe: named,
    events,
    total,
    today,
    siteUrl: SITE_URL,
  })
  return { code, info, events, today, model, unavailable }
}

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }): Promise<Metadata> {
  const { code } = await params
  const data = await load(code)
  if (!data) return { title: `Page not found — ${SITE_NAME}`, robots: { index: false, follow: false } }
  const { model } = data
  return {
    title: model.title,
    description: model.description,
    alternates: { canonical: model.pageUrl },
    openGraph: { title: model.heading, description: model.description, url: model.pageUrl, type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
    twitter: { card: 'summary_large_image', title: model.heading, description: model.description, images: SHARE_TWITTER_IMAGES },
    robots: model.index ? { index: true, follow: true } : { index: false, follow: true },
  }
}

export default async function SocietyLandingPage({ params }: { params: Promise<{ code: string }> }) {
  const { code: rawCode } = await params
  const data = await load(rawCode)
  if (!data) notFound()
  const { code, info, events, today, model, unavailable } = data
  const subtitle = societySubtitle(info)

  return (
    <LandingView
      heading={model.heading}
      crumb={info.short}
      intro={model.intro}
      subtitle={
        <p className="type-body text-fg">
          <span className="font-medium">{info.name}</span>
          {subtitle && <span className="text-fg-muted"> · {subtitle}</span>}
        </p>
      }
      // Brief E §3: Follow / Unfollow (user_follows). A client component, so this page reads no session (no
      // cookies read on the server): signed in it toggles; signed out it links to sign-in and back here.
      headerSlot={
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <FollowButton code={code} name={info.name} next={model.path} />
          <p className="type-small text-fg-muted">Follow to get {info.short}&rsquo;s new events in your daily alerts.</p>
          {/* Admin-only (client component; renders nothing for everyone else and nothing in the server HTML) */}
          <FlagSocietyButton society={code} name={info.name} />
        </div>
      }
      events={events}
      today={today}
      pagePath={model.path}
      directoryHref={directoryHrefFor('society', code)}
      emptyText={`There are no upcoming ${info.short} events listed for the next 12 months. New events are added as organisers publish them, so check back soon.`}
      unavailable={unavailable}
      showSociety={false}
      jsonLd={model.jsonLd}
      moreText={model.moreText}
      total={model.total}
    />
  )
}
