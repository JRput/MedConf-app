import { SocietyChip } from '@/components/domain/SocietyChip'
import { sameBody } from '@/components/event/OrganiserBlock'
import type { SourceSummary } from '@/lib/types'

/**
 * The attribution in the event page header. The society chip (which links to
 * the `?society=` filter) belongs to the LISTING society only. When the page
 * names a different organiser (e.g. an RCOG congress listed through BSGE), the
 * organiser is shown as plain text and the listing society appears only as
 * "Listed via {society}", the same wording OrganiserBlock uses.
 */
export function HeaderAttribution({
  organiserName,
  society,
}: {
  organiserName?: string | null
  society: SourceSummary['society']
}) {
  const organiser = organiserName?.trim() || null
  if (organiser && (!society || !sameBody(organiser, society))) {
    return (
      <>
        <span className="type-small font-medium text-fg" data-testid="header-organiser">{organiser}</span>
        {society && (
          <span className="type-small text-fg-subtle">
            Listed via <SocietyChip name={society} className="type-small" />
          </span>
        )}
      </>
    )
  }
  return society ? <SocietyChip name={society} /> : null
}
