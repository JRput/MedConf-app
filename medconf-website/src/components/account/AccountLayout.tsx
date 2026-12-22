import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Shared max-width/padding wrapper for the account surfaces. Page titles: `PageHeading`. */
export function AccountContainer({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('mx-auto max-w-[1180px] px-4 py-8 sm:px-6', className)}>{children}</div>
}

/** A titled block of rows/cards within an account page — section title + optional "see all" link slot. */
export function AccountSection({
  title,
  action,
  children,
  className,
}: {
  title: string
  action?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={className}>
      <div className="mb-3 flex items-end justify-between gap-3">
        <h2 className="type-heading text-fg-strong">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

/** Quiet empty-state block reused across dashboard/saved sections. */
export function AccountEmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-border bg-surface-muted px-6 py-8 text-center">
      <p className="type-heading text-fg">{title}</p>
      <p className="mt-1.5 type-small text-fg-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
