import { Building2, ExternalLink } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { SocietyChip } from '@/components/domain/SocietyChip'
import { societyInfo } from '@/lib/taxonomy/societies'
import type { Conference, SourceSummary } from '@/lib/types'

const norm = (v: string) => v.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

/** True when the organiser named on the page is the listing society (by code or full name). */
export function sameBody(organiser: string, society: string): boolean {
  const o = norm(organiser)
  const s = norm(society)
  const full = norm(societyInfo(society)?.name ?? '')
  return o === s || (full !== '' && o === full)
}

/** The society/organiser attribution + a link out — kept separate from the
 *  sidebar's booking CTA, since "who published this" and "where do I book"
 *  are different questions. */
export function OrganiserBlock({
  conference,
  society,
}: {
  conference: Conference
  society: SourceSummary['society']
}) {
  const organiserName = conference.organiser_name?.trim() || null
  if (!organiserName && !society && !conference.organiser_url) return null
  // The society that listed the event is only the source when the page names a different organiser.
  const listedVia = organiserName && society && !sameBody(organiserName, society) ? society : null

  return (
    <section id="ev-organiser" className="scroll-mt-32 space-y-2 xl:scroll-mt-24">
      <Reveal as="h2" className="type-heading flex items-center gap-2 text-fg-strong">
        <Building2 className="size-4 text-fg-subtle" strokeWidth={1.75} aria-hidden />
        Organiser
      </Reveal>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface-muted px-4 py-3">
        {organiserName ? (
          <div className="min-w-0">
            <span className="type-body font-medium text-fg-strong" data-testid="organiser-name">{organiserName}</span>
            {listedVia && (
              <span className="block type-caption text-fg-subtle">
                Listed via <SocietyChip name={listedVia} className="type-caption" />
              </span>
            )}
          </div>
        ) : society ? (
          <SocietyChip name={society} className="type-body" />
        ) : (
          <span className="type-small text-fg-subtle">Independent organiser</span>
        )}
        {conference.organiser_url && (
          <a
            href={conference.organiser_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 type-small font-medium text-brand-text hover:underline"
          >
            Organiser&apos;s site
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </div>
    </section>
  )
}
