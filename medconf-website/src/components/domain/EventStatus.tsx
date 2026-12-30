import { Badge } from '@/components/ui/badge'
import { DeadlineBadge } from './DeadlineBadge'
import { daysUntil, isOngoing } from '@/lib/format'
import { abstractStatus } from '@/lib/event/abstract-status'
import type { DirectoryEvent } from '@/lib/directory'

/**
 * Exactly ONE status badge per row.
 *
 * The audit's finding was that up to four badges fired at once and the row
 * stopped communicating anything. Priority, highest first:
 *   1. Sold out            — changes whether you can act at all
 *   2. Abstract deadline   — time-critical, and only inside 14 days
 *   3. Ongoing             — ranks below sold-out/deadline (per the W2 fix
 *                            request) but still above the two "useful, not
 *                            urgent" states below it
 *   4. On-demand expiry    — same urgency logic, different verb
 *   5. Abstracts open      — useful, not urgent
 *   6. Abstracts open on … — announced, not open yet
 *   7. nothing
 */
export function EventStatus({ event, className }: { event: DirectoryEvent; className?: string }) {
  if (event.isSoldOut) {
    return (
      <Badge variant="danger" className={className}>
        Sold out
      </Badge>
    )
  }

  const deadlineDays = daysUntil(event.abstractDeadline)
  if (event.abstractOpen && deadlineDays !== null && deadlineDays >= 0 && deadlineDays <= 14) {
    return <DeadlineBadge deadline={event.abstractDeadline} open className={className} />
  }

  if (!event.isOnDemand && isOngoing(event.startDate, event.endDate)) {
    return (
      <Badge variant="neutral" className={className}>
        Ongoing
      </Badge>
    )
  }

  if (event.isOnDemand) {
    const days = daysUntil(event.startDate) // for on-demand rows start_date is the access deadline
    if (days !== null && days >= 0 && days <= 30) {
      return (
        <Badge variant={days <= 7 ? 'warning' : 'neutral'} caps={false} className={className}>
          {days === 0 ? 'Access ends today' : `Access ends in ${days} days`}
        </Badge>
      )
    }
    return null
  }

  if (event.abstractOpen) {
    return <DeadlineBadge deadline={event.abstractDeadline} note={event.abstractDeadlineNote} open className={className} />
  }

  const abstracts = abstractStatus({
    open: false, deadline: event.abstractDeadline, note: event.abstractDeadlineNote,
    opens: event.abstractOpens, opensText: event.abstractOpensText,
  })
  if (abstracts.openingSoon) {
    return (
      <Badge variant="neutral" caps={false} className={className}>
        {event.abstractOpens ? `Abstracts: ${abstracts.opening?.replace(/^./, (c) => c.toLowerCase())}` : 'Abstracts opening soon'}
      </Badge>
    )
  }

  return null
}
