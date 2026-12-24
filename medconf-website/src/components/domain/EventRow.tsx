'use client'

import * as React from 'react'
import Link from 'next/link'
import { ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'
import { locationLine, type DirectoryEvent } from '@/lib/directory'
import { isNewEvent } from '@/lib/directory-display'
import { isOngoing } from '@/lib/format'
import { undatedLabel } from '@/lib/courses/schedule'
import { Badge } from '@/components/ui/badge'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import { DateBlock } from './DateBlock'
import { EventTypeBadge } from './EventTypeBadge'
import { FormatBadge } from './FormatBadge'
import { EventPrice } from './EventPrice'
import { CpdLabel } from './CpdLabel'
import { SocietyChip } from './SocietyChip'
import { EventStatus } from './EventStatus'
import { SaveToggle } from './SaveToggle'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { NotScrapableIcon } from '@/components/admin/NotScrapableIcon'
import { EarlyBirdLabel } from './EarlyBirdLabel'
import { HeadlineLine } from './HeadlineLine'
import { MayBeCancelledTag } from './MayBeCancelledTag'

/**
 * Kinetic D2: the directory's opt-in "expand in place" mode for EventRow / EventCardCompact. Without it both
 * components render exactly as before (the whole surface is one link to the event page), which is what the
 * dashboard, /saved and the calendar keep.
 *
 *   open      this row is the expanded one (the directory keeps the id in `?open=`)
 *   instant   the last toggle came from the keyboard or reduced motion is on: no height / fade / chevron motion
 *   onToggle  asks for the new state; `instant` says how it was asked (keyboard activation = no animation)
 *   summary   what the expanded area shows (components/directory/EventSummaryCard)
 */
export interface RowExpandable {
  open: boolean
  instant?: boolean
  onToggle: (next: boolean, how: { instant: boolean }) => void
  summary: React.ReactNode
}

/** Elements that keep their own click inside an expandable row (the Save toggle, links, any other control). */
const OWN_CLICK_SELECTOR = 'a,button,input,select,textarea,label,summary,[role="button"],[role="link"],[data-row-ignore]'

/**
 * True when a click on `target` inside `row` should expand or collapse the row: anywhere except a link or a control.
 * Pure so it is unit-tested without a DOM (anything with `closest` and `contains` works).
 */
export function isRowToggleClick(
  target: { closest: (selector: string) => unknown } | null,
  row: { contains: (other: never) => boolean }
): boolean {
  if (!target) return false
  const own = target.closest(OWN_CLICK_SELECTOR)
  return !(own && row.contains(own as never))
}

/** Pixels kept clear under the sticky navbar when an opened row is scrolled into view. */
const HEADER_ROOM = 88
/** Matches the open transition (220 ms) plus a frame, so the row is measured at its full height. */
const REVEAL_AFTER_MS = 240

/**
 * After a row opens: when its bottom would sit below the fold, scroll down just enough to show it (never further than
 * keeps its top under the navbar, so a tall card never pushes its own title off screen). Hidden copies (the row/card
 * pair the list renders for two container widths) are skipped.
 */
export function revealIfBelowFold(el: HTMLElement | null, instant: boolean) {
  if (!el || el.getClientRects().length === 0) return
  const rect = el.getBoundingClientRect()
  const overflow = rect.bottom - (window.innerHeight - 16)
  if (overflow <= 0) return
  const delta = Math.min(overflow, rect.top - HEADER_ROOM)
  if (delta <= 0) return
  stopSmoothScroll()
  window.scrollBy({ top: delta, behavior: instant ? 'auto' : 'smooth' })
}

/**
 * Shared behaviour of an expandable row/card: the whole-surface click (pointer convenience only), Cmd/Ctrl/middle
 * click opening the event page in a new tab as the old whole-row link did, Escape to close (focus back on the
 * chevron), and the gentle scroll after a pointer or keyboard open.
 */
export function useRowExpand(
  expandable: RowExpandable | undefined,
  href: string,
  rootRef: React.RefObject<HTMLElement | null>,
  chevronRef: React.RefObject<HTMLButtonElement | null>,
  /** the list's order reveals the visitor's area (Nearest): a new-tab open sends no Referer */
  privateLink = false
) {
  const features = privateLink ? 'noopener,noreferrer' : 'noopener'
  const revealPending = React.useRef<{ instant: boolean } | null>(null)
  const open = !!expandable?.open

  React.useEffect(() => {
    const pending = revealPending.current
    if (!open || !pending) return
    revealPending.current = null
    const t = window.setTimeout(() => revealIfBelowFold(rootRef.current, pending.instant), pending.instant ? 0 : REVEAL_AFTER_MS)
    return () => window.clearTimeout(t)
  }, [open, rootRef])

  if (!expandable) return null

  const toggle = (next: boolean, instant: boolean) => {
    if (next) revealPending.current = { instant }
    expandable.onToggle(next, { instant })
  }

  return {
    onChevronClick: (e: React.MouseEvent) => {
      e.stopPropagation()
      // detail 0 = activated from the keyboard (Enter / Space): no animation for keyboard actions.
      toggle(!open, e.detail === 0)
    },
    onSurfaceClick: (e: React.MouseEvent<HTMLElement>) => {
      if (!isRowToggleClick(e.target as Element, e.currentTarget)) return
      if (e.metaKey || e.ctrlKey) {
        window.open(href, '_blank', features)
        return
      }
      // A drag that selected text is a copy, not a click.
      if (window.getSelection()?.toString()) return
      toggle(!open, false)
    },
    onSurfaceAuxClick: (e: React.MouseEvent<HTMLElement>) => {
      if (e.button !== 1 || !isRowToggleClick(e.target as Element, e.currentTarget)) return
      window.open(href, '_blank', features)
    },
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key !== 'Escape' || !open) return
      e.preventDefault()
      e.stopPropagation()
      toggle(false, true)
      chevronRef.current?.focus()
    },
  }
}

