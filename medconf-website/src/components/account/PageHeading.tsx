import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/**
 * Page heading for the personal working pages (/calendar, /saved, /cpd, /dashboard/notifications): the display
 * title with a small uppercase mono suffix beside it ("Saved events  12 EVENTS"), an optional one-line subtitle and an
 * action on the right. Same pieces as the dashboard's `DashSection` heading at page size; no reveal motion (these
 * pages are used every day). Server-safe: the suffix may be a client node such as `CountSuffix`.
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
        <h1 className="type-h1 text-fg-strong">
          <span>{title}</span>
          {suffix ? (
            <span className="type-mono-label ml-3 inline-block align-[0.25em] leading-tight font-medium tracking-[0.06em] text-fg-subtle">
              {suffix}
            </span>
          ) : null}
        </h1>
        {subtitle && <p className="mt-1.5 type-body text-fg-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}
