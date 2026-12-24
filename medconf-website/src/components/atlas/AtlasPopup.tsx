'use client'

// The card popup anchored to a city pin (desktop, 1–3 events). It scales in from the pin (180 ms ease-out, 0.96 → 1,
// transform-origin at its tail) and leaves faster (120 ms); under reduced motion it only fades; opened or closed from
// the keyboard (`instant`) it appears and goes at once, as the teaser's card does. Its position follows
// the pin on every map frame by writing the transform straight to the DOM (no React render per frame); when the pin
// goes behind the globe or off screen the popup hides with it.

import * as React from 'react'
import { X } from 'lucide-react'
import { AtlasCardContext, AtlasEventCard } from '@/components/atlas/AtlasEventCard'
import type { AtlasMapHandle } from '@/components/atlas/AtlasMap'
import type { Placements } from '@/lib/atlas/group'
import { haversineMi } from '@/lib/atlas/distance'
import type { NearPoint } from '@/lib/atlas/group'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasPopup({
  cityKey,
  instant = false,
  placements,
  handle,
  near,
  flashEvent,
  titleRef,
  onClose,
  onMeasured,
}: {
  cityKey: string | null
  /** opened / closed from the keyboard: no animation */
  instant?: boolean
  placements: Placements
  handle: AtlasMapHandle | null
  near: NearPoint | null
  flashEvent: number | null
  titleRef: React.RefObject<HTMLDivElement | null>
  /** fromKeyboard: the close button was pressed with Enter / Space */
  onClose: (fromKeyboard: boolean) => void
  /** first paint with this city: the card's height, so the camera can land the pin below it */
  onMeasured: (key: string, height: number) => void
}) {
  const [shownKey, setShownKey] = React.useState<string | null>(cityKey)
  if (cityKey && cityKey !== shownKey) setShownKey(cityKey)
  const key = cityKey ?? shownKey
  const g = key ? placements.cities.get(key) : undefined
  const open = !!cityKey && !!g
  const wrapRef = React.useRef<HTMLDivElement>(null)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const [entered, setEntered] = React.useState<string | null>(null)
  if (!open && entered) setEntered(null)
  const events = React.useContext(AtlasCardContext)?.data.events

  // Follow the pin.
  React.useEffect(() => {
    if (!handle || !g) return
    const wrap = wrapRef.current, card = cardRef.current
    if (!wrap || !card) return
    const head = handle.pinHeadTop(g.total)
    const place = () => {
      const p = handle.project(g.place.lon, g.place.lat)
      const w = card.offsetWidth, h = card.offsetHeight
      const parent = wrap.parentElement
      const maxX = (parent?.clientWidth ?? window.innerWidth) - w - 8
      const x = Math.max(8, Math.min(maxX, p.x - w / 2))
      wrap.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(p.y - head - 12 - h)}px, 0)`
      wrap.style.visibility = p.visible ? '' : 'hidden'
      // the tail points at the pin even when the card is pushed in from the screen edge
      card.style.setProperty('--tail-x', `${Math.round(Math.max(18, Math.min(w - 18, p.x - x)))}px`)
    }
    place()
    return handle.subscribe(place)
  }, [handle, g, open])

  // Measure once per city, then animate in on the next frame (at once when it was opened from the keyboard).
  React.useEffect(() => {
    if (!open || !key) return
    const h = cardRef.current?.offsetHeight ?? 0
    onMeasured(key, h)
    if (instant) {
      const r = requestAnimationFrame(() => setEntered(key))
      return () => cancelAnimationFrame(r)
    }
    const r = requestAnimationFrame(() => requestAnimationFrame(() => setEntered(key)))
    return () => cancelAnimationFrame(r)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, key])

  const miles = near && g ? haversineMi(near.lat, near.lon, g.place.lat, g.place.lon) : null
  const state = open ? (entered === key ? 'open' : 'closed') : 'closing'

  return (
    <div ref={wrapRef} className="atlas-popup-wrap pointer-events-none absolute top-0 left-0 z-[17]" data-open={open ? '' : undefined}>
      {g && (
        <div
          ref={(el) => {
            cardRef.current = el
            titleRef.current = el
          }}
          role="dialog"
          aria-modal="false"
          aria-label={`${g.place.city}: ${g.total} ${g.total === 1 ? 'event' : 'events'}`}
          tabIndex={-1}
          inert={!open}
          data-state={state}
          data-instant={instant ? '' : undefined}
          className="atlas-pop pointer-events-auto w-[360px] max-w-[calc(100vw-24px)] rounded-[14px] border border-border bg-surface px-3.5 pt-3 pb-1 text-fg shadow-[var(--atlas-shadow-lg)] outline-none"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border pb-1.5">
            <p className="type-mono-label text-fg-muted">
              <b className="font-semibold text-fg">{g.place.city}</b> · {fmt(g.total)} {g.total === 1 ? 'event' : 'events'}
            </p>
            <button
              type="button"
              onClick={(e) => onClose(e.detail === 0)}
              aria-label="Close"
              className="press grid size-11 place-items-center rounded-[9px] text-fg-muted outline-none hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-8"
            >
              <X className="size-4" aria-hidden />
            </button>
          </div>
          <div data-lenis-prevent className="scroll-quiet max-h-[min(46vh,390px)] overflow-y-auto overscroll-contain">
            {g.events.map((i) => (
              <AtlasEventCard key={i} eventIdx={i} placeKey={g.key} miles={miles} compact flash={flashEvent != null && events?.[i]?.id === flashEvent} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
