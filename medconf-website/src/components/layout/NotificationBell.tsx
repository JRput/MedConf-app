// src/components/layout/NotificationBell.tsx
'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { AlertCircle, ArrowRight, Bell, Check, Clock, Info, MessageSquareText, ShieldCheck, Sparkles } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import type { NotificationItem } from '@/lib/types'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import { notificationHref } from '@/lib/notifications'
import { createLiveCache, displayTitle, fetchLiveEvents, filterLiveNotifications, referencedConferenceIds, type DisplayNotification, type LiveEvent } from '@/lib/notifications/live-filter'

const POLL_INTERVAL_MS = 60_000 // re-fetch unread count every minute
const RECENT_LIMIT = 6
const FETCH_LIMIT = 200 // newest rows pulled so dead-event alerts can be filtered out before counting
const MAX_LINKED_EVENTS = 3
const LIVE_CACHE_TTL_MS = POLL_INTERVAL_MS * 5 // an unchanged id set is not re-checked on every poll

export function NotificationBell() {
  const { user } = useAuth()
  const supabase = createSupabaseClient()
  const [items, setItems] = useState<DisplayNotification[]>([])
  const [liveEvents, setLiveEvents] = useState<Map<number, LiveEvent>>(new Map())
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState<'all' | 'unread'>('all')
  const liveCache = useRef(createLiveCache(LIVE_CACHE_TTL_MS))

  const loadRecent = async () => {
    if (!user) return
    const { data, error } = await supabase
      .from('notifications')
      .select('*')
      .eq('user_id', user.id)
      .order('created_at', { ascending: false })
      .limit(FETCH_LIMIT)
    if (error || !data) {
      setFailed(true)
      setLoaded(true)
      return
    }
    const rows = data as NotificationItem[]
    // One query for every event the alerts advertise. If it fails, show the rows as stored rather than hide them.
    const ids = referencedConferenceIds(rows)
    let live: Map<number, LiveEvent> | null = new Map<number, LiveEvent>()
    if (ids.length > 0) {
      live = liveCache.current.get(ids)
      if (!live) {
        live = await fetchLiveEvents(supabase, ids)
        if (live) liveCache.current.set(ids, live)
      }
    }
    const shown = live ? filterLiveNotifications(rows, new Set(live.keys())) : rows
    setItems(shown)
    setLiveEvents(live ?? new Map())
    setFailed(false)
    setLoaded(true)
  }

  useEffect(() => {
    if (!user) {
      liveCache.current.clear() // signed out: forget what was live for the previous account
      return
    }
    loadRecent()
    const id = setInterval(loadRecent, POLL_INTERVAL_MS)
    return () => clearInterval(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const total = items.length
  const unread = items.filter((n) => !n.read_at).length
  const recentAll = items.slice(0, RECENT_LIMIT)
  const recentUnread = items.filter((n) => !n.read_at).slice(0, RECENT_LIMIT)

  const markAsRead = async (id: string) => {
    if (!user) return
    const now = new Date().toISOString()
    await supabase.from('notifications').update({ read_at: now }).eq('id', id).eq('user_id', user.id)
    setItems((prev) => prev.map((n) => (n.id === id && !n.read_at ? { ...n, read_at: now } : n)))
  }

  const markAllRead = async () => {
    if (!user) return
    const now = new Date().toISOString()
    await supabase.from('notifications').update({ read_at: now }).eq('user_id', user.id).is('read_at', null)
    setItems((prev) => prev.map((n) => (n.read_at ? n : { ...n, read_at: now })))
  }

  if (!user) return null

  const visible = filter === 'unread' ? recentUnread : recentAll

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`Notifications${unread > 0 ? `, ${unread} unread` : ''}`}
          className={cn(
            'relative inline-flex size-11 shrink-0 items-center lg:size-9 justify-center rounded-md text-fg-muted',
            'press transition-colors duration-150 hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg',
            'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none'
          )}
        >
          <Bell className="size-[18px]" strokeWidth={1.75} aria-hidden />
          <UnreadBadge count={unread} loaded={loaded} />
        </button>
      </PopoverTrigger>

      <PopoverContent align="end" className="w-[min(360px,calc(100vw-1rem))] p-0" collisionPadding={8}>
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <span className="text-[0.875rem] font-semibold text-fg-strong">Notifications</span>
          {unread > 0 && (
            <Button variant="ghost" size="xs" onClick={markAllRead}>
              <Check className="size-3.5" />
              Mark all read
            </Button>
          )}
        </div>

        <div className="flex gap-1 border-b border-border px-3 pt-2 pb-1">
          <FilterTab label={`All (${total})`} active={filter === 'all'} onClick={() => setFilter('all')} />
          <FilterTab label={`Unread (${unread})`} active={filter === 'unread'} onClick={() => setFilter('unread')} />
        </div>

        <div className="max-h-[400px] overflow-y-auto">
          {!loaded ? (
            <p className="px-4 py-8 text-center type-small text-fg-muted">Loading notifications…</p>
          ) : failed ? (
            <p className="px-4 py-8 text-center type-small text-fg-muted">Notifications could not be loaded. Try again shortly.</p>
          ) : visible.length === 0 ? (
            <p className="px-4 py-8 text-center type-small text-fg-muted">
              {filter === 'unread' ? 'No unread notifications' : 'No notifications yet'}
            </p>
          ) : (
            visible.map((n) => (
              <NotificationRow
                key={n.id}
                item={n}
                liveEvents={liveEvents}
                onClick={() => {
                  markAsRead(n.id)
                  setOpen(false)
                }}
              />
            ))
          )}
        </div>

        <div className="border-t border-border px-4 py-2.5 text-center">
          <Link
            href="/dashboard/notifications"
            onClick={() => setOpen(false)}
            className="inline-flex items-center gap-1 type-small font-medium text-brand-text hover:underline"
          >
            View all notifications <ArrowRight className="size-3" />
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  )
}

/**
 * Unread count on the bell. Pops in (scale .9 -> 1, 160 ms) only when the count goes UP
 * after the first load; the first render and decreases stay still. The previous count is
 * kept with the "adjust state while rendering" pattern, so no effect is needed.
 */
function UnreadBadge({ count, loaded }: { count: number; loaded: boolean }) {
  const [seen, setSeen] = useState<number | null>(null)
  const [pops, setPops] = useState(0)
  if (loaded && seen !== count) {
    setSeen(count)
    if (seen !== null && count > seen) setPops((p) => p + 1)
  }
  if (count <= 0) return null
  return (
    <span
      key={pops}
      className={cn(
        'absolute top-1 right-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-danger px-1 text-[10px] leading-none font-bold text-destructive-foreground',
        pops > 0 && 'animate-in fade-in-0 zoom-in-[0.9] duration-[160ms] ease-[var(--ease-out)]'
      )}
    >
      {count > 9 ? '9+' : count}
    </span>
  )
}

function FilterTab({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        'min-h-11 rounded-md px-3 py-1 text-[0.75rem] sm:min-h-0 sm:px-2 font-medium transition-colors duration-150',
        active ? 'bg-surface-muted text-fg' : 'text-fg-muted hover:text-fg'
      )}
    >
      {label}
    </button>
  )
}

