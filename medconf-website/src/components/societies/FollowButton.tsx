'use client'

// Follow / Unfollow a society (UX Brief E §3). Signed in: a toggle backed by public.user_follows (shared store,
// hooks/useFollows.ts). Signed out: a link to sign in that brings the visitor back to this page. New events from a
// followed society join the daily in-app alert.

import Link from 'next/link'
import { Check, Loader2, Plus, RotateCw } from 'lucide-react'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'
import { signInHref } from '@/lib/auth/urls'
import { isFollowableSociety } from '@/lib/follows'
import { retryFollows, setFollowing, useFollows } from '@/hooks/useFollows'

export type FollowViewState = 'pending' | 'signed_out' | 'following' | 'not_following' | 'error'

const BASE =
  // `press`: scale(0.97) on :active, 160 ms --ease-out, motion-safe only (globals.css)
  'press relative z-10 inline-flex shrink-0 items-center justify-center rounded-md border font-medium whitespace-nowrap ' +
  'outline-none ' +
  'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg ' +
  'disabled:cursor-not-allowed disabled:opacity-60 ' +
  // 44px touch target on phones without changing the visual size
  "after:absolute after:top-1/2 after:left-1/2 after:h-11 after:w-full after:min-w-11 after:-translate-x-1/2 after:-translate-y-1/2 after:content-['']"
const LABEL = 'col-start-1 row-start-1 inline-flex items-center justify-center gap-1.5 transition-[opacity,filter] duration-200 ease-[var(--ease-out)]'
const SIZE = { sm: 'h-8 px-2.5 text-[0.8125rem]', xs: 'h-7 px-2 text-xs' } as const
const OFF = 'border-border bg-surface text-fg hover-fine:hover:bg-surface-hover hover-fine:hover:border-border-strong'
const ON = 'border-brand-border bg-brand-subtle text-brand-text hover-fine:hover:bg-brand-subtle-hover'

/** Presentational: no data access, so it renders the same in tests and on every page. */
export function FollowButtonView({
  state,
  name,
  busy = false,
  signInHref: href,
  onToggle,
  onRetry,
  size = 'sm',
  className,
}: {
  state: FollowViewState
  /** Society display name, for screen readers ("Follow Royal College of Physicians"). */
  name: string
  busy?: boolean
  signInHref?: string
  onToggle?: () => void
  onRetry?: () => void
  size?: keyof typeof SIZE
  className?: string
}) {
  const icon = size === 'xs' ? 'size-3.5' : 'size-4'
  if (state === 'signed_out') {
    return (
      <Link href={href ?? '/auth/login'} className={cn(BASE, 'gap-1.5', SIZE[size], OFF, className)} aria-label={`Sign in to follow ${name}`} data-testid="follow-signin">
        <Plus className={icon} aria-hidden />
        Follow
      </Link>
    )
  }
  if (state === 'error') {
    return (
      <button type="button" onClick={onRetry} className={cn(BASE, 'gap-1.5', SIZE[size], OFF, className)} aria-label={`Could not load whether you follow ${name}. Try again`} data-testid="follow-retry">
        <RotateCw className={icon} aria-hidden />
        Retry
      </button>
    )
  }
  const following = state === 'following'
  return (
    <button
      type="button"
      aria-pressed={state === 'pending' ? undefined : following}
      aria-label={`Follow ${name}`}
      aria-busy={busy || state === 'pending' || undefined}
      disabled={state === 'pending' || busy}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        onToggle?.()
      }}
      className={cn(BASE, SIZE[size], following ? ON : OFF, className)}
      data-testid="follow-toggle"
    >
      {/*
        "+ Follow" morphs to "✓ Following": both labels share one grid cell (so the button never changes width) and
        cross-fade with a 2 px blur, 200 ms, opacity + filter only. The inactive label is aria-hidden; the button's own
        aria-label names the action.
      */}
      <span className="inline-grid items-center justify-items-center">
        <span className={cn(LABEL, following && 'opacity-0 blur-[2px]')} aria-hidden={following}>
          {busy && !following ? <Loader2 className={cn(icon, 'animate-spin')} aria-hidden /> : <Plus className={icon} aria-hidden />}
          Follow
        </span>
        <span className={cn(LABEL, !following && 'opacity-0 blur-[2px]')} aria-hidden={!following}>
          {busy && following ? <Loader2 className={cn(icon, 'animate-spin')} aria-hidden /> : <Check className={icon} aria-hidden />}
          Following
        </span>
      </span>
    </button>
  )
}

export function FollowButton({
  code,
  name,
  next,
  size = 'sm',
  className,
}: {
  /** scraper_sources.society short code. */
  code: string
  name?: string
  /** Where a signed-out visitor returns after signing in (this page's path). */
  next: string
  size?: keyof typeof SIZE
  className?: string
}) {
  const s = useFollows()
  if (!isFollowableSociety(code)) return null
  const label = name ?? code

  const view: FollowViewState =
    s.status === 'signed_out'
      ? 'signed_out'
      : s.status === 'error'
        ? 'error'
        : s.status === 'ready'
          ? s.codes.has(code)
            ? 'following'
            : 'not_following'
          : 'pending'

  return (
    <FollowButtonView
      state={view}
      name={label}
      size={size}
      className={className}
      busy={s.pending.has(code)}
      signInHref={signInHref(next)}
      onRetry={retryFollows}
      onToggle={async () => {
        const follow = !s.codes.has(code)
        const err = await setFollowing(code, follow)
        if (err) toast.error(err)
        else toast.success(follow ? `Following ${label}. New events will appear in your alerts.` : `You no longer follow ${label}.`)
      }}
    />
  )
}