/** The chevron at the right edge: the keyboard and screen-reader entry to the summary (44 px hit area). */
export function ExpandChevron({
  open,
  instant,
  controls,
  name,
  onClick,
  buttonRef,
  className,
}: {
  open: boolean
  instant?: boolean
  controls: string
  name: string
  onClick: (e: React.MouseEvent) => void
  buttonRef: React.Ref<HTMLButtonElement>
  className?: string
}) {
  return (
    <button
      ref={buttonRef}
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      aria-label={`Show summary of ${name}`}
      onClick={onClick}
      className={cn(
        'press relative inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-md',
        'text-fg-subtle transition-colors duration-150',
        'hover-fine:hover:bg-surface-active hover-fine:hover:text-fg',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none',
        'after:absolute after:top-1/2 after:left-1/2 after:size-11 after:-translate-x-1/2 after:-translate-y-1/2 after:content-[""]',
        open && 'text-fg',
        className
      )}
    >
      <ChevronDown
        className={cn(
          'size-[18px] transition-transform duration-[220ms] ease-(--ease-out) motion-reduce:transition-none',
          instant && 'transition-none',
          open && 'rotate-180'
        )}
        strokeWidth={1.75}
        aria-hidden
      />
    </button>
  )
}

/**
 * The id of the ExpandPanel around the content. The directory renders each event twice (EventRow and
 * EventCardCompact, one hidden by a container query), so the same summary can be mounted twice at once: content
 * prefixes its own ids with this to keep every id on the page unique.
 */
export const ExpandPanelIdContext = React.createContext<string | null>(null)

/** The expand-panel ids of an event's row and card forms (see EventRow / EventCardCompact). */
export const expandPanelIds = (eventId: number) => [`ev-row-summary-${eventId}`, `ev-card-summary-${eventId}`]

/** The one of an event's two expand panels that is actually rendered (the other is display:none), or null. */
export function visibleExpandPanel(eventId: number): HTMLElement | null {
  for (const id of expandPanelIds(eventId)) {
    const el = document.getElementById(id)
    if (el && el.getClientRects().length > 0) return el
  }
  return null
}

/**
 * The expanding area. Height opens with the grid-rows technique (0fr → 1fr, 220 ms --ease-out; closing 160 ms), the
 * content fades in 60 ms after the height starts, reduced motion or a keyboard toggle = instant. The summary is only
 * mounted while open (and during the close), so a page of rows does not carry twenty hidden cards; closed, the
 * area is inert and empty, and it is a labelled region only while it has content. A copy that is not rendered at all
 * (the hidden row/card twin) has no transition to wait for, so it unmounts at once on close.
 */
