import { ArrowUpRight } from 'lucide-react'

export const NO_SUMMARY_TEXT = "The organiser hasn't published a summary"

/** True when a description is missing, empty or whitespace-only. */
export function isBlankDescription(description: string | null | undefined): boolean {
  return !description || description.trim() === ''
}

/** First usable organiser-side URL: organiser, else booking, else source page. */
export function summaryLinkUrl(c: { organiser_url?: string | null; booking_url?: string | null; source_url?: string | null }): string | null {
  return c.organiser_url || c.booking_url || c.source_url || null
}

/** Shown in place of "About this event" when the event has no description. */
export function NoSummary({ href }: { href?: string | null }) {
  return (
    <p className="type-small text-fg-muted">
      {NO_SUMMARY_TEXT}
      {href ? (
        <>
          {' — '}
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-medium text-brand-text hover:underline"
          >
            see the organiser&apos;s site
            <ArrowUpRight className="size-3.5" aria-hidden />
          </a>
        </>
      ) : null}
    </p>
  )
}