const TYPE_STYLE = {
  reminder: { icon: Clock, color: 'text-warn-text' },
  new_in_specialty: { icon: Sparkles, color: 'text-brand-text' },
  conference_change: { icon: AlertCircle, color: 'text-danger-text' },
  system: { icon: Info, color: 'text-fg-muted' },
  contribution_update: { icon: MessageSquareText, color: 'text-brand-text' },
  moderation: { icon: ShieldCheck, color: 'text-warn-text' },
  source_health: { icon: ShieldCheck, color: 'text-warn-text' },
} as const

function NotificationRow({ item, liveEvents, onClick }: { item: DisplayNotification; liveEvents: Map<number, LiveEvent>; onClick: () => void }) {
  const unread = !item.read_at
  const style = TYPE_STYLE[item.type] ?? TYPE_STYLE.system
  const Icon = style.icon
  const href = notificationHref(item)
  const named = (item.liveConferenceIds ?? []).map((id) => liveEvents.get(id)).filter((e): e is LiveEvent => !!e)
  const shown = named.slice(0, MAX_LINKED_EVENTS)
  const more = (item.liveConferenceIds?.length ?? 0) - shown.length

  return (
    <div
      className={cn(
        'flex gap-3 border-b border-border-subtle px-4 py-3 last:border-b-0',
        'transition-colors duration-150 hover:bg-surface-hover',
        unread && 'bg-brand-subtle'
      )}
    >
      <Icon className={cn('mt-0.5 size-[18px] shrink-0', unread ? style.color : 'text-fg-subtle')} aria-hidden />
      <div className="min-w-0 flex-1">
        <Link href={href} onClick={onClick} className="block rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
          <p className={cn('text-[0.8125rem] leading-snug', unread ? 'font-medium text-fg-strong' : 'text-fg')}>{displayTitle(item)}</p>
        </Link>
        {shown.length > 0 ? (
          <p className="mt-0.5 type-small text-fg-muted">
            {shown.map((e, i) => (
              <span key={e.id}>
                {i > 0 && ', '}
                <Link href={`/conferences/${e.id}`} onClick={onClick} className="underline-offset-2 hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                  {e.conference_name}
                </Link>
              </span>
            ))}
            {more > 0 && ` + ${more} more`}
          </p>
        ) : (
          item.body && <p className="mt-0.5 type-small whitespace-pre-line text-fg-muted">{item.body}</p>
        )}
        <p className="mt-1 type-caption text-fg-subtle">{relativeTime(item.created_at)}</p>
      </div>
      {unread && <span className="mt-2 size-2 shrink-0 rounded-full bg-brand" aria-label="Unread" />}
    </div>
  )
}

function relativeTime(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const m = Math.floor(diff / 60_000)
  if (m < 1) return 'Just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  const d = Math.floor(h / 24)
  if (d < 7) return `${d}d ago`
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}
