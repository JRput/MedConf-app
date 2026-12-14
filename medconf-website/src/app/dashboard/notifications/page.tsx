// src/app/dashboard/notifications/page.tsx
'use client'

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { AlertCircle, Check, ChevronLeft, Clock, Info, Loader2, MessageSquareText, ShieldCheck, Sparkles } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import type { NotificationItem } from '@/lib/types'
import { AccountContainer, AccountPageHeader, AccountEmptyState } from '@/components/account/AccountPageHeader'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { notificationHref, notificationSectionHref, notificationSectionTitle, parseNotificationSections } from '@/lib/notifications'
import { displayTitle, fetchLiveEvents, filterLiveNotifications, referencedConferenceIds, type DisplayNotification, type LiveEvent } from '@/lib/notifications/live-filter'

const MAX_LINKED_EVENTS = 5

export default function NotificationsPage() {
  const { user } = useAuth()
  const supabase = createSupabaseClient()
  const [items, setItems] = useState<DisplayNotification[]>([])
  const [liveEvents, setLiveEvents] = useState<Map<number, LiveEvent>>(new Map())
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(false)
  const [filter, setFilter] = useState<'all' | 'unread'>('all')

  useEffect(() => {
    if (!user) return
    const load = async () => {
      const { data, error } = await supabase
        .from('notifications')
        .select('*')
        .eq('user_id', user.id)
        .order('created_at', { ascending: false })
        .limit(200)
      if (error || !data) {
        setLoadError(true)
        setLoading(false)
        return
      }
      const rows = data as NotificationItem[]
      // One query for every event the alerts advertise. If it fails, show the rows as stored rather than hide them.
      const ids = referencedConferenceIds(rows)
      const live = ids.length > 0 ? await fetchLiveEvents(supabase, ids) : new Map<number, LiveEvent>()
      setItems(live ? filterLiveNotifications(rows, new Set(live.keys())) : rows)
      setLiveEvents(live ?? new Map())
      setLoading(false)
    }
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const unreadCount = items.filter((n) => !n.read_at).length
  const visible = useMemo(() => (filter === 'unread' ? items.filter((n) => !n.read_at) : items), [items, filter])

  const markAsRead = async (id: string) => {
    if (!user) return
    await supabase.from('notifications').update({ read_at: new Date().toISOString() }).eq('id', id).eq('user_id', user.id)
    setItems((prev) => prev.map((n) => (n.id === id ? { ...n, read_at: new Date().toISOString() } : n)))
  }

  const markAllRead = async () => {
    if (!user || unreadCount === 0) return
    const now = new Date().toISOString()
    await supabase.from('notifications').update({ read_at: now }).eq('user_id', user.id).is('read_at', null)
    setItems((prev) => prev.map((n) => (n.read_at ? n : { ...n, read_at: now })))
  }

  if (loading) {
    return (
      <AccountContainer className="flex items-center justify-center">
        <Loader2 className="size-6 animate-spin text-fg-subtle" />
      </AccountContainer>
    )
  }

  return (
    <AccountContainer className="max-w-[720px]">
      <Link href="/dashboard" className="mb-6 inline-flex min-h-11 items-center gap-1.5 lg:min-h-0 type-small text-fg-muted hover:text-fg">
        <ChevronLeft className="size-4" />
        Back to dashboard
      </Link>

      <AccountPageHeader
        title="Notifications"
        subtitle={items.length === 0 ? 'You have no notifications yet.' : `${unreadCount} unread of ${items.length}`}
      />

      {loadError ? (
        <AccountEmptyState
          title="Notifications could not be loaded"
          description="Please refresh the page. If it keeps happening, try again later."
        />
      ) : items.length === 0 ? (
        <AccountEmptyState
          title="No notifications yet"
          description="Save events you care about and you'll see reminders and specialty alerts here."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
            <div className="flex gap-1">
              <FilterTab label={`All (${items.length})`} active={filter === 'all'} onClick={() => setFilter('all')} />
              <FilterTab label={`Unread (${unreadCount})`} active={filter === 'unread'} onClick={() => setFilter('unread')} />
            </div>
            {unreadCount > 0 && (
              <Button variant="ghost" size="sm" className="max-lg:h-11" onClick={markAllRead}>
                <Check className="size-3.5" />
                Mark all as read
              </Button>
            )}
          </div>

          <div>
            {visible.length === 0 ? (
              <p className="py-10 text-center type-small text-fg-muted">
                {filter === 'unread' ? 'No unread notifications' : 'No notifications match'}
              </p>
            ) : (
              visible.map((n) => <Row key={n.id} item={n} liveEvents={liveEvents} onClick={() => markAsRead(n.id)} />)
            )}
          </div>
        </div>
      )}
    </AccountContainer>
  )
}

function FilterTab({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        'min-h-11 rounded-md px-2.5 py-1.5 text-[0.8125rem] font-medium transition-colors duration-150 lg:min-h-0',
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

function Row({ item, liveEvents, onClick }: { item: DisplayNotification; liveEvents: Map<number, LiveEvent>; onClick: () => void }) {
  const unread = !item.read_at
  const style = TYPE_STYLE[item.type] ?? TYPE_STYLE.system
  const Icon = style.icon
  const href = notificationHref(item)
  const named = (item.liveConferenceIds ?? []).map((id) => liveEvents.get(id)).filter((e): e is LiveEvent => !!e)
  const shown = named.slice(0, MAX_LINKED_EVENTS)
  const more = (item.liveConferenceIds?.length ?? 0) - shown.length
  // Batched new-events alert (UX Brief E §3): one link per section (specialty / societies / saved search).
  const sections = item.type === 'new_in_specialty' ? parseNotificationSections(item.sections) : []

  return (
    <div
      className={cn(
        'relative flex gap-3.5 border-b border-border-subtle px-4 py-3.5 last:border-b-0',
        'transition-colors duration-150 hover:bg-surface-hover',
        unread && 'bg-brand-subtle'
      )}
    >
      <Icon className={cn('mt-0.5 size-[18px] shrink-0', unread ? style.color : 'text-fg-subtle')} aria-hidden />
      <div className="min-w-0 flex-1">
        <Link href={href} onClick={onClick} className="block rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-lg:after:absolute max-lg:after:inset-0 max-lg:after:content-['']">
          <p className={cn('text-[0.875rem] leading-snug', unread ? 'font-medium text-fg-strong' : 'text-fg')}>{displayTitle(item)}</p>
        </Link>
        {sections.length > 1 && (
          <ul className="mt-1 space-y-0.5" aria-label="Sections">
            {sections.map((sec, i) => (
              <li key={`${sec.kind}-${i}`} className="type-small text-fg-muted">
                <Link
                  href={notificationSectionHref(sec)}
                  onClick={onClick}
                  className="inline-flex min-h-11 items-center font-medium text-brand-text underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none max-lg:relative max-lg:z-10 lg:min-h-0"
                >
                  {notificationSectionTitle(sec)}
                </Link>
                <span className="text-fg-subtle"> · {sec.count} new</span>
              </li>
            ))}
          </ul>
        )}
        {shown.length > 0 ? (
          <p className="mt-0.5 type-small text-fg-muted">
            {shown.map((e, i) => (
              <span key={e.id}>
                {i > 0 && ', '}
                <Link href={`/conferences/${e.id}`} onClick={onClick} className="max-lg:relative max-lg:z-10 underline-offset-2 hover:text-fg hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                  {e.conference_name}
                </Link>
              </span>
            ))}
            {more > 0 && ` + ${more} more`}
          </p>
        ) : (
          item.body && <p className="mt-0.5 type-small whitespace-pre-line text-fg-muted">{item.body}</p>
        )}
        <p className="mt-1 type-caption text-fg-subtle">{absoluteTime(item.created_at)}</p>
      </div>
      {unread && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-brand" aria-label="Unread" />}
    </div>
  )
}

function absoluteTime(iso: string): string {
  return new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
