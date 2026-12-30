// src/app/specialties/[slug]/page.tsx
//
// Public specialty page (UX Brief E §5, owner decision 6): upcoming events in one taxonomy PARENT for the
// next 12 months, names, dates and places only. Not gated (src/lib/auth/gate.ts). Rendered on each visit
// and a cookieless client: the only read is public.landing_events() (lib/landing.ts). Unknown slug -> 404.

import { cache } from 'react'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { todayIso } from '@/lib/calendar'
import { SITE_NAME, SITE_URL } from '@/lib/site'
import { SPECIALTY_PARENTS } from '@/lib/taxonomy/specialties'
import {
  buildLandingModel,
  directoryHrefFor,
  fetchLandingEventsCached,
  landingSpecialty,
  specialtyPagePath,
  type LandingEvent,
} from '@/lib/landing'
import { LandingView } from '@/components/landing/LandingView'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'

/**
 * Rendered on each visit (one bounded database read). An hourly cached copy goes out once more after it has expired,
 * so a quiet page could greet its next visitor with deadlines or events that had passed days ago (owner, 30 Dec 2026).
 */
export const dynamic = 'force-dynamic'

const anonClient = cache(() => createSupabaseServerClient())

async function load(slug: string) {
  const parent = landingSpecialty(slug)
  if (!parent) return null
  const r = await fetchLandingEventsCached(anonClient(), 'specialty', parent.slug)
  // A real error must not look like an empty page to search engines: throw.
  if (r.status === 'error') throw new Error('landing_events failed')
  const events: LandingEvent[] = r.status === 'ok' ? r.data : []
  // Ticket R-T4: the function returns the next rows (10 to 20) plus how many there are in all.
  const total = r.status === 'ok' ? r.total : 0
  const unavailable = r.status === 'missing'
  const today = todayIso()
  const model = buildLandingModel({
    kind: 'specialty',
    key: parent.slug,
    subject: parent.label,
    introSubject: `in ${parent.label}`,
    describe: parent.label,
    events,
    total,
    today,
    siteUrl: SITE_URL,
  })
  return { parent, events, today, model, unavailable }
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params
  const data = await load(slug)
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

export default async function SpecialtyLandingPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params
  const data = await load(slug)
  if (!data) notFound()
  const { parent, events, today, model, unavailable } = data

  const others = SPECIALTY_PARENTS.filter((p) => p.slug !== parent.slug && landingSpecialty(p.slug)).map((p) => ({
    href: specialtyPagePath(p.slug),
    label: p.label,
  }))

  return (
    <LandingView
      heading={model.heading}
      crumb={parent.label}
      intro={model.intro}
      events={events}
      today={today}
      pagePath={model.path}
      directoryHref={directoryHrefFor('specialty', parent.slug)}
      emptyText={`There are no upcoming events in ${parent.label} listed for the next 12 months. New events are added as organisers publish them, so check back soon.`}
      unavailable={unavailable}
      showSociety
      jsonLd={model.jsonLd}
      moreText={model.moreText}
      total={model.total}
      related={{ title: 'Other specialties', links: others }}
    />
  )
}
