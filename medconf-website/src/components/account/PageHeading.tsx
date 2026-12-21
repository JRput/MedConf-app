import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/**
 * The one page heading every working page shares (/saved, /cpd, /calendar, /societies, /settings, /submit,
 * /dashboard, /dashboard/notifications, /dashboard/contributions, admin): a poster title (type-poster, Barlow
 * Condensed uppercase, as the homepage section titles) with an optional small uppercase mono suffix beside it
 * ("SAVED EVENTS  12 EVENTS"), an optional one-line description and an actions slot on the right. No reveal motion
 * (these pages are used every day). Server-safe: the suffix may be a client node such as `CountSuffix`.
 * Merged from the former PageHeading + AccountPageHeader (ticket S1).
 */
export function PageHeading({
  title,
  suffix,
  subtitle,
  action,
  className,
}: {
  title: string
  suffix?: ReactNode
  subtitle?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('mb-6 flex flex-wrap items-start justify-between gap-x-4 gap-y-3 sm:mb-8', className)}>
      <div className="min-w-0">
        <h1 className="type-poster text-fg-strong">
          <span>{title}</span>
          {suffix ? (
            <span className="type-mono-label ml-3 inline-block align-[0.45em] leading-tight font-medium tracking-[0.06em] text-fg-subtle">
              {suffix}
            </span>
          ) : null}
        </h1>
        {subtitle && <p className="mt-2 type-body text-fg-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}
