import { Tag } from 'lucide-react'
import { cn } from '@/lib/utils'
import { CHIP_TEXT } from '@/components/ui/badge'
import { earlyBirdRowLabel } from '@/lib/reminders/labels'

/**
 * "Early bird ends 12 Dec" — shown on event rows only when the earliest future
 * early-bird date (view column next_early_bird_deadline) is within 30 days.
 * Renders nothing otherwise, so callers can drop it in unconditionally.
 */
export function EarlyBirdLabel({ deadline, className }: { deadline?: string | null; className?: string }) {
  const label = earlyBirdRowLabel(deadline, new Date().toISOString().slice(0, 10))
  if (!label) return null
  return (
    // Chip-line text: the Badge voice in sentence case (CHIP_TEXT).
    <span className={cn('inline-flex shrink-0 items-center gap-1 whitespace-nowrap text-warn-text', CHIP_TEXT, className)}>
      <Tag className="size-3" strokeWidth={1.75} aria-hidden />
      {label}
    </span>
  )
}
