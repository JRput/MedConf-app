'use client'

import { SITE_NAME } from '@/lib/site'
import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { Bookmark, CalendarRange, Compass } from 'lucide-react'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'
import { addMonths, eventsInMonth, monthLabel, todayIso, toIso } from '@/lib/calendar'
import { downloadIcsFeed, icsFeedCount } from '@/lib/ics'
import type { DirectoryEvent } from '@/lib/directory'
import { useSavedConferences } from '@/hooks/useSavedConferences'
import { EmptyState } from '@/components/feedback/EmptyState'
import { FadeSwap } from '@/components/dashboard/FadeSwap'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { CalendarHeader } from './CalendarHeader'
import { CalendarLegend } from './CalendarLegend'
import { MonthGrid } from './MonthGrid'
import { AgendaView } from './AgendaView'
import { WeekStrip } from './WeekStrip'
import { EventPanelHost } from './EventPanel'
import { SubscribePanel } from './SubscribePanel'
import { SM_QUERY, useMediaQuery } from './useMediaQuery'
import { calendarUrl, parseCalendarUrl, type CalendarView } from './view'
import { useLocale } from './useLocale'

/**
 * /calendar — the signed-in user's saved events, on a month grid or as an
 * agenda.
 *
 * There is no "add to calendar" concept inside the product: saving an event
 * anywhere (a directory row, the detail page, the homepage) is what puts it
 * here. So this page owns no writes except the unsave in the side panel, and
 * reads through the same `useSavedConferences` hook /saved and /dashboard
 * use — one source of truth for what "saved" means.
 */
