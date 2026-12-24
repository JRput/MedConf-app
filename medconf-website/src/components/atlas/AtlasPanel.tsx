'use client'

// The Atlas side panel (desktop, left) / bottom sheet (phones ≤ 640 px) with three modes:
//   city    "London · United Kingdom · 267 events", every event there by date, abstract summary line
//   near    "Near you": radius chips, Miles | km, places nearest first with "under 5 miles" / "about 40 miles"
//   inview  the events whose pins are on screen, updating (debounced) as the map moves
// It stays mounted so it can slide out (exit faster than enter); while closed it is inert and hidden.
// Phone sheet: drag handle + header drag, snap points (half, full), momentum dismissal (velocity > 0.11 px/ms),
// damping past the top, pointer capture, one pointer at a time (emil-design-eng "Gesture and Drag Interactions").

import * as React from 'react'
import { ArrowRight, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { AtlasEventCard } from '@/components/atlas/AtlasEventCard'
import { ProgressiveList, pageSizeToShow } from '@/components/atlas/ProgressiveList'
import type { AtlasData } from '@/lib/atlas/data'
import type { NearPoint, Placements } from '@/lib/atlas/group'
import { distanceWords, haversineMi, nearEventCount, nearGroups, radiusChip, radiusWords, RADII, type Units } from '@/lib/atlas/distance'
import type { StatusCounts } from '@/lib/atlas/status'
import { flingVelocity, pushSample, type DragSample } from '@/lib/atlas/fling'

export type PanelState =
  | { mode: 'city'; key: string; city: string; country: string | null }
  | { mode: 'near' }
  | { mode: 'inview' }

export interface NearState extends NearPoint {
  label: string
  /** miles; null = Anywhere */
  radius: number | null
}

const fmt = (n: number) => n.toLocaleString('en-GB')
const plural = (n: number, one: string, many = `${one}s`) => `${fmt(n)} ${n === 1 ? one : many}`

function abstractSummary(c: StatusCounts): string {
  const parts: string[] = []
  if (c.closing) parts.push(`${fmt(c.closing)} closing`)
  if (c.open) parts.push(`${fmt(c.open)} open`)
  return parts.length ? `Abstracts: ${parts.join(' · ')}` : ''
}

export function AtlasPanel({
  panel,
  instant = false,
  phone,
  data,
  placements,
  near,
  units,
  inViewKeys,
  flashEvent,
  nearFocusKey,
  titleRef,
  onClose,
  onUnits,
  onRadius,
  onRowActivate,
  onRowHover,
  onClearFilters,
}: {
  panel: PanelState | null
  /** opened / closed from the keyboard: it moves at once */
  instant?: boolean
  phone: boolean
  data: AtlasData
  placements: Placements
  near: NearState | null
  units: Units
  inViewKeys: readonly string[]
  flashEvent: number | null
  /** Near me: a busy city that was clicked opens in full inside the list */
  nearFocusKey: string | null
  titleRef: React.RefObject<HTMLHeadingElement | null>
  /** fromKeyboard: closed with Enter / Space on the close button (a swipe down is never) */
  onClose: (fromKeyboard: boolean) => void
  onUnits: (u: Units) => void
  onRadius: (r: number | null) => void
  onRowActivate: (cityKey: string) => void
  onRowHover: (cityKey: string | null) => void
  onClearFilters: () => void
}) {
  // Keep the last content while the panel slides out.
  const [shown, setShown] = React.useState<PanelState | null>(panel)
  if (panel && panel !== shown) setShown(panel)
  const p = panel ?? shown
  const open = !!panel
  const listRef = React.useRef<HTMLDivElement>(null)
  const sheetRef = React.useRef<HTMLElement>(null)
  const [snap, setSnap] = React.useState<'half' | 'full'>('half')
  const [expanded, setExpanded] = React.useState<ReadonlySet<string>>(() => new Set())

  // Every opening starts at half height with the list at the top.
  const [openedFor, setOpenedFor] = React.useState<PanelState | null>(null)
  if (open && openedFor !== panel) {
    setOpenedFor(panel)
    setSnap('half')
    if (panel?.mode !== 'near' || openedFor?.mode !== 'near') setExpanded(new Set())
  }
  React.useEffect(() => {
    if (open && listRef.current) listRef.current.scrollTop = 0
  }, [open, openedFor])

  // A busy city clicked in Near me expands inside the list and scrolls into view.
  React.useEffect(() => {
    if (!nearFocusKey) return
    const t = window.setTimeout(() => {
      listRef.current?.querySelector(`[data-city-key="${CSS.escape(nearFocusKey)}"]`)?.scrollIntoView({ block: 'start' })
    }, 30)
    return () => window.clearTimeout(t)
  }, [nearFocusKey])

  // The event opened from search / a shared link: scroll it into view once mounted.
  React.useEffect(() => {
    if (!open || flashEvent == null) return
    const t = window.setTimeout(() => {
      listRef.current?.querySelector(`[data-event-id="${flashEvent}"]`)?.scrollIntoView({ block: 'center' })
    }, 60)
    return () => window.clearTimeout(t)
  }, [open, flashEvent, p])

  /* ------------------------------------------------------------ phone sheet drag */
  // The release velocity is read over the last ~100 ms of samples (lib/atlas/fling.ts), not the whole drag.
  const drag = React.useRef<{ id: number; y0: number; dy: number; base: number; samples: DragSample[] } | null>(null)
  const onPointerDown = (e: React.PointerEvent) => {
    if (!phone || drag.current || (e.target as HTMLElement).closest('button, a, input')) return
    const el = sheetRef.current
    if (!el) return
    const base = snap === 'full' ? 0 : el.offsetHeight - window.innerHeight * 0.6
    drag.current = { id: e.pointerId, y0: e.clientY, dy: 0, base: Math.max(0, base), samples: [{ t: performance.now(), y: e.clientY }] }
    el.dataset.dragging = ''
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current
    const el = sheetRef.current
    if (!d || !el || e.pointerId !== d.id) return
    d.dy = e.clientY - d.y0
    d.samples = pushSample(d.samples, { t: performance.now(), y: e.clientY })
    let y = d.base + d.dy
    if (y < 0) y = y * 0.2 // friction past the top, not a wall
    el.style.transform = `translateY(${y}px)`
  }
  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current
    const el = sheetRef.current
    if (!d || !el || e.pointerId !== d.id) return
    drag.current = null
    delete el.dataset.dragging
    el.style.transform = ''
    const t = performance.now()
    // a cancelled pointer has no trustworthy position: read the samples so far
    const v = flingVelocity(e.type === 'pointerup' ? pushSample(d.samples, { t, y: e.clientY }) : d.samples, t)
    const half = el.offsetHeight - window.innerHeight * 0.6
    const y = d.base + d.dy
    if (v > 0.11) {
      if (snap === 'full' && y < half) setSnap('half')
      else onClose(false)
    } else if (v < -0.11) setSnap('full')
    else if (y > half + 120) onClose(false)
    else setSnap(y < half / 2 ? 'full' : 'half')
  }
  const dragProps = phone ? { onPointerDown, onPointerMove, onPointerUp, onPointerCancel: onPointerUp } : {}

  /* ------------------------------------------------------------ content */
  let eyebrow = '', title = '', meta = '', sort = '', side = ''
  let body: React.ReactNode = null

  const clearButton = (
    <button type="button" onClick={onClearFilters} className="press mt-3 inline-flex h-11 items-center rounded-md border border-border px-3 text-sm font-medium hover-fine:hover:bg-surface-hover pointer-fine:h-9">
      Clear filters
    </button>
  )

  if (p?.mode === 'city') {
    const g = placements.cities.get(p.key)
    const evs = g?.events ?? []
    const miles = near && g ? haversineMi(near.lat, near.lon, g.place.lat, g.place.lon) : null
    eyebrow = 'City'
    title = p.city
    meta = [p.country, plural(evs.length, 'event')].filter(Boolean).join(' · ')
    sort = 'Sorted by date'
    side = g ? abstractSummary(g) : ''
    const flashAt = flashEvent == null ? -1 : evs.findIndex((i) => data.events[i].id === flashEvent)
    body = (
      <ProgressiveList
        items={evs}
        rootRef={listRef}
        resetKey={p.key}
        minCount={flashAt >= 0 ? pageSizeToShow(flashAt) : 0}
        empty={
          <div className="px-1 py-7 text-center text-sm text-fg-muted">
            <p>No events here match these filters.</p>
            {clearButton}
          </div>
        }
        render={(i) => <AtlasEventCard key={i} eventIdx={i} placeKey={p.key} miles={miles} flash={data.events[i].id === flashEvent} />}
      />
    )
  } else if (p?.mode === 'near' && near) {
    const groups = nearGroups(placements, near, near.radius)
    eyebrow = 'Near you'
    title = near.label
    meta = `${near.radius == null ? 'Anywhere' : `Within ${radiusWords(near.radius, units)}`} · ${plural(nearEventCount(groups), 'event')} · ${plural(groups.length, 'place')}`
    sort = 'Nearest first'
    body = (
      <ProgressiveList
        items={groups}
        rootRef={listRef}
        pageSize={12}
        resetKey={`${near.lat},${near.lon},${near.radius}`}
        minCount={nearFocusKey ? pageSizeToShow(groups.findIndex((x) => x.city.key === nearFocusKey), 12) : 0}
        empty={
          <div className="px-1 py-7 text-center text-sm text-fg-muted">
            <p>Nothing within {radiusWords(near.radius, units)} with these filters.</p>
            {near.radius !== 250 && near.radius !== null && (
              <button type="button" onClick={() => onRadius(250)} className="press mt-3 inline-flex h-11 items-center rounded-md border border-border px-3 text-sm font-medium hover-fine:hover:bg-surface-hover pointer-fine:h-9">
                Show {radiusWords(250, units)}
              </button>
            )}
          </div>
        }
        render={({ city: g, miles }) => {
          const all = expanded.has(g.key) || nearFocusKey === g.key
          const list = all ? g.events : g.events.slice(0, 3)
          return (
            <section key={g.key} data-city-key={g.key} className={cn('border-t border-border pt-3 pb-1 first:border-t-0', nearFocusKey === g.key && '[&>h3_button]:text-brand-text')}>
              <h3 className="flex items-baseline justify-between gap-3">
                <button type="button" onClick={() => onRowActivate(g.key)} className="press rounded-sm text-[0.9375rem] font-semibold outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                  {g.place.city}
                  <span className="sr-only">: show on the map</span>
                </button>
                <span className="type-mono-label text-fg-muted">
                  {distanceWords(miles, units)} · {plural(g.total, 'event')}
                </span>
              </h3>
              {list.map((i) => (
                <AtlasEventCard key={i} eventIdx={i} placeKey={g.key} miles={miles} flash={data.events[i].id === flashEvent} />
              ))}
              {g.total > 3 && !all && (
                <button
                  type="button"
                  onClick={() => setExpanded((s) => new Set([...s, g.key]))}
                  className="press -ml-2 mb-1.5 inline-flex h-11 items-center gap-1.5 rounded-md px-2 text-[0.8125rem] font-medium text-brand-text hover-fine:hover:bg-surface-hover pointer-fine:h-9"
                >
                  Show all {fmt(g.total)} in {g.place.city}
                  <ArrowRight className="size-4" aria-hidden />
                </button>
              )}
            </section>
          )
        }}
      />
    )
  } else if (p?.mode === 'inview') {
    const seen = new Set<number>()
    const rows: { e: number; key: string }[] = []
    for (const k of inViewKeys) {
      const g = placements.cities.get(k)
      if (!g) continue
      for (const e of g.events) {
        if (seen.has(e)) continue
        seen.add(e)
        rows.push({ e, key: k })
      }
    }
    rows.sort((a, b) => (data.events[a.e].start ?? '9').localeCompare(data.events[b.e].start ?? '9') || data.events[a.e].name.localeCompare(data.events[b.e].name))
    eyebrow = 'Results follow the map'
    title = 'In view'
    meta = `${plural(rows.length, 'event')} · ${plural(inViewKeys.length, 'city', 'cities')}`
    sort = 'Sorted by date · move the map to update'
    body = (
      <ProgressiveList
        items={rows}
        rootRef={listRef}
        resetKey={inViewKeys.join('|')}
        empty={<p className="px-1 py-7 text-center text-sm text-fg-muted">No events in this part of the map.</p>}
        render={(r) => <AtlasEventCard key={`${r.e}-${r.key}`} eventIdx={r.e} placeKey={r.key} showCity />}
      />
    )
  }

  // A click on a card's own area (not an action) flies to its city: the list and the globe stay in step.
  const onListClick = (e: React.MouseEvent) => {
    if (p?.mode === 'city') return
    const t = e.target as HTMLElement
    if (t.closest('a, button, [role="menu"]')) return
    const key = t.closest<HTMLElement>('[data-place-key]')?.dataset.placeKey ?? t.closest<HTMLElement>('[data-city-key]')?.dataset.cityKey
    if (key) onRowActivate(key)
  }
  const onListOver = (e: React.MouseEvent) => {
    const t = e.target as HTMLElement
    onRowHover(t.closest<HTMLElement>('[data-place-key]')?.dataset.placeKey ?? t.closest<HTMLElement>('[data-city-key]')?.dataset.cityKey ?? (p?.mode === 'city' ? p.key : null))
  }

  return (
    <aside
      ref={sheetRef}
      role="dialog"
      aria-modal="false"
      aria-labelledby="atlas-panel-title"
      data-state={open ? 'open' : 'closed'}
      data-instant={instant ? '' : undefined}
      data-snap={snap}
      inert={!open}
      className="atlas-panel flex flex-col overflow-hidden rounded-[14px] border border-border bg-surface shadow-[var(--atlas-shadow-lg)]"
    >
      <div {...dragProps} className="atlas-sheet-grab hidden justify-center pt-2 max-sm:flex" aria-hidden>
        <i className="h-1 w-[38px] rounded-full bg-border-strong" />
      </div>
      <div {...dragProps} className="flex items-start justify-between gap-2.5 px-[18px] pt-4 pb-2.5 max-sm:touch-none max-sm:px-4 max-sm:pt-1.5">
        <div className="min-w-0">
          <p className="type-mono-label text-brand-text">{eyebrow}</p>
          <h2 id="atlas-panel-title" ref={titleRef} tabIndex={-1} className="type-poster mt-1.5 truncate text-[2.5rem] leading-[0.95] outline-none max-sm:text-[2.125rem]">
            {title}
          </h2>
          <p className="type-mono-label mt-2 text-fg-muted">{meta}</p>
        </div>
        <button
          type="button"
          onClick={(e) => onClose(e.detail === 0)}
          aria-label={p?.mode === 'near' ? 'Close Near me' : 'Close'}
          className="press grid size-11 shrink-0 place-items-center rounded-[9px] text-fg-muted outline-none hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-9"
        >
          <X className="size-[18px]" aria-hidden />
        </button>
      </div>

      {p?.mode === 'near' && near && (
        <div className="flex flex-col gap-2.5 px-[18px] pb-2.5 max-sm:px-4">
          <RadiusChips radius={near.radius} units={units} onRadius={onRadius} />
          <div className="flex items-center justify-between gap-2.5">
            <span className="text-[0.75rem] text-fg-muted">Measured to each city centre</span>
            <div role="group" aria-label="Units" className="flex rounded-[9px] border border-border bg-bg p-0.5">
              {(['mi', 'km'] as const).map((u) => (
                <button
                  key={u}
                  type="button"
                  aria-pressed={units === u}
                  onClick={() => onUnits(u)}
                  className={cn(
                    'h-11 rounded-[7px] px-3 text-[0.8125rem] font-medium text-fg-muted outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring pointer-fine:h-[30px]',
                    units === u && 'bg-surface text-fg shadow-xs'
                  )}
                >
                  {u === 'mi' ? 'Miles' : 'km'}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="flex items-center justify-between gap-3 border-y border-border px-[18px] py-2 text-[0.75rem] text-fg-muted max-sm:px-4">
        <span>{sort}</span>
        {side && <span className="type-mono-label">{side}</span>}
      </div>

      <div
        ref={listRef}
        data-lenis-prevent
        onClick={onListClick}
        onMouseOver={onListOver}
        onMouseLeave={() => onRowHover(null)}
        className="scroll-quiet min-h-0 flex-1 overflow-y-auto overscroll-contain px-3.5 pt-0.5 pb-4 pl-[18px] max-sm:pl-4"
      >
        {body}
      </div>
    </aside>
  )
}

function RadiusChips({ radius, units, onRadius }: { radius: number | null; units: Units; onRadius: (r: number | null) => void }) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([])
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    e.preventDefault()
    const i = RADII.indexOf(radius) + (e.key === 'ArrowRight' ? 1 : -1)
    if (i < 0 || i >= RADII.length) return
    onRadius(RADII[i])
    refs.current[i]?.focus()
  }
  return (
    <div role="radiogroup" aria-label="Distance" className="flex flex-wrap gap-1.5" onKeyDown={onKeyDown}>
      {RADII.map((r, i) => {
        const checked = radius === r
        return (
          <button
            key={String(r)}
            ref={(el) => {
              refs.current[i] = el
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            tabIndex={checked ? 0 : -1}
            aria-label={r == null ? 'Anywhere' : `Within ${radiusWords(r, units)}`}
            onClick={() => onRadius(r)}
            className={cn(
              'press h-11 rounded-full border border-border px-[9px] text-[0.78125rem] font-medium text-fg-muted outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring pointer-fine:h-8',
              checked ? 'border-fg bg-fg text-bg' : 'hover-fine:hover:bg-surface-hover'
            )}
          >
            {radiusChip(r, units)}
          </button>
        )
      })}
    </div>
  )
}