export function ExpandPanel({
  id,
  open,
  instant,
  labelledBy,
  className,
  children,
}: {
  id: string
  open: boolean
  instant?: boolean
  labelledBy: string
  className?: string
  children: React.ReactNode
}) {
  const [present, setPresent] = React.useState(open)
  const ref = React.useRef<HTMLDivElement | null>(null)
  // Adjust-during-render (no effect): mount on open; an instant close has no transition to wait for.
  if (open && !present) setPresent(true)
  if (!open && present && instant) setPresent(false)
  // A closing panel that is not rendered (display:none twin) never gets a transitionend: unmount it before paint.
  React.useLayoutEffect(() => {
    if (!open && present && ref.current && ref.current.getClientRects().length === 0) setPresent(false)
  }, [open, present])

  return (
    <div
      ref={ref}
      id={id}
      role={present ? 'region' : undefined}
      aria-labelledby={present ? labelledBy : undefined}
      inert={!open}
      data-open={open || undefined}
      // A click inside the summary (text, gaps) never folds the row away; only the header and the chevron toggle.
      data-row-ignore=""
      onTransitionEnd={(e) => {
        if (e.target === e.currentTarget && e.propertyName === 'grid-template-rows' && !open) setPresent(false)
      }}
      className={cn(
        'grid',
        open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]',
        'transition-[grid-template-rows] ease-(--ease-out) motion-reduce:transition-none',
        open ? 'duration-[220ms]' : 'duration-[160ms]',
        instant && 'transition-none',
        className
      )}
    >
      <div className="min-h-0 overflow-hidden">
        <div
          className={cn(
            'transition-opacity ease-(--ease-out) motion-reduce:transition-none motion-reduce:delay-0',
            open ? 'opacity-100 delay-[60ms] duration-[160ms]' : 'opacity-0 duration-[100ms]',
            instant && 'transition-none delay-0'
          )}
        >
          {present && <ExpandPanelIdContext.Provider value={id}>{children}</ExpandPanelIdContext.Provider>}
        </div>
      </div>
    </div>
  )
}

/**
 * The one dense row, used by the directory, the dashboard lists, /saved and the calendar agenda. Same three lines
 * everywhere (EventCardCompact is the same hierarchy for narrow containers):
 *
 *   date block | 1. title (two lines, then clamp)                       | Save
 *              | 2. society · specialty · place (wraps, never cut)      | price
 *              | 3. chips: type, New, may be cancelled, format, CPD,
 *              |          early bird, status       (+ headline prices)
 *
 * Society never truncates (SocietyChip is `shrink-0`); line 2 wraps instead of ending in "…". Every fact the old
 * two-layout row showed is still here: the CPD / early-bird / status cells that used to live in the right-hand
 * column on wide screens now sit in chip line 3, so the right column is only Save and price.
 *
 * Hover (mouse only): background tint and a 2 px brand bar that grows in with transform: scaleY. Press: the whole
 * row scales to 0.995 (not while the Save button or a nested control is the thing being pressed).
 *
 * `expandable` (directory only, kinetic D2): the title becomes the link to the event page, a click anywhere else on
 * the row opens the summary below it, and a chevron after Save is the keyboard entry. See RowExpandable.
 */