export function CalendarClient() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const locale = useLocale()
  const { events, loading, toggleSave, savedIds } = useSavedConferences()

  const { view, year, month } = useMemo(
    () => parseCalendarUrl(new URLSearchParams(searchParams.toString())),
    [searchParams]
  )

  // The panel needs to know HOW it was opened: from a chip (the event leads)
  // or from a deadline marker (the deadline leads). Carrying that alongside
  // the event is simpler than a second piece of state that could drift out of
  // sync with it.
  const [selected, setSelected] = useState<{ event: DirectoryEvent; viaDeadline: boolean } | null>(null)
  const selectEvent = useCallback((event: DirectoryEvent) => setSelected({ event, viaDeadline: false }), [])
  const selectDeadline = useCallback((event: DirectoryEvent) => setSelected({ event, viaDeadline: true }), [])
  // Phones get the week strip by default; this is the opt-in to the real grid.
  const [gridOnPhone, setGridOnPhone] = useState(false)
  const [weekAnchor, setWeekAnchor] = useState(() => todayIso())
  const isWide = useMediaQuery(SM_QUERY)
  // Month slide: which month was just navigated TO, and in which direction. Only a mouse/touch step sets it, so a
  // keyboard step (arrows, T), the browser Back button and a first load all swap instantly (high-frequency / not a "move").
  const [slide, setSlide] = useState<{ target: string; dir: 'next' | 'prev' } | null>(null)

  const navigate = useCallback(
    (next: { view?: CalendarView; year?: number; month?: number }) => {
      // `push`, not `replace`, so browser back steps through the months and
      // views the user actually visited — the brief's deep-link requirement.
      router.push(calendarUrl({ view, year, month, ...next }), { scroll: false })
    },
    [router, view, year, month]
  )

  const goMonth = useCallback(
    (delta: number, viaKeyboard = false) => {
      const next = addMonths(year, month, delta)
      setSlide(viaKeyboard ? null : { target: `${next.year}-${next.month}`, dir: delta > 0 ? 'next' : 'prev' })
      navigate({ view: 'month', ...next })
      // Keep the phone strip in step with the month being paged.
      setWeekAnchor(toIso(next.year, next.month, 1))
    },
    [navigate, year, month]
  )

  const goToday = useCallback((viaKeyboard = false) => {
    const today = todayIso()
    const ty = Number(today.slice(0, 4))
    const tm = Number(today.slice(5, 7))
    setSlide(viaKeyboard || (ty === year && tm === month) ? null : { target: `${ty}-${tm}`, dir: ty * 12 + tm > year * 12 + month ? 'next' : 'prev' })
    navigate({ view: 'month', year: Number(today.slice(0, 4)), month: Number(today.slice(5, 7)) })
    setWeekAnchor(today)
  }, [navigate, year, month])

  // Keyboard: ← / → months, T today, Esc closes the panel.
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const target = e.target as HTMLElement | null
      // Never steal a keystroke from a field, or from a dialog that has its
      // own Esc handling.
      if (target?.closest('input, textarea, select, [contenteditable="true"], [role="dialog"]')) return

      if (e.key === 'Escape') {
        if (selected) {
          e.preventDefault()
          setSelected(null)
        }
        return
      }
      if (view !== 'month') return
      if (e.key === 'ArrowLeft') {
        e.preventDefault()
        goMonth(-1, true)
      } else if (e.key === 'ArrowRight') {
        e.preventDefault()
        goMonth(1, true)
      } else if (e.key === 't' || e.key === 'T') {
        e.preventDefault()
        goToday(true)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [goMonth, goToday, selected, view])

  const monthCount = useMemo(() => eventsInMonth(events, year, month).length, [events, year, month])

  /**
   * Unsave from the side panel. `toggleSave` flips the shared saved set, so the event vanishes from the grid, /saved and
   * the dashboard at once, and useSaved shows the one "Undo" toast (re-saves through the same call).
   */
  const handleUnsave = useCallback(
    (event: DirectoryEvent) => {
      setSelected(null)
      toggleSave(event.id)
    },
    [toggleSave]
  )

  const handleExportAll = useCallback(() => {
    const count = icsFeedCount(events)
    if (count === 0) {
      toast.error('Nothing to export yet', { description: 'Save some dated events first.' })
      return
    }
    downloadIcsFeed(events)
    toast.success(`Exported ${count} event${count === 1 ? '' : 's'}`, {
      description: 'Open the .ics file to import them into your calendar.',
    })
  }, [events])

  if (loading) {
    return (
      <FadeSwap loading>
        <div className="mx-auto max-w-[1320px] px-4 py-8 sm:px-6">
          <Skeleton className="h-9 w-56" />
          <Skeleton className="mt-3 h-4 w-40" />
          <Skeleton className="mt-6 h-[28rem] w-full rounded-lg" />
        </div>
      </FadeSwap>
    )
  }

  // Nothing saved at all — a different problem from "nothing in this month",
  // and it deserves a route out rather than an empty grid.
  if (events.length === 0) {
    return (
      <FadeSwap loading={false}>
        <div className="mx-auto max-w-[760px] px-4 py-12 sm:px-6">
          <EmptyState
            art="calendar"
            caption="Calendar empty"
            title="Your calendar is empty"
            description={`Save an event anywhere on ${SITE_NAME} and it lands here. Multi-day congresses show as bars across the month, and abstract deadlines get their own marker.`}
            action={
              <Button asChild>
                <Link href="/conferences">
                  <Bookmark className="size-4" aria-hidden />
                  Browse the directory
                </Link>
              </Button>
            }
            secondaryAction={
              <Button variant="outline" asChild>
                <Link href="/dashboard">
                  <Compass className="size-4" aria-hidden />
                  This month in your specialty
                </Link>
              </Button>
            }
          />
          <SubscribePanel />
        </div>
      </FadeSwap>
    )
  }

  const showWeekStrip = view === 'month' && !isWide && !gridOnPhone

  const monthKey = `${year}-${month}`
  const slideClass =
    slide?.target === monthKey
      ? cn(
          'animate-in fade-in-0 duration-200 ease-(--ease-out) motion-reduce:slide-in-from-left-0',
          slide.dir === 'next' ? 'slide-in-from-right-3' : 'slide-in-from-left-3'
        )
      : undefined

  return (
    <FadeSwap loading={false}>
    <div className="mx-auto max-w-[1320px] px-4 py-8 sm:px-6">
      <CalendarHeader
        year={year}
        month={month}
        view={view}
        monthCount={monthCount}
        totalCount={events.length}
        showGridOnPhone={gridOnPhone}
        onToggleGridOnPhone={() => setGridOnPhone((v) => !v)}
        // A click with detail 0 is a keyboard activation (Enter / Space): it must not slide the month.
        onPrev={(viaKeyboard) => goMonth(-1, viaKeyboard)}
        onNext={(viaKeyboard) => goMonth(1, viaKeyboard)}
        onToday={(viaKeyboard) => goToday(viaKeyboard)}
        onViewChange={(next) => navigate({ view: next })}
        onExportAll={handleExportAll}
      />

      <div className="flex gap-6">
        <div className="min-w-0 flex-1">
          {view === 'agenda' ? (
            <AgendaView
              events={events}
              savedIds={savedIds}
              onToggleSave={(id) => toggleSave(id)}
              emptyState={
                <EmptyState
                  art="list"
                  caption="Nothing upcoming"
                  title="Nothing upcoming"
                  description="Every event you have saved has already finished. Browse the directory to find the next one."
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link href="/conferences">Browse the directory</Link>
                    </Button>
                  }
                />
              }
            />
          ) : showWeekStrip ? (
            <WeekStrip
              anchor={weekAnchor}
              events={events}
              savedIds={savedIds}
              onToggleSave={(id) => toggleSave(id)}
              onAnchorChange={setWeekAnchor}
            />
          ) : (
            <div
              key={monthKey}
              className={slideClass}
              // Clear the slide once it has played, so Back / returning to this month never replays it.
              onAnimationEnd={(e) => {
                if (e.target === e.currentTarget) setSlide(null)
              }}
            >
              <MonthGrid
                year={year}
                month={month}
                events={events}
                selectedId={selected?.event.id ?? null}
                onSelect={selectEvent}
                onSelectDeadline={selectDeadline}
                maxLanes={3}
              />
              {monthCount === 0 && (
                <p className="mt-3 text-center type-small text-fg-muted">
                  Nothing saved in {monthLabel(year, month, locale)}.{' '}
                  <button
                    type="button"
                    onClick={(e) => goMonth(1, e.detail === 0)}
                    className="font-medium text-brand-text hover-fine:hover:underline"
                  >
                    Try next month
                  </button>
                  .
                </p>
              )}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <CalendarLegend />
                <Link
                  href="/saved"
                  className="inline-flex items-center gap-1.5 type-small font-medium text-brand-text hover-fine:hover:underline"
                >
                  <CalendarRange className="size-4" aria-hidden />
                  All saved events
                </Link>
              </div>
            </div>
          )}
        </div>

        <EventPanelHost
          event={selected?.event ?? null}
          highlightDeadline={selected?.viaDeadline ?? false}
          onClose={() => setSelected(null)}
          onUnsave={handleUnsave}
        />
      </div>

      <SubscribePanel />
    </div>
    </FadeSwap>
  )
}
