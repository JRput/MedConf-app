import { CircleCheck } from 'lucide-react'
import { checkedOnDate } from '@/lib/checked-on'
import type { Conference } from '@/lib/types'

/**
 * "Checked against the organiser's site on 7 Dec 2026" — from the last detail read. Renders nothing when
 * there is no read date or the last read failed (an old date must never look fresh).
 */
export function CheckedLine({ conference }: { conference: Pick<Conference, 'last_detail_at' | 'last_detail_outcome'> }) {
  const date = checkedOnDate(conference)
  if (!date) return null
  return (
    <p className="flex items-center gap-1.5 type-caption text-fg-subtle" data-testid="checked-line">
      <CircleCheck className="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
      Checked against the organiser&apos;s site on {date}
    </p>
  )
}

/** Small per-field caption ("Fees checked 5 Dec 2026"); nothing when `date` is null. */
export function FieldCheckedNote({ label, date }: { label: string; date: string | null }) {
  if (!date) return null
  return (
    <p className="type-caption text-fg-subtle" data-testid="field-checked">
      {label} checked {date}
    </p>
  )
}
