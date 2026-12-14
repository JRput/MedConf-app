'use client'

import { useId, useState } from 'react'
import { Info } from 'lucide-react'

/**
 * UX Brief E §2: "Your grade" marker on a fee row whose ticket matches the signed-in user's grade.
 * The explanation ("Matched because the ticket says “Trainee”.") is a toggletip, not a hover-only tooltip:
 * the badge is a real button (keyboard + touch), it toggles a visible line under the label, Escape closes it,
 * and mouse users also get the text as the button's title. The hit area is padded to 44 px tall (site tap-target rule).
 */
export function YourGradeBadge({ reason }: { reason: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        title={reason}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') setOpen(false)
        }}
        className="relative inline-flex min-h-6 items-center gap-1 rounded-sm after:absolute after:-inset-x-1 after:-inset-y-2.5 after:content-[''] border border-brand-border bg-surface px-1.5 py-0.5 type-caption font-medium text-brand-text hover:bg-brand-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        Your grade
        <Info className="size-3" aria-hidden />
        <span className="sr-only"> — why?</span>
      </button>
      <span id={id} role="note" hidden={!open} className="type-caption font-normal text-fg-muted">
        {reason}
      </span>
    </span>
  )
}
