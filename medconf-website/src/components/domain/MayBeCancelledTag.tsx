import { Badge } from '@/components/ui/badge'
import { MAY_BE_CANCELLED_TAG } from '@/lib/cancel-notice'

/**
 * "May be cancelled" — the small row/card tag for an event whose own page carries a cancellation notice
 * (directory_events.may_be_cancelled, D3-T2). Renders nothing otherwise (including when the view column is
 * absent), so callers can drop it in unconditionally.
 */
export function MayBeCancelledTag({ show, className }: { show?: boolean | null; className?: string }) {
  if (show !== true) return null
  return (
    <Badge variant="warning" caps={false} className={className} data-testid="may-be-cancelled">
      {MAY_BE_CANCELLED_TAG}
    </Badge>
  )
}
