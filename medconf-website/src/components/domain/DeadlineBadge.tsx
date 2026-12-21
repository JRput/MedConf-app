import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { daysUntil } from '@/lib/format'
import { closedPill, deadlinePill } from '@/lib/event/abstract-status'

/**
 * Abstract-submission urgency — the one status signal allowed to shout.
 *
 * Urgency bands (calendar days, not hours — the source data is day-precision):
 *   0–3   danger   "closes in 2 days"
 *   4–14  warning  "closes in 11 days"
 *   15+   neutral  "abstracts open"   (a date three months out is not urgent;
 *                                      showing it in amber trains people to
 *                                      ignore amber)
 *   past  nothing, unless `showClosed`
 *
 * Wording and bands come from lib/event/abstract-status (one source for every surface).
 * `open` is whether the call is confirmed open: `false` never produces an open pill, and the
 * note-only "Abstracts open" pill needs `open` to be explicitly `true`. `open` left undefined
 * means "unknown" for a dated call (urgency pill, as before) and is never enough for a note.
 *
 * Long status text, so the mono chip keeps sentence case (`caps={false}`, see ui/badge.tsx).
 *
 * `note` covers the curator case where submissions are confirmed open but the
 * organiser has published no date.
 */
export function DeadlineBadge({
  deadline,
  note,
  label = 'Abstracts',
  showClosed = false,
  open,
  className,
}: {
  deadline: string | null
  note?: string | null
  label?: string
  showClosed?: boolean
  open?: boolean
  className?: string
}) {
  const days = daysUntil(deadline)

  if (days === null) {
    if (!note || open !== true) return null
    return (
      <Badge variant="info" caps={false} className={className}>
        {label} open
      </Badge>
    )
  }

  if (days < 0) {
    if (!showClosed) return null
    const p = closedPill(label)
    return (
      <Badge variant={p.variant} caps={false} className={cn('line-through decoration-1', className)}>
        {p.text}
      </Badge>
    )
  }

  if (open === false) return null
  const pill = deadlinePill(days, label)
  return (
    <Badge variant={pill.variant} caps={false} className={className}>
      {pill.text}
    </Badge>
  )
}
