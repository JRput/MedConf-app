'use client'

import Link from 'next/link'
import { BotOff } from 'lucide-react'
import { restrictionForEvent } from '@/lib/admin/restricted-sources'
import { cn } from '@/lib/utils'
import { useFlagStore } from './FlagIcon'

type Props = { sourceId: number | null | undefined; conferenceId: number; showLabel?: boolean; className?: string }

/**
 * Admin-only mark on events whose organiser does not allow automated readers (all or part of the site) or whose
 * site rules limit copying, also when we read it by the owner's decision. Links to
 * the reason on /admin/sources. Renders nothing for everyone else, and nothing on the server.
 */
export function NotScrapableIcon({ sourceId, conferenceId, showLabel = false, className }: Props) {
  const { isAdmin, restricted } = useFlagStore()
  if (isAdmin !== true) return null
  const entry = restrictionForEvent(sourceId, conferenceId)
  const read = sourceId == null ? undefined : restricted.get(sourceId)
  const reason = entry?.reason ?? read?.reason
  if (!reason) return null
  const label = entry && entry.scope !== 'whole' ? 'Partly not scrapable' : 'Not scrapable'
  return (
    <Link
      href="/admin/sources#not-allowed"
      prefetch={false}
      title={`${label}: ${reason}`}
      aria-label={`${label}: ${reason} See the list`}
      onClick={(e) => e.stopPropagation()}
      className={cn(
        'relative z-10 inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md text-warn-text',
        'transition-colors duration-150 hover:bg-surface-active',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none',
        showLabel ? 'w-fit px-1 type-caption' : 'w-8',
        className
      )}
    >
      <BotOff className="size-[17px]" strokeWidth={1.75} aria-hidden />
      {showLabel && <span>{label}</span>}
    </Link>
  )
}
