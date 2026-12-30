// src/components/societies/PublicSocieties.tsx
//
// /societies for a visitor who isn't signed in (owner, 30 Dec 2026): every society with upcoming events, each card
// opening its public page (/societies/<code>). Counts match those pages (home_preview().landing_societies).

import { PageHeading } from '@/components/account/PageHeading'
import { SocietiesBrowser } from '@/components/societies/SocietiesBrowser'
import { kindGroup, type BrowseSociety } from '@/components/societies/browse'
import { societyPageFor } from '@/lib/landing'
import type { HomePreview } from '@/lib/preview'
import { societyInfo } from '@/lib/taxonomy/societies'

export function publicSocietyItems(preview: HomePreview | null): BrowseSociety[] {
  return (preview?.landing_societies ?? []).flatMap(({ society, count }) => {
    const info = societyInfo(society)
    const href = societyPageFor(society)
    return info && href ? [{ short: society, name: info.name, country: info.country, group: kindGroup(info.kind), count, next: null, href }] : []
  })
}

export function PublicSocieties({ preview }: { preview: HomePreview | null }) {
  const items = publicSocietyItems(preview)
  return (
    <div className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-6">
      <header className="border-b border-border py-6">
        <PageHeading title="Browse by society" suffix={items.length ? `${items.length} societies` : undefined} className="mb-0 sm:mb-0" />
        <p className="mt-1.5 max-w-2xl text-[0.8125rem] text-fg-muted">
          Pick a royal college, faculty or society to see its next events. Follow one with a free account to hear about new events.
        </p>
      </header>
      {items.length ? (
        <SocietiesBrowser items={items} />
      ) : (
        <p className="pt-8 type-body text-fg-muted">This list is unavailable right now. Please try again shortly.</p>
      )}
    </div>
  )
}
