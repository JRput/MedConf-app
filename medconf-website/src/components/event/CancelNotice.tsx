// src/components/event/CancelNotice.tsx
//
// "This event may have been cancelled — check the organiser's site" (D3-T2, owner 2026-12-13). Shown near the
// event title while conferences.cancel_notice is set. Calm, not alarming: the warning tint used elsewhere for
// notes (role="note", never role="alert"), light + dark via the warn-* tokens. With `href` the action part links
// to the organiser's page; the anonymous teaser passes none (links are locked there).
// Server-safe: no hooks, no 'use client'.

import { CircleAlert } from 'lucide-react'
import { cn } from '@/lib/utils'
import { CANCEL_NOTICE_ACTION, CANCEL_NOTICE_LEAD } from '@/lib/cancel-notice'

export function CancelNotice({ href, className }: { href?: string | null; className?: string }) {
  return (
    <div
      role="note"
      data-testid="cancel-notice"
      className={cn('flex items-start gap-2 rounded-md border border-warn-border bg-warn-subtle px-3 py-2', className)}
    >
      <CircleAlert className="mt-0.5 size-4 shrink-0 text-warn-text" strokeWidth={2} aria-hidden />
      <p className="type-small font-medium text-warn-text">
        {CANCEL_NOTICE_LEAD} —{' '}
        {href ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:no-underline">
            {CANCEL_NOTICE_ACTION}
          </a>
        ) : (
          CANCEL_NOTICE_ACTION
        )}
      </p>
    </div>
  )
}
