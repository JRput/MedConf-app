'use client'

// Settings → Societies you follow (UX Brief E §3). Reads the shared follow store, so an Unfollow here is the same
// action as on /societies and the event pages.

import Link from 'next/link'
import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { societyInfo } from '@/lib/taxonomy/societies'
import { FollowButton } from '@/components/societies/FollowButton'
import { retryFollows, useFollows } from '@/hooks/useFollows'

export function FollowedSocietiesView({
  status,
  codes,
  onRetry,
}: {
  status: 'loading' | 'ready' | 'error'
  codes: string[]
  onRetry?: () => void
}) {
  return (
    <div className="space-y-3 rounded-lg border border-border bg-surface p-5">
      <p className="type-small text-fg-muted">New events from societies you follow appear in your daily alerts.</p>
      {status === 'loading' ? (
        <p className="flex items-center gap-2 type-small text-fg-muted" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden /> Loading the societies you follow…
        </p>
      ) : status === 'error' ? (
        <div className="flex flex-wrap items-center gap-3" role="alert">
          <p className="type-small text-danger-text">Could not load the societies you follow.</p>
          {onRetry && (
            <Button variant="outline" size="sm" className="h-11 sm:h-8" onClick={onRetry}>
              Try again
            </Button>
          )}
        </div>
      ) : codes.length === 0 ? (
        <p className="type-small text-fg-muted" data-testid="follows-empty">
          You do not follow any societies yet.{' '}
          <Link href="/societies" className="font-medium text-brand-text underline-offset-2 hover:underline">
            Browse societies
          </Link>
        </p>
      ) : (
        <ul>
          {codes.map((code) => {
            const info = societyInfo(code)
            return (
              <li key={code} className="flex items-center justify-between gap-3 border-b border-border-subtle py-2.5 first:pt-0 last:border-b-0 last:pb-0">
                <Link
                  href={`/societies/${encodeURIComponent(code)}`}
                  className="min-w-0 rounded-sm text-[0.9375rem] break-words text-fg underline-offset-2 outline-none hover:text-brand-text hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {info?.name ?? code}
                </Link>
                <FollowButton code={code} name={info?.name ?? code} next="/settings" size="xs" />
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

export function FollowedSocietiesSection() {
  const s = useFollows()
  const status = s.status === 'ready' ? 'ready' : s.status === 'error' ? 'error' : 'loading'
  // Sorted by display name; a just-unfollowed society disappears from this list at once.
  const codes = [...s.codes].sort((a, b) => (societyInfo(a)?.name ?? a).localeCompare(societyInfo(b)?.name ?? b))
  return <FollowedSocietiesView status={status} codes={codes} onRetry={retryFollows} />
}
