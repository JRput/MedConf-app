// src/components/auth/InkGate.tsx
//
// The "locked" look shared by the public pages' sign-in moments: the landing pages' "N more events" gate and
// sign-up card, and the event teaser's locked panel (ticket S3). An ink panel (`.band-ink`: near-black in both themes,
// every text/border token switched to the dark set) under an optional bracketed mono label, the same ink the
// homepage's closing bands use. In dark mode the ink sits close to the page (#0a0908 on #131211), so the panel takes the
// brand hairline there (same edge as the dashboard's Next-up card) to read as a panel in both themes. `!` because the
// unlayered `.dark .band-ink` band hairline (globals.css, for full-bleed bands) would otherwise win on top and bottom. Server-safe, no
// hooks. It only frames what it is given: it never receives a locked value.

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
    <div className={cn('band-ink rounded-2xl border border-border p-5 sm:p-6 dark:border-brand-border!', className)} {...rest}>
      {label && <p className="chip-bracket mb-3">{label}</p>}
      {children}
    </div>
  )
}
