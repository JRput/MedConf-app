// src/components/auth/InkGate.tsx
//
// The "locked" look shared by the public pages' sign-in moments: the landing pages' "N more events" gate and
// sign-up card, and the event teaser's locked panel (ticket S3). An ink panel (`.band-ink`: near-black in both themes,
// every text/border token switched to the dark set) under an optional bracketed mono label, the same ink the
// homepage's closing bands use. Server-safe, no hooks. It only frames what it is given: it never receives a locked value.

import { cn } from '@/lib/utils'

export function InkGate({
  label,
  className,
  children,
  ...rest
}: React.ComponentProps<'div'> & {
  /** Mono label above the content, shown in brackets: "FREE ACCOUNT" renders as [ FREE ACCOUNT ]. */
  label?: string
}) {
  return (
    <div className={cn('band-ink rounded-2xl border border-border p-5 sm:p-6', className)} {...rest}>
      {label && <p className="chip-bracket mb-3">{label}</p>}
      {children}
    </div>
  )
}