export function EventRow({
  event,
  saved = false,
  onToggleSave,
  societyCount,
  expandable,
  privateLink = false,
  className,
}: {
  event: DirectoryEvent
  saved?: boolean
  onToggleSave?: (next: boolean) => void
  /** Upcoming-event count for event.society, when the caller has it (see SocietyChip). */
  societyCount?: number
  expandable?: RowExpandable
  /**
   * The list's order reveals the visitor's area (the directory's Nearest sort, F-ATLAS-P2 #1): the link to the event
   * page is never prefetched and carries no Referer. Absent = exactly as before.
   */
  privateLink?: boolean
  className?: string
}) {
  const linkProps = privateLink ? ({ prefetch: false, referrerPolicy: 'no-referrer' } as const) : {}
  const place = locationLine(event)
  // On-demand rows reuse start_date as an access deadline, not a real start —
  // "ongoing" only applies to genuine start/end spans.
  const ongoing = !event.isOnDemand && !undatedLabel(event.scheduleType) && isOngoing(event.startDate, event.endDate)
  const isNew = isNewEvent(event.createdAt)
  const hasMeta = !!(event.society || event.specialty || place)
  const rootRef = React.useRef<HTMLDivElement | null>(null)
  const chevronRef = React.useRef<HTMLButtonElement | null>(null)
  const expand = useRowExpand(expandable, event.href, rootRef, chevronRef, privateLink)
  const open = !!expandable?.open
  const titleId = `ev-row-title-${event.id}`
  const panelId = expandPanelIds(event.id)[0]

  const brandBar = (
    // 2 px brand bar, mouse only; transform-only so it never reflows the row
    <span
      aria-hidden
      className={cn(
        'pointer-events-none absolute top-2.5 bottom-2.5 left-0 w-0.5 origin-center scale-y-0 rounded-full bg-brand',
        'transition-transform duration-200 ease-(--ease-out) motion-reduce:transition-none',
        'hover-fine:group-hover:scale-y-100'
      )}
    />
  )

  const body = (
    <div className="flex items-start gap-3">
      <DateBlock startDate={event.startDate} endDate={event.endDate} ongoing={ongoing} scheduleType={event.scheduleType} />

      <div className="min-w-0 flex-1">
        {/* 1 — title */}
        <h3
          id={expand ? titleId : undefined}
          className={cn(
            'line-clamp-2 text-[0.9375rem] font-semibold leading-snug text-fg-strong',
            'transition-colors duration-150 hover-fine:group-hover:text-brand-text',
            event.isSoldOut && 'text-fg-muted'
          )}
        >
          {expand ? (
            <Link
              href={event.href}
              {...linkProps}
              className="rounded-sm outline-none underline-offset-4 hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
            >
              {event.name}
            </Link>
          ) : (
            event.name
          )}
        </h3>

        {/* 2 — society · specialty · place. Society is the trust signal and never truncates. */}
        {hasMeta && (
          <div className="mt-1 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[0.8125rem] text-fg-muted">
            {event.society && <SocietyChip name={event.society} count={societyCount} />}
            {event.specialty && (
              <>
                {event.society && <Dot />}
                <span className="min-w-0">{event.specialty}</span>
              </>
            )}
            {place && (
              <>
                {(event.society || event.specialty) && <Dot />}
                <span className="min-w-0">{place}</span>
              </>
            )}
          </div>
        )}

        {/* 3 — chips */}
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[0.8125rem] text-fg-muted">
          <EventTypeBadge type={event.eventType} isFlagship={event.isFlagship} isOnDemand={event.isOnDemand} />
          {isNew && <Badge variant="clay">New</Badge>}
          <MayBeCancelledTag show={event.mayBeCancelled} />
          {event.format && <FormatBadge format={event.format} />}
          <CpdLabel accredited={event.cpdAccredited} points={event.cpdPoints} />
          <EarlyBirdLabel deadline={event.nextEarlyBirdDeadline} />
          <EventStatus event={event} />
        </div>
        <HeadlineLine items={event.headline} className="mt-1.5" />
      </div>

      {/* Save on top, price below (expandable: the chevron sits after Save, 44 px apart so the hit areas never overlap) */}
      <div className="flex w-32 shrink-0 flex-col items-end gap-1">
        <div className={cn('-mt-1 -mr-1 flex items-center', expand && 'gap-3')}>
          {/* Admin-only (renders nothing for everyone else) */}
          <NotScrapableIcon sourceId={event.sourceId} conferenceId={event.id} />
          <FlagIcon kind="event" conferenceId={event.id} name={event.name} />
          <SaveToggle saved={saved} onToggle={onToggleSave} label={event.name} />
          {expand && (
            <ExpandChevron
              open={open}
              instant={expandable?.instant}
              controls={panelId}
              name={event.name}
              onClick={expand.onChevronClick}
              buttonRef={chevronRef}
            />
          )}
        </div>
        <EventPrice event={event} className="justify-end text-right" />
      </div>
    </div>
  )

  if (!expand || !expandable) {
    return (
      <div
        className={cn(
          'group relative border-b border-border-subtle px-3 py-3.5 last:border-b-0',
          'transition-[transform,background-color] duration-[160ms] ease-(--ease-out) motion-reduce:transition-none',
          'hover-fine:hover:bg-surface-hover',
          'has-[a:focus-visible]:bg-surface-hover',
          // whole-row press, unless the Save button is what is being pressed
          '[&:active:not(:has(button:active))]:scale-[0.995] motion-reduce:[&:active:not(:has(button:active))]:scale-100',
          className
        )}
      >
        {brandBar}
        {body}

        <Link
          href={event.href}
          {...linkProps}
          className="absolute inset-0 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
        >
          <span className="sr-only">{event.name}</span>
        </Link>
      </div>
    )
  }

  return (
    <div
      ref={rootRef}
      data-expanded={open || undefined}
      onKeyDown={expand.onKeyDown}
      className={cn('border-b border-border-subtle last:border-b-0', className)}
    >
      {/* Header: a pointer click anywhere but a link or control opens the summary (the chevron is the real control). */}
      <div
        onClick={expand.onSurfaceClick}
        onAuxClick={expand.onSurfaceAuxClick}
        className={cn(
          'group relative cursor-pointer px-3 py-3.5',
          'transition-[transform,background-color] duration-[160ms] ease-(--ease-out) motion-reduce:transition-none',
          'hover-fine:hover:bg-surface-hover',
          'has-[a:focus-visible]:bg-surface-hover has-[button:focus-visible]:bg-surface-hover',
          // press feedback only while closed: an open row is one card with its summary, and the header alone shrinking
          // would show a seam against it
          !open && '[&:active:not(:has(button:active,a:active))]:scale-[0.995] motion-reduce:[&:active:not(:has(button:active,a:active))]:scale-100'
        )}
      >
        {brandBar}
        {body}
      </div>

      <ExpandPanel id={panelId} open={open} instant={expandable.instant} labelledBy={titleId}>
        {expandable.summary}
      </ExpandPanel>
    </div>
  )
}

function Dot() {
  return (
    <span aria-hidden className="shrink-0 text-fg-subtle">
      ·
    </span>
  )
}
